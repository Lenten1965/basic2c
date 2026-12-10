@echo off
rem ==========================================================================
rem  SERVER2012 en de data van BASIC2C actualiseren, zonder global5.
rem  Zelfde stappen als het einde van global5 MENU.MN 35 "Data-backup naar BASIC2C":
rem    S 1..5  \\Server2012 -> BASIC2C\SERVER2012 op deze PC (enkel nieuwe/gewijzigde bestanden)
rem    A PI    -> Pi (B: of \\10.0.1.148\basic2c), als bereikbaar
rem    A STICK -> G:\BASIC2C, als ingeplugd
rem  Lijst van de gekopieerde bestanden: BASIC2C\GEKOPIEERD.TXT (enkel de laatste keer).
rem ==========================================================================
setlocal
set "B2C=%~dp0.."
set "PY=%B2C%\RUNTIME\python\python.exe"
if not exist "%PY%" set "PY=python"
for %%S in ("S 1 5" "S 2 5" "S 3 5" "S 4 5" "S 5 5" "A PI" "A STICK") do (
    "%PY%" -s "%B2C%\PYTHON\vernieuwdata.py" %%~S
)
echo.
echo Klaar. Gekopieerde bestanden: %B2C%\GEKOPIEERD.TXT
pause
