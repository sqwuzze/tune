"""tune: точка входа — предупреждения при старте и запуск сервера (python -m tune)."""
import shutil
from pathlib import Path

from .config import HOST, PORT, __version__
from .downloads import _load_downloads
from .net import YTDLP, _YTDLP_MAX_AGE_DAYS, _ytdlp_install_age
from .server import Handler, Server, _local_ip
from .storage import URL_CACHE, _load_url_cache


def main():
    _load_url_cache()
    _load_downloads()
    if not Path(YTDLP).exists():
        print(f"tune: yt-dlp не найден — установите (pip install yt-dlp) или скачайте с "
              f"https://github.com/yt-dlp/yt-dlp/releases")
    else:
        age = _ytdlp_install_age()
        if age is not None and age > _YTDLP_MAX_AGE_DAYS:
            print(f"tune: yt-dlp установлен {age} дн. назад — если YouTube/SoundCloud не играет,")
            print("tune: выполните tune update (YouTube и Яндекс регулярно ломают API)")
    if not shutil.which("ffmpeg"):
        print("tune: ffmpeg не найден — HLS-треки SoundCloud (которые браузер не ест) не смогут")
        print("tune: докачиваться в кэш. Установите: Debian/Ubuntu: sudo apt install ffmpeg · "
              "Fedora: sudo dnf install ffmpeg · macOS: brew install ffmpeg")
    srv = Server((HOST, PORT), Handler)
    print(f"tune {__version__}: http://{HOST}:{PORT} (кэш стримов: {len(URL_CACHE)} записей)")
    if HOST in ("0.0.0.0", "::"):
        ip = _local_ip()
        if ip:
            print(f"tune: из локальной сети — http://{ip}:{PORT}")
        else:
            print(f"tune: из локальной сети — http://<ip-этой-машины>:{PORT}")
    srv.serve_forever()
