"""tune: резолв аудиопотоков — кэш ссылок, файловый кэш SoundCloud, оффлайн с диска."""
import json
import os
import time
import urllib.parse

from .config import URL_CACHE_TTL
from . import downloads
from .net import ytdlp
from .sc import _sc_resolve
from .storage import URL_CACHE, _cache_lock, _save_url_cache
from .util import _cache_key
from .yt import _yt_stream


def resolve_audio(video_url, title=None, artist=None, refresh=False):
    """Ссылка на аудиопоток. Скачанное оффлайн — играем с диска; иначе кэш ссылок,
    SoundCloud — через файл-кэш; промах — фолбэк-поиск."""
    key = _cache_key(video_url)
    if not refresh:
        with downloads._DL_LOCK:          # через модуль: манифест может быть заменён (тесты, перезагрузка)
            ent = downloads._DL.get(key)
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
