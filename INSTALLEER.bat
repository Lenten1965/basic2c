@echo off
rem ==========================================================================
rem  BASIC2C - controleren en zo nodig installeren van de benodigde software
rem  Dubbelklikken. Zie HANDLEIDING.html.
rem ==========================================================================
rem pushd i.p.v. cd: werkt ook vanaf een netwerkshare (\\server\wang\BASIC2C)
pushd "%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0SCRIPTS\installeer.ps1"
pause
