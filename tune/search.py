"""tune: поиск по площадкам (YouTube/SoundCloud через yt-dlp) с кэшем."""
import json
import time

from .config import CACHE_TTL
from .net import ytdlp
from .storage import SEARCH_CACHE, _cache_lock, _prune_cache
from .util import filter_versions
from .yt import _entry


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
