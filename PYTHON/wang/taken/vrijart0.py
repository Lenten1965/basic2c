r"""
Taak 12 - VRIJMAKEN ARTIKELS (VRIJART0, D52, "VRIJ GEVEN VAN BESTELLIJSTEN & LIJSTHOOFD EN/OF ARTIKELS").

Op de Wang zet een programma een lijsthoofd (B5$), een artikel (B7$) of een bestellijst (/LIJSTBn) "bezet"
met het terminalnummer; na een vastgelopen terminal blijft dat staan en maakt VRIJART0 het weer vrij ("z").

De Python-versie zet niets bezet: twee stations die dezelfde lijst wijzigen worden opgevangen bij het
bewaren (Gelijktijdig), en de werkkopie heeft korte schrijfsloten (werkkopie\.schrijfslot en werkkopie\.sloten\*.slot).
Deze taak toont daarom:
  1 = ENKEL HOOFD / 2 = ARTIKEL EN HOOFD: de bezet-markering zoals ze in de kopie van de Wang staat
      (alleen ter info, de kopie wordt niet gewijzigd);
  3 = de schrijfsloten van de werkkopie: tonen en, na bevestiging, verwijderen (bv. na een crash).
"""
import os

from .. import sloten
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
    """Alle schrijfsloten van de gedeelde werkkopie (het hele slot en de sloten per record)."""
    t.cls()
    t.at(2, 10).p("SCHRIJFSLOTEN VAN DE WERKKOPIE")
    lijst = sloten.alle_sloten()
    if not lijst:
        druk_return(t, "DE WERKKOPIE IS NIET BEZET", 10, 10)
        return
    for i, (naam, door, ouder) in enumerate(lijst[:12]):
        t.at(4 + i, 10).p(f"{i + 1:>2} {naam[:30]:<30} {door[:14]:<14} {ouder:>6} SEC")
    t.at(18, 10)
    nr = t.getal("WELK SLOT VERWIJDEREN (0=GEEN, 99=ALLE) : ", 2, "", leeg=0)
    if nr in (0, "ESC") or not isinstance(nr, int):
        return
    weg = lijst if nr == 99 else lijst[nr - 1:nr] if 1 <= nr <= len(lijst) else []
    t.at(19, 10)
    if not weg or t.getal("ZEKER? ENKEL ALS HET STATION VASTZIT (JA=1) : ", 1, "", leeg=0) != 1:
        return
    for naam, _, _ in weg:
        try:
            os.remove(sloten.pad(None if naam == "WERKKOPIE" else naam))
        except OSError:
            pass
    druk_return(t, f"{len(weg)} SLOT(EN) VERWIJDERD", 21, 10)


def start(t, d):
    while True:
        t.cls()
        t.at(2, 20).p("VRIJ GEVEN VAN BESTELLIJSTEN & LIJSTHOOFD EN/OF ARTIKELS")
        t.at(10, 10).p("3 = SCHRIJFSLOTEN WERKKOPIE").at(11, 10).p("2 = ARTIKEL EN HOOFD")
        t.at(12, 10).p("1 = ENKEL HOOFD").at(14, 10)
        y = t.getal("0 = EINDE ", 2, "", leeg=0)
        if y in (0, "ESC"):
            return
        if y in (1, 2):
            t.cls()
            _lijst_en_artikel(t, d, y == 2)
        elif y == 3:
            _slot(t)
