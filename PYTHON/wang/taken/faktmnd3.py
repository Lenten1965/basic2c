r"""
BH 33 - MAANDELIJKSE (TERUGKERENDE) FACTUREN (FAKTMND3, D52, "- ALAIN - 'FAKTMND3' - D52 - NR. 33").

Zoals global5 (Y0=1: enkel de maandelijkse facturen; het deel "DOORREKENEN KOSTEN" is in global5 niet
bereikbaar): het menu FACTUREN MAKEN = 1 / GEGEVENS INBR = 2 / GEGEVENS PRINTEN = 3.
  * Gegevens: FAKGEGE (euro) en FAKGEG0 (BEF) op D19, 56 lijnen klant, aantal, prijs, btw-code,
    goederencode, laatste maand (mmjjjj), frequentie, laatste factuurnr, "volgende lijn zelfde factuur", tekst.
  * Facturen maken (S00=1 nieuwe structuur D23, E1=1 euro, FR0=1, PN5=5 formulier 5, D=7 = per factuur een
    tekstbestand UFCnnnnn.TXT): factuurdatum = de datum van het menu (D1), aanrekendatum (mmjjjj),
    uitgaand factuurboek UFAKAmmj, STAT, FACMAIL, financieel dagboek; per vervallen lijn kan aantal, tekst,
    prijs en btw-code gewijzigd worden; per lijn de factuurstatistiek (D24/D25, CHANGE 60) en FAKGEG
    bijwerken; bij de laatste lijn van een factuur de totalen, de overschrijving en het boeken (vorige
    factuur FU1(6), nieuwe factuur D23, klant S/P/C, FACMAIL, dagboeklijn 61, U(28) + 1).
Het factuurbestand gaat naar UITGFACT in de SERVER2012-kopie (in global5 J:\UITGFACT, nooit naar J:) en wordt
op het einde met WANGprint /f=5 als PDF afgedrukt (behalve bij klanten met "enkel per e-mail").
Afwijkingen zoals bij KLIFAK5: het bezet zetten (klant, STAT, FACMAIL, dagboek) wordt niet nagebootst en
"ANDERE PRINTER=-1" vraagt enkel opnieuw (facturen gaan naar de vaste factuurprinter).
"""
from ..gemeen import cnv, druk_return, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .klifak5 import Fdruk, Klifak5, _b2e, _bron_waarden, _e2b, _frac, _s, _v, letters
from .uitreks5 import Druk, datum_ok

E_S = "EURO"
ST01 = ST02 = 2000
TB3 = 7
M9_S = [None, "JAN", "FEBR", "MRT", "APR", "MEI", "JUNI", "JULI", "AUG", "SEPT", "OKT", "NOV", "DEC"]

I2280 = ("##  ######  ####.## #######.##  ######  ######  ######  ######  ######  ######  "
         "##############################")
I3630 = "                #=#####     #=#####     #=#####             #######################"
I3640 = "            -###,###.##-###,###.##-###,###.##-#,###,###.##"
I3660 = "-###,###.##"
I6050 = "                  ## maand #########"
I6070 = ("          ####.## ##############################                                    "
         "#######.##   #######.##   #")
I6090 = ("                 ##############################                                     "
         "#######.##   #######.##   #")
I9300 = "              #############################################"
E2_S = "€-#,###,###.##"


def letters_mnd(t_):
    """GETAL IN CIJFERS OMZETTEN IN LETTERS (8700): zoals KLIFAK5 maar zonder "MIN" (in FAKTMND3 geeft een
    negatief bedrag vanaf -1 een fout in global5; hier de tekst van het absolute bedrag)."""
    s = letters(abs(t_))
    return s


class Faktmnd3(Klifak5):
    prog = "FAKTMND3"
    reclame_kol = 0

    def __init__(self, t, d1, d=None):
        super().__init__(t, d1, d)
        v = _bron_waarden("FAKTMND3", "0440")
        self.nb, self.ib, self.bb = v.get("NB$", ""), v.get("IB$", ""), v.get("BB$", "")
        self.g_buf = "*" * 20
        self.y7 = 0

    # ------------------------------------------------------------------ vaste gegevens
    def lees_vast(self):
        super().lees_vast()
        try:
            pr = dc("D11", "PRINTERS")
            self.p09 = [None] + [_s(x, 30) for x in pr[:20]]
        except (KeyError, IndexError):
            self.p09 = [None] + [""] * 20
        self.lees_fakgeg()

    def lees_fakgeg(self):
        p = open_platter("D19")
        b, _ = p.catalogus()["FAKGEGE"]
        w, _ = p.waarden(b)
        w = list(w)

        def kol(i):
            return [None] + [float(x) for x in w[i * 56:(i + 1) * 56]]
        self.k0, self.a0, self.p1, self.b0, self.g0 = kol(0), kol(1), kol(2), kol(3), kol(4)
        self.m0, self.fr, self.l0, self.v0 = kol(5), kol(6), kol(7), kol(8)
        self.t1 = [None] + [_s(x, 30) for x in w[9 * 56:10 * 56]]

    def fakgeg_bewaar(self, reden):
        """WEGSCHR FAKGEG0-FILE (7120): FAKGEGE en FAKGEG0 (prijzen in BEF)."""
        def rec(p1):
            v = []
            for a in (self.k0, self.a0, p1, self.b0, self.g0, self.m0, self.fr, self.l0, self.v0):
                v += [float(x) for x in a[1:57]]
            return v + [x.encode("latin-1", "replace") for x in self.t1[1:57]]
        schrijf_dc("D19", "FAKGEGE", rec(self.p1), f"FAKTMND3 FAKGEGE {reden}")
        p9 = [None] + [float(_e2b(x)) for x in self.p1[1:57]]
        schrijf_dc("D19", "FAKGEG0", rec(p9), f"FAKTMND3 FAKGEG0 {reden}")

    def datum_d2(self):
        """DATUM CONVERSIE (11020): D2 = ddmmjjjj, B9 = btw-periode."""
        d1 = self.d1
        f2 = d1 // 100 * 10 ** 4 + (2000 if d1 % 100 < 80 else 1900) + d1 % 100
        self.d2y = f2
        d8 = f2 % 10 ** 4 * 100 + d1 // 100 % 100
        self.b9 = 2 if d8 < 199601 else 1
        self.d2 = d1  # datum van factuur en dagboek (KLIFAK5-naam)

    def vraag_datum(self):
        """490: DATUM (ddmmjj) wanneer D1 = 0."""
        t = self.t
        while True:
            t.cls()
            t.at(10, 10)
            d09 = t.getal("DATUM (ddmmjj) : ", 7)
            if not isinstance(d09, (int, float)):
                continue
            if d09 == 0 or not datum_ok(int(d09)):
                continue
            self.d1 = int(d09)
            return

    # ------------------------------------------------------------------ menu
    def run(self, d):
        t = self.t
        if self.d1 == 0:
            self.vraag_datum()
        self.datum_d2()
        self.lees_vast()
        while True:
            self.h = {}
            t.cls()
            t.at(0, 20).p("MAANDELIJKS TERUGKERENDE FACTUREN - ALAIN - Y2K - EUROPESE OVERSCHR.")
            t.at(2, 0).p("FACTUREN MAKEN   = 1")
            t.at(3, 0).p("GEGEVENS INBR    = 2")
            t.at(4, 0).p("GEGEVENS PRINTEN = 3")
            t.at(6, 0).p("EINDE            = RET")
            while True:
                t.at(6, 50)
                j0 = t.getal("WELKE JOB : ", 3, leeg=0)
                if isinstance(j0, (int, float)):
                    break
            if j0 == 0:
                return
            if j0 > 3:
                continue
            j0 = int(j0)
            if j0 == 1:
                self.facturen()
            elif j0 == 3:
                self.printen()
            else:  # 2 (ON J0 met een negatief getal valt door naar 1200)
                self.inbrengen()

    # ------------------------------------------------------------------ job 2: inbrengen
    def masker_lijn(self):
        t = self.t
        t.cls()
        t.at(0, 0).p("MAAND GEG VR LIJNNR : ")
        rijen = ["KLIENTNR VOOR FACT (0=LIJNGEG WISSEN)", "AANTAL TE FACTUREREN", "PRIJS PER STUK/FORFAIT",
                 "BTW CODE", "GOEDERENCD", "MND+JR LAATSTE FACT(bv1084)", "FREKW FACT(1=ALLE MND)",
                 "LAATSTE FACT NR", "AANT VOLG LN ZELFDE FACT", "TEKST"]
        for r, tekst in enumerate(rijen, 2):
            t.at(r, 0).p(tekst)
            t.at(r, 38).p(":")

    def toon_lijn(self, i):
        t = self.t
        t.at(0, 22).p(wnum(i))
        t.at(2, 40).p(wnum(self.k0[i]))
        t.at(3, 40).p(wnum(self.a0[i]))
        t.at(4, 24).p("(" + E_S + ") ")
        t.at(4, 40).p(wnum(self.p1[i]))
        t.at(5, 40).p(wnum(self.b0[i]))
        t.at(6, 40).p(wnum(self.g0[i]))
        t.at(7, 40).p(wnum(self.m0[i]))
        t.at(8, 40).p(wnum(self.fr[i]))
        t.at(9, 40).p(wnum(self.l0[i]))
        t.at(10, 40).p(wnum(self.v0[i]))
        t.at(11, 40).p(_v(self.t1[i]))

    def lees_getal(self, r, k, oud, lengte=10, prompt="", wis=0):
        t = self.t
        while True:
            t.at(r, k, wis)
            v = t.getal(prompt, lengte, leeg=oud)
            if isinstance(v, (int, float)):
                return float(v)

    def inbrengen(self):
        """INBRENGEN NIEUWE GEG MND (1200)."""
        t = self.t
        scherm = True
        while True:  # 1220
            if scherm:
                t.cls()
                t.at(0, 20).p("INBRENGEN / WIJZIGEN MND GEGEVENS")
            scherm = True
            t.at(2, 0).p("ALLE BEDRAGEN IN " + E_S)
            t.at(5, 0).p("NIEUWE GEGEVENS INBRENGEN = RET")
            t.at(6, 0).p("LIJN WIJZIGEN             = LIJNNR INBR")
            t.at(8, 0).p("EINDE                     = 0")
            i = 1
            while True:
                t.at(10, 0)
                j8 = t.getal("WELKE JOB : ", 4, leeg=-1)
                if isinstance(j8, (int, float)):
                    break
            if j8 == 0:
                return
            if j8 > 56:
                scherm = False
                continue
            if j8 < 0:
                while self.k0[i] != 0:
                    i += 1
                    if i > 56:
                        break
                if i > 56:
                    t.pl("")
                    t.p("FILE VOLZET")
                    scherm = False
                    continue
            else:
                i = int(j8)
            self.lijn_wijzigen(i)

    def lijn_wijzigen(self, i):
        """1350-1720."""
        t = self.t
        self.masker_lijn()
        self.toon_lijn(i)
        self.k0[i] = self.lees_getal(2, 55, self.k0[i])
        if self.k0[i] == 0:
            self.a0[i] = self.p1[i] = self.b0[i] = self.g0[i] = self.m0[i] = 0.0
            self.fr[i] = self.l0[i] = self.v0[i] = 0.0
            self.t1[i] = _s(".", 30)
            self.fakgeg_bewaar(f"lijn {i} gewist")
            return
        r = 3
        while True:
            if r == 3:
                self.a0[i] = self.lees_getal(3, 55, self.a0[i])
                r = 4
            if r == 4:
                self.p1[i] = self.lees_getal(4, 55, self.p1[i])
                if self.p1[i] < 0:
                    continue
                r = 5
            if r == 5:
                self.b0[i] = self.lees_getal(5, 55, self.b0[i])
                if self.b0[i] < 1 or self.b0[i] > 7:
                    continue
                r = 6
            if r == 6:
                self.g0[i] = self.lees_getal(6, 55, self.g0[i])
                if self.g0[i] < 1 or self.g0[i] > 98:
                    continue
                r = 7
            if r == 7:
                self.m0[i] = self.lees_getal(7, 55, self.m0[i])
                self.fr[i] = self.lees_getal(8, 55, self.fr[i])
                if self.fr[i] < 1 or self.fr[i] > 12:
                    r = 5
                    continue
                r = 9
            if r == 9:
                self.l0[i] = self.lees_getal(9, 55, self.l0[i])
                self.v0[i] = self.lees_getal(10, 55, self.v0[i])
                if self.v0[i] < 0 or self.v0[i] > 10:
                    continue
                break
        t.at(11, 40)
        self.t1[i] = _s(t.invoer("", 30, self.t1[i].rstrip()), 30)
        for j in range(1, 57):
            if self.v0[j] == 0:
                continue
            if j < 56 and self.k0[j] == self.k0[j + 1] and self.fr[j] == self.fr[j + 1]:
                continue
            t.cls()
            v = "KLNR OF FREQ VERSCHILT IN LIJNEN:" + wnum(j)
            t.pl(v.ljust((len(v) // 16 + 1) * 16) + wnum(j + 1))
            t.p("DEZE LIJNEN EERST VERBETEREN - NOTEER LIJNEN - (CONTINUE)")
            t.invoer("", 1)
        self.fakgeg_bewaar(f"lijn {i}")

    # ------------------------------------------------------------------ job 3: printen
    def printen(self):
        """UITPRINTEN GEGEVENS MND (2040)."""
        t = self.t
        t.cls()
        t.at(0, 0).p("PRINTEN GEGEVENS MAANDELIJKSE FACTUREN")
        while True:
            t.at(2, 30).p("PRINTER : " + _v(self.p09[8]) + "- /A4- ")
            while True:
                t.at(10, 10, 69)
                y2 = t.getal("GEG PRINTEN=RETURN / EINDE=0 / ANDERE PRINTER=-1 : ", 3, leeg=2)
                if isinstance(y2, (int, float)):
                    break
            if y2 == 0:
                return
            if y2 > 0:
                break
        self.lees_fakgeg()
        d = Druk()
        d.t("GEGEVENS TERUGKERENDE FACTUREN - ALAIN - OP:", wnum(self.d1)).komma()
        d.p("FILE : FILEGEGE --- BEDRAGEN IN EURO.")
        d.hx("\n\n")
        d.p(pu(I2280, "NR", "KLNR", "AANT", "PRIJS", "BTW CD", "GOEDCD", "LA MND", "FREQ", "LA FNR", "VOLGLN",
               "TEKST"))
        for i in range(1, 57):
            d.p(pu(I2280, i, self.k0[i], self.a0[i], self.p1[i], self.b0[i], self.g0[i], self.m0[i], self.fr[i],
                   self.l0[i], self.v0[i], self.t1[i]))
        d.hx("\f")
        lever_af(t, d.wang().rapport("faktmnd3_gegevens", formulier=0, kopies=1), 4)

    # ------------------------------------------------------------------ job 1: facturen maken
    def fout_boek(self):
        """FOUT OPVANG (7830)."""
        t = self.t
        if self.f0 >= self.f9 and self.f9 != 0:
            t.getal("PLAATS UTG FACT VOLZET - EERST SCHRAPPEN ( DRUK RETURN) : ", 2, leeg=0)
        else:
            t.getal("MAAND GESLOTEN OF NIET GEOPEND - ( DRUK RETURN) : ", 2, leeg=0)
        t.pl("")
        return 0

    def voorbereiden(self):
        """4550-5220. False = terug naar het menu."""
        t = self.t
        d4 = self.d1 // 100 % 100 * 10 ** 4 + self.d2y % 10 ** 4
        while True:
            d09 = d4
            while True:
                t.at(17, 10, 69).p(pu("######", d09))
                v = t.getal(" AANREKEN DATUM (MMJJJJ) : ? ", 7, leeg=d09)
                if isinstance(v, (int, float)):
                    break
            d09 = int(v)
            if d09 == 0:
                return False
            if datum_ok(10 ** 4 + d09 // 10 ** 4 % 100 * 100 + d09 % 100):
                break
        self.d4 = d09
        self.m4 = d09 // 10 ** 4
        self.d5 = d09 % 10 ** 4 * 12 + self.m4
        m, j = self.d1 // 100 % 100, self.d1 % 10
        self.m_s = f"UFAKA{m * 10 + j:03d}"
        try:
            self.u = [float(x) for x in dc("D23", self.m_s)[:28]]
        except KeyError:
            self.u = [0.0] * 28
        u28 = int(self.u[27])
        self.f0, self.f9 = u28 % 10 ** 5, u28 // 10 ** 5
        if not (self.f0 < self.f9 and self.f0 != 0 and self.u[25] > 0):
            self.fout_boek()
            return False
        st = dc("D19", "STAT")
        self.a = [None] + [float(x) for x in st[:55]]
        self.a_s = list(st[55:110])
        if not self.a[6] < self.a[7] - 10:
            t.p("ZONE TEKST STATISTIEK FACTUUR VOL")
            t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
            self.a[6] = self.a[5]
            self.stat_bewaar()
        if not self.a[2] < self.a[3] - 10:
            t.p("ZONE CIJFER STATISTIEK FACTUUR VOL")
            t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
            self.a[2] = self.a[1]
            self.stat_bewaar()
        self.fe = [float(x) for x in dc("D18", "FACMAIL")[:2000]]
        if self.fe[1] >= 900:
            t.p("TE VEEL GEG IN 'FACMAIL' BESTAND")
            return False
        self.b_naam, self.b4 = ("FINBKA0", 24900) if self.d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.z = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        if not (int(self.z[1]) % 100 == self.d1 % 100 and self.z[5] > 0):
            t.at(21, 0, 79)
            t.invoer("FOUT IN JAARTAL FACTUUR DATUM (DRUK RETURN) : ", 1)
            self.vraag_datum()
            self.datum_d2()
            return False
        return True

    def klant_mnd(self, k0):
        """OPHALEN KLANTGEG (3980) + OPHALEN EXTRA INFO KLANT (4190)."""
        self.L = int(k0) + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.kw = list(w)
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.N[3] = self.N[3][:29] + " "
        try:
            x, _ = open_platter("D29").waarden(self.L)
            self.em0 = _s(x[10], 39)
            self.s01 = [None] + unpack(bytes(x[11]), 9, True)[:2]
        except (ValueError, IndexError, TypeError, FileNotFoundError):
            self.em0, self.s01 = " " * 39, [None, 0, 0]
        self.h0 = int(self.K)
        self.h5, self.h6 = _frac(self.K, 1), _frac(self.K, 2)
        self.s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.p = [None] + unpack(bytes(w[6]), 6)[:10]
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        self.e4 = int(unpack(bytes(w[8])[45:48], 2)[1])
        if self.e4 == 1:
            for u in range(3, 7):
                self.s[u] = self.s[u] / 100
        self.c0 = self.c1 = self.c2 = self.c3 = self.c4 = self.c5 = self.c6 = self.c7 = 0
        self.f3 = self.f4 = self.f5 = 0
        self.h8 = int(self.cc[7]) // 10
        snr = 0 if self.s[1] == 97 else int(self.cc[6]) // 10 * 10 ** 9 + self.s[1]
        self.s_ = "BE"
        if snr != 0:
            self.s_ += cnv(snr, "#,###,###,###")

    def masker_klant(self):
        """MASKER KLANT GEGEVENS (6370) + display (5400-5430)."""
        t = self.t
        t.cls()
        t.at(0, 50).p("BTW NR.     :")
        t.at(1, 50).p("OMZ LOP. JR :")
        t.at(2, 50).p("OMZ VOR. JR :")
        t.at(3, 50).p("SALDO       :")
        t.at(5, 0).p("LAATSTE FACTUUR (MMJJJJ) :")
        t.at(5, 40).p("FREKW OM DE ")
        t.at(5, 55).p("MND")
        t.at(6, 0).p("LAATSTE FACT NR          :")
        t.at(6, 40).p("NADIEN NOG EEN LIJN : ")
        t.at(8, 0).p("FACTUURLIJN GEG")
        t.at(9, 0, 79).p("Aant")
        t.at(9, 10).p("Tekst")
        t.at(9, 50).p("Prijs")
        t.at(9, 60).p("BTWcd")
        t.at(9, 66).p("LNNR")
        t.at(0, 0).p(wnum(self.K))
        t.at(0, 16).p(_v(self.N[1]))
        t.at(0, 64).p(_v(self.s_))
        for r, n, s in ((1, 2, 4), (2, 3, 3), (3, 4, 6)):
            t.at(r, 16).p(_v(self.N[n]))
            t.at(r, 64).p(pu(E2_S, self.s[s]))

    def toon_factlijn(self, i):
        t = self.t
        t.at(5, 27).p(wnum(self.m0[i]))
        t.at(5, 52).p(wnum(self.fr[i]))
        t.at(6, 27).p(wnum(self.l0[i]))
        t.at(6, 62).p("NEE" if self.v0[i] == 0 else "JA")
        if self.fr[i] == 12:
            m0_s = "LOP JAAR"
        else:
            m0_s = ".     " + (M9_S[self.m4] if 1 <= self.m4 <= 12 else "")
            if self.fr[i] != 1:
                m0_s = "vanaf" + m0_s[5:]
        self.m0_s = m0_s.ljust(10)[:10]

    def lijn_keuze(self, i):
        """5520-5760: 0 = geen lijn, 5 = factureren."""
        t = self.t
        while True:
            t.at(10, 0, 75).p(wnum(self.a0[i]))
            t.at(10, 10).p(_v(self.t1[i]))
            t.at(10, 50).p(wnum(self.p1[i]))
            t.at(10, 60).p(wnum(self.b0[i]))
            t.at(10, 66).p(wnum(i))
            for r, tekst in ((12, "GEEN LIJN     = 0"), (13, "AANT WIJZ     = 1"), (14, "TEKST WIJZ    = 2"),
                             (15, "PRIJS WIJZ    = 3"), (16, "BTW WIJZ      = 4"), (17, "RET           = OK")):
                t.at(r, 10).p(tekst)
            while True:
                t.at(17, 40, 35)
                j7 = t.getal("GEKOZEN JOB : ", 3, leeg=5)
                if isinstance(j7, (int, float)) and 0 <= j7 <= 5:
                    break
            if j7 in (0, 5):
                return int(j7)
            if j7 == 1:
                self.a0[i] = self.lees_getal(19, 10, self.a0[i], prompt="NIEUW AANTAL? ", wis=65)
            elif j7 == 2:
                t.at(19, 10, 65)
                self.t1[i] = _s(t.invoer("NIEUWE TEKST? ", 30, self.t1[i].rstrip()), 30)
            elif j7 == 3:
                self.p1[i] = self.lees_getal(19, 10, self.p1[i], prompt="NIEUWE PRIJS " + E_S + " : ", wis=65)
            elif j7 == 4:
                self.b0[i] = self.lees_getal(19, 10, self.b0[i], prompt="NIEUWE BTW? ", wis=65)

    def ogm(self):
        """VORMEN OGM NR (2480)."""
        g0 = self.f0 * 10 ** 5 + self.h0
        g1 = g0 % 97
        if g1 == 0:
            g1 = 97
        g0 = g1 + g0 * 100
        g = cnv(g0, "###,####,#####")
        b = list(self.g_buf)
        b[3:17] = list(g)
        b[6] = b[11] = "/"
        self.g_buf = "".join(b)
        self.g_s = _v(self.g_buf)
        self.g3 = self.a[2]

    def open_fact_mnd(self):
        """OPENEN TXT FILE (12890) + VFU (8030) + PRINTEN FACTUUR HOOFDING - MODEL 1 (2790)."""
        self.dr = dr = Fdruk()
        dr.t("\x1bCH")
        dr.t("\x1bB")
        dr.t("\x07\x12(.24678A\x00")
        self.ogm()
        d = dr.sel()
        d.t("\x0b")
        d.tab(15).t("FACTUUR NR :")
        d.p(pu("######", self.f0))
        d.hx("\n")
        d.tab(48).p("Klientnr:", wnum(self.K))
        d.tab(15).p(pu("##,##,##", self.d1))
        d.tab(48).p("M. " + self.N[1][:27])
        d.tab(15).t(_v(self.s_)).tab(48).p(self.N[2][:22], " ", self.N[2][22:30])
        d.hx("\n")
        d.tab(48).p(_v(self.N[3]))
        d.hx("\n")
        d.t("\x0b")
        d.t("\x1b!\x04")
        d.hx("\n")

    def lijn_druk_mnd(self, i):
        """5900-6140: factuurlijn, statistiek, btw-codes, FAKGEG."""
        d = self.dr.sel()
        a0, c0, g8, o_s = self.a0[i], int(self.b0[i]), int(self.g0[i]), self.t1[i]
        d.p(pu(I6050, self.fr[i], self.m0_s))
        if self.g9 == 0:
            self.g9 = g8
        if a0 == 0:
            g = self.p1[i]
            d.p(pu(I6090, o_s, self.p1[i], g, c0))
        else:
            g = wround(a0 * self.p1[i], 2)
            d.p(pu(I6070, a0, o_s, self.p1[i], g, c0))
        self.stat_mnd(g, g8, o_s, a0, c0)
        self.dr.sel().hx("\n")
        if not self.btw_code(c0, g):
            return False
        self.m0[i] = float(self.d4 % 10 ** 4 + self.m4 * 10 ** 4)
        self.l0[i] = float(self.f0)
        self.fakgeg_bewaar(f"fact {self.f0} lijn {i}")
        return True

    def btw_code(self, c0, g):
        """CONTROLE OP BTW CD (2990)."""
        if self.c3 == 0:
            self.c3, self.f3 = c0, self.f3 + g
        elif self.c3 == c0:
            self.f3 += g
        elif self.c4 == 0:
            self.c4, self.f4 = c0, self.f4 + g
        elif self.c4 == c0:
            self.f4 += g
        elif self.c7 == 0:
            self.c7, self.f5 = c0, self.f5 + g
        elif self.c7 == c0:
            self.f5 += g
        else:
            druk_return(self.t, "MEER DAN 3 BTW CODEN")
            return False
        self.f3, self.f4, self.f5 = (round(x, 10) for x in (self.f3, self.f4, self.f5))
        return True

    def stat_mnd(self, g, g8, o_s, a0, c0):
        """STATISTIEK FACTUUR (8210)."""
        t = self.t
        sec, sl = int(self.a[2]) // 14 + ST01, int(self.a[2]) % 14
        w, _ = open_platter("D24").waarden(sec)
        w = list(w)
        p0 = [g8 * 10 ** 5 + self.f0, round(g * 100), self.a[6], 0]
        w[sl] = pack(p0, 8)
        schrijf_da("D24", sec, w, f"FAKTMND3 stat fact {self.f0}")
        self.ch(60, sec, "stat0")
        sec, sl = int(self.a[6]) // 5 + ST02, int(self.a[6]) % 5
        w, _ = open_platter("D25").waarden(sec)
        w = list(w)
        w[sl] = _s(o_s, 36).encode("latin-1", "replace")
        p2 = [None] + unpack(bytes(w[5 + sl]), 8)[:3]
        p2[1], p2[2] = self.f0, 0
        a0 = min(a0, 9999)
        p2[3] = a0 * 10 ** 4 + c0
        w[5 + sl] = pack(p2[1:4], 8)
        schrijf_da("D25", sec, w, f"FAKTMND3 stat tekst fact {self.f0}")
        self.ch(60, sec, "stat1")
        self.a[2] += 1
        if not self.a[2] < self.a[3]:
            t.p("ZONE CIJFER STATISTIEK FACTUUR VOL")
            t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
            self.a[2] = self.a[1]
        self.a[6] += 1
        if not self.a[6] < self.a[7]:
            t.p("ZONE TEKST STATISTIEK FACTUUR VOL")
            t.input("STAT OPNIEUW STARTEN (DRUK RET) : ")
            self.a[6] = self.a[5]
        self.stat_bewaar()

    def afsluiten_fact(self):
        """AFSLUITEN FACTUUR (3100)."""
        r, b9 = self.b9t, self.b9
        self.c1 = self.c3 if self.c3 != 0 else 9
        self.c2 = self.c4 if self.c4 != 0 else 9
        self.c8 = self.c7 if self.c7 != 0 else 9
        self.c5 = self.c6 = self.c9 = 9

        def pct(c):
            return cnv(r[(b9 - 1) * 10 + c] * 100, "##.#") + "%"
        c3_s, c4_s, c5_s = pct(self.c1), pct(self.c2), pct(self.c8)
        self.t1_ = t1 = round(self.f3 + self.f4 + self.f5, 10)
        self.b3_ = b3 = wround(self.f3 * r[(b9 - 1) * 10 + self.c1], 2)
        self.b4_ = b4 = wround(self.f4 * r[(b9 - 1) * 10 + self.c2], 2)
        self.b5_ = b5 = wround(self.f5 * r[(b9 - 1) * 10 + self.c8], 2)
        self.b0_ = b0 = round(b3 + b4 + b5, 10)
        self.tt = tt = round(t1 + b0, 10)
        self.b7 = 0
        d = self.dr.sel()
        if self.y9 != 0:
            d.t("\n\n\n\x1b!\x50")
            if self.y7 != 1 and self.h5 == 2:
                i = 7 if self.h6 > 2 else 3
            else:
                i = 5 if self.h6 > 2 else 1
            d.p(pu(I9300, self.t9[i]))
            d.t(pu(I9300, self.t9[i + 1]))
            d.hx("\x1b!\x00")
        d.t("\x1b!\x04")
        if self.h8 == 1:
            d.t("\n")
            d.tab(10).p("Deugdlijk en onvergolden verklaard voor de som van : ")
            d.tab(10).p(letters_mnd(tt))
        elif self.h8 == 2:
            d.hx("\n")
            d.tab(TB3).p("CODE 8:VRIJ VAN BTW ART. 39 OF 42 PAR. 1,2 W. B.T.W.")
        d.t("\x1b!\x00")
        d.t("\x0b")
        d.p(pu(I3630, self.c3, c3_s, self.c4, c4_s, self.c7, c5_s, "TE BETALEN BEDRAG " + E_S))
        d.t(pu(I3640, self.f3, self.f4, self.f5, t1))
        d.t("\x0e")
        d.t(pu(I3660, tt))
        d.hx("\x1b!\x00")
        d.p(pu(I3640, b3, b4, b5, b0))
        if tt >= 0:
            self.overschrijving()
        d.t("\x1b!\x04")
        d.hx("\n\n\n\n")
        codes = (self.c3, self.c4, self.c7)
        if 5 in codes:
            d.hx("\n")
            d.tab(TB3).p("CODE 5:BTW VERLEGD NAAR MEDECONTRACTANT")
            d.tab(TB3).p("KONINKLIJK BESLUIT NR 1, ART 20")
        elif 1 in codes:
            d.hx("\n")
            d.tab(TB3).t("CD1: WERKEN VOLGENS KB 18,01,2000")
            if self.p[10] != 0:
                d.p("-ATTEST: " + wnum(self.p[10]))
            else:
                d.nl()
        d.hx("\x1b!\x00")
        d.hx("\f")
        self.sluit_fact()

    def overschrijving(self):
        """15380: bij een bedrag van (bijna) nul wordt G$ blanco, ook voor de volgende facturen."""
        if abs(self.tt - self.b7) < .05:
            self.g_buf = " " * 20
        super().overschrijving()

    def boeken_mnd(self):
        """BOEKEN VAN FACTUUR (6510). False = factuurboek vol (einde lus)."""
        f0 = self.f0
        if self.p[3] != 0:
            l2, l6, w, fu1, fu2 = self.lees_ufact(self.p[3])
            fu1[6] = f0
            self.schrijf_ufact(l2, l6, w, fu1, fu2, f"FAKTMND3 vorige fact {int(self.p[3])} -> {f0}")
        l2, l6, w, _, _ = self.lees_ufact(f0)
        fu1, fu2 = [None] + [0] * 10, [None] + [0] * 6
        fu1[1], fu1[2], fu1[5], fu1[7] = f0, self.d1, self.h0, self.p[3]
        fu1[8] = self.c3 * 10 ** 5 + self.c4 * 10 ** 4 + self.c7 * 10 ** 3 + self.g9
        fu1[9], fu1[10] = 1, self.g3
        fu2[1], fu2[2], fu2[3], fu2[6] = self.f3, self.f4, self.f5, self.tt
        for u in (1, 2, 3, 6):
            fu2[u] = round(fu2[u] * 100)
        self.schrijf_ufact(l2, l6, w, fu1, fu2, f"FAKTMND3 factuur {f0}")
        s1 = [None, self.t1_, self.b0_, self.tt]
        if self.e4 != 1:
            s1 = [None] + [(_e2b(x) if self.e4 == 0 else _b2e(x)) for x in s1[1:]]
        self.s[4] = round(self.s[4] + s1[1], 10)
        self.s[5] = round(self.s[5] + s1[2], 10)
        self.s[6] = round(self.s[6] + s1[3], 10)
        if self.cc[8] == 0:
            self.cc[8] = 1
        self.p[3] = f0
        if self.p[1] == 0:
            self.p[1] = self.p[3]
        if self.p[2] == 0:
            self.p[2] = self.p[3]
        self.klant_bewaar(True)
        s012 = int(self.s01[2]) // 10 ** 8
        if s012 in (1, 3):
            n = int(self.fe[1])
            self.fe[(n - 1) * 2], self.fe[(n - 1) * 2 + 1] = float(int(self.K)), float(f0)
            self.fe[1] = float(n + 1)
            schrijf_dc("D18", "FACMAIL", self.fe, f"FAKTMND3 FACMAIL {int(self.K)} fact {f0}")
        mb2 = self.tt
        while True:
            if abs(mb2) > 99999.99:
                mb0 = (1 if mb2 > 0 else -1) * 99999.99
                mb1 = round(mb2 - mb0, 10)
            else:
                mb0, mb1 = mb2, 0
            self.dagboeklijn(61, mb0)
            if mb1 == 0:
                break
            mb2 = mb1
        schrijf_dc("D18", self.b_naam, [float(x) for x in self.z[1:41]], f"FAKTMND3 {self.b_naam}")
        self.f0 = f0 = f0 + 1
        self.u[27] = float(self.f9 * 10 ** 5 + f0)
        schrijf_dc("D23", self.m_s, self.u, f"FAKTMND3 {self.m_s} teller {f0}")
        if f0 < self.f9:
            return True
        self.fout_boek()
        return False

    def facturen(self):
        """MAKEN VAN FACTUUR MND (4250)."""
        t = self.t
        while True:
            t.cls()
            t.p("MAKEN MAANDELIJKSE FACTUREN - ALAIN -Y2K - EUROPESE OVERSCHR.")
            t.at(2, 30, 49).p("PRINTER ORIGINEEL : " + _v(self.p09[7]) + "- /A4- ")
            if self.reclame():
                break
        if not self.voorbereiden():
            return
        self.b7 = 0
        z0 = z = 0
        self.g9 = 17
        self.f00 = self.f0
        i = 0
        while i < 56:
            i += 1
            if self.k0[i] == 0:
                continue
            m3 = self.m0[i] % 10 ** 4 * 12 + self.m0[i] // 10 ** 4
            if m3 + self.fr[i] > self.d5:
                continue
            if z == 0:
                self.klant_mnd(self.k0[i])
                self.masker_klant()
            self.toon_factlijn(i)
            j7 = self.lijn_keuze(i)
            if j7 == 0:
                if z0 == 0:
                    continue  # niets gefactureerd: klant vrijmaken
            else:
                z0 = 1
                if z == 0:
                    self.g9 = 0
                    self.open_fact_mnd()
                if not self.lijn_druk_mnd(i):
                    break
            if self.v0[i] != 0:
                z = 1
                continue
            self.afsluiten_fact()
            z0 = z = 0
            if not self.boeken_mnd():
                break
        if self.fe[1] > 2:
            while True:
                t.cls()
                if t.invoer("Er zijn nog EMAILS te versturen (1=VERDER) : ", 2).strip() == "1":
                    break
        self.einde_druk()


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Faktmnd3(t, d1, d).run(d)
