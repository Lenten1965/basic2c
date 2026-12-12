"""
PS 10 - PERSBETA (D52, "PERSONEELFICHEN - BETALEN VOORSCHOT + OVERUREN PERSONEEL ALAIN").

  1   = PERS LIJST (personeelslijst met de bedragen van de laatste voorschotberekening)
  2   = PERS LIJST SOC BUR (fiches voor het sociaal bureau, 6 per blad)
  RET = VOORSCHOT (betaalperiode, betaalde dagen, overuren en km per personeelslid, daarna de lijst
        met de muntverdeling van overuren + km)
  0   = EINDE (keuze: menu of APERSINB)   -1 = ANDERE PRINTER
Zoals in global5: Y9 = 2 (geen overschrijvingsformulieren) en SW0 = 0 (het PAY-bestand wordt niet
aangepast), het boeken in het financieel dagboek staat uit. Er wordt dus niets weggeschreven.
"""
from decimal import Decimal

from ..gemeen import Rapport, kies_uitvoer, lever_af, pu, tab, wnum
from .apersinb import E0, Pers

E_ = " EURO"
G0_ = [Decimal(x) for x in ("500", "200", "100", "50", "20", "10", "5", "2", "1", ".5", ".2", ".1", ".05", ".02", ".01")]
G9 = .2479
L01 = "*" * 39
IMG_LIJST = "##.## ####################### ##,###.## # ##!##.# ##,###.##!##.# ##,###.##!##,###.##!##,###.##!"
IMG_MUNT = "###    ###    ##,###.##    ###,###.##"


def _dec(x):
    return Decimal(repr(round(float(x), 6)))


class Persbeta:
    def __init__(self, t, d):
        self.t, self.d = t, d
        dd = d.datum
        self.d1 = dd.day * 10 ** 4 + dd.month * 100 + dd.year % 100
        self.D = [[0.0] * 7 for _ in range(101)]
        self.d09 = 0
        self.G = Decimal(0)
        self.keuze = 0

    def reeks(self):
        from ..relaties import dc
        w = dc("D19", "KLIENTA")
        return range(int(w[12]), int(w[13]) + 1)

    def pers(self, nr):
        """OPHALEN PERSONEELSLID (4850): S9/P9 in euro."""
        try:
            p = Pers(nr)
        except ValueError:
            return None
        e3 = p.T2[2]
        s9, p9 = list(p.S), list(p.P)
        if e3 == 1:
            for i in range(2, 7):
                s9[i] = s9[i] / 100
            for i in range(4, 9):
                p9[i] = p9[i] / 100
        else:
            for i in range(2, 7):
                s9[i] = round(s9[i] / E0, 2)
            for i in range(4, 9):
                p9[i] = round(p9[i] / E0, 2)
        p.S9, p.P9 = s9, p9
        return p

    # ------------------------------------------------------------------ hoofdmenu
    def start(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("PERSONEEL ALAIN DHOLLANDER")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return self.selectie()
            while True:
                t.at(4, 0, 79)
                v = t.getal("PERS LIJST=1/PERS LIJST SOC BUR=2/VOORSCHOT=RET/EINDE=0/ANDERE PRINTER=-1 : ? ", 3, "", leeg=3)
                if not isinstance(v, int):
                    continue
                if v == 0:
                    return self.selectie()
                if v < 0:
                    break
                if v == 1:
                    self.lijst(1)
                elif v == 3:
                    if not self.voorschot():
                        continue  # 1770: geen betaalde dagen -> terug naar de vraag
                else:
                    self.soc_bureau()
                break

    def selectie(self):
        """1120 SELECTIE PROGR."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 0).p("MENU                   = RET")
            t.at(1, 0).p("INBR OF WIJZ PERS      = 1")
            t.at(3, 0)
            w = t.getal("GEKOZEN JOB? ", 3, "", leeg=0)
            if w == 0:
                return
            if w == 1:
                from . import apersinb
                return apersinb.start(t, self.d)

    # ------------------------------------------------------------------ lijst sociaal bureau
    def soc_bureau(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("PERS LIJST SOC BUREEL")
        r = Rapport("PERS LIJST SOC BUREEL")
        l0 = 0
        rij = 3
        for k1 in self.reeks():
            t.at(rij, 0, 80).p(wnum(k1))
            rij = 3 if rij >= 20 else rij + 1
            p = self.pers(k1)
            if p is None or p.P[10] != 0 or p.N[1][:1] == "z":
                continue
            c = p.C
            c4 = "BEDIENDE" if c[1] == 2 else "ARBEIDER"
            c5 = "MANNEL" if c[2] == 1 else "VROUWEL"
            c3 = {1: "GEHUWD", 2: "WEDUW", 3: "GESCHEID"}.get(c[3], "ONGEH")
            s1 = pu("####,#####", p.S[1])
            r.p("\x0e" + "PERS NR:" + wnum(p.K))
            r.p()
            r.p(tab(tab("NAAM   :" + p.N[1], 40) + "PENS REK:" + s1, 64) + c4)
            r.p(tab(tab("ADRES  :" + p.N[2], 40) + "KIND BIJSL:" + wnum(p.T[5]), 64) + c5)
            r.p(tab(tab("STAD   :" + p.N[3], 40) + "BANKREK:" + p.rekening(), 64) + c3)
            r.p(tab(tab("ECHTGEN:" + p.N[4], 40) + "IN DIENST  :" + wnum(p.P[9]), 64))
            r.p("KIND  :" + wnum(c[4]))
            r.p(tab(tab("LOON/WEDDE: " + wnum(p.P9[4]) + E_, 40) + "UIT DIENST :" + wnum(p.P[10]), 64)
                + "CD BEL:" + wnum(c[5]))
            r.p()
            r.p(L01 + L01)
            l0 += 1
            if l0 >= 6:
                r.p("\f")
                l0 = 0
        r.p("\f")
        lever_af(t, r, self.keuze)

    # ------------------------------------------------------------------ personeelslijst (1240)
    def lijst(self, v):
        t = self.t
        b1 = b2 = b3 = 0
        g1 = [Decimal(0)] * 15
        r = Rapport("PERSONEELSLIJST")
        r.p("ALLE BEDRAGEN IN " + E_)
        r.p()
        r.p(pu(IMG_LIJST, "P NR", "NAAM", "BEDRAG", "P", "DA", "O1", "OVU1   ", "O2", "OVU2   ", "KM", "OVU +KM"))
        r.p()
        for k1 in self.reeks():
            p = self.pers(k1)
            if p is None:
                continue
            k9 = int(p.K)
            if p.P[10] != 0 or p.K % 1 == 0:
                continue
            D = self.D[k9] if 0 <= k9 <= 100 else [0.0] * 7
            b = 0
            if v != 1:
                if p.C[1] == 2:
                    b = 0 if self.d09 == 0 else round(p.P9[4] * .4 * D[1] / self.d09)
                    b2 += b
                else:
                    b = 0 if self.d09 == 0 else round(p.P9[4] * 156 * .4 * D[1] / self.d09)
                    b1 += b
                self.G = _dec(D[3] + D[5] + D[6] * G9)
                if b == 0 and self.G == 0:
                    continue
            s = pu(IMG_LIJST, p.K, p.N[1], b, p.C[1], D[1], D[2], D[3], D[4], D[5], D[6] * G9, float(self.G))
            b3 += float(self.G)
            if self.G != 0:
                g = []
                for j in range(15):
                    n = int(self.G / G0_[j])
                    self.G = self.G % G0_[j]
                    g.append(n)
                    g1[j] += n
                s += " " + "".join(pu("##", n) for n in g)
            r.p(s)
        r.p()
        r.p(tab(tab("TOTAAL LOON-1-: " + wnum(b1), 31) + "TOTAAL WEDDE-2-: " + wnum(b2), 62) + "TOTAAL : "
            + wnum(b1 + b2) + "   TOTAAL O.U. + KM  :" + wnum(round(b3, 2)))
        r.p()
        r.p()
        r.p()
        tot = Decimal(0)
        for j in range(15):
            r.p(pu(IMG_MUNT, float(g1[j]), "VAN", float(G0_[j]), float(g1[j] * G0_[j])))
            tot += g1[j] * G0_[j]
        self.G = tot
        r.p()
        r.p(pu(IMG_MUNT, ".", ".", "TOT", float(tot)))
        r.p("\f")
        lever_af(t, r, self.keuze)

    # ------------------------------------------------------------------ voorschot (1670)
    def _getal(self, prompt, waarde, breedte=10):
        t = self.t
        while True:
            v = t.input(prompt, breedte)
            if v == "":
                return waarde
            try:
                return float(v.replace(",", "."))
            except ValueError:
                pass

    def voorschot(self):
        t = self.t
        self.D = [[0.0] * 7 for _ in range(101)]
        d02 = 10 ** 4 + self.d1 % 10 ** 4
        d03 = 15 * 10 ** 4 + self.d1 % 10 ** 4
        t.cls()
        t.at(0, 0).p("BETAALPERIODE")
        t.at(2, 0).p("BETAALPERIODE VAN " + wnum(d02) + " TOT " + wnum(d03) + ": ")
        d02 = int(self._getal(None, d02, 8))
        t.at(2, 50)
        d03 = int(self._getal(None, d03, 8))
        t.at(3, 0)
        b0 = self._getal("INBRENGEN BEDRAG = 1/VOORSCHOT = RET", 0, 4)
        if b0 != 1:
            t.at(4, 0)
            self.d09 = self._getal("AANTAL BETAALDE DAGEN", 0, 4)
            if self.d09 == 0:
                return False
        while True:
            t.at(5, 0, 80)
            o = self._getal("BETALEN OVERUREN=RET/1=GEEN OVERUREN", 0, 4)
            if o <= 1:
                break
        for k1 in self.reeks():
            p = self.pers(k1)
            if p is None or p.K % 1 == 0 or p.P[10] != 0:
                continue
            k9 = int(p.K)
            if p.rekening()[:1] == ".":
                continue
            D = self.D[k9]
            t.cls()
            t.at(0, 0).p(wnum(p.K).ljust(16) + p.N[1])
            t.at(2, 0).p("ALLE BEDRAGEN IN : " + E_)
            rij = 4
            stap = 2070
            while True:
                if stap == 2070:
                    if b0 != 1:
                        while True:
                            D[1] = self.d09
                            t.at(rij, 0, 80).p(wnum(self.d09).ljust(16) + "AANT BETAALDE DAGEN/VOLL=RET : ")
                            D[1] = self._getal(None, D[1], 6)
                            rij = min(rij + 1, 20)
                            if D[1] <= self.d09:
                                break
                    stap = 2090
                if stap == 2090:
                    if o == 1:
                        break
                    D[2] = D[4] = D[6] = 0
                    t.at(rij, 0, 80).p(wnum(D[2]).ljust(16) + "OVERUREN1 : ")
                    D[2] = self._getal(None, D[2], 6)
                    rij = min(rij + 1, 20)
                    if D[2] < 0:
                        stap = 2070
                        continue
                    D[3] = D[2] * p.P9[7]
                    t.at(rij, 0, 80).p(wnum(D[4]).ljust(16) + "OVERUREN2 : ")
                    D[4] = self._getal(None, D[4], 6)
                    rij = min(rij + 1, 20)
                    if D[4] < 0:
                        continue
                    D[5] = D[4] * p.P9[8]
                    t.at(rij, 0, 80).p(wnum(D[6]).ljust(16) + "KM'S    : ")
                    D[6] = self._getal(None, D[6], 6)
                    rij = min(rij + 1, 20)
                    if D[6] < 0:
                        continue
                    break
            if b0 == 1:
                t.at(rij, 0, 80)
                self._getal("BEDRAG", 0, 10)
        t.cls()
        t.at(0, 0).p("LISTING PAPIER PLAATSEN")
        self.lijst(3)
        return True


def start(t, d):
    Persbeta(t, d).start()
