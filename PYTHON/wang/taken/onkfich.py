"""
BH 28 - UITPRINTEN ONKOSTENFICHES (ONKFICH, D52, "ONKFICH - ALAIN - D52 - NR 28 -MENU.BH").

Zoals regels 910-1940 (menu, Q=0): eerste en laatste onkostenrekening (1-250, rekening 21000+nr op D19);
voor elke rekening met C(8)<>0 het lopende blad: kop (1960-2100) en vanaf P(2) de onkostenlijnen
(D18, sector 23000+INT(S0/5)) langs de ketting F(8) tot F(8)=F(7). Na 50 lijnen een nieuw blad; is
het saldo dan 0, dan begint het lopende blad voortaan daar (C(1) = bladnr, P(2) = volgende lijn) en
wordt het afgesloten deel bewaard. Op het einde C(8)=0 en het laatste deel bewaard als
J:\\ONKST\\<jaar>\\ONK-nnnnn-cc.TXT (in de SERVER2012-kopie). Een lijn die niet bij de rekening hoort of
een saldo dat niet klopt, stopt de hele afdruk (zoals 1370-1420 en 1860-1880).
De rekening wordt NIET in de platter maar in de werkkopie (overlay D19) aangepast; de wijzigingslijst
op D16 (CHANGE) en het bezet zetten worden niet nagebootst.
"""
import os

from .. import config
from ..gemeen import WangUit, druk_return, kies_uitvoer, lever_af, pu, pus, tab, wnum
from ..prijzen import wround
from ..relaties import onklijn, relatie, schrijf_relatie

E0 = 40.3399
P1_ = "€ -###,###.##"
P6_ = ("  ##,##,## !  ######! ##### !-###,###.##!-###,###.##! -###,###.##!  ##,##,## ! # !-#,###,###.##"
       "!##################")
A8 = "-" * 64
A9 = "*" * 64


class Fiche:
    """De afdruk (alles) en het deel dat bij de volgende archivering bewaard wordt (PRINTER.TXT)."""

    def __init__(self, alles, r, jaar):
        self.alles, self.r, self.jaar = alles, r, jaar
        self.deel = WangUit()
        self.c0 = r["C"][1]

    def p(self, s=""):
        self.alles.p(s)
        self.deel.p(s)

    def lf(self):
        self.alles.lf()
        self.deel.lf()

    def ff(self):
        self.alles.ff()
        self.deel.ff()

    def archiveer(self):
        """ARCHIVEREN PRINT-FILE (5580): J:\\ONKST\\<jaar>\\ONK-nnnnn-cc.TXT -> SERVER2012-kopie."""
        self.deel.bewaar(os.path.join(config.J_MAP, "ONKST", self.jaar,
                                      f"ONK-{int(self.r['K']):5d}-{int(self.c0):02d}.TXT"))
        self.deel = WangUit()
        self.c0 = self.c0 + 1 if self.c0 < 99 else 1


def kop(f, d1, c, s1):
    """UITPRINTEN HOOFDING (1960)."""
    r = f.r
    n = r["N"]
    p = r["P"]
    f.p("\x0eONKOSTENFICHE - ALAIN - " + wnum(d1) + "  Blz.: " + wnum(c) + "           " + wnum(r["K"]))
    f.lf()
    f.p(tab(tab("Naam :" + n[1], 42) + "BTW nr  : " + wnum(r["S"][1]), 75)
        + "%NAF BTW - %NAF GOED - % DOORREK. :" + wnum(p[9] / 100) + "-" + wnum(p[10] / 100) + "-" + wnum(p[8]))
    f.p(tab(tab("Adres: " + n[2], 42) + "Aftr goed vor jr:" + pu(P1_, s1[3]), 75) + "Cum Aftr goed  :" + pu(P1_, s1[4]))
    stad = r["N_ruw"][3][:29].decode("latin-1").replace("\xa0", "_").rstrip()
    f.p(tab(tab("Stad : " + stad, 42) + "Adr opst: " + n[4], 75) + "Cum N Aftr goed:" + pu(P1_, s1[5]))
    f.p(tab("", 75) + "Saldo  :" + pu(P1_, s1[6]))
    f.p(A9 + A9)  # 2060: IF B66=0 THEN PRINT HEX(0A): PRINT A9$;A9$ (de 2de PRINT loopt altijd)
    f.p(pu(P6_, "Dat nota ", "onknr", "Doknr", "€     Goed ", "€ N Aftr Goed", "€   Saldo ", " Bet dat ", "C",
           "€  Tot Saldo", "Nota's"))
    f.p(A8 + A8)


def fiche(f, d1):
    """Regels 1170-1920 voor één onkostenrekening. Geeft een foutmelding (de afdruk stopt dan) of None."""
    r = f.r
    k = int(r["K"])
    if r["C"][1] == 0:
        r["C"][1] = 1
    c = f.c0 = r["C"][1]
    s = list(r["S"])
    if r["T2"][2] == 1:  # EURO KOMMA
        for u in range(3, 7):
            s[u] = s[u] / 100
    s1 = list(s)
    if r["T2"][2] != 1:  # BFR -> EURO
        for u in range(3, 7):
            s1[u] = wround(s1[u] / E0, 2)
    saldo = 0.0
    kop(f, d1, c, s1)
    l9 = 0
    if r["P"][2]:
        s0 = r["P"][2]
        while True:
            fl = onklijn(s0)
            if fl is None or fl[7] != k:
                nr = fl[1] if fl else s0
                f.ff()
                schrijf_relatie(r, f"ONKFICH {k}")
                return f"ONKOSTLN:{wnum(nr)} BEHOORT NIET TOT ONK REK:{wnum(k)} (DRUK RETURN) : "
            fl1 = list(fl)
            if fl[9] % 10 == 1:  # EURO KOMMA
                for u in (4, 6, 10, 11):
                    fl1[u] = fl[u] / 100
            else:  # BFR -> EURO
                for u in (4, 6, 10):
                    fl1[u] = wround(fl[u] / E0, 2)
            b1 = fl[9] % 10 ** 4 // 100
            saldo += fl1[6]
            f.p(pus(P6_, fl[2], fl[1], fl[3] or fl[1], fl1[4], fl1[10], fl1[6], fl[5], b1, wround(saldo, 2)))
            if fl[8] == fl[7]:
                break
            l9 += 1
            if l9 >= 50:
                f.ff()
                c = c + 1 if c < 99 else 1
                if abs(saldo) >= 0.005:
                    pass
                else:
                    r["C"][1] = c
                    r["P"][2] = fl[8]
                    f.archiveer()
                kop(f, d1, c, s1)
                l9 = 0
            s0 = fl[8]
    f.ff()
    f.archiveer()
    if abs(saldo - s1[6]) >= .04:
        schrijf_relatie(r, f"ONKFICH {k}")
        return "SALDO ONJUIST !!! (DRUK RETURN) : "
    r["C"][8] = 0
    schrijf_relatie(r, f"ONKFICH {k} C(8)=0")
    return None


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    jaar = d.datum.strftime("%Y")
    while True:
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN ONKOSTENFICHE'S - ALAIN-")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        k1, k2 = 1, 250
        while True:
            t.at(20, 10, 60).p(wnum(k1).strip().ljust(14), wnum(k2).strip())
            t.at(21, 0, 80)
            k1 = t.getal("EERSTE EN LAATSTE ONKOSTREK.NR (EINDE=0/ANDERE PRINTER=-1) : ", 4)
            if k1 in (0, "ESC"):
                return
            if isinstance(k1, (int, float)) and k1 < 0:
                break
            if not isinstance(k1, (int, float)) or not 1 <= k1 <= 250:
                k1, k2 = 1, 250
                continue
            while True:
                t.at(21, 68, 12)
                k2 = t.getal(None, 4)
                if isinstance(k2, (int, float)) and (k2 <= 0 or k1 <= k2 <= 250):
                    break
            if k2 <= 0:
                k1, k2 = 1, 250
                continue
            break
        if isinstance(k1, (int, float)) and k1 < 0:
            continue
        alles = WangUit()
        for i in range(int(k1), int(k2) + 1):
            t.at(12, 10, 30).p(i)
            r = relatie(21000 + i)
            if r is None or r["C"][8] == 0:
                continue
            melding = fiche(Fiche(alles, r, jaar), d1)
            if melding:
                t.at(20, 0, 80)
                druk_return(t, melding.replace(" (DRUK RETURN) : ", "")[:60], 20, 0)
                break
        lever_af(t, alles.rapport("onkfich", formulier=0, kopies=1, liggend=True), keuze)
        return
