"""
BH - KETEN MAANDAFSLUITING (A9=1) EN BTW-PROEFAANGIFTE (A9=2), gestart uit UFAKBOEK ("MAAND AFSLUITEN = 1",
"BTW PROEFAANGIFTE = 2").

Zoals global5 de programma's na elkaar laadt (LOAD T/D52,"..." 30 met COM U(), I(), A9):
  UFAKBOEK -> INKFAKBK -> LEVSTAAT -> SPLGOEDY -> BTWAAN4 [A9=2: einde] -> FINDBK -> KLISTAAT -> KLFICHE.
Elk programma schrijft zijn deel bij in PRINTER.TXT (append-modus) en archiveert enkel zijn eigen deel:
  UITFB\\JJJJ\\UFAKAmmj-ccc.TXT, INKFB\\JJJJ\\IFAKAmmj-ccc.TXT, INKFB\\JJJJ\\AANKOPjj-ccc.TXT,
  BTW\\JJJJ\\AANGIFTE-mmj.TXT (+ BTW\\XML), FINDK\\JJJJ\\FIN-ccccc.TXT; KLFICHE schrijft KLANT\\JJJJ\\FICHEmmj.TXT
  en de detailfiches KLANT\\KLT-kkkkk-cc.TXT.
Op het einde wordt alles samen afgedrukt (A9=2 na BTWAAN4, A9=1 na KLFICHE).
In december (A9=1): de platters worden gekopieerd naar nplplat_historiek\\JJJJ\\Vr afsluiten dec (UFAKBOEK)
en \\Na afsluiten dec (FINDBK), en de leveranciers- en klantenstaat worden ook bewaard als
I:\\platters\\JJJJ\\Leveranciersstaat.txt / Klantenstaat.txt (hier SERVER2012\\nplplatv6\\platters\\JJJJ).
Alles schrijft enkel naar de werkkopie en de SERVER2012-kopie.
"""
import os

from .. import config, platters
from ..gemeen import WangUit, druk_return, lever_af, pus, wnum
from ..platters import schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from . import btwaan4, findbk, inkfakbk, klfiche, klistaat, levstaat, splgoedy, ufakboek
from .uitreks5 import datum_ok

E0 = 40.3399
E1 = 1
P_CEN = "############## ##     -##,###,###.##-"


class Afbreken(Exception):
    """De keten stopt (global5: Q=0: A9=0 en terug naar het menu, of een STOP)."""


def _jjjj(d1):
    jj = d1 % 100
    return f"{2000 + jj if jj < 80 else 1900 + jj:04d}"


def _conv(lst, van, tot, e):
    x = list(lst)
    if e != E1:
        for v in range(van, tot + 1):
            x[v] = wround(x[v] / E0, 2) if e == 0 else wround(x[v] * E0, 0)
    return x


class Keten:
    def __init__(self, t, d1, a9, keuze):
        self.t, self.d1, self.a9, self.keuze = t, int(d1), a9, keuze
        self.delen = []  # bytes, zoals PRINTER.TXT aangroeit

    # --------------------------------------------------------------- hulp
    @property
    def nd(self):
        return _jjjj(self.d1)

    @property
    def m(self):
        return self.d1 // 100 % 100

    @property
    def m1s(self):
        return f"{self.m * 10 + self.d1 % 10:03d}"

    def deel(self, w):
        b = w.tekst().encode("cp1252", "replace") if isinstance(w, WangUit) else \
            w.tekst().encode("latin-1", "replace")
        self.delen.append(b)
        return b

    def archiveer(self, b, *pad):
        p = os.path.join(config.J_MAP, *pad)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b)
        return p

    def i_map_bewaar(self, b, naam):
        """STOCKEREN PRINTER.TXT (LEVSTAAT 6900 / KLISTAAT 5810): enkel in december."""
        if self.a9 != 1 or self.m != 12:
            return
        p = os.path.join(config.SERVER_MAP, "nplplatv6", "platters", self.nd, naam)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(b)

    def kopie_december(self, a09):
        """NEMEN VAN KOPIES BIJ AFSLUITEN MAAND DECEMBER (UFAKBOEK 8260 A09=2, FINDBK 7100 A09=1)."""
        t = self.t
        doel = os.path.join(config.SERVER_MAP, "Boekhouding", "nplplat_historiek", self.nd,
                            "Na afsluiten dec" if a09 == 1 else "Vr afsluiten dec")
        if os.path.isdir(doel) and os.listdir(doel):
            while True:
                t.at(21, 0, 79)
                y = t.invoer(f"KOPIE: \\{os.path.basename(doel)} GEGEVENS WORDEN OVERSCHREVEN (OK=1/NEE=0): ", 2)
                if y in ("0", "1"):
                    break
            if y == "0":
                return False
        try:
            t.at(20, 0, 79).p("KOPIE PLATTERS NAAR " + doel[-58:])
            platters.kopieer_platters(doel, lambda m: t.at(21, 0, 79).p(m))
        except OSError:
            t.at(20, 0, 79)
            t.invoer("FOUT BIJ KOPIEREN PLATTERS (DRUK RETURN): ", 4)
            return False
        return True

    # --------------------------------------------------------------- UFAKBOEK
    def ufakboek(self):
        """UFAKBOEK 1060-2760. Geeft False als er teruggekeerd wordt naar de jobkeuze."""
        t = self.t
        while True:  # 1060 eventueel datum wijzigen
            t.at(21, 0, 80).p(wnum(self.d1))
            d09 = t.getal("  EVENTUEEL DATUM WIJZ(JUISTE MND) : ", 7, leeg=self.d1)
            if not isinstance(d09, (int, float)):
                continue
            d09 = int(d09)
            if d09 == 0:
                return False
            if datum_ok(d09):
                break
        self.d1 = d09
        m = self.m
        if m == 12 and self.a9 == 1:
            if not self.kopie_december(2):
                t.cls()
                t.at(2, 10).p("FOUT Bij KOPIEREN PLATTERS")
                t.at(4, 10).p("Programma kan niet verder uitgevoerd worden")
                t.at(6, 10)
                t.invoer("DRUK RETURN: ", 4)
                raise Afbreken()
        m_ = ufakboek.bestandsnaam(self.d1)
        u = [None] + [float(x) for x in dc("D23", m_)[:28]]
        self.u = u
        f0 = int(u[28] % 10 ** 5)
        c0 = int(u[26])
        if u[26] < 1:
            t.at(20, 0, 79)
            if self.a9 != 1:
                t.invoer(f"MAAND {ufakboek.C1[m - 1]} REEDS AFGESLOTEN (0=EINDE ) : ", 2)
                return self.ufakboek()  # 2500: terug naar de datum
            y = t.getal(f"MAAND {ufakboek.C1[m - 1]} REEDS AFGESLOTEN (0=EINDE  / 1=VERDER AFSLUITEN) : ", 2, leeg=0)
            if y != 1:
                return False
            ufakboek.pdf_facturen(t, f0)
            return True
        if u[27] >= f0:
            druk_return(t, f"NOG GEEN FACTUUR IN DE MAAND {ufakboek.C1[m - 1]}", 20, 0)
            ufakboek.pdf_facturen(t, f0)
            raise Afbreken()
        w = WangUit()
        try:
            fout = ufakboek.boek(w, u, self.d1, lambda u_: schrijf_dc("D23", m_, [float(x) for x in u_[1:29]],
                                                                      "UFAKBOEK " + m_), a9=self.a9)
        except ufakboek.Fout as e:
            fout = str(e)
        if fout:
            druk_return(t, fout, 20, 0)
            ufakboek.pdf_facturen(t, f0)
            raise Afbreken()
        ufakboek.pdf_facturen(t, f0)
        b = self.deel(w)
        self.archiveer(b, "UITFB", self.nd, f"{m_}-{c0:03d}.TXT")
        return True

    # --------------------------------------------------------------- INKFAKBK
    def inkfakbk(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("PRINTEN INKOMEND FACTUURBOEK - ALAIN")
        m_ = inkfakbk.bestandsnaam(self.d1)
        i = [None] + [float(x) for x in dc("D22", m_)[:28]]
        self.i = i
        if i[4] < 0:
            t.at(11, 0, 80)
            if self.a9 != 1:
                t.invoer("MAAND REEDS AFGESLOTEN (0=EINDE ) : ", 2)
                raise Afbreken()
            y = t.getal("MAAND REEDS AFGESLOTEN (0=EINDE  / 1=VERDER AFSLUITEN) : ", 2, leeg=0)
            if y != 1:
                raise Afbreken()
            return
        if i[2] == i[3]:
            t.at(11, 0, 80)
            t.invoer("BLAD WERD AFGESLOTEN MET LAATSTE FACTUUR (DRUK RETURN) : ", 4)
            return
        c0 = int(i[4] % 10 ** 4)
        u = WangUit()
        try:
            fout = inkfakbk.boek(u, i, self.d1, lambda i_: schrijf_dc("D22", m_, [float(x) for x in i_[1:29]],
                                                                      "INKFAKBK " + m_), a9=self.a9)
        except inkfakbk.Fout as e:
            fout = str(e)
        if fout:
            druk_return(t, fout, 20, 0)
            raise Afbreken()
        b = self.deel(u)
        self.archiveer(b, "INKFB", self.nd, f"IFAKA{self.m1s}-{c0:03d}.TXT")

    # --------------------------------------------------------------- LEVSTAAT / KLISTAAT
    def levstaat(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN LEVERANCIERSSTAAT - ALAIN")
        t.at(18, 50).p("LEV : ")
        uit = WangUit()
        levstaat.staat(self.d1, 1, uit, lambda m: druk_return(t, m[:60], 11, 2))
        self.i_map_bewaar(self.deel(uit), "Leveranciersstaat.txt")

    def klistaat(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN KLIENTENSTAAT- ALAIN -")
        t.at(16, 50, 10).p("KLNR: ")
        uit = WangUit()
        klistaat.staat(self.d1, uit, lambda m: druk_return(t, m[:60], 11, 2), lambda i: t.at(16, 55, 10).p(i))
        self.i_map_bewaar(self.deel(uit), "Klantenstaat.txt")

    # --------------------------------------------------------------- SPLGOEDY / BTWAAN4
    def splgoedy(self):
        self.t.cls()
        self.t.at(0, 10).p("UITSPLITSEN GOEDEREN  Y2K - ALAIN - ")
        tekst, melding = splgoedy.uitsplitsen(self.t, self.d1, a9=self.a9, i_ink=self.i)
        self.delen.append(tekst.encode("latin-1", "replace"))
        if melding:
            self.t.at(20, 0, 80)
            self.t.invoer((melding if melding.endswith(": ") else melding + " (DRUK RETURN) : ")[:79], 4)
            raise Afbreken()

    def btwaan4(self):
        self.t.cls()
        tekst, melding = btwaan4.aangifte(self.t, self.d1, self.a9, self.u[1:29], self.i[1:29])
        self.delen.append(tekst.encode("latin-1", "replace"))
        if melding:
            self.t.at(21, 0, 80).p(("STOP: " + melding)[:79])
            self.t.at(22, 0)
            self.t.invoer("DRUK RETURN : ", 4)
            raise Afbreken()

    # --------------------------------------------------------------- FINDBK
    def findbk(self):
        t = self.t
        t.cls()
        t.at(0, 2).p("FINANCIEEL DAGBOEK - ALAIN -")
        d1 = self.d1
        b4s, b4 = ("FINBKA0", 24900) if d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        b = [None] + [float(x) for x in dc("D18", b4s)[:40]]
        if not (int(b[1]) % 100 == d1 % 100 and b[5] > 0):
            druk_return(t, "STOP: fout in jaartal", 20, 0)
            raise Afbreken()
        w = WangUit()
        c0, b1 = 0, [0.0] * 41
        if b[3] - b[4] > 0:
            c0 = int(b[5])
            w_codes = dc("D18", "FINCODE")
            codes = ([x.decode("latin-1") for x in w_codes[:99]], [x.decode("latin-1") for x in w_codes[99:198]])
            findbk.boek(w, b, lambda b_: schrijf_dc("D18", b4s, [float(x) for x in b_[1:41]], "FINDBK " + b4s),
                        findbk.Lijnen(b4), codes, a9=1)
            tot, e2 = findbk.saldi(t, b)
            b1 = [None] + [findbk._conv(x, b[37]) if 6 <= i <= 36 else x for i, x in enumerate(b[1:], 1)]
            if any(abs(tot[n] - (b[k] + b[k + 10] + b[k + 20])) > .1 for n, k in enumerate((12, 14, 15))):
                t.cls()
                t.at(2, 10).p("UITPRINTEN FINANCIEEL DAGBOEK - ALAIN - ")
                t.at(10, 10)
                yv = t.getal("VERSCHIL IN FINANCIEEL DAGBOEK ---- SCHERM =RETURN / 1 =PRINTER : ", 2, "0")
                regels = findbk.verschillen(t, yv == 1, d1, b, b1, tot, e2)
                if yv == 1:
                    for r in regels:
                        w.p(r)
                    w.lf()
                    w.ff()
                else:
                    for n, r in enumerate(regels):
                        t.at(12 + n, 0, 80).p(r[:80])
                    t.at(16, 0, 80)
                    t.invoer("DRUK RETURN : ", 1)
        else:
            t.at(10, 0, 80).p("FIN. DAGBOEK VOLLEDIG UITGESCHREVEN")
        self.centralisatie(w, b, b1)
        bt = self.deel(w)
        self.archiveer(bt, "FINDK", self.nd, f"FIN-{c0:05d}.TXT")
        if self.m == 12:
            self.kopie_december(1)

    def centralisatie(self, w, b, b1):
        """CENTRALISATIE DAGBOEK (2620-2880)."""
        d1 = self.d1
        w.lf()
        w.p("\x0eCENTRALISATIE BOEK - ALAIN ")
        m2 = self.m * 10 + d1 % 10
        u = [None] + [float(x) for x in dc("D23", f"UFAKA{m2:03d}")[:28]]
        i = [None] + [float(x) for x in dc("D22", f"IFAKA{m2:03d}")[:28]]
        u1 = _conv(u, 1, 24, int(u[25]))
        i1 = _conv(i, 5, 28, int(abs(i[4]) / 10 ** 4))
        d2 = int(f"{d1 // 100:04d}{self.nd}")
        volg = d2 % 10 ** 4 * 12 + d2 // 10 ** 4 % 100 - 23910
        w.p("VOLGNUMMER     :" + wnum(volg))
        w.p("DATUM          :" + wnum(d1))
        w.p("MAAND          :" + wnum(m2))
        w.lf()
        w.p("BLZ/NR.FINB:    " + wnum(b[5] - 1) + "/" + wnum(b[4] - 1))
        for k in range(6, 16):
            w.p(pus(P_CEN, "FINBOEK:", k, b1[k] + b1[k + 10] + b1[k + 20]))
        w.lf()
        w.p("BLZ/NR.UITG F  :" + wnum(-u[26] - 1) + "/" + wnum(u[28] % 10 ** 5 - 1))
        w.p(pus(P_CEN, "TOT UITG FAC", ":", u1[1]))
        w.p(pus(P_CEN, "TOT UITG CN", ",", u1[11]))
        w.p(pus(P_CEN, "KAS EXCL.BTW", ":", u1[21] + u1[22] + u1[23] + u1[24]))
        w.lf()
        w.p("BLZ/NR INK F   :" + wnum(int(abs(i[4]) % 10 ** 4) - 1) + "/" + wnum(i[2] - 1))
        w.p(pus(P_CEN, "TOT INK FAC", ":", i1[5]))
        w.p(pus(P_CEN, "TOT INK CN", ":", i1[17]))
        w.ff()

    # --------------------------------------------------------------- KLFICHE
    def klfiche(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("UITPRINTEN KLIENTFICHES - ALAIN")
        melding = klfiche.fiches(t, self.d1)
        if melding:
            t.at(20, 0, 80)
            t.invoer((melding + " (STOP) DRUK RETURN : ")[:79], 4)
            raise Afbreken()

    # --------------------------------------------------------------- verloop
    def run(self):
        """Geeft False als UFAKBOEK terug moet naar de jobkeuze."""
        try:
            if not self.ufakboek():
                return False
            self.inkfakbk()
            self.levstaat()
            self.splgoedy()
            self.btwaan4()
            if self.a9 == 1:
                self.findbk()
                self.klistaat()
                self.klfiche()
        except Afbreken:
            return True
        self.afdrukken()
        return True

    def afdrukken(self):
        b = b"".join(self.delen)
        if not b:
            return
        w = WangUit()
        w.stukken = [b.decode("cp1252", "replace")]
        naam = "maandafsluiting" if self.a9 == 1 else "btw_proefaangifte"
        lever_af(self.t, w.rapport(naam, formulier=0, kopies=1, liggend=True), self.keuze)


def keten(t, d1, a9, keuze):
    return Keten(t, d1, a9, keuze).run()
