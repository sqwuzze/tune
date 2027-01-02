"""tune: хранение данных — атомарная запись JSON, локи, кэши, настройки.

Файлы данных меняются по схеме «прочитать → изменить → записать»: _DATA_LOCK
сериализует такие операции, _save_atomic защищает от повреждения файла.
Под _DATA_LOCK — только файловый ввод-вывод, сетевых вызовов нет.
"""
import json
import os
import tempfile
import threading
import time

from .config import (CONFIG_DIR, DEFAULT_SETTINGS, SETTINGS_FILE,
                     URL_CACHE_FILE, URL_CACHE_TTL)


SEARCH_CACHE: dict = {}
URL_CACHE: dict = {}            # video_url -> [ts, stream_url], переживает рестарты
_cache_lock = threading.Lock()
# Файлы данных меняются по схеме прочитать → изменить → записать: без сериализации
# одновременные запросы затирают друг друга (побеждает последний записавший).
# Один лок на все такие файлы; RLock — add_history внутри вызывает bump_plays.
# Под локом — только файловый ввод-вывод, сетевых вызовов там нет.
_DATA_LOCK = threading.RLock()


def _prune_cache(cache, ttl):
    """Вычистить из кэша просроченные записи (вызывается под _cache_lock).
    Снимок ключей защищает от вставок других потоков во время итерации."""
    now = time.time()
    dead = [k for k, v in list(cache.items())
            if not (isinstance(v, (list, tuple)) and v and isinstance(v[0], (int, float))
                    and now - v[0] < ttl)]
    for k in dead:
        cache.pop(k, None)


def _load_url_cache():
    # мутируем URL_CACHE на месте, а не переприсваиваем: другие модули держат на него ссылку
    try:
        data = json.loads(URL_CACHE_FILE.read_text(encoding="utf-8"))
        now = time.time()
        fresh = {k: v for k, v in data.items() if isinstance(v, list) and now - v[0] < URL_CACHE_TTL}
    except Exception:
        fresh = {}
    URL_CACHE.clear()
    URL_CACHE.update(fresh)


def _save_url_cache():
    try:
        with _cache_lock:
            _prune_cache(URL_CACHE, URL_CACHE_TTL)   # просрочка не копится в файле
            snap = dict(URL_CACHE)                   # дампим вне лока: файловый ввод-вывод под локом не держим
        _save_atomic(URL_CACHE_FILE, snap, indent=None)   # компактно, без отступов
    except Exception:
        pass
def _load(path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_atomic(path, data, indent=1):
    """Атомарная запись JSON: уникальный tmp-файл + replace. Безопасно из нескольких
    потоков (у каждого свой tmp; replace — атомарная операция файловой системы)."""
    CONFIG_DIR.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=indent)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _save(path, data):
    _save_atomic(path, data)


_SETTINGS_CACHE = None          # настройки в памяти; файл читаем один раз


def load_settings():
    global _SETTINGS_CACHE
    if _SETTINGS_CACHE is None:
        st = dict(DEFAULT_SETTINGS)
        try:
            user = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            if isinstance(user, dict):
                for k, v in user.items():
                    if k == "wave_platforms" and isinstance(v, dict):
                        st["wave_platforms"] = {**st["wave_platforms"], **v}
                    else:
                        st[k] = v
        except Exception:
            pass
        _SETTINGS_CACHE = st
    st = dict(_SETTINGS_CACHE)
    st["wave_platforms"] = dict(_SETTINGS_CACHE["wave_platforms"])   # копии — вызывающий не испортит кэш
    return st


def save_settings(st):
    global _SETTINGS_CACHE
    _save(SETTINGS_FILE, st)
    _SETTINGS_CACHE = None      # сброс кэша: следующий load_settings перечитает файл
