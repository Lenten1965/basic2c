r"""
Taak 12 - VRIJMAKEN ARTIKELS (VRIJART0, D52, "VRIJ GEVEN VAN BESTELLIJSTEN & LIJSTHOOFD EN/OF ARTIKELS").

Op de Wang zet een programma een lijsthoofd (B5$), een artikel (B7$) of een bestellijst (/LIJSTBn) "bezet"
met het terminalnummer; na een vastgelopen terminal blijft dat staan en maakt VRIJART0 het weer vrij ("z").

De Python-versie zet niets bezet: twee stations die dezelfde lijst wijzigen worden opgevangen bij het
bewaren (Gelijktijdig), en de werkkopie heeft alleen een kort schrijfslot (PYTHON\werkkopie\.schrijfslot).
Deze taak toont daarom:
  1 = ENKEL HOOFD / 2 = ARTIKEL EN HOOFD: de bezet-markering zoals ze in de kopie van de Wang staat
      (alleen ter info, de kopie wordt niet gewijzigd);
  3 = het schrijfslot van de werkkopie: tonen en, na bevestiging, verwijderen (bv. na een crash).
"""
import os
import time

from ..config import WERK
from ..gemeen import druk_return


def _bezet(x):
    """B5$/B7$: "z" (of leeg) = vrij, anders PACK(##) terminalnummer."""
    if not x or x[:1] in ("z", " ", "."):
        return 0
    c = ord(x[0])
    return (c >> 4) * 10 + (c & 15) if c < 0xA0 else c


def _toon(t, rij, wat, b, d):
    if not b:
        t.at(rij, 10, 69).p(f"{wat} IS NIET BEZET")
    else:
        t.at(rij, 10, 69).p(f"{wat} BEZET DR TERM: {b} (IN DE KOPIE VAN DE WANG - PYTHON NEGEERT DIT)")


def _lijst_en_artikel(t, d, met_artikel):
    while True:
        t.wis_rijen(16, 23)
        t.at(20 if not met_artikel else 22, 10, 69)
        prompt = "TYPE OF LIJSTNR/LIJNNR  (RETURN = EINDE) : " if met_artikel else "LIJSTNR  (RETURN = EINDE) : "
        n1 = t.invoer(prompt, 20).strip().upper()
        if n1 in ("", "0", "ESC"):
            return
        naam, _, lijn = n1.partition("/")
        if met_artikel and not lijn:
            from .. import artindex
            from ..data import sleutel
            hits = artindex.zoek(n1)
            hits = [r for r in hits if r[0] == sleutel(n1)] or hits
            if not hits:
                druk_return(t, f"TYPENR {n1} NIET GEVONDEN", 22, 10)
                continue
            if len(hits) > 1:
                from . import zkart as ZK
                h = ZK.kies(t, hits)
                if h is None:
                    continue
                hits = [h]
            naam, lijn = hits[0][1], str(hits[0][2])
        l = d.lijst(naam[:4])
        if l is None:
            druk_return(t, f"LIJST {naam[:4]} BESTAAT NIET", 22, 10)
            continue
        t.wis_rijen(2, 23)
        t.at(2, 10).p("LIJSTNAAM : ", l.naam, "   ", l.hoofd["B4"][:40])
        _toon(t, 4, f"LIJSTHOOFD {l.naam}", _bezet(l.hoofd["B5"]), d)
        if met_artikel and lijn.isdigit() and 1 <= int(lijn) <= 44:
            a = l.artikels[int(lijn)]
            if a is None:
                t.at(6, 10).p(f"LIJN {lijn} IS LEEG")
            else:
                t.at(6, 10).p("ARTIKEL : ", a["A6"], "  ", a["B6"][:40])
                _toon(t, 7, "ARTIKEL", _bezet(a["B7"]), d)
        druk_return(t, "", 22, 10)


def _slot(t):
    p = os.path.join(WERK, ".schrijfslot")
    t.cls()
    t.at(2, 10).p("SCHRIJFSLOT VAN DE WERKKOPIE")
    if not os.path.exists(p):
        druk_return(t, "DE WERKKOPIE IS NIET BEZET", 10, 10)
        return
    try:
        with open(p, encoding="utf-8") as f:
            door = f.read().strip() or "?"
        ouder = int(time.time() - os.path.getmtime(p))
    except OSError:
        door, ouder = "?", 0
    t.at(6, 10).p(f"BEZET DOOR STATION {door} SINDS {ouder} SECONDEN")
    t.at(10, 10)
    if t.getal("MAG HET SLOT VERWIJDERD WORDEN (JA=1 / NEE=RETURN) : ", 1, "", leeg=0) == 1:
        try:
            os.remove(p)
            druk_return(t, "SLOT VERWIJDERD", 12, 10)
        except OSError as e:
            druk_return(t, f"NIET GELUKT: {e}"[:60], 12, 10)


def start(t, d):
    while True:
        t.cls()
        t.at(2, 20).p("VRIJ GEVEN VAN BESTELLIJSTEN & LIJSTHOOFD EN/OF ARTIKELS")
        t.at(10, 10).p("3 = SCHRIJFSLOT WERKKOPIE").at(11, 10).p("2 = ARTIKEL EN HOOFD")
        t.at(12, 10).p("1 = ENKEL HOOFD").at(14, 10)
        y = t.getal("0 = EINDE ", 2, "", leeg=0)
        if y in (0, "ESC"):
            return
        if y in (1, 2):
            t.cls()
            _lijst_en_artikel(t, d, y == 2)
        elif y == 3:
            _slot(t)
