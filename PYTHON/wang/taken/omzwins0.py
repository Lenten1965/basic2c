"""
AL 18 - OMZET STOCKLIJSTEN (OMZWINS0, D52, "OPMAKEN OMZET-WINST LIJST - 'OMZWINS0' - NR 18 - MENU.AL").

Zoals global5: voor elke lijst van LIJSTEN (tot "9999") de omzet lopend en vorig jaar, de winst lopend en vorig
jaar, de reële stock (S4(3), S4(4), S4(5), S4(6), S4(2) van het lijsthoofd, in euro) en S4(1) ongewijzigd
("MAX STOCK"); "*" als een omzet of de winst lopend jaar boven 850000 ligt. 45 lijnen per blad met blad- en
algemeen totaal.
"""
from ..gemeen import kies_uitvoer, lever_af, pu, pus, wnum
from ..prijzen import wround
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E_S = "EURO"
P = 850000
P1 = ("   ##### ! ##################################################!-#,###,###.##!-#,###,###.##!-#,###,###.##!"
      "-#,###,###.##!-#,###,###.##!-#,###,###.##!#")
L01 = "*" * 60


class Omzwins0:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))

    def run(self):
        t = self.t
        while True:  # 730
            t.cls()
            t.at(0, 10).p("UITPRINTEN VAN OMZET WINST -ALAIN-")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            while True:
                t.at(10, 10)
                y0 = t.getal("LIJST PRINTEN=1 / EINDE=0 / ANDERE PRINTER=-1 : ", 3, leeg=0)
                if isinstance(y0, (int, float)):
                    break
            if y0 == 0:
                return
            if y0 < 0:
                continue
            w = self.lijst()
            lever_af(t, w.wang().rapport("omzwins0", formulier=0, kopies=1, liggend=True), keuze)
            return

    def lijst(self, stockend=None):
        """stockend=(S0, S1): de variant van STOCKEND 9680-10150 (Omzet stock VJ-JJ.TXT): BLZ begint bij 0, E$ is
        leeg, de lijn sterretjes is L01$;L01$;STR(L01$,,26) op een printer van 230 breed, en de algemene totalen
        WINST VOR JR en REELE STOCK starten bij de variabelen S0 (vlag van de laatste stocklijst) en S1 (=2,
        de korte versie); zolang S1=2 staat de printer op HEX(1B2101), daarna op HEX(1B2104)."""
        t, w = self.t, Druk()
        bl0 = 45
        z0 = 0 if stockend else 1
        tot = [0.0] * 6  # T6 T7 T8 S0 S1 S2
        if stockend:
            tot[3], tot[4] = stockend
        blad = [0.0] * 6  # T T1 T2 T3 T4 T5

        def hoofding():
            w.p("\x0e", "OMZET-WINST OPGEMAAKT OP", wnum(self.d1), "      BLZ", wnum(z0))
            w.hx("\n")
            w.p("ALLE PRIJZEN IN ", " " if stockend else E_S)
            w.hx("\n")
            w.t("\x1b!\x01" if stockend and tot[4] == 2 else "\x1b!\x04")
            w.p(pus(P1, "LIJST", "OMSCHRIJVING", "OMZET LOP JR", "OMZET VOR JR", "WINST LP JR", "WINST VOR JR",
                    "REELE STOCK", "MAX STOCK"))
            w.p(pus(P1, ".", "OVERDRACHT", *tot))
            if stockend:
                w.p("")
                for n in (230, 25, 230, 51):
                    w.p("*" * n)
            else:
                w.p(L01 + L01 + L01[:26])
            w.hx("\n")
            blad[:] = [0.0] * 6
            return 1

        def afsluit():
            w.p(pus(P1, ".", "BLADTOTAAL", *blad))
            w.p(pus(P1, ".", "ALGEMEEN TOTAAL ", *tot))
            w.hx("\x1b!\x00")
            w.hx("\x0c")

        l0 = hoofding()
        for naam in self.d.lijstnamen():
            if naam == "9999":
                break
            t.at(20, 10, 69).p("LIJST : " + naam + " WORDT AFGEWERKT")
            lijst = self.d.lijst_alleen_lezen(naam)
            if lijst is None:
                continue
            h = lijst.hoofd
            e3 = int(h["S5"][2] // 10 ** 5)
            s4 = [None] + [x * 10 / 100 if e3 == 1 else x * 10 for x in h["S4"][:18]]
            s0 = list(s4)
            if e3 != E1:
                for v in range(1, 19):
                    s0[v] = wround(s0[v] / E0, 2) if e3 == 0 else wround(s0[v] * E0, 0)
            ps = "*" if s0[3] > P or s0[5] > P or s0[7] > P else " "
            w.p(pu(P1, naam, h["B4"], s0[3], s0[4], s0[5], s0[6], s0[2], s4[1], ps))
            for k, v in enumerate((s0[3], s0[4], s0[5], s0[6], s0[2], 0)):
                blad[k] += v
            l0 += 1
            if l0 >= bl0:
                z0 += 1
                for k in range(6):
                    tot[k] += blad[k]
                w.hx("\n")
                afsluit()
                l0 = hoofding()
        if l0 != 1:
            for k in range(6):
                tot[k] += blad[k]
        afsluit()
        return w


def start(t, d):
    Omzwins0(t, d).run()
