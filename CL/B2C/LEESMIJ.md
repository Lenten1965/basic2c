# CL-B2C - Data-backup naar BASIC2C (9-12-2026)

Global5: MENU.MN (D52), nr 35 "Data-backup naar BASIC2C".
- `PROGR.MN` op D52: J1$(35)="CL-B2C", J2$(35)="Data-backup naar BASIC2C" (STAP3.TXT, met akkoord van Alain).
- D52 `CL-B2C`: 2 regels, laadt D66 `CL-B2C` (CL-B2C-START.TXT).
- D66 `CL-B2C`: het programma (CL-B2C.TXT, LIST-controle LISTD66.TXT). Vraagt J/N, toont stap x van 33,
  balk en %, telt fouten. Elke stap = `$SHELL "cmd /c ...RUNTIME\python\python.exe -s ...PYTHON\vernieuwdata.py <stap>"`.
  Terugkeer: LOAD T/D52,"MENU.MN".
- Stappen: P Dxx (22 platters, oude kopie weg), E KLANT/FACT/STOCK/CSV (Python-nabootsing CL-*, cl_lees),
  S i 5 (robocopy /MIR van \Server2012\Boekhouding\global_data per map die in SERVER2012 staat),
  W (werkkopie -> OUD\werkkopie_<tijd>, cache weg), K (BACKUP\LAATSTE_ACTUALISATIE.TXT). Log: ACTUALISEREN.LOG.
- 10-12-2026: S kopieert nu met robocopy /E (enkel nieuwe of gewijzigde bestanden, niets wissen). Na K volgen
  A PI (B: of \\10.0.1.148\basic2c) en A STICK (G:\BASIC2C): SERVER2012 vanaf \\Server2012 (/E), daarna
  BACKUP en EXPORT van de PC (/MIR). Niet bereikbaar = overgeslagen, geen fout. Lijst van de gekopieerde
  bestanden van de laatste actualisatie: BASIC2C\GEKOPIEERD.TXT (opnieuw begonnen bij S 1).
  In global5 aanpassen: STAP5.TXT (LOAD, 5 regels typen, RESAVE).

Niakwa-weetjes (getest):
- `$SHELL L$,X$` wacht tot het commando klaar is; X$ bevat de afsluitcode binair in de eerste 2 bytes
  (exit 3 = HEX(0003)). Niet rechtstreeks in een ander commando plakken (rommeltekens).
- `&` laat de afsluitende spaties van een variabele weg, een voorloopspatie blijft (P$=" C:\...").
- Een `_` in een getypte regel wordt 0xA0: geen underscores in bestandsnamen die naar $SHELL gaan.
- LIST naar bestand: `$DEVICE(/216)="pad" : $GIO/216,(HEX(8700)) : SELECT LIST 216(255)` / LIST / `SELECT LIST 005(80) : $CLOSE /216`.
