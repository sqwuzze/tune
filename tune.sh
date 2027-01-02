#!/usr/bin/env bash
# tune — локальный музыкальный плеер: запуск/остановка сервера.
#
# Использование:
#   tune             поднять сервер в фоне и открыть браузер
#   tune stop        остановить сервер
#   tune restart     перезапустить
#   tune status      запущен ли, по какому адресу
#   tune fg          запуск в переднем плане (остановка — Ctrl+C)
#
# При первом запуске создаёт .venv рядом со скриптом и ставит yt-dlp
# (+ опционально yandex-music, mutagen). Подробно — docs/INSTALL.md.

set -euo pipefail

# --- где лежит лаунчер (идём по симлинкам: ~/.local/bin/tune → <проект>/tune) ---
SELF="$0"
REAL="$(readlink -f "$SELF" 2>/dev/null || realpath "$SELF" 2>/dev/null || echo "$SELF")"
HERE="$(cd "$(dirname "$REAL")" && pwd)"

die() { echo "tune: $*" >&2; exit 1; }

[ -f "$HERE/tune/__init__.py" ] || die "пакет tune/ не найден рядом с лаунчером ($HERE). Запустите ./install.sh из папки проекта."

HOST="${TUNE_HOST:-127.0.0.1}"
PORT="${TUNE_PORT:-8787}"
CHK_HOST="$HOST"
[ "$CHK_HOST" = "0.0.0.0" ] && CHK_HOST="127.0.0.1"
URL="http://$CHK_HOST:$PORT"
CONF="${TUNE_CONFIG:-$HOME/.config/tune}"
PIDFILE="$CONF/tune.pid"
LOGFILE="$CONF/server.log"
VPY="$HERE/.venv/bin/python"

usage() {
  cat <<'EOF'
Использование: tune [команда]

  tune            поднять сервер в фоне и открыть браузер
  tune stop       остановить сервер
  tune restart    перезапустить
  tune status     запущен ли, по какому адресу
  tune fg         запуск в переднем плане (остановка — Ctrl+C)
  tune update     обновить yt-dlp, пакеты и проект, перезапустить сервер
  tune help       эта справка

Переменные окружения: TUNE_HOST, TUNE_PORT, TUNE_CONFIG, TUNE_MUSIC (см. README).
EOF
}

# сервер отвечает на порту? (/dev/tcp — в bash по умолчанию; запасной вариант — python3)
server_up() {
  if (exec 3<>"/dev/tcp/$CHK_HOST/$PORT") 2>/dev/null; then return 0; fi
  if command -v python3 >/dev/null 2>&1; then
    python3 -c "
import socket, sys
s = socket.socket(); s.settimeout(1)
sys.exit(0 if s.connect_ex(('$CHK_HOST', $PORT)) == 0 else 1)" 2>/dev/null
  fi
  return 1
}

# pid запущенного нами сервера (из pid-файла; проверяем, что процесс жив и это он)
server_pid() {
  local pid
  [ -f "$PIDFILE" ] || return 1
  pid="$(head -n1 "$PIDFILE" 2>/dev/null)" || return 1
  case "$pid" in ''|*[!0-9]*) return 1 ;; esac
  kill -0 "$pid" 2>/dev/null || return 1
  if [ -r "/proc/$pid/cmdline" ]; then
    local cmdline
    cmdline="$(tr '\0' ' ' < "/proc/$pid/cmdline")"
    case "$cmdline" in
      *-m\ tune*) ;;
      *) return 1 ;;                          # pid уже занят другим процессом
    esac
  fi
  printf '%s\n' "$pid"
}

open_browser() {
  if command -v xdg-open >/dev/null 2>&1; then
    nohup xdg-open "$URL" >/dev/null 2>&1 &
    return
  fi
  if [ "$(uname)" = "Darwin" ] && command -v open >/dev/null 2>&1; then
    nohup open "$URL" >/dev/null 2>&1 &
    return
  fi
  if [ -n "${BROWSER:-}" ] && command -v "${BROWSER%% *}" >/dev/null 2>&1; then
    # shellcheck disable=SC2086   # BROWSER может содержать аргументы («firefox -new-window») — намеренно без кавычек
    nohup $BROWSER "$URL" >/dev/null 2>&1 &
    return
  fi
  local b
  for b in firefox zen chromium chromium-browser google-chrome; do
    if command -v "$b" >/dev/null 2>&1; then
      nohup "$b" "$URL" >/dev/null 2>&1 &
      return
    fi
  done
  echo "tune: откройте в браузере: $URL"
}

# окружение: python 3.10+ → .venv → yt-dlp (+ опциональные пакеты при первом создании)
ensure_env() {
  local py
  py="$(command -v python3 || command -v python || true)"
  [ -n "$py" ] || die "не найден python3. Установите Python 3.10+:
  Debian/Ubuntu: sudo apt install python3 python3-venv
  Fedora:        sudo dnf install python3
  Arch:          sudo pacman -S python
  macOS:         brew install python"
  "$py" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null \
    || die "нужен Python 3.10+ (найден: $("$py" --version 2>&1))."
  if [ ! -x "$VPY" ]; then
    echo "tune: первый запуск — создаю виртуальное окружение .venv ..."
    "$py" -m venv "$HERE/.venv" \
      || die "не удалось создать .venv. Debian/Ubuntu: sudo apt install python3-venv"
    echo "tune: ставлю yt-dlp ..."
    "$VPY" -m pip install --disable-pip-version-check -q yt-dlp \
      || die "не удалось установить yt-dlp (проверьте интернет-соединение)."
    echo "tune: ставлю опциональные пакеты (yandex-music, mutagen) ..."
    "$VPY" -m pip install --disable-pip-version-check -q -r "$HERE/requirements.txt" \
      || echo "tune: предупреждение — опциональные пакеты не встали (Яндекс Музыка, обложки). Плеер работает и без них."
  fi
  if [ ! -x "$HERE/.venv/bin/yt-dlp" ]; then
    echo "tune: ставлю yt-dlp ..."
    "$VPY" -m pip install --disable-pip-version-check -q yt-dlp \
      || die "не удалось установить yt-dlp."
    echo "tune: ставлю опциональные пакеты (yandex-music, mutagen) ..."
    "$VPY" -m pip install --disable-pip-version-check -q -r "$HERE/requirements.txt" \
      || echo "tune: предупреждение — опциональные пакеты не встали (Яндекс Музыка, обложки). Плеер работает и без них."
  fi
  if ! command -v ffmpeg >/dev/null 2>&1; then
    echo "tune: предупреждение — ffmpeg не найден: HLS-треки SoundCloud не смогут скачиваться в кэш." >&2
    echo "tune: Debian/Ubuntu: sudo apt install ffmpeg · Fedora: sudo dnf install ffmpeg · Arch: sudo pacman -S ffmpeg · macOS: brew install ffmpeg" >&2
  fi
}

cmd_start() {
  ensure_env
  mkdir -p "$CONF"
  # не даём логу расти бесконечно: больше 5 МБ — сдвигаем в server.log.1
  if [ -f "$LOGFILE" ] && [ "$(wc -c <"$LOGFILE" 2>/dev/null || echo 0)" -gt 5242880 ]; then
    mv -f "$LOGFILE" "$LOGFILE.1"
  fi
  if server_up; then
    echo "tune: уже запущен: $URL"
    open_browser
    return
  fi
  PYTHONPATH="$HERE" nohup "$VPY" -u -m tune >>"$LOGFILE" 2>&1 </dev/null &
  local pid=$! ok=0
  echo "$pid" > "$PIDFILE"
  echo "tune: поднимаю сервер (лог: $LOGFILE) ..."
  for _ in $(seq 1 40); do
    if server_up; then ok=1; break; fi
    if ! kill -0 "$pid" 2>/dev/null; then
      rm -f "$PIDFILE"
      echo "tune: сервер не запустился. Последние строки лога:" >&2
      tail -n 15 "$LOGFILE" >&2 || true
      exit 1
    fi
    sleep 0.25
  done
  if [ "$ok" != 1 ]; then
    rm -f "$PIDFILE"
    echo "tune: сервер не поднялся за 10 секунд — $URL (лог: $LOGFILE)" >&2
    exit 1
  fi
  if [ "$HOST" = "0.0.0.0" ]; then
    echo "tune: слушает все интерфейсы: $URL и адрес вашей машины в сети (см. лог)"
  else
    echo "tune: работает: $URL (остановить: tune stop)"
  fi
  open_browser
}

cmd_stop() {
  local pid
  if pid="$(server_pid)"; then
    kill "$pid" 2>/dev/null || true
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      kill -0 "$pid" 2>/dev/null || break
      sleep 0.2
    done
    if kill -0 "$pid" 2>/dev/null; then kill -9 "$pid" 2>/dev/null || true; fi
    rm -f "$PIDFILE"
    echo "tune: сервер остановлен"
    return
  fi
  if server_up; then
    echo "tune: на порту $PORT кто-то есть, но pid-файл потерян ($CONF)." >&2
    if command -v pkill >/dev/null 2>&1 && pkill -f -- "$VPY -u -m tune" 2>/dev/null; then
      echo "tune: остановлен через pkill"
    else
      echo "tune: скорее всего порт занят другой программой (проверьте: tune status)." >&2
    fi
    rm -f "$PIDFILE"
    return
  fi
  echo "tune: не запущен"
}

cmd_status() {
  local pid
  if pid="$(server_pid)"; then
    echo "tune: работает (pid $pid): $URL"
  elif server_up; then
    echo "tune: на порту $PORT кто-то отвечает, но это не процесс tune (нет pid-файла в $CONF)"
  else
    echo "tune: не запущен"
  fi
}

cmd_fg() {
  ensure_env
  if server_up; then
    echo "tune: сервер уже запущен: $URL — сначала выполните tune stop." >&2
    exit 1
  fi
  cd "$HERE"
  exec "$VPY" -u -m tune
}

cmd_update() {
  # 1) сам проект: если это git-клон — подтянуть (то же, что делает повторный install.sh)
  if [ -d "$HERE/.git" ]; then
    if command -v git >/dev/null 2>&1; then
      echo "tune: обновляю проект (git pull --ff-only) ..."
      git -C "$HERE" pull --ff-only \
        || echo "tune: предупреждение — git pull не удался (локальные изменения?); продолжаю с зависимостями." >&2
    else
      echo "tune: предупреждение — git не найден, проект не обновляю." >&2
    fi
  fi
  # 2) зависимости в .venv: yt-dlp обязателен, опциональные — по желанию
  [ -x "$VPY" ] || die "нет окружения $HERE/.venv — сначала запустите tune или ./install.sh"
  local ytdlp="$HERE/.venv/bin/yt-dlp" before after
  before="$("$ytdlp" --version 2>/dev/null || echo '?')"
  echo "tune: обновляю yt-dlp (сейчас: $before) ..."
  "$VPY" -m pip install --disable-pip-version-check -q -U yt-dlp \
    || die "не удалось обновить yt-dlp (проверьте интернет-соединение)."
  echo "tune: обновляю опциональные пакеты (yandex-music, mutagen) ..."
  "$VPY" -m pip install --disable-pip-version-check -q -U -r "$HERE/requirements.txt" \
    || echo "tune: предупреждение — опциональные пакеты не обновились. Плеер работает и без них." >&2
  after="$("$ytdlp" --version 2>/dev/null || echo '?')"
  if [ "$before" = "$after" ]; then
    echo "tune: yt-dlp уже свежий: $after"
  else
    echo "tune: yt-dlp $before → $after"
  fi
  # 3) сервер перезапускаем: mutagen/yandex-music импортированы в его процесс
  if server_up; then
    echo "tune: перезапускаю сервер ..."
    cmd_stop
    cmd_start
  else
    echo "tune: готово (сервер не был запущен)"
  fi
}

cmd="${1:-start}"

# режим «только подготовить окружение» — так делает install.sh
if [ -n "${TUNE_SETUP_ONLY:-}" ] && [ "$cmd" = "start" ]; then
  ensure_env
  echo "tune: окружение готово: $HERE/.venv"
  exit 0
fi

case "$cmd" in
  start)              cmd_start ;;
  stop)               cmd_stop ;;
  restart)            cmd_stop; cmd_start ;;
  update)             cmd_update ;;
  status)             cmd_status ;;
  fg|--fg|-f)         cmd_fg ;;
  help|--help|-h)     usage ;;
  *) echo "tune: неизвестная команда: $cmd" >&2; usage >&2; exit 2 ;;
esac