"""tune: пути, константы и окружение.

Всё, что зависит от переменных окружения (TUNE_HOST, TUNE_PORT, TUNE_CONFIG,
TUNE_MUSIC), читается здесь при импорте — как и было в монолитном tune.py.
"""
import os
import sys
from pathlib import Path

__version__ = "2.0.0"

PROJECT_ROOT = Path(__file__).resolve().parent.parent   # корень проекта: рядом с пакетом лежат index.html, app.js, style.css
INDEX_HTML = PROJECT_ROOT / "index.html"
APP_JS = PROJECT_ROOT / "app.js"
STYLE_CSS = PROJECT_ROOT / "style.css"


HOST = os.getenv("TUNE_HOST", "127.0.0.1")   # TUNE_HOST=0.0.0.0 — доступ из локальной сети
try:
    PORT = int(os.getenv("TUNE_PORT", "8787"))
except ValueError:
    sys.exit("tune: TUNE_PORT должен быть числом (например, 8787)")
CONFIG_DIR = Path(os.getenv("TUNE_CONFIG", str(Path.home() / ".config" / "tune"))).expanduser()
PLAYLISTS_FILE = CONFIG_DIR / "playlists.json"
LIKES_FILE = CONFIG_DIR / "likes.json"
SETTINGS_FILE = CONFIG_DIR / "settings.json"
DEFAULT_SETTINGS = {
    "wave_platforms": {"yt": True, "sc": True, "ym": True},
    "versions": "all",          # all | no_mods | only_mods
    "volume": 0.8,              # громкость запоминается между сессиями
    "pitch": False,             # True = сохранять высоту голоса (без slowed-эффекта)
    "crossfade": 0,             # кроссфейд между треками в секундах; 0 — выключен (логика на фронте)
    "theme": "green",           # green | blue | pink — цветовая тема интерфейса
    "proxy": "",                # прокси для YouTube/SoundCloud: http://host:port или socks5://[user:pass@]host:port; пусто — выключен
    "lfm_key": "",              # Last.fm: ключ и секрет приложения (last.fm/api/account/create); пусто — скробблинг Last.fm выключен
    "lfm_secret": "",
    "lb_token": "",             # ListenBrainz: пользовательский токен (listenbrainz.org); пусто — выключен
}
PLAYER_FILE = CONFIG_DIR / "player.json"
MUSIC_DIR = Path(os.getenv("TUNE_MUSIC", Path.home() / "Music")).expanduser()
AUDIO_EXTS = {".mp3", ".flac", ".ogg", ".opus", ".m4a", ".wav", ".aac", ".webm", ".mp4"}
CACHE_TTL = 1800

URL_CACHE_FILE = CONFIG_DIR / "url_cache.json"
URL_CACHE_TTL = 3 * 3600        # ссылки googlevideo живут ~6ч; 3ч — безопасно
SC_CACHE_DIR = CONFIG_DIR / "cache"
_UA = "Mozilla/5.0 (X11; Linux x86_64) Firefox/143.0"
