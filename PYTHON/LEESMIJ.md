# Python-versie van MENU.TZA ("MENU TOONZAAL ALAIN", D52)

Starten: dubbelklik `BASIC2C\START_BASIC2C.bat` (of `START_MENU.bat` hier, of `python wang_menu.py`).

## Autonome kopie (USB / andere PC)

De map BASIC2C werkt op zichzelf, zonder J:, server of global5 (zie `BASIC2C\HANDLEIDING.html`):
- `RUNTIME\python`: draagbare Python 3.13 met PySide6-Essentials en pywin32 (opnieuw maken: `python maak_runtime.py`).
- `WANGPRINT\`: WANGprint 3 (Python). Gebruikt als `C:\Program Files\Dhollander\WANGprint\WANGprint.exe` op de PC ontbreekt.
- Gegevens: `BACKUP\*.BS2` (nieuwste kopie per platter), `EXPORT\` (CL-export), `SERVER2012\` (kopie J:, o.a. UITGFACT).
- `INSTALLEER.bat` (→ `SCRIPTS\installeer.ps1`): test de meegeleverde Python, installeert anders Python 3.13 + `requirements.txt`, maakt een snelkoppeling.
- Alle paden zijn relatief aan de map BASIC2C (wang/config.py); nergens een vaste schijfletter.

Het venster bootst het Wang-scherm na: 80 x 24 tekens, zwart scherm, groene tekst (wit = HEX(0E)),
kaders zoals BOX(), invoer alleen via het toetsenbord. Typ het jobnummer achter `GEWENSTE JOB?`
en druk Return. `0` = einde (in elk scherm), `Esc` werkt ook als einde. Backspace en Delete werken in het invoerveld.

## Wat is omgezet

| Job | Wang-programma | Python | Werkt op |
|---|---|---|---|
| 1 | PRIJSLS2 prijslijsten | `wang/taken/prijslijst.py`: jobs 1 prijslijst, 2 promotie/special deal, 3 einde reeks, 5 netto, 7 Excel-export | lezen |
| 2 | STOCKLS0 stocklijsten | `stocklijst.py`: 1 stocklijst, 2 in bestelling, 3 te bestellen + totalen | lezen |
| 3 | LIJSTIN0 nieuwe lijsten | `lijstin.py`: 1 nieuwe lijst, 3 lijnen schrappen, 4 lijnen bijvoegen | **werkkopie** |
| 4 | WIJSTLI3 wijzigen lijsten | `wijstli.py`: 1 lijstgegevens, 4 alle prijzen, 5 diverse gegevens, 11 stock, 12 vaste verkoopprijs | **werkkopie** |
| 6 | ZKART0 consulteren artikels | `zkart.py`: op lijst/lijn of typenummer (ook begin), keuzelijst 10 per blad (magenta = einde reeks), 0000-bestand, F4 prijzen aan/uit, F9. Snelle zoekindex `wang/artindex.py` (gesorteerd + binair zoeken, cache in `cache\artindex.pkl`, vernieuwt zichzelf) | lezen |
| 7 | LIJSTCD0 lijstnamen | `lijstcd.py`: 1 beperkte serie, 2 alle, 3 gas, 4 elektriciteit | lezen |
| 8 | KLIJALF klantlijst | `klijalf.py`: 1 alle klanten (naam/postnr, codes soort/beroep/artikel), 3 per klantnr, 4 numeriek, 7 export CSV | lezen |
| 9 | SPLIJST0 stocklijsten spec. | `splijst.py`: 1 schrappen, 2 verbeteren (ruwe velden), 3 herbenoemen | **werkkopie** |
| 10 | PAKKU ramen vermogens verwarming | `pakku.py`: berekening zoals PAKKU (formule overgenomen) | rekent |
| 11 | MOTOR motor berekenen | `motor.py`: spanning/draadomrekening, afdruk via WANGprint | rekent |
| 13 | ZOEKKL5 zoeken van klienten | `zoekkl5.py`: naam / nr / tel / btw / postnr+straat / adresopstelling / Fnnnnn via KLIKEY (D19); klantfiche, laatste factuur (D23), 1/5 vorige/volgende, PGUP/PGDN per 10, 3 verkoopcijfers (A#nnnnn D14), 4 detail (D24/D25), 6/16 lijst facturen, 7/17 factuur J:\UITGFACT\UFCnnnnn.TXT op scherm/printer. 2 (onderhoudsdatum) en F8 niet in deze versie | lezen |
| 14 | ZOEKLEV opzoeken leveranciers | `zoeklev.py`: naam / nr / tel / btw / Fnnnnn via LEVKEY1, inkomende facturen (D22), F1 extra info + IBAN | lezen |
| 15 | BNLEVC5 maken leveringsbons | `bnlevc5.py` + `wang/bonwerk.py`: afdeling, klant (99999 = nieuwe gegevens alleen op de bon, 4499 = kasverkoop), bonlijnen (typenr, lijst/lijn of /tekst; prijs C(coëf)/P(nr)/bedrag/bedrag+`/` = incl. BTW; BTW-code, recupel, PRIJS TE LAAG), kortingen, facturatie-, betaal- en afhaalcode, afhaler, afdruk (PDF in teststand). Schrijft ALLEEN naar `werkkopie\bons` (bon, tellers A2, kasboek, klant P(7)) en `werkkopie\lijsten` (stock). Niet: wit/bruincode, extra kopies, kasverkopen afsluiten, depannageklant aanmaken | werkkopie |
| 16 | BONCOPY0 dubbels van bons | `boncopy0.py`: bonnr, aantal exemplaren, 1 = copy / 2 = copy zonder prijs; afdruk "COPY BONNR" met lijnen, recupel, kortingen, totalen, betalingen (kasboek), levering en afhaler. Leest eerst de bons uit de werkkopie, dan D1D/D1E/D1F. Mail (printer 4) niet | lezen |
| 12 | VRIJART0 vrijmaken artikels | `vrijart0.py`: toont de bezet-markering (B5$/B7$) van lijsthoofd/artikel in de Wang-kopie (ter info; Python zet niets bezet) en kan het schrijfslot van de werkkopie verwijderen | lezen |
| 18 | BESTELB6 bestelbrief maken | `bestelb6.py`: T1/T2; 3 direct per artikel (typenr, lijst/lijn, 99 vreemd artikel), 1/2 lijsten overlopen (stock+backorders < minimum, per leverancier); leverancier of 99 vreemd adres, besteldatum, aanhef en afsluitzin (1-3/99), aantal, extra korting, opmerking. Brief in werkkopie\bestel\T<n>\<ref>.json (ref volgt /BLIJST), backorders S7(1..3) in de werkkopie van de lijst, afdruk zoals 19. Lijst '0000' en e-mail niet | werkkopie |
| 19 | COPBEST6 copy bestelbrief | `copbest6.py` + `bestel.py`: (ook de werkkopie-brieven van 18) bestellijst T1/T2 (/BLIJST1-2 op D91), bestelbrief /<file>; afdruk met leverancier, ref, datum, aanhef, lijnen (typenr + omschrijving uit stock), extra korting, slot; opties op te zenden/niet, met/zonder prijs, alle lijnen/backorders. Gira in het Duits | lezen |
| 20 | INBKBST7 inboeken bestellingen | `inbkbst7.py`: 3 lijst lopende bestelbrieven, 8 overzicht artikels in bestelling (backorder/volledig/alle, gesorteerd op typenr), 1 inboeken via bestelbrief en 5 inboeken zonder brief (stock S6(1), waarde S4(2), backorders S7, laatste levering S7(5) in de werkkopie van de lijst; geleverd en AFW in de brief), 6 facturatie (aantal gefactureerd per geleverde lijn, daarna bestelbrief wissen als alles geleverd en gefactureerd is; werkkopie bestel/D91/<file>.json en bestel/gewist.json). 2 wissen en 7 verbeteren bestelbrief (per lijn alle velden) ook op werkkopie. 4 verbeteren /BLIJST-index, lijst '0000', historiek en archief niet | werkkopie |
| 21 | ENDART0 verplaatsen artikels | `endart0.py`: 1 einde-reeks artikels schrappen (zonder stock / +omzet / +levering >3j), 4 alfabetisch sorteren per lijst (werkkopie), 6/8 lijst per kortingsgroep / artikelgroep, 2 einde reeks en 7 per kortingsgroep naar nieuwe lijsten (40 per lijst), 3 alfabetisch naar nieuwe lijsten (37 per lijst), 5 artikels uit 0040-0044 naar de lijst van een gelijkaardig typenr; stockwaarde en omzet/winst a rato gaan mee | werkkopie |
| 27 | INVERKGR voortverkopers | `inverkgr.py`: 2 artikelgroepen (VERKGR, D18), 4 zakencijfer per voortverkoper (A#nnnnn op D14, met/zonder prijscoeff), 5 klanten met file pointer, 8 voortverkopers zonder file pointer; op de werkkopie (werkkopie\verkoop): 1 groepen inbrengen, 3 verkopen inbrengen bij klant (+ prijscoeff, zet pointer), 6 jaargegevens even/oneven jaar wissen, 9 verkoopfile + pointer schrappen, 10 prijscoeff bij klant (stock en '0000'), 11 A##-files aan KORTGRP2 aanpassen, 12 kortingscodes printen, 13 1 groep aanpassen bij KNX-klanten, 14 KNX klantnrs/groepen. 7 omzetlijst per verkoopgroep. Zoekklant (5) en artikel opzoeken (4) lezen de werkkopie mee | werkkopie |
| 28 | FILEART1 prijslijsten verwerken | `fileart1.py`: job 1 vereenvoudigd: leverancier kiezen (vaste tabellen + recordlayouts van de Wang), bestand uit werkkopie\prijsfiles, testrecord, per typenr opzoeken; lijstprijs/verkoopprijs/nettoprijs/verpakking/leverancier aanpassen in de werkkopie (of proef), controle prijsverschil >10%, stockwaarde lijsthoofd; lijst prijswijzigingen + niet gevonden. Job 5 kortingsgroepen (KORTGRP2, D95) en 8 parameters (PRSPARAM, D95) aanpassen naar werkkopie json; job 7 prijscodes/artikelgroep/leverancier/inkoopcode van onze artikels zetten volgens kortingsgroep (stockwaarde mee). Job 1 bewaart de niet gevonden records als NOTFOUND (werkkopie
otfound.json); job 2 neemt ze op in de stock (zelf lijst + lijn, of nieuwe lijsten), job 3 schrapt ze in '0000', job 6 verbetert/wist/voegt toe in '0000' (werkkopie\0000.json, Data.artikels_0000 past dit toe). Job 4 (sorteren '0000') is in Python niet nodig. Prijscodes herberekenen, '0000' en jobs 2-8 niet | werkkopie |
| 29 | GBFLOPP1 lezen Windows-files | `gbflopp1.py`: kiest een .txt uit C:\PRIJS (instelling `prijs_map`) en kopieert het naar `werkkopie\prijsfiles\<NAAM>.txt` (standaard LEVFILE) voor taak 28. Diskette/FAT-analyse niet overgenomen | werkkopie |
| 25 | CHEQKAS0 kasboek | `cheqkas0.py`: 1 niet behandelde bons per factuurcode, 2 kasverrichtingen (alleen voorlopig, liggend), 4 bons nog af te halen, 5 offertes; telkens met de werkkopie-bons. 3 cheques en definitief afsluiten niet | lezen |
| 38 | OFFERTES offerte bons | `offertes.py`: 1 = maken (bnlevc5 in offerte-modus: geen stock/kas, FC 2, afhaalcode 9, INFO), 2 = printen (boncopy0, "OFFERTE NR"), 3 = wijzigen (vereenvoudigd: lijnen schrappen/toevoegen, opnieuw afsluiten, zelfde nummer), 4 = converteren naar leveringsbon (nieuwe bon, stock afgeboekt) of BESTELLING.CSV (aantal;typenr, in de uitvoermap). Alles in de werkkopie | werkkopie |
| 17 | CONLBN6 consulteren lev.bon | `conlbn6.py`: 1 bon (klant, alle lijnen, recupel/korting, totaal excl/incl), 2 bonbetalingen uit het kasboek (D1F). Bon 26659 vergeleken met global5 (1433.40 / 1734.41). Wijzigen van bonlijnen/klant en betalingen inbrengen/verbeteren (3-5) NIET | lezen |
| 22 | LOOKFAC4 stat uitg fact | `lookfac4.py`: omzet per goederencode over een periode uit de factuurlijnen (D23/D24/D25), korting a rato, recupel apart; zonder klantdetail = globale lijsten per klantgroep, met klantdetail = per klant (enkele codes of alle). Gecontroleerd: klant 10207 = verkoopcijfers A#10207 (43.436,19). Alle klanten ± 1,5 min | lezen |
| 23 | KASVERK0 afsluitbon kasverkopen | `kasverk0.py`: per afdeling (T1AFILE/T2AFILE/T3AFILE/WEKLIENT/KLIENTD/T1GFILE op D1D) de lijst van de nog niet afgesloten kasverkopen (klant 4499, bonlijnen D1E, betalingen kasboek D1F). Afsluiten van de bon (keuze 2) en bezet zetten NIET in deze versie | lezen |
| 26 | LIJCH0 lijstwijzigingen | `lijch0.py`: per lijst alle artikels met wijzigingsvlag (C7(7)/100 niet 0 of 2), prijs incl. BTW+recupel voor prijscode 1, ST1-3, R/G marge, E einde reeks. Het terugzetten van de vlag na het afdrukken NIET in deze versie | lezen |
| 30 | ZOEKWON opzoeken woningen | `zoekwon.py`: woning op nr / naam / tel / postnr+straat via WOONKEY (D17), scherm met toestellen, huur/onderhoud (HUURPSE), maatschappij. Vergeleken met global5 (woning 31000 identiek). Onderhoudsmodules niet. Verhuring/onderhoud wordt niet meer gebruikt | lezen |
| 31 | ZOEKKL08 bons bij klant | `zoekkl08.py`: klant zoeken zoals ZOEKKL5, openstaande lev.bons, 1 lev.bons detail, 2 leveringsbons, 6 offerten (met DETAIL BON), 4 facturen, 5 factuurlijnen; +10 = afdruk naar een printer van deze pc (PDF in test). Vergeleken met global5 (klant 10207 identiek). 3 werkbons niet (niet meer in gebruik) | lezen |
| 32 | LOOKFACT typenr in factuurhistoriek | `lookfact.py`: 1 tekst-/cijferzone per sector (D25/D24), 2 alle factuurlijnen met dit typenr + totaal (met controle of de lijn bij de factuur hoort), 3 heruitprinten = bewaarde factuurtekst UFCnnnnn.TXT. Wijzigjobs 4-7 niet. Opm.: LOOKFACT zelf leest de tekstzone met de oude veldlengte (fout bij de nieuwe structuur) | lezen |
| 33 | HISTOST0 typenr in artikelhistoriek | `histost0.py`: historiekzone D93 (stockl1.bs2): 1 per sector, 2 per typenr (printer: met leveringsbon/werkbon en klant), 3 stat inkomende aantallen, 4 per datum. Zelfgebouwde index `cache\hist_d93.pkl` (eerste keer ± 2,5 min, daarna direct) | lezen |
| 39 | ZKART4 consult artikels spec. | `zkart4.py`: scherm van ZKART0 + K = klant kiezen; rij SP VVP toont de prijs voor die klant volgens de verkoopfile A#nnnnn (prijsnr 9.0n of coëfficiënt). Kortingsgroep per leverancier (A##) en OFFERTE.TXT niet. Nog niet naast global5 gelegd | lezen |

Items 10-40 en de niet-omgezette deeljobs tonen een melding. Elk scherm volgt de tekst en posities uit
de BASIC-bron (`SRC\D52\*.TXT`); de regelnummers staan in de kop van elk Python-bestand.

## Gegevens - er wordt NIETS naar de Wang geschreven

- **Stocklijsten, LIJSTEN, TOESLAG, RECUPEL8, NBTWCD**: rechtstreeks uit een *kopie* van platter D91,
  standaard de nieuwste `BACKUP\STOCK_D91_*.BS2` (alleen lezen, `wang/wangbestand.py`).
  Een andere kopie kiezen: `instellingen.json` met `{"d91_kopie": "BACKUP\\STOCK_D91_2026-12-08.BS2"}`.
  Nieuwe stand: kopieer de live `stock.bs2` (D91) opnieuw naar BACKUP met de datum in de naam.
- **Klanten/leveranciers**: `EXPORT\uit\klanten.csv`, `leveranciers.csv` en `EXPORT\KLANTEN.TSV` (CL-export).
- **0000-artikels**: `EXPORT\uit\artikels_0000.csv`.
- **"Printer"**: na de selectie kies je 1 = scherm (bladeren met Return, `^` vorige, `>`/`<` opzij),
  2 = bestand in `PYTHON\uitvoer`, 3 = bestand en meteen openen. Excel-exports worden `.csv` (puntkomma, komma-decimalen).

## Werkkopie (jobs 3, 4, 9)

Wijzigingen gaan naar `PYTHON\werkkopie`: één JSON per gewijzigde lijst (`lijsten\<naam>.json`),
`lijstnamen.json` (de LIJSTEN-tabel) en `wijzigingen.log`. Een gewijzigde lijst wordt daarna overal
(prijslijst, consulteren, ...) uit de werkkopie gelezen. Elk scherm van die jobs toont onderaan een
omgekeerde balk *WERKKOPIE*, en het menu meldt het zolang er een werkkopie is.
Opnieuw beginnen = de map `werkkopie` verwijderen.

## Prijsberekening

`wang/prijzen.py` volgt PRIJSLS2 regels 4800-5480: lijstprijs x prijscode C6(x) x toeslag T(C7(3)),
+ recupel U7 x R00(C7(1), kolom), + btw NBTWCD(C7(4)); afronding in euro: prijscode 1 en 5 (of alle als
C5(2)/10 = 1) op hele euro boven 20 EUR, anders op 0,10; soort 3 op 5/10. Een vaste verkoopprijs P6(4)
wint voor prijscode 1 (`*`). Inkoop: nettoprijs P6(5) of lijstprijs x C6(7) x toeslag.

## Testen zonder venster

`python test_scherm.py 6 0062/16 0` speelt invoer af (eerste waarde = job) en drukt elk scherm als tekst af.

## Meerdere stations (multi user) en afdrukken

Zoals op de Wang (server + terminals): één gedeelde datamap, per PC een terminalnummer met eigen startmenu en printer.

| map / bestand | inhoud | gedeeld? |
|---|---|---|
| `bron_map` (standaard `BASIC2C\`) | `BACKUP\` platter-kopieën, `EXPORT\` CL-export | alleen lezen |
| `data_map` (standaard `PYTHON\`) | `werkkopie\`, `cache\`, `printers.json`, `terminals.json`, `stations\` | **gedeeld** |
| `uitvoer_map` (standaard `PYTHON\uitvoer\<PC>`) | rapporten, afdrukbestanden, `fouten.log` | per station |

**Opzetten op het netwerk** - gewoon met `INSTALLEER` (keuze 2 = server, 3 = nieuwe terminal; `PYTHON\installatie.py`). Met de hand:
1. Zet BASIC2C (of enkel de gegevens) op de server, bv. `\\server\wang`.
2. `PYTHON\instellingen.json` (zie `instellingen.voorbeeld.json`): `{"data_map": "\\server\wang\data", "bron_map": "\\server\wang\BASIC2C"}`
   (of omgevingsvariabele `WANG_DATA`). Staat het programma zelf op de share, dan geldt dit bestand voor alle PC's.
3. Start op elke PC één keer het menu: `data_map\stations\<PCNAAM>.json` wordt aangemaakt (terminal 1).
4. MENU.MN **18 = INGEVEN TERMINALS** (vanuit MENU.TZA: 40, dan 18):
   1 = terminalnummer van deze PC, 2 = per terminal startmenu (TZA, MN, BH, ST, PS, AL), standaardprinter en
   afdruk PDF/ECHT, 3 = eigen printer voor deze PC (wint van de tabel), 4 = eigen afdruk PDF/ECHT/volgens tabel.
   Dat komt in `terminals.json` (gedeeld) en `stations\<PC>.json`, bv.
   `terminals.json` = `{"1": {"menu": "MENU.MN", "printer": 1, "pdf_test": false}, "2": {"menu": "MENU.TZA", "printer": 3}}`
   en `stations\TOONZAAL2.json` = `{"terminal": 2}` (terminal 1 drukt echt af, terminal 2 maakt PDF's).
5. MENU.MN **17 = INGEVEN PRINTERS** toont de printertabel (`printers.json` = PRINTERS van D11) en welke printers op deze PC gevonden worden.

Stationnaam = `WANG_STATION`, anders in een Extern bureaublad-sessie `%CLIENTNAME%` (alle sessies op een
terminalserver delen dezelfde `%COMPUTERNAME%`), anders `%COMPUTERNAME%`. `WANG_TERMINAL=n` overschrijft het
terminalnummer (bv. een tweede venster op dezelfde PC). Het venster toont menu, station en terminal in de titel.

**Gelijktijdig schrijven**
* Slot per record (`wang/sloten.py`): `werkkopie\.sloten\lijst_<naam>.slot`, `lijstnamen`, `0000`, `bons_<afdeling>`,
  `bons_klanten`. Twee stations die verschillende lijsten of afdelingen bewaren, wachten niet op elkaar.
* Het slot op de hele werkkopie (`werkkopie\.schrijfslot`) blijft voor taken die veel bestanden samen schrijven
  (INBKBST7, BESTELB6, FILEART1, INVERKGR, GBFLOPP1); het sluit alle recordsloten uit.
* Een slot ouder dan 60 seconden (vastgelopen PC) wordt opgeruimd; taak 12 keuze 3 toont alle sloten en kan ze verwijderen.
* Versiecontrole blijft: werd een lijst intussen door een ander station bewaard, dan "NIET BEWAARD: LIJST ... INTUSSEN GEWIJZIGD OP <PC>".
* Leveringsbons: bewaren twee stations tegelijk een bon in dezelfde afdeling, dan krijgt de tweede het volgende vrije
  bonnummer (getoond na het bewaren en op de afdruk); de tellers A2() worden herberekend. Het logboek vermeldt het station.
* Testen zonder tweede PC: `python test_multiuser.py` (4 stations x 25 bewerkingen op een tijdelijke map; `python test_multiuser.py 8 40` = 8 stations).

**Afdrukken**: keuze **4=PRINTER** bij de uitvoer. Printertabel `printers.json` = PRINTERS van D11
(omschrijving, Windows-naam, lade); er wordt gecontroleerd of de Windows-printer op deze PC bestaat
(zoals `wangprint printers`). Daarna `WANGprint bestand /k=1 /f=0 /p=1<lade> /pn=<naam> [/LC]`; printer 6 = voorbeeld.
RETURN bij de printervraag = de standaardprinter van deze terminal.
* **PDF of echt, per terminal**: `"pdf_test"` in `terminals.json` (18, keuze 2, of INSTALLEER 3); een eigen
  `"pdf_test"` in het stationsbestand wint (18, keuze 4). Ontbreekt het (standaard), dan wordt niets afgedrukt
  maar maakt WANGprint 3 (Python) een PDF in `BASIC2C\PDF`. Met `"pdf_test": false` gaat de afdruk naar de
  Windows-printer; een fout van WANGprint (printer niet gevonden, ...) komt in `fouten.log` van het station.
  Facturen (KLIFAK5, einde) gaan naar de standaardprinter van de terminal (vroeger altijd voorbeeld).

## Platterkopieën en hulplagen

- `kopie_platters.py` kopieert de platters (D11 ... D95) uit `i:\platters` naar `BASIC2C\BACKUP\<NAAM>_<DEV>_<datum>.BS2` (alleen-lezen kopie). `wang/platters.py` opent altijd de nieuwste kopie per device.
- `wang/relaties.py`: klanten/leveranciers (D19, huidige bewoners D17), extra info (D29), inkomende (D22) en uitgaande facturen (D23, detail D24/D25).
- Niet gekopieerd (dus niet gebruikt): D27, D37, D39, D47, D49 (extra toestel-info, sleuteladres).
- De broncode in `SRC\D52` is per regel na 255 tekens afgekapt (PROG2TXT). Teksten die daar afgekapt zijn (bv. betaalcodes 13-19 in ZOEKKL5) staan als "Betaalcode n".

Niet omgezet (niet meer in gebruik volgens Alain, 2026-12-08): werkbons (34, 35, 37; `lstwrkb2.py` is een onafgewerkte aanzet, niet in het menu), verhuring/onderhoud/herstellingen.

**SERVER2012 (schijf J: in global5).** `config.SERVER_MAP` = `BASIC2C\SERVER2012` (of omgevingsvariabele `WANG_SERVER` / instellingen.json `server_map`); J: = `SERVER2012\Boekhouding\global_data` (`config.J_MAP`); `config.server_pad("UITGFACT")` vervangt `J:\UITGFACT`. Zolang een map daar nog ontbreekt, wordt J:\ gelezen.

**Hoofdmenu.** Keuze 40 in MENU.TZA opent het hoofdmenu MENU.MN ("M E N U 'S", PROGR.MN): 25 = MENU TOONZAAL ALAIN, 25.n = item n daaruit, 0 = einde. De andere menu's (boekhouding, stock, ...) tonen "NOG NIET OMGEZET".
