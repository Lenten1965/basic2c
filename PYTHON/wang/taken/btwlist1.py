r"""
AL 16 - BTW-LISTING (BTWLIST1, D52, "OPMAKEN BTW LISTENING - ALAIN").

Zoals global5 (nieuwe structuur uitgaande facturen, S00=1):
  1e doorloop van KLIKEY (OPHALEN TOTAALGEG): het aantal afnemers met |omzet| >= 250 euro en de totalen;
  2e doorloop: per btw-nummer (sleutels 9999 + 9 cijfers, eerste cijfer 1-9) de omzet S(4) en btw S(5) van de
  klanten met dat nummer (huurders x.7 vanaf 4500: reconstructie uit hun facturen); vanaf 250 euro (of -250)
  komt de afnemer in
    - BTW<JJJJ>.TXT (records van 128 tekens: 555555, 000000, één per afnemer, 999999),
    - BTWFILE<JJ>.TXT (volgnr, btw-nr, omzet, btw met decimale komma, totaal),
    - J:\BTW\XML\VATLIST-<JJJJ>.XML (versie 2/2012),
    - de papieren lijst (22 afnemers per blad, bladtotalen, totaal);
  daarna de begeleidingsnota en de controle van de XML-totalen tegen de bestandstotalen.
Bestanden: BTW*.TXT in SERVER2012\nplplatv6\platters, de XML in de SERVER2012-kopie van J:.
"""
import os

from .. import config
from ..gemeen import _VELD, _getal, druk_return, kies_uitvoer, lever_af, wnum
from ..platters import open_platter
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import unpack
from .sluitafn import conv_g
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E2 = 2
E9 = 250
BTW_NR = 519841707
P7100 = " ###      BE#########        -#############.##     -##############.##"
P7240 = " ###      #############      -#############.##     -##############.##"
P7440 = " ############################ -############.##      -#############.##"


class _Stop(Exception):
    pass


def pk(image, *waarden):
    """PRINTUSING met $OPTIONS decimaalteken ',' (8520): in de getalvelden wordt de punt een komma."""
    uit, i, w = [], 0, list(waarden)
    for m in _VELD.finditer(image):
        uit.append(image[i:m.start()])
        veld = m.group(0)
        if w:
            v = w.pop(0)
            s = _getal(v, veld)
            uit.append(s if isinstance(v, str) else s.replace(".", ","))
        else:
            uit.append(" " * len(veld))
        i = m.end()
    uit.append(image[i:])
    return "".join(uit)


def knum(v):
    """PRINT van een getal met $OPTIONS ','."""
    return wnum(v).replace(".", ",")


def _klant(i0):
    """OPHALEN KLIENT (2910): DATA LOAD DA T#2,(L) K,N$(),C$,T$; euro: S(3..6)/100."""
    try:
        w, _ = open_platter("D19").waarden(i0 + 10000)
    except (ValueError, IndexError):
        return None
    if len(w) < 9 or not isinstance(w[0], float):
        return None
    k, n1, n2, n3, n4, n5, n6, c, t = w[:9]
    r = {"K": k, "N": [None, bytes(n1), bytes(n2), bytes(n3)], "S": [None] + unpack(n5, 9, True),
         "P": [None] + unpack(n6, 6), "C": [None] + unpack(c, 2), "T2": [None] + unpack(t[45:48], 2)}
    if r["T2"][2] == 1:
        for u in range(3, 7):
            r["S"][u] = r["S"][u] / 100
    return r


def _len(b):
    return len(b.rstrip(b" "))


class Btwlist1:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        jj = self.d1 % 100
        self.f1 = 2000 if jj < 80 else 1900
        self.j2 = self.f1 + jj
        self.b9 = [None] + list(d.btw)

    def map(self):
        return os.path.join(config.SERVER_MAP, "nplplatv6", "platters")

    # ---------------------------------------------------------------- 1090
    def run(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("UITPRINTEN VAN BTW-LISTING - ALAIN")
            t.at(4, 0).p("BESTAND VR BTW-DIENST (BTWxxxx.txt) WORDT OP SCHIJF I:\\NPLPLAT\\PLATTERS GEMAAKT")
            t.at(6, 0).p("PAPIEREN VERSIE WORDT ENKEL AANVAARD OP FORMULIEREN vd BTW ADMINISTRATIE")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            while True:  # 1150
                t.at(10, 0, 79)
                y0 = t.getal("BTWLISTING - OP SCHIJF=2 / OP PAPIER=1 / EINDE=0 / ANDERE PRINTER=-1 : ", 3, leeg=0)
                if isinstance(y0, (int, float)) and (y0 <= 0 or y0 in (1, 2)):
                    break
            if y0 == 0:
                return
            if y0 < 0:
                continue
            try:
                self.listing(int(y0), keuze)
            except _Stop:
                pass
            return

    # ---------------------------------------------------------------- KLIKEY
    def klikey(self):
        w = dc("D19", "KLIKEY")
        for i in range(0, len(w), 240):
            for b in w[i:i + 240]:
                if not isinstance(b, (bytes, bytearray)) or b[:1] == b"\xff":
                    break
                yield bytes(b)

    def stop(self, tekst):
        self.t.at(22, 0, 79)
        self.t.invoer("STOP " + tekst + " (DRUK RETURN): ", 2)
        raise _Stop

    def doorloop(self, groep):
        """1410-1780 / 7840-8230: groep() bij elke wissel van btw-nummer en aan het einde."""
        t = self.t
        c, d2, s_, self.s01 = 0, 0, ".", 0
        self.t1 = self.t2 = 0.0
        self.kl = None
        for b in self.klikey():
            if unpack(b[:2], 4)[0] != 9999:
                c = 1
                continue
            kl = b[2:11]
            if not all(48 <= x <= 57 for x in kl) or not 49 <= kl[0] <= 57:
                c = 1
                continue
            if c and s_[:9] != kl.decode("latin-1") and d2 == 1:
                groep()
                d2 = 0
            k1 = unpack(b[12:15], 6)[0]
            i0 = int(k1 / 10)
            c = 1
            if i0 > 19999:
                continue
            r = _klant(i0)
            if r is None:
                continue
            self.kl = r
            s = r["S"]
            self.s01 = 0
            if s[1] in (0, 97, 999999922):
                continue
            k0 = int(kl)
            t.at(20, 0, 79).p(wnum(r["K"]), wnum(k0), wnum(int(r["C"][6] / 10) * 10 ** 9 + s[1]))
            s_ = kl.decode("latin-1") if k0 != 999999922 else "NR.IN AANVR"
            if k0 != s[1]:
                continue
            s01 = int(r["C"][6] / 10) * 10 ** 9 + s[1]
            self.s01 = s01
            if s01 % 100 != 97 - (s01 // 100) % 97:
                self.stop("VERKEERD BTW NR")
            if int(round(r["K"] % 1 * 10, 6)) == 7 and int(r["K"]) >= 4500:
                if r["P"][3] == 0:
                    continue
                s0, s1 = self.reconstructie(r)
            else:
                s1v = list(s)
                e3 = r["T2"][2]
                if e3 != E1:
                    for v2 in (4, 5):
                        s1v[v2] = wround(s1v[v2] / E0, 2) if e3 == 0 else wround(s1v[v2] * E0, 0)
                s0, s1 = s1v[4], s1v[5]
            self.t1 = round(self.t1 + s0, 2)
            self.t2 = round(self.t2 + s1, 2)
            d2 = 1
        groep()

    def reconstructie(self, r):
        """RECONSTRUCTIE FACTUUR (8280) via de uitgaande facturen D23 (nieuwe structuur, 3100)."""
        n = r["P"][3]
        s0 = s1 = x2 = x3 = x4 = 0.0
        while True:
            l3, l4 = int(n / 4) + 10000, n % 4
            w, _ = open_platter("D23").waarden(l3)
            fu = bytes(w[l4])
            fu1 = [None] + unpack(fu[:30], 6)
            fu2 = [None] + unpack(fu[30:60], 9, True)
            if fu1[5] != int(r["K"]):
                self.stop("FOUT LINK KL-FACT")
            e4 = fu1[9] % 10
            if e4 == 1:
                for v2 in (1, 2, 3, 6):
                    fu2[v2] = fu2[v2] / 100
            f1 = [None, fu2[1], fu2[2], fu2[3]]
            f01 = fu1[7]
            c1, c2, c3 = (fu1[8] // 10 ** 5) % 10, (fu1[8] // 10 ** 4) % 10, (fu1[8] // 10 ** 3) % 10
            f2 = fu1[2] % 100
            jaar = (2000 if f2 < 80 else 1900) + f2
            if jaar < self.j2:
                break
            if e4 != E1:
                for v2 in (1, 2, 3):
                    f1[v2] = wround(f1[v2] / E0, 2) if e4 == 0 else wround(f1[v2] * E0, 0)
            s0 += f1[1] + f1[2] + f1[3]
            if c1:
                x2 = wround(f1[1] * self.b9[c1], E2)
            if c2:
                x3 = wround(f1[2] * self.b9[c2], E2)
            if c3:
                x4 = wround(f1[3] * self.b9[c3], E2)
            s1 += x2 + x3 + x4
            if f01 == 0:
                break
            n = f01
        return s0, s1

    # ---------------------------------------------------------------- 1200
    def listing(self, y0, keuze):
        t = self.t
        # OPHALEN TOTAALGEG (7800)
        tel = {"l8": 0, "t6": 0.0, "t7": 0.0}

        def teller():
            if abs(self.t1) >= E9:
                tel["l8"] += 1
                tel["t6"] = round(tel["t6"] + self.t1, 2)
                tel["t7"] = round(tel["t7"] + self.t2, 2)
            self.t1 = self.t2 = 0.0

        t.at(12, 0).p("EVEN GEDULD")
        self.doorloop(teller)
        self.l8, self.t6, self.t7 = tel["l8"], tel["t6"], tel["t7"]
        h1 = int(self.l8 / 22)
        if h1 % 22 != 0:
            h1 += 1
        self.h1 = h1
        self.akl0, self.akl1 = self.l8, 1
        self.a, self.l6, self.h0 = 1, 1, 2
        self.b = 0
        self.b1 = self.b2 = self.t3 = self.t4 = 0.0
        jj = self.d1 % 100
        self.btwfile = []  # BTWFILEjj.TXT
        self.btw = []  # BTWjjjj.TXT
        self.xml = Druk()
        self.w = Druk()
        self.rec_header()
        self.xml_hoofd()
        self.doorloop(self.lijn)
        # 2700 slot
        self.rec_trailer()
        self.b3 = self.b - 1
        self.b = 0
        self.afsluiten_blad()
        self.w.hx("\n\n")
        self.w.p(pk(P7440, "Totaalbedrag lijst : ", self.b1, self.b2))
        self.w.hx("\x0c")
        self.btwfile.append(pk(P7440, "Totaalbedrag lijst : ", self.b1, self.b2))
        self.xml.p("</ns2:ClientListing>")
        self.xml.p("</ns2:ClientListingConsignment>")
        map_ = self.map()
        os.makedirs(map_, exist_ok=True)
        with open(os.path.join(map_, f"BTWFILE{jj:02d}.TXT"), "wb") as f:
            f.write("".join(r + "\r\n" for r in self.btwfile).encode("cp1252", "replace"))
        with open(os.path.join(map_, f"BTW{self.j2:04d}.TXT"), "wb") as f:
            f.write(b"".join(r + b"\r\n" for r in self.btw))
        xmap = os.path.join(config.J_MAP, "BTW", "XML")
        os.makedirs(xmap, exist_ok=True)
        self.xml.bewaar(os.path.join(xmap, f"VATLIST-{self.j2}.XML"))
        if y0 == 1:
            nota = self.w
        else:
            nota = Druk()
        self.nota(nota)
        lever_af(t, nota.wang().rapport("btwlist1", formulier=0, kopies=1, liggend=False), keuze)
        if self.t6 == self.b1 and self.t7 == self.b2:
            return
        t.cls()
        t.at(1, 20).p("XLM totalen").at(1, 50).p("FILE totalen")
        t.at(2, 20).p("TOT OMZET : ", wnum(self.t6)).at(2, 50).p(wnum(self.b1))
        t.at(3, 20).p("TOT BTW   : ", wnum(self.t7)).at(3, 50).p(wnum(self.b2))
        self.stop("VERSCHIL IN TOTALEN TS XLM & FILE - WAT NU ??")

    # ---------------------------------------------------------------- UITPRINTEN LIJN - NIEUW (1800)
    def lijn(self):
        t1, t2 = self.t1, self.t2
        self.t1 = self.t2 = 0.0
        if t1 > 0:
            if t1 < E9:
                return
        elif abs(t1) < E9:
            return
        if self.b == 0:
            self.b = 1
            self.hoofding()
        r = self.kl
        self.rec_klant(r, self.s01, t1, t2)
        self.xml_klant(r, t1, t2)
        # 7480 UITPRINTEN LIJN (D<>6)
        w = self.w
        w.p(pk(P7100, self.b, self.s01, t1, t2))
        self.t3 += t1
        self.t4 += t2
        self.l6 += 1
        if self.l6 == 12:
            w.hx("\n\n")
        if self.l6 > 22:
            self.afsluiten_blad()
            self.l6 = 1
        self.btwfile.append(pk(P7100, self.b, self.s01, t1, t2))
        self.b1 = round(self.b1 + t1, 2)
        self.b2 = round(self.b2 + t2, 2)
        self.b += 1

    def hoofding(self):
        """UITPRINTEN HOOFDING - NIEUW (6890): H0 begint op 2, dus altijd de hoofding van de vervolgbladen."""
        w = self.w
        w.hx("\n\n\n")
        w.t("BTW LISTING Fa DHOLLANDER").tab(45).t("BE519841707").tab(65).p(wnum(self.f1 + self.d1 % 100))
        w.hx("\n")
        w.t("Bladzijde : ").tab(18).t(wnum(self.h0 - 1)).tab(35).p("van : ", wnum(self.h1))
        w.hx("\n")
        w.p("VERVOLG VAN KADER III : LIJST VAN DE AFNEMERS")
        w.t("\n")
        w.p(pk(P7240, "NR", "BTW - nummer", "OMZET (excl BTW)", "BTW - bedrag"))
        self.h0 += 1

    def afsluiten_blad(self):
        """AFSLUITEN BLAD (7270)."""
        w = self.w
        if self.l6 != 23:
            for _ in range(self.l6, 23):
                w.hx("\n\n")
            if self.l6 < 12:
                w.hx("\n\n\n")
        w.p(pk(P7440, "Tot.bedrag v. d. bladzijde:", self.t3, self.t4))
        w.hx("\x0c")
        self.t3 = self.t4 = 0.0
        if self.b != 0:
            self.hoofding()

    # ---------------------------------------------------------------- BTWjjjj.TXT (4250-4810)
    def rec_header(self):
        k = bytearray(b" " * 128)
        k[0:6] = b"555555"
        k[6:6 + 16] = b"DHOLLANDER ALAIN"
        k[38:38 + 18] = b"ST. PIETERSKAAI 16"
        k[62:66] = b"8000"
        k[66:72] = b"BRUGGE"
        k[100:110] = b"0000000001"
        self.btw.append(bytes(k))
        d = bytearray(b" " * 128)
        d[0:6] = b"000000"
        d[6:6 + 16] = b"DHOLLANDER ALAIN"
        d[38:38 + 18] = b"ST. PIETERSKAAI 16"
        d[62:66] = b"8000"
        d[66:72] = b"BRUGGE"
        d[89:91] = b"BE"
        d[91:100] = f"{BTW_NR:09d}".encode()
        d[120:121] = b"E"
        d[121:125] = f"{self.j2:04d}".encode()
        self.btw.append(bytes(d))

    def rec_klant(self, r, s4, t1, t2):
        """DATAGEGEVENS (4540). Het btw-nummer staat als 9 cijfers op 92-100 (zo in BTW2020.TXT); 101-110 omzet,
        111-120 btw (x 100, teken vooraan)."""
        d = bytearray(b" " * 128)
        d[0:6] = f"{self.b % 10 ** 6:06d}".encode()
        n1 = r["N"][1].ljust(35)[:35]
        n2 = r["N"][2][:23].ljust(23)
        n3 = r["N"][3][:23]
        d[6:38] = n1[:32]
        d[38:62] = n2.ljust(24)[:24]
        if n3.strip(b" "):
            d[62:66] = n3[:4].ljust(4)
            ln = _len(n3)
            d[66:89] = n3[5:ln].ljust(23)[:23]
        d[89:91] = b"BE"
        if s4 == 999999922:
            s4 = 0
        d[91:100] = f"{int(s4) % 10 ** 9:09d}".encode()
        d[100:110] = _teken(t1)
        d[110:120] = _teken(t2)
        self.btw.append(bytes(d))

    def rec_trailer(self):
        d = bytearray(b" " * 128)
        d[0:6] = b"999999"
        d[6:22] = _teken(self.b1, 15)
        d[22:38] = _teken(self.b2, 15)
        d[89:91] = b"BE"
        d[91:100] = f"{BTW_NR:09d}".encode()
        self.btw.append(bytes(d))

    # ---------------------------------------------------------------- XML (10350-11050)
    def xml_hoofd(self):
        x = self.xml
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
        x.p("ClientsNbr='", conv_g(self.akl0, 1, 1), "'")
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

    def xml_klant(self, r, t1, t2):
        """XLM - KLANT DETAILGEG versie 2/2012 (10820): het btw-nummer van de laatst gelezen klant."""
        x = self.xml
        v = int(r["C"][6] / 10) * 10 ** 9 + r["S"][1]
        btw = f"{int(v):010d}" if 0 <= v < 10 ** 10 else " "
        x.p("<ns2:Client SequenceNumber='", conv_g(self.akl1, 1, 1), "'>")
        x.p("<ns2:CompanyVATNumber")
        x.p("issuedBy='BE'>", btw, "</ns2:CompanyVATNumber>")
        x.p("<ns2:TurnOver>", conv_g(t1, 2, 2), "</ns2:TurnOver>")
        x.p("<ns2:VATAmount>", conv_g(t2, 2, 2), "</ns2:VATAmount>")
        x.p("</ns2:Client>")
        self.akl1 += 1

    # ---------------------------------------------------------------- BEGELEIDINGSNOTA (9280)
    def nota(self, w):
        w.hx("\n\n\n\n")
        w.tab(20).p("JAARLIJKSE OPGAVE VAN DE AFNEMERS-BELASTINGPLICHTIGEN")
        w.hx("\n\n")
        w.tab(20).p("DISKETTE MET EEN ENKELE OPGAVE")
        w.hx("\n\n")
        w.tab(20).p("BEGELEIDINGSNOTA")
        w.hx("\n\n")
        w.tab(6).p("Naam en adres van de belastingplichtige : ")
        w.hx("\n")
        w.tab(6).p("DHOLLANDER A. , st. pieterskaai 16 , 8000 BRUGGE")
        w.hx("\n")
        w.tab(6).p("BTW-registratienummer : ", "BE519841707")
        w.hx("\n")
        w.tab(6).p("Contactpersoon : ", "DHOLLANDER A.")
        w.hx("\n")
        w.tab(6).p("Telefoonnr     : ", "050/31.80.56.")
        w.hx("\n")
        w.tab(6).p("Jaar waarin de handelingen werden verricht die in de opgave zijn opgenomen : ")
        w.hx("\n")
        w.tab(6).p(knum(self.f1 + self.d1 % 100))
        w.hx("\n")
        w.tab(6).p("Aantal in de opgave opgenomen afnemers : ", knum(self.b3))
        w.hx("\n")
        w.tab(6).p("Totaal omzetcijfer (belastingen niet inbegrepen) : ", knum(self.b1), " Euro")
        w.hx("\n")
        w.tab(6).p("Totaal bedrag van de belastingen                 : ", knum(self.b2), " Euro")
        w.hx("\n")
        w.hx("\n\n\n")
        w.tab(50).p("Oprecht en waar verklaard,")
        w.hx("\n\n")
        w.tab(30).p("datum                : ", knum(self.d1))
        w.hx("\n")
        w.tab(30).p("Handtekening         : ")
        w.hx("\n\n\n")
        w.tab(30).p("naam en hoedanigheid : ", "Dhollander")
        w.hx("\x0c")


def _teken(v, n=9):
    """CONVERT v*100 TO (-###...) : teken (spatie of -) + n cijfers met voorloopnullen."""
    c = int(round(abs(v) * 100))
    return (("-" if v < 0 else " ") + f"{c % 10 ** n:0{n}d}").encode()


def start(t, d):
    Btwlist1(t, d).run()
