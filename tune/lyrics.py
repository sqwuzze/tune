"""tune: лирика — Яндекс Музыка и lrclib.net, синхронизированный текст."""
import json
import threading
import time
import urllib.parse
import urllib.request

from .config import CONFIG_DIR, _UA
from .net import _open_url
from .storage import _load, _save_atomic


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


