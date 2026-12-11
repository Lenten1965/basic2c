r"""
AF 8 - OPHALEN BONS VOOR KASBOEK (KASBH0, D52, "OPHALEN VAN BONS TER VOORBEREIDING OP KASBOEK - ALAIN - KASBH0 -
D52 - NR.8- MENU.AF - 24/08/05").

Zoals global5 (E1=1: euro). Kasboekbestand AKAS001 (oneven maand) / AKAS002 (even maand) op D23: record 1 =
S(1) eerste bladnummer, daarna per bon S(1) bonnr, S(2) datum, S(3) muntcd, S(4) netto 6 %, S(5) netto 21 %,
S(6) netto code 8, S(8) waardecheques, S(9) totaal.
  1 = ingeven lijnen: leveringsbon (D1D/D1E) met de kasbetalingen (D1F) wordt achteraan toegevoegd
  2 = overzicht lijnen (15 per blad) en een lijn verbeteren
  3 = lege lijn tussenvoegen
  4 = kasboek afdrukken (voorlopig / afsluiten; definitief afsluiten maakt het bestand van de volgende maand leeg)
Werkbons (W + werkbonnr) worden niet omgezet. Alles in de werkkopie (overlay); afdruk naar PDF.
"""
from .. import config
from ..gemeen import druk_return, kies_uitvoer, lever_af, pu, tab, wnum, WangUit
from ..platters import open_platter, schrijf_reeks
from ..relaties import dc, vergeet_cache
from ..wangbestand import unpack

M1S = ["JANUARI", "FEBRUARI", "MAART", "APRIL", "MEI", "JUNI", "JULI", "AUGUSTUS", "SEPTEMBER", "OKTOBER",
       "NOVEMBER", "DECEMBER"]
M0 = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
MT = "€"  # HEX(80)
P2 = "####!#####!######!##,###.##!##,###.##!##,###.##!##,###.##!##,###.##!##,###.##!"
P3 = "       #####! ##,##,##!##,###.##!##,###.##!##,###.##!##,###.##!##,###.##!"
D9 = 1
E3 = 0.1


class Stop(Exception):
    pass


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _g(x):
    x = round(x, 9)
    return int(x) if float(x).is_integer() else x


def wround(x, n=2):
    from decimal import ROUND_HALF_UP, Decimal
    v = float(Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-n), ROUND_HALF_UP))
    return int(v) if v.is_integer() else v


def conversie(f9):
    """DATUM CONVERSIE -1 (5000): B9 = 2 voor 1996, anders 1."""
    if f9 % 100 < 80:
        f9 = f9 // 100 * 10 ** 4 + 2000 + f9 % 100
    else:
        f9 = f9 // 100 * 10 ** 4 + 1900 + f9 % 100
    d8 = f9 % 10 ** 4 * 100 + f9 // 10 ** 4 % 100
    return 2 if d8 < 199601 else 1


def datum_ok(d09):
    j06, d06, m06 = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m06 <= 12:
        return False
    m = list(M0)
    m[2] = 29 if j06 % 4 == 0 else 28
    return 0 < d06 <= m[m06]


class Kasbh0:
    def __init__(self, t, d1):
        self.t, self.d1, self.d2 = t, d1, d1
        self.t0 = int(config.station().get("terminal", 1))
        self.o0 = 2 if self.t0 in (3, 7) else 1
        nb = dc("D11", "NBTWCD")
        self.b9w = [None] + [float(x) for x in nb[:50]]
        self.b9s = [None] + [_s(x, 16) for x in nb[50:100]]

    # ------------------------------------------------------------------ bestand
    def lees(self):
        p = open_platter("D23")
        b, e = p.catalogus()[self.js]
        recs, s = [], b
        while s <= e:
            try:
                v, s = p.waarden(s)
            except ValueError:
                break
            recs.append([float(x) for x in v[:10]])
        return recs

    def bewaar(self, recs, reden):
        schrijf_reeks("D23", self.js, [[float(x) for x in r] for r in recs], f"KASBH0 {reden}")
        vergeet_cache()

    # ------------------------------------------------------------------ start (980)
    def run(self):
        t = self.t
        try:
            while self.datum():
                self.menu()
        except Stop:
            return

    def datum(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("OPHALEN Y2K BONS TER VOORBEREIDING KASBOEK BOEKHOUDING - ALAIN -")
        while True:
            t.at(4, 10).p(wnum(self.d2) + "  DATUM KASBOEK (DDMMJJ) : ")
            d09 = t.getal("? ", 8, leeg=self.d2)
            if not isinstance(d09, (int, float)):
                continue
            if d09 == 0:
                return False
            if datum_ok(int(d09)):
                break
        self.d2 = int(d09)
        self.j = 2 if self.d2 // 100 % 100 % 2 == 0 else 1
        self.js = f"AKAS{self.j:03d}"
        self.b9 = conversie(self.d2)
        o = (self.b9 - 1) * 10
        self.b8s = MT + "   " + self.b9s[o + 1]
        self.b9ss = MT + "   " + self.b9s[o + 3]
        self.b10s = MT + "  " + self.b9s[o + 8]
        self.m = self.d2 // 100 % 100
        self.j4 = (2000 if self.d2 % 100 < 80 else 1900) + self.d2 % 100
        return True

    def menu(self):
        t = self.t
        while True:
            for r, s in ((6, "INGEVEN LIJNEN      = 1 "), (7, "OVERZICHT LIJNEN    = 2"), (8, "LIJNEN TUSSENVOEGEN = 3"),
                         (9, "UITPRINTEN KASBOEK  = 4")):
                t.at(r, 10).p(s)
            t.at(11, 10)
            y1 = t.getal("EINDE = 0 : ? ", 3, leeg=0)
            if not isinstance(y1, (int, float)) or y1 < 0 or y1 > 4:
                continue
            if y1 == 0:
                raise Stop()
            self.y1 = int(y1)
            if y1 == 1:
                self.ingeven()
            elif y1 in (2, 3):
                self.overzicht()
            elif self.afdrukken():
                return

    # ------------------------------------------------------------------ 1 ingeven (1180)
    def ingeven(self):
        t = self.t
        while True:
            t.at(13, 1, 79).p("KASLIJNEN WORDEN STEEDS ACHTERAAN TOEGEVOEGD IN KASBOEK")
            t.at(15, 1, 60).p("LEVER.BONNR / W+werkbonnr. / 0=EINDE : ")
            m0s = t.invoer(None, 6).strip()
            if m0s == "0":
                return
            if m0s[:1] in ("W", "w"):
                druk_return(t, "WERKBONS ZIJN NIET OMGEZET NAAR PYTHON", 22, 10)
                continue
            try:
                m0 = int(float(m0s))
            except ValueError:
                t.at(22, 10).p("VERKEERDE INGAVE (DRUK RETURN) : ")
                t.invoer(None, 2)
                continue
            s1 = self.bon(m0)
            if s1 is None:
                continue
            t.at(17, 0)
            r = ""
            for i in range(1, 11):
                r += "S(" + wnum(i) + ")=" + wnum(s1[i - 1]) + "  "
                if i == 5:
                    t.pl(r)
                    r = ""
            t.pl(r)
            recs = self.lees()
            recs.append(s1)
            self.bewaar(recs, f"bon {m0}")

    def bon(self, m0):
        """1320-1970: de kaslijn (S1) van leveringsbon m0, of None."""
        t = self.t
        try:
            v, _ = open_platter("D1D").waarden(m0 // 2 + 1000)
            bs = bytes(v[m0 % 2])
            b = [None] + unpack(bs[:30], 6)[:10]
            b1 = [None] + unpack(bs[30:38], 8)[:2]
        except (ValueError, IndexError):
            t.at(22, 10).p("VERKEERDE INGAVE (DRUK RETURN) : ")
            t.invoer(None, 2)
            return None
        e6 = int(b[7]) // 10 ** 5
        if e6 != D9:
            druk_return(t, "STOP BON HEEFT DE VERKEERDE MUNTCD", 22, 0)
            raise Stop()
        if e6 == 1:
            b[3], b[4] = b[3] / 100, b[4] / 100
        if int(b[7]) % 10 != 7:
            t.at(20, 1).p("FACTURATIECODE BON:" + wnum(m0) + " VERKEERD")
            return None
        b09 = self.b9
        self.b9 = conversie(int(b[2]))
        if self.b9 != b09:
            druk_return(t, "STOP fout in bondatum", 22, 0)
            raise Stop()
        k7 = b[3] + b[4]
        # kaslijnen (2050)
        b7 = x0 = 0
        w4 = int(b[10])
        while True:
            x, _ = open_platter("D1F").waarden(w4 // 5 + 1000)
            w = [None] + unpack(bytes(x[w4 % 5]), 10)[:9]
            w5 = w[5] / 100 if int(w[4]) % 10 == 1 else round(w[5] / 40.3399 + 1e-9, 2)
            b6 = int(w[4]) // 10 % 10
            if b6 in (1, 2, 5):
                b7 += w5
            elif b6 == 3:
                x0 += w5
            if w[8] == 0:
                break
            w4 = int(w[8])
        if b7 == 0 and x0 == 0:
            return None
        if x0 != 0:
            t.at(22, 10).p("BON MET SIEMENSCHEQUEBETALING (DRUK RETURN) : ")
            t.invoer(None, 2)
            return None
        # bonlijnen (1560)
        e, e2 = [0] * 10, [0] * 10
        l2 = int(b[9])
        while True:
            x, _ = open_platter("D1E").waarden(l2 // 2 + 1000)
            L = [None] + unpack(bytes(x[l2 % 2])[:48], 8)[:12]
            if int(L[3]) // 10 ** 7 != e6:
                druk_return(t, "STOP FOUT IN MUNTCD LIJN TOV HOOFD", 22, 0)
                raise Stop()
            if e6 == 1:
                L[6], L[8] = L[6] / 100, L[8] / 100
            c0 = int(L[3]) % 100
            a = L[4]
            g, g1 = wround(a * L[6]), wround(a * L[8])
            if c0 not in (1, 3, 8):
                t.at(t.r, 0).pl("VERKEERDE BTW CODE : " + wnum(c0))
                return None
            e[c0] += g
            e2[c0] += g1
            if L[2] == 0:
                break
            l2 = int(L[2])
        e8 = sum(e[1:10])
        if k7 != 0:
            k0 = k7 / e8
            for i in range(1, 10):
                e[i] = wround(e[i] * (1 - k0))
        for i in range(1, 10):
            e[i] = _g(e[i] + e2[i])
        o = (self.b9 - 1) * 10
        t1 = sum(e[1:10])
        b0 = sum(wround(e[i] * self.b9w[o + i]) for i in range(1, 10))
        tot = _g(t1 + b0)
        if abs(tot - b7) > E3:
            druk_return(t, "STOP BONBEDRAG VERSCHILLEND VAN BETAALD BEDRAG", 22, 0)
            raise Stop()
        return [b[1], b[2], D9, e[1], e[3], e[8], 0, x0, tot, 0]

    # ------------------------------------------------------------------ 2/3 overzicht (2260)
    def regel(self, nr, s):
        if nr == 1:
            return pu(P2, nr, "P" + _cnv4(s[0]), s[1], s[2], s[3], s[4], s[5], s[7], s[8])
        return pu(P2, nr, s[0], s[1], s[2], s[3], s[4], s[5], s[7], s[8])

    def overzicht(self):
        t = self.t
        recs = self.lees()
        j1 = 0
        pos = 0
        while True:  # 2300
            j1 += 1
            t.cls()
            t.at(1, 10).p("OVERZICHT KASBOEK - ALAIN -")
            t.at(1, 60).p("PAG : " + wnum(j1))
            t.at(3, 0).p(pu(P2, "LIJN", "BON", "DAT", "Muntcd   ", self.b8s, self.b9ss, self.b10s, MT + "    Siem",
                            MT + "    TOT "))
            rij = 5
            n = 0
            while pos < len(recs) and n < 15:
                t.at(rij, 0).p(self.regel(pos + 1, recs[pos]))
                pos += 1
                rij += 1
                n += 1
            while True:  # 2420
                if self.y1 == 3:
                    t.at(21, 10, 70)
                    y = t.getal("GEEF LIJNNR WAAR NIEUWE LIJN VOOR MOET (OK=RETURN / EINDE=999): ? ", 4, leeg=0)
                else:
                    t.at(20, 10, 70)
                    y = t.getal("GEEF LIJNNR (OK=RETURN / 999=EINDE) : ? ", 4, leeg=0)
                if not isinstance(y, (int, float)):
                    continue
                if y == 0:
                    break
                if y == 999:
                    t.cls()
                    return
                if y > j1 * 15 or y <= (j1 - 1) * 15 or y > len(recs):
                    continue
                y = int(y)
                if self.y1 == 3:
                    recs.insert(y - 1, [0.0] * 10)
                    self.bewaar(recs, f"lijn {y} tussengevoegd")
                    t.cls()
                    return
                s = recs[y - 1]
                for i in range(10):
                    while True:
                        t.at(22, 10, 70).p("S(" + wnum(i + 1) + ")=" + wnum(s[i]))
                        v = t.getal("? ", 12, leeg=s[i])
                        if isinstance(v, (int, float)):
                            s[i] = v
                            break
                self.bewaar(recs, f"lijn {y} verbeterd")
                t.at(y - (j1 - 1) * 15 + 4, 0).p(self.regel(y, s))

    # ------------------------------------------------------------------ 4 afdrukken (2960)
    def afdrukken(self):
        """True = definitief afgesloten (terug naar de datum)."""
        t = self.t
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN KASBOEK BOEKHOUDING - ALAIN- ")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return False
        while True:
            t.at(16, 0)
            a1 = t.getal("VOORLOPIG = 2 / AFSLUITEN = 1  (EINDE= 0 / ANDERE PRINTER=-1) : ? ", 3, leeg=2)
            if isinstance(a1, (int, float)) and a1 <= 2:
                if a1 >= 0:
                    break
                keuze = kies_uitvoer(t, 2, 30)
        if a1 == 0:
            return False
        a0 = 2 if self.o0 == 2 and a1 == 1 else 1
        recs = self.lees()
        w = WangUit()
        while True:
            bl = self.lijst(w, recs, a1)
            if a0 != 2:
                break
            a0 = 1
        lever_af(t, w.rapport(f"kasboek_{self.js.lower()}"), keuze)
        t.cls()
        if a1 != 1:
            return False
        while True:
            t.at(16, 10)
            a1 = t.getal("DEFINITIEF AFSLUITEN = 1  (EINDE= 0) : ? ", 3, leeg=0)
            if isinstance(a1, (int, float)) and 0 <= a1 <= 2:
                break
        if a1 != 1:
            return False
        # init file volgende maand (3760)
        self.j = 2 if self.j == 1 else 1
        self.js = f"AKAS{self.j:03d}"
        if bl > 999:
            bl = 1
        self.bewaar([[bl] + [0] * 9], "volgende maand")
        return True

    def lijst(self, w, recs, a1):
        t = self.t
        o = (self.b9 - 1) * 10
        tt = [0] * 11
        bl = int(recs[0][0]) if recs else 0
        idx = 1
        l = 0

        def kop():
            if self.o0 != 2:
                w.p("\n\n")
            r = tab("", 7) + "KASBONS - ALAIN- "
            r = r.ljust((len(r) // 16 + 1) * 16) + M1S[self.m - 1] + wnum(self.j4)
            w.p(tab(r, 62) + "BLZ: " + wnum(bl))
            w.p("\n")
            w.p(pu(P3, "BONNR", "  DATUM", MT + "  TOTAAL", self.b8s, self.b9ss, self.b10s, "      %"))
            w.p("\n")
            w.p(tab("", 7) + "*" * 66)

        kop()
        einde = False
        while True:
            while True:  # 3880
                if idx >= len(recs):
                    einde = True
                    break
                s = list(recs[idx])
                idx += 1
                if s[0] == 0 or s[8] == 0:
                    continue
                s[9] = _g(s[8] - s[7])
                t.pl(wnum(s[0]))
                if s[7] != 0:
                    t.at(22, 10).p("BON MET SIEMENSCHEQUEBETALING (DRUK RETURN) : ")
                    t.invoer(None, 2)
                    continue
                w.p(pu(P3, s[0], s[1], s[8], s[3], s[4], s[5], s[6]))
                for i in range(4, 11):
                    tt[i] = _g(tt[i] + s[i - 1])
                l += 1
                if l > 35:
                    break
            # 3360 totalen
            w.p("\n" + tab("", 7) + "-" * 66)
            w.p(pu(P3, tt[1], tt[2], tt[9], tt[4], tt[5], tt[6], tt[7]))
            b1 = wround(tt[4] * self.b9w[o + 1])
            b2 = wround(tt[5] * self.b9w[o + 3])
            b4 = wround(tt[6] * self.b9w[o + 4])
            b5 = wround(tt[7] * self.b9w[o + 7])
            w.p("\n")
            w.p(pu(P3, ".", ".", "B.T.W.", b1, b2, b4, b5))
            w.p(pu(P3, ".", ".", "T INC", _g(tt[4] + b1), _g(tt[5] + b2), _g(tt[6] + b4), _g(tt[7] + b5)))
            l = 1
            bl += 1
            if einde:
                break
            w.ff()
            w.stukken.append("\r\n")
            kop()
        if a1 != 1:
            w.p("\n\nMAAND NIET AFGESLOTEN")
        w.ff()
        w.stukken.append("\r\n")
        return bl


def _cnv4(v):
    """CONVERT S(1) TO S$,(####)."""
    return f"{int(v):04d}"[-4:]


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    try:
        Kasbh0(t, d1).run()
    finally:
        vergeet_cache()
