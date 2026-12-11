@echo off
REM One-time setup on Windows.  Usage:  setup.bat            (core)
REM                                     setup.bat --separate (also installs Demucs)
cd /d "%~dp0"
where ffmpeg >nul 2>nul || echo NOTE: ffmpeg not found. Install it (winget install ffmpeg) to read m4a/webm/opus files.
REM Prefer the py launcher: on many Windows machines "python" is only the Microsoft Store placeholder.
set "PY="
py -3 --version >nul 2>nul && set "PY=py -3"
if not defined PY (python --version >nul 2>nul && set "PY=python")
if not defined PY (
  echo ERROR: Python 3 was not found. Install it from python.org and tick "Add to PATH".
  exit /b 1
)
%PY% -m venv .venv || exit /b 1
call .venv\Scripts\activate.bat
python -m pip install --upgrade pip
if "%1"=="--separate" (pip install -r requirements-separation.txt) else (pip install -r requirements.txt)
echo.
echo Done. Next time, activate with:  .venv\Scripts\activate
echo Then run:                        python chordchart.py path\to\song.mp3
