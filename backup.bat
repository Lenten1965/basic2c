@echo off
rem ======================================================================
rem  backup.bat - BASIC2C kopieren naar de USB-stick (label BASIC2C) en
rem  naar de webversie op de Raspberry Pi (B:\).
rem  Schrijft NOOIT naar J: of naar de Wang-platters.
rem
rem  SERVER2012\Boekhouding\global_data (afspraak Alain 18-12-2026):
rem  - AUDIT en ONDERHOUD gaan niet meer mee.
rem  - Jaarmappen van voor vorig jaar en de mappen fact-oud-* veranderen niet
rem    meer: die worden EENMALIG als zip in BASIC2C_ARCHIEF op de stick gezet
rem    en daarna overgeslagen zolang die zip er staat.
rem  - UITGFACT\PDF: eenmalig alle PDF's in 1 zip (basis), daarna wekelijks
rem    enkel de PDF's van na de basisdatum (map PDF_na_basis).
rem  - De rest van global_data gaat in 1 zip (BASIC2C_ZIP\global_data.zip),
rem    maar enkel als er sinds de vorige keer iets nieuw of gewijzigd is
rem    (archiefkenmerk van Windows; na een geslaagde kopie gewist).
rem  - gebruikers (scans): enkel bestanden die nog niet op de stick staan.
rem  - Algemeen: robocopy kopieert enkel wat nieuw of gewijzigd is.
rem  "backup.bat TEST" toont enkel wat er zou gebeuren, kopieert niets.
rem ======================================================================
setlocal EnableExtensions EnableDelayedExpansion
cd /d "%~dp0"
set BRON=%~dp0
if "%BRON:~-1%"=="\" set BRON=%BRON:~0,-1%
set LOG=%BRON%\backup.log
set UITSL=cache uitvoer stations __pycache__ nplplat_historiek
set GD=%BRON%\SERVER2012\Boekhouding\global_data
set EXCL=%TEMP%\b2c_uitsluiten.txt
for /f %%Y in ('powershell -NoProfile -Command "(Get-Date).Year"') do set JAAR=%%Y
for /f %%Y in ('powershell -NoProfile -Command "Get-Date -Format yyyyMMdd"') do set VANDAAG=%%Y
set /a GRENS=JAAR-1
if /I "%~1"=="TEST" goto :test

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
  echo  [1/6] USB-stick %USB%\BASIC2C  ^(exacte kopie^) ...
  robocopy "%BRON%" "%USB%\BASIC2C" /MIR /FFT /R:1 /W:1 /XD %UITSL% "%BRON%\SERVER2012\Boekhouding\global_data" "%BRON%\SERVER2012\gebruikers" /XF backup.log /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  ** FOUTEN bij de kopie naar de stick, zie backup.log) else (echo  USB-stick: OK)
  echo.
  echo  [2/6] USB-stick: nplplat_historiek ^(bijkopieren^) ...
  robocopy "%BRON%\SERVER2012\Boekhouding\nplplat_historiek" "%USB%\BASIC2C\SERVER2012\Boekhouding\nplplat_historiek" /E /FFT /R:1 /W:1 /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  ** FOUTEN bij nplplat_historiek, zie backup.log) else (echo  nplplat_historiek: OK)
  echo.
  echo  [3/6] Archief ^(oude jaarmappen, fact-oud-*, oude factuur-PDF's^): eenmalig ...
  call :archief
  echo.
  echo  [4/6] global_data zonder archief: enkel als er iets nieuw of gewijzigd is ...
  call :weekzip
  echo.
  echo  [5/6] scans ^(gebruikers\Desk\office\scans^): enkel wat nog niet op de stick staat ...
  robocopy "%BRON%\SERVER2012\gebruikers" "%USB%\BASIC2C\SERVER2012\gebruikers" /E /XC /XN /XO /FFT /R:1 /W:1 /NDL /NJH /NP /LOG+:"%LOG%"
  if errorlevel 8 (echo  ** FOUTEN bij de scans, zie backup.log) else (echo  scans: OK)
)
echo.

rem --- Raspberry Pi (B:): /XO = een nieuwer bestand op de Pi blijft staan ---
if not exist B:\PYTHON (
  echo  B:\ ^(Raspberry Pi^) niet bereikbaar - Pi wordt overgeslagen.
) else (
  echo  [6/6] Raspberry Pi B:\  ^(bijkopieren, niets wissen^) ...
  robocopy "%BRON%\PYTHON" "B:\PYTHON" /E /XO /FFT /R:1 /W:1 /XD cache uitvoer stations __pycache__ werkkopie /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  ** FOUTEN bij PYTHON naar B:, zie backup.log) else (echo  B:\PYTHON: OK)
  robocopy "%BRON%\SERVER2012" "B:\SERVER2012" /E /XO /FFT /R:1 /W:1 /XD %UITSL% "%GD%\AUDIT" "%GD%\ONDERHOUD" /NDL /NJH /TEE /LOG+:"%LOG%"
  if errorlevel 8 (echo  ** FOUTEN bij SERVER2012 naar B:, zie backup.log) else (echo  B:\SERVER2012: OK)
)

echo.
echo  KLAAR  -  %DATE% %TIME%   ^(verslag: backup.log^)
echo.
:eind
pause
endlocal

rem ======================================================================
rem  :archief - oude, niet meer wijzigende mappen eenmalig naar de stick
rem  en de uitsluitlijst voor de wekelijkse zip maken.
rem ======================================================================
:archief
set ARCH=%USB%\BASIC2C_ARCHIEF
if not exist "%ARCH%" md "%ARCH%"
call :uitsluitlijst
for /f "usebackq delims=" %%L in ("%EXCL%") do (
  set REL=%%L
  set REL=!REL:global_data/=!
  set MAP=!REL:/=\!
  if /I not "!MAP:~0,5!"=="AUDIT" if /I not "!MAP:~0,9!"=="ONDERHOUD" if /I not "!MAP!"=="UITGFACT\PDF" call :eenmalig "!MAP!"
)
rem --- UITGFACT\PDF: basis-zip eenmalig, daarna enkel nieuwe PDF's ---
if not exist "%ARCH%\UITGFACT" md "%ARCH%\UITGFACT"
if not exist "%ARCH%\UITGFACT\PDF_basis.zip" (
  echo    UITGFACT\PDF: eerste keer alle factuur-PDF's inpakken ^(15 GB, duurt lang^) ...
  %SystemRoot%\System32\tar.exe -a -c -f "%ARCH%\UITGFACT\PDF_basis.tmp" -C "%GD%\UITGFACT" PDF
  if errorlevel 1 (
    echo  ** FOUT bij UITGFACT\PDF, volgende keer opnieuw
    if exist "%ARCH%\UITGFACT\PDF_basis.tmp" del "%ARCH%\UITGFACT\PDF_basis.tmp"
  ) else (
    ren "%ARCH%\UITGFACT\PDF_basis.tmp" PDF_basis.zip
    echo %VANDAAG%>"%ARCH%\UITGFACT\PDF_basis_datum.txt"
    echo    UITGFACT\PDF_basis.zip: OK ^(datum %VANDAAG%^)
  )
)
if exist "%ARCH%\UITGFACT\PDF_basis_datum.txt" (
  set /p BASIS=<"%ARCH%\UITGFACT\PDF_basis_datum.txt"
  echo    UITGFACT\PDF: nieuwe PDF's sinds !BASIS! bijkopieren ...
  robocopy "%GD%\UITGFACT\PDF" "%ARCH%\UITGFACT\PDF_na_basis" /E /FFT /R:1 /W:1 /MAXAGE:!BASIS! /NDL /NJH /NP /LOG+:"%LOG%"
  if errorlevel 8 (echo  ** FOUTEN bij UITGFACT\PDF_na_basis, zie backup.log) else (echo    UITGFACT\PDF_na_basis: OK)
)
exit /b

:eenmalig
rem %1 = map relatief t.o.v. global_data, bv. KLANT\2019
set M=%~1
set DOEL=%ARCH%\%M%.zip
if exist "%DOEL%" exit /b
for %%P in ("%DOEL%") do if not exist "%%~dpP" md "%%~dpP"
for %%P in ("%GD%\%M%") do (
  %SystemRoot%\System32\tar.exe -a -c -f "%DOEL%.tmp" -C "%%~dpP." "%%~nxP"
)
if errorlevel 1 (
  echo  ** FOUT bij %M%, volgende keer opnieuw
  if exist "%DOEL%.tmp" del "%DOEL%.tmp"
) else (
  for %%P in ("%DOEL%") do ren "%DOEL%.tmp" "%%~nxP"
  echo    %M%: eenmalig gekopieerd
)
exit /b

rem ======================================================================
rem  :weekzip - global_data zonder archief in 1 zip, enkel bij wijzigingen
rem ======================================================================
:weekzip
set ZIPD=%USB%\BASIC2C_ZIP
if not exist "%ZIPD%" md "%ZIPD%"
call :uitsluitlijst
set NIEUW=1
if exist "%ZIPD%\global_data.zip" (
  for /f "usebackq" %%N in (`powershell -NoProfile -Command "@(Get-ChildItem -LiteralPath '%GD%' -Recurse -File -Attributes Archive -ErrorAction SilentlyContinue | Select-Object -First 1).Count"`) do set NIEUW=%%N
)
if "%NIEUW%"=="0" (
  echo    niets nieuw of gewijzigd sinds de vorige keer: zip overgeslagen
  exit /b
)
if exist "%TEMP%\global_data.zip" del "%TEMP%\global_data.zip"
%SystemRoot%\System32\tar.exe -a -c -f "%TEMP%\global_data.zip" -X "%EXCL%" -C "%BRON%\SERVER2012\Boekhouding" global_data
if errorlevel 1 (
  echo  ** FOUT bij het inpakken van global_data
  exit /b
)
echo    zip klaar, kopieren naar %ZIPD% ...
robocopy "%TEMP%" "%ZIPD%" global_data.zip /R:1 /W:1 /NJH /NP /LOG+:"%LOG%"
if errorlevel 8 (
  echo  ** FOUTEN bij de zip naar de stick, zie backup.log
) else (
  attrib -A "%GD%\*" /S /D >nul 2>&1
  echo    global_data.zip: OK
)
del "%TEMP%\global_data.zip"
exit /b

rem ======================================================================
rem  :uitsluitlijst - schrijft %EXCL% met wat NIET in de wekelijkse zip moet:
rem  AUDIT, ONDERHOUD, UITGFACT/PDF, fact-oud-*, jaarmappen < vorig jaar.
rem ======================================================================
:uitsluitlijst
> "%EXCL%" echo global_data/AUDIT
>>"%EXCL%" echo global_data/ONDERHOUD
>>"%EXCL%" echo global_data/UITGFACT/PDF
for /d %%M in ("%GD%\*") do (
  if /I not "%%~nxM"=="AUDIT" if /I not "%%~nxM"=="ONDERHOUD" (
    for /d %%S in ("%%M\*") do (
      set OUD=
      echo %%~nxS| findstr /R /I "^fact-oud-" >nul && set OUD=1
      echo %%~nxS| findstr /R "^[12][0-9][0-9][0-9]$" >nul && if %%~nxS LSS %GRENS% set OUD=1
      if defined OUD >>"%EXCL%" echo global_data/%%~nxM/%%~nxS
    )
  )
)
exit /b

rem ======================================================================
rem  :test - toont wat er zou gebeuren, kopieert niets
rem ======================================================================
:test
echo  TEST: jaar %JAAR%, jaarmappen van voor %GRENS% gaan naar het archief.
call :uitsluitlijst
echo  Niet in de wekelijkse zip:
type "%EXCL%"
echo.
set NIEUW=?
for /f "usebackq" %%N in (`powershell -NoProfile -Command "@(Get-ChildItem -LiteralPath '%GD%' -Recurse -File -Attributes Archive -ErrorAction SilentlyContinue | Select-Object -First 1).Count"`) do set NIEUW=%%N
echo  Nieuwe/gewijzigde bestanden in global_data ^(archiefkenmerk^): %NIEUW%  ^(0 = zip zou overgeslagen worden^)
echo.
pause
endlocal
exit /b
