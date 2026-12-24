@echo off
rem Opens WoFF Mate with a double click: reads the campaign and shows its careers.
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo WoFF Mate is not installed yet. Follow "1. Install" in README.md.
  pause
  exit /b 2
)
".venv\Scripts\python.exe" -c "import PySide6, watchdog" 2>nul
if errorlevel 1 (
  echo Some parts are missing. In PowerShell, in this folder, run:
  echo   .\.venv\Scripts\python.exe -m pip install -e ".[ui]"
  pause
  exit /b 2
)
start "" ".venv\Scripts\pythonw.exe" woff_mate.py %*
