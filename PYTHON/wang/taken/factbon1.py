r"""
BH 34 - MAKEN FACTUREN KLIENTEN BONS (FACTBON1, D52, "- ALAIN - D52 -'FACTBON1'- NR 34").

Zoals global5 (S00=1 nieuwe structuur D23, E1=1 euro, FR0=1 Europese overschrijving, PN5=5 formulier 5,
B66=2 automatische printer: D=7 = per factuur een tekstbestand UFCnnnnn.TXT):
  * factuurdatum, uitgaand factuurboek UFAKAmmj (U(28) = F9*10^5 + F0), STAT, FACMAIL en financieel dagboek;
  * per factuur een of meer leveringsbons van dezelfde klant (bonhoofd D1D, bonlijnen D1E, betalingen uit het
    kasboek D1F): bestelling, bonnr/datum, per bonlijn aantal, tekst, prijs, bedrag en btw-code, verkoopcode
    (vragen als de lijn er geen heeft), recupel, kortingen, attestdatum (code 1), betalingen (contant, cheque,
    betaalkaart) en het saldo, bedrag in letters (C(7) tiental 1), boodschap (RECLAME), btw-vermeldingen
    en de overschrijving; meer dan 25 lijnen = vervolgpagina;
  * bons van de klanten met de naam N01$(1) (DATA-regel 0540 van de bron) worden verzameld op 1 factuur
    voor klant 4000;
  * per lijn de factuurstatistiek (D24 cijfers / D25 tekst, CHANGE 60) en de verkoopfile van de
    voortverkoper (A#nnnnn, zoals INVERKGR in de werkkopie);
  * boeken: bonhoofd (factuurcode 9, B(1) = factuurnr, CHANGE 12), vorige factuur van de klant FU1(6) = F0,
    nieuwe factuur (D23, CHANGE 23), klant S(4..6), P(1..3), P(10), C(8) (CHANGE 9), FACMAIL, dagboeklijn 61
    (per 99.999,99) en de betalingen (31..35 / 76, betaalkaart 34), U(28) + 1.
Het factuurbestand gaat naar UITGFACT in de SERVER2012-kopie (in global5 J:\UITGFACT, nooit naar J:) en wordt
op het einde met WANGprint /f=5 als PDF afgedrukt (behalve bij klanten met "enkel per e-mail").
Afwijkingen zoals bij KLIFAK5: het bezet zetten (STAT, FACMAIL, dagboek, klant) wordt niet nagebootst en
"ANDERE PRINTER=-1" vraagt enkel opnieuw (facturen gaan naar de vaste factuurprinter). Enkel bons op de D1D-kopie (+ werkkopie-overlay):
bons die de Python-BNLEVC5 in de werkkopie (bons\*.json) maakte, worden hier nog niet gevonden.
STOP in global5 = melding en terug naar het menu.
"""
import math
from decimal import Decimal

from ..gemeen import cnv, druk_return, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .klifak5 import FC0_S, T7_S, T8_S, Fdruk, Klifak5, _b2e, _bron_waarden, _e2b, _frac, _s, _v
from .uitreks5 import datum_ok

E0, E1, D9, E2 = 40.3399, 1, 1, 2
E_S, E8 = "EURO", 1000
ST01 = ST02 = 2000
PN5 = 5
TB2, TB3 = 18, 7
E1S2 = "€-#,###,###.##"  # E1$(2) = HEX(8B) & "-#,###,###.##"

B9_S = [None, " ", "Fortis", " ", " ", " ", " ", " ", "Cheque", "Contant", "Betaalkaart"]


def _bron_teksten(regel):
    """De teksten tussen aanhalingstekens van een regel van de FACTBON1-bron (klantnamen staan niet in de code)."""
    import os
    import re
    from .. import config
    pad = os.path.join(config.BRON_MAP, "SRC", "D52", "FACTBON1.TXT")
    try:
        with open(pad, encoding="latin-1") as f:
            for r in f:
                if r.startswith(regel + " "):
                    return re.findall(r'"([^"]*)"', r)
    except OSError:
        pass
    return []


N01_S = [None] + (_bron_teksten("0540") + [" "] * 5)[:5]
K1 = [None, 4000, 0, 0, 0, 0]
T6_S = [None, " HONDERD", " DUIZEND", " MILJOEN"]

I4750 = "            ################   FACTUUR NR: #####              ##,##,##"
I5760 = ("            ####   ##########################################                       "
         "###,###.##   ###,###.##  #")
I6470 = "                                                        ###############                          ###,###.##"
I7670 = "                #=#####     #=#####     #=#####             #######################"
I7680 = "             ###,###.##  ###,###.##  ###,###.## ####,###.##"
I7700 = " ###,###.##"
I11750 = "              #############################################"


class _Stop(Exception):
    pass


def _m1(x):
    """MOD(x,1) zoals de Wang (x - INT(x)), exact."""
    d = Decimal(repr(float(x)))
    return d - math.floor(d)


def letters_fb(t2, e_s=E_S):
    """GETAL IN CIJFERS OMZETTEN IN LETTERS (10800), zoals FACTBON1 (geen 'MIN', ' KOMMA ' bij 1..19)."""
    uit = []
    t9 = [0] * 10
    for i in range(1, 8):
        t9[i] = int(_m1(Decimal(repr(float(t2))) / 10 ** i) * 10)
    k9 = _m1(t2)
    if k9 != 0:
        fr = _m1(abs(Decimal(repr(float(t2)))))
        for i in (1, 2):
            t9[i + 7] = int(_m1(fr * 100 / 10 ** i) * 10)
    if t2 < 20:
        if int(abs(t2)) == 0:
            uit.append("NUL")
        else:
            uit.append(T8_S[int(abs(t2))])  # global5: T8$(T2), bij een negatief bedrag een ERROR
    else:
        if t9[7] != 0:
            uit.append(T8_S[t9[7]] + T6_S[3])
        if t9[6] != 0:
            uit.append(" " + T8_S[t9[6]] + T6_S[1] if t9[6] != 1 else T6_S[1])
        t7 = t9[5] * 10 + t9[4]
        if 1 <= t7 < 20 and t9[6] != 0:
            uit.append(" EN")
        if 1 <= t7 < 20:
            uit.append(" " + T8_S[t7] + T6_S[2])
        elif t9[5] != 0 and t9[4] != 0:
            uit.append(" " + T8_S[t9[4]] + " EN " + T7_S[t9[5]] + T6_S[2])
        elif t9[4] != 0 and t9[4] != 1:
            uit.append(T8_S[t9[4]] + T6_S[2])
        elif t9[4] == 1:
            uit.append(T6_S[2])
        elif t9[5] != 0:
            uit.append(" " + T7_S[t9[5]] + T6_S[2])
        elif t9[6] != 0:
            uit.append(T6_S[2])
        if t9[3] != 0:
            uit.append(" " + T8_S[t9[3]] + T6_S[1] if t9[3] != 1 else T6_S[1])
        tt = t9[2] * 10 + t9[1]
        if tt != 0 and tt < 20:
            uit.append(" EN ")
        if tt < 20 and tt != 0:
            uit.append(T8_S[tt])
        elif t9[1] != 0 and t9[2] != 0:
            uit.append(" " + T8_S[t9[1]] + " EN " + T7_S[t9[2]])
        elif t9[1] != 0:
            uit.append(T8_S[t9[1]])
        elif t9[2] != 0 and t2 > 100:
            uit.append(" EN " + T7_S[t9[2]])
        elif t9[2] != 0:
            uit.append(T7_S[t9[2]])
    if k9 != 0:
        tt = t9[9] * 10 + t9[8]
        uit.append(" KOMMA " if tt < 20 and tt != 0 else " KOMMA")
        if tt % 10 == 0:
            uit.append(" " + (T7_S[tt // 10] if tt else ""))
        else:
            if tt < 10:
                uit.append("NUL ")
            if tt < 20:
                uit.append(T8_S[tt])
            elif t9[9] != 0 and t9[8] != 0:
                uit.append(" " + T8_S[t9[8]] + " EN " + T7_S[t9[9]])
            elif t9[8] != 0:
                uit.append(T8_S[t9[8]])
            elif t9[9] != 0:
                uit.append(" EN " + T7_S[t9[9]])
    uit.append(" " + e_s + ".")
    return "".join(uit)


def telnr(t08):
    """TELNR CONVERTEREN NAAR TEXT (17760)."""
    if t08 == 0:
        return "0"
    s = cnv(t08, "##########") if t08 > 10 ** 8 else cnv(t08, "#########")
    if len(s) == 10:
        return s[:4] + "/" + s[4:6] + "." + s[6:8] + "." + s[8:10]
    if s[:2] in ("09", "03", "02", "04"):
        return s[:2] + "/" + s[2:5] + "." + s[5:7] + "." + s[7:9]
    return s[:3] + "/" + s[3:5] + "." + s[5:7] + "." + s[7:9]


def _zone(s):
    """PRINT ..., op het scherm vanaf kolom 0: naar de volgende zone van 16 tekens."""
    return s.ljust((len(s) // 16 + 1) * 16)


class Factbon1(Klifak5):
    prog = "FACTBON1"
    reclame_kol = 0

    def __init__(self, t, d1, d=None):
        super().__init__(t, d1, d)
        v = _bron_waarden("FACTBON1", "0610")
        self.nb, self.ib, self.bb = v.get("NB$", ""), v.get("IB$", ""), v.get("BB$", "")
        self.g_buf = "*" * 20
        self.m0 = 0
        self.a2 = self.a6 = 0
        self.a7 = 3
        self.y7 = 0
        self.w = [None] + [0] * 9
        self.n2 = [None] + [" " * 30] * 6
        self.i0 = 1

    def stop(self, tekst):
        raise _Stop(tekst)

    # ------------------------------------------------------------------ scherm / datum
    def titel(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("MAKEN VAN FACTUREN VIA LEVERINGBONS - ALAIN  - Y2K - EUROPESE OVERSCHR.")
        t.at(2, 30, 49).p("PRINTER ORIGINEEL : " + _v(self.p09_7) + "- /A4- ")
        t.at(5, 10).p((_bron_teksten("1320") + [""])[0])

    def fout_boek(self):
        """FOUT FACT. BOEKEN (9840)."""
        t = self.t
        t.at(20, 0, 79)
        if self.f0 >= self.f9 and self.f9 != 0:
            q9 = t.getal("PLAATS UITG FACT VOLZET - EERST SCHRAPPEN (DRUK RETURN) : ", 2, leeg=0)
        else:
            q9 = t.getal("MAAND NIET GEOPEND OF GESLOTEN - (ANDERE DATUM=1 / MENU=RETURN) : ", 2, leeg=0)
        t.at(20, 0, 79)
        return q9

    def fact_datum(self):
        """1440-2030: True = verder, False = menu, 9630 = naar de jobkeuze."""
        t = self.t
        while True:
            d09 = self.d1
            while True:
                t.at(20, 10, 69)
                v = t.getal(wnum(d09) + " DATUM VOOR FACTUUR (DDMMJJ) : ", 7, leeg=d09)
                if isinstance(v, (int, float)):
                    break
            d09 = int(v)
            if d09 == 0:
                return False
            if not datum_ok(d09):
                continue
            self.d2 = d2 = d09
            f2 = d2 // 100 * 10 ** 4 + (2000 if d2 % 100 < 80 else 1900) + d2 % 100
            d8 = f2 % 10 ** 4 * 100 + d2 // 100 % 100
            self.b9 = 2 if d8 < 199601 else 1
            m, j = d2 // 100 % 100, d2 % 10
            self.m_s = f"UFAKA{m * 10 + j:03d}"
            try:
                self.u = [float(x) for x in dc("D23", self.m_s)[:28]]
            except KeyError:
                self.u = [0.0] * 28
            u28 = int(self.u[27])
            self.f0, self.f9 = u28 % 10 ** 5, u28 // 10 ** 5
            if not (self.f0 < self.f9 and self.f0 != 0 and self.u[25] > 0):
                if self.fout_boek() == 1:
                    continue
                return False
            st = dc("D19", "STAT")
            self.a = [None] + [float(x) for x in st[:55]]
            self.a_s = list(st[55:110])
            if not self.a[6] < self.a[7] - 10:
                t.at(20, 0, 79).p("ZONE TEKST STATISTIEK FACTUUR VOL")
                t.at(21, 0, 79)
                t.invoer("STAT OPNIEUW STARTEN (DRUK RETURN) : ", 1)
                self.a[6] = self.a[5]
                self.stat_bewaar()
            if not self.a[2] < self.a[3] - 10:
                t.at(20, 0, 79).p("ZONE CIJFER STATISTIEK FACTUUR VOL")
                t.at(21, 0, 79)
                t.invoer("STAT OPNIEUW STARTEN (DRUK RETURN) : ", 1)
                self.a[2] = self.a[1]
                self.stat_bewaar()
            self.fe = [float(x) for x in dc("D18", "FACMAIL")[:2000]]
            if self.fe[1] >= 900:
                t.pl("TE VEEL GEG IN 'FACMAIL' BESTAND")
                return 9630
            self.b_naam, self.b4 = ("FINBKA0", 24900) if d2 % 10 % 2 == 0 else ("FINBKA1", 25000)
            self.z = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
            if not (int(self.z[1]) % 100 == d2 % 100 and self.z[5] > 0):
                t.at(20, 0, 79)
                t.invoer("FOUT IN JAARTAL FACTURATIE DATUM (DRUK RETURN) : ", 1)
                continue
            return True

    # ------------------------------------------------------------------ bon
    def bonhoofd(self, m0, s1=False):
        """OPHALEN BONHOOFD (7920). Geeft S9 (1 = fout bonnr)."""
        self.m1, self.m3 = int(m0) // 2 + 1000, int(m0) % 2
        w, _ = open_platter("D1D").waarden(self.m1)
        self.bs = bytes(w[self.m3])
        self.b_raw = [None] + unpack(self.bs[:30], 6)[:10]
        b1 = [None] + unpack(self.bs[30:38], 8)[:2]
        b = list(self.b_raw)
        self.e5 = int(b[7]) // 10 ** 5
        if self.e5 == 1:
            self.e7 = 2
            b[3], b[4] = b[3] / 100, b[4] / 100
            b1[1], b1[2] = b1[1] / 100, b1[2] / 100
        self.b, self.b1 = b, b1
        self.e3 = int(b[7]) // 10 ** 4 % 10
        self.y0 = int(b[7]) % 10
        self.n007 = int(b[7]) // 10 % 10
        if s1:
            return 0
        if b[1] != m0:
            if self.y0 == 9:
                return 0
            self.t.at(20, 0, 79)
            self.t.invoer("FOUT IN BONNR (DRUK RETURN) : ", 1)
            return 1
        self.b2, self.b3 = list(b), list(b1)
        if self.e5 != E1:
            for v in (3, 4):
                self.b2[v] = _e2b(self.b2[v]) if self.e5 == 0 else _b2e(self.b2[v])
            for v in (1, 2):
                self.b3[v] = _e2b(self.b3[v]) if self.e5 == 0 else _b2e(self.b3[v])
        return 0

    def bonhoofd_bewaar(self):
        """AANPASSEN BONHOOFD (8060)."""
        b = list(self.b_raw)
        b[7] = int(b[7]) // 10 * 10 + 9
        b[1] = self.f0
        w, _ = open_platter("D1D").waarden(self.m1)
        w = list(w)
        w[self.m3] = pack(b[1:11], 6) + self.bs[30:]
        schrijf_da("D1D", self.m1, w, f"{self.prog} bon {int(self.b_raw[1])} -> fact {self.f0}")
        self.ch(12, self.m1, "bon")

    def lees_n2(self, b6):
        w, _ = open_platter("D19").waarden(int(b6) + 10000)
        self.n2 = [None] + [_s(x, 30) for x in w[1:7]]

    def toon_bon(self, r):
        t = self.t
        t.at(r, 0, 79 if r == 8 else 0)
        t.pl(_zone("BON NR:" + wnum(self.b[1])) + "DATUM:" + pu("##,##,##", self.b[2]))

    def stock(self):
        """STOCKEREN BONNR DIE GEFACT. WORDT (8150)."""
        self.w0 += 1
        self.m0l[self.w0] = self.m0
        if self.w0 >= 100:
            self.stop("TE VEEL BONS OP 1 FACTUUR")

    # ------------------------------------------------------------------ klant
    def klant_fb(self, b6):
        """OPHALEN KLANT (3830)."""
        t = self.t
        self.L = int(b6) + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.kw = list(w)
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.N[3] = self.N[3][:29] + " "
        try:
            x, _ = open_platter("D29").waarden(self.L)
            self.em0 = _s(x[10], 39)
            self.s01 = [None] + unpack(bytes(x[11]), 9, True)[:2]
        except (ValueError, IndexError, TypeError, FileNotFoundError):
            self.em0, self.s01 = " " * 39, [None, 0, 0]
        self.s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.p = [None] + unpack(bytes(w[6]), 6)[:10]
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        self.e4 = int(unpack(bytes(w[8])[45:48], 2)[1])
        if self.e4 == 1:
            for u in range(3, 7):
                self.s[u] = self.s[u] / 100
        self.s1 = list(self.s)
        if self.e4 != E1:
            for u in range(3, 7):
                self.s1[u] = _e2b(self.s1[u]) if self.e4 == 0 else _b2e(self.s1[u])
        self.h7, self.h8 = int(self.cc[7]) % 10, int(self.cc[7]) // 10
        self.p10 = self.p[10]
        self.h0 = h0 = int(self.K)
        if h0 < 4500:
            self.h5, self.h6 = 5, 0
        else:
            self.h5, self.h6 = _frac(self.K, 1), _frac(self.K, 2)
        self.a8 = None
        if self.h7 == 0 and self.s1[3] + self.s1[4] >= E8 and self.h5 == 5 and self.h6 > 2:
            self.maak_verkoopfile()
        if self.h7 == 1:
            self.open_verkoopfile()
        if self.h5 == 1:
            self.s_ = _v(self.N[4][:16])
            self.snr = -1
        else:
            self.snr = 0 if self.s[1] == 97 else int(self.cc[6]) // 10 * 10 ** 9 + self.s[1]
            self.s_ = "BE"
            if self.snr != 0:
                self.s_ += cnv(self.snr, "#,###,###,###")
        fc0 = int(self.s01[2]) // 10 ** 8
        if fc0 > 4:
            fc0 = 0
        if self.em0.rstrip() in (".", ""):
            fc0 = 2
        elif fc0 == 0:
            fc0 = 1
        t.cls()
        t.at(0, 0).p("KLNR.  :" + wnum(self.K))
        t.at(0, 30).p(FC0_S[fc0] if fc0 < len(FC0_S) else "")
        t.at(1, 0).p("NAAM   :" + _v(self.N[1]))
        t.at(1, 55).p("BTWNR.:" + ("-" if self.snr == 0 else _v(self.s_)))
        t.at(2, 0).p("STR NR.:" + _v(self.N[2]))
        t.at(2, 55).p("TELNR.:" + telnr(int(self.s[2])))
        t.at(3, 0).p("STAD   :" + _v(self.N[3]))
        t.at(3, 55).p("CUMUL :" + pu(E1S2, self.s1[4]))
        if self.snr >= 0:
            t.at(4, 0).p("ADR OP.:" + _v(self.N[4]))
            t.at(4, 55).p("SALDO :" + pu(E1S2, self.s1[6]))
        t.at(5, 0).p("EMAIL  :" + _v(self.em0))
        t.at(5, 55).p("AttDat:" + pu("##,##,##", self.p10))
        t.at(6, 0).p("-" * 80)
        self.toon_bon(8)

    # ------------------------------------------------------------------ factuur
    def ogm(self):
        """Vormen OGM nr (4510): in de blijvende G$."""
        g0 = self.f0 * 10 ** 5 + self.h0
        g1 = g0 % 97
        if g1 == 0:
            g1 = 97
        g0 = g1 + g0 * 100
        g = cnv(g0, "###,####,#####")
        b = list(self.g_buf)
        b[3:17] = list(g)
        b[6] = b[11] = "/"
        self.g_buf = "".join(b)
        self.g_s = self.g_buf

    def hoofdgeg(self):
        """FACTUUR HOOFDGEG (4400)."""
        self.ee = [0.0] * 11
        self.ee2 = [0.0] * 11
        self.bb4 = [0.0] * 11
        self.bb5 = [None, 0, 0, 0]
        self.bb6 = [None, 0, 0, 0]
        self.f = [0] * 13
        self.b0 = self.bb0 = self.bb1 = self.bbc1 = self.bbc2 = self.bbt0 = 0
        self.bc0 = self.bc1 = self.d4 = self.d5 = self.d6 = self.d7 = 0
        self.a2 = 0
        self.kt0 = self.kg0 = self.kc0 = self.tt = self.t2 = 0
        self.cvk = self.r = self.s0 = self.n = 0
        self.pn6 = 1
        self.a6 = 20
        self.g3 = self.a[2]
        self.ogm()
        # OPENEN TXT FILE (14400) + VFU ROUTINE EPSON FX100 (10160)
        self.dr = dr = Fdruk()
        dr.t("\x1bCH")
        dr.t("\x1bB")
        dr.t("\x07\x12(.24678A\x00")
        dr.sel()
        self.kop()

    def kop(self):
        """PRINTEN FACTUUR HOOFDING - MODEL 1 (4800)."""
        d = self.dr
        d.t("\x0b")
        d.tab(15).t("FACTUUR NR :", pu("######", self.f0))
        if self.pn6 != 1:
            d.tab(72).p("PAG:", wnum(self.pn6))
        else:
            d.nl()
        d.hx("\n")
        d.tab(48).p("Klientnr:", wnum(self.K))
        d01 = cnv(self.d2, "##,##,##")
        d01 = d01[:2] + "/" + d01[3:5] + "/" + d01[6:]
        d.tab(15).p(pu("##,##,##", d01))
        d.tab(48).p("M. " + self.N[1][:27])
        d.tab(15).t(_v(self.s_)).tab(48).p(self.N[2][:22], " ", self.N[2][22:30])
        d.hx("\n")
        d.tab(48).p(_v(self.N[3]))
        d.hx("\n")
        if self.snr >= 0 and self.N[4].rstrip() != ".":
            d.tab(15).p(_v(self.N[4]))
        else:
            d.hx("\n")
        d.t("\x0b")
        d.t("\x1b!\x04")

    def vervolg(self):
        """VERVOLG PAG (4950)."""
        d = self.dr.sel()
        d.hx("\n\n")
        d.tab(30).p("VERVOLG OP PAG.:", wnum(self.pn6 + 1))
        d.hx("\f")
        self.a2 = 0
        self.a6 = 20
        self.pn6 += 1
        self.kop()
        d.hx("\n")
        self.a2 += 1

    def kasboek(self):
        """OPHALEN KASBOEKLIJN (9160)."""
        w4 = int(self.b[10])
        n = 0
        while True:
            n += 1
            w6, w3 = w4 // 5 + 1000, w4 % 5
            x, _ = open_platter("D1F").waarden(w6)
            w = [None] + unpack(bytes(x[w3]), 10)[:9]
            self.w = w
            e6 = int(w[4]) % 10
            if e6 == 1:
                w[5] = w[5] / 100
            w5 = w[5]
            if e6 != E1:
                w5 = _e2b(w5) if e6 == 0 else _b2e(w5)
            bc1 = int(w[4]) // 10 % 10
            if bc1 in (1, 2, 3):
                self.bb0 = round(self.bb0 + w5, 10)
                if bc1 in (1, 3):
                    self.bbc1 = round(self.bbc1 + w5, 10)
                else:
                    self.bbc2 = round(self.bbc2 + w5, 10)
                if bc1 == 2:
                    self.d5 = w[2]
                else:
                    self.d4 = w[2]
                if self.bc0 == 0:
                    self.bc0 = bc1
            elif bc1 in (5, 6):
                self.bb1 = round(self.bb1 + w5, 10)
                self.d6 = w[2]
                if self.bc0 == 0:
                    self.bc0 = 5
            if w[8] == 0 or n > 1000:
                return
            w4 = int(w[8])

    def verwerk_bon(self):
        """OPHALEN & VERWERKEN LEVERINGSBON GEG (5040). Geeft E9 (0 = ok)."""
        t = self.t
        b = self.b
        d2s = cnv(b[2], "##,##,##")
        self.dr.sel()
        if self.a6 != 20:
            if self.a6 - self.a2 < 5:
                self.vervolg()
        else:
            self.a6 = 25
        d = self.dr
        d.hx("\n")
        if self.gf0 == 1 and self.n2[4].rstrip() != ".":
            d.tab(TB2).p("Gemeente: ", _v(self.n2[4]))
            self.a2 += 1
        d.tab(TB2).p("Uw bestelling:", self.bs[38:62].decode("latin-1"))
        d.tab(TB2).p("Onze leveringsbon nr:", wnum(b[1]), "van ", d2s, " Oplev.datum: ",
                     self.bs[62:70].decode("latin-1"))
        self.a2 += 3
        if b[10] != 0:
            self.kasboek()
        self.kt0 = round(self.kt0 + self.b2[3] + self.b2[4], 10)
        self.kg0 = round(self.kg0 + self.b2[3], 10)
        self.kc0 = round(self.kc0 + self.b2[4], 10)
        h9 = int(b[9])
        self.y8 = 0
        n = 0
        while True:
            n += 1
            m5, m7 = h9 // 2 + 1000, h9 % 2
            x, _ = open_platter("D1E").waarden(m5)
            lb = bytes(x[m7])
            ll = [None] + unpack(lb[:48], 8)[:12]
            if ll[4] != 0:
                if int(ll[3]) // 10 ** 7 != self.e5:
                    return 7
                if self.e5 == 1:
                    ll[6], ll[8] = ll[6] / 100, ll[8] / 100
                if ll[1] != self.m0:
                    return 8
                u6, u8 = ll[6], ll[8]
                if self.e5 != E1:
                    u6, u8 = (_e2b(u6), _e2b(u8)) if self.e5 == 0 else (_b2e(u6), _b2e(u8))
                e = u6
                c0 = int(ll[3]) % 100
                a = ll[4]
                self.y8 += 1
                g4 = int(ll[3]) // 100 % 100
                if not 0 < g4 < 99:
                    g4 = 99
                    while True:
                        t.at(20, 0, 80)
                        v = t.getal("BONNR.:" + wnum(b[1]) + " LIJNNR:" + wnum(self.y8) + "  "
                                    + lb[48:63].decode("latin-1") + "  GEEF VERKOOPCD(0=FOUT/ <99) : ", 3, leeg=g4)
                        if not isinstance(v, (int, float)):
                            continue
                        g4 = v
                        if g4 == 0 or g4 < 1 or g4 > 98:
                            continue
                        break
                    g4 = int(g4)
                if self.cvk == 0:
                    self.cvk = g4
                if self.h7 == 1 and self.h0 >= 4500 and self.a8 is not None:
                    if self.b1[2] + b[3] + b[4] != 0:
                        g5 = wround(ll[4] * ll[6] * (1 - (b[3] + b[4]) / (self.b1[2] + b[3] + b[4])), self.e7)
                    else:
                        g5 = wround(ll[4] * ll[6], self.e7)
                    u5 = wround(ll[4] * ll[8], self.e7)
                    if self.e5 != self.e4:
                        g5, u5 = (_e2b(g5), _e2b(u5)) if self.e5 == 0 else (_b2e(g5), _b2e(u5))
                    r = self.a8[g4 - 1]
                    r[self.j2 - 1] = round(r[self.j2 - 1] + g5, 2)
                    if u5 != 0:
                        r = self.a8[63]
                        r[self.j2 - 1] = round(r[self.j2 - 1] + u5, 2)
                g = wround(a * e, E2)
                g2 = wround(a * u8, E2)
                if g != 0:
                    if self.ee[c0] == 0:
                        self.n += 1
                        if self.n == 4:
                            return 3
                self.ee[c0] = round(self.ee[c0] + g, 10)
                self.ee2[c0] = round(self.ee2[c0] + g2, 10)
                self.r = round(self.r + g2, 10)
                if g != 0 and self.bb5[self.n] == 0:
                    self.bb5[self.n] = c0
                d = self.dr.sel()
                d.p(pu(I5760, a, lb[48:94].decode("latin-1"), e, g, c0))
                self.a2 += 1
                if self.a6 != 20:
                    if self.a6 - self.a2 < 5:
                        self.vervolg()
                else:
                    self.a6 = 25
                self.stat_fb(g, g2, a, c0, g4, lb)
                # Controle BTW tarief tov Attest datum (5850)
                if c0 == 2 and self.p10 != 0:
                    return 4
                if c0 == 1 and self.p10 == 0 and self.p9 != 2:
                    while True:
                        t.at(20, 0, 79)
                        d09 = t.getal("GEEF ATTESTDATUM (DDMMJJ) : ", 7, leeg=0)
                        if not isinstance(d09, (int, float)):
                            continue
                        d09 = int(d09)
                        if d09 != 0 and not datum_ok(d09):
                            continue
                        break
                    if d09 != 0:
                        self.p10 = d09
                    else:
                        while True:
                            t.at(21, 0, 79)
                            p9 = t.getal("GENIET KLANT VAN SPECIALE BTW-TARIEF (NEE=1/JA=2) : ", 2, leeg=0)
                            if isinstance(p9, (int, float)) and p9 in (1, 2):
                                break
                        self.p9 = p9
                        if p9 == 1:
                            return 2
            if ll[2] == 0 or n > 10000:
                return 0
            h9 = int(ll[2])

    def stat_fb(self, g, g2, a, c0, g4, lb):
        """STATISTIEK FACTUUR (10350)."""
        t = self.t
        sec, sl = int(self.a[2]) // 14 + ST01, int(self.a[2]) % 14
        w, _ = open_platter("D24").waarden(sec)
        w = list(w)
        p0 = unpack(bytes(w[sl]), 8)[:4]
        p3 = [g, self.b2[3], self.b2[4], g2]
        p0[0] = g4 * 10 ** 5 + self.f0
        p0[1] = p3[0]
        p0[2] = self.a[6]
        if self.s0 != 0:
            p0[3] = 0
        else:
            p0[3] = p3[1] + p3[2]
        if self.s0 == 0:
            self.s0 = 1
        p0[1] = round(p0[1] * 100)
        p0[3] = round(p0[3] * 100)
        w[sl] = pack(p0, 8)
        schrijf_da("D24", sec, w, f"{self.prog} stat fact {self.f0}")
        self.ch(60, sec, "stat0")
        sec, sl = int(self.a[6]) // 5 + ST02, int(self.a[6]) % 5
        w, _ = open_platter("D25").waarden(sec)
        w = list(w)
        w[sl] = lb[48:84]
        p2 = [None] + unpack(bytes(w[5 + sl]), 8)[:3]
        p2[1], p2[2] = self.f0, round(p3[3] * 100)
        p2[3] = 9999 * 10 ** 4 + c0 if a > 9999 else a * 10 ** 4 + c0
        w[5 + sl] = pack(p2[1:4], 8)
        schrijf_da("D25", sec, w, f"{self.prog} stat tekst fact {self.f0}")
        self.ch(60, sec, "stat1")
        self.a[2] += 1
        if not self.a[2] < self.a[3]:
            t.pl("ZONE CIJFER STATISTIEK FACTUUR VOL ")
            t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
            self.a[2] = self.a[1]
        self.a[6] += 1
        if not self.a[6] < self.a[7]:
            t.pl("ZONE TEKST STATISTIEK FACTUUR VOL ")
            t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
            self.a[6] = self.a[5]
        self.stat_bewaar()

    def fout_bon(self, e9):
        """FOUT OPVANG BIJ BEHANDELEN BON (9380)."""
        t = self.t
        t.at(20, 0, 79)
        m = {1: ("BON HEEFT SIEMENS JUB. BETALING ", True), 3: ("MEER DAN 3 BTW CODEN", True),
             4: ("BTWCODE 2 ONMOGELIJK MET ATTEST", False), 5: ("BON BEVAT GEEN GELDIGE LIJNEN ", False),
             6: ("BTWCODE 1 MOMENTEEL ONMOGELIJK ", True), 7: ("FOUT IN MUNTCD HOOFD TOV LIJN ", False),
             8: ("FOUT ... LIJN BEHOORT NIET TOT BON", False)}.get(e9)
        if m:
            if m[1]:
                t.p(m[0])
            else:
                t.pl(m[0])
            t.invoer("(DRUK RETURN) : ", 1)
        d = self.dr.sel()
        d.hx("\x1b!\x00")
        d.hx("\f")
        self.sluit_fact()

    # ------------------------------------------------------------------ afsluiten factuur
    def afsluiten_fact(self):
        """AFSLUITEN VAN FACTUUR (6070-7750)."""
        b9, r9 = self.b9, self.b9t
        ee = self.ee
        if self.r != 0:
            d = self.dr.sel()
            if self.a2 + 2 > 25:
                self.vervolg()
            d.hx("\n")
            d.p(pu(I5760, " ", "    RECUPEL BIJDRAGE", " ", self.r, " "))
            self.a2 += 2
        c3_s = [None, "", "", ""]
        for i in (1, 2, 3):
            b1 = r9[(b9 - 1) * 10 + self.bb5[i]] * 100 if self.bb5[i] != 0 else 0
            c3_s[i] = cnv(b1, "##.#") + "%"
            self.bb6[i] = 10 if self.bb5[i] == 0 else self.bb5[i]
        t1 = round(sum(ee[1:10]), 10)
        if self.kt0 != 0:
            k0 = self.kt0 / t1
            t1 = 0
            for i in range(1, 10):
                ee[i] = wround(ee[i] * (1 - k0), E2)
                t1 = round(t1 + ee[i], 10)
            d = self.dr.sel()
            if self.a2 + 2 > 25:
                self.vervolg()
            d.hx("\n")
            self.a2 += 1
            if self.h0 == 15886:
                if self.kg0 != 0:
                    d.p(pu(I6470, "KORTING:", self.kg0))
                    self.a2 += 1
                if self.kc0 != 0:
                    d.p(pu(I6470, "KORTING CONTANT:", self.kc0))
                    self.a2 += 1
            else:
                d.p(pu(I6470, "KORTING:", self.kt0))
                self.a2 += 1
        t1 = 0
        for i in range(1, 11):
            ee[i] = round(ee[i] + self.ee2[i], 10)
        for i in range(1, 10):
            self.bb4[i] = wround(ee[i] * r9[(b9 - 1) * 10 + i], E2)
            self.b0 = round(self.b0 + self.bb4[i], 10)
            t1 = round(t1 + ee[i], 10)
        self.t1 = t1
        self.tt = round(t1 + self.b0, 10)
        self.t2 = round(self.tt + self.kc0, 10) if self.h0 == 15886 else self.tt
        t2 = self.t2
        # Verwerken bon betalingen (6550)
        d = self.dr.sel()
        b1_s = "TE BETALEN BEDRAG"
        self.d7 = 0
        self.g8 = self.bc0
        if self.bc0 != 0:
            b1_s = "TOTAAL BEDRAG"
            if self.bbc1 != 0:
                if self.a2 + 2 > 25:
                    self.vervolg()
                d3 = cnv(self.d4, "##,##,##")
                self.bc0 = 9
                d.t("\n", "\x1b!\x08").tab(24).p("BETAALD ", _v(B9_S[self.bc0]), " ", d3, wnum(self.bbc1), E_S,
                                                 "\x1b!\x00")
                self.a2 += 2
                self.g8 = 9
                self.d7 = self.w[2]
            if self.bbc2 != 0:
                if self.a2 + 2 > 25:
                    self.vervolg()
                self.bc0 = 8
                d3 = cnv(self.d5, "##,##,##")
                if self.bbc1 == 0:
                    d.t("\n")
                d.t("\x1b!\x08").tab(24).p(_v(B9_S[self.bc0]), " ontvangen ", d3, wnum(self.bbc2), E_S, "\x1b!\x00")
                self.a2 += 2
                self.bc0 = self.g8 = 9
                self.d7 = self.w[2]
            if self.bb1 != 0:
                if self.a2 + 2 > 25:
                    self.vervolg()
                self.bc0 = 10
                d3 = cnv(self.d6, "##,##,##")
                if self.bbc1 == 0 and self.bbc2 == 0:
                    d.t("\n")
                d.t("\x1b!\x08").tab(24).p("BETAALD ", _v(B9_S[self.bc0]), " ", d3, wnum(self.bb1), E_S, "\x1b!\x00")
                self.a2 += 2
                self.bc0 = 9
                if self.bbc1 == 0 and self.bbc2 == 0:
                    self.bc0 = 0
                self.g8 = 2
                self.d7 = self.w[2]
            self.bbt0 = round(self.bbc1 + self.bbc2 + self.bb1, 10)
            if not abs(self.bb0 - (self.bbc1 + self.bbc2)) < .05:
                self.stop("VERSCHIL IN BETAALD BEDRAG")
            if t2 - (self.bbt0 + self.kc0) > 0 and self.bbt0 != 0:
                if abs(t2 - self.bbt0) > .05:
                    if self.a2 + 2 > 25:
                        self.vervolg()
                    d = self.dr
                    d.t("\n").tab(24).p("SALDO TE BETALEN : ", wnum(round(t2 - self.bbt0, 10)), E_S)
                    self.a2 += 2
        d = self.dr
        # Printen reclame boodschap (6880)
        if not (self.y9 == 0 or self.a2 > 20 or self.r0 == 1):
            d.t("\n\n\n", "\x1b!\x50")
            if self.y7 != 1 and self.h5 == 2:
                i = 7 if self.h6 > 2 else 3
            else:
                i = 5 if self.h6 > 2 else 1
            d.p(pu(I11750, self.t9[i]))
            d.t(pu(I11750, self.t9[i + 1]))
            d.hx("\x1b!\x00")
        d = self.dr
        d.t("\x1b!\x04")
        if self.h8 == 1:
            if self.a2 + 4 > 25:
                self.vervolg()
            d = self.dr
            d.t("\n").tab(10).p("Deugdlijk en onvergolden verklaard voor de som van : ")
            d.tab(10).p(letters_fb(t2))
            self.a2 += 4
        elif self.h8 == 2:
            d.t("\n").tab(10).p("Vrij van BTW : ................................")
            d.tab(10).p("......................................")
        if self.g9 != 0:
            if self.a2 + 3 > 25:
                self.vervolg()
            d = self.dr
            d.t("\n").tab(10).p("!!  GARANTIEKAART SAMEN MET UW FACTUUR BEWAREN  !!")
            d.tab(10).p("!!                                              !!")
            self.a2 += 3
        d = self.dr
        d.t("\x1b!\x00")
        if self.a2 == 0:
            d.p("\x0b", "  ")
            d.t("\x0b")
        else:
            d.t("\x0b")
        b1_s = (b1_s + " " + E_S)[:25]
        bb5, bb6 = self.bb5, self.bb6
        d.p(pu(I7670, bb5[1], c3_s[1], bb5[2], c3_s[2], bb5[3], c3_s[3], b1_s))
        d.t(pu(I7680, ee[bb6[1]], ee[bb6[2]], ee[bb6[3]], self.t1))
        d.t("\x0e")
        d.t(pu(I7700, t2))
        d.hx("\x1b!\x00")
        d.p(pu(I7680, self.bb4[bb6[1]], self.bb4[bb6[2]], self.bb4[bb6[3]], self.b0))
        self.tt, self.b7 = t2, round(self.bb0 + self.bb1, 10)
        self.overschrijving()
        d.t("\x1b!\x04")
        d.hx("\n\n\n\n")
        codes = (bb5[1], bb5[2], bb5[3])
        if 6 in codes:
            d.hx("\n")
            d.tab(TB3).p("CODE 6:VRIJ VAN BTW ......................")
            d.tab(TB3).p("...............................")
        if 5 in codes:
            d.hx("\n")
            d.tab(TB3).p("CODE 5:BTW VERLEGD NAAR MEDECONTRACTANT")
            d.tab(TB3).p("KONINKLIJK BESLUIT NR 1, ART 20")
        if 4 in codes:
            d.hx("\n")
            d.tab(TB3).p("CODE 4:BTW VERLEGD NAAR MEDECONTRACTANT")
            d.tab(TB3).p("B.T.W. WETBOEK , ART 51 {2")
        if 1 in codes:
            d.hx("\n")
            d.tab(TB3).t("CD1: WERKEN VOLGENS KB 18,01,2000")
            if self.p10 != 0:
                d.p("-ATTEST: ", pu("##,##,##", self.p10))
            else:
                d.nl()
        if 8 in codes:
            d.hx("\n")
            d.tab(TB3).p("CODE 8:VRIJ VAN BTW ART. 39 OF 42 PAR. 1,2 W.B.T.W.")
        d.hx("\x1b!\x00")
        d.hx("\f")
        self.sluit_fact()

    def _overschr_leeg(self):
        """16940: geen bedrag (en G$ blanco) als er niets meer te betalen is."""
        return self.tt - self.b7 < 0 or abs(self.tt - self.b7) < .05 or self.tt < 0

    def overschrijving(self):
        if self._overschr_leeg():
            self.g_buf = " " * 20
            self.g_s = self.g_buf
        super().overschrijving()

    # ------------------------------------------------------------------ boeken
    def dagboek(self, x3, x4, x5):
        """OPHALEN NIEUWE LIJN FIN DB (8990) + WEGSCHR. LIJN FIN DB (9080)."""
        z = self.z
        l7 = int(z[3]) % 1000 // 10 + self.b4
        l9 = int(z[3]) % 10
        w, _ = open_platter("D18").waarden(l7)
        w = list(w)
        x = [z[3], self.f0, x3, x4, round(x5 * 100), D9]
        z[3] += 1
        w[l9] = pack(x, 7, True)
        schrijf_da("D18", l7, w, f"{self.prog} {self.b_naam} lijn {int(x[0])}")
        self.ch(8, l7, "fin")

    def dagboek_split(self, x3, x4, mb2):
        while True:
            if abs(mb2) > 99999.99:
                mb0 = (1 if mb2 > 0 else -1) * 99999.99
                mb1 = round(mb2 - mb0, 10)
            else:
                mb0, mb1 = mb2, 0
            self.dagboek(x3, x4, mb0)
            if mb1 == 0:
                return
            mb2 = mb1

    def boeken_fb(self):
        """7780-8970. True = volgende factuur (2160), False = einde (9580)."""
        if self.bc0 == 0 and self.bb0 != 0:
            self.stop("FOUT IN BETAALCD")
        if self.bc0 != 0 and self.bb0 == 0:
            self.stop("FOUT IN BETAALD BEDRAG")
        # Aanpassen bongeg (7850)
        for wi in range(1, 101):
            m0 = self.m0l[wi] if wi < len(self.m0l) else 0
            if m0 == 0:
                self.m0 = self.b[5]
                break
            self.bonhoofd(m0, s1=True)
            self.bonhoofd_bewaar()
        f0 = self.f0
        if self.p[3] != 0:
            l2, l6, w, fu1, fu2 = self.lees_ufact(self.p[3])
            fu1[6] = f0
            self.schrijf_ufact(l2, l6, w, fu1, fu2, f"{self.prog} vorige fact {int(self.p[3])} -> {f0}")
        ee, bb6 = self.ee, self.bb6
        t2 = self.t2
        f1 = [None, ee[bb6[1]], ee[bb6[2]], ee[bb6[3]], round(t2 - self.bb0 - self.bb1, 10), t2, self.bb0,
              self.bb1, self.kc0]
        l2, l6, w, _, _ = self.lees_ufact(f0)
        fu1, fu2 = [None] + [0] * 10, [None] + [0] * 6
        fu1[1], fu1[2], fu1[4], fu1[5], fu1[7] = f0, self.d2, self.d7, self.h0, self.p[3]
        if self.cvk == 0:
            self.cvk = 38
        fu1[8] = self.bb5[1] * 10 ** 5 + self.bb5[2] * 10 ** 4 + self.bb5[3] * 10 ** 3 + self.g8 * 100 + self.cvk
        fu1[9], fu1[10] = D9, self.g3
        fu2[1], fu2[2], fu2[3], fu2[4], fu2[6] = f1[1], f1[2], f1[3], f1[8], f1[4]
        for u in (1, 2, 3, 4, 6):
            fu2[u] = round(fu2[u] * 100)
        self.schrijf_ufact(l2, l6, w, fu1, fu2, f"{self.prog} factuur {f0}")
        s2 = [None, self.t1, self.b0, round(t2 - self.bb0 - self.bb1, 10)]
        if self.e4 != E1:
            s2 = [None] + [(_b2e(x) if self.e4 == 0 else _e2b(x)) for x in s2[1:]]
        self.s[4] = round(self.s[4] + s2[1], 10)
        self.s[5] = round(self.s[5] + s2[2], 10)
        self.s[6] = round(self.s[6] + s2[3], 10)
        if self.cc[8] == 0:
            self.cc[8] = 1
        self.p[3] = f0
        if self.p[1] == 0:
            self.p[1] = self.p[3]
        if self.p[2] == 0:
            self.p[2] = self.p[3]
        self.p[10] = self.p10
        self.klant_bewaar(True)
        if self.h7 == 1 and self.h0 > 4499 and self.a8 is not None:
            from . import inverkgr
            inverkgr._schrijf(self.d, f"A#{self.h0:05d}.json", self.a8, f"{self.prog} fact {f0}: verkoopfile {self.h0}")
            self.ch(44, self.h0, "verkoop")
        s012 = int(self.s01[2]) // 10 ** 8
        if s012 in (1, 3):
            n = int(self.fe[1])
            self.fe[(n - 1) * 2], self.fe[(n - 1) * 2 + 1] = float(int(self.K)), float(f0)
            self.fe[1] = float(n + 1)
            schrijf_dc("D18", "FACMAIL", self.fe, f"{self.prog} FACMAIL {int(self.K)} fact {f0}")
        self.dagboek_split(self.d2, 61, f1[5])
        if self.bc0 != 0:
            x4 = {9: 31, 1: 32, 3: 33, 2: 34, 7: 35}.get(self.bc0, 76)
            self.dagboek_split(self.d7, x4, f1[6])
        if self.bb1 != 0:
            self.dagboek(self.d7, 34, f1[7])
        schrijf_dc("D18", self.b_naam, [float(x) for x in self.z[1:41]], f"{self.prog} {self.b_naam}")
        self.f0 = f0 = f0 + 1
        self.u[27] = float(self.f9 * 10 ** 5 + f0)
        schrijf_dc("D23", self.m_s, self.u, f"{self.prog} {self.m_s} teller {f0}")
        self.a7 = 20
        if f0 < self.f9:
            return True
        self.fout_boek()
        return False

    # ------------------------------------------------------------------ hoofdlus
    def eerste_bon(self):
        """2170-2590: 'einde', 'klant' (gewone factuur) of 2860 (verzamelfactuur)."""
        t = self.t
        lbl = 2170
        while True:
            if lbl == 2170:
                self.e7 = self.g9 = self.p9 = 0
                self.m0l = [None] + [0] * 100
                self.w0 = 0
                lbl = 2180
            while True:
                t.at(self.a7, 0, 79)
                v = t.getal(wnum(self.m0) + " GEEF BONNR. TE FACTUREREN (0=EINDE) : ", 7, leeg=self.m0)
                if not isinstance(v, (int, float)):
                    self.m0 = 0
                    continue
                self.m0 = v
                if v == 0:
                    return "einde"
                if v < 0 or v > 39999:
                    continue
                break
            if self.bonhoofd(self.m0):
                lbl = 2170
                continue
            if self.n007 == 9:
                t.at(22, 10, 69)
                t.invoer("DIT IS GEEN LEVERINGBON (DRUK RETURN): ", 1)
                t.at(22, 10, 79)
                lbl = 2180
                continue
            if self.y0 >= 7:
                t.at(20, 0, 79).pl("BON :" + wnum(self.m0) + " REEDS BEHANDELD")
                lbl = 2170
                continue
            if self.y0 != 1:
                t.at(19, 0, 79).pl("BON :" + wnum(self.m0) + " HEEFT FACTUURCD : " + wnum(self.y0))
                while True:
                    t.at(20, 0, 79)
                    w = t.getal("MAG BON GEFACTUREERD WORDEN (JA=1/NEEN=0) : ", 2, leeg=9)
                    if isinstance(w, (int, float)) and w != 9:
                        break
                if w != 1:
                    t.cls()
                    lbl = 2170
                    continue
            b6 = self.b[6]
            if not (b6 != 0 and b6 <= 19999):
                t.at(20, 0, 79)
                t.invoer("FOUT IN KLANTNR: " + wnum(b6) + " (DRUK RETURN) : ", 1)
                t.cls()
                lbl = 2170
                continue
            self.lees_n2(b6)
            for i0 in range(1, 6):
                if self.n2[1].rstrip() == N01_S[i0].rstrip():
                    self.i0 = i0
                    self.groep_bon()
                    return 2860
            self.i0 = 6
            return "klant"

    def groep_bon(self):
        """2520-2540."""
        t = self.t
        self.k0[self.i0][self.i1] = self.m0
        self.gf0 = 1
        self.stock()
        t.cls()
        self.toon_bon(6)
        t.pl(_v(self.n2[1]))
        self.i1 += 1
        if self.i1 > 99:
            self.stop("TE VEEL BONS OP 1 FACTUUR")

    def keuze(self, lbl):
        """2820-3470: 3490 (factuur afsluiten), 'fout' (E9=2) of 'bon' (volgende bon op dezelfde factuur)."""
        t = self.t
        while True:
            if lbl == 2840:
                t.at(10, 5, 1115).p(wnum(self.a6 - self.a2) + "VRIJE LIJNEN OP DEZE PAG ")
                lbl = 2860
            if lbl == 2860:
                if self.b[5] != 0:
                    t.pl(" --> VOLGENDE BON ZELFDE KLANT : " + wnum(self.b[5]))
                if self.b[5] != 0:
                    t.at(12, 5).p("DEZE BON OP ZELFDE FACTUUR = 1 ")
                lbl = 2890
            if lbl == 2890:
                t.at(13, 5).p("ANDER BONNR ZELFDE KLANT         = NR")
                t.at(14, 5).p("FACTUUR AFSLUITEN OF VOLGENDE KL.= RETURN")
                t.at(16, 5).p("FOUT = .1")
            while True:
                t.at(16, 50, 10)
                w1 = t.getal("", 10, leeg=0)
                if not isinstance(w1, (int, float)):
                    continue
                if w1 == 0:
                    return 3490
                if w1 < 0 or w1 > 39999:
                    continue
                if w1 == 1 and self.b[5] == 0:
                    continue
                break
            if w1 == .1:
                if self.gf0 == 0:
                    return "fout"
                t.invoer("LEVERINGSBON: " + wnum(self.m0) + " geschrapt uit verzamelde factuur (DRUK RETURN): ", 1)
                self.i1 -= 1
                if self.i1 > 0:
                    self.k0[self.i0][self.i1] = 0
                if self.w0 > 0:
                    self.m0l[self.w0] = 0
                self.w0 -= 1
                if self.w0 < 0:
                    self.w0 = 0
                lbl = 2840
                continue
            t.at(20, 0, 79)
            if w1 != 1:
                self.m0 = w1
            elif self.b[5] != 0:
                self.m0 = self.b[5]
            else:
                self.m0 = w1
            if self.m0 in self.m0l[1:self.w0 + 1]:
                t.at(20, 0, 79).p(_zone("BON NR:" + wnum(self.m0)) + " WORDT NU REEDS GEFACTUREERD")
                lbl = 2840
                continue
            if self.bonhoofd(self.m0):
                lbl = 2840
                continue
            if self.n007 == 9:
                t.at(22, 10, 69)
                t.invoer("DIT IS GEEN LEVERINGBON (DRUK RETURN): ", 1)
                t.at(22, 10, 79)
                lbl = 2840
                continue
            if self.y0 >= 7:
                t.at(20, 0, 79)
                t.invoer("BON :" + wnum(self.m0) + " REEDS BEHANDELD (DRUK RETURN) : ", 1)
                lbl = 2890
                continue
            if self.y0 not in (1, 2):
                while True:
                    t.at(20, 0, 79)
                    w = t.getal("MAG BON GEFACTUREERD WORDEN (JA=1/NEEN=RETURN) : ", 2, leeg=0)
                    if isinstance(w, (int, float)):
                        break
                if w == 0:
                    lbl = 2840
                    continue
            b6 = self.b[6]
            if not (0 < b6 < 19999):
                t.at(20, 0, 79)
                t.invoer("FOUT IN KLANTNR : " + wnum(b6) + " (DRUK RETURN) : ", 1)
                lbl = 2840
                continue
            if self.gf0 != 0:
                self.lees_n2(b6)
                if self.n2[1].rstrip() != N01_S[self.i0].rstrip():
                    t.at(20, 0, 79)
                    t.invoer("FOUT IN KLANNAAM: " + _v(self.n2[1]) + " (DRUK RETURN) : ", 1)
                    lbl = 2840
                    continue
            elif b6 != self.h0:
                t.at(20, 0, 79)
                t.invoer("FOUT IN KLANTNR : " + wnum(b6) + " (DRUK RETURN) : ", 1)
                lbl = 2840
                continue
            self.toon_bon(6)
            t.pl(_v(self.n2[1]))
            if self.gf0 != 0:
                self.groep_bon()
                lbl = 2860
                continue
            self.s0 = 0
            return "bon"

    def groepsfactuur(self):
        """Maken groepsfactuur (3530-3790). False = geen bons (terug naar 2080)."""
        i2 = self.i0
        if K1[i2] == 0:
            self.stop("FOUT IN KLANTNR GROEPSFACTUUR")
        h01 = 0
        b06 = 0
        for i3 in range(1, 100):
            if self.k0[i2][i3] == 0:
                break
            if h01 != 1:
                if K1[i2] < 0 or K1[i2] > 19999:
                    self.stop("FOUT IN VERZAMEL KLANTNR")
                self.klant_fb(K1[i2])
                if self.N[1].rstrip() != N01_S[1]:
                    self.stop("FOUT IN KLANTNAAM")
                self.hoofdgeg()
                h01, b06 = 1, K1[i2]
            self.m0 = self.k0[i2][i3]
            if self.bonhoofd(self.m0):
                self.stop("WAT NU")
            self.lees_n2(self.b[6])
            if self.verwerk_bon():
                self.stop("FOUTJE - WAT NU")
            self.s0 = 0
        if h01 == 0:
            return False
        self.klant_fb(b06)
        return True

    def facturen(self):
        """2080-8970."""
        t = self.t
        lbl = 2080
        while True:
            if lbl == 2080:
                t.cls()
                self.a7 = 3
            self.k0 = [[0] * 100 for _ in range(7)]
            self.i1 = 1
            self.gf0 = 0
            r = self.eerste_bon()
            if r == "einde":
                return
            lbl = 2080
            if r == "klant":
                self.klant_fb(self.b[6])
                self.hoofdgeg()
                self.stock()
                while True:
                    e9 = self.verwerk_bon()
                    if not e9 and not (self.pn6 != 1 or self.a2 > 3):
                        e9 = 5
                    if e9:
                        break
                    k = self.keuze(2840)
                    if k == "fout":
                        e9 = 2
                        break
                    if k == 3490:
                        break
                    self.stock()
                if e9:
                    self.fout_bon(e9)
                    continue
            else:
                self.keuze(2860)
                if not self.groepsfactuur():
                    continue
            self.afsluiten_fact()
            if not self.boeken_fb():
                return
            lbl = 2160

    def afsluiten(self, d, mails=True):
        """SELECTIE MENU (9580)."""
        if not mails:
            self.fe = [0.0, 0.0]
        super().afsluiten(d)

    def run(self, d):
        t = self.t
        self.lees_vast()
        while True:
            self.titel()
            if self.reclame():
                break
        r = self.fact_datum()
        if r is False:
            return
        if r == 9630:
            self.f00 = self.f0
            self.afsluiten(d, mails=False)
            return
        self.f00 = self.f0
        try:
            self.facturen()
        except _Stop as e:
            druk_return(t, ("STOP " + str(e))[:60], 22, 0)
            return
        self.afsluiten(d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Factbon1(t, d1, d).run(d)
