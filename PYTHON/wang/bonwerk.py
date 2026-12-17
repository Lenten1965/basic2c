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
Alles onder het slot van de afdeling (bons_<STUUR>, multi user), met een regel in wijzigingen.log.
"""
import datetime as dt
import glob
import json
import os

from .config import STATION, WERK, schrijf_json
from .relaties import dc

MAP = os.path.join(WERK, "bons")
# Naam van de betaalvorm achter elke betaalcode van het kasboek (Alain 17-12-2026; global5 toont alleen het cijfer).
BETAALVORM = {1: "Cash", 2: "Cheque", 3: "Bet.cheque", 4: "Te factureren", 5: "Betaalkaart", 6: "Sum Up",
              7: "QR Code"}


def betaalvorm(code):
    """'1 Cash', '7 QR Code', ... (onbekende code: alleen het cijfer)."""
    try:
        c = int(code)
    except (TypeError, ValueError):
        return str(code)
    return f"{c} {BETAALVORM[c]}" if c in BETAALVORM else str(c)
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


def bewaar_bon(data, naam, bon, a2, begin=None):
    """Bon + tellers + klantverwijzing in één keer wegschrijven (onder het slot van deze afdeling).

    Multi user: `begin` = de tellers A2() zoals ze waren toen de bon begon. Heeft een ander station
    intussen een bon van dezelfde afdeling bewaard, dan krijgt deze bon het volgende vrije nummer
    (net als op de Wang, waar het nummer pas bij het wegschrijven uit A2(3) komt) en worden de tellers
    opnieuw berekend op de huidige stand. Zonder `begin` (oude oproep) blijft de vroegere controle."""
    os.makedirs(MAP, exist_ok=True)
    with data.lock, data.schrijfslot(f"bons_{naam}"):
        huidig = stuur(naam)
        if begin is not None and any(huidig.get(i) != begin.get(i) for i in TELLERS):
            a2 = _herbereken(huidig, begin, a2)
            if not bon.get("kasverkoop"):
                bon["nr"] = huidig[3]
        elif huidig[3] != bon["nr"] and not bon.get("kasverkoop"):
            raise RuntimeError(f"BONNR {bon['nr']} INTUSSEN GEBRUIKT (NU {huidig[3]})")
        bon["station"] = STATION
        bon["gemaakt"] = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"
        sleutel = bon["nr"] if not bon.get("kasverkoop") else f"K{a2[34]}"
        p_bon = os.path.join(MAP, f"{naam}_{sleutel}.json")
        if os.path.exists(p_bon):  # mag nooit gebeuren: niets overschrijven
            raise RuntimeError(f"BON {naam} {sleutel} BESTAAT AL IN DE WERKKOPIE")
        schrijf_json(p_bon, bon)
        schrijf_json(os.path.join(MAP, f"{naam}.json"),
                     {"A2": {str(k): v for k, v in a2.items()}, "station": STATION, "op": bon["gemaakt"]})
        if bon.get("klantnr"):
            # klanten.json is gedeeld door alle afdelingen: eigen slot
            with data.schrijfslot("bons_klanten"):
                p = os.path.join(MAP, "klanten.json")
                kl = _lees(p, {})
                kl[str(bon["klantnr"])] = bon["nr"]
                schrijf_json(p, kl)
        data.log(f"BON {naam} {sleutel}: klant {bon.get('klantnr')} {bon.get('naam', '')[:20]} "
                 f"totaal {bon.get('totaal', 0):.2f} ({len(bon.get('lijnen', []))} lijnen)")
    return bon["nr"]


def _herbereken(huidig, begin, a2):
    """Tellers = huidige stand + wat deze bon erbij telt. A2(3) springt terug naar A2(1) aan het einde
    van de reeks (zoals BNLEVC5 regel 3770)."""
    uit = dict(huidig)
    for i in TELLERS:
        if i == 3:
            continue
        uit[i] = huidig[i] + (a2.get(i, begin[i]) - begin[i])
    if a2.get(3) != begin.get(3):
        uit[3] = huidig[3] + 1
        if uit[3] >= uit[2] - 10:
            uit[3] = uit[1]
    return uit


def herbewaar_bon(data, naam, bon):
    """Een bestaande bon (bv. gewijzigde offerte) opnieuw wegschrijven onder hetzelfde nummer; tellers blijven."""
    os.makedirs(MAP, exist_ok=True)
    with data.lock, data.schrijfslot(f"bons_{naam}"):
        bon["station"] = STATION
        bon["gemaakt"] = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"
        schrijf_json(os.path.join(MAP, f"{naam}_{bon['nr']}.json"), bon)
        data.log(f"BON {naam} {bon['nr']} GEWIJZIGD: klant {bon.get('klantnr')} totaal {bon.get('totaal', 0):.2f}")


# ------------------------------------------------------------------ bonbetalingen (CONLBN6 nr 2)
def _p_betalingen():
    return os.path.join(MAP, "betalingen.json")


def extra_betalingen(nr):
    """Betalingen die in BASIC2C bij een bestaande bon ingebracht werden (CONLBN6 nr 2).
    [{"datum": "YYYY-MM-DD", "bedrag": .., "code": ..}]; op de Wang komen die in het kasboek D1F."""
    return _lees(_p_betalingen(), {}).get(str(int(nr)), [])


def voeg_betaling(data, nr, bedrag, code, referentie=""):
    """Betaling bij bon nr wegschrijven in PYTHON\\werkkopie\\bons\\betalingen.json (nooit in D1F)."""
    os.makedirs(MAP, exist_ok=True)
    with data.lock, data.schrijfslot("bons_betalingen"):
        p = _p_betalingen()
        alle = _lees(p, {})
        alle.setdefault(str(int(nr)), []).append(
            {"datum": f"{dt.date.today():%Y-%m-%d}", "bedrag": round(bedrag, 2), "code": code,
             "referentie": referentie, "station": STATION, "op": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"})
        schrijf_json(p, alle)
        data.log(f"BONBETALING bon {nr}: {bedrag:.2f} EUR betaalcode {code}")


def verbeter_betaling(data, nr, i, bedrag, code):
    """VERBETEREN BONBETALINGEN (CONLBN6 nr 3): betaling i (0 = eerste) van bon nr verbeteren.
    Bewaard als correctie in betalingen.json ("_verbeterd"); het kasboek D1F blijft ongewijzigd."""
    os.makedirs(MAP, exist_ok=True)
    with data.lock, data.schrijfslot("bons_betalingen"):
        p = _p_betalingen()
        alle = _lees(p, {})
        alle.setdefault("_verbeterd", {})[f"{int(nr)}:{i}"] = {
            "bedrag": round(bedrag, 2), "code": code, "datum": f"{dt.date.today():%Y-%m-%d}",
            "station": STATION, "op": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"}
        schrijf_json(p, alle)
        data.log(f"BONBETALING VERBETERD bon {nr} betaling {i + 1}: {bedrag:.2f} EUR betaalcode {code}")


def verbeteringen(nr):
    v = _lees(_p_betalingen(), {}).get("_verbeterd", {})
    return {int(k.split(":")[1]): x for k, x in v.items() if k.split(":")[0] == str(int(nr))}


def kasverrichting(data, verrichting, code, bedrag):
    """ANDERE KASVERRICHTINGEN (CONLBN6 nr 5): verrichting 5-9, betaalcode, bedrag -> betalingen.json "_kas"."""
    os.makedirs(MAP, exist_ok=True)
    with data.lock, data.schrijfslot("bons_betalingen"):
        p = _p_betalingen()
        alle = _lees(p, {})
        alle.setdefault("_kas", []).append(
            {"datum": f"{dt.date.today():%Y-%m-%d}", "verrichting": verrichting, "code": code,
             "bedrag": round(bedrag, 2), "station": STATION, "op": f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"})
        schrijf_json(p, alle)
        data.log(f"KASVERRICHTING {verrichting}: {bedrag:.2f} EUR betaalcode {code}")
