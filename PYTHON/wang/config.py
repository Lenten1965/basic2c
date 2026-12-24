"""
config.py - waar staan de gegevens, en wie is dit station.

Voorbereid op meerdere PC's (zoals de Wang-terminals op één server):

  programmamap  PYTHON\\                 de code; kan lokaal of op een netwerkschijf staan
  bron_map      standaard BASIC2C\\      BACKUP\\ (platter-kopieën) en EXPORT\\ (CL-export), alleen lezen
  data_map      standaard PYTHON\\       GEDEELD: werkkopie\\, cache\\, printers.json, stations\\
  uitvoer_map   standaard PYTHON\\uitvoer\\<PC>   PER STATION: rapporten, PRINTER.TXT, fouten.log

Instellingen (allemaal optioneel):
  * PYTHON\\instellingen.json  {"data_map": "\\\\server\\wang\\data", "bron_map": "...", "d91_kopie": "..."}
    of omgevingsvariabele WANG_DATA (wint).
  * <data_map>\\stations\\<PCNAAM>.json  {"terminal": 1, "printer": 6, "uitvoer_map": "..."}
    = de tegenhanger van #TERM en de standaardprinter PN01 per terminal in de BASIC-programma's.
    Het bestand wordt bij de eerste start aangemaakt.
  * <data_map>\\terminals.json  (GEDEELD, zoals het programma TERMINAL "INGEVEN TERMINALS" in MENU.MN)
    {"1": {"menu": "MENU.MN", "printer": 1, "pdf_test": false}, "2": {"menu": "MENU.TZA", "printer": 3}, ...}
    = per terminalnummer het startmenu, de standaardprinter en of die terminal echt afdrukt (pdf_test false)
    of elke afdruk als PDF toont (pdf_test true, ook als het ontbreekt).

Volgorde voor een instelling van dit station: stations\\<PC>.json  >  terminals.json[terminal]  >  standaard.
Zo volstaat het om per PC enkel het terminalnummer te zetten; menu en printer volgen dan uit de
terminaltabel (net als global5: terminal 2 -> MENU.TZA en zijn PN01).

Stationnaam: WANG_STATION, anders (in een Extern bureaublad-sessie) %CLIENTNAME% = de naam van de PC
waarvan aangemeld wordt, anders %COMPUTERNAME%. Terminalnummer: WANG_TERMINAL wint van het stationsbestand
(handig voor twee vensters op één PC: `set WANG_STATION=PC1-B` of `set WANG_TERMINAL=3`).
"""
import json
import os
import socket
import sys

PROGMAP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOKAAL = os.path.join(PROGMAP, "instellingen.json")


def _lees(pad):
    if os.path.exists(pad):
        with open(pad, encoding="utf-8") as f:
            return json.load(f)
    return {}


def schrijf_json(pad, inhoud):
    """Veilig wegschrijven: eerst een tijdelijk bestand, dan in één keer vervangen (geen halve bestanden
    als twee stations tegelijk schrijven of de PC uitvalt)."""
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    tmp = f"{pad}.{STATION}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(inhoud, f, ensure_ascii=False, indent=1)
    os.replace(tmp, pad)


def _pad(waarde, basis):
    return waarde if os.path.isabs(waarde) else os.path.normpath(os.path.join(basis, waarde))


INSTELLINGEN = _lees(LOKAAL)


def _stationnaam():
    if os.environ.get("WANG_STATION"):
        return os.environ["WANG_STATION"]
    # Extern bureaublad / terminalserver: alle sessies delen %COMPUTERNAME%, CLIENTNAME onderscheidt ze
    if os.environ.get("SESSIONNAME", "").upper().startswith("RDP") and os.environ.get("CLIENTNAME"):
        return os.environ["CLIENTNAME"]
    return os.environ.get("COMPUTERNAME") or socket.gethostname()


STATION = _stationnaam().upper()
DATA_MAP = _pad(os.environ.get("WANG_DATA") or INSTELLINGEN.get("data_map") or PROGMAP, PROGMAP)
BRON_MAP = _pad(INSTELLINGEN.get("bron_map") or os.path.dirname(PROGMAP), PROGMAP)
# Kopie van de Windows Server 2012-share (in global5 de schijf J:, bv. J:\UITGFACT, J:\WRKBON).
# Volgorde: WANG_SERVER, instellingen.json "server_map", standaard BASIC2C\SERVER2012. Alleen lezen.
SERVER_MAP = _pad(os.environ.get("WANG_SERVER") or INSTELLINGEN.get("server_map") or "SERVER2012", BRON_MAP)
# J:\ in global5 = \\SERVER2012\Boekhouding\global_data (daar staan UITGFACT, KLANTEN, LEVBON, ...)
J_MAP = os.path.join(SERVER_MAP, "Boekhouding", "global_data")
if not os.path.isdir(J_MAP):
    J_MAP = SERVER_MAP


def server_pad(*delen):
    """Pad zoals J:\\<delen> in global5, maar in de SERVER2012-kopie.
    Zolang die map in de kopie nog niet bestaat, blijft J:\\ gebruikt (alleen lezen)."""
    p = os.path.join(J_MAP, *delen)
    if not os.path.exists(p) and delen and os.path.exists(os.path.join("J:\\", delen[0])):
        return os.path.join("J:\\", *delen)
    return p

WERK = os.path.join(DATA_MAP, "werkkopie")
CACHE = os.path.join(DATA_MAP, "cache")
STATIONS = os.path.join(DATA_MAP, "stations")
PRINTERS = os.path.join(DATA_MAP, "printers.json")
TERMINALS = os.path.join(DATA_MAP, "terminals.json")

STATION_STANDAARD = {"terminal": 1, "printer": 6, "menu": "MENU.TZA"}  # 6 = WINDOWS (Preview): veilig, niets gaat zomaar op papier
# Afdrukken als PDF of echt op papier, PER TERMINAL: "pdf_test" in terminals.json (INGEVEN TERMINALS /
# INSTALLEER 3); een eigen "pdf_test" in stations/<PC>.json wint. Staat het nergens, dan PDF (veilig:
# elke afdruk gaat als PDF naar BASIC2C/PDF en opent meteen in de standaard pdf-lezer).
STATION_STANDAARD["pdf_test"] = True
# Voorlopig (Alain, 11-12-2026): mails (FCTMAIL1) gaan via het standaard mailprogramma van de pc naar het eigen
# adres van de pc ("mail_eigen_adres", wordt 1 keer gevraagd) i.p.v. naar de klant; PEPPOL altijd met --test.
# Naar productie: "mail_test": false en "peppol_test": false in stations/<PC>.json.
STATION_STANDAARD["mail_test"] = True
STATION_STANDAARD["peppol_test"] = True

# Wat in een NIEUW stationsbestand komt: printer, menu en pdf_test niet, die volgen uit terminals.json.
NIEUW_STATION = {"terminal": 1}

def _station_bestand():
    p = os.path.join(STATIONS, STATION + ".json")
    st = _lees_veilig(p)
    if not st:
        st = dict(NIEUW_STATION)
        try:
            schrijf_json(p, st)
        except OSError:
            pass
    return st


def _lees_veilig(p):
    try:
        return _lees(p)
    except (OSError, ValueError):
        return {}


def terminals():
    """De terminaltabel {nr: {"menu": ..., "printer": ..., "pdf_test": ...}} (gedeeld)."""
    return {int(k): v for k, v in _lees_veilig(TERMINALS).items() if str(k).isdigit()}


def bewaar_terminals(tabel):
    schrijf_json(TERMINALS, {str(k): v for k, v in sorted(tabel.items())})


def station():
    """Instellingen van deze PC: stationsbestand > terminaltabel > standaard.
    Het stationsbestand wordt met standaardwaarden aangemaakt als het nog niet bestaat."""
    st = _station_bestand()
    term = st.get("terminal", STATION_STANDAARD["terminal"])
    if os.environ.get("WANG_TERMINAL", "").isdigit():
        term = int(os.environ["WANG_TERMINAL"])
    uit = {**STATION_STANDAARD, **terminals().get(int(term), {}), **st, "terminal": int(term)}
    return uit


def startmenu():
    """Het menu waarmee dit station start (zoals global5: terminal -> menu)."""
    m = str(station().get("menu") or "MENU.TZA").upper()
    if not m.startswith("MENU."):
        m = "MENU." + m
    return m


def bewaar_station(st):
    """Alleen de eigen instellingen van het station bewaren (niet wat uit de terminaltabel komt)."""
    schrijf_json(os.path.join(STATIONS, STATION + ".json"), st)


def station_bestand():
    """Het stationsbestand zoals het op schijf staat (zonder terminaltabel en standaardwaarden)."""
    return dict(_station_bestand())


def uitvoer_map():
    m = station().get("uitvoer_map") or os.path.join(PROGMAP, "uitvoer", STATION)
    m = _pad(m, PROGMAP)
    os.makedirs(m, exist_ok=True)
    return m
