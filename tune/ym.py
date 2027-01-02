"""tune: Яндекс Музыка — OAuth device flow, поиск, треки, похожие."""
import json
import os
import threading
import urllib.request

from .config import CONFIG_DIR, _UA
from .storage import _save_atomic
from .util import filter_versions, fmt_dur


# ---------- Яндекс Музыка (yandex-music, OAuth device flow) ----------
YM_TOKEN_FILE = CONFIG_DIR / "ym_token.json"
_ym = {"client": None, "login": None}


def _ym_token_data():
    """ym_token.json как dict или None. Заодно поджимаем права: старые версии
    писали токен через write_text (644 — читался любым юзером машины), а все
    прочие файлы данных идут через _save_atomic (mkstemp → 600)."""
    if not YM_TOKEN_FILE.exists():
        return None
    try:
        if YM_TOKEN_FILE.stat().st_mode & 0o077:   # не только владельцу — tighten
            os.chmod(YM_TOKEN_FILE, 0o600)
    except OSError:
        pass
    try:
        return json.loads(YM_TOKEN_FILE.read_text(encoding="utf-8"))
    except Exception:
        return None


def ym_client():
    """Клиент Яндекс Музыки или None, если пакет yandex-music не установлен —
    все вызывающие обязаны проверять None (пакет опциональный)."""
    if _ym["client"] is None:
        try:
            from yandex_music import Client
        except ImportError:
            return None
        d = _ym_token_data()
        token = d.get("token") if isinstance(d, dict) else None
        c = Client(token=token)
        if hasattr(c, "init"):
            c = c.init()
        _ym["client"] = c
    return _ym["client"]


def ym_account():
    """Кто вошёл: данные аккаунта из ym_token.json (могли подтянуться при входе)."""
    d = _ym_token_data()
    if isinstance(d, dict) and isinstance(d.get("account"), dict):
        return d["account"] or None
    return None


def _ym_fetch_account(token):
    """login.yandex.ru/info по OAuth-токену: логин и отображаемое имя. Без сети — None."""
    try:
        req = urllib.request.Request(
            "https://login.yandex.ru/info?format=json&fields=login,display_name",
            headers={"Authorization": "OAuth " + token, "User-Agent": _UA})
        with urllib.request.urlopen(req, timeout=10) as r:
            info = json.loads(r.read().decode("utf-8", "replace"))
        return {"login": info.get("login") or "", "name": info.get("display_name") or ""}
    except Exception:
        return None


def ym_login_start():
    if isinstance(_ym["login"], dict) and _ym["login"].get("state") == "pending":
        return                                   # вход уже идёт — второй поток не плодим
    try:
        from yandex_music import Client
    except ImportError:
        _ym["login"] = {"state": "error",
                        "err": "пакет yandex-music не установлен (pip install yandex-music)"}
        return

    c = Client()

    def on_code(code):
        _ym["login"] = {"state": "pending", "user_code": code.user_code, "url": code.verification_url}

    def run():
        try:
            tok = c.device_auth(on_code, timeout=300)
            token = c.token or getattr(tok, "access_token", None)
            account = _ym_fetch_account(token)
            _save_atomic(YM_TOKEN_FILE, {"token": token, "account": account})   # 600, не write_text
            _ym["client"] = c
            _ym["login"] = {"state": "ok"}
        except Exception as e:  # noqa: BLE001
            _ym["login"] = {"state": "error", "err": str(e)}

    threading.Thread(target=run, daemon=True).start()


def ym_logout():
    """Выйти из Яндекса: стереть токен и сбросить клиент."""
    try:
        YM_TOKEN_FILE.unlink(missing_ok=True)
    except Exception:
        pass
    _ym["client"] = None
    _ym["login"] = None


def _ym_track(t):
    albums = getattr(t, "albums", None) or []
    dur = (getattr(t, "duration_ms", 0) or 0) // 1000
    return {
        "id": str(t.id),
        "album": str(albums[0].id) if albums else "",
        "title": t.title,
        "artist": ", ".join(a.name for a in (getattr(t, "artists", None) or [])),
        "duration": dur,
        "durText": fmt_dur(dur),
        "thumb": t.get_cover_url("200x200"),
        "type": "ym",
    }


def ym_search(query, limit=15):
    c = ym_client()
    if c is None or not c.token:
        return None
    res = c.search(query, type_="track")
    results = (res.tracks.results if res and res.tracks else []) or []
    return filter_versions([_ym_track(t) for t in results[:limit]])
def ym_similar(track_id, limit=12):
    """Похожие треки Яндекс Музыки."""
    c = ym_client()
    if c is None or not c.token:
        return []
    try:
        sim = c.tracks_similar(track_id)
    except Exception:
        return []
    out = []
    for t in (getattr(sim, "similar_tracks", None) or [])[:limit]:
        albums = getattr(t, "albums", None) or []
        out.append({
            "id": str(t.id),
            "album": str(albums[0].id) if albums else "",
            "title": t.title,
            "artist": ", ".join(a.name for a in (getattr(t, "artists", None) or [])),
            "duration": (getattr(t, "duration_ms", 0) or 0) // 1000,
            "durText": fmt_dur((getattr(t, "duration_ms", 0) or 0) // 1000),
            "thumb": t.get_cover_url("200x200"),
            "type": "ym",
        })
    return out
