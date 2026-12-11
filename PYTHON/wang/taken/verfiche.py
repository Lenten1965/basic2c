"""
BH 20 - OPMAKEN DUPLIKATEN FICHES (VERFICHE, D52, "NR.20- D52 -MENU.BH").

Job 1 = lopende pagina's, 2 = gearchiveerde pagina's, telkens voor 1 = klanten, 2 = leveranciers,
3 = onkosten (zoals 1250-5160). Job 3 (boekhouder) en 4 (bedrijfsrevisor) zijn nog niet omgezet.

Lopende pagina's: de fiche vanaf P(2) (klant: uitgaande facturen D23, 48 lijnen per blad; leverancier:
inkomende facturen D22, 50 lijnen; onkosten: onkostenlijnen D18, 50 lijnen). Een vol blad met saldo 0
(onkosten: elk vol blad) verschuift het lopende blad (C(1), P(2) -> werkkopie D19 + CHANGE D16) en wordt
gearchiveerd; op het einde wordt het laatste deel gearchiveerd en alles afgedrukt. Archieven (in de
SERVER2012-kopie): J:\\KLANT\\KLT-kkkkk-cc.TXT, J:\\LEVCR\\LEV-kkkkk-cc.TXT, J:\\ONKST\\<jaar>\\ONK-kkkkk-cc.TXT.
Gearchiveerde pagina's: de lijst van die bestanden (nieuwste eerst) met datum en eerste factuur, en het
gekozen bestand opnieuw afdrukken.
"""
import os

from .. import config
from ..gemeen import WangUit, cnv, kies_uitvoer, lever_af, pus, wnum
from ..platters import open_platter
from ..prijzen import wround
from ..relaties import dc, ifact, onklijn, relatie, schrijf_relatie, telnr, ufact
from ..wangbestand import tekst, unpack
from .levfich import _bank
from .uitreks5 import Druk, change, datum_ok

MT = "\x80"
P1_ = MT + "-#,###,###.##"
P2_ = (" ######!   #####! ###,###.##! #! ###,###.##! #! ###,###.##! #! ###,###.##!  ###.##! ###,###.##! ##"
       "!-###,###.##!#######! #!-#,###,###.##")
P3_ = (" ######!CN #####!-###,###.##! #!-###,###.##! #!-###,###.##! #!-###,###.##! -###.##!-###,###.##! ##"
       "!-###,###.##!#######! #!-#,###,###.##")
P4_ = ("    ##,##,## !  ##### ! ####### !-###,###.##! # !-###,###.##! # !-###,###.##! # ! ###,###.##! ###,###.##"
       "!-###,###.##! ##,##,## ! # !-#,###,###.##")
P5_ = ("    ##,##,## !CN##### ! ####### !-###,###.##! # !-###,###.##! # !-###,###.##! # !-###,###.##!-###,###.##"
       "!-###,###.##! ##,##,## ! # !-#,###,###.##")
P6_ = "  ##,##,## !  ######! ##### !-###,###.##!-###,###.##! -###,###.##!  ##,##,## ! # !-#,###,###.##!##################"
P8_ = (" ##########!#####!-#####.##! #!-#####.##! #!-#####.##! #!-#####.##! -###.##!-#####.##! ##!-#####.##"
       "!##########! #!-#######.##")
A8 = "-" * 64
A9 = "*" * 64
SOORT = {1: ("KLANT", "KLT", 18, 8), 2: ("LEVCR", "LEV", 24, 9), 3: ("ONKST", "ONK", 22, 9)}


def _a(s):
    """PRINT van een alfavariabele: zonder afsluitende spaties."""
    if isinstance(s, (bytes, bytearray)):
        s = s.decode("latin-1")
    return s.rstrip(" ") or " "


class Verfiche:
    def __init__(self, t, d1):
        self.t = t
        self.d1 = d1
        self.nd = f"{2000 + d1 % 100 if d1 % 100 < 80 else 1900 + d1 % 100:04d}"
        b9 = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
        self.b9 = [None] + (b9[:50] + [0.0] * (50 - len(b9[:50])))
        self.b9[37] = .08
        self.s_ = " "
        self.v = 0
        self.pr = Druk()
        self.k01 = 0
        self.ar0 = 1
        self.y1 = self.y3 = self.y4 = 0
        self.fb0 = self.fe0 = 0

    # ------------------------------------------------------------ printer
    def kies(self):
        self.keuze = kies_uitvoer(self.t, 2, 30)
        if self.keuze:
            self.ar0 = 1
            self.pr = Druk()
            self.alles = Druk()
        return self.keuze

    def archiveer(self):
        """ARCHIVEREN PER BLAD (13350) / ARCHIVEREN PRINT-FILE (13210): het deel sinds de vorige archivering."""
        map_, pre = SOORT[self.v][0], SOORT[self.v][1]
        if self.v == 3:
            map_ = os.path.join(map_, self.nd)
        self.pr.bewaar(os.path.join(config.J_MAP, map_, f"{pre}-{self.k00:05d}-{self.c0:02d}.TXT"))
        self.c0 = self.c0 + 1 if self.c0 < 99 else 1
        self.alles.d.append(self.pr.tekst())
        self.pr = Druk()

    def afdrukken(self):
        """PRINT-FILE NA ARCHIVERING (5560): laatste deel archiveren en alles afdrukken."""
        if self.ar0 == 0:
            return
        if self.k01:
            self.archiveer()
        tekst_ = self.alles.tekst()
        self.alles = Druk()
        if not tekst_:
            return
        w = WangUit()
        w.stukken = [tekst_.encode("latin-1", "replace").decode("cp1252", "replace")]
        lever_af(self.t, w.rapport("verfiche", formulier=0, kopies=1, liggend=True), self.keuze)

    # ------------------------------------------------------------ rekening
    def rekening(self, nr, s0=10000):
        """OPHALEN KL/LEV/ONK GEG (5170): sector nr+s0 op D19 (onkosten: 31000+nr, K = 21000+nr)."""
        r = relatie(nr + s0 - 10000)
        if r is None:
            return None
        k = r["K"]
        self.r, self.k = r, k
        self.k00 = int(k)
        self.k02 = int(round(k % 1, 6) * 10)
        self.l = nr + s0
        return r

    def bewaar(self, reden, met_change=True):
        """WEGSCHR KL/LEV/ONK GEG (5490) met Y0=0: P(2)/C(1) naar de werkkopie + CHANGE."""
        r = self.r
        n3 = r["N_ruw"][3]
        r["N_ruw"][3] = n3[:29] + b"z" + n3[30:]  # op het einde (Y0=1) weer "z": netto ongewijzigd
        schrijf_relatie(r, reden)
        if met_change:
            change(9, self.l, "VERFICHE")

    def euro_s(self):
        r = self.r
        s = list(r["S"])
        if r["T2"][2] == 1:
            for u in range(3, 7):
                s[u] = s[u] / 100
        s1 = list(s)
        if r["T2"][2] != 1:
            for u in range(3, 7):
                s1[u] = wround(s1[u] / 40.3399, 2)
        return s, s1

    # ------------------------------------------------------------ klant
    def klant_kop(self):
        """KLIENTFICHE HOOFDING (2480)."""
        o, r, c, s = self.pr, self.r, self.c, self.s
        self.k01 = 1
        o.t("\x0e")
        o.p("KLIENTFICHE - ALAIN -     ", wnum(self.d1), "  Blz.:", wnum(c[1]), "       ", wnum(self.k))
        o.hx("\n")
        n = r["N_ruw"]
        kbl0 = 0
        self.s_ = " "
        if self.k02 == 1 and self.k00 > 4499:
            kbl0 = 1
            self.s_ = _a(n[4])
        elif s[1] != 0:
            if s[1] == 999999922:
                self.s_ = "IN AANVRAAG"
            else:
                v = cnv(int(c[6] / 10) * 10 ** 9 + s[1], "#,###,###,###")
                self.s_ = " " if "#" in v else "BE" + v
        t08 = telnr(s[2]) if s[2] else " "
        o.t("Naam : ", _a(n[1])).tab(48).t("BTW nr  :", _a(self.s_)).tab(73).t("Tel nr  :", _a(t08))
        if self.k00 < 4499:
            o.tab(98).t("ond dat:", pus("##,##,##", self.p[8])).tab(116).p("LWB:", wnum(self.p[9]))
        else:
            o.p()
        s1 = self.s1
        o.t("Adres: ", _a(n[2])).tab(48).t("vor cum :", pus(P1_, s1[3])).tab(73).t("Cum goed:", pus(P1_, s1[4]))
        o.tab(98).p("cum BTW:", pus(P1_, s1[5]))
        o.t("Stad : ", _a(n[3][:29].ljust(30)))
        if kbl0 == 0:
            o.tab(48).t("Adr opst: ", _a(n[4]))
        o.tab(98).p("Saldo  :", pus(P1_, s1[6]))
        if self.k00 < 4499:
            self.toestellen()
        o.hx("\n")
        o.p(A9 + A9 + A9[:7])
        o.p(pus(P2_, " Datum ", "Faktnr", MT + "  Goed", "C", MT + "  Goed", "C", MT + "  Goed", "C", MT + "   BTW",
                MT + "  TAX", MT + "  Totaal", "C", MT + "  Saldo", "Bet dat", "C", MT + "  Tot Saldo"))
        o.p(A8 + A8 + A8[:7])
        self.l9 = 0

    def toestellen(self):
        """Toestelinfo depagas (2690-2810)."""
        o = self.pr
        t_ = [None] + [x / 10 ** 5 for x in unpack(bytes(self.r["T"][:32]), 7)]
        o.t("Code Toestellen")
        for v in t_[1:7]:
            o.komma().t(wnum(v))
        o.p()
        o.komma().t(wnum(t_[7])).komma().p(wnum(t_[8]))
        w = dc("D19", "TOEPRIJS")
        t1, t2, t3 = w[0:99], w[99:148], w[148:158]

        def naam(lijst, i):
            return _a(lijst[i - 1]) if 1 <= i <= len(lijst) and isinstance(lijst[i - 1], bytes) else ""

        u = [None]
        for a in range(1, 9):
            x = int(round(t_[a] * 10 ** 5))
            u0, u1, u2, u3 = x // 10 ** 5, x // 1000 % 100, x // 10 % 100, x % 10
            if u3 == 0:
                u3 = 10
            if u2 >= 50:
                u2 -= 50
            u.append((u0, u1, u2, u3))

        def stuk(a):
            u0, u1, u2, u3 = u[a]
            return wnum(u0) + "x " + naam(t1, u1) + naam(t2, u2) + " " + naam(t3, u3)

        for a in (1, 4, 7):
            if u[a][0] == 0:
                continue
            o.t(stuk(a))
            if u[a + 1][0] == 0:
                o.p("  ")
                continue
            o.tab(36).t(stuk(a + 1))
            if a == 7 or u[a + 2][0] == 0:
                o.p("  ")
                continue
            o.tab(72).p(stuk(a + 2))

    def bereken(self, fu1, fu2):
        """EURO KOMMA (6190) + UITG FACTUUR BEREKENEN - NIEUWE STRUCTUUR (15490): B9 is altijd 1 of 2."""
        fu3 = list(fu2)
        if fu1[9] % 10 == 1:
            for u in (1, 2, 3, 6):
                fu3[u] = fu2[u] / 100
        c8 = int(fu1[8])
        c3, c4, c7, cc = c8 // 10 ** 5 % 10, c8 // 10 ** 4 % 10, c8 // 1000 % 10, c8 % 100
        f2 = int(fu1[2])
        jj = f2 % 100
        b9s = 2 if (2000 + jj if jj < 80 else 1900 + jj) * 100 + f2 // 100 % 100 < 199601 else 1
        c1, c2, c8_ = c3 or 9, c4 or 9, c7 or 9
        b9 = self.b9
        base = (b9s - 1) * 10
        b = (wround(fu3[1] * b9[base + c1], 2) + wround(fu3[2] * b9[base + c2], 2)
             + wround(fu3[3] * b9[base + c8_], 2))
        b0 = (wround(fu3[1] * b9[base + 9], 2) + wround(fu3[2] * b9[base + 9], 2)
              + wround(fu3[3] * b9[base + 9], 2))
        tt = fu3[1] + fu3[2] + fu3[3] + b + b0
        return f2, c3, c4, c7, cc, fu3, b, b0, tt, c8 // 100 % 10

    def klant(self):
        """Printen lopende pag (1980-2460)."""
        r = self.r
        self.c = list(r["C"])
        self.p = list(r["P"])
        self.s, self.s1 = self.euro_s()
        self.c0 = self.c[1]
        saldo = 0.0
        self.klant_kop()
        o = self.pr
        p2 = self.p[2]
        while p2:
            f = ufact(p2)
            fu1, fu2 = f if f else ([None] + [0] * 10, [None] + [0.0] * 6)
            if self.k00 != fu1[5]:
                self.t.at(11, 2, 78).p(f"FACT :{wnum(fu1[1])} BEHOORT NIET AAN DE KLANT : {wnum(self.knr)} (DRUK RETURN) : ")
                self.t.invoer(None, 4)
                break
            f8 = int(fu1[6])
            f2, c3, c4, c7, cc, fu3, b, b0, tt, b4 = self.bereken(fu1, fu2)
            saldo = wround(saldo + fu3[6], 2)
            img = P2_ if fu3[1] + fu3[2] + fu3[3] > 0 else P3_
            o.p(pus(img, f2, fu1[1], fu3[1], c3, fu3[2], c4, fu3[3], c7, b, b0, tt, cc, fu3[6], fu1[4], b4, saldo))
            p2 = f8
            if not p2:
                break
            self.l9 += 1
            if self.l9 < 48:
                continue
            o.hx("\f")
            self.c[1] = self.c[1] + 1 if self.c[1] < 99 else 1
            if saldo == 0:
                self.p[2] = f8
                r["P"][2] = f8
                r["C"][1] = self.c[1]
                self.bewaar(f"VERFICHE KLANT {self.k00} blad {self.c[1]}")
                if self.ar0:
                    self.archiveer()
            self.klant_kop()
        o.hx("\f")
        if abs(saldo - self.s1[6]) >= .04:
            self.t.at(21, 0, 80).p("SALDO NIET JUIST- (CONT=MENU) : ")
            self.t.invoer(None, 4)
        self.afdrukken()
        if not self.y1:  # 3820/4990: bij Y1=1 RETURN vóór K01=0
            self.k01 = 0

    # ------------------------------------------------------------ leverancier
    def lev_kop(self):
        """LEVERANCIERSFICHE HOOFDING (3850)."""
        o, r, s = self.pr, self.r, self.s
        self.k01 = 1
        n = r["N_ruw"]
        o.t("\x0e")
        o.p("LEVERANCIERFICHE - ALAIN -", wnum(self.d1), "  Blz. :", wnum(self.c), "     ", wnum(self.k))
        o.hx("\n")
        self.s_ = " "
        if s[1] != 0:
            if s[1] == 999999922:
                self.s_ = "IN AANVRAAG"
            else:
                v = cnv(int(r["C"][6] / 10) * 10 ** 9 + s[1], "#,###,###,###")
                self.s_ = " " if "#" in v else "BE" + v
        t08 = telnr(s[2]) if s[2] else " "
        o.t("Naam : ", _a(n[1])).tab(42).t("BTW nr  :", _a(self.s_)).tab(67).t("REG NR. :", wnum(r["P"][8]))
        o.tab(92).p("Tel nr :", _a(t08))
        s1 = self.s1
        o.t("Adres: ", _a(n[2])).tab(42).t("Vor cum :", pus(P1_, s1[3])).tab(67).t("Cum goed:", pus(P1_, s1[4]))
        o.tab(92).p("cum BTW:", pus(P1_, s1[5]))
        o.t("Stad : ", _a(n[3][:29])).tab(42).t("Adr opst: ", _a(n[4])).tab(92).p("Saldo  :", pus(P1_, s1[6]))
        t1, t2 = _bank(self.k00)
        o.p("Bet rekeningen: ", _a(t1), "  ", _a(t2))
        o.p(A9 + A9[:50])
        o.t("\x1b!\x01")
        o.p(pus(P4_, "Dat fakt", "Faktnr", "Faknrlev", MT + "     Goed", "C", MT + "     Goed", "C", MT + "     Goed",
                "C", MT + "     BTW", MT + "  Totaal", MT + "    Saldo", "Bet dat", "C", MT + "  Tot Saldo"))
        o.t(A8 + A8).komma().p(A8[:17])
        self.l9 = 0

    def lev(self):
        """Printen lopende pag (3310-3830), nieuwe structuur (10620)."""
        r = self.r
        self.s, self.s1 = self.euro_s()
        self.c = self.c0 = r["C"][1]
        saldo = 0.0
        self.lev_kop()
        o = self.pr
        p2 = r["P"][2]
        while p2:
            fi = ifact(p2)
            if fi is None or fi[0][5] != self.k00:
                nr = fi[0][1] if fi else p2
                self.t.at(11, 2, 78).p(f"FACT :{wnum(nr)} BEHOORT NIET AAN DE LEVERANCIERS : {wnum(self.k00)} "
                                       "(DRUK RETURN) : ")
                self.t.invoer(None, 4)
                o.hx("\x1b!\x00")
                o.hx("\f")
                break
            fi1, fi2 = fi
            f8 = int(fi1[6])
            fi3 = list(fi2)
            if fi1[8] % 10 == 1:
                for u in range(1, 11):
                    fi3[u] = fi2[u] / 100
            else:  # BFR -> EURO (11100)
                for u in range(1, 11):
                    fi3[u] = wround(fi3[u] / 40.3399, 2)
            if self.y3 not in (0, 1) and (self.y4 == 0 and (p2 < self.fb0 or p2 > self.fe0)
                                 or self.y4 == 1 and p2 < self.fb0 and p2 > self.fe0):
                p2 = f8  # buiten de periode (10650-10720; met Y4=1 nooit, zoals global5)
                if not p2:
                    break
                continue
            c8 = int(fi1[8])
            b4 = c8 // 100 % 10
            b1 = c8 // 10 ** 5 or 6
            b2 = c8 // 10 ** 4 % 10 or 6
            b3 = c8 // 1000 % 10 or 6
            f2 = int(fi1[2])
            jj = f2 % 100
            b9s = 2 if (2000 + jj if jj < 80 else 1900 + jj) * 100 + f2 // 100 % 100 < 199601 else 1
            base = (b9s - 1) * 10
            b9 = self.b9
            b = (wround(fi3[1] * b9[base + b1], 2) + wround(fi3[2] * b9[base + b2], 2)
                 + wround(fi3[3] * b9[base + b3], 2))
            tt = fi3[1] + fi3[2] + fi3[3] + b
            saldo = wround(saldo + fi3[10], 2)
            c1, c2, c3 = fi1[9] // 1000, fi1[9] % 1000, fi1[10] // 1000
            if c1 == 26:
                tt += fi3[4]
            elif c2 == 26:
                tt += fi3[5]
            elif c3 == 26:
                tt += fi3[6]
            img = P5_ if fi3[1] + fi3[2] + fi3[3] < 0 else P4_
            o.p(pus(img, f2, fi1[1], fi2[13], fi3[1], b1, fi3[2], b2, fi3[3], b3, b, tt, fi3[10], fi1[4], b4, saldo))
            p2 = f8
            if not p2:
                break
            self.l9 += 1
            if self.l9 < 50:
                continue
            o.hx("\x1b!\x00")
            o.hx("\f")
            self.c = self.c + 1 if self.c < 99 else 1
            if saldo == 0:
                r["C"][1] = self.c
                r["P"][2] = f8
                self.bewaar(f"VERFICHE LEV {self.k00} blad {self.c}")
                if self.ar0:
                    self.archiveer()
            self.lev_kop()
        o.hx("\x1b!\x00")
        o.hx("\f")
        if self.y3 == 0 and abs(saldo - self.s1[6]) >= .04:
            self.t.at(11, 2, 78).p("SALDO ONJUIST (DRUK RETURN) :")
            self.t.invoer(None, 4)
        self.afdrukken()
        if not self.y1:  # 3820/4990: bij Y1=1 RETURN vóór K01=0
            self.k01 = 0

    # ------------------------------------------------------------ onkosten
    def onk_kop(self):
        """ONKOSTENFICHE HOOFDING (5020)."""
        o, r = self.pr, self.r
        self.k01 = 1
        n = r["N_ruw"]
        o.t("\x0e")
        o.p("ONKOSTENFICHE   - ALAIN  - ", wnum(self.d1), "  Blz.: ", wnum(r["C"][1]), "        ", wnum(self.k))
        o.hx("\n")
        o.t("Naam :", _a(n[1])).tab(42).t("BTW nr  :", _a(self.s_)).tab(75)
        o.p("%NAF BTW - %NAF GOED - % DOORREK. :", wnum(self.p02), "-", wnum(self.p01), "-", wnum(r["P"][8]))
        s1 = self.s1
        o.t("Adres: ", _a(n[2])).tab(42).t("Aftr goed vor jr:", pus(P1_, s1[3])).tab(75)
        o.p("Cum Aftr goed  :", pus(P1_, s1[4]))
        o.t("Stad : ", _a(n[3][:29])).tab(42).t("Adr opst: ", _a(n[4])).tab(75).p("Cum N Aftr goed:", pus(P1_, s1[5]))
        o.tab(75).p("Saldo  :", pus(P1_, s1[6]))
        o.p(A9 + A9)
        o.p(pus(P6_, "Dat nota ", "onknr", "Doknr", MT + "     Goed", MT + " N Aftr Goed", MT + "   Saldo", " Bet dat",
                "C", MT + "  Tot Saldo", "Nota's"))
        o.p(A8 + A8)
        self.l9 = 0

    def onk(self):
        """Printen lopende pag (4480-5000)."""
        r = self.r
        if r["C"][1] == 0:
            r["C"][1] = 1
        self.p01, self.p02 = r["P"][10] / 100, r["P"][9] / 100
        self.c0 = r["C"][1]
        self.s, self.s1 = self.euro_s()
        saldo = 0.0
        self.onk_kop()
        o = self.pr
        if r["P"][2]:
            s0 = r["P"][2]
            while True:
                fl = onklijn(s0)
                if fl is None or fl[7] != self.k00:
                    self.t.at(20, 0, 80).p("ONK.LIJN BEHOORT NIET AAN DEZE ONKOST (RETURN) :  ")
                    self.t.invoer(None, 4)
                    self.k01 = 0
                    return  # GOTO 4990: geen afdruk, PRINTER.TXT blijft open
                fl1 = list(fl)
                if fl[9] % 10 == 1:
                    for u in (4, 6, 10, 11):
                        fl1[u] = fl[u] / 100
                else:  # BFR -> EURO (4720)
                    for u in (4, 6, 10):
                        fl1[u] = wround(fl1[u] / 40.3399, 2)
                b4 = fl[9] % 10 ** 4 // 100
                saldo = wround(saldo + fl1[6], 2)
                o.p(pus(P6_, fl[2], fl[1], fl[3] or fl[1], fl1[4], fl1[10], fl1[6], fl[5], b4, saldo))
                if fl[8] == fl[7]:
                    break
                self.l9 += 1
                if self.l9 >= 50:
                    o.hx("\f")
                    r["P"][2] = fl[8]
                    r["C"][1] = r["C"][1] + 1 if r["C"][1] < 99 else 1
                    self.bewaar(f"VERFICHE ONK {self.k00} blad {r['C'][1]}")
                    if self.ar0:
                        self.archiveer()
                    self.onk_kop()
                s0 = fl[8]
        o.hx("\f")
        self.afdrukken()
        if not self.y1:  # 3820/4990: bij Y1=1 RETURN vóór K01=0
            self.k01 = 0

    # ------------------------------------------------------------ archief
    def archief(self):
        """OPHALEN FILE GEG OP SERVER (15760) + Display beschikbare pag + PRINTEN GEKOZEN FILE."""
        t = self.t
        map_, pre, breed, lijn = SOORT[self.v]
        d = os.path.join(config.J_MAP, map_, self.nd) if self.v == 3 else os.path.join(config.J_MAP, map_)
        stam = f"{pre}-{self.k00:05d}-"
        try:
            namen = sorted((os.path.splitext(n)[0] for n in os.listdir(d)
                            if n.upper().startswith(stam) and n.upper().endswith(".TXT")), reverse=True)
        except OSError:
            namen = []
        if not namen:
            t.at(21, 43).p("GEEN PAG BESCHIKBAAR (DRUK RET) : ")
            t.invoer(None, 4)
            return
        t.cls()
        t.at(0, 0).p(("VOLGENDE INFO IS BESCHIKBAAR VOOR KLANT : " if self.v == 1 else
                      "VOLGENDE INFO IS BESCHIKBAAR VOOR LEV.  : ") + _a(self.r["N_ruw"][1]))
        kols = ((0, 17, 26), (40, 57, 66)) if self.v != 3 else ((0, 18, 28), (40, 58, 68))
        for k0, k1, k2 in kols:
            t.at(4, k0).p("NR").at(4, k1).p("DATUM").at(4, k2).p("1'FACTNR")
        o02, o05, o01 = len(namen), 0, 1
        while True:
            while True:
                o06 = 5 + (o01 - 1) % 16
                t.at(o06, o05).p(wnum(o01), " = PAG", namen[o01 - 1][10:12])
                ln = _regel(os.path.join(d, namen[o01 - 1] + ".TXT"), lijn, breed)
                if self.v == 1:
                    ln = ln.rstrip(" ")
                    ln = ln[:3] + "," + ln[3:5] + "," + ln[5:5 + max(len(ln) - 4, 0)]
                    t.at(o06, o05 + 15).p(ln)
                else:
                    t.at(o06, o05 + (12 if self.v == 2 else 15)).p(ln)
                t.at(o06 + 1, o05, 39)
                o01 += 1
                if o01 > o02:
                    break
                if o06 > 19:
                    o05 = 40 if o05 == 0 else 0
                    if o05 == 40:
                        continue
                    break
            while True:
                t.at(21, 0, 79)
                p0 = t.getal("WELKE PAG NR UITPRINTEN(VERVOLG=RETURN/0=EINDE) : ", 4, leeg=100)
                if not isinstance(p0, (int, float)):
                    continue
                if p0 == 100 and o01 < o02:
                    break
                if p0 > o02:
                    continue
                if p0 <= 0:
                    return
                pad = os.path.join(d, namen[int(p0) - 1] + ".TXT")
                with open(pad, "rb") as f:
                    inhoud = f.read()
                w = WangUit()
                w.stukken = [inhoud.decode("cp1252", "replace")]
                lever_af(t, w.rapport(namen[int(p0) - 1], formulier=0, kopies=1, liggend=True), self.keuze)

    # ------------------------------------------------------------ boekhouder
    def boekhouder(self):
        """HERUITPRINTEN FICHES VOOR BOEKHOUDER (19610). Werkt op een kopie van de platters van na de
        decemberafsluiting (SERVER2012/Boekhouding/nplplat_historiek/JJJJ/Na afsluiten dec, in global5
        gekopieerd naar c:/nplplat/copy31-12-JJJJ, hier naar werkkopie/nplplat). Het printbestand gaat ook
        naar I:/platters/JJJJ (hier SERVER2012/nplplatv6/platters/JJJJ)."""
        t = self.t
        while True:
            t.cls()
            t.p("HERUITPRINTEN FICHES VOOR BOEKHOUDER")
            t.at(4, 10).p("2 = FICHES PRINTEN (NA AFSLUITEN BOEKJAAR)").at(5, 10).p("1 = FICHES OPBOUWEN & PRINTEN")
            t.at(6, 10).p("0 = EINDE").at(8, 10)
            jb1 = t.getal("WELKE JOB:", 3)
            if jb1 == 0:
                return
            if jb1 not in (1, 2):
                continue
            while True:
                t.at(10, 10).p("2 = ONKOSTENFICHES").at(11, 10).p("1 = LEVERANCIERSFICHES").at(12, 10).p("0 = EINDE")
                t.at(14, 10)
                jb0 = t.getal("WELKE JOB: ", 3)
                if jb0 == 0:
                    self.k01 = 0
                    break
                if jb0 not in (1, 2):
                    continue
                while True:
                    t.at(16, 10, 69)
                    jr = t.getal("BOEKJAAR(JJJJ / EINDE=0) : ", 5)
                    if not isinstance(jr, (int, float)):
                        continue
                    if jr == 0:
                        break
                    jr = int(jr)
                    if abs(jr % 100 - self.d1 % 100) > 1:
                        while True:
                            t.at(18, 10)
                            y = t.invoer("JAARTAL VERSCHILT MEER DAN 1 JAAR TOV VAN MENUDATUM (OK=1/ NEE=0):", 2)
                            if y in ("0", "1"):
                                break
                        if y == "0":
                            t.at(18, 10, 69)
                            continue
                    if not 0 <= jr <= 9999:
                        continue
                    self.jr, self.nd = jr, f"{jr:04d}"
                    if jb1 == 2:
                        if self.fiches_printen(jb0):
                            break
                        continue
                    if not getattr(self, "sw4", 0) and not self.kopieer_platters():
                        continue
                    if jb0 == 2:
                        self.onk_bkh()
                    else:
                        self.lev_bkh()
                    jb0 = None
                    break
                if jb0 is None:
                    break

    def i_map(self):
        return os.path.join(config.SERVER_MAP, "nplplatv6", "platters", self.nd)

    def fiches_printen(self, jb0):
        """Uitprinten fiches (19800): het bestand van job 1 in I:/platters/JJJJ."""
        t = self.t
        fl5 = "Leveranciersfiches" if jb0 == 1 else "Onkostenfiches"
        pad = os.path.join(self.i_map(), fl5 + ".TXT")
        if not os.path.exists(pad):
            t.at(20, 0, 79)
            t.invoer(f"BESTAND:{fl5} BESTAAT NIET (DRUK RETURN): ", 4)
            return True
        t.cls()
        t.p("PRINTEN:" + ("LEVERANCIERSFICHES " if jb0 == 1 else "ONKOSTENFICHES") + " VOOR BOEKHOUDER")
        if not self.kies():
            return False
        t.at(4, 0).p("PLAATS DE GEKOZEN PRINTER IN RECTO VERSO")
        while True:
            t.at(6, 0)
            jb2 = t.getal("JOB UITVOEREN (1=JA / 0=EINDE): ", 3)
            if isinstance(jb2, (int, float)):
                break
        if jb2 == 0:
            return True
        with open(pad, "rb") as f:
            inhoud = f.read()
        w = WangUit()
        w.stukken = [inhoud.decode("cp1252", "replace")]
        lever_af(t, w.rapport(fl5, formulier=0, kopies=1, liggend=True), self.keuze)
        return True

    def kopieer_platters(self):
        """KOPIEREN PLATTERS (20240)."""
        import shutil
        t = self.t
        fl3 = os.path.join(config.SERVER_MAP, "Boekhouding", "nplplat_historiek", self.nd, "Na afsluiten dec")
        if not os.path.isdir(fl3):
            t.at(21, 0, 79)
            t.invoer("MAP AFGESLOTEN MAAND DECEMBER NIET AANWEZIG (DRUK RETTURN): ", 4)
            t.at(20, 0, 79)
            return False
        fl5 = os.path.join(config.WERK, "nplplat", f"copy31-12-{self.nd}")
        if os.path.isdir(fl5):
            while True:
                t.at(20, 0, 79)
                y = t.invoer(f"LOKALE KOPIEMAP: c:\\nplplat\\copy31-12-{self.nd} WORDT OVERSCHREVEN (OK=1/NEE=0): ", 2)
                if y in ("0", "1"):
                    break
            if y == "0":
                t.at(20, 0, 79)
                return False
        os.makedirs(fl5, exist_ok=True)
        try:
            for n in os.listdir(fl3):
                if os.path.isfile(os.path.join(fl3, n)):
                    if os.path.exists(os.path.join(fl5, n)):
                        os.chmod(os.path.join(fl5, n), 0o666)
                    shutil.copyfile(os.path.join(fl3, n), os.path.join(fl5, n))
                    os.chmod(os.path.join(fl5, n), 0o444)
        except OSError:
            t.at(20, 0, 79)
            t.invoer("FOUT BIJ KOPIEREN PLATTERS FILE (DRUK RETURN): ", 4)
            t.at(20, 0, 79)
            return False
        for dev in ("D19", "D18", "D22"):  # wat vroeger in de kopie bewaard werd, vervalt
            ov = os.path.join(config.WERK, "platters", f"NPL{self.nd}_{dev}.json")
            if os.path.exists(ov):
                os.remove(ov)
        self.fl5 = fl5
        self.sw4 = 1
        t.at(20, 0, 79)
        return True

    def _bestand(self, naam):
        """Een bestand uit de kopiemap, hoofdletters/kleine letters zoals ze er staan."""
        for n in os.listdir(self.fl5):
            if n.lower() == naam.lower():
                return os.path.join(self.fl5, n)
        return os.path.join(self.fl5, naam)

    def _omleiding(self, paden):
        from ..platters import omleiden
        return omleiden({dev: (pad, f"NPL{self.nd}_{dev}") for dev, pad in paden.items()})

    def _dag(self, rij, prompt, voorstel):
        t = self.t
        while True:
            t.at(rij, 0, 79)
            t.p(wnum(voorstel) + " " * (16 - len(wnum(voorstel)) % 16))
            d = t.getal(prompt, 8, leeg=voorstel)
            if not isinstance(d, (int, float)):
                continue
            return int(d)

    def bkh_einde(self, fl0, afdruk=True):
        """AFSLUITEN PRINTFILE / CLOSE PRINT DEVICE + STOCKEREN PRINTER.TXT - 2 (20110).
        afdruk=False: automatisch (QJ<>0), enkel het bestand, geen printout."""
        tekst_ = self.pr.tekst()
        self.pr = Druk()
        if not tekst_:
            return
        os.makedirs(self.i_map(), exist_ok=True)
        with open(os.path.join(self.i_map(), fl0), "wb") as f:
            f.write(tekst_.encode("latin-1", "replace"))
        if not afdruk:
            return
        w = WangUit()
        w.stukken = [tekst_.encode("latin-1", "replace").decode("cp1252", "replace")]
        lever_af(self.t, w.rapport(os.path.splitext(fl0)[0], formulier=0, kopies=1, liggend=True), self.keuze)

    def onk_bkh(self):
        """PRINTEN ONKOSTENFICHES VOOR BOEKHOUDER (7630)."""
        t = self.t
        t.cls()
        t.at(0, 10).p("HERUITPRINTEN ALLE ONKOSTENREKENINGEN VR DE BOEKHOUDER")
        t.at(4, 0).p("ER WORDT OOK EEN BESTAND GEMAAKT 'Onkostenfiches' IN DIR 'I:\\platters\\JJJJ")
        t.at(6, 10).p("ER WORDT NIETS GEARCHIVEERD")
        if not self.kies():
            return
        d01 = 3112 * 100 + self.jr % 100
        while True:
            d01 = self._dag(9, "GEEF DATUM FICHES (DDMMJJ): ", d01)
            if d01 <= 0:
                return
            if datum_ok(d01):
                break
        self.d1 = d01
        t.at(12, 0).p("GEEF PATHNAAM ONKOSTENREKENINGEN:").at(12, 33)
        t.invoer(None, 46, f"c:\\nplplat\\copy31-12-{self.nd}\\plat9.bs2")
        t.at(14, 0).p("GEEF PATHNAAM ONKOSTENNOTAS:").at(14, 28)
        t.invoer(None, 46, f"c:\\nplplat\\copy31-12-{self.nd}\\plat8.bs2")
        self.ar0, self.v, self.y1 = 0, 3, 1
        with self._omleiding({"D19": self._bestand("plat9.bs2"), "D18": self._bestand("plat8.bs2")}):
            for k2 in range(1, 251):
                if k2 == 26:
                    continue
                if self.rekening(k2, 31000) is None:
                    continue
                r = self.r
                r["C"][1] = 1
                r["P"][2] = r["P"][1]
                if r["P"][1] == 0:
                    schrijf_relatie(r, f"VERFICHE BOEKHOUDER ONK {self.k00}")
                    continue
                self.onk()
        self.y1, self.v = 0, 0
        self.bkh_einde("Onkostenfiches.txt")

    def lev_bkh(self):
        """PRINTEN LEVERANCIERSFICHES VOOR BOEKHOUDER (17430)."""
        t = self.t
        while True:
            t.cls()
            t.p("PRINTEN LEVERANCIERSFICHES VOOR BOEKHOUDER")
            if not self.kies():
                return
            t.at(4, 0).p("ER WORDT OOK EEN BESTAND GEMAAKT 'Leveranciersfiches' IN DIR 'I:\\platters\\JJJJ")
            t.at(6, 10).p("ER WORDT NIETS GEARCHIVEERD")
            d01 = 3112 * 100 + self.jr % 100
            while True:
                d01 = self._dag(8, "GEEF DATUM FICHES (DDMMJJ): ", d01)
                if d01 <= 0:
                    return
                if datum_ok(d01):
                    break
            self.d1 = d01
            r = self._lev_keuze()
            if r is None:
                continue
            levnr0, levnr1, y3, periode = r
            self.y3 = y3
            if y3 == 2:
                self.periode(*periode)
            self.ar0, self.v, self.y1 = 0, 2, 1
            fout = False
            with self._omleiding({"D19": self._bestand("plat9.bs2"), "D22": self._bestand("platbh2.bs2")}):
                for k2 in range(levnr0, levnr1 + 1):
                    if self.rekening(k2, 10000) is None or self.k00 != k2:
                        t.p("FOUT in INK. Fact nrs - PROGRAMMA KAN NIET VERDER (DRUK RETURN): ")
                        t.invoer(None, 4)
                        fout = True
                        break
                    rs = self.reset_lev()
                    if rs is None:
                        fout = True
                        break
                    if self.f0 == 1 or self.p2 == 0:
                        continue
                    if self.r["P"][1] != 0:
                        self.lev()
            self.y1 = self.y3 = 0
            self.v = 0
            if not fout and self.k01:
                self.bkh_einde("Leveranciersfiches.txt")
            self.pr = Druk()
            self.k01 = 0
            return

    def _lev_keuze(self):
        """17560-17860: paden, leveranciers en periode."""
        t = self.t
        while True:
            t.at(10, 0)
            if t.invoer("GEEF PATH LEVERANC.: ", 55, f"c:\\nplplat\\copy31-12-{self.nd}\\plat9.bs2") == "0":
                return None
            while True:
                t.at(12, 0)
                if t.invoer("GEEF PATH INK.FACT.: ", 55, f"c:\\nplplat\\copy31-12-{self.nd}\\platbh2.bs2") == "0":
                    break
                while True:
                    t.at(14, 0)
                    n0 = t.invoer("GEEF LEVERANCIERNR.(REEKS=2/ ALLE=1/ 0=EINDE): ", 5)
                    if n0 == "0":
                        return None
                    if n0 == "1":
                        levnr0, levnr1 = 20000, 20999
                    elif n0 == "2":
                        while True:
                            t.at(16, 0)
                            levnr0 = t.getal("GEEF EERSTE LEVERANCIER : ", 6)
                            if not isinstance(levnr0, (int, float)) or levnr0 <= 0 or not 20000 <= levnr0 <= 20999:
                                if isinstance(levnr0, (int, float)) and levnr0 <= 0:
                                    break
                                continue
                            t.at(17, 0)
                            levnr1 = t.getal("GEEF LAATSTE LEVERANCIER: ", 6)
                            if isinstance(levnr1, (int, float)) and 20000 <= levnr1 <= 20999 and levnr1 >= levnr0:
                                break
                        else:
                            pass
                        if not isinstance(levnr0, (int, float)) or levnr0 <= 0:
                            continue
                    else:
                        try:
                            levnr0 = levnr1 = int(float(n0))
                        except ValueError:
                            continue
                        if not 20000 <= levnr0 <= 20999:
                            continue
                    while True:
                        t.at(19, 0)
                        y3 = t.getal("INK.FACTUREN (PERIODE=2 / ALLE=1 / 0=EINDE): ", 3, leeg=2)
                        if not isinstance(y3, (int, float)):
                            continue
                        break
                    if y3 == 0:
                        continue
                    if y3 == 1:
                        return int(levnr0), int(levnr1), 1, None
                    p = self._periode_vragen()
                    if p is None:
                        continue
                    return int(levnr0), int(levnr1), int(y3), p

    def _periode_vragen(self):
        """17730-17850: begin- en einddatum (MMJJ)."""
        t = self.t
        while True:
            d09 = self._dag_op(20, "GEEF BEGINDATUM PERIODE (MMJJ): ", 100 + self.d1 % 100)
            if d09 == 0:
                return None
            d6 = 10 ** 4 + d09
            if not datum_ok(d6):
                continue
            while True:
                d09 = self._dag_op(21, "GEEF EINDDATUM PERIODE (MMJJ): ", self.d1 % 10 ** 4)
                if d09 == 0:
                    break
                if not 0 < d09 // 100 <= 12:
                    continue
                md = [31, 29 if d09 % 100 % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
                d7 = md[d09 // 100 - 1] * 10 ** 4 + d09
                if not datum_ok(d7):
                    continue
                d6j, d7j = _jjjj(d6), _jjjj(d7)
                d4 = d6j % 10 ** 4 * 10 ** 4 + d6j // 10 ** 4 % 100 * 100 + d6j // 10 ** 6
                d5 = d7j % 10 ** 4 * 10 ** 4 + d7j // 10 ** 4 % 100 * 100 + d7j // 10 ** 6
                if d5 < d4:
                    continue
                return d6j, d7j

    def _dag_op(self, rij, prompt, voorstel):
        t = self.t
        while True:
            t.at(rij, 0)
            t.p(wnum(voorstel) + " " * (16 - len(wnum(voorstel)) % 16))
            d = t.getal(prompt, 6, leeg=voorstel)
            if isinstance(d, (int, float)):
                return int(d)

    def periode(self, d6, d7):
        """OPZOEKEN 1-STE & LSTE FACT IN DEZE PERIODE (18170): IFAKAmjj (D22) van de maand vóór de begindatum
        en van de eindmaand, I(2) = eerste inkomende factuur daarna."""
        m4, j4 = d6 // 10 ** 4 % 100, d6 % 10
        if m4 == 1:
            m4, j4 = 12, (9 if j4 % 10 == 0 else j4 - 1)
        self.fb0 = int(_ifaka(m4 * 10 + j4)) or 1
        if self.fb0 <= 0:
            self.fb0 = 1
        self.fe0 = int(_ifaka(d7 // 10 ** 4 % 100 * 10 + d7 % 10)) - 1
        if self.fe0 <= 0:
            self.fe0 = 1
        self.y4 = 0 if self.fe0 >= self.fb0 else 1

    def reset_lev(self):
        """RESET BLZNR & EERSTE INK FACT LOPEND BLAD (18280). None = fout (programma stopt)."""
        t, r = self.t, self.r
        p = r["P"]
        if p[1] == 0 and p[2] == 0 and p[3] == 0:
            return True  # F0 en P2 blijven zoals bij de vorige leverancier
        if p[1] == 0 and (p[2] != 0 or p[3] != 0):
            return self._fout_ink()
        self.p2 = int(p[1])
        while True:
            fi = ifact(self.p2)
            if fi is None or fi[0][5] != self.k00:
                t.at(11, 2, 78).p(f"FACT :{wnum(fi[0][1] if fi else self.p2)} BEHOORT NIET AAN DE LEVERANCIERS : "
                                  f"{wnum(self.k00)} (DRUK RETURN) : ")
                t.invoer(None, 4)
                self.f0 = 1
                return self._fout_ink()
            p2 = self.p2
            in_periode = self.y3 in (0, 1) or (
                p2 >= self.fb0 and p2 <= self.fe0 if self.y4 == 0 else not (p2 < self.fb0 and p2 > self.fe0))
            self.f0 = 3 if in_periode else 2
            self.p2 = int(fi[0][6])
            if self.f0 == 3:
                r["C"][1] = 1
                r["P"][2] = r["P"][1]
                schrijf_relatie(r, f"VERFICHE BOEKHOUDER LEV {self.k00}")
                return True
            if self.p2 == 0:
                return True

    def _fout_ink(self):
        self.t.p("FOUT in INK. Fact nrs - PROGRAMMA KAN NIET VERDER (DRUK RETURN): ")
        self.t.invoer(None, 4)
        return None

    # ------------------------------------------------------------ bedrijfsrevisor
    def revisor(self):
        """MAKEN OVERZICHT VOOR BEDRIJFSREVISOR (16280): alle uitgaande facturen in een periode van de
        klanten waarvan de naam (zonder spaties) begint met de opgegeven tekst, gezocht via KLIKEY."""
        t = self.t
        t.cls()
        t.p("MAKEN OVERZICHT VOOR BEDRIJFSREVISOR")
        if not self.kies():
            return
        while True:
            t.at(4, 0)
            p03 = t.getal("FILE LAYOUT =2 / PRINT LAYOUT=1 / EINDE=0 : ", 3)
            if not isinstance(p03, (int, float)):
                continue
            if p03 == 0:
                return
            t.at(6, 0).p("ER WORDT EEN BESTAND GEMAAKT 'KLANTNAAM.TXT' IN DIR 'C:\\wangprint\\")
            while True:
                t.at(8, 0)
                if t.invoer("GEEF PATHNAAM KLANTEN       :", 40, "I:\\platters\\plat9.bs2") == "0":
                    break
                t.at(10, 0)
                if t.invoer("GEEF PATHNAAM UITG.FACTUREN :", 40, "I:\\platters\\platbh1.bs2") == "0":
                    continue
                while True:
                    t.at(12, 0)
                    n0 = t.invoer("GEEF KLANTNAAM (0=EINDE): ", 30)
                    if n0 == "0":
                        break
                    if self.overzicht(n0, p03):
                        return

    def overzicht(self, n0, p03):
        t = self.t
        n01 = n0.rstrip().replace(" ", "")
        d = []
        for rij, kol in ((14, 0), (14, 50)):
            while True:
                t.at(rij, kol)
                x = t.getal("GEEF BEGIN- & EINDDATUM (DDMMJJ) :" if kol == 0 else None, 10)
                if not isinstance(x, (int, float)):
                    continue
                if x == 0:
                    return False
                x = int(x)
                if datum_ok(x):
                    break
            d.append(x // 100 * 10 ** 4 + (2000 if x % 100 < 80 else 1900) + x % 100)
        d4, d5 = (x % 10 ** 4 * 10 ** 4 + x // 10 ** 4 % 100 * 100 + x // 10 ** 6 for x in d)
        if d5 < d4:
            return self.overzicht(n0, p03)
        n2 = b"\x99\x99" + n01[:10].encode("latin-1")
        o = Druk()
        s, k01, l9 = 0.0, 0, 0
        for key in (b for b in dc("D19", "KLIKEY") if isinstance(b, bytes) and b[:1] != b"\xff"):
            if key[:len(n2)] > n2:
                break
            if key[:len(n2)] != n2:
                continue
            k1 = int(unpack(key[12:15], 6, False)[0]) // 10
            r = relatie(k1)
            if r is None:
                continue
            k00 = int(r["K"])
            naam = r["N_ruw"][1].decode("latin-1").rstrip().replace(" ", "")
            if naam[:len(n01)] != n01:
                continue
            p2 = int(r["P"][1])
            while p2:
                f = ufact(p2)
                fu1, fu2 = f if f else ([None] + [0] * 10, [None] + [0.0] * 6)
                if k00 != fu1[5]:
                    t.at(20, 0, 79).p("STOP FACTUUR BEHOORT NIET TOT DEZE KLANT")
                    t.invoer(None, 4)
                    return True
                p2 = int(fu1[6])
                f02 = int(fu1[2])
                f02 = f02 // 100 * 10 ** 4 + (2000 if f02 % 100 < 80 else 1900) + f02 % 100
                d2 = f02 % 10 ** 4 * 10 ** 4 + f02 // 10 ** 4 % 100 * 100 + f02 // 10 ** 6
                if d2 < d4 or d2 > d5:
                    continue
                if k01 == 0:
                    o.p(pus(P2_, " Datum ", "Faktnr", MT + "  Goed", "C", MT + "  Goed", "C", MT + "  Goed", "C",
                            MT + "   BTW", MT + "  TAX ", MT + "  Totaal", "C", MT + "  Saldo", "Bet dat", "C",
                            MT + "  Tot Saldo"))
                    k01 = 1
                f2, c3, c4, c7, cc, fu3, b, b0, tt, b4 = self.bereken(fu1, fu2)
                s = s + fu3[6]
                if p03 == 1:
                    img = P2_ if fu3[1] + fu3[2] + fu3[3] > 0 else P3_
                    o.p(pus(img, f2, fu1[1], fu3[1], c3, fu3[2], c4, fu3[3], c7, b, b0, tt, cc, fu3[6], fu1[4], b4,
                            s))
                else:
                    o.p(pus(P8_, _ddmmjjjj(f02), fu1[1], fu3[1], c3, fu3[2], c4, fu3[3], c7, b, b0, tt, cc, fu3[6],
                            _ddmmjjjj(_jjjj(fu1[4])) if fu1[4] else " ", b4, s))
                    continue
                l9 += 1
                if l9 >= 60:
                    o.hx("\f")
                    l9 = 0
        if k01 == 0:
            t.at(20, 0, 79)
            t.invoer("GEEN ENKELE KLANT VOLDOET (DRUK RETURN): ", 4)
            return True
        w = WangUit()
        w.stukken = [o.tekst().encode("latin-1", "replace").decode("cp1252", "replace")]
        lever_af(t, w.rapport(n01 or "revisor", formulier=0, kopies=1, liggend=True), self.keuze)
        return True

    # ------------------------------------------------------------ menu's
    def run(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("HERUITPRINTEN FICHES - ALAIN -")
            if not self.kies():
                return
            v09 = 0
            while True:
                if v09 == 0:
                    t.cls()
                    t.at(0, 0).p("BOEKHOUDING - ALAIN -")
                    t.at(2, 0).p("HERUITPRINTEN VAN FICHES").at(2, 30).p("4 = BEDRIJFSREVISOR")
                    t.at(3, 30).p("3 = BOEKHOUDER").at(4, 30).p("2 = GEARCHIVEERDE PAGINA'S")
                    t.at(5, 30).p("1 = LOPENDE PAGINA'S").at(6, 30).p("0 = EINDE")
                    t.at(8, 10)
                    v09 = t.getal("WELKE JOB : ", 3, leeg=0)
                    if not isinstance(v09, (int, float)) or v09 not in (0, 1, 2, 3, 4):
                        v09 = 0 if v09 in (0, "ESC") else -9
                        if v09 == 0:
                            return
                        v09 = 0
                        continue
                    if v09 == 0:
                        return
                if v09 == 4:
                    self.revisor()
                    v09 = 0
                    continue
                if v09 == 3:
                    self.boekhouder()
                    v09 = 0
                    continue
                self.v09 = v09
                r = self.job()
                if r == "printer":
                    break
                v09 = 0

    def job(self):
        """1330-1530 en de rekeningen."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 0).p("HERUITPRINTEN VAN FICHES - " + ("LOPENDE PAGINA'S" if self.v09 == 1 else
                                                        "GEARCHIVEERDE PAGINA'S"))
            t.at(2, 0).p("3 = ONKOSTEN").at(3, 0).p("2 = LEVERANCIERS").at(4, 0).p("1 = KLANTEN")
            t.at(5, 0).p("0 = EINDE").at(7, 0)
            v = t.getal("WELKE JOB (ANDERE PRINTER=-1) : ", 3, leeg=self.v)
            if not isinstance(v, (int, float)):
                continue
            self.v = v
            if v == 0:
                return None
            if v < 0:
                return "printer"
            if v not in (1, 2, 3):
                continue
            self.rekeningen()

    def rekeningen(self):
        t = self.t
        while True:
            if self.v == 1:
                t.at(16, 0, 80).at(16, 10)
                k1 = t.getal("GEEF KLIENTNR : ", 6, leeg=0)
                if not isinstance(k1, (int, float)) or k1 < 0 or k1 > 19999:
                    continue
                if k1 == 0:
                    return
                s0, rij, wat = 10000, 17, "KLIENT"
            elif self.v == 2:
                t.at(16, 0, 80).at(16, 10)
                k1 = t.getal("GEEF LEVERANCIERNR : ", 6, leeg=0)
                if k1 == 0:
                    return
                if not isinstance(k1, (int, float)) or k1 < 20000 or k1 > 20999:
                    continue
                s0, rij, wat = 10000, 18, "LEVERANCIER"
            else:
                t.at(16, 10, 70)
                k1 = t.getal("GEEF ONKOSTNR : ", 6, leeg=0)
                if k1 == 0:
                    return
                if not isinstance(k1, (int, float)) or not (410 < k1 < 420 or 1 <= k1 <= 270):
                    continue
                s0, rij, wat = 31000, 18, "ONKOST"
            self.knr = int(k1)
            if self.rekening(int(k1), s0) is None:
                continue
            n = self.r["N"]
            t.at(rij, 10).p(("OMSCHR   : " if self.v == 3 else "NAAM     : ") + n[1])
            t.at(rij + 1, 10).p("ADRES    : " + n[2])
            t.at(rij + 2, 10).p("GEMEENTE : " + self.r["N_ruw"][3][:29].decode("latin-1"))
            t.at(rij + 4 if self.v == 1 else rij + 4, 10, 69)
            y = t.getal(f"{wat} OK=RETURN / EINDE=0 : ", 3, leeg=1)
            if y != 1:
                continue
            if self.v09 == 2:
                self.archief()
                t.cls()
                continue
            if self.v == 1:
                self.klant()
            elif self.v == 2:
                self.lev()
            else:
                self.onk()


def _ifaka(f4):
    """OPHALEN INKOMEND FACTUURBOEK (18530): I(2) van IFAKAmjj op D22."""
    try:
        i = [x for x in dc("D22", f"IFAKA{f4:03d}") if isinstance(x, float)]
    except (KeyError, ValueError):
        return 0
    return i[1] if len(i) > 1 else 0


def _jjjj(d):
    """DATUM CONVERSIE - 2 (6310): DDMMJJ -> DDMMJJJJ."""
    d = int(d)
    return d // 100 * 10 ** 4 + (2000 if d % 100 < 80 else 1900) + d % 100


def _ddmmjjjj(d):
    """CONVERT ... (########) en dan DD/MM/JJJJ (17270)."""
    v = f"{int(d):08d}"
    return v[:2] + "/" + v[2:4] + "/" + v[4:]


def _regel(pad, nr, breed):
    """OPHALEN GEVONDEN FICHE FILES (7070): de nr-de regel (gescheiden door CR/LF), de eerste `breed` tekens."""
    try:
        with open(pad, "rb") as f:
            delen = f.read().split(b"\r\n")
    except OSError:
        return ""
    if len(delen) < nr:
        return ""
    s = delen[nr - 1][:breed].decode("latin-1")
    if s[:1] == "\n":
        s = " " + s[1:]
    return s


def start(t, d):
    Verfiche(t, int(d.datum.strftime("%d%m%y"))).run()


def automatisch(t, d1, qj):
    """AUTOMATISCH VERZAMELEN FICHES VOOR BOEKHOUDER (20720, QJ<>0, vanuit PREAFSL/INVESTLI):
    kopie van de platters na afsluiten december, alle leveranciersfiches (inkomende facturen van het jaar)
    en alle onkostenfiches, bewaard als Leveranciersfiches.txt / Onkostenfiches.txt in I:/platters/JJJJ
    (hier SERVER2012/nplplatv6/platters/JJJJ), zonder printout. False = fout (terug naar het menu)."""
    v = Verfiche(t, d1)
    v.keuze, v.pr, v.alles = 4, Druk(), Druk()
    v.jr, v.nd = int(qj), f"{int(qj):04d}"
    d01 = 3112 * 100 + v.jr % 100
    if not v.kopieer_platters():
        return False
    v.d1 = d01
    # leveranciersfiches (20850)
    v.y3 = 2
    v.periode(_jjjj(10 ** 4 + 10 ** 2 + d01 % 100), _jjjj(10 ** 4 + d01 % 10 ** 4))
    v.ar0, v.v, v.y1 = 0, 2, 1
    with v._omleiding({"D19": v._bestand("plat9.bs2"), "D22": v._bestand("platbh2.bs2")}):
        for k2 in range(20000, 21000):
            if v.rekening(k2, 10000) is None or v.k00 != k2:
                t.p("FOUT in INK. Fact nrs - PROGRAMMA KAN NIET VERDER (DRUK RETURN): ")
                t.invoer(None, 4)
                return False
            if v.reset_lev() is None:
                return False
            if v.f0 == 1 or v.p2 == 0:
                continue
            if v.r["P"][1] != 0:
                v.lev()
    v.y1 = v.y3 = 0
    if v.k01:
        v.bkh_einde("Leveranciersfiches.txt", afdruk=False)
    v.pr = Druk()
    v.k01 = 0
    # onkostenfiches (21240)
    v.ar0, v.v, v.y1 = 0, 3, 1
    with v._omleiding({"D19": v._bestand("plat9.bs2"), "D18": v._bestand("plat8.bs2")}):
        for k2 in range(1, 251):
            if k2 == 26:
                continue
            if v.rekening(k2, 31000) is None:
                continue
            r = v.r
            r["C"][1] = 1
            r["P"][2] = r["P"][1]
            if r["P"][1] == 0:
                schrijf_relatie(r, f"VERFICHE BOEKHOUDER ONK {v.k00}")
                continue
            v.onk()
    v.y1 = v.v = 0
    v.bkh_einde("Onkostenfiches.txt", afdruk=False)
    return True
