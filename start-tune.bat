@echo off
rem tune — запуск плеера на Windows: ищет Python и запускает tune.py из папки скрипта
chcp 65001 >nul
cd /d "%~dp0"

where py >nul 2>nul
if not errorlevel 1 (
    py tune.py
    goto end
)

where python >nul 2>nul
if not errorlevel 1 (
    python tune.py
    goto end
)

echo Python не найден.
echo Установите Python 3.10+ с https://www.python.org/downloads/
echo и при установке отметьте галочку "Add python.exe to PATH".

:end
pause