"""tune: «Моя волна» — радио из лайков на всех площадках с дедупликацией."""
import random
import re
import unicodedata
from concurrent.futures import ThreadPoolExecutor

from .config import DEFAULT_SETTINGS
from .library import load_likes
from .sc import sc_related
from .storage import load_settings
from .util import _ns, filter_versions
from .ym import ym_similar
from .yt import _YT_ID_RE, radio_from_seeds


# ---------- мультисервисная волна: лайки → похожие треки на всех площадках ----------
def _seed_ids(likes, type_, rx=None, limit=3):
    """ID seed-треков заданной площадки; свежие лайки (большой likedAt) в приоритете."""
    rows = [t for t in likes if isinstance(t, dict) and t.get("type") == type_ and t.get("id")]
    if rx:
        rows = [t for t in rows if rx.match(str(t.get("id") or ""))]
    rows.sort(key=lambda t: -(t.get("likedAt") or 0))
    return [str(t["id"]) for t in rows[:limit]]


def build_wave(cap=50, seeds=None):
    """Волна из лайков по всем доступным площадкам: YT-радио + SC related + Яндекс similar.

    seeds — список конкретных треков для сборки волны (ручной выбор); если задан,
    берём только его, иначе — лайки, отсортированные по свежести (likedAt).
    """
    st = load_settings()
    plats = st.get("wave_platforms", DEFAULT_SETTINGS["wave_platforms"])
    likes = seeds if isinstance(seeds, list) and seeds else load_likes()
    yt_ids = _seed_ids(likes, "yt", _YT_ID_RE)
    sc_ids = _seed_ids(likes, "sc")
    ym_ids = _seed_ids(likes, "ym")
    results = []
    with ThreadPoolExecutor(max_workers=6) as ex:
        futs = []
        if plats.get("yt"):
            for vid in yt_ids:
                futs.append(ex.submit(radio_from_seeds, [vid], 10, 30))
        if plats.get("sc"):
            for sid in sc_ids:
                futs.append(ex.submit(sc_related, sid))
        if plats.get("ym"):
            for mid in ym_ids:
                futs.append(ex.submit(ym_similar, mid))
        for f in futs:
            try:
                results.extend(f.result() or [])
            except Exception:
                pass
    out = dedupe_wave(results)
    random.shuffle(out)
    out = _spread_artists(out, per_artist=2)
    return filter_versions(out)[:cap]


def _spread_artists(tracks, per_artist=2):
    """Разбавление волны: не больше per_artist треков одного артиста подряд/всего."""
    counts, out = {}, []
    for t in tracks:
        a = _ns(str(t.get("artist") or "").split(",")[0])
        if a and counts.get(a, 0) >= per_artist:
            continue
        if a:
            counts[a] = counts.get(a, 0) + 1
        out.append(t)
    return out


_WAVE_NOISE = {"official", "video", "music", "audio", "track", "version", "hd", "hq", "lyric",
               "lyrics", "visualizer", "explicit", "clean", "remaster", "remastered", "mv",
               "4k", "1080p", "prod", "produced", "ft", "feat", "the", "a", "an", "of", "in", "on", "with"}


def _wave_keys(t):
    """Два ключа трека: точный и «мягкий» (без шума типа official video).

    Нужны, чтобы одна и та же песня не попадала в волну дважды — даже если пришла
    с другой площадки и называется чуть по-разному.
    """
    artist = _ns(str(t.get("artist") or "").split(",")[0].split("&")[0])
    raw = unicodedata.normalize("NFKC", str(t.get("title") or "")).lower()
    raw = re.sub(r"[\(\[][^\)\]]*[\)\]]", " ", raw)
    parts = re.split(r"\s+[-–—:]\s+", raw, maxsplit=1)
    if len(parts) == 2 and len(parts[0]) <= 40:
        raw = parts[1]
    words = [w for w in re.split(r"[^0-9a-zа-яё]+", raw) if w]
    loose = " ".join(w for w in words if w not in _WAVE_NOISE)[:60]
    return (artist + "|" + _ns(t.get("title")), artist + "|" + _ns(loose))


def dedupe_wave(tracks, liked_ids=None, liked_keys=None):
    """Убирает лайкнутые треки и повторы внутри списка."""
    if liked_ids is None:
        likes = load_likes()
        liked_ids = {(t.get("type"), str(t.get("id"))) for t in likes}
        liked_keys = set()
        for t in likes:
            liked_keys.update(_wave_keys(t))
    seen, out = set(), []
    for t in tracks:
        if not t.get("id"):
            continue
        if (t.get("type"), str(t.get("id"))) in liked_ids:
            continue
        ks = _wave_keys(t)
        if any(k in liked_keys for k in ks) or any(k in seen for k in ks):
            continue
        seen.update(ks)
        out.append(t)
    return out


def wave_more(track_id, type_="yt", cap=25):
    """Добавка к волне: похожее на конкретный трек его же площадки."""
    try:
        if type_ == "sc":
            res = sc_related(track_id)
        elif type_ == "ym":
            res = ym_similar(track_id)
        elif _YT_ID_RE.match(track_id or ""):
            res = radio_from_seeds([track_id], 12, cap)
        else:
            res = []
    except Exception:
        res = []
    return filter_versions(dedupe_wave(res))[:cap]
