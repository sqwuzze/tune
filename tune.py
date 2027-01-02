#!/usr/bin/env python3
"""tune — лёгкий локальный плеер.

Источники: YouTube Music и SoundCloud (через yt-dlp), локальные файлы.
«Моя волна» — радио, накрученное из лайкнутых треков (RD-плейлисты).
Скробблинг: Last.fm и ListenBrainz (по желанию, ключи — в настройках).
Оффлайн: скачивание треков и плейлистов на диск (⬇ в списке треков).
Кроссфейд между треками (настраивается в «Настройках»).
Бэкенд: только стандартная библиотека.
"""
import hashlib
import http.client
import json
import os
import random
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

try:                       # опционально: метаданные и обложки локальных файлов
    from mutagen import File as MutagenFile
except ImportError:
    MutagenFile = None

__version__ = "1.6.0"

HOST = os.getenv("TUNE_HOST", "127.0.0.1")   # TUNE_HOST=0.0.0.0 — доступ из локальной сети
try:
    PORT = int(os.getenv("TUNE_PORT", "8787"))
except ValueError:
    sys.exit("tune: TUNE_PORT должен быть числом (например, 8787)")
CONFIG_DIR = Path(os.getenv("TUNE_CONFIG", str(Path.home() / ".config" / "tune"))).expanduser()
PLAYLISTS_FILE = CONFIG_DIR / "playlists.json"
LIKES_FILE = CONFIG_DIR / "likes.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
DEFAULT_SETTINGS = {
    "wave_platforms": {"yt": True, "sc": True, "ym": True},
    "versions": "all",          # all | no_mods | only_mods
    "volume": 0.8,              # громкость запоминается между сессиями
    "pitch": False,             # True = сохранять высоту голоса (без slowed-эффекта)
    "crossfade": 0,             # кроссфейд между треками в секундах; 0 — выключен (логика на фронте)
    "theme": "green",           # green | blue | pink — цветовая тема интерфейса
    "proxy": "",                # прокси для YouTube/SoundCloud: http://host:port или socks5://[user:pass@]host:port; пусто — выключен
    "lfm_key": "",              # Last.fm: ключ и секрет приложения (last.fm/api/account/create); пусто — скробблинг Last.fm выключен
    "lfm_secret": "",
    "lb_token": "",             # ListenBrainz: пользовательский токен (listenbrainz.org); пусто — выключен
}
PLAYER_FILE = CONFIG_DIR / "player.json"
MUSIC_DIR = Path(os.getenv("TUNE_MUSIC", Path.home() / "Music")).expanduser()
AUDIO_EXTS = {".mp3", ".flac", ".ogg", ".opus", ".m4a", ".wav", ".aac", ".webm", ".mp4"}
CACHE_TTL = 1800

SEARCH_CACHE: dict = {}
URL_CACHE: dict = {}            # video_url -> [ts, stream_url], переживает рестарты
URL_CACHE_FILE = CONFIG_DIR / "url_cache.json"
URL_CACHE_TTL = 3 * 3600        # ссылки googlevideo живут ~6ч; 3ч — безопасно
_cache_lock = threading.Lock()
# Файлы данных меняются по схеме прочитать → изменить → записать: без сериализации
# одновременные запросы затирают друг друга (побеждает последний записавший).
# Один лок на все такие файлы; RLock — add_history внутри вызывает bump_plays.
# Под локом — только файловый ввод-вывод, сетевых вызовов там нет.
_DATA_LOCK = threading.RLock()


def _prune_cache(cache, ttl):
    """Вычистить из кэша просроченные записи (вызывается под _cache_lock).
    Снимок ключей защищает от вставок других потоков во время итерации."""
    now = time.time()
    dead = [k for k, v in list(cache.items())
            if not (isinstance(v, (list, tuple)) and v and isinstance(v[0], (int, float))
                    and now - v[0] < ttl)]
    for k in dead:
        cache.pop(k, None)


def _load_url_cache():
    global URL_CACHE
    try:
        data = json.loads(URL_CACHE_FILE.read_text(encoding="utf-8"))
        now = time.time()
        URL_CACHE = {k: v for k, v in data.items() if isinstance(v, list) and now - v[0] < URL_CACHE_TTL}
    except Exception:
        URL_CACHE = {}


def _save_url_cache():
    try:
        with _cache_lock:
            _prune_cache(URL_CACHE, URL_CACHE_TTL)   # просрочка не копится в файле
            snap = dict(URL_CACHE)                   # дампим вне лока: файловый ввод-вывод под локом не держим
        _save_atomic(URL_CACHE_FILE, snap, indent=None)   # компактно, без отступов
    except Exception:
        pass

def yt_dlp_age_days(site_dir):
    """Сколько дней установлен yt-dlp (по mtime его dist-info в site_dir) или None,
    если не найдено. Нужно для предупреждения «yt-dlp устарел» при старте."""
    best = None
    try:
        for d in Path(site_dir).glob("yt_dlp-*.dist-info"):
            try:
                mt = d.stat().st_mtime
            except OSError:
                continue
            if best is None or mt > best:
                best = mt
    except OSError:
        return None
    if best is None:
        return None
    return max(0, int((time.time() - best) // 86400))


def _ytdlp_install_age():
    """Возраст установки yt-dlp в днях: ищем dist-info в venv сервера и рядом с самим
    бинарником. None — метаданных нет (например, системная установка без dist-info):
    тогда при старте просто молчим, угадывать не будем."""
    candidates = []
    if sys.prefix != sys.base_prefix:                       # сервер запущен из venv
        if os.name == "nt":
            candidates.append(Path(sys.prefix) / "Lib" / "site-packages")
        else:
            candidates += sorted((Path(sys.prefix) / "lib").glob("python*/site-packages"))
    env = Path(YTDLP).resolve().parent.parent               # .../bin/yt-dlp → корень окружения
    if os.name == "nt":
        candidates.append(env / "Lib" / "site-packages")
    else:
        candidates += sorted((env / "lib").glob("python*/site-packages"))
    ages = [a for a in (yt_dlp_age_days(d) for d in candidates) if a is not None]
    return min(ages) if ages else None                      # самая свежая установка


def _find_ytdlp():
    """yt-dlp: сначала из venv, в котором запущен сервер (иначе системныйyt-dlp
    из PATH затенял бы свежий), затем PATH, рядом со скриптом, из ~/.local/bin."""
    name = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
    bindir = "Scripts" if os.name == "nt" else "bin"
    if sys.prefix != sys.base_prefix:                # работаем внутри venv
        p = Path(sys.prefix) / bindir / name
        if p.exists():
            return str(p)
    found = shutil.which("yt-dlp")
    if found:
        return found
    here = Path(__file__).resolve().parent
    for p in (here / name, Path(sys.prefix) / bindir / name, Path.home() / ".local/bin" / name):
        if p.exists():
            return str(p)
    return str(Path.home() / ".local/bin" / name)   # не найден — сообщение ниже


YTDLP = _find_ytdlp()
INDEX_HTML = Path(__file__).parent / "index.html"
SC_CACHE_DIR = CONFIG_DIR / "cache"
_YT_SEM = threading.Semaphore(4)          # не даём yt-dlp-процессам душить сеть/cpu
_YTDLP_MAX_AGE_DAYS = 30                  # старше — при старте предупреждаем обновить


def get_proxy():
    """Прокси для YouTube/SoundCloud из настроек (пусто — выключен). Читается на лету:
    смена в настройках действует сразу, перезапуск не нужен."""
    return str(load_settings().get("proxy") or "").strip()


def _proxy_url(p):
    """Адрес прокси с протоколом: «host:port» считаем http (так же делает yt-dlp)."""
    return p if "://" in p else "http://" + p


def _ytdlp_cmd(args):
    """Команда yt-dlp: прокси из настроек подставляется, если задан — одна точка на все вызовы."""
    cmd = [YTDLP]
    p = get_proxy()
    if p:
        cmd += ["--proxy", _proxy_url(p)]
    return cmd + list(args)


def ytdlp(args, timeout=90):
    with _YT_SEM:
        return subprocess.run(_ytdlp_cmd(args), capture_output=True, text=True, timeout=timeout)


def _socks5_recv(s, n):
    """Ровно n байт из сокета (для рукопожатия SOCKS5)."""
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise OSError("socks5: прокси закрыл соединение во время рукопожатия")
        buf += chunk
    return buf


_SOCKS5_REP = {
    1: "socks5: прокси отклонил запрос (ошибка сервера)",
    2: "socks5: подключение запрещено правилом",
    3: "socks5: сеть недоступна",
    4: "socks5: хост недоступен",
    5: "socks5: соединение отклонено",
    6: "socks5: TTL истёк",
    7: "socks5: команда не поддерживается",
    8: "socks5: тип адреса не поддерживается",
}


def _socks5_connect(proxy_host, proxy_port, host, port, user=None, password=None, timeout=20):
    """SOCKS5-туннель до (host, port) через прокси (RFC 1928), чистый stdlib — без PySocks.
    Домен передаём прокси как есть (ATYP=0x03): DNS резолвит прокси, а не эта машина.
    Методы: без авторизации (0x00) и user/pass (0x02)."""
    s = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    try:
        methods = b"\x00\x02" if user is not None else b"\x00"   # 0x00 — без авторизации, 0x02 — user/pass
        s.sendall(b"\x05" + bytes([len(methods)]) + methods)
        ver, method = _socks5_recv(s, 2)
        if ver != 5:
            raise OSError("socks5: прокси ответил версией %d вместо 5" % ver)
        if method == 0xFF:
            raise OSError("socks5: прокси не поддерживает доступные методы авторизации")
        if method == 0x02:
            u, p = user.encode("utf-8"), (password or "").encode("utf-8")
            s.sendall(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
            _, status = _socks5_recv(s, 2)
            if status != 0x00:
                raise OSError("socks5: прокси отклонил логин/пароль")
        try:
            host_b = host.encode("idna")
        except UnicodeError:
            host_b = host.encode("utf-8")
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(host_b)]) + host_b + bytes([port >> 8, port & 0xFF]))
        _, rep, _, atyp = _socks5_recv(s, 4)
        if rep != 0x00:
            raise OSError(_SOCKS5_REP.get(rep, "socks5: прокси не смог подключиться (код %d)" % rep))
        if atyp == 1:
            rest = 4
        elif atyp == 3:
            rest = _socks5_recv(s, 1)[0]
        elif atyp == 4:
            rest = 16
        else:
            raise OSError("socks5: неизвестный тип адреса %d" % atyp)
        _socks5_recv(s, rest + 2)               # остаток bound-адреса и порт — не нужны, но дочитать обязаны
        return s
    except BaseException:
        s.close()
        raise


def _socks5_opener(proxy, timeout):
    """Opener urllib, ведущий соединения через SOCKS5-туннель. Классы соединения
    подключаем точечно (http_open/https_open) — глобально сокеты не подменяем,
    трафик Яндекса прокси-обходом не затрагивается."""
    u = urllib.parse.urlparse(proxy)
    phost, pport = u.hostname or "", u.port or 1080
    puser, ppass = u.username, u.password

    class _HTTP(http.client.HTTPConnection):
        def _new_conn(self):
            return _socks5_connect(phost, pport, self.host, self.port, puser, ppass, self.timeout or timeout)

    class _HTTPS(http.client.HTTPSConnection):
        def _new_conn(self):
            sock = _socks5_connect(phost, pport, self.host, self.port, puser, ppass, self.timeout or timeout)
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
            return self.sock

    class _HTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(_HTTP, req)

    class _HTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(_HTTPS, req, context=self._context)

    return urllib.request.build_opener(_HTTPHandler(), _HTTPSHandler())


def _open_url(req, timeout=20):
    """urlopen с учётом прокси из настроек: http/https — штатный ProxyHandler,
    socks5 — собственный туннель (_socks5_opener). Без прокси — обычный urlopen.
    Для запросов, которым нужен обход (SoundCloud API, lrclib, стрим звука)."""
    p = get_proxy()
    if not p:
        return urllib.request.urlopen(req, timeout=timeout)
    if _proxy_url(p).startswith("socks5://"):
        return _socks5_opener(p, timeout).open(req, timeout=timeout)
    pu = _proxy_url(p)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": pu, "https": pu}))
    return opener.open(req, timeout=timeout)


def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_atomic(path, data, indent=1):
    """Атомарная запись JSON: уникальный tmp-файл + replace. Безопасно из нескольких
    потоков (у каждого свой tmp; replace — атомарная операция файловой системы)."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _save(path, data):
    _save_atomic(path, data)


_SETTINGS_CACHE = None          # настройки в памяти; файл читаем один раз


def load_settings():
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is None:
        st = dict(DEFAULT_SETTINGS)
        try:
            user = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(user, dict):
                for k, v in user.items():
                    if k == "wave_platforms" and isinstance(v, dict):
                        st["wave_platforms"] = {**st["wave_platforms"], **v}
                    else:
                        st[k] = v
        except Exception:
            pass
        _SETTINGS_CACHE = st
    st = dict(_SETTINGS_CACHE)
    st["wave_platforms"] = dict(_SETTINGS_CACHE["wave_platforms"])   # копии — вызывающий не испортит кэш
    return st


def save_settings(st):
    global _SETTINGS_CACHE
    _save(SETTINGS_FILE, st)
    _SETTINGS_CACHE = None      # сброс кэша: следующий load_settings перечитает файл


# ---------- фильтр версий: slowed / sped up / nightcore и т.п. ----------
VERSION_MODS_RE = re.compile(
    r"slowed|slow\s?\+|sped[\s\-]?up|speed[\s\-]?up|nightcore|accelerated|"
    r"ultra[\s\-]?slow|bass[\s\-]?boost|looped|pitched|\b8d\b|8[\s\-]?audio|"
    r"reverb|tiktok|mashup|bootleg|screwed", re.I)


def _norm_title(title):
    # 𝙎𝙡𝙤𝙬𝙚𝙙 (unicode-жирные буквы) → NFKC → Slowed
    return unicodedata.normalize("NFKC", title or "")


def is_mod_version(title):
    return bool(VERSION_MODS_RE.search(_norm_title(title)))


def filter_versions(tracks):
    mode = load_settings().get("versions", "all")
    if mode == "all":
        return tracks
    want = mode == "only_mods"
    return [t for t in tracks if is_mod_version(t.get("title")) == want]


def load_playlists():
    return _load(PLAYLISTS_FILE)


def save_playlists(data):
    _save(PLAYLISTS_FILE, data)


def load_likes():
    return _load(LIKES_FILE)


def save_likes(data):
    """Сохранение лайков; новым проставляем likedAt — по нему волна берёт свежие seed-треки."""
    out = []
    for t in data if isinstance(data, list) else []:
        if isinstance(t, dict) and not t.get("likedAt"):
            t = dict(t)
            t["likedAt"] = time.time()
        out.append(t)
    _save(LIKES_FILE, out)


HISTORY_FILE = CONFIG_DIR / "history.json"
HISTORY_MAX = 50


def load_history():
    h = _load(HISTORY_FILE)
    return h if isinstance(h, list) else []


def add_history(tracks):
    """Роллинг-история: новые поверх, дубли поднимаются наверх, старые (>50) удаляются."""
    if isinstance(tracks, dict):
        tracks = [tracks]
    tracks = [t for t in tracks if isinstance(t, dict)]
    if not tracks:
        return load_history()
    def key(t):
        return play_key(t)          # как в статистике (тип:id): числовые id разных площадок не сталкиваются
    fresh = {key(t) for t in tracks}
    with _DATA_LOCK:                # read-modify-write под локом: одновременные запросы не затирают друг друга
        hist = [t for t in load_history() if key(t) not in fresh]
        now = time.time()
        front = []
        for t in tracks:
            t2 = dict(t)
            t2["playedAt"] = now
            front.append(t2)
        hist = (front + hist)[:HISTORY_MAX]
        _save(HISTORY_FILE, hist)
        bump_plays(tracks)          # RLock: bump_plays берёт тот же лок сам — вкладка безопасна
    return hist


# ---------- статистика прослушивания ----------
PLAYS_FILE = CONFIG_DIR / "plays.json"
PLAYS_TS_MAX = 40                      # сколько последних меток времени храним на трек


def load_plays():
    d = _load(PLAYS_FILE)
    return d if isinstance(d, dict) else {}


def play_key(t):
    """Ключ трека для статистики: тот же принцип, что и likedIds на фронте."""
    if t.get("id"):
        return f"{t.get('type') or ''}:{t['id']}"
    return t.get("path") or t.get("title") or t.get("name") or ""


def bump_plays(tracks):
    """Счётчики прослушиваний: plays.json, инкремент при каждом добавлении в историю."""
    if isinstance(tracks, dict):
        tracks = [tracks]
    tracks = [t for t in tracks if isinstance(t, dict)]
    if not tracks:
        return
    try:
        with _DATA_LOCK:            # RLock: из add_history лок уже держится — вкладка безопасна
            plays = load_plays()
            now = time.time()
            for t in tracks:
                k = play_key(t)
                if not k:
                    continue
                p = plays.get(k) if isinstance(plays.get(k), dict) else {}
                ts = [x for x in (p.get("ts") or []) if isinstance(x, (int, float))]
                ts.append(now)
                plays[k] = {
                    "n": int(p.get("n") or 0) + 1,
                    "ts": ts[-PLAYS_TS_MAX:],
                    "title": t.get("title") or t.get("name") or "",
                    "artist": t.get("artist") or "",
                    "type": t.get("type") or "",
                    "id": t.get("id") or "",
                    "path": t.get("path") or "",
                    "url": t.get("url") or "",
                    "thumb": t.get("thumb") or "",
                    "lastAt": now,
                }
            _save(PLAYS_FILE, plays)
    except Exception:
        pass


def top_plays(period="all", limit=10):
    """Топ треков и артистов: period=week — только прослушивания за последние 7 дней."""
    plays = load_plays()
    cutoff = time.time() - 7 * 86400 if period == "week" else 0
    rows = []
    for k, p in plays.items():
        if not isinstance(p, dict):
            continue
        ts = [x for x in (p.get("ts") or []) if isinstance(x, (int, float)) and x >= cutoff]
        n = len(ts) if period == "week" else int(p.get("n") or 0)
        if n > 0:
            rows.append({"key": k, "n": n, "title": p.get("title") or "",
                         "artist": p.get("artist") or "", "type": p.get("type") or "",
                         "id": p.get("id") or "", "path": p.get("path") or "",
                         "url": p.get("url") or "", "thumb": p.get("thumb") or ""})
    rows = filter_versions(rows)      # фильтр версий — те же правила, что у поиска
    rows.sort(key=lambda r: -r["n"])
    artists = {}
    for r in rows:
        a = _ns((r.get("artist") or "").split(",")[0])
        if not a:
            continue
        e = artists.setdefault(a, {"artist": r.get("artist") or "", "n": 0})
        e["n"] += r["n"]
    artist_rows = sorted(artists.values(), key=lambda r: -r["n"])[:limit]
    return {"tracks": rows[:limit], "artists": artist_rows}


def fmt_dur(sec):
    try:
        sec = int(sec)
    except (TypeError, ValueError):
        return None
    return f"{sec // 60}:{sec % 60:02d}"


def _entry(e, type_=None):
    thumbs = e.get("thumbnails") or []
    if type_ is None:
        u = e.get("url") or e.get("webpage_url") or ""
        type_ = "sc" if "soundcloud.com" in u else "yt"
    return {
        "id": e.get("id"),
        "title": e.get("title"),
        "artist": e.get("channel") or e.get("uploader") or "",
        "duration": e.get("duration"),
        "durText": fmt_dur(e.get("duration")),
        "url": e.get("url"),
        "thumb": (thumbs[-1].get("url") if thumbs else None),
        "type": type_,
    }


def search_music(query, limit=15, src="yt"):
    now = time.time()
    key = (src, query)
    hit = SEARCH_CACHE.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        return filter_versions(hit[1])   # фильтр версий применяем и к кэшу
    prefix = "scsearch" if src == "sc" else "ytsearch"
    res = ytdlp(["--flat-playlist", "-J", f"{prefix}{limit}:{query}"])
    if res.returncode != 0:
        return []
    out = [_entry(e) for e in json.loads(res.stdout).get("entries", [])]
    with _cache_lock:
        SEARCH_CACHE[key] = (now, out)
        _prune_cache(SEARCH_CACHE, CACHE_TTL)   # просрочка не копится в памяти
    return filter_versions(out)


def radio_from_seeds(ids, per_seed=12, cap=60):
    """«Моя волна»: радио от каждого лайкнутого трека (RD-плейлист)."""
    def fetch(vid):
        try:
            res = ytdlp(["--flat-playlist", "-J", "--playlist-items", f"1-{per_seed}",
                         f"https://music.youtube.com/watch?v={vid}&list=RD{vid}"], timeout=60)
            if res.returncode != 0:
                return []
            entries = json.loads(res.stdout).get("entries", [])
            return [e for e in entries if e.get("id") and e["id"] != vid]
        except Exception:
            return []

    seen, out = set(), []
    with ThreadPoolExecutor(max_workers=5) as ex:
        for entries in ex.map(fetch, ids[:5]):
            for e in entries:
                if e.get("id") in seen:
                    continue
                seen.add(e.get("id"))
                out.append(_entry(e))
                if len(out) >= cap:
                    return out
    return out


# ---------- Яндекс Музыка (yandex-music, OAuth device flow) ----------
YM_TOKEN_FILE = CONFIG_DIR / "ym_token.json"
_ym = {"client": None, "login": None}


def _ym_token_data():
    """ym_token.json как dict или None. Заодно поджимаем права: старые версии
    писали токен через write_text (644 — читался любым юзером машины), а все
    прочие файлы данных идут через _save_atomic (mkstemp → 600)."""
    if not YM_TOKEN_FILE.exists():
        return None
    try:
        if YM_TOKEN_FILE.stat().st_mode & 0o077:   # не только владельцу — tighten
            os.chmod(YM_TOKEN_FILE, 0o600)
    except OSError:
        pass
    try:
        return json.loads(YM_TOKEN_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def ym_client():
    """Клиент Яндекс Музыки или None, если пакет yandex-music не установлен —
    все вызывающие обязаны проверять None (пакет опциональный)."""
    if _ym["client"] is None:
        try:
            from yandex_music import Client
        except ImportError:
            return None
        d = _ym_token_data()
        token = d.get("token") if isinstance(d, dict) else None
        c = Client(token=token)
        if hasattr(c, "init"):
            c = c.init()
        _ym["client"] = c
    return _ym["client"]


def ym_account():
    """Кто вошёл: данные аккаунта из ym_token.json (могли подтянуться при входе)."""
    d = _ym_token_data()
    if isinstance(d, dict) and isinstance(d.get("account"), dict):
        return d["account"] or None
    return None


def _ym_fetch_account(token):
    """login.yandex.ru/info по OAuth-токену: логин и отображаемое имя. Без сети — None."""
    try:
        req = urllib.request.Request(
            "https://login.yandex.ru/info?format=json&fields=login,display_name",
            headers={"Authorization": "OAuth " + token, "User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=10) as r:
            info = json.loads(r.read().decode("utf-8", "replace"))
        return {"login": info.get("login") or "", "name": info.get("display_name") or ""}
    except Exception:
        return None


def ym_login_start():
    if isinstance(_ym["login"], dict) and _ym["login"].get("state") == "pending":
        return                                   # вход уже идёт — второй поток не плодим
    try:
        from yandex_music import Client
    except ImportError:
        _ym["login"] = {"state": "error",
                        "err": "пакет yandex-music не установлен (pip install yandex-music)"}
        return

    c = Client()

    def on_code(code):
        _ym["login"] = {"state": "pending", "user_code": code.user_code, "url": code.verification_url}

    def run():
        try:
            tok = c.device_auth(on_code, timeout=300)
            token = c.token or getattr(tok, "access_token", None)
            account = _ym_fetch_account(token)
            _save_atomic(YM_TOKEN_FILE, {"token": token, "account": account})   # 600, не write_text
            _ym["client"] = c
            _ym["login"] = {"state": "ok"}
        except Exception as e:  # noqa: BLE001
            _ym["login"] = {"state": "error", "err": str(e)}

    threading.Thread(target=run, daemon=True).start()


def ym_logout():
    """Выйти из Яндекса: стереть токен и сбросить клиент."""
    try:
        YM_TOKEN_FILE.unlink(missing_ok=True)
    except Exception:
        pass
    _ym["client"] = None
    _ym["login"] = None


def _ym_track(t):
    albums = getattr(t, "albums", None) or []
    dur = (getattr(t, "duration_ms", 0) or 0) // 1000
    return {
        "id": str(t.id),
        "album": str(albums[0].id) if albums else "",
        "title": t.title,
        "artist": ", ".join(a.name for a in (getattr(t, "artists", None) or [])),
        "duration": dur,
        "durText": fmt_dur(dur),
        "thumb": t.get_cover_url("200x200"),
        "type": "ym",
    }


def ym_search(query, limit=15):
    c = ym_client()
    if c is None or not c.token:
        return None
    res = c.search(query, type_="track")
    results = (res.tracks.results if res and res.tracks else []) or []
    return filter_versions([_ym_track(t) for t in results[:limit]])


# ---------- скробблинг: Last.fm и ListenBrainz (опционально, по умолчанию выключен) ----------
# Last.fm: ключ и секрет приложения регистрируют бесплатно (last.fm/api/account/create),
# хранятся в настройках; вход — desktop-поток auth.getToken → ссылка подтверждения →
# опрос auth.getSession. ListenBrainz: токен пользователя из настроек. Сессия Last.fm
# и выверенное имя ListenBrainz лежат в scrobble.json — как ym_token.json для Яндекса.
SCROBBLE_FILE = CONFIG_DIR / "scrobble.json"
LFM_API = "https://ws.audioscrobbler.com/2.0/"
LB_API = "https://api.listenbrainz.org"
_lfm = {"login": None}            # состояние входа Last.fm: None | {state: pending|ok|error, url?, err?}


def _load_scrobble():
    try:
        d = json.loads(SCROBBLE_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_scrobble(d):
    if not d and not SCROBBLE_FILE.exists():
        return                      # нечего сохранять и файла нет — не плодим пустой scrobble.json
    _save_atomic(SCROBBLE_FILE, d)


def _lb_token():
    return str(load_settings().get("lb_token") or "").strip()


def _lfm_creds():
    """Ключ и секрет Last.fm из настроек; не заданы — RuntimeError с подсказкой."""
    st = load_settings()
    key = str(st.get("lfm_key") or "").strip()
    secret = str(st.get("lfm_secret") or "").strip()
    if not key or not secret:
        raise RuntimeError("укажи API key и secret Last.fm в настройках (приложение: https://www.last.fm/api/account/create)")
    return key, secret


def _lfm_sign(params, secret):
    """api_sig: параметры в алфавитном порядке (format и api_sig не подписываются),
    конкатенация ключ+значение, в конец секрет, md5."""
    s = "".join(k + str(params[k]) for k in sorted(params) if k not in ("format", "api_sig"))
    return hashlib.md5((s + secret).encode("utf-8")).hexdigest()


def _lfm_request(method, params, signed=False, post=False):
    """Запрос к Last.fm API. Успех — dict ответа; ошибка API — RuntimeError с сообщением."""
    key, secret = _lfm_creds()
    params = {"method": method, "api_key": key, "format": "json", **params}
    if signed:
        params["api_sig"] = _lfm_sign(params, secret)
    if post:
        req = urllib.request.Request(LFM_API, data=urllib.parse.urlencode(params).encode("utf-8"),
                                     headers={"User-Agent": _UA})
    else:
        req = urllib.request.Request(LFM_API + "?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": _UA})
    with _open_url(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    if isinstance(d, dict) and d.get("error"):
        raise RuntimeError(str(d.get("message") or ("Last.fm: ошибка " + str(d["error"]))))
    return d


def lfm_login_start():
    """Вход в Last.fm по образцу device-входа Яндекса: токен запроса → ссылка
    подтверждения в браузере пользователя → фоновый опрос auth.getSession (до 5 минут)."""
    if isinstance(_lfm["login"], dict) and _lfm["login"].get("state") == "pending":
        return                                   # вход уже идёт — второй поток не плодим
    try:
        key, _ = _lfm_creds()
        req_token = _lfm_request("auth.getToken", {}).get("token")
        if not req_token:
            raise RuntimeError("Last.fm не выдал токен запроса")
    except Exception as e:  # noqa: BLE001
        _lfm["login"] = {"state": "error", "err": str(e)}
        return
    _lfm["login"] = {"state": "pending",
                     "url": "https://www.last.fm/api/auth/?api_key=" + urllib.parse.quote(key)
                            + "&token=" + urllib.parse.quote(req_token)}

    def run():
        deadline = time.time() + 300
        while time.time() < deadline:
            time.sleep(3)
            try:
                sess = _lfm_request("auth.getSession", {"token": req_token}, signed=True).get("session") or {}
            except Exception:
                continue                         # пользователь ещё не подтвердил — опрашиваем дальше
            if sess.get("key") and sess.get("name"):
                d = _load_scrobble()
                d["lfm"] = {"key": sess["key"], "name": sess["name"]}
                _save_scrobble(d)
                _lfm["login"] = {"state": "ok"}
                return
        _lfm["login"] = {"state": "error", "err": "таймаут: вход не подтверждён"}

    threading.Thread(target=run, daemon=True).start()


def lfm_logout():
    """Выйти из Last.fm: стереть сессию (ключи приложения в настройках остаются)."""
    d = _load_scrobble()
    d.pop("lfm", None)
    _save_scrobble(d)
    _lfm["login"] = None


def _lb_validate(token):
    """ListenBrainz validate-token: имя пользователя, если токен принят, иначе None."""
    try:
        req = urllib.request.Request(LB_API + "/1/validate-token",
                                     headers={"Authorization": "Token " + token, "User-Agent": _UA})
        with _open_url(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        return str(d.get("user_name") or "") if d.get("valid") else None
    except Exception:
        return None


def lb_check():
    """Проверить токен ListenBrainz из настроек; при успехе запомнить имя пользователя."""
    token = _lb_token()
    if not token:
        return {"valid": False, "err": "токен не задан"}
    name = _lb_validate(token)
    if not name:
        return {"valid": False, "err": "токен не принят"}
    d = _load_scrobble()
    d["lb_name"] = name
    _save_scrobble(d)
    return {"valid": True, "user_name": name}


def _lb_submit(token, track, playing_now):
    """ListenBrainz submit-listeners: playing_now — «сейчас играет», single — прослушивание.
    listened_at — момент начала прослушивания (unix-секунды), у playing_now — текущий."""
    meta = {"artist_name": str(track.get("artist") or ""),
            "track_name": str(track.get("title") or "")}
    if track.get("album"):
        meta["album_name"] = str(track["album"])
    dur = int(track.get("duration") or 0)
    if dur > 0:
        meta["additional_info"] = {"duration_ms": dur * 1000}
    when = int(time.time()) if playing_now else int(track.get("timestamp") or time.time())
    body = {"listen_type": "playing_now" if playing_now else "single",
            "payload": [{"listened_at": when, "track_metadata": meta}]}
    req = urllib.request.Request(LB_API + "/1/submit-listeners",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Authorization": "Token " + token,
                                          "Content-Type": "application/json",
                                          "User-Agent": _UA})
    try:
        with _open_url(req, timeout=15) as r:
            json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:          # например, 401 — токен не принят
        raise RuntimeError("ListenBrainz: " + (e.read().decode("utf-8", "replace")[:200].strip()
                                               or ("HTTP " + str(e.code))))


def _lfm_send(session, track, now_playing):
    """Last.fm track.updateNowPlaying / track.scrobble; timestamp и duration — в секундах."""
    params = {"artist": str(track.get("artist") or ""),
              "track": str(track.get("title") or ""),
              "sk": session.get("key")}
    if track.get("album"):
        params["album"] = str(track["album"])
    dur = int(track.get("duration") or 0)
    if dur > 0:
        params["duration"] = dur
    if now_playing:
        method = "track.updateNowPlaying"
    else:
        method = "track.scrobble"
        params["timestamp"] = int(track.get("timestamp") or time.time())
    _lfm_request(method, params, signed=True, post=True)


def scrobble_status():
    """Кто подключён к скробблингу: Last.fm (есть сессия) и ListenBrainz (задан токен)."""
    d = _load_scrobble()
    lfm = d.get("lfm") if isinstance(d.get("lfm"), dict) else {}
    return {
        "lfm": bool(lfm.get("key")),
        "lfm_name": str(lfm.get("name") or ""),
        "lb": bool(_lb_token()),
        "lb_name": str(d.get("lb_name") or ""),
        "login": _lfm["login"],
    }


def scrobble_send(track, now_playing=False):
    """Отправить прослушивание во все настроенные сервисы: now_playing — «сейчас играет»
    (Last.fm updateNowPlaying / ListenBrainz playing_now), иначе завершённое прослушивание.
    Ничего не настроено — {enabled: false}, без сети. Ошибка конкретного сервиса —
    в его поле ответа, остальные шлются дальше."""
    if not isinstance(track, dict):
        return {"enabled": False}
    d = _load_scrobble()
    lfm = d.get("lfm") if isinstance(d.get("lfm"), dict) else {}
    token = _lb_token()
    if not lfm.get("key") and not token:
        return {"enabled": False}
    if not str(track.get("title") or "").strip() or not str(track.get("artist") or "").strip():
        return {"enabled": True, "skipped": "нет артиста или названия"}
    res = {"enabled": True}
    if lfm.get("key"):
        try:
            _lfm_send(lfm, track, now_playing)
            res["lfm"] = "ok"
        except Exception as e:  # noqa: BLE001
            res["lfm"] = str(e)
    if token:
        try:
            _lb_submit(token, track, now_playing)
            res["lb"] = "ok"
        except Exception as e:  # noqa: BLE001
            res["lb"] = str(e)
    return res


# ---------- оффлайн-скачивания: треки на диск, играются без интернета ----------

DL_DIR = CONFIG_DIR / "downloads"
DL_FILE = CONFIG_DIR / "downloads.json"
_DL: dict = {}                 # ключ трека (как _cache_key) → {title, artist, album, duration, file, size, ts}
_DL_LOCK = threading.Lock()
_DL_QUEUE: list = []           # треки в очереди на скачивание
_DL_ACTIVE: dict = {}          # сейчас качается ({}, если ничего)
_DL_ERRORS: dict = {}          # ключ → текст последней ошибки (для интерфейса)
_DL_THREAD = None
_DL_RUNNING = False            # под _DL_LOCK: поток-скачиватель работает (надёжнее is_alive при выходе потока)


def _load_downloads():
    global _DL
    try:
        data = json.loads(DL_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    _DL = {}
    if isinstance(data, dict):
        for k, v in data.items():
            # запись без файла на диске (удалили вручную) — молча выбрасываем
            if isinstance(v, dict) and v.get("file") and (DL_DIR / os.path.basename(v["file"])).is_file():
                _DL[k] = v


def _save_downloads():
    try:
        _save_atomic(DL_FILE, _DL, indent=None)
    except Exception:
        pass


def dl_state():
    """Манифест + очередь + активное + ошибки — одним ответом для интерфейса."""
    with _DL_LOCK:
        return {
            "items": sorted(_DL.values(), key=lambda v: -(v.get("ts") or 0)),
            "active": dict(_DL_ACTIVE),
            "queued": [dict(q) for q in _DL_QUEUE],
            "errors": dict(_DL_ERRORS),
        }


def dl_enqueue(tracks):
    """Поставить треки в очередь на скачивание. Повторы и не-http ссылки пропускаются.
    Возвращает число добавленных."""
    added = 0
    with _DL_LOCK:
        for t in tracks or []:
            if not isinstance(t, dict):
                continue
            url = t.get("url") or ""
            if not _http_url(url):
                continue
            key = _cache_key(url)
            if key in _DL or _DL_ACTIVE.get("key") == key or any(q.get("key") == key for q in _DL_QUEUE):
                continue
            _DL_QUEUE.append({"key": key, "url": url,
                              "title": t.get("title") or "", "artist": t.get("artist") or "",
                              "duration": t.get("duration")})
            added += 1
    if added:
        _dl_thread_start()
    return added


def dl_delete(key):
    """Убрать трек с диска и из манифеста; из очереди — если ещё не скачался."""
    with _DL_LOCK:
        ent = _DL.pop(key, None)
        _DL_ERRORS.pop(key, None)
        _DL_QUEUE[:] = [q for q in _DL_QUEUE if q.get("key") != key]
    if ent:
        try:
            (DL_DIR / os.path.basename(ent.get("file") or "")).unlink()
        except Exception:
            pass
        _save_downloads()
    return bool(ent)


def _dl_thread_start():
    global _DL_THREAD, _DL_RUNNING
    with _DL_LOCK:
        if _DL_RUNNING:
            return
        _DL_RUNNING = True
        _DL_THREAD = threading.Thread(target=_dl_worker, daemon=True)
        _DL_THREAD.start()


def _dl_worker():
    """Один поток качает очередь последовательно — не душим yt-dlp пачкой процессов."""
    global _DL_ACTIVE, _DL_RUNNING
    while True:
        with _DL_LOCK:
            if not _DL_QUEUE:
                _DL_ACTIVE = {}
                _DL_RUNNING = False
                return
            _DL_ACTIVE = _DL_QUEUE.pop(0)
        job = _DL_ACTIVE
        try:
            _dl_download(job)
        except Exception as e:  # noqa: BLE001
            with _DL_LOCK:
                _DL_ERRORS[job.get("key")] = str(e)[:200]
        finally:
            with _DL_LOCK:
                _DL_ACTIVE = {}


def _dl_download(job):
    """Один трек через yt-dlp в DL_DIR (m4a, лучшее качество); успех → запись в манифест."""
    key = job.get("key")
    DL_DIR.mkdir(parents=True, exist_ok=True)
    res = ytdlp(["-f", "bestaudio/best", "-x", "--audio-format", "m4a", "--audio-quality", "0",
                 "--no-playlist", "-o", str(DL_DIR / "%(id)s.%(ext)s"),
                 "--print", "after_move:filepath", job.get("url") or ""], timeout=900)
    path = None
    for line in reversed((res.stdout or "").strip().splitlines()):
        line = line.strip()
        if line.endswith(".m4a") and os.path.exists(line):   # путь yt-dlp; свежий файл — не чужой при гонках
            path = line
            break
    if not path:
        tail = (res.stderr or "").strip().splitlines()
        with _DL_LOCK:
            _DL_ERRORS[key] = (tail[-1].strip() if tail else "yt-dlp не скачал трек")[:200]
        return
    meta = _read_tags(Path(path))
    with _DL_LOCK:
        _DL[key] = {
            "key": key,
            "title": (job.get("title") or meta.get("title") or "").strip(),
            "artist": (job.get("artist") or meta.get("artist") or "").strip(),
            "album": meta.get("album") or "",
            "duration": job.get("duration") or meta.get("duration"),
            "file": os.path.basename(path),
            "size": os.path.getsize(path),
            "ts": int(time.time()),
        }
        _DL_ERRORS.pop(key, None)
    _save_downloads()


# ---------- мультисервисная волна: лайки → похожие треки на всех площадках ----------
_UA = "Mozilla/5.0 (X11; Linux x86_64) Firefox/143.0"
_sc_cid = {"id": None}


def sc_client_id():
    """client_id SoundCloud из кэша yt-dlp, иначе вытаскиваем со страницы."""
    if _sc_cid["id"]:
        return _sc_cid["id"]
    try:
        p = Path.home() / ".cache/yt-dlp/soundcloud/client_id.json"
        _sc_cid["id"] = json.loads(p.read_text()).get("data")
    except Exception:
        pass
    if not _sc_cid["id"]:
        try:
            req = urllib.request.Request("https://soundcloud.com/", headers={"User-Agent": _UA})
            with _open_url(req, timeout=20) as r:
                html = r.read().decode("utf-8", "ignore")
            for src in reversed(re.findall(r'<script[^>]+src="([^"]+)"', html)):
                req = urllib.request.Request(src, headers={"User-Agent": _UA})
                with _open_url(req, timeout=20) as r:
                    js = r.read().decode("utf-8", "ignore")
                m = re.search(r'client_id\s*:\s*"([0-9a-zA-Z]{32})"', js)
                if m:
                    _sc_cid["id"] = m.group(1)
                    break
        except Exception:
            pass
    return _sc_cid["id"]


def _sc_get(path):
    url = path if path.startswith("http") else "https://api-v2.soundcloud.com" + path
    req = urllib.request.Request(url, headers={"User-Agent": _UA})
    with _open_url(req, timeout=20) as r:
        return json.load(r)


def _sc_track(it):
    dur = int((it.get("duration") or 0) / 1000)
    thumb = it.get("artwork_url") or ""
    if thumb:
        thumb = re.sub(r"t\d+x\d+", "t300x300", thumb)
    return {
        "id": str(it["id"]),
        "title": it.get("title"),
        "artist": (it.get("user") or {}).get("username") or "",
        "duration": dur,
        "durText": fmt_dur(dur),
        "url": it.get("permalink_url"),
        "thumb": thumb or None,
        "type": "sc",
    }


def sc_related(track_id, limit=12):
    """Похожие треки SoundCloud (api-v2 related)."""
    cid = sc_client_id()
    if not cid:
        return []
    try:
        data = _sc_get(f"/tracks/{track_id}/related?client_id={cid}&limit={limit}")
    except Exception:
        return []
    return [_sc_track(it) for it in data.get("collection", [])
            if it.get("kind") == "track" and it.get("id")]


def ym_similar(track_id, limit=12):
    """Похожие треки Яндекс Музыки."""
    c = ym_client()
    if c is None or not c.token:
        return []
    try:
        sim = c.tracks_similar(track_id)
    except Exception:
        return []
    out = []
    for t in (getattr(sim, "similar_tracks", None) or [])[:limit]:
        albums = getattr(t, "albums", None) or []
        out.append({
            "id": str(t.id),
            "album": str(albums[0].id) if albums else "",
            "title": t.title,
            "artist": ", ".join(a.name for a in (getattr(t, "artists", None) or [])),
            "duration": (getattr(t, "duration_ms", 0) or 0) // 1000,
            "durText": fmt_dur((getattr(t, "duration_ms", 0) or 0) // 1000),
            "thumb": t.get_cover_url("200x200"),
            "type": "ym",
        })
    return out


_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


def _seed_ids(likes, type_, rx=None, limit=3):
    """ID seed-треков заданной площадки; свежие лайки (большой likedAt) в приоритете."""
    rows = [t for t in likes if isinstance(t, dict) and t.get("type") == type_ and t.get("id")]
    if rx:
        rows = [t for t in rows if rx.match(str(t.get("id") or ""))]
    rows.sort(key=lambda t: -(t.get("likedAt") or 0))
    return [str(t["id"]) for t in rows[:limit]]


def build_wave(cap=50, seeds=None):
    """Волна из лайков по всем доступным площадкам: YT-радио + SC related + Яндекс similar.

    seeds — список конкретных треков для сборки волны (ручной выбор); если задан,
    берём только его, иначе — лайки, отсортированные по свежести (likedAt).
    """
    st = load_settings()
    plats = st.get("wave_platforms", DEFAULT_SETTINGS["wave_platforms"])
    likes = seeds if isinstance(seeds, list) and seeds else load_likes()
    yt_ids = _seed_ids(likes, "yt", _YT_ID_RE)
    sc_ids = _seed_ids(likes, "sc")
    ym_ids = _seed_ids(likes, "ym")
    results = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = []
        if plats.get("yt"):
            for vid in yt_ids:
                futs.append(ex.submit(radio_from_seeds, [vid], 10, 30))
        if plats.get("sc"):
            for sid in sc_ids:
                futs.append(ex.submit(sc_related, sid))
        if plats.get("ym"):
            for mid in ym_ids:
                futs.append(ex.submit(ym_similar, mid))
        for f in futs:
            try:
                results.extend(f.result() or [])
            except Exception:
                pass
    out = dedupe_wave(results)
    random.shuffle(out)
    out = _spread_artists(out, per_artist=2)
    return filter_versions(out)[:cap]


def _spread_artists(tracks, per_artist=2):
    """Разбавление волны: не больше per_artist треков одного артиста подряд/всего."""
    counts, out = {}, []
    for t in tracks:
        a = _ns(str(t.get("artist") or "").split(",")[0])
        if a and counts.get(a, 0) >= per_artist:
            continue
        if a:
            counts[a] = counts.get(a, 0) + 1
        out.append(t)
    return out


_WAVE_NOISE = {"official", "video", "music", "audio", "track", "version", "hd", "hq", "lyric",
               "lyrics", "visualizer", "explicit", "clean", "remaster", "remastered", "mv",
               "4k", "1080p", "prod", "produced", "ft", "feat", "the", "a", "an", "of", "in", "on", "with"}


def _wave_keys(t):
    """Два ключа трека: точный и «мягкий» (без шума типа official video).

    Нужны, чтобы одна и та же песня не попадала в волну дважды — даже если пришла
    с другой площадки и называется чуть по-разному.
    """
    artist = _ns(str(t.get("artist") or "").split(",")[0].split("&")[0])
    raw = unicodedata.normalize("NFKC", str(t.get("title") or "")).lower()
    raw = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", raw)
    parts = re.split(r"\s+[-–—:]\s+", raw, maxsplit=1)
    if len(parts) == 2 and len(parts[0]) <= 40:
        raw = parts[1]
    words = [w for w in re.split(r"[^0-9a-zа-яё]+", raw) if w]
    loose = " ".join(w for w in words if w not in _WAVE_NOISE)[:60]
    return (artist + "|" + _ns(t.get("title")), artist + "|" + _ns(loose))


def dedupe_wave(tracks, liked_ids=None, liked_keys=None):
    """Убирает лайкнутые треки и повторы внутри списка."""
    if liked_ids is None:
        likes = load_likes()
        liked_ids = {(t.get("type"), str(t.get("id"))) for t in likes}
        liked_keys = set()
        for t in likes:
            liked_keys.update(_wave_keys(t))
    seen, out = set(), []
    for t in tracks:
        if not t.get("id"):
            continue
        if (t.get("type"), str(t.get("id"))) in liked_ids:
            continue
        ks = _wave_keys(t)
        if any(k in liked_keys for k in ks) or any(k in seen for k in ks):
            continue
        seen.update(ks)
        out.append(t)
    return out


def wave_more(track_id, type_="yt", cap=25):
    """Добавка к волне: похожее на конкретный трек его же площадки."""
    try:
        if type_ == "sc":
            res = sc_related(track_id)
        elif type_ == "ym":
            res = ym_similar(track_id)
        elif _YT_ID_RE.match(track_id or ""):
            res = radio_from_seeds([track_id], 12, cap)
        else:
            res = []
    except Exception:
        res = []
    return filter_versions(dedupe_wave(res))[:cap]


# ---------- лирика ----------
LYRICS_FILE = CONFIG_DIR / "lyrics.json"
_LYRICS_STORE: dict = {}
_lyrics_loaded = False


def _lyrics_store():
    global _lyrics_loaded, _LYRICS_STORE
    if not _lyrics_loaded:
        d = _load(LYRICS_FILE)
        _LYRICS_STORE = d if isinstance(d, dict) else {}
        _lyrics_loaded = True
    return _LYRICS_STORE


def _lrclib(title, artist, duration):
    """Лирика с lrclib.net: сначала синхронизированный текст, иначе обычный."""
    params = urllib.parse.urlencode({
        "track_name": title, "artist_name": artist, "duration": int(duration or 0),
    })
    req = urllib.request.Request("https://lrclib.net/api/get?" + params, headers={"User-Agent": _UA})
    with _open_url(req, timeout=8) as r:
        d = json.loads(r.read().decode("utf-8"))
    synced = str(d.get("syncedLyrics") or "")
    plain = str(d.get("plainLyrics") or "")
    if synced:
        return {"synced": synced, "plain": ""}
    if plain:
        return {"synced": "", "plain": plain}
    return None


def get_lyrics(track):
    """Текст трека: Яндекс Музыка (нужен токен) → lrclib.net. Кэш в lyrics.json,
    включая «не найдено», чтобы не долбить lrclib лишний раз."""
    if not isinstance(track, dict):
        return None
    ttype = str(track.get("type") or "")
    tid = str(track.get("id") or "")
    title = str(track.get("title") or track.get("name") or "")
    if not tid and not title:
        return None
    key = f"{ttype}:{tid}" if tid else f"local:{title}"
    store = _lyrics_store()
    if key in store:
        return store[key] or None
    res = None
    try:
        if ttype == "ym" and tid:
            c = ym_client()
            if c is not None and c.token:
                for fmt in ("LRC", "TEXT"):
                    try:
                        tl = c.tracks_lyrics(tid, format_=fmt)
                        if tl is not None and getattr(tl, "download_url", None):
                            text = tl.fetch_lyrics()
                            if text and text.strip():
                                res = {"synced": text if fmt == "LRC" else "",
                                       "plain": "" if fmt == "LRC" else text}
                                break
                    except Exception:
                        continue
        if res is None:
            res = _lrclib(title, str(track.get("artist") or ""), track.get("duration"))
    except Exception:
        res = None
    store[key] = res
    try:
        _save(LYRICS_FILE, store)
    except Exception:
        pass
    return res


# ---------- исполнители, альбомы, избранное ----------
FAVORITES_FILE = CONFIG_DIR / "favorites.json"
ARTIST_CACHE: dict = {}
ALBUM_CACHE: dict = {}
_MATCH_MIN = 55                      # порог совпадения имени, ниже — не считаем тем же артистом


def load_favorites():
    d = _load(FAVORITES_FILE)
    return [f for f in d if isinstance(f, dict) and f.get("kind") and f.get("key")] if isinstance(d, list) else []


def save_favorites(data):
    _save(FAVORITES_FILE, data)


def toggle_favorite(item):
    """Добавляет/убирает исполнителя или альбом из избранного. Возвращает весь список."""
    kind = str(item.get("kind") or "")
    key = str(item.get("key") or "").strip()
    with _DATA_LOCK:                # read-modify-write под локом
        favs = load_favorites()
        if kind not in ("artist", "album") or not key:
            return favs
        pos = next((i for i, f in enumerate(favs) if f.get("kind") == kind and str(f.get("key")) == key), None)
        if pos is not None:
            favs.pop(pos)
        else:
            favs.insert(0, {
                "kind": kind,
                "key": key,
                "name": str(item.get("name") or "")[:120],
                "cover": item.get("cover") or "",
                "sub": str(item.get("sub") or "")[:80],
            })
        save_favorites(favs)
        return favs


def _ns(s):
    """Нормализация имени: нижний регистр, только буквы/цифры (включая кириллицу)."""
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    return re.sub(r"[^0-9a-zа-яё]+", "", s)


def _name_score(a, b):
    """Насколько два имени — один и тот же артист: 0..100."""
    na, nb = _ns(a), _ns(b)
    if not na or not nb:
        return 0
    if na == nb:
        return 100
    if na in nb or nb in na:
        return max(0, 90 - abs(len(na) - len(nb)))
    wa = {w for w in re.split(r"[^0-9a-zа-яё]+", str(a or "").lower()) if w}
    wb = {w for w in re.split(r"[^0-9a-zа-яё]+", str(b or "").lower()) if w}
    inter = wa & wb
    return int(60 * len(inter) / min(len(wa), len(wb))) if inter else 0


def _try(fn, default=None):
    try:
        r = fn()
        return default if r is None else r
    except Exception:
        return default


def ym_find_artist(name, ym_id=None):
    """Ищем исполнителя в Яндексе: по готовому id или по совпадению имени."""
    c = ym_client()
    if c is None or not c.token:
        return None
    if ym_id and str(ym_id).isdigit():
        got = _try(lambda: c.artists([ym_id]))
        if got:
            return got[0]
    if not name:
        return None
    res = _try(lambda: c.search(name, type_="artist"))
    arts = (res.artists.results if res and res.artists else []) or []
    best, bs = None, 0
    for x in arts:
        s = _name_score(getattr(x, "name", None), name)
        if s > bs:
            best, bs = x, s
    return best if bs >= _MATCH_MIN else None


def new_releases(months=6, cap=20):
    """Новинки от избранных артистов: direct-альбомы Яндекса, свежие сверху.

    months — за сколько месяцев отбирать; артисты ищутся по ym:id из избранного
    или по имени. Без токена Яндекса (или без пакета yandex-music) — пустой список.
    """
    c = ym_client()
    if c is None or not c.token:
        return []
    favs = [f for f in load_favorites() if f.get("kind") == "artist"][:10]
    if not favs:
        return []
    try:
        months = max(1, int(months))
    except (TypeError, ValueError):
        months = 6
    cutoff = time.time() - months * 30 * 86400
    out, seen = [], set()
    for f in favs:
        key = str(f.get("key") or "")
        ym_id = key[3:] if key.startswith("ym:") else None
        a = _try(lambda f=f, ym_id=ym_id: ym_find_artist(f.get("name") or "", ym_id))
        if not a:
            continue
        page = _try(lambda aid=getattr(a, "id", None): c.artists_direct_albums(aid, page_size=24, sort_by="year") if aid else None)
        for al in (getattr(page, "albums", None) or []):
            aid = str(getattr(al, "id", "") or "")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            rd = str(getattr(al, "release_date", "") or "")
            m = re.match(r"^(\d{4})-(\d{2})", rd)
            year = int(getattr(al, "year", 0) or 0) or (int(m.group(1)) if m else 0)
            if m:
                ts = time.mktime(time.strptime(rd[:7] + "-01", "%Y-%m-%d"))
            elif year:
                ts = time.mktime(time.strptime(f"{year}-07-01", "%Y-%m-%d"))
            else:
                ts = 0
            if ts and ts < cutoff:
                continue
            cover = ""
            try:
                cover = al.get_cover_url("100x100") or ""
            except Exception:
                cover = getattr(al, "cover_uri", None) or ""
            out.append({
                "id": aid,
                "title": str(getattr(al, "title", "") or ""),
                "artist": str(f.get("name") or ""),
                "year": year,
                "ts": ts,
                "cover": cover,
                "type": "ym",
            })
    out = filter_versions(out)       # фильтр версий — те же правила, что у поиска
    out.sort(key=lambda x: -x["ts"])
    return out[:cap]


def _yt_flat(query, limit=25):
    now = time.time()
    key = ("flat", limit, query)
    hit = SEARCH_CACHE.get(key)
    if hit and now - hit[0] < CACHE_TTL:
        return hit[1]
    res = ytdlp(["--flat-playlist", "-J", f"ytsearch{limit}:{query}"], timeout=75)
    out = []
    if res.returncode == 0:
        try:
            out = [e for e in json.loads(res.stdout).get("entries", []) if e.get("id")]
        except Exception:
            out = []
    with _cache_lock:
        SEARCH_CACHE[key] = (now, out)
        _prune_cache(SEARCH_CACHE, CACHE_TTL)   # просрочка не копится в памяти
    return out


def yt_artist(name, limit=40):
    """Топ треков исполнителя на YouTube: находим его канал и берём самое просматриваемое."""
    entries = _yt_flat(name, 60)
    if not entries:
        return None, []
    groups = {}
    for e in entries:
        cid = e.get("channel_id") or e.get("uploader_id") or ""
        g = groups.setdefault(cid, {"name": e.get("channel") or e.get("uploader") or "", "items": []})
        g["items"].append(e)
    best_cid, best_score = None, 0
    for cid, g in groups.items():
        s = _name_score(g["name"], name)
        if s > best_score:
            best_cid, best_score = cid, s
    chan = None
    if best_cid and best_score >= _MATCH_MIN:
        chan = {"id": best_cid, "name": groups[best_cid]["name"]}
        items = groups[best_cid]["items"]
    else:
        items = entries
    items = sorted(items, key=lambda e: -int(e.get("view_count") or 0))
    tracks = [_entry(e) for e in items[:limit] if e.get("id")]
    return chan, tracks


def sc_artist(name, limit=40):
    """Треки исполнителя на SoundCloud: сначала его профиль, иначе поиск по совпадению имени."""
    cid = sc_client_id()
    if not cid:
        return None, []
    q = urllib.parse.quote(name)
    user = None
    try:
        users = _sc_get(f"/search/users?q={q}&client_id={cid}&limit=5").get("collection", [])
        best, bs = None, 0
        for u in users:
            s = _name_score(u.get("username"), name)
            if s > bs:
                best, bs = u, s
        if best and bs >= _MATCH_MIN:
            user = best
    except Exception:
        pass
    if user:
        data = _try(lambda: _sc_get(
            f"/users/{user['id']}/tracks?client_id={cid}&limit=60&track_types=all")) or {}
        items = [it for it in data.get("collection", []) if it.get("kind") == "track" and it.get("id")]
        info = {
            "id": str(user.get("id")),
            "name": user.get("username") or "",
            "avatar": user.get("avatar_url") or "",
            "followers": user.get("followers_count"),
            "tracks": user.get("track_count"),
        }
    else:
        data = _try(lambda: _sc_get(f"/search/tracks?q={q}&client_id={cid}&limit=20")) or {}
        items = [it for it in data.get("collection", [])
                 if it.get("kind") == "track" and it.get("id")
                 and _name_score((it.get("user") or {}).get("username"), name) >= _MATCH_MIN]
        info = None
    items.sort(key=lambda it: -int(it.get("playback_count") or 0))
    seen, out = set(), []
    for it in items:
        if it["id"] in seen:
            continue
        seen.add(it["id"])
        out.append(_sc_track(it))
        if len(out) >= limit:
            break
    return info, out


def _ym_artist_extras(a):
    """Популярные треки, альбомы и похожие исполнителя Яндекса."""
    c = ym_client()
    if c is None:
        return {"popular": [], "albums": [], "similar": []}
    prof = {"popular": [], "albums": [], "similar": []}
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_tr = ex.submit(_try, lambda: c.artists_tracks(a.id, page_size=50))
        f_al = ex.submit(_try, lambda: c.artists_direct_albums(a.id, page_size=24, sort_by="year"))
        f_si = ex.submit(_try, lambda: c.artists_similar(a.id))
        tr, al, si = f_tr.result(), f_al.result(), f_si.result()

    prof["popular"] = filter_versions([_ym_track(t) for t in ((getattr(tr, "tracks", None)) or [])])

    seen, albums = set(), []
    for x in ((getattr(al, "albums", None)) or []):
        k = (_ns(getattr(x, "title", None)), getattr(x, "year", None))
        if k in seen:
            continue
        seen.add(k)
        albums.append({
            "id": str(x.id),
            "title": getattr(x, "title", None),
            "year": getattr(x, "year", None),
            "genre": getattr(x, "genre", None),
            "track_count": getattr(x, "track_count", None),
            "cover": _try(lambda: x.get_cover_url("200x200")),
        })
    prof["albums"] = filter_versions(sorted(albums, key=lambda x: -(x["year"] or 0)))   # новые релизы сверху

    sim = []
    for x in ((getattr(si, "similar_artists", None)) or [])[:10]:
        sim.append({
            "id": str(x.id),
            "name": getattr(x, "name", None),
            "cover": _try(lambda: x.cover.get_url(size="150x150") if x.cover else None),
        })
    prof["similar"] = sim
    return prof


def artist_profile(name, ym_id=None):
    """Профиль исполнителя: Яндекс (треки/альбомы/похожие) + топ с YouTube + SoundCloud."""
    key = (_ns(name), str(ym_id or ""))
    hit = ARTIST_CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]

    prof = {
        "name": name, "cover": None, "genres": [], "ym_id": None,
        "yt_channel": None, "sc_user": None,
        "popular": [], "albums": [], "similar": [], "yt": [], "sc": [],
    }
    a = ym_find_artist(name, ym_id)
    if a:
        prof["ym_id"] = str(a.id)
        prof["name"] = getattr(a, "name", None) or name
        prof["genres"] = (getattr(a, "genres", None) or [])[:4]
        prof["cover"] = _try(lambda: a.cover.get_url(size="300x300") if a.cover else None)

    with ThreadPoolExecutor(max_workers=5) as ex:
        f_ym = ex.submit(_try, lambda: _ym_artist_extras(a)) if a else None
        f_yt = ex.submit(_try, lambda: yt_artist(prof["name"] if a else name))
        f_sc = ex.submit(_try, lambda: sc_artist(name))
        if f_ym:
            prof.update(f_ym.result() or {})
        chan, yt_tracks = f_yt.result() or (None, [])
        prof["yt_channel"], prof["yt"] = chan, filter_versions(yt_tracks)
        sc_user, sc_tracks = f_sc.result() or (None, [])
        prof["sc_user"], prof["sc"] = sc_user, filter_versions(sc_tracks)

    if not prof["cover"] and prof["albums"]:
        prof["cover"] = prof["albums"][0].get("cover")
    # сводный топ: хиты Яндекса, потом уникальное с YouTube и SoundCloud (без повторов одной песни)
    top, seen_top = [], set()
    for group in (prof["popular"], prof["yt"], prof["sc"]):
        for t in group:
            ks = _wave_keys(t)
            if any(k in seen_top for k in ks):
                continue
            seen_top.update(ks)
            top.append(t)
    prof["top"] = top
    prof["key"] = ("ym:" + prof["ym_id"]) if prof["ym_id"] else ("n:" + _ns(prof["name"]))
    with _cache_lock:
        ARTIST_CACHE[key] = (time.time(), prof)
        _prune_cache(ARTIST_CACHE, CACHE_TTL)   # просроченные профили не копятся в памяти
    return prof


def album_info(album_id):
    """Альбом Яндекса вместе с треками."""
    if not album_id or not str(album_id).isdigit():
        return None
    hit = ALBUM_CACHE.get(str(album_id))
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    c = ym_client()
    if c is None or not c.token:
        return None
    al = c.albums_with_tracks(album_id)
    if not al:
        return None
    tracks = []
    for vol in (getattr(al, "volumes", None) or []):
        tracks.extend(_ym_track(t) for t in vol)
    info = {
        "id": str(al.id),
        "title": getattr(al, "title", None),
        "year": getattr(al, "year", None),
        "genre": getattr(al, "genre", None),
        "artist": ", ".join(x.name for x in (getattr(al, "artists", None) or [])),
        "cover": _try(lambda: al.get_cover_url("400x400")),
        "track_count": getattr(al, "track_count", None) or len(tracks),
        "tracks": filter_versions(tracks),
        "type": "album",
        "key": "ym:" + str(al.id),
    }
    with _cache_lock:
        ALBUM_CACHE[str(al.id)] = (time.time(), info)
        _prune_cache(ALBUM_CACHE, CACHE_TTL)    # просроченные альбомы не копятся в памяти
    return info


def import_playlist(url, cap=200):
    """Импорт плейлиста/списка по ссылке: YouTube или SoundCloud."""
    res = ytdlp(["--flat-playlist", "-J", url], timeout=120)
    if res.returncode != 0:
        return []
    data = json.loads(res.stdout)
    if isinstance(data.get("entries"), list):
        entries = data["entries"]
    elif data.get("id") or data.get("url"):
        entries = [data]
    else:
        entries = []
    out = []
    for e in entries:
        if not (e.get("id") or e.get("url")):
            continue
        out.append(_entry(e))
        if len(out) >= cap:
            break
    return out


def playlist_to_m3u(pl):
    """Плейлист → текст M3U. Треки без прямой ссылки (Яндекс, локальные) пропускаются с пометкой."""
    lines = ["#EXTM3U", f"# tune: {pl.get('name', '')}"]
    skipped = 0
    for t in pl.get("tracks", []):
        title = " - ".join(x for x in (t.get("artist"), t.get("title")) if x) or "tune"
        if not t.get("url"):
            skipped += 1
            lines.append(f"# пропущен (нет прямой ссылки): {title}")
            continue
        try:
            dur = int(t.get("duration") or -1)
        except (TypeError, ValueError):
            dur = -1
        lines.append(f"#EXTINF:{dur},{title}")
        lines.append(t["url"])
    if skipped:
        lines.append(f"# всего пропущено: {skipped}")
    return "\n".join(lines) + "\n"


def parse_m3u(text):
    """Текст M3U → список треков: #EXTINF:длительность,исполнитель - название + строка-ссылка."""
    out = []
    pending = {}
    for raw in (text or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.upper().startswith("#EXTINF"):
            body = line.split(":", 1)[1] if ":" in line else ""
            sec, _, title = body.partition(",")
            try:
                sec = int(float(sec))
            except ValueError:
                sec = None
            pending = {"duration": sec if sec and sec > 0 else None, "title": title.strip()}
        elif line.startswith("#"):
            continue
        elif "://" in line:
            title = pending.get("title") or ""
            artist = ""
            if " - " in title:
                artist, title = title.split(" - ", 1)
            out.append({
                "id": _cache_key(line) if "youtube" in line or "youtu.be" in line else line,
                "title": title or line,
                "artist": artist,
                "duration": pending.get("duration"),
                "durText": fmt_dur(pending.get("duration")),
                "url": line,
                "thumb": None,
                "type": "sc" if "soundcloud.com" in line else "yt",
            })
            pending = {}
    return out


def _yt_stream(video_url):
    res = ytdlp(["-g", "-f", "bestaudio[ext=m4a]/bestaudio/best", video_url])
    if res.returncode != 0:
        return None
    lines = res.stdout.strip().splitlines()
    return lines[0] if lines else None


def _cache_key(video_url):
    """Один и тот же трек с разных ссылок (youtube.com / music.youtube.com / с list=) — один ключ."""
    m = re.search(r"(?:v=|/videos/|embed/|youtu\.be/)([A-Za-z0-9_-]{11})", video_url or "")
    return m.group(1) if m else video_url


def _prune_sc_cache(max_age_days=7):
    try:
        now = time.time()
        for f in SC_CACHE_DIR.glob("*"):
            if f.is_file() and now - f.stat().st_mtime > max_age_days * 86400:
                f.unlink()
    except Exception:
        pass


def _sc_resolve(video_url):
    """SoundCloud: прогрессивный формат, иначе HLS-только — качаем в кэш на диск (нужен ffmpeg)."""
    res = ytdlp(["-g", "-f", "bestaudio/best", video_url], timeout=45)
    if res.returncode == 0 and res.stdout.strip():
        cand = res.stdout.strip().splitlines()[0]
        if ".m3u8" not in cand:
            return cand                      # настоящий прогрессивный файл
    # HLS-only: браузер не ест .m3u8 — скачиваем файл и играем локально
    if not shutil.which("ffmpeg"):
        return None                          # без ffmpeg скачка не удалится — не мучаем yt-dlp
    SC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    res = ytdlp(["-x", "--audio-format", "m4a", "--audio-quality", "0", "--no-playlist",
                 "-o", str(SC_CACHE_DIR / "%(id)s.%(ext)s"),
                 "--print", "after_move:filepath", video_url], timeout=180)
    path = None
    for line in reversed(res.stdout.strip().splitlines()):
        line = line.strip()
        if line.endswith(".m4a") and os.path.exists(line):   # путь yt-dlp; на Windows не начинается с /
            path = line
            break
    if not path:
        return None                          # без «самго свежего файла из кэша»: при гонках отдали бы чужой трек
    _prune_sc_cache()
    return "/api/cachefile?f=" + urllib.parse.quote(os.path.basename(path))


def resolve_audio(video_url, title=None, artist=None, refresh=False):
    """Ссылка на аудиопоток. Скачанное оффлайн — играем с диска; иначе кэш ссылок,
    SoundCloud — через файл-кэш; промах — фолбэк-поиск."""
    key = _cache_key(video_url)
    if not refresh:
        with _DL_LOCK:
            ent = _DL.get(key)
        if ent:
            return "/api/downloads/file?f=" + urllib.parse.quote(os.path.basename(ent["file"]))
    now = time.time()
    if not refresh:
        with _cache_lock:
            hit = URL_CACHE.get(key)
        if hit and now - hit[0] < URL_CACHE_TTL:
            return hit[1]
    if "soundcloud.com" in (video_url or ""):
        url = _sc_resolve(video_url)
    else:
        url = _yt_stream(video_url)
        if not url and (title or artist):
            # трек мёртв/заблокирован — ищем живой аналог по названию
            q = " ".join(x for x in (artist, title) if x)
            res = ytdlp(["--flat-playlist", "-J", f"ytsearch1:{q} audio"])
            try:
                entries = json.loads(res.stdout).get("entries", [])
                if entries:
                    url = _yt_stream(entries[0].get("url") or entries[0].get("id"))
            except Exception:
                pass
    if url:
        with _cache_lock:
            URL_CACHE[key] = [now, url]
        _save_url_cache()
    return url


_META_CACHE: dict = {}     # path -> (mtime, size, tags): теги читаем один раз на файл


def _image_mime(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "application/octet-stream"


def _read_tags(p):
    """title/artist/album/duration из тегов файла (mutagen); {} если нет тегов."""
    if MutagenFile is None:
        return {}
    try:
        f = MutagenFile(str(p))
    except Exception:
        return {}
    if f is None:
        return {}
    meta = {}
    try:
        length = int(getattr(getattr(f, "info", None), "length", 0) or 0)
        if length > 0:
            meta["duration"] = length
    except Exception:
        pass
    tags = getattr(f, "tags", None)
    if not tags:
        return meta
    # имена тегов разные у форматов: ID3-кадры (TIT2), Vorbis (title), MP4-атомы (\xa9nam)
    low = {}
    try:
        for k, v in tags.items():
            low.setdefault(str(k).lower().replace("\xa9", ""), v)
    except Exception:
        return meta

    def first(v):
        if isinstance(v, (list, tuple)):
            v = v[0] if v else None
        return str(v).strip() if v is not None else ""

    for field, names in (
        ("title", ("tit2", "title", "nam")),
        ("artist", ("tpe1", "artist", "art")),
        ("album", ("talb", "album", "alb")),
    ):
        for n in names:
            v = first(low.get(n))
            if v:
                meta[field] = v
                break
    return meta


def _audio_tags(p):
    """Теги файла с кэшем по (mtime, size): не перечитываем неизменившиеся файлы."""
    try:
        st = p.stat()
        hit = _META_CACHE.get(str(p))
        if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
            return hit[2]
        tags = _read_tags(p)
        if _embedded_cover(p):                       # есть обложка — отдаём её по /api/cover
            tags["cover"] = "/api/cover?p=" + urllib.parse.quote(str(p))
        _META_CACHE[str(p)] = (st.st_mtime, st.st_size, tags)
        return tags
    except Exception:
        return {}


def _embedded_cover(p):
    """Встроенная обложка файла: (mime, bytes) или None. MP3/FLAC — .pictures, MP4 — тег covr."""
    if MutagenFile is None:
        return None
    try:
        f = MutagenFile(str(p))
        if f is None:
            return None
        pics = list(getattr(f, "pictures", None) or [])     # FLAC/Ogg
        if not pics:
            tags = getattr(f, "tags", None) or {}
            try:
                items = list(tags.items())
            except Exception:
                items = []
            for k, v in items:
                kl = str(k).lower()
                if kl.startswith("apic"):                   # ID3 (MP3): ключ «APIC:…», значение — кадр
                    pics = [v]
                    break
                if kl == "covr":                            # MP4 (m4a)
                    pics = list(v or [])
                    break
        for pic in pics:
            data = getattr(pic, "data", None) or getattr(pic, "image_data", None)
            if data:
                return _image_mime(bytes(data)), bytes(data)
    except Exception:
        pass
    return None


def local_tracks():
    out = []
    if MUSIC_DIR.exists():
        for p in sorted(MUSIC_DIR.rglob("*")):
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
                meta = _audio_tags(p)
                out.append({
                    "path": str(p),
                    "name": meta.get("title") or p.stem,
                    "title": meta.get("title") or p.stem,
                    "artist": meta.get("artist") or "",
                    "album": meta.get("album") or "",
                    "duration": meta.get("duration"),
                    "durText": fmt_dur(meta.get("duration")),
                    "cover": meta.get("cover") or "",
                    "type": "local",
                })
    return filter_versions(out)


def safe_local_path(raw):
    p = Path(raw).resolve()
    root = MUSIC_DIR.resolve()
    if root not in p.parents and p != root:
        return None
    return p if p.is_file() else None


def _http_url(u):
    """Принимем от пользователя только http/https-ссылки: yt-dlp умеет много протоколов
    (в т.ч. локальные файлы), а сервер может слушать 0.0.0.0 — чужие протоколы в запросах не нужны."""
    try:
        return urllib.parse.urlparse(u).scheme in ("http", "https")
    except ValueError:
        return False


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code, body=b"", ctype="application/json; charset=utf-8", extra=None):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj, ensure_ascii=False).encode("utf-8"))

    def _body(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            n = 0
        if n <= 0:
            return {}
        if n > 16 * 1024 * 1024:              # 16 МБ — заведомо больше любого реального запроса
            raise ValueError("тело запроса слишком большое")
        return json.loads(self.rfile.read(n) or b"{}")

    def do_GET(self):
        u = urllib.parse.urlparse(self.path)
        q = urllib.parse.parse_qs(u.query)
        if u.path in ("/", "/index.html"):
            self._send(200, INDEX_HTML.read_bytes(), "text/html; charset=utf-8")
        elif u.path == "/api/search":
            query = (q.get("q") or [""])[0].strip()
            src = (q.get("src") or ["yt"])[0]
            if not query:
                return self._json(200, [])
            try:
                if src == "ym":
                    res = ym_search(query)
                    if res is None:
                        return self._json(200, {"error": "auth"})
                    return self._json(200, res)
                self._json(200, search_music(query, src=src))
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/ym/status":
            c = ym_client()
            authed = bool(c is not None and c.token)
            acc = ym_account()
            if authed and acc is None:
                acc = _ym_fetch_account(c.token)       # токен сохранился до account — подтянуть имя
                if acc:
                    try:
                        d = json.loads(YM_TOKEN_FILE.read_text(encoding="utf-8")) if YM_TOKEN_FILE.exists() else {}
                        d["account"] = acc
                        YM_TOKEN_FILE.write_text(json.dumps(d), encoding="utf-8")
                    except Exception:
                        pass
            self._json(200, {"authed": authed, "login": _ym["login"], "account": acc})
        elif u.path == "/api/ym/stream":
            self._ym_stream((q.get("id") or [""])[0])
        elif u.path == "/api/scrobble/status":
            self._json(200, scrobble_status())
        elif u.path == "/api/import":
            url = (q.get("url") or [""])[0].strip()
            if url and not _http_url(url):
                return self._json(400, {"error": "нужна ссылка http/https"})
            try:
                self._json(200, import_playlist(url) if url else [])
            except Exception as e:
                self._json(500, {"error": str(e)})

        elif u.path == "/api/radio":
            ids = [i for i in (q.get("ids") or [""])[0].split(",") if i]
            try:
                self._json(200, radio_from_seeds(ids))
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/wave":
            try:
                self._json(200, build_wave())
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/wave/more":
            tid = (q.get("id") or [""])[0]
            ttype = (q.get("type") or ["yt"])[0]
            try:
                self._json(200, wave_more(tid, ttype))
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/top":
            period = (q.get("period") or ["all"])[0]
            try:
                self._json(200, top_plays("week" if period == "week" else "all"))
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/lyrics":
            try:
                res = get_lyrics({
                    "id": (q.get("id") or [""])[0],
                    "type": (q.get("type") or [""])[0],
                    "title": (q.get("title") or [""])[0],
                    "artist": (q.get("artist") or [""])[0],
                    "duration": (q.get("dur") or ["0"])[0],
                })
                self._json(200, res or {})
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/new_releases":
            try:
                self._json(200, new_releases((q.get("months") or ["6"])[0]))
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/artist":
            name = (q.get("name") or [""])[0].strip()
            ym_id = (q.get("id") or [""])[0].strip()
            if not name and not ym_id:
                return self._json(400, {"error": "нет имени исполнителя"})
            try:
                prof = artist_profile(name, ym_id)
                if not prof.get("ym_id") and not prof.get("yt") and not prof.get("sc"):
                    return self._json(200, {"error": "не нашёл такого исполнителя"})
                self._json(200, prof)
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/album":
            aid = (q.get("id") or [""])[0].strip()
            try:
                info = album_info(aid)
                if not info:
                    return self._json(404, {"error": "альбом не найден"})
                self._json(200, info)
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/favorites":
            self._json(200, load_favorites())
        elif u.path == "/api/settings":
            self._json(200, load_settings())
        elif u.path == "/api/player":
            try:
                st = json.loads(PLAYER_FILE.read_text(encoding="utf-8"))
                self._json(200, st if isinstance(st, dict) else {})
            except Exception:
                self._json(200, {})
        elif u.path == "/api/stats":
            sc_files = [f for f in SC_CACHE_DIR.glob("*") if f.is_file()] if SC_CACHE_DIR.exists() else []
            sc_bytes = sum(f.stat().st_size for f in sc_files)
            dl_files = [f for f in DL_DIR.glob("*") if f.is_file()] if DL_DIR.exists() else []
            dl_bytes = sum(f.stat().st_size for f in dl_files)
            with _cache_lock:
                url_cache_n = len(URL_CACHE)
            self._json(200, {
                "history": len(load_history()),
                "likes": len(load_likes()),
                "playlists": len(load_playlists()),
                "cache_files": len(sc_files),
                "cache_mb": round(sc_bytes / 1e6, 1),
                "url_cache": url_cache_n,
                "downloads": len(dl_files),
                "downloads_mb": round(dl_bytes / 1e6, 1),
            })
        elif u.path == "/api/resolve":
            vurl = (q.get("v") or [""])[0]
            if vurl and not _http_url(vurl):
                return self._json(400, {"error": "нужна ссылка http/https"})
            title = (q.get("title") or [""])[0]
            artist = (q.get("artist") or [""])[0]
            refresh = (q.get("refresh") or ["0"])[0] == "1"
            url = resolve_audio(vurl, title=title, artist=artist, refresh=refresh) if vurl else None
            self._json(200, {"url": url} if url else {"error": "не удалось получить поток"})
        elif u.path == "/api/stream":
            self._stream_audio((q.get("v") or [""])[0],
                               (q.get("title") or [""])[0],
                               (q.get("artist") or [""])[0],
                               (q.get("refresh") or ["0"])[0] == "1")
        elif u.path == "/api/warm":
            # префетч: прогреваем кэш следующего трека, не мешая основному потоку
            vurl = (q.get("v") or [""])[0]
            if _http_url(vurl):
                threading.Thread(
                    target=lambda: resolve_audio(
                        vurl,
                        title=(q.get("title") or [""])[0],
                        artist=(q.get("artist") or [""])[0],
                    ),
                    daemon=True,
                ).start()
            self._json(200, {"ok": True})
        elif u.path == "/api/local":
            self._json(200, local_tracks())
        elif u.path == "/api/playlists":
            self._json(200, load_playlists())
        elif u.path == "/api/likes":
            self._json(200, load_likes())
        elif u.path == "/api/history":
            self._json(200, load_history())
        elif u.path == "/api/localfile":
            p = safe_local_path((q.get("p") or [""])[0])
            if not p:
                return self._json(404, {"error": "нет такого файла"})
            self._serve_audio(p)
        elif u.path == "/api/cover":
            p = safe_local_path((q.get("p") or [""])[0])
            if not p:
                return self._json(404, {"error": "нет такого файла"})
            cover = _embedded_cover(p)
            if not cover:
                return self._json(404, {"error": "нет обложки"})
            mime, data = cover
            self._send(200, data, mime, extra={"Cache-Control": "max-age=86400"})
        elif u.path == "/api/playlists/export":
            name = (q.get("name") or [""])[0].strip()
            pl = next((p for p in load_playlists() if p.get("name") == name), None)
            if not pl:
                return self._json(404, {"error": "нет такого плейлиста"})
            body = playlist_to_m3u(pl).encode("utf-8")
            fname = re.sub(r'[\\/:*?"<>|]', "_", name) + ".m3u"
            self._send(200, body, "audio/x-mpegurl; charset=utf-8", extra={
                "Content-Disposition": "attachment; filename*=UTF-8''" + urllib.parse.quote(fname),
            })
        elif u.path == "/api/cachefile":
            name = os.path.basename((q.get("f") or [""])[0])   # basename — защита от ../
            p = (SC_CACHE_DIR / name).resolve()
            if SC_CACHE_DIR.resolve() not in p.parents or not p.is_file():
                return self._json(404, {"error": "нет такого файла"})
            self._serve_audio(p)
        elif u.path == "/api/downloads":
            self._json(200, dl_state())
        elif u.path == "/api/downloads/file":
            name = os.path.basename((q.get("f") or [""])[0])   # basename — защита от ../
            p = (DL_DIR / name).resolve()
            if not DL_DIR.exists() or DL_DIR.resolve() not in p.parents or not p.is_file():
                return self._json(404, {"error": "нет такого файла"})
            self._serve_audio(p)
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        u = urllib.parse.urlparse(self.path)
        try:
            data = self._body()
        except Exception:
            return self._json(400, {"error": "некорректный JSON в теле запроса"})
        if u.path == "/api/playlists/save":
            name = (data.get("name") or "").strip()
            if not name:
                return self._json(400, {"error": "нет имени"})
            tracks = data.get("tracks") or []
            with _DATA_LOCK:        # read-modify-write под локом: одновременные сохранения не затирают друг друга
                pls = load_playlists()
                for i, pl in enumerate(pls):
                    if pl.get("name") == name:
                        pls[i]["tracks"] = tracks
                        break
                else:
                    pls.append({"name": name, "tracks": tracks})
                save_playlists(pls)
            return self._json(200, pls)
        elif u.path == "/api/playlists/delete":
            with _DATA_LOCK:
                pls = [pl for pl in load_playlists() if pl["name"] != data.get("name")]
                save_playlists(pls)
            return self._json(200, pls)
        elif u.path == "/api/import/m3u":
            try:
                self._json(200, parse_m3u(data.get("text") or ""))
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/wave":
            # ручная сборка волны: {"seeds": [трек, …]} — иначе волна из лайков
            seeds = data.get("seeds") if isinstance(data, dict) else None
            try:
                self._json(200, build_wave(seeds=seeds if isinstance(seeds, list) else None))
            except Exception as e:
                self._json(500, {"error": str(e)})
        elif u.path == "/api/player":
            # состояние плеера для восстановления: {queue, qi, time, waveMode}
            if isinstance(data, dict):
                _save(PLAYER_FILE, {
                    "queue": data.get("queue") or [],
                    "qi": int(data.get("qi") or 0),
                    "time": float(data.get("time") or 0),
                    "waveMode": bool(data.get("waveMode")),
                })
            return self._json(200, {"ok": True})
        elif u.path == "/api/ym/login":
            ym_login_start()
            time.sleep(1.5)
            return self._json(200, _ym["login"] or {"state": "pending"})
        elif u.path == "/api/ym/logout":
            ym_logout()
            return self._json(200, {"authed": False, "account": None})
        elif u.path == "/api/scrobble/lfm/login":
            lfm_login_start()      # getToken синхронный — состояние уже установлено
            return self._json(200, _lfm["login"] or {"state": "pending"})
        elif u.path == "/api/scrobble/logout":
            lfm_logout()
            return self._json(200, {"ok": True})
        elif u.path == "/api/scrobble/lb/check":
            return self._json(200, lb_check())
        elif u.path == "/api/scrobble":
            # тело: {title, artist, album?, duration, timestamp?, nowPlaying?}
            t = data if isinstance(data, dict) else {}
            return self._json(200, scrobble_send(t, now_playing=bool(t.get("nowPlaying"))))
        elif u.path == "/api/downloads":
            # тело: один трек {url, title, ...} или список {tracks: [...]} (плейлист)
            d = data if isinstance(data, dict) else {}
            tracks = d.get("tracks") if isinstance(d.get("tracks"), list) else [d]
            return self._json(200, {"ok": True, "queued": dl_enqueue(tracks)})
        elif u.path == "/api/downloads/delete":
            key = (data.get("key") or "").strip() if isinstance(data, dict) else ""
            if not key:
                return self._json(400, {"error": "нет ключа трека"})
            return self._json(200, {"ok": dl_delete(key)})
        elif u.path == "/api/likes/save":
            tracks = data.get("tracks") if isinstance(data, dict) else data
            save_likes(tracks or [])
            return self._json(200, tracks or [])
        elif u.path == "/api/history/add":
            tracks = data.get("tracks") if isinstance(data, dict) else data
            return self._json(200, add_history(tracks or []))
        elif u.path == "/api/settings":
            with _DATA_LOCK:        # read-modify-write настроек под локом
                st = load_settings()
                proxy_changed = False
                lb_changed = False
                if isinstance(data, dict):
                    for k, v in data.items():
                        if k == "wave_platforms" and isinstance(v, dict):
                            st["wave_platforms"] = {**st["wave_platforms"], **v}
                        else:
                            if k == "proxy" and str(v or "").strip() != str(st.get("proxy") or "").strip():
                                proxy_changed = True
                            if k == "lb_token" and str(v or "").strip() != str(st.get("lb_token") or "").strip():
                                lb_changed = True
                            st[k] = v
                save_settings(st)
            if lb_changed:
                d = _load_scrobble()
                if "lb_name" in d:
                    d.pop("lb_name")
                    _save_scrobble(d)    # токен сменился — имя пользователя проверим заново
            if proxy_changed:
                # ссылки потоков привязаны к IP, через который их получили: после смены
                # прокси старые могут давать 403 — сбрасываем кэш, пусть перерезолвятся
                with _cache_lock:
                    URL_CACHE.clear()
                _save_url_cache()
            return self._json(200, st)
        elif u.path == "/api/favorites/toggle":
            return self._json(200, toggle_favorite(data if isinstance(data, dict) else {}))
        elif u.path == "/api/clear/history":
            with _DATA_LOCK:        # тот же файл, что и у add_history — сериализуем
                _save(HISTORY_FILE, [])
            return self._json(200, {"ok": True})
        elif u.path == "/api/clear/cache":
            freed = 0
            if SC_CACHE_DIR.exists():
                for f in SC_CACHE_DIR.glob("*"):
                    if f.is_file():
                        freed += f.stat().st_size
                        f.unlink()
            with _cache_lock:
                URL_CACHE.clear()
            _save_url_cache()
            return self._json(200, {"ok": True, "freed_mb": round(freed / 1e6, 1)})
        else:
            self._json(404, {"error": "not found"})

    def _ym_stream(self, track_id):
        try:
            c = ym_client()
            if c is None:
                return self._json(503, {"error": "пакет yandex-music не установлен"})
            tracks = c.tracks([int(track_id)])
            t = tracks[0] if isinstance(tracks, list) else tracks
            infos = t.get_download_info()
            if not infos:
                return self._json(404, {"error": "для трека нет потоков (проверь подписку)"})
            best = max(infos, key=lambda d: d.bitrate_in_kbps or 0)
            self.send_response(302)
            self.send_header("Location", best.get_direct_link())
            self.send_header("Content-Length", "0")
            self.end_headers()
        except Exception as e:
            try:
                self._json(500, {"error": str(e)})
            except Exception:
                pass

    # /api/stream имеет право стримить только эти домены (и поддомены): ссылку на поток
    # выдаёт yt-dlp, но проверять хост до соединения будем всё равно — защита от SSRF.
    _STREAM_HOSTS = ("googlevideo.com", "scdn.co", "soundcloud.com", "youtube.com")

    def _stream_audio(self, video_url, title, artist, refresh):
        """Звук через бэкенд — браузер играет только с localhost. Нужно при включённом
        прокси: и резолв, и сам поток идут через один прокси-выход (googlevideo привязывает
        ссылки к IP получившего их клиента). Range пробрасываем наверх — перемотка работает."""
        if not _http_url(video_url):
            return self._json(400, {"error": "нужна ссылка http/https"})
        try:
            url = resolve_audio(video_url, title=title or None, artist=artist or None, refresh=refresh)
        except Exception as e:
            return self._json(502, {"error": "резолв не удался: %s" % e})
        if not url:
            return self._json(502, {"error": "не удалось получить поток"})
        if url.startswith("/api/cachefile?f=") or url.startswith("/api/downloads/file?f="):
            # уже скачано (кэш SoundCloud или оффлайн-скачивание) — это локальный файл
            base = SC_CACHE_DIR if url.startswith("/api/cachefile") else DL_DIR
            name = os.path.basename(urllib.parse.unquote(url.split("=", 1)[1]))
            p = (base / name).resolve()
            if base.resolve() not in p.parents or not p.is_file():
                return self._json(404, {"error": "нет такого файла"})
            return self._serve_audio(p)
        host = urllib.parse.urlsplit(url).hostname or ""
        if not any(host == d or host.endswith("." + d) for d in self._STREAM_HOSTS):
            return self._json(403, {"error": "поток с неизвестного хоста"})
        req = urllib.request.Request(url, headers={"User-Agent": _UA})
        rng = self.headers.get("Range")
        if rng:
            req.add_header("Range", rng)               # проброс Range на апстрим — перемотка и 206
        try:
            with _open_url(req, timeout=60) as r:
                if r.status >= 400:                    # просроченная ссылка и т.п. — код клиенту, тело не отдаём
                    return self._json(r.status, {"error": "апстрим вернул %d" % r.status})
                self.send_response(r.status)           # 200 или 206
                self.send_header("Content-Type", r.headers.get("Content-Type") or "audio/mp4")
                self.send_header("Accept-Ranges", "bytes")
                for h in ("Content-Length", "Content-Range"):
                    if r.headers.get(h):
                        self.send_header(h, r.headers[h])
                self.end_headers()
                while True:
                    chunk = r.read(64 * 1024)
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                    except (BrokenPipeError, ConnectionResetError):
                        break                          # клиент сменил трек или закрыл страницу
        except Exception:
            pass                                       # ответ уже мог начаться — просто закрываем соединение

    def _serve_audio(self, p: Path):
        size = p.stat().st_size
        start, end = 0, size - 1
        code = 200
        rng = self.headers.get("Range")
        if rng and rng.startswith("bytes="):
            spec = rng[6:].split(",")[0].strip()    # несколько диапазонов не поддерживаем — берём первый
            try:
                if spec.startswith("-"):             # bytes=-N: последние N байт (бывают у Safari)
                    start = max(0, size - int(spec[1:]))
                    end = size - 1
                    code = 206
                else:
                    a, _, b = spec.partition("-")
                    start = int(a) if a else 0
                    end = int(b) if b else size - 1
                    code = 206
            except ValueError:
                pass
        end = min(end, size - 1)
        if code == 206 and (start > end or start >= size):
            self.send_response(416)                  # Range Not Satisfiable
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        ctype = {
            ".mp3": "audio/mpeg", ".m4a": "audio/mp4", ".flac": "audio/flac",
            ".ogg": "audio/ogg", ".opus": "audio/opus", ".wav": "audio/wav",
            ".aac": "audio/aac", ".webm": "audio/webm", ".mp4": "video/mp4",
        }.get(p.suffix.lower(), "application/octet-stream")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(end - start + 1))
        if code == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        with p.open("rb") as f:
            f.seek(start)
            remaining = end - start + 1
            while remaining > 0:
                chunk = f.read(min(64 * 1024, remaining))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    break
                remaining -= len(chunk)


class Server(ThreadingHTTPServer):
    def handle_error(self, request, client_address):
        if isinstance(sys.exc_info()[1], (BrokenPipeError, ConnectionResetError)):
            return                       # клиент оборвал соединение (обновил страницу, сменил трек) — не ошибка
        super().handle_error(request, client_address)


def _local_ip():
    """IP этой машины в локальной сети (для подсказки при TUNE_HOST=0.0.0.0)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))        # пакет никуда не уходит, только определяется маршрут
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def main():
    _load_url_cache()
    _load_downloads()
    if not Path(YTDLP).exists():
        print(f"tune: yt-dlp не найден — установите (pip install yt-dlp) или скачайте с "
              f"https://github.com/yt-dlp/yt-dlp/releases")
    else:
        age = _ytdlp_install_age()
        if age is not None and age > _YTDLP_MAX_AGE_DAYS:
            print(f"tune: yt-dlp установлен {age} дн. назад — если YouTube/SoundCloud не играет,")
            print("tune: выполните tune update (YouTube и Яндекс регулярно ломают API)")
    if not shutil.which("ffmpeg"):
        print("tune: ffmpeg не найден — HLS-треки SoundCloud (которые браузер не ест) не смогут")
        print("tune: докачиваться в кэш. Установите: Debian/Ubuntu: sudo apt install ffmpeg · "
              "Fedora: sudo dnf install ffmpeg · macOS: brew install ffmpeg")
    srv = Server((HOST, PORT), Handler)
    print(f"tune {__version__}: http://{HOST}:{PORT} (кэш стримов: {len(URL_CACHE)} записей)")
    if HOST in ("0.0.0.0", "::"):
        ip = _local_ip()
        if ip:
            print(f"tune: из локальной сети — http://{ip}:{PORT}")
        else:
            print(f"tune: из локальной сети — http://<ip-этой-машины>:{PORT}")
    srv.serve_forever()


if __name__ == "__main__":
    main()