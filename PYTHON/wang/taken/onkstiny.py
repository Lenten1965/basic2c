"""
BH 26 - INBRENGEN VAN ONKOSTEN EURO (ONKSTINY, D52, "- ALAIN - 'ONKSTINY' - NR. 26 - D52 - MENU.BHE").

Jobs zoals global5:
  1 = onkosten inbrengen: per onkostencode C (1-250, rekening D19 sector C+31000, K = C+21000) een
      onkostennota Z(2) (D18 sector 23000+INT(Z(2)/5), O$(MOD(Z(2),5)+1) -> O(12) +#######): datum,
      bedrag (deels niet aftrekbaar: P(10)), eventueel meteen betaald (betaaldatum, bedrag, betaalcode).
      De nota wordt achteraan de ketting van de rekening gehangen (O(8) van de vorige nota P(3)), de
      rekening krijgt S(4)/S(5)/S(6) en P(1)/P(2)/P(3); in het financieel dagboek (FINBKA0/1) komt een lijn
      code 72 en bij betaling een tweede lijn (46/47/48/49/50/74/73). Z(2)+1 en Z(3)+1.
  2 = nieuwe onkostenrekening creëren (boekhoudnr + tekst in N$(1)), 999 = lijst van de rekeningen
      (en AANKGRPN bijwerken zoals global5).
  3 = onkostenrekening vrijmaken.
  4 = controlelijst van de onkostenrekeningen (de lijnen per rekening, 6 kolommen).
Alles in de werkkopie; het bezet zetten van het dagboek (Z(39)) en van de rekeningen wordt niet nagebootst.
Afdrukken gaan zoals overal naar een PDF.
"""
from ..gemeen import lever_af, pu, fin_betaalcd, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .uitreks5 import Druk, change, datum_ok

D9 = 1
E1 = 1
E_S = "EURO"
O_EURO = (4, 6, 10, 11)
P3480 = "##### !##### !-###,###.##!"


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


class Rek:
    """Onkostenrekening D19 sector L: K, N$(6)30, C$8, T$48."""

    def __init__(self, nr_l):
        self.L = nr_l
        w, _ = open_platter("D19").waarden(nr_l)
        self.w = list(w)
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.S = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.P = [None] + unpack(bytes(w[6]), 6)[:10]
        self.C = [None] + unpack(bytes(w[7]), 2)[:8]
        self.T2 = [None] + unpack(bytes(w[8])[45:48], 2)[:3]
        self.e3 = int(self.T2[2])
        if self.e3 == 1:
            for u in range(2, 7):
                self.S[u] = self.S[u] / 100

    def bewaar(self, reden):
        s = list(self.S)
        if self.e3 == 1:
            for u in range(2, 7):
                s[u] = s[u] * 100
        w = list(self.w)
        w[0] = float(self.K)
        n1 = self.N[1].encode("latin-1", "replace")
        w[1] = n1
        n3 = bytes(w[3])
        w[3] = n3[:29] + b"z" + n3[30:]
        w[5] = pack(s[1:7], 9, True)
        w[6] = pack(self.P[1:11], 6)
        w[7] = pack(self.C[1:9], 2)
        schrijf_da("D19", self.L, w, reden)


class Onkstiny:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.h0 = self.h1 = self.h2 = self.h3 = 0
        self.b4 = 0
        self.w = 1

    def inp(self, prompt, lengte=12, voorstel=None, getal=True):
        """PRINT ...: INPUT X op de lopende regel, daarna een nieuwe regel."""
        t = self.t
        while True:
            r, k = t.r, t.k
            v = t.getal(prompt, lengte, leeg=voorstel) if getal else t.invoer(prompt, lengte)
            t.p("\n")
            if not getal or isinstance(v, (int, float)):
                return v
            t.at(r, k)

    # ------------------------------------------------------------------ job 1
    def dagboek_open(self):
        self.b_naam, self.b4 = ("FINBKA0", 24900) if self.d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.z = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        return int(self.z[1]) % 100 == self.d1 % 100 and self.z[5] > 0

    def lijn(self, x3, x4, x5):
        """OPHALEN (2210) + WEGSCHRIJVEN LIJN FINC. DAGB (2280)."""
        z = self.z
        l7 = int(z[3]) % 1000 // 10 + self.b4
        l9 = int(z[3]) % 10
        velden, _ = open_platter("D18").waarden(l7)
        velden = list(velden)
        x = [None] + unpack(bytes(velden[l9]), 7, True)[:6]
        x[1], x[2], x[6] = z[3], z[2], D9
        z[3] += 1
        x[3], x[4], x[5] = x3, x4, x5
        if D9 == 1:
            x[5] = x[5] * 100
        velden[l9] = pack(x[1:7], 7, True)
        schrijf_da("D18", l7, velden, f"ONKSTINY {self.b_naam} lijn {int(x[1])}")
        if self.h3 != l7:
            change(8, l7, "ONKSTINY")
            self.h3 = l7

    def inbrengen(self):
        t = self.t
        if not self.dagboek_open():
            t.at(21, 0, 80)
            t.invoer("fout in jaartal datum (STOP) DRUK RETURN : ", 1)
            return False
        c = 0
        while True:  # 940
            t.cls()
            t.pl("INBRENGEN ONKOSTENNOTA - ALAIN - ONKOSTENNOTA NR : " + wnum(self.z[2]))
            while True:  # 950
                while True:
                    t.p(wnum(c).ljust(10))
                    c = self.inp("CODE ONKOSTEN (3 cijf / 0=EINDE) : ", 4, c)
                    if c <= 250:
                        break
                c = int(c)
                if c == 0:
                    return True
                rek = Rek(c + 31000)
                if rek.N[1][:1] == "." and rek.N[1][8:9] == ".":
                    t.p("\n")
                    self.inp("ONKOST NIET GECREERD (DRUK RETURN) :", 1, getal=False)
                    break
                if self.nota(c, rek):
                    break

    def nota(self, c, rek):
        """1020-1980: geeft True na een boeking (terug naar 940), False = terug naar de code (950)."""
        t = self.t
        o = [None] + [0] * 12
        o4 = o0 = o6 = b3 = t3 = 0
        k = rek.K
        t.at(2, 0).p(wnum(k))
        t.at(2, 10).pl(rek.N[1])
        a0 = rek.P[10] / 100
        if a0 != 0:
            t.p(wnum(a0) + " % NIET AFTREKBARE GOEDEREN -- ")
            a0 = self.inp("VOLL AFTREKB=0/GEDEELTE AFTREKB=RET? ", 4, a0)
        if k == 21173:
            t.p("\n")
            t.pl("INGEB. ONKOSTEN WORDEN ALS BETAALD AFGEBOEKT !!!")
        lbl = "1060"
        while True:
            if lbl == "1060":
                t.p(wnum(o[2]).ljust(10))
                o[2] = int(self.inp("DATUM ONK.NOTA : ", 7, o[2]))
                if o[2] == 0:
                    return False
                if not datum_ok(o[2]):
                    continue
                lbl = "1120"
            elif lbl == "1120":
                o4 = self.inp("BEDRAG (" + E_S + ") ONK.NOTA-BTW INBEGR-(KN=NEG) : ", 14, o4)
                if o4 == 0:
                    lbl = "1060"
                    continue
                o1 = o4
                if k == 21173:
                    o6, o[5], o0, b3 = 0, 0, 0, 0
                    break
                if a0 != 0:
                    o0 = wround(a0 * o4 / 100, 2)
                    o4 = round(o4 - o0, 10)
                    t.pl("AFTREKBAAR: " + wnum(o4) + E_S + "  NIET AFTREKBAAR: " + wnum(o0) + E_S)
                    if self.inp("OK=RET/0=HERINGAVE? ", 2, 1) == 0:
                        continue
                lbl = "1240"
            elif lbl == "1240":
                t.p(wnum(o[5]).ljust(10))
                o[5] = int(self.inp("BETAALDATUM (FOUT=99) : ", 7, o[5]))
                if o[5] == 99:
                    lbl = "1120"
                    continue
                if o[5] != 0 and not datum_ok(o[5]):
                    continue
                o6 = o1
                if o[5] == 0:
                    break
                while True:
                    b3 = o1
                    b3 = self.inp(wnum(b3) + " " + E_S + "  BETAALD BEDRAG : ", 14, b3)
                    if abs(b3) <= abs(o1):
                        break
                o6 = round(o1 - b3, 10)
                t.pl("SALDO : " + wnum(o6) + " " + E_S)
                t.pl("2=FORTIS  4=PRIV  8=TRANSF  9=KAS")
                t.p("\n")
                while True:
                    t.p(fin_betaalcd(t3).ljust(16))
                    t3 = self.inp("BETAALCODE (99=FOUT) : ", 3, t3)
                    if t3 == 99 or not (t3 > 9 or t3 in (1, 0, 5, 6, 7)):
                        break
                if t3 == 99:
                    continue
                break
        self.boeken(c, rek, o, o4, o6, o0, o1, b3, int(t3))
        return True

    def boeken(self, c, rek, o, o4, o6, o0, o1, b3, t3):
        """Voor boeking (1370-1980)."""
        z = self.z
        o2 = [None, o4, o6, o0, o1, b3]
        o[1], o[3], o[4], o[6] = z[2], 0, o2[1], o2[2]
        o[7] = c + 21000
        o[8] = o[7]
        o[9] = t3 * 100 + D9
        o[10], o[11] = o2[3], o2[4]
        nr = int(z[2])
        l2, l4 = nr // 5 + 23000, nr % 5
        velden, _ = open_platter("D18").waarden(l2)
        velden = list(velden)
        oo = list(o)
        if D9 == 1:
            for u in O_EURO:
                oo[u] = oo[u] * 100
        velden[l4] = pack(oo[1:13], 7, True)
        schrijf_da("D18", l2, velden, f"ONKSTINY nota {nr}")
        if self.h0 != l2:
            change(8, l2, "ONKSTINY")
            self.h0 = l2
        if rek.P[3] != 0:  # bijboeken vorige nota
            p3 = int(rek.P[3])
            l2, l4 = p3 // 5 + 23000, p3 % 5
            velden, _ = open_platter("D18").waarden(l2)
            velden = list(velden)
            o01 = [None] + unpack(bytes(velden[l4]), 7, True)[:12]
            o01[8] = z[2]
            velden[l4] = pack(o01[1:13], 7, True)
            schrijf_da("D18", l2, velden, f"ONKSTINY nota {p3} ketting")
            if self.h1 != l2:
                change(8, l2, "ONKSTINY")
                self.h1 = l2
        o1_ = [None, o4, o0, o6]
        if E1 != rek.e3:
            for v in range(1, 4):
                o1_[v] = wround(o1_[v] * 40.3399, 0) if rek.e3 == 0 else wround(o1_[v] / 40.3399, 2)
        rek.S[4] += o1_[1]
        rek.S[5] += o1_[2]
        rek.S[6] += o1_[3]
        rek.C[8] = 1
        rek.P[3] = z[2]
        if rek.P[1] == 0:
            rek.P[1] = rek.P[3]
        if rek.P[2] == 0:
            rek.P[2] = rek.P[3]
        rek.bewaar(f"ONKSTINY rekening {int(rek.K)}")
        if self.h2 != rek.L:
            change(9, rek.L, "ONKSTINY")
            self.h2 = rek.L
        self.lijn(self.d1, 72, o2[4])
        if o[5] != 0:
            code = {9: 46, 1: 47, 3: 48, 2: 49, 7: 50, 8: 74}.get(t3, 73)
            self.lijn(o[5], code, o2[5])
        z[2] += 1
        schrijf_dc("D18", self.b_naam, [float(x) for x in z[1:41]], f"ONKSTINY {self.b_naam}")

    # ------------------------------------------------------------------ job 2 en 3
    def teksten(self):
        """IN BRENGEN VAN TEKSTEN (2360)."""
        t = self.t
        t.cls()
        while True:  # 2440
            t.at(4, 0, 79)
            w = t.getal(wnum(self.w) + "  NR INBRENGEN(max 270)/999=UITPRINTEN/0=EINDE/-1=ANDERE PRINTER : ", 4,
                        leeg=self.w)
            if not isinstance(w, (int, float)):
                continue
            self.w = w = int(w)
            if w == 0:
                return
            if w < 0:
                self.w = 0
                t.cls()
                continue
            if w == 999:
                self.lijst()
                t.cls()
                continue
            if not (410 < w < 420) and w > 270:
                continue
            self.tekst_ingeven(w)

    def tekst_ingeven(self, w):
        """2510-2580."""
        t = self.t
        rek = Rek(w + 31000)
        b1 = rek.N[1][:7]
        n = rek.N[1][8:30]
        t.at(5, 0, 80)
        b1 = _s(t.invoer("BOEKHOUDNR? ", 7, b1.rstrip()) or " ", 7)
        t.p("\n")
        if b1[:1] != ".":
            t.at(6, 0, 80)
            n = _s(t.invoer("TEKST? ", 22, n.rstrip()) or " ", 22)
            t.p("\n")
            rek.N[1] = b1 + rek.N[1][7] + n
        rek.K = float(w + 21000)
        rek.bewaar(f"ONKSTINY tekst {w}")
        if self.h2 != rek.L:
            change(9, rek.L, "ONKSTINY")
            self.h2 = rek.L
        self.w = w + 1

    def lijst(self):
        """UITPRINTEN GEBRUIKTE ONKOSTEN NR (2610)."""
        a9 = [bytes(x) for x in dc("D18", "AANKGRPN")]
        p0, ps = [None], [None]
        a = 0
        for i in range(1, 271):
            rek = Rek(i + 31000)
            n1 = rek.N[1]
            self.t.at(22, 0, 20).p(wnum(rek.K))
            if n1[:1] == "." and a == 1:
                continue
            if n1[:1] == ".":
                a = 1
            p0.append(i)
            ps.append(n1)
            if n1[:1] != ".":
                a = 0
                a9[i - 1] = _s(n1[8:30], 50).encode("latin-1", "replace")
        p2 = len(p0)
        p1 = min(int(p2 / 3 + .7), 64)
        while len(p0) <= 3 * p1:
            p0.append(0)
            ps.append(" " * 30)
        d = Druk()
        for i in range(1, p1 + 1):
            d.tab(3).t(wnum(p0[i])).tab(8).t(ps[i][:7]).tab(17).t(ps[i][8:30]).tab(43).t(wnum(p0[i + p1]))
            d.tab(49).t(ps[i + p1][:7]).tab(58).t(ps[i + p1][8:30])
            d.nl()
        d.hx("\f")
        for i in range(1, p1 + 1):
            d.tab(3).t(wnum(p0[i + 2 * p1])).tab(8).t(ps[i + 2 * p1][:7]).tab(17).t(ps[i + 2 * p1][8:30])
            d.nl()
        d.hx("\f")
        lever_af(self.t, d.wang().rapport("onkstiny_lijst", formulier=0, kopies=1), 4)
        schrijf_dc("D18", "AANKGRPN", a9, "ONKSTINY AANKGRPN")

    def vrijmaken(self):
        """ONKOST VRIJMAKEN (3050)."""
        t = self.t
        t8 = 0
        t.cls()
        while True:
            w = self.inp(wnum(self.w) + "NR VRIJ TE MAKEN (max 270 / 0=EINDE) : ", 4, self.w)
            self.w = w = int(w)
            if w == 0:
                return
            if w == 999:
                self.lijst()
                return self.teksten()
            if 410 < w < 420:
                self.tekst_ingeven(w)
                return self.teksten()
            if w > 270:
                return self.teksten()
            rek = Rek(w + 31000)
            z = rek.N[3][29]
            if z == "z":
                if t8 == 0:
                    t.at(20, 10)
                    t.invoer("DEZE ONKOST IS NIET BEZET (DRUK RETURN) : ", 1)
                    t.cls()
                    continue
            else:
                t8 = 0
                if z != "b":
                    try:
                        t8 = unpack(z.encode("latin-1"), 2)[0]
                    except (IndexError, ValueError):
                        t8 = 0
            t.pl(wnum(rek.K).ljust(16) + rek.N[1])
            t.p("\n")
            t.p("ONKOST BEZET DR TERM : " + wnum(t8))
            t.at(20, 10)
            y = t.invoer("MAG DEZE ONKOST VRIJGEMAAKT WORDEN (JA=RETURN / NEE=0) : ", 2) or "1"
            if y == "1":
                rek.bewaar(f"ONKSTINY vrijmaken {w}")
                t.cls()

    # ------------------------------------------------------------------ job 4
    def controlelijst(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("CONTROLE LIJST ONKOSTEN REKENINGEN")
        while True:
            t.at(10, 10).p(wnum(1))
            t.at(10, 15, 64)
            w1 = t.getal("GEEF BEGINNR (0=EINDE / -1=ANDERE PRINTER) : ", 4, leeg=1)
            if not isinstance(w1, (int, float)):
                continue
            if w1 == 0:
                return
            if w1 < 0 or w1 > 270:
                continue
            while True:
                t.at(11, 10).p(wnum(270))
                t.at(11, 15)
                w2 = t.getal("GEEF EINDNR : ", 4, leeg=270)
                if isinstance(w2, (int, float)) and (w2 == 0 or w1 <= w2 <= 270):
                    break
            if w2 == 0:
                continue
            break
        d = Druk()
        for i in range(int(w1), int(w2) + 1):
            rek = Rek(i + 31000)
            p3 = int(rek.P[1])
            if p3 == 0:
                continue
            k = rek.K
            d.t("ONKOSTEN REKENING : ").komma().t(wnum(k)).komma().t(rek.N[1])
            d.nl()
            d.hx("\n")
            d.t("CUMUL LOPEND JR : " + wnum(rek.S[4])).komma().t("CUMUL VORIG JR : " + wnum(rek.S[3]))
            d.nl()
            d.nl()
            for _ in range(6):
                d.t(pu(P3480, "ONK LNNR", "DOK NR", "BEDRAG"))
            d.nl()
            og = []
            while True:
                l2, l4 = p3 // 5 + 23000, p3 % 5
                velden, _ = open_platter("D18").waarden(l2)
                o = [None] + unpack(bytes(velden[l4]), 7, True)[:12]
                if rek.e3 == 1:
                    for u in O_EURO:
                        o[u] = o[u] / 100
                og.append((o[1], o[3], o[4]))
                if len(og) > 1800:
                    t.at(21, 0, 80)
                    t.invoer("te veel geg (STOP) DRUK RETURN : ", 1)
                    return
                p3 = int(o[8])
                if p3 == 0 or p3 == int(k):
                    break
            og += [(0, 0, 0)] * (1800 - len(og))
            og01 = 0
            for i0 in range(1, 6):
                for i1 in range(1, 61):
                    og02 = 0
                    for i2 in range(1, 7):
                        e = og[(i0 - 1) * 360 + (i2 - 1) * 60 + i1 - 1]
                        if e != (0, 0, 0):
                            d.t(pu(P3480, *e))
                            og01 += 1
                            og02 = 1
                    if og02:
                        d.nl()
                if og01 % 360 == 0:
                    d.hx("\f")
            if og01 != 1800:
                d.hx("\f")
        if not d.leeg():
            lever_af(t, d.wang().rapport("onkstiny_controle", formulier=0, kopies=1, liggend=True), 4)

    # ------------------------------------------------------------------ menu
    def run(self):
        t = self.t
        while True:
            t.cls()
            t.at(2, 10).p("ONKOSTEN Y2K - ALAIN")
            for r, s in ((10, "1 = ONKOSTEN INBRENGEN"), (11, "2 = NIEUWE ONKOST. REK CREEREN"),
                         (12, "3 = ONKOST REKENING VRIJMAKEN"), (13, "4 = CONTROLELIJST ONKOST. REK"),
                         (15, "0 = EINDE")):
                t.at(r, 10).p(s)
            t.at(18, 10)
            y0 = t.getal("WELKE JOB : ", 2, leeg=0)
            if not isinstance(y0, (int, float)):
                continue
            if y0 == 0:
                return
            if y0 == 2:
                self.teksten()
            elif y0 == 3:
                self.vrijmaken()
            elif y0 == 4:
                self.controlelijst()
            elif y0 == 1:
                self.inbrengen()
                return


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Onkstiny(t, d1).run()
