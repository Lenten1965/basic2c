# BASIC2C in de browser (multi user)

Elke gebruiker meldt zich in de browser aan met **naam en wachtwoord** en komt in zijn **eigen Wang-terminal**:
80 x 24, dezelfde menu's, schermen en taken als het PC-menu (`PYTHON/wang_menu.py`). Er wordt geen enkele
taak opnieuw geschreven: de webterminal gebruikt dezelfde code (`PYTHON/wang`), alleen het venster is anders.

## Hoe het werkt

```
browser (canvas 80x24)  <-- websocket -->  wang_web.py  <-- stdin/stdout -->  terminal_proces.py (1 per gebruiker)
                                           login, sessies                    menu + taken, WANG_STATION=WEB-<NAAM>
```

* **Eén proces per gebruiker.** Elke ingelogde gebruiker is een eigen *station*, net als een PC in de
  multi-user-versie: eigen terminalnummer en printer (`<data_map>/stations/WEB-<NAAM>.json`), eigen
  uitvoermap, en op de gedeelde werkkopie hetzelfde schrijfslot en dezelfde versiecontrole
  ("NIET BEWAARD ... INTUSSEN GEWIJZIGD"). Een lange taak van de ene gebruiker houdt een andere niet op.
* **Terminal blijft aan.** Opnieuw aanmelden (andere browser, ander toestel, pagina herladen) brengt je
  terug in dezelfde terminal, op hetzelfde scherm. Twee vensters van dezelfde gebruiker tonen hetzelfde scherm.
  `0` in het menu sluit de terminal; een klik op *NIEUWE TERMINAL* start een nieuwe.
  Een terminal zonder browser stopt na 240 minuten (`--inactief`).
* **Afdrukken / bestanden.** Uitvoer 1=SCHERM 2=TXT 3=EXCEL 4=PRINTER. Elk gemaakt bestand (PDF van de
  printer WINDOWS (Preview), TXT, CSV voor Excel) wordt meteen gedownload; onderaan staat 30 seconden
  *GEDOWNLOAD*. In Chrome/Edge: in de downloads "Bestanden van dit type altijd openen" opent ze voortaan meteen.
  Een gebruiker kan alleen de bestanden van zijn eigen terminal openen.
* **Handleiding.** Knop **HANDLEIDING** bovenaan (alle gebruikers): `/handleiding` toont `BASIC2C/HANDLEIDING.html`
  (stijl en script ingebouwd; de CSP laat enkel die via hun sha256-hash toe).
* **Toetsen.** Zoals in het venster: tekens, Return, Backspace, Delete, Esc, F1-F12, PgUp/PgDn.
  Omdat de browser zelf sommige F-toetsen gebruikt, staat onderaan ook een rij knoppen (ESC, F1-F12, PG, RETURN).
  Plakken (Ctrl+V) werkt; op een tablet opent een tik op het scherm het toetsenbord.

## Installeren

```
pip install -r WEB/requirements.txt        (aiohttp; PySide6 is voor de webserver NIET nodig)
```
Met de draagbare Python: `RUNTIME\python\python.exe -m pip install aiohttp`.

De server gebruikt dezelfde instellingen als de PC-versie (`PYTHON/instellingen.json` of `WANG_DATA`,
`WANG_SERVER`): `data_map`, `bron_map`, `server_map`. Zie `KENNIS_BASIC2C.md`, hoofdstuk 4.

## Gebruikers

Het bestand `<data_map>/gebruikers.json` staat **niet in git**. Wachtwoorden worden niet bewaard,
alleen een PBKDF2-SHA256-hash met zout.

```
python WEB/gebruikers.py toevoegen ALAIN --terminal 2      (vraagt het wachtwoord, min. 8 tekens)
python WEB/gebruikers.py toevoegen PIET --terminal 1 --printer 6
python WEB/gebruikers.py lijst
python WEB/gebruikers.py wachtwoord PIET
python WEB/gebruikers.py uitschakelen PIET   /  inschakelen PIET  /  verwijderen PIET
```
**Zonder opdrachten (18-12-2026)**, drie manieren met dezelfde regels (wachtwoord min. 8 tekens, er blijft
altijd minstens een actieve beheerder; nonactief = kan niet aanmelden maar blijft bewaard):

* **In de browser**: knop **GEBRUIKERS** naast BACKUP (enkel beheerders). Toevoegen, wijzigen (wachtwoord,
  terminal, printer, beheerder), ACTIEF/NONACTIEF, VERWIJDEREN (tweede klik bevestigt). Jezelf kun je niet
  nonactief zetten, verwijderen of het beheer afnemen. Nonactief, verwijderd of nieuw wachtwoord: die gebruiker
  wordt meteen afgemeld en zijn terminal sluit.
* **Op de Pi in de terminal**: `sudo basic2c-gebruikers` (keuzemenu; `bijwerken.sh` zet die opdracht klaar,
  anders `sudo /opt/basic2c/WEB/pi/gebruikers.sh`). Ook `sudo basic2c-gebruikers lijst`.
* **Op een PC (multi user)**: `WEB\GEBRUIKERS.bat` opent een venster (`gebruikers_gui.py`) op de
  `gebruikers.json` van de datamap van die installatie.

`--terminal` en `--printer` komen in `stations/WEB-<NAAM>.json` (zoals #TERM en PN01). Met `--station NAAM`
deelt een gebruiker het stationsbestand van een bestaande PC.

## Starten

```
WEB/START_WEB.sh            of   WEB\START_WEB.bat           -> http://<server>:8080
python WEB/wang_web.py --poort 8443 --cert server.crt --sleutel server.key      -> https
```
Opties: `--host` (standaard 0.0.0.0), `--poort` (8080), `--cert`/`--sleutel` (https), `--inactief` (minuten).

**Server dhollander (nginx op poort 8000 onder `/BASIC2C`, Tailscale, Samba, filebrowser), extern via damme-rpi**: volg `WEB/pi/INSTALLEER.md` (nginx-configuratie en
systemd-dienst staan in `WEB/pi/`). Alle links zijn relatief, dus elk subpad werkt.

**Buiten het eigen netwerk altijd https**: met `--cert/--sleutel`, of achter een reverse proxy
(nginx, Caddy, IIS) die https doet en websockets doorgeeft (`/ws`; de proxy zet `X-Forwarded-Proto: https`).

## Veiligheid

* Sessiekoekje `HttpOnly`, `SameSite=Strict` (en `Secure` onder https), geldig 12 uur. Met het vinkje
  "DIT TOESTEL ONTHOUDEN" 90 dagen, verlengd bij elk gebruik (enkel de hash van het koekje staat in
  `toestellen.json` in de datamap, zodat een herstart van de Pi niemand afmeldt). AFMELDEN vergeet het toestel;
  een nieuw wachtwoord of een uitgeschakelde gebruiker maakt al zijn onthouden toestellen ongeldig.
* 5 foute aanmeldingen vanaf hetzelfde adres = 5 minuten geblokkeerd. Aanmeldingen staan in het logboek.
* De websocket weigert verbindingen van een andere site (Origin-controle). Strikte Content-Security-Policy.
* Alles loopt onder de gebruiker die de server start: geef die enkel de rechten die de PC-versie nodig heeft
  (lezen op BACKUP/EXPORT/SERVER2012, schrijven op werkkopie/uitvoer/PDF). Nooit naar J: of de live platters.

## Backup naar een USB-stick en herstel op een nieuwe Pi

Op de Pi zet `pi/usbbackup.py` (als root, `basic2c-usbbackup.timer`) een volledige kopie op een stick met label
`BASIC2C-USB`: standaard woensdag en vrijdag vanaf 20:00. Instellen: knop **BACKUP** in de terminal (enkel voor
beheerders: `python gebruikers.py beheerder NAAM`) of `sudo basic2c-usbbackup --instellen`. Herstel op een verse
Pi: `INSTALLEER.sh` op de stick, uitleg in [`pi/usbbackup/HERSTELLEN.txt`](pi/usbbackup/HERSTELLEN.txt).
Inschakelen en details: [`pi/INSTALLEER.md`](pi/INSTALLEER.md), stap 11.

## Bestanden

| bestand | wat |
|---|---|
| `wang_web.py` | webserver (aiohttp): aanmelden, sessies, websocket, bestanden |
| `terminal_proces.py` | een Wang-terminal zonder venster (Terminal uit `wang/scherm.py` + `menu.hoofd`) |
| `gebruikers.py` | gebruikersbeheer (opdrachtregel, keuzemenu `menu`) en wachtwoordcontrole |
| `gebruikers_gui.py`, `GEBRUIKERS.bat` | gebruikersbeheer in een venster (PC) |
| `pi/gebruikers.sh` | `sudo basic2c-gebruikers` op de Pi |
| `static/` | aanmeldpagina, de browserterminal (`terminal.js` tekent het scherm zoals `WangScherm`) en de pagina's BACKUP en GEBRUIKERS |
| `pi/usbbackup.py` | backup naar de USB-stick (root-timer), stick voorbereiden, instellen in de terminal |
| `pi/usbbackup/` | `INSTALLEER.sh` en `HERSTELLEN.txt`: gaan bij elke backup mee op de stick |

## Nog niet

* Eigen startmenu per terminalnummer (zoals global5: terminal 2 -> MENU.TZA): nu start elke terminal in MENU.TZA,
  net als de PC-versie.
* Echte printers per gebruiker: afdrukken blijft PDF (teststand) en opent in de browser.
