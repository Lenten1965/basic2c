"""
AF/BH - BTW-AANGIFTE (BTWAAN4, D52, "opmaken BTW aangifte - ALAIN - 'BTWAAN4' - NR 10 - MENU.AF").

Job 1 (BTW-aangifte bij het afsluiten van de maand): UFAKAmjj (D23, moet afgesloten zijn: U(26) <= 0) en
IFAKAmjj (D22, I(25) <= 0), de nog niet geboekte kastotalen (incl. btw; standaard uit AKAS001/002 op D23)
worden als lijn met code 92 in het financieel dagboek (FINBKA0/1, D18) geboekt en bij U(21..24) opgeteld
(werkkopie). Daarna herzieningen en vorig tegoed, de aangifte op papier, de controles van de roosters, het
XML-bestand J:\\BTW\\XML\\JJJJ\\BTWmmj.XML en (als er intracommunautaire leveringen zijn) de listing
J:\\BTW\\XML\\JJJJ\\INTRA-MMJJJJ.XML.
Job 2 (kasresultaten): alleen de kastotalen boeken.
A9 = 1 (keten maandafsluiting) en A9 = 2 (btw-proefaangifte, met U() en I() van UFAKBOEK/INKFAKBK) via
`aangifte(...)`; enkel dan wordt de afdruk gearchiveerd als J:\\BTW\\JJJJ\\AANGIFTE-mmj.TXT (zoals global5:
vanuit het menu staat PRINTER.TXT in overschrijfmodus en wordt er niet gearchiveerd).
Een STOP van global5 (fout in een rooster, negatief vak, ...) stopt het programma met de melding.
"""
import math
import os

from .. import config
from ..gemeen import kies_uitvoer, lever_af, pus, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc, relatie, ufact
from ..wangbestand import pack, unpack
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E2 = 2
E6 = 62
P_ = "EURO"
L0 = "*" * 65
L01 = "-" * 65
P1_ = "##### ##.#%  -#,###,###.##   #### ##.#%  -#,###,###.##"
P2_ = "###########  -#,###,###.##   ##########  -#,###,###.##"
P3_ = "           #############   ##.#%   #############    -#,###,###.##"
P4_ = "           ###################     ### ##           -#,###,###.##"
P5_ = "           #####################   #############    -#,###,###.##"
P6_ = "           ######################     -#,###,###.## -#,###,###.##"
DECLARANT = ("<ns2:Declarant>", "<VATNumber>0519841707</VATNumber>", "<Name>DHOLLANDER A.</Name>",
             "<Street>ST.PIETERSKAAI 16</Street>", "<PostCode>8000</PostCode>", "<City>BRUGGE</City>",
             "<CountryCode>BE</CountryCode>", "<EmailAddress>boekhouding@dhollander.be</EmailAddress>",
             "<Phone>050318056</Phone>", "</ns2:Declarant>")
XML_VAKKEN = (6, 1, 2, 3, 44, 45, 46, 47, 48, 49, 54, 55, 56, 57, 12, 61, 62, 63, 64)
XML_VAKKEN2 = (81, 82, 83, 84, 85, 86, 87, 88, 91)


class Stop(Exception):
    """STOP in global5."""


def _e2b(v):
    return wround(v * E0, 0)


def _b2e(v):
    return wround(v / E0, 2)


def _munt(lst, van, tot, e):
    """MAT X=Y: IF E=E1 ... : IF E=0 THEN (BFR->EURO) ELSE (EURO->BFR)."""
    x = list(lst)
    if e != E1:
        for v in range(van, tot + 1):
            x[v] = _b2e(x[v]) if e == 0 else _e2b(x[v])
    return x


def g_str(g, gf0=1, g0=1):
    """GETAL --> STRING (8640)."""
    if gf0 == 1:
        if g0 == 1:
            s = f"{abs(int(round(g))):011d}"
            r = s[1:].lstrip("0")
            return r if r else s
        return ("-" if g < 0 else "+") + (f"{abs(int(round(g)))}")
    s = f"{abs(g):.2f}".lstrip("0")
    if g0 == 2 and g < 0:
        s = "-" + s
    return "0" + s if s.startswith(".") else s


class Aangifte:
    def __init__(self, t, d1, a9=0, u=None, i=None):
        self.t, self.d1, self.a9 = t, int(d1), a9
        self.m1 = self.d1 // 100 % 100
        self.j1 = self.d1 % 10
        self.m = self.m1 * 10 + self.j1
        jj = self.d1 % 100
        self.j2 = 2000 + jj if jj < 80 else 1900 + jj
        self.nd = f"{self.j2:04d}"
        self.m1s = f"{self.m:03d}"
        self.b9 = 2 if self.j2 * 100 + self.m1 < 199601 else 1
        w = open_platter("D11").getallen("NBTWCD")
        self.b9v = [None] + [x for x in w if isinstance(x, float)][:50]
        self.b9s = [None] + [x.decode("latin-1") for x in w if isinstance(x, (bytes, bytearray))][:50]
        self.u = [None] + list(u[:28]) if u is not None else None
        self.i = [None] + list(i[:28]) if i is not None else None
        self.o = Druk()
        self.c0 = [0.0] * 100
        self.k01 = 0
        self.h1 = self.h2 = self.h3 = self.h4 = self.h5 = self.h6 = self.h7 = self.h8 = 0.0
        self.s5 = self.s6 = 0.0
        self.bestanden = []

    def btw(self, k):
        return self.b9v[(self.b9 - 1) * 10 + k]

    def btws(self, k):
        return self.b9s[(self.b9 - 1) * 10 + k]

    # --------------------------------------------------------------- gegevens
    def kasboek(self):
        """OPHALEN KASBOEK-GEGEVENS (6090): AKAS001/002 op D23, vanaf het tweede record."""
        k0 = [0.0] * 11
        naam = f"AKAS{2 if self.m1 % 2 == 0 else 1:03d}"
        p = open_platter("D23")
        b, e = p.catalogus()[naam]
        try:
            _, s = p.waarden(b)
            while s <= e:
                s0, s = p.waarden(s)
                s1 = [None] + list(s0[:10])
                s1 = _munt(s1, 4, 10, int(s1[3]))
                k0[1] += s1[4]
                k0[2] = 0
                k0[3] += s1[5]
                k0[4] += s1[6]
                k0[5] = 0
        except ValueError:
            pass
        return k0

    def kas_ingeven(self, k0):
        """INGEVEN NOG NIET GEBOEKTE KAS TOTALEN (1870-1950)."""
        t = self.t
        k1 = [0.0] * 5
        t.cls()
        t.at(0, 10).p("INGEVEN NOG NIET GEBOEKTE KAS TOTALEN -ALAIN-")
        t.at(2, 10).p(f"KASGEGEVENS : IN TE GEVEN BEDRAGEN ZIJN IN {P_} EN INCLUSIEF BTW !!!")
        i0 = 1
        while i0 <= 4:
            i00 = 8 if i0 == 4 else i0
            i1 = self.btw(i00)
            k1[i0] = wround(k0[i0] * (1 + i1), E2)
            while True:
                t.at(4 + i0, 0).p(wnum(k1[i0]))
                t.at(4 + i0, 10).p("INK KAS " + self.btws(i00))
                t.at(4 + i0, 25)
                v = t.getal(" : ", 12, leeg=k1[i0])
                if isinstance(v, (int, float)):
                    break
            k1[i0] = float(v)
            if k1[i0] < 0:
                i0 = max(i0 - 1, 1)
                continue
            self.u1[20 + i0] += wround(k1[i0] / (1 + i1), E2)
            i0 += 1
        return k1

    def kas_boeken(self, k1):
        """Boeken kasbedragen in het financieel dagboek en UFAKA (1990-2430)."""
        k2s = k1[1] + k1[2] + k1[3] + k1[4]
        if k2s == 0:
            return
        e3 = self.e3
        k2 = list(k1)
        if e3 != E1:
            for v in range(1, 5):
                k2[v] = _e2b(k2[v]) if e3 == 0 else _b2e(k2[v])
        b_naam, a4 = ("FINBKA0", 24900) if self.d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        b = [None] + [float(x) for x in dc("D18", b_naam)[:40]]
        if not (int(b[1]) % 100 == self.d1 % 100 and b[5] > 0):
            raise Stop("Fout in jaartal datum")
        l4 = int(b[3]) % 1000 // 10 + a4
        l5 = int(b[3]) % 10
        p = open_platter("D18")
        velden, _ = p.waarden(l4)
        velden = list(velden)
        d = [None] + unpack(velden[l5], 7, True)
        d[1], d[2], d[3], d[4], d[5], d[6] = b[3], self.m, self.d1, 92, k2s, 1  # D9 = 1: euro
        d[5] = d[5] * 100
        velden[l5] = pack(d[1:7], 7, True)
        schrijf_da("D18", l4, velden, f"BTWAAN4 kas {b_naam} lijn {int(b[3])}")
        b[3] += 1
        schrijf_dc("D18", b_naam, [float(x) for x in b[1:41]], f"BTWAAN4 {b_naam}")
        u = self.u_file
        for i in range(1, 5):
            i00 = 8 if i == 4 else i
            u[20 + i] += wround(k2[i] / (1 + self.btw(i00)), E2)
        schrijf_dc("D23", self.m_naam, [float(x) for x in u[1:29]], f"BTWAAN4 {self.m_naam}")

    def herzieningen(self):
        t = self.t
        t.cls()
        while True:
            t.at(0, 0)
            h = t.getal("HERZIENINGEN (JA = 1 / NEE = 0) : ", 3)
            if isinstance(h, (int, float)):
                break
        if h == 1:
            t.at(2, 0).p("NEG=AFTREKBAAR")
            for r, tekst, attr in ((4, "ONTOEREIKENDE HEFFING IN " + P_ + " VASTGESTELD DR DE AANGEVER : ", "h1"),
                                   (5, "BTW IN " + P_ + " WAARVAN DE AANGEVER TERUGGAVE KAN KRIJGEN : ", "h2"),
                                   (6, "HERZIENINGEN IN " + P_ + " VAN DE AFTREK : ", "h3"),
                                   (7, "REGULARISATIE IN " + P_ + " INGEVOLGE ADMINISTRATIEVE BESLISSINGEN : ", "h4")):
                while True:
                    t.at(r, 0)
                    v = t.getal(tekst, 12)
                    if isinstance(v, (int, float)):
                        break
                setattr(self, attr, float(v))
        while True:
            t.at(11, 0)
            v = t.getal("GEEF VORIG TE GOED IN " + P_ + " : ", 12)
            if isinstance(v, (int, float)):
                break
        self.h6 = float(v)

    # --------------------------------------------------------------- afdruk
    def afdruk(self):
        """2770-3940."""
        o, u1, i1, c0 = self.o, self.u1, self.i1, self.c0
        self.k01 = 1
        o.t("\x0e")
        if self.a9 == 2:
            o.t("PROEF ")
        o.p("BTWAANGIFTE-ALAIN")
        o.p("MAAND", wnum(self.m), "     ALLE BEDRAGEN IN ", P_)
        b = wround(u1[21] * self.btw(1), E2) + wround(u1[22] * self.btw(2), E2) + wround(u1[23] * self.btw(3), E2)
        b7 = u1[9] + b
        o.p(L0)
        o.p(pus(P1_, "GOED ", self.btw(6), u1[7]))
        for i0 in range(1, 4):
            x = self.btw(i0)
            o.p(pus(P1_, "GOED ", x * 100, u1[i0 + 1], "KAS ", x * 100, u1[20 + i0]))
        o.p(pus(P2_, "GOED KB 0%", u1[6]))
        o.p(pus(P2_, "GOED EG 0%", u1[5]))
        o.p(pus(P1_, "GOED", "NEG0", u1[8], "KAS ", "0", u1[24]))
        o.p(pus(P2_, "TOT BTW", b7, "        ", " "))
        o.p(L0)
        c0[1], c0[2], c0[3], c0[6] = u1[2] + u1[21], u1[3] + u1[22], u1[4] + u1[23], u1[7] + u1[24]
        o.p("KADER II")
        for k, vak in ((6, 0), (1, 1), (2, 2), (3, 3)):
            o.p(pus(P3_, "TOT GOEDEREN ", self.btw(k) * 100, f"VAK {vak:02d}  ", c0[k]))
        c0[45], c0[46], c0[47] = u1[6], u1[5], u1[8]
        o.p(pus(P5_, "TOT GOED KB 0%", "VAK 45", c0[45]))
        o.p(pus(P5_, "TOT GOED EG 0%", "VAK 46", c0[46]))
        o.p(pus(P5_, "TOT GOED NEG 0%", "VAK 47", c0[47]))
        c0[48] = -u1[15]
        c0[49] = -u1[12] - u1[13] - u1[14] - u1[16] - u1[17] - u1[18]
        o.p(pus(P5_, "EIGEN KN EG 0%", "VAK 48", c0[48]))
        o.p(pus(P5_, "EIGEN KN ANDERE", "VAK 49", c0[49]))
        o.p(L01)
        c0[81], c0[82], c0[83] = i1[6] + i1[18], i1[7] + i1[19], i1[8] + i1[20]
        o.p("KADER III")
        o.p(pus(P5_, "GOEDEREN", "VAK 81", c0[81]))
        o.p(pus(P5_, "KOSTEN", "VAK 82", c0[82]))
        o.p(pus(P5_, "BEDRIJFSMID.", "VAK 83", c0[83]))
        c0[84] = -i1[22]
        c0[85] = -i1[18] - i1[19] - i1[20]  # 250416
        o.p(pus(P5_, "CREDITNOTA INTRA COM", "VAK 84", c0[84]))
        o.p(pus(P5_, "ANDERE CREDIT NOTAS", "VAK 85", c0[85]))
        c0[86], c0[87] = i1[10] + i1[22], i1[11] + i1[23]
        o.p(pus(P5_, "BEDRAG INTRA COM", "VAK 86", c0[86]))
        o.p(pus(P5_, "BEDRAG 0%KB", "VAK 87", c0[87]))
        o.p(L01)
        c0[54], c0[55], c0[56] = b7, i1[16] + i1[28], i1[15] + i1[27]
        o.p("KADER IV")
        o.p(pus(P5_, "VERSCHULD BTW", "VAK 54", c0[54]))
        o.p(pus(P5_, "VERSCHULD BTW EG 0%", "VAK 55", c0[55]))
        o.p(pus(P5_, "VERSCH BTW KB 0%", "VAK 56", c0[56]))
        i1[24], u1[19], u1[20] = -i1[24], -u1[19], -u1[20]
        c0[61], c0[63] = self.h1 + self.h3 + self.h4, i1[24]
        o.p(pus(P5_, "HERZ TE BET BTW :", "VAK 61", c0[61]))
        o.p(pus(P5_, "INKOM.KN", "VAK 63", c0[63]))
        s1 = c0[54] + c0[55] + c0[56] + c0[61] + c0[63]
        o.p(pus(P5_, "TOT VERSCH BTW", "VAK XX", s1))
        o.p(L01)
        c0[12], c0[62], c0[64] = i1[12], self.h2 + self.h3 + self.h4, u1[19] + u1[20]
        o.p("KADER V")
        o.p(pus(P5_, "AFTREKB BTW", "VAK 59", c0[12]))
        o.p(pus(P5_, "HERZ TE GOED BTW:", "VAK 62", c0[62]))
        o.p(pus(P5_, "UITG. KN", "VAK 64", c0[64]))
        s2 = c0[12] + c0[62] + c0[64]
        o.p(pus(P5_, "TOT AFTR BTW", "VAK YY", s2))
        o.p(L01)
        n3, n3s, s3 = 71, "VAK 71", s1 - s2
        if not s1 > s2:
            n3, n3s, s3 = 72, "VAK 72", s2 - s1
        self.s1, self.s2, self.s3 = s1, s2, s3
        o.p("KADER VI")
        o.p(pus(P5_, "SALDO", n3s, s3))
        o.p(L01)
        o.p("KADER VII")
        v3 = 0  # 3690: GOTO 3750
        o.p(L01)
        o.p("EINDAFREKENING")
        o.p(pus(P4_, "MAANDSALDO", "VAK", n3, s3))
        o.p(pus(P5_, "VORIGE TEGOEDEN", "RECHTS", self.h6))
        if n3 == 71:
            self.s5 = s3 + v3
        else:
            self.s6 = s3
        self.s6 = self.s6 + self.h5 + self.h6
        s5, s6 = self.s5, self.s6
        o.p(pus(P6_, "TOTALEN", s5, s6))
        n4s, s8, s7 = "LINKS", s6, s5 - s6
        if not s5 > s6:
            n4s, s8, s7 = "RECHTS", s5, s6 - s5
        o.p(pus(P5_, "KLEINSTE TOTAAL", n4s, s8))
        o.p(pus(P5_, "EINDRESULTAAT", n4s, s7))
        b4 = (b7 - wround(c0[1] * self.btw(1), E2) - wround(c0[2] * self.btw(2), E2)
              - wround(c0[3] * self.btw(3), E2))
        b4 = round(b4, 10)  # BCD-rekenen van de Wang: geen binaire restjes
        o.t("VERSCHIL BTW : ").komma().p(wnum(b4))
        o.p(L0)
        o.hx("\f")

    def controles(self):
        """CONTROLES (5790)."""
        c0, x = self.c0, self.btw
        if (c0[1] != 0 or c0[2] != 0 or c0[3] != 0) and c0[54] == 0 or \
                c0[1] == 0 and c0[2] == 0 and c0[3] == 0 and c0[54] != 0:
            raise Stop("FOUT IN ROOSTER 1 OF 2 OF 3 OF 54 ")
        if c0[56] == 0 and c0[57] == 0 and c0[87] != 0:
            raise Stop("FOUT IN ROOSTER 56 OF 57 OF 87")
        if c0[86] != 0 and c0[55] == 0:
            raise Stop("FOUT IN ROOSTER 86 OF 55")
        if c0[65] != 0 or c0[66] != 0:
            raise Stop("FOUT IN ROOSTER 65 OF 66")
        if c0[91] != 0 and self.m1 != 12:
            raise Stop("FOUT IN ROOSTER 91")
        if abs(wround(c0[1] * x(1), E2) + wround(c0[2] * x(2), E2) + wround(c0[3] * x(3), E2) - c0[54]) > E6:
            raise Stop("FOUT IN ROOSTER 54")
        if abs(wround(c0[86] * x(3), E2) - c0[55]) > E6:
            raise Stop("FOUT IN ROOSTER 55")
        if abs(wround(c0[87] * x(3), E2) - c0[56]) > E6:
            raise Stop("FOUT IN ROOSTER 56")
        if c0[81] + c0[82] + c0[83] + c0[84] + c0[85] < c0[59]:
            raise Stop("FOUT IN ROOSTER 59")
        self.negatief()

    def negatief(self):
        """CONTROLE OP NEG GETALLEN (7580)."""
        for k, vak in ((6, 0), (1, 1), (2, 2), (3, 3), (44, 44), (45, 45), (46, 46), (47, 47), (48, 48),
                       (49, 49), (54, 54), (55, 55), (56, 56), (57, 57), (12, 59), (61, 61), (62, 62),
                       (63, 63), (64, 64)):
            if self.c0[k] < 0:
                raise Stop(f"VAK {vak} NEGATIEF !")
        if self.s3 < 0:
            raise Stop("VAK 71 of 72 NEGATIEF !")
        for k in (81, 82, 83, 84, 85, 86, 87, 88, 91):
            if self.c0[k] < 0:
                raise Stop(f"VAK {k} NEGATIEF !")

    # --------------------------------------------------------------- XML
    def _xml(self, naam, regels):
        pad = os.path.join(config.J_MAP, "BTW", "XML", self.nd, naam)
        os.makedirs(os.path.dirname(pad), exist_ok=True)
        with open(pad, "wb") as f:
            f.write("".join(r + "\r\n" for r in regels).encode("latin-1", "replace"))
        self.bestanden.append(pad)
        return pad

    def xml_btw(self):
        """MAKEN XML BESTAND - BTWAANGIFTE - versie 2/2012 (6640)."""
        self.negatief()
        c0 = self.c0
        r = ["<?xml version='1.0' encoding='ISO-8859-1' ?>", "", "<ns2:VATConsignment", "",
             "xmlns='http://www.minfin.fgov.be/InputCommon'",
             "xmlns:ns2='http://www.minfin.fgov.be/VATConsignment'", "", "VATDeclarationsNbr='1'>", "",
             "<ns2:VATDeclaration SequenceNumber='1'>", "", *DECLARANT, "", "<ns2:Period>",
             f"<ns2:Month>{g_str(self.m1)}</ns2:Month>", f"<ns2:Year>{g_str(self.j2)}</ns2:Year>",
             "</ns2:Period>", "", "<ns2:Data>"]
        for k in XML_VAKKEN:
            if c0[k] != 0:
                r.append(f"<ns2:Amount GridNumber='{59 if k == 12 else (0 if k == 6 else k)}'>"
                         f"{g_str(c0[k], 2)}</ns2:Amount>")
        r.append(f"<ns2:Amount GridNumber='{71 if self.s1 > self.s2 else 72}'>{g_str(self.s3, 2)}</ns2:Amount>")
        for k in XML_VAKKEN2:
            if c0[k] != 0:
                r.append(f"<ns2:Amount GridNumber='{k}'>{g_str(c0[k], 2)}</ns2:Amount>")
        r += ["</ns2:Data>", "", "<ns2:ClientListingNihil>NO</ns2:ClientListingNihil>", "",
              "<ns2:Ask Restitution=" + ("'YES'" if self.h7 == 1 else "'NO'") + " Payment="
              + ("'YES'" if self.h8 == 1 else "'NO'") + "/>", "", "</ns2:VATDeclaration>", "",
              "</ns2:VATConsignment>"]
        self._xml(f"BTW{self.m1s}.XML", r)

    def intra(self):
        """Intracommunautaire aangifte (4060-4630)."""
        t = self.t
        while True:
            t.p("AANGIFTE 'INTRACOMMUNAUTAIRE'-VERKOPEN NIET VERGETEN !!!!(VERDER=1): ")
            y1 = t.getal(None, 3, leeg=0)
            if y1 == 1:
                break
        m05 = m005 = 1
        f02 = self.f02
        m03 = m05
        f01 = 1
        while True:  # 4120
            j3, m3 = self.j1, self.m1 - m03
            if m3 <= 0:
                m3, j3 = 12, j3 - 1
                if j3 < 0:
                    j3 = 9
            u2 = [None] + list(dc("D23", f"UFAKA{m3 * 10 + j3:03d}")[:28])
            if m03 != m05 and (u2[5] != 0 or u2[15] != 0):
                break
            f01 = int(u2[28]) % 10 ** 5
            if f01 <= 0:
                f01 = 1
            m03 -= 1
            if m03 <= 0:
                if f02 == 0:
                    return
                break
        if f02 == 0:  # 4280: geen intra in de juist afgesloten maand
            m04 = m005
            while True:
                j3, m3 = self.j1, self.m1 - m04
                if m3 <= 0:
                    m3, j3 = 12, j3 - 1
                    if j3 < 0:
                        j3 = 9
                u2 = [None] + list(dc("D23", f"UFAKA{m3 * 10 + j3:03d}")[:28])
                if u2[5] != 0 or u2[15] != 0:
                    break
                m04 += 1
                if m04 > m05:
                    raise Stop("fout in factuurgrens")
            f02 = int(u2[28]) % 10 ** 5 - 1
            if f02 <= 0:
                f02 = 99999
        lijst, t6 = [], 0.0
        reeksen = [(f01, f02)] if f02 >= f01 else [(f01, 99999), (1, f02)]
        for van, tot in reeksen:
            for f1 in range(van, tot + 1):
                fu = ufact(f1)
                if fu is None:
                    continue
                fu1, fu2 = fu
                cd = int(fu1[8])
                c1, c2, c3 = cd // 10 ** 5 % 10, cd // 10 ** 4 % 10, cd // 10 ** 3 % 10
                if 4 not in (c1, c2, c3):
                    continue
                e04 = int(fu1[9]) % 10
                fu3 = list(fu2)
                if e04 == 1:
                    for k in (1, 2, 3, 6):
                        fu3[k] = fu3[k] / 100
                if e04 != E1:
                    for k in (1, 2, 3, 6):
                        fu3[k] = _e2b(fu3[k]) if e04 == 0 else _b2e(fu3[k])
                x1 = fu3[1] + fu3[2] + fu3[3]
                lijst.append((int(fu1[5]), x1))
                t6 += x1
                if len(lijst) >= 99:
                    raise Stop("te veel facturen gevonden")
        if not lijst:
            raise Stop("FOUT BIJ OPHALEN FACTUUR TOV UITG FACT BOEK")
        klanten = []
        for kl, x1 in sorted(lijst, key=lambda x: x[0]):
            if klanten and klanten[-1][0] == kl:
                klanten[-1][1] += x1
            else:
                klanten.append([kl, x1])
        g = ((self.m1 - 1) // m005 + 1) * 10 ** 4 + self.j2
        gs = g_str(g)
        g1 = "0" + gs if len(gs) == 5 else gs
        r = ["<?xml version='1.0' encoding='ISO-8859-1' ?>", "", "<ns2:IntraConsignment", "",
             "xmlns='http://www.minfin.fgov.be/InputCommon'",
             "xmlns:ns2='http://www.minfin.fgov.be/IntraConsignment'", "", "IntraListingsNbr='1'>", "",
             "<ns2:IntraListing", f"AmountSum='{g_str(t6, 2, 2)}'", "DeclarantReference=''",
             f"ClientsNbr='{g_str(len(klanten))}' ", "SequenceNumber='1'>", "", *DECLARANT, "", "<ns2:Period>",
             f"<ns2:Month>{g_str(self.m1)}</ns2:Month>", f"<ns2:Year>{g_str(self.j2)}</ns2:Year>",
             "</ns2:Period>", ""]
        for f4, (k4, bedrag) in enumerate(klanten, 1):
            if not 0 < k4 < 19999:
                raise Stop("fout in klantnr")
            kl = relatie(k4)
            n4 = (kl["N_ruw"][4].decode("latin-1") if kl else "").rstrip()
            btw = n4[2:] if len(n4) > 2 else " "
            lcd = n4[:2] if n4 else " "
            r += [f"<ns2:IntraClient SequenceNumber='{g_str(f4)}'>",
                  f"<ns2:CompanyVATNumber issuedBy='{lcd}'>{btw}</ns2:CompanyVATNumber>",
                  "<ns2:Code>L</ns2:Code>", f"<ns2:Amount>{g_str(bedrag, 2, 2)}</ns2:Amount>",
                  "</ns2:IntraClient>", ""]
        r += ["</ns2:IntraListing>", "</ns2:IntraConsignment>"]
        self._xml(f"INTRA-{g1}.XML", r)

    # --------------------------------------------------------------- verloop
    def _f02(self, u):
        f02 = 0
        if u[5] != 0 or u[15] != 0:
            f02 = int(u[28]) % 10 ** 5 - 1
            if f02 <= 0:
                f02 = 99999
        return f02

    def einde(self):
        """Einde BTW aangifte (3980-4630)."""
        self.xml_btw()
        if self.m1 % 1 == 0:
            self.intra()

    def run(self, y9=1):
        """1170-4630. Geeft None of een STOP-melding."""
        t = self.t
        try:
            if self.a9 == 2:
                u, i = self.u, self.i
                self.f02 = self._f02(u)
                self.e3 = int(u[25])
                self.u1 = _munt(u, 1, 24, self.e3)
                e4 = math.floor(i[4] / 10 ** 4)
                self.i1 = _munt(i, 5, 28, e4)
                k0 = self.kasboek()
                for k in range(1, 5):
                    self.u1[20 + k] += k0[k]
            else:
                self.m_naam = f"UFAKA{self.m1s}"
                u = [None] + [float(x) for x in dc("D23", self.m_naam)[:28]]
                self.u_file = u
                if u[26] > 0:  # uitgaand factuurboek niet afgesloten
                    self.u1 = self.i1 = None
                    self.einde_leeg()
                    return None
                self.f02 = self._f02(u)
                self.e3 = int(u[25])
                self.u1 = _munt(u, 1, 24, self.e3)
                if y9 != 2:
                    i = [None] + [float(x) for x in dc("D22", f"IFAKA{self.m1s}")[:28]]
                    if i[25] > 0:  # inkomend factuurboek niet afgesloten
                        self.einde_leeg()
                        return None
                    e4 = int(abs(i[4]) / 10 ** 4)
                    self.i1 = _munt(i, 5, 28, e4)
                k0 = self.kasboek()
                k1 = self.kas_ingeven(k0)
                self.kas_boeken(k1)
                if y9 == 2:
                    return None
            self.herzieningen()
            self.afdruk()
            self.controles()
            self.einde()
        except Stop as e:
            return str(e)
        return None

    def einde_leeg(self):
        """3980 zonder aangifte (een boek is niet afgesloten): global5 maakt toch het XML-bestand (alle vakken 0)."""
        self.s1 = self.s2 = self.s3 = 0.0
        self.f02 = 0
        self.einde()

    def archiveer(self):
        """ARCHIVEREN PRINT-FILE (10580), enkel in de keten (A9 <> 0)."""
        if not self.k01 or self.a9 == 0:
            return None
        pad = os.path.join(config.J_MAP, "BTW", self.nd, f"AANGIFTE-{self.m1s}.TXT")
        self.o.bewaar(pad)
        return pad


def aangifte(t, d1, a9, u=None, i=None):
    """Voor de keten: (tekst, melding); de tekst is al gearchiveerd."""
    a = Aangifte(t, d1, a9, u, i)
    melding = a.run()
    a.archiveer()
    return a.o.tekst(), melding


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    while True:
        t.cls()
        t.p("KAS/BTW -ALAIN-NIEUWE LAYOUT")
        t.at(10, 10).p("1 = BTW aangifte")
        t.at(11, 10).p("2 = KAS resultaten (enkel bij reeds afgesl maand) ")
        t.at(13, 10).p("0 = EINDE")
        t.at(15, 10)
        y9 = t.getal("WELKE JOB : ", 2)
        if y9 == 0:
            return
        if y9 not in (1, 2):
            continue
        keuze = None
        if y9 == 1:
            t.cls()
            t.at(0, 10).p("PRINTEN BTWAANGIFTE")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
        a = Aangifte(t, d1)
        melding = a.run(y9)
        if melding:
            t.at(21, 0, 80).p(("STOP: " + melding)[:79])
            t.at(22, 0)
            t.invoer("DRUK RETURN : ", 4)
            return
        if y9 == 1:
            if a.k01:
                lever_af(t, a.o.wang().rapport("btwaan4", formulier=0, kopies=1), keuze)
            return
