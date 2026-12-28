# KENNIS_BASIC2C — startkennis voor wie aan BASIC2C werkt

Stand: 9 december 2026. Dit document is zelfstandig: het vat samen wat in het single-user project
over het oude Wang/BASIC-2C-systeem en de Python-vervanger geleerd is. Het bevat geen klant-,
factuur- of persoonsgegevens en geen geheimen. Detail staat in de LEESMIJ-bestanden van elke map.

## 1. Het oude systeem (global5)

- Bedrijfssoftware geschreven in Wang BASIC-2, uitgevoerd door de Niakwa-interpreter (BASIC-2C,
  `rtiwin32.exe /d=64 i:\platters\global5.obj`). Opstart: GLOBAL5 → LOAD DEFDEVN5 → MENUS.
- Gegevens en programma's staan op **platters** (`.bs2`-diskimages, sectoren van 256 bytes) op een
  servershare, in global5 als `i:` (platters) en `J:` (server-bestanden, `Boekhouding\global_data`).
- Meerdere terminals: elke terminal heeft een nummer (#TERM), een eigen startmenu (bv. terminal 2 →
  MENU.TZA "Toonzaal") en een standaardprinter (PN01). Gedeelde @-locktabellen regelen wie wat schrijft.
- **Niet zelf de interpreter starten**: GLOBAL5 zet de gedeelde @-locktabellen op nul.
- Afdrukken in global5 gaat via `c:\wangprint\PRINTER.TXT` naar WANGprint (formulieren, kopie-stempel,
  liggend voor lijsten). Facturen worden als tekst bewaard in `J:\UITGFACT\UFCnnnnn.TXT` (formulier 25).

### Devicekaart (DEFDEVN5)
D11 plat1 … D19 plat9 · D22 platbh2 (inkomende facturen) · D23 platbh1 (uitgaande facturen) ·
D24/D25 platbh3/4 (factuurlijnen cijfers/tekst, sector +2000) · D29 extra klant/lev-info ·
D91 stock · D95 STOCKL2 (KORTGRP2, PRSPARAM, "0000", NOTFOUND) · D14 verkoopgroepen (A##nnnnn) ·
D18 VERKGR · D66 = werkplatter voor de CL-exportprogramma's.

### Recordformaat op schijf
- Sector s = byte s*256. Logisch record: `81 01`, velden, `FD`; over meerdere sectoren: koppen `82 nn`,
  laatste `81 nn`.
- Getal: `08` + 8 bytes: nibble teken, exponent eenheden-dan-tientallen, 13 BCD-cijfers mantisse.
  Alfa: `80+lengte` + bytes. De Wang-underscore is byte `0xA0`.
- Catalogusindex: sector 0 byte 1 = aantal indexsectoren; item 16 bytes (naam 8 bytes, begin/einde).
- Python leest alles rechtstreeks uit een kopie (`CL/wangdisk.py`, `PYTHON/wang/wangbestand.py`).

### Belangrijkste sleutels
- Klant/leverancier: D19 sector nr+10000; extra info D29 zelfde sector. KLIKEY: blokken 240×15 bytes.
- Uitgaande factuur N: D23 sector INT(N/4)+10000 (FU1: nr, datum, betaaldatum, klant, volgende,
  vorige, codes, munt, adres detail). Lijnen D24 sector INT(A/14)+2000, tekst D25 INT(T/5)+2000.
- Inkomende factuur: D22 sector INT(N/2)+10000.
- Stocklijsten: LIJSTEN op D91 (L$(1000)4), elke lijst een DC-bestand: 1 hoofd + 44 artikels.
  ARTKEY/ARTKIR = tweeniveau-index (17 tekens typenr + gepakt lijst*100+lijn).
- Datums DDMMJJ, bedragen in centen (euro). Voorloopteken "onbekend artikel" = `/`.

### BASIC-2C-weetjes
- IF-THEN maakt alleen het eerste statement voorwaardelijk.
- Een `:` in REM-tekst sluit het statement af (ERR S12).
- PRINT laat afsluitende spaties weg; getallen krijgen spaties.
- Programmalistings in `SRC\` (niet in git) zijn per regel na 255 tekens afgekapt.

## 2. De Python-vervanger (map PYTHON)

- `wang_menu.py` / `START_MENU.bat`: PySide6-venster dat een 80×24 Wang-terminal nabootst
  (`wang/scherm.py`), met het hoofdmenu MENU.MN en het toonzaalmenu MENU.TZA (`wang/menu.py`).
- `wang/taken/*.py`: één module per Wang-programma (ZKART0, BNLEVC5, BONCOPY0, BESTELB6, INBKBST7,
  ENDART0, INVERKGR, FILEART1, CHEQKAS0, …). Prijsberekening in `wang/prijzen.py` (gecontroleerd tegen
  global5). Zoekindex in `wang/artindex.py` (bisect, cache).
- Doel tot nu toe: een **identiek werkende** kopie van global5; geen verbeteringen of extra's.
  Niet omgezet op vraag: werkbons, verhuur/onderhoud/herstellingen, cheques.
- **Lezen** gebeurt uit kopieën: `BACKUP\*_<DEV>_*.BS2` (platters), `EXPORT\` (CL-export),
  `SERVER2012\` (kopie van de J:-share). Nooit de live platters, **nooit naar J: schrijven**.
- **Schrijven** enkel naar de werkkopie (`werkkopie\`), `uitvoer\<PC>`, `PDF\` en de archiefmappen
  `SERVER2012\…\<soort>\PDF`. Schrijven via `Data` met schrijfslot (`werkkopie\.schrijfslot`, O_EXCL),
  atomisch (tmp + os.replace) en optimistische versiecontrole ("NIET BEWAARD" bij botsing).
- Wekelijkse actualisatie: global5 MENU.MN 35 "Data-backup naar BASIC2C" start `vernieuwdata.py`
  (platters kopiëren, export, robocopy SERVER2012, werkkopie → OUD). Zie `CL/B2C/LEESMIJ.md`.
- Autonoom: `RUNTIME\python` (draagbare Python, niet in git, opnieuw te maken met `maak_runtime.py`),
  `INSTALLEER.*` en `START_BASIC2C.*` voor Windows, Mac en Linux.

## 3. Afdrukken (WANGPRINT)

- `WANGPRINT/wangprint.py` = WANGprint 3 in Python: leest Wang-afdruktekst (ESC/P), formulieren uit
  `formulieren.toml` (achtergrond in de PDF), kopie-stempel, liggend. `formuliereditor.py` bewerkt
  de formulieren.
- Per taak dezelfde argumenten als global5: bon BNLEVC5 `/k=2 /f=2`, kopieën `/f=22`, bestelbon en
  kasverkoop `/f=2`, facturen `/f=25`, lijsten `/LC`. Nieuw blad enkel bij FF.
- Uitvoerkeuze 1=scherm 2=txt 3=excel 4=printer 5=pdf 6=mail (28-12-2026); RETURN = 4. 5 en 6 zijn voor het programma
  ook 4, met t.printer_nr 6 of 4 (E-MAIL, pdfmail.py: adres, onderwerp, tekst). Vaste printer = afdruk.standaard_printer:
  eigen printer van de PC (facturen: `printer_facturen`) > terminaltabel > global5-tabel per programma en terminal
  (standaardprinters.py; facturen overal 7) > 6 als de printer niet op de PC bestaat of in de webversie zonder LOKALE PRINTERS.
  Printer 6 = WINDOWS (Preview): wangprint.py maakt een PDF (zelfde /f=, /k=, /LC) en toont hem (in de webversie in de browser).
  Met een archief van het programma komt de PDF enkel in SERVER2012 (LEVBON\PDF\nnnnnn.pdf, BESTELBON\PDF,
  OFFERTE\PDF, WRKBON\PDF); alle andere afdrukken in `BASIC2C\PDF\<naam>_<tijd>.pdf` (Alain, 11-12-2026).
  Andere printers: echte WANGprint, behalve met `"pdf_test": true` (dan ook PDF).
- Printerlijst `printers.json` komt uit PRINTERS op plat1 (niet in git: lokale gegevens).

## 4. Single user versus multi user

Het verschil zit **alleen in instellingen**, niet in de code (`PYTHON/wang/config.py`):

| Instelling | Single user (standaard) | Multi user |
|---|---|---|
| `data_map` (instellingen.json of `WANG_DATA`) | `PYTHON\` | gedeelde netwerkmap: `werkkopie\`, `cache\`, `printers.json`, `stations\` |
| `bron_map` | `BASIC2C\` | map met BACKUP/EXPORT op het netwerk |
| `server_map` (of `WANG_SERVER`) | `BASIC2C\SERVER2012` | kopie van de J:-share op het netwerk |
| `stations\<PCNAAM>.json` | één station | per PC: `terminal`, eventueel eigen `printer`/`menu`, `uitvoer_map`, `pdf_test` |
| `terminals.json` (in `data_map`) | niet nodig | per terminalnummer: `menu` (startmenu) en `printer` (PN01) |

Voorbeeld: `PYTHON/instellingen.voorbeeld.json`. Stationnaam = `WANG_STATION`, in een Extern
bureaublad-sessie `%CLIENTNAME%`, anders `%COMPUTERNAME%`. `WANG_TERMINAL` overschrijft het terminalnummer.

Multi user (gebouwd 9-12-2026):
- **Startmenu per terminal**: `terminals.json` = `{"2": {"menu": "MENU.TZA", "printer": 3}, ...}`, in te
  vullen via MENU.MN 18 "INGEVEN TERMINALS". Volgorde: stationsbestand > terminaltabel > standaard
  (terminal 1, MENU.TZA, printer zoals global5). Omgezette menu's: TZA, MN, BH, AF, ST, PS, AL; een ander
  menu start MENU.MN. MENU.MN 17 "INGEVEN PRINTERS" toont de printertabel en wat op deze PC bestaat.
- **Printer per terminal/station**: standaardprinter uit de terminaltabel of het stationsbestand; echt
  afdrukken = `"pdf_test": false` in `stations\<PC>.json` (of MENU.MN 18, keuze 4). PDF's van twee
  stations in dezelfde seconde krijgen het station in de naam.
- **Slot per record** (`PYTHON/wang/sloten.py`): `werkkopie\.sloten\<naam>.slot` per lijst
  (`lijst_0062`), `lijstnamen`, `0000`, per afdeling bons (`bons_T2AFILE`) en `bons_klanten`. Het oude
  slot op de hele werkkopie (`.schrijfslot`) blijft voor taken die veel bestanden tegelijk schrijven
  (INBKBST7, BESTELB6, FILEART1, INVERKGR, GBFLOPP1) en sluit de recordsloten uit. Sloten ouder dan 60 s
  worden opgeruimd; VRIJART0 keuze 3 toont en verwijdert ze. Versiecontrole blijft erbovenop.
- **Bonnummers**: maken twee stations tegelijk een bon in dezelfde afdeling, dan krijgt de tweede bij het
  bewaren het volgende vrije nummer en worden de tellers A2() herberekend (vroeger: "INTUSSEN GEBRUIKT").
- **Test**: `python PYTHON/test_multiuser.py [stations] [bewerkingen]` start meerdere stations als aparte
  processen op een tijdelijke gedeelde map. Nog te doen: test met twee echte PC's op de netwerkmap.

### Webversie: afdrukken op de printers van de pc (28-12-2026)
- Vinkje LOKALE PRINTERS (per pc, localStorage). De browser opent `basic2cprint:<sleutel>`; het printprogramma op de pc
  (PowerShell, onderaan in `BASIC2C_LOKAAL_AFDRUKKEN.bat`) haalt het bestand op (GET druk/<sleutel>), start WANGprint.exe
  en meldt het resultaat (POST). `WEB/lokaaldruk.py`: wachtrij per browser, sleutel 1 keer en 5 minuten geldig.
- Een browser start zo'n link maar 1 keer per toets: een reeks gaat door omdat het printprogramma de volgende sleutel
  krijgt en 5 s nawacht. Mislukt het, dan maakt het terminalproces er alsnog een PDF van.
- Printerlijst van de pc -> `afdruk.LOKAAL` (None = alles PDF). Echt afdrukken vraagt ook `pdf_test` uit.
- Een echte afdruk met een archief (LEVBON, BESTELBON, OFFERTE) wordt daarnaast als PDF bewaard.

### PC's en web op dezelfde gegevens (24-12-2026)

De Pi is de enige server: PC's in het netwerk werken ook via de webversie, in een eigen venster (Edge/Chrome `--app`),
met de snelkoppeling van `BASIC2C_OP_DE_PI.bat`. Zo zijn alle sloten lokaal op de Pi. `data_map` van een PC NIET naar de
Samba-share van de Pi laten wijzen: `sloten.py` vergelijkt de klok van het station met de bestandstijd van de server
(slot ouder dan 60 s wordt opgeruimd) en Windows bewaart bestandsinfo van een share even in een cache.

### Multi user in de browser (map WEB)

- `WEB/wang_web.py` (aiohttp): aanmelden met naam + wachtwoord (`WEB/gebruikers.py`, `<data_map>/gebruikers.json`,
  niet in git, PBKDF2-hash), daarna een eigen 80×24-terminal in de browser (canvas, websocket).
- Per ingelogde gebruiker één `WEB/terminal_proces.py` met `WANG_STATION=WEB-<NAAM>`: dus een eigen station
  (terminal, printer, uitvoermap) met hetzelfde schrijfslot en dezelfde versiecontrole als de PC's. Zelfde code.
- Opnieuw aanmelden = terug naar dezelfde terminal; job 0 sluit ze. PDF's/rapporten openen in de browser
  (de terminal vervangt `afdruk.open_bestand`). `wang/scherm.py` draait zonder PySide6 voor de webserver.
- Hosting op Tailscale-machine dhollander (Debian/Raspberry Pi OS Trixie, nodig voor PySide6/WANGprint): nginx op
  poort 8000 onder `/BASIC2C` (http intern), Samba + filebrowser (`/BESTANDEN`, enkel LAN/Tailscale). Extern:
  damme-rpi doet https voor hs-adcom.giradns.com en stuurt `/BASIC2C/` via Tailscale door (`default-toevoegen.conf`).
  `WEB/pi/INSTALLEER.md`, `nginx-basic2c.conf`, `basic2c-web.service`, `bijwerken.sh`. SERVER2012 niet met /MIR.
- Gebruikersbeheer (18-12-2026): pagina GEBRUIKERS in de browser (beheerders), `sudo basic2c-gebruikers` op de Pi,
  `WEB\GEBRUIKERS.bat` (venster) op een PC. Allemaal via `gebruikers.toevoegen/wijzigen/verwijderen`.
- Handleiding voor gebruikers en beheerder: `HANDLEIDING.html` (inhoudstafel, zoeken, register; 18-12-2026), ook via de knop
  HANDLEIDING in de webversie. `HANDLEIDING.txt` verwijst er enkel naar. Bij elke nieuwe functie mee bijwerken.
- Detail: `WEB/LEESMIJ.md`.

## 5. Werkafspraken

- Niets wijzigen of verwijderen in data zonder het eerst te vragen. Live platters en J: enkel lezen.
- Bij testen niets echt afdrukken: PDF.
- Eerst identiek aan global5, aanpassingen pas later.
- Code staat in een git-repository; data (BACKUP, EXPORT, SERVER2012, RUNTIME, PDF, werkkopie,
  platters) nooit in git. Sleutels en wachtwoorden nooit in git.
- Wijzigingen die voor beide versies gelden, gebeuren in de gemeenschappelijke code (branch `main`);
  multi-user-specifieke instellingen staan buiten git.
