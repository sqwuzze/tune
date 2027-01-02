"""tune: SoundCloud — client_id, api-v2, профили исполнителей, резолв потоков."""
import json
import os
import re
import shutil
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .config import SC_CACHE_DIR, _UA
from .net import _open_url, ytdlp
from .util import _MATCH_MIN, _name_score, _try, fmt_dur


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
