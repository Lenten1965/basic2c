"""
AL - FILEWIJ0 (D52, "WIJZIGEN KLIENT FILES - WILLY & ALAIN", 07/07/92): de controlebestanden
A(1..55)/A$(1..55) tonen, wijzigen en afdrukken (deel "ALAIN": Y3=2).

  1 = BOEKHOUDING   KLIENTA (D19)          2 = TOONZAAL  T1AFILE..T1GFILE, KLIENTD (D1D)
  3 = STATISTIEK    STAT (D19)             4 = WERKBONFILES WGKLIENT..WVKLIENT (D1D)
  5 = SCHERMFILES   #T01FILE..#T20FILE (D1D)
Wegschrijven (A(55)=0) gaat naar de werkkopie (overlay), nooit naar de platters. Het bezet zetten
bij het openen (A(55)=terminal) wordt niet weggeschreven; de bezet-melding blijft wel.
"IN SERIE VRIJMAKEN" (QI=1, vanuit CONTROLE BOEKHOUDING) is niet overgenomen.
"""
from .. import config
from ..gemeen import Rapport, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_dc
from ..relaties import dc, vergeet_cache
from ..wangbestand import tekst

N1 = ["DHOLLANDER W.", "DHOLLANDER A.", "DHOLLANDER G.", "B.R.O"]
D_ = [" ", " ", " ", " ", "D1E", " ", "D19", "D1D", "D54"]
Y3 = 2  # 710: altijd ALAIN


def _dev(a0):
    return D_[a0 - 11] if a0 > 10 else D_[a0 - 1]


def _tab(s, kol):
    return s.ljust(kol) if len(s) < kol else s


class Bestand:
    def __init__(self, t, d, naam, a0, s0, y04, y, y4):
        self.t, self.d = t, d
        self.naam, self.a0, self.s0, self.y04, self.y, self.y4 = naam, a0, s0, y04, y, y4
        self.dev = _dev(a0)
        self.t0 = int(config.station().get("terminal", 1))
        try:
            self.t0s = [tekst(x).rstrip() for x in dc("D91", "TERMINAL")]
        except Exception:
            self.t0s = []

    def termnaam(self, n):
        return self.t0s[n - 1] if 1 <= n <= len(self.t0s) else ""

    def ophalen(self):
        """OPHALEN FILE (2180). False = ER0=1."""
        t = self.t
        while True:
            vergeet_cache()
            w = open_platter(self.dev).dc(self.naam)
            self.A = [None] + [float(x) for x in w[:55]]
            self.A_ruw = [None] + list(w[55:110])
            self.A_ = [None] + [tekst(x) for x in w[55:110]]
            a55 = int(self.A[55])
            if a55 == 0 or a55 == self.t0:
                return True
            t.at(10, 0, 320).box(4, 79)
            t.at(11, 2).p(f"FILE {self.naam} BEZET DR TERM : " + wnum(a55).rstrip())
            if 1 <= a55 <= 19:
                t.p("(" + self.termnaam(a55) + ")")
            t.at(12, 2).p("DRUK RETURN (" + (" 9=VRIJMAKEN / " if self.t0 < 4 else "") + "0=EINDE) : ")
            y0 = t.getal(None, 2, "", leeg=1)
            if y0 == 9 and self.t0 < 4:
                return True
            if y0 == 0:
                return False

    def wegschrijven(self):
        """WEGSCHR GEGEVENS (2290): A(55)=0, naar de werkkopie."""
        self.A[55] = 0.0
        tekstw = []
        for i in range(1, 56):
            if self.A_[i] == tekst(self.A_ruw[i]):
                tekstw.append(bytes(self.A_ruw[i]))
            else:
                tekstw.append(self.A_[i].replace("_", "\xa0")[:16].ljust(16).encode("latin-1", "replace"))
        schrijf_dc(self.dev, self.naam, [float(x) for x in self.A[1:56]] + tekstw, f"FILEWIJ0 {self.naam}")
        vergeet_cache()

    def tonen(self):
        t = self.t
        t.cls()
        kop = f"FILE : {self.naam} - {self.termnaam(self.y04)}"
        kop = _tab(kop, 40) + N1[Y3 - 1]
        kop = kop + " " * (16 - len(kop) % 16 if len(kop) % 16 else 0)
        t.at(0, 5).p(kop + _dev(self.a0))
        for j in range(3):
            for i in range(1, 20):
                n = i + j * 19
                if n < 56:
                    t.at(i, j * 26).p(wnum(n) + "=" + wnum(self.A[n]))
                    t.at(i, j * 26 + 12).p(self.A_[n])

    def run(self):
        """DISPLAY & PRINTOUT FILE (1870)."""
        t = self.t
        try:
            if not self.ophalen():
                return
        except KeyError:
            t.at(22, 0, 80).p(f"FILE {self.naam} NIET GEVONDEN OP {self.dev} (DRUK RETURN) : ")
            t.invoer(None, 4)
            return
        while True:
            self.tonen()
            while True:
                t.at(20, 0, 79)
                w = t.getal("GEEF NR TE WIJZIGEN (0=EINDE) :", 3, "", leeg=0)
                if isinstance(w, int) and 0 <= w <= 55:
                    break
            if w == 0:
                break
            while True:
                t.at(21, 0).p("A(" + wnum(w) + ")=" + wnum(self.A[w]))
                v = t.input(None, 14)
                if v == "":
                    break
                try:
                    self.A[w] = float(v.replace(",", "."))
                    break
                except ValueError:
                    continue
            t.at(22, 0).p("A$(" + wnum(w) + ")=")
            self.A_[w] = t.invoer(None, 16, self.A_[w].rstrip())[:16].ljust(16)
        self.wegschrijven()
        self.afdrukken()

    def afdrukken(self):
        """UITPRINTEN VAN FILES (2350)."""
        t = self.t
        while True:
            keuze = kies_uitvoer(t, 20, 30)
            if keuze == 0:
                return
            t.at(21, 10, 69)
            y2 = t.getal("UITPRINT VAN FILE (0=EINDE / RET=OK / -1=ANDERE PRINTER) : ", 3, "", leeg=1)
            if y2 == 0:
                return
            if isinstance(y2, int) and y2 > 0:
                break
        r = Rapport(f"FILEWIJ0_{self.naam.lstrip('#')}")
        kop = "KLIENTFILE : " + self.naam
        if self.y == 5 and self.y4 != 0:
            kop += " (" + self.termnaam(self.y4) + ")"
        r.p(kop + "    " + N1[Y3 - 1] + "    Datum :" + pu("##,##,##", self.d1()))
        r.p()
        r.p()
        A, A_ = self.A, self.A_
        for i in range(1, 29):
            s = _tab("   " + wnum(i) + " = " + wnum(A[i]), 20) + A_[i]
            if i + 28 != 56:
                s = _tab(s, 45) + wnum(i + 28) + " = " + wnum(A[i + 28])
                s = _tab(s, 62) + A_[i + 28]
            r.p(s)
        if self.s0 != 0:
            r.p()
            r.p()
            if A[2] != 0:
                r.p("AANTAL VRIJE LEVERINGSBONS      : " + wnum(A[2] - A[3]))
                r.p("AANTAL VRIJE LEVERINGSBONSLIJNEN: " + wnum(A[6] - A[7]))
            if A[11] != 0:
                r.p("AANTAL VRIJE KASBOEKLIJNEN      : " + wnum(A[11] - A[12]))
            if A[22] != 0:
                r.p("\xa0")
                r.p("AANTAL VRIJE WERKBONS           : " + wnum(A[22] - A[21]))
                r.p("AANTAL VRIJE DEPANNAGE/WISSELST : " + wnum(A[26] - A[25]))
            if A[44] != 0:
                r.p()
                r.p("AANTAL VRIJE STOCK HISTORIEKLIJNEN: " + wnum(round((A[44] - (A[42] + A[43] / 6)) * 6)))
        elif self.naam == "STAT":
            r.p()
            r.p()
            r.p("AANTAL VRIJ CIJFERLIJNEN STAT UITGAANDE FACT: " + wnum(A[3] - A[2]))
            r.p("AANTAL VRIJ TEKSTLIJNEN STAT UITGAANDE FACT : " + wnum(A[7] - A[6]))
        r.p("\f")
        lever_af(t, r, keuze)

    def d1(self):
        d = self.d.datum
        return d.day * 10 ** 4 + d.month * 100 + d.year % 100


def _menu(t, regels, rij_keuze, maxi, terug_rij=None):
    t.cls()
    for r, k, s in regels:
        t.at(r, k).p(s)
    while True:
        t.at(rij_keuze, 10, 60)
        v = t.getal("WELKE JOB : ", 3, "", leeg=0)
        if isinstance(v, int) and 0 <= v <= maxi:
            return v


def start(t, d):
    y4 = 0
    while True:
        y = _menu(t, [(2, 10, "WIJZIGEN FILES - ALAIN"), (10, 10, "1 = BOEKHOUDING"), (11, 10, "2 = TOONZAAL"),
                      (12, 10, "3 = STATISTIEK"), (13, 10, "4 = WERKBONFILES"), (14, 10, "5 = SCHERMFILES"),
                      (16, 10, "0 = EINDE")], 20, 5)
        if y == 0:
            return
        if y == 1:
            Bestand(t, d, "KLIENTA", 7, 0, 4, y, y4).run()
        elif y == 3:
            Bestand(t, d, "STAT", 7, 0, 4, y, y4).run()
        elif y == 2:
            while True:
                y1 = _menu(t, [(2, 10, "WIJZIGEN TOONZAAL - FILES"), (10, 10, "1 = T1AFILE - NIET IN GEBRUIK"),
                               (11, 10, "2 = T2AFILE - MIEKE"), (12, 10, "3 = T3AFILE - MARNIX"),
                               (13, 10, "4 = DEPAGAS"), (14, 10, "5 = T1GFILE - TEST-FILE"), (16, 10, "0 = EINDE")],
                           20, 5)
                if y1 == 0:
                    break
                naam = ["T1AFILE", "T2AFILE", "T3AFILE", "KLIENTD", "T1GFILE"][y1 - 1]
                Bestand(t, d, naam, 18, 1, 4, y, y4).run()
        elif y == 4:
            while True:
                y5 = _menu(t, [(2, 10, "WIJZIGEN WERKBON - FILES"), (5, 10, " 1 = WGKLIENT - DEPAGAS"),
                               (6, 10, " 2 = WEKLIENT - WIT"), (7, 10, " 3 = WBKLIENT - BRUIN"),
                               (8, 10, " 4 = WVKLIENT - VERWARMING"), (13, 10, " 0 = EINDE")], 17, 7)
                if y5 == 0:
                    break
                if y5 == 5:
                    t.at(22, 0, 80).p("VERKEERDE KEUZE (DRUK RETURN) : ")
                    t.invoer(None, 4)
                    continue
                naam = ["WGKLIENT", "WEKLIENT", "WBKLIENT", "WVKLIENT"][y5 - 1] if y5 <= 4 else "WGKLIENT"
                Bestand(t, d, naam, 18, 1, 4, y, y4).run()
        elif y == 5:
            while True:
                b = Bestand(t, d, "", 18, 1, 0, y, y4)
                nrs = [1, 2, 4, 6] + list(range(8, 21))
                regels = [(0, 10, "WIJZIGEN SCHERM - FILES")]
                for i, n in enumerate(nrs, 1):
                    regels.append((1 + i, 10, f"{i:2d} = CONTROLE FILE T{n} - {b.termnaam(n)}"))
                regels.append((20, 10, " 0 = EINDE"))
                y4 = _menu(t, regels, 22, 17)
                if y4 == 0:
                    break
                n = nrs[y4 - 1]
                Bestand(t, d, f"#T{n:02d}FILE", 18, 1, n, y, y4).run()
