@echo off
chcp 65001 >nul
cd /d "%~dp0"
setlocal

set "VPY=.venv\Scripts\python.exe"
set "VYTDLP=.venv\Scripts\yt-dlp.exe"

if not exist "tune.py" (
  echo.
  echo tune: start-tune.bat должен лежать внутри папки репозитория,
  echo рядом с tune.py и requirements.txt.
  echo Скачай Source code из релиза или git clone, распакуй
  echo и запусти bat оттуда.
  pause
  exit /b 1
)

if exist "%VPY%" if exist "%VYTDLP%" goto run

echo tune: первый запуск — автоматическая установка

rem --- 1) Python: py / python / стандартная папка установки / winget ---
set "PYEXE="
where py >nul 2>nul && set "PYEXE=py"
if not defined PYEXE where python >nul 2>nul && set "PYEXE=python"
if not defined PYEXE for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%D\python.exe"

if not defined PYEXE (
  echo Python 3.10+ не найден. Пробую установить через winget...
  winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
  where py >nul 2>nul && set "PYEXE=py"
  if not defined PYEXE for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%D\python.exe"
)

if not defined PYEXE (
  echo.
  echo Не удалось установить Python автоматически. Установите Python 3.10+ вручную:
  echo   https://www.python.org/downloads/
  echo с галочкой "Add python.exe to PATH", затем запустите start-tune.bat ещё раз.
  pause
  exit /b 1
)

rem --- 2) виртуальное окружение ---
if not exist "%VPY%" (
  echo Создаю виртуальное окружение .venv...
  %PYEXE% -m venv .venv
)
"%VPY%" -m pip --version >nul 2>nul
if errorlevel 1 (
  echo Пересоздаю .venv (внутри нет pip)...
  %PYEXE% -m venv --clear .venv
)
if not exist "%VPY%" (
  echo Не удалось создать окружение .venv
  pause
  exit /b 1
)

rem --- 3) yt-dlp в venv (tune.py найдёт его через sys.prefix) ---
if not exist "%VYTDLP%" (
  echo Ставлю yt-dlp...
  "%VPY%" -m pip install --disable-pip-version-check -q yt-dlp
)

rem --- 4) опциональные пакеты (яндекс-музыка, метаданные) ---
echo Ставлю опциональные пакеты (yandex-music, mutagen)...
"%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 echo Предупреждение: опциональные пакеты не поставились — Яндекс Музыка и обложки будут недоступны.
if not exist "%VYTDLP%" echo Предупреждение: yt-dlp не поставился — YouTube Music и SoundCloud работать не будут.

:run
rem --- ярлык tune в меню Пуск и на рабочем столе (пересоздаётся при каждом запуске) ---
powershell -NoProfile -Command "$ws=New-Object -ComObject WScript.Shell; foreach($t in @((Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\tune.lnk'), ([Environment]::GetFolderPath('Desktop')+'\tune.lnk'))){ $sc=$ws.CreateShortcut($t); $sc.TargetPath='%~dp0start-tune.bat'; $sc.WorkingDirectory='%~dp0'; $sc.Description='tune - локальный музыкальный плеер'; $sc.Save() }"

rem --- браузер через пару секунд (серверу надо время подняться) ---
start "tune-browser" /min cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8787"

echo tune: открывай http://127.0.0.1:8787
"%VPY%" tune.py

pause