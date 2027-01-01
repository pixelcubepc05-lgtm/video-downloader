@echo off
rem Video Downloader Lite for Windows: needs Python 3.10+ (python.org). Double-click to start.
cd /d "%~dp0"
set "PY="
rem "py" is python.org's launcher; a bare "python" may be the Microsoft Store placeholder,
rem so check that it really runs and is new enough.
py -3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=py -3"
if not defined PY python -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1 && set "PY=python"
if not defined PY (
  echo Video Downloader needs Python 3.10 or newer, and it isn't installed on this PC.
  echo Install it from https://www.python.org/downloads/ ^(tick "Add python.exe to PATH"^),
  echo then double-click this file again. Or use Video-Downloader-Setup.exe, which needs nothing.
  start "" https://www.python.org/downloads/
  pause
  exit /b 1
)
%PY% lite_launch.py %*
if errorlevel 1 pause
