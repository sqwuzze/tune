"""Тесты tune: волна, совпадение имён, локальные пути, M3U, статистика, обход cachefile,
скробблинг, оффлайн-скачивания.

Запуск: .venv/bin/python -m pytest tests/ -q
Переменные окружения выставляются до импорта tune — он читает их на уровне модуля.
"""
import hashlib
import os
import subprocess
import sys
import json
import socket
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

_MUSIC = Path(tempfile.mkdtemp(prefix="tune-test-music-"))
_CONFIG = Path(tempfile.mkdtemp(prefix="tune-test-config-"))
os.environ["TUNE_MUSIC"] = str(_MUSIC)
os.environ["TUNE_CONFIG"] = str(_CONFIG)

import tune  # noqa: E402


@pytest.fixture(scope="module")
def server():
    """Локальный сервер tune на случайном порту."""
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), tune.Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()


# ---------- волна ----------

def test_wave_keys_exact_and_loose():
    a = tune._wave_keys({"artist": "Band", "title": "Song (Official Video)"})
    b = tune._wave_keys({"artist": "Band", "title": "song"})
    assert a[1] == b[1] == "band|song"        # мягкие ключи совпадают — трек тот же
    assert a[0] != b[0]                       # точные различаются


def test_dedupe_wave_removes_dupes_and_likes():
    tracks = [
        {"id": "1", "type": "yt", "title": "Song", "artist": "A"},
        {"id": "1", "type": "yt", "title": "Song", "artist": "A"},                        # точный дубль
        {"id": "2", "type": "sc", "title": "Song (Official Video)", "artist": "A"},       # дубль по мягкому ключу
        {"id": "3", "type": "ym", "title": "Other", "artist": "B"},
        {"id": "4", "type": "yt", "title": "Liked One", "artist": "A"},
    ]
    out = tune.dedupe_wave(tracks, liked_ids={("yt", "4")}, liked_keys=set())
    assert [t["id"] for t in out] == ["1", "3"]


def test_dedupe_wave_by_liked_keys():
    liked = {"artist": "A", "title": "Song"}
    tracks = [
        {"id": "1", "type": "yt", "title": "Song (Official Video)", "artist": "A"},
        {"id": "3", "type": "ym", "title": "Other", "artist": "B"},
    ]
    out = tune.dedupe_wave(tracks, liked_ids=set(), liked_keys=set(tune._wave_keys(liked)))
    assert [t["id"] for t in out] == ["3"]


def test_seed_ids_freshness():
    likes = [
        {"id": "old", "type": "yt", "likedAt": 1},
        {"id": "new", "type": "yt", "likedAt": 5},
        {"id": "sc", "type": "sc", "likedAt": 9},
    ]
    assert tune._seed_ids(likes, "yt") == ["new", "old"]     # свежие первыми
    assert tune._seed_ids(likes, "sc") == ["sc"]


def test_spread_artists_cap():
    tracks = [{"artist": "A", "title": str(i)} for i in range(4)] + [{"artist": "B", "title": "x"}]
    out = tune._spread_artists(tracks, per_artist=2)
    assert len(out) == 3
    assert sum(1 for t in out if t["artist"] == "A") == 2


# ---------- совпадение имён ----------

def test_name_score():
    assert tune._name_score("Radiohead", "Radiohead") == 100
    assert tune._name_score("Radio Head", "radiohead") == 100      # нормализация
    assert tune._name_score("The Beatles", "Beatles") >= 80       # вхождение
    assert tune._name_score("Radiohead", "Thom Yorke") == 0
    assert tune._name_score("", "x") == 0


# ---------- локальные файлы ----------

def test_safe_local_path():
    inside = _MUSIC / "inside.mp3"
    inside.write_bytes(b"x")
    assert tune.safe_local_path(str(inside)) == inside
    assert tune.safe_local_path("/etc/passwd") is None                       # вне музыки
    assert tune.safe_local_path(str(_MUSIC / ".." / ".." / "etc" / "passwd")) is None   # обход
    assert tune.safe_local_path(str(_MUSIC / "missing.mp3")) is None         # нет файла


def test_cachefile_traversal(server):
    tune.SC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    good = tune.SC_CACHE_DIR / "good.mp3"
    good.write_bytes(b"fake audio")
    secret = _CONFIG / "secret.txt"
    secret.write_text("секрет")

    r = urllib.request.urlopen(server + "/api/cachefile?f=" + urllib.parse.quote(str(good)), timeout=5)
    assert r.status == 200 and r.read() == b"fake audio"

    # ../../ в запросе → basename остаётся «secret.txt» → в кэше такого нет → 404
    req = urllib.request.Request(server + "/api/cachefile?f=" + urllib.parse.quote("../../secret.txt"))
    try:
        urllib.request.urlopen(req, timeout=5)
        assert False, "обход cachefile сработал!"
    except urllib.error.HTTPError as e:
        assert e.code == 404


def test_cachefile_range_requests(server):
    tune.SC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    (tune.SC_CACHE_DIR / "range.mp3").write_bytes(b"0123456789")

    def get(rng):
        req = urllib.request.Request(server + "/api/cachefile?f=range.mp3", headers={"Range": rng})
        return urllib.request.urlopen(req, timeout=5)

    r = get("bytes=2-5")
    assert r.status == 206 and r.read() == b"2345"
    r = get("bytes=-4")                       # suffix-range: последние 4 байта
    assert r.status == 206 and r.read() == b"6789"
    try:
        get("bytes=99-100")                   # за пределами файла → 416, а не отрицательный Content-Length
        assert False, "ожидался 416"
    except urllib.error.HTTPError as e:
        assert e.code == 416


# ---------- M3U ----------

def test_m3u_roundtrip():
    pl = {"name": "тест", "tracks": [
        {"artist": "A", "title": "B", "duration": 42, "url": "https://soundcloud.com/a/b", "type": "sc"},
        {"title": "No URL", "type": "ym"},
    ]}
    text = tune.playlist_to_m3u(pl)
    assert "#EXTM3U" in text
    assert "#EXTINF:42,A - B" in text
    assert "https://soundcloud.com/a/b" in text
    assert "пропущен" in text                              # трек без ссылки помечен
    parsed = tune.parse_m3u(text)
    assert len(parsed) == 1
    assert parsed[0]["url"] == "https://soundcloud.com/a/b"
    assert parsed[0]["duration"] == 42
    assert parsed[0]["durText"] == "0:42"
    assert parsed[0]["title"] == "B" and parsed[0]["artist"] == "A"
    assert parsed[0]["type"] == "sc"


def test_parse_m3u_ignores_comments_and_blanks():
    text = "#EXTM3U\n# коммент\n\n#EXTINF:-1,x\nhttps://soundcloud.com/x/y\n"
    parsed = tune.parse_m3u(text)
    assert len(parsed) == 1 and parsed[0]["duration"] is None


# ---------- статистика ----------

def test_history_no_cross_platform_id_collision():
    """Числовые id SoundCloud и Яндекса могут совпадать — история не должна их схлопывать."""
    tune.add_history([{"id": "12345678", "type": "ym", "title": "YM track"}])
    tune.add_history([{"id": "12345678", "type": "sc", "title": "SC track"}])
    h = tune.load_history()
    assert len(h) == 2
    assert {t["title"] for t in h} == {"YM track", "SC track"}


def test_plays_stats():
    tune.bump_plays([{"id": "stats1", "type": "yt", "title": "St", "artist": "AAA", "url": "u"}])
    tune.bump_plays([{"id": "stats1", "type": "yt", "title": "St", "artist": "AAA", "url": "u"}])
    top = tune.top_plays("all")
    row = next(r for r in top["tracks"] if r["key"] == "yt:stats1")
    assert row["n"] == 2
    assert top["artists"][0]["artist"] == "AAA"
    week = tune.top_plays("week")
    assert any(r["key"] == "yt:stats1" for r in week["tracks"])


def test_version_filter_modes():
    tracks = [{"title": "Plain"}, {"title": "Song (Slowed +)"}]
    assert tune.filter_versions(tracks) == tracks          # режим all — без фильтра
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "versions": "no_mods"})
        out = tune.filter_versions(tracks)
        assert [t["title"] for t in out] == ["Plain"]
        tune.save_settings({**orig, "versions": "only_mods"})
        out = tune.filter_versions(tracks)
        assert [t["title"] for t in out] == ["Song (Slowed +)"]
    finally:
        tune.save_settings(orig)


def test_top_plays_applies_version_filter():
    tune.bump_plays([{"id": "vmod", "type": "yt", "title": "Song (Slowed +)", "artist": "A", "url": "u"}])
    tune.bump_plays([{"id": "vplain", "type": "yt", "title": "Plain", "artist": "A", "url": "u"}])
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "versions": "no_mods"})
        top = tune.top_plays("all")
        keys = {r["key"] for r in top["tracks"]}
        assert "yt:vmod" not in keys and "yt:vplain" in keys
        tune.save_settings({**orig, "versions": "only_mods"})
        top = tune.top_plays("all")
        keys = {r["key"] for r in top["tracks"]}
        assert "yt:vmod" in keys and "yt:vplain" not in keys
    finally:
        tune.save_settings(orig)


def test_lyrics_cache_no_network(monkeypatch):
    calls = []
    monkeypatch.setattr(tune.lyrics, "_lrclib", lambda title, artist, dur: calls.append(title))
    r1 = tune.get_lyrics({"id": "cache1", "type": "yt", "title": "T", "artist": "A"})
    r2 = tune.get_lyrics({"id": "cache1", "type": "yt", "title": "T", "artist": "A"})
    assert r1 is None and r2 is None
    assert len(calls) == 1                              # повторный запрос — из кэша


def test_new_releases_without_token():
    assert tune.new_releases() == []                    # без входа в Яндекс — пустой список


# ---------- Яндекс: вход/выход ----------

def test_ym_logout(server):
    tune.YM_TOKEN_FILE.write_text(json.dumps({"token": "fake", "account": {"login": "u"}}))
    tune._ym["client"] = object()                       # «закэшенный» клиент
    r = json.loads(urllib.request.urlopen(
        urllib.request.Request(server + "/api/ym/logout", method="POST"), timeout=5).read())
    assert r == {"authed": False, "account": None}
    assert not tune.YM_TOKEN_FILE.exists()              # токен стёрт
    assert tune._ym["client"] is None                   # клиент сброшен


def test_ym_account_from_token_file():
    tune.YM_TOKEN_FILE.write_text(json.dumps({"token": "t", "account": {"login": "user1", "name": "User"}}))
    assert tune.ym_account() == {"login": "user1", "name": "User"}
    tune.YM_TOKEN_FILE.unlink()


def test_ym_token_file_private():
    # токен не должен быть читаем посторонними: старые версии писали write_text (644)
    tune.YM_TOKEN_FILE.write_text(json.dumps({"token": "t"}))
    os.chmod(tune.YM_TOKEN_FILE, 0o644)
    assert tune._ym_token_data() is not None                    # чтение работает…
    assert tune.YM_TOKEN_FILE.stat().st_mode & 0o077 == 0       # …и права поджаты до 600
    tune._save_atomic(tune.YM_TOKEN_FILE, {"token": "t2"})      # путь записи при входе
    assert tune.YM_TOKEN_FILE.stat().st_mode & 0o777 == 0o600
    tune.YM_TOKEN_FILE.unlink()


# ---------- валидация запросов ----------

def test_resolve_rejects_non_http_urls(server):
    for bad in ("file:///etc/passwd", "ftp://example.com/x"):
        req = urllib.request.Request(server + "/api/resolve?v=" + urllib.parse.quote(bad))
        try:
            urllib.request.urlopen(req, timeout=5)
            assert False, f"принял ссылку со схемой {bad}"
        except urllib.error.HTTPError as e:
            assert e.code == 400
    req = urllib.request.Request(server + "/api/import?url=" + urllib.parse.quote("file:///etc/passwd"))
    try:
        urllib.request.urlopen(req, timeout=5)
        assert False, "import принял не-http ссылку"
    except urllib.error.HTTPError as e:
        assert e.code == 400


# ---------- прокси (обход для YouTube/SoundCloud) ----------

def _set_proxy(value):
    tune.save_settings({**tune.load_settings(), "proxy": value})


class _BytesHandler(BaseHTTPRequestHandler):
    """Мок-апстрим для /api/stream: известные байты, поддержка Range."""
    payload = bytes(range(256)) * 2          # 512 байт
    seen_ranges = []

    def do_GET(self):
        rng = self.headers.get("Range")
        _BytesHandler.seen_ranges.append(rng)
        if rng and rng.startswith("bytes="):
            a, _, b = rng[6:].partition("-")
            start = int(a) if a else 0
            end = int(b) if b else len(self.payload) - 1
            body = self.payload[start:end + 1]
            self.send_response(206)
            self.send_header("Content-Range", f"bytes {start}-{end}/{len(self.payload)}")
        else:
            body = self.payload
            self.send_response(200)
        self.send_header("Content-Type", "audio/mp4")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def _start_http(handler):
    srv = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def test_ytdlp_cmd_proxy():
    _set_proxy("http://127.0.0.1:10809")
    try:
        cmd = tune._ytdlp_cmd(["-g", "https://youtu.be/x"])
        assert cmd[0] == tune.YTDLP
        assert cmd[1:3] == ["--proxy", "http://127.0.0.1:10809"]
        assert cmd[-1] == "https://youtu.be/x"
    finally:
        _set_proxy("")
    assert "--proxy" not in tune._ytdlp_cmd(["-g", "x"])        # пусто — прокси нет


def test_proxy_setting_roundtrip_and_cache_reset(server):
    def post(patch):
        req = urllib.request.Request(server + "/api/settings", data=json.dumps(patch).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        return json.loads(urllib.request.urlopen(req, timeout=5).read())

    try:
        assert post({"proxy": "socks5://127.0.0.1:10808"})["proxy"] == "socks5://127.0.0.1:10808"
        assert tune.get_proxy() == "socks5://127.0.0.1:10808"
        # смена прокси сбрасывает кэш ссылок: googlevideo привязывает ссылки к IP получившего клиента
        with tune._cache_lock:
            tune.URL_CACHE["testkey"] = [time.time(), "https://x.googlevideo.com/y"]
        post({"proxy": ""})
        with tune._cache_lock:
            assert "testkey" not in tune.URL_CACHE
        # без смены прокси кэш сохраняется
        with tune._cache_lock:
            tune.URL_CACHE["testkey2"] = [time.time(), "https://x.googlevideo.com/z"]
        post({"versions": "all"})
        with tune._cache_lock:
            assert "testkey2" in tune.URL_CACHE
            tune.URL_CACHE.pop("testkey2", None)
    finally:
        _set_proxy("")


def test_socks5_connect_with_auth():
    """Рукопожатие SOCKS5: выбор метода user/pass, под-рукопожатие логин/пароль, CONNECT с доменом."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(1)
    seen = {}

    def serve():
        conn, _ = srv.accept()
        try:
            ver, nmethods = tune._socks5_recv(conn, 2)
            seen["methods"] = tune._socks5_recv(conn, nmethods)
            if b"\x02" in seen["methods"]:
                conn.sendall(b"\x05\x02")                          # выбираем user/pass
                assert tune._socks5_recv(conn, 1) == b"\x01"       # версия под-рукопожатия
                ulen = tune._socks5_recv(conn, 1)[0]
                seen["user"] = tune._socks5_recv(conn, ulen)
                plen = tune._socks5_recv(conn, 1)[0]
                seen["password"] = tune._socks5_recv(conn, plen)
                conn.sendall(b"\x01\x00")                          # авторизация принята
            else:
                conn.sendall(b"\x05\x00")
            ver, cmd, _, atyp = tune._socks5_recv(conn, 4)
            seen["cmd"], seen["atyp"] = cmd, atyp
            dlen = tune._socks5_recv(conn, 1)[0]
            seen["host"] = tune._socks5_recv(conn, dlen)
            hi, lo = tune._socks5_recv(conn, 2)
            seen["port"] = (hi << 8) | lo
            conn.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50")   # OK, bound 127.0.0.1:80
        finally:
            conn.close()

    t = threading.Thread(target=serve, daemon=True)
    t.start()
    s = tune._socks5_connect("127.0.0.1", srv.getsockname()[1], "audio-ec.scdn.co", 443,
                             user="user1", password="pass1", timeout=5)
    s.close()
    t.join(timeout=5)
    srv.close()
    assert seen["methods"] == b"\x00\x02"
    assert seen["user"] == b"user1" and seen["password"] == b"pass1"
    assert seen["cmd"] == 1 and seen["atyp"] == 3                  # CONNECT, домен (DNS резолвит прокси)
    assert seen["host"] == b"audio-ec.scdn.co" and seen["port"] == 443


def _fake_socks5_relay():
    """Фейковый SOCKS5-прокси: после рукопожатия двусторонне ретранслирует в цель. Возвращает порт."""
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", 0))
    srv.listen(5)

    def relay_one(conn):
        try:
            ver, nmethods = tune._socks5_recv(conn, 2)
            tune._socks5_recv(conn, nmethods)
            conn.sendall(b"\x05\x00")                              # без авторизации
            ver, cmd, _, atyp = tune._socks5_recv(conn, 4)
            if atyp == 3:
                dlen = tune._socks5_recv(conn, 1)[0]
                host = tune._socks5_recv(conn, dlen).decode()
            elif atyp == 1:
                host = socket.inet_ntoa(tune._socks5_recv(conn, 4))
            else:
                raise OSError("неподдерживаемый ATYP")
            hi, lo = tune._socks5_recv(conn, 2)
            up = socket.create_connection((host, (hi << 8) | lo), timeout=5)
            conn.sendall(b"\x05\x00\x00\x01\x7f\x00\x00\x01\x00\x50")

            def pump(a, b):
                try:
                    while True:
                        chunk = a.recv(65536)
                        if not chunk:
                            break
                        b.sendall(chunk)
                except OSError:
                    pass
                finally:
                    try:
                        b.shutdown(socket.SHUT_WR)
                    except OSError:
                        pass

            threading.Thread(target=pump, args=(conn, up), daemon=True).start()
            pump(up, conn)
            conn.close()
            up.close()
        except Exception:
            try:
                conn.close()
            except OSError:
                pass

    def run():
        while True:
            try:
                conn, _ = srv.accept()
            except OSError:
                return
            threading.Thread(target=relay_one, args=(conn,), daemon=True).start()

    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def test_open_url_through_socks5_tunnel():
    """Полный путь: настройка прокси → _open_url → SOCKS5-туннель → апстрим."""
    up = _start_http(_BytesHandler)
    socks_port = _fake_socks5_relay()
    _set_proxy(f"socks5://127.0.0.1:{socks_port}")
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{up.server_address[1]}/track")
        with tune._open_url(req, timeout=10) as r:
            assert r.read() == _BytesHandler.payload
    finally:
        _set_proxy("")
        up.shutdown()


def test_stream_range_passthrough(server, monkeypatch):
    """/api/stream: Range пробрасывается на апстрим, 206 и Content-Range ретранслируются."""
    up = _start_http(_BytesHandler)
    _BytesHandler.seen_ranges = []
    monkeypatch.setattr(tune.server, "resolve_audio",
                        lambda *a, **k: f"http://127.0.0.1:{up.server_address[1]}/s.mp4")
    monkeypatch.setattr(tune.Handler, "_STREAM_HOSTS", (*tune.Handler._STREAM_HOSTS, "127.0.0.1"))
    try:
        req = urllib.request.Request(
            server + "/api/stream?v=" + urllib.parse.quote("https://www.youtube.com/watch?v=aaaaaaaaaaa"),
            headers={"Range": "bytes=10-19"})
        with urllib.request.urlopen(req, timeout=10) as r:
            assert r.status == 206
            assert r.read() == _BytesHandler.payload[10:20]
            assert r.headers.get("Content-Range") == f"bytes 10-19/{len(_BytesHandler.payload)}"
        assert _BytesHandler.seen_ranges == ["bytes=10-19"]        # Range дошёл до апстрима
    finally:
        up.shutdown()


def test_stream_full_and_guards(server, monkeypatch):
    """/api/stream: без ссылки — 400; без Range — полный 200; чужой хост — 403 (защита от SSRF)."""
    up = _start_http(_BytesHandler)
    _BytesHandler.seen_ranges = []
    monkeypatch.setattr(tune.server, "resolve_audio",
                        lambda *a, **k: f"http://127.0.0.1:{up.server_address[1]}/s.mp4")
    monkeypatch.setattr(tune.Handler, "_STREAM_HOSTS", (*tune.Handler._STREAM_HOSTS, "127.0.0.1"))
    try:
        try:
            urllib.request.urlopen(server + "/api/stream", timeout=5)
            assert False, "принял стрим без ссылки"
        except urllib.error.HTTPError as e:
            assert e.code == 400
        req = urllib.request.Request(server + "/api/stream?v=" + urllib.parse.quote("https://youtu.be/bbbbbbbbbbb"))
        with urllib.request.urlopen(req, timeout=10) as r:
            assert r.status == 200
            assert r.read() == _BytesHandler.payload
        monkeypatch.setattr(tune.server, "resolve_audio", lambda *a, **k: "http://evil.example.com/x.mp4")
        try:
            urllib.request.urlopen(req, timeout=5)
            assert False, "стримнул с неизвестного хоста"
        except urllib.error.HTTPError as e:
            assert e.code == 403
    finally:
        up.shutdown()


def test_stream_cachefile(server, monkeypatch):
    """/api/stream: если SoundCloud уже скачан в кэш — отдаётся локальный файл."""
    tune.SC_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    f = tune.SC_CACHE_DIR / "test-stream.m4a"
    f.write_bytes(b"abcde")
    monkeypatch.setattr(tune.server, "resolve_audio", lambda *a, **k: "/api/cachefile?f=test-stream.m4a")
    try:
        req = urllib.request.Request(server + "/api/stream?v=" + urllib.parse.quote("https://soundcloud.com/a/b"))
        with urllib.request.urlopen(req, timeout=10) as r:
            assert r.read() == b"abcde"
    finally:
        f.unlink()


# ---------- скробблинг: Last.fm / ListenBrainz (оффлайн) ----------

class _FakeResp:
    """Фейковый ответ _open_url: контекст-менеджер + read()."""
    def __init__(self, data):
        self._b = json.dumps(data).encode("utf-8")

    def read(self):
        return self._b

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def test_lfm_sign_vector():
    """api_sig: параметры в алфавитном порядке (format/api_sig не подписываются) + секрет, md5."""
    params = {"method": "auth.getSession", "api_key": "KEY1", "token": "TOK", "format": "json"}
    sig = "5fc84e9b237d7bf2aa6f6f8b4a2e85ab"     # md5("api_keyKEY1methodauth.getSessiontokenTOKSEC")
    assert tune._lfm_sign(params, "SEC") == sig
    assert tune._lfm_sign({**params, "format": "xml"}, "SEC") == sig   # format не входит в подпись


def test_lfm_creds_required():
    """Без ключей Last.fm: _lfm_creds ругается, вход не начинается — сети нет."""
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "lfm_key": "", "lfm_secret": ""})
        with pytest.raises(RuntimeError, match="API key"):
            tune._lfm_creds()
        tune.lfm_login_start()
        assert tune._lfm["login"]["state"] == "error"
        assert "API key" in tune._lfm["login"]["err"]
    finally:
        tune.save_settings(orig)
        tune._lfm["login"] = None


def test_lfm_request_signed_post(monkeypatch):
    """track.scrobble: POST со всеми параметрами; api_sig пересчитан независимо — совпадает."""
    seen = {}

    def fake_open(req, timeout=20):
        seen["url"] = req.full_url
        seen["data"] = req.data
        return _FakeResp({"lfm": {"status": "ok"}})

    monkeypatch.setattr(tune.scrobble, "_open_url", fake_open)
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "lfm_key": "KEY1", "lfm_secret": "SEC"})
        res = tune._lfm_request("track.scrobble",
                                {"artist": "Band", "track": "Song", "sk": "SESS", "timestamp": 100},
                                signed=True, post=True)
        assert res == {"lfm": {"status": "ok"}}
        assert seen["url"] == tune.LFM_API
        body = dict(urllib.parse.parse_qsl(seen["data"].decode()))
        assert body["method"] == "track.scrobble" and body["api_key"] == "KEY1"
        assert body["format"] == "json" and body["sk"] == "SESS" and body["timestamp"] == "100"
        s = "".join(k + body[k] for k in sorted(body) if k not in ("format", "api_sig")) + "SEC"
        assert body["api_sig"] == hashlib.md5(s.encode()).hexdigest()
    finally:
        tune.save_settings(orig)


def test_lb_submit_body(monkeypatch):
    """ListenBrainz submit-listeners: listen_type, listened_at = начало трека, duration_ms."""
    seen = {}

    def fake_open(req, timeout=20):
        seen["url"] = req.full_url
        seen["auth"] = req.get_header("Authorization")
        seen["body"] = json.loads(req.data.decode())
        return _FakeResp({"status": "ok"})

    monkeypatch.setattr(tune.scrobble, "_open_url", fake_open)
    tune._lb_submit("tok1", {"title": "Song", "artist": "Band", "duration": 200, "timestamp": 1234}, False)
    assert seen["url"] == tune.LB_API + "/1/submit-listeners"
    assert seen["auth"] == "Token tok1"
    b = seen["body"]
    assert b["listen_type"] == "single"
    assert b["payload"][0]["listened_at"] == 1234
    assert b["payload"][0]["track_metadata"]["track_name"] == "Song"
    assert b["payload"][0]["track_metadata"]["additional_info"]["duration_ms"] == 200000
    tune._lb_submit("tok1", {"title": "S", "artist": "B"}, True)
    assert seen["body"]["listen_type"] == "playing_now"


def test_scrobble_send_disabled_and_skip(tmp_path, monkeypatch):
    """Ничего не настроено — enabled: false без сети; без артиста — пропуск."""
    monkeypatch.setattr(tune, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    monkeypatch.setattr(tune.scrobble, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "lb_token": ""})
        assert tune.scrobble_send({"title": "T", "artist": "A"}) == {"enabled": False}
        tune.save_settings({**orig, "lb_token": "tok"})
        r = tune.scrobble_send({"title": "T"})                       # нет артиста — пропускаем
        assert r["enabled"] is True and r.get("skipped")
    finally:
        tune.save_settings(orig)


def test_scrobble_send_to_both_services(tmp_path, monkeypatch):
    """Настроены оба сервиса: scrobble шлётся в каждый, now_playing доходит как now_playing."""
    monkeypatch.setattr(tune, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    monkeypatch.setattr(tune.scrobble, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    tune.SCROBBLE_FILE.write_text(json.dumps({"lfm": {"key": "sess", "name": "user"}}))
    sent = []
    monkeypatch.setattr(tune.scrobble, "_lfm_send",
                        lambda sess, track, np: sent.append(("lfm", sess["key"], track["title"], np)))
    monkeypatch.setattr(tune.scrobble, "_lb_submit",
                        lambda tok, track, np: sent.append(("lb", tok, track["title"], np)))
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "lb_token": "tok1"})
        track = {"title": "Song", "artist": "Band", "duration": 200, "timestamp": 1234}
        assert tune.scrobble_send(track) == {"enabled": True, "lfm": "ok", "lb": "ok"}
        assert tune.scrobble_send(track, now_playing=True) == {"enabled": True, "lfm": "ok", "lb": "ok"}
        assert sent == [("lfm", "sess", "Song", False), ("lb", "tok1", "Song", False),
                        ("lfm", "sess", "Song", True), ("lb", "tok1", "Song", True)]
    finally:
        tune.save_settings(orig)


def test_lb_check_without_token():
    assert tune.lb_check() == {"valid": False, "err": "токен не задан"}


def test_scrobble_status_and_logout(server, tmp_path, monkeypatch):
    monkeypatch.setattr(tune, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    monkeypatch.setattr(tune.scrobble, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "lb_token": ""})
        get = lambda: json.loads(urllib.request.urlopen(server + "/api/scrobble/status", timeout=5).read())
        assert get() == {"lfm": False, "lfm_name": "", "lb": False, "lb_name": "", "login": None}
        tune.SCROBBLE_FILE.write_text(json.dumps({"lfm": {"key": "k", "name": "user1"}}))
        st = get()
        assert st["lfm"] is True and st["lfm_name"] == "user1"
        req = urllib.request.Request(server + "/api/scrobble/logout", method="POST")
        assert json.loads(urllib.request.urlopen(req, timeout=5).read()) == {"ok": True}
        assert json.loads(tune.SCROBBLE_FILE.read_text()) == {}      # сессия стёрта
        assert get()["lfm"] is False
    finally:
        tune.save_settings(orig)


def test_scrobble_endpoint_disabled(server, tmp_path, monkeypatch):
    monkeypatch.setattr(tune, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    monkeypatch.setattr(tune.scrobble, "SCROBBLE_FILE", tmp_path / "scrobble.json")
    orig = tune.load_settings()
    try:
        tune.save_settings({**orig, "lb_token": ""})
        req = urllib.request.Request(server + "/api/scrobble",
                                     data=json.dumps({"title": "T", "artist": "A"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        assert json.loads(urllib.request.urlopen(req, timeout=5).read()) == {"enabled": False}
    finally:
        tune.save_settings(orig)


def test_settings_lfm_lb_roundtrip_and_lb_name_reset(server):
    """ключи/токен сохраняются в настройках; смена lb_token стирает выверенное имя ListenBrainz."""
    def post(patch):
        req = urllib.request.Request(server + "/api/settings", data=json.dumps(patch).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        return json.loads(urllib.request.urlopen(req, timeout=5).read())

    orig = tune.load_settings()
    orig_scrob = tune.SCROBBLE_FILE.read_text() if tune.SCROBBLE_FILE.exists() else None
    try:
        tune.SCROBBLE_FILE.write_text(json.dumps({"lb_name": "old"}))
        st = post({"lfm_key": "K", "lfm_secret": "S", "lb_token": "tok1"})
        assert (st["lfm_key"], st["lfm_secret"], st["lb_token"]) == ("K", "S", "tok1")
        assert tune.load_settings()["lb_token"] == "tok1"
        assert "lb_name" not in json.loads(tune.SCROBBLE_FILE.read_text())   # токен сменился — имя сброшено
    finally:
        tune.save_settings(orig)
        if orig_scrob is None:
            tune.SCROBBLE_FILE.unlink(missing_ok=True)
        else:
            tune.SCROBBLE_FILE.write_text(orig_scrob)


# ---------- оффлайн-скачивания (оффлайн: yt-dlp и сеть не трогаем) ----------

@pytest.fixture
def dl_env(tmp_path, monkeypatch):
    """Изолированные DL_DIR/DL_FILE и чистое состояние загрузок; поток-скачиватель не стартует.

    Патчим и пакет, и модуль downloads: реализация читает глобалы своего модуля,
    а тела тестов обращаются к tune._DL и т.п. — обе стороны должны видеть один
    объект. Сервер читает DL_DIR из своего модуля (ветка /api/downloads/file)."""
    fresh = {"DL_DIR": tmp_path / "downloads", "DL_FILE": tmp_path / "downloads.json",
             "_DL": {}, "_DL_QUEUE": [], "_DL_ACTIVE": {}, "_DL_ERRORS": {},
             "_dl_thread_start": lambda: None}
    for mod in (tune, tune.downloads):
        for name, val in fresh.items():
            monkeypatch.setattr(mod, name, val)
    monkeypatch.setattr(tune.server, "DL_DIR", fresh["DL_DIR"])
    return tmp_path


def test_dl_enqueue_filters_and_dedup(dl_env):
    """Не-http и мусор пропускаются; тот же трек с разных ссылок — один ключ, повтор отсевается."""
    added = tune.dl_enqueue([
        {"url": "https://www.youtube.com/watch?v=aaaaaaaaaaa", "title": "A"},
        {"url": "https://music.youtube.com/watch?v=aaaaaaaaaaa&list=x"},   # тот же ключ
        {"url": "not-a-url"},
        "мусор",
    ])
    assert added == 1
    assert tune._DL_QUEUE[0]["key"] == "aaaaaaaaaaa"
    assert tune.dl_enqueue([{"url": "https://youtu.be/aaaaaaaaaaa"}]) == 0   # уже в очереди


def test_dl_delete_removes_file_and_entries(dl_env):
    d = dl_env / "downloads"
    d.mkdir()
    (d / "k1.m4a").write_bytes(b"abc")
    tune._DL["k1"] = {"key": "k1", "file": "k1.m4a", "size": 3, "ts": 1}
    tune._DL_QUEUE.append({"key": "k1", "url": "u"})
    tune._DL_QUEUE.append({"key": "k2", "url": "u2"})
    tune._DL_ERRORS["k1"] = "старая ошибка"
    assert tune.dl_delete("k1") is True
    assert "k1" not in tune._DL and "k1" not in tune._DL_ERRORS
    assert [q["key"] for q in tune._DL_QUEUE] == ["k2"]        # из очереди — вычеркнут
    assert not (d / "k1.m4a").exists()
    assert tune.dl_delete("nosuch") is False


def test_dl_download_success_and_manifest_roundtrip(dl_env, monkeypatch):
    """Успех yt-dlp → запись в манифест; переживает «перезапуск»; без файла — выбрасывается."""
    d = dl_env / "downloads"
    d.mkdir()
    f = d / "vid123.m4a"
    f.write_bytes(b"0123456789")
    monkeypatch.setattr(tune.downloads, "ytdlp", lambda args, timeout=90:
                        subprocess.CompletedProcess(args, 0, stdout=str(f) + "\n", stderr=""))
    tune._dl_download({"key": "vid123", "url": "https://youtu.be/vid123",
                       "title": "Song", "artist": "Band", "duration": 200})
    ent = tune._DL["vid123"]
    assert ent["file"] == "vid123.m4a" and ent["size"] == 10
    assert ent["title"] == "Song" and ent["artist"] == "Band" and ent["duration"] == 200
    tune._load_downloads()                       # запись переживает перезапуск сервера
    assert tune._DL["vid123"]["size"] == 10
    f.unlink()
    tune._load_downloads()                       # файл удалили вручную — запись молча пропадает
    assert "vid123" not in tune._DL


def test_dl_download_failure_records_error(dl_env, monkeypatch):
    monkeypatch.setattr(tune.downloads, "ytdlp", lambda args, timeout=90:
                        subprocess.CompletedProcess(args, 1, stdout="", stderr="ERROR: no such video"))
    tune._dl_download({"key": "bad", "url": "https://youtu.be/bad"})
    assert "no such video" in tune._DL_ERRORS["bad"]
    assert "bad" not in tune._DL


def test_resolve_audio_prefers_download(dl_env, monkeypatch):
    """Скачанный трек играется с диска без сети; refresh=1 манифест пропускает."""
    tune._DL["aaaaaaaaaaa"] = {"key": "aaaaaaaaaaa", "file": "aaaaaaaaaaa.m4a"}
    url = tune.resolve_audio("https://www.youtube.com/watch?v=aaaaaaaaaaa")
    assert url == "/api/downloads/file?f=aaaaaaaaaaa.m4a"
    monkeypatch.setattr(tune.stream, "_yt_stream", lambda u: None)   # заглушка вместо сети
    assert tune.resolve_audio("https://www.youtube.com/watch?v=aaaaaaaaaaa", refresh=True) is None


def test_downloads_file_endpoint(server, dl_env):
    """GET /api/downloads/file: нет файла и обход ../ → 404; есть → содержимое с Range."""
    try:
        urllib.request.urlopen(server + "/api/downloads/file?f=nope.m4a", timeout=5)
        assert False, "принял несуществующий файл"
    except urllib.error.HTTPError as e:
        assert e.code == 404
    try:
        urllib.request.urlopen(server + "/api/downloads/file?f=" + urllib.parse.quote("../../secret.txt"), timeout=5)
        assert False, "обход downloads/file сработал!"
    except urllib.error.HTTPError as e:
        assert e.code == 404
    (dl_env / "downloads").mkdir(parents=True, exist_ok=True)
    (dl_env / "downloads" / "t.m4a").write_bytes(b"0123456789")
    req = urllib.request.Request(server + "/api/downloads/file?f=t.m4a", headers={"Range": "bytes=2-4"})
    with urllib.request.urlopen(req, timeout=5) as r:
        assert r.status == 206 and r.read() == b"234"


def test_downloads_post_and_delete(server, dl_env):
    def post(path, body):
        req = urllib.request.Request(server + path, data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        return json.loads(urllib.request.urlopen(req, timeout=5).read())

    st = json.loads(urllib.request.urlopen(server + "/api/downloads", timeout=5).read())
    assert st == {"items": [], "active": {}, "queued": [], "errors": {}}
    assert post("/api/downloads", {"url": "ftp://x/y"}) == {"ok": True, "queued": 0}   # не http
    assert post("/api/downloads", {"tracks": [{"url": "https://youtu.be/aaaaaaaaaaa", "title": "T"}]}) \
        == {"ok": True, "queued": 1}
    try:
        post("/api/downloads/delete", {})
        assert False, "принял удаление без ключа"
    except urllib.error.HTTPError as e:
        assert e.code == 400
    assert post("/api/downloads/delete", {"key": "aaaaaaaaaaa"}) == {"ok": False}   # не скачан, но из очереди убран
    assert tune._DL_QUEUE == []


def test_stream_serves_downloaded_file(server, dl_env, monkeypatch):
    """/api/stream: резолв вернул локальный скачанный файл — отдаётся с диска (ветка кэша)."""
    (dl_env / "downloads").mkdir(parents=True, exist_ok=True)
    (dl_env / "downloads" / "t.m4a").write_bytes(b"hello")
    monkeypatch.setattr(tune.server, "resolve_audio", lambda *a, **k: "/api/downloads/file?f=t.m4a")
    req = urllib.request.Request(server + "/api/stream?v=" + urllib.parse.quote("https://youtu.be/ccccccccccc"))
    with urllib.request.urlopen(req, timeout=10) as r:
        assert r.read() == b"hello"


def test_crossfade_setting_roundtrip(server):
    """Настройка кроссфейда живёт на сервере: по умолчанию 0 (выключен), POST сохраняет, GET отдаёт."""
    assert tune.DEFAULT_SETTINGS["crossfade"] == 0
    st = json.loads(urllib.request.urlopen(server + "/api/settings", timeout=5).read())
    assert st["crossfade"] == 0
    req = urllib.request.Request(server + "/api/settings", data=json.dumps({"crossfade": 6}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    assert json.loads(urllib.request.urlopen(req, timeout=5).read())["crossfade"] == 6
    st = json.loads(urllib.request.urlopen(server + "/api/settings", timeout=5).read())
    assert st["crossfade"] == 6


def test_prune_cache_drops_expired():
    """_prune_cache оставляет только свежие записи; мусорные записи тоже вычищаются."""
    now = time.time()
    cache = {"fresh": (now, [1]), "old": (now - 9999, [2]), "junk": "не кэш"}
    tune._prune_cache(cache, 1800)
    assert set(cache) == {"fresh"}


def test_url_cache_pruned_on_save(tmp_path, monkeypatch):
    """_save_url_cache пишет в файл только свежие записи: просрочка не копится в url_cache.json."""
    now = time.time()
    monkeypatch.setattr(tune.storage, "URL_CACHE_FILE", tmp_path / "url_cache.json")
    monkeypatch.setattr(tune.storage, "URL_CACHE", {"fresh": [now, "u1"], "old": [now - 99999, "u2"]})
    tune._save_url_cache()
    data = json.loads((tmp_path / "url_cache.json").read_text(encoding="utf-8"))
    assert list(data) == ["fresh"]


def test_add_history_concurrent(tmp_path, monkeypatch):
    """Конкурентные add_history из потоков: без дедлока и без потерянных обновлений —
    лок сериализует read-modify-write (history.json и plays.json — во временном каталоге)."""
    monkeypatch.setattr(tune.stats, "HISTORY_FILE", tmp_path / "history.json")
    monkeypatch.setattr(tune.stats, "PLAYS_FILE", tmp_path / "plays.json")
    errors = []

    def worker(i):
        try:
            for j in range(10):
                tune.add_history([{"id": f"{i}-{j}", "type": "yt", "title": f"T{i} {j}", "artist": "A"}])
        except Exception as e:                      # noqa: BLE001
            errors.append(e)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert not any(t.is_alive() for t in threads), "add_history: дедлок или зависание"
    assert not errors, errors
    hist = tune.load_history()
    assert len(hist) == 40                          # 4×10 уникальных треков, кап 50 — ничего не потерялось
    keys = {tune.play_key(t) for t in hist}
    assert keys == {f"yt:{i}-{j}" for i in range(4) for j in range(10)}
    plays = tune.load_plays()
    assert len(plays) == 40 and all(p["n"] == 1 for p in plays.values())


# ---------- yt-dlp: возраст установки (предупреждение «устарел» при старте) ----------

def test_yt_dlp_age_days_fresh(tmp_path):
    (tmp_path / "yt_dlp-2026.1.1.dist-info").mkdir()
    assert tune.yt_dlp_age_days(tmp_path) == 0


def test_yt_dlp_age_days_old(tmp_path):
    d = tmp_path / "yt_dlp-2025.11.1.dist-info"
    d.mkdir()
    old = time.time() - 45 * 86400 - 10          # запас 10 секунд — ровно 45 дней
    os.utime(d, (old, old))
    assert tune.yt_dlp_age_days(tmp_path) == 45


def test_yt_dlp_age_days_picks_newest(tmp_path):
    """Из нескольких dist-info берётся самый свежий по mtime."""
    old = tmp_path / "yt_dlp-2025.1.1.dist-info"
    new = tmp_path / "yt_dlp-2026.1.1.dist-info"
    old.mkdir()
    new.mkdir()
    t = time.time() - 60 * 86400 - 10
    os.utime(old, (t, t))
    assert tune.yt_dlp_age_days(tmp_path) == 0


def test_yt_dlp_age_days_missing(tmp_path):
    assert tune.yt_dlp_age_days(tmp_path) is None                 # каталог без dist-info
    assert tune.yt_dlp_age_days(tmp_path / "nope") is None        # каталога нет вообще
