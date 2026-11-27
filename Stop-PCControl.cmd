@echo off
REM PC Control MCP - STOP NOW: kills the server and the tunnel immediately.
REM Add  --revoke  to also cancel every token the AI apps hold.
chcp 65001 >nul
set PYTHONIOENCODING=utf-8
cd /d "%~dp0"
where python >nul 2>&1
if errorlevel 1 (py -3 pcctl.py stop %*) else (python pcctl.py stop %*)
ping -n 4 127.0.0.1 >nul
