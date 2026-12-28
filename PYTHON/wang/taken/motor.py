"""
Taak 11 - MOTOR BEREKENEN (MOTOR, D52): omrekenen van spanning of draaddiameter bij het herwikkelen
van motoren. Zelfde formules als MOTOR regels 110-120 en 210. Uitschrijven gaat via WANGprint
(standaardprinter van het station; in de teststand een PDF).
"""
import math

from .. import afdruk
from ..gemeen import kies_druk, pu

L1 = "." * 52
L2 = "*" * 52
BEELD = "NIEUWE DRAAD      ##    VAN    ####.##    TOT DOORSNEDE  #####.#####"


def _getallen(t, prompt, n, standaard):
    """INPUT "prompt",A,B,C...: komma-gescheiden; ontbrekende waarden blijven op hun standaard."""
    s = t.input(prompt, 40)
    if s == "ESC":
        return None
    w = list(standaard)
    for i, x in enumerate(s.replace(";", ",").split(",")[:n]):
        try:
            w[i] = float(x.strip()) if x.strip() else w[i]
        except ValueError:
            pass
    return [int(v) if float(v).is_integer() else v for v in w]


def _w(x):
    from ..scherm import wnum
    return wnum(x)


def _draad(d7):
    """D7;TAB(24);D2;TAB(30);D3;... zoals regel 150."""
    s = _w(d7[0])
    for i, kol in enumerate((24, 30, 36, 42, 48), start=1):
        s = s.ljust(kol) + _w(d7[i])
    return s


def start(t, d):
    t.cls()
    t.at(2, 10).p("BEREKENEN MOTOR")
    t.at(4, 0)
    p = t.getal(" 0 de resultaten UITSCHRIJVEN/NEEN=RET/PRINTER=1? ", 2, "", leeg=0)
    p = p if isinstance(p, int) else 0
    while True:
        t.cls()
        w = t.getal("OMREKENEN van SPANNING=1/OMREKENEN van DRAAD=2/EINDE=0? ", 2, "", leeg=0)
        if w in (0, "ESC") or w not in (1, 2):
            return
        if w == 1:
            t.cls(); t.p("OMREKENEN VAN SPANNING van motoren")
            t.at(1, 0)
            u1, u2 = _getallen(t, "GEEF SPANING NU/NIEUWE SPANNING", 2, [1, 1]) or [1, 1]
            t.at(2, 0)
            t1 = (_getallen(t, "GEEF AANTAL WINDINGEN NU", 1, [0]) or [0])[0]
            t.at(3, 0)
            dr = _getallen(t, "GEEF DE DRAADDIAMETER NU (tot 6 draden //)", 6, [0] * 6) or [0] * 6
        else:
            t.cls(); t.p("OMREKENEN van een AANTAL DRADEN //")
            t.at(1, 0)
            dr = _getallen(t, "DRAAD NU (max 6 draden //)", 6, [0] * 6) or [0] * 6
        rij = 4
        a = 1
        t.at(rij, 0)
        a = (_getallen(t, "AANTAL DRADEN // VOOR DE NIEUWE SPANNING" if w == 1 else "GEWENST AANTAL DRADEN IN //)",
                       1, [1]) or [1])[0] or 1
        while True:
            som = sum(x * x for x in dr)
            if w == 1:
                t2 = int(10 * t1 * u2 / u1 + .5) / 10 if u1 else 0
                dd = math.sqrt(som * u1 / u2 / a) if u2 and a else 0
            else:
                dd = math.sqrt(som / a) if a else 0
            s = dd ** 2 * math.pi * a / 4
            regels = [""]
            if w == 1:
                regels += [f"SPANNING van de motor NU{_w(u1)}V", f"AANTAL WINDINGEN van de motor NU{_w(t1)}t",
                           "OUDE GEBRUIKTE DRAAD van motor" + _draad(dr), L1,
                           f"NIEUWE SPANNING van de motor{_w(u2)}V", f"NIEUW AANTAL WINDINGEN{_w(t2)}t"]
            else:
                regels += ["GEBRUIKTE DRAAD NU" + _draad(dr), L1]
            regels += [pu(BEELD, a, dd, s), L2] + ([""] if w == 1 else [])
            t.cls()
            for i, r in enumerate(regels):
                t.at(i, 0).p(r)
            if p:
                nr = kies_druk(t)
                if nr:
                    afdruk.druk_af(regels + ["\f"], nr, "MOTOR")
            t.at(len(regels) + 1, 0)
            a2 = t.getal("Wil U een ander AANTAL DRADEN neen=EXEC/JA= gewenst AANT inbr? ", 3, "", leeg=0)
            if not isinstance(a2, int) or a2 == 0:
                break
            a = a2
