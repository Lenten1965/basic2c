r"""
AF 3 - FINANCIELE VERRICHTING (FINVERE, D52, "UITVOEREN VAN FIN VERRICHTINGEN EURO - ALAIN - 'FINVERE' - NR. 3").

Zoals global5 (E1=1, D9=1: bedragen in euro; CHANGE staat in de bron uit):
  code verrichting (1-98, lijst rechts, PGDN/PGUP = volgende/vorige 20 codes, 99 = codes wijzigen en printen,
  0 = einde): het financieel dagboek (FINBKA0/1) wordt bezet, bedrag (bij de transfercodes 74-91 ook referentie en
  datum), één lijn in het financieel dagboek (D18, sector B4 + lijnnr), lijnnr B(3) + 1 en vrijmaken.
  Einde: menu 0 = terug, 1 = KLISTAAT, 2 = FINDBK, 3 = UITFCBTY, 4 = lijst verrichtingscodes (PDF).
Alles in de werkkopie (overlay). De printerkeuze is vervangen door de PDF (afdruk.ALLES_PDF).
"""
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da
from ..relaties import dc, vergeet_cache
from ..wangbestand import pack, unpack

TOETS = {"F1": -1, "F2": -2, "F3": -3, "F4": -4, "F5": -5, "F6": -6, "F7": -7, "F8": -8, "F9": -9,
         "PGDN": -16, "PGUP": -17, "NEER": -18, "OP": -19, "END": -20, "ESC": -20}
M = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
BEELD = "      ##  ################  #####          ##  ################  #####"


class Stop(Exception):
    pass


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def datum_ok(d09):
    """CONTROLE OP DATUM (2690)."""
    j06, d06, m06 = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m06 <= 12:
        return False
    m = list(M)
    m[2] = 29 if j06 % 4 == 0 else 28
    return 0 < d06 <= m[m06]


class Finvere:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        from .. import config
        self.t0 = int(config.station().get("terminal", 1))
        try:
            term = dc("D91", "TERMINAL")
        except (KeyError, FileNotFoundError):
            term = dc("D11", "TERMINAL")
        self.t0s = [None] + [_s(x, 20) for x in term[:20]]
        if self.d1 % 10 % 2 != 0:
            self.b_naam, self.b4 = "FINBKA1", 25000
        else:
            self.b_naam, self.b4 = "FINBKA0", 24900
        self.laad_codes()
        self.d5 = 0

    def laad_codes(self):
        p = open_platter("D18")
        self.fc_begin = p.catalogus()["FINCODE"][0]
        w, _ = p.waarden(self.fc_begin)
        self.fc_rec = list(w)
        self.c_s = [None] + [_s(x, 16) for x in w[:99]]
        self.c1_s = [None] + [_s(x, 5) for x in w[99:198]]

    def ingave(self, y0, y1, y6, n=0, y14=0):
        """INGAVE LOOP (2780), numeriek: (N1, waarde). Zonder getypte cijfers blijft N ongewijzigd."""
        t = self.t
        while True:
            t.at(y0, y1)
            schaduw = t.tekst_op(y0)[y1:y1 + y6].rstrip()
            v = t.invoer(None, y6, schaduw=schaduw)
            if v in TOETS or (v.startswith("F") and v[1:].isdigit()):
                return TOETS.get(v, -int(v[1:]) if v[1:].isdigit() else -20), n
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
            try:
                x = float(s)
            except ValueError:
                x = 0.0
            return 0, int(x) if x.is_integer() else x

    # ------------------------------------------------------------------ financieel boek
    def laad_b(self):
        p = open_platter("D18")
        self.b_begin = p.catalogus()[self.b_naam][0]
        w, _ = p.waarden(self.b_begin)
        self.b_rec = list(w)
        self.B = [None] + [float(x) for x in w[:40]]

    def bewaar_b(self, reden):
        for i in range(40):
            self.b_rec[i] = float(self.B[i + 1])
        schrijf_da("D18", self.b_begin, self.b_rec, reden)
        vergeet_cache()

    # ------------------------------------------------------------------ scherm
    def masker(self):
        """MASKER FIN VER CODES (1560)."""
        t = self.t
        t.at(0, 40).box(20, 35)
        t.kleur("cyaan")
        for i1 in range(self.i2, self.i2 + 20):
            r = (i1 - 1) % 20
            t.at(r, 42, 37)
            if i1 <= 98:
                t.p(wnum(i1) + " = " + self.c1_s[i1] + "  " + self.c_s[i1])
        t.kleur()

    def run(self, d):
        t = self.t
        t.cls()
        t.at(0, 0).p("FINANCIELE VERRICHTING  Y2K  - ALAIN -")
        self.i2, self.c, self.d02, self.d03 = 1, 0, 0, self.d1
        t.at(5, 0).p("VOLGENDE SERIE CD'S --> PAGE DOWN")
        t.at(8, 0).p("CD'S WIJZIGEN & PRINTEN = 99")
        self.masker()
        try:
            while True:  # 870
                t.at(10, 0, 39).p(wnum(self.c))
                t.at(10, 5).p("CODE VERRICHTING (EINDE=0) : ")
                n1, n = self.ingave(10, 34, 2, self.c)
                if n1 == -16:
                    self.i2 += 20
                    if self.i2 > 100:
                        self.i2 = 1
                    self.masker()
                    continue
                if n1 == -17:
                    self.i2 -= 20
                    if self.i2 < 0:
                        self.i2 = 81
                    self.masker()
                    continue
                self.c = n
                if self.c == 0:
                    break
                if self.c > 99:
                    continue
                if self.c == 99:
                    self.wijzigen()
                    return self.einde(d, codes=True)
                if not n > 0:
                    self.i2 += 20
                    if self.i2 > 100:
                        self.i2 = 1
                    self.masker()
                    continue
                self.c = int(self.c)
                self.verrichting()
        except Stop:
            return
        self.einde(d)

    def verrichting(self):
        """980-1540."""
        t = self.t
        while True:
            self.laad_b()
            b = self.B
            if not (int(b[1]) % 100 == self.d1 % 100 and b[5] > 0):
                druk_return(t, "STOP Fout in jaartal datum", 22, 0)
                raise Stop()
            if b[39] == 0:
                b[39] = self.t0
                self.bewaar_b(f"FINVERE {self.b_naam} bezet")
                break
            if b[39] == self.t0:
                break
            x = t.bewaar_scherm()
            t.at(21, 0).p("FIN DAGBK IN GEBRUIK DOOR TERMINAL " + wnum(b[39]))
            if 1 <= b[39] <= 19:
                t.pl("(" + self.t0s[int(b[39])] + ")")
            y = t.invoer("DRUK RETURN (0=EINDE) : ? ", 4)
            t.herstel_scherm(x)
            if y.strip() == "0":
                return
        c = self.c
        t.at(12, 0).pl("CODE:" + wnum(c))
        t.p(self.c1_s[c])
        t.p(" " * (16 - t.k % 16))
        t.p(self.c_s[c])
        t.at(14, 0).p("BOEKING LIJNNR FINB:" + wnum(b[3]))
        t.at(16, 0).p("BEDRAG (EURO) VERRICHTING : ")
        n1, n = self.ingave(16, 29, 9, self.d5, y14=1)
        ok = False
        if n1 == 0:
            self.d5 = n
            if self.d5 != 0:
                ok = True
                if 74 <= c <= 91:
                    t.at(18, 0).p("REFERENTIE TRANSFER VERRICHTING : ")
                    n1, n = self.ingave(18, 33, 6, 0, y14=1)
                    if n1 != 0:
                        ok = False
                    else:
                        self.d02 = n
                        while True:  # 1280
                            t.at(20, 0, 79).p(wnum(self.d03))
                            t.at(20, 8).p("DATUM TRANSFER VERRICHTING (DDMMJJ) : ")
                            n1, n = self.ingave(20, 45, 6, self.d03, y14=1)
                            if n1 != 0:
                                ok = False
                                break
                            if not datum_ok(int(n)):
                                continue
                            self.d03 = n
                            break
        if ok:
            ln = int(b[3])
            l4, l6 = ln % 1000 // 10 + self.b4, ln % 10 + 1
            w, _ = open_platter("D18").waarden(l4)
            velden = [bytes(x) for x in w[:10]]
            dd = [None] + unpack(velden[l6 - 1], 7, True)[:6]
            dd[5] = self.d5
            dd[1], dd[2], dd[3], dd[4], dd[6] = b[3], self.d02, self.d03, c, 1
            dd[5] = dd[5] * 100
            velden[l6 - 1] = pack([round(x) for x in dd[1:7]], 7, True)
            schrijf_da("D18", l4, velden, f"FINVERE lijn {ln}")
            b[3] += 1
        b[39] = 0
        self.bewaar_b(f"FINVERE {self.b_naam}")

    # ------------------------------------------------------------------ codes
    def wijzigen(self):
        """WIJZIGEN FINCODE (2150)."""
        t = self.t
        self.laad_codes()
        t.cls()
        t.at(0, 10).p("WIJZIGEN FINANCIEELE VERRICHTINGSCODES")
        while True:
            t.at(4, 0, 79)
            c = t.getal("GEEF CD (0=EINDE) : ? ", 4, leeg=0)
            if not isinstance(c, (int, float)):
                continue
            if c == 0:
                break
            if c < 0 or c > 98:
                continue
            c = int(c)
            t.at(6, 0, 79).p("OMSCHRIJVING : ")
            v = t.invoer(None, 16, self.c_s[c].rstrip(" "))
            if not (v in TOETS or v.startswith("F") and v[1:].isdigit()):
                self.c_s[c] = _s(v, 16)
            t.at(7, 0, 79).p("BEWEGING     : ")
            v = t.invoer(None, 5, self.c1_s[c].rstrip(" "))
            if not (v in TOETS or v.startswith("F") and v[1:].isdigit()):
                self.c1_s[c] = _s(v, 5)
        for i in range(1, 100):
            self.fc_rec[i - 1] = self.c_s[i].encode("latin-1", "replace")
            self.fc_rec[98 + i] = self.c1_s[i].encode("latin-1", "replace")
        schrijf_da("D18", self.fc_begin, self.fc_rec, "FINVERE FINCODE")
        vergeet_cache()

    def lijst(self):
        """UITPRINTEN FIN VERRICHTINGSCODES (1900)."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("UITPRINTEN FINANCIEELE VERRICHTINGSCODES")
            self.laad_codes()
            keuze = kies_uitvoer(t, 4, 10)
            if keuze == 0:
                return
            while True:
                t.at(10, 10, 69)
                y = t.getal("CODES PRINTEN=1 / EINDE=0 / ANDERE PRINTER=-1 : ? ", 3, leeg=0)
                if isinstance(y, (int, float)):
                    break
            if y == 0:
                return
            if y < 0:
                continue
            break
        rap = Rapport("fincodes")
        rap.p("")
        titel = " " * 5 + "FINANCIEELE VERRICHTINGSCODES"
        rap.p(titel.ljust((len(titel) // 16 + 1) * 16) + pu("##,##,##", self.d1))
        rap.p("")
        rap.p(pu(BEELD, "CD", "Omschr", " ", "CD", "Omschr", " "))
        rap.p("")
        for i in range(1, 50):
            rap.p(pu(BEELD, i, self.c_s[i], self.c1_s[i], i + 49, self.c_s[i + 49], self.c1_s[i + 49]))
        lever_af(t, rap, keuze)

    # ------------------------------------------------------------------ selectie menu (1680)
    def einde(self, d, codes=False):
        t = self.t
        if codes:
            self.lijst()
            return
        t.cls()
        t.pl("MENU---------------------------- 0  MENU")
        t.pl("BOEKHOUDING -------------------- 1  KLISTAAT")
        t.pl("FINANCIEEL DAGBOEK ------------  2  FINDBK")
        t.pl("INBRENGEN BETALINGEN ----------- 3  UITFCBTY")
        t.pl("UITPRINTEN FINCODES  ----------- 4")
        t.pl("")
        r, k = t.r, t.k
        while True:
            t.at(r, k)
            q = t.getal(wnum(1) + "GEWENST PROGRAMMA NR? ", 3, leeg=1)
            if isinstance(q, (int, float)):
                break
        if q == 4:
            self.lijst()
            return
        naam = {1: "KLISTAAT", 2: "FINDBK", 3: "UITFCBTY"}.get(q)
        if naam:
            from ..menu import _taak
            f = _taak(naam)
            if f is None:
                druk_return(t, f"{naam} IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
                return
            f(t, d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    try:
        Finvere(t, d1).run(d)
    finally:
        vergeet_cache()
