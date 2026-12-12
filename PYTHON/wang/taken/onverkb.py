"""
AL 13 - INVENTARIS ONVERKOOPBARE ARTIKELS (ONVERKB, D52, "OPMAKEN INVENTARIS VAN ONVERKOOPBARE ARTIKELS - ALAIN").

Zoals global5: voor de lijsten van ondergrens tot bovengrens (standaard 0040 - 9999) elk artikel met
  voorraad S6(1) > 0, geen omzet lopend en vorig jaar (S6(3) = S6(4) = 0), code einde reeks of onverkoopbaar
  (C7(5) mod 10 = 1 of 9), niets in bestelling (S7(1) = 0) en een laatste levering S7(5) = 0 of
  JJ(datum) - JJ(S7(5)) > 10 (enkel de 2 laatste cijfers van het jaar, zie anomalie 106);
prijs = nettoprijs P6(5) of lijstprijs P6(1) x inkoopcode C6(7) x toeslag T(C7(3)), afgerond op 2 decimalen.
Lijn: aantal, type, omschrijving, eenheidsprijs, aantal x prijs; blad- en algemeen totaal (50 lijnen per blad).
"""
from ..gemeen import kies_uitvoer, lever_af, pu, wnum
from ..prijzen import wround
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E2 = 2
E_S = "EURO"
E9 = 120000
P2 = "   #### !################!##############################!-###,###.##!##,###,###.##!"
L01 = "*" * 104


class Onverkb:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))

    def run(self):
        t = self.t
        while True:  # 870
            t.cls()
            t.at(0, 20).p("UITPRINTEN LIJST ONVERKOOPBARE ARTIKELS - ALAIN")
            t.at(4, 10).p("CRITERIA VOOR DEZE LIJST")
            t.at(4, 35).p("ER IS VOORRAAD")
            t.at(5, 35).p("ER IS GEEN OMZET LOPEND EN VORIG JAAR")
            t.at(6, 35).p("ER IS NIETS IN BESTELLING")
            t.at(7, 35).p("LAATSTE LEVERING IS MEER DAN 10 JAAR GELEDEN")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            while True:  # 930
                t.at(16, 10, 69).p(wnum(self.d1))
                t.at(16, 32)
                d2 = t.getal("DATUM (DDMMJJ /ANDERE PRINTER=-1): ", 7, str(self.d1), leeg=self.d1)
                if not isinstance(d2, (int, float)):
                    continue
                d2 = int(d2)
                if d2 == 0:
                    return
                if d2 < 0 or _datum_ok(d2):
                    break
            if d2 < 0:
                continue
            g1 = "0040"
            g2 = "9999"
            while True:  # 980
                t.at(18, 10).p("Geef ondergrens en bovengrens lijsten (EINDE = 0) : ")
                g1 = t.invoer(None, 4, g1).strip() or g1
                if g1 == "0":
                    return
                t.at(18, 70)
                v = t.invoer(None, 4, g2).strip() or g2
                if v in (".", "0"):
                    continue
                g2 = v
                break
            w = self.lijst(d2, g1, g2)
            if w is None:
                return
            lever_af(t, w.wang().rapport("onverkb", formulier=0, kopies=1, liggend=False), keuze)
            return

    def lijst(self, d2, g1, g2):
        t, w = self.t, Druk()
        namen = self.d.lijstnamen()
        toeslag = self.d.toeslag
        bl0 = 50
        st = {"z0": 1, "l0": 1, "t1": 0.0, "t2": 0.0}

        def hoofding(naam):
            w.t("LIJST ONVERKOOPBARE ARTIKELS OPGEMAAKT OP", wnum(d2)).komma().t(" " * 16).t(naam).komma()
            w.p("BLZ", wnum(st["z0"]))
            w.hx("\n")
            w.p("ALLE BEDRAGEN IN ", E_S)
            w.hx("\n")
            w.p(pu(P2, "AANT", "TYPE", "OMSCHR", "EENH PRIJS", "TOTAAL"))
            w.p(pu(P2, ".", ".", "                   OVERDRACHT", ":", st["t2"]))
            w.p(L01)
            w.hx("\n")
            st["l0"] = 1
            st["t1"] = 0.0

        def afsluit():
            if st["t1"] > E9:
                t.at(22, 0, 79)
                t.invoer("STOP BEDRAG TE HOOG (DRUK RETURN) ", 2)
                return False
            w.p(pu(P2, ".", ".", "                   BLADTOTAAL", ":", st["t1"]))
            w.p(pu(P2, ".", ".", "              ALGEMEEN TOTAAL", ":", st["t2"]))
            w.hx("\x0c")
            return True

        hoofding(namen[0])
        for naam in namen:
            if naam == "9999":
                break
            if naam < g1 or naam > g2:
                continue
            t.at(20, 10, 69).p("LIJST : " + naam + " WORDT AFGEWERKT", wnum(st["t2"] + st["t1"]))
            lijst = self.d.lijst_alleen_lezen(naam)
            if lijst is None:
                continue
            e3 = int(lijst.hoofd["S5"][2] // 10 ** 5)
            for j in range(1, 45):
                a = lijst.artikels[j]
                if a is None or a["A6"] == ".":
                    continue
                s6, s7, c7 = a["S6"], a["S7"], a["C7"]
                if s6[0] <= 0 or s6[2] != 0 or s6[3] != 0:
                    continue
                if c7[4] % 10 not in (1, 9) or s7[0] != 0:
                    continue
                if s7[4] != 0 and d2 % 100 - s7[4] % 100 <= 10:
                    continue
                p6 = [x / 100 for x in a["P6"]] if e3 == 1 else list(a["P6"])
                p = p6[4] if p6[4] != 0 else p6[0]
                if e3 != E1:
                    p = wround(p / E0, 2) if e3 == 0 else wround(p * E0, 0)
                c = 1 if p6[4] != 0 else a["C6"][6] / 10 ** 5
                h7 = c7[2] or 1
                p0 = wround(p * c * toeslag[int(h7) - 1], E2)
                if p0 == 0:
                    continue
                st["t1"] += s6[0] * p0
                w.p(pu(P2, s6[0], a["A6"], a["B6"], p0, s6[0] * p0))
                st["l0"] += 1
                if st["l0"] >= bl0:
                    st["z0"] += 1
                    st["t2"] += st["t1"]
                    w.hx("\n")
                    if not afsluit():
                        return None
                    hoofding(naam)
        st["t2"] += st["t1"]
        w.hx("\n")
        if not afsluit():
            return None
        return w


def _datum_ok(d):
    import datetime as dt
    try:
        dt.date(2000 + d % 100, d // 100 % 100, d // 10000)
        return True
    except ValueError:
        return False


def start(t, d):
    Onverkb(t, d).run()
