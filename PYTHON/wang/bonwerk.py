"""
bonwerk.py - leveringsbons, kasboek en klantverwijzingen in de WERKKOPIE (nooit naar de Wang-platters).

Op de Wang schrijft BNLEVC5 in D1D (bonhoofd + stuurbestand A2() per afdeling), D1E (bonlijnen),
D1F (kasboek), de chequelijst, de klant (P(7) = laatste bon) en de stocklijst (D91).
Hier:
  PYTHON\\werkkopie\\bons\\<STUUR>.json        tellers A2(3) volgende bon, A2(7) bonlijn, A2(12) kasboek,
                                               A2(34) kasverkooplijn (start = waarden uit de D1D-kopie)
  PYTHON\\werkkopie\\bons\\<STUUR>_<bonnr>.json  de volledige bon (hoofd, lijnen, betalingen, levering)
  PYTHON\\werkkopie\\bons\\klanten.json         {klantnr: laatste bonnr} (P(7) van de klant)
  stockwijzigingen gaan via Data.bewaar_lijst naar PYTHON\\werkkopie\\lijsten\\.
Alles onder het schrijfslot van de werkkopie, met een regel in wijzigingen.log.
"""
import datetime as dt
import glob
import json
import os

from .config import STATION, WERK, schrijf_json
from .relaties import dc

MAP = os.path.join(WERK, "bons")
TELLERS = (1, 2, 3, 5, 6, 7, 11, 12, 34, 35, 47)


def _lees(p, standaard=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return standaard


def stuur(naam):
    """A2() van het stuurbestand: werkkopie als die bestaat, anders de D1D-kopie."""
    w = _lees(os.path.join(MAP, f"{naam}.json"))
    if w:
        return {int(k): v for k, v in w["A2"].items()}
    a2 = [None] + dc("D1D", naam)[:55]
    return {i: int(a2[i]) for i in TELLERS}


def klant_laatste_bon(k7, standaard=0):
    return int(_lees(os.path.join(MAP, "klanten.json"), {}).get(str(k7), standaard))


def bons(naam=None):
    """Alle bons in de werkkopie (nieuwste eerst)."""
    patroon = f"{naam}_*.json" if naam else "*_*.json"
    uit = [_lees(p) for p in glob.glob(os.path.join(MAP, patroon))]
    return sorted([b for b in uit if b], key=lambda b: b.get("gemaakt", ""), reverse=True)


def bewaar_bon(data, naam, bon, a2):
    """Bon + tellers + klantverwijzing in één keer wegschrijven (onder het schrijfslot)."""
    os.makedirs(MAP, exist_ok=True)
    with data.lock, data.schrijfslot():
        huidig = stuur(naam)
        if huidig[3] != bon["nr"] and not bon.get("kasverkoop"):
            raise RuntimeError(f"BONNR {bon['nr']} INTUSSEN GEBRUIKT (NU {huidig[3]})")
        bon["station"] = STATION
        bon["gemaakt"] = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"
        sleutel = bon["nr"] if not bon.get("kasverkoop") else f"K{a2[34]}"
        schrijf_json(os.path.join(MAP, f"{naam}_{sleutel}.json"), bon)
        schrijf_json(os.path.join(MAP, f"{naam}.json"),
                     {"A2": {str(k): v for k, v in a2.items()}, "station": STATION, "op": bon["gemaakt"]})
        if bon.get("klantnr"):
            p = os.path.join(MAP, "klanten.json")
            kl = _lees(p, {})
            kl[str(bon["klantnr"])] = bon["nr"]
            schrijf_json(p, kl)
        data.log(f"BON {naam} {sleutel}: klant {bon.get('klantnr')} {bon.get('naam', '')[:20]} "
                 f"totaal {bon.get('totaal', 0):.2f} ({len(bon.get('lijnen', []))} lijnen)")


def herbewaar_bon(data, naam, bon):
    """Een bestaande bon (bv. gewijzigde offerte) opnieuw wegschrijven onder hetzelfde nummer; tellers blijven."""
    os.makedirs(MAP, exist_ok=True)
    with data.lock, data.schrijfslot():
        bon["station"] = STATION
        bon["gemaakt"] = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"
        schrijf_json(os.path.join(MAP, f"{naam}_{bon['nr']}.json"), bon)
        data.log(f"BON {naam} {bon['nr']} GEWIJZIGD: klant {bon.get('klantnr')} totaal {bon.get('totaal', 0):.2f}")
