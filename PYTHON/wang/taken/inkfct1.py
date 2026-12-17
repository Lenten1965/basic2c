r"""
BH 21 - INBRENGEN INKOMENDE FAKTUREN (INKFCT1, D52, "INBRENGEN INKOMENDE FAKTUREN - EURO - ALAIN -'INKFCT1'
- D52 - NR. 21 -MENU.BH - 20/10/99").

Zoals global5 (S0=1 nieuwe structuur, E1=1 euro, D9=1):
  * boekhoudkundige datum (D2) -> maandbestand IFAKAmmj op D22 (I(2) = volgend factuurnr, I(4) <= 0 = afgesloten)
    en financieel dagboek FINBKA0/1 op D18 (Z(1) jaar, Z(2) volgende onkostennota, Z(3) volgende dagboeklijn);
  * per factuur het ingavescherm (8560): leverancier (nr, nr.7/nr.3 = BSH onderdelen/toestellen, of naam, adres,
    tel/btw-nr via LEVKEY1), factuurnr en -datum (controle op dubbele factuur), tot 3 bedragen met btw-code,
    verschil (korting, intrest, ...), totaal (moet kloppen), tot 3 goederenbedragen met goederencode
    (AANKGRPN; F1/PGUP/PGDN bladeren), btw aftrekbaar / niet aftrekbaar / verworpen, betaling (code 9 kas,
    2 BNP Fortis), met de speciale regels voor enkele leveranciers (BSH, PIONEER, SIEMENS, GIRA, BELGIAN SHELL,
    vaste btw-code, niet-aftrekbare goederen P(9)/P(10));
  * boeken (21030): vorige factuur van de leverancier FI1(7) = nieuw nr, nieuwe factuur (D22 sector
    10000+INT(N/2): FI1(14) ###### + FI2(14) +#########), leverancier S(4..6), P(1..3), C(8) ("z", CHANGE 9),
    I(2)+1, dagboeklijn 71 (+ betaling 41..45/79/64), onkostennota's voor goederencodes 27-250 en 411-419,
    niet-aftrekbare btw (169) en het verschil op rekening 26 (D19 31000+rek, D18 23000+), met CHANGE op D16;
  * leverancier 0 = einde: AANKOP0j (D22) U1(49)=1, daarna het menu (1 = inkomend factuurboek, 2 = INFABETY).
De ingaveloop (16080): RETURN = verder (een leeg veld houdt de getoonde waarde), pijl omhoog / PGUP / F-toetsen =
terug naar het vorige veld (zoals N1<>0 in global5), END = idem; bij de goederencodes PGUP/PGDN = vorige/volgende
bladzijde codes. Een alfaveld (leverancier, datums): leeg = de getoonde waarde, anders de getypte tekst.
Alles in de werkkopie (overlay). Niet nagebootst: het bezet zetten (dagboek, leverancier, onkostenrekening),
de muisklik in de lijst, de printerkeuze voor het factuurboek (alles gaat naar PDF) en de keten van INKFAKBK met
Q=1 (LEVFICH, ...): keuze 1 start INKFAKBK zoals vanuit het menu.
"""
from ..gemeen import FIN_BETAALVORM, cnv, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc, sleutels, vergeet_cache
from ..wangbestand import pack, unpack
from .uitreks5 import change, datum_ok

E1 = 1
E2 = 2
E_S = "EURO"
D9 = 1
Z_S = [None, "lev bestaat niet meer", "leverancier failliet", "korting niet gekend", "bet normaal 30 dagen",
       " % contante betaling", "NOOIT KORTING", "BETALING 30 DAGEN"]
TOETS = {"F1": -1, "F2": -2, "F3": -3, "F4": -4, "F5": -5, "F6": -6, "F7": -7, "F8": -8, "F9": -9,
         "PGDN": -16, "PGUP": -17, "NEER": -18, "OP": -19, "END": -20, "ESC": -20}
# speciale leveranciers (zoals in de bron)
SIEMENS, GIRA, BSH, PIONEER = 20000, 20254, 20600, 20488
SHELL = (20475, 20849)


class _Einde(Exception):
    """Programma stoppen (GOTO 5970 / STOP)."""


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _r(x):
    return round(x, 8)


def _strip0(n):
    """FI03$=STR(X$,POS(STR(X$,2)<>"0")+1) met X$ = CONVERT n TO (#########) (20900)."""
    s = cnv(n, "#########")
    p = next((i + 1 for i, c in enumerate(s[1:]) if c != "0"), 0)
    return s[p:]


def _lezen(dev, sector):
    w, _ = open_platter(dev).waarden(sector)
    return list(w)


class Rel:
    """Leverancier of onkostenrekening op D19: K, N$(6)30, C$8, T$48."""

    def __init__(self, sector):
        self.L = sector
        w = _lezen("D19", sector)
        self.w = w
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.S = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.P = [None] + unpack(bytes(w[6]), 6)[:10]
        self.C = [None] + unpack(bytes(w[7]), 2)[:8]
        self.T2 = [None] + unpack(bytes(w[8])[45:48], 2)[:3]

    def bewaar(self, reden, euro=False):
        w = list(self.w)
        s = list(self.S)
        if euro:
            for u in range(3, 7):
                s[u] = round(s[u] * 100)
        w[5] = pack([round(x) for x in s[1:7]], 9, True)
        w[6] = pack([round(x) for x in self.P[1:11]], 6)
        w[7] = pack([round(x) for x in self.C[1:9]], 2)
        n3 = bytes(w[3])
        w[3] = n3[:29] + b"z" + n3[30:]
        schrijf_da("D19", self.L, w, reden)
        self.w = w


class Inkfct1:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        nb = dc("D11", "NBTWCD")
        f = [x for x in nb if isinstance(x, float)]
        self.b9t = [None] + f[:50] + [0.0] * (50 - len(f[:50]))
        self.b9t[37] = .08
        self.b9s = [None] + [_s(x, 16) for x in nb if not isinstance(x, float)][:50]
        self.b9s += [" " * 16] * (51 - len(self.b9s))
        self.a9s = [None] + [_s(x, 50) for x in dc("D18", "AANKGRPN")[:500]]
        self.a9s += [" " * 50] * (501 - len(self.a9s))
        self.k3 = 0
        self.k0 = 0
        self.lev = None
        self.h = {}
        self.f1 = [0.0] * 21
        self.goederen_index()

    # ------------------------------------------------------------------ hulp
    def ch(self, n5, sector, sleutel):
        if self.h.get(sleutel) != sector:
            change(n5, sector, "INKFCT1")
            self.h[sleutel] = sector

    def wis_box(self, r, k):
        t = self.t
        with t.lock:
            t.dozen = [b for b in t.dozen if b[:2] != (r, k)]
            t.vuil = True

    def druk(self, r, k, w, v):
        self.t.at(r, k, w).p(v)

    def ingave(self, y0, y1, y6, alfa=False, i0="", n=0, y3=1, y14=0, y44=0):
        """INGAVE LOOP (16080): (N1, waarde). N1 = 0 bij RETURN, anders de code van de functietoets."""
        t = self.t
        while True:
            t.at(y0, y1)
            schaduw = t.tekst_op(y0)[y1:y1 + y6].rstrip()
            v = t.invoer(None, y6, schaduw=schaduw)
            if v in TOETS or (v.startswith("F") and v[1:].isdigit()):
                n1 = TOETS.get(v, -int(v[1:]) if v[1:].isdigit() else -20)
                if y3 == 0 and n1 != -20:
                    continue  # speciale toetsen niet toegelaten
                return n1, (i0 if alfa else n)
            if alfa:
                return 0, (v if v != "" else i0)
            # numerieke invoer zoals de Wang de toetsen aanneemt
            s, punt, cijfer = "", False, False
            for c in v:
                if c.isdigit():
                    s += c
                    cijfer = True
                elif c in "+-" and s == "" and (c == "+" or y14):
                    s += c
                elif c == "." and not punt:
                    s += c
                    punt = True
            if not cijfer:
                return 0, n
            if punt and len(s) - (s.index(".") + 1) > y44:
                continue  # te veel decimalen
            try:
                x = float(s)
            except ValueError:
                x = 0.0
            return 0, int(x) if x.is_integer() else x

    def kader(self, rij, breedte, regels, vraag=None, lengte=4):
        """INFO KADER met INPUT SCREEN / PRINT SCREEN: geeft de invoer terug (of None zonder vraag)."""
        t = self.t
        x = t.bewaar_scherm()
        t.at(19, 0, breedte).box(3, breedte)
        for i, r in enumerate(regels):
            t.at(rij + i, 0, breedte).at(rij + i, 2).p(r)
        v = None
        if vraag is not None:
            t.at(21, 0, breedte).at(21, 2)
            v = t.invoer(vraag, lengte)
        t.herstel_scherm(x)
        return v

    def info(self, regels):
        """INFO KADER zonder vraag (blijft staan tot WISSEN INFO KADER)."""
        t = self.t
        t.at(19, 0, 35).box(3, 35)
        for r, tekst in regels:
            t.at(r, 0, 35).at(r, 2).p(tekst)

    def wis_info(self):
        """WISSEN INFO KADER (7920)."""
        self.wis_box(19, 0)
        t = self.t
        t.at(19, 0, 35).at(20, 2, 33).at(21, 2, 33)

    def druk_return(self, tekst):
        self.kader(20, 35, [tekst], "DRUK RETURN")

    # ------------------------------------------------------------------ codes op scherm
    def btw_codes(self):
        """BTW CODES (6510)."""
        t = self.t
        t.kleur("geel")
        t.at(12, 40, 39).box(11, 38).at(12, 43).p("BTW CODES").at(13, 42, 38)
        for r in range(1, 10):
            t.at(r + 13, 42, 37).p(pu("CD## = ", r)).p(self.b9s[r])
        t.kleur(None)

    def wis_btw_codes(self):
        self.wis_box(12, 40)
        t = self.t
        t.at(12, 40, 39).at(13, 40, 39)
        for r in range(1, 10):
            t.at(r + 13, 42, 37)

    def betaal_codes(self):
        t = self.t
        t.kleur("geel")
        t.at(12, 40, 39).box(6, 39).at(12, 43).p("BETAAL CODES").at(13, 42, 38)
        t.at(14, 42, 37).p(pu("CD # = ", 9)).p("KAS")
        t.at(15, 42, 37).p(pu("CD # = ", 2)).p("BNP FORTIS")
        t.at(16, 42, 37).at(17, 42, 37).p(pu("CD # = ", 0)).p("NIET BETAALD")
        t.kleur(None)

    def wis_betaal_codes(self):
        self.wis_box(12, 40)
        t = self.t
        t.at(12, 40, 39).at(13, 40, 39)
        for r in range(1, 5):
            t.at(r + 13, 42, 37)

    def goederen_index(self):
        """INLEZEN GOEDEREN CODES VR DISPLAY (8140): A9(pagina) = eerste code van de pagina."""
        r1, r01 = 0, 1
        self.a9 = {1: 1}
        for r in range(1, 501):
            if not (r <= 23 or r >= 26) or self.a9s[r][:1] != ".":
                r1 += 1
                if r1 != 1 and (r1 - 1) % 9 == 0:
                    r01 += 1
                    self.a9[r01] = r
        self.r02 = r01
        self.r01 = 1

    def goederen_codes(self):
        """GOEDEREN CODES (7970)."""
        t = self.t
        t.kleur("geel")
        r1 = 12
        t.at(r1, 40, 39).box(11, 39).at(r1, 43).p("GOEDEREN CODES (VOLGENDE PDOWN)").at(r1 + 1, 42, 38)
        r1 += 1
        r = self.a9.get(self.r01, 1)
        while True:
            if r <= 23 or r >= 26:
                if self.a9s[r][:1] != ".":
                    r1 += 1
                    t.at(r1, 40, 39).p(pu("  CD### = ", r)).p(self.a9s[r][:30])
            else:
                r1 += 1
                t.at(r1, 40, 39)
            r += 1
            if r > 500:
                while (r1 - 13) % 9 != 0:
                    r1 += 1
                    t.at(r1, 40, 39)
                break
            if r1 != 13 and (r1 - 13) % 9 == 0:
                break
        t.kleur(None)

    def wis_goederen_codes(self):
        self.wis_box(12, 40)
        t = self.t
        t.at(12, 40, 39).at(13, 40, 39)
        for r in range(1, 10):
            t.at(r + 13, 42, 37)

    def blader(self, n1):
        """PGUP (-17) = vorige, PGDN (-16) = volgende bladzijde goederencodes. False = ander toets."""
        if n1 == -17:
            self.r01 -= 1
            if self.r01 <= 0:
                self.r01 = self.r02
        elif n1 == -16:
            self.r01 += 1
            if self.r01 > self.r02:
                self.r01 = 1
        else:
            return False
        self.goederen_codes()
        return True

    def meest_gebruikt(self):
        """MEEST GEBRUIKTE CD BIJ BEPAALDE LEV (8320)."""
        t = self.t
        p = self.lev.P
        t.at(18, 0, 39).box(5, 38).at(18, 0, 39).at(18, 7).p("MEEST GEBRUIKTE CODES").at(19, 0, 39)
        r = 18
        if p[4] != 0:
            t.at(19, 2).p(pu("CD### = ", p[4])).p(self.a9s[min(500, int(p[4]))][:28])
        for i in (5, 6, 7):
            if p[i] != 0:
                r += 1
                t.at(r + 1, 2).p(pu("CD### = ", p[i])).p(self.a9s[min(500, int(p[i]))][:28])

    def wis_meest_gebruikt(self):
        self.wis_box(18, 0)
        t = self.t
        for r in range(18, 23):
            t.at(r, 0, 39)

    def voorlopig(self):
        """DISPLAY VOORLOPIG TOT FACT (6220)."""
        f1, bt, b9 = self.f1, self.b9t, self.b9
        t9 = 0.0
        if self.b1 != 0:
            t9 += wround(f1[3] * (1 + bt[(b9 - 1) * 10 + self.b1]), E2)
        if self.b2 != 0:
            t9 += wround(f1[4] * (1 + bt[(b9 - 1) * 10 + self.b2]), E2)
        if self.b3 != 0:
            t9 += wround(f1[10] * (1 + bt[(b9 - 1) * 10 + self.b3]), E2)
        self.t.at(7, 40, 39).box(2, 39).at(7, 42).p("TOT FACT INCL BTW: ").p(_r(t9)).p(E_S)

    def wis_voorlopig(self):
        self.wis_box(7, 40)
        self.t.at(7, 40, 39)

    def totaal(self):
        """BEREKENEN TOTAAL FACTUUR (3760): B, B5, F0; B1..B3 = 0 worden 6."""
        f1, bt, b9 = self.f1, self.b9t, self.b9
        b01 = 4 if self.b1 == 7 and b9 == 3 else 9
        b02 = 4 if self.b2 == 7 and b9 == 3 else 9
        b03 = 4 if self.b3 == 7 and b9 == 3 else 9
        self.f0 = _r(f1[10] + f1[4] + f1[3])
        if self.b3 == 0:
            self.b3 = 6
        if self.b1 == 0:
            self.b1 = 6
        if self.b2 == 0:
            self.b2 = 6
        bb = lambda x, c: wround(x * bt[(b9 - 1) * 10 + c], E2)
        self.bb = _r(bb(f1[3], self.b1) + bb(f1[3], b01) + bb(f1[4], self.b2) + bb(f1[4], b02)
                     + bb(f1[10], self.b3) + bb(f1[10], b03))
        k = 2 if b9 == 3 else 3
        if self.b2 == 5:
            self.b5 = bb(f1[4], k)
        if self.b1 == 4:
            self.b5 = _r(self.b5 + bb(f1[3], k))
        if self.b2 == 4:
            self.b5 = _r(self.b5 + bb(f1[4], k))
        if self.b3 == 4:
            self.b5 = _r(self.b5 + bb(f1[10], k))

    # ------------------------------------------------------------------ start
    def run(self, d):
        t = self.t
        t.cls()
        t.at(2, 5).p("INBRENGEN VAN INKOMENDE FACTUREN - ALAIN - Y2K ")
        while True:  # 800
            d9s = cnv(self.d1, "######")
            t.at(22, 0, 79).p(d9s + " : ")
            s = t.invoer("GEEF DATUM (DDMMJJ / OK=RETURN / EINDE=0) : ", 8).strip() or d9s
            if s in ("0", "ESC"):
                return
            try:
                d09 = int(float(s))
            except ValueError:
                continue
            if datum_ok(d09):
                break
        self.d2 = d09
        m, j = self.d2 // 100 % 100, self.d2 % 10
        self.m_s = f"IFAKA{m * 10 + j:03d}"
        try:
            self.i = [None] + [float(x) for x in dc("D22", self.m_s)[:28]]
        except (KeyError, ValueError, FileNotFoundError):
            self.i = [None] + [0.0] * 28
        if self.i[4] <= 0 or self.i[2] == 0:
            t.cls().p(self.m_s, "INK FAKB IS AFGESLOTEN OF NIET GEOPEND (DRUK RETURN) : ")
            t.invoer(None, 2)
            return self.menu(d)
        if self.i[2] >= 38000:
            t.cls().p("FACTUURNRS VOLZET - EERST P'S WIJZIGEN (DRUK RETURN) : ")
            t.invoer(None, 2)
            return self.menu(d)
        self.b_naam, self.b4 = ("FINBKA0", 24900) if self.d2 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.z = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        if not (int(self.z[1]) % 100 == self.d2 % 100 and self.z[5] > 0):
            t.at(22, 0, 80).p("STOP Fout in jaartal datum (DRUK RETURN) : ")
            t.invoer(None, 2)
            return
        try:
            while True:  # 1330
                self.masker()
                if not self.ingeven():
                    break
                self.boeken()
                if self.i[2] >= 99000:
                    t.cls().p("FACTUURNRS VOLZET - EERST P'S WIJZIGEN (DRUK RETURN) : ")
                    t.invoer(None, 2)
                    return self.menu(d)
        except _Einde:
            return
        # POINTER IN AANKOOPFILE (2630)
        a_s = f"AANKOP{self.d2 % 10:02d}"
        u1 = [float(x) for x in dc("D22", a_s)[:49]]
        u1[48] = 1.0
        schrijf_dc("D22", a_s, u1, f"INKFCT1 {a_s} U1(49)=1")
        vergeet_cache()
        return self.menu(d)

    def menu(self, d):
        """MENU SELECTIE (4220)."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 0).p("MENU--------------------- 0")
            t.at(1, 0).p("BOEKHOUDING ------------- 1   INKFAKB/LEVFICHE/LEVSTAAT/")
            t.at(2, 0).p("                                 SPLITSEN GOED/ONKFICHE/FINBOEK")
            t.at(3, 0).p("INBR BET INK FAKTUREN --- 2    INFABETY")
            t.at(5, 0).p(wnum(1))
            q = t.getal("PROGRAMMA NR? ", 2, leeg=1)
            if isinstance(q, (int, float)):
                break
        naam = {1: "INKFAKBK", 2: "INFABETY"}.get(int(q))
        if naam is None:
            return
        if naam == "INKFAKBK":
            t.cls().at(2, 10).p("UITPRINTEN BOEKHOUDING - ALAIN -")
        from ..menu import _taak
        vergeet_cache()
        f = _taak(naam)
        if f is None:
            t.at(22, 0, 80).p(f"{naam} IS NOG NIET OMGEZET NAAR PYTHON (DRUK RETURN) : ")
            t.invoer(None, 2)
            return
        f(t, d)

    # ------------------------------------------------------------------ ingave
    def masker(self):
        """MASKER INGAVE FACTUUR (8560)."""
        t = self.t
        t.cls()
        t.kleur("groen")
        for r, l, r2 in ((1, "LEVERANCIERNR : ", None), (2, "FACTUURNR LEV.: ", None),
                         (3, "FACTUURDATUM  : ", "VERVALDAG: "), (4, "BEDRAG 1'BTWCD: ", "BTWCD 1' : "),
                         (5, "BEDRAG 2'BTWCD: ", "BTWCD 2' : "), (6, "BEDRAG 3'BTWCD: ", "BTWCD 3' : "),
                         (7, "VERSCHIL      : ", None), (8, "TOTAAL FACTUUR: ", None),
                         (9, "BEDRAG 1'GOEDEREN CD: ", "1' GOEDERENCD : "),
                         (10, "BEDRAG 2'GOEDEREN CD: ", "2' GOEDERENCD : "),
                         (11, "BEDRAG 3'GOEDEREN CD: ", "3' GOEDERENCD : "), (12, "BTW AFTREKBAAR      : ", None),
                         (13, "BTW NIET AFTREKBAAR : ", None), (14, "BTW VERWORPEN       : ", None),
                         (15, "BETAALCD      : ", None), (16, "BETAALDATUM   : ", None), (17, "BETAALD BEDRAG: ", None)):
            t.at(r, 0).p(l)
            if r2:
                t.at(r, 40).p(r2)
        t.kleur(None)

    def ingeven(self):
        """INGEVEN FACTUURGEG (8800). False = leverancier 0 (gedaan zonder ingave)."""
        self.f1 = [0.0] * 21
        self.g0 = 0
        self.h = {}
        stap = "8840"
        while True:
            if stap == "8840":
                stap = self.st_lev(True)
            elif stap == "8850":
                stap = self.st_lev(False)
            elif stap == "EINDE":
                return False
            elif stap == "KLAAR":
                return True
            else:
                stap = getattr(self, "st_" + stap)()

    def vrijmaken(self):
        """Vrijmaken lev bij fout (15970): enkel "z" terugzetten als die er niet stond."""
        if self.lev is not None and bytes(self.lev.w[3])[29:30] != b"z":
            self.lev.bewaar("INKFCT1 lev vrijmaken")
        return "8850"

    def st_lev(self, kop):
        """Leveranciernr (8840-9300)."""
        t = self.t
        if kop:
            t.at(0, 0).box(1, 79).at(0, 2).p("Fact.nr.: ", self.i[2]).at(0, 40).p("Onk. nota nr.: ", self.z[2])
        nm = self.lev.N[1] if self.lev else ""
        t.at(1, 16, 63).p(self.k0).at(1, 40).p(nm)
        if self.k3 != 0:
            d9s = cnv(self.k3, "#####") if self.k3 % 1 == 0 else cnv(self.k3, "#####.#")
        else:
            d9s = "0"
        n1, i_s = self.ingave(1, 17, 15, alfa=True, i0=d9s, y3=0)
        if n1 != 0:
            return "8840"
        n1s = i_s.strip()
        k02 = 0
        try:
            if not n1s or n1s[0] not in "0123456789+-.":
                raise ValueError
            n = float(n1s)
        except ValueError:
            n = None
        if n == 0:
            return "EINDE"
        if n is not None and 20000 <= n <= 20999:
            k02 = 15 if n == 20488 else 7 if n == 20600.7 else 3 if n == 20600.3 else 0
            self.k3 = n
            n = int(n)
        else:
            x = t.bewaar_scherm()
            k1 = self.zoek(i_s)
            t.herstel_scherm(x)
            if not k1:
                return "8840"
            n, k02 = int(k1), 0
            self.k3 = n
        self.k02 = k02
        # Ophalen lev (9110)
        try:
            lev = Rel(n + 10000)
        except (ValueError, IndexError, FileNotFoundError):
            return "8840"
        self.lev = lev
        if lev.K % 1 == 0:
            t.at(20, 39, 40).p("Leverancier is geschrapt(DRUK RETURN):")
            t.invoer(None, 1)
            t.at(20, 39, 40)
            return self.vrijmaken()
        self.k0 = int(lev.K)
        self.f1[7], self.f1[8] = self.k0, 0
        t.at(1, 16, 63).p(self.k0).at(1, 40).p(lev.N[1])
        if k02 == 7:
            t.p("(ONDERDELEN)")
        self.e3 = int(lev.T2[2])
        if self.e3 not in (0, 1):
            self.kader(20, 35, ["VERKEERDE MUNTCD BIJ LEV."], "DRUK RETURN")
            return self.vrijmaken()
        if self.e3 == 1:
            for u in range(3, 7):
                lev.S[u] = lev.S[u] / 100
        self.p1 = self.p2 = self.p3 = self.a1 = 0
        f7 = self.f1[7]
        self.g0 = 15 if f7 == PIONEER else 0 if f7 == SIEMENS else 7 if self.k3 == 20600.7 else \
            3 if self.k3 == 20600.3 else 0
        k2 = lev.C[7]
        if k2 == 0:
            k2 = 3 if self.k0 == 20309 else 0
        if k2 == 0:
            k2 = 1 if self.k0 == 20209 else 0
        self.k2 = k2
        if lev.P[10] != 0:
            while True:
                x = t.bewaar_scherm()
                t.at(19, 0, 35).box(3, 38).at(20, 0, 38).at(20, 2).p("FACT. MET NIET-AFTREKBARE GOEDEREN")
                t.at(21, 0, 38).at(21, 2)
                a = t.getal("JA=1 / NEE=0 : ", 2, leeg=self.a1)
                t.herstel_scherm(x)
                if a in (0, 1):
                    self.a1 = int(a)
                    break
            if self.a1:
                self.p1 = lev.P[10] / 100
                self.p2 = lev.P[9] / 100
        return "9480"

    def st_9480(self):
        self.b5 = self.s4 = self.s1 = self.s2 = self.s3 = self.v = 0
        self.b1 = self.b2 = self.b3 = 0
        self.r0 = 0
        self.b0 = [0] * 10
        self.meest_gebruikt()
        return "9570"

    def st_9570(self):
        """Factuurnr."""
        f1 = self.f1
        while True:
            self.druk(2, 16, 7, f1[11])
            n1, n = self.ingave(2, 17, 7, n=f1[11])
            if n1 != 0:
                return self.vrijmaken()
            f1[11] = n
            if f1[11] == 0:
                return self.vrijmaken()
            if f1[11] > 9999999:
                continue
            self.druk(2, 16, 7, f1[11])
            return "9690"

    def st_9690(self):
        """Factuurdatum + controle op dubbele factuur."""
        t, f1 = self.t, self.f1
        while True:
            d9s = cnv(f1[2], "######") if f1[2] != 0 else " "
            t.at(3, 17, 6).p(d9s)
            n1, i_s = self.ingave(3, 17, 6, alfa=True, i0=d9s)
            if n1 != 0:
                return "9570"
            try:
                d09 = int(float(i_s.strip()))
            except ValueError:
                continue
            if not datum_ok(d09):
                continue
            f1[2] = d09
            t.at(3, 17, 6).p(i_s.strip())
            break
        f9 = int(f1[2])
        f9 = f9 // 100 * 10 ** 4 + (2000 if f9 % 100 < 80 else 1900) + f9 % 100
        d8 = f9 % 10 ** 4 * 100 + f9 // 10 ** 6 % 100
        self.b9 = 2 if d8 < 199601 else 1
        dubbel = self.dubbel()
        if dubbel:
            while True:
                x = t.bewaar_scherm()
                t.at(10, 0, 320).box(4, 79).at(11, 2).p("ER IS REEDS EEN FACTUUR INGEBRACHT MET DEZE GEG.: ", dubbel)
                t.at(12, 2)
                y = t.invoer("OK=1/Nee=0 :", 2, "2").strip() or "2"
                t.herstel_scherm(x)
                if y in ("0", "1"):
                    break
            if y != "1":
                return "9570"
        return "10050"

    def dubbel(self):
        """CONTROLE OP DUBBELE INK FACT - MAX 50 - NIEUWE STRUCTUUR (20800): het gevonden factuurnr of 0."""
        p03, pt0 = int(self.lev.P[3]), 0
        f1s = _strip0(self.f1[11])
        while p03 != 0:
            w = _lezen("D22", p03 // 2 + 10000)
            b = bytes(w[p03 % 2])
            fi01 = [None] + unpack(b[:42], 6)[:14]
            fi02 = [None] + unpack(b[42:112], 9, True)[:14]
            if self.f1[2] == fi01[2]:
                s = _strip0(fi02[13])
                if s in f1s or f1s in s:
                    return int(fi01[1])
            if fi01[7] == 0:
                break
            pt0 += 1
            if pt0 > 50:
                break
            p03 = int(fi01[7])
        return 0

    def st_10050(self):
        self.wis_meest_gebruikt()
        self.btw_codes()
        return "10100"

    def info_btw(self):
        if self.k02 == 7:
            self.info([(19, "BSH ONDERDELEN"), (20, "BRUTO BEDRAG INBRENGEN"), (21, "CREDITNOTA: BEDRAGEN NEG. INGEVEN")])
        elif self.k02 in (3, 15):
            self.info([(19, "BSH TOESTELLEN" if self.k02 == 3 else "PIONEER"),
                       (20, "BEDRAG GOED EXCL BTW/EXCL RECUPEL" if self.k02 == 3 else
                        "BEDRAG GOED EXCL BTW/INCL RECUPEL"),
                       (21, "CREDITNOTA: BEDRAGEN NEG. INGEVEN")])
        else:
            self.info([(20, "BTW CD 5 ENKEL BIJ 2' BTWCD"), (21, "CREDITNOTA: BEDRAGEN NEG. INGEVEN")])

    def bedrag(self, r, y1, y6, n, y14=1, y44=2):
        """Bedragveld: (N1, waarde) met herhaling bij |N| >= 100000."""
        while True:
            self.druk(r, y1 - 1, 10, n)
            n1, x = self.ingave(r, y1 if not (n < 0 and y1 > 1) else y1 - 1, y6, n=n, y14=y14, y44=y44)
            if n1 != 0 or abs(x) < 100000:
                return n1, x

    def st_10100(self):
        """1' BTW bedrag (10100-10340)."""
        f1 = self.f1
        self.info_btw()
        n1, n = self.bedrag(4, 17, 9, f1[3])
        if n1 != 0:
            self.wis_info()
            return "9690"
        f1[3] = n
        self.druk(4, 16, 10, f1[3])
        if f1[3] == 0:
            return "10900"
        if self.k02 == 7:
            self.b1 = 3
            f01 = f1[3]
            self.v = wround(f1[3] * (3 / 100), E2)
            f1[3] = _r(f01 - self.v)
            self.druk(4, 16, 10, f1[3])
            self.t.at(4, 50).p(self.b1).at(4, 60, 19).p(self.b9s[self.b1])
            self.druk(7, 16, 10, self.v)
            self.totaal()
            self.wis_btw_codes()
            return "11720"
        if self.k02 in (3, 15):
            x = self.t.bewaar_scherm()
            t = self.t
            t.at(19, 0, 35).box(3, 35).at(20, 0, 38).at(20, 2).p("BSH - TOESTELLEN" if self.k02 == 3 else "PIONEER")
            while True:
                t.at(21, 0, 38).at(21, 2)
                r0 = t.getal("GEEF RECUPELBEDRAG : ", 10, leeg=0)
                if isinstance(r0, (int, float)):
                    break
            t.herstel_scherm(x)
            self.r0 = r0
            self.b1 = 3
            f01 = f1[3]
            c4 = self.lev.C[4]
            if self.k02 == 15:
                self.v = wround((f1[3] - r0) * (c4 / 100), E2)
                f1[3] = _r(f01 - self.v)
            else:
                self.v = wround(f1[3] * (c4 / 100), E2)
                f1[3] = _r(f01 - self.v + r0)
            self.druk(4, 16, 10, f1[3])
            self.t.at(4, 50).p(self.b1).at(4, 60, 19)
            self.t.p(self.b9s[self.b1])
            self.druk(7, 16, 10, self.v)
            self.totaal()
            self.wis_btw_codes()
            return "11720"
        return "10610"

    def code_controle(self, b10, oud, n):
        """De oude code vrijgeven en CONTROLE OP DUBBELE BTW CD (8470): True = in orde."""
        if n == 0 and oud != 0:
            self.b0[oud] = 0
        elif n != oud and oud != 0:
            self.b0[oud] = 0
        if n == 0:
            return True
        if self.b0[n] == 0:
            self.b0[n] = b10
            return True
        return self.b0[n] == b10

    def st_10610(self):
        """1' BTW code."""
        t = self.t
        if self.b1 == 0:
            self.b1 = self.k2 if self.k2 != 0 else 3
        while True:
            t.at(4, 50, 27).p(self.b1)
            if self.b1 != 0:
                t.at(4, 60).p(self.b9s[int(self.b1)])
            n1, n = self.ingave(4, 51, 1, n=self.b1)
            if n1 != 0 or n in (5, 7) or n > 8:
                return "10100"
            oud, n = int(self.b1), int(n)
            ok = self.code_controle(1, oud, n)
            self.b1 = n
            if n == 0:
                return "10100"
            if not ok:
                self.kader(20, 35, ["ZELFDE BTW CODES NIET TOEGELATEN"], "DRUK RETURN")
                continue
            break
        t.at(4, 60, 19).p(self.b9s[self.b1])
        self.voorlopig()
        if self.g0 == 0:
            return "10900"
        # Dit enkel voor SIEMENS & TEMPOLEC (10810)
        f1 = self.f1
        self.v = _r(wround(f1[3] / (1 - self.lev.C[4] / 100), 2) - f1[3])
        self.wis_btw_codes()
        self.wis_info()
        self.totaal()
        self.druk(7, 16, 10, self.v)
        return "11690"

    def st_10900(self):
        """2' BTW bedrag."""
        f1 = self.f1
        n1, n = self.bedrag(5, 17, 9, f1[4])
        if n1 != 0:
            return "10100"
        f1[4] = n
        self.druk(5, 16, 10, f1[4])
        if f1[4] == 0:
            return "11490"
        return "11030"

    def st_11030(self):
        """2' BTW code."""
        t = self.t
        if self.b2 == 0:
            self.b2 = 3
        while True:
            t.at(5, 50, 27).p(self.b2)
            if self.b2 != 0:
                t.at(5, 60).p(self.b9s[int(self.b2)])
            n1, n = self.ingave(5, 51, 1, n=self.b2)
            if n1 != 0 or n == 7 or n > 8:
                return "10900"
            oud, n = int(self.b2), int(n)
            ok = self.code_controle(2, oud, n)
            self.b2 = n
            if n == 0:
                return "10900"
            if not ok:
                self.kader(20, 35, ["ZELFDE BTW CODES NIET TOEGELATEN"], "DRUK RETURN")
                if self.b2 == 0:
                    self.b2 = 3
                continue
            break
        t.at(5, 60, 19).p(self.b9s[self.b2])
        self.voorlopig()
        return "11210"

    def st_11210(self):
        """3' BTW bedrag."""
        f1 = self.f1
        n1, n = self.bedrag(6, 17, 9, f1[10])
        if n1 != 0:
            return "10900"
        f1[10] = n
        self.druk(6, 16, 10, f1[10])
        if f1[10] == 0:
            return "11490"
        return "11340"

    def st_11340(self):
        """3' BTW code."""
        t = self.t
        if self.b3 == 0:
            self.b3 = 3
        while True:
            t.at(6, 50, 27).p(self.b3)
            if self.b3 != 0:
                t.at(6, 60).p(self.b9s[int(self.b3)])
            n1, n = self.ingave(6, 51, 1, n=self.b3)
            if n1 != 0 or n in (5, 7) or n > 8:
                return "11210"
            oud, n = int(self.b3), int(n)
            ok = self.code_controle(3, oud, n)
            self.b3 = n
            if n == 0:
                return "11210"
            if not ok:
                self.kader(20, 35, ["ZELFDE BTW CODES NIET TOEGELATEN"], "DRUK RETURN")
                if self.b3 == 0:
                    self.b3 = 3
                continue
            break
        t.at(6, 60, 19).p(self.b9s[self.b3])
        self.voorlopig()
        return "11490"

    def st_11490(self):
        self.wis_btw_codes()
        self.wis_info()
        self.totaal()
        return "11530"

    def st_11530(self):
        """Bedrag korting, intrest, enz (verschil)."""
        if self.g0 != 0:
            self.g0 = 0
        self.info([(20, "VERSCHIL --> KORTING,INTREST,ENZ")])
        n1, n = self.bedrag(7, 17, 8, self.v)
        if n1 != 0:
            self.btw_codes()
            self.info([(20, "BTW CD 5 ENKEL BIJ 2' BTWCD"), (21, "CREDITNOTA: BEDRAGEN NEG. INGEVEN")])
            return "11210"
        self.v = n
        self.druk(7, 16, 10, self.v)
        return "11690"

    def st_11690(self):
        self.wis_info()
        self.wis_voorlopig()
        return "11720"

    def st_11720(self):
        """Totaal bedrag factuur."""
        self.t2 = _r(self.f0 + self.bb + self.v)
        self.info([(20, "0 = FOUT")])
        self.f6 = self.t2
        return "11770"

    def st_11770(self):
        n1, n = self.bedrag(8, 17, 8, self.f6)
        if n1 != 0:
            return "11530"
        self.f6 = n
        self.druk(8, 16, 10, self.f6)
        if self.f6 == 0 or _r(self.f6) != _r(self.t2):
            return self.vrijmaken()
        self.wis_info()
        return "11900"

    # ------------------------------------------------------------------ goederen
    def toon_goed(self, r, bedrag, code):
        self.druk(r, 21, 10, bedrag)
        self.druk(r, 55, 10, code)

    def st_11900(self):
        """Ingeven bedragen volgens goederencode (11900-12570)."""
        f1, lev = self.f1, self.lev
        self.r01 = 1
        self.goederen_codes()
        self.info([(20, "GOEDEREN 1 CD: INVESTERING"), (21, "ONDERAANNEMING - COMMESSIES")])
        return "11940"

    def st_11940(self):
        f1, lev = self.f1, self.lev
        self.fa = self.fb = self.fc = 0.0  # F1, F2, F3 (scalairen)
        self.o3 = 0.0
        self.u = 1
        tot = lambda: _r(f1[3] + f1[4] + f1[10] + self.v)
        if self.v != 0:
            f1[12], self.s1 = self.v, 26
            self.fa = f1[12]
            self.toon_goed(9, f1[12], self.s1)
            self.wis_info()
            self.meest_gebruikt()
            if self.g0 == 0:
                return "13310"
            if f1[7] == SIEMENS:
                f1[13] = _r(tot() - f1[12])
                self.s2, self.fb = self.g0, f1[13]
                self.toon_goed(10, f1[13], self.s2)
                self.wis_goederen_codes()
                self.wis_meest_gebruikt()
                return "14610"
        if f1[7] == GIRA:
            f1[12], self.s1 = self.f0, 14
            self.fa = f1[12]
            self.toon_goed(9, f1[12], self.s1)
            self.wis_info()
            self.wis_goederen_codes()
            return "14440"
        if f1[7] == BSH or (f1[7] == PIONEER and self.v != 0):
            if f1[7] == BSH and self.k02 == 0:
                return "12590"
            if self.r0 == 0:
                f1[13] = _r(tot() - f1[12])
                self.s2, self.fb = self.g0, f1[13]
            else:
                f1[13] = self.r0
                self.s2, self.fb = 162, f1[13]
                f1[14] = _r(tot() - f1[12] - f1[13])
                self.s3, self.fc = self.g0, f1[14]
            self.toon_goed(10, f1[13], self.s2)
            self.toon_goed(11, f1[14], self.s3)
            self.wis_goederen_codes()
            self.wis_meest_gebruikt()
            return "14610"
        # Automatisch invullen goederenbedrag & cd (12490)
        p4 = sum(i for i in range(4, 8) if lev.P[i] != 0)
        if p4 == 0 or p4 > 7 or self.a1 == 1:
            return "12590"
        f1[12], self.s1 = self.f0, int(lev.P[p4])
        self.fa = f1[12]
        self.toon_goed(9, f1[12], self.s1)
        self.wis_info()
        self.wis_goederen_codes()
        return "14440"

    def st_12590(self):
        self.f1[12] = self.f0
        return "12620"

    def st_12620(self):
        """Goederen bedrag 1."""
        f1 = self.f1
        n1, n = self.bedrag(9, 22, 8, f1[12])
        if n1 != 0:
            self.wis_goederen_codes()
            self.wis_meest_gebruikt()
            return "11770"
        f1[12] = n
        self.druk(9, 21, 10, f1[12])
        if f1[12] == 0:
            self.wis_goederen_codes()
            self.wis_meest_gebruikt()
            return "11770"
        return "12760"

    def st_12760(self):
        f1 = self.f1
        self.wis_info()
        if self.a1 != 0:
            f = f1[12]
            self.o3 = wround(f * self.p1 / 100, E2)
            f1[12] = _r(f - self.o3)
            f1[13], self.s2 = self.o3, 402
            while True:
                x = self.t.bewaar_scherm()
                t = self.t
                t.at(19, 0, 35).box(3, 38).at(19, 0, 38).at(19, 2).p("UITSPLITSING:").at(19, 15).p(f1[12]).p("€")
                t.p(" AFTREKB")
                t.at(20, 0, 38).at(20, 15).p(self.o3).p("€").p(" NIET AFTREKB")
                t.at(21, 0, 38).at(21, 2)
                u = t.getal("JA=RETURN / NEE=0 : ", 2, leeg=self.u)
                t.herstel_scherm(x)
                if u in (0, 1):
                    self.u = int(u)
                    break
            if self.u == 0:
                return "11940"
            self.druk(9, 21, 10, f1[12])
            self.toon_goed(10, f1[13], self.s2)
        self.meest_gebruikt()
        self.fa = f1[12]
        return "12900"

    def onkrek_ok(self, s):
        """CONTROLE OF ONKOST REKENING GECREEERD IS (3540): False = nog niet gecreëerd."""
        if not 27 <= s <= 250:
            return True
        try:
            r = Rel(int(s) + 31000)
        except (ValueError, IndexError, FileNotFoundError):
            return True
        if r.N[1][:1] == "." and r.N[1][8:9] == ".":
            t = self.t
            x = t.bewaar_scherm()
            t.at(6, 0, 79).box(3, 79).at(8, 0, 79).at(7, 0, 79).at(7, 2)
            t.invoer("ONKOSTENREKENING NOG NIET GECREEERD (DRUK RETURN) : ", 2)
            t.herstel_scherm(x)
            return False
        return True

    def st_12900(self):
        """Goederen code 1."""
        while True:
            self.druk(9, 55, 10, self.s1)
            n1, n = self.ingave(9, 56, 3, n=self.s1)
            if n1 != 0:
                if self.blader(n1):
                    continue
                return "12620"
            self.s1 = s1 = int(n)
            if not self.onkrek_ok(s1):
                continue
            self.druk(9, 55, 10, s1)
            if s1 == 0:
                return "12620"
            if s1 == 26 and self.v == 0:
                return "12760"
            if 411 < s1 < 416 or s1 < 24 or 25 < s1 < 251 or 401 < s1 < 405:
                return "13310" if self.a1 == 0 else "13920"
            return "12760"

    def st_13310(self):
        """Goederen bedrag & code 2."""
        f1, lev = self.f1, self.lev
        f1[13] = _r(f1[3] + f1[4] + f1[10] + self.v - f1[12])
        if f1[13] == 0:
            return "14420"
        p4 = sum(i for i in range(4, 8) if lev.P[i] != 0)
        if p4 == 0 or p4 > 7:
            return "13460"
        self.s2, self.fb = int(lev.P[p4]), f1[13]
        self.toon_goed(10, f1[13], self.s2)
        self.wis_info()
        self.wis_goederen_codes()
        return "14440"

    def st_13460(self):
        f1 = self.f1
        n1, n = self.bedrag(10, 22, 8, f1[13])
        if n1 != 0:
            return "12620"
        f1[13] = n
        self.druk(10, 21, 10, f1[13])
        self.fb = f1[13]
        return "13590"

    def st_13590(self):
        """Goederen code 2."""
        while True:
            self.druk(10, 55, 10, self.s2)
            n1, n = self.ingave(10, 56, 3, n=self.s2)
            if n1 != 0:
                if self.blader(n1):
                    continue
                return "13460"
            self.s2 = s2 = int(n)
            if not self.onkrek_ok(s2):
                self.fb = self.f1[13]
                continue
            self.druk(10, 55, 10, s2)
            if s2 == 0:
                return "13460"
            if s2 == 26 and self.v == 0:
                continue
            if s2 > 250 or s2 == self.s1 or 23 < s2 < 26:
                continue
            return "13920"

    def st_13920(self):
        """Goederen bedrag & code 3."""
        f1 = self.f1
        f1[14] = _r(f1[4] + f1[3] + f1[10] + self.v - f1[12] - f1[13])
        if f1[14] == 0:
            return "14420"
        return "13970"

    def st_13970(self):
        f1 = self.f1
        n1, n = self.bedrag(11, 22, 8, f1[14], y14=0)
        if n1 != 0:
            return "13460"
        f1[14] = n
        self.druk(11, 21, 10, f1[14])
        self.fc = f1[14]
        return "14100"

    def st_14100(self):
        """Goederen code 3."""
        while True:
            self.druk(11, 55, 10, self.s3)
            n1, n = self.ingave(11, 56, 3, n=self.s3)
            if n1 != 0:
                if self.blader(n1):
                    continue
                return "13970"
            self.s3 = s3 = int(n)
            if not self.onkrek_ok(s3):
                continue
            self.druk(11, 55, 10, s3)
            if s3 == 0:
                return "13970"
            if s3 == 26 and self.v == 0 or s3 > 250 or s3 in (self.s2, self.s1) or 23 < s3 < 26:
                self.fc = self.f1[14]
                continue
            return "14420"

    def st_14420(self):
        self.wis_goederen_codes()
        self.wis_meest_gebruikt()
        return "14440"

    def st_14440(self):
        if self.v != 0 and 26 not in (self.s1, self.s2, self.s3):
            t = self.t
            x = t.bewaar_scherm()
            t.at(19, 0, 50).box(3, 50).at(20, 0, 50).at(20, 2).p("VERSCHIL :", self.v, " INGEGEVEN ---> GEEN ONKOST 26 !!!")
            t.at(21, 0, 50).at(21, 2)
            while True:
                u = t.getal("JUIST=1 / FOUT=0 : ", 2, leeg=0)
                if isinstance(u, (int, float)):
                    break
            t.herstel_scherm(x)
            self.u = u
            if u != 1:
                return "11530"
        if 401 in (self.s1, self.s2, self.s3):
            self.kader(20, 50, ["GOEDRENCD 401(PRIVAAT) NIET MEER IN GEBRUIK"], "DRUK RETURN")
            return "9480"
        return "14610"

    # ------------------------------------------------------------------ btw en betaling
    def st_14610(self):
        """Ingeven BTW geg."""
        f1 = self.f1
        f1[16] = wround(self.bb * self.p2 / 100, E2)
        f1[15] = _r(self.bb - f1[16] + self.b5)
        if self.b5 != 0:
            return "15130"
        return "14680"

    def st_14680(self):
        f1 = self.f1
        n1, n = self.bedrag(12, 22, 8, f1[15])
        if n1 != 0:
            return "14780"
        f1[15] = n
        self.druk(12, 21, 10, f1[15])
        if self.k0 in SHELL:
            f1[16] = _r(self.bb - f1[15] + self.b5)
        return "14870"

    def st_14780(self):
        self.goederen_codes()
        self.meest_gebruikt()
        if self.g0 != 0:
            self.g0 = 0
        return "13970"

    def st_14870(self):
        f1 = self.f1
        if _r(f1[15]) == _r(self.bb):
            return "15130"
        n1, n = self.bedrag(13, 22, 7, f1[16])
        if n1 != 0:
            return "14680" if self.b5 == 0 else "14780"
        f1[16] = n
        self.druk(13, 21, 10, f1[16])
        return "15030"

    def st_15030(self):
        """Verworpen BTW."""
        f1 = self.f1
        n1, n = self.bedrag(14, 22, 7, f1[17])
        if n1 != 0:
            return "14910"
        f1[17] = n
        self.druk(14, 21, 10, f1[17])
        return "15130"

    def st_14910(self):
        f1 = self.f1
        n1, n = self.bedrag(13, 22, 7, f1[16])
        if n1 != 0:
            return "14680" if self.b5 == 0 else "14780"
        f1[16] = n
        self.druk(13, 21, 10, f1[16])
        return "15030"

    def st_15130(self):
        self.c = self.d7 = self.j0 = self.j1 = self.p0 = self.v3 = 0
        return "15190"

    def st_15190(self):
        """Betaalcode."""
        self.betaal_codes()
        while True:
            self.druk(15, 16, 10, self.c)
            n1, n = self.ingave(15, 17, 1, n=self.c)
            if n1 != 0:
                self.wis_betaal_codes()
                self.c = self.d7 = self.p0 = 0
                return "15030"
            self.c = int(n)
            if self.c == 0:
                self.wis_betaal_codes()
                self.c = self.d7 = self.p0 = 0
                return "15770"
            if self.c in (2, 9):
                self.t.at(15, 19, 12).p(FIN_BETAALVORM[self.c])
                return "15350"

    def st_15350(self):
        """Betaaldatum."""
        t = self.t
        while True:
            d9s = cnv(self.d7, "######") if self.d7 != 0 else " "
            t.at(16, 17, 6).p(d9s)
            n1, i_s = self.ingave(16, 17, 6, alfa=True, i0=d9s)
            if n1 != 0:
                return "15190"
            try:
                d09 = int(float(i_s.strip()))
            except ValueError:
                continue
            if d09 == 0:
                return "15190"
            if not datum_ok(d09):
                continue
            self.d7 = d09
            t.at(16, 17, 6).p(i_s.strip())
            return "15500"

    def st_15500(self):
        """Betaald bedrag."""
        if self.s1 == 26:
            self.j0 = self.fa
        if self.s2 == 26:
            self.j0 = self.fb
        if self.s3 == 26:
            self.j0 = self.fc
        return "15590"

    def st_15590(self):
        self.p0 = _r(self.f6 - self.j0)
        return "15600"

    def st_15600(self):
        n1, n = self.bedrag(17, 17, 8, self.p0)
        if n1 != 0:
            return "15350"
        self.p0 = n
        self.druk(17, 16, 10, self.p0)
        if self.p0 == 0:
            return "15130"
        if abs(self.p0) > abs(self.f6):
            return "15590"
        if _r(self.p0) == _r(self.f6):
            return "15770"
        self.v3 = _r(self.f6 - self.p0)
        while True:
            t = self.t
            x = t.bewaar_scherm()
            t.at(19, 0, 35).box(3, 55).at(20, 0, 55).at(20, 2).p("BETAALD BEDRAG VERSCHILT TOV SALDO : ", self.v3)
            while True:
                t.at(21, 0, 55).at(21, 2)
                j1 = t.getal("JUIST=0 / ONJUIST=1 / KORTINGSBEDRAG : ", 12, leeg=self.j1)
                if isinstance(j1, (int, float)):
                    break
            t.herstel_scherm(x)
            self.j1 = j1
            if j1 in (0, 1) or _r(j1) == self.v3:
                break
        if self.j1 == 1:
            return "15130"
        return "15770"

    def st_15770(self):
        """Controles en factuurgegevens (15770-15930)."""
        f1 = self.f1
        if _r(f1[3] + f1[4] + f1[10] + self.v) != _r(f1[12] + f1[13] + f1[14]):
            self.kader(20, 35, ["GOEDEREN BEDRAGEN ONJUIST"], "DRUK RETURN")
            return "9480"
        if _r(self.bb) != _r(f1[15] + f1[16] + f1[17] - self.b5):
            self.kader(20, 35, ["BTW BEDRAGEN ONJUIST"], "DRUK RETURN")
            return "14680"
        f1[1] = self.i[2]
        f1[5] = self.d7
        f1[6] = _r(self.f6 - self.p0 - self.j1)
        f1[18] = self.s1 * 10 ** 3 + self.s2
        f1[19] = self.s3 * 10 ** 3
        f1[9] = self.b3 * 10 ** 6 + self.b1 * 10 ** 5 + self.b2 * 10 ** 4 + self.c * 100 + D9
        self.tt1 = _r(f1[3] + f1[4] + f1[10])
        self.tt2, self.tt3, self.tt4, self.tt5 = self.f6, self.p0, f1[6], self.j1
        return "KLAAR"

    # ------------------------------------------------------------------ alfabetisch opzoeken
    def zoek(self, n1s):
        """ALFABETISCH OPZOEKEN LEV (18890): leveranciersnr of 0."""
        t = self.t
        n1s = n1s.rstrip().replace(" ", "")
        x = min(len(n1s), 9) if n1s else 1
        s8 = 0
        if not n1s or n1s[0] not in "0123456789+-.":
            n1s = "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in n1s)
        else:
            try:
                int(n1s[:4])
                if len(n1s) > 4 and not n1s[4:5] in "0123456789+-.":
                    n1s = "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in n1s)
                    s8 = 1
                else:
                    n001 = float(n1s)
                    if 20000 <= n001 <= 20999:
                        return int(n001)
                    s8 = 2
            except ValueError:
                n1s = "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in n1s)
        keys = sleutels("D19", "LEVKEY1", 3680)
        n2 = n1s[:9]
        while True:
            gevonden = []
            for k in keys:
                if n2[:x] == k[0][:x]:
                    gevonden.append(k[1])
                    if len(gevonden) >= 1000:
                        break
                elif n2[:x].ljust(x) < k[0][:x]:
                    break
            if gevonden:
                k = self.lijst(gevonden, s8)
                if k != "OPNIEUW":
                    return k
            t.cls()
            t.p("Leverancier  ", n1s, " niet gevonden")
            t.at(1, 0).p("Wenst U een lijst van alle leveranciers met dezelfde beginletter ?")
            t.at(2, 0).p("Indien ja geef het aantal beginletters")
            while True:
                t.at(3, 0)
                x = t.getal("? ", 2, leeg=0)
                if isinstance(x, (int, float)) and x <= 9:
                    break
            if x <= 0:
                return 0
            x = int(x)
            n2 = n1s[:x]

    def lijst(self, gevonden, s8):
        """Display van de gevonden keys (19360-20110): nr, 0 of "OPNIEUW" (niet gevonden-vraag)."""
        t = self.t
        a0 = len(gevonden) + 1
        if a0 == 2:
            return gevonden[0]
        a = 1
        while True:  # 19390
            t.cls()
            y0 = 0
            while True:  # 19410
                try:
                    r = Rel(gevonden[a - 1] + 10000)
                except (ValueError, IndexError, FileNotFoundError):
                    r = None
                if r is not None:
                    t.at(y0, 0).p(a).at(y0, 4).p(r.K).at(y0, 20)
                    if s8 == 0:
                        t.kleur("olijf").p(r.N[1]).kleur(None)
                    else:
                        t.p(r.N[1])
                    t.at(y0, 50).p(r.N[4][:12])
                    t.at(y0 + 1, 15)
                    if s8 == 1:
                        t.kleur("olijf").p(r.N[2]).at(y0 + 1, 47).p(r.N[3][:29]).kleur(None)
                    else:
                        t.p(r.N[2]).at(y0 + 1, 47).p(r.N[3][:29])
                y0 += 2
                a += 1
                if (a - 1) % 10 == 0:
                    break
                if a == a0:
                    y0 += 1
                    t.at(y0, 0).p("ALLE LEVERANCIERS OP SCHERM")
                    break
            while True:  # 19500
                t.at(y0, 0).p("Als de gewenste leverancier op scherm is,nummer inbr,anders RETURN")
                t.at(y0 + 1, 0).p("(").box(1, 2).p(" ^ = VORIGE PAG / ").box(1, 4).p(" END = EINDE)  : ")
                n1, n01 = self.ingave(y0 + 1, 36, 10, n=0)
                if n1 == 0 and n01 > a:
                    continue
                break
            if n1 == 0:
                if n01 != 0:
                    n01 = int(n01)
                    return gevonden[n01 - 1] if 0 < n01 <= len(gevonden) else 0
                if a == a0:
                    return "OPNIEUW"
                continue  # volgende serie
            if n1 == -20:
                return 0
            if n1 in (-16, -18):
                if a == a0:
                    return "OPNIEUW"
                continue
            a = a - 10 - 2
            a = 1 if a < 0 else a // 10 * 10 + 1

    # ------------------------------------------------------------------ boeken (21030)
    def boeken(self):
        f1, lev, i = self.f1, self.lev, self.i
        nr = int(i[2])
        fi1 = [None] + [0] * 14
        fi1[1], fi1[2], fi1[3], fi1[4], fi1[5], fi1[6], fi1[7] = nr, f1[2], 0, self.d7, f1[7], f1[8], 0
        fi1[8] = self.b1 * 10 ** 5 + self.b2 * 10 ** 4 + self.b3 * 10 ** 3 + self.c * 100 + D9
        fi1[9] = self.s1 * 10 ** 3 + self.s2
        fi1[10] = self.s3 * 10 ** 3
        fi1[14] = self.d2
        fi4 = [None, f1[3], f1[4], f1[10], f1[12], f1[13], f1[14], f1[15], f1[16], f1[17],
               _r(self.f6 - self.p0 - self.j1), 0, 0, f1[11], 0]
        # Wijzigen FI1(7) vorige factuur - linking
        g1 = 0
        p3 = int(lev.P[3])
        if p3 != 0:
            l2, l6 = p3 // 2 + 10000, p3 % 2
            w = _lezen("D22", l2)
            b = bytes(w[l6])
            fi3 = [None] + unpack(b[:42], 6)[:14]
            fi3[6] = nr
            g1 = fi3[1]
            w[l6] = pack([round(x) for x in fi3[1:15]], 6) + b[42:112]
            schrijf_da("D22", l2, w, f"INKFCT1 factuur {p3} link")
            self.ch(8, l2, "h0")
        # Wegschrijven fact. geg
        l2, l6 = nr // 2 + 10000, nr % 2
        w = _lezen("D22", l2)
        fi1[7] = g1
        fi2 = list(fi4)
        for u in range(1, 11):
            fi2[u] = fi2[u] * 100
        w[l6] = pack([round(x) for x in fi1[1:15]], 6) + pack([round(x) for x in fi2[1:15]], 9, True)
        schrijf_da("D22", l2, w, f"INKFCT1 factuur {nr}")
        self.ch(8, l2, "h1")
        # Updaten leverancier
        s2 = [None, self.tt1, self.bb, self.tt4]
        if E1 != self.e3:
            s2 = [None] + [wround(x * 40.3399, 0) for x in s2[1:]]
            if _r(self.tt1 + self.bb) == _r(self.tt4) and s2[1] + s2[2] != s2[3]:
                s2[3] = s2[1] + s2[2]
        lev.S[4] = _r(lev.S[4] + s2[1])
        lev.S[5] = _r(lev.S[5] + s2[2])
        lev.S[6] = _r(lev.S[6] + s2[3])
        lev.C[8] = 1
        lev.P[3] = nr
        if lev.P[1] == 0:
            lev.P[1] = lev.P[3]
        if lev.P[2] == 0:
            lev.P[2] = lev.P[3]
        lev.bewaar(f"INKFCT1 lev {self.k0}", euro=self.e3 == 1)
        self.ch(9, lev.L, "h5")
        # Bijwerken ink. fact. boek
        i[2] += 1
        schrijf_dc("D22", self.m_s, [float(x) for x in i[1:29]], f"INKFCT1 {self.m_s} I(2)={int(i[2])}")
        # Bijwerken financieel dagboek
        self.lijn(nr, self.d2, 71, self.tt2)
        if self.c != 0:
            x4 = {9: 41, 1: 42, 3: 43, 2: 44, 7: 45, 8: 79}.get(self.c, 64)
            self.lijn(nr, self.d7, x4, self.tt3)
        # Boeken onk nota (VR CD 412-413-414-415 EN BOVEN DE 26)
        if 410 < self.s1 < 420 or 26 < self.s1 < 251:
            self.nota(self.s1, self.fa, self.o3)
        if 27 <= self.s2 <= 250:
            self.nota(self.s2, self.fb, 0)
        if 27 <= self.s3 <= 250:
            self.nota(self.s3, self.fc, 0)
        if f1[16] != 0:
            self.nota(169, f1[16], 0)
        # Onk 26 bij betaling
        j0, j1 = self.j0, self.j1
        if j1 != 0:
            self.lijn(nr, self.d7, 64, self.tt5)
        if (j0 != 0 and j1 != 0) or (j0 == 0 and j1 == 0):
            return
        if j1 != 0 and j0 == 0:
            j1 = -j1
        if j1 == 0 and j0 != 0:
            j1 = j0
        self.nota(26, j1, 0)

    def lijn(self, x2, x3, x4, x5):
        """OPHALEN + WEGSCHR LIJN FIN DB (4610/4680) en Z() wegschrijven."""
        z = self.z
        l7 = int(z[3]) % 1000 // 10 + self.b4
        l9 = int(z[3]) % 10
        w = _lezen("D18", l7)
        x = [z[3], x2, x3, x4, round(x5 * 100), D9]
        z[3] += 1
        w[l9] = pack([round(v) for v in x], 7, True)
        schrijf_da("D18", l7, w, f"INKFCT1 {self.b_naam} lijn {int(x[0])}")
        self.ch(8, l7, "h2")
        self.bewaar_z()

    def bewaar_z(self):
        schrijf_dc("D18", self.b_naam, [float(x) for x in self.z[1:41]], f"INKFCT1 {self.b_naam}")

    def nota(self, o1, o2, o3, o5=0):
        """BIJWERKEN VORIGE NOTA (2740) + BIJWERKEN ONKOSTENFICHE (3000) + BOEKEN VAN NOTA (3160)."""
        z = self.z
        r = Rel(o1 + 31000)
        k9 = r.K
        e4 = int(r.T2[2])
        if e4 == 1:
            for u in range(3, 7):
                r.S[u] = r.S[u] / 100
        if r.P[3] != 0:
            p = int(r.P[3])
            l2, l6 = p // 5 + 23000, p % 5
            w = _lezen("D18", l2)
            o = [None] + unpack(bytes(w[l6]), 7, True)[:12]
            if o[7] != k9:
                self.kader(20, 35, ["FOUT IN LINK ONKOST"], "DRUK RETURN")
                r.bewaar(f"INKFCT1 onkostrekening {o1} vrijmaken", euro=e4 == 1)
                raise _Einde()
            o[8] = z[2]
            w[l6] = pack([round(x) for x in o[1:13]], 7, True)
            schrijf_da("D18", l2, w, f"INKFCT1 onkostlijn {p} link")
            self.ch(8, l2, "h3")
        o2_ = [None, o2, o3, o5]
        if E1 != e4:
            o2_ = [None] + [wround(x * 40.3399, 0) for x in o2_[1:]]
        if o5 != 0:
            r.S[2] = _r(r.S[2] + o2_[3])
        r.S[4] = _r(r.S[4] + o2_[1])
        if self.a1 == 1 and o1 != 169:
            r.S[5] = _r(r.S[5] + o2_[2])
        r.C[8] = 1
        r.P[3] = z[2]
        if r.P[1] == 0:
            r.P[1] = r.P[3]
        if r.P[2] == 0:
            r.P[2] = r.P[3]
        r.bewaar(f"INKFCT1 onkostrekening {o1}", euro=e4 == 1)
        self.ch(9, r.L, "h6")
        # BOEKEN VAN NOTA
        p = int(z[2])
        l2, l4 = p // 5 + 23000, p % 5
        w = _lezen("D18", l2)
        o = [None] + [0] * 12
        o[1], o[2], o[3], o[4] = z[2], self.f1[2], int(self.i[2]) - 1, o2
        o[7] = o[8] = int(k9)
        o[9] = D9
        if o1 != 169:
            o[10], o[11] = o3, _r(o2 + o3)
        for u in (4, 6, 10, 11):
            o[u] = o[u] * 100
        w[l4] = pack([round(x) for x in o[1:13]], 7, True)
        schrijf_da("D18", l2, w, f"INKFCT1 onkostlijn {p}")
        self.ch(8, l2, "h4")
        z[2] += 1
        self.bewaar_z()


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Inkfct1(t, d1).run(d)
