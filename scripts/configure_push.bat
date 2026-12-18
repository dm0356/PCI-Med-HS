@echo off
setlocal
cd /d "%~dp0..\backend"
if not exist "venv\Scripts\python.exe" (
  echo Please run setup_backend.bat first.
  pause
  exit /b 1
)
venv\Scripts\python.exe -X utf8 -m portal.configure
pause
