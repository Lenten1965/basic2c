"""
BH 13 - UITPRINTEN KLIENTFICHES (KLFICHE, D52).

In global5 kunnen de klantfiches enkel uitgeprint worden bij het afsluiten van de maand (regels 930-960:
vanuit het menu, A9=0 en Q=0, toont KLFICHE de titel en de printerkeuze en keert dan terug naar het menu).
Hier precies hetzelfde.

Bij het afsluiten van de maand (A9=1, laatste schakel van de keten, `fiches(...)`):
1. de verkorte fiches van alle klanten (eerst de abonnees A(1)..A(2), dan A(4)..A(5) van KLIENTA) met
   "pointer uitschrijven" C(8)<>0 en facturen gaan naar het bestand J:\\KLANT\\JJJJ\\FICHEmmj.TXT; C(8) wordt
   weer 0 (werkkopie + CHANGE). Klanten met C(8)=2, of met een vol blad (50 lijnen) waarvan het saldo 0 is,
   komen op de lijst voor het detail;
2. van die klanten wordt de gedetailleerde fiche gemaakt: per vol blad met saldo 0 schuift P(2) door en
   stijgt C(1) (werkkopie), elk blad wordt gearchiveerd als J:\\KLANT\\KLT-kkkkk-cc.TXT (niet afgedrukt).
De afdruk van de keten (PRINTER.TXT) wordt daarna ongewijzigd afgedrukt.
"""
import os

from .. import config
from ..gemeen import cnv, kies_uitvoer, pus, wnum
from ..prijzen import wround
from ..relaties import dc, relatie, schrijf_relatie, ufact
from .uitreks5 import Druk, change

MT = "\x80"
P_ = MT + " ###,###.##"
P2_ = (" ######!   #####!-###,###.##! #!-###,###.##! #!-###,###.##! #!-###,###.##! -###.##!-###,###.##! ##"
       "!-###,###.##!#######! #!-#,###,###.##")
P3_ = (" ######!CN #####!-###,###.##! #!-###,###.##! #!-###,###.##! #!-###,###.##! -###.##!-###,###.##! ##"
       "!-###,###.##!#######! #!-#,###,###.##")
A8 = "-" * 64
A9 = "*" * 64
E0 = 40.3399


class Stop(Exception):
    pass


def _a(b):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return b.rstrip(" ") or " "


class Fiches:
    def __init__(self, t, d1):
        self.t, self.d1 = t, int(d1)
        jj = self.d1 % 100
        self.nd = f"{2000 + jj if jj < 80 else 1900 + jj:04d}"
        w = dc("D11", "NBTWCD")
        self.b9v = [None] + [x for x in w if isinstance(x, float)][:50]
        self.fiche = Druk()  # /21E: J:\KLANT\JJJJ\FICHEmmj.TXT
        self.pr = Druk()  # PRINTER.TXT tijdens het detail (enkel gearchiveerd)
        self.k9 = []
        self.archieven = []

    # --------------------------------------------------------------- klant
    def lees(self, nr):
        r = relatie(nr)
        if r is None or _a(r["N_ruw"][1]) == "z":
            return None
        return r

    def bewaar(self, r, reden):
        """VRIJMAKEN KLIENT (3660): N$(3) pos 30 "z", DATA SAVE DA + CHANGE 9,L."""
        n3 = bytes(r["N_ruw"][3])
        r["N_ruw"][3] = n3[:29] + b"z" + n3[30:]
        schrijf_relatie(r, reden)
        change(9, int(r["nr"]) + 10000, "KLFICHE")

    def kop(self, r, j):
        """UITPRINTEN HOOFDING (2900)."""
        o = self.o
        n = r["N_ruw"]
        if j != 3:
            o.t(wnum(r["K"])).komma().t(_a(n[1])).komma().t(_a(n[2])).komma().p(_a(n[3]))
        else:
            s, s1 = self.s, self.s1
            o.t("\x0e")
            o.p("KLIENTFICHE - DH.ALAIN ", wnum(self.d1), "  Blz :", wnum(self.c[1]), "    ", wnum(r["K"]))
            o.hx("\n")
            o.t("Naam  :", _a(n[1])).tab(48).t("BTW nr  :", self.s_).tab(73).t("Tel nr  :", wnum(s[2]))
            o.tab(98).p("ond dat:", wnum(self.p[8]), wnum(self.p[10]))
            o.t("Adres: ", _a(n[2])).tab(48).t("vor cum :", pus(P_, s1[3])).tab(73).t("Cum goed:", pus(P_, s1[4]))
            o.tab(98).p("cum BTW:", pus(P_, s1[5]))
            o.t("Stad : ", _a(n[3])).tab(48).t("Adr opst: ", _a(n[4])).tab(98).p("Saldo  :", pus(P_, s1[6]))
            o.hx("\n")
        o.p(A9 + A9 + A9[:7])
        lb = [MT + "     Goed", MT + "      BTW", MT + "   TAX", MT + "   Totaal", MT + "    Saldo", MT + "   Tot Sal"]
        o.p(pus(P2_, "Datum", "Faktnr", lb[0], "C", lb[0], "C", lb[0], "C", lb[1], lb[2], lb[3], "C", lb[4],
                "Bet dat", "C", lb[5]))
        o.p(A8 + A8 + A8[:7])
        self.l09 = 0

    def lijn(self, fu1, fu2, saldo):
        """BEREKENEN FACTUUR + PRINTEN FACTUURLIJN - NIEUWE STRUCTUUR (8630, 9010)."""
        e4 = int(fu1[9]) % 10
        fu3 = list(fu2)
        e6 = 0
        if e4 == 1:
            e6 = 2
            for u in (1, 2, 3, 6):
                fu3[u] = fu2[u] / 100
        else:
            for u in (1, 2, 3, 6):
                fu3[u] = wround(fu3[u] / E0, 2)
        f2 = int(fu1[2])
        jj = f2 % 100
        b9 = 2 if (2000 + jj if jj < 80 else 1900 + jj) * 100 + f2 // 100 % 100 < 199601 else 1
        c8 = int(fu1[8])
        c1, c2, c3 = c8 // 10 ** 5 % 10, c8 // 10 ** 4 % 10, c8 // 1000 % 10
        c5, c4 = c8 // 100 % 10, c8 % 100
        if c4 == 0:
            c4 = 28
        x = [0.0, 0.0, 0.0]
        for k, c in enumerate((c1, c2, c3)):
            if c:
                x[k] = wround(fu3[k + 1] * self.b9v[(b9 - 1) * 10 + c], e6)
        x5 = x[0] + x[1] + x[2]
        x06 = fu3[1] + fu3[2] + fu3[3] + x5
        saldo = round(saldo + fu3[6], 2)
        img = P2_ if fu3[1] + fu3[2] + fu3[3] > 0 else P3_
        self.o.p(pus(img, fu1[2], fu1[1], fu3[1], c1, fu3[2], c2, fu3[3], c3, x5, " ", x06, c4, fu3[6], fu1[4], c5,
                     saldo))
        return saldo

    def archiveer(self, k, c0):
        """ARCHIVEREN PER BLAD (7540) met PR0=0: J:\\KLANT\\KLT-kkkkk-cc.TXT, niet afdrukken."""
        pad = os.path.join(config.J_MAP, "KLANT", f"KLT-{int(k):05d}-{c0:02d}.TXT")
        self.o.bewaar(pad)
        self.archieven.append(pad)
        self.o = self.pr = Druk()
        return c0 + 1 if c0 < 99 else 1

    def klant(self, nr, j):
        """1410-2510 voor één klant. j = 1/2 (verkort) of 3 (detail)."""
        t = self.t
        r = self.lees(nr)
        if r is None:
            return
        c = list(r["C"])
        c0 = int(c[1])
        if j != 3:
            if c[8] == 0:
                return
            if r["P"][3] == 0:
                return
            if c[8] == 2:
                self.k9.append(int(r["K"]))
                return
        if c[8] != 0:  # pointer uitschrijven resetten
            r["C"][8] = 0
            self.bewaar(r, f"KLFICHE {int(r['K'])} C(8)=0")
            c = list(r["C"])
        p = list(r["P"])
        if p[3] == 0:
            return
        s = list(r["S"])
        if r["T2"][2] == 1:
            for u in range(3, 7):
                s[u] = s[u] / 100
        s1 = list(s)
        if r["T2"][2] != 1:
            for u in range(3, 7):
                s1[u] = wround(s1[u] / E0, 2)
        s01 = 0 if s[1] == 97 else int(c[6] / 10) * 10 ** 9 + s[1]
        self.s_ = "BE"
        if s01 != 0:
            v = cnv(s01, "#,###,###,###")
            if "#" not in v:
                self.s_ = "BE" + v
        self.c, self.p, self.s, self.s1 = c, p, s, s1
        self.kop(r, j)
        saldo = 0.0
        f1 = p[2]
        while f1:
            fu = ufact(f1)
            if fu is None or int(r["K"]) != int(fu[0][5]):
                raise Stop("FAKTUUR BEHOORT NIET AAN DEZE KLIENT")
            fu1, fu2 = fu
            saldo = self.lijn(fu1, fu2, saldo)
            f8 = int(fu1[6])
            if f8 == 0:
                break
            self.l09 += 1
            if self.l09 >= 50:  # afsluiten blad (2100)
                if j == 3:
                    self.o.hx("\f")
                self.c[1] = self.c[1] + 1 if self.c[1] < 99 else 1
                if saldo == 0:
                    if j != 3:
                        self.k9.append(int(r["K"]))
                    else:
                        r = relatie(nr)
                        r["P"][2] = f8
                        r["C"][1] = r["C"][1] + 1 if r["C"][1] < 99 else 1
                        self.bewaar(r, f"KLFICHE {nr} blad {int(r['C'][1])}")
                        self.c[1] = r["C"][1]
                        c0 = self.archiveer(nr, c0)
                self.kop(r, j)
            f1 = f8
        if j == 3:
            self.o.hx("\f")
            c0 = self.archiveer(nr, c0)
        else:
            self.o.hx("\n\n\n")
        if abs(saldo - s1[6]) >= .04:
            t.at(21, 0, 80).p("\x07SALDO NIET JUIST - (VOLGENDE KLANT=RETURN) : ")
            t.invoer(None, 4)

    def run(self):
        a = dc("D19", "KLIENTA")
        t = self.t
        self.o = self.fiche
        for j, (k1, k2) in ((1, (a[0], a[1])), (2, (a[3], a[4]))):
            t.p(wnum(k1) + " " * 2 + wnum(k2))
            for i in range(int(k1), int(k2) + 1):
                if i % 100 == 0:
                    t.at(18, 50, 10).p(wnum(i))
                self.klant(i, j)
        self.fiche.hx("\f")
        m = self.d1 // 100 % 100 * 10 + self.d1 % 10
        pad = os.path.join(config.J_MAP, "KLANT", self.nd, f"FICHE{m:03d}.TXT")
        self.fiche.bewaar(pad)
        self.archieven.insert(0, pad)
        self.o = self.pr
        k3 = None
        for k in self.k9:
            if k == k3:
                continue
            k3 = k
            self.klant(k, 3)


def fiches(t, d1):
    """Keten (A9=1): geeft een melding of None."""
    f = Fiches(t, d1)
    try:
        f.run()
    except Stop as e:
        return str(e)
    return None


def start(t, d):
    t.cls()
    t.at(0, 10).p("UITPRINTEN KLIENTFICHES - ALAIN")
    kies_uitvoer(t, 2, 30)
