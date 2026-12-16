@echo off
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0install.ps1" -Remove
set "result=%errorlevel%"
pause
exit /b %result%
