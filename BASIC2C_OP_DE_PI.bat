@echo off
rem ==========================================================================
rem  BASIC2C - deze PC laten werken op de gegevens van de Pi (multi user)
rem
rem  Dubbelklikken: zet een snelkoppeling "BASIC2C Pi" op het bureaublad. Die opent
rem  de webversie in een eigen venster, zonder adresbalk, zoals een programma.
rem  Alle programma's en gegevens blijven op de Pi: binnen en buiten het netwerk
rem  werkt iedereen op dezelfde werkkopie. Op deze PC wordt niets geinstalleerd.
rem  Dit bestand werkt ook alleen (zonder de map BASIC2C) op een andere PC.
rem
rem  Ander adres (bv. rechtstreeks op het eigen netwerk, als internet uitvalt):
rem    BASIC2C_OP_DE_PI.bat http://ADRES-VAN-DE-PI:8000/BASIC2C/
rem ==========================================================================
setlocal
set "ADRES=%~1"
if not defined ADRES set "ADRES=https://hs-adcom.giradns.com/BASIC2C/"
set "NAAM=BASIC2C Pi"
if not "%~1"=="" set "NAAM=BASIC2C Pi (ander adres)"

set "BROWSER="
for %%B in (
    "%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe"
    "%ProgramFiles%\Microsoft\Edge\Application\msedge.exe"
    "%ProgramFiles%\Google\Chrome\Application\chrome.exe"
    "%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe"
    "%LocalAppData%\Google\Chrome\Application\chrome.exe"
) do if not defined BROWSER if exist "%%~B" set "BROWSER=%%~B"
if not defined BROWSER (
    echo.
    echo  Edge of Chrome werd niet gevonden. Open in je browser: %ADRES%
    goto einde
)

rem het pictogram lokaal bewaren, zodat het blijft als de map of de stick weg is
set "ICOON="
if exist "%~dp0PYTHON\wang.ico" (
    if not exist "%LocalAppData%\BASIC2C" mkdir "%LocalAppData%\BASIC2C"
    copy /y "%~dp0PYTHON\wang.ico" "%LocalAppData%\BASIC2C\wang.ico" >nul
)
if exist "%LocalAppData%\BASIC2C\wang.ico" set "ICOON=%LocalAppData%\BASIC2C\wang.ico"

powershell -NoProfile -Command "$ErrorActionPreference='Stop'; $w=New-Object -ComObject WScript.Shell; $s=$w.CreateShortcut((Join-Path ([Environment]::GetFolderPath('Desktop')) ($env:NAAM+'.lnk'))); $s.TargetPath=$env:BROWSER; $s.Arguments='--app='+$env:ADRES; $s.Description='BASIC2C op de gegevens van de Pi'; if($env:ICOON){$s.IconLocation=$env:ICOON}; $s.Save()"
if errorlevel 1 (
    echo.
    echo  De snelkoppeling kon niet gemaakt worden. Open in je browser: %ADRES%
) else (
    echo.
    echo  Klaar: snelkoppeling "%NAAM%" staat op het bureaublad.
    echo  Eerste keer: aanmelden met je naam en wachtwoord en DIT TOESTEL ONTHOUDEN aanvinken.
)

:einde
echo.
if not defined STIL pause
