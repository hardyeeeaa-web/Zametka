@echo off
cd /d "%~dp0"
set PY=
py -3.12 --version >nul 2>nul && set PY=py -3.12
if "%PY%"=="" py -3.11 --version >nul 2>nul && set PY=py -3.11
if "%PY%"=="" where python >nul 2>nul && set PY=python
if "%PY%"=="" (
  echo Python was not found.
  echo Install Python 3.12 from python.org, tick "Add Python to PATH", then run this file again.
  pause
  exit /b 1
)

if exist .venv\Scripts\python.exe (
  .venv\Scripts\python -c "import PySide6, vosk, sounddevice" >nul 2>nul
  if errorlevel 1 rmdir /s /q .venv
)

if not exist .venv\Scripts\pythonw.exe (
  echo First start: installing libraries, please wait a few minutes...
  %PY% -m venv .venv
  if errorlevel 1 goto fail
  .venv\Scripts\python -m pip install --upgrade pip
  .venv\Scripts\python -m pip install PySide6
  if errorlevel 1 goto fail
  .venv\Scripts\python -m pip install vosk sounddevice
  if errorlevel 1 goto fail
)
start "" .venv\Scripts\pythonw.exe main.py
exit /b 0

:fail
rmdir /s /q .venv 2>nul
echo.
echo Installation failed. Check the internet connection.
echo Python 3.13/3.14 is too new for vosk - install Python 3.12 from python.org.
pause
exit /b 1
