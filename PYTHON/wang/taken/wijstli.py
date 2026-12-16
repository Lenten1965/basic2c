"""
Taak 4 - WIJZIGEN PRIJSLIJSTEN (WIJSTLI3, D52 nr 2, 26/07/05) - OP DE WERKKOPIE.

Omgezet zoals in global5 (WIJSTLI3.TXT):
   1 = WIJZ. LIJSTGEGEVENS (1960, nummers 1-29, + 10440 prijscodes naar de artikels)
   2 = BOEKEN VERKOOP (4040)          3 = BOEKEN INKOOP (4320)          4 = WIJZ. ALLE PRIJZEN (4710)
   5 = WIJZ. DIVERSE GEG (5140, nummers 1-25)                           6/7 = VERKOOP-/INKOOPPROMOTIE (7810)
   8 = BOEKEN BESTELLINGEN (9080)     9 = btw-cd per lijst: staat in global5 uit (1190), hier ook
  10 = PRIJZEN IN BFR / EURO (1230)   11 = STOCK WIJZIGEN/LIJST (14240) 12 = VASTE VERKOOPPRIJS (14510)
Ingave: LIJSTNAAM/ (bv. 0062/) en dan het lijnnummer, of een TYPE (zoeken in alle lijsten, keuzelijst).
De prijsberekening is 18240 "BEREKENEN PRIJZEN" (ook de BEF-afronding). De stockwaarden van het lijsthoofd
(S4) staan hier in de munt van de lijst, zoals na "EURO KOMMA" (S4*10/100), en gaan bij het wegschrijven
terug naar tienden (ROUND(S4*100/10)).

Niet omgezet (Wang-specifiek): de historiek per terminal (13320, #Txx-FILE op D93) - de boekingen staan in
werkkopie\\wijzigingen.log; de wijzigingsmelding voor de synchronisatie (14100 "CHANGE", D16); de muis;
het afsluiten na 30 s zonder toets (Y2). Niets gaat naar de Wang-platters, alleen naar PYTHON\\werkkopie.
Afwijking: bij job 1 "INDIVIDUEEL WIJZIGEN" (10800) laat global5 geen decimalen toe (Y44=0), waardoor een
code als 1.3 niet in te geven is; hier mogen 5 decimalen, zoals bij de andere prijscodes.
"""
from .. import artindex
from ..data import is_leeg, sleutel
from ..gemeen import pu, werkkopie_balk
from ..prijzen import E0, wround
from ..scherm import wnum
from . import zkart as ZK

D1 = ["WIJZ. LIJSTGEGEVENS", "BOEKEN VERKOOP", "BOEKEN INKOOP", "WIJZ. ALLE PRIJZEN", "WIJZ. DIVERSE GEG",
      "INBR. VERKOOPPROMOTIE", "INBR. INKOOPPROMOTIE", "BOEKEN BESTELLINGEN", "WIJZ BTW CD PER LIJST",
      "PRIJZEN IN BFR / EURO", "STOCK WIJZIGEN/LIJST", "VASTE VERKOOPPRIJS"]
V = ["Aanbevolen Verkoopprs", "VIP Prijs", "Voortverkoper Prijs", "Lijst Prijs", "Maximale Verkoopprijs",
     "Prijs Elektro Pieters", "Verkoopprijs Geplaatst", "Nettoprs Voortverkopers (bvb 6 St)",
     "Siemens Personeelsprijs", "."]
V1 = ["Lijst Dhollander", "Lijst Depagas", "Lijst Depagas met Plaatsing"]
V2 = ["GEEN SPECIALE CD", "EINDE REEKS", "NIEUW", ".", "SPECIAL DEAL", ".", ".", ".", ".", "ONVERKOOPBAAR"]
TOETS = {"F1": -1, "F2": -2, "F3": -3, "F4": -4, "F5": -5, "F6": -6, "F7": -7, "F8": -8, "F9": -9,
         "PGDN": -16, "PGUP": -17, "NEER": -18, "OP": -19, "END": -20, "ESC": -20}
P2S = {1: "BEF", 2: "€"}
P3S = {1: "-##,###,### BEF", 2: "-###,###.## €"}
P4S = {1: "#,### FR", 2: "##.## €"}
P5S = {1: "#,###,###", 2: "##,###.##"}
P6S = {1: "#,### ", 2: "##.## "}


def e2b(v):
    """13830 EURO -> BFR"""
    return wround(v * E0, 0)


def b2e(v):
    """13870 BFR -> EURO"""
    return wround(v / E0, 2)


def datum_ok(n):
    """23280 CONTROLE OP DATUM (DDMMJJ)."""
    n = int(n)
    j, dd, mm = n % 100, n // 10 ** 4, (n // 100) % 100
    if not 1 <= mm <= 12:
        return False
    m = [31, 29 if j % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return 1 <= dd <= m[mm - 1]


def num(x):
    if isinstance(x, float) and x.is_integer():
        return int(x)
    return x


class Wijz:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.e1 = 1  # 0580: vanaf 2002 euro
        self.munt()
        self.n6 = "."
        self.g3 = None

    # ------------------------------------------------------------------ algemene stukken
    def munt(self):
        """18190 MUNTCD + 18030/18090 recupel van die munt."""
        self.x0 = 2 if self.e1 else 1
        self.e2 = 2 if self.e1 else 0
        self.u0 = .075 if self.e1 else 3
        self.r00, self.r01, self.r00s = self.d.recupel_bestand("RECUPEL8" if self.e1 else "RECUPEL6")
        datum = self.d.datum
        jjjjmm = datum.year * 100 + datum.month
        self.r11 = 1 if jjjjmm >= self.r00[198] else 2  # 13750

    def R00(self, i, j):
        return self.r00[(i - 1) * 2 + j - 1] if 1 <= i <= 100 else 0.0

    def btw(self, h6):
        return self.d.btw_procent(h6)

    def T(self, h7):
        ts = self.d.toeslag
        return ts[h7 - 1] if 1 <= h7 <= 55 else 1.0

    def ingave(self, y0, y1, y6, n=0, alfa=False, i0="", y3=0, y14=0, y44=0):
        """14720 INGAVE LOOP: (N1, waarde). N1 = 0 bij RETURN, -20 = END/ESC, -16..-19 = pagina's."""
        t = self.t
        while True:
            t.at(y0, y1)
            v = t.invoer(None, y6, voorstel=i0 if alfa else "")
            if v in TOETS or (v.startswith("F") and v[1:].isdigit()):
                n1 = TOETS.get(v, -int(v[1:]) if v[1:].isdigit() else -20)
                if y3 == 0 and n1 != -20:
                    continue
                return n1, (i0 if alfa else n)
            if alfa:
                return 0, v
            s, punt, cijfer = "", False, False
            for c in v:
                if c.isdigit():
                    s += c
                    cijfer = True
                elif c in "+-" and s == "" and (c == "+" or y14):
                    s += c
                elif c in ".," and not punt:
                    s += "."
                    punt = True
            if not cijfer:
                return 0, n
            if punt and len(s) - (s.index(".") + 1) > y44:
                continue  # 15670: te veel decimalen
            try:
                x = float(s)
            except ValueError:
                x = 0.0
            return 0, num(x)

    def masker(self):
        return self.t.kleur("groen")

    def wit(self):
        return self.t.kleur("wit")

    # ------------------------------------------------------------------ lijsthoofd (9870 / 11000)
    def laad_lijst(self, n0):
        d = self.d
        lijst = d.lijst(n0)
        if lijst is None:
            return False
        self.lijst = lijst
        self.n0 = n0
        h = lijst.hoofd
        s53 = h["S5"][2]
        self.e4 = s53 // 10 ** 5
        self.a5 = s53 % 10
        self.a6 = (s53 % 100) // 10
        self.l7 = (s53 // 10 ** 4) % 10
        self.l8 = (s53 // 10 ** 3) % 10
        self.v9 = self.a6 == 1
        self.s4 = [x * 10 / 100 if self.e4 == 1 else x * 10 for x in h["S4"]]  # 13930 / 13800
        self.e6 = 2 if self.e4 == 1 else 0
        self.s5 = list(h["S5"])
        self.c5 = list(h["C5"])
        self.b4 = h["B4"]
        self.a4 = h["A4"]
        self.K = [0] + [(self.s5[0] // 10 ** (6 - x)) % 10 for x in range(1, 7)]
        self.K1 = [0] + [c / 10 ** 5 for c in h["C4"]]
        self.K0 = list(self.K1)
        self.w7 = 0
        self.j0 = 1  # 13660
        self.h4_munt()
        return True

    def h4_munt(self):
        """10040-10090: H4(v, 1=BEF / 2=EURO)."""
        self.H4 = {}
        for x06 in (1, 2):
            g1 = x06 - 1
            if self.e4 == g1:
                self.H4[x06] = list(self.s4)
            elif self.e4 == 1:
                self.H4[x06] = [e2b(v) for v in self.s4]
            else:
                self.H4[x06] = [b2e(v) for v in self.s4]

    def schrijf_lijst(self, reden=""):
        """11000 TERUGSCHR LIJST: S4 terug naar tienden (13980 / 13810)."""
        h = self.lijst.hoofd
        h["S4"] = [int(wround(v * 100 / 10, 0)) if self.e4 == 1 else int(wround(v / 10, 0)) for v in self.s4]
        h["S5"] = list(self.s5)
        h["C5"] = list(self.c5)
        h["B4"] = self.b4
        h["A4"] = self.a4
        self.d.bewaar_lijst(self.lijst, reden or f"lijsthoofd ({D1[self.w0 - 1]}, WIJSTLI3 job {self.w0})")

    # ------------------------------------------------------------------ artikel (10220 / 11080)
    def laad_art(self, p3):
        a = self.lijst.artikels[p3]
        self.p3 = p3
        self.a = a
        if is_leeg(a):
            self.A6 = "."
            return
        c7, s7 = a["C7"], a["S7"]
        self.A6, self.A7, self.B6, self.H6s = a["A6"], a["A7"], a["B6"], a["H6"]
        self.U1, self.U2, self.H, self.H4l = c7[0], s7[3], c7[6] // 100, c7[6] % 100
        self.H7 = c7[2] or 1
        self.H8 = c7[1]
        self.U7 = c7[4] // 10 ** 3 or 1
        self.J1 = a["S6"][0]
        self.H6 = c7[3]
        self.U3, self.U4, self.U5 = (c7[4] // 10) % 10, (c7[4] // 100) % 10, c7[4] % 10
        self.P6 = [v / 100 if self.e4 == 1 else v for v in a["P6"]]  # 13940 EURO KOMMA
        self.C6 = list(a["C6"])
        self.S6 = list(a["S6"])
        self.S7 = list(s7)
        self.P7 = self.lijst_naar_disp(self.P6)  # 14060
        self.bereken()
        self.promo()

    def lijst_naar_disp(self, p):
        if self.e4 == self.e1:
            return list(p)
        if self.e4 == 1:
            return [e2b(v) for v in p]
        return [b2e(v) for v in p]

    def disp_naar_lijst(self, n):
        """14030 CONVERT LIJSTPRS: van de getoonde munt naar de munt van de lijst."""
        if self.e4 == self.e1:
            return n
        return e2b(n) if self.e4 == 0 else b2e(n)

    def promo(self):
        """10360 VERK & INK PROM ?"""
        self.P = "VERK PROMO" if any(self.C0[x] != self.K1[x] for x in range(1, 7)) else " "
        h = self.lijst.hoofd
        self.P1s = "INK. PROMO" if self.C6[6] != h["C4"][6] or self.P6[1] > 0 else " "

    def schrijf_art(self, reden=None):
        """11080 TERUGSCHR ARTIKEL."""
        a = self.a
        c7 = a["C7"]
        c7[0], c7[1], c7[2], c7[3] = self.U1, self.H8, self.H7, self.H6
        c7[4] = self.U7 * 10 ** 3 + self.U4 * 100 + self.U3 * 10 + self.U5
        c7[6] = self.H * 100 + self.H4l
        if self.j0 == 1:
            self.S6[0] = self.J1
        else:
            self.S6[6] = self.J1
        self.S7[3] = self.U2
        a["A6"], a["A7"], a["B6"], a["H6"] = self.A6, self.A7, self.B6, self.H6s
        a["P6"] = [int(wround(v * 100, 0)) if self.e4 == 1 else int(wround(v, 0)) for v in self.P6]
        a["C6"], a["S6"], a["S7"] = list(self.C6), list(self.S6), list(self.S7)
        if not (self.w0 == 5 and self.w1 != 0):
            a["B7"] = "z"
        if reden is not False:
            self.d.bewaar_lijst(self.lijst, reden or f"lijn {self.p3} ({self.A6}) {D1[self.w0 - 1]} (WIJSTLI3 job {self.w0})")

    # ------------------------------------------------------------------ 18240 BEREKENEN PRIJZEN
    def bereken(self):
        self.C0 = [0] + [c / 10 ** 5 for c in self.C6]
        self.m1, self.m2 = self.c5[1] // 10, self.c5[1] % 10
        e4 = self.e4
        if e4 == 1:
            r0, x0, e3, e5, u0 = 2, 2, 20, 4, .075
        else:
            r0, x0, e3, e5, u0 = 0, 1, 500, 100, 3
        R1 = {1: 0.0, 2: 0.0}
        r1 = self.U7 * self.R00(self.U1, self.r11) if self.U1 else 0.0
        if self.e1 != e4:
            r1 = b2e(r1) if self.e1 == 0 else e2b(r1)
        R1[x0] = r1
        P6 = self.P6
        P1 = P6[0] if P6[4] == 0 else P6[4]
        H5 = {x0: P6[1]}
        H6 = {x0: P6[2]}
        P2 = {x0: 0}
        P0 = {i: {1: 0.0, 2: 0.0} for i in range(1, 9)}
        B0 = {i: {1: 0.0, 2: 0.0} for i in range(1, 9)}
        T = self.T(self.H7)
        for x1 in range(1, 7):
            k = self.K[x1]
            if x1 == 1 and P6[3] != 0:
                P2[x0] = P6[3]
                P0[x1][x0] = wround(P2[x0], r0)
            else:
                P2[x0] = P6[0]
                if self.m2 in (1, 2):
                    P0[x1][x0] = wround(P2[x0] * self.C0[x1], r0)
                    if k == 7:
                        P0[x1][x0] += H6[x0]
                else:
                    P0[x1][x0] = wround(P2[x0] * self.C0[x1] * T, r0)
            if self.U1 != 0 and P0[x1][x0] != 0:
                P0[x1][x0] += R1[x0]
            if self.H6 == 0:
                self.H6 = 3
            btw = self.btw(self.H6)
            B0[x1][x0] = wround(P0[x1][x0] * (1 + btw), r0)
            b = B0[x1][x0]
            if b < e5 or self.l7 != 0 or self.l8 != 0 or k == 6:
                continue
            if e4 == 1:
                if self.m1 == 1 or k in (1, 5):
                    bb = wround(b, 0)
                    if bb < e3:
                        B0[x1][x0] = wround(b, 1)
                    else:
                        B0[x1][x0] = bb
                        if self.m2 == 3:
                            b1 = int(bb / 10 + .2) * 10
                            B0[x1][x0] = b1 if abs(bb - b1) <= 2 else b1 + 5
                else:
                    B0[x1][x0] = wround(b, 1)
            else:
                if self.m1 != 1 and k not in (1, 5):
                    continue
                bb = wround(b, 0)
                if bb < e3:
                    continue
                r1_, r2 = (-3, 10) if self.m2 == 3 else ((-2, 10) if self.m2 == 4 else (-1, 0))
                B0[x1][x0] = wround(bb, r1_) - r2
            P0[x1][x0] = wround(B0[x1][x0] / (btw + 1), r0)
        btw = self.btw(self.H6)
        if P6[4] == 0:
            cc = c = self.C0[7]
        else:
            cc = 1
            c = wround(P6[4] / (P6[0] * T), r0) if P6[0] * T else 0
        P0[7][x0] = wround(cc * P1 * T, r0)
        B0[7][x0] = wround(P0[7][x0] * (btw + 1), r0)
        P0[8][x0] = wround(P0[7][x0] * wround(self.U4 * 1.5, r0) / 100 + wround(self.U3 * u0, r0) + R1[x0], r0)
        B0[8][x0] = wround(P0[8][x0] * (btw + 1), r0)
        # 18980-19000: de andere munt
        y0 = 1 if x0 == 2 else 2
        conv, rr = (e2b, 0) if x0 == 2 else (b2e, 2)
        R1[y0], P2[y0], H5[y0], H6[y0] = conv(R1[x0]), conv(P2[x0]), conv(H5[x0]), conv(H6[x0])
        for x1 in range(1, 9):
            B0[x1][y0] = conv(B0[x1][x0])
            P0[x1][y0] = wround(B0[x1][y0] / (btw + 1), rr)
        self.P0, self.B0, self.R1, self.P2, self.H5, self.H6pl, self.C = P0, B0, R1, P2, H5, H6, c

    def rb0(self, r003):
        """20490 BEREKEN RECUPEL BEDRAG INCL BTW (B00=3)."""
        if self.e1 == 0:
            r3 = 0
        else:
            r3 = 2 if self.r11 == 1 and r003 < .3 else 1
        while True:
            rb0 = wround(r003 * (self.btw(3) + 1), r3)
            if round(rb0 * 100) % 10 in (0, 5) or r3 == 1 and self.e1 == 0:
                return rb0
            if r3 == 1:
                return rb0
            r3 = 1

    # ------------------------------------------------------------------ 11780 MASKER ARTIKEL / 11230 DISPLAY
    def masker_artikel(self):
        t = self.t
        t.cls()
        self.masker()
        t.at(0, 0).box(1, 56)
        t.at(0, 2).p("  - LIJSTNUMMER:").at(0, 40).p("24- LIJNNR:")
        t.at(2, 0).p("- 1- TYPE        : ")
        t.at(3, 0).p("- 2- OMSCHRIJVING: ")
        t.at(4, 0).p("- 3- WITTE PRIJS : ")
        t.at(6, 0).p("- 6- BTW CODE    :").at(6, 40).p("-16- AANT.BESTELD:")
        t.at(7, 0).p("- 7- TOESL CODE  :").at(7, 40).p("-17- BEST DAT    :")
        t.at(8, 0).p("- 8- SIE CODE    :").at(8, 40).p("-18- BEST CODE   :")
        t.at(9, 0).p("- 9- RECUPELCD   :").at(9, 40).p("-19- LL LEVERDAT :")
        t.at(10, 0).p("-10- BEBATCODE   :").at(10, 40).p("-20- OMZ LOP JR  :")
        t.at(11, 0).p("-11- AUTEUR CD   :").at(11, 40).p("-21- OMZ VOR JR  :")
        t.at(12, 0).p("-12- MAGAZIJN CD :")
        t.at(13, 0).p("-13- VERPAKKING  :")
        t.at(14, 0).hl().p("-14- IN STOCK    :").hl(False)
        self.masker()
        t.at(15, 0).p("     BACKORDERS  :")
        t.at(16, 0).p("-15- MIN STOCK   :")
        t.at(12, 40).p("-22- LEVERC. NR  :")
        t.at(13, 40).p("-23- PLAATS PR.  :" if self.m2 in (1, 2) else "-23- CONSIGN.    :")
        t.at(14, 40)
        if self.U5 == 1:
            t.kleur("cyaan").p("-24- EINDE REEKS :")
            self.masker()
        t.at(15, 40).p("-25- LEV. KORTGRP:")
        self.kader_prijzen(17)

    def kader_prijzen(self, dr0):
        """12040 DISPLAY KADER PRIJZEN."""
        t, x0 = self.t, self.x0
        self.masker()
        t.at(dr0 - 1, 30, 50).p(f"ALLE PRIJZEN IN {P2S[x0]} (RECUPEL INCL)")
        t.at(dr0, 0).box(3, 79).box(3, 40)
        for x1 in range(1, 4):
            x7 = dr0 - 1 + x1
            t.at(x7, 1).p(x1).at(x7, 1).p("P")
            self.wit()
            t.at(x7, 4).p(self.K[x1])
            self.masker()
            t.at(x7, 4).p("(").at(x7, 6).p("):CD")
            c01 = self.C0[x1]
            if x1 == 1 and self.P6[3] != 0:
                p2 = self.P2[x0]
                c01 = wround((self.P0[1][x0] - self.U7 * self.R1[x0]) / p2, 3) if p2 else 0
                t.kleur("cyaan")
            else:
                self.wit()
            t.p(num(c01))
            self.masker()
            t.at(x7, 18).p("=")
            t.at(x7, 41).p(x1 + 3).at(x7, 41).p("P")
            self.wit()
            t.at(x7, 44).p(self.K[x1 + 3])
            self.masker()
            t.at(x7, 44).p("(").at(x7, 46).p("):CD")
            self.wit()
            t.p(num(self.C0[x1 + 3]))
            self.masker()
            t.at(x7, 58).p("=")
        t.at(dr0 + 3, 1).p("PRS 0 :CD")
        if self.P6[4] != 0:
            t.kleur("cyaan")
        else:
            self.wit()
        t.p(num(self.C))
        self.masker()
        t.at(dr0 + 3, 18).p("=")
        if self.H5[x0] != 0:
            t.at(4, 41).p("OUDE LIJSTPR : ")
        t.at(dr0 + 3, 41).p("Kosten (R+BE+AUT)=")
        self.wit()

    def toon_prijzen(self, dr0):
        """11620 DISPLAY PRIJZEN."""
        t, x0 = self.t, self.x0
        f = P5S[x0]
        for x1 in range(1, 4):
            x7 = dr0 + x1
            t.at(x7, 19, 19)
            if x1 == 1 and self.P6[3] != 0:
                t.kleur("cyaan")
            t.p(pu(f, self.P0[x1][x0]) + " /" + pu(f, self.B0[x1][x0]))
            self.wit()
            t.at(x7, 59, 17).p(pu(f, self.P0[x1 + 3][x0]) + " /" + pu(f, self.B0[x1 + 3][x0]))
        x7 = dr0 + 4
        t.at(x7, 19, 19)
        if self.P6[4] != 0:
            t.kleur("cyaan")
        t.p(pu(f, self.P0[7][x0]) + " /" + pu(f, self.B0[7][x0]))
        self.wit()
        if self.H5[x0] != 0:
            t.at(4, 55).p(num(self.H5[x0]))
        t.at(x7, 59, 17).p(pu(f, self.P0[8][x0]) + " /" + pu(f, self.B0[8][x0]))

    def toon_artikel(self):
        t, x0 = self.t, self.x0
        self.masker_artikel()
        self.wit()
        t.at(0, 18).p(self.n0).at(0, 52).p(self.H4l)
        t.at(2, 18).p(self.A6)
        if self.A7.strip() not in ("", "."):
            t.at(2, 48).p("(", self.A7, ")")
        if self.P.strip():
            t.at(2, 70).hl().p(self.P).hl(False)
            self.wit()
        if self.U5 == 1:
            t.kleur("cyaan")
        t.at(3, 18).p(self.B6)
        self.wit()
        if self.P1s.strip():
            t.at(3, 70).hl().p(self.P1s).hl(False)
            self.wit()
        t.at(4, 18).p(pu(P3S[x0], self.P7[0]))
        t.at(6, 18).p(self.H6, "  ")
        if self.H6 != 0:
            t.p("(", pu("## %", self.btw(self.H6) * 100), ")")
        t.at(6, 58).p(self.S7[0])
        if self.H7 == 0:
            self.H7 = 1
        t.at(7, 18).p(self.H7).at(7, 58)
        t.p(pu(" ##,##,##", self.S7[1]) if self.S7[1] != 0 else self.S7[1])
        t.at(8, 18).p(self.H8).at(8, 58).p(self.S7[2])
        rb0 = self.rb0(self.R00(self.U1, self.r11)) if self.U1 else 0
        if self.U7 != 1:
            t.at(9, 14).p(self.U7).at(9, 16).p("X")
        t.at(9, 18).p(self.U1, " (")
        t.p(pu(P6S[x0], self.U7 * rb0) if self.U1 != 0 else wnum(self.U1))
        t.p(" ", P2S[x0], ")")
        t.at(9, 58).p(pu(" ##,##,##", self.S7[4]) if self.S7[4] != 0 else self.S7[4])
        t.at(10, 18).p(self.U3, " (")
        t.p(pu(P6S[x0], wround(self.U3 * self.u0 * (1 + self.btw(self.H6)), self.e2)) if self.U3 else wnum(self.U3))
        t.p(" ", P2S[x0], ")")
        t.at(10, 58).p(self.S6[2])
        t.at(11, 18).p(self.U4, " (", pu("##.## %", wround(self.U4 * 1.5, self.e2)), ")")
        t.at(11, 58).p(self.S6[3])
        t.at(12, 18).p(self.S6[4])
        t.at(13, 18).p(self.S6[17])
        a8 = self.S6[0] if self.S6[0] > 0 else 0
        t.at(14, 18).hl().p(a8).hl(False)
        self.wit()
        t.at(16, 18).p(self.S6[1])
        naam = ""
        if 20000 <= self.U2 < 21000:
            lev = self.d.leveranciers().get(self.U2)
            naam = (lev or {}).get("naam", "") if lev else ""
        t.at(12, 58).p(self.U2, naam[:15])
        a8 = abs(self.S6[0]) if self.S6[0] < 0 else 0
        t.at(15, 18).p(a8)
        t.at(13, 58)
        t.p(pu(P3S[x0], self.H6pl[x0]) if self.m2 in (1, 2) else self.S6[5])
        t.at(14, 58)
        if self.U5 == 1:
            t.kleur("cyaan")
        t.p(self.U5)
        self.wit()
        if self.U5 != 0 and self.U5 + 1 <= len(V2):
            t.at(14, 62).p(V2[self.U5])
        h6 = self.H6s
        t.at(15, 59).p(h6[:4])
        if h6[4:8].strip() not in ("", "."):
            t.p(" / ", h6[4:8])
        self.toon_prijzen(16)
        t.kleur(None)

    # ------------------------------------------------------------------ hoofdmenu (1170)
    def run(self):
        t = self.t
        while True:
            t.cls()
            for i in range(1, 7):
                t.at(i, 0).p(pu("##", i), " = ", D1[i - 1])
                t.at(i, 42).p(pu("##", i + 6), " = ", D1[i + 5])
            werkkopie_balk(t)
            t.at(8, 1).p("0 = EINDE")
            while True:
                t.at(10, 0, 40).p("GEEF JOB NR")
                w0 = t.getal("? ", 3, "", leeg=0)
                if w0 == "ESC" or w0 == 0:
                    return
                if isinstance(w0, int) and 1 <= w0 <= 12 and w0 != 9:
                    break
            self.w0 = w0
            if w0 == 10:
                self.wissel_munt()
                continue
            self.job()

    def wissel_munt(self):
        t = self.t
        while True:
            t.at(12, 0, 80).p("PRIJZEN MOMENTEEL IN  ").hl().p(P2S[self.x0]).hl(False)
            t.p("   WIJZIGEN : -->   EURO=1 / BFR=0 : ")
            v = t.getal("? ", 2, "")
            if v in (0, 1):
                self.e1 = v
                self.munt()
                return
            if v == "ESC":
                return

    # ------------------------------------------------------------------ 1320: lijstnaam of type
    def job(self):
        t = self.t
        self.L = 22
        while True:
            t.at(self.L, 0, 80).p("LIJSTNAAM(+/) of TYPE (wijz.type alleen via type) (0=EINDE):")
            n1, s = self.ingave(self.L, 60, 20, alfa=True, i0=self.n6[:16])
            if n1 <= -20:
                return
            s = s.strip()
            if s in ("", "0") or s.startswith("0 "):
                return
            if len(s) >= 5 and s[4] == "/":
                self.via_lijst(s[:4].upper())
                continue
            if self.w0 in (1, 4, 9, 11):
                continue
            self.via_type(s)

    def fout_lijst(self, n0):
        t = self.t
        t.cls()
        t.at(20, 10).p(f"OPGEGEVEN LIJSTNAAM: {n0} NIET IN GEBRUIK ")
        self.L = 22

    def via_lijst(self, n0):
        t, w0 = self.t, self.w0
        self.L = 2
        self.c8 = 0
        if not self.laad_lijst(n0):
            self.fout_lijst(n0)
            return
        # 1600: scherm wissen en titel (C2 wordt bij elke 1320 op 0 gezet)
        t.cls()
        t.at(0, 0)
        self.masker().p(D1[w0 - 1], " : ")
        self.wit().p(n0)
        t.kleur(None)
        werkkopie_balk(t)
        if w0 in (1, 4, 11):
            {1: self.job1, 4: self.job4, 11: self.job11}[w0]()
            self.L = 22
            return
        while True:  # 1570
            t.at(self.L, 0).p("GEEF LIJNNR (RET=EINDE) : ")
            n1, n = self.ingave(self.L, 26, 2)
            t.at(self.L + 1, 0, 79) if self.L < 23 else None
            if n1 <= -20 or n == 0:
                break
            if not isinstance(n, int) or not 1 <= n <= 44:
                continue
            self.laad_art(n)
            if self.A6 == ".":
                t.at(self.L, 29).p("LEDIGE LIJN")
                continue
            terug = self.doe_artikel()
            self.L = 22
            if terug:
                return
        self.L = 22
        if w0 not in (6, 8, 9):
            self.schrijf_lijst()

    def via_type(self, s):
        t = self.t
        n2 = s.upper().replace("-", "").replace("/", "").replace(" ", "")
        self.n6 = n2
        self.c8 = 1
        treffers = artindex.zoek(n2[:17])
        exact = [r for r in treffers if r[0] == sleutel(n2)]
        treffers = exact if len(exact) == 1 else treffers
        if not treffers:
            t.cls()
            t.at(0, 0).p(f"Artikel {n2} niet gevonden")
            self.L = 22
            return
        keuze = treffers[0] if len(treffers) == 1 else ZK.kies(t, treffers)
        if keuze is None:
            self.L = 22
            t.cls()
            return
        _, naam, lijn = keuze[0], keuze[1], keuze[2]
        if not self.laad_lijst(naam):
            self.fout_lijst(naam)
            return
        self.laad_art(lijn)
        if self.A6 == ".":
            self.L = 22
            return
        t.cls()
        self.doe_artikel()
        self.L = 22

    def doe_artikel(self):
        """1930: de job voor één artikel. True = END gedrukt (terug naar 1320)."""
        if self.w0 not in (1, 4, 9, 11):
            self.t.cls()
        self.w1 = 0
        return {2: self.job23, 3: self.job23, 5: self.job5, 6: self.job67, 7: self.job67, 8: self.job8,
                12: self.job12}[self.w0]()

    def einde_art(self, n1, toon=True):
        """4590-4690 / 5270-5370 / 8990-9060: artikel (en lijsthoofd) wegschrijven, artikel tonen.
        True = terug naar 1320."""
        self.schrijf_art()
        if n1 <= -20 or self.c8 != 0:
            self.schrijf_lijst()
        if toon:
            self.toon_artikel()
        self.t.at(0, 60).p(D1[self.w0 - 1])
        return n1 <= -20 or self.c8 == 1

    # ------------------------------------------------------------------ job 1: lijsthoofd (1960)
    def toon_lijsthoofd(self):
        t, x0 = self.t, self.x0
        self.masker()  # 3780: geen CLS, de titel van 1600 blijft staan
        t.at(1, 0, 80).p("- 1-  TEKST      :").at(0, 32).p("-26-  LIJSTNR      :")
        t.at(2, 0).p("- 2-  SOORT LIJST:").at(2, 32).p("-27-  MUNTCD       :")
        t.at(3, 32).p("-28-  NSTOCK CD    :").at(4, 32).p("-29-  STAT CD      :")
        rijen = [("- 3-  INKOOPCD   :", "-15-  EXTRA KORTING:"), ("- 4-  PRIJSCD 1  :", "-16-  MAX STOCK 1  :"),
                 ("- 5-  PRIJSCD 2  :", "-17-  TOT STOCK 1  :"), ("- 6-  PRIJSCD 3  :", "-18-  OMZET 1 LP JR:"),
                 ("- 7-  PRIJSCD 4  :", "-19-  OMZET 1 VR JR:"), ("- 8-  PRIJSCD 5  :", "-20-  WINST 1 LP JR:"),
                 ("- 9-  PRIJSCD 6  :", "-21-  WINST 1 VR JR:")]
        for i, (a, b) in enumerate(rijen):
            t.at(6 + i, 0, 80).p(a).at(6 + i, 32).p(b)
        t.at(13, 0, 80).p("-10-  LIJSTCD    :")
        t.at(14, 0, 80).p("-11-  LST TOESL  :")
        t.at(15, 0, 80).p("-12-  LST SI CD  :")
        t.at(16, 0, 80).p("-13-  TELDATUM   :")
        t.at(17, 0, 80).p("-14-  GROEPSCODE :")
        self.wit()
        werkkopie_balk(t)
        self.wit()
        t.at(1, 19).p(self.b4)
        t.at(2, 19).p(self.c5[1]).at(2, 55).p(self.e4)
        t.at(3, 55).p(self.a5)
        t.at(4, 55).p(self.a6)
        t.at(6, 19).p(pu("##.#####", self.K1[7])).at(6, 55).p(pu("##.#####", self.K1[8]))
        for i in range(1, 7):
            t.at(6 + i, 19).p(num(self.K1[i])).at(6 + i, 55).p(pu(P3S[x0], self.H4[x0][i - 1]))
        t.at(13, 19).p(self.s5[0])
        t.at(14, 19).p(self.l7)
        t.at(15, 19).p(self.l8)
        t.at(16, 19)
        t.p(pu("##,##,##", self.s5[1]) if self.s5[1] else self.s5[1])
        t.at(17, 19).p(self.c5[0]).at(0, 55).p(self.a4)
        t.kleur(None)

    def hoofd_ingave(self, w1, g, n=0, i0=""):
        """3650 INGAVE NIEUWE LIJSTHOOFD GEG: (N1, waarde)."""
        t = self.t
        t.at(21, 0, 80).at(21, 10).p(g)
        y1 = 10 + len(g)
        t.at(21, 0)
        if w1 in (1, 26):
            r = self.ingave(21, y1, 4 if w1 == 26 else 50, alfa=True, i0=i0)
        else:
            t.p(pu(P3S[self.x0], n) if 15 < w1 < 26 else wnum(num(n)))
            r = self.ingave(21, y1, 10, n=n, y3=1 if w1 == 14 else 0,
                            y14=1 if 17 <= w1 <= 21 else 0, y44=5 if w1 in (3, 4, 5, 6, 7, 8, 9, 15) else
                            (1 if 17 <= w1 <= 21 else 0))
        t.at(21, 0, 80)
        return r

    def job1(self):
        t = self.t
        g1 = "    NIEUW"
        while True:
            self.toon_lijsthoofd()
            t.at(19, 0, 80).p("WELK NUMMER TE WIJZIGEN(RET=EINDE): ")
            n1, n = self.ingave(19, 36, 2)
            if n1 <= -20 or n == 0:
                break
            if not isinstance(n, int) or not 1 <= n <= 29:
                continue
            if self.lijsthoofd_nummer(n, g1) == "einde":
                break
        self.wijz_lijsthoofd_art()  # 2240 / 10440
        self.L = 22

    def lijsthoofd_nummer(self, w1, g1):
        """2300 ON W1 GOTO ...; 'einde' = END gedrukt (2220)."""
        t, x0 = self.t, self.x0
        if w1 == 1:
            n1, s = self.hoofd_ingave(1, g1 + "E TEKST : ", i0=self.b4)
            if n1 <= -20:
                return "einde"
            self.b4 = s[:50]
        elif w1 == 2:
            x = t.bewaar_scherm()
            t.kleur("cyaan")
            t.at(12, 31, 49).box(6, 35).at(12, 32).p("STOCKLIJST CODES").at(13, 32, 49)
            for r in range(1, 4):
                t.at(13 + r, 32, 49).p(pu("CD## = ", r - 1), V1[r - 1])
            t.at(17, 31, 49)
            self.wit()
            while True:
                n1, n = self.hoofd_ingave(2, g1 + " GETAL : ", self.c5[1])
                if n1 <= -20:
                    t.herstel_scherm(x)
                    return "einde"
                if n in (0, 1, 2) or n == self.c5[1]:
                    self.c5[1] = n
                    break
            t.herstel_scherm(x)
        elif w1 == 3 or w1 == 15:
            i = 7 if w1 == 3 else 8
            g = g1 + ("E INK.COEF. : " if w1 == 3 else "E EXT.KORT. : ")
            while True:
                n1, n = self.hoofd_ingave(w1, g, self.K1[i])
                if n1 <= -20:
                    return "einde"
                if n == self.K1[i]:
                    break
                if abs(n * 10 ** 5 - round(n * 10 ** 5)) > 1e-6 or n >= 10:
                    continue
                self.K1[i] = n
                self.w7 = 1
                break
        elif 4 <= w1 <= 9:
            i = w1 - 3
            while True:
                n1, n = self.hoofd_ingave(w1, g1 + "E PRIJSCD : ", self.K1[i])
                if n1 <= -20:
                    return "einde"
                if n == self.K1[i]:
                    break
                if abs(n * 10 ** 5 - round(n * 10 ** 5)) > 1e-6 or n >= 10:
                    continue
                self.K1[i] = n
                self.w7 = 1
                break
        elif w1 in (10, 11, 12):
            x = None
            if w1 == 10:
                x = t.bewaar_scherm()
                t.kleur("cyaan")
                t.at(6, 31, 49).box(12, 42).at(6, 38).p("LIJST CODES").at(7, 31, 49)
                for r in range(1, 10):
                    t.at(r + 7, 32, 48).p(pu("CD## = ", r), V[r - 1])
                t.at(17, 32, 48)
                self.wit()
            i3 = self.s5[0] if w1 == 10 else (self.l7 if w1 == 11 else self.l8)
            g = g1 + " GETAL : " if w1 == 10 else g1 + "E CD (0=NEE/1=JA) :"
            while True:
                n1, n = self.hoofd_ingave(w1, g, i3)
                if n1 <= -20:
                    if x:
                        t.herstel_scherm(x)
                    return "einde"
                if n == i3:
                    break
                if w1 == 10 and (n > 999999 or n <= 99999):
                    continue
                if w1 != 10 and n not in (0, 1):
                    continue
                if w1 == 10:
                    self.s5[0] = n
                    self.K = [0] + [(n // 10 ** (6 - x_)) % 10 for x_ in range(1, 7)]
                elif w1 == 11:
                    self.l7 = n
                else:
                    self.l8 = n
                break
            if x:
                t.herstel_scherm(x)
        elif w1 == 13:
            while True:
                n1, n = self.hoofd_ingave(13, g1 + "E TELDATUM (DDMMJJ) : ", self.s5[1])
                if n1 <= -20:
                    return "einde"
                if n == self.s5[1]:
                    break
                if n != 0 and not datum_ok(n):
                    continue
                self.s5[1] = n
                break
        elif w1 == 14:
            x = t.bewaar_scherm()
            r5 = 20
            groepen = self.d.verkoopgroepen()
            while True:
                t.kleur("cyaan")
                t.at(2, 40, 39).box(18, 35).at(2, 41).p("GOEDEREN GROEPSCODES").at(3, 40, 39)
                for r in range(r5, r5 + 16):
                    t.at(4 + (r - 20) % 16, 41, 39).p(pu("CD## = ", r), (groepen[r - 1] if r <= len(groepen) else "")[:25])
                self.wit()
                n1, n = self.hoofd_ingave(14, g1 + "E GROEPSCODE (PAG UP=VOLG): ", self.c5[0])
                if n1 <= -20:
                    t.herstel_scherm(x)
                    return "einde"
                if n1 in (-17, -19):
                    r5 = r5 - 16 if r5 - 16 >= 20 else 84
                    continue
                if n1 in (-16, -18):
                    r5 = r5 + 16 if r5 + 16 <= 98 else 20
                    continue
                if n == self.c5[0]:
                    break
                if 18 <= n <= 98:
                    self.c5[0] = n
                    break
                r5 = r5 - 16 if r5 - 16 >= 20 else 84
            t.herstel_scherm(x)
        elif 16 <= w1 <= 21:
            i = w1 - 15
            while True:
                n1, n = self.hoofd_ingave(w1, g1 + " GETAL : ", self.H4[x0][i - 1])
                if n1 <= -20:
                    return "einde"
                if w1 == 16 and n < 0:
                    continue
                if n == self.H4[x0][i - 1]:
                    break
                if n >= 10 ** 6:
                    continue
                self.H4[x0][i - 1] = n
                if self.e4 != self.e1:
                    n = b2e(n) if self.e4 == 1 else e2b(n)
                self.s4[i - 1] = n
                break
        elif w1 == 26:
            while True:
                n1, s = self.hoofd_ingave(26, g1 + " LIJSTNR : ", i0=self.a4)
                if n1 <= -20:
                    return "einde"
                if s.strip().upper() != self.n0:
                    continue
                self.a4 = s.strip().upper()
                break
        elif w1 in (28, 29):
            i3 = self.a5 if w1 == 28 else self.a6
            while True:
                n1, n = self.hoofd_ingave(w1, g1 + "E CD(0=NEE/1=JA): ", i3)
                if n1 <= -20:
                    return "einde"
                if n == i3:
                    break
                if n not in (0, 1):
                    continue
                if w1 == 28:
                    self.a5 = n
                else:
                    self.a6 = n
                break
        # 22-25, 27: niets (2150 / 2740)
        return None

    def wijz_lijsthoofd_art(self):
        """10440 WIJZ LIJSTHOOFD & ART: gewijzigde prijscodes naar de artikels, dan het lijsthoofd."""
        t = self.t
        h = self.lijst.hoofd
        aantal = 0
        if self.w7 and any(abs(self.K1[x] - self.K0[x]) > 1e-9 for x in range(1, 9)):
            for p3 in range(1, 45):
                self.laad_art(p3)
                if self.A6 == ".":
                    continue
                c4 = h["C4"]
                if all(c4[x - 1] == self.C6[x - 1] or round(self.K1[x] * 10 ** 5) == self.C6[x - 1]
                       for x in range(1, 9)):
                    self.C6 = [round(self.K1[x] * 10 ** 5) for x in range(1, 9)]
                else:
                    t.cls()
                    t.at(0, 0).p("LN: ", wnum(p3), " ", self.A6)
                    t.at(1, 25).p("CD LIJST VOOR WIJZ.").at(1, 46).p("CD ART ").at(1, 55).p("CD LIJST NU ")
                    for x1 in range(1, 9):
                        t.at(2 + x1, 25).p("I" if x1 == 7 else ("E" if x1 == 8 else f"V {wnum(x1)}"))
                        t.at(2 + x1, 30).p(num(self.K0[x1])).at(2 + x1, 45).p(num(self.C0[x1]))
                        t.at(2 + x1, 55).p(num(self.K1[x1]))
                    while True:
                        t.at(15, 0).p("CD'S ARTIKEL IDEM LIJST=RETURN /INDIVIDUEEL WIJZIGEN=2 /NIET WIJZIGEN=1: ")
                        n1, m0 = self.ingave(15, 74, 1, n=3)
                        if n1 <= -20 or m0 in (1, 2, 3):
                            break
                    if n1 <= -20 or m0 == 1:
                        self.schrijf_art(False)
                        continue
                    if m0 == 3:
                        self.C6 = [round(self.K1[x] * 10 ** 5) for x in range(1, 9)]
                    else:
                        afgebroken = False
                        for x2 in range(1, 9):
                            h9 = self.C6[x2 - 1] / 10 ** 5
                            xs = str(x2) if x2 < 7 else ("I" if x2 == 7 else "E")
                            while True:
                                t.at(20, 0, 80).p(f"CD {xs} : ", num(h9))
                                t.at(20, 18).p("BESTAANDE PROM BEHOUDEN=RET / PROM=NIEUW GET : ")
                                n1, n = self.ingave(20, 66, 7, n=h9, y44=5)
                                if n1 <= -20:
                                    afgebroken = True
                                    break
                                if abs(n * 10 ** 5 - round(n * 10 ** 5)) < 1e-6:
                                    break
                            if afgebroken:
                                break
                            self.C6[x2 - 1] = round(n * 10 ** 5)
                        if afgebroken:
                            self.schrijf_art(False)
                            continue
                if self.C0[7] != self.C6[6] / 10 ** 5:  # 10890
                    h9 = self.C6[6] / 10 ** 5
                    self.s4[1] += wround(self.J1 * (h9 - self.C0[7]) * self.P6[0], self.e6)
                    self.s4[7] += wround(self.S6[6] * (h9 - self.C0[7]) * self.P6[0], self.e6)
                self.schrijf_art(False)
                aantal += 1
            h["C4"] = [round(self.K1[x] * 10 ** 5) for x in range(1, 9)]
        self.s5[2] = self.e4 * 10 ** 5 + self.l7 * 10 ** 4 + self.l8 * 10 ** 3 + self.a6 * 10 + self.a5
        self.schrijf_lijst("lijstgegevens gewijzigd (WIJSTLI3 job 1)" + (f", prijscodes doorgevoerd ({aantal} artikels nagekeken)" if aantal else ""))

    # ------------------------------------------------------------------ jobs 2 en 3: boeken (3990)
    def historiek(self, a0):
        """13320 HISTORIEK ARTIKEL: hier alleen in het logboek."""
        if self.v9:
            self.d.log(f"{self.n0}: HISTORIEK lijn {self.p3} ({self.A6}) aantal {-a0} stock {self.J1} (WIJSTLI3 job {self.w0})")

    def job23(self):
        t, x0 = self.t, self.x0
        self.toon_artikel()
        n1 = 0
        if self.w0 == 2:
            while True:
                t.at(21, 0).p("AANTAL VERKOCHT/RET=EINDE : ")
                n1, n = self.ingave(21, 28, 4)
                if n1 <= -20 or n == 0:
                    break
                w1 = n
                while True:
                    t.at(21, 40).p("VERK.CD CD(x.xx) OF PRIJS (xx):")
                    n1, s = self.ingave(21, 71, 9, alfa=True, i0="CD")
                    if n1 <= -20:
                        break
                    s9 = 0
                    s = s.strip().upper()
                    if s.startswith("CD"):
                        s9 = 1
                        s = s[2:]
                    try:
                        w2 = float(s.replace(",", "."))
                    except ValueError:
                        continue
                    break
                if n1 <= -20:
                    break
                if w2 == 0:
                    continue
                self.J1 -= w1
                self.S6[2] += w1
                self.historiek(w1)
                T = self.T(self.H7)
                n7 = wround(w1 * w2 * T * self.P6[0], self.e6) if s9 == 1 else wround(w2 * w1, self.e6)
                self.s4[2] += n7
                n8 = wround(self.P6[4] * w1, self.e6) if self.P6[4] else wround(self.P6[0] * self.C0[7] * w1 * T, self.e6)
                self.s4[1] -= n8
                self.s4[4] += n7 - n8
                break
        else:
            t.at(21, 0).p("AANTAL BINNENGEK/RET=EINDE : ")
            n1, n = self.ingave(21, 29, 4)
            if not (n1 <= -20 or n == 0):
                w1 = n
                if w1 >= self.S7[0]:
                    self.S7[0] = self.S7[1] = self.S7[2] = 0
                else:
                    self.S7[0] -= w1
                self.J1 += w1
                self.historiek(-w1)
                T = self.T(self.H7)
                self.s4[1] += wround(w1 * self.P6[4], self.e6) if self.P6[4] else wround(w1 * self.P6[0] * self.C0[7] * T, self.e6)
                if self.s4[0] != 0 and self.s4[1] > self.s4[0]:
                    t.at(21, 0, 150).p("MAX STOCK 1 WORDT OVERSCHREDEN")
                while True:
                    d1 = int(self.d.datum.strftime("%d%m%y"))
                    t.at(21, 40).p(d1, "LEVERINGSDATUM (DDMMJJ) : ")
                    n1, n = self.ingave(21, 74, 6, n=d1)
                    if n1 <= -20 or n == 0:
                        self.S7[4] = d1
                        break
                    if not datum_ok(n):
                        continue
                    self.S7[4] = n
                    break
        return self.einde_art(n1)

    # ------------------------------------------------------------------ job 4: alle lijstprijzen (4710)
    def job4(self):
        t, x0 = self.t, self.x0
        t.at(1, 0).p("OPSLAG IN % (xx%) OF 0 VOOR NIEUW BEDRAG : ")
        n1, w5 = self.ingave(1, 43, 4)
        aantal = 0
        if n1 > -20:
            i6 = 3
            t1 = t2 = 0.0
            for p3 in range(1, 45):
                self.laad_art(p3)
                if self.A6 == ".":
                    continue
                if w5 == 0:
                    while True:
                        t.at(i6, 0, 80).p(pu("LN: ##! ###############! OUDE PRIJS: ", p3, self.A6))
                        t.p(pu(P3S[x0], self.P7[0]), "! NIEUWE PRIJS : ")
                        n1, n = self.ingave(i6, 67, 7, n=self.P7[0], y44=2)
                        if n1 <= -20 or n != 0:
                            break
                    if n1 > -20:
                        self.P7[0] = n
                        self.H = 3
                        self.P6[0] = self.disp_naar_lijst(n)
                else:
                    i3 = self.P7[0]
                    self.P6[0] = wround(self.P6[0] * (1 + w5 / 100), self.e6)
                    self.P7 = self.lijst_naar_disp(self.P6)
                    t.at(i6, 0, 80).p(pu("LN: ##! ###############! OUDE PRIJS: ", p3, self.A6))
                    t.p(pu(P3S[x0], i3), "! NIEUWE PRIJS : ", pu(P3S[x0], self.P7[0]))
                if self.P6[4]:
                    t1 += wround(self.J1 * self.P6[4], self.e6)
                    t2 += wround(self.S6[6] * self.P6[4], self.e6)
                else:
                    t1 += wround(self.J1 * self.P6[0] * self.C0[7], self.e6)
                    t2 += wround(self.S6[6] * self.P6[0] * self.C0[7], self.e6)
                i6 = i6 + 1 if i6 < 20 else 3
                self.schrijf_art(False)
                aantal += 1
            self.s4[1], self.s4[7] = t1, t2
        self.schrijf_lijst(f"lijstprijzen {'+' + str(w5) + '%' if w5 else 'per lijn'} bij {aantal} artikels (WIJSTLI3 job 4)"
                           if n1 > -20 else None)
        if self.s4[1] > self.s4[0] and self.s4[0] != 0:
            t.at(21, 0, 150).p("MAX STOCK 1 IS OVERSCHREDEN")
        if self.s4[7] > self.s4[6] and self.s4[6] != 0:
            t.at(21, 0, 150).p("MAX STOCK 2 IS OVERSCHREDEN")
        self.L = 22

    # ------------------------------------------------------------------ job 5: alles wijzigen artikel (5140)
    def job5(self):
        t = self.t
        while True:
            self.toon_artikel()
            self.w1 = 0
            t.at(21, 0).p("WELK NR TE WIJZIGEN (RET=EINDE) : ")
            n1, n = self.ingave(21, 34, 2)
            if n == 0 or n1 <= -20:
                break
            if not isinstance(n, int) or not 1 <= n <= 25:
                continue
            if n == 1 and self.c8 == 0:
                continue
            if n in (4, 5):
                continue
            self.w1 = n
            r = self.wijzig5(n)
            if r == "einde":
                n1 = -20
                self.w1 = 0
                break
            self.schrijf_art(f"lijn {self.p3} ({self.A6}) {D1[4]} nr {n} (WIJSTLI3 job 5)")  # 7770
        self.w1 = 0
        return self.einde_art(n1)

    def vraag22(self, tekst, k, y6, n=0, alfa=False, i0="", y44=0, y3=0, y14=0):
        self.t.at(22, 0).p(tekst)
        return self.ingave(22, k, y6, n=n, alfa=alfa, i0=i0, y44=y44, y3=y3, y14=y14)

    def wijzig5(self, w1):
        t, x0 = self.t, self.x0
        g = "NIEUW GETAL : "
        if w1 == 1:
            x = t.bewaar_scherm()
            for r in range(10, 15):
                t.at(r, 20, 28)
            t.at(10, 20).box(5, 28).at(10, 22).p("TYPENR TEKENS").at(12, 22).p("'-' & '/' worden blanco's")
            t.at(13, 22).p("',' wordt '.'")
            while True:
                n1, s = self.vraag22("NIEUW TYPE : ", 13, 20, alfa=True, i0=self.A6)
                if n1 <= -20 or s.strip() not in ("", "."):
                    break
            t.herstel_scherm(x)
            if n1 <= -20:
                return None
            nieuw = s.upper().replace("-", " ").replace("/", " ").replace(",", ".")  # 12450
            if sleutel(nieuw.replace(".", "")) != sleutel(self.A6.replace("-", "").replace("/", "")) or nieuw != self.A6:
                if nieuw.strip() != self.A6.strip():
                    dubbel = [h for h in artindex.zoek(sleutel(nieuw)) if h[0] == sleutel(nieuw)
                              and not (h[1] == self.n0 and h[2] == self.p3)]
                    if dubbel:
                        t.at(22, 0, 80).p(f"ARTIKEL: {nieuw} BESTAAT REEDS OP LIJST/LIJN : {dubbel[0][1]}/ {dubbel[0][2]}")
                        self.ingave(22, 74, 1, alfa=True, i0=" ")
                        return None
                    self.A6 = nieuw[:20]
                    self.H = 3
            n1, s = self.vraag22("NIEUW TYPE LEVERANCIER : ", 25, 20, alfa=True, i0=self.A7 if self.A7.strip() else ".")
            if n1 <= -20:
                return None
            s = s.strip() or "."
            if s != self.A7:
                self.A7 = s[:20]
                self.H = 3
            return None
        if w1 == 2:
            n1, s = self.vraag22("NIEUWE OMSCHRIJVING : ", 22, 50, alfa=True, i0=self.B6)
            if n1 <= -20:
                return "einde"
            self.B6 = s[:50]
            self.H = 3
            return None
        if w1 == 3:
            while True:
                t.at(22, 0).p(pu(P3S[x0], self.P7[0]), "     NIEUWE PRIJS : ")
                n1, n = self.ingave(22, 33, 7, n=self.P7[0], y44=2)
                if n1 <= -20:
                    return "einde"
                if n == 0 or n > 99999:
                    continue
                break
            if n != self.P7[0]:
                self.P7[0] = n
                p8 = self.disp_naar_lijst(n)
                if self.P6[4] == 0:
                    self.s4[1] += wround(self.J1 * (p8 - self.P6[0]) * self.C0[7], self.e6)
                    self.s4[7] += wround(self.S6[6] * (p8 - self.P6[0]) * self.C0[7], self.e6)
                self.P6[0] = p8
            self.bereken()
            self.H = 3
            return None
        if w1 == 25:
            n1, s = self.vraag22("NIEUWE LEV. KORTINGGRP: ", 24, 4, alfa=True, i0=self.H6s[:4])
            if n1 <= -20:
                return "einde"
            self.H6s = (s[:4].ljust(4) + self.H6s[4:])[:8]
            return None
        if w1 in (20, 21, 23, 24):
            if self.m2 in (1, 2) and w1 == 23 or self.m2 == 1:
                # 7100 plaatsingsprijs (M2=1 OR (M2=2 AND W1=23) zoals de bron)
                h0 = self.H6pl[x0]
                t.at(22, 0).p(h0).at(22, 20).p(g)
                n1, h0 = self.ingave(22, 34, 6, n=h0)
                if n1 <= -20:
                    return "einde"
                self.P6[2] = self.disp_naar_lijst(h0)
                self.bereken()
                return None
            x = None
            if w1 == 24:
                x = self.t.bewaar_scherm()
                t.kleur("cyaan")
                t.at(5, 31, 49).box(12, 42).at(5, 38).p("ARTIKEL CODES").at(6, 31, 49)
                for r in range(1, 11):
                    t.at(r + 6, 32, 48).p(pu("CD## = ", r - 1), V2[r - 1])
                self.wit()
            n = self.U5 if w1 == 24 else (self.S6[5] if w1 == 23 else self.S6[w1 - 18])
            t.at(22, 0).p(n).at(22, 20).p(g)
            n1, n = self.ingave(22, 34, 6, n=n)
            if x:
                t.herstel_scherm(x)
            if n1 <= -20:
                return "einde"
            if w1 == 24:
                self.U5 = n
            elif w1 == 23:
                self.S6[5] = n
            else:
                self.S6[w1 - 18] = n
            return None
        if w1 in (16, 17, 18, 19):
            n = self.S7[4] if w1 == 19 else self.S7[w1 - 16]
            gg = g[:12] + "(DDMMJJ): " if w1 in (17, 19) else g
            while True:
                t.at(22, 0).p(n).at(22, 20).p(gg)
                n1, nn = self.ingave(22, 41 if w1 in (17, 19) else 34, 6, n=n)
                if n1 <= -20:
                    return "einde"
                if w1 in (17, 19) and nn != 0 and not datum_ok(nn):
                    continue
                break
            if w1 == 19:
                self.S7[4] = nn
            else:
                self.S7[w1 - 16] = nn
            return None
        if w1 in (12, 13, 14, 15):
            w6 = self.S6[4] if w1 == 12 else (self.S6[17] if w1 == 13 else self.S6[w1 - 14])
            t.at(22, 0, 80).p(w6).at(22, 20).p(g)
            n1, n = self.ingave(22, 34, 5, n=w6, y14=1 if w1 == 14 else 0)
            if n1 <= -20:
                return "einde"
            if n == w6:
                return None
            if w1 == 14:
                a0 = self.S6[0] - n
                if self.j0 == 1:
                    self.s4[1] += wround((n - self.S6[0]) * self.P6[0] * self.C0[7], self.e6)
                self.S6[0] = n
                if self.j0 == 1:
                    self.J1 = self.S6[0]
                    self.historiek(a0)
            elif w1 == 12:
                self.S6[4] = n
            elif w1 == 13:
                self.S6[17] = n
            else:
                self.S6[1] = n
            return None
        if w1 in (6, 7, 8, 9, 10, 11, 22):
            if w1 == 6:
                return None  # 7450: btw-code niet te wijzigen
            r5 = 1
            while True:
                x = None
                if w1 in (9, 10, 11):
                    x = t.bewaar_scherm()
                    if w1 == 9:
                        self.toon_recupel(r5)
                    elif w1 == 10:
                        t.kleur("cyaan")
                        t.at(4, 38, 41).box(11, 37).at(4, 38).p("  BEBAT CODE")
                        for r in range(1, 10):
                            t.at(r + 5, 38, 39).p(pu("  CD##=", r))
                            t.p(pu(P4S[x0], wround(self.u0 * r * (1 + self.btw(self.H6)), self.e2)), "  ", r, " Batterij(en)")
                        self.wit()
                    else:
                        t.kleur("cyaan")
                        t.at(4, 38, 41).box(4, 37).at(4, 38).p("  AUTEURRECHT CODE")
                        for r in range(1, 3):
                            t.at(r + 5, 38, 39).p(pu("  CD##=", r), pu("##.## %", wround(1.5 * r, self.e2)))
                        self.wit()
                n = {7: self.H7, 8: self.H8, 9: self.U7 * 100 + self.U1, 10: self.U3, 11: self.U4, 22: self.U2}[w1]
                t.at(22, 0, 79).p(n).at(22, 21).p(g)
                y6 = 6 if w1 == 22 else (3 if w1 in (8, 9) else 1)
                n1, n = self.ingave(22, 34, y6, n=n, y3=1 if w1 == 9 else 0)
                if x:
                    t.herstel_scherm(x)
                if n1 <= -20:
                    return "einde"
                if w1 == 9 and n1 in (-17, -19):
                    r5 -= 20
                    if r5 <= 0:
                        r5 = max(1, int((self.r002() - 20) / 20) * 20 + 21)
                    continue
                if w1 == 9 and n1 in (-16, -18):
                    r5 += 20
                    if r5 > self.r002():
                        r5 = 1
                    continue
                if w1 == 22 and n != 0 and not 20000 <= n <= 20999:
                    continue
                break
            if w1 == 7:
                self.H7 = n or 1
            elif w1 == 8:
                self.H8 = n
            elif w1 == 9:
                self.U1 = n % 100
                self.U7 = n // 100 or 1
            elif w1 == 10:
                self.U3 = n
            elif w1 == 11:
                self.U4 = n
            else:
                self.U2 = n
            if w1 in (7, 9):
                self.bereken()
            return None
        return None

    def recupel_codes(self):
        """18090 RECUPEL GEGEVENS: de codes met een bedrag in kolom R11."""
        uit = []
        for r in range(1, 100):
            if self.R00(r, self.r11) != 0:
                uit.append((r, self.R00(r, 1), self.R00(r, 2), self.r00s[r - 1]))
        return uit

    def r002(self):
        return len(self.recupel_codes()) + 1

    def toon_recupel(self, r5):
        """20290 DISPLAY RECUPELCD."""
        t, x0 = self.t, self.x0
        codes = self.recupel_codes()
        r002 = len(codes) + 1
        t.kleur("cyaan")
        t.at(4, 0, 80).box(12, 79).at(4, 0).p("  RECUPELCODE  (X keer XX)     ")
        for r in range(r5, r5 + 10):
            if r >= r002:
                break
            code, a1, a2, txt = codes[r - 1]
            ln1 = 5 + (r - 21) % 10
            t.at(ln1, 0, 80).p(pu(" CD##=", code), pu(P4S[x0], self.rb0(a1 if self.r11 == 1 else a2)), " ", txt[:24])
            if r + 10 < r002:
                code, a1, a2, txt = codes[r + 9]
                t.at(ln1, 40).p(pu("CD##=", code), pu(P4S[x0], self.rb0(a1 if self.r11 == 1 else a2)), " ", txt[:26])
        t.at(15, 0, 80)
        self.wit()

    # ------------------------------------------------------------------ jobs 6 en 7: promoties (7810)
    def job67(self):
        t, x0 = self.t, self.x0
        if self.w0 == 6:
            n1 = 0
            while True:
                self.toon_artikel()
                t.at(21, 0, 79)
                for x2 in range(1, 7):
                    x3 = (x2 - 1) * 13
                    t.at(21, x3).p(x2).at(21, x3 + 3).p(num(self.C0[x2])).at(21, x3 + 2).p("=")
                t.at(22, 0, 79).p(0).at(22, 5).p("WELKE PRIJSCD ALS PROMOTIE (EINDE =RETURN): ")
                n1, n = self.ingave(22, 49, 1, n=0)
                if n1 <= -20 or n == 0:
                    break
                if not 1 <= n <= 6:
                    continue
                x2 = n
                while True:
                    t.at(22, 0, 80).p(num(self.C0[x2])).at(22, 10).p("NIEUWE CODE (x.xxxxx): ")
                    n1, n = self.ingave(22, 33, 7, n=self.C0[x2], y44=5)
                    if n1 <= -20:
                        break
                    if abs(n * 10 ** 5 - round(n * 10 ** 5)) > 1e-6 or n >= 10:
                        continue
                    break
                if n1 <= -20:
                    break
                self.C0[x2] = n
                self.H = 3
                self.C6[x2 - 1] = round(n * 10 ** 5)
                self.bereken()
                self.promo()
            self.w1 = 0
            self.schrijf_art()
            self.toon_artikel()
            t.at(0, 60).p(D1[self.w0 - 1])
            return self.c8 == 1
        # 8190 inkooppromotie
        self.toon_artikel()
        n1 = 0
        while True:
            t.at(21, 0).p("INKOOPCODE =1 /PROMOTIEPRIJS =2 /NETTOPRIJS = 3 /EXTRA KORTING = 4 : ")
            n1, n = self.ingave(21, 69, 1)
            if n == 0 or n1 <= -20:
                break
            if n not in (1, 2, 3, 4):
                continue
            l3 = n
            vraag = l3
            while True:
                if vraag == 1:
                    i3 = self.C0[7]
                    t.at(21, 0, 80).p(num(i3)).at(21, 10).p("NIEUWE INKOOPCODE (x.xxxxx) : ")
                    n1, n = self.ingave(21, 40, 7, n=i3, y44=5)
                elif vraag == 2:
                    i3 = self.P7[0]
                    t.at(21, 0, 80).p(pu(P3S[x0], i3)).at(21, 20).p("GEEF PROMOTIE LIJSTPRIJS (99= ANULEREN PROMOTIE) : ")
                    n1, n = self.ingave(21, 71, 6, n=i3, y44=2)
                elif vraag == 3:
                    i3 = self.P7[4]
                    t.at(21, 0, 80).p(pu(P3S[x0], i3)).at(21, 20).p("GEEF NETTO INKOOPPRIJS (99= ANULEREN NETTOPRS) : ")
                    n1, n = self.ingave(21, 69, 7, n=i3, y44=2)
                else:
                    i3 = self.C0[8]
                    t.at(21, 0, 80).p(num(i3)).at(21, 10).p("NIEUWE EXTRA KORT (x.xxxxx) : ")
                    n1, n = self.ingave(21, 40, 7, n=i3, y44=5)
                if n1 <= -20 or n == i3 or n == 0:
                    break
                T = self.T(self.H7)
                n7 = 0
                vraag = l3
                if l3 == 4:  # 8440: alleen gecontroleerd, niet bewaard (zoals de bron)
                    if abs(n * 10 ** 5 - round(n * 10 ** 5)) > 1e-6 or n >= 10:
                        continue
                    break
                if l3 == 1:
                    if abs(n * 10 ** 5 - round(n * 10 ** 5)) > 1e-6 or n >= 10:
                        continue
                    if self.P6[4] == 0:
                        n7 = self.P6[0] * wround((n - self.C0[7]) * T, self.e6)
                    self.C6[6] = round(n * 10 ** 5)  # 8840: staat na het IF en gebeurt dus altijd
                elif l3 == 3:
                    if n == 99:
                        if self.P6[4] == 0:
                            vraag = 2  # 8590 IF P6(5)=0 THEN 8310: de vraag van de promotieprijs (zoals global5)
                            continue
                        n7 = wround(self.P6[0] * T * self.C0[7], self.e6) - self.P6[4]
                        self.P6[4] = 0
                    else:
                        n = self.disp_naar_lijst(n)
                        n7 = n - self.P6[4] if self.P6[4] else n - wround(self.P6[0] * T * self.C0[7], self.e6)
                        self.P6[4] = n
                    self.P7 = self.lijst_naar_disp(self.P6)
                else:  # l3 == 2
                    if n == 99:
                        if self.P6[1] == 0:
                            vraag = 2
                            continue
                        if self.P6[4] == 0:
                            n7 = wround((self.P6[1] - self.P6[0]) * T * self.C0[7], self.e6)
                        self.P6[0], self.P6[1] = self.P6[1], 0
                    else:
                        n = self.disp_naar_lijst(n)
                        if self.P6[4] == 0:
                            n7 = wround((n - self.P6[0]) * T * self.C0[7], self.e6)
                        self.P6[1], self.P6[0] = self.P6[0], n
                    self.P7 = self.lijst_naar_disp(self.P6)
                self.s4[1] += wround(self.J1 * n7, self.e6)  # 8880
                self.s4[7] += wround(self.S6[6] * n7, self.e6)
                self.H = 3
                self.bereken()
                if l3 in (1, 2):
                    self.promo()
                self.toon_artikel()
                if l3 == 1:
                    continue
                break
            break
        self.w1 = 0
        return self.einde_art(n1, toon=False)

    # ------------------------------------------------------------------ job 8: bestellingen (9080)
    def job8(self):
        t = self.t
        self.toon_artikel()
        n1 = 0
        while True:
            t.at(21, 0).p("AANTAL BESTELD/RET=EINDE : ")
            n1, w2 = self.ingave(21, 27, 2)
            if n1 <= -20 or w2 == 0:
                break
            terug = False
            while True:
                w3 = int(self.d.datum.strftime("%d%m%y"))
                t.at(21, 32).p(w3).at(21, 40).p("BESTELDATUM (DDMMJJ) : ")
                n1, n = self.ingave(21, 62, 6, n=w3, y3=1)
                if n1 <= -20:
                    break
                if n == 0:
                    terug = True
                    break
                if not datum_ok(n):
                    continue
                w3 = n
                t.at(22, 0).p(0).at(22, 10).p("BESTELCODE : ")
                n1, w4 = self.ingave(22, 23, 4)
                if n1 <= -20:
                    break
                if w4 == 0:
                    continue
                self.S7[0] += w2
                self.S7[1] = w3
                self.S7[2] = w4
                break
            if terug:
                continue
            break
        self.w1 = 0
        self.schrijf_art()
        self.toon_artikel()
        t.at(0, 60).p(D1[self.w0 - 1])
        return self.c8 == 1

    # ------------------------------------------------------------------ job 11: stock per lijst (14240)
    def job11(self):
        t = self.t
        t.at(0, 45).p(self.b4)
        t.at(1, 40).p("OUDE STOCK").at(1, 65).p("NIEUWE STOCK")
        t1 = 0.0
        ln = self.L
        gewijzigd = 0
        for p3 in range(1, 45):
            self.laad_art(p3)
            if self.A6.startswith("."):
                continue
            t.at(ln, 0, 80).p(pu("LN: ##! #################### !       -####", p3, self.A6, self.S6[0]))
            t.at(ln, 70)
            a0 = 0
            n1, n = self.ingave(ln, 70, 4, n=self.S6[0], y14=1)
            if n1 > -20 and n != self.S6[0]:
                a0 = -(n - self.J1)
                self.J1 = n
            if self.P6[4]:
                t1 += wround(self.J1 * self.P6[4], self.e6)
            else:
                t1 += wround(self.J1 * self.P6[0] * self.C0[7], self.e6)
            self.schrijf_art(False)
            if a0 != 0:
                gewijzigd += 1
                self.historiek(a0)
            ln = ln + 1 if ln < 20 else 2
        self.s4[1] = t1
        self.s5[1] = int(self.d.datum.strftime("%d%m%y"))
        self.schrijf_lijst(f"stock per lijst: {gewijzigd} lijnen gewijzigd (WIJSTLI3 job 11)")
        if self.s4[1] > self.s4[0] and self.s4[0] != 0:
            t.at(21, 0, 150).p("MAX STOCK 1 WORDT OVERSCHREDEN")
        self.L = 22

    # ------------------------------------------------------------------ job 12: vaste verkoopprijs (14510)
    def job12(self):
        t = self.t
        self.toon_artikel()
        while True:
            t.at(21, 0).p(num(self.P7[3])).at(21, 10)
            t.p("NIEUWE VASTE VERKOOPPRS EXCL BTW & RECUPEL (0=ANNULEREN) : ")
            n1, n = self.ingave(21, 69, 7, n=self.P7[3], y44=2)
            if n1 <= -20:
                break
            if n > 99999:
                continue
            self.P7[3] = n
            self.P6[3] = self.disp_naar_lijst(n)
            self.bereken()
            self.toon_artikel()
            break
        self.schrijf_art()
        if n1 <= -20:
            return True
        t.at(0, 60).p(D1[self.w0 - 1])
        return self.c8 == 1


def start(t, d):
    Wijz(t, d).run()
