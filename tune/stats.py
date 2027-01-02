"""tune: история прослушивания и счётчики (history.json, plays.json, топ)."""
import time

from .config import CONFIG_DIR
from .storage import _DATA_LOCK, _load, _save
from .util import _ns, filter_versions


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
