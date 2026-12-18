@echo off
rem ==========================================================================
rem  BASIC2C - start het menu (Python-vervanger van de Wang-menu's)
rem  Werkt vanuit elke map (USB-schijf, C:\, netwerk): alle paden zijn relatief.
rem ==========================================================================
rem pushd i.p.v. cd: werkt ook als de map op een netwerkshare staat (\\server\wang\BASIC2C, multi user)
pushd "%~dp0PYTHON"
set "PY=%~dp0RUNTIME\python\pythonw.exe"
if exist "%PY%" (
    start "" "%PY%" -s wang_menu.py
    exit /b 0
)
where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw wang_menu.py
    exit /b 0
)
echo.
echo  Python werd niet gevonden.
echo  Start eerst INSTALLEER.bat in deze map (zie HANDLEIDING.html).
echo.
pause
