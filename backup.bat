@echo off
rem ======================================================================
rem  backup.bat - BASIC2C kopieren naar de USB-stick (label BASIC2C) en
rem  naar de webversie op de Raspberry Pi (B:\).
rem  Schrijft NOOIT naar J: of naar de Wang-platters: alleen lezen van
rem  deze map, schrijven op de stick en op B:.
rem
rem  USB-stick : exacte kopie (/MIR: wat op de PC weg is, gaat ook weg op
rem              de stick), behalve cache, uitvoer, stations, __pycache__;
rem              daarna nplplat_historiek apart (alleen bijkopieren).
rem  Pi (B:)   : alleen bijkopieren (/E, nooit wissen); PYTHON-code en
rem              SERVER2012, zonder werkkopie/cache/uitvoer/stations.
rem ======================================================================
setlocal
cd /d "%~dp0"
set BRON=%~dp0
if "%BRON:~-1%"=="\" set BRON=%BRON:~0,-1%
set LOG=%BRON%\backup.log
set UITSL=cache uitvoer stations __pycache__ nplplat_historiek

echo.
echo  BACKUP BASIC2C  -  %DATE% %TIME%
echo  Bron: %BRON%
echo.

rem --- loopt er al een kopie? ---------------------------------------------
tasklist /FI "IMAGENAME eq robocopy.exe" 2>nul | find /I "robocopy.exe" >nul
if not errorlevel 1 (
  echo  LET OP: er loopt al een kopie ^(robocopy^). Wacht tot die klaar is,
  echo  of sluit ze eerst af in Taakbeheer.
  echo.
  pause
  goto :eind
)

rem --- USB-stick zoeken op label BASIC2C ----------------------------------
set USB=
for %%D in (D E F G H K L M N O P Q R S T U V W X Y Z) do (
  if not defined USB if exist %%D:\BASIC2C\ (
    vol %%D: 2>nul | find /I "BASIC2C" >nul && set USB=%%D:
  )
)
if "%USB%"=="" (
  echo  Geen USB-stick met label BASIC2C gevonden - stick wordt overgeslagen.
) else (
  echo  [1/3] USB-stick %USB%\BASIC2C  ^(exacte kopie^) ...
  robocopy "%BRON%" "%USB%\BASIC2C" /MIR /FFT /R:1 /W:1 /XD %UITSL% /XF backup.log /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  !! FOUTEN bij de kopie naar de stick, zie backup.log) else (echo  USB-stick: OK)
  echo.
  echo  [2/3] USB-stick: nplplat_historiek ^(bijkopieren^) ...
  robocopy "%BRON%\SERVER2012\Boekhouding\nplplat_historiek" "%USB%\BASIC2C\SERVER2012\Boekhouding\nplplat_historiek" /E /FFT /R:1 /W:1 /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  !! FOUTEN bij nplplat_historiek, zie backup.log) else (echo  nplplat_historiek: OK)
)
echo.

rem --- Raspberry Pi (B:) --------------------------------------------------
if not exist B:\PYTHON (
  echo  B:\ ^(Raspberry Pi^) niet bereikbaar - Pi wordt overgeslagen.
) else (
  echo  [3/3] Raspberry Pi B:\  ^(bijkopieren, niets wissen^) ...
  robocopy "%BRON%\PYTHON" "B:\PYTHON" /E /FFT /R:1 /W:1 /XD cache uitvoer stations __pycache__ werkkopie /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  !! FOUTEN bij PYTHON naar B:, zie backup.log) else (echo  B:\PYTHON: OK)
  robocopy "%BRON%\SERVER2012" "B:\SERVER2012" /E /FFT /R:1 /W:1 /XD %UITSL% /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  !! FOUTEN bij SERVER2012 naar B:, zie backup.log) else (echo  B:\SERVER2012: OK)
)

echo.
echo  KLAAR  -  %DATE% %TIME%   ^(verslag: backup.log^)
echo.
:eind
pause
endlocal
