"""
BH 24 - INBRENGEN BETALINGEN INKOMENDE FAKTUREN EURO (INFABETY, D52, "- ALAIN - 'INFABETY' - NR. 24 - D52").

Zoals global5 (S0=1, nieuwe structuur): per inkomende factuur (D22 sector 10000+INT(N/2), FI$(MOD(N,2)+1):
FI1(14) ###### + FI2(14) +#########) de betaling ingeven (betaalcode 9 = kas, 2 = Fortis), bedrag met
"K<bedrag>" (min) of "%<pct>" (korting op het bedrag excl.), met
  * de leverancier (D19 sector F7+10000): saldo S(6) - bedrag, C(8)=1;
  * de factuur: FI1(4) betaaldatum, FI1(8) betaalcode, FI2(10) saldo - bedrag;
  * een lijn in het financieel dagboek (FINBKA0/1): code 41..45/79/64 (voorschot 66..70/78), W(3)+1;
  * bij korting: een lijn code 64 en een onkostenlijn op rekening 26 (D19 31026, D18 23000+), W(2)+1.
Factuur 0 = voorschot, een negatief nummer = annulatie van een betaling.
Faithful zoals global5: B3, V en E9 blijven staan van de vorige factuur (bij een voorschot wordt B3 geboekt).
Het bezet zetten van het dagboek (W(39)) en van de leverancier wordt niet nagebootst.
"""
from ..gemeen import druk_return, pu, fin_betaalcd, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .uitreks5 import change, datum_ok

E0 = 40.3399
E1 = 1
E2 = 2
D9 = 1
P_S = "E-#,###,###.##"
P1_S = "EURO"


def _e2b(v):
    return wround(v * E0, 0)


def _b2e(v):
    return wround(v / E0, 2)


def _conv(v, e):
    """Bedrag in de munt E1 naar de munt e (6040/6080)."""
    if E1 == e:
        return v
    return _b2e(v) if e == 1 else _e2b(v)


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _btw():
    v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
    v = [None] + v[:50] + [0.0] * (50 - len(v[:50]))
    v[37] = .08
    return v


def _bedrag_tekst(b):
    """CONVERT B TO (-#######.##), voorloopnullen en spaties weg (1800-1820)."""
    if abs(b) >= 10 ** 7:
        return "0"
    s = f"{abs(b):010.2f}".lstrip("0")
    return "-" + s if b < 0 else s


class Infabety:
    def __init__(self, t, d1):
        self.t, self.d1, self.d7 = t, d1, d1
        self.b9t = _btw()
        self.b_naam, self.b4 = ("FINBKA0", 24900) if d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.w = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        self.h = {}
        self.c = 0
        self.b3 = self.v = self.e9 = 0

    def ch(self, n5, sector, sleutel):
        if self.h.get(sleutel) != sector:
            change(n5, sector, "INFABETY")
            self.h[sleutel] = sector

    # ------------------------------------------------------------------ factuur
    def factuur(self, n00):
        """OPHALEN FACTUUR - NIEUWE STRUCTUUR (4290) + BEREKENEN FACTUURBEDRAG (4410)."""
        self.l2, self.l6 = n00 // 2 + 10000, n00 % 2
        w, _ = open_platter("D22").waarden(self.l2)
        self.fi_velden = list(w)
        b = bytes(w[self.l6])
        fi1 = [None] + unpack(b[:42], 6)[:14]
        fi2 = [None] + unpack(b[42:112], 9, True)[:14]
        if fi1[1] != n00:
            return False
        f2 = int(fi1[2])
        f2 = f2 // 100 * 10 ** 4 + (2000 if f2 % 100 < 80 else 1900) + f2 % 100
        self.f2 = f2
        d8 = f2 % 10 ** 4 * 100 + int(round(f2 / 10 ** 6 % 1 * 100, 6))
        b9 = 2 if d8 < 199601 else 1
        self.e4 = int(fi1[8]) % 10
        if self.e4 == 1:
            for u in range(1, 11):
                fi2[u] = fi2[u] / 100
        self.f05, self.f6, self.f06, self.f7 = fi1[4], fi2[10], fi2[10], fi1[5]
        self.fi1, self.fi2 = fi1, fi2
        fi3 = list(fi2)
        if E1 != self.e4:
            for v in range(1, 11):
                fi3[v] = _b2e(fi2[v]) if self.e4 == 0 else _e2b(fi2[v])
        b1 = [None, int(fi1[8] // 10 ** 5), int(fi1[8] // 10 ** 4) % 10, int(fi1[8] // 10 ** 3) % 10,
              int(fi1[8] // 100) % 10]
        for i in (1, 2, 3):
            if b1[i] == 0:
                b1[i] = 9
        self.b1 = b1
        bt = self.b9t
        self.t1 = round(fi3[1] + fi3[2] + fi3[3], 10)
        self.t2 = round(sum(wround(fi3[i] * bt[(b9 - 1) * 10 + b1[i]], E2) for i in (1, 2, 3)), 10)
        self.tt = round(self.t1 + self.t2, 10)
        c1, c2, c3 = int(fi1[9] // 1000), int(fi1[9]) % 1000, int(fi1[10] // 1000)
        k02 = 0
        if c1 == 26:
            k02 = fi3[4]
        if c2 == 26:
            k02 = fi3[5]
        if c3 == 26:
            k02 = fi3[6]
        self.k02 = k02
        self.t3 = round(self.tt + k02, 10)
        # HERBEREKENEN IN ANDERE MUNT (6430)
        if E1 == self.e4:
            self.t4 = self.tt
        else:
            e6 = 0 if E2 == 2 else 2
            b6 = sum(wround(fi2[i] * bt[(b9 - 1) * 10 + b1[i]], e6) for i in (1, 2, 3))
            j4 = 0
            if c1 == 26:
                j4 = fi2[4]
            if c2 == 26:
                j4 = fi2[5]
            if c3 == 26:
                j4 = fi2[6]
            self.t4 = fi2[1] + fi2[2] + fi2[3] + b6 + j4
        if self.t4 == self.f6:
            fi3[10] = self.t3
        self.fi3 = fi3
        self.b01 = round(-(self.t3 - fi3[10]), 10) if self.s01 else fi3[10]
        self.f16 = fi3[10]
        return True

    def lev(self):
        """OPHALEN LEV (4710)."""
        self.L = int(self.f7) + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.lw = list(w)
        self.K = float(w[0])
        if int(self.K) != int(self.f7):
            raise RuntimeError("FOUT IN LINK FACT - LEV")
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.N[3] = self.N[3][:29] + " "
        self.s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        self.e3 = int(unpack(bytes(w[8])[45:48], 2)[1])
        if self.e3 == 1:
            for u in range(3, 7):
                self.s[u] = self.s[u] / 100
        s2 = list(self.s)
        if E1 != self.e3:
            for v in range(3, 7):
                s2[v] = _e2b(s2[v]) if self.e3 == 1 else _b2e(s2[v])
        self.s2 = s2

    def lev_bewaar(self):
        """VRIJMAKEN & WEGSCHR LEV (4890)."""
        w = list(self.lw)
        n3 = bytes(w[3])
        w[3] = n3[:29] + b"z" + n3[30:]
        s = list(self.s)
        if self.e3 == 1:
            for u in range(3, 7):
                s[u] = round(s[u] * 100)
        w[5] = pack(s[1:7], 9, True)
        w[7] = pack(self.cc[1:9], 2)
        schrijf_da("D19", self.L, w, f"INFABETY lev {int(self.K)}")

    # ------------------------------------------------------------------ scherm
    def toon(self):
        t = self.t
        t.at(4, 48).p("BTWNR        :")
        t.at(5, 48).p("OMZ. HUID. JR:")
        t.at(6, 48).p("CUMUL BTW    :")
        t.at(7, 48).p("SALDO        :")
        t.at(9, 1).p("FACTNR.  : ")
        t.at(9, 25).p("FACT. DAT. : ")
        t.at(9, 50).p("FACTNR. LEV:")
        t.at(11, 1).p("GOEDEREN 1  : ")
        t.at(11, 33).p("BTWCD 1 : " + wnum(self.b1[1]))
        t.at(11, 50).p("TOTAAL EXCL : ")
        t.at(12, 1).p("GOEDEREN 2  : ")
        t.at(12, 33).p("BTWCD 2 : ")
        t.at(12, 50).p("BTW         : ")
        t.at(13, 1).p("GOEDEREN 3  : ")
        t.at(13, 33).p("BTWCD 3 : ")
        t.at(13, 50).p("TOTAAL INCL : ")
        t.at(14, 50).p("KORTING     : ")
        t.at(15, 1).p("BETAAL-DATUM: ")
        t.at(15, 33).p("BETAALCD: ")
        t.at(15, 50).p("SALDO       : ")
        btw = int(self.cc[6] // 10) * 10 ** 9 + self.s[1]
        s_ = "BE" + pu("#,###,###,###", btw)
        t.at(4, 0).p(wnum(self.K))
        t.at(4, 15).p(self.N[1])
        t.at(4, 62).p(s_)
        t.at(5, 15).p(self.N[2])
        t.at(5, 62).p(pu(P_S, self.s2[4]))
        t.at(6, 15).p(self.N[3])
        t.at(6, 62).p(pu(P_S, self.s2[5]))
        t.at(7, 15).p(self.N[4])
        t.at(7, 62).p(pu(P_S, self.s2[6]))
        t.at(9, 0).box(7, 79)
        fi1, fi3 = self.fi1, self.fi3
        d2 = pu("##,##,####", self.f2)
        t.at(9, 11).p(wnum(fi1[1]))
        t.at(9, 38).p(d2)
        t.at(9, 62).p(wnum(self.fi2[13]))
        for r, i, tot in ((11, 1, self.t1), (12, 2, self.t2), (13, 3, self.tt)):
            t.at(r, 14).p(pu(P_S, fi3[i]))
            t.at(r, 42).p(wnum(self.b1[i]))
            t.at(r, 63).p(pu(P_S, tot))
        t.at(14, 63).p(pu(P_S, self.k02))
        t.at(15, 14).p(wnum(fi1[4]))
        t.at(15, 42).p(fin_betaalcd(int(fi1[8] // 100) % 10))
        t.at(15, 63).p(pu(P_S, fi3[10]))

    def codes(self):
        t = self.t
        t.at(17, 60).box(4, 19)
        t.at(17, 60).p(" 9 = KAS")
        t.at(18, 60).p(" 2 = FORTIS")
        t.at(20, 60).p(" 0 = EINDE")

    def wis_codes(self):
        t = self.t
        t.dozen = [b for b in t.dozen if b[:2] != (17, 60)]
        t.vuil = True
        t.at(17, 60, 19)
        t.at(18, 60, 19)
        t.at(20, 60, 19)

    # ------------------------------------------------------------------ verloop
    def een(self):
        """1110-3530. Geeft False terug bij E (einde)."""
        t = self.t
        t.cls()
        t.at(0, 0).p("INBRENGEN BETALINGEN INK FAKT Y2K - ALAIN-(KN BEDR. NEGATIEF INBRENGEN)")
        self.k01 = self.k02 = self.s01 = 0
        t.at(2, 0).p("E")
        t.at(2, 10)
        n_s = t.invoer("FAKTUURNR (VOORSCHOT=0/ <0=BETALING SCHRAPPEN / E=END)? ", 16)
        if n_s == "":
            n_s = "E"
        if n_s == "ESC" or ord(n_s[0]) > 57:
            return False
        try:
            n00 = int(float(n_s))
        except ValueError:
            return True
        if abs(n00) > 99999:
            return True
        self.n00 = n00
        if n00 != 0:
            if n00 < 0:
                n00 = self.n00 = -n00
                self.s01 = 1
            if not self.factuur(n00):
                return True
            self.lev()
            self.toon()
            if self.s01:
                if self.f05 == 0:
                    t.at(20, 0, 79)
                    t.invoer("FACTUUR HEEFT NOG GEEN BETALING - DRUK RETURN : ", 1)
                    self.lev_bewaar()
                    return True
            elif self.f05 != 0:
                if self.f06 == 0:
                    t.at(20, 0, 79)
                    t.invoer("FACTUUR VOLLEDIG BETAALD - DRUK RETURN : ", 1)
                    self.lev_bewaar()
                    return True
                t.at(20, 0, 79).p("ER IS REEDS EEN BETALING OP DEZE FAKTUUR")
                while True:
                    t.at(21, 0, 79)
                    j = t.getal("JUIST=0 / ONJUIST=1? ", 2, leeg=0)
                    if isinstance(j, (int, float)):
                        break
                t.at(20, 0, 160)
                if j != 0:
                    self.lev_bewaar()
                    return True
        else:
            self.b01 = getattr(self, "b01", 0)
        return self.betaling()

    def betaling(self):
        """Ingeven betaling (1640-2350)."""
        t = self.t
        n00 = self.n00
        while True:  # 1660
            self.codes()
            while True:
                t.at(17, 0, 50).p(fin_betaalcd(self.c))
                t.at(17, 16)
                c = t.getal("BETAALCODE (0=REEDS GEB) :", 2, leeg=self.c)
                if isinstance(c, (int, float)):
                    break
            self.c = c = int(c)
            if c == 0:
                if n00 != 0:
                    self.lev_bewaar()
                return True
            if c not in (2, 9):
                continue
            self.wis_codes()
            while True:  # 1740
                d09 = self.d7
                while True:
                    t.at(18, 0, 50).p(wnum(d09))
                    t.at(18, 16)
                    d = t.getal("BETAALDATUM (ddmmjj) :", 7, leeg=d09)
                    if not isinstance(d, (int, float)):
                        continue
                    d09 = int(d)
                    if d09 == 0 or datum_ok(d09):
                        break
                if d09 == 0:
                    break  # naar 1660
                self.d7 = d09
                r = self.bedrag()
                if r is None:
                    continue  # B=0 -> 1740
                return r
        return True

    def bedrag(self):
        """1790-2350: None = terug naar de datum, anders het resultaat van een."""
        t = self.t
        b = self.b01
        while True:  # 1800
            b0 = _bedrag_tekst(b)
            while True:  # 1830
                t.at(19, 0, 79).p(b0 + " " + P1_S)
                t.at(19, 16)
                s = t.invoer("BETAALD BEDRAG (KN=NEG/SCHR.BETALING OMGEK TEKEN) :", 14)
                if s == "":
                    s = b0
                if s == "0":
                    return None
                if s[:1] in ("K", "k"):
                    try:
                        b1 = float(s[1:])
                    except ValueError:
                        continue
                    b = round(self.b01 - b1, 10)
                    b0 = _bedrag_tekst(b)
                    continue
                if s[:1] == "%":
                    try:
                        b1 = float(s[1:])
                    except ValueError:
                        continue
                    b = wround(self.t1 * (1 - b1 / 100), 2) + self.t2
                    break
                try:
                    b = float(s)
                except ValueError:
                    continue
                if b == 0:
                    return None
                if self.n00 == 0:
                    return self.dagboek(b)
                if self.s01 and (b > 0) - (b < 0) == (self.tt > 0) - (self.tt < 0):
                    b = self.b01
                    break
                return self.verschil(b)

    def verschil(self, b):
        """2010-2350."""
        t = self.t
        self.b3 = b
        v = round(self.f16 - b if self.s01 == 0 else -(self.t3 + b), 10)
        if v == 0:
            self.v = 0
            return self.boeken(b, 0)
        while True:  # 2090
            t.at(20, 0, 79).p("BETAALD BEDRAG VERSCHILT VAN SALDO : " + wnum(round(v, 10)) + " " + P1_S)
            t.at(21, 0, 79)
            k01 = t.getal("JUIST=0 / ONJUIST=1 / KORTING=BEDRAG : ", 14, leeg=self.k01)
            if not isinstance(k01, (int, float)):
                continue
            self.k01 = k01
            if not (k01 == 0 or k01 == v):
                self.lev_bewaar()
                return True
            if k01 == 0:
                self.v = 0
                return self.boeken(b, 0)
            if self.k02 != 0 and abs(abs(k01) - abs(self.k02)) > .01:
                continue
            if self.s01 == 0:
                v, b = round(self.f16 - b, 10), self.f16
            else:
                v, b = round(-(self.t3 + b), 10), -self.t3
            self.v = v
            return self.boeken(b, v)

    def nakijken(self, b2):
        """NAKIJKEN BETAALDE BEDRAG IN ANDERE MUNT - NIEUWE STRUCTUUR (6870), eerste deel."""
        self.e9 = .02 if self.e4 == 1 else 1
        if self.s01 == 0:
            if abs(b2[1] - self.f6) <= self.e9:
                if self.b3 == self.fi3[10] or self.b3 + self.v == self.fi3[10]:
                    b2[1] = self.f6
        elif abs(b2[1] + self.t4) <= self.e9:
            if abs(self.b3) == self.t3 or abs(self.b3 + self.v) == self.t3:
                b2[1] = -self.t4

    def boeken(self, b, v):
        """Boeken betaling (2390-2530)."""
        b2 = [None, b, v]
        if E1 != self.e3:
            b2 = [None, _conv(b, self.e3), _conv(v, self.e3)]
            self.nakijken(b2)
        self.s[6] = round(self.s[6] - b2[1], 10)
        self.cc[8] = 1
        self.lev_bewaar()
        self.ch(9, self.L, "lev")
        # BETAALD BOEKEN FACTUUR - NIEUWE STRUCTUUR (4580)
        if self.e4 != self.e3:
            b2 = [None, b, v]
            if E1 != self.e4:
                b2 = [None, _conv(b, self.e4), _conv(v, self.e4)]
                self.nakijken(b2)
        fi1, fi2 = list(self.fi1), list(self.fi2)
        fi1[4] = self.d7
        fi1[8] = int(fi1[8] // 10 ** 3) * 10 ** 3 + self.c * 100 + int(fi1[8]) % 10
        fi2[10] = round(fi2[10] - b2[1], 10)
        self.f06 = fi2[10]
        if self.e4 == 1:
            for u in range(1, 11):
                fi2[u] = round(fi2[u] * 100)
        velden = list(self.fi_velden)
        velden[self.l6] = pack(fi1[1:15], 6) + pack(fi2[1:15], 9, True)
        schrijf_da("D22", self.l2, velden, f"INFABETY factuur {self.n00}")
        self.ch(8, self.l2, "fact")
        return self.dagboek(b)

    def lijn(self, x2, x3, x4, x5):
        """OPHALEN (3550) + WEGSCHRIJVEN LIJN FIN DAGBOEK (3620), W(3)+1 en W wegschrijven."""
        w = self.w
        l7 = int(w[3]) % 1000 // 10 + self.b4
        l9 = int(w[3]) % 10
        velden, _ = open_platter("D18").waarden(l7)
        velden = list(velden)
        x = [None, w[3], x2, x3, x4, x5 * 100 if D9 == 1 else x5, D9]
        velden[l9] = pack(x[1:7], 7, True)
        schrijf_da("D18", l7, velden, f"INFABETY {self.b_naam} lijn {int(w[3])}")
        self.ch(8, l7, "fin")
        w[3] += 1
        self.bewaar_w()

    def bewaar_w(self):
        schrijf_dc("D18", self.b_naam, [float(x) for x in self.w[1:41]], f"INFABETY {self.b_naam}")

    def dagboek(self, b):
        """Boeken financieel dagboek (2550-3530)."""
        n00, c = self.n00, self.c
        b2, v01 = self.b3, self.v
        if n00 != 0:
            x4 = {9: 41, 1: 42, 3: 43, 2: 44, 7: 45, 8: 79}.get(c, 64)
        else:
            x4 = {9: 66, 1: 67, 3: 68, 2: 69, 7: 70}.get(c, 78)
        self.lijn(n00, self.d7, x4, b2)
        if self.k01 != 0:
            self.lijn(n00, self.d7, 64, v01)
        v, k02 = self.v, self.k02
        if k02 != 0 and v != 0:
            return True
        if k02 == 0 and v == 0:
            return True
        if v != 0 and k02 == 0:
            v = -v
        else:
            if v == 0 and k02 != 0 and self.s01 == 0 and abs(self.f06) <= self.e9:
                v = k02
            if v == 0 and k02 != 0 and self.s01 == 1 and abs(self.f06 - self.t4) <= self.e9:
                v = -k02
            if v == 0:
                return True
        self.v = v
        self.onkosten26(b, v)
        return True

    def onkosten26(self, b, v):
        """Boeken onkostenrekening 26 (3130-3520)."""
        w = self.w
        l5 = 31026
        rw, _ = open_platter("D19").waarden(l5)
        rw = list(rw)
        k1 = float(rw[0])
        s1 = [None] + unpack(bytes(rw[5]), 9, True)[:6]
        p1 = [None] + unpack(bytes(rw[6]), 6)[:10]
        c1 = [None] + unpack(bytes(rw[7]), 2)[:8]
        e5 = int(unpack(bytes(rw[8])[45:48], 2)[1])
        if e5 == 1:
            for u in range(3, 7):
                s1[u] = s1[u] / 100
        if p1[3] != 0:
            p01 = int(p1[3])
            l2, l6 = p01 // 5 + 23000, p01 % 5
            dv, _ = open_platter("D18").waarden(l2)
            dv = list(dv)
            d = [None] + unpack(bytes(dv[l6]), 7, True)[:12]
            if d[7] != k1:
                raise RuntimeError("FOUT ONKOSTLIJN")
            d[8] = w[2]
            dv[l6] = pack(d[1:13], 7, True)
            schrijf_da("D18", l2, dv, f"INFABETY onkostlijn {p01}")
            self.ch(8, l2, "onk")
        b2 = [None, _conv(b, e5), _conv(v, e5)]
        s1[4] = s1[4] + b2[2]
        c1[8] = 1
        p1[3] = w[2]
        if p1[1] == 0:
            p1[1] = p1[2] = p1[3]
        if e5 == 1:
            for u in range(3, 7):
                s1[u] = s1[u] * 100
        rw[5] = pack(s1[1:7], 9, True)
        rw[6] = pack(p1[1:11], 6)
        rw[7] = pack(c1[1:9], 2)
        n3 = bytes(rw[3])
        rw[3] = n3[:29] + b"z" + n3[30:]
        schrijf_da("D19", l5, rw, "INFABETY onkostrekening 26")
        self.ch(9, l5, "rek26")
        v01 = v
        p01 = int(w[2])
        l2, l6 = p01 // 5 + 23000, p01 % 5
        dv, _ = open_platter("D18").waarden(l2)
        dv = list(dv)
        d = [None] + [0] * 12
        d[1], d[2], d[3], d[4] = w[2], self.d1, int(self.K), v01
        d[7] = d[8] = int(k1)
        d[9] = D9
        if D9 == 1:
            for u in (4, 6, 10, 11):
                d[u] = d[u] * 100
        dv[l6] = pack(d[1:13], 7, True)
        schrijf_da("D18", l2, dv, f"INFABETY onkostlijn {p01}")
        self.ch(8, l2, "onk")
        w[2] += 1
        self.bewaar_w()

    def run(self, d):
        t = self.t
        if not (int(self.w[1]) % 100 == self.d1 % 100 and self.w[5] > 0):
            druk_return(t, "Fout in jaartal datum (STOP)", 20, 0)
            return
        self.b01 = 0
        while self.een():
            pass
        t.cls()
        t.p("MENU ----------------- 0 MENU")
        t.at(1, 0).p("BOEKHOUDING -----------1  LEVFICHE/ONKFICHE/FINBOEK")
        t.at(2, 0).p("INBR BET ONK NOTA ---- 2  BETONKY")
        t.at(3, 0).p("INBR BET UITG FAKT ----3  UITFCBT0")
        while True:
            t.at(6, 0).p(wnum(1))
            q = t.getal("PROGRAMMANR? ", 2, leeg=1)
            if isinstance(q, (int, float)):
                break
        naam = {1: "LEVFICH", 2: "BETONKY", 3: "UITFCBT0"}.get(int(q))
        if naam:
            from ..menu import _taak
            f = _taak(naam)
            if f is None:
                druk_return(t, f"{naam} IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
                return
            f(t, d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Infabety(t, d1).run(d)
