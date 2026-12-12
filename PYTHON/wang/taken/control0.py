"""
ST 24 - CONTROLE LIJST LEV.BONS (CONTROL0, D52, "UITPRINTEN VAN BONLIJNEN", 21/07/05),
met LOOKBON0 (opzoeken van de bongrenzen in functie van een periode) en SORTBON1 (sorteren via typenr).

Jobs zoals op de Wang:
  9 = UITPRINTEN STATBON-FILE   8 = BONS ALAIN --> T1+T2+T3   7 = NIELSEN STAT T1+T2+T3   4 = BONS DEPAGAS
Bij 8/7/4: SORT-FILE OPBOUWEN (1 = bongrenzen zoeken met LOOKBON0, bonlijnen verzamelen, sorteren in BONKEYx /
BONKIRx op D1A, bongrenzen in de klient-files A(50)-A(53) op D1D; 2 = de vorige bongrenzen en BONKEYx gebruiken),
STATBON-FILE AANPASSEN (8/7), grenzen tonen/aanpassen, MET PRINT-OUT, TEKSTFILE VOOR IMPORT,
ALFABETISCH / CHRONOLOGISCH / BEIDE, opvragen op scherm per typenr, lijst bons met fakturatiecode 0 en 1.
Alles wat geschreven wordt (STATBON, klient-files, BONKEYx/BONKIRx) gaat naar de werkkopie.

Zoals op de Wang worden na het sorteren (SORTBON1 laadt CONTROL0 opnieuw) de niet-COM-variabelen gewist:
de printerkeuze (D), Y1, Y7, T5-T7, M en Q9. De alfabetische lijst en de Nielsen-lijst komen dan op het scherm
(zie ANOMALIEN).
"""
import math

from .. import config
from ..gemeen import druk_return, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_dc, schrijf_reeks
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, tekst, unpack
from .uitreks5 import Druk

E0 = 40.3399
FF = b"\xff" * 20
G = [20, 35, 36, 56, 59, 60, 61, 0, 0, 0, 23, 25, 26, 27, 28, 37, 62, 63, 50, 0, 22, 34, 51, 55, 0, 0, 0, 0, 0, 0]
D_ = ["JAN", "FEB", "MRT", "APR", "MEI", "JUN", "JUL", "AUG", "SEP", "OKT", "NOV", "DEC", "TOT"]
D1_ = ["JAN-FEB", "MRT-APR", "MEI-JUN", "JUL-AUG", "SEP-OKT", "NOV-DEC", "TOT"]
G_ = ["WIT", "BRUIN", "KLEIN", "TOTAAL"]
MAANDEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]

IMG2600 = ("#####  #####  #####  #####  ####  ############################################  ###,###.## ##.##  "
           "######  ###### ##.## # ##")
IMG2610 = "#####;#####;#####;#####;####;############################################;######.##;##.##;######;######;##.##;#;##"
IMG2860 = " ######################################   ##,###,###.       !     ##,###,###.   ! -##,###,###  ! -###.# "
IMG3350 = "############################################### ####### ######"
IMG3360 = "###############################################;#######;###### "
IMG3690 = " ##### !"
IMG3700 = ";#####"
IMG4430 = " ####  #################################################  #######"
IMG4740 = "##### ################################ ###### #,###,####.## ##.## ###### ##.## #"
IMG6640 = (" ########################     ###,###,###.##   ###,###,###.##! ###,###,###.##!   -###,###,###.##!  "
           "-###.# ")
IMG6650 = " ##,##,####   TOT   ##,##,####"
IMG6660 = " ############################################### ####### ###,###.## ###,###.##"
IMG6670 = "###############################################;#######;######.##;######.##"
IMG7980 = "  ##### ! ###### ! ##### ! #,###,###.## ! ###### !"
IMG8220 = (" ###### !                       ########################           !                       "
           "######################               !")
IMG8240 = ("####### !###,###,###.##!###,###,###.##!###,###,###.##!###,###,###.##!###,###,###.##!###,###,###.##!"
           "###,###,###.##!###,###,###.##!")
IMG8460 = "###,###,###.##!"

# job: (K9$, K8$, A8$, A9$, O5)
JOBS = {4: ("BONKEYD", "BONKIRD", "DHOLLANDER A.", "KLIENTD", 1),
        7: ("BONKEYN", "BONKIRN", "DHOLLANDER W.&A.", "T1AFILE", 3),
        8: ("BONKEYA", "BONKIRA", "DHOLLANDER A.", "T1AFILE", 3)}


def _floor(x):
    return math.floor(x)


def datum_ok(d09):
    """CONTROLE OP DATUM (10830)."""
    j, d, m = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m <= 12:
        return False
    md = list(MAANDEN)
    md[1] = 29 if j % 4 == 0 else 28
    return 0 < d <= md[m - 1]


def conv_datum(f2):
    """DATUM CONVERSIE (4950 LOOKBON0): DDMMJJ -> DDMMJJJJ."""
    f2 = int(f2)
    return (f2 // 100) * 10 ** 4 + (2000 if f2 % 100 < 80 else 1900) + f2 % 100


def _ymd(d):
    """DDMMJJJJ -> JJJJMMDD."""
    return d % 10 ** 4 * 10 ** 4 + d // 10 ** 4 % 100 * 100 + d // 10 ** 6


def _dagen(d):
    return _floor(d % 10 ** 4 * 365 + (d // 10 ** 4 % 100 - 1) * 30.42 + d // 10 ** 6)


def _eur(v, e):
    return v / 100 if e == 1 else wround(v / E0, 2)


# ---------- bonnen (D1D bonhoofd, D1E bonlijnen) en bons uit de Python-werkkopie
_werk = None


def _werkbons():
    global _werk
    if _werk is None:
        from .zoekkl08 import werkbons
        try:
            _werk = werkbons()
        except Exception:
            _werk = {}
    return _werk


class Hoofd:
    __slots__ = ("B", "B3", "B4", "werk")


def bon_hoofd(nr):
    """OPHALEN BON HOOFD (4840): B(1..10), B3(1..2) korting, B4(1..2) incl/excl (in euro)."""
    h = Hoofd()
    h.werk = None
    wb = _werkbons().get(int(nr))
    if wb:
        w = wb["werk"]
        h.B = list(wb["B"])
        h.B[9] = 0
        h.B3 = [None, w.get("korting_goederen", 0), w.get("korting_contant", 0)]
        h.B4 = [None, wb["incl"], wb["excl"]]
        h.werk = wb
        return h
    try:
        w, _ = open_platter("D1D").waarden(int(nr) // 2 + 1000)
        b = w[int(nr) % 2]
        B = [None] + unpack(b[:30], 6)
        B1 = [None] + unpack(b[30:38], 8)
    except (ValueError, IndexError, TypeError):
        B, B1 = [None] + [0] * 10, [None, 0, 0]
    e6 = B[7] // 10 ** 5
    if e6 == 1:
        B[3], B[4] = B[3] / 100, B[4] / 100
        B1 = [None, B1[1] / 100, B1[2] / 100]
        h.B3, h.B4 = [None, B[3], B[4]], B1
    else:
        h.B3 = [None, _eur(B[3], 0), _eur(B[4], 0)]
        h.B4 = [None, _eur(B1[1], 0), _eur(B1[2], 0)]
    h.B = B
    return h


class Lijn:
    __slots__ = ("L", "L6", "L8", "l01", "l02")


def bon_lijn(k1):
    """OPHALEN BON LIJN (5040): L(1..12), L6 prijs, L8 recupel, L01$ (20 tekens), L02$ (71 tekens)."""
    r = Lijn()
    try:
        w, _ = open_platter("D1E").waarden(int(k1) // 2 + 1000)
        b = w[int(k1) % 2]
        r.L = [None] + unpack(b[:48], 8)
        t = bytes(b[48:119]).ljust(71)
    except (ValueError, IndexError, TypeError):
        r.L, t = [None] + [0] * 12, b" " * 71
    e8 = r.L[3] // 10 ** 7
    r.L6, r.L8 = _eur(r.L[6], e8), _eur(r.L[8], e8)
    r.l01, r.l02 = t[:20], t
    return r


def werk_lijnen(h):
    """Bonlijnen van een bon uit de Python-werkkopie in dezelfde vorm."""
    from .zoekkl08 import lijnen
    uit = []
    for x in lijnen(h.werk):
        r = Lijn()
        r.L = list(x["L"]) + [0] * max(0, 13 - len(x["L"]))
        r.L[1], r.L[2] = h.B[1], 0
        r.L6, r.L8 = x["prijs"], x["recupel"]
        t = x["tekst"].encode("latin-1", "replace")[:71].ljust(71)
        r.l01, r.l02 = t[:20], t
        uit.append(r)
    return uit


def lijnen_van(h):
    """De bonlijnen vanaf B(9) via L(2) (of de lijnen van een werkkopie-bon)."""
    if h.werk:
        yield from werk_lijnen(h)
        return
    k1, gezien = h.B[9], set()
    while k1 and k1 not in gezien:
        gezien.add(k1)
        r = bon_lijn(k1)
        yield k1, r
        k1 = r.L[2]


def _txt(b):
    return bytes(c if c >= 0x20 else 0x20 for c in b).decode("latin-1").replace("\xa0", "_")


def zonder_komma(n1):
    """',' VERWIJDEREN (3930)."""
    p0 = n1.find(b",") + 1
    return n1[:p0 - 1] if p0 else n1


def zonder_spaties(n1):
    """SPATIES VERWIJDEREN (3980): geeft (N1$, N2$ = 16 tekens, X = LEN)."""
    while True:
        l0 = len(n1.rstrip(b" "))
        p0 = n1.find(b" ") + 1
        if l0 <= p0 or p0 == 0:
            break
        n1 = n1[:p0 - 1] + n1[p0:l0] + b" " + n1[l0:]
    return n1, n1[:16].ljust(16), l0


def hoofdletters(n9):
    return bytes(c - 32 if 96 < c < 123 else c for c in n9)


def sleutel(tekst16, k2):
    return tekst16[:16].ljust(16) + pack([int(k2)], 8, False)


def sorteer_naar_bonkey(keys):
    """SORTBON1: gesorteerde sleutels -> (400 blokken van 10 sectoren x 12 sleutels, BONKIR-sectoren)."""
    keys = sorted(keys)[:49152]
    n = len(keys)
    s = max(0, -(-(n - 11) // 12))
    z0 = min(10, (s + 1) // 410 + 1)
    stroom = keys + [FF] * (400 * z0 * 12 - n) if 400 * z0 * 12 > n else keys
    bonkey, kir = [], []
    for i in range(400):
        blok = stroom[i * z0 * 12:(i + 1) * z0 * 12]
        for j in range(10):
            sec = blok[j * 12:(j + 1) * 12] if j < z0 else []
            bonkey.append(sec + [FF] * (12 - len(sec)))
        kir.append(blok[0] if blok else FF)
    kirsec = [kir[i:i + 12] + [FF] * (12 - len(kir[i:i + 12])) for i in range(0, 400, 12)]
    return bonkey, kirsec, z0


class Control0:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(f"{d.datum:%d%m%y}")
        self.t0 = int(config.station().get("terminal", 1))
        # COM-variabelen (blijven over jobs en "LOAD"s heen)
        self.d5 = self.d6 = 0
        self.g1 = [[0.0] * 9 for _ in range(9)]
        self.y8 = self.y9 = self.y5 = self.y6 = 0
        self.keys = []
        self.keuze = 0
        self.b8 = 0
        self.statbon = [float(x) for x in dc("D1D", "STATBON")[:550]]
        self.statbon += [0.0] * (550 - len(self.statbon))

    # ---------- hulp
    def T1(self, i, j):
        return self.statbon[(i - 1) * 10 + j - 1]

    def setT1(self, i, j, v):
        self.statbon[(i - 1) * 10 + j - 1] = v

    def getal(self, rij, kol, prompt, lengte, voorstel="", leeg=None, wis=0):
        t = self.t
        while True:
            t.at(rij, kol, wis)
            v = t.getal(prompt, lengte, voorstel, leeg=leeg)
            if isinstance(v, (int, float)):
                return v

    def klient(self, naam):
        try:
            return list(dc("D1D", naam))
        except KeyError:
            return None

    # ---------- menu
    def run(self):
        t = self.t
        while True:  # 1110
            t.cls()
            t.at(0, 0).p("UITPRINTEN VAN BONLIJNEN")
            t.at(1, 10).p("UITPRINTEN STATBON-FILE  = 9")
            t.at(2, 10).p("BONS ALAIN --> T1+T2+T3  = 8")
            t.at(3, 10).p("NIELSEN STAT T1+T2+T3    = 7")
            t.at(4, 10).p("BONS DEPAGAS             = 4")
            b8 = int(self.getal(9, 1, "WELKE JOB (EINDE =0) : ", 3, leeg=self.b8))
            if b8 == 0:
                return
            if b8 not in (4, 7, 8, 9):
                continue  # 1, 2, 3, 5, 6: terug naar het begin (1110)
            self.b8 = b8
            if b8 == 9:
                self.statbon_lijst()
                continue
            self.job()

    def job(self):
        t = self.t
        self.k9, self.k8, self.a8, self.a9, self.o5 = JOBS[self.b8]
        self.y7, self.y4, self.s5, self.s4, self.y2 = 2, 0, 0, 0, 2
        self.m = self.q9 = 0
        self.t1 = self.t5 = self.t6 = self.t7 = 0.0
        self.herladen = False
        while True:  # 1270
            self.y7 = 2
            self.y1 = int(self.getal(10, 10, "SORT-FILE OPBOUWEN (JA=1 / NEE=2 / EINDE=0 ) : ", 2, leeg=1))
            if self.y1 == 0:
                return
            if self.y1 not in (1, 2):
                continue
            if self.y1 == 2:
                self.oude_grenzen()
                break
            if self.b8 in (7, 8):
                while True:
                    y7 = int(self.getal(11, 10, "STATBON-FILE AANPASSEN (JA=1 / NEE=2 / EINDE=0 ) : ", 2, leeg=2))
                    if y7 in (0, 1, 2):
                        break
                if y7 == 0:
                    continue
                self.y7 = y7
            t.p("INIT WERKFILE")
            self.keys = []
            if not self.lookbon0():
                return
            if self.y7 == 1 and not self.datum_controle():
                return
            break
        if not self.grenzen():
            return
        self.verder()

    # ---------- 1560 controle op datum
    def datum_controle(self):
        t = self.t
        d5, d6 = self.d5, self.d6
        d03, m, m0 = d5 // 10 ** 6, d5 // 10 ** 4 % 100, d6 // 10 ** 4 % 100
        j7, j8 = d5 % 10 ** 4, d6 % 10 ** 4
        self.m, self.q9 = m, j7 % 2
        ok = False
        if d03 == 1 and j7 == j8:
            if self.b8 == 7:
                ok = m + 1 == m0 and m % 2 != 0
            else:
                ok = m == m0
        if ok:
            return True
        while True:
            t.p("DATUMS:" + wnum(d5) + " - " + wnum(d6) +
                " LATEN NIET TOE STATBON-FILE AAN TE PASSEN (VERDER = 1 / EINDE =0 ) : ")
            v = t.getal(None, 2, "1", leeg=1)
            if v in (0, 1):
                break
        if v == 0:
            return False
        self.y7 = 0
        return True

    # ---------- 7270 / 3750 klient-files
    def bestanden(self):
        if self.b8 in (7, 8):
            return ["T1AFILE", "T2AFILE", "T3AFILE", "T1FILE"]
        return [self.a9]

    def oude_grenzen(self):
        for a0, naam in enumerate(self.bestanden(), 1):
            a = self.klient(naam)
            if a is None:
                raise ValueError(f"FILE {naam} BESTAAT NIET")
            self.g1[a0][1:5] = [a[49], a[50], a[51], a[52]]

    def klient_aanpassen(self):
        """AANPASSEN KLIENT FILE (3750): A(50)-A(53) = bongrenzen, A(55) = 0."""
        t = self.t
        namen = ["T1AFILE", "T2AFILE", "T3AFILE"] if self.b8 in (7, 8) else [self.a9]
        for a0, naam in enumerate(namen, 1):
            while True:
                a = self.klient(naam)
                t.p(naam)
                if a[54] in (0, self.t0):
                    break
                t.at(20, 0, 79)
                y = self.getal(20, 0, f"FILE {naam} IN GEBRUIK {wnum(a[54])} (DRUK RETURN VOOR VOLG. POGING / "
                                      "9 = VRIJMAKEN) : ", 2, leeg=0)
                if y == 9:
                    break
            a[49:53] = [float(x) for x in self.g1[a0][1:5]]
            a[54] = 0.0
            schrijf_dc("D1D", naam, a, f"CONTROL0 bongrenzen {naam}")

    # ---------- LOOKBON0
    def lookbon0(self):
        t = self.t
        while True:  # 750 / 820
            t.cls()
            t.p("OPZOEKEN VAN BONGRENZEN IN FUNCTIE VAN PERIODE")
            d09 = int(self.getal(12, 10, "GEEF BEGIN DATUM (DDMMJJ) : ", 7, leeg=0))
            if d09 == 0 or not datum_ok(d09):
                continue
            d5 = conv_datum(d09)
            while True:
                d09 = int(self.getal(14, 10, "GEEF EIND  DATUM (DDMMJJ) : ", 7, leeg=0))
                if d09 == 0:
                    break
                if not datum_ok(d09):
                    continue
                d6 = conv_datum(d09)
                if _ymd(d6) < _ymd(d5):
                    continue
                break
            if d09 == 0:
                continue
            break
        self.d5, self.d6 = d5, d6
        self.D7, self.D8 = _ymd(d5), _ymd(d6)
        self.H7, self.H8 = _dagen(d5), _dagen(d6)
        t.at(12, 50).p("H7 = " + wnum(self.H7))
        t.at(14, 50).p("H8 = " + wnum(self.H8))
        namen = ["T1AFILE", "T2AFILE", "T3AFILE"] if self.b8 in (0, 7, 8) else ["T1FILE", "T2FILE", "T3FILE"]
        for a0, naam in enumerate(namen, 1):
            a = self.klient(naam)
            if a is None:
                druk_return(t, f"FILE {naam} BESTAAT NIET (FOUT IN LOOKBON0)", 22, 0)
                return False
            x = self.zoek(int(a[0]), int(a[1]), naam)
            self.g1[a0][1:5] = [x[0] + 27 / 100, x[1], x[2], x[3]]
            if x[4]:
                self.toon_grenzen(a0, naam)
        return True

    def bondatum(self, b0):
        """OPHALEN BONGEG (4580): B(2) omgezet naar DDMMJJJJ, of 0."""
        wb = _werkbons().get(int(b0))
        if wb:
            b2 = wb["B"][2]
        else:
            try:
                w, _ = open_platter("D1D").waarden(int(b0) // 2 + 1000)
                b2 = unpack(w[int(b0) % 2][:30], 6)[1]
            except (ValueError, IndexError, TypeError):
                b2 = 0
        return conv_datum(b2) if b2 else 0

    def zoek(self, A1, A2, naam):
        """OPZOEKEN GRENZEN (LOOKBON0 1080-3990), regel voor regel. Geeft (X0, X1, X2, X3, fout)."""
        t = self.t
        D7, D8, H7, H8 = self.D7, self.D8, self.H7, self.H8
        B1 = B2 = B3 = B4 = H0 = H2 = P0 = P3 = S0 = V0 = V1 = V3 = V4 = 0
        X0 = X1 = X2 = X3 = D10 = 0
        M9 = 10
        B0, H3, H4, B = A1, A1, A2, 1
        B5 = B10 = H9 = Y2 = D9 = 0
        lbl = 3990 if B0 == 0 else 1170
        for _ in range(200000):
            if lbl == 1170:
                Y2 = self.bondatum(B0)
                B10 = B0
                if Y2 != 0:
                    lbl = 1840
                    continue
                B4 = B10
                if P3 == 3 and abs(H0 - B10) == 1:
                    lbl = 3590
                    continue
                if P3 == 3:
                    V9 = 1
                    B7 = -1 if P3 in (0, 1) else 1
                    B0 = B0 - V9 * B7
                else:
                    V9 = 100 if P3 in (0, 2) else 1
                    B0 = B0 + V9 * B if P0 in (0, 2) else B0 - V9 * B
                lbl = 1430 if B0 <= H3 else 1590 if B0 >= H4 else 1670
            elif lbl == 1430:
                B0 = _floor((B4 + H3) / 2)
                if B0 > H3:
                    lbl = 1670
                elif S0 == 1:
                    lbl = 1500
                elif P3 == 0:
                    lbl = 3970
                else:
                    lbl = 1670
            elif lbl == 1500:
                if P3 != 0:
                    lbl = 1670
                    continue
                return X2, X3, 0, 0, False
            elif lbl == 1590:
                B0 = _floor((B4 + H4) / 2)
                if B0 <= H4:
                    lbl = 1670
                elif S0 == 1:
                    lbl = 1500
                elif P3 == 0:
                    lbl = 3970
                else:
                    lbl = 1670
            elif lbl == 1670:
                if B0 < X0:
                    B0 = _floor((X0 + B4) / 2)
                B3 = B4
                if P3 != 3:
                    if S0 == 1 or P3 == 2:
                        if B == 1 and B4 > H3:
                            H3 = B4
                        if B == -1 and B4 < H4:
                            H4 = B4
                    else:
                        if B == -1 and B4 > H3:
                            H3 = B4
                        if B == 1 and B4 < H4:
                            H4 = B4
                lbl = 1170
            elif lbl == 1840:
                D9 = _ymd(Y2)
                H9 = _dagen(Y2)
                if D7 <= D9 <= D8:
                    lbl = 2770
                    continue
                if H0 != 0:
                    if abs(H3 - B10) < 1 and P3 == 0:
                        lbl = 3970
                        continue
                    if P3 == 1 and abs(H0 - B10) <= 1:
                        lbl = 3790
                        continue
                    if P3 == 3 and abs(H0 - B10) <= 1:
                        lbl = 3590
                        continue
                B4 = B0
                if P0 in (1, 2) and ((V0 < 0 and H9 + 5 < H2) or (V0 > 0 and H9 - 5 > H2)):
                    if P0 == 1 and P3 == 0 and H9 > H2:
                        B0 = _floor((B4 + H4) / 2)
                        if abs(B0 - H4) <= 1:
                            lbl = 3970
                            continue
                    else:
                        B0 = _floor((B4 + H0) / 2)
                        if B0 == B4:
                            lbl = 3970
                            continue
                    lbl = 1170
                    continue
                if H0 != 0:
                    if D9 < D7 and H3 < B4:
                        H3 = B4
                    if D9 > D8 and B4 < H4:
                        H4 = B4
                V0 = _floor(H9 - H8) if D9 >= D8 else _floor(H9 - H7)
                ga2280 = True
                if P0 == 1:
                    if abs(V1) - 10 <= abs(V0) <= abs(V1) + 10:
                        V0 = _floor(V0 / 2)
                    if V0 == 0:
                        V0 = -1 if V1 < 0 else 1
                        B0 = B0 - V0
                        M9 = 1
                        ga2280 = False
                if ga2280:
                    B0 = B0 - int(wround(V0 * M9, 0))
                    if P3 == 1 and B0 >= B5:
                        B0 = B5 - 1
                if B0 <= H3:
                    B0 = _floor((B4 + H3) / 2)
                    if B0 > H3:
                        lbl = 2660
                    elif H0 == 0:
                        B0 = _floor((A1 + A2) / 2)
                        lbl = 2680
                    elif S0 == 1:
                        return X2, X3, 0, 0, False
                    elif P3 == 0:
                        lbl = 3970
                    else:
                        B0 = B0 + 1
                        lbl = 2660
                elif B0 >= H4:
                    B0 = _floor((B4 + H4) / 2)
                    lbl = 2660 if B0 > B4 or P3 != 0 else 3970
                else:
                    lbl = 2660
            elif lbl == 2660:
                if B0 < X0:
                    B0 = _floor((B4 + X0) / 2)
                lbl = 2680
            elif lbl == 2680:
                B1, H0, H2, D10, V1, P0 = B4, B4, H9, Y2, V0, 1
                lbl = 1170
            elif lbl == 2770:
                B4 = B5 = B10
                if X2 != 0 and not (B4 < X2 or B4 > X3):
                    return X2, X3, 0, 0, False
                if P0 in (1, 2) and ((V0 < 0 and H9 + 5 < H2) or (V0 > 0 and H9 - 5 > H2)):
                    B0 = _floor((B4 + H0) / 2)
                    lbl = 3970 if B0 == B4 else 1170
                    continue
                if B0 == A1:
                    lbl = 3760
                    continue
                if P3 in (2, 3):
                    lbl = 3320
                    continue
                V3 = _floor(H9 - H7)
                V4 = 1 if V3 < 5 else V3
                if P0 == 2 and B2 == B0:
                    V4 = _floor(V4 / 10)
                if V4 == 0:
                    V4 = 1
                B2, H0, H2, D10, P0 = B0, B0, H9, Y2, 2
                B0 = B0 - V4
                if B0 <= H3:
                    B0 = _floor((B4 + H3) / 2)
                    if B0 < H3:
                        if S0 == 1:
                            return X2, X3, 0, 0, False
                        lbl = 3970
                        continue
                P3, V0 = 1, 1
                lbl = 1170
            elif lbl == 3320:
                V3 = _floor(H8 - H9)
                V4 = 1 if V3 < 5 else V3
                if P0 == 2 and B2 == B0:
                    V4 = _floor(V4 / 10)
                if V4 == 0:
                    V4 = 1
                B2, H0, H2, D10, P0 = B0, B0, H9, Y2, 2
                B0 = B0 + V4
                if B0 >= H4 and H4 >= X0:
                    B0 = _floor((B4 + H4) / 2)
                    if B0 <= B4:
                        B0 = H4
                        lbl = 3590
                        continue
                P3, V0 = 3, -1
                lbl = 1170
            elif lbl == 3590:
                P3 = 4
                X1 = B0 - 1
                if X1 < X0:
                    lbl = 3980
                    continue
                if X0 != A1:
                    return X0, X1, X2, X3, False
                X2, X3, X0, X1 = X0, X1, 0, 0
                B, S0, M9, B0 = -1, 1, 10, A2
                B1 = B2 = B3 = H0 = H2 = P0 = P3 = V0 = V1 = D10 = 0
                H3, H4 = X3, A2
                lbl = 1170
            elif lbl in (3760, 3790):
                if lbl == 3760:
                    P0, P3, X0, B2, H0, D10, H2 = 2, 2, A1, B0, B0, Y2, H9
                else:
                    P3, X0, H3 = 2, B0 + 1, B0
                V0 = H8 - H7
                B4 = X0
                B0 = X0 + int(wround(V0 * M9, 0))
                V0, B = -V0, -1
                if B0 >= H4:
                    B0 = _floor((B4 + H4) / 2)
                    if B0 == H4:
                        B0 = B0 - 1
                    if B0 < X0:
                        B0 = _floor((X0 + A2) / 2)
                lbl = 1170
            elif lbl in (3970, 3980, 3990):
                if lbl == 3990:
                    t.p(f"FOUTIEVE BEGIN BONZONE BIJ {naam} (DRUK RETURN) : ")
                else:
                    t.at(22, 0, 80).p("GEEN BONS IN AANGEG. PERIODE BIJ FILE:" + naam + " (DRUK RETURN) : "
                                      if lbl == 3970 else "BOVENGRENS IS KLEINER DAN ONDERGRENS (DRUK RETURN) : ")
                t.invoer(None, 2)
                return X0, X1, X2, X3, True
        raise RuntimeError(f"LOOKBON0: geen einde bij {naam}")

    def toon_grenzen(self, a0, naam):
        """DISPLAY GRENZEN (4100)."""
        t, g = self.t, self.g1[a0]
        t.cls()
        t.p(f"BONGRENZEN IN PERIODE : {wnum(self.d5)} - {wnum(self.d6)}")
        t.at(5, 0).p("FILE : " + naam)
        t.at(7, 0).p("LEVERINGSBONS")
        t.at(7, 40).p("WERKBONS")
        for r, (s, v, w) in enumerate((("ONDERGRENS 1 = ", _floor(g[1]), _floor(g[5])),
                                       ("BOVENGRENS 1 = ", g[2], g[6]), ("ONDERGRENS 2 = ", g[3], g[7]),
                                       ("BOVENGRENS 2 = ", g[4], g[8]))):
            t.at(9 + r, 0).p(s + wnum(v))
            t.at(9 + r, 40).p(s + wnum(w))
        self.getal(20, 10, "DRUK RETURN VOOR VOLGENDE KLIENT FILE (0=EINDE) : ", 2, leeg=1)

    # ---------- 1780 grenzen tonen en aanpassen
    def grenzen(self):
        t = self.t
        while True:
            t.cls()
            t.at(10, 45).p("ZONE 1")
            t.at(10, 65).p("ZONE 2")
            t.at(12, 10).p("INFO CONTROLE OP BONS      : ")
            for j3 in range(1, self.o5 + 1):
                g = self.g1[j3]
                t.at(11 + j3, 40).p(wnum(_floor(g[1])))
                t.at(11 + j3, 47).p("TOT")
                t.at(11 + j3, 52).p(wnum(g[2]))
                if g[3] != 0:
                    t.at(11 + j3, 60).p("&")
                    t.at(11 + j3, 62).p(wnum(g[3]))
                    t.at(11 + j3, 69).p("TOT")
                    t.at(11 + j3, 73).p(wnum(g[4]))
            if self.y1 == 2:
                t.at(16, 10, 70)
                t.invoer("DRUK RETURN : ", 2)
                return True
            g7 = int(self.getal(16, 10, "GRENZEN OK (JA=RETURN / NEE=0 / EINDE = 99): ", 3, leeg=1))
            if g7 == 1:
                return True
            if g7 == 99:
                return False
            if g7 != 0:
                continue
            for j3 in range(1, self.o5 + 1):
                g = self.g1[j3]
                h3 = g[1] - _floor(g[1])
                h2 = self.getal(11 + j3, 39, None, 7, str(_floor(g[1])), leeg=_floor(g[1]))
                g[1] = round(h3 + h2, 2)
                g[2] = self.getal(11 + j3, 51, None, 7, wnum(g[2]).strip(), leeg=g[2])
                g[3] = self.getal(11 + j3, 61, None, 7, wnum(g[3]).strip(), leeg=g[3])
                g[4] = self.getal(11 + j3, 72, None, 7, wnum(g[4]).strip(), leeg=g[4])

    # ---------- 1980 verdere ingaves
    def kies_printer(self):
        self.keuze = kies_uitvoer(self.t, 2, 30)
        return self.keuze != 0

    def verder(self):
        t = self.t
        while True:  # 2020
            self.s5 = 0
            t.at(16, 10, 70)
            y8 = int(self.getal(16, 10, "MET PRINT-OUT (JA=1 / NEE=2 / EINDE=0 ) : ", 2, leeg=1))
            if y8 == 0:
                return
            if y8 in (1, 2):
                break
        self.y8 = y8
        if y8 == 2:
            if self.y1 == 1:
                self.chrono()
            else:
                self.opvragen()
            return
        if not self.kies_printer():
            return
        while True:  # 2100
            self.y2 = int(self.getal(18, 10, "TEKSTFILE VOOR IMPORT (JA=1 / NEE=2 / EINDE=0 ) : ", 2, leeg=2,
                                     wis=70))
            if self.y2 == 0:
                return
            if self.y2 in (1, 2):
                break
        if self.y2 == 1:
            self.s5 = 1
        if self.b8 == 7:
            self.nielsen()
            return
        while True:  # 2140
            y9 = int(self.getal(20, 10, "ALFABETISCHE PRINT OUT=1 / CRONOLOGISCH=2 / BEIDE=3 / EINDE=0 : ", 2,
                                leeg=2))
            if y9 == 0:
                return
            if 0 < y9 <= 3:
                break
        self.y9 = y9
        if self.s5 != 0 and y9 != 2:
            t.at(21, 10)
            t.invoer("NIET ALLE BONINFO KAN IN ALFAB. TEXT FILE GEPLAATST WORDEN (DRUK RETURN) : ", 2)
        if y9 == 1:
            if self.y1 == 2:
                self.alfabetisch()
                return
            self.y4 = 1
        self.chrono()

    def lever(self, w, naam, liggend=True):
        if not w.leeg():
            keuze = 1 if self.herladen else self.keuze
            lever_af(self.t, w.wang().rapport(naam, formulier=0, kopies=1, liggend=liggend), keuze)

    # ---------- 2240 chronologische print out
    def chrono(self):
        t = self.t
        w = self.w = Druk()
        s1 = 0
        t.cls()
        t.at(20, 10).p("BONNNR : ")
        self.t1 = self.t5 = self.t6 = self.t7 = 0.0
        b02 = 0
        for j3 in range(1, self.o5 + 1):
            for j4 in (1, 3):
                g = self.g1[j3]
                if _floor(g[j4]) == 0:
                    continue
                for i2 in range(_floor(g[j4]), int(g[j4 + 1]) + 1):
                    t.at(20, 20).p(wnum(i2))
                    h = bon_hoofd(i2)
                    if h.B[9] == 0 and not h.werk:
                        continue
                    self.t5 += h.B3[1] + h.B3[2]
                    self.t6 += h.B4[1]
                    self.t7 += h.B4[2]
                    b02 = h.B[2]
                    for j5, (k1, r) in enumerate(self._lijnen(h), 1):
                        if self.y1 == 1:
                            n1 = zonder_komma(r.l01.ljust(20))
                            n1, _, _ = zonder_spaties(n1.ljust(20))
                            n1 = hoofdletters(n1)
                            self.keys.append(sleutel(n1, 8 * 10 ** 6 + k1))
                        if self.y8 == 2 or self.y4 == 1:
                            continue
                        l9 = _floor(r.L[5] / 10 ** 4) / 10 ** 3
                        b1s = "*" if l9 <= 1.1 and r.l01[:1] != b"/" else " "
                        if (h.B[3] != 0 or h.B[4] != 0) and b1s == " ":
                            b1s = "x"
                        if s1 == 0:
                            s1 = 1
                            if self.s5 != 1:
                                w.t("CHRONOL. CONTROLE OP BONS : ", self.a8, " VAN :", wnum(self.d5), " TEM ",
                                    wnum(self.d6)).komma()
                                w.p("DATUM : ", wnum(self.d1))
                                w.hx("\n")
                                w.p("* : WINSTMARGE < 10%")
                                w.hx("\n")
                                w.p("X : KORTING GOEDEREN OF CONTANT TOEGESTAAN")
                                w.hx("\n")
                                w.p("P : PARTIKULIERE VERKOOP")
                                w.hx("\n\n")
                                w.p(pu(IMG2600, "BNR", "FC", "FNR", "LNR", "AANT", "TYPE + OMSCH", "EENH", "COEF",
                                       "KLNR", "DAT", "W"))
                                w.hx("\n")
                        b2s = "P"
                        if h.B[6] != 0:
                            k = self.klant_k(h.B[6])
                            if k >= 4500:
                                k0 = _floor(((k * 10) % 1) * 10)
                                if k0 > 2:
                                    b2s = " "
                        l5 = (r.L[5] % 10 ** 4) / 10 ** 3
                        img = IMG2610 if self.s5 == 1 else IMG2600
                        w.p(pu(img, r.L[1], h.B[7] % 10, h.B[1], j5, r.L[4], _txt(r.l02), r.L6, l5, h.B[6], h.B[2],
                               l9, b1s, b2s))
                        self.t1 += r.L[4] * r.L6
        if not (self.y8 == 2 or self.y9 == 1) and self.s5 != 1:  # 2750-2910
            m, q9 = self.m, self.q9
            if self.y7 != 1 and m == 0:
                m, q9 = b02 // 100 % 100, (b02 % 100) % 2
                self.m, self.q9 = m, q9
            if 1 <= m <= 55:
                if q9 == 0:
                    g1, g5, g6 = self.T1(m, 6), self.T1(m, 7), self.T1(m, 8)
                else:
                    g1, g5, g6 = self.T1(m, 1), self.T1(m, 2), self.T1(m, 3)
            else:
                g1 = g5 = g6 = 0.0
            w.hx("\n")
            w.p(pu(IMG2860, " ", "HUIDIG JR", "VORIG JR", "RESULT", " % "))
            w.hx("\n")
            w.p(pu(IMG2860, "TOTAAL LIJNEN EXCL BTW : ", self.t1, g1, " ", " "))
            w.p(pu(IMG2860, "TOTAAL KORTING : ", self.t5, g5, " ", " "))
            p6 = 100 * (self.t1 - self.t5 - (g1 - g5)) / (g1 - g5) if g1 - g5 != 0 else 0
            w.p(pu(IMG2860, "TOTAAL BONS EXCL. BTW : ", self.t1 - self.t5, g1 - g5, self.t1 - self.t5 - (g1 - g5),
                   p6))
            w.p(pu(IMG2860, "TOTAAL BONS INCL. BTW  : ", self.t6, g6, " ", " "))
            w.hx("\x0c")
        if not (self.y8 == 2 or self.y9 == 1):
            self.lever(w, "control0")
        if self.y7 == 1:
            self.statbon_aanpassen(self.t1, self.t5, self.t6)
        if self.y1 == 2:
            self.na_lijst()
            return
        t.p("AANTAL KEYS : " + wnum(len(self.keys) + 1))
        self.sortbon1()
        self.na_sorteren()

    def _lijnen(self, h):
        if h.werk:
            for i, r in enumerate(werk_lijnen(h)):
                yield 0, r
            return
        yield from lijnen_van(h)

    def klant_k(self, b06):
        """KLANT OPHALEN (5350): K van de klant (D19 nr+10000 of D14 nr-10000)."""
        dev, s0 = ("D19", 10000) if b06 <= 19999 else ("D14", -10000)
        try:
            return float(open_platter(dev).waarden(int(b06) + s0)[0][0])
        except (ValueError, IndexError, TypeError):
            return 0.0

    def na_lijst(self):
        """2990: verder na de lijst zonder sorteren."""
        if self.y9 == 2:
            self.lijst_fakt01()
        elif self.y8 == 2:
            self.opvragen()
        else:
            self.alfabetisch()

    # ---------- SORTBON1 + terugkeer in CONTROL0
    def sortbon1(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("SORTEREN BONGEG")
        bonkey, kir, z0 = sorteer_naar_bonkey(self.keys)
        t.p("Uitsplitsen WERK4100 naar BONKEY")
        schrijf_reeks("D1A", self.k9, bonkey, f"SORTBON1 {self.k9}")
        t.p("Vullen van BONKIR")
        schrijf_reeks("D1A", self.k8, kir, f"SORTBON1 {self.k8}", einde=False)

    def na_sorteren(self):
        """LOAD CONTROL0 BEG 120 (1700): niet-COM-variabelen gewist."""
        self.herladen = True
        self.keuze, self.y1, self.y7, self.m, self.q9 = 0, 1, 0, 0, 0
        self.t5 = self.t6 = self.t7 = 0.0
        if self.b8 == 7:
            self.nielsen_lijst()
            return
        self.t.cls()
        self.klient_aanpassen()
        if self.y9 == 2:
            self.lijst_fakt01()
        elif self.y8 == 2:
            self.opvragen()
        else:
            self.alfabetisch()

    def bonkeys(self):
        """De sleutels van BONKEYx (werkkopie of kopie van D1A), zonder HEX(FF)."""
        return [bytes(k) for k in dc("D1A", self.k9) if isinstance(k, (bytes, bytearray)) and k[:1] != b"\xff"]

    # ---------- 3260 alfabetische print out
    def alfabetisch(self):
        t = self.t
        w = Druk()
        s1, h, l4, b1 = 0, "", 0.0, 1
        b2 = [0] * 102
        t.cls()
        t.at(20, 10).p("KEYSECT : ")

        def groep():
            nonlocal s1, h, l4, b1
            if s1 == 0:
                s1 = 1
                if self.s5 != 1:
                    w.t("ALFAB. CONTROLE OP BONS : ", self.a8, " VAN : ", wnum(self.d5), " TEM ",
                        wnum(self.d6)).komma()
                    w.p("DATUM : ", wnum(self.d1))
                    w.hx("\n")
                    w.p(pu(IMG3350, "TYPE+OMSCHRIJVING", "AANTAL", "BONNRS"))
                    w.hx("\n")
            w.t(pu(IMG3360 if self.s5 == 1 else IMG3350, h, l4, " "))
            if b1 != 1:
                for i1 in range(1, b1):
                    w.t(pu(IMG3700 if self.s5 == 1 else IMG3690, b2[i1]))
                w.nl()
            h, l4, b1 = "", 0.0, 1

        r = None
        for k in self.bonkeys():
            k2 = unpack(k[16:20], 8)[0]
            k1 = k2 % 10 ** 6
            r = bon_lijn(k1)
            l02 = _txt(r.l02).rstrip()
            if l02 != h and h != "":
                groep()
            if h == "":
                h = l02
            if h == "":
                continue
            l4 += r.L[4]
            b2[b1] = r.L[1]
            if b1 < 100:
                b1 += 1
        if h != "":  # 3470: de laatste lijn telt nog eens mee
            l4 += r.L[4]
            b2[b1] = r.L[1]
            b1 += 1
            groep()
        w.hx("\x0c")
        self.lever(w, "control0_alfa")
        self.lijst_fakt01()

    # ---------- 4040 opvragen van artikel op scherm
    def opvragen(self):
        t = self.t
        keys = self.bonkeys()
        while True:  # 4090
            t.cls()
            t.at(2, 10).p("OPVRAGEN VAN ARTIKEL OP SCHERM")
            t.at(21, 10)
            n1 = t.invoer("GEEF TYPENR (EINDE=RETURN) : ", 20, "0").strip() or "0"
            if n1 == "0":
                return
            n1b = hoofdletters(n1.encode("latin-1", "replace").ljust(20))
            _, n2, x = zonder_spaties(n1b)
            while True:
                gevonden = [k for k in keys if k[:x] == n2.ljust(20)[:x]][:99]
                if len(gevonden) >= 99:
                    t.at(21, 10)
                    t.invoer("TE VEEL LIJNEN VOLDOEN AAN INGAVE (DRUK RETURN) : ", 2)
                if not gevonden:
                    t.cls()
                    t.p(f"Artikel  {n1} niet gevonden")
                    t.p("Wenst U een lijst van alle artikels met dezelfde beginletter ?")
                    t.p("Indien ja geef het aantal beginletters")
                    while True:
                        x = int(t.getal(None, 3, leeg=0))
                        if x <= 12:
                            break
                    if x == 0:
                        break
                    n2 = n1b[:x]
                    continue
                if self.toon_reeks(gevonden) != 1:
                    break

    def toon_reeks(self, k1s):
        """4270-4820: lijst van de gevonden typenrs, detail per typenr. Geeft 1 = verder in dezelfde serie."""
        t = self.t
        b = len(k1s) + 1
        groepen = []  # (nr, tekst, aantal)
        for a, k in enumerate(k1s, 1):
            r = bon_lijn(unpack(k[16:20], 8)[0] % 10 ** 6)
            l02 = _txt(r.l02).rstrip()
            if groepen and groepen[-1][1] == l02:
                groepen[-1][2] += r.L[4]
            else:
                groepen.append([a, l02, r.L[4]])
        n = 1
        if b != 2:
            i = 0
            while True:
                t.cls()
                t.p(pu(IMG4430, "NR", "TYPE + OMSCHRIJVING", "AANTAL"))
                t.p("")
                stuk = groepen[i:i + 19]
                for g in stuk:
                    t.p(pu(IMG4430, *g))
                i += len(stuk)
                if i >= len(groepen):
                    t.p("ALLE ARTIKELS OP SCHERM")
                while True:
                    n = int(t.getal("Als gewenste artikel op scherm is,nummer inbr,anders EXEC", 4, leeg=0))
                    if n < b:
                        break
                if n != 0:
                    break
                if i >= len(groepen):
                    return 0
        # 4610: detail vanaf nr N
        a1 = 1
        t.cls()
        t.p(pu(IMG4740, "BNR", "TYPE + OMSCHR", "  AANT", "     PRIJS", "COEF", "DAT", "W"))
        h = ""
        while True:
            k = k1s[n - 1]
            r = bon_lijn(unpack(k[16:20], 8)[0] % 10 ** 6)
            l02 = _txt(r.l02).rstrip()
            if l02 != h and h != "":
                break
            hb = bon_hoofd(r.L[1])
            l5, l9 = (r.L[5] % 10 ** 4) / 10 ** 3, _floor(r.L[5] / 10 ** 4) / 10 ** 3
            t.p(pu(IMG4740, r.L[1], l02, r.L[4], r.L6, l5, hb.B[2], l9, " "))
            if h == "":
                h = l02
                a1 += 1
            n += 1
            if n >= b:
                break
            if a1 % 20 == 0:
                t.invoer("DRUK RETURN VOOR VERVOLG", 2)
                t.cls()
                t.p(pu(IMG4740, "BNR", "TYPE + OMSCHR", "  AANT", "     PRIJS", "COEF", "DAT", "W"))
        y = int(self.getal(21, 10, "VERDER OPZ IN ZELFDE SERIE = 1 / NEE =RETURN : ", 2, leeg=0))
        return 1 if y == 1 else 0

    # ---------- 5630 Nielsen
    def nielsen(self):
        t = self.t
        while True:  # 5650
            t.cls()
            if self.y1 != 2:
                y8 = int(self.getal(0, 0, "KLEIN ELECTRO = 3 / BRUIN = 2 / WIT = 1 / EINDE = 0 : ", 2, leeg=self.y8))
                if y8 == 0:
                    return
                if y8 not in (1, 2, 3):
                    continue
                self.y8 = y8
            t.p("")
            y5 = int(self.getal(2, 0, "MET PRIJZEN = 2 / NEE = 1 / EINDE = 0 : ", 2, leeg=self.y5))
            if y5 not in (1, 2):
                continue
            self.y5 = y5
            if y5 == 2:
                t.p("")
                y6 = int(self.getal(4, 0, "MET VERKOOPPRIJZEN = 2 / GEMIDDELDE  VERKOOP PRS = 1 / EINDE = 0 : ", 2,
                                    leeg=2))
                if y6 not in (1, 2):
                    continue
                self.y6 = y6
            break
        if self.y1 == 2:
            self.nielsen_lijst()
            return
        t.cls()
        t.at(18, 10).p("OPHALEN BONNR : ")
        groep = G[(self.y8 - 1) * 10:(self.y8 - 1) * 10 + 9]
        for j3 in range(1, self.o5 + 1):
            for j4 in (1, 3):
                g = self.g1[j3]
                if _floor(g[j4]) == 0:
                    continue
                for i2 in range(_floor(g[j4]), int(g[j4 + 1]) + 1):
                    t.at(18, 30).p(wnum(i2))
                    s0 = 0
                    h = bon_hoofd(i2)
                    if h.B[6] != 0:
                        k = self.klant_k(h.B[6])
                        if k >= 4500 and _floor(((k * 10) % 1) * 10) > 2:
                            continue
                    if h.B[9] == 0 and not h.werk:
                        continue
                    for k1, r in self._lijnen(h):
                        l7 = r.L[3] // 100 % 100
                        if r.l01[:1] == b"/" or r.L[4] == 0 or l7 == 0 or l7 not in groep:
                            continue
                        self.t5 += r.L[4] * r.L6
                        self.t6 += r.L[4]
                        if s0 == 0:
                            s0 = 1
                            self.t7 += h.B3[1] + h.B3[2]
                        n1 = zonder_komma(r.l01.ljust(20))
                        _, n2, _ = zonder_spaties(n1.ljust(20))
                        self.keys.append(sleutel(n2, 7 * 10 ** 6 + k1))
        self.sortbon1()
        self.na_sorteren()

    def nielsen_lijst(self):
        """6230: lijst per typenr met aantallen (en prijzen) uit BONKEYN."""
        t = self.t
        self.w = w = Druk()
        self.s1 = 0
        self.T8 = 0.0
        h5 = h9 = 0.0
        h, h4, l4, tt, l8 = "", 0, 0.0, 0.0, 0.0
        self.np0 = self.nb0 = 0.0
        r = None
        t.cls()
        t.at(20, 10).p("KEYSECT : ")
        for k in self.bonkeys():
            k1 = unpack(k[16:20], 8)[0] % 10 ** 6
            r = bon_lijn(k1)
            l8 = r.L8
            if r.L[4] == 0:
                continue
            l02 = _txt(r.l02).rstrip()
            h5 += r.L[4] * r.L6
            h9 += r.L[4]
            if l02 != h and h != "" and l4 - h4 != 0:
                self.nielsen_regel(h, l4, h4, tt, l8)
                h, h4, l4, tt = "", 0, 0.0, 0.0
            if h == "":
                h = l02
                if h == "":
                    continue
            if r.L6 == 0:
                h4 += 1
            l4 += r.L[4]
            tt += r.L6 * r.L[4]
        if h != "":  # 6410-6420: de laatst gelezen lijn telt nog eens mee
            if r.L6 == 0:
                h4 += 1
            l4 += r.L[4]
            tt += r.L6 * r.L[4]
            if l4 - h4 != 0:
                self.nielsen_regel(h, l4, h4, tt, l8)
        if self.s5 != 1:
            w.hx("\x0c")
            if not (self.t5 == 0 and self.t6 == 0 and h5 == 0 and h9 == 0 and self.t7 == 0):
                p5 = (self.y8 - 1) * 10 + 15 + self.m // 2
                c = (6, 7, 8) if self.q9 == 0 else (1, 2, 3)
                g5, g7, g8 = (self.T1(p5, j) for j in c)
                w.hx("\n")
                w.p(pu(IMG6640, " ", "HUIDIG JR", " ", "VORIG JR", "RESULT", " % "))
                w.hx("\n")
                w.p(pu(IMG6640, "SUBTOT EXCL. BTW : ", self.t5, h5, g5, " ", " "))
                w.p(pu(IMG6640, "TOTAAL KORTING: ", self.t7, " ", g7, " ", " "))
                p6 = 100 * (self.t5 - self.t7 - (g5 - g7)) / (g5 - g7) if g5 - g7 != 0 else 0
                w.p(pu(IMG6640, "TOTAAL EXCL. BTW : ", self.t5 - self.t7, " ", g5 - g7,
                       self.t5 - self.t7 - (g5 - g7), p6))
                w.p(pu(IMG6640, "MAX EXCL BTW : ", self.T8, " ", g8, " ", " "))
                w.p("")
                w.p(pu(IMG6640, "TOT AANTAL TOESTELLEN : ", self.t6, h9, " ", " ", " "))
                w.hx("\x0c")
        self.lever(w, "control0_nielsen")
        if self.y7 == 1 and self.y1 == 1:
            self.statbon_aanpassen(self.t5, self.t7, self.T8)

    def nielsen_regel(self, h, l4, h4, tt, l8):
        """UITPRINTEN LIJN NIELSEN (6690)."""
        t, w = self.t, self.w
        if self.s1 == 0:
            if self.d5 == 0 or self.d6 == 0:
                while True:
                    t.cls()
                    d5 = int(self.getal(12, 10, "GEEF BEGIN DATUM (DDMMJJ): ", 7, leeg=0))
                    if not datum_ok(d5):
                        continue
                    d6 = int(self.getal(14, 10, "GEEF EIND DATUM (DDMMJJ)  : ", 7, leeg=0))
                    if d6 != 0:
                        break
                self.d5, self.d6 = d5, d6
            self.s1 = 1
            if self.s5 != 1:
                w.t("OVERZICHT PARTIKULIERE VERKOPEN IN DE PERIODE :")
                w.p(pu(IMG6650, self.d5, self.d6))
                w.hx("\n")
                o = "PRS EXC" if self.y5 == 2 else " "
                o1 = "VERKPRS" if self.y6 == 1 else "PRS INC" if self.y6 == 2 else " "
                w.p(pu(IMG6660, "TYPE+OMSCHRIJVING", "AANTAL", o, o1))
                w.hx("\n")
        if h[:1] != "/":
            k9 = h.find(",") + 1
            if k9 >= 2:
                self.np0 = 0.0  # MAT P0=ZER (B0 blijft staan)
                treffers = self.zoek_artikel(h[:k9 - 1])
                if len(treffers) == 1:
                    self.np0, self.nb0 = self.nielsen_prijs(treffers[0], l8)
                    self.T8 += l4 * self.np0
        if self.y5 != 2:
            w.p(pu(IMG6670 if self.s5 == 1 else IMG6660, h, l4, " ", " "))
            return
        p8 = wround(tt / (l4 - h4), 2)
        if self.np0 == 0:
            self.np0 = p8
        img = IMG6670 if self.s5 == 1 else IMG6660
        w.p(pu(img, h, l4, self.np0, self.nb0) if self.y6 == 2 else pu(img, h, l4, p8, self.np0))

    def zoek_artikel(self, n1):
        """OPZOEKEN ARTIKEL IN ARTIKEL KEY-FILE (7440): sleutels van ARTKEY die met N2$ (X tekens) beginnen."""
        if not hasattr(self, "_artkey"):
            self._artkey = [bytes(k) for k in dc("D91", "ARTKEY") if isinstance(k, (bytes, bytearray))
                            and k[:1] != b"\xff"]
        _, n2, x = zonder_spaties(n1.encode("latin-1", "replace")[:20].ljust(20))
        doel = n2.ljust(20)[:x]
        return [k for k in self._artkey if k[:x] == doel][:99]

    def nielsen_prijs(self, k, l8):
        """OPHALEN LIJST-LIJN (7670) + BEREKENEN PRIJZEN (9790) voor prijscode 1: (P0(1,2), B0(1,2))."""
        p1 = unpack(k[17:20], 6)[0]
        naam, lijn = f"{p1 // 100:04d}", p1 % 100
        lijst = self.d.lijst_alleen_lezen(naam)
        if lijst is None or not 1 <= lijn <= 44 or lijst.artikels[lijn] is None:
            return 0.0, 0.0
        a = lijst.artikels[lijn]
        c7 = a["C7"]
        h7 = c7[2] or 1
        h6 = c7[3] or 3
        p6 = [x / 100 if lijst.euro else x for x in a["P6"]]
        c0 = a["C6"][0] / 10 ** 5
        c5_2 = lijst.hoofd["C5"][1]
        m1, m2 = c5_2 // 10, c5_2 % 10
        tl = self.d.toeslag[h7 - 1] if 1 <= h7 <= 55 else 1.0
        p2 = p6[0] if p6[3] == 0 else p6[3]
        if p6[3] != 0:
            p0 = wround(p6[3], 2)
        elif m2 in (1, 2):
            p0 = wround(p2 * c0, 2)
        else:
            p0 = wround(p2 * c0 * tl, 2)
        btw = self.d.btw_procent(h6)
        b0 = wround(p0 * (1 + btw), 2)
        if not (b0 < 4 or l8 != 0):
            if m1 == 1:
                b = wround(b0, 0)
                if b >= 20:
                    b0 = b
                    if m2 == 3:
                        b1 = _floor(b / 10 + .2) * 10
                        b0 = b1 if abs(b - b1) <= 2 else b1 + 5
                else:
                    b0 = wround(b0, 1)
            else:
                b0 = wround(b0, 1)
            p0 = wround(b0 / (btw + 1), 2)
        return p0, b0

    # ---------- 7810 lijst bons met fakturatie 0 & 1
    def lijst_fakt01(self):
        t = self.t
        if self.s4 == 1 or self.s5 == 1:
            return
        if self.keuze == 0:
            while not self.kies_printer():
                pass
            self.herladen = False
        w = Druk()
        for a8, a9 in (("DHOLLANDER W.", "T1FILE"), ("DHOLLANDER A.", "KLIENTD"), ("DHOLLANDER A.", "T1AFILE"),
                       ("DHOLLANDER A.", "T2AFILE"), ("DHOLLANDER A.", "T3AFILE"), ("DHOLLANDER A.", "WEKLIENT")):
            a = self.klient(a9)
            if a is None:
                continue
            w.p(f"LIJST BONS {a8} MET FAKTURATIE CD 0 EN 1  -- FILE : {a9}  DATUM : {wnum(self.d1)}")
            w.p("")
            w.p(pu(IMG7980, "BONNR", "DATUM", "KLNR", "BEDRAG INCL", "FACTCD"))
            w.p("")
            for i in range(int(a[0]), int(a[1]) + 1):
                h = bon_hoofd(i)
                if h.B[1] == 0:
                    continue
                b7 = h.B[7] % 10
                if b7 in (0, 1):
                    w.p(pu(IMG7980, h.B[1], h.B[2], h.B[6], h.B4[1], b7))
            w.hx("\x0c")
        lever_af(t, w.wang().rapport("control0_fakt01", formulier=0, kopies=1, liggend=False), self.keuze)

    # ---------- STATBON
    def statbon_aanpassen(self, q5, q6, q7):
        """AANPASSEN STATBON - FILE (8960)."""
        self.statbon = [float(x) for x in dc("D1D", "STATBON")[:550]]
        m, q = self.m, self.q9 * 5
        T1, S = self.T1, self.setT1
        if self.b8 != 7:
            for j in (1, 2, 3):
                S(13, q + j, T1(13, q + j) - T1(m, q + j))
            for j, v in zip((1, 2, 3), (q5, q6, q7)):
                S(m, q + j, v)
                S(13, q + j, T1(13, q + j) + v)
        else:
            p7 = (self.y8 - 1) * 10 + 15
            p5 = p7 + m // 2
            p = 45 + m // 2
            for j in (1, 2, 3):
                S(p7 + 6, q + j, T1(p7 + 6, q + j) - T1(p5, q + j))
                S(p, q + j, T1(p, q + j) - T1(p5, q + j))
                S(51, q + j, T1(51, q + j) - T1(p5, q + j))
            for j, v in zip((1, 2, 3), (q5, q6, q7)):
                S(p5, q + j, v)
                S(p7 + 6, q + j, T1(p7 + 6, q + j) + v)
                S(p, q + j, T1(p, q + j) + v)
                S(51, q + j, T1(51, q + j) + v)
        schrijf_dc("D1D", "STATBON", [float(x) for x in self.statbon], "CONTROL0 STATBON")

    def statbon_lijst(self):
        """UITPRINTEN BONSTAT - FILE (8100)."""
        t = self.t
        while True:
            t.cls()
            y0 = self.getal(0, 0, "UITPRINTEN VAN STATBON - FILE (DRUK RETURN / 0= EINDE) : ", 2, leeg=1)
            if y0 == 0:
                return
            self.statbon = [float(x) for x in dc("D1D", "STATBON")[:550]]
            if self.keuze == 0 and not self.kies_printer():
                continue
            break
        T1 = self.T1
        w = Druk()
        w.p("OVERZICHT STATBON - FILE OP DAT : ", wnum(self.d1))
        w.hx("\n\n")
        w.p("MAANDRESULTATEN LEVERINGSBONS")
        w.hx("\n\n")
        w.p(pu(IMG8220, " ", "EVEN JAAR", "ONEVEN JAAR"))
        w.p(pu(IMG8240, "MAAND", "BRUTO BON", "KORTING", "NETTO BON", "NET INCL", "BRUTO BON", "KORTING",
               "NETTO BON", "NET INCL"))
        w.hx("\n")

        def rij(label, img, i):
            w.t(pu(img, label))
            for j in (1, 2):
                w.t(pu(IMG8460, T1(i, j)))
            w.t(pu(IMG8460, T1(i, 1) - T1(i, 2)), pu(IMG8460, T1(i, 3)))
            for j in (6, 7):
                w.t(pu(IMG8460, T1(i, j)))
            w.t(pu(IMG8460, T1(i, 6) - T1(i, 7)))
            w.p(pu(IMG8460, T1(i, 8)))

        for i in range(1, 13):
            rij(D_[i - 1], "####### !", i)
        w.hx("\n")
        rij(D_[12], "####### !", 13)
        w.hx("\x0c")
        w.hx("\n\n")
        w.p("NIELSEN RESULTATEN")
        w.hx("\n\n")
        for j1 in range(1, 5):
            w.p(pu(IMG8220, G_[j1 - 1], "EVEN JAAR", "ONEVEN JAAR"))
            w.p(pu(IMG8240, "PERIODE", "BRUTO BON", "KORTING", "NETTO BON", "MAX EXCL", "BRUTO BON", "KORTING",
                   "NETTO BON", "MAX EXCL"))
            w.hx("\n")
            j2 = (j1 - 1) * 10
            for i in range(j2 + 15, j2 + 21):
                rij(D1_[i - ((j1 - 1) * 10 + 14) - 1], "########!", i)
            w.hx("\n")
            rij(D1_[6], "####### !", j2 + 21)
            w.hx("\n\n")
        w.hx("\x0c")
        lever_af(t, w.wang().rapport("statbon", formulier=0, kopies=1, liggend=True), self.keuze)


def start(t, d):
    Control0(t, d).run()
