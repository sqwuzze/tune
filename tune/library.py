"""tune: пользовательские данные — плейлисты, лайки, избранное, M3U, импорт."""
import json
import time

from .config import CONFIG_DIR, LIKES_FILE, PLAYLISTS_FILE
from .net import ytdlp
from .storage import _DATA_LOCK, _load, _save
from .util import _cache_key, fmt_dur
from .yt import _entry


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
# ---------- исполнители, альбомы, избранное ----------
FAVORITES_FILE = CONFIG_DIR / "favorites.json"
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
