@echo off
rem ReelKit launcher for Windows. Double-click to start; the editor opens in your browser.
setlocal
cd /d "%~dp0engine"
title ReelKit

where ffmpeg >nul 2>nul
if errorlevel 1 (
  echo FFmpeg was not found.
  echo Install it once by running this in PowerShell:  winget install Gyan.FFmpeg
  echo Then close this window and start ReelKit again.
  pause
  exit /b 1
)

if not exist ".venv\Scripts\python.exe" (
  echo First start: setting up ReelKit. This takes a few minutes and needs internet.
  where py >nul 2>nul
  if errorlevel 1 (
    python -m venv .venv
  ) else (
    py -3 -m venv .venv
  )
  if errorlevel 1 (
    echo Python 3.11 or newer is needed. Install it from https://www.python.org/downloads/
    echo and tick "Add python.exe to PATH" in the installer.
    pause
    exit /b 1
  )
  ".venv\Scripts\python.exe" -m pip install --upgrade pip >nul
  ".venv\Scripts\python.exe" -m pip install -r requirements.txt
  if errorlevel 1 (
    echo Installing ReelKit's parts failed. Check your internet connection and try again.
    rmdir /s /q .venv
    pause
    exit /b 1
  )
)

".venv\Scripts\python.exe" -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"
if errorlevel 1 (
  echo ReelKit needs Python 3.11 or newer. Install it from https://www.python.org/downloads/
  echo then delete the folder "%~dp0engine\.venv" and start ReelKit again.
  pause
  exit /b 1
)

".venv\Scripts\python.exe" -m reelkit_engine serve %*
if errorlevel 1 pause
