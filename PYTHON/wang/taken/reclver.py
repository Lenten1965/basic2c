"""
BH 8 - INGAVE RECLAME-TEKST FACTUUR (RECLVER, D52, "INGEVEN EN VERBETEREN RECLAMEOPDRUK BIJ FACTUREN").

Zoals regels 420-700: RECLAME (D19) = T9$(8)40, 2 lijnen per boodschap (electro/depagas, klein-/groothandel).
Lijn kiezen, nieuwe boodschap (LINPUT - : de oude tekst staat klaar), 0 = bewaren en terug naar het begin.
Bewaren gaat naar de werkkopie (overlay D19), niet naar de platter.
"""
from ..platters import schrijf_dc
from ..relaties import dc

KOPPEN = [(0, "BOODSCHAP ELECTRO KLEINHANDEL"), (5, "BOODSCHAP DEPAGAS KLEINHANDEL"),
          (10, "BOODSCHAP ELECTRO GROOTHANDEL"), (15, "BOODSCHAP DEPAGAS GROOTHANDEL")]


def _rij(y):
    return y + 1 + (y - 1) // 2 * 3


def _t(b):
    return b.decode("latin-1").replace("\xa0", "_")


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("INGEVEN EN WIJZIGEN RECLAME BOODSCHAP BIJ FACTUREN - ALAIN-  ")
        t.at(10, 10)
        y0 = t.getal("OK=RETURN / EINDE = 0 : ", 2, "1")
        if y0 in (0, "ESC"):
            return
        t9 = [_t(b) for b in dc("D19", "RECLAME")[:8]]
        t.cls()
        for rij, kop in KOPPEN:
            t.at(rij, 5).p(kop)
        for y in range(1, 9):
            t.at(_rij(y), 10).p("LIJN : ", y, "     ", t9[y - 1].rstrip())
        while True:
            t.at(20, 10, 60)
            y = t.getal("WELKE LIJN WIJZIGEN (0=EINDE) : ", 2)
            if y in (0, "ESC"):
                break
            if not isinstance(y, int) or not 1 <= y <= 8:
                continue
            t.at(22, 0, 79)
            nieuw = t.invoer("GEEF NIEUWE BOODSCHAP : ", 40, t9[y - 1].rstrip())
            if nieuw == "ESC":
                continue
            t9[y - 1] = nieuw[:40].ljust(40)
            t.at(_rij(y), 10, 70).p("LIJN : ", y, "     ", t9[y - 1].rstrip())
        schrijf_dc("D19", "RECLAME", [s.replace("_", "\xa0").encode("latin-1", "replace") for s in t9],
                   "RECLVER")
