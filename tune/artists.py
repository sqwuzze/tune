"""tune: исполнители, альбомы, новинки — Яндекс + YouTube + SoundCloud."""
import re
import time
from concurrent.futures import ThreadPoolExecutor

from .config import CACHE_TTL
from .library import load_favorites
from .sc import sc_artist
from .storage import _cache_lock, _prune_cache
from .util import _MATCH_MIN, _name_score, _ns, _try, filter_versions
from .wave import _wave_keys
from .ym import _ym_track, ym_client
from .yt import yt_artist


ARTIST_CACHE: dict = {}
ALBUM_CACHE: dict = {}
def ym_find_artist(name, ym_id=None):
    """Ищем исполнителя в Яндексе: по готовому id или по совпадению имени."""
    c = ym_client()
    if c is None or not c.token:
        return None
    if ym_id and str(ym_id).isdigit():
        got = _try(lambda: c.artists([ym_id]))
        if got:
            return got[0]
    if not name:
        return None
    res = _try(lambda: c.search(name, type_="artist"))
    arts = (res.artists.results if res and res.artists else []) or []
    best, bs = None, 0
    for x in arts:
        s = _name_score(getattr(x, "name", None), name)
        if s > bs:
            best, bs = x, s
    return best if bs >= _MATCH_MIN else None


def new_releases(months=6, cap=20):
    """Новинки от избранных артистов: direct-альбомы Яндекса, свежие сверху.

    months — за сколько месяцев отбирать; артисты ищутся по ym:id из избранного
    или по имени. Без токена Яндекса (или без пакета yandex-music) — пустой список.
    """
    c = ym_client()
    if c is None or not c.token:
        return []
    favs = [f for f in load_favorites() if f.get("kind") == "artist"][:10]
    if not favs:
        return []
    try:
        months = max(1, int(months))
    except (TypeError, ValueError):
        months = 6
    cutoff = time.time() - months * 30 * 86400
    out, seen = [], set()
    for f in favs:
        key = str(f.get("key") or "")
        ym_id = key[3:] if key.startswith("ym:") else None
        a = _try(lambda f=f, ym_id=ym_id: ym_find_artist(f.get("name") or "", ym_id))
        if not a:
            continue
        page = _try(lambda aid=getattr(a, "id", None): c.artists_direct_albums(aid, page_size=24, sort_by="year") if aid else None)
        for al in (getattr(page, "albums", None) or []):
            aid = str(getattr(al, "id", "") or "")
            if not aid or aid in seen:
                continue
            seen.add(aid)
            rd = str(getattr(al, "release_date", "") or "")
            m = re.match(r"^(\d{4})-(\d{2})", rd)
            year = int(getattr(al, "year", 0) or 0) or (int(m.group(1)) if m else 0)
            if m:
                ts = time.mktime(time.strptime(rd[:7] + "-01", "%Y-%m-%d"))
            elif year:
                ts = time.mktime(time.strptime(f"{year}-07-01", "%Y-%m-%d"))
            else:
                ts = 0
            if ts and ts < cutoff:
                continue
            cover = ""
            try:
                cover = al.get_cover_url("100x100") or ""
            except Exception:
                cover = getattr(al, "cover_uri", None) or ""
            out.append({
                "id": aid,
                "title": str(getattr(al, "title", "") or ""),
                "artist": str(f.get("name") or ""),
                "year": year,
                "ts": ts,
                "cover": cover,
                "type": "ym",
            })
    out = filter_versions(out)       # фильтр версий — те же правила, что у поиска
    out.sort(key=lambda x: -x["ts"])
    return out[:cap]
def _ym_artist_extras(a):
    """Популярные треки, альбомы и похожие исполнителя Яндекса."""
    c = ym_client()
    if c is None:
        return {"popular": [], "albums": [], "similar": []}
    prof = {"popular": [], "albums": [], "similar": []}
    with ThreadPoolExecutor(max_workers=3) as ex:
        f_tr = ex.submit(_try, lambda: c.artists_tracks(a.id, page_size=50))
        f_al = ex.submit(_try, lambda: c.artists_direct_albums(a.id, page_size=24, sort_by="year"))
        f_si = ex.submit(_try, lambda: c.artists_similar(a.id))
        tr, al, si = f_tr.result(), f_al.result(), f_si.result()

    prof["popular"] = filter_versions([_ym_track(t) for t in ((getattr(tr, "tracks", None)) or [])])

    seen, albums = set(), []
    for x in ((getattr(al, "albums", None)) or []):
        k = (_ns(getattr(x, "title", None)), getattr(x, "year", None))
        if k in seen:
            continue
        seen.add(k)
        albums.append({
            "id": str(x.id),
            "title": getattr(x, "title", None),
            "year": getattr(x, "year", None),
            "genre": getattr(x, "genre", None),
            "track_count": getattr(x, "track_count", None),
            "cover": _try(lambda: x.get_cover_url("200x200")),
        })
    prof["albums"] = filter_versions(sorted(albums, key=lambda x: -(x["year"] or 0)))   # новые релизы сверху

    sim = []
    for x in ((getattr(si, "similar_artists", None)) or [])[:10]:
        sim.append({
            "id": str(x.id),
            "name": getattr(x, "name", None),
            "cover": _try(lambda: x.cover.get_url(size="150x150") if x.cover else None),
        })
    prof["similar"] = sim
    return prof


def artist_profile(name, ym_id=None):
    """Профиль исполнителя: Яндекс (треки/альбомы/похожие) + топ с YouTube + SoundCloud."""
    key = (_ns(name), str(ym_id or ""))
    hit = ARTIST_CACHE.get(key)
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]

    prof = {
        "name": name, "cover": None, "genres": [], "ym_id": None,
        "yt_channel": None, "sc_user": None,
        "popular": [], "albums": [], "similar": [], "yt": [], "sc": [],
    }
    a = ym_find_artist(name, ym_id)
    if a:
        prof["ym_id"] = str(a.id)
        prof["name"] = getattr(a, "name", None) or name
        prof["genres"] = (getattr(a, "genres", None) or [])[:4]
        prof["cover"] = _try(lambda: a.cover.get_url(size="300x300") if a.cover else None)

    with ThreadPoolExecutor(max_workers=5) as ex:
        f_ym = ex.submit(_try, lambda: _ym_artist_extras(a)) if a else None
        f_yt = ex.submit(_try, lambda: yt_artist(prof["name"] if a else name))
        f_sc = ex.submit(_try, lambda: sc_artist(name))
        if f_ym:
            prof.update(f_ym.result() or {})
        chan, yt_tracks = f_yt.result() or (None, [])
        prof["yt_channel"], prof["yt"] = chan, filter_versions(yt_tracks)
        sc_user, sc_tracks = f_sc.result() or (None, [])
        prof["sc_user"], prof["sc"] = sc_user, filter_versions(sc_tracks)

    if not prof["cover"] and prof["albums"]:
        prof["cover"] = prof["albums"][0].get("cover")
    # сводный топ: хиты Яндекса, потом уникальное с YouTube и SoundCloud (без повторов одной песни)
    top, seen_top = [], set()
    for group in (prof["popular"], prof["yt"], prof["sc"]):
        for t in group:
            ks = _wave_keys(t)
            if any(k in seen_top for k in ks):
                continue
            seen_top.update(ks)
            top.append(t)
    prof["top"] = top
    prof["key"] = ("ym:" + prof["ym_id"]) if prof["ym_id"] else ("n:" + _ns(prof["name"]))
    with _cache_lock:
        ARTIST_CACHE[key] = (time.time(), prof)
        _prune_cache(ARTIST_CACHE, CACHE_TTL)   # просроченные профили не копятся в памяти
    return prof


def album_info(album_id):
    """Альбом Яндекса вместе с треками."""
    if not album_id or not str(album_id).isdigit():
        return None
    hit = ALBUM_CACHE.get(str(album_id))
    if hit and time.time() - hit[0] < CACHE_TTL:
        return hit[1]
    c = ym_client()
    if c is None or not c.token:
        return None
    al = c.albums_with_tracks(album_id)
    if not al:
        return None
    tracks = []
    for vol in (getattr(al, "volumes", None) or []):
        tracks.extend(_ym_track(t) for t in vol)
    info = {
        "id": str(al.id),
        "title": getattr(al, "title", None),
        "year": getattr(al, "year", None),
        "genre": getattr(al, "genre", None),
        "artist": ", ".join(x.name for x in (getattr(al, "artists", None) or [])),
        "cover": _try(lambda: al.get_cover_url("400x400")),
        "track_count": getattr(al, "track_count", None) or len(tracks),
        "tracks": filter_versions(tracks),
        "type": "album",
        "key": "ym:" + str(al.id),
    }
    with _cache_lock:
        ALBUM_CACHE[str(al.id)] = (time.time(), info)
        _prune_cache(ALBUM_CACHE, CACHE_TTL)    # просроченные альбомы не копятся в памяти
    return info
