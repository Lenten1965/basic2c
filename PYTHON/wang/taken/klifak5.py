r"""
BH 32 - MAKEN FACTUREN KLIENTEN (KLIFAK5, D52, "- ALAIN - 'KLIFAK5' - D52 - NR. 32").

Zoals global5 (S00=1 nieuwe structuur D23, E1=1 euro, FR0=1 Europese overschrijving, PN5=5 formulier 5,
B66=2 automatische printer: D=7 = per factuur een tekstbestand UFCnnnnn.TXT):
  * factuurdatum, uitgaand factuurboek UFAKAmmj (U(28) = F9*10^5 + F0), STAT, FACMAIL en financieel dagboek;
  * per klant (negatief nr = creditnota, nr met ,9 = proef zonder boeking): btw-nr, OGM, klantgegevens,
    factuurlijnen (aantal, 3 tekstlijnen, prijs, btw-code, verkoopcode), max 20 lijnen, korting contant
    enkel voor klant 15886, btw-tarieven en totalen, bedrag in letters (C(7) tiental 1), boodschap (RECLAME),
    btw-vermeldingen en de overschrijving (begunstigde, bedrag, OGM);
  * per lijn de factuurstatistiek (D24 cijfers / D25 tekst, CHANGE 60) en de verkoopfile van de
    voortverkoper (A#nnnnn, zoals INVERKGR in de werkkopie);
  * boeken: vorige factuur van de klant FU1(6) = F0, nieuwe factuur (D23, CHANGE 23), klant S(4..6),
    P(1..3), C(8) (CHANGE 9), FACMAIL (klant met e-mail), dagboeklijn 61 (per 99.999,99), U(28) + 1.
Het factuurbestand gaat naar UITGFACT in de SERVER2012-kopie (in global5 J:\UITGFACT, nooit naar J:) en wordt
op het einde met WANGprint /f=5 als PDF afgedrukt (behalve bij klanten met "enkel per e-mail").
Afwijkingen: het bezet zetten (STAT A(55), FACMAIL FE(1,1), dagboek Z(39), klant "z") wordt niet nagebootst;
"ANDERE PRINTER=-1" vraagt enkel opnieuw (facturen gaan naar de vaste factuurprinter); een nieuwe verkoopfile komt in de werkkopie.
"""
import os
from decimal import Decimal

from .. import afdruk, config
from ..gemeen import cnv, druk_return, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from . import inverkgr
from .uitreks5 import Druk, change, datum_ok

E0, E1, D9, E2 = 40.3399, 1, 1, 2
E_S, E1_S, E8, P_S = "EURO", "\x80", 1000, "########.##"
ST01 = ST02 = 2000
H07 = 0
PN4, PN5 = 1, 5
L09_STD = 20

I3870 = "  +###,###.##  +###,###.##   #"
I3890 = "               +###,###.##   #"
I4200 = " " * 59 + "#" * 22 + " " * 17 + "######.##"
I5250 = "                #=#####     #=#####     #=#####             ########################"
I5260 = "            -###,###.## -###,###.## -###,###.##-####,###.##"
I5280 = "-###,###.##"
I9890 = "              #############################################"

T6_S = [None, " HONDERD", " DUIZEND", " MILJOEN"]
T7_S = [None, "TIEN", "TWINTIG", "DERTIG", "VEERTIG", "VIJFTIG", "ZESTIG", "ZEVENTIG", "TACHTIG", "NEGENTIG", ""]
T8_S = [None, "EEN", "TWEE", "DRIE", "VIER", "VIJF", "ZES", "ZEVEN", "ACHT", "NEGEN", "TIEN", "ELF", "TWAALF",
        "DERTIEN", "VEERTIEN", "VIJFTIEN", "ZESTIEN", "ZEVENTIEN", "ACHTTIEN", "NEGENTIEN", ""]
FC0_S = [" ", "Fact zowel op papier als op e-mail", "Fact enkel op papier", "Fact enkel per e-mail"]


def _bron_waarden(prog, regel):
    """Vaste teksten van een regel van de global5-bron (SRC/D52), zodat gegevens van de firma
    (begunstigde, rekening) niet in de code staan."""
    import re
    pad = os.path.join(config.BRON_MAP, "SRC", "D52", prog + ".TXT")
    try:
        with open(pad, encoding="latin-1") as f:
            for r in f:
                if r.startswith(regel + " "):
                    return dict(re.findall(r'(\w+\$)="([^"]*)"', r))
    except OSError:
        pass
    return {}


def _s(b, n=None):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    b = b or ""
    return b if n is None else b[:n].ljust(n)


def _v(s):
    """Een stringvariabele zoals PRINT ze toont: zonder de spaties achteraan (" " blijft " ")."""
    r = s.rstrip(" ")
    return r if r else (" " if s else "")


def _e2b(v):
    return wround(v * E0, 0)


def _b2e(v):
    return wround(v / E0, 2)


def _frac(x, n):
    """INT(MOD(x*10^(n-1),1)*10): het n-de cijfer na de komma, zonder afrondingsfouten."""
    d = Decimal(repr(float(x)))
    return int((d * 10 ** (n - 1)) % 1 * 10)


def letters(t_, e_s=E_S):
    """GETAL IN CIJFERS OMZETTEN IN LETTERS (8990)."""
    uit = []
    n = abs(Decimal(repr(float(t_))))
    t9 = [0] * 10
    for i in range(1, 8):
        t9[i] = int((n / 10 ** i) % 1 * 10)
    if t_ < 0:
        uit.append("MIN " if abs(t_) < 100 else "MIN")
    k9 = n % 1
    if k9 != 0:
        for i in (1, 2):
            t9[i + 7] = int((k9 * 100 / 10 ** i) % 1 * 10)
    if abs(t_) < 20:
        uit.append("NUL" if int(abs(t_)) == 0 else T8_S[int(abs(t_))])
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
        elif t9[2] != 0 and abs(t_) > 100:
            uit.append(" EN " + T7_S[t9[2]])
        elif t9[2] != 0:
            uit.append(T7_S[t9[2]])
    if k9 != 0:
        tt = t9[9] * 10 + t9[8]
        uit.append(" KOMMA " if tt < 20 and tt != 10 else " KOMMA")
        if tt % 10 == 0:
            uit.append(" " + T7_S[tt // 10])
        else:
            if tt < 10:
                uit.append("NUL ")
            if tt < 20:
                uit.append(T8_S[tt])
            elif t9[8] != 0 and t9[9] != 0:
                uit.append(" " + T8_S[t9[8]] + " EN " + T7_S[t9[9]])
            elif t9[8] != 0:
                uit.append(T8_S[t9[8]])
            elif t9[9] != 0:
                uit.append(" EN " + T7_S[t9[9]])
    uit.append(" " + e_s + ".")
    return "".join(uit)


class Fdruk(Druk):
    """Het factuurbestand (/21E): SELECT PRINT zet de kolomteller op 0."""

    def sel(self):
        self.kol = 0
        return self


class Klifak5:
    prog = "KLIFAK5"
    reclame_kol = 10

    def __init__(self, t, d1, d=None):
        self.t, self.d1, self.d = t, d1, d
        self.h = {}
        self.k1 = 0
        self.c = 0
        v = _bron_waarden("KLIFAK5", "0450")
        self.nb, self.ib, self.bb = v.get("NB$", ""), v.get("IB$", ""), v.get("BB$", "")
        self.uitgfact = os.path.join(config.J_MAP, "UITGFACT")  # nooit J:\ zelf

    def ch(self, n5, n6, sleutel):
        if self.h.get(sleutel) != n6:
            change(n5, n6, self.prog)
            self.h[sleutel] = n6

    # ------------------------------------------------------------------ vaste gegevens
    def lees_vast(self):
        v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
        self.b9t = [None] + v[:50] + [0.0] * (50 - len(v[:50]))
        self.b9t[37] = .08
        self.a9 = [_s(x) for x in inverkgr.groepen()]
        a1 = dc("D19", "KLIENTA")
        self.of0 = int(a1[49])
        try:
            pr = dc("D11", "PRINTERS")
            self.p09_7 = _s(pr[6], 30)
        except (KeyError, IndexError):
            self.p09_7 = ""

    def titel(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("MANUEEL MAKEN FACTUREN - ALAIN - Y2K - EUROPESE OVERSCHR.")
        t.at(2, 30, 49).p("PRINTER ORIGINEEL : " + _v(self.p09_7) + "- /A4- ")

    def reclame(self):
        """DISPLAY RECLAME BOODSCHAP (9580). Geeft False bij -1 (andere printer)."""
        t = self.t
        while True:
            self.r0 = self.y9 = 0
            t.at(15, self.reclame_kol)
            y9 = t.getal("FACTUUR MET BOODSCHAP (JA=1 / NEE=RETURN / ANDERE PRINTER=-1) : ", 3, leeg=0)
            if not isinstance(y9, (int, float)):
                continue
            self.y9 = y9
            if y9 == 0:
                self.r0 = 1
                self.t9 = [None] + ["."] * 8
                return True
            if y9 == -1:
                return False
            if y9 == 1:
                break
        while True:
            t.at(16, 10)
            y7 = t.getal("GAS & ELECT ZELFDE COMMENTAARLIJN = RETURN / NEE = 0: ", 2, leeg=1)
            if isinstance(y7, (int, float)):
                break
        self.y7 = y7
        t9 = [None] + [_s(x, 40) for x in dc("D19", "RECLAME")[:8]]
        t.cls()

        def lin(r, k, prompt, i):
            t.at(r, k)
            t9[i] = _s(t.invoer(prompt, 40, t9[i].rstrip()), 40)
        t.at(2, 1).p("ELECTRO KLEINHANDEL : ")
        lin(4, 20, "COM. LIJN 1 : ", 1)
        lin(5, 20, "COM. LIJN 2 : ", 2)
        if y7 == 0:
            t.at(7, 1).p("GAS KLEINHANDEL : ")
            lin(8, 20, "COM. LIJN 1 : ", 3)
            lin(9, 20, "COM. LIJN 2 : ", 4)
        t.at(11, 1).p("ELECTRO GROOTHANDEL : ")
        lin(12, 20, "COM. LIJN 1 : ", 5)
        lin(13, 20, "COM. LIJN 2 : ", 6)
        if y7 == 0:
            t.at(15, 1).p("GAS GROOTHANDEL : ")
            lin(16, 20, "COM. LIJN 1 : ", 7)
            lin(17, 20, "COM. LIJN 2 : ", 8)
        self.t9 = t9
        return True

    def fact_datum(self):
        """1260-1940: False = terug naar het menu."""
        t = self.t
        while True:
            d09 = self.d1
            t.at(8, 0).p(wnum(d09))
            t.at(8, 10)
            d09 = t.getal("DATUM VOOR FACTUUR (DDMMJJ) : ", 7, leeg=d09)
            if not isinstance(d09, (int, float)):
                continue
            d09 = int(d09)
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
                t.p("ZONE TEKST STATISTIEK FACTUUR VOL")
                t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
                self.a[6] = self.a[5]
                self.stat_bewaar()
            if not self.a[2] < self.a[3] - 10:
                t.p("ZONE CIJFER STATISTIEK FACTUUR VOL")
                t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
                self.a[2] = self.a[1]
                self.stat_bewaar()
            self.fe = [float(x) for x in dc("D18", "FACMAIL")[:2000]]
            if self.fe[1] >= 900:
                t.p("TE VEEL GEG IN 'FACMAIL' BESTAND")
                return 7160
            self.b_naam, self.b4 = ("FINBKA0", 24900) if d2 % 10 % 2 == 0 else ("FINBKA1", 25000)
            self.z = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
            if not (int(self.z[1]) % 100 == d2 % 100 and self.z[5] > 0):
                t.at(21, 0, 79)
                t.invoer("FOUT IN JAARTAL DATUM (DRUK RETURN) : ", 1)
                continue
            return True

    def fout_boek(self):
        """FOUT BIJ FACT. BOEKEN (7700)."""
        t = self.t
        if self.f0 >= self.f9 and self.f9 != 0:
            q9 = t.getal("PLAATS UITG FACT VOLZET - EERST SCHRAPPEN (DRUK RETURN) :", 2, leeg=0)
        else:
            q9 = t.getal("MAAND NIET GEOPEND OF REEDS GESLOTEN  (1 =ANDER DAT / RETURN = MENU) :", 2, leeg=0)
        t.pl("")
        return q9

    def stat_bewaar(self):
        schrijf_dc("D19", "STAT", [float(x) for x in self.a[1:56]] + list(self.a_s), f"{self.prog} STAT")

    # ------------------------------------------------------------------ klant
    def klant(self):
        """1980-2670. None = einde (K1=0), False = andere klant, True = klant ok."""
        t = self.t
        while True:
            t.wis_rijen(14, 23)
            t.at(14, 0)
            v = "KLNR in geheugen is:" + wnum(self.k1)
            t.p(v.ljust((len(v) // 16 + 1) * 16))
            k1 = t.getal("event nieuw klnr (0=END)(NEG=KN) : ", 10, leeg=self.k1)
            if not isinstance(k1, (int, float)):
                continue
            self.k1 = k1
            if k1 == 0:
                return None
            k3 = abs(k1)
            if k3 > 19999:
                continue
            self.L = int(k3) + 10000
            self.k2 = round(k3 % 1, 6)
            w, _ = open_platter("D19").waarden(self.L)
            if _s(w[1]).rstrip() == "z":
                continue
            break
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
        self.p = [None] + unpack(bytes(w[6]), 6)[:10]
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        self.s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.e4 = int(unpack(bytes(w[8])[45:48], 2)[1])
        if self.cc[3] in (7, 9):
            while True:
                t.at(21, 0, 79)
                y = t.getal("OPGEGEVEN KLIENT FAILLIET OF VERKEERD ADRES (1=OK / RETURN=ANDERE KLIENT) : ", 2, leeg=0)
                if isinstance(y, (int, float)):
                    break
            if y != 1:
                return False
        if self.e4 == 1:
            for u in range(3, 7):
                self.s[u] = self.s[u] / 100
        self.s1 = list(self.s)
        if self.e4 != E1:
            for u in range(3, 7):
                self.s1[u] = _e2b(self.s1[u]) if self.e4 == 0 else _b2e(self.s1[u])
        self.h0 = h0 = int(self.K)
        if h0 >= 4500:
            self.h5, self.h6 = _frac(self.K, 1), _frac(self.K, 2)
        else:
            self.h5, self.h6 = 2, 0
        self.h7, self.h8 = int(self.cc[7]) % 10, int(self.cc[7]) // 10
        self.spk0 = 1 if h0 == 15886 else 0
        self.a8 = None
        if h0 >= 4500:
            if int(self.cc[7]) % 10 == 0 and self.s1[3] + self.s1[4] >= E8 and self.h5 == 5 and self.h6 > 2:
                self.maak_verkoopfile()
            if self.h7 == 1:
                self.open_verkoopfile()
        # 2360
        self.b08 = self.b09 = self.e08 = self.e09 = 0
        self.b7 = self.d7 = self.c1 = self.c2 = self.c3 = self.c4 = self.c5 = self.c6 = self.c7 = self.c8 = 0
        self.c9 = self.c0 = self.l9 = self.y8 = 0
        self.f3 = self.f4 = self.f5 = 0
        self.l09 = L09_STD
        # btw-nr
        if self.h5 == 1:
            self.s_ = _v(self.N[4])[:16]
            self.snr = -1
        else:
            self.snr = 0 if self.s[1] == 97 else int(self.cc[6]) // 10 * 10 ** 9 + self.s[1]
            self.s_ = "BE"
            if self.snr != 0:
                self.s_ += cnv(self.snr, "#,###,###,###")
        # OGM
        g0 = self.f0 * 10 ** 5 + h0
        g1 = g0 % 97
        if g1 == 0:
            g1 = 97
        g0 = g1 + g0 * 100
        g = cnv(g0, "###,####,#####")
        self.g_s = "***" + g[:3] + "/" + g[4:8] + "/" + g[9:] + "***"
        self.g3 = self.a[2]
        # scherm
        t.cls()
        t.p(wnum(self.K))
        t.at(0, 20).p(_v(self.N[1]))
        t.at(0, 55).p("BTWNR.:" + ("-" if self.snr == 0 else _v(self.s_)))
        t.at(1, 20).p(_v(self.N[2]))
        t.at(1, 55).p("TELNR.:" + wnum(self.s[2]))
        t.at(2, 20).p(_v(self.N[3]))
        t.at(2, 55).p("CUMUL :" + wnum(self.s1[4]))
        if self.snr >= 0:
            t.at(3, 20).p(_v(self.N[4]))
        t.at(3, 55).p("SALDO :" + wnum(self.s1[6]))
        t.at(4, 1).p("EMAIL:" + _v(self.em0))
        t.at(4, 55).p("AttDat:" + pu("##,##,##", self.p[10]))
        fc0 = int(self.s01[2]) // 10 ** 8
        if fc0 > 4:
            fc0 = 0
        if self.em0.rstrip() in (".", ""):
            fc0 = 2
        elif fc0 == 0:
            fc0 = 1
        t.at(5, 20).p(FC0_S[fc0] if fc0 < len(FC0_S) else "")
        return True

    def maak_verkoopfile(self):
        """CREEREN VAN VERKOOPFILE (9320), in de werkkopie zoals INVERKGR."""
        t = self.t
        t.pl("")
        t.pl("VERKOOPFILE BIJHOUDEN BIJ KLIENT :" + wnum(self.K).ljust(16) + _v(self.N[1]))
        while True:
            x3 = t.getal("JA=1/NEE=0 : ", 2, leeg=0)
            if isinstance(x3, (int, float)):
                break
        if x3 != 1:
            self.h7 = 9
        elif inverkgr.verkoopfile(self.h0) is not None:
            t.invoer("FOUT OPGETREDEN BIJ CREEREN VERKOOPFILE -- DRUK RETURN VOOR AFWERKEN FACTUUR : ", 1)
            return
        else:
            inverkgr._schrijf(self.d, f"A#{self.h0:05d}.json", [[0.0, 0.0, 0.0] for _ in range(98)],
                              f"{self.prog}: verkoopfile {self.h0} aangemaakt")
            self.h7 = 1
        self.cc[7] = self.h8 * 10 + self.h7

    def open_verkoopfile(self):
        """OPHALEN VERKOOPCIJFERS (8090)."""
        self.j2 = 2 if self.d2 % 10 % 2 == 0 else 1
        v = inverkgr.verkoopfile(self.h0)
        self.a8 = [list(r) for r in v] if v else [[0.0, 0.0, 0.0] for _ in range(98)]

    def klant_bewaar(self, boeking):
        """VRIJMAKEN KLIENT (7350); bij een boeking ook S(), P(), C() (6390-6460)."""
        if not boeking:
            return  # enkel het bezet-teken
        w = list(self.kw)
        s = list(self.s)
        if self.e4 == 1:
            for u in range(3, 7):
                s[u] = round(s[u] * 100)
        n3 = bytes(w[3])
        w[3] = n3[:29] + b"z" + n3[30:]
        w[5] = pack(s[1:7], 9, True)
        w[6] = pack(self.p[1:11], 6)
        w[7] = pack(self.cc[1:9], 2)
        schrijf_da("D19", self.L, w, f"{self.prog} klant {int(self.K)}")
        self.ch(9, self.L, "klant")

    # ------------------------------------------------------------------ factuurtekst
    def open_fact(self):
        """OPENEN TXT FILE (12200) + VFU (8220) + hoofding formulier 5 (5990)."""
        self.dr = dr = Fdruk()
        dr.t("\x1bB")
        dr.t("\x07\x12(.24678A\x00")
        dr.sel()
        d = self.dr
        d.t("\x0b")
        d.tab(15)
        if self.k1 > 0:
            d.t("FACTUUR NR : ")
        else:
            d.t("CREDITNOTA NR :  ")
        d.p(pu("#####", self.f0))
        d.hx("\n")
        d.tab(48).t("Klientnr:", wnum(self.K))
        d.nl()
        d00 = cnv(self.d2, "##,##,##")
        d00 = d00[:2] + "/" + d00[3:5] + "/" + d00[6:]
        d.tab(15).p(d00)
        d.tab(48).p("M. " + self.N[1][:27])
        d.tab(15).t(_v(self.s_)).tab(48).t(self.N[2][:22], " ", self.N[2][22:30])
        d.nl()
        d.hx("\n")
        d.tab(48).p(_v(self.N[3]))
        d.hx("\n")
        if self.snr >= 0:
            d.tab(15).p(_v(self.N[4]))
        else:
            d.hx("\n")
        d.t("\x0b")
        d.t("\x1b!\x04")
        d.hx("\n")

    def lijn_druk(self, a, e, g, c0, a4, a5, a6):
        """Printen factuur lijnen (3470-3890), PN5=5."""
        tb1, tb2, tb3, tb4 = 10, 18, 20, 80
        d = self.dr.sel()
        d.hx("\n")
        if a != 0:
            x0 = 2
            if int(a / 10) != 0:
                x0 = 1
            if int(a / 100) != 0:
                x0 = 0
            d.tab(tb1 + x0).t(wnum(a))
        d.tab(tb2).t(" ")
        if a6.strip():
            self.l9 += 4
            d.p(_v(a4))
            d.tab(tb3).p(_v(a5))
            d.tab(tb3).t(_v(a6))
        elif a5.strip():
            self.l9 += 3
            d.p(_v(a4))
            d.tab(tb3).t(_v(a5))
        else:
            self.l9 += 2
            d.t(_v(a4))
        d.tab(tb4).t(" ")
        if a != 0 or e != 0:
            if a == 0:
                d.p(pu(I3890, g, c0))
            else:
                d.p(pu(I3870, e, g, c0))
        else:
            d.hx("\n")

    # ------------------------------------------------------------------ statistiek
    def stat(self, a, g, a4, a5, a6, c0):
        """STATISTIEK FACTUUR (8400)."""
        t = self.t
        sec, sl = int(self.a[2]) // 14 + ST01, int(self.a[2]) % 14
        w, _ = open_platter("D24").waarden(sec)
        w = list(w)
        p3 = g
        if p3 < 0:
            p0 = [self.c * 10 ** 5 + self.f0, abs(p3), 10 ** 7 + self.a[6], 0]
        else:
            p0 = [self.c * 10 ** 5 + self.f0, p3, self.a[6], 0]
        p0[1] = round(p0[1] * 100)
        w[sl] = pack(p0, 8)
        schrijf_da("D24", sec, w, f"{self.prog} stat fact {self.f0}")
        self.ch(60, sec, "stat0")
        self.a[2] += 1
        if not self.a[2] < self.a[3]:
            t.p("ZONE CIJFER STATISTIEK FACTUUR VOL")
            t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
            self.a[2] = self.a[1]
        s0 = 0
        for i, b1 in ((1, a4), (2, a5), (3, a6)):
            sec, sl = int(self.a[6]) // 5 + ST02, int(self.a[6]) % 5
            w, _ = open_platter("D25").waarden(sec)
            w = list(w)
            if not b1.strip():
                b1 = "."
            w[sl] = _s(b1, 36).encode("latin-1", "replace")
            p2 = [None] + unpack(bytes(w[5 + sl]), 8)[:3]
            if i != 3:
                p2[1], p2[2] = 10 ** 7 + self.f0, self.a[6] + 1
            else:
                p2[1], p2[2] = self.f0, 0
            if a == 0:
                if s0 == 0:
                    p2[3], s0 = c0, 1
                else:
                    p2[3] = 0
            else:
                a0 = min(a, 9999)
                if s0 == 0:
                    p2[3], s0 = abs(a0) * 10 ** 4 + c0, 1
                else:
                    p2[3] = 0
            w[5 + sl] = pack(p2[1:4], 8)
            schrijf_da("D25", sec, w, f"{self.prog} stat tekst fact {self.f0}")
            self.ch(60, sec, "stat1")
            self.a[6] += 1
            if not self.a[6] < self.a[7]:
                t.p("ZONE TEKST STATISTIEK FACTUUR VOL")
                t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
                self.a[6] = self.a[5]
        self.stat_bewaar()

    def stat_korting(self):
        """WEGSCHRIJVEN KORTING CONTANT BIJ STATISTIEK (15150)."""
        g3 = int(self.g3)
        sec, sl = g3 // 14 + ST01, g3 % 14
        w, _ = open_platter("D24").waarden(sec)
        w = list(w)
        p0 = unpack(bytes(w[sl]), 8)[:4]
        p0[3] = self.kc0
        if p0[3] < 0:
            p0[2] = 10 ** 7 + p0[2] % 10 ** 7
            p0[3] = abs(p0[3])
        p0[3] = round(p0[3] * 100)
        w[sl] = pack(p0, 8)
        schrijf_da("D24", sec, w, f"{self.prog} stat korting fact {self.f0}")
        self.ch(60, sec, "stat0")

    # ------------------------------------------------------------------ factuur ingeven
    def masker(self):
        t = self.t
        t.at(6, 1, 20).p("AANTAL(.1=END):")
        t.at(8, 1).p("1` LIJN:")
        t.at(9, 1).p("2` LIJN:")
        t.at(10, 1).p("3` LIJN:")
        t.at(12, 1).p("PRS (kn=neg/.1=END) IN " + E_S + ":")
        t.at(12, 40).p("BTW CODE:")
        t.at(12, 53).p("VERK CD(0=LN WEG):")
        t.at(16, 0).box(7, 79)
        for i in range(1, 8):
            for k, j in ((0, i), (20, i + 7), (40, i + 14), (60, i + 21)):
                n = 15 if k == 60 else 17
                t.at(15 + i, k).p(wnum(j) + (self.a9[j - 1] if j <= len(self.a9) else "")[:n])

    def btw_check(self, c0, e):
        """6990-7090: volgende stap (3240 = verkoopcode, 3000 = prijs)."""
        t = self.t
        r = self.b9t
        b = (self.b9 - 1) * 10
        if c0 == 1 and self.p[10] == 0 and e > 0:
            while True:
                t.at(15, 1, 79)
                p10 = t.getal("BTW" + wnum(r[b + 1] * 100) + "% MET ATTEST----GEEF ATTESTDAT. : ", 7, leeg=self.p[10])
                if isinstance(p10, (int, float)):
                    break
            self.p[10] = p10
            if p10 != 0:
                return 3240
            while True:
                t.at(16, 1, 79)
                p9 = t.getal("GENIET KLANT VAN SPECIALE BTW-TARIEF -- JA = 1 / NEE = RETURN : ", 2, leeg=2)
                if isinstance(p9, (int, float)) and p9 in (1, 2):
                    break
            return 3240 if p9 == 1 else 3000
        vragen = None
        if c0 == 1 and self.p[10] == 0 and e < 0:
            vragen = "CREDITNOTA AAN CODE 1 (" + wnum(r[b + 1] * 100) + " % ) -- JA =1 / NEE = RETURN : "
        elif c0 == 2 and self.p[10] != 0 and e > 0:
            t.at(15, 1, 79).p("BTW" + wnum(r[b + 2] * 100) + "% NIET MOGELIJK MET ATTEST")
            return 3000
        elif c0 == 2 and self.p[10] != 0 and e < 0:
            vragen = "CREDITNOTA AAN CODE 2 (" + wnum(r[b + 2] * 100) + " % ) -- JA =1 / NEE = RETURN : "
        elif c0 == 3 and self.p[10] != 0:
            vragen = "FACTUUR/CREDITNOTA AAN CODE 3 (" + wnum(r[b + 3] * 100) + " %) MET ATTTESTDATUM--JA=1/NEE=RETURN: "
        if vragen is None:
            return 3240
        while True:
            t.at(15, 1, 79)
            y = t.getal(vragen, 2, leeg=0)
            if isinstance(y, (int, float)):
                break
        return 3240 if y == 1 else 3000

    def lijnen(self):
        """2770-4000. False = factuur geannuleerd (A of E = .1 ... 4690)."""
        t = self.t
        self.masker()
        a4, a5, a6 = self.a4, self.a5, self.a6
        while True:  # 2810
            a = g = e = 0
            self.c0 = 3
            self.a4, self.a5, self.a6 = a4, a5, a6
            lbl = 2850
            while True:
                if lbl == 2850:
                    t.at(15, 1, 79)
                    if self.k1 < 0:
                        t.at(6, 55).p("CREDITNOTA !!!!")
                    t.at(6, 16, 5)
                    a = t.getal("", 5, leeg=a)
                    if not isinstance(a, (int, float)):
                        continue
                    if a == .1:
                        return False
                    lbl = 2940
                if lbl == 2940:
                    t.at(8, 10)
                    a4 = _s(t.invoer("", 39, a4.rstrip()), 39)
                    if a4.rstrip() == ".":
                        lbl = 2850
                        continue
                    lbl = 2950
                if lbl == 2950:
                    t.at(9, 10)
                    a5 = _s(t.invoer("", 39, a5.rstrip()), 39)
                    if a5.rstrip() == ".":
                        lbl = 2940
                        continue
                    lbl = 2960
                if lbl == 2960:
                    t.at(10, 10)
                    a6 = _s(t.invoer("", 39, a6.rstrip()), 39)
                    if a6.rstrip() == ".":
                        lbl = 2950
                        continue
                    lbl = 3000
                if lbl == 3000:
                    e = 0
                    t.at(12, 29, 10)
                    e = t.getal("", 10, leeg=0)
                    if not isinstance(e, (int, float)):
                        continue
                    if e == 0 and a != 0:
                        lbl = 2960
                        continue
                    if e > 999999:
                        continue
                    if e == .1:
                        break  # 2810
                    if e == 0:
                        lbl = 3470
                        break
                    if e > 0 and self.k1 < 0:
                        while True:
                            t.at(15, 1, 79)
                            y = t.getal("CREDITNOTA MET POS. BEDRAG !!! (JA=1 / NEE=RETURN): ", 2, leeg=0)
                            if isinstance(y, (int, float)):
                                break
                        if y != 1:
                            continue
                    lbl = 3140
                if lbl == 3140:
                    t.at(12, 50, 3).p(wnum(self.c0))
                    t.at(12, 49)
                    c0 = t.getal("", 3, leeg=self.c0)
                    if not isinstance(c0, (int, float)):
                        continue
                    self.c0 = c0
                    if c0 <= 0:
                        lbl = 3000
                        continue
                    if c0 == 7 or c0 > 8:
                        continue
                    lbl = self.btw_check(c0, e)
                    if lbl == 3000:
                        continue
                if lbl == 3240:
                    t.at(12, 72, 8).p(wnum(self.c))
                    t.at(12, 71)
                    c = t.getal("", 8, leeg=self.c)
                    if not isinstance(c, (int, float)):
                        continue
                    self.c = c
                    if c <= 0:
                        lbl = 3140
                        continue
                    if c > 98:
                        continue
                    lbl = 3260
                    break
            if lbl == 2850:
                continue
            self.a4, self.a5, self.a6 = a4, a5, a6
            if lbl == 3260:
                c = int(self.c)
                if self.y8 == 0:
                    self.y8 = c
                g = e if a == 0 else wround(a * e, E2)
                if not (H07 == 1 or self.h7 in (0, 9) or self.h0 < 4500) and self.a8 is not None:
                    g5 = g
                    if self.e4 != E1:
                        g5 = _e2b(g5) if self.e4 == 0 else _b2e(g5)
                    self.a8[c - 1][self.j2 - 1] = round(self.a8[c - 1][self.j2 - 1] + g5, 2)
                c0 = self.c0
                if self.c3 == 0:
                    self.c3, self.f3 = c0, self.f3 + g
                elif self.c3 == c0:
                    self.f3 += g
                elif self.c4 == 0:
                    self.c4, self.f4 = c0, self.f4 + g
                elif self.c4 == c0:
                    self.f4 += g
                elif self.c7 == 0:
                    self.c7, self.f5 = c0, self.f5 + g
                elif self.c7 == c0:
                    self.f5 += g
                else:
                    t.p("MEER DAN 3 BTW CODEN")
                    lbl = 3990
                self.f3, self.f4, self.f5 = (round(x, 10) for x in (self.f3, self.f4, self.f5))
                if lbl != 3990:
                    lbl = 3470
            if lbl == 3470:
                self.lijn_druk(a, e, g, self.c0, a4, a5, a6)
                if H07 != 1:
                    self.stat(a, g, a4, a5, a6, self.c0)
                t.at(14, 1).p("MAX AANT LIJNEN" + wnum(self.l09) + " LIJNNR:" + wnum(self.l9))
                if self.l9 >= self.l09:
                    return True
            if lbl in (3470, 3990):
                while True:
                    t.at(14, 40)
                    l8 = t.getal("Afsluiten=0/ Nog een lijn=RET : ", 2, leeg=1)
                    if isinstance(l8, (int, float)):
                        break
                if l8 != 1:
                    return True
            # 2810

    # ------------------------------------------------------------------ totalen
    def totalen(self):
        """4040-4590."""
        t = self.t
        e2 = [None, self.f3, self.f4, self.f5]
        self.e08 = round(sum(e2[1:]), 10)
        self.e02 = list(e2)
        self.e09 = self.e08
        self.kc0 = 0
        if self.spk0 != 0:
            while True:
                t.at(16, 0).box(-7, -79)
                t.at(16, 1).p(wnum(self.kc0).ljust(16))
                kc0 = t.getal("   KORTING CONTANT (<0.05=% / CN<0): ", 10, leeg=self.kc0)
                if not isinstance(kc0, (int, float)):
                    continue
                self.kc0 = kc0
                if kc0 == 0:
                    break
                if (kc0 > 0) == (self.k1 > 0):
                    break
                t.at(17, 1, 79)
                t.getal("KORTING HEEFT VERKEERD TEKEN !!! (RETURN): ", 2, leeg=0)
            if self.kc0 != 0:
                if abs(self.kc0) < .05:
                    self.kc0 = self.e08 * abs(self.kc0)
                d = self.dr.sel()
                d.hx("\n")
                d.p(pu(I4200, "KORTING CONTANT", self.kc0))
                self.stat_korting()
                try:
                    k02 = wround(self.kc0 / self.e08, 2)
                except ZeroDivisionError:
                    k02 = 0
                self.e09 = 0
                for i in (1, 2, 3):
                    self.e02[i] = wround(e2[i] * (1 - k02), E2)
                    self.e09 += self.e02[i]
                self.e09 = round(self.e09, 10)
        b9, r = self.b9, self.b9t
        self.c1, self.c5 = (self.c3, self.c5) if self.c3 != 0 else (9, self.c5)
        self.c5 = 9
        self.c2 = self.c4 if self.c4 != 0 else 9
        self.c6 = 9
        self.c8 = self.c7 if self.c7 != 0 else 9
        self.c9 = 9

        def pct(c, cc):
            if cc == 7 and b9 == 3:
                return "25+8"
            return cnv(r[(b9 - 1) * 10 + c] * 100, "##.#") + "%"
        self.c3_s, self.c4_s, self.c5_s = pct(self.c1, self.c3), pct(self.c2, self.c4), pct(self.c8, self.c7)
        self.b2 = [None, 0, 0, 0]
        self.b3 = [None, 0, 0, 0]
        for i, c01 in ((1, self.c1), (2, self.c2), (3, self.c8)):
            self.b2[i] = wround(self.e02[i] * r[(b9 - 1) * 10 + c01], E2)
        for i, c01 in ((1, self.c5), (2, self.c6), (3, self.c9)):
            self.b3[i] = wround(self.e02[i] * r[(b9 - 1) * 10 + c01], E2)
        self.b08 = round(sum(self.b2[1:]), 10)
        self.b09 = round(sum(self.b3[1:]), 10)
        self.t1 = self.e09
        self.tt = round(self.t1 + self.b08 + self.b09, 10)
        if self.spk0 == 1:
            self.tt = round(self.tt + self.kc0, 10)
        self.b2_s = "TE BETALEN BEDRAG" if self.t1 >= 0 else "TE GOED"
        # 4600: de betaalcode wordt in global5 niet meer gevraagd (B8=0)
        self.b8 = 0
        t.at(6, 0, 1280).p("BETAALCODE (kontant=9/niet bet=0) : " + wnum(self.b8))

    def slot_druk(self):
        """4870-5710."""
        d = self.dr.sel()
        d.t("\x1b!\x04")
        if self.h8 == 1:
            d.t("\n")
            d.tab(10).p("Deugdlijk en onvergolden verklaard voor de som van : ")
            d.tab(10).p(letters(self.tt))
        elif self.h8 == 2:
            d.t("\n")
            d.tab(10).p("Vrij van BTW : ................................")
            d.tab(10).p(".....................................")
        d.sel()
        if not (self.y9 == 0 or self.l9 > self.l09 - 6):
            d.t("\n\n\n\x1b!\x50")
            if self.y7 != 1 and self.h5 == 2:
                i = 7 if self.h6 > 2 else 3
            else:
                i = 5 if self.h6 > 2 else 1
            d.p(pu(I9890, self.t9[i]))
            d.t(pu(I9890, self.t9[i + 1]))
            d.hx("\x1b!\x00")
        d.t("\x1b!\x00")
        d.t("\x0b")
        b2 = (self.b2_s + " " + E_S)[:23]
        d.p(pu(I5250, self.c3, self.c3_s, self.c4, self.c4_s, self.c7, self.c5_s, b2))
        d.t(pu(I5260, self.e02[1], self.e02[2], self.e02[3], self.t1))
        d.t("\x0e")
        d.t(pu(I5280, self.tt))
        d.hx("\x1b!\x00")
        d.p(pu(I5260, self.b2[1], self.b2[2], self.b2[3], self.b08))
        if self.b09 != 0:
            d.p(pu(I5260, self.b3[1], self.b3[2], self.b3[3], self.b09))
        self.overschrijving()
        d.t("\x1b!\x04")
        d.hx("\n\n\n\n")
        tb5 = 7
        codes = (self.c3, self.c4, self.c7)
        if 6 in codes:
            d.hx("\n")
            d.tab(tb5).p("CODE 6:VRIJ VAN BTW ......................")
            d.tab(tb5).p("...............................")
        if 5 in codes:
            d.hx("\n")
            d.tab(tb5).p("CODE 5:BTW VERLEGD NAAR MEDECONTRACTANT")
            d.tab(tb5).p("KONINKLIJK BESLUIT NR 1, ART 20")
        if 4 in codes:
            d.hx("\n")
            d.tab(tb5).p("CODE 4:BTW VERLEGD NAAR MEDECONTRACTANT")
            d.tab(tb5).p("B.T.W. WETBOEK ,ART 51 {2")
        if 1 in codes:
            d.hx("\n")
            d.tab(tb5).t("CD1: WERKEN VOLGENS KB 18,01,2000")
            if self.p[10] != 0:
                d.p("-ATTEST: " + wnum(self.p[10]))
            else:
                d.nl()
        if 8 in codes:
            d.hx("\n")
            d.tab(tb5).p("CODE 8:VRIJ VAN BTW ART.39 OF 42 PAR. 1,2 W.B.T.W.")
        d.hx("\x1b!\x00")
        d.hx("\f")
        self.sluit_fact()

    def _overschr_leeg(self):
        return abs(self.tt - self.b7) < .05 or self.tt < 0

    def overschrijving(self):
        """GEG CONVERTEREN & UITPRINTEN OVERSCHRIJVINGS FORMULIER - EUROPEES MODEL (14310)."""
        d = self.dr
        g_s = self.g_s
        if self._overschr_leeg():
            a0_s = "+XXXXXXX.XX+"
            g_s = " "
        else:
            a0_s = cnv(self.tt - self.b7, P_S).ljust(12)
            a0 = next((i for i, ch in enumerate(a0_s) if ch != "0"), len(a0_s))
            a0_s = " " * a0 + a0_s[a0:]
            a0_s = a0_s[:a0 - 1] + "+" + a0_s[a0:] if a0 >= 1 else a0_s
            a0_s = a0_s.replace(".", ",", 1)
        b0_23 = a0_s
        if self.of0 == 1:
            d.t("\x1bD\x00", "\x1bD", "N\x00").hx("\x0b\t03")
            d.t("\x1bD\x00", "\x1bD", "\n<\x00").hx("\x0b\t \t" + b0_23)
            d.t("\x1bD\x00", "\x1bD", "\x03\x1c7P\x00").hx("\x0b\t \t" + " " + "\t \tT")
            d.t("\x1bD\x00", "\x1bD", "\x03\x1c7\x00").hx("\x0b\t \t" + "M. " + self.N[1][:29] + "\t ")
            d.t("\x1bD\x00", "\x1bD", "\x03\x1c7\x00").hx("\x0b\t \t" + _v(self.N[2]) + "\t ")
            d.t("\x1bD\x00", "\x1bD", "\x03\x1c7\x00").hx("\x0b\t \t" + _v(self.N[3]) + "\t ")
            d.t("\x1bD\x00", "\x1bD", "\x03\x1c\x00").hx("\x0b\t \t" + g_s)
            return
        d.t("\x0b").p(" ")
        d.t("\x0b").p(" ")
        d.tab(10).t("Naam begunstigde:").tab(30).p(self.nb)
        b = b0_23.strip(" ")
        d.hx("\n")
        d.tab(10).t("Te betalen bedrag:").tab(30).p(b[1:], " ", E1_S)
        d.hx("\n")
        d.tab(10).p("Op rekeningnummer:")
        d.tab(10).t("IBAN:").tab(30).p(self.ib)
        d.tab(10).t("BIC:").tab(30).p(self.bb)
        d.hx("\n")
        d.tab(10).t("Mededeling:").tab(30).p(_v(g_s))
        d.hx("\n\n")
        d.tab(10).t("Belangrijk:").tab(30).p("Voer deze mededeling in bij de gestructureerde")
        d.tab(30).p("mededeling bij Uw overschrijving")

    def sluit_fact(self):
        """CLOSE PRINT DEVICE: UFCnnnnn.TXT in UITGFACT (SERVER2012-kopie)."""
        os.makedirs(self.uitgfact, exist_ok=True)
        pad = os.path.join(self.uitgfact, f"UFC{int(self.f0):05d}.TXT")
        self.dr.bewaar(pad)

    def annuleer(self):
        """Annuleren factuur (4690)."""
        d = self.dr.sel()
        d.hx("\x1b!\x00")
        d.hx("\f")
        self.sluit_fact()

    # ------------------------------------------------------------------ boeken
    def lees_ufact(self, f):
        l2, l6 = int(f) // 4 + 10000, int(f) % 4
        w, _ = open_platter("D23").waarden(l2)
        b = bytes(w[l6])
        return l2, l6, list(w), [None] + unpack(b[:30], 6)[:10], [None] + unpack(b[30:60], 9, True)[:6]

    def schrijf_ufact(self, l2, l6, w, fu1, fu2, reden):
        w[l6] = pack(fu1[1:11], 6) + pack(fu2[1:7], 9, True)
        schrijf_da("D23", l2, w, reden)
        self.ch(23, l2, "fact")

    def boeken(self):
        """6160-6770. False = einde (factuurboek vol)."""
        f0 = self.f0
        if self.p[3] != 0:  # 6210 REM "voor boeken": IF P(3)=0 THEN 6270 (REM loopt tot de dubbelpunt)
            l2, l6, w, fu1, fu2 = self.lees_ufact(self.p[3])
            fu1[6] = f0
            self.schrijf_ufact(l2, l6, w, fu1, fu2, f"{self.prog} vorige fact {int(self.p[3])} -> {f0}")
        f1 = [None, self.e02[1], self.e02[2], self.e02[3], round(self.tt - self.b7, 10), self.tt, self.b7, 0,
              self.kc0]
        l2, l6, w, _, _ = self.lees_ufact(f0)
        fu1, fu2 = [None] + [0] * 10, [None] + [0] * 6
        fu1[1], fu1[2], fu1[4], fu1[5], fu1[7] = f0, self.d2, self.d7, self.h0, self.p[3]
        if self.y8 == 0:
            self.y8 = 1
        fu1[8] = self.c3 * 10 ** 5 + self.c4 * 10 ** 4 + self.c7 * 10 ** 3 + self.b8 * 100 + self.y8
        fu1[9], fu1[10] = D9, self.g3
        fu2[1], fu2[2], fu2[3], fu2[4], fu2[6] = f1[1], f1[2], f1[3], f1[8], f1[4]
        for u in (1, 2, 3, 4, 6):
            fu2[u] = round(fu2[u] * 100)
        self.schrijf_ufact(l2, l6, w, fu1, fu2, f"{self.prog} factuur {f0}")
        s2 = [None, self.t1, round(self.b08 + self.b09, 10), round(self.tt - self.b7, 10)]
        if self.e4 != E1:
            s2 = [None] + [(_e2b(x) if self.e4 == 0 else _b2e(x)) for x in s2[1:]]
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
        self.klant_bewaar(True)
        if self.h7 == 1 and self.h0 > 4499 and self.a8 is not None:
            inverkgr._schrijf(self.d, f"A#{self.h0:05d}.json", self.a8, f"KLIFAK5 fact {f0}: verkoopfile {self.h0}")
            self.ch(44, self.h0, "verkoop")
            ptr = inverkgr._lees("pointers.json", {})
            if str(self.h0) in ptr and ptr[str(self.h0)] != self.h7:
                inverkgr._zet_pointer(self.d, {"K7": self.h0}, self.h7)
        s012 = int(self.s01[2]) // 10 ** 8
        if s012 in (1, 3):
            n = int(self.fe[1])
            self.fe[(n - 1) * 2], self.fe[(n - 1) * 2 + 1] = float(int(self.K)), float(f0)
            self.fe[1] = float(n + 1)
            schrijf_dc("D18", "FACMAIL", self.fe, f"{self.prog} FACMAIL {int(self.K)} fact {f0}")
        mb2 = f1[5]
        while True:
            if abs(mb2) > 99999.99:
                mb0 = (1 if mb2 > 0 else -1) * 99999.99
                mb1 = round(mb2 - mb0, 10)
            else:
                mb0, mb1 = mb2, 0
            self.dagboeklijn(61, mb0)
            if mb1 == 0:
                break
            mb2 = mb1
        schrijf_dc("D18", self.b_naam, [float(x) for x in self.z[1:41]], f"{self.prog} {self.b_naam}")
        self.f0 = f0 = f0 + 1
        self.u[27] = float(self.f9 * 10 ** 5 + f0)
        schrijf_dc("D23", self.m_s, self.u, f"{self.prog} {self.m_s} teller {f0}")
        if f0 < self.f9:
            return True
        self.fout_boek()
        return False

    def dagboeklijn(self, x4, x5):
        z = self.z
        l4 = int(z[3]) % 1000 // 10 + self.b4
        l7 = int(z[3]) % 10
        w, _ = open_platter("D18").waarden(l4)
        w = list(w)
        x = [z[3], self.f0, self.d2, x4, round(x5 * 100), D9]
        z[3] += 1
        w[l7] = pack(x, 7, True)
        schrijf_da("D18", l4, w, f"{self.prog} {self.b_naam} lijn {int(x[0])}")
        self.ch(8, l4, "fin")

    # ------------------------------------------------------------------ einde
    def einde_druk(self):
        """PRINTEN FACTUREN OP WINDOWS PRINTER (7780): F0-1 tot F00."""
        if self.f0 == self.f00 or self.f00 == 0:
            return
        nr = afdruk.standaard_printer()  # global5: PN01=7, zonder vraag
        self.t.at(23, 0, 79).p(f"FACTUREN NAAR : {afdruk.printer_naam(nr)}"[:78])
        for f in range(int(self.f0) - 1, int(self.f00) - 1, -1):
            try:
                _, _, _, fu1, _ = self.lees_ufact(f)
                x, _ = open_platter("D29").waarden(int(fu1[5]) + 10000)
                s01 = unpack(bytes(x[11]), 9, True)[:2]
            except (ValueError, IndexError, TypeError, FileNotFoundError):
                s01 = [0, 0]
            if int(s01[1]) // 10 ** 8 == 3:
                continue
            pad = os.path.join(self.uitgfact, f"UFC{f:05d}.TXT")
            if not os.path.exists(pad):
                continue
            try:
                afdruk.druk_bestand(pad, nr, formulier=PN5, kopies=PN4)
            except (OSError, ValueError) as e:
                druk_return(self.t, f"AFDRUKKEN MISLUKT: {e}"[:60])

    def afsluiten(self, d):
        """7110-7330."""
        t = self.t
        if self.fe[1] > 2:
            while True:
                t.cls()
                if t.invoer("Er zijn nog EMAILS te versturen (1=VERDER) : ", 2).strip() == "1":
                    break
        self.einde_druk()
        t.cls()
        t.pl("BOEKHOUDING ----------- 1  fakboek/finboek")
        t.pl("MENU-------------------0")
        while True:
            t.at(2, 0).p(wnum(1))
            q = t.getal("PROGRAMMA NR? ", 2, leeg=1)
            if isinstance(q, (int, float)) and q in (0, 1):
                break
        if q == 1:
            from ..menu import _taak
            f = _taak("UFAKBOEK")
            if f is None:
                druk_return(t, "UFAKBOEK IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
                return
            f(t, d)

    def run(self, d):
        t = self.t
        self.lees_vast()
        while True:
            self.titel()
            if self.reclame():
                break
        self.a4 = self.a5 = self.a6 = " " * 39
        r = self.fact_datum()
        if not r:
            return
        self.f00 = self.f0
        while r is True:
            r = self.klant()
            if r is None:
                break
            if r is False:
                continue
            self.open_fact()
            if not self.lijnen():
                self.annuleer()
                continue
            self.totalen()
            self.slot_druk()
            if abs(self.k2 - .9) < 1e-9:
                self.f0 += 1
                continue
            if not self.boeken():
                break
        self.afsluiten(d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Klifak5(t, d1, d).run(d)
