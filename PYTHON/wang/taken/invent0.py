r"""
AL 12 - INVENTARIS (INVENT0, D52, "OPMAKEN INVENTARIS - ALAIN").

Zoals global5:
  job 2 = huidige inventaris (stocklijsten van nu), job 1 = boekjaar inventaris op 3112JJ, gelezen uit de kopie
  nplplat_historiek\JJJJ\Vr afsluiten stock (STOCKEND); een datum met ".1" (bv. 311225.1) vraagt eerst het
  vooropgestelde totaal en maakt een prognose met de coëfficiënt I0 (standaard 1.45).
Per artikel met voorraad > 0: weg als er geen omzet lopend en vorig jaar is, als het de code onverkoopbaar (9)
heeft, als de laatste aankoop 0 is of meer dan 5 jaar oud (JR - JJ, enkel 2 cijfers); de lijsten vanaf 6800 voor
de helft (enkel de oneven plaatsen in LIJSTEN); het aantal wordt verminderd: > 20 / (2.5 x I0), > 10 / (2 x I0),
> 5 / (1.144 x I0), > 3 / (1.134 x I0) (afgerond). Prijs zoals ONVERKB. Daarna manueel aanvullen.
Job 1 bewaart de lijst als I:\platters\JJJJ\Inventaris<JJJJ>- .txt (hier SERVER2012\nplplatv6\platters\JJJJ).
"""
import os

from .. import config
from ..data import _artikel, _hoofd, is_leeg
from ..gemeen import kies_uitvoer, lever_af, pu, wnum
from ..prijzen import wround
from ..wangbestand import Platter, tekst
from .onverkb import _datum_ok
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E2 = 2
E_S = "EURO"
E9 = 120000
P2 = "   #### !################!##############################!-###,###.##!##,###,###.##!"
P3 = "##,###,###.## €"
L01 = "*" * 104


def historiek(nd, *rest):
    return os.path.join(config.SERVER_MAP, "Boekhouding", "nplplat_historiek", nd, *rest)


def i_map(nd):
    return os.path.join(config.SERVER_MAP, "nplplatv6", "platters", nd)


class KopieStock:
    """De stocklijsten uit een kopie van stock.bs2 (D75 = copyINV-JJJJ\\stock.bs2), alleen lezen."""

    def __init__(self, pad):
        self.platter = Platter(pad)
        cat = self.platter.catalogus()
        self.cat = cat
        velden, _ = self.platter.record(cat["LIJSTEN"][0])
        self.namen = [n if n.strip() and n[0] not in ".ÿ" else "." for n in (tekst(v) for v in velden)][:1000]

    def lijst(self, naam):
        if naam not in self.cat:
            return None
        b = self.cat[naam][0]
        arts = [None]
        for j in range(1, 45):
            a = _artikel(self.platter.velden(b + j))
            arts.append(None if is_leeg(a) else a)
        return _L(_hoofd(self.platter.velden(b)), arts)


class _L:
    def __init__(self, hoofd, artikels):
        self.hoofd, self.artikels = hoofd, artikels


class _Huidig:
    def __init__(self, d):
        self.d = d
        self.namen = d.lijstnamen()

    def lijst(self, naam):
        return self.d.lijst_alleen_lezen(naam)


def _prijs(a, e3, toeslag):
    """1890-1930: P0 = ROUND(P*C*T(H7),2) (0 = niet opnemen)."""
    p6 = [x / 100 for x in a["P6"]] if e3 == 1 else list(a["P6"])
    p = p6[4] if p6[4] != 0 else p6[0]
    if e3 != E1:
        p = wround(p / E0, 2) if e3 == 0 else wround(p * E0, 0)
    c = 1 if p6[4] != 0 else a["C6"][6] / 10 ** 5
    h7 = a["C7"][2] or 1
    return wround(p * c * toeslag[int(h7) - 1], E2)


def _aantal(s, i0):
    if s > 20:
        return int(s / (2.5 * i0) + .5)
    if s > 10:
        return int(s / (2 * i0) + .5)
    if s > 5:
        return int(s / (1.144 * i0) + .5)
    if s > 3:
        return int(s / (1.134 * i0) + .5)
    return s


class Invent0:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        self.i0 = 1.45
        self.bron = None

    def run(self):
        t = self.t
        while True:  # 900
            t.cls()
            t.at(0, 20).p("UITPRINTEN VAN DE INVENTARIS - ALAIN")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            while True:  # 950
                t.at(5, 10).p("2 = HUIDIGE INVENTARIS")
                t.at(6, 10).p("1 = BOEKJAAR INVENTARIS")
                t.at(7, 10).p("0 = EINDE")
                t.at(9, 10)
                jb0 = t.getal("WELKE JOB (-1=ANDERE PRINTER): ", 3)
                if not isinstance(jb0, (int, float)):
                    continue
                if jb0 == 0:
                    return
                if jb0 < 0:
                    break
                if jb0 not in (1, 2):
                    continue
                r = self.job(int(jb0), keuze)
                if r == "einde":
                    return
            # -1: andere printer

    def job(self, jb0, keuze):
        t = self.t
        while True:  # 1010
            d2 = self.d1 if jb0 == 2 else 3112 * 100 + self.d1 % 100
            t.at(16, 10, 69).p(wnum(d2))
            t.at(16, 32)
            v = t.invoer("DATUM (" + ("DDMMJJ" if jb0 == 2 else "3112JJ") + "): ", 9, str(d2)).strip() or str(d2)
            try:
                d2f = float(v)
            except ValueError:
                continue
            if d2f == 0:
                return None
            sw2 = 1 if round(d2f % 1, 6) == .1 else 0
            d2 = int(d2f)
            if jb0 == 2:
                if not _datum_ok(d2):
                    continue
            else:
                if d2 // 100 != 3112:
                    continue
                if abs(d2 % 100 - self.d1 % 100) > 1:
                    t.at(18, 10)
                    t.invoer("JAARTAL VERSCHILT MEER DAN 1 JAAR TOV VAN MENUDATUM (DRUK RETURN): ", 2)
                    t.at(18, 10, 69)
                    continue
            break
        self.jr = d2 % 100
        self.nd = f"{2000 + self.jr if self.jr < 80 else 1900 + self.jr:04d}"
        if jb0 == 1:
            if self.bron is None:
                pad = historiek(self.nd, "Vr afsluiten stock", "stock.bs2")
                if not os.path.isdir(historiek(self.nd)):
                    t.at(20, 0, 79)
                    t.invoer("MAP KOPIE PLATTERS AFSLUITJAAR:" + self.nd + " BESTAAT NIET (DRUK RETURN): ", 2)
                    return None
                if not os.path.exists(pad):
                    t.at(21, 0, 79)
                    t.invoer("MAP: \\Vr afsluiten stock.txt NIET AANWEZIG (DRUK RETTURN): ", 2)
                    return None
                self.bron = KopieStock(pad)
            bron = self.bron
        else:
            bron = _Huidig(self.d)
        self.t7 = 0
        while sw2:  # 1240
            t.at(18, 10)
            t7 = t.getal("TOT INV : ", 12)
            if not isinstance(t7, (int, float)):
                continue
            self.t7 = t7
            if not self.prognose(bron):
                return None
            sw2 = 0
        g1, g2 = "0040", "9999"
        while True:  # 1270
            t.at(18, 10).p("Geef ondergrens en bovengrens lijsten (EINDE = 0) : ")
            g1 = t.invoer(None, 4, g1).strip() or g1
            if g1 == "0":
                return "einde"
            t.at(18, 70)
            v = t.invoer(None, 4, g2).strip() or g2
            if v in (".", "0"):
                continue
            g2 = v
            break
        w = self.lijst(bron, d2, g1, g2)
        if w is None:
            return "einde"
        if jb0 == 2:
            lever_af(t, w.wang().rapport("invent0", formulier=0, kopies=1, liggend=False), keuze)
            return "einde"
        t.cls()
        t.at(10, 0).p("INVENTARIS bestand wordt opgeslagen in map I:\\platters\\" + self.nd)
        t.at(12, 0)
        fl0 = t.invoer("GEEF FILE NAAM: ", 60, "Inventaris" + self.nd + "- .txt") or ("Inventaris" + self.nd + "- .txt")
        try:
            map_ = i_map(self.nd)
            os.makedirs(map_, exist_ok=True)
            with open(os.path.join(map_, fl0), "wb") as f:
                f.write(w.tekst().replace("_", "\xa0").encode("cp1252", "replace"))  # Wang-underscore = HEX(A0)
        except OSError:
            t.at(20, 0, 79)
            t.invoer("FOUT BIJ KOPIEREN PRINTER.TXT FILE (DRUK RETURN): ", 2)
        while True:  # 2440
            t.at(14, 0)
            sw0 = t.getal("INVENTARIS PRINTEN=1 / NEE=0: ", 3)
            if isinstance(sw0, (int, float)):
                break
        if sw0 != 0:
            lever_af(t, w.wang().rapport("invent0", formulier=0, kopies=1, liggend=False), keuze)
        return "einde"

    # ---------------------------------------------------------------- 1300-2350
    def lijst(self, bron, d2, g1, g2):
        t, w = self.t, Druk()
        toeslag = self.d.toeslag
        namen = bron.namen
        bl0 = 50
        st = {"z0": 0, "l0": 1, "t1": 0.0, "t2": 0.0}

        def hoofding(naam):
            w.t("INVENTARIS OPGEMAAKT OP", wnum(d2)).komma().t(" " * 16).t(naam).komma()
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

        def regel(*v):
            w.p(pu(P2, *v))
            st["l0"] += 1
            if st["l0"] >= bl0:
                st["z0"] += 1
                st["t2"] += st["t1"]
                w.hx("\n")
                if not afsluit():
                    return False
                hoofding(st["naam"])
            return True

        st["naam"] = namen[0]
        hoofding(namen[0])
        st["z0"], st["l0"] = 1, 1
        st["t1"] = st["t2"] = 0.0
        for i, naam in enumerate(namen, 1):
            if naam == "9999":
                break
            if naam < g1 or naam > g2:
                continue
            if naam >= "6800" and (i - 1) % 2 != 0:
                continue
            st["naam"] = naam
            t.at(20, 10, 69).p("LIJST : " + naam + " WORDT AFGEWERKT", wnum(st["t2"] + st["t1"]))
            lijst = bron.lijst(naam)
            if lijst is None:
                t.at(21, 0)
                t.invoer("LIJST:" + naam + " niet gevonden (DRUK RETURN): ", 2)
                continue
            e3 = int(lijst.hoofd["S5"][2] // 10 ** 5)
            for j in range(1, 45):
                a = lijst.artikels[j]
                if a is None or a["A6"] == ".":
                    continue
                s6, s7, c7 = a["S6"], a["S7"], a["C7"]
                if s6[0] <= 0:
                    continue
                if s6[2] == 0 and s6[3] == 0:
                    continue
                if c7[4] % 10 == 9:
                    continue
                bj = s7[4] % 100
                if bj == 0 or self.jr - bj > 5:
                    continue
                aant = s6[0]
                if aant > 3:
                    aant = _aantal(aant, self.i0)
                    if aant <= 0:
                        continue
                p0 = _prijs(a, e3, toeslag)
                if p0 == 0:
                    continue
                st["t1"] += aant * p0
                if not regel(aant, a["A6"], a["B6"], p0, aant * p0):
                    return None
        # 2110 manueel aanvullen
        while True:
            t.cls()
            t.at(0, 0).p("TOT INVENTARIS: " + wnum(st["t2"] + st["t1"]))
            if self.t7:
                t.at(0, 32).p("VERSCHIL" + wnum(round(self.t7 - st["t2"] - st["t1"], 6)))
            t.at(3, 0)
            h0 = t.getal("AANT(0=EINDE) : ", 7)
            if not isinstance(h0, (int, float)):
                continue
            if h0 == 0:
                break
            t.at(4, 0)
            x1 = t.invoer("TYPE : ", 20)
            if x1.strip() == "0":
                continue
            t.at(5, 0)
            x2 = t.invoer("OMSCHR(<50 LETT) : ", 50)
            if x2.strip() == "0":
                continue
            t.at(6, 0)
            x3 = t.getal("EENH PR (" + E_S + ") : ", 12)
            if not isinstance(x3, (int, float)) or x3 == 0:
                continue
            p0 = h0 * x3
            st["t1"] += p0
            if not regel(h0, x1, x2, x3, p0):
                return None
        st["t2"] += st["t1"]
        w.hx("\n")
        if not afsluit():
            return None
        return w

    # ---------------------------------------------------------------- 6460 INVENTARIS PROGNOSE
    def prognose(self, bron):
        t = self.t
        sw3 = 0
        toeslag = self.d.toeslag
        while True:  # 6510
            t.cls()
            t.p("Prognose")
            at = [0] * 7
            tt = [0.0] * 7
            for i, naam in enumerate(bron.namen, 1):
                if naam == "9999":
                    break
                if naam < "0040" or naam > "9999":
                    continue
                lijst = bron.lijst(naam)
                if lijst is None:
                    t.invoer("LIJST:" + naam + " niet gevonden (DRUK RETURN): ", 2)
                    continue
                e3 = int(lijst.hoofd["S5"][2] // 10 ** 5)
                for j in range(1, 45):
                    a = lijst.artikels[j]
                    if a is None or a["A6"] == ".":
                        continue
                    s6, s7, c7 = a["S6"], a["S7"], a["C7"]
                    s = s6[0]
                    if s <= 0:
                        continue
                    p0 = _prijs(a, e3, toeslag)
                    if p0 == 0:
                        continue
                    tt[1] += s * p0
                    at[1] += 1
                    if c7[4] % 10 == 9:
                        continue
                    tt[2] += s * p0
                    at[2] += 1
                    bj = s7[4] % 100
                    if bj == 0 or self.jr - bj > 5:
                        continue
                    tt[3] += s * p0
                    at[3] += 1
                    if s6[2] == 0 and s6[3] == 0:
                        continue
                    tt[4] += s * p0
                    at[4] += 1
                    if naam >= "6800" and (i - 1) % 2 != 0:
                        continue
                    tt[5] += s * p0
                    at[5] += 1
                    if sw3 != 1 and s >= 50:
                        t.at(18, 0, 160).p("ARTIKEL: " + a["A6"] + "(" + a["B6"][:20] + ")" + " STOCK: " + wnum(s))
                        t.at(19, 0)
                        if t.invoer("1=NIET MEER STOPPEN / VERDER=RETURN : ", 2).strip() == "1":
                            sw3 = 1
                    if s > 3:
                        s = _aantal(s, self.i0)
                        if s <= 0:
                            continue
                    tt[6] += s * p0
                    at[6] += 1
            t.cls()
            t.at(0, 0).p("VOOROPGESTELD : " + pu(P3, self.t7))
            teksten = ["TOT (T1)                        : ", "T2: T1 - MET CD ONVERKOOPBAAR   : ",
                       "T3: T2 - AANKOOPDATUM>5J        : ", "T4: T3 - GEEN OMZET VOR&HUID JR : ",
                       "T5: T4 - HELFT DEPAGAS ONDERD   : ", "T6: T5 - MET COEFFICIENT        : "]
            for k in range(1, 7):
                t.at(k + 1, 0).p(wnum(at[k]))
                t.at(k + 1, 10).p(teksten[k - 1] + pu(P3, tt[k]))
            vs0 = self.t7 - tt[6]
            opnieuw = False
            if abs(vs0) > 5000:
                while True:  # 7300
                    t.at(9, 0).p("HUIDIGE COEF.: " + wnum(self.i0))
                    if tt[5]:
                        i01 = wround(self.i0 * tt[6] / tt[5], 2) if vs0 > 0 else wround(self.i0 / (tt[6] / tt[5]), 2)
                    else:
                        i01 = self.i0
                    t.at(10, 0).p("Voorgestelde coef.:" + wnum(i01))
                    t.at(11, 0)
                    i02 = t.getal("NIEUWE BEREKENING UITVOEREN = RETURN / GEEF COEF (HUIDIGE COEF OK=0) :", 8,
                                  leeg=i01)
                    if not isinstance(i02, (int, float)):
                        continue
                    if i02 != 0:
                        self.i0 = i02
                        sw3 = 1
                        opnieuw = True
                        break
                    if self.ok():
                        return True
            else:
                while True:
                    if self.ok():
                        return True
                    # NEE -> 7300
                    t.at(9, 0).p("HUIDIGE COEF.: " + wnum(self.i0))
                    t.at(11, 0)
                    i02 = t.getal("NIEUWE BEREKENING UITVOEREN = RETURN / GEEF COEF (HUIDIGE COEF OK=0) :", 8,
                                  leeg=self.i0)
                    if isinstance(i02, (int, float)) and i02 != 0:
                        self.i0 = i02
                        sw3 = 1
                        opnieuw = True
                        break
            if not opnieuw:
                return True

    def ok(self):
        t = self.t
        while True:  # 7360
            t.at(20, 10)
            r0 = t.getal("INVENTARIS OK (JA=1 / NEE=0): ", 3)
            if r0 in (0, 1):
                return r0 == 1


def start(t, d):
    Invent0(t, d).run()
