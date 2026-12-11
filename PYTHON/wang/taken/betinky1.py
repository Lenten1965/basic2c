"""
BH 22 - BETALINGEN UITVOEREN INK FACT EURO (BETINKY1, D52, "- ALAIN - BETINKY1 - NR 22").

Zoals global5 (S0=1 nieuwe structuur, NEW=1 PAYNEW, Y03=3 betalen met overzichtslijst):
  * bankcode 2 (BNP Fortis), per leverancier (20000-20999) de openstaande facturen vanaf P(2) aflopen
    (max 5), met korting contant (C(4) % binnen de 10 dagen, of een bedrag / x.xx%);
  * IBAN/BIC uit LEVBANK, anders een Belgisch IBAN vragen (BIC via BANKEN);
  * per overschrijving: een lijn op de overzichtslijst (PDF) en een record in PAYNEW (D18), dat BETBRFY1
    later omzet naar het XML-bestand voor de bank;
  * boekingen: leverancier S(6) - totaal, facturen betaald (FI2(10)=0, FI1(4), betaalcode), lijn 44 in het
    financieel dagboek (X(2) = leveranciersnr), korting lijn 64, verschil met de geboekte korting op de
    onkostenrekening 26.
Alles in de werkkopie; het bezet zetten van dagboek, PAYNEW en leverancier wordt niet nagebootst.
"""
import re

from ..gemeen import druk_return, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .uitreks5 import Druk, change, datum_ok

E1 = 1
E2 = 2
D9 = 1
E_S = "EURO"
P1_S = "E-###,###.##"


def _b1_s():
    """B1$() (regel 0460 van BETINKY1): de eigen rekeningnummers, gelezen uit de lokale global5-bron
    (SRC/D52/BETINKY1.TXT) zodat ze niet in de code staan."""
    import os
    b1 = {1: " " * 14, 3: " " * 14, 7: " " * 14}
    pad = os.path.join(os.path.dirname(__file__), "..", "..", "..", "SRC", "D52", "BETINKY1.TXT")
    try:
        with open(pad, encoding="latin-1") as f:
            for r in f:
                if r.startswith("0460 "):
                    for k, v in re.findall(r'B1\$\((\d)\)="([^"]*)"', r):
                        b1[int(k)] = v
    except OSError:
        pass
    return b1


B1_S = _b1_s()
Z_S = [None, "lev bestaat niet meer", "leverancier failliet", "korting niet gekend", "bet normaal 30 dagen",
       " % contante betaling", "NOOIT KORTING", "BETALING 30 DAGEN"]
I8000 = "% ###### ! #################### ! #,###,###.## !"[2:]
I8010 = "%        ! ######### ! ######### ! ######### ! ######### ! ######### ! ######### !"[2:]
I8020 = "%        ! ######### !  ##,##,## !  ##,##,## !  ##,##,## !  ##,##,## !  ##,##,## !"[2:]
I8030 = "%        ! ######### ! ##,###.## ! ##,###.## ! ##,###.## ! ##,###.## ! ##,###.## !"[2:]


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _b(s, n):
    return _s(s, n).encode("latin-1", "replace")


def _conv4(f4):
    """DATUM CONVERSIE (10080): ddmmjj -> ddmmjjjj."""
    f4 = int(f4)
    return f4 // 100 * 10 ** 4 + (2000 if f4 % 100 < 80 else 1900) + f4 % 100


def _dagen(d2):
    return d2 // 10 ** 6 + d2 // 10 ** 4 % 100 * 30 + d2 % 10 ** 4 * 365


def test_rek(t4):
    """TEST OP BANKREKNR (6720): (R4, T4$)."""
    from .levinwi import iban_be, zonder_spaties
    n = t4.rstrip(" ")
    if len(n) == 14:
        try:
            d6, d7, d8 = int(n[:3]), int(n[4:11]), int(n[12:14])
        except ValueError:
            return 1, t4
        d5 = (d6 * 10 ** 7 + d7) % 97 or 97
        if d5 != d8:
            return 1, t4
        return 0, zonder_spaties(iban_be(n))
    if len(n) != 16 or n[:2] != "BE":
        return 1, t4
    try:
        bn1, bn3 = int(n[14:16]), int(n[2:4])
    except ValueError:
        return 1, t4
    bn2 = 98 - (bn1 * 10 ** 8 + bn1 * 10 ** 6 + 111400) % 97
    return (0 if bn2 == bn3 else 1), t4


class Betinky1:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.o0 = _dagen(_conv4(d1))
        self.b_naam, self.b4 = ("FINBKA0", 24900) if d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.w = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        self.lb = list(dc("D18", "LEVBANK"))
        w = list(dc("D18", "BANKEN"))
        self.banken = [(_s(w[i], 10), _s(w[i + 1], 70), _s(w[i + 2], 2)) for i in range(0, len(w) - 2, 3)]
        self.pay_b = open_platter("D18").catalogus()["PAYNEW"][0]
        self.h = {}
        self.c = 2
        self.s1 = 0
        self.e4 = None
        self.t4 = " " * 34
        self.k5 = 0
        self.p3 = 0
        self.druk = Druk()
        self.l02 = 4

    def ch(self, n5, sector, sleutel):
        if self.h.get(sleutel) != sector:
            change(n5, sector, "BETINKY1")
            self.h[sleutel] = sector

    # ------------------------------------------------------------------ PAYNEW
    def pay(self, y):
        w, _ = open_platter("D18").waarden(self.pay_b + y)
        return list(w)

    def pay_c0(self, y):
        return unpack(bytes(self.pay(y)[7]), 4)[:2]

    def vrije_plaats(self, y01, y02):
        """OPZOEKEN VRIJE PLAATS IN PAYNEW FILE (11670): (Y01, Y00)."""
        t = self.t
        while True:
            y01 += 1
            if y01 > 200:
                if y02 == 1:
                    t.at(21, 0)
                    t.invoer("PAY-BESTAND IS VOL - VOLGENDE BETALING WORDT NIET GESTOCKEERD (DRUK RETURN) : ", 1)
                    return y01, 2
                y01, y02 = 0, 1
                continue
            if self.pay_c0(y01)[1] == 0:
                return y01, 0

    def pay_teller(self, y01):
        """WEGSCHRIJVEN TELLER / VRIJMAKEN PAYNEW FILE (11530/11600): C0(1)=0, C0(2)=Y01."""
        w = self.pay(0)
        w[7] = pack([0, y01], 4)
        schrijf_da("D18", self.pay_b, w, "BETINKY1 PAYNEW teller")

    def pay_open(self):
        """OPENEN PAYNEW FILE (11200): Y00."""
        t = self.t
        y01 = self.pay_c0(0)[1] or 1
        if y01 <= 190:
            y01 = max(y01 - 1, 0)
            y01, y00 = self.vrije_plaats(y01, 0)
        else:
            y01, y00 = self.vrije_plaats(1, 1)
            if y00 != 2 and y01 > 190:
                t.at(21, 0)
                t.invoer("PAY-BESTAND BIJNA VOL (NOG MAX 10 BETALINGEN / DRUK RETURN) : ", 1)
        self.y01 = y01
        return y00

    def pay_aanvullen(self):
        """AANVULLEN PAYNEW FILE (11020)."""
        b0 = list("FACTNR.".ljust(89))
        b0[47:55] = "DISCONTO"
        for y in range(1, 6):
            b0[8 + (y - 1) * 7:15 + (y - 1) * 7] = pu("#######", self.z[y])
            b0[56 + (y - 1) * 6:62 + (y - 1) * 6] = pu("###.##", self.hh[y])
        w = self.pay(self.y01)
        w[0:3] = [_b(self.n1, 30), _b(self.n2, 30), _b(self.n3, 30)]
        w[3] = _b(self.iban0, 34)
        w[4] = _b(self.bic0, 11)
        w[5] = pack([0, 0, 0, round(self.f06 * 100)], 8)
        w[6] = "".join(b0).encode("latin-1", "replace")
        w[7] = pack([0, 11], 4)
        schrijf_da("D18", self.pay_b + self.y01, w, f"BETINKY1 PAYNEW {self.y01}")
        y01, y00 = self.vrije_plaats(self.y01, self.y01)
        self.y01 = y01
        if y00 != 2:
            self.pay_teller(y01)

    # ------------------------------------------------------------------ leverancier
    def lev_lees(self, k03):
        self.L = k03 + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.lw = list(w)
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.N[3] = self.N[3][:29] + " "
        self.k00 = int(self.K)

    def lev_bewaar(self):
        w = list(self.lw)
        n3 = bytes(w[3])
        w[3] = n3[:29] + b"z" + n3[30:]
        schrijf_da("D19", self.L, w, f"BETINKY1 lev {int(self.K)}")

    # ------------------------------------------------------------------ facturen
    def factuur(self, p2, f1, f2=0):
        """OPHALEN FACTUUR - NIEUWE STRUCTUUR (5710): F0."""
        t = self.t
        self.l2, self.l6 = p2 // 2 + 10000, p2 % 2
        w, _ = open_platter("D22").waarden(self.l2)
        self.fi_velden = list(w)
        b = bytes(w[self.l6])
        fi1 = [None] + unpack(b[:42], 6)[:14]
        fi2 = [None] + unpack(b[42:112], 9, True)[:14]
        self.fi1, self.fi2 = fi1, fi2
        if not (fi1[1] == p2 and fi1[5] == self.k03):
            t.at(7, 0, 79)
            t.invoer("FACT BEHOORT NIET TOT DE GEKOZEN LEVERANCIER (DRUK RETURN) : ", 1)
            t.at(7, 0, 79)
            return 1
        if fi2[10] == 0:
            if f1 == 1:
                self.p3 = fi1[6]
                return 1
            t.at(7, 0, 79)
            t.invoer("FACT NR" + wnum(self.f02) + "IS REEDS BETAALD (DRUK RETURN) : ", 1)
            t.at(7, 0, 79)
            return 1
        e4 = int(fi1[8]) % 10
        if self.s == 0:
            self.e4, self.s = e4, 1
        elif self.e4 != e4:
            t.at(7, 0, 79)
            t.invoer("BETALINGEN IN VERSCHILLENDE MUNTEN NIET MOGELIJK (DRUK RETURN) : ", 1)
            t.at(7, 0, 79)
            return 1
        if self.e4 == 1:
            for u in range(1, 11):
                fi2[u] = fi2[u] / 100
        self.fi3 = list(fi2)
        if E1 != self.e4:
            self.fi3 = [None] + [wround(x / 40.3399, 2) for x in fi2[1:]]
        if f2 == 1:
            return 0
        self.f02 = fi1[1]
        self.p3 = fi1[6]
        return 0

    def masker(self):
        t, m0 = self.t, 8
        t.at(m0, 40, 39).box(7, 39)
        for i, s in enumerate(("VOLGNR BETALING : ", "FACTNR LEV.: ", "FACTDATUM  : ", "ONS FACTNR : ", "SALDO : ",
                               "GEBOEKTE KORTING  : ", "BEREKENDE KORTING : ")):
            t.at(m0 + i, 40, 39)
            t.at(m0 + i, 42).p(s)

    def toon_fact(self):
        t, m0 = self.t, 8
        t.at(m0, 60).p(wnum(self.j))
        t.at(m0 + 1, 55).p(wnum(self.fi2[13]))
        t.at(m0 + 2, 55).p(wnum(self.fi1[2]))
        t.at(m0 + 3, 55).p(wnum(self.f02))
        t.at(m0 + 4, 50).p(pu(P1_S, self.fi3[10]))

    def bereken(self):
        """BEREKEN FACTUURBEDRAG - NIEUWE STRUCTUUR (5950)."""
        fi1, fi3 = self.fi1, self.fi3
        c1, c2, c3 = int(fi1[9] // 1000), int(fi1[9]) % 1000, int(fi1[10] // 1000)
        k2 = 0
        if c1 == 26:
            k2 = fi3[4]
        if c2 == 26:
            k2 = fi3[5]
        if c3 == 26:
            k2 = fi3[6]
        k8 = 0
        if c1 == 162:
            k8 = fi3[4]
        if c2 == 162:
            k8 = fi3[5]
        if c3 == 162:
            k8 = fi3[6]
        self.k2 = k2
        self.t6 = round(fi3[1] + fi3[2] + fi3[3] - k8, 10)
        self.f6 = fi3[10]
        self.d2 = _conv4(fi1[2])

    def korting(self):
        """2380-2880: K001."""
        t = self.t
        if self.o0 - _dagen(self.d2) < 11:
            c4 = self.cc[4]
            k001 = wround(self.t6 * c4 / 100, E2) if c4 < 10 else 0
            if k001 < self.k2:
                k001 = self.k2
        else:
            k001 = 0
        lbl, n_s = 2560, " "
        while True:
            if lbl == 2560:
                n_s = " "
                self.toon_fact()
                t.at(13, 65).p(pu(P1_S, self.k2))
                t.at(14, 65).p(pu(P1_S, k001))
            lbl = 2560
            t.at(8, 0)
            r = t.invoer("GEEF KORTING (0.xx%) : ", 10)
            if r != "":
                n_s = r
            if n_s.strip() != "":
                p0, s_ = 0, n_s
                if "%" in s_:
                    p0, s_ = 1, s_[:s_.index("%")]
                try:
                    n00 = float(s_)
                except ValueError:
                    continue
                if n00 == 0:
                    k001 = 0
                elif p0 == 0:
                    k001 = n00
                else:
                    if n00 < 0 or n00 > .05:
                        continue
                    k001 = wround(self.t6 * n00, E2) if self.k2 == 0 else wround((self.t6 + self.k2) * n00, E2)
            if self.k2 != 0 and k001 != 0 and self.k2 != k001:
                n_s = (f"{self.k2:.2f}".lstrip("0") if self.k2 >= 0 else "-" + f"{-self.k2:.2f}".lstrip("0"))
                lbl = 2590
                continue
            return k001

    # ------------------------------------------------------------------ verloop
    def lev(self):
        """1680-4120 voor een leverancier. False = einde (K03=0)."""
        t = self.t
        t.cls()
        t.at(0, 0).p("BEDRAG REEDS BETAALD: " + pu(P1_S, self.t5))
        t.at(0, 40).p("BANKCD : " + wnum(self.c))
        t.at(0, 60).p(B1_S.get(self.c, ""))
        while True:
            t.at(2, 0, 79)
            k03 = t.getal("LEVERANCIER NR(0=EINDE) : ", 6, leeg=0)
            if not isinstance(k03, (int, float)):
                continue
            k03 = int(k03)
            if k03 == 0:
                return False
            if 20000 <= k03 <= 20999:
                break
        self.k03 = k03
        self.lev_lees(k03)
        w = self.lw
        s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        if s[6] == 0:
            return self.geen_fact()
        p = [None] + unpack(bytes(w[6]), 6)[:10]
        if p[2] == 0:
            return self.geen_fact()
        self.e3 = int(unpack(bytes(w[8])[45:48], 2)[1])
        if self.e3 == 1:
            for u in range(3, 7):
                s[u] = s[u] / 100
        self.s_ = s
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        c4 = int(self.cc[4])
        z = {0: 3, 99: 2, 98: 1, 97: 6, 96: 7}.get(c4, 5)
        t.at(4, 0).p("LEVNR. :" + wnum(int(self.K)) + "  NAAM : " + self.N[1])
        t.at(5, 20).kleur("rood")
        if c4 == 0 or 96 <= c4 <= 99:
            t.p("   " + Z_S[z])
        else:
            t.p("   " + wnum(c4) + Z_S[z] + " binnen de 10 dagen")
        t.kleur(None)
        while True:
            t.at(6, 0)
            y08 = t.getal("LEV OK = RETURN / EINDE = 0 : ", 2, leeg=1)
            if isinstance(y08, (int, float)):
                break
        if y08 != 1:
            self.lev_bewaar()
            return True
        # 1890
        self.tt = self.k4 = self.k10 = self.f06 = 0
        self.s = 0
        self.a01 = self.j = 1
        self.n1, self.n2, self.n3 = self.N[1][:25], self.N[2][:25], self.N[3][:25]
        self.fcnr = [None, 0, 0, 0, 0, 0]
        self.z = [None, 0, 0, 0, 0, 0]
        self.y = [None, 0, 0, 0, 0, 0]
        self.hh = [None, 0, 0, 0, 0, 0]
        tel = self.k00 - 20000
        t01 = _s(self.lb[1000 + tel], 34)
        self.iban0, self.bic0 = t01, _s(self.lb[2000 + tel], 11)
        if t01 == _s("BE54000000000097", 34) or t01[:1] in (".", " "):
            if not self.vraag_iban():
                self.lev_bewaar()
                return True
        return self.facturen(p[2])

    def geen_fact(self):
        self.t.invoer("LEVERANCIER HEEFT GEEN ONBETAALDE FACT (DRUK RETURN) : ", 1)
        self.lev_bewaar()
        return True

    def vraag_iban(self):
        """1950-2030."""
        t = self.t
        while True:
            t.at(7, 0, 80)
            s = t.invoer("GEEF BELGISCH IBANNR (BExxx..) BIJ DEZE LEVERACIER (0=EINDE): ", 16, self.t4[:16].rstrip())
            self.t4 = _s(s, 16) + self.t4[16:]
            if self.t4.rstrip() == "0":
                return False
            self.t4 = self.t4.upper()
            if self.t4[:2] != "BE":
                continue
            r4, t4 = test_rek(self.t4)
            if r4 == 1:
                t.at(21, 1).p("REKENINGNR. ONJUIST")
                continue
            t.at(21, 1, 20)
            self.t4 = _s(t4, 34)
            try:
                bn0 = int(self.t4[4:7])
                bic = self.banken[bn0][0] if 0 <= bn0 < len(self.banken) else " " * 10
            except ValueError:
                bic = " " * 10
            if bic.rstrip() in ("VRIJ", "NAV", "nav", "NAP"):
                t.at(21, 1).p("BIC ONJUIST")
                continue
            bic = bic.replace(" ", "")
            self.iban0, self.bic0 = self.t4, _s(bic, 11)
            t.at(21, 1, 20)
            t.at(7, 0, 80)
            return True

    def facturen(self, p2):
        """2090-2980 en 3000-4120."""
        t = self.t
        self.f02 = 0
        while True:  # 2100
            f0 = self.factuur(p2, 1)
            if f0 == 0:
                self.masker()
                self.toon_fact()
                while True:  # 2130
                    v = "GEEF FACTNR (OK=RETURN / EINDE=0) : " + wnum(self.f02)
                    t.at(6, 0, 79).p(v.ljust((len(v) // 16 + 1) * 16))
                    f02 = t.getal("", 7, leeg=self.f02)
                    if not isinstance(f02, (int, float)):
                        continue
                    self.f02 = f02 = int(f02)
                    if self.a01 == 1 and f02 == 0:
                        self.lev_bewaar()
                        return True
                    if f02 == 0:
                        return self.afsluiten()
                    if any(f02 == self.fcnr[a] for a in range(1, self.a01)):
                        t.at(7, 0, 79)
                        t.invoer("FACTUUR: " + wnum(f02) + " werd reeds ingebracht om te betalen (Druk RETURN): ", 1)
                        t.at(7, 0, 79)
                        continue
                    if f02 != p2:
                        p2 = f02
                        if self.factuur(p2, 0) != 0:
                            continue
                    break
                self.bereken()
                k001 = self.korting()
                self.k4 += self.k2
                self.tt += self.f6
                if k001 != 0:
                    self.hh[self.j] = k001
                    self.k10 += k001
                    self.f6 = round(self.f6 - k001, 10)
                if self.j == 1:
                    self.m1 = 15
                    t.at(15, 0, 79).box(7, 79)
                    for k, s in ((2, "BETALING"), (12, "FACTNR LEV."), (25, "FACTDATUM"), (35, "ONS FACTNR"),
                                 (46, "KORTING"), (59, "BETAALD BEDRAG")):
                        t.at(15, k).p(s)
                self.f06 = round(self.f06 + self.f6, 10)
                self.m1 += 1
                t.at(self.m1, 4).p(wnum(self.j))
                t.at(self.m1, 12).p(wnum(self.fi2[13]))
                t.at(self.m1, 25).p(wnum(self.fi1[2]))
                t.at(self.m1, 35).p(wnum(self.fi1[1]))
                t.at(self.m1, 46).p(pu(P1_S, self.hh[self.j]))
                t.at(self.m1, 59).p(pu(P1_S, self.f6))
                self.z[self.j], self.y[self.j] = self.fi2[13], self.fi1[2]
                self.fcnr[self.a01] = f02
                self.a01 += 1
                self.j += 1
                if self.j > 5:
                    return self.afsluiten()
            if self.p3 == 0:
                return self.afsluiten()
            p2 = int(self.p3)

    def afsluiten(self):
        """3000-4120."""
        t = self.t
        if self.f06 == 0:
            return self.geen_fact()
        self.m1 = getattr(self, "m1", 15) + 1
        t.at(self.m1, 4).p("TOTAAL")
        t.at(self.m1, 46).p(pu(P1_S, self.k10))
        t.at(self.m1, 59).p(pu(P1_S, self.f06))
        while True:
            t.at(10, 0)
            x9 = t.getal("BETALINGEN OK? (OK=1/FOUT=0): ", 2, leeg=2)
            if isinstance(x9, (int, float)) and x9 in (0, 1):
                break
        if x9 == 0:
            self.lev_bewaar()
            return True
        if self.f06 <= 0:
            t.invoer("BEDRAG IN OVERSCHR. KLEINER DAN 0 " + E_S + " (DRUK RETURN) : ", 1)
            self.lev_bewaar()
            return True
        self.t7 += 1
        self.t5 = round(self.t5 + self.f06, 10)
        self.overzicht()
        self.t9 = round(self.t9 + self.f06, 10)
        # leverancier
        s = list(self.s_)
        s[6] = round(s[6] - self.tt, 10)
        cc = list(self.cc)
        cc[8] = 1
        if self.e3 == 1:
            for u in range(3, 7):
                s[u] = round(s[u] * 100)
        self.lw[5] = pack(s[1:7], 9, True)
        self.lw[7] = pack(cc[1:9], 2)
        self.lev_bewaar()
        self.ch(9, self.L, "lev")
        # facturen
        for a in range(1, 6):
            if self.fcnr[a] == 0:
                break
            self.factuur(int(self.fcnr[a]), 0, f2=1)
            fi1, fi2 = list(self.fi1), list(self.fi2)
            fi2[10] = 0
            fi1[4] = self.d1
            fi1[8] = int(fi1[8] // 1000) * 1000 + self.c * 100 + int(fi1[8]) % 10
            if self.e4 == 1:
                for u in range(1, 11):
                    fi2[u] = round(fi2[u] * 100)
            velden = list(self.fi_velden)
            velden[self.l6] = pack(fi1[1:15], 6) + pack(fi2[1:15], 9, True)
            schrijf_da("D22", self.l2, velden, f"BETINKY1 factuur {int(self.fcnr[a])}")
            self.ch(8, self.l2, "fact")
        # financieel dagboek
        x4 = {9: 41, 1: 42, 3: 43, 2: 44}.get(self.c, 45)
        self.lijn(x4, self.f06)
        if self.k10 != 0:
            self.lijn(64, self.k10)
        k3 = round(self.k4 - self.k10, 10)
        if k3 != 0:
            self.onkosten26(k3)
        return True

    def lijn(self, x4, x5):
        w = self.w
        l7 = int(w[3]) % 1000 // 10 + self.b4
        l9 = int(w[3]) % 10
        velden, _ = open_platter("D18").waarden(l7)
        velden = list(velden)
        x = [None, w[3], int(self.K), self.d1, x4, round(x5 * 100) if D9 == 1 else x5, D9]
        velden[l9] = pack(x[1:7], 7, True)
        schrijf_da("D18", l7, velden, f"BETINKY1 {self.b_naam} lijn {int(w[3])}")
        self.ch(8, l7, "fin")
        w[3] += 1
        self.bewaar_w()

    def bewaar_w(self):
        schrijf_dc("D18", self.b_naam, [float(x) for x in self.w[1:41]], f"BETINKY1 {self.b_naam}")

    def onkosten26(self, k3):
        """Boeken onkostenrekening 26 (3750-4110)."""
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
            o = [None] + unpack(bytes(dv[l6]), 7, True)[:12]
            if o[7] != int(k1):
                raise RuntimeError("FOUT LINK ONKOST")
            o[8] = w[2]
            dv[l6] = pack(o[1:13], 7, True)
            schrijf_da("D18", l2, dv, f"BETINKY1 onkostlijn {p01}")
            self.ch(8, l2, "onk")
            self.k5 = k3  # 3920 (enkel als er al een lijn is, zoals global5)
        s1[4] = round(s1[4] + self.k5, 10)
        c1[8] = 1
        p1[3] = w[2]
        if p1[1] == 0:
            p1[1] = p1[2] = p1[3]
        if e5 == 1:
            for u in range(3, 7):
                s1[u] = round(s1[u] * 100)
        rw[5] = pack(s1[1:7], 9, True)
        rw[6] = pack(p1[1:11], 6)
        rw[7] = pack(c1[1:9], 2)
        n3 = bytes(rw[3])
        rw[3] = n3[:29] + b"z" + n3[30:]
        schrijf_da("D19", l5, rw, "BETINKY1 onkostrekening 26")
        self.ch(9, l5, "rek26")
        p01 = int(w[2])
        l2, l6 = p01 // 5 + 23000, p01 % 5
        dv, _ = open_platter("D18").waarden(l2)
        dv = list(dv)
        o = [None, w[2], self.d1, int(self.K), k3, 0, 0, int(k1), int(k1), D9, 0, 0, 0]
        if D9 == 1:
            for u in (4, 6, 10, 11):
                o[u] = round(o[u] * 100)
        dv[l6] = pack(o[1:13], 7, True)
        schrijf_da("D18", l2, dv, f"BETINKY1 onkostlijn {p01}")
        self.ch(8, l2, "onk")
        w[2] += 1
        self.bewaar_w()

    # ------------------------------------------------------------------ overzichtslijst
    def overzicht(self):
        """PRINTEN OVERZICHT BETALINGEN (7900) + AANVULLEN PAYNEW FILE."""
        d = self.druk
        if self.s1 == 0:
            self.s1 = 1
            self.l02 = 4
            d.p("OVERZICHT BETALINGEN OP DATUM : " + wnum(self.d1))
            d.hx("\n\n")
            d.p(pu(I8000, "LEV.NR", "NAAM", "BEDRAG"))
        d.p(pu(I8000, int(self.K), self.N[1][:20], self.f06))
        d.p(pu(I8010, "FCNRS", *self.z[1:6]))
        d.p(pu(I8020, "FCDATA", *self.y[1:6]))
        d.p(pu(I8030, "DISCONTO", *self.hh[1:6]))
        self.l02 += 4
        if self.l02 >= 56:
            d.hx("\f")
            self.l02 = 4
            d.hx("\n\n")
        self.pay_aanvullen()

    def afsluiten_lijst(self):
        """AFSLUITEN OVERZICHTSLIJST (7640)."""
        if self.t9 == 0:
            return
        d = self.druk
        d.hx("\n")
        d.p(pu(I8000, " ", "TOTAAL", self.t9))
        d.hx("\f")
        lever_af(self.t, d.wang().rapport("betinky1_overzicht", formulier=0, kopies=1), 4)
        self.druk = Druk()

    def run(self, d):
        t = self.t
        if self.pay_open() == 2:
            return self.menu(d)
        if not (int(self.w[1]) % 100 == self.d1 % 100 and self.w[5] > 0):
            t.at(20, 0, 79)
            t.invoer("Fout in jaartal datum " + wnum(self.d1) + " (DRUK RETURN): ", 1)
            self.pay_teller(self.y01)
            return
        t.cls()
        t.at(0, 0).p("BETALEN INKOM. FACTUREN MET XML OVERSCHRIJVING(Max 5 per LEV) via PAY-FILE")
        t.at(4, 0).p("BETALINGEN WORDEN GEBOEKT PER LEVERANCIER")
        self.t5 = 0
        while True:  # 1610
            t.cls()
            while True:
                t.p(wnum(self.c).ljust(16))
                c = t.getal("ONZE BANKCODE (2=BNP FORTIS / 0=EINDE) : ", 2, leeg=self.c)
                if isinstance(c, (int, float)):
                    break
                t.cls()
            self.c = c = int(c)
            if c == 0:
                break
            if c != 2:
                continue
            t.p("\n" + B1_S[c])
            self.t5 = self.t7 = self.t9 = 0
            while self.lev():
                pass
            self.afsluiten_lijst()
        self.pay_teller(self.y01)
        return self.menu(d)

    def menu(self, d):
        t = self.t
        t.cls()
        t.pl("MENU ---------------- 0")
        t.pl("BOEKHOUDING --------- 1   LEVFICHE/LEVSTAAT/FINBOEK")
        t.pl("INBR BET FACT/ONK --- 2   INFABETY")
        while True:
            t.p(wnum(1).ljust(16))
            q = t.getal("PROGRAMMA NR? ", 2, leeg=1)
            if isinstance(q, (int, float)):
                break
        naam = {1: "LEVFICH", 2: "INFABETY"}.get(int(q))
        if naam:
            from ..menu import _taak
            f = _taak(naam)
            if f is None:
                druk_return(t, f"{naam} IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
                return
            f(t, d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Betinky1(t, d1).run(d)
