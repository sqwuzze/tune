# Установка tune и устранение проблем

[← README](../README.md) · описание функций — в [FEATURES.md](FEATURES.md)

## Что нужно

- **Python 3.10+** — проверить: `python3 --version`. Если нет:
  - Debian/Ubuntu: `sudo apt install python3 python3-venv`
  - Fedora: `sudo dnf install python3`
  - Arch: `sudo pacman -S python`
  - macOS: `brew install python`
  - Windows: [python.org](https://www.python.org/downloads/) (галочка «Add python.exe to PATH»)
- **ffmpeg** — для SoundCloud-треков, которые отдают только HLS (плеер докачивает
  их в кэш): Debian/Ubuntu `sudo apt install ffmpeg`, Fedora `sudo dnf install
  ffmpeg`, Arch `sudo pacman -S ffmpeg`, macOS `brew install ffmpeg`. Без ffmpeg
  такие треки не играют, но всё остальное (YouTube, прогрессивные треки
  SoundCloud, Яндекс Музыка, локальные файлы) работает как обычно. `tune`
  предупреждает при запуске, если ffmpeg не найден;
- интернет — плеер ищет и стримит музыку с YouTube/SoundCloud/Яндекса;
  если YouTube/SoundCloud заблокированы — в настройках плеера есть
  [обход через прокси](../README.md#доступ-через-прокси);
- ~50 МБ на окружение `.venv` + место на диске под кэш стримов (`~/.config/tune/cache`).

## Linux / macOS: установка

### Быстрая установка одной командой

```sh
curl -fsSL https://raw.githubusercontent.com/sqwuzze/tune/main/install.sh | sh
```

Скрипт сам скачает проект в `~/.local/share/tune`, создаст окружение,
поставит команду `tune` в `~/.local/bin` и сразу поднимет сервер
(браузер откроется сам). Повторный запуск той же команды обновляет установку.

### Установка из папки проекта

#### 1. Скачайте проект

```sh
git clone https://github.com/sqwuzze/tune.git
cd tune
```

Либо скачайте ZIP (зелёная кнопка **Code** → **Download ZIP**), распакуйте и
перейдите в папку. Папку можно держать где угодно и переносить куда угодно —
`install.sh` свяжет команду с тем местом, где проект лежит сейчас.

#### 2. Запустите установщик

```sh
./install.sh
```

Если ругается «Permission denied» — `bash install.sh`.

Что он делает:

1. проверяет Python 3.10+;
2. создаёт `.venv` в папке проекта и ставит `yt-dlp` (обязательно) +
   `yandex-music`, `mutagen` (опционально: Яндекс Музыка и обложки локальных файлов);
3. кладёт команду `tune` в `~/.local/bin` (симлинк на скрипт `tune` из проекта).

Скрипт можно запускать повторно в любой момент — например, после переноса
проекта в другую папку.

#### 3. Запустите

```sh
tune
```

Сервер поднимется в фоне, браузер сам откроет <http://127.0.0.1:8787>,
терминал останется свободным.

### Команда tune

| Команда          | Что делает                                              |
|------------------|---------------------------------------------------------|
| `tune`           | запустить (если уже работает — просто откроет браузер)  |
| `tune stop`      | остановить сервер                                       |
| `tune restart`   | перезапустить                                          |
| `tune status`    | работает ли и по какому адресу                         |
| `tune fg`        | запуск в переднем плане (остановка — Ctrl+C), для отладки |
| `tune update`    | обновить yt-dlp, пакеты и проект, перезапустить сервер |
| `tune help`      | справка                                                 |

При первом запуске `tune` сам создаёт окружение и ставит зависимости —
`install.sh` это лишь удобный способ сделать то же самое сразу и получить
команду в PATH.

Сервер работает в фоне: pid — в `~/.config/tune/tune.pid`, лог —
`~/.config/tune/server.log`.

### Если `tune: command not found`

Каталог `~/.local/bin` не попал в PATH. Для bash/zsh добавьте:

```sh
echo 'export PATH="$HOME/.local/bin:$PATH"' >> ~/.profile
```

и перезапустите терминал (или `source ~/.profile`).

Для fish (по умолчанию, например, в CachyOS):

```sh
fish_add_path ~/.local/bin
```

`./install.sh` при установке тоже подсказывает это, если заметит проблему.

### Ручная установка (без install.sh)

```sh
python3 -m venv .venv
.venv/bin/pip install yt-dlp
.venv/bin/pip install -r requirements.txt   # опционально: Яндекс Музыка, обложки
./tune                                      # или .venv/bin/python -m tune
```

## Windows: установка

1. Скачайте весь репозиторий: кнопка **Code → Download ZIP** на главной странице
   (или `git clone`) и распакуйте. Важно: `start-tune.bat` должен лежать рядом
   с папкой `tune/` — одиночный bat без проекта работать не может.
2. Двойной клик по `start-tune.bat`. При первом запуске он:
   - найдёт Python (если нет — поставит 3.12 через `winget`, иначе через
     установщик с python.org);
   - создаст `.venv` и поставит `yt-dlp`, `yandex-music`, `mutagen`;
   - раскидает ярлык `tune` в меню Пуск и на рабочий стол.
3. Браузер с <http://127.0.0.1:8787> откроется сам.
4. Дальше запускайте через ярлык `tune`. Закрытие окна консоли останавливает
   плеер.

Данные плеера — в `%USERPROFILE%\.config\tune`, локальная музыка —
в `%USERPROFILE%\Music`.

## Автозапуск (Linux)

### Сервис systemd (user)

При установке одной командой проект лежит в `~/.local/share/tune` — команды
ниже предполагają это (если ставили из своей папки, подставьте её путь):

```sh
mkdir -p ~/.config/systemd/user
cp ~/.local/share/tune/contrib/tune.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now tune
journalctl --user -u tune -f     # логи
```

`tune.service` уже настроен на `~/.local/share/tune`. Если проект лежит
в другом месте — поправьте `WorkingDirectory` и `ExecStart` в скопированном
`tune.service`. Остановить: `systemctl --user disable --now tune`.

### Ярлык меню

```sh
cp ~/.local/share/tune/contrib/tune.desktop ~/.local/share/applications/
```

Запускает браузер на <http://127.0.0.1:8787> (сервер при этом должен быть
поднят — командой `tune` или сервисом systemd).

## Обновление

Самый простой способ — одна команда:

```sh
tune update
```

Она обновит yt-dlp и опциональные пакеты в `.venv`, подтянет и сам проект
(`git pull --ff-only`, если папка — git-клон), покажет версию yt-dlp до/после
и перезапустит запущенный сервер. Аналог на Windows — `start-tune.bat update`.

Если ставили одной командой — можно просто повторить её, она подтянет свежий
проект:

```sh
curl -fsSL https://raw.githubusercontent.com/sqwuzze/tune/main/install.sh | sh
```

Или вручную:

```sh
cd tune
git pull                                  # либо распакуйте новый ZIP поверх старого
.venv/bin/pip install -U yt-dlp           # yt-dlp обновляйте в первую очередь — YouTube чинит API часто
./install.sh                              # обновит окружение и симлинк команды
```

## Удаление

```sh
rm ~/.local/bin/tune              # команда
rm -rf ~/.local/share/tune        # сам проект (при установке одной командой)
rm -rf ~/.config/tune             # ДАННЫЕ плеера: лайки, плейлисты, кэш (необратимо!)
```

Если проект распаковывали/клонировали вручную — удалите его папку вместо
`~/.local/share/tune`.

Если ставили сервис: `systemctl --user disable --now tune`, затем удалить
`~/.config/systemd/user/tune.service` и `systemctl --user daemon-reload`.

## Устранение проблем

### `tune: command not found`

`~/.local/bin` не в PATH — см. раздел [выше](#если-tune-command-not-found).
Быстрый обходной путь: запускайте `./tune` из папки проекта.

### `tune: не найден python3` / `нужен Python 3.10+`

Установите Python (команды для дистрибутивов — в начале файла). На
Debian/Ubuntu вместе с `python3` нужен пакет `python3-venv`.

### `не удалось создать .venv` / `ensurepip is not available`

```sh
sudo apt install python3-venv      # Debian/Ubuntu
./install.sh                       # повторить установку
```

### Треки не играют, «не удалось получить поток», ошибки поиска

YouTube/Яндекс регулярно ломают API — лечится обновлением `yt-dlp`
(при старте плеер сам предупредит, если yt-dlp устарел больше чем на 30 дней):

```sh
tune update                               # либо вручную: .venv/bin/pip install -U yt-dlp
```

Если и после обновления не играет — проверьте, что трек вообще есть на
YouTube/SoundCloud (плеер умеет искать «живой аналог» мёртвого трека сам).

### Не играет только SoundCloud / «не удалось получить поток» на треках SoundCloud

Скорее всего, не установлен `ffmpeg`: HLS-only треки плеер докачивает в кэш,
а это требует ffmpeg (при запуске `tune` об этом предупреждает). Установите его
(команды — в разделе [«Что нужно»](#что-нужно)) и выполните `tune restart`.

### YouTube Music / SoundCloud не открываются (заблокированы)

Включите прокси: «⚙ Настройки» → «Доступ через прокси» → укажите адрес, например
`http://127.0.0.1:10809` или `socks5://127.0.0.1:10808` (типичные порты
v2ray/xray). Поиск и воспроизведение пойдут через бэкенд, браузеру прокси
не нужен; пустое поле — обход выключен. Подробности — в
[README](../README.md#доступ-через-прокси). Если yt-dlp ругается на SOCKS5 —
доустановите пакет: `.venv/bin/pip install -r requirements.txt` (там `pysocks`).

### Яндекс Музыка не работает / не просит войти

- пакет не установлен: `.venv/bin/pip install -r requirements.txt` (без него
  Яндекс Музыка просто недоступна — сервер при этом работает, ошибки не пишет);

### `Address already in use` / порт 8787 занят

Либо плеер уже запущен (`tune status`), либо порт держит другая программа:

```sh
ss -tlnp | grep 8787               # кто занят
tune stop                          # если это tune
TUNE_PORT=9000 tune                # либо запуститься на другом порту
```

### Сервер не поднялся / сразу умер

Смотрите лог: `~/.config/tune/server.log`, либо запустите `tune fg` —
ошибки будут прямо в терминале.

### Яндекс Музыка не работает / не просит войти

- пакет не установлен: `.venv/bin/pip install -r requirements.txt`;
- вход: вкладка поиска → «Яндекс» → «войти через код Яндекса» → открыть ссылку
  и ввести код;
- токен хранится в `~/.config/tune/ym_token.json`, выход — кнопкой в интерфейсе;
- для стриминга нужна подтверждённая подписка Яндекс Музыки.

### Нет обложек и имён артистов у локальных файлов

Не установлен `mutagen`: `.venv/bin/pip install -r requirements.txt`
(или только `mutagen`).

### `.venv` сломан, «No module named ...», странные ошибки после обновления Python

Пересоздайте окружение:

```sh
rm -rf .venv && ./install.sh
```

### Папку с проектом перенесли или удалили

Симлинк `~/.local/bin/tune` ведёт в старое место. Запустите `./install.sh`
из новой папки — он переставит ссылку. Либо удалите битую команду:
`rm ~/.local/bin/tune`.

### Браузер не открылся автоматически

Откройте <http://127.0.0.1:8787> вручную — адрес всегда печатается при запуске
и виден в `tune status`.

### Windows: окно bat закрывается сразу

Запустите его из терминала (`cmd` в папке проекта), чтобы увидеть ошибку,
и проверьте, что `start-tune.bat` лежит рядом с папкой `tune/`.

### Windows: «не найден Python» / заглушка Microsoft Store

`start-tune.bat` сам пробует поставить Python (winget, затем python.org).
Если не вышло — установите вручную с [python.org](https://www.python.org/downloads/)
с галочкой «Add python.exe to PATH» и запустите bat ещё раз.

### Windows: SmartScreen / «неизвестное приложение»

«Подробнее» → «Выполнить в любом случае». Все скрипты открытые, их можно
прочитать в любом текстовом редакторе.

### Доступ с других устройств (телефон, компьютер друга)

```sh
tune stop
TUNE_HOST=0.0.0.0 tune
```

Плеер напечатает в логе адрес вида `http://192.168.x.x:8787` — его и
открывает другое устройство. Если включён брандмауэр, разрешите порт:
`sudo ufw allow 8787/tcp`.

⚠️ У плеера нет пароля: все, кто в вашей сети, получат доступ к лайкам,
плейлистам и токену Яндекс Музыки. Открывайте в сеть только доверенную
домашнюю/локальную сеть, не публичную.

### Где данные плеера? Как сбросить всё?

Лайки, плейлисты, история, статистика, кэш — обычные JSON-файлы в
`~/.config/tune` (переменная `TUNE_CONFIG`). Полный сброс:

```sh
tune stop && rm -rf ~/.config/tune
```

Локальная музыка берётся из `~/Music` (`TUNE_MUSIC`).

### Как сменить порт, каталог данных или музыки

Переменные окружения — таблица в [README](../README.md#настройки):
`TUNE_HOST`, `TUNE_PORT`, `TUNE_CONFIG`, `TUNE_MUSIC`. Пример:
`TUNE_PORT=9000 tune`.

---

Не работает что-то, чего нет в этом списке? Откройте issue:
<https://github.com/sqwuzze/tune/issues> — приложите вывод `tune status`
и последние строки `~/.config/tune/server.log`.