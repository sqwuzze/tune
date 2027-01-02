"""tune: оффлайн-скачивания — очередь на диск (yt-dlp, m4a) и манифест downloads.json."""
import json
import os
import threading
import time
from pathlib import Path

from .config import CONFIG_DIR
from .local import _read_tags
from .net import ytdlp
from .storage import _save_atomic
from .util import _cache_key, _http_url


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
    # мутируем _DL на месте, а не переприсваиваем: stream держит на него ссылку
    try:
        data = json.loads(DL_FILE.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    fresh = {}
    if isinstance(data, dict):
        for k, v in data.items():
            # запись без файла на диске (удалили вручную) — молча выбрасываем
            if isinstance(v, dict) and v.get("file") and (DL_DIR / os.path.basename(v["file"])).is_file():
                fresh[k] = v
    _DL.clear()
    _DL.update(fresh)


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

