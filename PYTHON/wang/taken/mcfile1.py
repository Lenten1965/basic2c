r"""
AF 34 - MISTERCASH BEHEER (MCFILE1, D52, "PRINTEN TEXTFILE").

In global5 staat op het scherm "PROGRAMMA WORDT NIET MEER GEBRUIKT !!". Omgezet is alleen
1 = UITPRINTEN Mister Cash bestand (een tekstbestand, standaard i:\fileprint.TXT, lijn per lijn naar scherm
(met "druk return" na elke lijn) of printer). De jobs 2-4 (ISABEL-bestand verwerken, bestand bewerken, gegevens
wissen) schrijven in de Mister Cash-bestanden en zijn niet omgezet.
"""
from ..gemeen import kies_uitvoer, lever_af
from .uitreks5 import Druk


class Mcfile1:
    def __init__(self, t, d):
        self.t, self.d = t, d

    def run(self):
        t = self.t
        while True:  # 760
            t.cls()
            t.p("MISTERCASH BEHEER")
            t.at(4, 10).p("PROGRAMMA WORDT NIET MEER GEBRUIKT !!")
            t.at(8, 10).p("4 = WISSEN Mister Cash gegevens")
            t.at(9, 10).p("3 = BEWERKEN Mister Cash bestand")
            t.at(10, 10).p("2 = VERWERKEN Mister Cash ISABEL V6-bestand")
            t.at(11, 10).p("1 = UITPRINTEN Mister Cash bestand")
            t.at(13, 10).p("0 = EINDE")
            while True:
                t.at(16, 10)
                y = t.getal("WELKE JOB : ", 2)
                if y == 0:
                    return
                if isinstance(y, (int, float)) and 1 <= y <= 4:
                    break
            if y == 1:
                self.uitprinten()
                return
            t.at(20, 0, 80).p("JOB NIET OMGEZET (DRUK RETURN) : ")
            t.invoer(None, 4)

    def uitprinten(self):
        """UITPRINTEN TEXT FILE (850)."""
        t = self.t
        f = r"i:\fileprint.TXT"
        while True:
            t.cls()
            t.p("UITPRINTEN MISTER CASH FILE")
            t.at(2, 10)
            f = (t.invoer("GEEF FILENAAM (0=EINDE) : ", 60, f) or "").strip() or f
            if f == "0":
                return
            while True:
                t.at(4, 10)
                s = t.getal("PRINTER = 2 / SCHERM = 1 / EINDE = 0 : ", 2)
                if isinstance(s, (int, float)) and 0 <= s <= 2:
                    break
            if s == 0:
                continue
            keuze = 0
            if s == 2:
                keuze = kies_uitvoer(t, 2, 30)
                if keuze == 0:
                    continue
            try:
                with open(f, "rb") as fh:
                    lijnen = fh.read().decode("latin-1").split("\r\n")
            except OSError:
                t.at(20, 0, 80).p(f"{f} NIET GEVONDEN (DRUK RETURN) : ")
                t.invoer(None, 4)
                continue
            if lijnen and lijnen[-1] == "":
                lijnen.pop()
            w = Druk()
            for lijn in lijnen:
                if s == 2:
                    w.p(lijn)
                else:
                    t.p(lijn, eind="\n")
                    t.invoer("druk return : ", 4)
            if s == 2:
                w.hx("\f")
                lever_af(t, w.wang().rapport("mcfile1", formulier=0, kopies=1), keuze)
            return


def start(t, d):
    Mcfile1(t, d).run()
