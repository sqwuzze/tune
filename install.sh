#!/usr/bin/env bash
# tune: установщик (Linux/macOS). Два режима:
#
#   1) одной командой (скачает проект в ~/.local/share/tune, поставит всё
#      и сразу поднимет сервер):
#
#        curl -fsSL https://raw.githubusercontent.com/sqwuzze/tune/main/install.sh | sh
#
#   2) из папки проекта: ./install.sh — проект остаётся где лежит,
#      создаётся окружение и команда tune в ~/.local/bin.
#
# Скрипт намеренно POSIX: при «curl | sh» его может выполнять dash.

set -eu

REPO_URL="https://github.com/sqwuzze/tune.git"
INSTALL_DIR="${TUNE_INSTALL_DIR:-$HOME/.local/share/tune}"

# --- откуда ставим: из папки проекта (если рядом лежит проект) или клон ---
SCRIPT_DIR=""
# shellcheck disable=SC1007   # CPATH= перед cd — намеренно: гасим унаследованный CDPATH
case "$0" in
  *install.sh) SCRIPT_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" 2>/dev/null && pwd)" || SCRIPT_DIR="" ;;
esac

if [ -n "$SCRIPT_DIR" ] && [ -f "$SCRIPT_DIR/tune/__init__.py" ]; then
  HERE="$SCRIPT_DIR"
elif [ -f "./tune/__init__.py" ]; then
  HERE="$(pwd)"
else
  command -v git >/dev/null 2>&1 || {
    echo "tune: для установки нужен git (либо скачайте проект и запустите ./install.sh из его папки)." >&2
    exit 1
  }
  if [ -d "$INSTALL_DIR/.git" ]; then
    echo "tune: обновляю существующий $INSTALL_DIR ..."
    git -C "$INSTALL_DIR" pull --ff-only \
      || echo "tune: предупреждение — не обновилось; ставлю из существующей версии." >&2
  else
    echo "tune: качаю проект в $INSTALL_DIR ..."
    mkdir -p "$(dirname -- "$INSTALL_DIR")"
    rm -rf "$INSTALL_DIR"
    git clone --depth 1 "$REPO_URL" "$INSTALL_DIR"
  fi
  HERE="$INSTALL_DIR"
fi

[ -f "$HERE/tune/__init__.py" ] || {
  echo "tune: пакет tune/ не найден рядом с установщиком ($HERE)." >&2
  exit 1
}

# на случай архива без бит выполнения
chmod +x "$HERE/tune.sh" "$HERE/install.sh" 2>/dev/null || true

echo "tune: устанавливаюсь (первый запуск может занять минуту) ..."
TUNE_SETUP_ONLY=1 bash "$HERE/tune"

BIN="$HOME/.local/bin"
mkdir -p "$BIN"
if [ -e "$BIN/tune" ] && [ ! -L "$BIN/tune" ]; then
  mv "$BIN/tune" "$BIN/tune.bak"
  echo "tune: существующий $BIN/tune (не симлинк) перенесён в $BIN/tune.bak"
fi
ln -sfn "$HERE/tune.sh" "$BIN/tune"

echo "tune: команда установлена: $BIN/tune -> $HERE/tune"
case ":$PATH:" in
  *":$BIN:"*)
    ;;
  *)
    echo "" >&2
    echo "tune: внимание — $BIN не в PATH." >&2
    echo "tune: для bash/zsh добавьте строку в ~/.profile и перезапустите терминал:" >&2
    # shellcheck disable=SC2016   # печатаем буквальную строку-подсказку для пользователя, а не раскрываем $HOME
    echo '    export PATH="$HOME/.local/bin:$PATH"' >&2
    echo "tune: для fish: fish_add_path $BIN" >&2
    ;;
esac

# --- сразу поднимаем сервер (браузер откроется сам; остановить: tune stop) ---
echo "tune: запускаю плеер ..."
"$BIN/tune" || echo "tune: предупреждение — сервер не поднялся; попробуйте позже командой: tune" >&2