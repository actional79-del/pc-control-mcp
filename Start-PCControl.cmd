@echo off
REM PC Control MCP - start the server (and the tunnel chosen in config.json).
REM Add the argument  --read-only  to start in read-only mode.
title PC Control MCP - SERVER (close this window to stop)
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (
  py -3 pcctl.py init 2>nul
  py -3 pcctl.py start %*
) else (
  if not exist "config\config.json" python pcctl.py init
  python pcctl.py start %*
)
echo.
echo Server stopped.
pause
