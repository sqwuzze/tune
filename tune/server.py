"""tune: HTTP-сервер — маршруты API и раздача статики."""
import json
import os
import re
import socket
import sys
import threading
import time
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .artists import album_info, artist_profile, new_releases
from .config import APP_JS, INDEX_HTML, PLAYER_FILE, SC_CACHE_DIR, STYLE_CSS, _UA
from .downloads import DL_DIR, dl_delete, dl_enqueue, dl_state
from .library import (FAVORITES_FILE, import_playlist, load_favorites, load_likes,
                      load_playlists, parse_m3u, playlist_to_m3u, save_likes,
                      save_playlists, toggle_favorite)
from .local import _embedded_cover, local_tracks, safe_local_path
from .lyrics import get_lyrics
from .net import _open_url
from .scrobble import (_lfm, _load_scrobble, _save_scrobble, lb_check, lfm_login_start,
                       lfm_logout, scrobble_send, scrobble_status)
from .search import search_music
from .stats import HISTORY_FILE, add_history, load_history, top_plays
from .storage import (URL_CACHE, _DATA_LOCK, _cache_lock, _save, _save_url_cache,
                      load_settings, save_settings)
from .stream import resolve_audio
from .util import _http_url
from .wave import build_wave, wave_more
from .ym import (YM_TOKEN_FILE, _ym, _ym_fetch_account, ym_account, ym_client,
                 ym_login_start, ym_logout, ym_search)
from .yt import radio_from_seeds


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
        elif u.path == "/app.js":
            self._send(200, APP_JS.read_bytes(), "text/javascript; charset=utf-8")
        elif u.path == "/style.css":
            self._send(200, STYLE_CSS.read_bytes(), "text/css; charset=utf-8")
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
