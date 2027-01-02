"""tune: локальные файлы — теги и обложки через mutagen (пакет опциональный)."""
import urllib.parse
from pathlib import Path

try:                       # опционально: метаданные и обложки локальных файлов
    from mutagen import File as MutagenFile
except ImportError:
    MutagenFile = None

from .config import AUDIO_EXTS, MUSIC_DIR
from .util import filter_versions, fmt_dur


_META_CACHE: dict = {}     # path -> (mtime, size, tags): теги читаем один раз на файл
def _image_mime(data):
    if data[:3] == b"\xff\xd8\xff":
        return "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "image/png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "image/gif"
    return "application/octet-stream"


def _read_tags(p):
    """title/artist/album/duration из тегов файла (mutagen); {} если нет тегов."""
    if MutagenFile is None:
        return {}
    try:
        f = MutagenFile(str(p))
    except Exception:
        return {}
    if f is None:
        return {}
    meta = {}
    try:
        length = int(getattr(getattr(f, "info", None), "length", 0) or 0)
        if length > 0:
            meta["duration"] = length
    except Exception:
        pass
    tags = getattr(f, "tags", None)
    if not tags:
        return meta
    # имена тегов разные у форматов: ID3-кадры (TIT2), Vorbis (title), MP4-атомы (\xa9nam)
    low = {}
    try:
        for k, v in tags.items():
            low.setdefault(str(k).lower().replace("\xa9", ""), v)
    except Exception:
        return meta

    def first(v):
        if isinstance(v, (list, tuple)):
            v = v[0] if v else None
        return str(v).strip() if v is not None else ""

    for field, names in (
        ("title", ("tit2", "title", "nam")),
        ("artist", ("tpe1", "artist", "art")),
        ("album", ("talb", "album", "alb")),
    ):
        for n in names:
            v = first(low.get(n))
            if v:
                meta[field] = v
                break
    return meta


def _audio_tags(p):
    """Теги файла с кэшем по (mtime, size): не перечитываем неизменившиеся файлы."""
    try:
        st = p.stat()
        hit = _META_CACHE.get(str(p))
        if hit and hit[0] == st.st_mtime and hit[1] == st.st_size:
            return hit[2]
        tags = _read_tags(p)
        if _embedded_cover(p):                       # есть обложка — отдаём её по /api/cover
            tags["cover"] = "/api/cover?p=" + urllib.parse.quote(str(p))
        _META_CACHE[str(p)] = (st.st_mtime, st.st_size, tags)
        return tags
    except Exception:
        return {}


def _embedded_cover(p):
    """Встроенная обложка файла: (mime, bytes) или None. MP3/FLAC — .pictures, MP4 — тег covr."""
    if MutagenFile is None:
        return None
    try:
        f = MutagenFile(str(p))
        if f is None:
            return None
        pics = list(getattr(f, "pictures", None) or [])     # FLAC/Ogg
        if not pics:
            tags = getattr(f, "tags", None) or {}
            try:
                items = list(tags.items())
            except Exception:
                items = []
            for k, v in items:
                kl = str(k).lower()
                if kl.startswith("apic"):                   # ID3 (MP3): ключ «APIC:…», значение — кадр
                    pics = [v]
                    break
                if kl == "covr":                            # MP4 (m4a)
                    pics = list(v or [])
                    break
        for pic in pics:
            data = getattr(pic, "data", None) or getattr(pic, "image_data", None)
            if data:
                return _image_mime(bytes(data)), bytes(data)
    except Exception:
        pass
    return None


def local_tracks():
    out = []
    if MUSIC_DIR.exists():
        for p in sorted(MUSIC_DIR.rglob("*")):
            if p.is_file() and p.suffix.lower() in AUDIO_EXTS:
                meta = _audio_tags(p)
                out.append({
                    "path": str(p),
                    "name": meta.get("title") or p.stem,
                    "title": meta.get("title") or p.stem,
                    "artist": meta.get("artist") or "",
                    "album": meta.get("album") or "",
                    "duration": meta.get("duration"),
                    "durText": fmt_dur(meta.get("duration")),
                    "cover": meta.get("cover") or "",
                    "type": "local",
                })
    return filter_versions(out)


def safe_local_path(raw):
    p = Path(raw).resolve()
    root = MUSIC_DIR.resolve()
    if root not in p.parents and p != root:
        return None
    return p if p.is_file() else None
