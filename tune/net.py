"""tune: сеть и yt-dlp — прокси (включая собственный SOCKS5-туннель), запуск yt-dlp."""
import http.client
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

from .config import PROJECT_ROOT
from .storage import load_settings


def yt_dlp_age_days(site_dir):
    """Сколько дней установлен yt-dlp (по mtime его dist-info в site_dir) или None,
    если не найдено. Нужно для предупреждения «yt-dlp устарел» при старте."""
    best = None
    try:
        for d in Path(site_dir).glob("yt_dlp-*.dist-info"):
            try:
                mt = d.stat().st_mtime
            except OSError:
                continue
            if best is None or mt > best:
                best = mt
    except OSError:
        return None
    if best is None:
        return None
    return max(0, int((time.time() - best) // 86400))


def _ytdlp_install_age():
    """Возраст установки yt-dlp в днях: ищем dist-info в venv сервера и рядом с самим
    бинарником. None — метаданных нет (например, системная установка без dist-info):
    тогда при старте просто молчим, угадывать не будем."""
    candidates = []
    if sys.prefix != sys.base_prefix:                       # сервер запущен из venv
        if os.name == "nt":
            candidates.append(Path(sys.prefix) / "Lib" / "site-packages")
        else:
            candidates += sorted((Path(sys.prefix) / "lib").glob("python*/site-packages"))
    env = Path(YTDLP).resolve().parent.parent               # .../bin/yt-dlp → корень окружения
    if os.name == "nt":
        candidates.append(env / "Lib" / "site-packages")
    else:
        candidates += sorted((env / "lib").glob("python*/site-packages"))
    ages = [a for a in (yt_dlp_age_days(d) for d in candidates) if a is not None]
    return min(ages) if ages else None                      # самая свежая установка


def _find_ytdlp():
    """yt-dlp: сначала из venv, в котором запущен сервер (иначе системныйyt-dlp
    из PATH затенял бы свежий), затем PATH, рядом со скриптом, из ~/.local/bin."""
    name = "yt-dlp.exe" if os.name == "nt" else "yt-dlp"
    bindir = "Scripts" if os.name == "nt" else "bin"
    if sys.prefix != sys.base_prefix:                # работаем внутри venv
        p = Path(sys.prefix) / bindir / name
        if p.exists():
            return str(p)
    found = shutil.which("yt-dlp")
    if found:
        return found
    here = PROJECT_ROOT                          # в пакете __file__ — net.py; yt-dlp ищем в корне проекта
    for p in (here / name, Path(sys.prefix) / bindir / name, Path.home() / ".local/bin" / name):
        if p.exists():
            return str(p)
    return str(Path.home() / ".local/bin" / name)   # не найден — сообщение ниже
YTDLP = _find_ytdlp()
_YT_SEM = threading.Semaphore(4)          # не даём yt-dlp-процессам душить сеть/cpu
_YTDLP_MAX_AGE_DAYS = 30                  # старше — при старте предупреждаем обновить
def get_proxy():
    """Прокси для YouTube/SoundCloud из настроек (пусто — выключен). Читается на лету:
    смена в настройках действует сразу, перезапуск не нужен."""
    return str(load_settings().get("proxy") or "").strip()


def _proxy_url(p):
    """Адрес прокси с протоколом: «host:port» считаем http (так же делает yt-dlp)."""
    return p if "://" in p else "http://" + p


def _ytdlp_cmd(args):
    """Команда yt-dlp: прокси из настроек подставляется, если задан — одна точка на все вызовы."""
    cmd = [YTDLP]
    p = get_proxy()
    if p:
        cmd += ["--proxy", _proxy_url(p)]
    return cmd + list(args)


def ytdlp(args, timeout=90):
    with _YT_SEM:
        return subprocess.run(_ytdlp_cmd(args), capture_output=True, text=True, timeout=timeout)


def _socks5_recv(s, n):
    """Ровно n байт из сокета (для рукопожатия SOCKS5)."""
    buf = b""
    while len(buf) < n:
        chunk = s.recv(n - len(buf))
        if not chunk:
            raise OSError("socks5: прокси закрыл соединение во время рукопожатия")
        buf += chunk
    return buf


_SOCKS5_REP = {
    1: "socks5: прокси отклонил запрос (ошибка сервера)",
    2: "socks5: подключение запрещено правилом",
    3: "socks5: сеть недоступна",
    4: "socks5: хост недоступен",
    5: "socks5: соединение отклонено",
    6: "socks5: TTL истёк",
    7: "socks5: команда не поддерживается",
    8: "socks5: тип адреса не поддерживается",
}


def _socks5_connect(proxy_host, proxy_port, host, port, user=None, password=None, timeout=20):
    """SOCKS5-туннель до (host, port) через прокси (RFC 1928), чистый stdlib — без PySocks.
    Домен передаём прокси как есть (ATYP=0x03): DNS резолвит прокси, а не эта машина.
    Методы: без авторизации (0x00) и user/pass (0x02)."""
    s = socket.create_connection((proxy_host, proxy_port), timeout=timeout)
    try:
        methods = b"\x00\x02" if user is not None else b"\x00"   # 0x00 — без авторизации, 0x02 — user/pass
        s.sendall(b"\x05" + bytes([len(methods)]) + methods)
        ver, method = _socks5_recv(s, 2)
        if ver != 5:
            raise OSError("socks5: прокси ответил версией %d вместо 5" % ver)
        if method == 0xFF:
            raise OSError("socks5: прокси не поддерживает доступные методы авторизации")
        if method == 0x02:
            u, p = user.encode("utf-8"), (password or "").encode("utf-8")
            s.sendall(b"\x01" + bytes([len(u)]) + u + bytes([len(p)]) + p)
            _, status = _socks5_recv(s, 2)
            if status != 0x00:
                raise OSError("socks5: прокси отклонил логин/пароль")
        try:
            host_b = host.encode("idna")
        except UnicodeError:
            host_b = host.encode("utf-8")
        s.sendall(b"\x05\x01\x00\x03" + bytes([len(host_b)]) + host_b + bytes([port >> 8, port & 0xFF]))
        _, rep, _, atyp = _socks5_recv(s, 4)
        if rep != 0x00:
            raise OSError(_SOCKS5_REP.get(rep, "socks5: прокси не смог подключиться (код %d)" % rep))
        if atyp == 1:
            rest = 4
        elif atyp == 3:
            rest = _socks5_recv(s, 1)[0]
        elif atyp == 4:
            rest = 16
        else:
            raise OSError("socks5: неизвестный тип адреса %d" % atyp)
        _socks5_recv(s, rest + 2)               # остаток bound-адреса и порт — не нужны, но дочитать обязаны
        return s
    except BaseException:
        s.close()
        raise


def _socks5_opener(proxy, timeout):
    """Opener urllib, ведущий соединения через SOCKS5-туннель. Классы соединения
    подключаем точечно (http_open/https_open) — глобально сокеты не подменяем,
    трафик Яндекса прокси-обходом не затрагивается."""
    u = urllib.parse.urlparse(proxy)
    phost, pport = u.hostname or "", u.port or 1080
    puser, ppass = u.username, u.password

    class _HTTP(http.client.HTTPConnection):
        def _new_conn(self):
            return _socks5_connect(phost, pport, self.host, self.port, puser, ppass, self.timeout or timeout)

    class _HTTPS(http.client.HTTPSConnection):
        def _new_conn(self):
            sock = _socks5_connect(phost, pport, self.host, self.port, puser, ppass, self.timeout or timeout)
            self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
            return self.sock

    class _HTTPHandler(urllib.request.HTTPHandler):
        def http_open(self, req):
            return self.do_open(_HTTP, req)

    class _HTTPSHandler(urllib.request.HTTPSHandler):
        def https_open(self, req):
            return self.do_open(_HTTPS, req, context=self._context)

    return urllib.request.build_opener(_HTTPHandler(), _HTTPSHandler())


def _open_url(req, timeout=20):
    """urlopen с учётом прокси из настроек: http/https — штатный ProxyHandler,
    socks5 — собственный туннель (_socks5_opener). Без прокси — обычный urlopen.
    Для запросов, которым нужен обход (SoundCloud API, lrclib, стрим звука)."""
    p = get_proxy()
    if not p:
        return urllib.request.urlopen(req, timeout=timeout)
    if _proxy_url(p).startswith("socks5://"):
        return _socks5_opener(p, timeout).open(req, timeout=timeout)
    pu = _proxy_url(p)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({"http": pu, "https": pu}))
    return opener.open(req, timeout=timeout)
