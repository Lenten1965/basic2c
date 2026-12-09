# CL-exportreeks (8 december 2026)

Exportprogramma's die de klanten, leveranciers en facturen zonder vragen uit het
Wang/BASIC-2C-systeem halen. Alle programma's **lezen alleen**: ze schrijven
uitsluitend naar `Documents\BASIC2C\EXPORT\` op de pc, nooit naar een platter.

## Werkplatter: D66

| Kandidaat | Bevinding | Oordeel |
|---|---|---|
| **D66** `i:\platters\copy\plat66.bs2` | Volledig leeg (current end 9 van 38.900 sectoren), ongewijzigd sinds 30/07/1999. Alleen de DEFDEV-programma's koppelen hem; MOVEALL kan hem overschrijven met D16 (zelf leeg). | **Voorstel** |
| D68 `plat68.bs2` | Oudste programmaplatter met de minst relevante programma's (ADRESIN, WERKBON1, WIJSTLI: werkbons/atelier, 2000), alle drie ook op D12/D52/D62/D6A/D82. Maar de catalogus is vol (9.992 van 9.999). | onbruikbaar zonder opruimen |
| D62 / D6A / D82 | Kopieën uit 2008, maar met programma's die op D52 niet meer staan. | niet aanraken |

Een reservekopie van D66 staat in `BACKUP\PLAT66_2026-12-08.BS2` (SHA-256
B31E447B…5221, gelijk aan het origineel). Let op: optie 6 van MOVEALL
(D16 → D66) zou de CL-programma's wissen.

## Programma's

| Programma | Leest | Schrijft |
|---|---|---|
| `CL-ALLES` | start de rest na elkaar | – |
| `CL-BTW` | NBTWCD (D11) | BTWCODES.TSV |
| `CL-KLANT` | D19 sector nr+10000 (1-19999), D29 extra info | KLANTEN.TSV, KLANTCIJ.TSV, KLANTEXT.TSV |
| `CL-LEV` | D19 (20000-21499), D29 contactpersonen | LEVERANC.TSV, LEVCIJF.TSV, LEVCONT.TSV |
| `CL-UFACT` | D23 koppen, D24 cijferlijnen, D25 tekstlijnen | UFACT.TSV, UFLIJN.TSV |
| `CL-IFACT` | D22 | IFACT.TSV, IFACTBED.TSV |

Elk programma schrijft ook een `CL-xxx.LOG` met tellingen en fouten.

## Installeren (schrijft naar D66: alleen na akkoord)

1. Niakwa starten, in immediate mode gaan.
2. `python wangtype.py CL\INSTALL_CL.TXT 20` en het Niakwa-venster aanklikken.
   Het script typt elk programma in en bewaart het met `SAVE T/D66,"CL-…"`.
3. Starten: `LOAD T/D66,"CL-ALLES"` en `RUN`. Liefst als niemand anders werkt.

## Koppelingen (sleutels in de export)

- klant/leverancier/onkostenrekening = `NR`; record op D19 sector NR+10000;
  `K` heeft een decimale subcode (17700.5).
- uitgaande factuur: `SLOT` = factuurnummer (slot N op D23 sector INT(N/4)+10000);
  `KLANTNR` = klant; `VOLGENDE`/`VORIGE` = dubbel gelinkte ketting per klant;
  klant `P1` = eerste, `P3` = laatste factuur.
- factuurlijn: `SLOT` + `LIJN` (+ `DEEL` voor vervolgtekst). Cijferlijnen vanaf
  `LIJNADRES` op D24, zolang P2_1 mod 100000 = factuurnummer; P2_3 wijst naar de
  tekstlijn op D25.
- inkomende factuur: `SLOT` = ons nummer, `LEVNR` = leverancier, `LEVFACTNR` = nummer
  van de leverancier.
- Factuurnummers worden hergebruikt (UITINK): de export toont de huidige bezetting.

## Formaat

- **Ruwe laag (BASIC)**: TAB-gescheiden tekst met kopregel, één bestand per
  recordsoort, waarden exact zoals opgeslagen (centen, DDMMJJ, codes samengepakt).
  Een TAB komt in Wang-tekst niet voor, dus geen quoting nodig; elke regel < 255 tekens.
- **Bruikbare laag (Python)**: `cl_lees.py` maakt UTF-8 CSV's (relationeel, één tabel
  per entiteit) en `facturen_uit.jsonl` (factuur met klant en lijnen genest).

## Controle zonder Wang

`cl_sim.py` + `wangdisk.py` lezen de .bs2-bestanden rechtstreeks (alleen lezen)
en maken dezelfde TSV's in `EXPORT\SIM`. Proef op 8-12-2026: 19.999 klantslots
(3.552 geschrapt), 1.500 leveranciers/onkostenrek., 63.871 uitgaande facturen met
167.098 lijnen, 43.202 inkomende facturen; elke factuur hangt aan een bestaande
klant/leverancier en elke klantketting (P1) klopt.

## Stocklijsten en artikelbestand (toegevoegd 8-12-2026)

Programma's op D66: **CL-STOCK** (stocklijsten op D91) en **CL-ART0** (het grote "0000"-artikelbestand op D95). CL-STOCK start CL-ART0 vanzelf; CL-ALLES draait ze mee na CL-IFACT.

Los starten: `LOAD T/D66,"CL-STOCK"` en `RUN` (of `python wangtype.py CL/START_STOCK.TXT 3`). Duurt ongeveer 2 minuten. Alleen lezen: de bezet-markering die de gewone stockprogramma's zetten, wordt niet gebruikt.

Ruwe bestanden in EXPORT: STLHOOFD, STLCIJF (lijsthoofden), START, STARTCIJ, STARTST (artikels, sleutel LIJST + LIJN), ART0000, ART0000B (sleutel REC = recordnummer in "0000"). Stuurtekens in tekstvelden worden spatie.

Daarna `python CL\cl_lees_stock.py` → EXPORT\uit: stocklijsten.csv, stockartikels.csv, artikels_0000.csv, stocklijsten.jsonl, controle_stock.txt.

Koppeling met facturen: een factuurlijn begint met het typenummer, gevolgd door een komma. Vergelijk zonder spaties en in hoofdletters (eerste 17 tekens).
