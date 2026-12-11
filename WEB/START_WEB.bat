@echo off
rem BASIC2C webterminal starten (Windows). Extra argumenten gaan naar wang_web.py.
cd /d "%~dp0"
set "PY=%~dp0..\RUNTIME\python\python.exe"
if exist "%PY%" (
    "%PY%" -s wang_web.py %*
) else (
    python wang_web.py %*
)
pause
