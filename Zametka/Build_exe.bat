@echo off
cd /d "%~dp0"
set PY=
py -3.12 --version >nul 2>nul && set PY=py -3.12
if "%PY%"=="" py -3.11 --version >nul 2>nul && set PY=py -3.11
if "%PY%"=="" where python >nul 2>nul && set PY=python
if "%PY%"=="" (
  echo Python was not found. Install Python 3.12 from python.org first.
  pause
  exit /b 1
)
echo Using: %PY%
%PY% --version

echo Recreating clean environment...
rmdir /s /q .venv 2>nul
rmdir /s /q build 2>nul
rmdir /s /q dist 2>nul
%PY% -m venv .venv
if errorlevel 1 goto fail

.venv\Scripts\python -m pip install --upgrade pip
.venv\Scripts\python -m pip install PySide6
if errorlevel 1 goto fail
.venv\Scripts\python -m pip install vosk sounddevice
if errorlevel 1 goto fail
.venv\Scripts\python -m pip install pyinstaller
if errorlevel 1 goto fail

echo Checking libraries...
.venv\Scripts\python -c "import PySide6, vosk, sounddevice; print('Libraries OK')"
if errorlevel 1 goto fail

.venv\Scripts\python -m PyInstaller --noconfirm --windowed --name Zametka --collect-all PySide6 --collect-all vosk --collect-all sounddevice --collect-all _sounddevice_data main.py
if errorlevel 1 goto fail

echo.
echo Done. The program is in the folder dist\Zametka - run Zametka.exe
pause
exit /b 0

:fail
echo.
echo BUILD FAILED. Most common reason: Python 3.13/3.14 is too new for vosk.
echo Install Python 3.12 from python.org and run this file again.
pause
exit /b 1
