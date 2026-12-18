"""
BH 36 - INBRENGEN BETALINGEN UITGAANDE FAKTUREN EURO (UITFCBT0, D52, "- ALAIN - 'UITFCBT0' - NR. 36").

Zoals global5 (S00=1, nieuwe structuur): per uitgaande factuur (D23 sector 10000+INT(F/4),
FU$(MOD(F,4)+1): FU1(10) ###### + FU2(6) +#########) de betaling ingeven (betaalcode 9 = kas, 2 = Fortis):
  * de factuur: FU1(4) betaaldatum, FU1(8) betaalcode, FU2(6) saldo - bedrag (CHANGE 23);
  * de klant (D19 sector F7+10000): S(6) - bedrag, C(8)=1, C(2)=0 tenzij er nog een vervallen factuur is
    (ketting vanaf P(2), 30/60/90 dagen volgens C(3));
  * lijnen in het financieel dagboek (FINBKA0/1): code 31..35/76 (voorschot 56..60/77), gesplitst per
    99.999,99; bij discount een onkostenlijn op rekening 200 (D19 31200) en een lijn code 63.
Factuur 0 = voorschot, een negatief nummer = annulatie van een betaling.
Faithful zoals global5: "K<bedrag>" geeft -bedrag (B01 wordt in dit programma nooit gevuld), en bij een
voorschot wordt F1(4) van de vorige factuur voorgesteld. Het bezet zetten van het dagboek (B(39)) en van de
klant wordt niet nagebootst.
"""
from ..gemeen import druk_return, pu, fin_betaalcd, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .uitreks5 import change, dagnr, datum_ok

E0 = 40.3399
E1 = 1
E2 = 2
D9 = 1
P_S = "€-#,###,###.##"
P1_S = "€  "
C3 = ["      ", "Klant best opdr", "Reserve", "Eigen fakturatie(huurders)", "Reserve", "Reserve",
      "Dossier bij advocaat", "Adres verkeerd", "Klant bestaat niet meer", "Klant failliet", "Geen korting",
      "Betaling norm 30 dagen", "Betaling 60 dagen", "Betaling 90 dagen", "   ", "   ",
      "Alleen lev mits cont betaling", "Nooit leveren(moeilijk)", "Weigert vorige fact te betalen",
      "Afbetalingsplan"]
C13 = ["  ", "2% cont", "3% cont", "4% cont", "  "]


def _e2b(v):
    return wround(v * E0, 0)


def _b2e(v):
    return wround(v / E0, 2)


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _btw():
    v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
    return [None] + v[:50] + [0.0] * (50 - len(v[:50]))


def _bedrag_tekst(b):
    """NUMERIEK NAAR STRING (4340)."""
    if abs(b) >= 10 ** 7:
        return "0"
    s = f"{abs(b):010.2f}".lstrip("0")
    return "-" + s if b < 0 else s


def _dmj(d):
    s = f"{int(d):06d}"[-6:]
    return f"{s[:2]}-{s[2:4]}-{s[4:6]}"


class Uitfcbt0:
    NAAM = "UITFCBT0"
    C3 = C3

    def __init__(self, t, d1):
        self.t, self.d1, self.d2 = t, d1, d1
        self.p2 = dagnr(d1)
        self.b9t = _btw()
        self.b_naam, self.b4 = ("FINBKA0", 24900) if d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.b = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        self.c = 9
        self.hkl = self.sb0 = 0
        self.f1 = [None, 0, 0, 0, 0]
        self.h = {}

    def ch(self, n5, sector, sleutel):
        if self.h.get(sleutel) != sector:
            change(n5, sector, self.NAAM)
            self.h[sleutel] = sector

    # ------------------------------------------------------------------ bestanden
    def lees_fact(self, f):
        """LEZEN UITG. FACT - NIEUWE STRUCTUUR (8480)."""
        l2, l6 = f // 4 + 10000, f % 4
        w, _ = open_platter("D23").waarden(l2)
        b = bytes(w[l6])
        fu1 = [None] + unpack(b[:30], 6)[:10]
        fu2 = [None] + unpack(b[30:60], 9, True)[:6]
        e4 = int(fu1[9]) % 10
        if e4 == 1:
            for u in (1, 2, 3, 6):
                fu2[u] = fu2[u] / 100
        return l2, l6, list(w), fu1, fu2, e4

    def factuur(self, fn):
        """OPHALEN UITG. FACT - NIEUWE STRUCTUUR (8570). False = F2(1)=0."""
        self.l2, self.l6, self.fu_velden, fu1, fu2, self.e4 = self.lees_fact(fn)
        self.fu1, self.fu2 = fu1, fu2
        self.f6, self.f7, self.f8 = fu2[6], fu1[5], fu1[6]
        self.f01, self.f02, self.f05 = fu1[1], fu1[2], fu1[4]
        c8 = int(fu1[8])
        self.c2 = [None, c8 // 10 ** 5 % 10, c8 // 10 ** 4 % 10, c8 // 10 ** 3 % 10]
        self.b1 = c8 // 100 % 10
        self.f2 = [None, fu2[1], fu2[2], fu2[3], fu2[6]]
        f2 = int(fu1[2])
        f2 = f2 // 100 * 10 ** 4 + (2000 if f2 % 100 < 80 else 1900) + f2 % 100
        d8 = f2 % 10 ** 4 * 100 + int(round(f2 / 10 ** 6 % 1 * 100, 6))
        self.b9 = 2 if d8 < 199601 else 1
        return self.f2[1] != 0

    def klant(self):
        self.L = int(self.f7) + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.kw = list(w)
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.N[3] = self.N[3][:29] + " "
        if self.hkl == 0 or self.hkl != int(self.K):
            self.hkl, self.sb0 = int(self.K), 0
            self.t.at(1, 20, 59)
        self.s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.p = [None] + unpack(bytes(w[6]), 6)[:10]
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        self.e3 = int(unpack(bytes(w[8])[45:48], 2)[1])
        if self.e3 == 1:
            for u in range(3, 7):
                self.s[u] = self.s[u] / 100
        s2 = list(self.s)
        if self.e3 != E1:
            for v in range(3, 7):
                s2[v] = _b2e(s2[v])
        self.s2 = s2

    def klant_bewaar(self):
        w = list(self.kw)
        s = list(self.s)
        if self.e3 == 1:
            for u in range(3, 7):
                s[u] = round(s[u] * 100)
        n3 = bytes(w[3])
        w[3] = n3[:29] + b"z" + n3[30:]
        w[5] = pack(s[1:7], 9, True)
        w[7] = pack(self.cc[1:9], 2)
        schrijf_da("D19", self.L, w, f"{self.NAAM} klant {int(self.K)}")

    def bedragen(self):
        """1570-1650."""
        for i in (1, 2, 3):
            if self.c2[i] == 0:
                self.c2[i] = 9
        f1 = list(self.f2)
        if E1 != self.e4:
            for v in range(1, 5):
                f1[v] = _b2e(f1[v]) if self.e4 == 0 else _e2b(f1[v])
        bt, b9 = self.b9t, self.b9
        x = [wround(f1[i] * bt[(b9 - 1) * 10 + self.c2[i]], E2) for i in (1, 2, 3)]
        self.t3 = round(f1[1] + f1[2] + f1[3], 10)
        self.b0 = round(sum(x), 10)
        self.t1 = round(self.t3 + self.b0, 10)
        if E1 == self.e4:
            self.t5 = self.t1
        else:
            e6 = 0 if E2 == 2 else 2
            b6 = sum(wround(self.f2[i] * bt[(b9 - 1) * 10 + self.c2[i]], e6) for i in (1, 2, 3))
            self.t5 = self.f2[1] + self.f2[2] + self.f2[3] + b6
        if self.t5 == self.f2[4]:
            f1[4] = self.t1
        self.f1 = f1

    # ------------------------------------------------------------------ scherm
    def toon(self):
        t = self.t
        t.at(4, 48).p("BTWNR        :")
        t.at(5, 48).p("OMZ. HUID. JR:")
        t.at(6, 48).p("CUMUL BTW    :")
        t.at(7, 48).p("SALDO        :")
        t.at(9, 1).p("FACTNR. : ")
        t.at(9, 40).p("FACT. DAT. : ")
        for i in (1, 2, 3):
            t.at(10 + i, 1).p("GOEDEREN " + wnum(i) + " : ")
            t.at(10 + i, 33).p("CODE " + wnum(i) + " : ")
        t.at(11, 50).p("TOTAAL EXCL : ")
        t.at(12, 50).p("BTW         : ")
        t.at(13, 50).p("TOTAAL INCL : ")
        t.at(15, 1).p("BETAALDATUM : ")
        t.at(15, 30).p("BETAAL CD: ")
        t.at(15, 50).p("SALDO       : ")
        s_ = "BE" + pu("#,###,###,###", int(self.cc[6] // 10) * 10 ** 9 + self.s[1])
        t.at(4, 0).p(wnum(self.K))
        t.at(4, 16).p(self.N[1])
        t.at(4, 63).p(s_)
        t.at(5, 16).p(self.N[2])
        t.at(5, 63).p(pu(P_S, self.s2[4]))
        t.at(6, 16).p(self.N[3][:29])
        t.at(6, 63).p(pu(P_S, self.s2[5]))
        t.at(7, 16).p(self.N[4])
        t.at(7, 63).p(pu(P_S, self.s2[6]))
        c3 = int(self.cc[3])
        if c3 != 0:
            if c3 > 20:
                z1 = c3 // 10 - 1
                z = c3 - z1 * 10 + 1
            else:
                z, z1 = c3 + 1, 1
        else:
            z = z1 = 1
        if z <= 0:
            z = 1
        if z1 <= 0:
            z1 = 1
        t.at(8, 16).p(self.C3[z - 1] if z <= 20 else "")
        if z1 > 1:
            t.p("(" + (C13[z1 - 1] if z1 <= 5 else "") + ")")
        self.c03 = max(z - 1, 0)
        t.at(9, 0).box(7, 79)
        t.at(9, 11).p(wnum(self.f01))
        t.at(9, 53).p(_dmj(self.f02))
        for i in (1, 2, 3):
            t.at(10 + i, 16).p(pu(P_S, self.f1[i]))
            t.at(10 + i, 44).p(wnum(self.c2[i]))
        t.at(11, 64).p(pu(P_S, self.t3))
        t.at(12, 64).p(pu(P_S, self.b0))
        t.at(13, 64).p(pu(P_S, self.t1))
        t.at(15, 15).p(_dmj(self.f05))
        t.at(15, 41).p(fin_betaalcd(self.b1))
        t.at(15, 64).p(pu(P_S, self.f1[4]))
        t.at(16, 0)

    def codes(self):
        t = self.t
        t.at(17, 60).box(4, 19)
        t.at(17, 60, 19).p(" 9 = KAS")
        t.at(18, 60, 19).p(" 2 = FORTIS")
        t.at(19, 60, 19)
        t.at(20, 60, 19).p(" 0 = EINDE")

    def wis_codes(self):
        t = self.t
        t.dozen = [b for b in t.dozen if b[:2] != (17, 60)]
        t.vuil = True
        t.at(17, 60, 19)
        t.at(18, 60, 19)
        t.at(20, 60, 19)

    def masker_info(self):
        """MASKER BETALING INFO (3920)."""
        t = self.t
        x = t.bewaar_scherm()
        t.at(16, 39).box(8, 40)
        t.at(16, 39, 40)
        t.at(16, 41).p("BETALINGSINFO")
        t.at(17, 39, 40)
        for ln in range(1, 7):
            t.at(17 + ln, 39, 40)
        t.at(18, 41).p("Kxxxx = BEDRAG KORTING")
        t.at(19, 41).p("%x    = PERCENTAGE KORTING")
        t.at(20, 41).p("xxxxx = BETAALD BEDRAG")
        t.at(22, 41).p("BIJ CREDITNOTA NEGATIEF BEDRAG")
        t.at(23, 41).p("BIJ SCHRAPPEN BETALING, TEKEN OMKEREN")
        return x

    # ------------------------------------------------------------------ verloop
    def een(self):
        """1150-3690. False = E (einde)."""
        t = self.t
        t.cls()
        t.p("INBRENGEN BETALINGEN UITG FACT Y2K - ALAIN - (KN BEDR. NEGATIEF INBRENGEN)")
        self.j = self.s0 = self.v = 0
        fn_s = "E"
        while True:
            if self.hkl != 0 and self.sb0 != 0:
                t.at(1, 20, 59).p("KL:" + wnum(self.hkl) + " TOTAAL REEDS BETAALD:" + wnum(round(self.sb0, 10)))
            t.at(2, 0, 79).p(fn_s)
            t.p("  FAKTUURNR(0=VOORSCHOT / <0=BETALING SCHRAPPEN / E=END) : ")
            s = t.invoer(None, 16)
            if s != "":
                fn_s = s
            if fn_s == "ESC" or ord(fn_s[0]) > 57:
                return False
            try:
                fn = int(float(fn_s))
            except ValueError:
                return True
            if fn == 0:
                break
            if fn > 99999:
                continue
            if fn < 0:
                fn, self.s0 = -fn, 1
            if not self.factuur(fn):
                continue
            break
        self.fn = fn
        if fn != 0:
            self.klant()
            self.bedragen()
            self.toon()
            if self.s0:
                if self.f05 == 0:
                    t.invoer("FACTUUR HEEFT NOG GEEN BETALING - DRUK RETURN : ", 1)
                    self.klant_bewaar()
                    return True
            elif self.f05 != 0:
                if self.f2[4] == 0:
                    t.invoer("FACTUUR VOLLEDIG BETAALD - DRUK RETURN : ", 1)
                    self.klant_bewaar()
                    return True
                t.pl("Er is reeds een betaling op deze faktuur")
                while True:
                    j = t.getal("JUIST=RETURN,ONJUIST=1? ", 2, leeg=0)
                    if isinstance(j, (int, float)):
                        break
                if j != 0:
                    self.klant_bewaar()
                    return True
        return self.betaling()

    def betaling(self):
        """2000-2590."""
        t, fn = self.t, self.fn
        while True:  # 2000
            self.codes()
            while True:
                t.at(17, 0, 50).p(fin_betaalcd(self.c))
                t.at(17, 12)
                c = t.getal("Betaalcode : ", 2, leeg=self.c)
                if isinstance(c, (int, float)):
                    break
            self.c = c = int(c)
            if c == 0 and fn == 0:
                return True
            if c == 0:
                self.klant_bewaar()
                return True
            if c not in (2, 9):
                continue
            self.wis_codes()
            d09 = self.d2
            while True:
                t.at(18, 0, 50).p(wnum(d09))
                t.at(18, 12)
                d = t.getal("Betaaldatum: ", 7, leeg=d09)
                if not isinstance(d, (int, float)):
                    d09 = self.d2
                    continue
                d09 = int(d)
                if d09 == 0 or datum_ok(d09):
                    break
                d09 = 0
            if d09 == 0:
                continue
            self.d2 = d09
            r = self.bedrag()
            if r is None:
                continue
            return r

    def bedrag(self):
        """2170-2590: None = terug naar 2000."""
        t = self.t
        f1 = self.f1
        b = -(self.t1 - f1[4]) if self.fn != 0 and self.s0 == 1 else f1[4]
        b0 = _bedrag_tekst(b)
        while True:  # 2200
            x = self.masker_info()
            t.at(19, 0, 40).p(b0 + " " + P1_S)
            t.at(19, 12)
            s = t.invoer("BETAALD BEDRAG: ", 14)
            if s == "":
                s = b0
            b0 = s
            if s == "0":
                t.herstel_scherm(x)
                return None
            if s[:1] in ("K", "k"):
                try:
                    b1 = float(s[1:])
                    b = round(0 - b1, 10)  # B=B01-B1, B01 = 0
                    b0 = _bedrag_tekst(b)
                except ValueError:
                    pass
                continue
            if s[:1] == "%":
                try:
                    b1 = float(s[1:])
                    b = wround(self.t3 * (1 - b1 / 100), 2) + self.b0
                    b0 = _bedrag_tekst(b)
                except ValueError:
                    pass
                continue
            try:
                b = float(s)
            except ValueError:
                continue
            if b == 0:
                t.herstel_scherm(x)
                return None
            if self.s0 and (b > 0) - (b < 0) == (self.t1 > 0) - (self.t1 < 0):
                t.herstel_scherm(x)
                b = -(self.t1 - f1[4]) if self.fn != 0 else f1[4]
                b0 = _bedrag_tekst(b)
                continue
            break
        self.b3 = b
        if self.fn == 0:
            return self.dagboek()
        v = round(-(self.t1 + b) if self.s0 else f1[4] - b, 10)
        if v != 0:
            while True:  # 2490
                t.at(19, 0, 79).pl("BETAALD BEDRAG :" + wnum(b))
                t.pl("Verschil met betaling:" + wnum(v))
                while True:
                    j = t.getal("FOUT=0/GEDEELT BET=1/DISCONT=BEDR : ", 14, leeg=self.j)
                    if isinstance(j, (int, float)):
                        break
                self.j = j
                if j == 0:
                    self.klant_bewaar()
                    return True
                if j == 1:
                    v = 0
                    break
                if j != v:
                    continue
                if self.s0:
                    v, b = round(-(self.t1 + b), 10), -self.t1
                else:
                    v, b = round(f1[4] - b, 10), f1[4]
                break
        self.v = v
        return self.boeken(b)

    def boeken(self, b):
        """Voor boeking betaling (2590-2820)."""
        b2 = b
        if self.e4 != E1:
            b2 = _b2e(b) if self.e4 == 1 else _e2b(b)
        fu1, fu2 = list(self.fu1), list(self.fu2)
        fu1[4] = self.d2
        fu1[8] = int(fu1[8] // 10 ** 3) * 10 ** 3 + int(fu1[8]) % 100 + self.c * 100
        fu2[6] = round(fu2[6] - b2, 10)
        if self.e4 == 1:
            for u in (1, 2, 3, 6):
                fu2[u] = round(fu2[u] * 100)
        velden = list(self.fu_velden)
        velden[self.l6] = pack(fu1[1:11], 6) + pack(fu2[1:7], 9, True)
        schrijf_da("D23", self.l2, velden, f"{self.NAAM} factuur {self.fn}")
        self.ch(23, self.l2, "fact")
        if self.e3 != self.e4:
            b2 = b if self.e3 == E1 else (_e2b(b) if self.e3 == 0 else _b2e(b))
        self.s[6] = round(self.s[6] - b2, 10)
        self.sb0 += self.b3
        s9 = self.vervallen()
        if self.cc[8] == 0:
            self.cc[8] = 1
        if self.s0 == 0 and s9 != 1:
            self.cc[2] = 0
        self.klant_bewaar()
        self.ch(9, self.L, "klant")
        return self.dagboek()

    def vervallen(self):
        """OPZOEKEN VERVALLEN FACTUREN (8850/9000)."""
        s9 = 0
        if abs(self.s[6]) < .1:
            return s9
        f = int(self.p[2])
        for _ in range(100000):
            _, _, _, fu1, fu2, _ = self.lees_fact(f)
            f6, f8 = fu2[6], int(fu1[6])
            if abs(f6) >= .1:
                v03 = self.p2 - dagnr(int(fu1[2])) + 1
                d03 = 60 if self.c03 == 12 else 90 if self.c03 == 13 else 30
                if v03 >= d03 + 30:
                    s9 = 2 if (s9 == 0 or s9 == 2) and f6 < 0 else 1
                if s9 == 1:
                    break
            if f8 == 0:
                break
            f = f8
        return s9

    def lijn(self, x4, x5):
        """OPHALEN NIEUWE LIJN (3720) + WEGSCHR. LIJN FIN. DB (3800)."""
        bb = self.b
        l7 = int(bb[3]) % 1000 // 10 + self.b4
        l9 = int(bb[3]) % 10
        velden, _ = open_platter("D18").waarden(l7)
        velden = list(velden)
        d = [None, bb[3], self.fn, self.d2, x4, x5, D9]
        bb[3] += 1
        if D9 == 1:
            d[5] = round(d[5] * 100)
        velden[l9] = pack(d[1:7], 7, True)
        schrijf_da("D18", l7, velden, f"{self.NAAM} {self.b_naam} lijn {int(d[1])}")
        self.ch(8, l7, "fin")
        schrijf_dc("D18", self.b_naam, [float(x) for x in bb[1:41]], f"{self.NAAM} {self.b_naam}")

    def dagboek(self):
        """Boeken financieel dagbk (2840-3690)."""
        c, fn = self.c, self.fn
        mb2 = self.b3
        while True:
            if abs(mb2) > 99999.99:
                mb0 = (1 if mb2 > 0 else -1) * 99999.99
                mb1 = round(mb2 - mb0, 10)
            else:
                mb0, mb1 = mb2, 0
            if c == 0:
                x4 = 63
            elif fn == 0:
                x4 = {9: 56, 1: 57, 3: 58, 2: 59, 7: 60}.get(c, 77)
            else:
                x4 = {9: 31, 1: 32, 3: 33, 2: 34, 7: 35}.get(c, 76)
            self.lijn(x4, mb0)
            if mb1 == 0:
                break
            mb2 = mb1
        if self.v != 0:
            self.discount()
        return True

    def discount(self):
        """Boeken onkostenlijn en onkostenrekening Discount 200 (3180-3680)."""
        bb, v = self.b, self.v
        v5 = v
        n = int(bb[2])
        l2, l4 = n // 5 + 23000, n % 5
        ov, _ = open_platter("D18").waarden(l2)
        ov = list(ov)
        o = [None, bb[2], self.d2, self.fn, v5, self.d2, 0, 21200, 21200, self.c * 100 + D9, 0, 0, 0]
        if D9 == 1:
            for u in (4, 6, 10, 11):
                o[u] = round(o[u] * 100)
        ov[l4] = pack(o[1:13], 7, True)
        schrijf_da("D18", l2, ov, f"{self.NAAM} onkostlijn {n}")
        self.ch(8, l2, "onk")
        l5 = 31200
        rw, _ = open_platter("D19").waarden(l5)
        rw = list(rw)
        s1 = [None] + unpack(bytes(rw[5]), 9, True)[:6]
        p1 = [None] + unpack(bytes(rw[6]), 6)[:10]
        c1 = [None] + unpack(bytes(rw[7]), 2)[:8]
        e5 = int(unpack(bytes(rw[8])[45:48], 2)[1])
        if e5 == 1:
            for u in range(3, 7):
                s1[u] = s1[u] / 100
        if p1[3] != 0:
            p = int(p1[3])
            l2_, l4_ = p // 5 + 23000, p % 5
            pv, _ = open_platter("D18").waarden(l2_)
            pv = list(pv)
            po = [None] + unpack(bytes(pv[l4_]), 7, True)[:12]
            po[8] = bb[2]
            pv[l4_] = pack(po[1:13], 7, True)
            schrijf_da("D18", l2_, pv, f"{self.NAAM} onkostlijn {p}")
            self.ch(8, l2_, "onk2")
        v3 = v if e5 == E1 else _e2b(v)
        s1[4] = round(s1[4] + v3, 10)
        if c1[8] == 0:
            c1[8] = 1
        p1[3] = bb[2]
        if p1[1] == 0:
            p1[1] = p1[3]
        if p1[2] == 0:
            p1[2] = p1[3]
        if e5 == 1:
            for u in range(3, 7):
                s1[u] = round(s1[u] * 100)
        rw[5] = pack(s1[1:7], 9, True)
        rw[6] = pack(p1[1:11], 6)
        rw[7] = pack(c1[1:9], 2)
        n3 = bytes(rw[3])
        rw[3] = n3[:29] + b"z" + n3[30:]
        schrijf_da("D19", l5, rw, f"{self.NAAM} onkostrekening 200")
        self.ch(9, l5, "rek")
        bb[2] += 1
        self.lijn(63, v5)

    def run(self, d):
        t = self.t
        if not (int(self.b[1]) % 100 == self.d1 % 100 and self.b[5] > 0):
            druk_return(t, "Fout in jaartal datum (STOP)", 20, 0)
            return
        while self.een():
            pass
        t.cls()
        t.pl("MENU-------------------------- 0 MENU")
        t.pl("BOEKHOUDING (printer aan) ---- 1  UITG. FACTBOEK/FINBOEK")
        t.pl("O.G.M. (NEWFLOP4) ------------ 2")
        t.pl("FINANCIELE VERRICHTING ------  3  FINVER")
        t.pl("")
        while True:
            t.at(5, 0).p(wnum(1))
            q = t.getal("NUMMER VAN PROGRAMMA? ", 2, leeg=1)
            if isinstance(q, (int, float)):
                break
        naam = {1: "FINDBK", 2: "NEWFLOP5", 3: "FINVERE"}.get(int(q))
        if naam:
            from ..menu import _taak
            f = _taak(naam)
            if f is None:
                druk_return(t, f"{naam} IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
                return
            f(t, d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Uitfcbt0(t, d1).run(d)
