#!/usr/bin/env bash
# tune — запуск на Linux: при первом запуске создаёт .venv,
# ставит yt-dlp и опциональные пакеты, затем запускает плеер.
set -e
cd "$(dirname "$0")"

VPY=.venv/bin/python
VYTDLP=.venv/bin/yt-dlp

if [ ! -x "$VPY" ] || [ ! -x "$VYTDLP" ]; then
    echo "tune: первый запуск — автоматическая установка"

    if ! command -v python3 >/dev/null 2>&1; then
        echo "Python 3.10+ не найден. Установите его пакетным менеджером:"
        echo "  Debian/Ubuntu: sudo apt install python3 python3-venv"
        echo "  Fedora:        sudo dnf install python3"
        echo "  Arch:          sudo pacman -S python"
        exit 1
    fi

    if [ ! -x "$VPY" ] || ! "$VPY" -m pip --version >/dev/null 2>&1; then
        echo "Создаю виртуальное окружение .venv..."
        python3 -m venv --clear .venv
    fi
    if [ ! -x "$VYTDLP" ]; then
        echo "Ставлю yt-dlp..."
        "$VPY" -m pip install --disable-pip-version-check -q yt-dlp
    fi
    echo "Ставлю опциональные пакеты (yandex-music, mutagen)..."
    "$VPY" -m pip install --disable-pip-version-check -q -r requirements.txt
fi

echo "tune: открывай http://127.0.0.1:8787"
exec "$VPY" tune.py