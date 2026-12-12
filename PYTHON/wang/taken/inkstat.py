"""
AL 23 - STAT INKOMENDE FACTUREN (INKSTAT, D52, "STAT INKOMENDE FACTUREN - ALAIN - INKSTAT - NR.23").

Zoals global5: de laatst afgesloten maand (IFAKAmmj op D22 met I(4) < 0) bepaalt het boekjaar J1; per maand
worden de factuurnummers van dat jaar en van het vorige jaar uit de IFAKA-bestanden gehaald (I(3) - 1 =
bovengrens). Per maand de aankopen (inkomende facturen D22, nieuwe structuur) van één leverancier of van alle
leveranciers (999), per goederencode (max 8, afzonderlijk of een reeks) en "alle andere codes" (< 26),
vorig jaar tegenover dit jaar met het verschil in %. Alle lijsten komen in één printbestand dat bij het einde
afgeleverd wordt.
"""
import math

from ..gemeen import druk_return, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import unpack
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E_S = "EURO"
B1S = ["JAN", "FEB", "MRT", "APR", "MEI", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEC"]
IMG2760 = "   !    CD       ##           !"
IMG2770 = "    CD       ##           !"
IMG2780 = "    CD         ##           !"
P01 = "###!######  ##!####### ##!-###!"
P1 = "###!###,###.##!###,###.##!-###!"
P02 = "######  ##!######  ##!-###!"
P2 = "###,###.##!###,###.##!-###!"
P03 = "#######  ##!#######  ##!-###!"
P3 = "#,###,###.#!#,###,###.#!-###!"
P4 = "###!#,###,###.#!#,###,###.#!-###!"


def _ifaka(m, j):
    return [None] + [float(x) for x in dc("D22", f"IFAKA{m:02d}{j % 10:d}")[:28]]


class Inkstat:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.b2s = [None] + [bytes(x).decode("latin-1") for x in dc("D18", "AANKOOP")[:25]]
        self.w = Druk()
        self._sector = (None, None)

    # ---------------------------------------------------------------- 3140
    def factuurnrs(self):
        """OPHALEN FACTUURNRS (3140)."""
        t = self.t
        j1, m1 = self.d1 % 100, self.d1 // 100 % 100
        while True:  # 3200: laatst afgesloten maand
            i = _ifaka(m1, j1)
            if i[4] < 0:
                break
            m1 -= 1
            if m1 > 0:
                continue
            j1 -= 1
            if j1 < 0:
                j1 = 99
            m1 = 12
        self.j1s = f"{j1:02d}"
        j2 = j1 - 1 if j1 > 0 else 99
        b0, b1, b2, b3 = ([0.0] * 13 for _ in range(4))
        for m2 in range(1, m1 + 1):
            b1[m2] = _ifaka(m2, j2)[3] - 1
        for m2 in range(2, m1 + 1):
            b0[m2] = b1[m2 - 1] + 1
            if b0[m2] > b1[m2]:
                b0[m2] = 1
        j3 = j2 - 1 if j2 > 0 else 99
        b0[1] = _ifaka(12, j3)[3]
        if b0[1] > b1[1]:
            b0[1] = 1
        for m2 in range(1, m1 + 1):
            b3[m2] = _ifaka(m2, j1)[3] - 1
        for m2 in range(2, m1 + 1):
            b2[m2] = b3[m2 - 1] + 1
            if b2[m2] > b3[m2]:
                b2[m2] = 1
        if b1[12] != 0:
            b2[1] = b1[12] + 1
        else:
            j1 = j1 - 1 if j1 > 0 else 99
            b2[1] = _ifaka(12, j1)[3] - 1
        if b2[1] > b3[1]:
            b2[1] = 1
        self.j2s = f"{j2:02d}"
        self.b = (b0, b1, b2, b3)

    # ---------------------------------------------------------------- menu
    def run(self):
        t = self.t
        self.factuurnrs()
        while True:  # 970
            t.cls()
            t.at(0, 0).p(f"STATISTIEK INKOMENDE FACTUREN - ALAIN - PERIODE : '{self.j2s} TOT '{self.j1s}")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return self.einde()
            while True:  # 1010
                t.at(12, 10)
                l0 = t.getal("GEEF LEVERANCIERNR / ALLE=999 / EINDE=0 (ANDERE PRINTER=-1) : ", 6, leeg=20000)
                if not isinstance(l0, (int, float)):
                    continue
                l0 = int(l0)
                if l0 == 0:
                    return self.einde()
                if l0 < 0:
                    break
                self.k, self.n1 = 0, ""
                if l0 != 999:
                    if not 20000 <= l0 <= 20999:
                        continue
                    w, _ = open_platter("D19").waarden(l0 + 10000)
                    self.k, self.n1 = float(w[0]), _txt(bytes(w[1]))
                    t.at(13, 10).p(self.n1)
                c0 = self.codes()
                if c0 is None:
                    continue
                self.l0, self.a1, self.c0 = l0, self.a1, c0
                self.tellen()
                self.afdrukken()

    def codes(self):
        """1090-1280: geeft C0(1..9) of None (terug naar 1010)."""
        t = self.t
        while True:
            c0 = [0] * 10
            t.at(16, 62, 16).p(wnum(2))
            t.at(16, 0)
            a1 = t.getal("GOEDERENCD PER GROEP=2 / AFZONDERLIJK(MAX 8)=1 / ALLE = 999 / EINDE=0 : ", 4, leeg=2)
            if not isinstance(a1, (int, float)):
                continue
            a1 = int(a1)
            self.a1 = a1
            if a1 == 0:
                return None
            if a1 == 999:
                return c0
            if not 0 <= a1 <= 2:
                continue
            if a1 == 1:
                t.at(18, 5, 240).p("GOEDERENCODES (MAX 8) : ")
                terug = False
                for i in range(1, 9):
                    while True:
                        t.at(19 + (i - 1) // 10, (i - 1) * 8 + 1)
                        v = t.getal(None, 3)
                        if isinstance(v, (int, float)) and 0 <= v <= 25:
                            break
                    c0[i] = int(v)
                    if c0[i] == 0:
                        terug = i == 1
                        break
                    t.at(21, 10, 69).p(self.b2s[c0[i]])
                if terug:
                    continue
                return c0
            t.at(18, 5).p("EERSTE EN LAATSTE GOEDERENCD (VERSCHIL MAX 8) : ")
            while True:  # 1220
                t.at(18, 55)
                c = t.getal(None, 3)
                if not isinstance(c, (int, float)):
                    continue
                c = int(c)
                if c == 0:
                    break
                if not 0 < c <= 25:
                    continue
                t.at(21, 10, 69).p(self.b2s[c])
                c1 = None
                while True:  # 1250
                    t.at(18, 65)
                    v = t.getal(None, 3)
                    if not isinstance(v, (int, float)):
                        continue
                    v = int(v)
                    if v == 0:
                        break
                    if v < 0 or v > 25 or v < c or v - c > 8:
                        continue
                    c1 = v
                    break
                if c1 is None:
                    continue
                t.at(21, 10, 69).p(self.b2s[c1])
                for i in range(1, 9):
                    c0[i] = c
                    c += 1
                    if c > c1:
                        break
                return c0
            # C0=0: terug naar 1090

    def factuur(self, n):
        """OPHALEN FACTUUR - NIEUWE STRUCTUUR (3840): (F2(1..3), F07, S1, S2, S3)."""
        l2 = n // 2 + 10000
        if self._sector[0] != l2:
            self._sector = (l2, open_platter("D22").waarden(l2)[0])
        fi = bytes(self._sector[1][n % 2]).ljust(112)
        fi1 = unpack(fi[:42], 6)
        fi2 = unpack(fi[42:112], 9, True)
        if int(fi1[0]) != n:
            raise ValueError(f"FOUT OPVANG (factuur {n})")
        e3 = int(fi1[7]) % 10
        f2 = [fi2[3], fi2[4], fi2[5]]
        if e3 == 1:
            f2 = [x / 100 for x in f2]
        if e3 != E1:
            f2 = [wround(x / E0, 2) if e3 == 0 else wround(x * E0, 0) for x in f2]
        return f2, int(fi1[4]), int(fi1[8]) // 10 ** 3, int(fi1[8]) % 10 ** 3, int(fi1[9]) // 10 ** 3

    def tellen(self):
        """1290-1880."""
        t = self.t
        b0, b1, b2, b3 = self.b
        self.T0 = [[0.0] * 10 for _ in range(13)]
        self.T1 = [[0.0] * 10 for _ in range(13)]
        for j in (1, 2):
            tab = self.T0 if j == 1 else self.T1
            for i in range(1, 13):
                n1, n2 = (b0[i], b1[i]) if j == 1 else (b2[i], b3[i])
                t.at(22, 0).p("FAKT. NR: ")
                for n in range(int(n1), int(n2) + 1):
                    if n == 0:
                        continue
                    t.at(22, 25).p(wnum(n))
                    try:
                        f2, f07, *s = self.factuur(n)
                    except ValueError as e:
                        druk_return(t, str(e), 22, 0)
                        raise
                    if self.l0 != 999 and f07 != self.l0:
                        continue
                    if self.a1 == 999:
                        for sx, v in zip(s, f2):
                            if sx < 26:
                                tab[i][9] += v
                        continue
                    gevonden = [0, 0, 0]
                    for i1 in range(1, 9):
                        c2 = self.c0[i1]
                        if c2 == 0:
                            continue
                        for k in range(3):
                            if s[k] == c2:
                                tab[i][i1] += f2[k]
                                gevonden[k] = 1
                    for k in range(3):
                        if gevonden[k] == 0 and s[k] < 26:
                            tab[i][9] += f2[k]

    def afdrukken(self):
        """1890-2460."""
        w, T0, T1, c0 = self.w, self.T0, self.T1, self.c0
        w.p("OVERZICHT AANKOOP LEVERANCIER  - ALAIN -", wnum(self.d1))
        w.hx("\n\n")
        w.t("LEVERANCIER : ")
        if self.l0 == 999:
            w.p("ALLE")
        else:
            w.t(wnum(self.k)).komma().p(self.n1)
        w.hx("\n\n")
        for i in range(1, 10):
            w.t("CD", wnum(i), " = ")
            if i < 9:
                w.t(wnum(c0[i]), "    ")
            if c0[i] != 0:
                w.p(self.b2s[c0[i]])
            elif i != 9:
                w.nl()
            if i == 9:
                w.p("ALLE ANDERE CDS")
        w.hx("\n\n")
        w.p("GOEDERENCD's 402-410 KOMEN NIET VOOR IN DE TOTALEN")
        w.hx("\n\n")
        w.hx("\n\n")
        w.p("ALLE BEDRAGEN IN : ", E_S)
        w.hx("\n\n")
        w.t("\x1b!\x04")
        w.t(pu(IMG2760, 1))
        for i in range(1, 8):
            w.t(pu(IMG2770, i + 1))
        w.p(pu(IMG2780, 9))
        w.t(pu(P01, "MND", "BOEKJR", self.j2s, "BOEKJR", self.j1s, "%"))
        for _ in range(7):
            w.t(pu(P02, "BOEKJR", self.j2s, "BOEKJR", self.j1s, "%"))
        w.t(pu(P03, "BOEKJR", self.j2s, "BOEKJR", self.j1s, "%"))
        w.hx("\n\n")
        t2 = [0.0] * 10
        t3 = [0.0] * 10
        for i1 in range(1, 10):
            for i in range(1, 13):
                t2[i1] += T0[i][i1]
                t3[i1] += T1[i][i1]
        t8 = t9 = 0.0
        for i in range(1, 13):
            for i1 in range(1, 10):
                t8 += T0[i][i1]
                t9 += T1[i][i1]
                pr = _pct(T0[i][i1], T1[i][i1])
                if i1 == 1:
                    w.t(pu(P1, B1S[i - 1], T0[i][i1], T1[i][i1], pr))
                elif i1 == 9:
                    w.t(pu(P3, T0[i][i1], T1[i][i1], pr))
                else:
                    w.t(pu(P2, T0[i][i1], T1[i][i1], pr))
            w.nl()
        w.nl()
        for i in range(1, 10):
            pr = _pct(t2[i], t3[i])
            if i == 1:
                w.t(pu(P1, "TOT", t2[i], t3[i], pr))
            elif i == 9:
                w.p(pu(P3, t2[i], t3[i], pr))
            else:
                w.t(pu(P2, t2[i], t3[i], pr))
        w.hx("\n")
        w.hx("\n")
        w.p(pu(P4, "TOT", t8, t9, _pct(t8, t9)))
        w.hx("\x1b!\x00")
        w.hx("\x0c")

    def einde(self):
        if not self.w.leeg():
            lever_af(self.t, self.w.wang().rapport("inkstat", formulier=0, kopies=1, liggend=True), self.keuze)


def _pct(a, b):
    return 0 if a == 0 else math.floor((b - a) / a * 100)


def _txt(b):
    return bytes(c if c >= 0x20 else 0x20 for c in b).decode("latin-1")


def start(t, d):
    Inkstat(t, int(d.datum.strftime("%d%m%y"))).run()
