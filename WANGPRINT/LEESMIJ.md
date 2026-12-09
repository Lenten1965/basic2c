# WANGprint 3 (Python + Qt6)

Vervanger voor `wangprint.exe` v2.0. Zelfde commandline en zelfde stuurcodes,
zodat de WANG-software niets merkt. Tekent met Qt6 (PySide6) naar printer,
preview of PDF.

## Gebruik

```
wangprint <bestand> [/k=n] [/f=n] [/p | /p=pl] [/q=pl] [/pn=naam[,l]] [/qn=naam[,l]]
          [/A3] [/LS | /LC] [/c=xxx,yyy] [pad.jpg] [?]
          [/jf=pad.jpg] [/jp=pad.jpg,x,y[,b,h]] [/jall] [/pdf=pad.pdf]
wangprint printers | lades<n> | papier<n>
```

| Argument | Werking | Standaard |
|---|---|---|
| `<bestand>` | WANG-bestand. Zonder pad: in Mijn documenten (instelbaar). Een leidende `\` valt weg zoals in v2. `GEEN` = enkel het formulier | ingebouwde testbon |
| `/k=n` | Aantal afdrukken (origineel + kopies) | 1 |
| `/f=n` | Formulier 0, 1, 2, 3, 5 (of een ander nummer 0-9 dat in `formulieren.toml` staat); +20 KOPIE | 2 (Bon) |
| `/p` | Eerst een voorbeeld (alle afdrukken); de knop Afdrukken drukt af zoals zonder voorbeeld (origineel op `/p=`, kopies op `/q=`), Sluiten drukt niets af | |
| `/p=pl` | Printer p, lade l (v2). Nieuw: `/p=12,3` of `/p=123` voor printer 12 lade 3, `/p=12,` zonder lade | standaardprinter |
| `/q=pl` | Printer en lade voor de kopies, zelfde schrijfwijze | zie `kopie_printer_zonder_q` |
| `/pn=naam[,l]`, `/qn=naam[,l]` | Printer voor origineel / kopies op de eerste letters van de naam (bv. `/pn=Brother` = eerste printer waarvan de naam met "Brother" begint; hoofdletters maken niet uit; geen enkele naam begint zo, dan een printer die het woord bevat). Optioneel lade erachter: `/pn=Brother,5`. Zonder lade geldt de lade uit `/p=` of `/q=`. Namen met spaties tussen aanhalingstekens: `/pn="HP LaserJet",5` | |
| `/A3` | A3-papier (anders altijd A4). Kan de printer geen A3, dan wordt alles verkleind op A4 afgedrukt | A4 |
| `/LS`, `/LC` | Liggend; `/LC` met Courier 8pt | staand 11pt |
| `/c=xxx,yyy` | Verschuiving van de achtergrond-JPG in 1/10 inch (v2) | -20,-20 |
| `pad.jpg` | Achtergrond op ware grootte, pagina 1, verschoven met `/c=` (v2) | |
| `/jf=pad.jpg` | **Nieuw.** Afbeelding over de volledige pagina, geschaald, verhouding behouden | |
| `/jp=pad.jpg,x,y[,b,h]` | **Nieuw.** Afbeelding op x,y mm vanaf de linkerbovenhoek, optioneel breedte en hoogte in mm | ware grootte |
| `/jall` | **Nieuw.** Afbeeldingen op elke pagina i.p.v. enkel pagina 1 | |
| `/pdf=pad.pdf` | **Nieuw.** Schrijft een PDF i.p.v. af te drukken (alle afdrukken) | |
| `?` | Zelfde als `/p`: eerst een voorbeeld, afdrukken met de knop. Meestal op het einde: `wangprint factuur.txt /f=1 /p=25 ?` | |
| `printers`, `lades<n>`, `papier<n>` | Lijst printers, lades of papierformaten van printer n | |

Meerdere afbeeldingen mogen; ze worden in volgorde getekend, onder de tekst.
Formulieren 4, 6, 7 en 8 bestaan niet meer. Die nummers mogen opnieuw
gebruikt worden voor een nieuw formulier in `formulieren.toml` (bv. met de
formulier-editor). Een nummer dat daar niet staat geeft
formulier 3 (enkel briefhoofd) en een regel in het logbestand. Ook +10 (zonder
briefhoofd) is weggelaten: /f=11 wordt afgedrukt als /f=1, met briefhoofd en
een regel in het logbestand.

## Lettertypes

Formulieren en briefhoofden in Arial (slogan in Brush Script MT), de tekst
uit WANG in Courier New, het klassieke schrijfmachine- en daisywheel-lettertype,
zoals in v2. De test-PDF's in `testuitvoer` zijn gemaakt op een machine zonder
Windows-lettertypes en gebruiken daarom gelijkwaardige vervangers (Nimbus Mono,
een Courier-kloon, en Liberation Sans voor Arial). Op Windows worden de echte
lettertypes gebruikt.

## Stuurcodes (eigen dialect van v2, géén echte EPSON)

| Code | Betekenis |
|---|---|
| `ESC ! 0` | Normaal, zwart |
| `ESC ! 1` / `4` / `6` | Font 1 / 3 / 4 pt kleiner |
| `ESC ! 2` / `3` | Rode / grijze tekst |
| `ESC ! 8` / `24` | Vet / vet + onderlijnd |
| `ESC ! 64` / `80` / `128` | Cursief / vet cursief / onderlijnd |
| `ESC @` | Positie en font terug naar start |
| `ESC B n… NUL` | Verticale tabs (regels) |
| `ESC C n` | Paginalengte, genegeerd |
| `ESC D n… NUL`, `ESC D NUL` | Horizontale tabs (kolommen van 1/10 inch), teller terug |
| `ESC G` / `ESC H` | Vet aan / uit |
| `HT`, `LF`, `CR`, `VT` | Tab, nieuwe regel, terug, volgende verticale tab |
| `FF` | Nieuwe pagina (niet als er daarna niets meer komt) |
| `SO` | Dubbel groot en vet tot het einde van de regel |
| tekst `COPY ` of `KOPIE ` | KOPIE-stempel |

Tekst wordt gelezen als Windows-1252 (euroteken = byte 0x80).

## Wat is opgelost t.o.v. v2.0

- **Papier altijd A4** (of A3), niet meer Letter.
- **Laatste regel zonder CR/LF** wordt nu ook afgedrukt.
- **Linkermarge**: v2 tekende vanaf de bedrukbare rand van elke printer, waardoor
  "Microsoft Print to PDF" de tekst 4 mm verder links zette en afknipte. Nu wordt
  vanaf de papierrand getekend met de oorsprong van de productieprinter (16,6/100
  inch, instelbaar). Elke printer en elke PDF geeft hetzelfde resultaat, gelijk
  aan de productie-afdrukken (getoetst op UFC23807.pdf: posities tot op 0,2/100 inch).
- **Printers vanaf 10**: `/p=12,3`, `/pn=`, en vaste nummers in `config.toml`
  die niet verschuiven als er een printer bijkomt.
- **Kopies**: paginanummer en achtergrondafbeelding beginnen bij elke kopie
  opnieuw; elke kopie is gelijk aan het origineel, met KOPIE-stempel.
- **Geen crash bij onbekende codes** (v2 riep de debugger op); ze worden
  overgeslagen en gelogd in `wangprint.log`.
- **Korte bestandsnamen** (4 tekens of minder) worden herkend.
- Afbeeldingen blijven niet meer vergrendeld en worden één keer gelezen.

Bewust zoals v2 gehouden (de WANG-bestanden zijn erop afgesteld): tekstverschuiving
-25 bij formulier 1, 3 en 5 (de eerste 2 à 3 kolommen vallen van het blad, WANG
zet daar spaties), de sprong naar Y=920 (Y=200 bij formulier 5) onderaan,
VT zonder Y-verschuiving, regelafstand = hoogte van het huidige font, en de
tekenbreedte van GDI+ (9,44/100 inch bij 11pt).

## Aanpassen

- `formulieren.toml`: briefhoofden, factuurkaders, voetregels en KOPIE-stempel
  als lijst van teksten, lijnen, kaders en afbeeldingen. Adres, telefoon, IBAN
  enz. pas je hier aan zonder iets te herbouwen.
- `config.toml`: oorsprong, standaardformulier, standaardmap, waar kopies
  heen gaan zonder `/q`, vaste printernummers, meldingen en logbestand.
- `afbeeldingen/`: logo's (uit de v2-EXE gehaald).

## Bouwen en testen

Beknopte handleiding voor gebruikers: `handleiding.txt` (komt ook naast de exe).

`bouw.bat` maakt ook `formuliereditor.exe` (zie `FORMULIEREDITOR.md`) in dezelfde
map, zodat de editor `formulieren.toml` naast `wangprint.exe` bewerkt.

Python 3.11 of nieuwer op Windows, dan `bouw.bat`. Dat installeert de
afhankelijkheden in `.venv`, draait de tests en maakt `dist\wangprint\` met
`wangprint.exe` en de aanpasbare bestanden ernaast. Die map kopieer je naar
de plaats van de oude EXE.

Zonder bouwen: `python wangprint.py bestand.txt /f=5 /pdf=test.pdf`.

Tests: `python -m pytest tests`. `test_referentie.py` vergelijkt met de
voorbeeldbestanden in de map erboven (`UFC23807.TXT` / `.pdf`).

## Structuur

| Bestand | Rol |
|---|---|
| `wangprint.py` | Startbestand |
| `wangprint/cli.py` | Commandline (v2-compatibel) |
| `wangprint/escp.py` | Stuurcodes naar paginamodel (zonder Qt, getest) |
| `wangprint/render.py` | Tekenen met QPainter: overlays, tekst, afbeeldingen |
| `wangprint/uitvoer.py` | Printers, lades, afdrukken, preview, PDF |
| `wangprint/venster.py` | Instellingenvenster zonder argumenten |
| `wangprint/app.py` | Verloop, meldingen, logbestand |
