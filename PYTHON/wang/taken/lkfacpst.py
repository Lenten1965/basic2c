"""
AL 26 - LKFACPST (D52, "OPVRAGEN STATISTIEK FACTUURLIJNEN - ALAIN", 24/05/91).

  1 = VOLG. KL/GOEDEREN CD: statistiek per klantgroep, per postnr (30 vaste postnrs H$), per
      goederencode, per periode (uitgaande facturen D23/D24/D25). Optie: de gegevens per postnr in
      STATGEG (D24) bijwerken/wissen. Of: lijst op basis van STATGEG (+ STATSIEU, omzet Siemens).
  2 = STATPOST - FILE: postnr / aantal bussen / inwoners ingeven en afdrukken.
  3 = STATSIEM - FILE (in euro: STATSIEU): omzet Siemens SE / SOLO / INBOUW per postnr.
Alles wat geschreven wordt (STATPOST, STATSIEU, STATGEG) gaat naar de werkkopie. Eigenaardigheden
van de bron zijn behouden (zie ANOMALIEN 111).
"""
from .. import afdruk
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..relaties import dc, relatie, ufact, ufact_tekst, vergeet_cache
from ..wangbestand import tekst, unpack

E0 = 40.3399
E1, E2, E_ = 1, 2, "EURO"
N8, N9 = "STATPOST", "STATSIEU"
K_ = ["BUITENLANDSE FIRMA", "DEPAGAS", " ", "ABONNEES", "DHOLLANDER", "SIEMENS PERS", "HUUR DH", " ",
      "ELECTRABEL E.D."]
H_VAST = ["8000", "8020", "8200", "8210", "8211", "8300", "8301", "8310", "8340", "8370", "8377", "8380", "8400",
          "8420", "8450", "8460", "8470", "8480", "8490", "8610", "8680", "8700", "8730", "8740", "8750", "8755",
          "8810", "8820", "9910", "9990", " "]
P7_ = ("####!######!-###,###.#!-###,###.#!-#,###,###.!-#,###,###.!-###,###.#!-###,###.#!-###,###.#!-#,###,###.!"
       "-##,###,###.!#####!-##,###,###.!#####!#####!#####!####!")
P8_ = ("####!######!-#,###,###.!-#,###,###.!-#,###,###.!-#,###,###.!-#,###,###.!-##,###,###.!#####!-##,###,###.!"
       "#####!-##,###,###.!#####!")
IMG_1760 = " ###### ! ############################ ! ############################ ! ############################ !"
IMG_1770 = " ###### ! ##,###,###.##  ##,###,###.## ! ##,###,###.##  ##,###,###.## ! ##,###,###.##  ##,###,###.## !"
IMG_2160 = " ###### ! ###,### ! ###,### !"
IMG_6110 = " ## ######################### ########## +##,###,###.## ! ## ######################### ########## +##,###,###.##"
IMG_6120 = "ALGEMEEN TOTAAL :  ###,###,###"
IMG_6130 = " ###,###,###"
IMG_6140 = " ##,###.##"
L0 = "-" * 79
L09 = 58


def _jjjj(d):
    """DATUM CONVERSIE (7400): DDMMJJ -> DDMMJJJJ."""
    return d // 100 * 10 ** 4 + (2000 if d % 100 < 80 else 1900) + d % 100


def _sorteer(d8):
    return d8 % 10 ** 4 * 10 ** 4 + d8 // 10 ** 4 % 100 * 100 + d8 // 10 ** 6


def _datum_ok(d):
    """CONTROLE OP DATUM (10890)."""
    j, dd, m = d % 100, d // 10 ** 4, d // 100 % 100
    if not 0 < m <= 12:
        return False
    mm = [0, 31, 29 if j % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return 0 < dd <= mm[m]


def _zones(*delen):
    """PRINT a,b,c: elk deel (behalve het laatste) aangevuld tot het volgende veelvoud van 16."""
    s = ""
    for i, x in enumerate(delen):
        s += x
        if i < len(delen) - 1:
            s += " " * (16 - len(s) % 16)
    return s


def _cijfers(f1, e3):
    """OPHALEN CIJFERGEG FACT (2300): (P0, P1)."""
    w, _ = open_platter("D24").waarden(int(f1) // 14 + 2000)
    p0 = [None] + unpack(w[int(f1) % 14], 8)
    if p0[3] // 10 ** 7 == 1:
        p0[2], p0[3], p0[4] = -p0[2], p0[3] % 10 ** 7, -p0[4]
    if e3 == 1:
        p0[2], p0[4] = p0[2] / 100, p0[4] / 100
    p1 = list(p0)
    if e3 == 0:
        p1[2], p1[4] = round(p1[2] / E0, 2), round(p1[4] / E0, 2)
    return p0, p1


class Druk:
    """Printeruitvoer met de bladcontrole van 5700 (BLN01, C0)."""

    def __init__(self, naam):
        self.r = Rapport(naam, liggend=True)
        self.bln = 0
        self.c0 = 0
        self.voor = ""

    def p(self, s=""):
        self.r.p(self.voor + s)
        self.voor = ""

    def esc(self, code):
        self.voor += code

    def ff(self):
        self.p("\f")

    def controle(self):
        if self.bln >= L09:
            self.ff()
            self.bln = 0
            if self.c0 == 1:
                self.esc("\x1b!\x01")
            self.p()
            self.p()
            self.bln += 2


class Lkfacpst:
    def __init__(self, t, d):
        self.t, self.d = t, d
        dd = d.datum
        self.d1 = dd.day * 10 ** 4 + dd.month * 100 + dd.year % 100
        self.H_ = list(H_VAST)
        self.h1 = 0
        self.p1 = 0          # scalaire P1 (aantal bussen uit de postnrtabel), blijft staan
        self.p6 = 0          # P6 van de laatste factuur (bepaalt ook de plaats in STATGEG)
        self.H = [0] * 31
        self.A1_ = [tekst(x) for x in dc("D18", "VERKGR")]
        self.A9 = [None] + [float(x) for x in dc("D19", "KLIENTA")[:55]]

    def a1(self, i):
        s = self.A1_[i - 1] if 0 < i <= len(self.A1_) else ""
        return s.ljust(35)

    # ---------------------------------------------------------------- gemeente
    def gemeente(self, i):
        """OPHALEN GEMEENTE (6210): zet self.p1, geeft de naam (P9$(J8) teken 6-24)."""
        try:
            j5 = int(self.H_[i - 1])
        except ValueError:
            self.p1 = 0
            return ""
        try:
            w, _ = open_platter("D15").waarden(j5 // 10 + 37900)
            s = tekst(w[j5 % 10]).ljust(24)
        except (ValueError, IndexError, FileNotFoundError):
            s = " " * 24
        try:
            self.p1 = float(s[:5])
        except ValueError:
            self.p1 = 0
        return s[5:24]

    # ---------------------------------------------------------------- menu
    def start(self):
        t = self.t
        while True:
            t.cls()
            t.at(2, 10).p("STATISTIEK UITGAANDE FAKTUREN  - ALAIN - ")
            t.at(10, 10).p("VOLG. KL/GOEDEREN CD  = 1")
            t.at(11, 10).p("STAT POST - FILE      = 2")
            t.at(12, 10).p("STATSIEM - FILE       = 3")
            t.at(17, 10).p("EINDE = 0")
            while True:
                t.at(19, 10)
                j0 = t.getal("WELKE JOB : ", 2, "", leeg=0)
                if isinstance(j0, int) and 0 <= j0 <= 3:
                    break
            if j0 == 0:
                return
            [None, self.job1, self.statpost, self.statsiem][j0]()

    # ---------------------------------------------------------------- job 2 en 3
    def _uitvoer(self, rij=10):
        """KEUZE PRINTER + 'FILE PRINTEN=1 /EINDE=0 /ANDERE PRINTER=-1'. Geeft de keuze of 0."""
        t = self.t
        while True:
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return 0
            t.at(rij, 10, 70)
            y = t.getal("FILE PRINTEN=1 /EINDE=0 /ANDERE PRINTER=-1 : ", 3, "", leeg=0)
            if y == 0 or not isinstance(y, int):
                return 0
            if y > 0:
                return keuze

    def _postlijst(self, t0, rij0=1):
        t = self.t
        t.cls()
        for i in range(1, 16):
            t.at(i, 1).p(wnum(i) + "=" + wnum(t0[i][1]))
            t.at(i, 40).p(wnum(i + 15) + "=" + wnum(t0[i + 15][1]))

    def _vraag(self, rij, tekst_, waarde):
        t = self.t
        while True:
            t.at(rij, 1, 80).p(tekst_ + wnum(waarde))
            v = t.input(None, 14)
            if v == "":
                return waarde
            try:
                return float(v.replace(",", "."))
            except ValueError:
                continue

    def statpost(self):
        """INGEVEN & VERBETEREN STATPOST -FILE (1920)."""
        t = self.t
        w = [float(x) for x in dc("D24", N8)[:250]]
        t0 = [None] + [[None] + w[i * 5:i * 5 + 5] for i in range(50)]
        while True:
            self._postlijst(t0)
            t.at(17, 1, 80)
            y = t.getal("GEEF NR GEMEENTE : ", 3, "", leeg=0)
            if not isinstance(y, int) or not 0 <= y <= 30:
                continue
            if y == 0:
                break
            t0[y][1] = self._vraag(19, "POSTNR : ", t0[y][1])
            t0[y][2] = self._vraag(20, "AANTAL BUSSEN : ", t0[y][2])
            t0[y][3] = self._vraag(21, "AANTAL INWONERS : ", t0[y][3])
        schrijf_dc("D24", N8, [float(t0[i][j]) for i in range(1, 51) for j in range(1, 6)], "LKFACPST STATPOST")
        vergeet_cache()
        t.cls()
        keuze = self._uitvoer()
        if not keuze:
            return
        r = Rapport("STATPOST")
        r.p(_zones("OVERZICHT POSTNRS MET BUS & INWONERS AANTAL ", "DATUM : ", wnum(self.d1)))
        r.p()
        r.p(pu(IMG_2160, "POSTNR", "BUSSEN", "INWONERS"))
        r.p()
        for i in range(1, 31):
            r.p(pu(IMG_2160, t0[i][1], t0[i][2], t0[i][3]))
        r.p("\f")
        lever_af(t, r, keuze)

    def statsiem(self):
        """INGEVEN & VERBETEREN STATSIEM -FILE (1470), in euro STATSIEU."""
        t = self.t
        j6 = self.d1 % 100
        p6 = (j6 - 1) % 2
        w = [float(x) for x in dc("D24", N8)[:250]]
        t0 = [None] + [[None] + w[i * 5:i * 5 + 5] for i in range(50)]
        w = [float(x) for x in dc("D24", N9)[:500]]
        t2 = [None] + [[None] + w[i * 10:i * 10 + 10] for i in range(50)]
        while True:
            self._postlijst(t0)
            t.at(17, 1, 80)
            y = t.getal("GEEF NR GEMEENTE : ", 3, "", leeg=0)
            if not isinstance(y, int) or not 0 <= y <= 30:
                continue
            if y == 0:
                break
            t2[y][1] = self._vraag(19, "POSTNR : ", t2[y][1])
            t2[y][2 + p6 * 4] = self._vraag(20, "OMZET TOT SE: ", t2[y][2 + p6 * 4])
            t2[y][3 + p6 * 4] = self._vraag(21, "OMZET TOT SOLO : ", t2[y][3 + p6 * 4])
            t2[y][4 + p6 * 4] = self._vraag(22, "OMZET TOT INBOUW : ", t2[y][4 + p6 * 4])
        schrijf_dc("D24", N9, [float(t2[i][j]) for i in range(1, 51) for j in range(1, 11)], "LKFACPST STATSIEU")
        vergeet_cache()
        t.cls()
        keuze = self._uitvoer()
        if not keuze:
            return
        r = Rapport("STATSIEU")
        r.p(_zones("OVERZICHT OMZET SIEMENS SE PER POSTNR", "DATUM : ", wnum(self.d1)))
        r.p()
        r.p(pu(IMG_1760, "POSTNR", "TOT SE", "TOT SOLO", "TOT INBOUW"))
        r.p(pu(IMG_1770, " ", "EVEN", "ONEVEN", "EVEN", "ONEVEN", "EVEN", "ONEVEN"))
        r.p()
        for i in range(1, 31):
            x = t2[i]
            r.p(pu(IMG_1770, x[1], x[6], x[2], x[7], x[3], x[8], x[4]))
        r.p("\f")
        lever_af(t, r, keuze)

    # ---------------------------------------------------------------- STATGEG
    def _statgeg_plaats(self, s2):
        begin, _ = open_platter("D24").catalogus()["STATGEG"]
        return begin + (s2 - 1) * 16 + self.p6 * 8

    def statgeg_lees(self, s2):
        """BEPALEN PLAATS IN STATGEG - FILE (6290): T4(100,2) in euro."""
        sec = self._statgeg_plaats(s2)
        w, _ = open_platter("D24").waarden(sec)
        p8 = w[0]
        e4 = round(p8 % 1 * 10)
        p8 = int(p8)
        p9 = int(self.H_[s2 - 1])
        if p8 == 0:
            p8 = p9
        if p9 != p8:
            self.fouten.append(f"FOUT IN GEMEENTE {p8} / {p9}")
        self.p8 = p8
        t4 = [[0.0, 0.0, 0.0] for _ in range(101)]
        for i in range(1, 101):
            for j in (1, 2):
                v = float(w[1 + (i - 1) * 2 + j - 1])
                if e4 != E1:
                    v = round(v / E0, 2) if e4 == 0 else round(v * E0)
                t4[i][j] = v
        self.T4 = t4

    def statgeg_schrijf(self, s2):
        """WEGSCHR IN STATGEG - FILE (6450): D9=0, dus in BFR (EURO -> BFR)."""
        velden = [float(self.p8)]
        for i in range(1, 101):
            for j in (1, 2):
                velden.append(float(round(self.T4[i][j] * E0)))
        schrijf_da("D24", self._statgeg_plaats(s2), velden, "LKFACPST STATGEG")

    def statgeg_wissen(self, j6, h5):
        """WISSEN STAT-BESTAND (6560): kolom H5 van elke record van het jaar (even/oneven) op 0."""
        plat = open_platter("D24")
        begin, einde = plat.catalogus()["STATGEG"]
        s = begin + (8 if (j6 - 1) % 2 else 0)
        while s <= einde:
            try:
                w, nx = plat.waarden(s)
            except ValueError:
                break
            if nx - s != 8:
                self.fouten.append("record te groot bij lezen vr wissen")
                break
            w = [float(x) for x in w]
            for i in range(1, 101):
                w[1 + (i - 1) * 2 + h5 - 1] = 0.0
            w[0] = 0.0
            schrijf_da("D24", s, w, "LKFACPST STATGEG WISSEN")
            s += 16

    # ---------------------------------------------------------------- job 1
    def job1(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("STATISTIEK UITGAANDE FACTUREN")
            t.at(2, 10)
            y0 = t.getal("OP BASIS VAN STAT-FILE = 2 / GEG OPNIEUW OPHALEN = 1 (0=EINDE) : ", 2, "", leeg=0)
            if y0 == 0:
                return
            if y0 not in (1, 2):
                continue
            if y0 == 2:
                self.h1 = 30
                if self._artikelgroepen(y0):
                    self.stat_file()
                    return
                continue
            if self._parameters():
                self.nieuw()
            return

    def _artikelgroepen(self, y0):
        """2800-2890. False = terug."""
        t = self.t
        k9 = 8 if y0 == 1 else 5
        while True:
            self.H = [0] * 31
            t.cls()
            t.at(8, 10)
            h2 = t.getal(f"AANTAL ARTIKELGROEPCD'S (MAX{wnum(k9)}) -- ALLE=0 / FOUT=99 : ", 3, "", leeg=0)
            if not isinstance(h2, int):
                continue
            if h2 == 99:
                return False
            if h2 == 0 and y0 == 2:
                continue
            if h2 == 0:
                self.h2 = 0
                return True
            if not 0 < h2 <= k9:
                continue
            i = 1
            while i <= h2:
                t.at(9 + i, 0).p(wnum(i).ljust(16))
                v = t.getal(None, 3, "", leeg=0)
                if not isinstance(v, int) or not 0 <= v <= 98:
                    continue
                if v == 0:
                    i -= 1
                    if i == 0:
                        break
                    continue
                self.H[i] = v
                a = self.a1(v)
                t.at(9 + i, 35).p(a[:26] + a[25:35])
                i += 1
            if i == 0:
                continue
            self.h2 = h2
            return True

    def _parameters(self):
        """2580-3100: parameters voor het opnieuw ophalen. False = terug naar het menu."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("STATISTIEK PER KLANTGROEP PER POSTCD PER GOEDERENCD PER PERIODE")
            self.h0 = 0
            i8, i9 = int(self.A9[1]), int(self.A9[5])
            t.at(2, 0).p(wnum(i8) + "-" + wnum(i9) + "  GEEF EERSTE EN LAATSE KLANTNR (0=EINDE) : ")
            v = t.getal(None, 6, "", leeg=i8)
            if v == 0 or not isinstance(v, int):
                return False
            i8 = v
            while True:
                t.at(2, 66)
                v = t.getal(None, 6, "", leeg=i9)
                if isinstance(v, int) and (v == 0 or i8 <= v <= 19999):
                    break
            if v == 0:
                continue
            i9 = v
            self.i8, self.i9 = i8, i9
            terug = False
            while True:   # 2630
                t.at(4, 10)
                h5 = t.getal("0 = ALLE / 1 = PARTIKULIER / 2 = VOORTVERKOPER / 99 = FOUT : ", 3, "", leeg=0)
                if h5 == 99:
                    terug = True
                    break
                if h5 not in (0, 1, 2):
                    continue
                self.h5, self.h6 = h5, 0
                if h5 == 2:
                    ok = False
                    while True:
                        t.at(6, 10)
                        h6 = t.getal("0 = ALLE / 1 = MET POINTER / 2 = ZONDER POINTER / 99 = FOUT : ", 3, "", leeg=0)
                        if h6 == 99:
                            break
                        if h6 in (0, 1, 2):
                            self.h6 = h6
                            ok = True
                            break
                    if not ok:
                        terug = True
                        break
                else:
                    weer = False
                    while True:
                        t.at(6, 10, 69)
                        h0 = t.getal("GEEF SOORT KLANT (0=ALLE / 99 = FOUT) : ", 3, "", leeg=0)
                        if h0 == 99:
                            weer = True
                            break
                        if isinstance(h0, int) and 0 <= h0 <= 9:
                            self.h0 = h0
                            break
                    if weer:
                        continue
                break
            if terug:
                continue
            if self.h0 == 0:
                self.h0 = 10
            if self.h1:
                self._postnrs()
            if not self._artikelgroepen(1):
                continue
            if not self._periode():
                continue
            return True

    def _postnrs(self):
        """2730-2790 (alleen als H1 nog van een vorige lijst op 30 staat)."""
        t = self.t
        i = 1
        while i <= self.h1:
            if i <= 15:
                t.at(7 + i, 0)
            else:
                t.at(7 + (i - 15), 40).p(wnum(i).ljust(5))
            v = t.invoer(None, 4, self.H_[i - 1].rstrip())
            v = (v or self.H_[i - 1])[:4].ljust(4)
            if v.rstrip() == "0":
                i -= 1
                if i <= 0:
                    i = 1
                continue
            if v.strip() == "" or v < "1000":
                continue
            self.H_[i - 1] = v
            naam = self.gemeente(i)
            t.at(7 + i, 15) if i <= 15 else t.at(7 + (i - 15), 55)
            t.p(naam)
            i += 1

    def _periode(self):
        """2910-3100. False = terug."""
        t = self.t
        while True:
            t.cls()
            t.at(6, 10)
            h3 = t.getal("BEGIN DATUM : ", 6, "", leeg=0)
            if h3 == 0 or not isinstance(h3, int):
                return False
            if not _datum_ok(h3):
                continue
            h3 = _jjjj(h3)
            j6 = h3 % 10 ** 4
            self.d5 = _sorteer(h3)
            while True:
                t.at(8, 10)
                h4 = t.getal("EIND DATUM  : ", 6, "", leeg=0)
                if h4 == 0 or not isinstance(h4, int):
                    break
                if not _datum_ok(h4):
                    continue
                h4 = _jjjj(h4)
                if h4 % 10 ** 4 > j6 + 1:
                    continue
                j6b = h4 % 10 ** 4
                self.d8 = _sorteer(h4)
                if self.d8 < self.d5:
                    continue
                self.h3, self.h4, self.j6 = h3, h4, j6b
                return self._statgeg_vragen()
            continue

    def _statgeg_vragen(self):
        t = self.t
        self.h7 = 2
        while True:
            self.h8 = self.h9 = 0
            if self.h1 == 0 or self.h5 == 0:
                return True
            t.at(21, 10, 69)
            h8 = t.getal("STATGEG-FILE AANPASSEN (JA = 1 / NEE = RETURN ) : ", 3, "", leeg=0)
            if h8 == 99:
                continue
            if h8 == 0:
                return True
            if h8 != 1:
                continue
            self.h8 = 1
            t.at(21, 10, 69)
            h9 = t.getal("BESTAANDE STATGEG.  : " + wnum(self.j6) + " WISSEN (JA = 1 / NEE = RETURN ) : ", 3, "",
                         leeg=0)
            if h9 in (0, 99):
                continue
            if h9 != 1:
                continue
            self.statgeg_wissen(self.j6, self.h5)
            return True

    def _postnr_van(self, n3):
        for i4 in range(1, self.h1 + 1):
            h = self.H_[i4 - 1].rstrip() or " "
            if n3[:len(h)] == h:
                return i4
        return 0

    def nieuw(self):
        """Ophalen gegevens (3120-4660)."""
        t = self.t
        self.fouten = []
        h1, h2, h5, h6, h0, h8 = self.h1, self.h2, self.h5, self.h6, self.h0, self.h8
        T0 = [[0.0] * 101 for _ in range(33)]
        W3, W4, W5 = [0] * 33, [0] * 33, [0] * 33
        w0 = w1 = w3 = w5 = 0
        self.T4 = [[0.0, 0.0, 0.0] for _ in range(101)]
        t.cls()
        stop = False
        for i in range(self.i8, self.i9 + 1):
            s4 = 0
            k = relatie(i)
            if k is None:
                continue
            if k["N"][1][:1] == "z":
                continue
            K = k["K"]
            k3 = int(round(K % 1 * 10, 6))
            k4 = int(round(K * 10 % 1 * 10, 6))
            if i % 50 == 0:
                t.at(22, 10).p(wnum(int(K)))
            n3 = k["N"][3].ljust(30)
            s2 = 0
            if h1 != 0 and h8 != 0:
                s2 = self._postnr_van(n3)
                if s2:
                    W5[s2] += 1
                    w5 += 1
                    self.statgeg_lees(s2)
                else:
                    W5[32] += 1
            else:
                W5[31] += 1
                w5 += 1
            if h5 == 2:
                if int(K) < 4500 or k4 in (0, 1, 2):
                    continue
                if h6 != 0:
                    w4 = k["C"][7] % 10
                    if not ((h6 == 1 and w4 == 1) or (h6 == 2 and w4 != 1)):
                        continue
                if h0 != k3 and h0 != 10:
                    continue
            elif h5 == 1:
                if int(K) < 4500:
                    k3 = 4
                elif k4 not in (0, 1, 2):
                    continue
                if h0 != k3 and h0 != 10:
                    continue
            if K % 1 != 0:
                w0 += 1
            if h1 != 0:
                s3 = self._postnr_van(n3)
                if s3:
                    w3 += 1
                    W3[s3] += 1
                else:
                    W3[32] += 1
                    s3 = 32
            else:
                W3[31] += 1
                s3 = 31
                w3 += 1
            f0 = k["P"][1]
            if f0 == 0:
                continue
            gezien = set()
            fout_lijn = False
            while f0 and f0 not in gezien:
                gezien.add(f0)
                f = ufact(f0)
                if f is None:
                    break
                fu1, fu2 = f
                e3 = fu1[9]
                if e3 == 1:
                    fu2 = [None] + [v / 100 if j in (1, 2, 3, 6) else v for j, v in enumerate(fu2[1:], 1)]
                f01, f02, f08, f010 = fu1[1], fu1[2], fu1[6], fu1[10]
                f2 = _jjjj(f02)
                d7 = _sorteer(f2)
                if d7 > self.d8:
                    break
                if d7 < self.d5:
                    f0 = f08
                    continue
                fu3 = list(fu2)
                if e3 != E1 and e3 == 0:
                    for j in (1, 2, 3, 6):
                        fu3[j] = round(fu3[j] / E0, 2)
                e8 = fu3[1] + fu3[2] + fu3[3]
                self.p6 = (f2 % 10 ** 4 - 1) % 2
                if f010 == 0:
                    t.cls()
                    t.at(20, 10).p("STATISTIEK FACTUURLIJN NIET AANWEZIG " + wnum(f01) + "  " + wnum(f02))
                    t.at(21, 10)
                    y = t.getal("VERDER=RETURN / NEE=0 : ", 2, "", leeg=1)
                    if y == 0:
                        stop = True
                    fout_lijn = True
                    break
                k8 = p4 = e9 = 0.0
                T3 = [0.0] * 100
                f1 = f010
                p0, p1 = _cijfers(f1, e3)
                if p0[1] % 10 ** 5 != f01:
                    self.fouten.append(f"LINK FOUT factuur {f01}")
                while True:
                    k8 += p1[4]
                    p7 = p0[1] // 10 ** 5
                    if p7 == 0 or p7 > 98:
                        p7 = 99
                    p3 = p1[2] if p7 == 64 else 0
                    f11 = p0[3]
                    for _ in range(100):
                        _tk, q3 = ufact_tekst(f11)
                        h02 = 0 if q3[1] // 10 ** 7 == 0 else 1
                        if h02 == 1:
                            f11 = q3[2]
                            continue
                        p3 += q3[2] / 100 if e3 == 1 else q3[2]
                        break
                    if e3 != E1 and e3 == 0:
                        p3 = round(p3 / E0, 2)
                    p4 += p3
                    if h2 != 0:
                        s5 = 0
                        for i4 in range(1, h2 + 1):
                            if self.H[i4] == p7:
                                T3[i4] += p1[2]
                                s5 = 1
                                if s4 != 1:
                                    w1 += 1
                                    W4[s3] += 1
                                    s4 = 1
                            elif i4 == h2 and s5 != 1 and p7 != 64:
                                T3[99] += p1[2]
                    else:
                        if p7 != 64:
                            T3[p7] += p1[2]
                        if s4 != 1:
                            w1 += 1
                            W4[s3] += 1
                            s4 = 1
                    f1 += 1
                    p0, p1 = _cijfers(f1, e3)
                    if p0[1] % 10 ** 5 != f01:
                        break
                for i4 in range(1, 100):
                    if T3[i4] == 0:
                        continue
                    n = k8 + e8 - p4
                    t8 = round(T3[i4] * (1 - k8 / n), 2) if n != 0 and k8 != 0 else T3[i4]
                    e9 += t8
                    T0[s3][i4] += t8
                    if h8:
                        self.T4[p7][h5] += t8
                T0[s3][64] += p4
                T0[s3][100] += e8 - p4
                if h8:
                    self.T4[64][h5] += p4
                if abs(e8 - (e9 + p4)) > 5:
                    self.fouten.append(f"FOUT IN FACTUURBEDRAGEN factuur {f01}")
                f0 = f08
            if stop:
                return
            if fout_lijn:
                continue
            if s2 != 0:
                self.statgeg_schrijf(s2)
        if h8 == 1:
            vergeet_cache()
        if self.fouten:
            druk_return(t, "; ".join(self.fouten)[:60])
        self.T0, self.W3, self.W4, self.W5 = T0, W3, W4, W5
        self.w0, self.w3, self.w5 = w0, w3, w5
        self.afdruk_nieuw()

    def afdruk_nieuw(self):
        """UITPRINT ROUTINE OP BASIS NIEUWE GEG (4690)."""
        t = self.t
        t.cls()
        while True:
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            t.at(10, 10)
            y = t.getal("GEG UITPRINTEN=1 / EINDE=0 / ANDERE PRINTER=-1 : ", 3, "", leeg=0)
            if y == 0 or not isinstance(y, int):
                return
            if y > 0:
                break
        T0, W3, W4, W5 = self.T0, self.W3, self.W4, self.W5
        h1, h2 = self.h1, self.h2
        o = Druk(f"STAT_POSTNR_{self.h3:08d}_{self.h4:08d}")
        o.c0 = 0
        o.p("OVERZICHT UITGAANDE FACTUREN - ALAIN - IN DE PERIODE : " + wnum(self.h3) + "   TOT   " + wnum(self.h4)
            + "            OP : " + wnum(self.d1))
        o.p()
        o.bln += 2
        o.p("STATISTIEK OP BASIS VAN FACTUUR" + ("HOOFD" if self.h7 == 1 else "LIJN")
            + f" GEGEVENS ({E_}) EXCLUSIEF BTW & RECUPEL")
        s = "KLANTTYPE : "
        if self.h5 == 0:
            s += "ALLE"
        elif self.h5 == 1:
            s += "PARTIKULIER"
        else:
            s += "VOORTVERKOPER  -  " + ["ALLE", "MET VERKOOPFILE ", "ZONDER VERKOOPFILE"][self.h6]
        o.p(s.ljust(50) + "VAN KLANT : " + wnum(self.i8) + "   TOT   " + wnum(self.i9))
        o.p("KLANT GROEP : " + ("ALLE" if self.h0 == 10 else K_[self.h0 - 1]))
        if h1 == 0:
            o.p("POSTNRS : ALLE")
            o.bln += 1
        else:
            o.p("POSTNRS : ")
            for i in range(1, h1 + 1):
                o.p(self.H_[i - 1] + " = " + self.gemeente(i))
                o.bln += 1
            o.p()
            o.bln += 1
        if h2 == 0:
            o.p()
            o.bln += 1
        else:
            for i in range(1, h2 + 1):
                a = self.a1(self.H[i])
                o.p("CD " + wnum(i) + " : " + wnum(self.H[i]) + " " + a[:25] + a[25:35])
                o.bln += 1
            o.p()
            o.p()
            o.bln += 2
        A1 = [0.0] * 17
        s9 = 0
        t6 = t7 = 0.0
        reeks = [31] if h1 == 0 else range(1, h1 + 1)
        for i in reeks:
            if h1 != 0:
                self.gemeente(i)
            p1 = self.p1
            if h2 != 0:
                if s9 == 0:
                    s9 = 1
                    o.p("T2 = AANTAL KLANTEN IN DE GEKOZEN GEMEENTE")
                    o.bln += 1
                    o.p("T3 = AANTAL KLANTEN MET GEKOZEN KLANTTYPE & KLANTCODE IN GEKOZEN GEMEENTE")
                    o.p("T4 = AANTAL KLANTEN MET DE GEKOZEN KLANTTYPE & KLANTCODE IN DE GEKOZEN GEMEENTE DIE GEKOCHT "
                        "HEBBEN")
                    o.p()
                    o.p()
                    o.bln += 4
                    o.c0 = 1
                    o.esc("\x1b!\x01")
                    o.p(pu(P7_, "POSTNR", "BUS", "CD1", "CD2", "CD3", "CD4", "CD5", "CD6", "CD7", "CD8", "TOT CDS 1-8",
                           "/BUS", "T1", "/BUS", "T2", "T3", "T4"))
                    o.bln += 1
                    o.p(L0 + L0)
                    o.bln += 1
                t3 = t6 = t7 = 0.0
                for j in range(1, 9):
                    t3 += T0[i][j]
                    A1[j] += T0[i][j]
                A1[9] += t3
                A1[10] += T0[i][100]
                A1[11] += W5[i]
                A1[12] += W3[i]
                A1[13] += W4[i]
                if p1 != 0:
                    t6 = round(t3 / p1, 2)
                    t7 = round(T0[i][100] / p1, 2)
                    A1[14] += p1
                o.p(pu(P7_, self.H_[i - 1], p1, *T0[i][1:9], t3, t6, T0[i][100], t7, W5[i], W3[i], W4[i]))
                o.bln += 1
                o.controle()
            else:
                if i != 31:
                    o.p()
                    o.p()
                    o.p()
                    o.p("POSTNR : " + self.H_[i - 1])
                    o.bln += 3
                    o.controle()
                t4 = 0.0
                for i1 in range(1, 50):
                    a, b = self.a1(i1), self.a1(i1 + 49)
                    o.p(pu(IMG_6110, i1, a[:25], a[25:35], T0[i][i1], i1 + 49, b[:25], b[25:35], T0[i][i1 + 49]))
                    o.bln += 1
                    o.controle()
                    t4 += T0[i][i1] + T0[i][i1 + 49]
                o.ff()
                o.bln = 0
                o.p("NIET GESPECIFIEERD ARTIKELGROEP : " + pu(IMG_6130, T0[i][99]))
                o.p()
                o.p("TOTAAL ZAKENCIJFER KLANT : " + pu(IMG_6130, T0[i][100]))
                o.p(pu(IMG_6120, t4 - T0[31][64] - T0[32][64]))
                o.p()
                o.bln += 5
                o.p("AANTAL KLANTEN MET DE GEKOZEN KLANTCODE IN DE GEKOZEN GEMEENTE(N): " + pu(IMG_6140, W5[i]))
                o.p("AANTAL KLANTEN MET DE GEKOZEN KLANTCODE IN DE GEKOZEN GEMEENTE(N) DIE GEKOCHT HEBBEN IN DE "
                    "GEKOZEN ARTIKELGROEPEN : " + pu(IMG_6140, W4[i]))
        if h1 != 0 and h2 == 0:
            o.p("AANTAL KLANTEN DIE BEHOREN TOT DE GEKOZEN GEMEENTE(N): " + pu(IMG_6140, self.w5))
            o.bln += 1
            o.controle()
            o.p("AANTAL KLANTEN DIE BEHOREN TOT DE GEKOZEN KLANTTYPE & KLANTGROEP : " + pu(IMG_6140, self.w0))
            o.bln += 1
            o.controle()
            o.p("AANTAL KLANTEN MET DE GEKOZEN KLANTCODE IN DE GEKOZEN GEMEENTE(N): " + pu(IMG_6140, self.w3))
            o.bln += 1
            o.controle()
            o.p("AANTAL KLANTEN MET DE GEKOZEN KLANTCODE IN DE GEKOZEN GEMEENTE(N) DIE GEKOCHT HEBBEN IN DE GEKOZEN "
                "ARTIKELGROEPEN : " + pu(IMG_6140, sum(W4[1:32])))
        else:
            if h2 != 0:
                if h1 != 0 and A1[14] != 0:
                    t6 = round(A1[9] / A1[14], 2)
                    t7 = round(A1[10] / A1[14], 2)
                o.p()
                o.p(L0 + L0)
                o.bln += 2
                o.controle()
                o.p(pu(P7_, " ", A1[14], *A1[1:9], A1[9], t6, A1[10], t7, A1[11], A1[12], A1[13]))
                o.bln += 1
                o.controle()
                o.p(L0 + L0)
                o.bln += 1
                o.controle()
                t5 = sum(T0[32][1:9])
                o.p(pu(P7_, "9999", " ", *T0[32][1:9], t5, " ", T0[32][100], " ", W5[32], W3[32], W4[32]))
                o.bln += 1
                o.controle()
                t6 = sum(T0[32][j] + A1[j] for j in range(1, 9))
                o.p(L0 + L0)
                o.bln += 1
                o.controle()
                o.p(pu(P7_, "TOT:", " ", *[T0[32][j] + A1[j] for j in range(1, 9)], t6, " ", T0[32][100] + A1[10],
                       " ", W5[32] + A1[11], W3[32] + A1[12], W4[32] + A1[13]))
                o.bln += 1
                o.controle()
                o.p(L0 + L0)
                o.bln += 1
                o.controle()
                o.p("\x1b!\x00")
            o.p()
            o.p("POSTCD 9999 : TOTAAL BEDRAG VAN DE NIET GEKOZEN GEMEENTE(N)")
            tr0 = sum(T0[j][64] for j in range(1, 31))
            o.bln += 1
            o.controle()
            o.p()
            o.p("TOTAAL RECUPEL IN DEZE KLANTENGROEP : " + wnum(tr0 + T0[31][64] + T0[32][64]))
            o.bln += 2
            o.controle()
            o.p("TOTAAL RECUPEL IN DEZE GEKOZEN GEMEENTE(N) : " + wnum(tr0))
        o.ff()
        lever_af(t, o.r, keuze)

    # ---------------------------------------------------------------- op basis van STATGEG
    def stat_file(self):
        """UITPRINTEN GEG OP BASIS VAN STAT-GEG FILE (6740)."""
        t = self.t
        self.fouten = []
        while True:
            t.at(4, 10)
            j2 = t.getal("EVEN JAAR = 2 / ONEVEN JAAR = 1 : ", 2, "", leeg=0)
            if j2 == 0:
                return
            if j2 in (1, 2):
                break
        self.p6 = 0 if j2 == 1 else 1
        while True:
            t.at(6, 10)
            j1 = t.getal("SIEM SE GEG MEE UITPRINTEN (JA = 2 / NEE = 1) : ", 2, "", leeg=0)
            if j1 in (1, 2):
                break
            if j1 == 0:
                return self.stat_file()
        while True:
            t.at(7, 10)
            v = t.input("COEF. VERKOOP PART. TOV VOORTVERK. : ", 8)
            try:
                v9 = 1.0 if v == "" else float(v.replace(",", "."))
            except ValueError:
                continue
            if 0 < v9 <= 1:
                break
        T2 = [[0.0] * 11 for _ in range(51)]
        if j1 == 2:
            w = [float(x) for x in dc("D24", N9)[:500]]
            T2 = [[0.0] * 11] + [[0.0] + w[i * 10:i * 10 + 10] for i in range(50)]
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        h1, h2, H = self.h1, self.h2, self.H
        o = Druk(f"STAT_STATGEG_{'ONEVEN' if j2 == 1 else 'EVEN'}")
        o.p(_zones("OVERZICHT UITGAANDE FACTUREN - ALAIN -" + ("ONEVEN" if j2 == 1 else "EVEN") + " JAAR",
                   "OP:" + wnum(self.d1)))
        o.p()
        o.p()
        o.p(f"STATISTIEK OP BASIS VAN STAT-FILE GEGEVENS ({E_})")
        o.p()
        o.p("KLANTYPE  : ALLE")
        o.p()
        o.p()
        o.p("COEF. PART TOV VOORTVERK  :" + wnum(v9))
        o.p()
        o.p()
        for i in range(1, h1 + 1):
            o.p(self.H_[i - 1] + " = " + self.gemeente(i))
        o.p()
        o.p()
        o.p()
        o.p("ARTIKELGROEP : ")
        for i in range(1, h2 + 1):
            a = self.a1(H[i])
            o.p("CD " + wnum(i) + " : " + wnum(H[i]) + " " + a[:25] + a[25:35])
        o.p()
        o.p()
        A1 = [0.0] * 17
        t6 = t8 = t9 = 0.0
        p6 = self.p6
        for i in range(1, h1 + 1):
            self.gemeente(i)
            p1 = self.p1
            if i == 1:
                o.p()
                o.p()
                o.p()
                o.p()
                o.p("T1 = TOTAAL BEDRAG SIEMENS SE IN DE GEKOZEN GEMEENTE")
                o.p("T2 = TOTAAL BEDRAG ONZE KLANTEN & SIEMENS KLANTEN IN DE GEKOZEN GEMEENTE")
                o.ff()
                o.p()
                o.p()
                o.esc("\x1b!\x01")
                o.p(pu(P8_, "POSTNR", "BUS", "CD1", "CD2", "CD3", "CD4", "CD5", "TOT CDS 1-5", "/BUS", "T1", "/BUS",
                       "T2", "/BUS"))
                o.p(L0 + L0)
            self.p6 = p6
            self.statgeg_lees(i)
            T4 = self.T4
            T0 = [0.0] * 101
            for j in range(1, h2 + 1):
                T0[j] = round(T4[H[j]][1] * v9, 2) + T4[H[j]][2]
            for j in range(1, 100):
                T0[100] += round(T4[j][1] * v9, 2) + T4[j][2]
            t3 = t6 = t7 = t8 = t9 = 0.0
            for j in range(1, 9):
                t3 += T0[j]
                A1[j] += T0[j]
            j3 = 2 + p6 * 4
            A1[9] += t3
            A1[10] += T0[100]
            A1[11] += T2[i][j3]
            A1[12] += t3 + T2[i][j3]
            if p1 != 0:
                t6 = round(t3 / p1, 2)
                A1[14] += p1
                t8 = round(T2[i][j3] / p1, 2)
                t9 = round((t3 + T2[i][j3]) / p1, 2)
            o.p(pu(P8_, self.H_[i - 1], p1, *T0[1:6], t3, t6, T2[i][j3], t8, t3 + T2[i][j3], t9))
        if A1[14] != 0:
            t6 = round(A1[9] / A1[14], 2)
            t8 = round(A1[11] / A1[14], 2)
            t9 = round(A1[12] / A1[14], 2)
        o.p()
        o.p(L0 + L0)
        o.p(pu(P8_, " ", A1[14], *A1[1:6], A1[9], t6, A1[11], t8, A1[12], t9))
        o.p(L0 + L0)
        o.p("\x1b!\x00")
        o.ff()
        if self.fouten:
            druk_return(t, "; ".join(self.fouten)[:60])
        lever_af(t, o.r, keuze)


def start(t, d):
    Lkfacpst(t, d).start()
