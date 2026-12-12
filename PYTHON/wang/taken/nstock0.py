"""
ST 29 - OVERZICHT NEG. STOCK (NSTOCK0, D52, "NEGATIEVE STOCK", 23/08/05).

Zoals global5 (alleen lezen, lijsten uit de D91-kopie of de werkkopie):
  KEUZE PRINTER, dan "1 = UITPRINTEN VAN OVERZICHT VAN ARTIKELS IN NEGATIEF" (-1 = andere printer);
  LIJSTEN PER GROEP=2 (eerste en laatste lijstnr, alle lijsten van LIJSTEN daartussen, in de volgorde van het
  bestand) of AFZONDERLIJK=1 (max. 21 lijstnrs, "." of 0 = einde);
  per lijst de artikels (lijnen 1-44) met een negatieve stock S6(1), S6(7) of S6(13): typenr, omschrijving,
  stock 1/2/3, besteldatum S7(2), aantal besteld S7(1), laatste levering S7(5); totaal van de drie stocks.
De hoofding komt alleen boven de eerste lijst; na 55 lijnen een nieuw blad zonder hoofding.
Eigenaardigheden van global5 behouden: de controle op het bestaan van een lijst (1130) zoekt verder vanaf
de vorige gevonden lijst (J1 wordt alleen na een fout weer 1), een niet gevonden lijst wordt vervangen door
de lijstnaam waar het zoeken stopte; de totaallijn komt ook als er geen lijst afgedrukt werd.
"""
from ..gemeen import kies_uitvoer, lever_af, pu, pus, wnum
from .uitreks5 import Druk

IMG1660 = ("####################! ##################################################! -######! -######! -######! "
           "##,##,##! #######! ##,##,##")
L09 = 55


class Nstock0:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        namen = list(d.lijstnamen())[:1000]
        self.l_ = [None] + namen + ["."] * (1000 - len(namen))
        self.j1, self.s = 1, 0

    def g(self, prompt, lengte, voorstel=None, leeg=None):
        while True:
            v = self.t.getal(prompt, lengte, voorstel, leeg=leeg)
            if isinstance(v, (int, float)):
                return v

    def controle(self, n0):
        """CONTROLE OP BESTAAN VAN LIJST NAMEN (1130): (gevonden, naam)."""
        t = self.t
        if self.s == 1:
            t.at(20, 10, 69)
            self.j1, self.s = 1, 0
        while True:
            l = self.l_[self.j1]
            if n0 > l:
                self.j1 += 1
                if self.j1 < 1000:
                    continue
                break
            if n0 == l:
                return True, n0
            break
        t.at(20, 10).p("LIJST  " + n0 + "  NIET IN GEBRUIK ")
        self.s = 1
        return False, self.l_[self.j1]

    def lees(self, rij, kol, voorstel):
        t = self.t
        t.at(rij, kol)
        v = t.invoer(None, 4, voorstel.rstrip(" "))
        if v in (None, "ESC"):
            v = voorstel
        v = (v or voorstel).upper()
        return v

    def run(self):
        t = self.t
        while True:  # 700
            t.cls()
            t.at(0, 10).p("UITPRINTEN OVERZICHT VAN ARTIKELS IN NEG")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            t.at(11, 10).p("1 = UITPRINTEN VAN OVERZICHT VAN ARTIKELS IN NEGATIEF")
            t.at(15, 10).p("EINDE  = 0")
            t.at(18, 10)
            y = self.g("WELKE JOB (ANDERE PRINTER=-1) : ", 3, leeg=0)
            if y == 0:
                return
            if y < 0:
                continue
            namen = self.kies_lijsten()
            if namen is None:
                continue
            self.maak(namen, keuze)

    def kies_lijsten(self):
        t = self.t
        while True:  # 800
            t.at(11, 0, 80).p(wnum(2))
            t.at(11, 10)
            a2 = self.g("LIJSTEN PER GROEP=2 / AFZONDERLIJK(MAX 20)=1 : ", 2, "2", leeg=2)
            if a2 == 0:
                return None
            if a2 not in (1, 2):
                continue
            if a2 == 1:
                namen = self.afzonderlijk()
                if namen is None:
                    continue
                return ("los", namen)
            groep = self.groep()
            if groep is None:
                continue
            return ("groep", groep)

    def afzonderlijk(self):
        t = self.t
        n_ = ["."] * 22
        t.at(14, 10, 240).p("LIJSTNUMMERS (MAX20)")
        j, i = 0, 1
        while i <= 21:
            j += 1
            if j // 11 != 0:
                j = 1
            rij, kol = 16 + (i - 1) // 10, (j - 1) * 8 + 1
            while True:
                n_[i] = self.lees(rij, kol, n_[i])
                if n_[i] in (".", "0", ""):
                    if i == 1:
                        return None
                    return [n for n in n_[1:i]]
                ok, n0 = self.controle(n_[i])
                if ok:
                    break
                n_[i] = n0
            i += 1
        return n_[1:22]

    def groep(self):
        n1 = n2 = "."
        t = self.t
        t.at(14, 10).p("EERSTE EN LAATSTE LIJSTR : ")
        while True:  # 1030
            t.at(14, 40, 49)
            n1 = self.lees(14, 40, n1)
            if n1 in (".", "0", ""):
                return None
            ok, n0 = self.controle(n1)
            if not ok:
                n1 = n0
                continue
            while True:  # 1070
                n2 = self.lees(14, 50, n2)
                if n2 in (".", "0", ""):
                    break
                if n2 < n1:
                    continue
                ok, n0 = self.controle(n2)
                if ok:
                    return n1, n2
                n2 = n0

    def maak(self, keuze_lijsten, keuze):
        t, d = self.t, self.d
        soort, waarde = keuze_lijsten
        if soort == "los":
            namen = waarde
        else:
            n1, n2 = waarde
            namen = [n for n in self.l_[1:] if n != "." and n1 <= n <= n2]
        t.cls()
        t.at(2, 10).p("UITPRINTEN VAN OVERZICHT VAN ARTIKELS IN NEG")
        t.at(18, 10).p("LIJST : ")
        w = Druk()
        a01 = a02 = a03 = 0
        s0 = bln01 = 0
        for n0 in namen:
            if s0 == 0:
                bln01, s0 = 0, 1
                w.p("LIJST VAN ARTIKEL MET NEG. STOCK")
                w.tab(50).t("DAT. : ", wnum(self.d1)).nl()
                w.hx("\n")
                w.p(pu(IMG1660, "ARTIKELNR", "OMSCHRIJVING", "ST. 1", "ST. 2", "ST. 3", "BEST.DAT", "AANT. BEST",
                       "LLst LEV"))
                w.p("-" * 128)
                w.hx("\n")
            t.at(18, 18).p(n0)
            lijst = d.lijst(n0)
            if lijst is None:
                t.at(22, 10, 70).p("FOUT: OPGETREDEN BIJ OPENEN LIJST/ARTIKEL : " + n0)
                continue
            for i1 in range(1, 45):
                a = lijst.artikels[i1]
                if a is None or a["A6"][:1] == ".":
                    continue
                s6, s7 = a["S6"], a["S7"]
                if s6[0] >= 0 and s6[6] >= 0 and s6[12] >= 0:
                    continue
                w.p(pu(IMG1660, a["A6"], a["B6"], s6[0], s6[6], s6[12], s7[1], s7[0], s7[4]))
                bln01 += 1
                if bln01 >= L09:
                    bln01 = 0
                    w.hx("\f")
                a01 += s6[0]
                a02 += s6[6]
                a03 += s6[12]
        w.p("-" * 128)
        w.p(pus(IMG1660, "TOTAAL", " ", a01, a02, a03))
        w.p("-" * 128)
        w.hx("\f")
        lever_af(t, w.wang().rapport("nstock0", formulier=0, kopies=1, liggend=True), keuze)


def start(t, d):
    Nstock0(t, d).run()
