r"""
AF 21 - FACTUREN CONVERTEREN NAAR XML (E-FACT2, D52, "AANMAKEN XML FACTUUR - E-FACT2 - D52").

Maakt van een uitgaande factuur (D23 nieuwe structuur, lijnen D24/D25, klant D19 + e-mail D29) een PEPPOL
BIS 3.0 UBL-bestand UITGFACT\XML\UFCnnnnn.XML (creditnota: CRNnnnnn.XML, CreditNote) zoals global5:
  2 = in groep: alle nieuwe facturen uit FACMAIL (van achter naar voor) of een reeks factuurnrs, en dan
      alleen de BTW-klanten (2) of alle klanten (1);
  1 = per factuur, met controle van de factuurgegevens op het scherm.
Het bestand wordt geschreven zoals de Wang het deed: regels met CR LF, getallen met PRINT (" 1 ") of
PRINTUSING ########.## (rechts uitgelijnd), geen XML-escaping, regelbreuk bij 255 tekens.
In deze versie komt het bestand in de UITGFACT-map van de SERVER2012-kopie (zoals de UFC-tekstbestanden).
"""
import os

from .. import config
from ..gemeen import pu, wnum
from ..platters import open_platter
from ..relaties import dc
from ..wangbestand import unpack

ST01, ST02 = 2000, 2000
P = "########.##"
E0 = 40.3399
M01 = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
BTWOM = [None, "CD1: WERKEN VOLGENS KB 18,01,2000 - ATTEST: ", ".", ".",
         "CD4:BTW VERLEGD NAAR MEDECONTRACTANT - B.T.W. WETBOEK , ART 51 {2",
         "CD 5:BTW VERLEGD NAAR MEDECONTRACTANT - KONINKLIJK BESLUIT NR 1, ART 20", "CD 6:VRIJ VAN BTW", ".",
         "CD 8:VRIJ VAN BTW ART. 39 OF 42 PAR. 1,2 W.B.T.W.", "."]
IB1, BB = "BE90280055968532", "GEBABEBB"


def _t(b, n=None):
    if isinstance(b, (bytes, bytearray)):
        b = bytes(b).decode("latin-1")
    b = b or ""
    return b if n is None else b[:n].ljust(n)


def _r(s):
    """PRINT van een alfavariabele: zonder afsluitende spaties (een lege variabele is 1 spatie)."""
    return s.rstrip(" ") or " "


def _rnd(x, n=2):
    """ROUND() van BASIC-2C (decimaal rekenen, half weg van nul)."""
    from decimal import ROUND_HALF_UP, Decimal
    if not isinstance(x, Decimal):
        x = Decimal(repr(x))
    return float(x.quantize(Decimal(1).scaleb(-n), rounding=ROUND_HALF_UP))


def _maal(a, b):
    """a*b zonder binaire afrondingsfout (de Wang rekent decimaal)."""
    from decimal import Decimal
    return Decimal(repr(float(a))) * Decimal(repr(float(b)))


class _Fout(Exception):
    pass


class Xml:
    """SELECT PRINT 21E(255): PRINT-uitvoer naar een bestand met regelbreedte 255."""

    def __init__(self):
        self.deel = []
        self.kol = 0

    def p(self, *items, eind=True):
        for s in items:
            if self.kol and self.kol + len(s) > 255:
                self.deel.append("\r\n")
                self.kol = 0
            self.deel.append(s)
            self.kol += len(s)
        if eind:
            self.deel.append("\r\n")
            self.kol = 0

    def bedrag(self, open_, x, sluit):
        self.p(open_, pu(P, abs(x)), sluit)

    def bytes(self):
        return "".join(self.deel).encode("latin-1", "replace")


class Efact2:
    def __init__(self, t, d, doelmap=None):
        self.t, self.d = t, d
        self.doelmap = doelmap or os.path.join(config.server_pad("UITGFACT"), "XML")
        b = dc("D91", "NBTWCD")
        self.b9 = [0.0] + [float(x) for x in b[:50]]
        self.kbt = [0.0, 0.0, 0.0, 0.0]
        self.om = ""
        self.gemaakt = []

    # ------------------------------------------------------------------ menu (1150-2260)
    def run(self):
        t = self.t
        fe = dc("D18", "FACMAIL")
        self.fe = [None] + [(fe[2 * i], fe[2 * i + 1]) for i in range(1000)]
        while True:  # 1150
            t.cls()
            t.at(0, 2).p("AANMAKEN XML FACTUREN - PEPPOL 3.0 SCHEMA")
            t.at(2, 2).p("AUTOMATISCH CONVERTEREN IS OP BASIS VAN HET MAILBESTAND")
            t.at(3, 2).p("OPGEBOUWD BIJ HET MAKEN VAN FACTUREN")
            while True:
                t.at(6, 10)
                sw3 = self.g("IN GROEP FACTUREN CONVERTER=2 / PER FACTUUR=1 / EINDE=0 : ", 2)
                if sw3 in (0, 1, 2):
                    break
            if sw3 == 0:
                return
            self.sw3 = sw3
            if sw3 == 1:
                if not self.per_factuur():
                    return
                continue
            r = self.groep()
            if r == "einde":
                return
            if r == "per":
                if not self.per_factuur():
                    return

    def g(self, prompt, lengte, leeg=None):
        while True:
            v = self.t.getal(prompt, lengte, leeg=leeg)
            if isinstance(v, (int, float)):
                return int(v)

    def melding(self, tekst):
        self.t.at(21, 1, 79).p(tekst)
        self.t.invoer(None, 2)

    def groep(self):
        t = self.t
        while True:  # 1195
            t.at(8, 10)
            sw03 = self.g("ALLE NIEUWE FACTUREN CONVERTEREN=2 / GRENZEN INGEVEN=1 / EINDE=0 : ", 2)
            if sw03 == 0:
                return "menu"
            if sw03 not in (1, 2):
                continue
            if sw03 == 1:
                while True:
                    t.at(10, 10)
                    g1 = self.g("BEGIN FACTUURNR. : ", 6)
                    if g1 <= 0:
                        break
                    if g1 > 99999:
                        continue
                    t.at(10, 40)
                    g2 = self.g("EIND FACTUURNR. : ", 6)
                    if g2 <= 0:
                        continue
                    if g2 < g1 or g2 > 99999:
                        continue
                    break
                if g1 <= 0:
                    continue
                reeks = list(range(g1, g2 + 1))
            else:
                if not self.fe[1][1] > 2:
                    self.melding("GEEN NIEUWE XML FACTUREN AAN TE MAKEN (DRUK RETURN): ")
                    return "menu"
                reeks = None
            break
        while True:  # 1210
            t.at(12, 10)
            sw4 = self.g("BTW KLANTEN=2 / ALLE KLANTEN=1 / EINDE=0 : ", 2, leeg=2)
            if sw4 == 0:
                return "menu"
            if sw4 in (1, 2):
                break
        self.sw4 = sw4
        if reeks is None:
            for tel0 in range(int(self.fe[1][1]) - 1, 1, -1):
                k, f = self.fe[tel0]
                if k == 0:
                    self.melding("FOUT IN KLANTNR.(DRUK RETURN): ")
                    continue
                if f == 0:
                    self.melding("FOUT IN FACTUURNR.(DRUK RETURN): ")
                    continue
                if not 0 < k <= 19999:
                    self.melding("FOUT IN KLANTNR.(DRUK RETURN): ")
                    continue
                if not 0 < f <= 99999:
                    self.melding("FOUT IN FACTUURNR.(DRUK RETURN): ")
                    continue
                if not self.converteer(int(f)):
                    return "per"
        else:
            for f in reeks:
                if not self.converteer(f):
                    return "per"
        self.melding("ALLE XML FACTUUR GEMAAKT (DRUK RETURN) : ")
        return "einde"

    def per_factuur(self):
        """1480-1500, 1640, 2210. False = einde van het programma niet; terug naar het menu = True."""
        t = self.t
        self.sw3 = 1
        while True:
            t.cls()
            t.at(0, 10).p("FACTUUR CONVERTEREN IN XML FORMAAT")
            t.at(10, 10, 70)
            f0 = self.g("GEEF FACTUURNR (0=EINDE) : ", 6)
            if f0 == 0:
                return True
            if not 0 < f0 <= 99999:
                continue
            self.converteer(f0)

    # ------------------------------------------------------------------ factuur (1520-2200)
    def converteer(self, f0):
        """False bij een fout (dan verder per factuur zoals global5)."""
        t = self.t
        self.f0 = f0
        if self.sw3 != 1:
            t.at(16, 10, 70).p("FACTUUR: ", wnum(f0), " wordt geconverteerd")
        er = self.fact(f0)
        if er:
            self.melding(("FACTUUR BESTAAT NIET(DRUK RETURN): " if er == 1 else
                          "FACTUURNR VERKEERD (DRUK RETURN): "))
            return False
        self.klant()
        if self.sw3 == 1:
            self.recupel()
            self.toon()
            while True:
                t.at(18, 10, 69)
                y = t.invoer("GEG. OK=1 /NEE=0 :", 2).strip()
                if y in ("0", "1"):
                    break
            if y == "0":
                return True
        elif not (self.sw4 == 1 or self.h5 == 1):
            if self.s[1] in (0, 97, 999999922):
                return True
        # OGM (1990)
        g0 = self.f01 * 10 ** 5 + self.h0
        g1 = g0 % 97
        if g1 == 0:
            g1 = 97
        g0 = g1 + g0 * 100
        s = f"{int(g0):012d}"[-12:]
        self.g_ = ("***" + s[:3] + "/" + s[3:7] + "/" + s[7:12] + "*" * 35)[:35]
        # BTW-nr (2050)
        if self.h5 != 1:
            self.s_ = 97 if self.s[1] == 0 else self.s[1]
            if self.s_ == 999999922:
                self.ss = self.s0 = "IN AANVRAAG"
            else:
                v = int(self.c[6] // 10) * 10 ** 9 + self.s_
                if v < 10 ** 10:
                    a = f"{v:010d}"
                    self.ss = "BE" + f"{a[0]},{a[1:4]},{a[4:7]},{a[7:10]}"
                    self.s0 = "BE" + a
                else:
                    self.ss = " "
                    self.s0 = "BE"
        else:
            self.ss = self.s0 = _r(self.n[4])
            self.s_ = -1
        self.maak()
        if self.sw3 == 1:
            t.p("XML FACTUUR GEMAAKT (DRUK RETURN) : ")
            t.invoer(None, 2)
        return True

    def fact(self, f1):
        """OPHALEN FACT. GEG (21080, 8830, 8640, 21140). 0 = ok, 1 = bestaat niet, 2 = verkeerd nr."""
        try:
            w, _ = open_platter("D23").waarden(int(f1) // 4 + 10000)
            b = w[int(f1) % 4]
        except (ValueError, IndexError):
            return 1
        if not isinstance(b, (bytes, bytearray)):
            return 1
        fu1 = [None] + unpack(b[:30], 6)
        fu2 = [None] + unpack(b[30:60], 9, True)
        if fu1[1] == 0:
            return 1
        if fu1[1] != f1:
            return 2
        e04 = int(fu1[9]) % 10
        self.e04 = e04
        if e04 == 1:
            for u in (1, 2, 3, 4, 6):
                fu2[u] = fu2[u] / 100
        else:  # BFR -> EURO
            for u in (1, 2, 3, 4, 6):
                fu2[u] = _rnd(fu2[u] / E0)
        self.f01, self.f02, self.f07, self.f10 = int(fu1[1]), int(fu1[2]), int(fu1[5]), int(fu1[10])
        c8 = int(fu1[8])
        self.c1, self.c2, self.c3 = c8 // 10 ** 5 % 10, c8 // 10 ** 4 % 10, c8 // 1000 % 10
        self.f011, self.f012, self.f013, self.f014, self.f016 = fu2[1], fu2[2], fu2[3], fu2[4], fu2[6]
        b9 = self.b9
        self.f13 = _rnd(self.f011 + self.f012 + self.f013, 6)
        f19 = self.f13 + self.f014
        kctp = _rnd(self.f014 / f19) if f19 else 0.0
        self.kbt[1] = _rnd(_rnd(self.f011 / (1 - kctp)) * kctp)
        f14 = _rnd(_maal(self.f011, b9[self.c1]))
        if self.f012 != 0:
            self.kbt[2] = _rnd(_rnd(self.f012 / (1 - kctp)) * kctp)
            f14 += _rnd(_maal(self.f012, b9[self.c2]))
        if self.f013 != 0:
            self.kbt[3] = _rnd(_rnd(self.f013 / (1 - kctp)) * kctp)
            f14 += _rnd(_maal(self.f013, b9[self.c3]))
        self.f14 = _rnd(f14, 6)
        self.f15 = _rnd(self.f13 + self.f14, 6)
        self.sw0 = -1 if self.f13 < 0 else 1
        return 0

    def klant(self):
        """OPHALEN KLANTGEG (21170)."""
        w, _ = open_platter("D19").waarden(self.f07 + 10000)
        k = float(w[0])
        if k == 18266:
            k = 18266.1
        self.n = [None] + [_t(x, 30) for x in w[1:5]]
        self.s = [None] + unpack(w[5], 9, True)
        self.pp = [None] + unpack(w[6], 6)
        self.c = [None] + unpack(w[7], 2)
        self.h0 = int(k)
        self.h5 = int(round(k % 1, 6) * 10) if self.h0 >= 4500 else 0
        self.atdat = self.pp[10]
        self.bop = 49 if self.c[3] == 1 else 30
        try:
            e, _ = open_platter("D29").waarden(self.f07 + 10000)
            self.em0 = _t(e[10], 39)
        except (ValueError, IndexError):
            self.em0 = " " * 39

    def cijfers(self, f010):
        """OPHALEN CIJFERGEG FACT (6360) -> P0(1..4) in euro."""
        w, _ = open_platter("D24").waarden(int(f010) // 14 + ST01)
        p0 = [None] + unpack(w[int(f010) % 14], 8)
        if int(p0[3] // 10 ** 7) == 1:
            p0[2], p0[3], p0[4] = -p0[2], p0[3] % 10 ** 7, -p0[4]
        for u in (2, 4):
            p0[u] = p0[u] / 100 if self.e04 == 1 else _rnd(p0[u] / E0)
        return p0

    def tekst(self, f020):
        """OPHALEN TEKSTGEG FACT (6460) -> (P1$, P2(1..3), H2, R)."""
        w, _ = open_platter("D25").waarden(int(f020) // 5 + ST02)
        a = int(f020) % 5
        p2 = [None] + unpack(w[5 + a], 8)
        h2 = 1 if int(p2[1] // 10 ** 7) == 1 and p2[2] != 0 else 0
        r = 0.0
        if h2 == 0:
            r = p2[2] / 100 if self.e04 == 1 else _rnd(p2[2] / E0)
        return _t(w[a], 36), p2, h2, r

    def recupel(self):
        """OPHALEN TOTAALBEDRAG RECUPEL (20660), enkel voor het scherm."""
        rtot, f010 = 0.0, self.f10
        for _ in range(10000):
            p0 = self.cijfers(f010)
            f020 = p0[3]
            for _ in range(1000):
                _, p2, h2, r = self.tekst(f020)
                rtot += r
                if h2 == 0:
                    break
                f020 = p2[2]
            f010 += 1
            if int(self.cijfers(f010)[1]) % 10 ** 5 != self.f01:
                break
        self.rtot = _rnd(rtot, 6)

    def toon(self):
        t = self.t
        t.at(12, 10).p("FACTUURNR:", wnum(self.f01))
        t.at(12, 40).p("FACT.DATUM:", wnum(self.f02))
        t.at(13, 10).p("KLANTNR  :", wnum(self.h0))
        t.at(13, 40).p("KLANTNAAM :", _r(self.n[1][:29]))
        t.at(14, 10).p("TOT.REC. :", wnum(self.rtot))
        t.at(14, 40).p("KORT CONT :", wnum(self.f014))
        t.at(15, 10).p("TOT.EXCL.:", wnum(self.f13))
        t.at(15, 40).p("BTW       :", wnum(self.f14))
        t.at(16, 10).p("TOTAAL   :", wnum(_rnd(self.f15 + self.f014, 6)))
        t.at(16, 40).p("SALDO     :", wnum(self.f016))

    # ------------------------------------------------------------------ XML (16770-20540)
    def maak(self):
        if self.sw0 < 0:
            srt, self.srt0, self.srt1 = "CRN", "CreditNote", "Credite"
        else:
            srt, self.srt0, self.srt1 = "UFC", "Invoice", "Invoice"
        self.nr = f"{self.f0:05d}"
        x = self.x = Xml()
        s0, s1 = self.srt0, self.srt1
        f9 = self.f02
        dd, mm, jj = f9 // 10 ** 4, f9 // 100 % 100, f9 % 100
        jr = 2000 + jj if jj < 80 else 1900 + jj
        m01 = list(M01)
        m01[2] = 29 if jj % 4 == 0 else 28
        fdat = f"{jr:04d}-{mm:02d}-{dd:02d}"
        psdat = f"{jr:04d}-{mm:02d}-01"
        pedat = f"{jr:04d}-{mm:02d}-{m01[mm]:02d}"
        # BEPALEN BETAALDATUM (16680)
        c3 = self.c[3]
        bt = 1 if c3 not in (12, 13) else (2 if c3 == 12 else 3)
        rjd, rmd = jj, mm + bt
        if rmd > 12:
            rmd -= 12
            if rmd <= 0:
                rmd = 1
            rjd += 1
        rdd = 30 if rmd != 2 else (29 if rjd % 4 == 0 else 28)
        bdat = f"{2000 + rjd:04d}-{rmd:02d}-{rdd:02d}"
        self.bt = bt
        # XML INFO V3
        x.p("<", s0, " xmlns:cac='urn:oasis:names:specification:ubl:schema:xsd:CommonAggregateComponents-2' ",
            eind=False)
        x.p("xmlns:cbc='urn:oasis:names:specification:ubl:schema:xsd:CommonBasicComponents-2' "
            "xmlns='urn:oasis:names:specification:ubl:schema:xsd:", s0, "-2'>", eind=False)
        x.p(" <cbc:CustomizationID>urn:cen.eu:en16931:2017#compliant#urn:fdc:peppol.eu:2017:poacc:billing:3.0"
            "</cbc:CustomizationID>")
        x.p("<cbc:ProfileID>urn:fdc:peppol.eu:2017:poacc:billing:01:1.0</cbc:ProfileID>")
        # ALGEMENE FACTUURGEGEVENS
        x.p("<cbc:ID>", self.nr, "</cbc:ID>")
        x.p("<cbc:IssueDate>", fdat, "</cbc:IssueDate>")
        if self.sw0 >= 0:
            x.p("<cbc:DueDate>", bdat, "</cbc:DueDate>")
        tpc = "381" if self.sw0 < 0 else "380"
        x.p("<cbc:", s0, "TypeCode>", tpc, "</cbc:", s0, "TypeCode>")
        x.p("<cbc:DocumentCurrencyCode>", "EUR", "</cbc:DocumentCurrencyCode>")
        x.p("<cbc:BuyerReference>", s0, "</cbc:BuyerReference>")
        x.p("<cac:InvoicePeriod>")
        x.p("<cbc:StartDate>", psdat, "</cbc:StartDate>")
        x.p("<cbc:EndDate>", pedat, "</cbc:EndDate>")
        x.p("</cac:InvoicePeriod>")
        x.p("<cac:AdditionalDocumentReference>")
        x.p('<cbc:ID>"</cbc:ID>')
        x.p("<cbc:DocumentDescription>", s1, "</cbc:DocumentDescription>")
        x.p("</cac:AdditionalDocumentReference>")
        x.p("<cac:AdditionalDocumentReference>")
        x.p("<cbc:ID>", "F", self.nr, ".PDF", "</cbc:ID>")
        x.p("<cbc:DocumentDescription>", "Commercial", s0, "</cbc:DocumentDescription>")
        x.p("</cac:AdditionalDocumentReference>")
        self.leverancier()
        self.klant_xml()
        for s in ("<cac:Delivery>", "<cac:DeliveryLocation>", "<cac:Address>", "<cac:Country>"):
            x.p(s)
        x.p("<cbc:IdentificationCode>", "BE", "</cbc:IdentificationCode>")
        for s in ("</cac:Country>", "</cac:Address>", "</cac:DeliveryLocation>", "</cac:Delivery>"):
            x.p(s)
        if not (self.sw0 < 0 or self.f016 == 0):
            self.betaal()
        self.totalen()
        self.lnnr = 1
        self.lijnen()
        x.p("</", s0, ">")
        os.makedirs(self.doelmap, exist_ok=True)
        pad = os.path.join(self.doelmap, f"{srt}{self.f0:05d}.XML")
        with open(pad, "wb") as fh:
            fh.write(x.bytes())
        self.gemaakt.append(pad)

    def leverancier(self):
        x = self.x
        for s in ("<cac:AccountingSupplierParty>", "<cac:Party>",
                  "<cbc:EndpointID schemeID='0208'>0519841707</cbc:EndpointID>", "<cac:PartyName>",
                  "<cbc:Name>DHOLLANDER A.</cbc:Name>", "</cac:PartyName>", "<cac:PostalAddress>",
                  "<cbc:StreetName>Sint Pieterskaai 17</cbc:StreetName>", "<cbc:CityName>Brugge</cbc:CityName>",
                  "<cbc:PostalZone>8000</cbc:PostalZone>", "<cac:Country>",
                  "<cbc:IdentificationCode>BE</cbc:IdentificationCode>", "</cac:Country>", "</cac:PostalAddress>",
                  "<cac:PartyTaxScheme>", "<cbc:CompanyID>BE0519841707</cbc:CompanyID>", "<cac:TaxScheme>",
                  "<cbc:ID>VAT</cbc:ID>", "</cac:TaxScheme>", "</cac:PartyTaxScheme>", "<cac:PartyLegalEntity>",
                  "<cbc:RegistrationName>DOLLANDER A.</cbc:RegistrationName>",
                  "<cbc:CompanyID>BE0519841707</cbc:CompanyID>", "</cac:PartyLegalEntity>", "<cac:Contact>",
                  "<cbc:Name>DHOLLANDER A.</cbc:Name>", "<cbc:Telephone>050318056</cbc:Telephone>",
                  "<cbc:ElectronicMail>boekhouding@dhollander.be</cbc:ElectronicMail>", "</cac:Contact>",
                  "</cac:Party>", "</cac:AccountingSupplierParty>"):
            x.p(s)

    def klant_xml(self):
        x, n = self.x, self.n
        x.p("<cac:AccountingCustomerParty>")
        x.p("<cac:Party>")
        if self.s_ != -1:
            lcd = "0208"
        else:
            lcd = {"N": "9944", "F": "9957", "D": "9930", "U": "9932", "L": "9938"}.get(n[3][:1], "0060")
        s0 = _r(self.s0)
        x.p("<cbc:EndpointID schemeID='", lcd, "'>", s0[2:], "</cbc:EndpointID>")
        x.p("<cac:PartyName>")
        x.p("<cbc:Name>", _r(n[1]), "</cbc:Name>")
        x.p("</cac:PartyName>")
        x.p("<cac:PostalAddress>")
        x.p("<cbc:StreetName>", _r(n[2]), "</cbc:StreetName>")
        n3 = _r(n[3][:29])
        if self.s_ != -1:
            postnr, gem = n[3][:4], n3[5:]
        else:
            postnr, gem = " ", n3
        x.p("<cbc:CityName>", _r(gem[:16]), "</cbc:CityName>")  # GEM$ zonder DIM: 16 tekens
        if postnr.strip(" "):
            x.p("<cbc:PostalZone>", _r(postnr), "</cbc:PostalZone>")
        x.p("<cac:Country>")
        x.p("<cbc:IdentificationCode>", _r(self.ss[:2]), "</cbc:IdentificationCode>")
        x.p("</cac:Country>")
        x.p("</cac:PostalAddress>")
        x.p("<cac:PartyTaxScheme>")
        x.p("<cbc:CompanyID>", s0, "</cbc:CompanyID>")
        x.p("<cac:TaxScheme>")
        x.p("<cbc:ID>VAT</cbc:ID>")
        x.p("</cac:TaxScheme>")
        x.p("</cac:PartyTaxScheme>")
        x.p("<cac:PartyLegalEntity>")
        x.p("<cbc:RegistrationName>", _r(n[1]), "</cbc:RegistrationName>")
        x.p("<cbc:CompanyID>", s0, "</cbc:CompanyID>")
        x.p("</cac:PartyLegalEntity>")
        if self.em0.strip(" "):
            x.p("<cac:Contact>")
            x.p("<cbc:ElectronicMail>", _r(self.em0), "</cbc:ElectronicMail>")
            x.p("</cac:Contact>")
        x.p("</cac:Party>")
        x.p("</cac:AccountingCustomerParty>")

    def betaal(self):
        x = self.x
        x.p("<cac:PaymentMeans>")
        x.p("<cbc:PaymentMeansCode>", wnum(self.bop), "</cbc:PaymentMeansCode>")
        if self.bop != 49:
            x.p("<cbc:InstructionNote>", _r(self.g_[:20]), "</cbc:InstructionNote>")
        x.p("<cac:PayeeFinancialAccount>")
        x.p("<cbc:ID>", IB1, "</cbc:ID>")
        x.p("<cac:FinancialInstitutionBranch>")
        x.p("<cac:FinancialInstitution>")
        x.p("<cbc:ID>", BB, "</cbc:ID>")
        x.p("</cac:FinancialInstitution>")
        x.p("</cac:FinancialInstitutionBranch>")
        x.p("</cac:PayeeFinancialAccount>")
        x.p("</cac:PaymentMeans>")
        x.p("<cac:PaymentTerms>")
        x.p("<cbc:Note>", wnum(self.bt * 30), "d einde maand", "</cbc:Note>")
        x.p("</cac:PaymentTerms>")

    def tax_category(self, btwcd, btwp, sw5=0):
        x = self.x
        x.p("<cac:TaxCategory>")
        btw = {4: "K", 1: "S", 2: "S", 3: "S", 6: "Z", 8: "G", 5: "AE"}.get(btwcd, "E")
        x.p("<cbc:ID>", btw, "</cbc:ID>")
        x.p("<cbc:Percent>", pu(P, btwp), "</cbc:Percent>")
        if not (sw5 == 1 or btw == "S"):
            if btwcd == 0:
                r = "Payment discount"
            elif btwcd != 1:
                r = _r(BTWOM[btwcd]) if btwcd < len(BTWOM) else ""
            else:
                r = _r(BTWOM[1]) + wnum(self.atdat)
            x.p("<cbc:TaxExemptionReason>", r, "</cbc:TaxExemptionReason>")
        x.p("<cac:TaxScheme>")
        x.p("<cbc:ID>VAT</cbc:ID>")
        x.p("</cac:TaxScheme>")
        x.p("</cac:TaxCategory>")

    def subtotaal(self, bedr, c0):
        x = self.x
        if c0 == 0:
            btw = btwp = 0
        else:
            btw, btwp = _rnd(_maal(bedr, self.b9[c0])), self.b9[c0] * 100
        x.p("<cac:TaxSubtotal>")
        x.bedrag("<cbc:TaxableAmount currencyID='EUR'>", bedr, "</cbc:TaxableAmount>")
        x.bedrag("<cbc:TaxAmount currencyID='EUR'>", btw, "</cbc:TaxAmount>")
        self.tax_category(c0, btwp)
        x.p("</cac:TaxSubtotal>")

    def korting_contant(self, bedr, c00):
        x = self.x
        x.p("<cac:AllowanceCharge>")
        x.p("<cbc:ChargeIndicator>false</cbc:ChargeIndicator>")
        x.p("<cbc:AllowanceChargeReasonCode>64</cbc:AllowanceChargeReasonCode>")
        x.p("<cbc:AllowanceChargeReason>payment discount</cbc:AllowanceChargeReason>")
        x.bedrag("<cbc:Amount currencyID='EUR'>", bedr, "</cbc:Amount>")
        self.tax_category(c00, self.b9[c00] * 100)
        x.p("</cac:AllowanceCharge>")

    def totalen(self):
        """FACTUUR TOTAALBEDRAGEN (18470)."""
        x = self.x
        f014, f016, f13, f15 = self.f014, self.f016, self.f13, self.f15
        if f014 != 0:
            if self.c1:
                self.korting_contant(self.kbt[1], self.c1)
            if self.c2:
                self.korting_contant(self.kbt[2], self.c2)
            if self.c3:
                # global5 zet hier KBT12 (BDER=KBT13) en blijft dan in een lus hangen (anomalie)
                self.korting_contant(self.kbt[2], self.c3)
            if f016 != 0:
                x.p("<cac:AllowanceCharge>")
                x.p("<cbc:ChargeIndicator>true</cbc:ChargeIndicator>")
                x.p("<cbc:AllowanceChargeReasonCode>", "ZZZ", "</cbc:AllowanceChargeReasonCode>")
                x.p("<cbc:AllowanceChargeReason>", "payment discount", "</cbc:AllowanceChargeReason>")
                x.bedrag("<cbc:Amount currencyID='EUR'>", f014, "</cbc:Amount>")
                self.tax_category(0, 0, sw5=1)
                x.p("</cac:AllowanceCharge>")
        # BTW TOTAAL (20160)
        x.p("<cac:TaxTotal>")
        x.bedrag("<cbc:TaxAmount currencyID='EUR'>", self.f14, "</cbc:TaxAmount>")
        self.subtotaal(self.f011, self.c1)
        if self.f012 != 0:
            self.subtotaal(self.f012, self.c2)
        if self.f013 != 0:
            self.subtotaal(self.f013, self.c3)
        if f014 != 0 and f016 != 0:
            self.subtotaal(f014, 0)
        x.p("</cac:TaxTotal>")
        x.p("<cac:LegalMonetaryTotal>")
        x.bedrag("<cbc:LineExtensionAmount currencyID='EUR'>", f13 + f014, "</cbc:LineExtensionAmount>")
        x.bedrag("<cbc:TaxExclusiveAmount currencyID='EUR'>", f13 if f016 == 0 else f13 + f014,
                 "</cbc:TaxExclusiveAmount>")
        x.bedrag("<cbc:TaxInclusiveAmount currencyID='EUR'>", f15 if f016 == 0 else f15 + f014,
                 "</cbc:TaxInclusiveAmount>")
        if f014 != 0:
            x.bedrag("<cbc:AllowanceTotalAmount currencyID='EUR'>", f014, "</cbc:AllowanceTotalAmount>")
            if f016 != 0:
                x.bedrag("<cbc:ChargeTotalAmount currencyID='EUR'>", f014, "</cbc:ChargeTotalAmount>")
        x.bedrag("<cbc:PrepaidAmount currencyID='EUR'>", f15 if f016 == 0 else f15 + f014 - f016,
                 "</cbc:PrepaidAmount>")
        x.bedrag("<cbc:PayableAmount currencyID='EUR'>", f016, "</cbc:PayableAmount>")
        x.p("</cac:LegalMonetaryTotal>")

    def lijnen(self):
        """OPHALEN DETAILGEG FACTUUR LIJNEN (19550)."""
        f010 = self.f10
        p0 = self.cijfers(f010)
        for _ in range(10000):
            g, kt2 = p0[2], p0[4]
            p1, p2, h2, r = self.tekst(p0[3])
            for _ in range(1000):
                a10 = int(p2[3] // 100) / 100
                if not (_r(p1) == "." and a10 == 0):
                    c10 = int(p2[3]) % 10
                    e = _rnd(g / a10) if a10 else 0.0
                    s = self.vervang(p1)
                    k = s.find(",")
                    if k >= 0:
                        tp = self.om if k == 0 else s[:k]
                        self.om = _r(s)[k + 1:]
                    else:
                        tp = self.om = s
                    if not (g == 0 and a10 == 0):
                        self.lijn(tp, self.om, a10, g, r, kt2, c10, e)
                        self.lnnr += 1
                if h2 == 0:
                    break
                p1, p2, h2, r = self.tekst(p2[2])
            f010 += 1
            p0 = self.cijfers(f010)
            if int(p0[1]) % 10 ** 5 != self.f01:
                break

    @staticmethod
    def vervang(p1):
        """'<' en '>' vervangen (19690-19760), met de posities van vóór de vervanging zoals global5."""
        s = p1.ljust(60)[:60]
        for teken, woord in (("<", "kleiner dan "), (">", "groter dan ")):
            pos = [i + 1 for i, ch in enumerate(s) if ch == teken]
            for x2 in pos:
                if x2 == 1:
                    s = (woord[0].upper() + woord[1:] + _r(s))
                else:
                    s = s[:x2 - 1] + woord + _r(s)[x2:]
                s = s.ljust(60)[:60]
        return s

    def lijn(self, tp, om, a10, g, r, kt2, c10, e):
        """FACTUUR LIJNEN (19060)."""
        x, s0, s1 = self.x, self.srt0, self.srt1
        x.p("<cac:", s0, "Line>")
        x.p("<cbc:ID>", wnum(self.lnnr), "</cbc:ID>")
        x.p("<cbc:", s1, "dQuantity unitCode='ZZ'>", pu(P, a10), "</cbc:", s1, "dQuantity>")
        x.bedrag("<cbc:LineExtensionAmount currencyID='EUR'>", g + r if kt2 == self.f014 else g + r - kt2,
                 "</cbc:LineExtensionAmount>")
        if r != 0:
            x.p("<cac:AllowanceCharge>")
            x.p("<cbc:ChargeIndicator>", "true", "</cbc:ChargeIndicator>")
            x.p("<cbc:AllowanceChargeReasonCode>", "AEO", "</cbc:AllowanceChargeReasonCode>")
            x.p("<cbc:AllowanceChargeReason>", "Recupel", "</cbc:AllowanceChargeReason>")
            x.bedrag("<cbc:Amount currencyID='EUR'>", r, "</cbc:Amount>")
            x.p("</cac:AllowanceCharge>")
        if not (kt2 == 0 or kt2 == self.f014):
            x.p("<cac:AllowanceCharge>")
            x.p("<cbc:ChargeIndicator>", "false", "</cbc:ChargeIndicator>")
            x.p("<cbc:AllowanceChargeReasonCode>", "95", "</cbc:AllowanceChargeReasonCode>")
            x.p("<cbc:AllowanceChargeReason>", "Discount", "</cbc:AllowanceChargeReason>")
            x.bedrag("<cbc:Amount currencyID='EUR'>", kt2, "</cbc:Amount>")
            x.p("</cac:AllowanceCharge>")
        x.p("<cac:Item>")
        x.p("<cbc:Description>", _r(om), "</cbc:Description>")
        x.p("<cbc:Name>", _r(tp), "</cbc:Name>")
        x.p("<cac:SellersItemIdentification>")
        x.p("<cbc:ID>", _r(tp), "</cbc:ID>")
        x.p("</cac:SellersItemIdentification>")
        x.p("<cac:ClassifiedTaxCategory>")
        # global5 test hier CT=5 i.p.v. C10=5: code 5 wordt "E"
        btw = {4: "K", 1: "S", 2: "S", 3: "S", 6: "Z", 8: "G"}.get(c10, "E")
        x.p("<cbc:ID>", btw, "</cbc:ID>")
        x.p("<cbc:Percent>", pu(P, self.b9[c10] * 100 if c10 else 0), "</cbc:Percent>")
        x.p("<cac:TaxScheme>")
        x.p("<cbc:ID>VAT</cbc:ID>")
        x.p("</cac:TaxScheme>")
        x.p("</cac:ClassifiedTaxCategory>")
        x.p("</cac:Item>")
        x.p("<cac:Price>")
        x.bedrag("<cbc:PriceAmount currencyID='EUR'>", e, "</cbc:PriceAmount>")
        x.p("</cac:Price>")
        x.p("</cac:", s0, "Line>")


def start(t, d):
    Efact2(t, d).run()
