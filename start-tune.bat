@echo off
setlocal
cd /d "%~dp0"

set "VPY=.venv\Scripts\python.exe"
set "VYTDLP=.venv\Scripts\yt-dlp.exe"

if not exist "tune.py" goto no_repo
if exist "%VPY%" if exist "%VYTDLP%" goto run

echo tune: first run - automatic install

rem --- 1) find Python: py launcher / python in PATH / standard install folder ---
set "PYEXE="
where py >nul 2>nul
if not errorlevel 1 set "PYEXE=py"
if defined PYEXE goto python_ok
where python >nul 2>nul
if not errorlevel 1 set "PYEXE=python"
if defined PYEXE goto python_ok
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%D\python.exe"
if defined PYEXE goto python_ok

echo tune: Python 3.10+ not found. Trying winget install...
winget install -e --id Python.Python.3.12 --silent --accept-package-agreements --accept-source-agreements
where py >nul 2>nul
if not errorlevel 1 set "PYEXE=py"
if defined PYEXE goto python_ok
for /d %%D in ("%LOCALAPPDATA%\Programs\Python\Python3*") do if exist "%%D\python.exe" set "PYEXE=%%D\python.exe"
if defined PYEXE goto python_ok

echo.
echo tune: could not install Python automatically.
echo Install Python 3.10+ manually from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH", then run start-tune.bat again.
goto end_err

:python_ok
rem --- make sure the found Python actually works (Store stub fails here) ---
%PYEXE% --version >nul 2>nul
if errorlevel 1 goto broken_python
echo tune: using Python:
%PYEXE% --version

rem --- 2) virtual environment ---
if not exist "%VPY%" (
  echo tune: creating virtual environment .venv ...
  %PYEXE% -m venv .venv
)
"%VPY%" -m pip --version >nul 2>nul
if errorlevel 1 (
  echo tune: pip is missing inside .venv - recreating ...
  %PYEXE% -m venv --clear .venv
)
if not exist "%VPY%" (
  echo tune: failed to create .venv
  echo tune: Python used: %PYEXE%
  %PYEXE% --version 2>nul
  goto end_err
)

rem --- 3) yt-dlp into venv (tune.py finds it via sys.prefix) ---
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
"%VPY%" tune.py

pause
exit /b 0

:no_repo
echo.
echo tune: start-tune.bat must be inside the repository folder,
echo next to tune.py and requirements.txt.
echo On the repository page press the green Code button and
echo "Download ZIP", unzip it, then run start-tune.bat from there.
goto end_err

:broken_python
echo.
echo tune: the Python found does not actually work - this is most likely
echo the Microsoft Store stub, not a real Python.
echo Install a real Python 3.10+ from https://www.python.org/downloads/
echo and tick "Add python.exe to PATH" in the installer,
echo then run start-tune.bat again.
goto end_err

:end_err
echo.
pause
exit /b 1