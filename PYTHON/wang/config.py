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
    Het bestand wordt bij de eerste start aangemaakt. Stationnaam = %COMPUTERNAME% of WANG_STATION.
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
STATION = (os.environ.get("WANG_STATION") or os.environ.get("COMPUTERNAME") or socket.gethostname()).upper()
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

STATION_STANDAARD = {"terminal": 1, "printer": 6}  # 6 = WINDOWS (Preview): veilig, niets gaat zomaar op papier
# Voorlopig (Alain, 9-12-2026): op elk systeem gaat elke afdruk als PDF naar BASIC2C/PDF en wordt meteen
# geopend met de standaard pdf-lezer. Terug naar echt afdrukken: "pdf_test": false in stations/<PC>.json.
STATION_STANDAARD["pdf_test"] = True
# Voorlopig (Alain, 11-12-2026): mails (FCTMAIL1) gaan via het standaard mailprogramma van de pc naar het eigen
# adres van de pc ("mail_eigen_adres", wordt 1 keer gevraagd) i.p.v. naar de klant; PEPPOL altijd met --test.
# Naar productie: "mail_test": false en "peppol_test": false in stations/<PC>.json.
STATION_STANDAARD["mail_test"] = True
STATION_STANDAARD["peppol_test"] = True


def station():
    """Instellingen van deze PC (aangemaakt met standaardwaarden als ze nog niet bestaan)."""
    p = os.path.join(STATIONS, STATION + ".json")
    st = _lees(p)
    if not st:
        st = dict(STATION_STANDAARD)
        try:
            schrijf_json(p, st)
        except OSError:
            pass
    return {**STATION_STANDAARD, **st}


def bewaar_station(st):
    schrijf_json(os.path.join(STATIONS, STATION + ".json"), st)


def uitvoer_map():
    m = station().get("uitvoer_map") or os.path.join(PROGMAP, "uitvoer", STATION)
    m = _pad(m, PROGMAP)
    os.makedirs(m, exist_ok=True)
    return m
