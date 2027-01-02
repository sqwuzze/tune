"""tune: скробблинг Last.fm и ListenBrainz (опционально, ключи — в настройках)."""
import hashlib
import json
import os
import time
import urllib.parse
import urllib.request

from .config import CONFIG_DIR, _UA
from .net import _open_url
from .storage import _load, _save_atomic, load_settings


# ---------- скробблинг: Last.fm и ListenBrainz (опционально, по умолчанию выключен) ----------
# Last.fm: ключ и секрет приложения регистрируют бесплатно (last.fm/api/account/create),
# хранятся в настройках; вход — desktop-поток auth.getToken → ссылка подтверждения →
# опрос auth.getSession. ListenBrainz: токен пользователя из настроек. Сессия Last.fm
# и выверенное имя ListenBrainz лежат в scrobble.json — как ym_token.json для Яндекса.
SCROBBLE_FILE = CONFIG_DIR / "scrobble.json"
LFM_API = "https://ws.audioscrobbler.com/2.0/"
LB_API = "https://api.listenbrainz.org"
_lfm = {"login": None}            # состояние входа Last.fm: None | {state: pending|ok|error, url?, err?}


def _load_scrobble():
    try:
        d = json.loads(SCROBBLE_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _save_scrobble(d):
    if not d and not SCROBBLE_FILE.exists():
        return                      # нечего сохранять и файла нет — не плодим пустой scrobble.json
    _save_atomic(SCROBBLE_FILE, d)


def _lb_token():
    return str(load_settings().get("lb_token") or "").strip()


def _lfm_creds():
    """Ключ и секрет Last.fm из настроек; не заданы — RuntimeError с подсказкой."""
    st = load_settings()
    key = str(st.get("lfm_key") or "").strip()
    secret = str(st.get("lfm_secret") or "").strip()
    if not key or not secret:
        raise RuntimeError("укажи API key и secret Last.fm в настройках (приложение: https://www.last.fm/api/account/create)")
    return key, secret


def _lfm_sign(params, secret):
    """api_sig: параметры в алфавитном порядке (format и api_sig не подписываются),
    конкатенация ключ+значение, в конец секрет, md5."""
    s = "".join(k + str(params[k]) for k in sorted(params) if k not in ("format", "api_sig"))
    return hashlib.md5((s + secret).encode("utf-8")).hexdigest()


def _lfm_request(method, params, signed=False, post=False):
    """Запрос к Last.fm API. Успех — dict ответа; ошибка API — RuntimeError с сообщением."""
    key, secret = _lfm_creds()
    params = {"method": method, "api_key": key, "format": "json", **params}
    if signed:
        params["api_sig"] = _lfm_sign(params, secret)
    if post:
        req = urllib.request.Request(LFM_API, data=urllib.parse.urlencode(params).encode("utf-8"),
                                     headers={"User-Agent": _UA})
    else:
        req = urllib.request.Request(LFM_API + "?" + urllib.parse.urlencode(params),
                                     headers={"User-Agent": _UA})
    with _open_url(req, timeout=15) as r:
        d = json.loads(r.read().decode("utf-8", "replace"))
    if isinstance(d, dict) and d.get("error"):
        raise RuntimeError(str(d.get("message") or ("Last.fm: ошибка " + str(d["error"]))))
    return d


def lfm_login_start():
    """Вход в Last.fm по образцу device-входа Яндекса: токен запроса → ссылка
    подтверждения в браузере пользователя → фоновый опрос auth.getSession (до 5 минут)."""
    if isinstance(_lfm["login"], dict) and _lfm["login"].get("state") == "pending":
        return                                   # вход уже идёт — второй поток не плодим
    try:
        key, _ = _lfm_creds()
        req_token = _lfm_request("auth.getToken", {}).get("token")
        if not req_token:
            raise RuntimeError("Last.fm не выдал токен запроса")
    except Exception as e:  # noqa: BLE001
        _lfm["login"] = {"state": "error", "err": str(e)}
        return
    _lfm["login"] = {"state": "pending",
                     "url": "https://www.last.fm/api/auth/?api_key=" + urllib.parse.quote(key)
                            + "&token=" + urllib.parse.quote(req_token)}

    def run():
        deadline = time.time() + 300
        while time.time() < deadline:
            time.sleep(3)
            try:
                sess = _lfm_request("auth.getSession", {"token": req_token}, signed=True).get("session") or {}
            except Exception:
                continue                         # пользователь ещё не подтвердил — опрашиваем дальше
            if sess.get("key") and sess.get("name"):
                d = _load_scrobble()
                d["lfm"] = {"key": sess["key"], "name": sess["name"]}
                _save_scrobble(d)
                _lfm["login"] = {"state": "ok"}
                return
        _lfm["login"] = {"state": "error", "err": "таймаут: вход не подтверждён"}

    threading.Thread(target=run, daemon=True).start()


def lfm_logout():
    """Выйти из Last.fm: стереть сессию (ключи приложения в настройках остаются)."""
    d = _load_scrobble()
    d.pop("lfm", None)
    _save_scrobble(d)
    _lfm["login"] = None


def _lb_validate(token):
    """ListenBrainz validate-token: имя пользователя, если токен принят, иначе None."""
    try:
        req = urllib.request.Request(LB_API + "/1/validate-token",
                                     headers={"Authorization": "Token " + token, "User-Agent": _UA})
        with _open_url(req, timeout=10) as r:
            d = json.loads(r.read().decode("utf-8", "replace"))
        return str(d.get("user_name") or "") if d.get("valid") else None
    except Exception:
        return None


def lb_check():
    """Проверить токен ListenBrainz из настроек; при успехе запомнить имя пользователя."""
    token = _lb_token()
    if not token:
        return {"valid": False, "err": "токен не задан"}
    name = _lb_validate(token)
    if not name:
        return {"valid": False, "err": "токен не принят"}
    d = _load_scrobble()
    d["lb_name"] = name
    _save_scrobble(d)
    return {"valid": True, "user_name": name}


def _lb_submit(token, track, playing_now):
    """ListenBrainz submit-listeners: playing_now — «сейчас играет», single — прослушивание.
    listened_at — момент начала прослушивания (unix-секунды), у playing_now — текущий."""
    meta = {"artist_name": str(track.get("artist") or ""),
            "track_name": str(track.get("title") or "")}
    if track.get("album"):
        meta["album_name"] = str(track["album"])
    dur = int(track.get("duration") or 0)
    if dur > 0:
        meta["additional_info"] = {"duration_ms": dur * 1000}
    when = int(time.time()) if playing_now else int(track.get("timestamp") or time.time())
    body = {"listen_type": "playing_now" if playing_now else "single",
            "payload": [{"listened_at": when, "track_metadata": meta}]}
    req = urllib.request.Request(LB_API + "/1/submit-listeners",
                                 data=json.dumps(body).encode("utf-8"),
                                 headers={"Authorization": "Token " + token,
                                          "Content-Type": "application/json",
                                          "User-Agent": _UA})
    try:
        with _open_url(req, timeout=15) as r:
            json.loads(r.read().decode("utf-8", "replace"))
    except urllib.error.HTTPError as e:          # например, 401 — токен не принят
        raise RuntimeError("ListenBrainz: " + (e.read().decode("utf-8", "replace")[:200].strip()
                                               or ("HTTP " + str(e.code))))


def _lfm_send(session, track, now_playing):
    """Last.fm track.updateNowPlaying / track.scrobble; timestamp и duration — в секундах."""
    params = {"artist": str(track.get("artist") or ""),
              "track": str(track.get("title") or ""),
              "sk": session.get("key")}
    if track.get("album"):
        params["album"] = str(track["album"])
    dur = int(track.get("duration") or 0)
    if dur > 0:
        params["duration"] = dur
    if now_playing:
        method = "track.updateNowPlaying"
    else:
        method = "track.scrobble"
        params["timestamp"] = int(track.get("timestamp") or time.time())
    _lfm_request(method, params, signed=True, post=True)


def scrobble_status():
    """Кто подключён к скробблингу: Last.fm (есть сессия) и ListenBrainz (задан токен)."""
    d = _load_scrobble()
    lfm = d.get("lfm") if isinstance(d.get("lfm"), dict) else {}
    return {
        "lfm": bool(lfm.get("key")),
        "lfm_name": str(lfm.get("name") or ""),
        "lb": bool(_lb_token()),
        "lb_name": str(d.get("lb_name") or ""),
        "login": _lfm["login"],
    }


def scrobble_send(track, now_playing=False):
    """Отправить прослушивание во все настроенные сервисы: now_playing — «сейчас играет»
    (Last.fm updateNowPlaying / ListenBrainz playing_now), иначе завершённое прослушивание.
    Ничего не настроено — {enabled: false}, без сети. Ошибка конкретного сервиса —
    в его поле ответа, остальные шлются дальше."""
    if not isinstance(track, dict):
        return {"enabled": False}
    d = _load_scrobble()
    lfm = d.get("lfm") if isinstance(d.get("lfm"), dict) else {}
    token = _lb_token()
    if not lfm.get("key") and not token:
        return {"enabled": False}
    if not str(track.get("title") or "").strip() or not str(track.get("artist") or "").strip():
        return {"enabled": True, "skipped": "нет артиста или названия"}
    res = {"enabled": True}
    if lfm.get("key"):
        try:
            _lfm_send(lfm, track, now_playing)
            res["lfm"] = "ok"
        except Exception as e:  # noqa: BLE001
            res["lfm"] = str(e)
    if token:
        try:
            _lb_submit(token, track, now_playing)
            res["lb"] = "ok"
        except Exception as e:  # noqa: BLE001
            res["lb"] = str(e)
    return res


