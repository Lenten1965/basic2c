"""
AL 17 - PROEFBALANS Y2K (BELAST0, D52, "Opmaken belastingsaangifte - ALAIN - 'BELAST0' - NR 17 - MENU.AL").

Zoals global5:
  RETURN = proefbalans: onkostenrekeningen 26-270 (D19 sector I+31000, S(3) vorig jaar / S(4) lopend jaar),
           uitgaande factuurboeken UFAKAmj (D23) van januari tot de maand van de datum (+ kasboek AKAS00x bij een
           niet afgesloten maand + de facturen van het lopend blad), inkomende factuurboeken IFAKAmj (D22, goederen
           U(6)+U(18), + lopend blad) en AANKOP0j (D22): ontvangsten (251), KN (252), aankopen goederen (256) en
           onderaanneming (257) worden berekend en in de rekeningen 251-260 weggeschreven (S(4), werkkopie);
           dan forfait BTW en fortuinstoestand (FINBKA0/1 op D18 + de nog niet verwerkte lijnen).
  2      = bedragen vorig/lopend jaar per onkostenrekening inbrengen (1 = einde + overzicht van de rekeningen).
  -1     = andere printer, 0 = einde.
Vanuit PREAFSL (QJ = jaar) zonder vragen, bewaard als "Proefbalans.txt" in I:\\platters\\JJJJ.
"""
import os

from .. import config
from ..gemeen import cnv, druk_return, kies_uitvoer, lever_af, pus, wnum
from ..platters import open_platter, schrijf_da
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E2 = 2
E_S = "EURO"
MAANDEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
P1 = ("  ################  ##################### !-##,###,###.##!              !-##,###,###.##!              "
      "! ##### ####")
P2 = ("  ################  ##################### !              !-##,###,###.##!              !-##,###,###.##"
      "! ##### ####")
P3 = "    ################  !-##,###,###.##!              !-##,###,###.##!              ! ####"
P4 = "    ################  !              !-##,###,###.##!              !-##,###,###.##! ####"
P5 = "    ################  !-##,###,###.##!-##,###,###.##!              !-##,###,###.##!"
P6 = " ##### ! ####### ! ###################### !-##,###,###.##- !-##,###,###.## ################"
A8 = "_" * 55
A9 = "*" * 55


def _e2b(v):
    return wround(v * E0, 0)


def _b2e(v):
    return wround(v / E0, 2)


def _munt(lst, idx, e):
    """IF E=E1 ... : IF E=0 THEN BFR -> EURO, anders EURO -> BFR, voor de indices idx."""
    if e == E1:
        return lst
    f = _b2e if e == 0 else _e2b
    for i in idx:
        lst[i] = f(lst[i])
    return lst


def datum_ok(d09):
    j, d, m = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m <= 12:
        return False
    md = list(MAANDEN)
    md[1] = 29 if j % 4 == 0 else 28
    return 0 < d <= md[m - 1]


class Rek:
    """Onkostenrekening D19 sector L: K, N$(6)30, C$8, T$48; S() = UNPACK(+#########) N$(5)."""

    def __init__(self, i):
        self.i, self.L = i, i + 31000
        self.lees()

    def lees(self):
        w, _ = open_platter("D19").waarden(self.L)
        self.w = list(w)
        self.K = float(w[0])
        self.n1 = bytes(w[1]).ljust(30)[:30]
        self.S = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.T2 = [None] + unpack(bytes(w[8]).ljust(48)[45:48], 2)[:3]
        self.e = int(self.T2[2])

    def bedragen(self, s01=3):
        """S() met EURO KOMMA (S01 tot 4, zonder 2) en omgerekend naar euro (S01 tot 4, zonder 2)."""
        s = list(self.S)
        idx = [u for u in range(s01, 5) if u != 2]
        if self.e == 1:
            for u in idx:
                s[u] = s[u] / 100
        return _munt(s, idx, self.e)

    def slot(self):
        return bytes(self.w[3]).ljust(30)[29:30]

    def bewaar(self, s3=None, s4=None, reden=""):
        """S(3)/S(4) (in euro) terug in de munt van de rekening, N$(3) positie 30 = "z"."""
        s = list(self.S)
        for u, v in ((3, s3), (4, s4)):
            if v is None:
                continue
            if self.e != E1:
                v = _e2b(v) if self.e == 0 else _b2e(v)
            s[u] = v * 100 if self.e == 1 else v
        w = list(self.w)
        w[1] = self.n1
        n3 = bytes(w[3]).ljust(30)
        w[3] = n3[:29] + b"z" + n3[30:]
        w[5] = pack(s[1:7], 9, True)
        schrijf_da("D19", self.L, w, reden)
        self.lees()


class Belast0:
    def __init__(self, t, d1, qj=0):
        self.t, self.d1, self.qj = t, d1, qj
        self.t0 = int(config.station().get("terminal", 1))
        self.t9 = pack([self.t0], 2)
        self.keuze = 0
        self.w = Druk()
        c = dc("D18", "FINCODE")
        self.c1 = [None] + [bytes(x).ljust(5)[:5] for x in c[99:198]]

    # ---------------------------------------------------------------- menu
    def run(self):
        t = self.t
        while True:  # 970
            t.cls()
            t.at(0, 10).p("UITPRINTEN VAN BELASTINGSAANGIFTE - ALAIN - ")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return
            i = 0
            while True:  # 1020
                t.at(4, 0, 79)
                x = t.getal("INBR GEG BEL VORIG JAAR=2/ BEL AANG=RETURN/ EINDE=0/ ANDERE PRINTER=-1 : ", 3, leeg=1)
                if not isinstance(x, (int, float)):
                    continue
                x = int(x)
                if x == 0:
                    return
                if x < 0:
                    break
                if x == 3:
                    continue
                if x == 2:
                    i = self.inbrengen(i)
                    continue
                if self.proefbalans():
                    self.lever()
                return

    def lever(self):
        if not self.w.leeg():
            lever_af(self.t, self.w.wang().rapport("belast0", formulier=0, kopies=1, liggend=True), self.keuze)

    # ---------------------------------------------------------------- vergrendelen
    def bezet(self, rek):
        """OPH & BEZ PLAATSEN ONKOST (5410): een rekening die door een andere terminal bezet is."""
        while True:
            z = rek.slot()
            if z in (b"z", self.t9):
                return
            t8 = 0 if z == b"b" else unpack(z, 2)[0]
            if t8 == self.t0:
                return
            self.t.at(20, 10).p(f"ONK. {int(rek.K)} BEZET DR TERM {wnum(t8)} (DRUK RETURN) : ")
            self.t.invoer(None, 2)
            rek.lees()

    # ---------------------------------------------------------------- proefbalans
    def datum(self):
        d1 = self.d1
        self.m = d1 % 10 ** 4 // 100
        self.j = d1 % 10
        self.j1 = d1 % 100 + 2000

    def nieuwe_datum(self, tekst=None):
        """1340: GEEF NIEUWE DATUM; False = terug naar de keuze (1020)."""
        t = self.t
        if tekst:
            t.p(tekst)
        while True:
            t.p("")
            t.p(wnum(self.d1))
            d09 = t.getal("GEEF NIEUWE DATUM (ddmmjj) / EINDE=0 : ", 7, leeg=self.d1)
            if not isinstance(d09, (int, float)):
                continue
            d09 = int(d09)
            if d09 == 0:
                return False
            if datum_ok(d09):
                self.d1 = d09
                return True

    def proefbalans(self):
        t = self.t
        u3, u4, us = [0.0] * 271, [0.0] * 271, [b" " * 30] * 271
        i1 = 0.0
        t.cls()
        for i in range(26, 271):  # 1110
            t.at(22, 0, 10).p(wnum(i))
            rek = Rek(i)
            s01 = 1 if 147 < i < 154 else 3
            s = rek.bedragen(s01)
            u3[i], u4[i], us[i] = s[3], s[4], rek.n1
            if 147 < i < 154:
                i1 += s[1]
        self.u3, self.u4, self.us, self.i1 = u3, u4, us, i1
        while True:  # 1250
            t.cls()
            self.datum()
            r = self.uitgaand()
            if r is True:
                break
            if r is None or not self.nieuwe_datum(r):
                return False
        if not self.inkomend():
            return False
        self.afdrukken()
        return True

    def ufaka(self, m):
        return [None] + [float(x) for x in dc("D23", f"UFAKA{m * 10 + self.j:03d}")[:28]]

    def uitgaand(self):
        """1260-1860: True = ok, tekst = nieuwe datum vragen (met die melding), None = einde."""
        t, u4 = self.t, self.u4
        m = self.m
        u = self.ufaka(m)
        if not (u[26] > 0 or m == 12):
            return "MAAND NIET GEOPEND"
        t.p("OPHALEN ALLE UITG FACTBK TOT VANDAAG")
        u2 = [None] + [0.0] * 28
        a6 = 0
        for i in range(1, m + 1):
            t.p(f"UFAKA{i * 10 + self.j:03d}")
            u = self.ufaka(i)
            if u[26] > 0:
                a6 = 1
            if u[26] < 0 and a6 == 1:
                a6 = 2
                break
            u1 = _munt(list(u), range(1, 25), u[25])
            for k in range(1, 29):
                u2[k] += u1[k]
        if a6 == 2:
            t.p("\n")
            return "DATUM IS NIET OK"
        if u[26] >= 0:  # 1590: kasboek bij een niet afgesloten maand
            g4 = g5 = g6 = 0.0
            naam = f"AKAS{2 if m % 2 == 0 else 1:03d}"
            p = open_platter("D23")
            b, e = p.catalogus()[naam]
            try:
                _, s = p.waarden(b)
                while s <= e:
                    s0, s = p.waarden(s)
                    s3 = _munt([None] + [float(x) for x in s0[:10]], range(4, 11), int(s0[2]))
                    g4 += s3[4]
                    g5 += s3[5]
                    g6 += s3[6]
            except ValueError:
                pass
            u2[21] += g4
            u2[23] += g5
            u2[24] += g6
            if u2[21] + u2[22] + u2[23] + u2[24] == 0:
                druk_return(t, "NOG GEEN KASVERKOPEN INGEBRACHT !!!", 22, 0)
                return None
        u4[251] = sum(u2[k] for k in (2, 3, 4, 5, 6, 7, 8, 21, 22, 23, 24))
        u4[252] = sum(u2[k] for k in range(12, 19))
        f0 = int(u[28]) % 10 ** 5
        t.p("")
        if int(u[27]) != f0:
            t.p("OPHALEN LAATSTE UITG FACT")
            for i in range(int(u[27]), f0):
                h0 = sum(self.uitg_factuur(i))
                if h0 < 0:
                    u4[252] += h0
                else:
                    u4[251] += h0
            t.p("")
        return True

    def uitg_factuur(self, i):
        """OPHALEN UITGAANDE FACTUUR - NIEUWE STRUCTUUR (5320): F2(1..3)."""
        w, _ = open_platter("D23").waarden(i // 4 + 10000)
        fu = bytes(w[i % 4]).ljust(60)
        fu1 = unpack(fu[:30], 6)
        fu2 = unpack(fu[30:60], 9, True)
        e6 = int(fu1[8])
        f2 = [fu2[0], fu2[1], fu2[2]]
        if e6 == 1:
            f2 = [x / 100 for x in f2]
        return _munt([None] + f2, (1, 2, 3), e6)[1:]

    def ink_factuur(self, i):
        """OPHALEN INKOMENDE FACTUUR - NIEUWE STRUCTUUR (5040) + 4840-4910: (goederen, onderaanneming)."""
        w, _ = open_platter("D22").waarden(i // 2 + 10000)
        fi = bytes(w[i % 2]).ljust(112)
        fi1 = unpack(fi[:42], 6)
        fi2 = unpack(fi[42:112], 9, True)
        e8 = int(fi1[7]) % 10
        f2 = [fi2[3], fi2[4], fi2[5]]
        if e8 == 1:
            f2 = [x / 100 for x in f2]
        f2 = _munt([None] + f2, (1, 2, 3), e8)[1:]
        codes = (int(fi1[8]) // 10 ** 3, int(fi1[8]) % 10 ** 3, int(fi1[9]) // 10 ** 3)
        a0 = a1 = 0.0
        for c, v in zip(codes, f2):
            if c < 1:
                continue
            if c <= 24:
                a0 += v
            elif c == 404:
                a1 += v
        return a0, a1

    def ifaka(self, m):
        return [None] + [float(x) for x in dc("D22", f"IFAKA{m * 10 + self.j:03d}")[:28]]

    def inkomend(self):
        """1920-2430."""
        t = self.t
        a4 = a5 = 0.0
        t.p("OPHALEN ALLE INK FACTBK TOT VANDAAG")
        ii = None
        for m in range(1, self.m + 1):
            t.p(f"IFAKA{m * 10 + self.j:03d}")
            ii = self.ifaka(m)
            e7 = int(abs(ii[4]) // 10 ** 4)
            i1 = _munt(list(ii), range(5, 29), e7)
            a4 += i1[6] + i1[18]
        t.p("")
        if ii[2] != ii[3]:
            t.p("OPHALEN LAATSTE INK FACT")
            for i in range(int(ii[3]), int(ii[2])):
                a0, a1 = self.ink_factuur(i)
                a4 += a0
                a5 += a1
        a = [None] + [float(x) for x in dc("D22", f"AANKOP{self.j:02d}")[:49]]
        a1_ = _munt(list(a), list(range(6, 30)) + [47], a[3])
        a2 = sum(a1_[k] for k in range(6, 30))
        a3 = a1_[47]
        i2 = self.ifaka(self.m)
        t.p("")
        t.p(f"IFAKA{self.m * 10 + self.j:03d}")
        if not a[4] >= i2[2] - 1:
            t.p("OPHALEN LAATSTE INK FACT")
            for i in range(int(a[4]), int(i2[2])):
                a0, a1 = self.ink_factuur(i)
                a2 += a0
                a3 += a1
        if abs(a4 + a5 - (a2 + a3)) > 1:
            druk_return(t, "VERSCHIL IN GOEDEREN TS AANKOOPBOEK EN SPLITSEN GOEDEREN", 22, 0)
            return False
        t.p("")
        self.u4[256], self.u4[257] = a2, a3
        return True

    def afdrukken(self):
        """2470-4220."""
        t, w, u3, u4, us = self.t, self.w, self.u3, self.u4, self.us
        j1 = self.j1
        bl0 = 60
        w.hx("\n\n\n")
        w.t("PROEFBALANS - ALAIN - ", wnum(j1), "  DATUM", wnum(self.d1)).tab(43).t("UITG ", wnum(j1 - 1))
        w.tab(58).t("INK  ", wnum(j1 - 1)).tab(73).t("UITG ", wnum(j1)).tab(89).t("INK  ", wnum(j1))
        w.tab(105).p("!! KASBOEK !!")
        w.p(A8 + A8)

        def u_(i):
            return _txt(us[i][:7]), _txt(us[i][8:30])

        w.p(pus(P2, "ONTVANGSTEN", ".", u3[251], u4[251], 251))
        w.p(pus(P1, "UITG KN", ".", u3[252], u4[252], 252))
        w.p(pus(P1, "UITG COMM", "NOTA'S", u3[253], u4[253], 253))
        w.p(pus(P1, "BEGINSTOCK", ".", u3[254], u4[254], 254))
        w.p(pus(P2, "EINDSTOCK", ".", u3[255], u4[255], 255))
        w.p(pus(P1, "AANKOPEN GOED", ".", u3[256], u4[256], 256))
        w.p(A8 + A8)
        t3 = u3[251] + u3[252] + u3[253] - u3[254] + u3[255] - u3[256]
        t4 = u4[251] + u4[252] + u4[253] - u4[254] + u4[255] - u4[256]
        w.p(pus(P2, "BRUTOWINST", ".", t3, t4))
        w.p(pus(P2, "VIN AUTO", ".", u3[258], u4[258], 258))
        w.p(pus(P2, "VIN ELEKTR", ".", u3[259], u4[259], 259))
        w.p(pus(P2, "VIN TEL", ".", u3[260], u4[260], 260))
        t3 += u3[258] + u3[259] + u3[260]
        t4 += u4[258] + u4[259] + u4[260]
        for i in range(232, 240):
            w.p(pus(P2, *u_(i), -u3[i], -u4[i], i))
            t3 -= u3[i]
            t4 -= u4[i]
        w.p(A8 + A8)
        w.p(pus(P2, "BRUTOWINST", ".", t3, t4, "T3", "T4"))
        w.p(A9 + A9)
        w.p(pus(P1, "ONDERAANNEMING", ".", u3[257], u4[257], 257))
        t6, t7 = u3[257], u4[257]
        w.p(pus(P1, "B.K.I.", "15%.", u3[261], u4[261], 261))
        t6 += u3[261]
        t7 += u4[261]
        ln0 = 30
        va0 = la0 = 0.0
        for i in range(27, 210):  # 2800
            if 140 <= i <= 145:
                va0 += u3[i]
            elif 148 <= i <= 153:
                la0 += u4[i]
            if us[i][:1] == b"." or i == 172:
                continue
            t0s = "*" if i == 209 else " "
            w.p(pus(P1, *u_(i), u3[i], u4[i], i, t0s))
            ln0 += 1
            if ln0 >= bl0:  # VERVOLG PAG
                w.hx("\x0c")
                w.hx("\n\n\n")
                ln0 = 4
            if i == 209:
                continue
            t6 += u3[i]
            t7 += u4[i]
        if va0 == 0:
            t.cls()
            t.p("GEEN AFSCHR. VORIG JAAR? ")
            t.p("Lijst OUDE nog lopende investeringen reeds geprint !")
            t.invoer("Druk return : ", 2)
        if la0 == 0:
            t.cls()
            t.p("GEEN AFSCHR. LOPEND JAAR? ")
            t.p("Lijst investeringen lopend jaar geprint !")
            t.invoer("Druk return : ", 2)
        t3 -= t6
        t4 -= t7
        w.p(A8 + A8)
        w.p(pus(P1, "ALG ONKOSTEN", "TOTAAL", t6, t7, "T6", "T7"))
        w.p(A8 + A8)
        w.p(pus(P1, "NETTO WINST", ".", t3, t4, "T3", "T4"))
        w.hx("\x0c")
        # 3070 wegschrijven vaste gegevens
        for i in range(251, 261):
            rek = Rek(i)
            self.bezet(rek)
            rek.bewaar(s4=u4[i], reden=f"BELAST0 rekening {i}")
        # 3210 proef BTW
        w.tab(30).p("FORFAIT BTW")
        w.hx("\n\n")
        w.p(A9 + A9)
        w.hx("\n\n")
        w.p(pus(P3, "AANKOPEN", u3[256] + u3[254] - u3[255], u4[256] + u4[254] - u4[255]))
        b3 = wround((u3[256] + u3[254] - u3[255]) * 1.14, E2)
        b4 = wround((u4[256] + u4[254] - u4[255]) * 1.14, E2)
        w.p(pus(P4, "ZAKENCIJFER UIT AANK", b3, b4, "1.14"))
        w.p(pus(P3, "ONDERAANNEMING", u3[257], u4[257]))
        w.p(pus(P4, "ZAKENCIJF ONDERAANNEMING", wround(u3[257] * 1.1, E2), wround(u4[257] * 1.1, E2), "1.1"))
        w.p(pus(P3, "PROD LONEN", u3[71], u4[71], "2.3"))
        w.p(pus(P3, "NIET PROD LOON", u3[72], u4[72], "1.1"))
        b0 = wround(u3[71] * 2.3 + u3[72] * 1.1, E2)
        b1 = wround(u4[71] * 2.3 + u4[72] * 1.1, E2)
        w.p(pus(P4, "ZAKENCIJFER UIT LOON", b0, b1))
        w.p(A8 + A8)
        w.hx("\n")
        b3 += wround(u3[257] * 1.1, E2) + b0
        b4 += wround(u4[257] * 1.1, E2) + b1
        w.p(pus(P4, "FORFAIT INKOMST", b3, b4))
        w.p(pus(P4, "WERKELIJKE INK", u3[251] + u3[252], u4[251] + u4[252]))
        w.hx("\n")
        w.p(pus(P3, "VERSCHIL +=TEVEEL", u3[251] + u3[252] - b3, u4[251] + u4[252] - b4))
        w.hx("\n")
        w.p(A9 + A9)
        w.hx("\n")
        self.fortuin(t4)

    def fortuin(self, t4):
        """PROEF FINANC. TOESTAND (3460-4220)."""
        t, w, u4 = self.t, self.w, self.u4
        b5s, b5 = ("FINBKA0", 24900) if self.d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        z = [None] + [float(x) for x in dc("D18", b5s)[:40]]
        z1 = _munt(list(z), range(6, 37), z[37])
        if z[3] - z[4] >= 1:
            t.p("OPHALEN LAATSTE LIJNEN FINB")
            p = open_platter("D18")
            for i in range(int(z[4]), int(z[3])):
                l4, l6 = i % 10 ** 3 // 10 + b5, i % 10
                dd = [None] + unpack(bytes(p.waarden(l4)[0][l6]).ljust(24)[:24], 7, True)[:6]
                e4 = int(dd[6])
                d5 = dd[5] / 100 if e4 == 1 else dd[5]
                if e4 != E1:
                    d5 = _e2b(d5) if e4 == 0 else _b2e(d5)
                c2 = self.c1[int(dd[4])] if 1 <= dd[4] <= 99 else b"     "
                h1, h3 = _cijfers(c2[:1]), _cijfers(c2[2:4])
                h2, h4 = c2[1], c2[4]
                for h, teken in ((h1, h2), (h3, h4)):
                    if h < 1:
                        continue
                    if teken == 45:
                        z1[h + 25] -= d5
                    else:
                        z1[h + 15] += d5
            t.p("")
        w.tab(30).p("FORTUINSTOESTAND")
        w.hx("\n")
        w.p(A9 + A9)
        w.p(pus(P5, "TOESTAND", "1 JANUARI", cnv(self.d1, "######"), "VERSCHIL"))
        w.p(A8 + A8)
        w.hx("\n")
        for naam, k in (("STAND KAS", 7), ("STAND PC", 8), ("STAND FORT.SP", 9), ("STAND FORTIS", 10),
                        ("STAND BR", 11), ("TE GOED KL", 12), ("STAND TRANSF", 13)):
            w.p(pus(P5, naam, z1[k], z1[k] + z1[k + 10] + z1[k + 20], z1[k + 10] + z1[k + 20]))
        x1 = sum(z1[k] for k in range(7, 14))
        x2 = x1 + sum(z1[k] for k in range(17, 24)) + sum(z1[k] for k in range(27, 34))
        x0 = x2 - x1
        w.p(A8 + A8)
        w.p(pus(P5, "TOT BEZIT", x1, x2, x0))
        w.hx("\n")
        w.p(pus(P5, "TE BET LEV", -z1[14], -z1[14] - z1[24] - z1[34], -z1[24] - z1[34]))
        w.p(pus(P5, "TE BET ONK", -z1[15], -z1[15] - z1[25] - z1[35], -z1[25] - z1[35]))
        w.p(pus(P5, "LENING FORTIS", 0, u4[192], u4[192]))
        x1 = x1 - z1[14] - z1[15]
        x2 = x2 - z1[14] - z1[15] + u4[191] - z1[24] - z1[34] - z1[25] - z1[35]
        x0 = x2 - x1
        w.p(A8 + A8)
        w.p(pus(P5, "TOT BEZIT", x1, x2, x0))
        w.hx("\n")
        w.p(pus(P5, "INVENTARIS", u4[254], u4[255], u4[254] - u4[255]))
        x1 += u4[254]
        x2 += u4[255]
        i0 = sum(u4[k] for k in range(140, 154))
        w.p(pus(P5, "AFSCHRIJVINGEN", ".", i0, -i0))
        w.p(pus(P5, "INVESTERING", ".", self.i1, self.i1))
        w.p(A8 + A8)
        x2 = x2 - i0 + self.i1
        x0 = x2 - x1
        w.p(pus(P5, "TOT BEZIT", x1, x2, x0))
        w.hx("\n")
        w.p(pus(P5, "WINST", ".", -t4, -t4))
        w.p(pus(P5, "PRIVAAT", z1[6], z1[6] + z1[16] + z1[26], z1[16] + z1[26]))
        w.p(pus(P5, "BELAST", ".", u4[210] + u4[215], u4[210] + u4[215]))
        w.p(A8 + A8)
        w.hx("\n")
        x2 = x2 - t4 + z1[6] + u4[210] + u4[215]
        x0 = x2 - x1
        w.p(pus(P5, "SALDO (-=OVER)", x1, x2, x0))
        w.hx("\x0c")

    # ---------------------------------------------------------------- inbrengen
    def inbrengen(self, i):
        """INBRENGEN RESULTATEN VORIG JAAR (4340). Geeft de laatste I terug."""
        t = self.t
        while True:
            t.p("")
            v = t.getal(wnum(i) + "ONK NR INBR=NR(26-270)/EINDE=0/EINDE+PRINTOUT=1 : ", 4, leeg=i)
            if not isinstance(v, (int, float)):
                continue
            i = int(v)
            if i == 0:
                return i
            if i == 1:
                self.overzicht()
                return i
            if not 26 <= i <= 270:
                continue
            rek = Rek(i)
            self.bezet(rek)
            if i > 250 and rek.n1[8:9] != b" ":
                n = t.invoer("TEKST", 22, _txt(rek.n1[8:30]).rstrip())
                rek.n1 = rek.n1[:8] + n.encode("latin-1", "replace")[:22].ljust(22)
            s = rek.bedragen(3)
            naam = _txt(rek.n1)
            s3 = self._bedrag(naam + " BERDAG VOR JAAR (" + E_S + "):" + wnum(s[3]), s[3])
            s4 = self._bedrag(naam + " BERDAG LOP JAAR (" + E_S + "):" + wnum(s[4]), s[4])
            rek.bewaar(s3=s3, s4=s4, reden=f"BELAST0 inbrengen {i}")
            i += 1

    def _bedrag(self, tekst, voorstel):
        t = self.t
        while True:
            t.p(tekst)
            v = t.getal("NIEUW BEDRAG", 14, leeg=voorstel)
            if isinstance(v, (int, float)):
                return float(v)

    def overzicht(self):
        """UITPRINTEN OVERZICHT ONKOSTEN (4540)."""
        w = Druk()
        w.p(pus(P6, "ONK NR", "BOEKH NR", "TEKST - ALAIN -", "VOR JAAR", "LOP JAAR"))
        w.hx("\n")
        s03 = s04 = 0.0
        for i in range(26, 271):
            rek = Rek(i)
            n1 = rek.n1
            if n1[:1] == b"." and n1[8:9] == b"." and rek.S[3] == 0 and rek.S[4] == 0:
                continue
            t0s = " "
            t0s = {27: "ONK OP AANGIFTE", 210: "NIET OP AANGIFTE", 232: "INKOMSTEN", 251: "VASTE GEGEVENS"}.get(i, t0s)
            s = rek.bedragen(3)
            w.p(pus(P6, rek.K, _txt(n1[:7]), _txt(n1[8:30]), s[3], s[4], t0s))
            s03 += s[3]
            s04 += s[4]
        w.p(pus(P6, " ", " ", "TOTAAL", s03, s04, " "))
        w.hx("\x0c")
        lever_af(self.t, w.wang().rapport("belast0_onkosten", formulier=0, kopies=1, liggend=True), self.keuze)


def _txt(b):
    return bytes(c if c >= 0x20 else 0x20 for c in b).decode("latin-1")


def _cijfers(b):
    """CONVERT STR(C2$,..) TO H (een niet-getal geeft hier 0 i.p.v. een fout)."""
    try:
        return int(b.decode("latin-1").replace(" ", "") or "x")
    except ValueError:
        return 0


def start(t, d):
    Belast0(t, int(d.datum.strftime("%d%m%y"))).run()


def automatisch(t, d1, map_):
    """Vanuit PREAFSL (QJ <> 0): proefbalans zonder vragen, bewaard als Proefbalans.txt in map_."""
    b = Belast0(t, d1, qj=1)
    if b.proefbalans():
        b.w.bewaar(os.path.join(map_, "Proefbalans.txt"))
        return True
    return False
