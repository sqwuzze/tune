"""tune: общие помощники — нормализация имён, фильтр версий, форматирование."""
import re
import unicodedata
import urllib.parse

from .storage import load_settings


# ---------- фильтр версий: slowed / sped up / nightcore и т.п. ----------
VERSION_MODS_RE = re.compile(
    r"slowed|slow\s?\+|sped[\s\-]?up|speed[\s\-]?up|nightcore|accelerated|"
    r"ultra[\s\-]?slow|bass[\s\-]?boost|looped|pitched|\b8d\b|8[\s\-]?audio|"
    r"reverb|tiktok|mashup|bootleg|screwed", re.I)


def _norm_title(title):
    # 𝙎𝙡𝙤𝙬𝙚𝙙 (unicode-жирные буквы) → NFKC → Slowed
    return unicodedata.normalize("NFKC", title or "")


def is_mod_version(title):
    return bool(VERSION_MODS_RE.search(_norm_title(title)))


def filter_versions(tracks):
    mode = load_settings().get("versions", "all")
    if mode == "all":
        return tracks
    want = mode == "only_mods"
    return [t for t in tracks if is_mod_version(t.get("title")) == want]
def fmt_dur(sec):
    try:
        sec = int(sec)
    except (TypeError, ValueError):
        return None
    return f"{sec // 60}:{sec % 60:02d}"
_MATCH_MIN = 55                      # порог совпадения имени, ниже — не считаем тем же артистом
def _ns(s):
    """Нормализация имени: нижний регистр, только буквы/цифры (включая кириллицу)."""
    s = unicodedata.normalize("NFKC", str(s or "")).lower()
    return re.sub(r"[^0-9a-zа-яё]+", "", s)


def _name_score(a, b):
    """Насколько два имени — один и тот же артист: 0..100."""
    na, nb = _ns(a), _ns(b)
    if not na or not nb:
        return 0
    if na == nb:
        return 100
    if na in nb or nb in na:
        return max(0, 90 - abs(len(na) - len(nb)))
    wa = {w for w in re.split(r"[^0-9a-zа-яё]+", str(a or "").lower()) if w}
    wb = {w for w in re.split(r"[^0-9a-zа-яё]+", str(b or "").lower()) if w}
    inter = wa & wb
    return int(60 * len(inter) / min(len(wa), len(wb))) if inter else 0


def _try(fn, default=None):
    try:
        r = fn()
        return default if r is None else r
    except Exception:
        return default
def _cache_key(video_url):
    """Один и тот же трек с разных ссылок (youtube.com / music.youtube.com / с list=) — один ключ."""
    m = re.search(r"(?:v=|/videos/|embed/|youtu\.be/)([A-Za-z0-9_-]{11})", video_url or "")
    return m.group(1) if m else video_url
def _http_url(u):
    """Принимем от пользователя только http/https-ссылки: yt-dlp умеет много протоколов
    (в т.ч. локальные файлы), а сервер может слушать 0.0.0.0 — чужие протоколы в запросах не нужны."""
    try:
        return urllib.parse.urlparse(u).scheme in ("http", "https")
    except ValueError:
        return False
