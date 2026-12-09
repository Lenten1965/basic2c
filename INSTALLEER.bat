@echo off
rem ==========================================================================
rem  BASIC2C - controleren en zo nodig installeren van de benodigde software
rem  Dubbelklikken. Zie HANDLEIDING.txt.
rem ==========================================================================
cd /d "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0SCRIPTS\installeer.ps1"
pause
