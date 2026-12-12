r"""
AF 30 - SPECIALE LIJSTEN VAN KLIENTEN / LEVERANCIERS (LISTKL1, D52, "LIJST VAN KL/LEV. VOLGENS BEPAALDE
VOORWAARDEN W & A - LISTKL1- MENU.AF-NR 30").

Zoals global5, na de printerkeuze:
  3 = LIJST VAN TE SCHRAPPEN KLIENTEN/LEVERANCIERS OP BASIS VAN FACTUREN: klanten (1 = depa 1-4499,
      4500 = dhol 4500-19999, 99 = alle) of leveranciers (20000-20999) waarvan de laatste factuur (D23 uitgaand,
      D22 inkomend) van het selectiejaar (standaard 2018) of vroeger is, of die geen factuur hebben; met de
      uitzonderingen van global5 (betaalcode 6/9/17/18, VIVENDO / DE OOSTENDSE HAARD / B.M.H., S(6), bonnen,
      werkbons, klanten .3/.6/.7/.9 boven 4500); 3 = ander selectiejaar;
  2 = LIJST VAN VERGETEN BTWNRS: klanten 1-19999 met een kleine letter v/r/c/k/h in de naam, zonder btw-nr
      (of 100000070) en met een eerste factuur (5840; regel 1470 "REM ... : IF J0=3 THEN 1480: GOTO 5840" - een
      REM loopt in BASIC-2C maar tot de dubbelpunt);
  4 = KLANTEN AUTOMATISCH SCHRAPPEN: 0 = de lijst voor export laten maken (EX0=1: zonder hoofding, totalen en
      bladwissels), 1 = c:\wangprint\tewissenkl.TXT inlezen en dan STOP "voor schrappen" (zoals global5: het
      schrappen zelf loopt pas na CONTINUE en is niet omgezet).
  1 = LIJST VAN FOUTIEVE ONDERHOUDSDATA is niet omgezet (onderhoud valt buiten de omzetting).
Het bezet zetten van klanten wordt niet nagebootst; alles alleen lezen.
"""
import os

from ..gemeen import kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter
from ..relaties import ufact
from ..wangbestand import unpack
from .uitreks5 import Druk

IMG1230 = "#####  ##############################  #####"
IMG1890 = "#####.##!##########################  ##########################  ########################## !######!######!#####!#########"
IMG2100 = "#####.#!##########################  ##########################  ########################## !######### !######"
BLZ0 = 54


class _Stop(Exception):
    pass


def _t(b, n=30):
    if isinstance(b, (bytes, bytearray)):
        b = bytes(b).decode("latin-1")
    return (b or "")[:n].ljust(n)


def _jaar(f2):
    """DATUM CONVERSIE (17590): ddmmjj -> jaar."""
    j = int(f2) % 100
    return 2000 + j if j < 80 else 1900 + j


class Listkl1:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        self.y9, self.y8 = 2018, 0
        self.ex0 = 0
        self.h = 0
        self.j = 0
        self.w = None

    def g(self, prompt, lengte, leeg=None):
        while True:
            v = self.t.getal(prompt, lengte, leeg=leeg)
            if isinstance(v, (int, float)):
                return v

    def run(self):
        try:
            self._run()
        except _Stop as e:
            self.t.at(22, 0, 80).p(("STOP " + str(e)).rstrip()[:60] + " (DRUK RETURN) : ")
            self.t.invoer(None, 4)

    def _run(self):
        t = self.t
        while True:  # 1000
            t.cls()
            t.at(0, 10).p("SPECIALE LIJSTEN VAN KLIENTEN / LEVERANCIERS")
            t.at(1, 0).p("EX0=1 voor Export")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return
            while True:
                t.at(5, 10).p("4 = KLANTEN AUTOMATISCH SCHRAPPEN")
                t.at(6, 10).p("3 = LIJST VAN TE SCHRAPPEN KLIENTEN/LEVERANCIERS OP BASIS VAN FACTUREN")
                t.at(7, 10).p("2 = LIJST VAN VERGETEN BTWNRS BIJ KLIENTEN")
                t.at(8, 10).p("1 = LIJST VAN FOUTIEVE ONDERHOUDSDATA")
                t.at(10, 10).p("0 = EINDE")
                t.at(13, 10, 69)
                j0 = int(self.g("WELKE JOB (ANDERE PRINTER=-1) : ", 3))
                if j0 <= 4:
                    break
            if j0 == 0:
                return
            if j0 < 0:
                continue
            if j0 == 1:
                t.at(20, 0, 80).p("ONDERHOUDSDATA: NIET OMGEZET (DRUK RETURN) : ")
                t.invoer(None, 4)
                continue
            if j0 == 4:
                self.schrappen()
                continue
            if j0 == 2:
                self.w = Druk()
                self.w.p("OVERZICHT VERGETEN BTWNRS op : ", wnum(self.d1))
                self.w.hx("\n")
                self.w.p(pu(IMG1230, "KLNR", "NAAM", "1 ste Fact"))
                self.w.hx("\n")
                self.btw_lus()
                continue
            self.job3()

    # ------------------------------------------------------------------ job 3 (1270-1760)
    def job3(self):
        t = self.t
        while True:  # 1270
            self.y8 = self.y9
            self.teller0 = self.teller01 = 0
            t.cls()
            t.at(0, 0).p("LIJST VAN KLANTEN/LEVERANCIERS MET MET LAATSTE FACTUURDATUM <= SELECTIEJAAR")
            t.at(2, 10).p("SELECTIEJAAR :", wnum(self.y9))
            t.at(10, 10).p("KLIENTEN      = 1")
            t.at(11, 10).p("LEVERANCIERS  = 2")
            t.at(12, 10).p("SELECTIEJAAR  = 3")
            t.at(14, 10).p("EINDE=0")
            t.at(17, 10)
            j = int(self.g("WELKE JOB : ", 3))
            self.j = j
            if j == 0:
                return
            if not 1 <= j <= 3:
                continue
            if j == 3:
                t.at(19, 10)
                self.y9 = int(self.g("Geef nieuwe selectiejaar  : ", 5))
                continue
            if j == 1:
                t.cls()
                t.at(2, 10).p("KLANTEN >4500 - KLANTEN .3 / .6 / .7 / .9")
                t.at(4, 10).p("FAILLIET / DOSSIER BIJ ADVOKAAT / NOOIT LEVEREN / WEIGERT FACTUUR")
                t.at(6, 10).p("KLANTEN ABONNEES - VIVENDO / B.M.H / DE OOSTENDSE HAARD")
                t.at(8, 10).p("WORDEN NIET IN DE LIJST OPGENOMEN")
                while True:
                    self.h = 0
                    t.at(14, 10)
                    p = int(self.g("GEEF EERSTE KLNR (1=DEPA / 4500 =DHOL / ALLE = 99 ) : ", 6, leeg=1))
                    if p == 0:
                        break
                    if p == 1:
                        p1 = 4499
                    elif p >= 4500:
                        p1 = 19999
                    elif p == 99:
                        p, p1 = 1, 19999
                    else:
                        p1 = 0
                    if p <= p1:
                        break
                if p == 0:
                    continue
            else:
                while True:
                    self.h = 0
                    t.cls()
                    t.at(14, 10)
                    p = int(self.g("GEEF EERSTE LEVERANCIERSNR (>=20000 ) : ", 6, leeg=20000))
                    p1 = 20999
                    if p == 0 or p <= p1:
                        break
                if p == 0:
                    continue
            self.w = Druk()
            self.lus(p, p1)

    def lus(self, p, p1):
        """1430-1750."""
        t = self.t
        self.teller0 = getattr(self, "teller0", 0)
        self.teller01 = getattr(self, "teller01", 0)
        self.bln0 = 0
        j = self.j
        for i in range(p, p1 + 1):
            try:
                w, _ = open_platter("D19").waarden(i + 10000)
            except ValueError:
                continue
            k = float(w[0])
            n = [None] + [_t(x) for x in w[1:5]]
            if i % 250 == 0:
                t.p(wnum(k), n[1][:40].rstrip(), eind="\n")
            if n[1].rstrip(" ") == "z":
                self.teller01 += 1
                continue
            s_ = [None] + unpack(w[5], 9, True)
            pp = [None] + unpack(w[6], 6)
            c = [None] + unpack(w[7], 2)
            s = 0
            if j != 2 and i >= 4500:
                if int(round(k % 1, 6) * 10) in (3, 6, 7, 9):
                    continue
            if c[3] in (6, 9, 17, 18):
                continue
            if n[1][:7] == "VIVENDO" or n[1][:18] == "DE OOSTENDSE HAARD" or n[1][:6] == "B.M.H.":
                continue
            if s_[6] != 0:
                continue
            if j != 2:
                if pp[7] != 0 or pp[9] != 0:
                    continue
                if pp[3] != 0:
                    f = ufact(int(pp[3]))
                    if f is not None and _jaar(f[0][2]) <= self.y8:
                        s = 1
                else:
                    s = 1
            else:
                if pp[3] != 0:
                    if _jaar(self.ink_datum(int(pp[3]))) <= self.y8:
                        s = 1
                else:
                    s = 1
            if s != 1:
                continue
            if j == 2:
                self.lev_lijn(k, n, s_, pp)
            else:
                self.kl_lijn(k, n, s_, pp)
        w = self.w
        if self.ex0 != 1:
            w.hx("\n")
            w.p("TOTAAL AANTAL TE SCHRAPPEN OP LIJST : ", wnum(self.teller0))
            w.hx("\n")
            w.p("TOTAAL AANTAL LEGE PLAATSEN : ", wnum(self.teller01))
            w.hx("\f")
        lever_af(t, w.wang().rapport("listkl1", formulier=0, kopies=1, liggend=True), self.keuze)

    def btw_lus(self):
        """Job 2: lus 1430 met 1470 "IF J0=3 THEN 1480: GOTO 5840" (de REM loopt maar tot de dubbelpunt):
        OPSPOREN VAN VERGETEN BTWNRS (5840) - naam met een kleine letter v/r/c/k/h, geen btw-nr (S(1)=0 of
        100000070) en een eerste factuur P(1); daarna de totalen zoals job 3."""
        t = self.t
        self.teller0 = getattr(self, "teller0", 0)
        self.teller01 = getattr(self, "teller01", 0)
        self.bln0 = getattr(self, "bln0", 0)
        w = self.w
        for i in range(1, 20000):
            try:
                rec, _ = open_platter("D19").waarden(i + 10000)
            except ValueError:
                continue
            n1 = _t(rec[1])
            if not any(ch in n1 for ch in "vrckh"):
                continue
            s_ = [None] + unpack(rec[5], 9, True)
            if s_[1] != 100000070:  # bij 100000070 blijft P() van de vorige klant staan (5940 overgeslagen)
                if s_[1] != 0:
                    continue
                self.p_btw = [None] + unpack(rec[6], 6)
                if self.p_btw[1] == 0:
                    continue
            pp = getattr(self, "p_btw", [None, 0])
            if i % 250 == 0:
                t.p(wnum(float(rec[0])), n1.rstrip(), eind="\n")
            w.p(pu(IMG1230, float(rec[0]), n1, pp[1]))
            self.bln0 += 1
            if self.bln0 >= BLZ0:
                w.hx("\f")
                w.hx("\n\n")
                self.bln0 = 0
        if self.ex0 != 1:
            w.hx("\n")
            w.p("TOTAAL AANTAL TE SCHRAPPEN OP LIJST : ", wnum(self.teller0))
            w.hx("\n")
            w.p("TOTAAL AANTAL LEGE PLAATSEN : ", wnum(self.teller01))
            w.hx("\f")
        lever_af(t, w.wang().rapport("listkl1", formulier=0, kopies=1, liggend=True), self.keuze)

    def ink_datum(self, p3):
        """LEZEN INK FACT - NIEUWE STRUCTUUR (2710): FI1(2)."""
        w, _ = open_platter("D22").waarden(p3 // 2 + 10000)
        b = bytes(w[p3 % 2])
        fi1 = [None] + unpack(b[:42], 6)
        if fi1[1] != 0 and fi1[1] != p3:
            raise _Stop("Fout in link bij lezen factuur - nieuwe structuur")
        return fi1[2]

    def pagina(self):
        if self.ex0 == 1:
            return
        self.bln0 += 1
        if self.bln0 >= BLZ0:
            self.w.hx("\f")
            self.w.hx("\n\n")
            self.bln0 = 0

    def kl_lijn(self, k, n, s_, pp):
        """UITPRINTEN KLIENTENINFO (1780)."""
        w = self.w
        if self.h != 1:
            if self.ex0 != 1:
                w.p("\x0e", "LIJST KLANTEN WAARVAN LAATSTE FAKTUUR DATEERT VAN", wnum(self.y8), " OF OUDER")
                w.hx("\n")
            w.p(pu(IMG1890, "KLNR", "NAAM", "STRAAT", "GEMEENTE", "BONNR", "WERKB", "LLFCT", "TEL"))
            if self.ex0 != 1:
                w.hx("\n\n")
            self.h = 1
            self.bln0 = 0
        self.teller0 += 1
        w.p(pu(IMG1890, k, n[1], n[2], n[3], pp[7], pp[9], pp[3], s_[2]))
        self.pagina()

    def lev_lijn(self, k, n, s_, pp):
        """UITPRINTEN LEV. INFO (1990)."""
        w = self.w
        if self.h != 1:
            if self.ex0 != 1:
                w.p("\x0e", "LIJST LEV. WAARVAN LAATSTE FAKTUUR DATEERT VAN", wnum(self.y8), " OF OUDER")
                w.hx("\n")
            w.p(pu(IMG2100, "LEV.NR", "NAAM", "STRAAT", "GEMEENTE", "TEL", "LLFCT"))
            if self.ex0 != 1:
                w.hx("\n\n")
            self.h = 1
            self.bln0 = 0
        self.teller0 += 1
        w.p(pu(IMG2100, k, n[1], n[2], n[3], s_[2], pp[3]))
        self.pagina()

    # ------------------------------------------------------------------ job 4 (24180-24290)
    def schrappen(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("WISSEN KLANTEN OP BASIS VAN tewissenkl.txt-FILE")
        while True:
            t.at(2, 10)
            sw0 = self.g("Is tewissenkl.txt file aangemaakt en aangepast (JA=1 / NEE=0): ", 2)
            if sw0 in (0, 1):
                break
        if sw0 == 0:
            while True:
                t.at(6, 10)
                sw1 = self.g("PRINT LIJST TE SCHRAPPEN KLANTEN (1=JA / 0=EINDE): ", 2)
                if sw1 in (0, 1):
                    break
            if sw1 == 1:
                self.ex0 = 1
            return
        t.at(10, 10)
        if self.g("JOB UITVOEREN (0=EINDE) : ", 3) == 0:
            return
        pad = r"c:\wangprint\tewissenkl.TXT"
        try:
            with open(pad, "rb") as f:
                lijnen = [x for x in f.read().split(b"\r\n") if x]
        except OSError as e:
            raise _Stop(f"{pad} NIET GEVONDEN") from e
        t.p(eind="\n")
        t.p("FILE VERWERKT", eind="\n")
        raise _Stop(f"voor schrappen ({len(lijnen)} lijnen)")


def start(t, d):
    Listkl1(t, d).run()
