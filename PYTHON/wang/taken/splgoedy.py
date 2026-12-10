"""
BH - UITSPLITSEN AANKOOPFACTUREN (SPLGOEDY, D52, "UITPRINTEN UITSPLITSING AANK.").

AANKOPjj (D22, A(1..49): A(3) munt, A(4) eerste factuur van het lopende blad, A(5) bladzijde, A(6..29)
de goederencodes 1..24, A(30) maandtotaal, A(47)/A(48) codes 26 (onderaanneming, 404) en 27 (eigen
commissienota's, 403)) en IFAKAmjj (I1(2) = eerste vrije inkomende factuur, I1(4) <= 0 = maand dicht).
Vanaf A(4) komt elke goederencode van de inkomende facturen (D22, nieuwe structuur) op een lijn; een
vol blad (46 lijnen) wordt afgesloten (A(4), A(5) -> DATA SAVE DC, hier de werkkopie). Uitvoer naar
J:\\INKFB\\JJJJ\\AANKOPjj-ccc.TXT (ccc = bladzijde bij de start) en afdrukken.
A9 = 1 (maand afsluiten) of 2 (btw-proefaangifte) en D9 = 1 (jaar afsluiten) horen bij de keten van de
maandafsluiting: `uitsplitsen(..., a9=...)`.
"""
import os

from .. import config
from ..gemeen import WangUit, kies_uitvoer, lever_af, pus, wnum
from ..platters import schrijf_dc
from ..prijzen import wround
from ..relaties import dc, ifact
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
L09 = 46
A8 = "-" * 124
A9 = "*" * 124
P1_ = ("######!#####!#####! ## -##,###.##! ## -##,###.##! ## -##,###.##! ## -##,###.##! ## -##,###.##"
       "! ## -##,###.##! ## -##,###.##! ## -##,###.##! ## -##,###.##!")
P2_ = ("    ############ ! -#,###,###.##! -#,###,###.##! -#,###,###.##! -#,###,###.##! -#,###,###.##"
       "! -#,###,###.##! -#,###,###.##! -#,###,###.##! -#,###,###.##!")
KOP = (("DAT FA", "NRFA", "NRLE", "1", "SI VERW", "4", "BALAY", "7", "SI OND", "10", "PH BRUIN", "13", "DIV BRUIN",
        "16", "KENW AUT", "19", "NEST MART", "22", "DIVERSE", "25", "M TOT G+OA"),
       (" ", " ", " ", "2", "SI INST", "5", "SI BRUIN", "8", "SI DIV", "11", "PH KLEIN", "14", "DIV INST", "17",
        "COMP FAX", "20", "STIGA", "23", "NOVY", "26", "OND AAN"),
       (" ", " ", " ", "3", "SI HUISH", "6", "SI KLEIN", "9", "PH HUISH", "12", "DIV HUISH", "15", "PIONEER  ",
        "18", "RENOVA", "21", "DIV GAS", "24", "ONK VERK", "27", "COM NOT"))


class Stop(Exception):
    """STOP in global5: het programma houdt op."""


def _naar_euro(v):
    return wround(v / E0, 2)


class Splits:
    def __init__(self, t, d1, a9=0, d9=0, i_ink=None):
        self.t, self.d1, self.a9, self.d9 = t, int(d1), a9, d9
        self.i_ink = i_ink  # I() van INKFAKBK (keten)
        self.m = self.d1 // 100 % 100
        self.j = self.d1 % 10
        jj = self.d1 % 100
        self.nd = f"{2000 + jj if jj < 80 else 1900 + jj:04d}"
        self.a_naam = f"AANKOP{self.j:02d}"
        self.o = Druk()
        self.k01 = 0
        self.l9 = 0
        self.s9 = 0
        self.t1 = 0.0

    # --------------------------------------------------------------- printen
    def kop(self):
        """UITPRINTEN HOOFDING (2810)."""
        o, a = self.o, self.a
        self.k01 = 1
        o.t("\x0e")
        o.p("UITSPLITSING AANKOPEN - ALAIN - BLZ:", wnum(a[5]))
        o.t("\x1b!\x01")
        o.p(A9 + A9[:29])
        o.p("ALLE BEDRAGEN IN EURO")
        o.hx("\n")
        for r in KOP:
            o.p(pus(P1_, *r))
        o.p(A8 + A8[:29])
        o.p()
        self.l9 = self.s9 = 1

    def lijn(self, c, b, b1, fi1):
        """UITPRINTEN LIJN (3010)."""
        if self.s9 == 2:
            self.o.hx("\f")
            self.s9 = 0
        if self.s9 != 1:
            self.kop()
        c1 = (c - 1) // 3 + 1
        t1 = [[0, 0.0] for _ in range(10)]
        t1[c1] = [c, b1]
        w = [fi1[2], fi1[1], fi1[5]]
        for k in range(1, 10):
            w += t1[k]
        self.o.p(pus(P1_, *w))
        self.l9 += 1
        a, a1 = self.a, self.a1
        if c in (26, 27):
            a[c + 21] += b
            a1[c + 21] += b1
            if c == 26:
                a[30] += b
                a1[30] += b1
        else:
            a[c + 5] += b
            a1[c + 5] += b1
            a[30] += b
            a1[30] += b1

    def afsluiten_blad(self):
        """UITPRINTEN AFSLUITEN BLAD (3150)."""
        o, a1 = self.o, self.a1
        o.p(A8 + A8[:29])
        o.p()
        o.p(pus(P2_, "OVERDRACHT:", *(a1[k] for k in (6, 9, 12, 15, 18, 21, 24, 27, 30))))
        o.p(pus(P2_, " ", *(a1[k] for k in (7, 10, 13, 16, 19, 22, 25, 28, 47))))
        o.p(pus(P2_, " ", *(a1[k] for k in (8, 11, 14, 17, 20, 23, 26, 29, 48))))
        o.p()
        self.t1 = sum(a1[k + 5] for k in range(1, 25)) + a1[48]
        o.p(A9 + A9[:29])
        self.l9 = 0
        self.s9 = 2

    def bewaar(self, reden):
        schrijf_dc("D22", self.a_naam, [float(x) for x in self.a[1:50]], f"SPLGOEDY {self.a_naam} {reden}")

    # --------------------------------------------------------------- verwerking
    def run(self):
        """1060-2110. Geeft een melding (tekst) terug als het programma niet verder kan, anders None."""
        t = self.t
        self.a = [None] + [float(x) for x in dc("D22", self.a_naam)[:49]]
        a = self.a
        self.e3 = int(a[3])
        self.c0 = int(a[5])
        a1 = list(a)
        if self.e3 != E1:
            for v in range(6, 49):
                a1[v] = _naar_euro(a1[v]) if self.e3 == 0 else wround(a1[v] * E0, 0)
        self.a1 = a1
        i1 = [None] + [float(x) for x in dc("D22", f"IFAKA{self.m * 10 + self.j:03d}")[:28]]
        self.i1 = i1
        if self.d9 != 1 and self.a9 != 1 and i1[4] <= 0:
            return "MAAND NIET OPEN (DRUK RETURN) : "
        h, s = int(i1[2]), 0
        self.s01 = 0
        if i1[2] < a[4]:
            h, s = 9000, 1  # factuurnummers opnieuw begonnen in de loop van de maand
        elif a[4] > i1[2] - 1:
            self.s01 = 1
            if self.a9 in (1, 2) or self.d9 == 1:
                self.afsluiten()
                return None
            return "BLAD AFGESLOTEN MET LAATSTE FAKTUUR (DRUK RETURN) : "
        if s:
            self.verwerk(int(a[4]), h)
            a[4] = 1  # factuurnummers opnieuw begonnen: verder vanaf 1
            h = int(i1[2])
        self.verwerk(int(a[4]), h)
        if self.l9:
            self.afsluiten_blad()
            if not (self.d9 == 1 or self.a9 == 1):
                self.o.t("BLAD NIET AFGESLOTEN").komma()
        self.o.t(wnum(self.t1)).komma().t(wnum(self.a1[47])).komma().p(wnum(self.a1[29]))
        self.o.hx("\x1b!\x00")
        self.o.hx("\f")
        if self.d9 == 1 or self.a9 in (1, 2):
            return self.afsluiten()
        return None

    def verwerk(self, van, tot):
        """FOR I=A(4) TO H-1 (1340-1880)."""
        a = self.a
        for i in range(van, tot):
            fi = ifact(i)
            if fi is None or int(fi[0][1]) != i:
                raise Stop("FOUT BIJ OPHALEN FACTUUR")
            fi1, fi2 = fi
            e4 = int(fi1[8]) % 10
            f3 = [None] + [fi2[k] / 100 if e4 == 1 else fi2[k] for k in range(1, 7)]
            f4 = list(f3)
            if e4 != E1:
                for v in range(1, 7):
                    f3[v] = _naar_euro(f3[v]) if e4 == 0 else wround(f3[v] * E0, 0)
            if self.e3 != e4:
                for v in range(1, 7):
                    f4[v] = _naar_euro(f4[v]) if e4 == 0 else wround(f4[v] * E0, 0)
            s1, s2, s3 = int(fi1[9]) // 1000, int(fi1[9]) % 1000, int(fi1[10]) // 1000
            if s1 == 25 and f3[4] or s2 == 25 and f3[5] or s3 == 25 and f3[6]:
                raise Stop("GOED CODE foutief VAN FAKT NR:" + wnum(fi1[1]))
            for sc, k in ((s1, 4), (s2, 5), (s3, 6)):
                if sc < 1:
                    continue
                if sc <= 25:
                    self.lijn(sc, f4[k], f3[k], fi1)
                elif sc in (403, 404):
                    self.lijn(27 if sc == 403 else 26, f4[k], f3[k], fi1)
            if self.l9 >= L09:
                self.afsluiten_blad()
                self.o.hx("\x1b!\x00")
                a[5] += 1
                a[4] = i + 1
                self.bewaar(f"blad {int(a[5])}")
        self.i = tot - 1  # FOR-variabele na NEXT: de laatste waarde (A(4) na afsluiten = I1(2), zie AANKOP06)

    def afsluiten(self):
        """AFSLUITEN MAAND OF JAAR (3320)."""
        a = self.a
        if self.d9 != 1:
            if self.a9 == 0:
                return None
            if self.i_ink is not None:
                i6, i8 = self.i_ink[6], self.i_ink[18]
                if E1 != self.e3:
                    i6, i8 = (_naar_euro(i6), _naar_euro(i8)) if E1 == 1 else (i6 * E0, i8 * E0)
                if round(a[30], 2) != round(i6 + i8, 2):
                    raise Stop("FOUT IN BEDRAG GOEDEREN -- SPLITSEN TOV INKOMEND FAKT BOEK")
            if self.a9 != 1:
                return None
        if not (self.l9 > 1 or self.s01 == 1):
            a[5] += 1
            a[4] = getattr(self, "i", a[4]) + 1
        a[30] = 0.0
        self.bewaar("afsluiten")
        return None

    def archiveer(self):
        """ARCHIVEREN PRINT-FILE (7020): J:\\INKFB\\JJJJ\\AANKOPjj-ccc.TXT."""
        if not self.k01:
            return None
        pad = os.path.join(config.J_MAP, "INKFB", self.nd, f"{self.a_naam}-{self.c0:03d}.TXT")
        self.o.bewaar(pad)
        return pad


def uitsplitsen(t, d1, a9=0, d9=0, i_ink=None):
    """Voor de keten: (tekst, melding). De tekst is al gearchiveerd."""
    s = Splits(t, d1, a9, d9, i_ink)
    try:
        melding = s.run()
    except Stop as e:
        melding = str(e)
    s.archiveer()
    return s.o.tekst(), melding


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    while True:
        t.cls()
        t.at(0, 10).p("UITSPLITSEN GOEDEREN  Y2K - ALAIN - ")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        while True:
            t.at(10, 0)
            y = t.getal("PRINTEN AANKOPEN DAGBK (RETURN=OK / EINDE=0 / ANDERE PRINTER=-1) : ", 3, leeg=2)
            if isinstance(y, (int, float)):
                break
        if y == 0:
            return
        if y > 0:
            break
    s = Splits(t, d1)
    try:
        melding = s.run()
    except Stop as e:
        melding = str(e)
    if melding:
        t.p(melding)
        t.invoer(None, 4)
    s.archiveer()
    if s.k01:
        w = WangUit()
        w.stukken = [s.o.tekst().encode("latin-1", "replace").decode("cp1252", "replace")]
        lever_af(t, w.rapport("splgoedy", formulier=0, kopies=1, liggend=True), keuze)
