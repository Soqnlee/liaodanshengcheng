@echo off
cd /d "%~dp0"
if not exist ".venv\Scripts\pythonw.exe" (
  echo Python environment not found. Run build.ps1 first.
  pause
  exit /b 1
)
start "" ".venv\Scripts\pythonw.exe" "app.py"
