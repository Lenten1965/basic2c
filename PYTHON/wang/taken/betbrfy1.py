"""
BH 23 - BETALINGEN UITVOEREN EURO met brief (BETBRFY1, D52, "- ALAIN - BETBRFY1 - NR 23").

Zoals global5 (S0=1, NEW=1 PAYNEW, Y09=2 enkel via PAY-file):
  * bankcode 2 (BNP Fortis) of 8 (geen boeking); per leverancier de openstaande facturen vanaf P(2)
    (max 100 per brief), korting contant zoals BETINKY1, elke factuur apart bevestigen;
  * per leverancier een betalingsbrief (Y05=2 = brief; afdruk als PDF) met de facturen, disconto en totaal;
  * boekingen (niet bij code 8): facturen betaald (CHANGE 22), leverancier S(6) - totaal, lijn 44 (X(2) =
    leveranciersnr), korting lijn 64, verschil met de geboekte korting op onkostenrekening 26, en een
    PAYNEW-record "ZIE BETALING VAN dd,mm,jj" voor BETBRFY1 -> XML.
Afwijking van global5: het e-mailbestand in J:\\MAIL-OUT\\BETAALBRIEF (route via de e-mailprinter) wordt
niet aangemaakt; afdrukken gaat altijd naar PDF (Y05=2). Het bezet zetten wordt niet nagebootst.
"""
from ..gemeen import lever_af, pu, wnum
from ..platters import open_platter, schrijf_da
from ..prijzen import wround
from ..wangbestand import pack, unpack
from .betinky1 import B1_S, E2, P1_S, Z_S, Betinky1, _conv4, _dagen, _s, test_rek
from .uitreks5 import Druk

E_S = "EURO"
P3_S = "          ##### ! ####### ! ##,##,## ! -###,###.## !-###,###.## !-###,###.## !"
I3750 = " " * 49 + "######## ##,##,##"
L01 = "-" * 68
B1_23 = dict(B1_S)
B1_23.update({8: "GEEN BOEKING", 9: "KAS"})


class Betbrfy1(Betinky1):
    def __init__(self, t, d1):
        super().__init__(t, d1)
        self.c = 8
        self.y05 = 2

    # ------------------------------------------------------------------ factuur
    def factuur(self, p2, f1, f2=0):
        """OPHALEN FACTUUR GEG - NIEUWE STRUCTUUR (4910)."""
        t = self.t
        self.l2, self.l6 = p2 // 2 + 10000, p2 % 2
        w, _ = open_platter("D22").waarden(self.l2)
        self.fi_velden = list(w)
        b = bytes(w[self.l6])
        fi1 = [None] + unpack(b[:42], 6)[:14]
        fi2 = [None] + unpack(b[42:112], 9, True)[:14]
        self.fi1, self.fi2 = fi1, fi2

        def fout(tekst):
            t.at(7, 0, 79)
            t.invoer(tekst, 1)
            t.at(7, 0, 79)
            return 1
        if not (fi1[1] == p2 and fi1[5] == self.k03):
            return fout("FACT BEHOORT NIET TOT DE GEKOZEN LEVERANCIER OF FOUT IN LINK (DRUK RETURN) : ")
        if fi2[10] == 0:
            if f1 == 1:
                self.p3 = fi1[6]
                return 1
            return fout("FACT NR" + wnum(self.f02) + "IS REEDS BETAALD (DRUK RETURN) : ")
        e4 = int(fi1[8]) % 10
        if self.s == 0:
            self.e4, self.s = e4, 1
        elif self.e4 != e4:
            return fout("BETALINGEN IN VERSCHILLENDE MUNTEN NIET MOGELIJK (DRUK RETURN) : ")
        if self.e4 == 1:
            for u in range(1, 11):
                fi2[u] = fi2[u] / 100
        self.fi3 = list(fi2)
        if self.e4 != 1:
            self.fi3 = [None] + [wround(x / 40.3399, 2) for x in fi2[1:]]
        if f2 == 1:
            return 0
        self.f02 = fi1[1]
        self.p3 = fi1[6]
        return 0

    def korting(self):
        """2390-2850, met de uitzondering voor leverancier 20254."""
        t = self.t
        if self.o0 - _dagen(self.d2) < 11:
            c4 = self.cc[4]
            k001 = wround(self.t6 * c4 / 100, E2) if c4 < 10 else 0
            if self.k00 != 20254 and k001 < self.k2:
                k001 = self.k2
        else:
            k001 = 0
        lbl, n_s = 2530, " "
        while True:
            if lbl == 2530:
                n_s = " "
                self.toon_fact()
                t.at(13, 65).p(pu(P1_S, self.k2))
                t.at(14, 65).p(pu(P1_S, k001))
            lbl = 2530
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
                lbl = 2560
                continue
            return k001

    # ------------------------------------------------------------------ brief
    def brief_hoofd(self):
        """PRINTEN BRIEF HOOFD (3620)."""
        d = self.druk
        lf = "\n" if self.y05 == 2 else "\r"
        d.hx(lf * (12 if self.y05 == 2 else 4))
        d.tab(49).t(self.N[1])
        d.nl()
        d.tab(49).t(self.N[2])
        d.nl()
        d.hx(lf)
        d.tab(49).t(self.N[3])
        d.nl()
        d.hx(lf * 4)
        d.p(pu(I3750, "Brugge :", self.d1))
        d.hx(lf * 3)
        d.tab(10).t("Wij betalen heden volgende facturen op Uw rekening nr.: " + self.iban0)
        d.nl()
        if self.n4[:1] == ".":
            d.nl()
        else:
            d.tab(10).t(self.n4)
            d.nl()
        d.tab(10).t("ALLE VERMELDE BEDRAGEN IN " + E_S)
        d.nl()
        d.hx(lf)
        self.brief_kop()

    def brief_kop(self):
        d = self.druk
        d.p(pu(P3_S, "DOKNR", "FACT NR", "DAT FACT", "SALDO FACT", "  DISCONTO", "TE BETALEN"))
        d.tab(10).t(L01)
        d.nl()

    def tweede_blz(self):
        """TWEEDE BLZ (3800)."""
        if self.y05 == 1:
            return
        d = self.druk
        d.hx("\f")
        self.b0 += 1
        self.a0 = 0
        d.hx("\n" * 18)
        d.tab(42).t("-" + wnum(self.b0) + "-")
        d.nl()
        d.hx("\n" * 5)
        self.brief_kop()

    def brief_slot(self):
        """Afsluiten blad (3230-3300)."""
        d = self.druk
        d.tab(10).t(L01)
        d.nl()
        d.p(pu(P3_S, "TOT", ".", ".", self.tt, self.k9, self.f06))
        d.hx("\n\n")
        d.tab(10).t("Voor verdere inlichtingen verblijven wij,")
        d.nl()
        d.hx("\n")
        d.tab(10).t("Met vriendelijke groeten")
        d.nl()
        d.hx("\n\n")
        d.tab(10).t("Het boekhoudteam (tel : 050/45.10.19)")
        d.nl()
        if self.y05 != 1:
            d.hx("\f")

    def brief_af(self):
        """CLOSE PRINT DEVICE: de brief(ven) als PDF."""
        if not self.druk.leeg():
            lever_af(self.t, self.druk.wang().rapport("betbrfy1_brief", formulier=0, kopies=1), 4)
            self.druk = Druk()

    # ------------------------------------------------------------------ verloop
    def bankcode(self):
        """1560-1610: False = einde."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("BETALEN INKOMENDE FACTUREN via BRIEF en E-MAIL - Y2K ")
            t.at(4, 0).p("BETALINGEN WORDEN GEBOEKT PER LEVERANCIER")
            t.at(6, 10).p("2 = BNP FORTIS")
            t.at(7, 10).p("8 = GEEN BOEKING")
            while True:
                t.at(12, 9).p(wnum(self.c).ljust(16 - 9 % 16))
                c = t.getal("ONZE BANKCODE ", 2, leeg=self.c)
                if isinstance(c, (int, float)) and (c == 0 or c in (2, 8)):
                    break
            self.c = c = int(c)
            if c == 0:
                return False
            t.at(14, 10).p(B1_23.get(c, ""))
            while True:
                t.at(16, 10)
                y00 = t.getal("BANKCODE OK=RET/WIJZ=0? ", 2, leeg=1)
                if isinstance(y00, (int, float)):
                    break
            if y00 != 0:
                return True

    def lev(self):
        """1660-3600 voor een leverancier. False = terug naar de bankcode (K03=0)."""
        t = self.t
        self.b0, self.tt, self.t5, self.f06, self.k9, self.a0, self.k4 = 1, 0, 0, 0, 0, 0, 0
        self.s = 0
        self.j = self.a01 = 1
        self.fcnr = [None] + [0] * 100
        t.cls()
        t.at(0, 0).p("BEDRAG REEDS BETAALD: ")
        t.at(0, 47).p("BANKCD :" + wnum(self.c))
        t.at(0, 60).p(B1_23.get(self.c, ""))
        while True:
            t.at(2, 0)
            k03 = t.getal("LEVERANCIER NR(0=END)? ", 6, leeg=0)
            if isinstance(k03, (int, float)):
                break
        k03 = int(k03)
        if k03 == 0:
            return False
        if not 20000 <= k03 <= 20999:
            return True
        self.k03 = k03
        self.lev_lees(k03)
        w = self.lw
        s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        if s[6] == 0:
            return self.geen()
        p = [None] + unpack(bytes(w[6]), 6)[:10]
        if p[2] == 0:
            return self.geen()
        self.e3 = int(unpack(bytes(w[8])[45:48], 2)[1])
        if self.e3 == 1:
            for u in range(3, 7):
                s[u] = s[u] / 100
        self.s_ = s
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        c4 = int(self.cc[4])
        z = {0: 3, 99: 2, 98: 1, 97: 6, 96: 7}.get(c4, 5)
        t.at(4, 0).p("LEVNR. :" + wnum(self.k00) + "  NAAM : " + self.N[1])
        t.at(5, 20).kleur("rood")
        if c4 in (0, 99, 98, 97, 96):
            t.p(Z_S[z])
        else:
            t.p(wnum(c4) + Z_S[z] + " binnen 10 dagen")
        t.kleur(None)
        while True:
            t.at(6, 0)
            y08 = t.getal("LEV OK = RETURN / EINDE = 0 : ", 2, leeg=1)
            if isinstance(y08, (int, float)):
                break
        if y08 != 1:
            self.lev_bewaar()
            return True
        self.n1, self.n2, self.n3, self.n4 = (x[:25] for x in self.N[1:5])
        tel = self.k00 - 20000
        t01 = _s(self.lb[1000 + tel], 34)
        self.iban0, self.bic0 = t01, _s(self.lb[2000 + tel], 11)
        if t01 == _s("BE54000000000097", 34) or t01[:1] in (".", " "):
            if not self.vraag_iban23():
                self.lev_bewaar()
                return True
        return self.facturen23(int(p[2]))

    def geen(self):
        t = self.t
        t.at(7, 0, 79)
        t.invoer("LEVERANCIER HEEFT GEEN ONBETAALDE FACT (DRUK RETURN) : ", 1)
        self.lev_bewaar()
        return True

    def vraag_iban23(self):
        """1940-2020."""
        t = self.t
        while True:
            t4 = "BE"
            t.at(7, 0, 80)
            s = t.invoer("GEEF BELGISCH IBANNR (BEXX..) VAN DEZE LEVERANCIER (0=EINDE) : ", 16, t4)
            t4 = _s(s or t4, 34).upper()
            if t4.rstrip() == "0":
                return False
            if t4[:2] != "BE":
                continue
            r4, t4b = test_rek(t4)
            if r4 == 1:
                t.at(21, 1).p("REKENINGNR. ONJUIST")
                continue
            t.at(21, 1, 20)
            t4 = _s(t4b, 34)
            try:
                bn0 = int(t4[4:7])
                bic = self.banken[bn0][0] if 0 <= bn0 < len(self.banken) else " " * 10
            except ValueError:
                bic = " " * 10
            if bic.rstrip() in ("VRIJ", "nav", "NAV", "NAP"):
                t.at(21, 1).p("BIC ONJUIST")
                continue
            self.iban0, self.bic0 = t4, _s(bic.replace(" ", ""), 11)
            t.at(21, 1, 20)
            t.at(7, 0, 80)
            return True

    def facturen23(self, p2):
        """2090-3170."""
        t = self.t
        self.f02 = 0
        while True:  # 2100
            if self.factuur(p2, 1) == 0:
                self.masker()
                self.toon_fact()
                while True:  # 2130
                    v = "GEEF FACTNR (OK=RETURN / EINDE=0) : " + wnum(self.f02)
                    t.at(6, 0, 79).p(v.ljust((len(v) // 16 + 1) * 16))
                    f02 = t.getal("", 7, leeg=self.f02)
                    if not isinstance(f02, (int, float)):
                        continue
                    self.f02 = f02 = int(f02)
                    if self.j == 1 and f02 == 0:
                        self.lev_bewaar()
                        return True
                    if f02 == 0:
                        return self.afsluiten23()
                    if any(f02 == self.fcnr[a] for a in range(1, self.a01)):
                        t.at(7, 0, 79)
                        t.invoer("FACTUUR: " + wnum(f02) + " reeds ingebracht om te betalen (Druk RETURN): ", 1)
                        t.at(7, 0, 79)
                        continue
                    if f02 != p2:
                        p2 = f02
                        if self.factuur(p2, 0) != 0:
                            continue
                    self.bereken()
                    k001 = self.korting()
                    f16 = self.f6
                    k02 = 0
                    if k001 != 0:
                        k02 = k001
                        self.f6 = round(self.f6 - k02, 10)
                    if self.j == 1:
                        self.m1 = 15
                        t.at(15, 0, 79).box(7, 79)
                        for k, s in ((2, "BETALING"), (12, "FACTNR LEV."), (25, "FACTDATUM"), (35, "ONS FACTNR"),
                                     (46, "KORTING"), (59, "BETAALD BEDRAG")):
                            t.at(15, k).p(s)
                    self.m1 += 1
                    if self.m1 >= 22:
                        self.m1 = 16
                    t.at(self.m1, 4).p(wnum(self.j))
                    t.at(self.m1, 12).p(wnum(self.fi2[13]))
                    t.at(self.m1, 25).p(wnum(self.fi1[2]))
                    t.at(self.m1, 35).p(wnum(self.fi1[1]))
                    t.at(self.m1, 46).p(pu(P1_S, k001))
                    t.at(self.m1, 59).p(pu(P1_S, self.f6))
                    if self.f06 + self.f6 >= 100000:
                        t.at(10, 0, 79)
                        t.getal("TOTAAL BETALING TE HOOG (RETURN) : ", 2, leeg=0)
                        x9 = 0
                    else:
                        while True:
                            t.at(10, 0, 79)
                            x9 = t.getal("BETALING OK? (OK=1/FOUT=RET) : ", 2, leeg=0)
                            if isinstance(x9, (int, float)):
                                break
                    if x9 != 1:
                        t.at(self.m1, 0, 79)
                        self.m1 -= 1
                        continue
                    break
                # 2990 uitprinten brieflijn
                self.k4 += self.k2
                self.tt = round(self.tt + f16, 10)
                self.k9 = round(self.k9 + k02, 10)
                self.f06 = round(self.f06 + self.f6, 10)
                self.a0 += 1
                self.t5 = round(self.t5 + self.f6, 10)
                t.at(0, 21).p(pu(P1_S, self.t5))
                if self.j == 1:
                    self.brief_hoofd()
                if self.a0 > 34:
                    self.tweede_blz()
                self.druk.p(pu(P3_S, self.fi1[1], self.fi2[13], self.fi1[2], self.fi3[10], k02, self.f6))
                self.j += 1
                self.fcnr[self.a01] = f02
                self.a01 += 1
                if self.a01 >= 100:
                    t.invoer("MAX AANTAL BETALINGEN BEREIKT- BRIEF WORDT AFSLOTEN (DRUK RETURN): ", 1)
                    return self.afsluiten23()
            if self.p3 == 0:
                return self.afsluiten23()
            p2 = int(self.p3)

    def afsluiten23(self):
        """3170-3600."""
        t = self.t
        if self.j == 1:
            return self.geen()
        self.brief_slot()
        t.cls()
        t.at(2, 10).p("LEVERANCIER: " + wnum(self.K).ljust(16) + self.N[1])
        t.at(4, 10).p("Totaal betaald bedrag: " + wnum(self.f06) + " " + E_S)
        while True:
            t.at(6, 10)
            x9 = t.getal("BETALING OK (OK=1/FOUT=0): ", 2, leeg=2)
            if isinstance(x9, (int, float)) and x9 in (0, 1):
                break
        if x9 == 0:
            self.lev_bewaar()
            return True
        if self.f06 < 0:
            t.at(7, 0, 79)
            t.invoer("BETAALD BEDRAG KLEINER DAN 0 " + E_S + " (DRUK RETURN) : ", 1)
            self.lev_bewaar()
            return True
        if self.c != 8:
            self.boeken23()
        else:
            self.lev_bewaar()
        self.brief_af()
        t.cls()
        t.at(2, 10).p("VOLGENDE LEVERANCIER BETALEN")
        return False  # 3600: terug naar de bankcode

    def boeken23(self):
        """UPDATEN LEV. / FIN DAGBK / ONKOST / PAYNEW (5610)."""
        for a in range(1, self.a01):
            nr = int(self.fcnr[a])
            if nr == 0:
                continue
            self.factuur(nr, 0, f2=1)
            fi1, fi2 = list(self.fi1), list(self.fi2)
            fi2[10] = 0
            fi1[4] = self.d1
            fi1[8] = int(fi1[8] // 1000) * 1000 + self.c * 100 + int(fi1[8]) % 10
            if self.e4 == 1:
                for u in range(1, 11):
                    fi2[u] = round(fi2[u] * 100)
            velden = list(self.fi_velden)
            velden[self.l6] = pack(fi1[1:15], 6) + pack(fi2[1:15], 9, True)
            schrijf_da("D22", self.l2, velden, f"BETBRFY1 factuur {nr}")
            self.ch(22, self.l2, "fact")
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
        x4 = {9: 41, 1: 42, 3: 43, 2: 44}.get(self.c, 45)
        self.lijn(x4, self.f06)
        if self.k9 != 0:
            self.lijn(64, self.k9)
        k3 = round(self.k4 - self.k9, 10)
        if k3 != 0:
            self.onkosten26(k3)
        self.pay_aanvullen23()

    def pay_aanvullen23(self):
        """AANVULLEN PAYNEW FILE (11240): B0$ = "ZIE BETALING VAN dd,mm,jj"."""
        b0 = list("ZIE BETALING VAN ".ljust(89))
        b0[28:36] = pu("##,##,##", self.d1)
        w = self.pay(self.y01)
        w[0:3] = [_s(x, 30).encode("latin-1", "replace") for x in (self.n1, self.n2, self.n3)]
        w[3] = _s(self.iban0, 34).encode("latin-1", "replace")
        w[4] = _s(self.bic0, 11).encode("latin-1", "replace")
        w[5] = pack([0, 0, 0, round(self.f06 * 100)], 8)
        w[6] = "".join(b0).encode("latin-1", "replace")
        w[7] = pack([0, 11], 4)
        schrijf_da("D18", self.pay_b + self.y01, w, f"BETBRFY1 PAYNEW {self.y01}")
        y01, y00 = self.vrije_plaats(self.y01, self.y01)
        self.y01 = y01
        if y00 != 2:
            self.pay_teller(y01)

    def run(self, d):
        t = self.t
        if self.pay_open() == 2:
            return self.menu(d)
        if not (int(self.w[1]) % 100 == self.d1 % 100 and self.w[5] > 0):
            t.at(20, 0, 79)
            t.invoer("Fout in jaartal datum (STOP) DRUK RETURN : ", 1)
            self.pay_teller(self.y01)
            return
        while self.bankcode():
            while self.lev():
                pass
            if self.y01 >= 200:
                break
        self.brief_af()
        self.pay_teller(self.y01)
        return self.menu(d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Betbrfy1(t, d1).run(d)
