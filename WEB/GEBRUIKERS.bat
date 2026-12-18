@echo off
rem Gebruikers van de webterminal beheren (venster). Zie WEB\gebruikers_gui.py
pushd "%~dp0"
set "PY=%~dp0..\RUNTIME\python\pythonw.exe"
if exist "%PY%" (
    start "" "%PY%" -s gebruikers_gui.py
    exit /b 0
)
start "" pythonw gebruikers_gui.py
