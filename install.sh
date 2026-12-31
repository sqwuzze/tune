#!/usr/bin/env bash
# tune: разовая установка (Linux/macOS).
#
#   1) проверяет Python 3.10+;
#   2) создаёт .venv в папке проекта, ставит yt-dlp (+ опционально yandex-music, mutagen);
#   3) кладёт команду tune в ~/.local/bin — после этого `tune` работает из любого места.
#
# Запуск: ./install.sh  (из папки проекта; можно запускать повторно,
# например после переноса проекта — симлинк укажет на новое место).

set -euo pipefail

SELF="$0"
REAL="$(readlink -f "$SELF" 2>/dev/null || realpath "$SELF" 2>/dev/null || echo "$SELF")"
HERE="$(cd "$(dirname "$REAL")" && pwd)"

[ -f "$HERE/tune.py" ] || {
  echo "tune: tune.py не найден — запустите ./install.sh из папки проекта." >&2
  exit 1
}

# на случай архива без бит выполнения
chmod +x "$HERE/tune" "$HERE/install.sh" 2>/dev/null || true

echo "tune: устанавливаюсь (первый запуск может занять минуту) ..."
TUNE_SETUP_ONLY=1 bash "$HERE/tune"

BIN="$HOME/.local/bin"
mkdir -p "$BIN"
if [ -e "$BIN/tune" ] && [ ! -L "$BIN/tune" ]; then
  mv "$BIN/tune" "$BIN/tune.bak"
  echo "tune: существующий $BIN/tune (не симлинк) перенесён в $BIN/tune.bak"
fi
ln -sfn "$HERE/tune" "$BIN/tune"

echo "tune: команда установлена: $BIN/tune -> $HERE/tune"
case ":$PATH:" in
  *":$BIN:"*)
    echo "tune: готово. Запускайте: tune"
    ;;
  *)
    echo "" >&2
    echo "tune: внимание — $BIN не в PATH." >&2
    echo "tune: добавьте строку в ~/.profile и перезапустите терминал:" >&2
    echo '    export PATH="$HOME/.local/bin:$PATH"' >&2
    echo "tune: или пока запускайте напрямую: $HERE/tune"
    ;;
esac