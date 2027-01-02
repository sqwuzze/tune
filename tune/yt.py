"""tune: YouTube — поиск через yt-dlp, радио от seed-треков, резолв потока."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from .config import CACHE_TTL
from .net import ytdlp
from .storage import SEARCH_CACHE, _cache_lock, _prune_cache
from .util import _MATCH_MIN, _name_score, fmt_dur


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
_YT_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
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
def _yt_stream(video_url):
    res = ytdlp(["-g", "-f", "bestaudio[ext=m4a]/bestaudio/best", video_url])
    if res.returncode != 0:
        return None
    lines = res.stdout.strip().splitlines()
    return lines[0] if lines else None
