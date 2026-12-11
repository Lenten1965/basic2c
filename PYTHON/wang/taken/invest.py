r"""
AF 5 - INBRENGEN/WIJZIGEN INVESTERING (INVEST, D52, "INGEVEN , VERBETEREN EN CONSULTEREN INVESTERINGEN - ALAIN -
D52 - NR5 -INVEST- 12/12/84 -MENU.AF").

Zoals global5 (E1=1, D9=1: bedragen in euro; CHANGE staat in de bron uit):
  1 = inbrengen (nieuw nr = A(29) van KLIENTA), 2 = verbeteren en consulteren, 3 = verkoop, 4 = inbrengen van reeds
  lopende investeringen, 5 = verbeteren van reeds lopende investeringen, 6 = wissen, 7 = vrijmaken.
Records op D19 sector nr + 18000: K (nr + aard/10), N$(6)30 (N$(1) omschrijving, N$(2) omschrijving verkoop,
N$(5) -> S() +#########, N$(6) -> P() ######), C$ -> C() ##, T$48.
Een investering wordt bij het ophalen bezet gezet (positie 30 van N$(3)) en bij het wegschrijven vrijgemaakt.
Alles in de werkkopie (overlay). INPUT met enkel RETURN laat de waarde ongewijzigd (zoals op de Wang).
"""
from decimal import ROUND_HALF_UP, Decimal

from .. import config
from ..gemeen import wnum
from ..platters import open_platter, schrijf_da
from ..relaties import dc, vergeet_cache
from ..wangbestand import pack, unpack

M = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
TITELS = {1: "INBRENGEN VAN INVESTERINGEN ", 2: "VERBETEREN VAN INVESTERINGEN",
          3: "INBRENGEN VAN VERKOCHTE INVESTERINGEN", 4: "INBRENGEN VAN REEDS LOPENDE INVESTERINGEN",
          5: "VERBETEREN VAN REEDS LOPENDE INVESTERINGEN", 6: "WISSEN VAN INVESTERING", 7: "VRIJMAKEN VAN INVESTERING"}


class Stop(Exception):
    pass


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _b(s, n):
    return _s(s, n).encode("latin-1", "replace")


def wround(x, n=0):
    """ROUND() van de Wang (half naar boven, decimaal)."""
    v = Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP)
    v = float(v)
    return int(v) if v.is_integer() else v


def _g(x):
    x = round(x, 9)
    return int(x) if float(x).is_integer() else x


def conversie(f2):
    """DATUM CONVERSIE (3520): (DDMMJJJJ, B9)."""
    if f2 % 100 < 80:
        f2 = f2 // 100 * 10 ** 4 + 2000 + f2 % 100
    else:
        f2 = f2 // 100 * 10 ** 4 + 1900 + f2 % 100
    d8 = f2 % 10 ** 4 * 100 + f2 // 10 ** 4 % 100
    return f2, (2 if d8 < 199601 else 1)


class Invest:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.t0 = int(config.station().get("terminal", 1))
        self.t9 = pack([self.t0], 2)
        try:
            term = dc("D91", "TERMINAL")
        except (KeyError, FileNotFoundError):
            term = dc("D11", "TERMINAL")
        self.t0s = [None] + [_s(x, 20) for x in term[:20]]
        self.d2, self.b9 = conversie(d1)
        self.c0 = [None] + [float(x) for x in dc("D19", "INVESTCD")[:28]]
        nb = dc("D11", "NBTWCD")
        self.b9w = [None] + [float(x) for x in nb[:50]]
        self.b9s = [None] + [_s(x, 16) for x in nb[50:100]]
        self.A = [None] + list(dc("D19", "KLIENTA")[:55])
        self.e3 = 1
        self.S = [None] + [0] * 6
        self.P = [None] + [0] * 10
        self.C = [None] + [0] * 8
        self.S1 = [None] + [0] * 6
        self.P1 = [None] + [0] * 10
        self.p6 = 0
        self.s1 = 0
        self.K = 0.0

    # ------------------------------------------------------------------ hulp
    def inp(self, r, k, cur, lengte=12):
        """PRINT AT(r,k);: INPUT x - RETURN = ongewijzigd."""
        t = self.t
        while True:
            t.at(r, k)
            v = t.getal("? ", lengte, leeg=cur)
            if isinstance(v, (int, float)):
                return v

    def linput(self, r, k, cur, n=30):
        t = self.t
        t.at(r, k)
        v = t.invoer(None, n, cur.rstrip(" "))
        if v in ("ESC", "END") or (v.startswith("F") and v[1:].isdigit()):
            return cur
        return _s(v, n)

    def kleur(self, naam=None):
        self.t.kleur(naam)

    # ------------------------------------------------------------------ menu (730)
    def run(self):
        t = self.t
        try:
            while True:
                t.cls()
                t.at(2, 20).p("INVESTERINGEN  - ALAIN - ")
                t.at(10, 10).box(11, 60)
                for r, s in ((10, " 1 = INBRENGEN "), (11, " 2 = VERBETEREN EN CONSULTEREN "),
                             (12, " 3 = VERKOOP INVESTERINGEN"), (13, " 4 = INBRENGEN VAN REEDS LOPENDE INVESTERINGEN"),
                             (14, " 5 = VERBETEREN VAN REEDS LOPENDE INVESTERINGEN"),
                             (15, " 6 = WISSEN VAN INVESTERINGEN"), (16, " 7 = VRIJMAKEN INVESTERING"),
                             (18, " 0 = EINDE")):
                    t.at(r, 15).p(s)
                while True:
                    t.at(20, 15)
                    j9 = t.getal("WELKE JOB : ? ", 3, leeg=0)
                    if not isinstance(j9, (int, float)):
                        continue
                    if j9 == 0 or 0 < j9 <= 7:
                        break
                if j9 == 0:
                    return
                self.j9 = int(j9)
                self.kader()
                if self.j9 in (1, 4):
                    self.nieuw()
                else:
                    self.ophalen_info()
        except Stop:
            return

    # ------------------------------------------------------------------ schermen
    def kader(self):
        """OPBOUWEN VAN INPUTKADER (1910)."""
        t = self.t
        j9 = self.j9
        t.cls()
        self.kleur("cyaan")
        t.at(1, 25).p(TITELS[j9])
        t.at(2, 0).p("ALLE BEDRAGEN IN EURO")
        t.at(3, 0).box(16, 79)
        t.at(3, 10).p("NR AANKOOPFACT. : ")
        t.at(3, 50).p("FACT. DAT. : ")
        t.at(5, 10).p("NR investering          : ")
        t.at(5, 50).p("CD AARD investering : ")
        t.at(6, 10).p("Omschrijving            : ")
        t.at(8, 10).p("Bedrag aankoop EXCL BTW : ")
        t.at(9, 10).p("Bedrag privaat EXCL BTW : ")
        t.at(10, 10).p("Bedrag in AFSCHRIJVING  :")
        t.at(12, 10).p("BTW CODE      : ")
        t.at(13, 10).p("AFSCHRIJFCODE : ")
        t.at(12, 40).p("Tot BTW                 : ")
        t.at(13, 40).p("Tot AFTREKBARE BTW      : ")
        t.at(14, 40).p("Tot NIET aftrekbare BTW :")
        t.at(15, 40).p("Tot BTW PRIVAAT         : ")
        if j9 not in (1, 4):
            t.at(15, 10).p("VERKOOPDATUM  : ")
            t.at(16, 10).p("Omsch VERKOOP : ")
        if j9 in (4, 5):
            t.at(17, 10).p("Aantal JAAR reeds afgesch. : ")
            t.at(17, 45).p("Bedrag REEDS afgesch. : ")
        self.kleur()

    def onder_kader(self, regels):
        t = self.t
        t.wis_rijen(18, 23)
        t.at(18, 0).box(5, 79)
        self.kleur("cyaan")
        for r, k, s in regels:
            t.at(r, k).p(s)
        self.kleur()

    def kader_btw(self):
        b = self.b9s
        o = (self.b9 - 1) * 10
        self.onder_kader(((18, 5, "BTW CODES : "), (19, 5, "BTW personenw"), (19, 30, " 1 = " + b[o + 1]),
                          (20, 5, "50% aftrekbaar"), (20, 30, " 2 = " + b[o + 2]), (21, 30, " 3 = " + b[o + 3]),
                          (22, 30, " 4 = " + b[o + 4]), (19, 50, " 5 = " + b[o + 5]), (20, 50, " 6 = " + b[o + 6]),
                          (22, 50, " 8 = " + b[o + 8])))

    def kader_aard(self):
        self.onder_kader(((18, 5, "CODE AARD AFSCHRIJVING : "), (19, 35, " 1 = GEBOUWEN"), (20, 35, " 2 = MACHINES"),
                          (21, 35, " 3 = MEUBILAIR"), (22, 35, " 4 = INFORMATICA"),
                          (19, 55, " 5 = BUREELMATERIAAL"), (20, 55, " 6 = AUTO'S")))

    def kader_afschr(self):
        self.onder_kader(((18, 5, "CODE AFSCHRIJVING : "), (19, 30, " 1 = 5 %"), (20, 30, " 2 = 10 %"),
                          (21, 30, " 3 = 20 %"), (22, 30, " 4 = 25%"), (19, 50, " 5 = 33,3 %"), (20, 50, " 6 = 50 %"),
                          (21, 50, " 7 = 100 % "), (22, 50, " 8 = Degressief (40-24-20-16)")))

    def display(self):
        """DISPLAY INVESTERING (2330)."""
        t = self.t
        p1, s1, c = self.P1, self.S1, self.C
        for r, k, w, v in ((3, 28, 10, p1[5]), (3, 64, 10, p1[6]), (5, 35, 10, int(self.K)),
                           (5, 72, 5, _g(self.K % 1 * 10)), (8, 36, 10, s1[1]), (9, 36, 10, s1[2]),
                           (10, 36, 10, s1[3]), (12, 26, 10, c[5]), (13, 26, 10, c[4]), (12, 66, 10, p1[1]),
                           (13, 66, 10, p1[2]), (14, 66, 10, p1[3]), (15, 66, 10, p1[4]), (15, 26, 10, p1[8])):
            t.at(r, k, w).p(wnum(v))
        t.at(6, 35, 30).p(self.N[1])
        t.at(16, 25, 30).p(self.N[2])

    def wis_kader(self):
        """WISSEN VAN INPUT KADER (3180)."""
        t = self.t
        t.at(3, 27, 20).at(3, 63, 15).at(5, 35, 10).at(5, 71, 7)
        for i in range(8, 11):
            t.at(i, 35, 10)
        t.at(6, 35, 35).at(12, 25, 10).at(13, 25, 10)
        for i in range(12, 16):
            t.at(i, 65, 13)
        t.wis_rijen(18, 23)
        t.at(15, 25, 10).at(16, 25, 30)
        if self.j9 in (4, 5):
            t.at(17, 38, 6).at(17, 68, 10)

    # ------------------------------------------------------------------ records
    def ophalen(self, p7):
        """OPHALEN INVESTERING (2550): False = bezet en niet opnieuw proberen (S0=1)."""
        t = self.t
        self.p7 = p7
        while True:
            w, _ = open_platter("D19").waarden(p7)
            self.K = float(w[0])
            self.N = [None] + [_s(x, 30) for x in w[1:7]]
            self.cs = bytes(w[7])
            self.ts = bytes(w[8])
            if self.j9 == 7:
                return True
            z = self.N[3][29]
            if z != "z":
                t8 = 0
                if z != "b":
                    try:
                        t8 = unpack(z.encode("latin-1"), 2)[0]
                    except (IndexError, ValueError):
                        z = "z"
                if z != "z":
                    if t8 == self.t0:
                        return True
                    t.at(20, 0, 79).p("INVESTERING : " + wnum(int(self.K)) + self.N[1] + "  BEZET DR TERM " + wnum(t8))
                    if 1 <= t8 <= 19:
                        t.p("(" + self.t0s[t8] + ")")
                    t.at(21, 0, 79)
                    y = t.invoer("DRUK RETURN : ? ", 10)
                    if y.strip() == "":
                        continue
                    return False
            self.N[3] = self.N[3][:29] + self.t9.decode("latin-1")
            schrijf_da("D19", p7, self.velden(), f"INVEST {int(self.K)} bezet")
            return True

    def velden(self):
        return [float(self.K)] + [_b(self.N[i], 30) for i in range(1, 7)] + [self.cs, self.ts]

    def vrijmaken(self):
        """VRIJMAKEN & WEGSCHRIJVEN INVESTERING (2650)."""
        self.N[3] = self.N[3][:29] + "z"
        schrijf_da("D19", self.p7, self.velden(), f"INVEST {int(self.K)} vrij")

    def wegschr(self):
        """WEGSCHR INVEST (3670): S(), P(), C() inpakken en vrijmaken."""
        s, p = list(self.S), list(self.P)
        if self.e3 == 1:
            for u in range(1, 7):
                s[u] = s[u] * 100
            for u in range(1, 5):
                p[u] = p[u] * 100
        self.N[5] = pack([wround(x) for x in s[1:7]], 9, True).decode("latin-1")
        self.N[6] = pack([wround(x) for x in p[1:11]], 6).decode("latin-1")
        self.cs = pack([wround(x) for x in self.C[1:9]], 2)
        self.N[3] = self.N[3][:29] + "z"
        schrijf_da("D19", self.p7, self.velden(), f"INVEST {int(self.K)}")

    def wegschr_nieuw(self):
        """WEGSHRIJVEN NIEUWE/VERBETEREN INVESTERING (2950)."""
        if self.j9 in (1, 4):
            self.klienta()
        self.S = list(self.S1)
        self.P = list(self.P1)
        if self.e3 != 1:
            for u in range(1, 7):
                self.S[u] = wround(self.S[u] * 40.3399)
            for u in range(1, 5):
                self.P[u] = wround(self.P[u] * 40.3399)
        self.wegschr()

    def klienta(self):
        """AANPASSEN KLIENTA - FILE (3030)."""
        t = self.t
        p = open_platter("D19")
        begin = p.catalogus()["KLIENTA"][0]
        x = t.bewaar_scherm()
        while True:
            vergeet_cache()
            w, _ = p.waarden(begin)
            rec = list(w)
            a55 = float(rec[54])
            if a55 == 0 or a55 == self.t0:
                break
            t.at(10, 0, 320).box(4, 79)
            t.at(11, 2).p("FILE : KLIENTA BEZET DR TERM : " + wnum(a55))
            if 1 <= a55 <= 19:
                t.p("(" + self.t0s[int(a55)] + ")")
            t.at(12, 2).p("DRUK RETURN ")
            if self.t0 < 4:
                t.p(" (9=VRIJMAKEN) ")
            y = t.getal(" : ? ", 3, leeg=0)
            if y == 9 and self.t0 < 4:
                break
            t.herstel_scherm(x)
        rec[54] = float(self.t0)
        schrijf_da("D19", begin, rec, "INVEST KLIENTA bezet")
        if rec[28] != int(self.K):
            t.at(22, 0, 80).p("STOP INVEST. NIET WEGGESCHREVEN (DRUK RUN)")
            t.invoer(None, 2)
            raise Stop()
        rec[28] = float(rec[28] + 1)
        rec[54] = 0.0
        schrijf_da("D19", begin, rec, "INVEST KLIENTA")
        vergeet_cache()
        self.A = [None] + list(dc("D19", "KLIENTA")[:55])

    # ------------------------------------------------------------------ 1/4: nieuw (810)
    def nieuw(self):
        while True:
            vergeet_cache()
            self.A = [None] + list(dc("D19", "KLIENTA")[:55])
            p7 = int(self.A[29]) + 18000
            if not self.ophalen(p7):
                return
            if self.N[1][:1] != ".":
                self.t.at(20, 0).p("INVESTERING :" + wnum(int(self.K)) + self.N[1] + "  REEDS IN GEBRUIK (DRUK RETURN) : ")
                self.t.invoer("? ", 4)
                return
            self.S1 = [None] + [0] * 6
            self.P1 = [None] + [0] * 10
            self.C = [None] + [0] * 8
            for i in range(1, 5):
                self.N[i] = _s(".", 30)
            self.C[7] = self.e3 = 1
            self.K = float(self.A[29])
            if not self.ingave():
                return

    # ------------------------------------------------------------------ 2/3/5/6/7 (2380)
    def ophalen_info(self):
        t = self.t
        while True:
            t.at(20, 5, 75)
            p8 = t.getal("GEEF INVESTERINGSNR. : ? ", 8, leeg=0)
            if not isinstance(p8, (int, float)):
                continue
            t.wis_rijen(21, 23)
            if p8 == 0:
                return
            if p8 < 16000 or p8 >= self.A[29]:
                continue
            if not self.ophalen(int(p8) + 18000):
                continue
            self.S = [None] + unpack(_b(self.N[5], 30), 9, True)[:6]
            self.P = [None] + unpack(_b(self.N[6], 30), 6)[:10]
            self.C = [None] + unpack(self.cs, 2)[:8]
            self.e3 = self.C[7]
            if self.e3 == 1:
                for u in range(1, 7):
                    self.S[u] = _g(self.S[u] / 100)
                for u in range(1, 5):
                    self.P[u] = _g(self.P[u] / 100)
            self.S1, self.P1 = list(self.S), list(self.P)
            if self.e3 != 1:
                for u in range(1, 7):
                    self.S1[u] = wround(self.S1[u] / 40.3399, 2)
                for u in range(1, 5):
                    self.P1[u] = wround(self.P1[u] / 40.3399, 2)
            j9 = self.j9
            if j9 == 3:
                self.verkoop()
            elif j9 == 6:
                self.wissen()
            elif j9 == 7:
                self.vrij_job()
            else:
                self.display()
                if not self.ingave():
                    return

    def verkoop(self):
        """VERKOPEN VAN INVESTERING (2700)."""
        self.display()
        if self.P1[8] == 0:
            self.P1[8] = self.d1
        self.t.at(15, 26, 10).p(wnum(self.P1[8]))
        self.P1[8] = self.inp(15, 25, self.P1[8])
        if self.P1[8] == 0:
            return
        self.N[2] = self.linput(16, 25, self.N[2])
        self.C[8] = 1
        self.P[8] = self.P1[8]
        self.wegschr()
        self.wis_kader()

    def vrij_job(self):
        """VRIJMAKEN INVESTERINGEN (2820)."""
        t = self.t
        self.display()
        t7 = self.N[3][29]
        if t7 == "z":
            t.at(20, 0).p("INVESTERING :" + wnum(int(self.K)) + self.N[1] + "  NIET BEZET (DRUK RETURN) : ")
            t.invoer("? ", 4)
        else:
            t8 = 0
            if t7 != "b":
                try:
                    t8 = unpack(t7.encode("latin-1"), 2)[0]
                except (IndexError, ValueError):
                    t8 = 0
            t.at(20, 0).p("INVESTERING :" + wnum(int(self.K)) + self.N[1] + "  BEZET DR TERM " + wnum(t8))
            if 1 <= t8 <= 19:
                t.p("(" + self.t0s[t8] + ")")
            t.at(21, 0, 79)
            y = None
            while not isinstance(y, (int, float)):
                t.at(21, 0)
                y = t.getal("IS DIT DE VRIJ TE MAKEN INVESTERING (OK=RETURN / ANDER = 0 ):? ", 3, leeg=1)
            if y != 0:
                self.vrijmaken()
        self.wis_kader()

    def wissen(self):
        """WISSEN VAN INVESTERINGEN (3280)."""
        t = self.t
        self.display()
        if not (self.P1[8] != 0 or self.N[2].rstrip(" ") != "."):
            t.at(21, 5).p("INVESTERING KAN NIET GESCHRAPT WORDEN --> NIET VERKOCHT OF BUITEN GEBRUIK")
            self.vrijmaken()
            return
        y = None
        while not isinstance(y, (int, float)):
            t.at(21, 5, 70)
            y = t.getal("MAG DEZE INVESTERING GESCHRAPT WORDEN (JA=1 / NEE =RETURN) : ? ", 3, leeg=0)
        if y != 1:
            return
        self.S = [None] + [0] * 6
        self.P = [None] + [0] * 10
        self.S1 = [None] + [0] * 6
        self.P1 = [None] + [0] * 10
        self.C = [None] + [0] * 8
        for i in range(1, 5):
            self.N[i] = _s(".", 30)
        self.K = float(int(self.K))
        self.wegschr()

    # ------------------------------------------------------------------ ingaves (920)
    def ingave(self):
        """920-1890: True = verder (volgende investering / volgend nummer), False = terug naar het menu."""
        t = self.t
        j9 = self.j9
        s1, p1, c, n = self.S1, self.P1, self.C, self.N
        lbl = "920"
        while True:
            if lbl == "920":
                p1[5] = self.inp(3, 27, p1[5])
                if p1[5] == 0:
                    self.vrijmaken()
                    return False
                lbl = "960"
            if lbl == "960":
                t.at(3, 64).p(wnum(p1[6]))
                if j9 != 2:
                    p1[6] = self.inp(3, 63, p1[6])
                    if p1[6] == 0:
                        lbl = "920"
                        continue
                    self.p6, self.b9 = conversie(int(p1[6]))
                    if j9 not in (4, 5) and self.p6 % 10 ** 4 != self.d2 % 10 ** 4:
                        t.wis_rijen(21, 23)
                        t.at(21, 0).p("AANKOOPDATUM MOET IN LOPEND JAAR VALLEN")
                        continue
                t.at(5, 35).p(wnum(int(self.K)))
                self.kader_aard()
                lbl = "1070"
            if lbl == "1070":
                k1 = 3 if j9 in (1, 4) else _g(self.K % 1 * 10)
                lbl = "1080"
            if lbl == "1080":
                t.at(5, 72).p(wnum(k1))
                k1 = self.inp(5, 71, k1)
                if k1 == 0:
                    lbl = "960"
                    continue
                if k1 < 0 or k1 > 6:
                    lbl = "1070"
                    continue
                self.K = _g(int(self.K) + k1 / 10)
                lbl = "1110"
            if lbl == "1110":
                n[1] = self.linput(6, 35, n[1])
                if n[1].rstrip(" ") == ".":
                    lbl = "1080"
                    continue
                lbl = "1120"
            if lbl == "1120":
                h9 = 0
                self.s1 = 0 if j9 in (1, 4) else s1[1]
                lbl = "1130"
            if lbl == "1130":
                t.at(8, 36, 10).p(wnum(s1[1]))
                s1[1] = self.inp(8, 35, s1[1])
                if s1[1] == 0:
                    lbl = "1110"
                    continue
                if s1[1] < 0:
                    lbl = "1120"
                    continue
                if self.s1 != s1[1]:
                    h9 = 1
                if j9 == 1:
                    s1[2] = 0
                s2 = s1[2]
                t.at(9, 36, 10).p(wnum(s1[2]))
                s1[2] = self.inp(9, 35, s1[2])
                if s2 != s1[2]:
                    h9 = 1
                if j9 in (1, 4) or h9 == 1:
                    s1[3] = _g(s1[1] - s1[2])
                lbl = "1200"
            if lbl == "1200":
                t.at(10, 36, 10).p(wnum(s1[3]))
                s3 = self.inp(10, 35, s1[3])
                if s3 != s1[3]:
                    lbl = "1120"
                    continue
                self.kader_btw()
                lbl = "1230"
            if lbl == "1230":
                if j9 in (1, 4):
                    c[5] = 3
                t.at(12, 26).p(wnum(c[5]))
                c[5] = self.inp(12, 25, c[5])
                if c[5] == 0:
                    lbl = "1200"
                    continue
                if c[5] < 0 or c[5] > 8 or c[5] == 7:
                    continue
                self.kader_afschr()
                lbl = "1270"
            if lbl == "1270":
                if j9 in (1, 4):
                    c[4] = 3
                t.at(13, 26).p(wnum(c[4]))
                c[4] = self.inp(13, 25, c[4])
                if c[4] == 0:
                    lbl = "1230"
                    continue
                if c[4] <= 0 or c[4] > 8:
                    continue
                lbl = "1290"
            if lbl == "1290":
                tarief = self.b9w[(self.b9 - 1) * 10 + int(c[5])]
                if j9 in (1, 4) or h9 == 1:
                    p1[1] = wround(s1[1] * tarief, 2)
                p1_oud = p1[1]
                t.at(12, 66, 10).p(wnum(p1[1]))
                p1[1] = self.inp(12, 65, p1[1])
                naar = None
                if (j9 == 4 or j9 == 5) and p1[1] != p1_oud:
                    naar = "1350"
                elif p1[1] == 0 and tarief == 0:
                    naar = "1420"
                elif p1[1] == 0:
                    lbl = "1120"
                    continue
                else:
                    naar = "1350"
                if naar == "1350":
                    if j9 in (1, 4) or h9 == 1:
                        p1[2] = p1[1]
                    t.at(13, 66, 10).p(wnum(p1[2]))
                    p1[2] = self.inp(13, 65, p1[2])
                    if j9 in (1, 4) or h9 == 1:
                        p1[3] = _g(p1[1] - p1[2])
                    t.at(14, 66, 10).p(wnum(p1[3]))
                    p1[3] = self.inp(14, 65, p1[3])
                    if not (s1[2] == 0 and h9 == 0):
                        if j9 in (1, 4) or h9 == 1:
                            p1[4] = _g(p1[1] - p1[2] - p1[3])
                        t.at(15, 66, 10).p(wnum(p1[4]))
                        p1[4] = self.inp(15, 65, p1[4])
                # 1420
                if round(p1[1] - (p1[2] + p1[3] + p1[4]), 9) != 0:
                    if self.s1 == 1:
                        lbl = "1120"
                        continue
                    self.s1 = 1
                    continue  # GOTO 1290
                if j9 == 2 and not (p1[8] == 0 and n[2].rstrip(" ") == "."):
                    t.at(15, 26).p(wnum(p1[8]))
                    p1[8] = self.inp(15, 25, p1[8])
                    n[2] = self.linput(16, 25, n[2])
                if j9 in (4, 5):
                    self.lopend()
                    self.wegschr_nieuw()
                    self.wis_kader()
                    return True
                # 1590 nieuwe / verbeteren investering
                cc = 21 + int(c[1]) if c[4] == 8 else int(c[4]) + 10
                s1[4] = wround(s1[3] * self.c0[cc], 2)
                s1[6] = s1[3]
                c[8] = 1
                c[3] = int(round(1 / self.c0[cc], 9)) if self.c0[cc] != 0 else 0
                c[2] = int(p1[6]) % 100
                p1[7] = c[3] + 2000 + c[2] - 1 if c[2] < 80 else c[3] + 1900 + c[2] - 1
                self.wegschr_nieuw()
                self.wis_kader()
                return True

    def lopend(self):
        """Reeds lopende investering (1680)."""
        t = self.t
        s1, p1, c = self.S1, self.P1, self.C
        c[1] = self.d2 % 10 ** 4 - self.p6 % 10 ** 4
        if c[1] < 0:
            c[1] = 0
        t.at(17, 39).p(wnum(c[1]))
        c[1] = self.inp(17, 38, c[1])
        if c[4] == 8:
            s1[5] = 0
            for i in range(1, int(c[1]) + 1):
                s1[5] = _g(s1[5] + wround(self.c0[20 + i] * s1[3], 2))
        else:
            cc = int(c[4]) + 10
            s1[5] = wround(s1[3] * c[1] * self.c0[cc], 2)
        t.at(17, 69).p(wnum(s1[5]))
        s1[5] = self.inp(17, 68, s1[5])
        c[2] = self.d1 % 100
        cc = 21 + int(c[1]) if c[4] == 8 else int(c[4]) + 10
        s1[4] = wround(s1[3] * self.c0[cc], 2)
        s1[6] = _g(s1[3] - s1[5])
        if s1[6] == 0:
            c[2] = s1[4] = 0
        if c[4] != 8:
            c[3] = int(round(1 / self.c0[cc], 9)) - c[1] if self.c0[cc] != 0 else -c[1]
        else:
            c[3] = 4 - c[1]
        p1[7] = c[3] + 2000 + c[2] - 1 if c[2] < 80 else c[3] + 1900 + c[2] - 1
        c[8] = 1


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    try:
        Invest(t, d1).run()
    finally:
        vergeet_cache()
