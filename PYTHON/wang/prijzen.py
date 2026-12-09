"""
prijzen.py - prijsberekening zoals PRIJSLS2 regels 4800-5480 ("BEREKENEN PRIJZEN").

Alleen euro-weergave (E1=1); alle lijsten op D91 zijn euro-lijsten (S5(3)/10^5 = 1).
Voor BEF-lijsten (E4=0) wordt alles eerst naar euro omgerekend (E0 = 40.3399).
"""
from dataclasses import dataclass

E0 = 40.3399


def wround(x, d=0):
    """ROUND van BASIC-2C: half weg van nul."""
    f = 10 ** d
    v = abs(x) * f + 0.5 + 1e-9
    r = int(v) / f
    return -r if x < 0 else r


@dataclass
class Prijs:
    excl: float      # P0(X1)  excl. BTW (incl. recupel)
    incl: float      # B0(X1)  incl. BTW
    recupel: float   # R1
    expliciet: bool  # VRKP0: artikel heeft een vaste verkoopprijs P6(4)


def artikel_codes(a):
    """Gepakte codes van een artikel (zoals regel 2580-2590 van PRIJSLS2)."""
    c7 = a["C7"]
    h7 = c7[2] or 1                       # toeslagcode
    return {
        "toeslag": h7,
        "btw": c7[3],                       # H6
        "recupel": c7[0],                   # U1
        "lijn": c7[6] % 100,                # H4 (lijnnummer op de lijst)
        "bebat": (c7[4] // 10) % 10,        # U3
        "auteur": (c7[4] // 100) % 10,      # U4
        "recupel_x": (c7[4] // 1000) or 1,  # U7
        "status": c7[4] % 10,               # 1 = einde reeks, 4 = special deal
    }


class Rekenaar:
    def __init__(self, data, datum):
        self.d = data
        self.kolom = data.recupel_kolom(datum)

    def _eur(self, lijst, centen):
        if lijst.euro:
            return centen / 100
        return wround(centen / E0, 2)

    def recupel(self, a):
        c = artikel_codes(a)
        if c["recupel"] == 0:
            return 0.0
        return c["recupel_x"] * self.d.recupel_bedrag(c["recupel"], self.kolom)

    def prijs(self, lijst, a, x1, btwcode=None, coef=None):
        """Prijs volgens prijscode-positie x1 (1..6) van de lijst; K(x1) is de soort prijs (1..9)."""
        K = lijst.lijstcodes
        k = K[x1 - 1]
        c = artikel_codes(a)
        h6 = c["btw"] if btwcode is None else btwcode
        c0 = a["C6"][x1 - 1] / 10 ** 5 if coef is None else coef
        c5_2 = lijst.hoofd["C5"][1]
        m1, m2 = c5_2 // 10, c5_2 % 10
        p6 = [self._eur(lijst, v) for v in a["P6"][:5]]
        r1 = self.recupel(a)
        t = self.d.toeslag[c["toeslag"] - 1] if 1 <= c["toeslag"] <= 55 else 1.0
        btw = self.d.btw_procent(h6)
        expl = False
        if x1 == 1 and p6[3] != 0 and coef is None:
            expl = True
            p0 = wround(p6[3], 2)
        else:
            if m2 in (1, 2):
                p0 = wround(p6[0] * c0, 2)
                if k == 7:
                    p0 += p6[2]  # incl. plaatsing
            else:
                p0 = wround(p6[0] * c0 * t, 2)
        if c["recupel"] != 0 and p0 != 0:
            p0 += r1
        b0 = wround(p0 * (1 + btw), 2)
        l7, l8 = lijst.met_toeslag, lijst.met_siemenscd
        # afronden bij euro (regels 5310-5400)
        if not (b0 < 4 or l7 != 0 or l8 != 0 or k == 6):
            if m1 == 1 or k in (1, 5):
                b = wround(b0, 0)
                if b >= 20:
                    b0 = b
                    if m2 == 3:
                        b1 = int(b / 10 + .2) * 10
                        b0 = b1 if abs(b - b1) <= 2 else b1 + 5
                else:
                    b0 = wround(b0, 1)
            else:
                b0 = wround(b0, 1)
            p0 = wround(b0 / (btw + 1), 2)
        return Prijs(p0, b0, r1, expl)

    def inkoop(self, lijst, a):
        """P0(7): netto inkoopprijs (regel 5520) en of het een vaste nettoprijs is."""
        c = artikel_codes(a)
        p6 = [self._eur(lijst, v) for v in a["P6"][:5]]
        t = self.d.toeslag[c["toeslag"] - 1] if 1 <= c["toeslag"] <= 55 else 1.0
        if p6[4] != 0:
            return p6[4], True
        return wround(a["C6"][6] / 10 ** 5 * p6[0] * t, 2), False
