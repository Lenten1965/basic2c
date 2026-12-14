@echo off
rem ======================================================================
rem  backup.bat - BASIC2C kopieren naar de USB-stick (label BASIC2C) en
rem  naar de webversie op de Raspberry Pi (B:\).
rem  Schrijft NOOIT naar J: of naar de Wang-platters.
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

rem --- loopt er al een kopie? ---
tasklist /FI "IMAGENAME eq robocopy.exe" 2>nul | find /I "robocopy.exe" >nul
if not errorlevel 1 (
  echo  LET OP: er loopt al een kopie ^(robocopy^). Wacht tot die klaar is,
  echo  of sluit ze eerst af in Taakbeheer.
  echo.
  pause
  goto :eind
)

rem --- USB-stick zoeken op label BASIC2C ---
set USB=
for %%D in (D E F G H K L M N O P Q R S T U V W X Y Z) do (
  if not defined USB if exist %%D:\ (
    vol %%D: 2>nul | find /I "BASIC2C" >nul && set USB=%%D:
  )
)
if "%USB%"=="" (
  echo  Geen USB-stick met label BASIC2C gevonden - stick wordt overgeslagen.
) else (
  echo  [1/4] USB-stick %USB%\BASIC2C  ^(exacte kopie^) ...
  robocopy "%BRON%" "%USB%\BASIC2C" /MIR /FFT /R:1 /W:1 /XD %UITSL% "%BRON%\SERVER2012\Boekhouding\global_data" /XF backup.log /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  !! FOUTEN bij de kopie naar de stick, zie backup.log) else (echo  USB-stick: OK)
  echo.
  echo  [2/4] USB-stick: nplplat_historiek ^(bijkopieren^) ...
  robocopy "%BRON%\SERVER2012\Boekhouding\nplplat_historiek" "%USB%\BASIC2C\SERVER2012\Boekhouding\nplplat_historiek" /E /FFT /R:1 /W:1 /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  !! FOUTEN bij nplplat_historiek, zie backup.log) else (echo  nplplat_historiek: OK)
  echo.
  echo  [3/4] global_data ^(839.000 kleine bestanden^) inpakken in 1 zip ^(duurt even^) ...
  if exist "%TEMP%\global_data.zip" del "%TEMP%\global_data.zip"
  %SystemRoot%\System32\tar.exe -a -c -f "%TEMP%\global_data.zip" -C "%BRON%\SERVER2012\Boekhouding" global_data
  if errorlevel 1 (echo  !! FOUT bij het inpakken van global_data) else (
    echo  zip klaar, kopieren naar %USB%\BASIC2C\ZIP ...
    robocopy "%TEMP%" "%USB%\BASIC2C\ZIP" global_data.zip /R:1 /W:1 /NJH /LOG+:"%LOG%"
    if errorlevel 8 (echo  !! FOUTEN bij de zip naar de stick, zie backup.log) else (echo  global_data.zip: OK)
    del "%TEMP%\global_data.zip"
  )
)
echo.

rem --- Raspberry Pi (B:) ---
if not exist B:\PYTHON (
  echo  B:\ ^(Raspberry Pi^) niet bereikbaar - Pi wordt overgeslagen.
) else (
  echo  [4/4] Raspberry Pi B:\  ^(bijkopieren, niets wissen^) ...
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