@echo off
setlocal
cd /d "%~dp0"

set "VPY=.venv\Scripts\python.exe"
set "VYTDLP=.venv\Scripts\yt-dlp.exe"

if not exist "tune\__init__.py" goto no_repo
if /i "%~1"=="update" goto update
if exist "%VPY%" if exist "%VYTDLP%" goto run

echo tune: first run - automatic install

rem --- 1) find a WORKING Python: py launcher / python in PATH / standard folder ---
set "PYEXE="
where py >nul 2>nul
if not errorlevel 1 set "PYEXE=py"
if defined PYEXE goto verify_python
where python >nul 2>nul
if not errorlevel 1 set "PYEXE=python"
if defined PYEXE goto verify_python
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%D\python.exe"
if defined PYEXE goto verify_python

rem --- 1b) nothing usable found - install Python automatically ---
:install_python
set "TRIED_INSTALL=1"
echo tune: no working Python found - installing Python 3.12 automatically...
echo tune: this takes a few minutes, please wait.
where winget >nul 2>nul
if errorlevel 1 goto install_python_web
echo tune: installing via winget ...
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
where py >nul 2>nul
if not errorlevel 1 set "PYEXE=py"
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%D\python.exe"
if defined PYEXE goto verify_python

rem --- 1c) winget did not help - download the installer from python.org ---
:install_python_web
echo tune: downloading Python installer from python.org ...
powershell -NoProfile -Command "$ProgressPreference='SilentlyContinue'; Invoke-WebRequest -Uri 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-amd64.exe' -OutFile (Join-Path $env:TEMP 'tune-python-installer.exe')"
if not exist "%TEMP%\tune-python-installer.exe" goto no_python
echo tune: installing Python silently (for current user only) ...
"%TEMP%\tune-python-installer.exe" /quiet InstallAllUsers=0 PrependPath=1 Include_launcher=1 Include_test=0
set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not exist "%PYEXE%" for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%D\python.exe"

:verify_python
if not defined PYEXE goto no_python
"%PYEXE%" --version >nul 2>nul
if errorlevel 1 goto python_broken
echo tune: using Python:
"%PYEXE%" --version
goto python_done

:python_broken
if defined TRIED_INSTALL goto no_python
echo tune: the Python found does not work (maybe a Microsoft Store stub)
echo tune: - trying to install a real Python instead...
goto install_python

:python_done

rem --- 2) virtual environment ---
if not exist "%VPY%" (
  echo tune: creating virtual environment .venv ...
  "%PYEXE%" -m venv .venv
)
"%VPY%" -m pip --version >nul 2>nul
if errorlevel 1 (
  echo tune: pip is missing inside .venv - recreating ...
  "%PYEXE%" -m venv --clear .venv
)
if not exist "%VPY%" (
  echo tune: failed to create .venv
  echo tune: Python used: %PYEXE%
  "%PYEXE%" --version 2>nul
  goto end_err
)

rem --- 3) yt-dlp into venv (the tune package finds it via sys.prefix) ---
if not exist "%VYTDLP%" (
  echo tune: installing yt-dlp ...
  "%VPY%" -m pip install --disable-pip-version-check -q yt-dlp
)

rem --- 4) optional packages (yandex music, metadata) ---
echo tune: installing optional packages (yandex-music, mutagen) ...
"%VPY%" -m pip install --disable-pip-version-check -q -r requirements.txt
if errorlevel 1 echo tune: WARNING - optional packages failed to install.
if not exist "%VYTDLP%" echo tune: WARNING - yt-dlp failed to install.

:run
rem --- shortcut "tune" in Start Menu and on Desktop (recreated every run) ---
powershell -NoProfile -Command "$ws=New-Object -ComObject WScript.Shell; foreach($t in @((Join-Path $env:APPDATA 'Microsoft\Windows\Start Menu\Programs\tune.lnk'), ([Environment]::GetFolderPath('Desktop')+'\tune.lnk'))){ $sc=$ws.CreateShortcut($t); $sc.TargetPath='%~dp0start-tune.bat'; $sc.WorkingDirectory='%~dp0'; $sc.Description='tune - local music player'; $sc.Save() }"

rem --- open browser in a couple of seconds (server needs time to start) ---
start "tune-browser" /min cmd /c "timeout /t 2 /nobreak >nul & start http://127.0.0.1:8787"

echo tune: running on http://127.0.0.1:8787 - close this window to stop
"%VPY%" -m tune

pause
exit /b 0

:update
rem --- update mode: yt-dlp + optional packages (+ project itself, if git clone) ---
if not exist "%VPY%" (
  echo tune: .venv not found - run start-tune.bat without arguments first.
  goto end_err
)
if exist ".git\*" (
  echo tune: updating project (git pull --ff-only) ...
  git pull --ff-only
  if errorlevel 1 echo tune: WARNING - git pull failed (local changes?). Continuing anyway.
)
echo tune: updating yt-dlp ...
"%VPY%" -m pip install --disable-pip-version-check -q -U yt-dlp
if errorlevel 1 (
  echo tune: WARNING - yt-dlp failed to update. Check your internet connection.
  goto end_err
)
"%VYTDLP%" --version
echo tune: updating optional packages (yandex-music, mutagen) ...
"%VPY%" -m pip install --disable-pip-version-check -q -U -r requirements.txt
if errorlevel 1 echo tune: WARNING - optional packages failed to update. The player works without them.
echo tune: done. If the player is running, close this window and run start-tune.bat again.
pause
exit /b 0

:no_repo
echo.
echo tune: start-tune.bat must be inside the repository folder,
echo next to the tune folder and requirements.txt.
echo On the repository page press the green Code button and
echo "Download ZIP", unzip it, then run start-tune.bat from there.
goto end_err

:no_python
echo.
echo tune: could not install Python automatically.
echo Install Python 3.10+ manually from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" in the installer,
echo then run start-tune.bat again.
goto end_err

:end_err
echo.
pause
exit /b 1