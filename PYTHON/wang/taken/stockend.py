r"""
AL 19 - AFSLUITEN STOCKGEGEVENS (STOCKEND, D52, "PRINTEN & AFSLUITEN JAAR VAN STOCKLIJST - 'STOCKEND'").

Zoals global5 (job 1, lijsten per groep, extra korte versie, file printer):
  1 afsluitjaar JJJJ (hoogstens 1 jaar van de menudatum), nakijken van I:\platters\JJJJ (hier
    SERVER2012\nplplatv6\platters\JJJJ) en de bestanden Stocklijsten-3112JJ.TXT en Omzet stock VJ-JJ.TXT;
  2 de stocklijsten van de eerste tot de laatste gevraagde lijst (standaard 0016 tot de laatste lijst), met
    de totalen per lijst; wijkt de reële stock af van het lijsthoofd, dan wordt S4(2)/S4(8)/S4(14) aangepast;
  3 bewaard als Stocklijsten-3112JJ.TXT en gemaild naar adcom@dhollander.be (standaard mailprogramma);
  4 de omzetlijst (zoals OMZWINS0) als "Omzet stock VJ-JJ.TXT";
  5 kopie van de platters naar nplplat_historiek\JJJJ\Vr afsluiten stock;
  6 na bevestiging het overboeken van de omzet: lopend jaar -> vorig jaar, lopend jaar = 0
    (lijsthoofd S4(3/5/9/11/15/17), artikels S6(3/9/15)).
Alles wat geschreven wordt gaat naar de werkkopie (lijsten) of de SERVER2012-kopie (bestanden).
"""
import os

from .. import config, mail
from ..gemeen import pu, pus, wnum
from ..platters import kopieer_platters
from ..prijzen import wround
from .omzwins0 import Omzwins0
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E2 = 2
E5 = 1
EUR = "€"
PS = EUR + " LSTPRS"
L01 = "*" * 255
L02 = "-" * 255
MAIL_AAN = "adcom@dhollander.be"
P08 = ("##!#########################!#######################################################!#.###!##,###.##!-####!####!"
       "######!##,##,##!#####!####!-####!-####!##,##,##!#####!")
P28 = ("##!####################!####################!#######################################################!#.###!"
       "##,###.##!-####!####!######!##,##,##!#####!####!-####!-####!##,##,##!#####!")
P028 = ("##!#########################!#######################################################!##,###.##!-####!####!"
        "######!##,##,##!#####!####!-####!-####!##,##,##!#####!")
P07 = ("##!####################!##################################################!##,###.##!###!-####!####!####!"
       "##,##,##!####!######!-####!-####!####!##,##,##!###.##!")
P06 = ("##!####################!##################################################!##,###.##!###!-####!####!####!"
       "##,##,##!######!####!-####!-####!######!##,##,##!")
P4 = "################ " + EUR + "  -###,###.##  ################ " + EUR + "  -###,###.##"
P5 = ("## O : " + EUR + " -###,###.##  -###,###.##  -###,###.##   W : " + EUR + " -###,###.##  -###,###.##  "
      "-###,###.##")


def i_map(nd):
    return os.path.join(config.SERVER_MAP, "nplplatv6", "platters", nd)


def historiek(nd, *rest):
    return os.path.join(config.SERVER_MAP, "Boekhouding", "nplplat_historiek", nd, *rest)


def _soort(l7, l8, h1):
    """Welke lijst: toeslag, siemens, beide, depagas, dholl (met de lengte van de scheidingslijnen)."""
    if l7 == 0 and l8 == 0:
        return ("depagas", 159) if h1 in (1, 2) else ("dholl", 154)
    if l7 == 1 and l8 == 1:
        return "beide", 166
    if l8 == 1:
        return "siemens", 160
    return "toeslag", 180


KOP = {
    "toeslag": (P28, ("NR", "TYPE", "TYPE LEV", "OMSCHRIJVING                                   cd toesl", "Toesl%", PS,
                      "MAG1", "MIN1", "IN B", "BEST D", "B CD", "TB", "OMZ1", "OMG1", "LL LEV D", "GRP")),
    "siemens": (P028, ("NR", "TYPE              cd Siem", "OMSCHRIJVING", PS, "MAG1", "MIN1", "IN B", "BEST D", "B CD",
                       "TB", "OMZ1", "OMG1", "LL LEV D", "GRP")),
    "beide": (P08, ("NR", "TYPE              cd Siem", "OMSCHRIJVING                                   cd toesl",
                    "Toesl%", PS, "MAG1", "MIN1", "IN B", "BEST D", "B CD", "TB", "OMZ1", "OMG1", "LL LEV D", "GRP")),
    "depagas": (P07, ("NR", "TYPE", "OMSCHRIJVING", PS, "RCD", "MAG1", "MIN1", "IN BEST", "BEST D", "B CD", "TB ",
                      "OMZ1", "OMG1", "MAG", "LL LEV D", "PL PRS")),
    "dholl": (P06, ("NR", "TYPE", "OMSCHRIJVING", PS, "RCD", "MAG1", "MIN1", "IN BEST", "BEST D", "B CD", "TB ",
                    "OMZ1", "OMG1", "MAG", "LL LEV D")),
}


class Stockend:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))

    def vraag01(self, tekst, rij=20):
        t = self.t
        while True:
            t.at(rij, 0, 79)
            y = t.invoer(tekst, 2).strip()
            if y in ("0", "1"):
                return y

    def run(self):
        t = self.t
        while True:  # 1130
            t.cls()
            t.at(0, 2).p("PRINTEN STOCKL VR INVENTARIS-LIJST STOCKOMZET-KOPIE DATA-OVERBOEKEN OMZETTEN")
            t.at(6, 10).p("1 = JOB UITVOEREN")
            t.at(8, 10).p("0 = EINDE :")
            t.at(8, 50)
            a = t.getal("WELKE JOB : ", 3, leeg=1)
            if not isinstance(a, (int, float)):
                continue
            if a == 0:
                return
            if a != 1:
                continue
            while True:  # 1250
                t.at(10, 10)
                d09 = t.getal("AFSLUITJAAR (JJJJ) : ", 5)
                if not isinstance(d09, (int, float)):
                    continue
                d09 = int(d09)
                if abs(d09 - (2000 + self.d1 % 100)) > 1:
                    continue
                self.nd, self.vd = f"{d09:04d}", f"{d09 - 1:04d}"
                if self.afsluitjaar():
                    break
            if self.reeks() and self.uitvoeren():
                return

    # ---------------------------------------------------------------- 9280
    def afsluitjaar(self):
        """NAKIJKEN AFSLUITJAAR: False = opnieuw het jaar vragen."""
        self.sw4 = 0
        map_ = i_map(self.nd)
        self.fl2 = os.path.join(map_, f"Stocklijsten-3112{self.nd[2:]}.TXT")
        self.fl6 = os.path.join(map_, f"Omzet stock {self.vd}-{self.nd}.TXT")
        if os.path.isdir(map_):
            if self.vraag01("MAP AFSLUITJAAR:" + self.nd + " BESTAAT REEDS (OK=1/NEE=0): ") == "0":
                return False
            self.sw4 = 1
            for pad, naam in ((self.fl2, "STOCKLIJSTEN"), (self.fl6, "OMZETLIJST")):
                if os.path.exists(pad):
                    if self.vraag01("FILE " + naam + ": AFSLUITJAAR BESTAAT REEDS (WISSEN=1/NEE=0): ") == "0":
                        return False
                    os.remove(pad)
        self.t.at(20, 0, 79)
        return True

    # ---------------------------------------------------------------- 1510
    def reeks(self):
        t = self.t
        namen = self.d.lijstnamen()
        self.namen = namen
        n1 = "0016"
        n2 = namen[namen.index("9999") - 1] if "9999" in namen and namen.index("9999") > 0 else n1
        t.at(14, 10).p("EERSTE EN LAATSTE LIJSTR : ")
        while True:  # 1570
            t.at(14, 40, 10)
            v = t.invoer(None, 4, n1).strip() or n1
            if v in (".", "0"):
                return False
            if v not in namen:
                t.at(20, 10).p("LIJST  " + v + "  NIET IN GEBRUIK ")
                continue
            n1 = v
            while True:  # 1610
                t.at(14, 50)
                v = t.invoer(None, 4, n2).strip() or n2
                if v in (".", "0"):
                    break
                if v < n1:
                    continue
                if v not in namen:
                    t.at(20, 10).p("LIJST  " + v + "  NIET IN GEBRUIK ")
                    continue
                self.n1, self.n2 = n1, v
                return True

    # ---------------------------------------------------------------- 1670
    def uitvoeren(self):
        t = self.t
        w = Druk()
        t.at(18, 10).p("LIJST : ")
        self.s0 = 0
        for naam in self.namen:
            if naam == "." or naam < self.n1 or naam > self.n2:
                continue
            t.at(18, 20).p(naam)
            lijst = self.d.lijst(naam)
            if lijst is None:
                w.p("FOUT  0  VOORGEVALLEN BIJ OPENEN LIJSTNR : ", naam)
                continue
            self.stocklijst(w, lijst)
        os.makedirs(os.path.dirname(self.fl2), exist_ok=True)
        _bewaar(w, self.fl2)
        try:
            mail.verstuur(MAIL_AAN, "Stock-info", "", [self.fl2], tonen=False, t=self.t)
        except Exception as e:  # noqa: BLE001  (het bestand is bewaard, enkel de mail niet)
            t.at(19, 0, 79).p(f"MAIL: {e}"[:79])
            t.at(20, 0, 79)
            t.invoer("Fout bij versturen e-mail (DRUK RETURN): ", 2)
            t.at(19, 0, 79)
        o = Omzwins0(t, self.d)
        _bewaar(o.lijst(stockend=(self.s0, 2)), self.fl6)
        if not self.kopie():
            return True
        if self.vraag01("VANAF NU WORDEN STOCKGEGEVENS AANGEPAST (JA=1/NEE=0): ") == "1":
            self.overboeken()
        return True

    def stocklijst(self, w, lijst):
        """1810-3390: één stocklijst (A=1, extra korte versie)."""
        h = lijst.hoofd
        s5 = h["S5"]
        e3 = int(s5[2] // 10 ** 5)
        l7, l8 = int(s5[2] // 10 ** 4 % 10), int(s5[2] // 10 ** 3 % 10)
        h1 = int(h["C5"][1] % 10)
        soort, lengte = _soort(l7, l8, h1)
        s4 = [None] + [x * 10 / 100 if e3 == 1 else x * 10 for x in h["S4"][:18]]
        h4 = list(s4)
        if e3 != E1:
            h4 = [None] + [_conv(x, e3) for x in h4[1:]]
        c1 = [None] + [x / 10 ** 5 for x in h["C4"][:8]]
        w.hx("\x0e")
        w.t("  STOCKLIJST OPGEMAAKT OP ")
        w.p(pu("##,##,##", self.d1))
        w.hx("\n")
        w.p("  LIJSTNR:", h["A4"], "  ", h["B4"])
        w.hx("\n")
        w.t("\x1b!\x01")
        self.s0 = 0
        img, kop = KOP[soort]
        w.p(pus(img, *kop))
        w.p(L01[:lengte])
        T = [0.0, 0.0, 0.0]
        a1 = 0
        for j in range(1, 45):
            a = lijst.artikels[j]
            if a is None or a["A6"] == ".":
                continue
            p6 = [None] + [x / 100 if e3 == 1 else x for x in a["P6"][:6]]
            p2 = list(p6)
            if e3 != E1:
                for v in (1, 2, 3):
                    p2[v] = _conv(p2[v], e3)
            s6 = [None] + list(a["S6"][:18])
            s7 = [None] + list(a["S7"][:6])
            c7 = [None] + list(a["C7"][:7])
            h7 = c7[3] or 1
            h8 = c7[2]
            u1 = c7[1]
            h4a = c7[7] % 100
            b = 0
            j4, j3 = s6[1], s6[2]
            if j4 + s7[1] < j3:
                b = j3 + abs(j4) - s7[1] if j4 < 0 else j3 - j4 - s7[1]
                if b < s6[18]:
                    b = s6[18]
            b1 = _veld(a["B6"], 55)
            if c7[5] % 10 == 1:
                b1 = b1[:49] + "E" + b1[50:]
            if h7 != 1:
                b1 = b1[:50] + "(" + f"{int(h7) % 1000:03d}" + ")"
            a1s = _veld(a["A6"], 25)
            if h8 != 0:
                if h8 == 1:
                    a1s = a1s[:20] + "(" + a1s[21:24] + ")"
                a1s = a1s[:21] + f"{int(h8) % 1000:03d}" + a1s[24:]
            c = [None] + [x / 10 ** 5 for x in a["C6"][:8]]
            p = p2[5] if p2[5] != 0 else wround(p2[1] * c[7], E2)
            f = j4 + s6[6]
            T[0] += wround(f * p, E2)
            T[1] += wround(s6[7] * p, E2)
            T[2] += wround(s6[13] * p, E2)
            h6 = a["H6"][:4]
            toesl = self.d.toeslag[int(h7) - 1] if 1 <= h7 <= 55 else 0
            if soort == "toeslag":
                rij = pus(P28, h4a, a1s, a["A7"], b1, toesl, p2[1], s6[1], s6[2], s7[1], s7[2], s7[3], b, s6[3],
                          s6[4], s7[5], h6)
            elif soort == "siemens":
                rij = pus(P028, h4a, a1s, b1, p2[1], s6[1], s6[2], s7[1], s7[2], s7[3], b, s6[3], s6[4], s7[5], h6)
            elif soort == "beide":
                rij = pus(P08, h4a, a1s, b1, toesl, p2[1], s6[1], s6[2], s7[1], s7[2], s7[3], b, s6[3], s6[4],
                          s7[5], h6)
            elif soort == "depagas":
                rij = pus(P07, h4a, a1s, b1, p2[1], u1, s6[1], s6[2], s7[1], s7[2], s7[3], b, s6[3], s6[4], s6[5],
                          s7[5], p2[3])
            else:
                rij = pus(P06, h4a, a1s, b1, p2[1], u1, s6[1], s6[2], s7[1], s7[2], s7[3], b, s6[3], s6[4], s6[5],
                          s7[5])
            w.p(rij)
            a1 += 1
            if a1 % 5 == 0:
                w.p(L02[:lengte])
                a1 = 0
        if a1 != 0:
            w.p(L01[:lengte])
        w.hx("\n")
        w.p(pu(P5, "LJ", h4[3], h4[9], h4[15], h4[5], h4[11], h4[17]))
        w.p(pu(P5, "VJ", h4[4], h4[10], h4[16], h4[6], h4[12], h4[18]))
        w.t("K:", wnum(c1[7])).komma().t("E:", wnum(c1[8])).komma().t("TELDATUM : ", wnum(s5[1]), "          ")
        w.p("GOEDERENCODE:", wnum(h["C5"][0]))
        w.t("CODEN:", wnum(c1[1]))
        for k in range(2, 7):
            w.komma().t(wnum(c1[k]))
        w.komma().p("LIJSTCD:", wnum(s5[0]))
        for k, (tt, hh) in enumerate(((T[0], h4[2]), (T[1], h4[8]), (T[2], h4[14])), 1):
            if abs(hh - tt) >= E5:
                sp = "  " if k < 3 else " "
                w.p(f"HUIDIG{sp}TOTAAL STOCK {k} : ", wnum(tt), " ,VERSCHILT VAN TOTAAL BIJ LIJSTHOOFD : ", wnum(hh))
                self.s0 = 1
        w.p(pu(P4, "TOTAAL STOCK 1 : ", T[0], "  MAX STOCK 1 :", h4[1]))
        w.p(pu(P4, "TOTAAL STOCK 2 :", T[1], "  MAX STOCK 2 :", h4[7]))
        w.p(pu(P4, "TOTAAL STOCK 3 : ", T[2], "  MAX STOCK 3 :", h4[13]))
        w.hx("\x1b!\x00")
        w.hx("\x0c")
        if self.s0:
            for k, idx in enumerate((1, 7, 13)):
                v = T[k]
                if e3 != E1:
                    v = wround(v * E0, 0) if e3 == 0 else wround(v / E0, 2)
                lijst.hoofd["S4"][idx] = int(wround(v * 100 / 10, 0)) if e3 == 1 else int(wround(v / 10, 0))
            self.d.bewaar_lijst(lijst, "STOCKEND totaal reële stock")

    # ---------------------------------------------------------------- 8290
    def kopie(self):
        t = self.t
        fl3 = historiek(self.nd)
        if os.path.isdir(fl3):
            if self.vraag01("MAP KOPIE PLATTERS AFSLUITJAAR:" + self.nd + " BESTAAT REEDS (OK=1/NEE=0): ") == "0":
                return False
        doel = historiek(self.nd, "Vr afsluiten stock")
        if os.path.isdir(doel):
            if self.vraag01("KOPIE GEGEVENS WORDEN OVERSCHREVEN (OK=1/NEE=0): ", 21) == "0":
                return False
        try:
            kopieer_platters(doel, lambda m: t.at(21, 0, 79).p(m))
        except OSError:
            t.at(20, 0, 79)
            t.invoer("FOUT BIJ KOPIEREN PLATTERS FILE (DRUK RETURN): ", 2)
            return False
        return True

    # ---------------------------------------------------------------- 8510
    def overboeken(self):
        t = self.t
        t.cls()
        for naam in self.d.lijstnamen():
            t.at(10, 10, 69).p("LIJST : " + naam + " WORDT AFGEWERKT")
            if naam == "9999":
                break
            lijst = self.d.lijst(naam)
            if lijst is None:
                continue
            s4 = lijst.hoofd["S4"]
            for lj, vj in ((3, 4), (5, 6), (9, 10), (11, 12), (15, 16), (17, 18)):
                s4[vj - 1] = s4[lj - 1]
                s4[lj - 1] = 0
            for a in lijst.artikels[1:45]:
                if a is None:
                    continue
                s6 = a["S6"]
                for lj, vj in ((3, 4), (9, 10), (15, 16)):
                    s6[vj - 1] = s6[lj - 1]
                    s6[lj - 1] = 0
            self.d.bewaar_lijst(lijst, "STOCKEND overboeken omzet")


def _conv(v, e):
    return wround(v / E0, 2) if e == 0 else wround(v * E0, 0)


def _veld(s, n):
    return (s or "")[:n].ljust(n)


def _bewaar(druk, pad):
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    with open(pad, "wb") as f:
        f.write(druk.tekst().replace("_", "\xa0").encode("cp1252", "replace"))  # Wang-underscore = HEX(A0)


def start(t, d):
    Stockend(t, d).run()
