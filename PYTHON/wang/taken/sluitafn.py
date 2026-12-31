r"""
AF 15 / AL 15 - AFSLUITEN BOEKJAAR (SLUITAFN, D52, "AFSLUITEN JAAR - ALAIN - SLUITAFN'-NR 15 - D52- MENU.AL").

Zoals global5 (E1 = 1, S00 = 1: uitgaande facturen in de nieuwe structuur):
  datum 3112JJ (hoogstens 1 jaar verschil met de menudatum), dan de controles:
    financieel dagboek FINBKA0/1 (D18) nog niet afgesloten (Z(5) >= 0), UFAKA12J (D23) afgesloten (U(26) < 0),
    IFAKA12J (D22) afgesloten (I(4) < 0), de kopiemappen nplplat_historiek\JJJJ\Vr/Na afsluiten dec en de
    bestanden van PREAFSL in I:\platters\JJJJ (Investeringen..., Klantenstaat, ..., Proefbalans);
  bevestiging (AFSLUITEN=1), dan na elkaar:
    1 BTW-listing: J:\BTW\XML\JJJJ\VATLIST-JJJJ.XML (klanten uit KLIKEY, per btw-nummer, omzet >= 250)
    2 overzicht btw-aangiften (uitgaande en inkomende factuurboeken per maand) -> I:\platters\JJJJ\
      Overzicht BTW aangiften.txt
    3 kopie van de platters naar nplplat_historiek\JJJJ\Vr afsluiten jr
    4 cumuls: klanten S(3)=S(4), S(4)=S(5)=0 (niet bij particuliere huurders .7), leveranciers idem,
      onkostenrekeningen 21000-21499 (21258-21261 houden S(4)), P(1..3)=0, C(1)=1; eindstock 21255 -> beginstock 21254
    5 financieel dagboek afsluiten (Z(5) negatief) en dat van volgend jaar aanmaken
    6 AANKOPjj (D22) voor volgend jaar
    7 investeringen overboeken (16000 .. A(29)-1, D19 sector + 18000)
    8 jaargegevens voortverkopers wissen (verkoopfiles A#nnnnn)
    9 kopie naar nplplat_historiek\JJJJ\Na afsluiten jr, melding en e-mail "Afsluiten boekjaar: JJJJ".
Alles in de werkkopie (overlay) en de SERVER2012-kopie (J: = SERVER2012\Boekhouding\global_data,
I:\platters = SERVER2012\nplplatv6\platters), nooit naar J: of de Wang-platters. De e-mail gaat via het standaard
mailprogramma, zolang "mail_test" aan staat naar het eigen adres. Bezet zetten wordt niet nagebootst.
"""
import os
from decimal import ROUND_HALF_UP, Decimal

from .. import config, mail
from ..gemeen import druk_return, pu, pus, wnum
from ..platters import kopieer_platters, open_platter, schrijf_da_reeks, schrijf_dc, schrijf_reeks
from ..relaties import dc, vergeet_cache
from ..wangbestand import pack, unpack
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E9 = 250
E_ = "EURO"
L01 = "*" * 60
P1 = " ### !####!" + "+##,###,###.##!" * 8
P2 = " " * 115 + "!+##,###,###.##!+##,###,###.##!"
P3 = " ### !####! +##,###,###.##!"
P4 = " ### !###########! +##,###,###.##!"
G0S = ["###########", "+###########", "###########.##", "-###########.##"]
TAKEN = ["NAKIJKEN OF BOEKJAAR KAN AFGESLOTEN WORDEN", None, "AANMAKEN XML BESTAND VOOR BTWLISTING",
         "OVERZICHTLIJST BTWAANGIFTEN", "KOPIE VAN ADMINISTRATIE",
         "OVERBOEKEN CUMULS KLANTEN/LEVERANCIERS/ONKOSTENREKENINGEN", "JAARGEGEVENS VOORTVERKOPERS WISSEN",
         "AFSLUITEN FINANCIEEL DAGBOEK", "AANMAKEN BESTAND SPLITSEN AANKOPEN", "OVERBOEKEN INVESTERINGEN"]
BESTANDEN = ["Investeringen lopend jaar", "Investeringen tem vorig jaar", "Klantenstaat", "Leveranciersfiches",
             "Leveranciersstaat", "Omzet Leveranciers", "Omzet voortverkopers", "Onkostenfiches", "Proefbalans"]
MAIL_AAN = "adcom@dhollander.be"
MAIL_TEKST = ("\r\nAlain,\r\n\r\nHet boekjaar is succesvol afgesloten.\r\n\r\n"
              "De locatie van de bestanden is de volgende I:\\platters\\JJJJ.\r\n\r\nm.v.g.\r\n\r\n"
              "De boekhouding.\r\n\r\n\r\nZie hierbij de link naar onze Algemene Verkoopsvoorwaarden:\r\n\r\n"
              "https://dhollander.be/algemene-verkoopsvoorwaarden")


class _Fout(Exception):
    """ER0=1: terug naar de datumvraag (1210)."""


def wround(x, n=0):
    return float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP))


def i_map(nd):
    return os.path.join(config.SERVER_MAP, "nplplatv6", "platters", nd)


def historiek(nd, *rest):
    return os.path.join(config.SERVER_MAP, "Boekhouding", "nplplat_historiek", nd, *rest)


def conv_g(g, gf0, g0):
    """GETAL --> STRING (9150): CONVERT met G0$(), voorloopnullen weg."""
    img = G0S[(gf0 - 1) * 2 + g0 - 1]
    dec = 2 if "." in img else 0
    lengte = img.count("#")
    s = f"{abs(wround(g, dec)):0{lengte + (dec and 1)}.{dec}f}"
    if img[0] == "+":
        s = ("-" if g < 0 else "+") + s
    elif img[0] == "-":
        s = ("-" if g < 0 else " ") + s
    if s[:1] == " ":
        s = s[1:]
    s = s.ljust(16)
    p = next((i + 1 for i, ch in enumerate(s[1:]) if ch != "0"), 0)
    g3 = s[p:]
    if g0 == 1:
        gs = g3
    elif gf0 == 1 or g < 0:
        gs = s[:1] + g3
    else:
        gs = g3
    gs = gs.rstrip(" ")
    if gs == "":
        return "0"
    if gs == "+":
        return "+0"
    if gs == ".00":
        return "0.00"
    return gs


def _rec(dev, sector):
    """DATA LOAD DA T#x,(sector) K,N$(),C$,T$ (None als daar geen record staat)."""
    try:
        w, _ = open_platter(dev).waarden(sector)
    except (ValueError, IndexError):
        return None
    if len(w) < 9 or not isinstance(w[0], float):
        return None
    k, n1, n2, n3, n4, n5, n6, c, t = w[:9]
    return {"K": w[0], "N": [None, n1, n2, n3, n4, n5, n6], "S": [None] + unpack(n5, 9, True),
            "P": [None] + unpack(n6, 6), "C": [None] + unpack(c, 2), "T": t, "T2": [None] + unpack(t[45:48], 2)}


def _velden(r, p=True):
    """WEGSCHR (4570 / 11860-11900): C(8)=0 (klant) en "z" op STR(N$(3),30,1)."""
    n3 = bytearray(r["N"][3])
    n3[29] = ord("z")
    n6 = pack(r["P"][1:11], 6) if p else bytes(r["N"][6])
    return [float(r["K"]), bytes(r["N"][1]), bytes(r["N"][2]), bytes(n3), bytes(r["N"][4]),
            pack(r["S"][1:7], 9, True), n6, pack(r["C"][1:9], 2), bytes(r["T"])]


def _huurder(k):
    return int(round(k % 1 * 10, 6)) == 7


class Sluitafn:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        a = dc("D19", "KLIENTA")
        self.a = [None] + [float(x) for x in a[:55]]
        b9 = dc("D11", "NBTWCD")
        self.b9s = [None] + [x.decode("latin-1") if isinstance(x, (bytes, bytearray)) else str(x) for x in b9[50:100]]
        self.c0 = [None] + [float(x) for x in dc("D19", "INVESTCD")[:28]]
        try:
            pr = dc("D11", "PRINTERS")
            self.p09 = pr[5].decode("latin-1").rstrip(" ") if isinstance(pr[5], (bytes, bytearray)) else ""
        except (KeyError, IndexError, FileNotFoundError):
            self.p09 = ""

    # ------------------------------------------------------------------ hoofdprogramma (1120-2210)
    def run(self):
        t = self.t
        t.cls()
        t.at(0, 10).p("AFSLUITEN BOEKJAAR - ALAIN - ")
        t.at(2, 30, 49).p("PRINTER : ", self.p09, "-", " /A4", "-", " /LC")
        t.at(4, 10).p("Volgende taken worden uitgevoerd:")
        for r, s in enumerate(TAKEN, 6):
            if s:
                t.at(r, 10).p(s)
        while True:
            try:
                if not self.datum():
                    return
                if not self.controles():
                    continue
                while True:
                    t.at(18, 10)
                    x = t.getal("BOEKJAAR:" + wnum(self.j2) + " KAN AFGESLOTEN WORDEN (AFSLUITEN=1 / EINDE=0) : ", 2, leeg=0)
                    if isinstance(x, (int, float)):
                        break
                if x != 1:
                    return
                self.afsluiten()
                return
            except _Fout:
                continue

    def datum(self):
        """1210-1290."""
        t = self.t
        while True:
            t.at(17, 10)
            d2 = t.getal("DATUM(3112## / EINDE=0) : ", 8, leeg=0)
            if not isinstance(d2, (int, float)):
                continue
            if d2 == 0:
                return False
            d2 = int(d2)
            if d2 // 100 != 3112:
                continue
            if abs(d2 % 100 - self.d1 % 100) <= 1:
                break
            t.at(19, 10)
            t.invoer("JAARTAL VERSCHILT MEER DAN 1 JAAR TOV VAN MENUDATUM (DRUK RETURN): ", 4)
            t.at(19, 10, 69)
        self.d2 = d2
        self.j = d2 % 10
        self.j1 = self.j + 1
        self.j2 = (2000 if d2 % 100 < 80 else 1900) + d2 % 100
        self.nd = f"{self.j2:04d}"
        self.vj = self.j2 + 1
        return True

    def melding(self, tekst):
        self.t.at(21, 0, 79)
        self.t.invoer(tekst, 4)

    def controles(self):
        """1360-1570."""
        self.b_naam = "FINBKA1" if self.j % 2 else "FINBKA0"
        z = dc("D18", self.b_naam)
        if z[4] < 0:
            self.melding("FINANCIEEL DAGBOEK REEDS AFGESLOTEN (DRUK RETURN): ")
            return False
        m1 = f"{self.j + 120:03d}"
        u = dc("D23", "UFAKA" + m1)
        if not u[25] < 0:
            self.melding("UITGAAND FAKTUURBOEK NIET AFGESLOTEN (DRUK RETURN): ")
            return False
        i = dc("D22", "IFAKA" + m1)
        self.f = float(i[1])
        if not i[3] < 0:
            self.melding("INKOMEND FAKTUURBOEK NIET AFGESLOTEN (DRUK RETURN): ")
            return False
        if not self.kan_afsluiten():
            self.melding(f"BOEKJAAR: {self.nd} KAN NIET AFGESLOTEN WORDEN - MAPPEN /  BESTANDEN TEKORT (DRUK RETURN): ")
            return False
        return True

    def kan_afsluiten(self):
        """NAKIJKEN OF JAAR KAN AFGESLOTEN WORDEN (12120)."""
        fl2 = historiek(self.nd)
        if not os.path.isdir(fl2):
            self.melding(f"KOPIE MAP: \\\\server2012\\boekhouding\\nplplat_historiek\\{self.nd} AFSLUITJAAR BESTAAT "
                         "NIET (DRUK RETURN): ")
            return False
        for fl0 in ("Vr afsluiten dec", "Na afsluiten dec"):
            if not os.path.isdir(os.path.join(fl2, fl0)):
                self.melding(f"MAP: {fl0} BESTAAT NIET (DRUK RETURN): ")
                return False
        fl2 = i_map(self.nd)
        if not os.path.isdir(fl2):
            self.melding("MAP AFSLUITJAAR BESTAAT NIET (DRUK RETURN): ")
            return False
        for fl0 in BESTANDEN:
            if not os.path.exists(os.path.join(fl2, fl0 + ".txt")):
                self.melding(f"BESTAND: {fl0} BESTAAT NIET (DRUK RETURN): ")
                return False
        return True

    def afsluiten(self):
        """1840-2210."""
        t = self.t
        if not self.btw_listing():
            raise _Fout
        self.lijst_btw()
        if not self.kopie(0):
            raise _Fout
        self.cumuls()
        self.financieel_dagboek()
        self.aankoopfile()
        self.investeringen()
        self.voortverkopers()
        if not self.kopie(1):
            raise _Fout
        while True:
            t.at(21, 0, 79)
            if t.invoer("BOEKJAAR: " + wnum(self.j2) + " is succesvol afgesloten (VERDER=1) :", 2).strip() == "1":
                break
        self.email()

    # ------------------------------------------------------------------ BTW-listing (7310-10390)
    def klikey(self):
        """De sleutels van KLIKEY per DATA LOAD DC #5,I$() (240 per keer); HEX(FF) = rest van het blok overslaan."""
        w = dc("D19", "KLIKEY")
        for i in range(0, len(w), 240):
            for b in w[i:i + 240]:
                if not isinstance(b, (bytes, bytearray)) or b[:1] == b"\xff":
                    break
                yield bytes(b)

    def klant(self, i0):
        """OPHALEN KLIENT (10410): S(3..6)/100 bij euro komma."""
        r = _rec("D19", i0 + 10000)
        if r is None:
            return None
        if r["T2"][2] == 1:
            for u in range(3, 7):
                r["S"][u] = r["S"][u] / 100
        return r

    def btw_doorloop(self, groep):
        """De lus van 9280-9630 (en 7480-7860): groep(t1, t2, s01) bij elke wissel van btw-nummer.
        Geeft (t1, t2, s01) van de laatste groep, None bij een fout."""
        t = self.t
        c, d02, t1, t2, s_, s01 = 0, 0, 0.0, 0.0, ".", 0
        for b in self.klikey():
            if unpack(b[:2], 4)[0] != 9999:
                c = 1
                continue
            kl = b[2:11]
            if not all(48 <= x <= 57 for x in kl):
                c = 1
                continue
            if c and s_[:9] != kl.decode("latin-1") and d02 == 1:
                groep(t1, t2, s01)
                d02, t1, t2 = 0, 0.0, 0.0
            c = 1
            k1 = unpack(b[12:15], 6)[0]
            i0 = int(k1 / 10)
            if i0 > 19999:
                continue
            r = self.klant(i0)
            if r is None:
                continue
            s = r["S"]
            if s[1] in (0, 97, 999999922):
                continue
            k0 = int(kl)
            s01 = int(r["C"][6] / 10) * 10 ** 9 + s[1]
            t.at(21, 0, 79).p(wnum(r["K"]), wnum(k0), wnum(s01))
            s_ = kl.decode("latin-1") if k0 != 999999922 else "NR.IN AANVR"
            if k0 != s[1]:
                continue
            if s01 % 100 != 97 - (s01 // 100) % 97:
                t.at(22, 0)
                t.invoer("VERKEERD BTW NR BIJ KLANT: " + wnum(r["K"]) + " (DRUK RETURN): ", 4)
                return None
            if _huurder(r["K"]) and int(r["K"]) >= 4500:
                if r["P"][3] == 0:
                    continue
                # RECONSTRUCTIE FACTUUR (9770 / 10610): F(7) wordt nooit gevuld -> altijd een fout
                t.at(22, 0)
                t.invoer("FOUT IN LINK KL - FACT (DRUK RETURN): ", 4)
                return None
            s1 = list(s)
            e3 = r["T2"][2]
            if e3 != E1:
                for v2 in (4, 5):
                    s1[v2] = wround(s1[v2] / E0, 2) if e3 == 0 else wround(s1[v2] * E0, 0)
            t1, t2, d02 = round(t1 + s1[4], 2), round(t2 + s1[5], 2), 1
        return t1, t2, s01

    def btw_listing(self):
        """BTW-LISTING (7310)."""
        tel = {"l8": 0, "t6": 0.0, "t7": 0.0}

        def teller(t1, t2, s01=0):
            if abs(t1) >= E9:
                tel["l8"] += 1
                tel["t6"] = round(tel["t6"] + t1, 2)
                tel["t7"] = round(tel["t7"] + t2, 2)

        laatst = self.btw_doorloop(teller)
        if laatst is None:
            return False
        teller(*laatst)  # Laatste noteren (9650)
        self.t6, self.t7, self.akl1 = tel["t6"], tel["t7"], 1
        self.b1 = self.b2 = 0.0
        x = self.xml = Druk()
        x.p("<?xml version='1.0' encoding='ISO-8859-1' ?>")
        x.p()
        x.p("<ns2:ClientListingConsignment")
        x.p()
        x.p("xmlns='http://www.minfin.fgov.be/InputCommon'")
        x.p("xmlns:ns2='http://www.minfin.fgov.be/ClientListingConsignment'")
        x.p()
        x.p("ClientListingsNbr='1'>")
        x.p()
        x.p("<ns2:ClientListing")
        x.p("VATAmountSum='", conv_g(self.t7, 2, 2), "'")
        x.p("TurnOverSum='", conv_g(self.t6, 2, 2), "'")
        x.p("ClientsNbr='", conv_g(tel["l8"], 1, 1), "'")
        x.p("SequenceNumber='1'>")
        x.p()
        for s in ("<ns2:Declarant>", "<VATNumber>0519841707</VATNumber>", "<Name>DHOLLANDER A.</Name>",
                  "<Street>ST.PIETERSKAAI 16</Street>", "<PostCode>8000</PostCode>", "<City>BRUGGE</City>",
                  "<CountryCode>BE</CountryCode>", "<EmailAddress>boekhouding@dhollander.be</EmailAddress>",
                  "<Phone>050318056</Phone>", "</ns2:Declarant>"):
            x.p(s)
        x.p()
        x.p("<ns2:Period>", conv_g(self.j2, 1, 1), "</ns2:Period>")
        x.p()
        if self.btw_doorloop(self.xml_klant) is None:  # einde (7880): de laatste groep komt niet in de XML
            return False
        x.p("</ns2:ClientListing>")
        x.p("</ns2:ClientListingConsignment>")
        map_ = os.path.join(config.J_MAP, "BTW", "XML", self.nd)
        os.makedirs(map_, exist_ok=True)
        x.bewaar(os.path.join(map_, f"VATLIST-{conv_g(self.j2, 1, 1)}.XML"))
        if self.t6 == self.b1 and self.t7 == self.b2:
            return True
        t = self.t
        t.cls()
        t.at(1, 20).p("XLM totalen").at(1, 50).p("FILE totalen")
        t.at(2, 20).p("TOT OMZET : ", wnum(self.t6)).at(2, 50).p(wnum(self.b1))
        t.at(3, 20).p("TOT BTW   : ", wnum(self.t7)).at(3, 50).p(wnum(self.b2))
        self.melding("VERSCHIL IN TOTALEN TS XLM & FILE (DRUK RETURN): ")
        return False

    def xml_klant(self, t1, t2, s01):
        """UITPRINTEN LIJN - NIEUW (7990) en XLM - KLANT DETAILGEG (8900); S01 = die van de laatst gelezen sleutel."""
        if abs(t1) < E9:
            return
        x = self.xml
        btw = f"{int(s01):010d}" if s01 < 10 ** 10 else ""
        x.p("<ns2:Client SequenceNumber='", conv_g(self.akl1, 1, 1), "'>")
        x.p("<ns2:CompanyVATNumber")
        x.p("issuedBy='BE'>", btw, "</ns2:CompanyVATNumber>")
        x.p("<ns2:TurnOver>", conv_g(t1, 2, 2), "</ns2:TurnOver>")
        x.p("<ns2:VATAmount>", conv_g(t2, 2, 2), "</ns2:VATAmount>")
        x.p("</ns2:Client>")
        self.akl1 += 1
        self.b1, self.b2 = round(self.b1 + t1, 2), round(self.b2 + t2, 2)

    # ------------------------------------------------------------------ LIJST BTW-AANGIFTES (2230-2920)
    def lijst_btw(self):
        j, w = self.j, Druk()
        b9 = self.b9s
        t = [0.0] * 29
        w.t("LISTING VAN UITGAANDE FACTUURBOEKEN DH. A").komma().t("DATUM:", wnum(self.d2)).komma()
        w.p("ALLE BEDRAGEN IN ", E_)
        w.hx("\n")
        w.p(pu(P1, "MND", ".", b9[1], b9[2], b9[3], b9[4], b9[5], b9[6], b9[8], "MAANDTOT"))
        t5 = 0.0
        for i in range(1, 13):
            m1 = i * 10 + j
            u = [None] + [float(x) for x in dc("D23", f"UFAKA{m1:03d}")[:28]]
            e3 = u[25]
            u1 = list(u)
            if e3 != E1:
                for v2 in range(1, 25):
                    u1[v2] = wround(u1[v2] * E0, 0) if e3 != 0 else wround(u1[v2] / E0, 2)
            t1 = u1[2] + u1[3] + u1[4] + u1[5] + u1[6] + u1[7] + u1[8]
            t2 = u1[21] + u1[22] + u1[23] + u1[24]
            t3 = u1[12] + u1[13] + u1[14] + u1[15] + u1[16] + u1[17] + u1[18]
            t4 = t1 + t2 + t3
            t5 += t4
            w.p(pu(P1, m1, "FAKT", *u1[2:9], t1))
            w.p(pu(P1, m1, "KAS", u1[21], u1[22], u1[23], u1[24], 0, 0, 0, t2))
            w.p(pu(P1, m1, "KN", *u1[12:19], t3))
            w.p(pu(P2, t4, t5))
            for k in range(1, 29):
                t[k] += u1[k]
        w.p(pus(P1, "TOT", "FAKT", *t[2:9]))
        w.p(pus(P1, "TOT", "KAS", t[21], t[22], t[23], t[24], 0, 0, 0))
        w.p(pus(P1, "TOT", "KN", *t[12:19]))
        w.p(L01 + L01)
        w.p(pus(P1, "TOT", "ONTV", t[2] + t[21], t[3] + t[22], t[4] + t[23], t[5] + t[24], t[6], t[7], t[8]))
        w.p(L01 + L01)
        ontv = t[2] + t[3] + t[4] + t[5] + t[6] + t[7] + t[8] + t[21] + t[22] + t[23] + t[24]
        kn = t[12] + t[13] + t[14] + t[15] + t[16] + t[17] + t[18]
        w.t(pu(P3, "TOT", "ONTV", ontv))
        w.t(pu(P3, "TOT", "KN: ", kn))
        w.p(pu(P3, "NET", "ONTV", ontv + kn))
        w.hx("\f")
        t = [0.0] * 29
        w.t("LISTING VAN INKOMENDE FACTUURBOEKEN DH. A").komma().t("DATUM:", wnum(self.d2)).komma()
        w.p("ALLE BEDRAGEN IN ", E_)
        w.hx("\n")
        w.p(pu(P1, "MND", ".", "GOED.", "KOST.", "INVEST.", "N AFTR G", "INTRA VERW", "0% KB", ".", "MAANDTOT"))
        t5 = 0.0
        for i in range(1, 13):
            m1 = i * 10 + j
            ii = [None] + [float(x) for x in dc("D22", f"IFAKA{m1:03d}")[:28]]
            e3 = int(abs(ii[4]) / 10 ** 4)
            i1 = list(ii)
            if e3 != E1:
                for v2 in range(5, 29):
                    i1[v2] = wround(i1[v2] * E0, 0) if e3 != 0 else wround(i1[v2] / E0, 2)
            t1 = i1[6] + i1[7]
            t2 = i1[18] + i1[19]
            t4 = t1 + t2
            t5 += t4
            w.p(pu(P1, m1, "FAKT", *i1[6:12], 0, t1))
            w.p(pu(P1, m1, "KN", *i1[18:24], 0, t2))
            w.p(pu(P2, t4, t5))
            for k in range(1, 29):
                t[k] += i1[k]
        w.p(pus(P1, "TOT", "FACT", *t[6:12], 0))
        w.p(pus(P1, "TOT", "KN", *t[18:24], 0))
        w.p(L01 + L01)
        w.p(pu(P4, "TOT", "GOED INK FACT :", t[6]))
        w.p(pu(P4, "TOT", "GOED INK KN :", t[18]))
        w.p(pu(P4, "TOT", "GOEDEREN :", t[6] + t[18]))
        w.hx("\f")
        try:  # STOCKEREN PRINTER.TXT (11950)
            w.bewaar(os.path.join(i_map(self.nd), "Overzicht BTW aangiften.txt"))
        except OSError:
            self.melding("FOUT BIJ KOPIEREN PRINTER.TXT FILE (DRUK RETURN): ")
            raise _Fout

    # ------------------------------------------------------------------ KOPIES (11120)
    def kopie(self, a09):
        t = self.t
        fl4 = "Na afsluiten jr" if a09 == 1 else "Vr afsluiten jr"
        doel = historiek(self.nd, fl4)
        if os.path.isdir(doel):
            while True:
                t.at(21, 0, 79)
                y = t.invoer(f"KOPIE GEGEVENS: \\{fl4} WORDEN OVERSCHREVEN (OK=1/NEE=0): ", 2).strip()
                if y in ("0", "1"):
                    break
            if y == "0":
                return False
        try:
            t.at(20, 0, 79).p("KOPIE PLATTERS NAAR " + doel[-58:])
            kopieer_platters(doel, lambda m: t.at(21, 0, 79).p(m))
        except OSError:
            self.melding("FOUT BIJ KOPIEREN PLATTERS (DRUK RETURN): ")
            return False
        t.at(20, 0, 79)
        t.at(21, 0, 79)
        return True

    # ------------------------------------------------------------------ CUMULS (2940-3470)
    def cumuls(self):
        t = self.t
        t.cls()
        t.p("OVERBRENGEN CUMULS EN P")
        t.at(10, 10).p("KLANT : ")
        uit = []
        for i in range(1, int(self.a[5]) + 1):
            if i % 100 == 0:
                t.at(10, 20).p(wnum(i))
            r = _rec("D19", i + 10000)
            if r is None:
                continue
            if not _huurder(r["K"]):
                r["S"][3] = r["S"][4]
                r["S"][4] = r["S"][5] = 0
            r["C"][8] = 0
            uit.append((i + 10000, _velden(r)))
        schrijf_da_reeks("D19", uit, f"SLUITAFN {self.nd} cumuls klanten")
        t.at(12, 10).p("LEVERANCIER : ")
        uit = []
        for i in range(20000, 21000):
            if i % 100 == 0:
                t.at(12, 30).p(wnum(i))
            r = _rec("D19", i + 10000)
            if r is None:
                continue
            r["S"][3] = r["S"][4]
            r["S"][4] = r["S"][5] = 0
            r["C"][8] = 0
            uit.append((i + 10000, _velden(r)))
        schrijf_da_reeks("D19", uit, f"SLUITAFN {self.nd} cumuls leveranciers")
        t.at(14, 10).p("ONKOST : ")
        uit = []
        for i in range(21000, 21500):
            if i % 100 == 0:
                t.at(14, 30).p(wnum(i))
            r = _rec("D19", i + 10000)
            if r is None:
                continue
            r["S"][3] = r["S"][4]
            if i < 21258 or i > 21261:
                r["S"][4] = 0
            r["S"][5] = 0
            r["P"][1] = r["P"][2] = r["P"][3] = 0
            r["C"][1] = 1
            r["C"][8] = 0
            uit.append((i + 10000, _velden(r)))
        schrijf_da_reeks("D19", uit, f"SLUITAFN {self.nd} cumuls onkosten")
        t.at(16, 10).p("OVERBOEKEN EIND-BEGIN STOCK")
        r = _rec("D19", 21255 + 10000)
        x0 = r["S"][3]
        r["S"][4] = x0
        r["C"][8] = 0
        r2 = _rec("D19", 21254 + 10000)
        r2["S"][4] = x0
        r2["C"][8] = 0
        self.p8 = r2["P"][8]  # P() van de laatst gelezen rekening: gebruikt bij de investeringen (11580)
        schrijf_da_reeks("D19", [(21255 + 10000, _velden(r)), (21254 + 10000, _velden(r2))],
                         f"SLUITAFN {self.nd} eind/beginstock")

    # ------------------------------------------------------------------ FINANCIEEL DAGBOEK (4090-4330)
    def financieel_dagboek(self):
        z = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        z[5] = -z[5]
        schrijf_dc("D18", self.b_naam, z[1:41], f"SLUITAFN {self.nd} {self.b_naam} afgesloten")
        z[1] = float(self.vj)
        z[2] = z[3] = z[4] = z[5] = 1.0
        z[6] = 0.0
        for k in range(7, 16):
            z[k] = z[k] + z[k + 10] + z[k + 20]
        for k in range(16, 37):
            z[k] = 0.0
        nieuw = "FINBKA1" if self.b_naam == "FINBKA0" else "FINBKA0"
        schrijf_dc("D18", nieuw, z[1:41], f"SLUITAFN {self.vj} {nieuw} aangemaakt")
        vergeet_cache()

    # ------------------------------------------------------------------ AANKOOPFILE (4350-4440)
    def aankoopfile(self):
        c1 = self.j1 % 10
        a1 = [float(self.vj), 0.0, 1.0, self.f, 1.0] + [0.0] * 43 + [1.0]
        schrijf_reeks("D22", f"AANKOP{c1:02d}", [a1], f"SLUITAFN AANKOP{c1:02d} {self.vj}")
        vergeet_cache()

    # ------------------------------------------------------------------ INVESTERINGEN (11390-11930)
    def investeringen(self):
        t = self.t
        t.cls()
        uit = []
        a29 = int(self.a[29])
        for i in range(16000, 18501):
            if i == a29:
                break
            t.at(10, 10, 69).p("INVESTERING : ", wnum(i), " WORDT AFGEWERKT")
            r = _rec("D19", i + 18000)
            if r is None:
                continue
            s, c = r["S"], r["C"]
            if int(r["K"]) != 0 and s[6] > 0:
                n2 = bytes(r["N"][2])
                if self.p8 == 0 and n2[:1] == b".":
                    if s[3] - s[5] < s[4]:
                        s[4] = s[3] - s[5]
                    s[5] = s[5] + s[4]
                    s[6] = max(s[3] - s[5], 0)
                    c[1] += 1
                    c[2] += 1
                    c[3] = max(c[3] - 1, 0)
                    ci = 21 + c[1] if c[4] == 8 else c[4] + 10
                    c0 = self.c0[ci] if 1 <= ci <= 28 else 0.0
                    # S(4)=ROUND(S(3)*C0(C),E02), in euro komma: (S(3)/100*C0) op 2 decimalen, *100
                    s[4] = int((Decimal(int(s[3])) * Decimal(repr(c0))).quantize(Decimal(1), ROUND_HALF_UP))
                    if s[6] == 0:
                        c[2] = s[4] = 0
                    c[8] = 1
                else:
                    s[4] = 0
            uit.append((i + 18000, _velden(r, p=False)))
        if uit:
            schrijf_da_reeks("D19", uit, f"SLUITAFN {self.nd} investeringen overgeboekt")

    # ------------------------------------------------------------------ VOORTVERKOPERS (3840-4070)
    def voortverkopers(self):
        from . import inverkgr
        t = self.t
        t.cls()
        t.at(2, 0).p("WISSEN JAARGEGEVENS ALLE VOORTVERKOPERS JAAR: ", wnum(self.vj))
        j4 = self.vj % 2 or 2
        inverkgr.wis_jaar(self.d, j4, "SLUITAFN")

    # ------------------------------------------------------------------ VERSTUREN EMAIL (12920)
    def email(self):
        t = self.t
        st = config.station()
        if st.get("mail_test", True) and not st.get("mail_eigen_adres") and not mail.via_o365():
            while True:
                t.at(22, 0, 80)
                a = t.invoer("EIGEN E-MAILADRES VAN DEZE PC (TEST): ", 50).strip()
                if "@" in a:
                    break
            st["mail_eigen_adres"] = a
            config.bewaar_station(st)
            t.at(22, 0, 80)
        aan = st.get("mail_eigen_adres", "") if st.get("mail_test", True) else MAIL_AAN
        try:
            mail.verstuur(aan, f"Afsluiten boekjaar: {self.nd}", MAIL_TEKST, [], tonen=False, t=self.t)
        except mail.MailFout as e:
            t.at(20, 0, 79).p(f"MAIL: {e}"[:79])
            self.melding("Fout bij versturen e-mail (DRUK RETURN): ")


def start(t, d):
    Sluitafn(t, d).run()
