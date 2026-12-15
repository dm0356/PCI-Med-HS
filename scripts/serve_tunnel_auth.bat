@echo off
setlocal
chcp 65001 >nul
set "PYTHONUTF8=1"
cd /d "%~dp0.."
echo PCI-MED - Password protected remote access
echo Local ports are selected automatically. Keep this window open.
set "MODE="
if /I "%~1"=="--check" set "MODE=-CheckOnly"
if /I "%~1"=="--pinggy" set "MODE=-Pinggy"
where pwsh >nul 2>nul
if %errorlevel%==0 (
  pwsh -NoProfile -File "%~dp0serve_tunnel_auth.ps1" %MODE%
) else (
  powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0serve_tunnel_auth.ps1" %MODE%
)
set "RESULT=%ERRORLEVEL%"
if not "%RESULT%"=="0" echo [ERROR] Startup stopped. See the message above.
if /I not "%~1"=="--check" pause
exit /b %RESULT%
