"""
ST 8 - UITPRINTEN VAN PRIJS-ETIKETTEN (PRSETIK0, D52).

Jobs zoals op de Wang:
  1 = prijsetiketten (lijsten per groep van-tot of afzonderlijk max 20; per lijst lijnnr / 99 / 999 / 0)
  2 = prijsetiketten van gewijzigde artikels (C7(7)/100 = 2 of 3); na het laatste exemplaar wordt de
      wijzigingscode teruggezet (3 -> 1, anders 0) in de werkkopie
  3 = adresetiketten DHOLLANDER, 5 = etiketten met variabele tekst (7 lijnen), 6 = keuze printerfont,
  7 = munt (1=EURO/0=BEF), -1 = andere printer (A4-vellen 3 x 8 <-> 12"-etiketten), 0 = einde.
Prijs = prijscode-positie X2 (de laatste K(x)=1 van de lijst) incl. recupel en BTW (BTW-code 0 -> 3),
zoals regels 3760-4440; op het etiket staat B0(K(X2),X0) = B0(1,X0) (zie ANOMALIEN).
"""
from ..data import Gelijktijdig
from ..gemeen import kies_uitvoer, lever_af, wnum
from ..prijzen import E0, Rekenaar, artikel_codes, wround
from .uitreks5 import Druk

COND_ON, COND_OFF, EXP_ON, EXP_OFF, BOLD_ON = "\x1b!\x04", "\x1b!\x00", "\x0e", "\x14", "\x1b!\x08"
ADRES = ["Firma DHOLLANDER A. - INDOLEC", "sint-pieterskaai 16/17", "8000 BRUGGE       Tel:050/318056",
         " ", " ", " ", " "]


class Prsetik0:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.rek = Rekenaar(d, d.datum)
        self.e1 = 1 if d.datum.year % 100 >= 2 else 0
        self.b66 = 2  # regel 880: B66=2 (ELSE B66=1: B66=2)
        self.b0 = {}  # B0(X1,X0) blijft staan tussen artikels (BASIC-array)
        self.dd = [" "] * 7
        self.keuze = 4

    # ---------- algemeen
    @property
    def p1(self):
        return "E" if self.e1 else "Bef"

    @property
    def p2(self):
        return "Euro" if self.e1 else "BEF"

    def kies_printer(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN PRIJS-ETIKETTEN")
        self.keuze = kies_uitvoer(t, 2, 30)
        return self.keuze != 0

    def getal(self, rij, kol, prompt, lengte, voorstel="", leeg=None):
        t = self.t
        while True:
            t.at(rij, kol)
            v = t.getal(prompt, lengte, voorstel, leeg=leeg)
            if isinstance(v, (int, float)):
                return v

    def run(self):
        t = self.t
        if not self.kies_printer():
            return
        while True:  # 1000
            self.l9 = 1
            self.et = {}
            if self.b66 != 0:
                t.at(2, 0, 79)
                t.at(2, 5).p("PLAATS ETIKETTEN IN LADE VAN PRINTER: /A4")
            for r, s in ((5, "PRIJSETIKETTEN        = 1"), (6, "PRIJSETIK. GEWIJZ. ART= 2"),
                         (7, "ADRESETIKETTEN DHOLL  = 3"), (8, "                      = 4"),
                         (9, "ETIKETTEN VAR. TEKST  = 5"), (10, "KEUZE PRINTER FONT    = 6"),
                         (11, "MUNT (1=EURO/0=BEF)   = 7"), (13, "EINDE=0 (ANDERE PRINTER=-1)")):
                t.at(r, 10).p(s)
            t.at(13, 50, 30)
            a = int(self.getal(13, 50, "WELKE JOB : ", 3))
            if a == 0:
                return
            if a < 0:  # 1070
                self.b66 = 1 if self.b66 in (2, 0) else 0
                if not self.kies_printer():
                    return
                continue
            if a > 7 or a == 4:
                continue
            if a == 6:
                if self.b66 == 0:
                    self.font()
                continue
            if a == 7:
                self.munt()
                continue
            a0 = int(self.getal(15, 5, "AANTAL EXEMPLAREN : ", 4))
            if a0 == 0:
                continue
            if a in (1, 2):
                self.prijsetiket(a, a0)
            elif a == 3:
                self.dd = list(ADRES)
                self.adres(a0, 2)
            elif a == 5:
                self.variabel(a0)

    def font(self):
        """KEUZE LETTER QUALITY-FONT (4790): alleen stuurcodes voor een Epson; hier enkel de vragen."""
        d2 = int(self.getal(14, 10, "DRAFT MODE = RETURN / LETTER QUALITY = 1 : ", 2, leeg=2))
        if d2 == 1:
            t = self.t
            t.at(16, 10).p("FONTKEUZE")
            for i, s in enumerate(("1 = ROMAN", "2 = SANS SERIF", "3 = COURIER", "4 = PRESTIGE")):
                t.at(16 + i, 25).p(s)
            for i, s in enumerate(("5 = SCRIPT", "6 = OCR-B", "7 = OCR-A", "8 = ORATOR", "9 = ORATOR-S")):
                t.at(16 + i, 50).p(s)
            self.getal(21, 10, "WELKE JOB : ", 2, "1")

    def munt(self):
        t = self.t
        while True:
            t.p("")
            t.p("PRIJZEN MOMENTEEL IN " + self.p2)
            v = t.getal("   WIJZIGEN IN EURO=1 / BEF=0 : ", 2, leeg=0)
            if isinstance(v, (int, float)):
                if v in (0, 1):
                    self.e1 = int(v)
                return

    # ---------- prijsetiketten
    def lijstnaam_ok(self, n0, rij=21):
        if n0 in self.d.lijstnamen()[:999]:
            return True
        self.t.at(rij, 10).p(f"LIJST {n0} NIET IN GEBRUIK ")
        return False

    def prijsetiket(self, a, a0):
        t, d = self.t, self.d
        while True:  # 1300
            t.at(17, 65).p(" 2 ")
            a2 = int(self.getal(17, 5, "LIJSTEN PER GROEP=2 / AFZONDERLIJK(MAX 20)=1 / EINDE = 0 : ", 2, leeg=2))
            if a2 == 0:
                return
            if a2 not in (1, 2):
                continue
            if a2 == 1:
                namen = []
                t.at(18, 5, 240).p("LIJSTNAMEN (MAX 20) : ")
                i = 0
                while i < 21:
                    t.at(19 + i // 10, (i % 10) * 8 + 1)
                    n = (t.invoer(None, 4, ".") or ".").strip()
                    if n == ".":
                        break
                    t.at(21, 10, 69)
                    if self.lijstnaam_ok(n):
                        namen.append(n)
                        i += 1
                if not namen:
                    continue
            else:
                t.at(18, 5).p("EERSTE EN LAATSTE LIJSTNAAM : ")
                n1 = n2 = None
                while n2 is None:
                    t.at(18, 35, 49)
                    n1 = (t.invoer(None, 4, ".") or ".").strip()
                    if n1 == ".":
                        break
                    if not self.lijstnaam_ok(n1):
                        continue
                    while True:
                        t.at(18, 45, 49)
                        n2 = (t.invoer(None, 4, ".") or ".").strip()
                        if n2 == ".":
                            n2 = None
                            break
                        if n2 < n1 or not self.lijstnaam_ok(n2):
                            continue
                        break
                if n1 == ".":
                    continue
                namen = []
                for n in d.lijstnamen()[:1000]:
                    if n[:1] == "\xff" or n < n1 or n > n2:
                        break
                    namen.append(n)
            self.w = Druk()
            self.l9 = 1
            self.et = {}
            if a == 2:
                for i1 in range(1, a0 + 1):
                    self.lijsten(a, a0, namen, i1)
            else:
                self.lijsten(a, a0, namen, 1)
            if self.l9 != 1:
                self.a4_vel()
            if not self.w.leeg():
                lever_af(t, self.w.wang().rapport("prsetik0", formulier=0, kopies=1, liggend=False), self.keuze)
                t.cls()
                t.at(0, 10).p("UITPRINTEN VAN PRIJS-ETIKETTEN")

    def lijsten(self, a, a0, namen, i1):
        t, d = self.t, self.d
        l = 999 if a == 2 else 0
        for n0 in namen:
            while True:  # 1730
                t.at(20, 0, 15).p("LIJST : " + n0)
                if l != 999:
                    t.at(21, 0, 80)
                    l = int(self.getal(21, 0, "LIJNNR (999=alle lijst. alle nr/99=per lijst alle nr/0=volgende lijst) : ",
                                       4))
                    t.at(21, 0, 175)
                    if l == 0:
                        break
                    if l not in (99, 999) and not 0 < l <= 44:
                        continue
                lijst = d.lijst(n0) if a == 2 else d.lijst_alleen_lezen(n0)
                if lijst is None:
                    t.at(21, 10, 69).p(f"FOUT : VOORGEVALLEN BIJ OPENEN LIJSTNR: {n0}")
                    if l in (999, 99, 0):
                        break
                    continue
                k = lijst.lijstcodes
                x2 = max([i + 1 for i, kk in enumerate(k) if kk == 1], default=0)
                lijnen = range(1, 45) if l in (99, 999) else [l]
                gewijzigd = False
                for lijn in lijnen:
                    art = lijst.artikels[lijn]
                    if art is None or art["A6"].rstrip(" ") == ".":
                        if l in (99, 999):
                            continue
                        t.at(21, 12, 69).p("LIJNNR NIET IN GEBRUIK ! ")
                        break
                    if a == 2:
                        h = art["C7"][6] // 100
                        if h in (0, 1):
                            continue
                    self.etiket(lijst, art, x2, a, a0)
                    if a == 2 and i1 == a0:  # 3590 AANPASSEN ARTIKEL
                        h = art["C7"][6] // 100
                        art["C7"][6] = 100 + art["C7"][6] % 100 if h == 3 else art["C7"][6] % 100
                        gewijzigd = True
                if gewijzigd:
                    try:
                        d.bewaar_lijst(lijst, "PRSETIK0 gewijzigde artikels")
                    except Gelijktijdig as e:
                        t.at(21, 10, 69).p(str(e)[:69])
                if l in (999, 99, 0):
                    break

    def prijs(self, lijst, art, x2):
        """BEREKENEN PRIJZEN (3760) met X1=X2; geeft B0(K(X2),X0) en de BTW-code H6 terug."""
        c = artikel_codes(art)
        h6 = c["btw"] or 3
        x0 = 2
        if x2:
            pr = self.rek.prijs(lijst, art, x2, btwcode=h6)
            self.b0[(x2, 2)] = pr.incl
            self.b0[(x2, 1)] = wround(pr.incl * E0, 0)
            x0 = self.e1 + 1
        return self.b0.get((1, x0), 0), h6

    def etiket(self, lijst, art, x2, a, a0):
        b0, h6 = self.prijs(lijst, art, x2)
        p = [" ", " "]
        if art["C7"][4] % 10 == 1:
            p[1] = "E"
        if x2:
            c0, c07 = art["C6"][x2 - 1] / 10 ** 5, art["C6"][6] / 10 ** 5
            c1, c17 = lijst.hoofd["C4"][x2 - 1] / 10 ** 5, lijst.hoofd["C4"][6] / 10 ** 5
            if c07 and c17:
                if c0 / c07 < c1 / c17:
                    p[0] = "R"
                if c0 / c07 > c1 / c17:
                    p[0] = "G"
        e = dict(a4=lijst.hoofd["A4"], h4=art["C7"][6] % 100, p="".join(p), h6=h6, a6=art["A6"], b0=b0,
                 b6=art["B6"])
        for _ in range(1 if a == 2 else a0):
            if self.b66 == 0:
                self.etiket12(e)
            else:
                self.etiket_a4(e)

    def etiket_a4(self, e):
        """BEHANDELEN ETIKETTEN OP A4 (2290)."""
        self.et[((self.l9 - 1) % 3, (self.l9 - 1) // 3)] = e
        if self.l9 == 24:
            self.a4_vel()
        self.l9 += 1
        if self.l9 > 24:
            self.w.hx("\x0c")
            self.l9 = 1
            self.et = {}

    def a4_vel(self):
        """PRINTEN ETIKETTEN OP A4 (2410): 8 rijen van 3 etiketten."""
        w = self.w
        w.hx("\n")
        w.t(COND_ON)
        w.p(" ")
        w.hx("\n\n")
        for rij in range(8):
            cel = [self.et.get((k, rij)) for k in range(3)]
            leeg = [c is None or c["b0"] == 0 for c in cel]
            for k, c in enumerate(cel):
                tb0 = k * 38 + 1
                if leeg[k]:
                    w.t(" ")
                else:
                    w.tab(tb0).t("LIJST:", c["a4"]).tab(tb0 + 20).t("LIJN:", wnum(c["h4"])).tab(tb0 + 30).t(c["p"])
            w.hx("\n")
            for k, c in enumerate(cel):
                tb0 = k * 38 + 1
                if leeg[k]:
                    w.t(" ")
                else:
                    w.tab(tb0).t("TYPE:", c["a6"]).tab(tb0 + 26).t("BTW:", wnum(c["h6"]))
            w.nl()
            for k, c in enumerate(cel):
                if leeg[k]:
                    w.t(" ")
                else:
                    w.tab(k * 38 + 1).t(c["b6"])
            w.hx("\n")
            w.t(BOLD_ON)
            for k, c in enumerate(cel):
                if leeg[k]:
                    w.t(" ")
                else:
                    w.tab(k * 28 + 1).t(wnum(c["b0"]), self.p2)
            w.t(COND_ON)
            w.hx("\n")
            for k, c in enumerate(cel):
                if leeg[k]:
                    w.t(" ")
                else:
                    w.tab(k * 38 + 1).t("btw & recupel incl.")
            w.hx("\n\n")

    def etiket12(self, e):
        """PRINTEN ETIKETTEN OP 12' (2780)."""
        w = self.w
        w.t("LIJST:", e["a4"]).tab(20).t("LIJN:", wnum(e["h4"])).tab(30).p(e["p"])
        w.hx("\n")
        w.t("TYPE:", e["a6"]).tab(26).p("BTW:", wnum(e["h6"]))
        w.t(COND_ON)
        w.p("\n", e["b6"])
        w.hx("\n")
        w.t(COND_OFF, EXP_ON, wnum(e["b0"]), EXP_OFF)
        w.p(self.p1, " btw & recupel incl.")
        w.hx("\n")
        w.hx("\n")
        self.l9 += 1
        if self.l9 >= 9:
            w.hx("\x0c")
            self.l9 = 1

    # ---------- adres- en tekstetiketten
    def adres(self, a0, g):
        w = self.w = Druk()
        if self.b66 != 0:  # 3160 op A4
            while True:
                w.hx("\n")
                w.t(COND_ON)
                w.p(" ")
                w.hx("\n\n")
                for et0 in range(8):
                    if et0 * 3 >= a0:
                        break
                    for et4 in range(7):
                        g1 = 0
                        for et1 in range(3):
                            tb0 = et1 * (38 if g1 == 0 else 30) + 1
                            if g != 2 and et4 == 0 and et1 == 0:
                                w.t(BOLD_ON)
                                g1 = 1
                            w.tab(tb0).t(self.dd[et4])
                        if g != 2:
                            w.t(COND_ON)
                        w.nl()
                    w.hx("\n\n\n")
                w.hx("\x0c")
                a0 -= 24
                if a0 <= 0:
                    break
        else:  # 3030 op 12"
            for _ in range(a0):
                if g != 2:
                    w.t(EXP_ON)
                for s in self.dd:
                    w.p(s)
                w.hx("\n\n")
        lever_af(self.t, w.wang().rapport("prsetik0", formulier=0, kopies=1, liggend=False), self.keuze)
        self.t.cls()
        self.t.at(0, 10).p("UITPRINTEN VAN PRIJS-ETIKETTEN")

    def variabel(self, a0):
        t = self.t
        t.cls()
        t.at(0, 10).p("ETIKETTEN MET VARIABELE TEKST")
        if self.b66 != 0:
            t.at(2, 30).p("PRINTER: /A4")
        v = "GROOT" if self.b66 == 0 else "VETJES"
        while True:
            g = int(self.getal(5, 0, f"EERSTE LIJN {v} UITPRINTEN = 1 / RETURN = NIET : ", 2, leeg=2))
            if g <= 0:
                t.cls()
                return
            if g in (1, 2):
                break
        t.p("")
        t.p("")
        self.dd[0] = t.invoer("Tekstlijn 1  : ", 30, self.dd[0].rstrip()) or " "
        for j in range(2, 8):
            t.p("")
            self.dd[j - 1] = t.invoer(f"Tekstlijn{wnum(j)} : ", 30, self.dd[j - 1].rstrip()) or " "
        self.adres(a0, g)


def start(t, d):
    Prsetik0(t, d).run()
