r"""
BH 11 - INBRENGEN, WIJZIGEN EN VRIJMAKEN KLANTEN (KLIWIJS1, D52, "INBRENGEN,WIJZIGEN EN VRIJMAKEN KLANTEN - ALAIN -
'KLIWIJS1'- D52 - NR 11 - MENU.BH").

Zoals global5 (E1=1 euro, CHANGE staat in de bron uit: 16550 N9=0: GOTO 16650):
  1 = inbrengen nieuwe klient: soort (1-9), eerste vrije plaats uit VRIJ (D19, sleutels 9999+"z"+nr*10+soort;
      abonnees < 4500, de andere vanaf 4500), klantscherm, wegschrijven (D19 + extra info D29/D39/D49), in VRIJ
      wordt de "z" een "Z", sleutels in KLIKEY/KIR (naam, adres, btw, tel, gsm, VIP-pers.nr of adres opstelling),
      KLIENTA A(2)/A(5) = hoogste nr;
  2 = wijzigen klient (ook opzeggen abonnement: klantcode 0 -> opzegdatum), sleutels aanpassen;
  3 = volledig schrappen (niet bij saldo, leveringsbon, werkbon of facturen): sleutels weg, klant wordt "z";
  4 = vrijmaken (bezet door een andere terminal);
  5 = agence-bestand (AGENCE op D18): ingeven/verbeteren en de lijst (PDF).
Records: D19 sector nr+10000: K, N$(6)30, C$8, T$48 (N$(5) -> S(6) +#########, N$(6) -> P(10) ######,
STR(T$,,32) -> T(8) ##.#####, C$ -> C(8) ##, STR(T$,34,12) -> T1(2), STR(T$,46,3) -> T2(3)); D29: K0, N01$48 ->
S0(8,2), N02$(8)17, EM0$39, N03$10 -> S01(2); D39: K011, N011$64 -> S011(8,4), N012$(8)15, COOR$20 -> COOR(4);
D49: K0111, N014$(7)30 (N014$(7) -> S0111(10)).
De ingaveloop (19900): RETURN = verder (een leeg getalveld blijft ongewijzigd, een alfaveld toont de huidige waarde
om te verbeteren), pijl omhoog / PGUP = vorig veld, pijl omlaag / PGDN = volgend veld zonder wijziging, END (ESC) =
einde ingaves (wegschrijven). Bij de toestelcodes PGUP/PGDN = vorige/volgende bladzijde codes.
Alles in de werkkopie (overlay). Niet nagebootst: het bezet zetten van een klant bij het ophalen (bij het
wegschrijven krijgt positie 30 van N$(3) zoals op de Wang een "z"), de controle van het adres via Google
(DISPLADRES1), het schrappen van een verkoopfile A#nnnnn (C7=1) en de muisklik in de lijst postcodes: als er
meer gemeenten passen, kies je met het volgnummer (1-9) uit de lijst.
"""
import math

from .. import config
from ..gemeen import Rapport, cnv, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..relaties import dc, telnr, vergeet_cache
from ..wangbestand import pack, unpack
from .haalkli1 import _adres_key, _num_key
from .uitreks5 import datum_ok

E0 = 40.3399
E1 = 1
TOETS = {"F1": -1, "F2": -2, "F3": -3, "F4": -4, "F5": -5, "F6": -6, "F7": -7, "F8": -8, "F9": -9,
         "PGDN": -16, "PGUP": -17, "NEER": -18, "OP": -19, "END": -20, "ESC": -20}
VORIG, VOLGEND = (-19, -17), (-18, -16)
C3S = ["Default", "Klant best opdr", "Reserve", "Eigen fakturatie(huurders)", "Reserve", "Eigenaar Verwittigen",
       "Dossier bij advocaat", "Adres verkeerd", "Klant bestaat niet meer", "Klant failliet", "Geen korting",
       "Betaling norm 30 dagen", "Betaling 60 dagen", "Betaling 90 dagen", "CD's 11 tem 13   +20 (2% cb) ",
       "                 +30 (3% cb)", "Alleen lev mits cont betaling", "Nooit leveren(moeilijk)",
       "Weigert vorige fact te betalen", "Afbetalingsplan"]
N9999 = b"\x99\x99"


class Stop(Exception):
    """STOP / GOTO 16840: terug naar het menu."""


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _b(s, n):
    return _s(s, n).encode("latin-1", "replace")


def wi(x):
    """INT() zonder de afrondingsfouten van binaire getallen (de Wang rekent decimaal)."""
    return math.floor(round(x, 9))


def wmod(x, y):
    return round(x - y * math.floor(round(x / y, 9)), 9)


def wlen(s):
    """LEN(): zonder de spaties achteraan, minstens 1."""
    return max(1, len(s.rstrip(" ")))


def zonder_spaties(s):
    """SPATIES WEG (11900)."""
    return s.rstrip(" ").replace(" ", "").ljust(len(s))


def groot(s):
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def klein(s):
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def dtekst(d02):
    """DATUM CONVERTEREN NAAR TEKST (11460)."""
    d = cnv(d02, "######")
    return d[:2] + "-" + d[2:4] + "-" + d[4:6]


def cijfer(c):
    return "0" <= c <= "9"


class Kliwijs1:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.t0 = int(config.station().get("terminal", 1))
        try:
            term = dc("D91", "TERMINAL")
        except (KeyError, FileNotFoundError):
            term = dc("D11", "TERMINAL")
        self.t0s = [_s(x, 20) for x in term[:20]] + [" " * 20] * 20
        self.klienta = list(dc("D19", "KLIENTA"))
        self.kir = [bytes(x) for x in dc("D19", "KIR")[:320]]
        h = dc("D19", "HUURPSE")
        self.hs = [None] + [_s(x, 30) for x in h[:99]]
        self.hw = [None] + [float(x) for x in h[297:396]]
        tp = dc("D19", "TOEPRSE")
        self.tp1 = [None] + [_s(x, 9) for x in tp[:99]]
        self.tp2 = [None] + [_s(x, 16) for x in tp[99:148]]
        self.tp3 = [None] + [_s(x, 6) for x in tp[148:158]]
        pa = dc("D1B", "POSTALFN")
        self.post1 = [_s(x, 50) for x in pa[:5000]]
        self.post3 = [_s(x, 50) for x in pa[10000:15000]]
        pn = dc("D1B", "POSTNRSN")
        self.post4 = [_s(x, 4) for x in pn[:5000]]
        self.post5 = [_s(x, 50) for x in pn[5000:10000]]
        self.post6 = []
        self.vrij_begin = open_platter("D19").catalogus()["VRIJ"][0]
        self.key_begin = open_platter("D19").catalogus()["KLIKEY"][0]
        # variabelen die op de Wang van de ene klant naar de volgende blijven staan
        self.w = 0
        self.c1 = 0
        self.c4 = 0
        self.vrij_blk, self.i0, self.vrij = -1, 1, None
        self.n8 = " " * 30
        self.s8 = 0
        self.t7 = 0
        self.e_s = " "
        self.t03 = 0

    # ------------------------------------------------------------------ hulp
    def wis_box(self, r, k):
        t = self.t
        with t.lock:
            t.dozen = [b for b in t.dozen if b[:2] != (r, k)]
            t.vuil = True

    def ja_nee(self, r, k, vraag):
        """EM2$="2": INPUT EM2$ tot 1 of 0."""
        while True:
            self.t.at(r, k)
            v = self.t.invoer(vraag, 1)
            if v in ("1", "0"):
                return v

    def stop(self, tekst):
        self.t.at(22, 0, 80).p(tekst)
        self.t.at(23, 0, 80)
        self.t.invoer("STOP (DRUK RETURN) ", 1)
        raise Stop()

    def ingave(self, y0, y1, y6, alfa=False, i0="", n=0, oud=True, y29=False):
        """INGAVE LOOP (19900): (N1, waarde). N1 = 0 bij RETURN, anders de code van de toets."""
        t = self.t
        if alfa:
            while True:
                t.at(y0, y1)
                v = t.invoer(None, y6, i0.rstrip(" ") if i0.strip() else "")
                if v in TOETS or (v.startswith("F") and v[1:].isdigit()):
                    return TOETS.get(v, -int(v[1:]) if v[1:].isdigit() else -20), i0
                i = v if v.strip() else " "
                if y29:
                    i = self.gemeente(i, y0, y1, y6)
                    if i is None:
                        continue
                return 0, i
        if oud and n != 0:
            t.at(22, 50, 20).box(1, 20).p(wnum(n))
        try:
            while True:
                t.at(y0, y1)
                v = t.invoer(None, y6, schaduw=t.tekst_op(y0)[y1:y1 + y6].rstrip())
                if v in TOETS or (v.startswith("F") and v[1:].isdigit()):
                    return TOETS.get(v, -int(v[1:]) if v[1:].isdigit() else -20), n
                s, punt, cijf = "", False, False
                for c in v:
                    if c.isdigit():
                        s += c
                        cijf = True
                    elif c == "+" and s == "":
                        s += c
                    elif c == "." and not punt:
                        s += c
                        punt = True
                if not cijf:
                    return 0, n
                try:
                    x = float(s)
                except ValueError:
                    x = 0.0
                return 0, int(x) if x.is_integer() else x
        finally:
            if oud:
                t.at(22, 50, 20)
                self.wis_box(22, 50)

    # ------------------------------------------------------------------ postcodes
    def zoek_post(self, i):
        """OPZOEKEN GEMEENTE (22990) + OPZOEKEN POSTCD'S (23470): lijst POST6$ (None = niets / te veel)."""
        s = i.rstrip(" ")
        if len(s) < 2:
            return None
        x06 = next((p + 1 for p, c in enumerate(s) if not cijfer(c)), 0)
        i05 = 0 if x06 == 0 else (1 if x06 <= 4 else 2)
        gevonden = []
        if i05 == 0:
            if len(s) > 4:
                return None
            bron = [(self.post4[j], self.post5[j]) for j in range(5000)]
            sleutel = s
        elif i05 == 1:
            bron = [(self.post1[j], self.post3[j]) for j in range(5000)]
            sleutel = groot(s)
        else:
            bron = [(self.post5[j], self.post5[j]) for j in range(5000)]
            sleutel = groot(s)
        for a, b in bron:
            if a[:len(s)].ljust(len(s)) == sleutel:
                gevonden.append(b)
                if len(gevonden) >= 9:
                    return None
        return gevonden or None

    def gemeente(self, i, y0, y1, y6):
        """Postnr/gemeente: bij één treffer de volledige naam; bij meer treffers de lijst (zoals op de Wang
        tijdens het typen) - kies met het volgnummer (i.p.v. de muisklik), RETURN = de getypte tekst houden."""
        t = self.t
        g = self.zoek_post(i)
        if g is None:
            return i
        if len(g) == 1:
            return g[0][:y6]
        x = t.bewaar_scherm()
        t.at(10, 44).box(10, 35)
        t.at(10, 45, 35).at(10, 60).p("POSTCD'S")
        for r in range(1, 11):
            t.at(10 + r, 45, 35)
        for r, p in enumerate(g, 1):
            t.at(10 + r, 45).p(f"{r} " + p[:32])
        t.at(y0, y1, y6).p(i[:y6])
        t.at(y0, y1)
        v = t.invoer(None, y6, i.rstrip(" "))
        t.herstel_scherm(x)
        if v.isdigit() and 1 <= int(v) <= len(g):
            return g[int(v) - 1][:y6]
        if v in TOETS or v == i.rstrip(" "):
            return i
        return " " if v.strip() == "" else self.gemeente(v, y0, y1, y6) or v

    # ------------------------------------------------------------------ klant lezen / schrijven
    def ophalen(self, k):
        """OPHALEN KLANT (4170): geeft S0 (1 = bezet door een andere terminal en niet opnieuw proberen)."""
        t = self.t
        self.L = int(k) + 10000
        while True:
            w, _ = open_platter("D19").waarden(self.L)
            self.K = float(w[0])
            self.N = [None] + [_s(x, 30) for x in w[1:7]]
            self.cs = bytes(w[7])
            self.T = bytes(w[8])
            if self.w == 4:
                break
            z = self.N[3][29]
            if z == "z":
                break
            t8 = 0
            if z != "b":
                try:
                    t8 = unpack(z.encode("latin-1"), 2)[0]
                except (IndexError, ValueError):
                    t8 = 0
                    break
            if t8 == self.t0:
                break
            t.at(20, 0).p("KLIENT :" + wnum(int(self.K)) + self.N[1] + "  BEZET DR TERM " + wnum(t8))
            if 1 <= t8 <= 19:
                t.p("(" + self.t0s[t8 - 1] + ")")
            t.at(21, 0, 79)
            if t.invoer("DRUK RETURN (0=EINDE) : ", 2).strip() == "":
                continue
            self.lees_rest()
            return 1
        self.lees_rest()
        return 0

    def lees_rest(self):
        """4250-4420: velden uitpakken, afgeleide variabelen en de extra info."""
        n = self.N
        self.t07 = n[3][29]
        n[3] = n[3][:29] + " "
        self.S = [None] + unpack(_b(n[5], 30)[:30], 9, True)[:6]
        self.P = [None] + unpack(_b(n[6], 30), 6)[:10]
        self.Tt = [None] + [x / 10 ** 5 for x in unpack(self.T[:32], 7)[:8]]
        self.C = [None] + unpack(self.cs, 2)[:8]
        self.T1 = [None] + unpack(self.T[33:45], 12)[:2]
        self.T2 = [None] + unpack(self.T[45:48], 2)[:3]
        if self.w == 1 and self.c1 == 4:
            n[4] = _s("idem", 30)
        self.n1, self.n2, self.n32 = n[1], n[2], n[2]
        self.n3, self.n33 = n[3], n[3]
        self.n4 = n[4]
        self.n6 = (n[3][:4] + n[2][:22] + n[2][22:26] + n[2][26:30])[:30].ljust(30)
        self.s1, self.s2 = self.S[1], self.S[2]
        self.s01 = wi(self.C[6] / 10) * 10 ** 9 + self.S[1]
        self.t3s = cnv(self.T1[1], "###,#######,##")
        self.c7 = self.C[7] % 10
        self.c8 = self.C[7] // 10
        if self.w == 1:
            self.T2[2] = 1
        self.e3 = self.T2[2]
        self.k5 = int(self.K)
        self.c = self.c1 / 10 if (self.w == 1 and self.c1 != 4) else wmod(self.K, 1)
        if self.w != 1:
            self.c1 = 4 if self.k5 < 4499 else wi(self.c * 10)
        if self.c1 == 4:
            self.c2 = 1 if round(self.c * 10 ** 8) % 10 == 6 else 0
        self.c0 = 4 if self.k5 < 4499 else wi(self.c * 10)
        self.c9 = self.c0
        s6 = self.S[6]
        if self.e3 == 1:
            s6 = s6 / 100
        if not (self.e3 == 1 and E1 == 1) and self.e3 == 0:
            s6 = round(s6 / E0, 2)
        self.s6 = s6
        self.extra()

    def extra(self):
        """OPHALEN EXTRA INFO KLANT (4450): D29, D39, D49."""
        L = self.L
        w, _ = open_platter("D29").waarden(L)
        self.k0 = float(w[0])
        s0 = unpack(bytes(w[1]), 6)[:16]
        s0 += [0] * (16 - len(s0))
        self.S0 = [None] + [[None, s0[j * 2], s0[j * 2 + 1]] for j in range(8)]  # S0(8,2)
        self.n02 = [None] + [bytes(x) for x in w[2:10]]
        self.em0 = _s(w[10], 39)
        self.S01 = [None] + unpack(bytes(w[11]), 9, True)[:2]
        self.s12 = self.S01[1]
        w, _ = open_platter("D39").waarden(L)
        self.k011 = float(w[0])
        s = unpack(bytes(w[1]), 4)[:32]
        s += [0] * (32 - len(s))
        self.S011 = [None] + [[None] + s[j * 4:j * 4 + 4] for j in range(8)]  # S011(8,4)
        self.n012 = [None] + [_s(x, 15) for x in w[2:10]]
        self.coor = [None] + unpack(bytes(w[10]), 9, True)[:4]
        w, _ = open_platter("D49").waarden(L)
        self.k0111 = float(w[0])
        self.n014 = [None] + [_s(x, 30) for x in w[1:8]]
        try:
            self.S0111 = [None] + unpack(_b(self.n014[7], 30), 6)[:10]
        except ValueError:
            self.S0111 = [None] + [0] * 10

    def wegschrijven(self):
        """WEGSCHRIJVEN KL (11580)."""
        n = self.N
        n[1], n[2], n[3], n[4] = self.n1, self.n2, self.n3, self.n4
        self.S[1] = self.s01 % 10 ** 9
        self.S[2] = self.s2
        self.C[6] = wi(self.s01 / 10 ** 9) * 10
        self.C[7] = self.c8 * 10 + self.c7
        self.C[8] = 2
        t = bytearray(self.T.ljust(48, b" "))
        t[:32] = pack([round(x * 10 ** 5) for x in self.Tt[1:9]], 7)
        t[33:45] = pack(self.T1[1:3], 12)
        t[45:48] = pack(self.T2[1:4], 2)
        self.T = bytes(t)
        self.n5_ruw = pack(self.S[1:7], 9, True)
        self.n6_ruw = pack(self.P[1:11], 6)
        self.cs = pack(self.C[1:9], 2)
        if self.w != 4:
            self.extra_wegschrijven()
        self.vrijmaken()

    def extra_wegschrijven(self):
        """WEGSCHRIJVEN EXTRA INFO KL (11670)."""
        L = self.L
        self.S01[1] = self.s12
        if self.em0.strip() in (".", ""):
            self.S01[2] = self.S01[2] % 10 ** 8
        elif self.S01[2] // 10 ** 8 == 0:
            self.S01[2] = 3 * 10 ** 8 + self.S01[2] % 10 ** 8
        s0 = [v for j in range(1, 9) for v in self.S0[j][1:3]]
        schrijf_da("D29", L, [self.k0, pack(s0, 6)] + [bytes(x) for x in self.n02[1:9]]
                   + [_b(self.em0, 39), pack(self.S01[1:3], 9, True)], f"KLIWIJS1 {self.k5} D29")
        s011 = [v for j in range(1, 9) for v in self.S011[j][1:5]]
        schrijf_da("D39", L, [self.k011, pack(s011, 4)] + [_b(x, 15) for x in self.n012[1:9]]
                   + [pack(self.coor[1:5], 9, True)], f"KLIWIJS1 {self.k5} D39")
        self.n014[7] = pack(self.S0111[1:11], 6).decode("latin-1")
        schrijf_da("D49", L, [self.k0111] + [_b(x, 30) for x in self.n014[1:8]], f"KLIWIJS1 {self.k5} D49")

    def vrijmaken(self):
        """VRIJMAKEN KLANT (11780): het record met een "z" op positie 30 van N$(3)."""
        n = self.N
        n[3] = n[3][:29] + "z"
        n5 = getattr(self, "n5_ruw", None) or _b(n[5], 30)
        n6 = getattr(self, "n6_ruw", None) or _b(n[6], 30)
        velden = [float(self.K)] + [_b(n[i], 30) for i in range(1, 5)] + [n5, n6, self.cs, self.T]
        schrijf_da("D19", self.L, velden, f"KLIWIJS1 {int(self.K)}")
        self.n5_ruw = self.n6_ruw = None

    # ------------------------------------------------------------------ sleutels (KLIKEY / KIR)
    def blok(self, i):
        if i >= 320:
            return None
        try:
            w, _ = open_platter("D19").waarden(self.key_begin + 16 * i)
        except ValueError:
            return None
        return [bytes(x) for x in w[:240]]

    def zoek_key(self, n5, s5):
        """ZOEKEN KEY - ALAIN (11950)."""
        i = 1
        while not n5 <= self.kir[i - 1]:
            i += 1
            if i > 320:
                self.stop("KEY NIET GEVONDEN ALAIN")
        i2 = i
        i = i - 1 if n5 == self.kir[i - 1] else i - 2
        blk = i if i >= 1 else 0
        while True:
            keys = self.blok(blk)
            if keys is None:
                self.stop("KEY NIET GEVONDEN ALAIN")
            j = 0
            while True:
                j += 1
                if n5 <= keys[j - 1]:
                    break
                if keys[j - 1][:1] == b"\xff":
                    j = None
                    break
                if j >= 239:
                    self.stop("GEEN PLAATS VOOR NIEUWE KEY-HAALKLI UITVOEREN-LAATSTE KL HERINBRENGEN ALAIN")
            if j is None:
                blk += 1
                continue
            break
        if n5 != keys[j - 1] and s5 != 1:
            self.stop("KEY NIET GEVONDEN ALAIN")
        return blk, j, keys, i2, j == 1

    def bewaar_blok(self, blk, keys):
        schrijf_da("D19", self.key_begin + 16 * blk, keys, "KLIWIJS1 KLIKEY")

    def bewaar_kir(self):
        schrijf_dc("D19", "KIR", self.kir, "KLIWIJS1 KIR")

    def key(self, s8, n8):
        """N15$ voor BIJVOEGEN / VERWIJDEREN KEY (14060/14200)."""
        k2 = pack([self.k1], 6)
        if s8 == 1:
            return _adres_key(self.n42, self.n43, k2) or (b"\x99\x99" + b" " * 10 + k2)
        n5 = zonder_spaties(_s(n8, 15))
        return N9999 + _b(n5[:10], 10) + k2

    def bijvoegen(self, s8, n8, s5=1):
        """BIJVOEGEN KEY (14060): N42$/N43$ = huidige straat en gemeente."""
        self.s8, self.n8 = s8, n8
        self.n42, self.n43 = self.n2, self.n3
        n5 = self.key(s8, n8)
        blk, j, keys, i2, s3 = self.zoek_key(n5, s5)
        keys.insert(j - 1, n5)
        keys.pop()
        self.bewaar_blok(blk, keys)
        if s3:
            self.kir[i2 - 1] = n5
            self.bewaar_kir()

    def verwijderen(self, s8, n8):
        """VERWIJDEREN KEY (14200): N42$/N43$ = de straat en gemeente zoals ze opgehaald werden."""
        self.s8, self.n8 = s8, n8
        self.n42, self.n43 = self.n32, self.n33
        n5 = self.key(s8, n8)
        blk, j, keys, i2, s3 = self.zoek_key(n5, 0)
        i1 = j
        while True:  # TOESCHUIVEN KEYS (12290)
            keys[i1 - 1] = keys[i1]
            if i1 == 239 or keys[i1 - 1][:1] == b"\xff":
                break
            i1 += 1
        self.bewaar_blok(blk, keys)
        if s3:
            self.kir[i2 - 1] = keys[0]
            self.bewaar_kir()

    @staticmethod
    def num_s(v):
        return cnv(v, "##########" if v > 99999999 else "#########")

    # ------------------------------------------------------------------ menu
    def run(self):
        t = self.t
        t.pijltoetsen = True
        try:
            while True:
                self.w = 0
                t.cls()
                t.at(2, 10).p("KLIENTEN -  ALAIN -")
                t.at(5, 10).box(8, 45)
                for r, s in ((6, "- Inbrengen nieuwe klient         = 1"), (7, "- Wijzigen klient en opzeg abonn} = 2"),
                             (8, "- Volledig schrappen klient       = 3"), (9, "- Vrijmaken klient                = 4"),
                             (10, "- Agence file                     = 5"), (12, "- EINDE                           = RET")):
                    t.at(r, 14).p(s)
                t.at(13, 0)
                w = t.getal("GEWENSTE JOB : ", 3, leeg=0)
                if not isinstance(w, (int, float)) or w == 0:
                    return
                if w > 5 or w < 0 or w != int(w):
                    continue
                self.w = int(w)
                self.c4 = 0
                try:
                    [None, self.nieuw, self.wijzigen, self.wissen, self.vrij_job, self.agence][self.w]()
                except Stop:
                    return
        finally:
            t.pijltoetsen = False

    # ------------------------------------------------------------------ 1 = nieuwe klient
    def nieuw(self):
        t = self.t
        while True:  # 1080
            t.cls()
            t.at(2, 10).box(12, 40)
            for r, s in ((2, "- Buitenlands BTW plichtige = 1"), (3, "- Klient depagas            = 2"),
                         (4, "- Dhollander personeel      = 3"), (5, "- Depagas abonn}e           = 4"),
                         (6, "- Klient dhollander         = 5"), (7, "- SIEMENS,TYCO,EADS pers.   = 6"),
                         (8, "- Dhollander huur           = 7"), (9, "-                           = 8"),
                         (10, "- Personeel ELECTRABEL e.d. = 9"), (12, "- EINDE                     = RET")):
                t.at(r, 14).p(s)
            while True:
                t.at(15, 0, 79)
                c1 = t.getal("SOORT KLIENT? ", 3, leeg=0)
                if isinstance(c1, (int, float)):
                    break
            if c1 == 0:
                return
            if not 1 <= c1 <= 9 or c1 != int(c1):
                continue
            self.c1 = int(c1)
            while True:  # 1140
                k2 = self.vrij_zoeken()
                if k2 == 0:
                    break
                self.S[1:] = [0] * 6
                self.P[1:] = [0] * 10
                self.C[1:] = [0] * 8
                self.Tt[1:] = [0.0] * 8
                self.c5 = self.c7 = self.c8 = 0
                self.s01 = 0
                self.s0s = self.s01s = " "
                self.ingeven()
                if self.c == 0:
                    self.vrijmaken()
                    break
                self.C[1] = 1
                self.wegschrijven()
                c3 = 2 if self.k5 < 4500 else 5
                self.k1 = self.k5 * 10 + c3
                # VRIJ: de "z" wordt "Z"
                k = bytearray(self.vrij[self.i0 - 1])
                k[0:2] = N9999
                k[2:3] = b"Z"
                self.vrij[self.i0 - 1] = bytes(k)
                self.bewaar_vrij()
                if self.n8[:1] != ".":
                    self.bijvoegen(0, self.N[1])
                if self.n7[:1] != ".":
                    self.bijvoegen(1, self.n7)
                if self.S[1] != 0:
                    self.bijvoegen(2, cnv(self.S[1], "#########"))
                if self.S[2] != 0:
                    self.bijvoegen(2, self.num_s(self.S[2]))
                if self.S01[1] != 0:
                    self.bijvoegen(2, self.num_s(self.S01[1]))
                self.keys_vip_opst(self.c0, self.n4)
                if self.c1 == 4 and self.klienta[1] <= self.k5:
                    self.klienta[1] = float(self.k5)
                elif self.c1 != 4 and self.klienta[4] <= self.k5:
                    self.klienta[4] = float(self.k5)
                schrijf_dc("D19", "KLIENTA", self.klienta, "KLIWIJS1 KLIENTA")

    def keys_vip_opst(self, c0, n4):
        """1680-1800: VIP personeel key of adres opstelling key bij een nieuwe klant."""
        if (c0 == 1 or c0 == 9) and self.k5 >= 4500:
            return
        if c0 == 6 and self.k5 >= 4500:
            if ord(n4[:1]) > 64 or n4[:1] in (".", " ") or n4[:2] == "0 ":
                return
            self.bijvoegen(2, n4[:6])
            return
        if n4[:1] == "." or n4[:2] == "id":
            return
        self.bijvoegen(3, n4)

    def laad_vrij(self, blk):
        """DATA LOAD DC #3,I1$(): 240 sleutels (twee records van 120) of None bij END."""
        p = open_platter("D19")
        keys = []
        for h in (0, 8):
            try:
                w, _ = p.waarden(self.vrij_begin + 16 * blk + h)
            except ValueError:
                return None
            keys += [bytes(x) for x in w[:120]]
        return keys if len(keys) == 240 else None

    def bewaar_vrij(self):
        for h in (0, 1):
            schrijf_da("D19", self.vrij_begin + 16 * self.vrij_blk + 8 * h, self.vrij[h * 120:h * 120 + 120],
                       "KLIWIJS1 VRIJ")

    def vrij_zoeken(self):
        """OPZOEKEN EERST VRIJE PLAATS (1880): K2 (0 = einde)."""
        t = self.t
        c1 = self.c1
        lbl = "2020"
        if self.c4 != c1:
            if self.c4 == 0 or c1 == 4:
                lbl = "1930"
            self.c4 = c1
        while True:
            if lbl == "1930":
                self.vrij_blk = -1
                lbl = "1940"
            if lbl == "1940":
                self.vrij_blk += 1
                self.i0 = 1
                self.vrij = self.laad_vrij(self.vrij_blk)
                if self.vrij is None:
                    self.stop("GEEN VRIJE PLAATS GEVONDEN VR NIEUWE KL ALAIN")
                if self.vrij[0][:2] != N9999:
                    lbl = "2020"
                else:
                    lbl = "1970"
            if lbl == "2020":
                if self.vrij is None:
                    lbl = "1930"
                    continue
                self.i0 += 1
                if self.i0 > 240:
                    lbl = "1940"
                    continue
                lbl = "1970"
            # 1970
            k = self.vrij[self.i0 - 1]
            if k[2:3] != b"z":
                lbl = "2020"
                continue
            k1 = unpack(k[12:15], 6)[0]
            k4 = k1 // 10
            if not ((k4 < 4500 and c1 == 4) or (k4 > 4499 and c1 != 4)):
                lbl = "2020"
                continue
            if k4 >= 20000:
                self.stop("GEEN VRIJE PLAATS MEER VOOR KLANTEN - EERST SCHRAPPEN")
            while True:  # 2070
                t.at(21, 0, 79).p("EERST VRIJ NUMMER: " + wnum(k4) + "   ")
                k2 = t.getal("RET = JUIST NR/0=EINDE : ", 6, leeg=k4)
                if not isinstance(k2, (int, float)):
                    continue
                if k2 == 0:
                    return 0
                try:
                    if self.ophalen(int(k2)) == 1:
                        continue
                except (ValueError, IndexError):
                    continue
                break
            if wmod(self.K, 1) == 0:
                return int(k2)
            t.at(22, 0, 80).at(23, 0, 80).at(22, 0)
            t.invoer("KLANTNR.:" + wnum(int(self.K)) + " REEDS IN GEBRUIK (DRUK RETURN) ", 1)
            self.vrijmaken()
            lbl = "2020"

    # ------------------------------------------------------------------ 2 = wijzigen
    def vraag_klant(self, tekst, lengte=6, inp=False):
        t = self.t
        while True:
            t.at(22, 0, 80)
            k1 = t.getal(tekst + ("? " if inp else ""), lengte, leeg=0)
            if not isinstance(k1, (int, float)):
                continue
            if k1 == 0:
                return 0
            if k1 > 19999 or k1 < 1:
                continue
            return int(k1)

    def wijzigen(self):
        while True:  # 2220
            k1 = self.vraag_klant("KLIENTNUMMER TE WIJZIGEN(EINDE=0) : ")
            if k1 == 0:
                return
            try:
                if self.ophalen(k1) == 1:
                    continue
            except (ValueError, IndexError):
                continue
            self.ingeven()
            c3 = 2 if self.k5 < 4500 else 5
            self.k1 = int(self.K) * 10 + c3
            n = self.N
            # naam
            if self.n1 != n[1] and n[1][:1] != ".":
                self.verwijderen(0, n[1])
                if self.n1[:1] != ".":
                    self.bijvoegen(0, self.n1[:15])
            # adres
            if self.n7[:12] != self.n6[:12]:
                if self.n6[:1] != ".":
                    self.verwijderen(1, self.n6)
                if self.n7[:1] != ".":
                    self.bijvoegen(1, self.n7)
            # VIP / adres opstelling
            naar = "2660"
            if (self.c9 == 1 or self.c9 == 9) and self.k5 >= 4500:
                naar = "2660"
            elif self.c9 != 6 or self.k5 < 4500:
                if n[4] == self.n4:
                    naar = "2830"
                elif not (n[4][:1] == "." or n[4][:2] == "id"):
                    self.verwijderen(3, n[4])
            else:
                if self.n4[:6] == n[4][:6]:
                    naar = "2830"
                elif ord(n[4][:1]) > 64 or n[4][:1] in (".", " ") or n[4][:2] == "0 ":
                    pass
                else:
                    self.verwijderen(2, n[4][:6])
            if naar == "2660":
                c0 = self.c0
                if (c0 == 1 or c0 == 9) and self.k5 >= 4500:
                    pass
                elif c0 != 6 or self.k5 < 4500:
                    if not (self.n4[:1] == "." or self.n4[:2] == "id"):
                        self.bijvoegen(3, self.n4)
                elif not (ord(self.n4[:1]) > 64 or self.n4[:1] in (".", " ") or self.n4[:2] == "0 "):
                    self.bijvoegen(2, self.n4[:6])
            # tel, gsm, btw
            for oud, nieuw, img in ((self.S[2], self.s2, None), (self.S01[1], self.s12, None),
                                    (self.S[1], self.s1, "#########")):
                if oud == nieuw:
                    continue
                if oud != 0:
                    self.verwijderen(2, cnv(oud, img) if img else self.num_s(oud))
                if nieuw != 0:
                    self.bijvoegen(2, cnv(nieuw, img) if img else self.num_s(nieuw))
            self.wegschrijven()

    # ------------------------------------------------------------------ 3 = schrappen
    def wissen(self):
        t = self.t
        while True:  # 3180
            k1 = self.vraag_klant("KLIENTNR VOOR VEGEN(EINDE=RET) : ", inp=True)
            if k1 == 0:
                return
            try:
                s0 = self.ophalen(k1)
            except (ValueError, IndexError):
                continue
            s6 = self.S[6]
            if self.e3 == 1:
                s6 = s6 / 100
                self.e_s = "€"
            else:
                self.e_s = "BEF"
            if s0 == 1:
                continue
            reden = None
            if self.S[6] != 0:
                t.at(21, 0, 80).at(22, 0, 80).at(23, 0, 20).at(21, 0)
                t.p("KLIENT : " + wnum(self.K) + "  " + self.N[1] + " KAN NIET GESCHRAPT WORDEN")
                t.at(22, 0)
                t.invoer("SALDO : " + wnum(s6) + " " + self.e_s + " (DRUK RETURN) ", 1)
                reden = 1
            else:
                for v, tekst in ((self.P[7], "(HEEFT LEVERINGSBON !!!) : "), (self.P[9], "(HEEFT WERKBON !!!) : "),
                                 (self.P[1], "(HEEFT FACTUREN!!!) : ")):
                    if v != 0:
                        t.at(22, 0, 80).p("KLIENT : " + wnum(self.K) + "  " + self.N[1] + " KAN NIET GESCHRAPT WORDEN")
                        t.at(23, 0, 80)
                        t.invoer(tekst, 1)
                        reden = 1
                        break
            if reden is None:
                self.ingeven()
                t.at(22, 0, 80)
                s = t.getal("KLIENT VEGEN=1 / NIET=RETURN : ", 2, leeg=0)
                if s == 1:
                    self.schrappen()
                    continue
            self.vrijmaken()

    def schrappen(self):
        """3390-3980."""
        self.k1 = int(self.K) * 10 + (2 if self.k5 < 4500 else 5)
        n = self.N
        self.verwijderen(0, n[1])
        if self.n6[:1] != ".":
            self.verwijderen(1, self.n6)
        c0 = self.c0
        naar = "3690"
        if (c0 == 1 or c0 == 9) and self.k5 >= 4500:
            naar = "3690"
        elif c0 != 6 or self.k5 < 4500:
            if not (n[4][:1] == "." or n[4][:2] == "id"):
                self.bijvoegen(3, self.n4, s5=0)  # zoals de bron: BIJVOEGEN (14060) i.p.v. verwijderen
        else:
            if ord(n[4][:1]) > 64 or n[4][:1] in (".", " ") or n[4][:2] == "0 ":
                naar = "3710"
            else:
                self.verwijderen(self.s8, n[4][:6])  # S8 = de waarde van de vorige sleutel (zoals de bron)
        if self.S[1] != 0:
            self.verwijderen(2, cnv(self.S[1], "#########"))
        if self.S[2] != 0:
            self.verwijderen(2, self.num_s(self.S[2]))
        if self.S01[1] != 0:
            self.verwijderen(2, self.num_s(self.S01[1]))
        # 3910 init (het schrappen van de verkoopfile bij C7=1 wordt niet nagebootst)
        n[1] = _s("z", 30)
        for j in (2, 3, 4):
            n[j] = _s(".", 30)
        self.n1, self.n2, self.n3, self.n4 = _s("z", 30), _s(".", 30), _s(".", 30), _s(".", 30)
        self.T = b" " * 48
        self.T1[1:] = [0, 0]
        self.T2[1:] = [0, 0, 0]
        self.S[1:] = [0] * 6
        self.P[1:] = [0] * 10
        self.C[1:] = [0] * 8
        self.Tt[1:] = [0.0] * 8
        self.s1 = self.s2 = self.s12 = 0
        self.K = float(self.k5)
        self.c5 = self.c6 = self.c7 = self.c8 = 0
        self.T2[2] = 1
        self.em0 = _s(".", 39)
        for j in range(1, 9):
            self.S0[j][1:] = [0, 0]
        self.S01[1:] = [0, 0]
        self.s01 = 0
        for j in range(1, 9):
            self.n02[j] = b" " * 15 + pack([0], 2) + pack([0], 2)
            self.S011[j][1:] = [0, 0, 0, 0]
            self.n012[j] = " " * 15
        self.S0111[1:] = [0] * 10
        for j in range(1, 7):
            self.n014[j] = _s(".", 30)
        self.wegschrijven()

    # ------------------------------------------------------------------ 4 = vrijmaken
    def vrij_job(self):
        t = self.t
        while True:  # 4010
            k1 = self.vraag_klant("KLIENTNR. VRIJ TE MAKEN (EINDE=0) : ")
            if k1 == 0:
                return
            try:
                if self.ophalen(k1) == 1:
                    continue
            except (ValueError, IndexError):
                continue
            self.ingeven()
            if self.t07 == "z":
                t.at(22, 0)
                t.invoer("DEZE KLANT IS NIET BEZET (DRUK RETURN) : ", 1)
                continue
            t8 = 0
            if self.t07 != "b":
                try:
                    t8 = unpack(self.t07.encode("latin-1"), 2)[0]
                except (IndexError, ValueError):
                    t8 = 0
            t.at(22, 0).p("KLANT IS BEZET DR TERM:" + wnum(t8))
            if 1 <= t8 <= 19:
                t.p("(" + self.t0s[t8 - 1] + ")")
            while True:
                t.at(22, 45)
                yy = t.getal("VRIJMAKEN=RETURN / ANDER=0: ", 2, leeg=1)
                if isinstance(yy, (int, float)):
                    break
            if yy == 0:
                continue
            self.vrijmaken()

    # ------------------------------------------------------------------ 5 = agence
    def agence(self):
        t = self.t
        begin = open_platter("D18").catalogus()["AGENCE"][0]
        t.cls()
        t.at(2, 10).p("INGEVEN & VERBETEREN & UITPRINTEN AGENCE FILE")
        while True:  # 13500
            t.at(10, 10, 70)
            yy = t.getal("GEEF AGENCE NR (0=EINDE) : ", 3, leeg=0)
            if not isinstance(yy, (int, float)):
                continue
            if yy == 0:
                break
            if not 0 < yy <= 99:
                continue
            yy = int(yy)
            i4, i5 = (yy - 1) // 10, (yy - 1) % 10 + 1
            try:
                w, _ = open_platter("D18").waarden(begin + i4)
            except ValueError:
                continue
            w = [bytes(x) for x in w[:20]]
            a4 = [None] + unpack(w[i5 - 1], 7, True)[:3]
            a5 = [None] + unpack(w[10 + i5 - 1], 4)[:5]
            while True:  # 13570
                nn = [".", ".", "."]
                if a4[1] != 0:
                    try:
                        r, _ = open_platter("D19").waarden(int(a4[1]) + 10000)
                        nn = [_s(r[1], 30), _s(r[2], 30), _s(r[3], 30)]
                    except ValueError:
                        pass
                t.at(12, 1, 39).p("-1- KLIENTNR AGENCE : " + wnum(a4[1]))
                t.at(12, 40, 40).p("NAAM     : " + nn[0])
                t.at(13, 40, 40).p("STR+NR   : " + nn[1])
                t.at(14, 40, 40).p("GEMEENTE : " + nn[2][:29])
                t.at(16, 6).p("OMZET AANGEBRACHTE CONTRACTEN :")
                t.at(16, 50, 30).p("-2- HUIDIG JAAR : " + wnum(a4[2]))
                t.at(17, 50, 30).p("-3- VORIG JAAR  : " + wnum(a4[3]))
                t.at(18, 1, 79).p("-4- AANTAL AANGEBRACHTE CONTRACTEN : " + wnum(a5[1]))
                t.at(20, 1, 79)
                yy1 = t.getal("GEEF NR TE WIJZIGEN (0=EINDE) : ", 2, leeg=0)
                if not isinstance(yy1, (int, float)) or yy1 < 0 or yy1 > 4:
                    continue
                if yy1 == 0:
                    break
                yy1 = int(yy1)
                while True:
                    if yy1 <= 3:
                        t.at(21, 1, 79).p(f"A4({wnum(yy1)})={wnum(a4[yy1])}  ")
                        v = t.getal("? ", 9, leeg=a4[yy1])
                    else:
                        t.at(21, 1, 79).p(f"A5({wnum(yy1 - 3)})={wnum(a5[yy1 - 3])}  ")
                        v = t.getal("? ", 5, leeg=a5[yy1 - 3])
                    if isinstance(v, (int, float)):
                        break
                if yy1 <= 3:
                    a4[yy1] = v
                else:
                    a5[yy1 - 3] = v
            w[i5 - 1] = pack(a4[1:4], 7, True)
            w[10 + i5 - 1] = pack(a5[1:6], 4)
            schrijf_da("D18", begin + i4, w, f"KLIWIJS1 AGENCE {yy}")
        self.agence_lijst(begin)

    def agence_lijst(self, begin):
        """UITPRINTEN AGENCE FILE (13830): alles naar PDF."""
        t = self.t
        t.cls()
        t.at(2, 10).p("UITPRINTEN VAN AGENCE LIJST")
        keuze = kies_uitvoer(t, 4, 10)
        if keuze == 0:
            return
        img = " ## ! ##### ! ############################## !-#,###,### !-#,###,### ! #### !"
        rap = Rapport("agence")
        rap.p("LIJST AGENCES OP : " + wnum(self.d1))
        rap.p("")
        rap.p("")
        rap.p(pu(img, "NR", "KLNR", "NAAM", "OMZ VOR", "OMZ HUID", "AANT"))
        rap.p("")
        p = open_platter("D18")
        for j in range(10):
            try:
                w, _ = p.waarden(begin + j)
            except ValueError:
                break
            w = [bytes(x) for x in w[:20]]
            for i in range(1, 11):
                a4 = unpack(w[i - 1], 7, True)[:3]
                a5 = unpack(w[10 + i - 1], 4)[:5]
                if a4[0] == 0:
                    continue
                try:
                    r, _ = open_platter("D19").waarden(int(a4[0]) + 10000)
                    k, naam = r[0], _s(r[1], 30)
                except ValueError:
                    k, naam = a4[0], " " * 30
                rap.p(pu(img, i + j * 10, k, naam, a4[1], a4[2], a5[0]))
        lever_af(t, rap, keuze)

    # ------------------------------------------------------------------ scherm
    def masker(self):
        """MASKER KLANT -NIEUW (10620)."""
        t = self.t
        c1 = self.c1
        for r, k, s in ((11, 1, "KLIENTNR  :"), (11, 50, "CD(.XXX..):"), (12, 1, "NAAM      :"), (12, 50, "BTW NR.   :"),
                        (13, 1, "STRAAT    :"), (13, 36, "N:"), (13, 43, "B:"), (13, 50, "TEL NR.   :"),
                        (14, 1, "POSTNR ST :"), (14, 50, "GSM NR.   :")):
            t.at(r, k).p(s)
        if c1 != 1:
            t.at(15, 1).p("ADRES OPST:")
        t.at(15, 50).p("FAX NR.   :")
        t.at(16, 1).p("E-MAIL    :")
        t.at(16, 50).p("FACT. CD. :")
        t.at(17, 1).p("SALDO     :")
        t.at(17, 50).p("DOM REK NR:")
        t.at(18, 1).p("ATTESTDAT.:")
        if c1 != 7:
            t.at(18, 25).p("KORT CD      :" if c1 != 4 else "AGENCE       :")
        t.at(18, 50).p("KL. E&W   :")
        if c1 == 7:
            t.at(19, 1).p("BEWOONDAT.:")
            t.at(19, 25).p("DAT Llst AANR:")
            t.at(19, 50).p("TOT MND HR:")
            t.at(20, 1).p("AANT(99=EINDE):")
            t.at(20, 40).p("HANDELSWAARDE:")
            t.at(21, 1).p("CODE TOEST    :")
            t.at(21, 40).p("BTW CODE     :")
        if c1 == 4:
            t.at(19, 1).p("ONDERH DAT:")
            t.at(19, 25).p("ALL IN (J=1) :")
            t.at(19, 50).p("VAST RECHT:")
            t.at(20, 1).p("CD TOEST NR:")
            t.at(20, 17).p("IN GEH:")
            t.at(20, 35).p("Snr:")
            t.at(20, 56).p("Type:")
            for k, s in ((1, "BJ    :"), (15, "Verm(kW):"), (32, "CD GAS:"), (50, "CD T/O:"), (65, "FCT JR:")):
                t.at(21, k).p(s)

    def btw_tekst(self):
        """S0$ / S01$ (10980, 6542)."""
        self.s0s = self.s01s = " "
        if self.s1 != 0:
            self.s01s = "BE" + cnv(self.s01, "#,###,###,###")
            self.s0s = "BE" + cnv(self.s01, "##########")
        return self.s01s

    def toon(self):
        """DISPLAY KLANT DATA - NIEUW (10940)."""
        t = self.t
        c1 = self.c1
        t.at(11, 12).p(wnum(self.k5))
        t.at(11, 61).p(wnum(self.c))
        t.at(12, 13).p(self.n1.rstrip())
        if c1 == 1:
            t.at(12, 62, 15).p(self.N[4][:15])
        else:
            t.at(12, 62, 15).p(self.btw_tekst())
        t.at(13, 13).p(self.n2[:22].rstrip())
        t.at(13, 38).p(self.n2[22:26].rstrip())
        t.at(13, 45).p(self.n2[26:30].rstrip())
        t.at(13, 62).p(telnr(self.s2))
        t.at(14, 13).p(self.n3.rstrip())
        t.at(14, 62).p(telnr(self.s12))
        if c1 != 1:
            t.at(15, 13).p(self.n4.rstrip())
        t.at(15, 62).p(telnr(self.T1[2]))
        t.at(16, 13).p(self.em0.rstrip())
        t.at(16, 61).p(wnum(self.C[3]))
        t.kleur("groen")
        t.at(17, 12).p(wnum(self.s6) + " " + self.e_s)
        t.kleur()
        t.at(17, 62).p(self.t3s.rstrip())
        t.at(18, 13).p(dtekst(self.P[10]))
        if c1 != 7:
            t.at(18, 39).p(wnum(self.C[4] if c1 != 4 else self.C[5]))
        t.at(18, 61).p(wnum(self.c8))
        if c1 == 7:
            t.at(19, 13).p(dtekst(self.P[5]))
            t.at(19, 40).p(dtekst(self.P[8]))
            t.at(19, 61).p(wnum(self.C[4]))
            self.toon_huur(1)
        elif c1 == 4:
            t.at(19, 13).p(dtekst(self.P[8]))
            t.at(19, 39).p(wnum(self.C[4] // 10))
            t.at(19, 61).p(wnum(self.C[4] % 10))
            self.toon_toestel(1)

    def toon_toestel(self, j):
        t = self.t
        t.at(20, 13).p(wnum(j))
        t.at(20, 24, 10).p(wnum(self.Tt[j]))
        t.at(20, 40, 16).p(_s(self.n02[j], 15))
        t.at(20, 62, 16).p(self.n012[j])
        cdg0 = self.S0[j][2] // 100 % 10
        cdot = self.S0[j][2] // 1000 % 10
        t.at(21, 8, 5).p(wnum(self.S011[j][1]))
        t.at(21, 24, 5).p(wnum(self.S011[j][2] / 10))
        t.at(21, 39).p(wnum(cdg0))
        t.at(21, 57).p(wnum(cdot))
        t.at(21, 72, 5).p(wnum(self.S0111[j]))
        return cdg0, cdot

    def huur_deco(self, j):
        """DECODEREN TOESTEL GEG HUUR (11300)."""
        x, y = self.Tt[j * 2 - 1], self.Tt[j * 2]
        t1 = wi(x)
        t2 = round(wmod(x, 1) * 10 ** 5)
        t3 = wi(y)
        t4 = round(y * 10 ** 5) % 10
        if self.e3 == 1:
            t2 = t2 / 100
        elif E1 == 1:
            t2 = round(t2 / E0, 2)
        return t1, t2, t3, t4

    def toon_huur(self, j):
        t = self.t
        t1, t2, t3, t4 = self.huur_deco(j)
        self.t03 = t3
        t.at(20, 24).box(1, 15)
        t.at(20, 25, 14).p("TOESTEL NR" + wnum(j))
        t.at(20, 16, 2).p(wnum(t1))
        t.at(21, 16, 2).p(wnum(t3))
        t.at(20, 54, 10).p(wnum(t2) + " " + self.e_s)
        t.at(21, 54, 10).p(wnum(t4))
        return t1, t2, t3, t4

    def geel_box(self, regels):
        """Hulpkader bovenaan (AT(0,0,800);BOX(10,78)) in het geel."""
        t = self.t
        t.wis_rijen(0, 9)
        t.at(0, 0).box(10, 78)
        t.kleur("geel")
        for r, k, s in regels:
            t.at(r, k).p(s)
        t.kleur()

    def help_klientcodes(self):
        if self.c1 == 4:
            self.geel_box(((0, 3, "KLANTCD bij ABONNEE"), (2, 3, "Fact.Mnd   -(0.XX000000)"),
                           (3, 3, "Onderh.Mnd -(0.00XX0000)"), (4, 3, "Cd Wijk    -(0.0000XX00)"),
                           (5, 3, "Cd NT Thuis-(0.000000X0)"), (6, 3, "Cd Woning  -(0.0000000X)")))
            return
        self.geel_box(((0, 3, "-BEROEP-(0.0X000000)"), (0, 43, "-ARTIKELS-(0.00XXXXXX)"), (1, 3, "1 = partikulier"),
                       (1, 43, "1 = bruin materiaal"), (2, 3, "2 = particulier VIP"), (2, 43, "2 = solo materiaal"),
                       (3, 3, "3 = electricien"), (3, 43, "3 = klein materiaal"), (4, 3, "4 = keukenhandel"),
                       (4, 43, "4 = inbouwmateriaal"), (5, 3, "5 = industrie"), (5, 43, "5 = industr+install mat"),
                       (6, 3, "6 = installateur CV"), (6, 43, "6 = verwarming + WV"), (7, 3, "7 = loodgieter"),
                       (7, 43, "7 = gastoestellen"), (8, 3, "BNI klant(SAM)"), (8, 43, "8 = Reserve"),
                       (9, 3, "9 = architect"), (9, 43, "9 = onderdelen gas")))

    def help_betaalcodes(self):
        t = self.t
        t.wis_rijen(0, 10)
        t.at(0, 0).box(10, 78)
        t.kleur("geel")
        for ln1 in range(1, 11):
            ln0 = ln1 - 1
            t.at(ln0, 1).p(wnum(ln0) + " = " + C3S[ln1 - 1])
            t.at(ln0, 41)
            if ln0 + 10 not in (14, 15):
                t.p(wnum(ln0 + 10) + " = ")
            t.at(ln0, 46).p(C3S[ln1 + 9])
        t.kleur()

    def help_vast_recht(self):
        self.geel_box(((0, 3, "VAST RECHT CODES"), (1, 3, "0 = OUD CONTRACT"), (2, 3, "1 = NIEUW CONTRACT"),
                       (3, 3, "3 = ALTIJD ADM. KOST")))

    def help_extra_toestel(self):
        self.geel_box(((0, 3, "EXTRA INFO TOESTELLEN"), (1, 3, "BJ (bouwjaar) --> JJJJ"),
                       (2, 3, "Verm (vermogen in kW) --> XX.X"), (1, 40, "CD'S VLOEIBAAR GAS"), (3, 40, "1 = G1"),
                       (4, 40, "2 = G2"), (5, 40, "3 = G3"), (1, 60, "CD's T/O"), (3, 60, "1 = OPEN TOESTEL"),
                       (4, 60, "2 = GESLOTEN TOEST."), (4, 3, "FCT JR"), (5, 5, "0    --> steeds factureren"),
                       (6, 5, "JJJJ --> vanaf dit jaar factureren")))

    def huur_codes(self, r):
        """TOESTELCODES HUURDERS (12790): geeft de nieuwe R."""
        t = self.t
        t.kleur("geel")
        t.at(0, 0, 79).box(1, 78)
        t.at(0, 10).p("TOESTEL CODES (VOLGENDE  --> PAGE  DOWN)")
        r1 = 0
        while True:
            r1 += 1
            t.at(r1, 1, 79)
            if r <= 40:
                t.p(pu("##=########################### ###.## ", r, self.hs[r], self.hw[r]))
                t.at(r1, 40)
                if r + 9 <= 40:
                    t.p(pu("##=########################### ###.## ", r + 9, self.hs[r + 9], self.hw[r + 9]))
            r += 1
            if r1 % 9 == 0:
                break
        t.kleur()
        return r

    def abo_codes(self, r):
        """TOESTELCODES ABONNEES (12900): geeft de nieuwe R."""
        t = self.t
        t.kleur("geel")
        t.at(0, 0, 79).box(1, 78)
        t.at(0, 10).p("TOESTEL CODES  : AA.MMSSP      (VOLGENDE  --> PAGE  DOWN)")
        r1 = 0
        while True:
            r1 += 1
            r2 = (r - 1) % 9 + 1
            t.at(r1, 1, 79)
            if r <= 99:
                t.p(pu("##=#########", r, self.tp1[r]))
                if r + 9 <= 99:
                    t.p(pu("##=#########", r + 9, self.tp1[r + 9]))
                    t.p("!")
                    if r <= 49:
                        t.p(pu(" ##=################", r, self.tp2[r]))
                        if r + 9 <= 49:
                            t.p(pu(" ##=################", r + 9, self.tp2[r + 9]))
            t.at(r1, 68).p(pu(" #=######", r2, self.tp3[r2]))
            r += 1
            if r1 % 9 == 0:
                break
        t.kleur()
        return r

    def patroon(self, tekst, breed=78):
        t = self.t
        t.at(4, 0, 80).at(5, 0, 80).at(6, 0, 80)
        t.at(4, 0).box(3, breed)
        t.at(5, 1).p(tekst)

    # ------------------------------------------------------------------ controles
    def controle_naam(self):
        """CONTROLE NAAM (24570): True = in orde."""
        n9 = self.n1[:15]
        i09 = i009 = 0
        while True:
            x06 = 0
            ln = wlen(n9)
            for i9 in range(1, ln + 1):
                c = n9[i9 - 1]
                if "a" <= c <= "z":
                    x06 = i9
                if i009 != 1 and "A" <= c <= "Z":
                    i009 = 1
                if x06:
                    break
            if i009 != 1:
                fout = True
                break
            if x06 == 0 or x06 > 10:
                return True
            if i09 != 1:
                n9 = zonder_spaties(n9)[:10]
                i09 = 1
                continue
            if x06 == wlen(n9):
                return True
            fout = False
            while True:
                c = n9[x06:x06 + 1]
                if "A" <= c <= "Z":
                    fout = True
                    break
                x06 += 1
                if x06 >= wlen(n9):
                    break
            if not fout:
                return True
            break
        return self.vraag_correct("IS NAAM CORRECT (JA=1/NEE=0): ")

    def vraag_correct(self, vraag):
        t = self.t
        x = t.bewaar_scherm()
        self.patroon("")
        ok = self.ja_nee(5, 1, vraag) == "1"
        t.herstel_scherm(x)
        return ok

    def controle_adres(self):
        """CONTROLE ADRES (24370)."""
        n2 = self.n2
        n9 = n2[:22]
        while True:
            x06 = next((i + 1 for i, c in enumerate(n9[:wlen(n9)]) if "A" <= c <= "Z"), 0)
            if x06 == 0:
                return True
            if x06 == 1 or n9[x06 - 2:x06] != " I" or x06 == wlen(n2):
                break
            n9 = n2[x06:wlen(n2)]
        return self.vraag_correct("IS ADRES CORRECT (JA=1/NEE=0): ")

    def controle_opst(self, n9):
        """CONTROLE OP ADRES OPSTELLING (24110): True = in orde."""
        t = self.t
        fout = False
        if not "A" <= n9[:1] <= "Z":
            fout = True
        else:
            i9 = wlen(n9)
            i09 = 2
            while i09 <= i9 and not cijfer(n9[i09 - 1]):
                i09 += 1
            if i09 > i9:
                fout = True
            else:
                i09 -= 1
                if i09 <= 2:
                    fout = True
                else:
                    for c in n9[1:i09]:
                        if not ("a" <= c <= "z" or c == " "):
                            fout = True
                            break
        if not fout:
            return True
        ok = self.ja_nee(6, 1, "IS ADRES OPSTELLING CORRECT (JA=1/NEE=0): ") == "1"
        t.at(6, 1, 80)
        return ok

    def controle_email(self, adres):
        """EMAIL ADRES NAKIJKEN (23080): True = in orde."""
        s = adres.rstrip(" ")
        ok = s.count("@") == 1
        if ok:
            p = s.index("@") + 1
            ok = s[p + 1:].count(".") == 1
        if ok:
            return True
        return self.vraag_correct("IS EMAIL ADRES CORRECT (JA=1/NEE=0): ")

    def test_btw(self):
        d6 = self.s01 % 100 != 97 - (self.s01 // 100) % 97
        t = self.t
        if d6:
            t.at(10, 30).p("BTW NR ONJUIST")
        else:
            t.at(10, 30, 20)
        return not d6

    def test_bank(self):
        """TEST BANKREKENINGNR (13110): (ok, T1(1))."""
        t = self.t
        try:
            d7, d8, d9 = int(self.t3s[:3]), int(self.t3s[4:11]), int(self.t3s[12:14])
        except ValueError:
            t.at(21, 1).p("DOM REK ONJUIST")
            return False, 0
        d5 = (d7 * 10 ** 7 + d8) % 97 or 97
        if d5 != d9:
            t.at(21, 1).p("DOM REK ONJUIST")
            return False, 0
        t.at(21, 1, 20)
        return True, d7 * 10 ** 9 + d8 * 100 + d9

    # ------------------------------------------------------------------ ingave (5120)
    def num(self, r, k, w, n, y6, cur=None):
        """PRINT AT(r,k,w);N;AT(r,k+1) + ingave."""
        self.t.at(r, k, w).p(wnum(n))
        return self.ingave(r, k + 1 if cur is None else cur, y6, n=n)

    def ingeven(self):
        """DISPL & INGEVEN KLANTEN (5120)."""
        t = self.t
        t.cls()
        self.masker()
        self.toon()
        if self.w in (3, 4):
            return
        self.i07 = self.i08 = 0
        lbl = "5230"
        while True:
            # ---------------------------------------------------- klantcode
            if lbl == "5230":
                self.help_klientcodes()
                lbl = "5260"
            if lbl == "5260":
                c01 = self.c
                t.at(11, 61, 10).p(wnum(self.c))
                n1, n = self.ingave(11, 62, 9, n=self.c)
                if n1 == -20 or n1 in VORIG:
                    lbl = "9700"
                    continue
                if n1 in VOLGEND:
                    lbl = "5560"
                    continue
                if n1 < 0 or n >= 1:
                    continue
                self.c = c = n
                if self.w == 1 and c == 0:
                    return
                if c == 0:
                    lbl = "9510" if self.c1 == 4 else "9700"
                    continue
                if self.c1 == 4:
                    cd = round(c * 10 ** 8)
                    if cd // 10 ** 6 > 12 or cd // 10 ** 4 % 100 > 12 or cd // 10 % 10 in (0, 6, 7, 8):
                        continue
                    self.c2 = 1 if cd % 10 == 6 else 0
                    self.v01 = 0
                    self.c0 = 4
                    if self.P[5] // 100 == 0:
                        self.P[5] = (cd // 10 ** 6) * 10 ** 4 + self.d1 % 100 * 100 + self.P[5] % 100
                else:
                    self.c0 = 4 if self.k5 < 4499 else wi(c * 10)
                    self.v01 = wi(c * 100) % 10
                    if not (self.w == 2 and c01 == c):
                        if self.c0 == 6:
                            self.n4 = (self.n4[:7] + "  VIP PERS " + self.n4[18:])[:30]
                        if self.c0 == 9:
                            self.n4 = (self.n4[:7] + "  PERS :" + self.n4[15:])[:30]
                lbl = "5560"
                continue
            # ---------------------------------------------------- naam
            if lbl == "5560":
                n1, i = self.ingave(12, 13, 30, True, self.n1)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "5230"
                elif n1 in VOLGEND:
                    lbl = "5670"
                elif n1 < 0:
                    continue
                else:
                    self.n1 = _s(i, 30)
                    t.at(12, 13, 30).p(self.n1)
                    lbl = "5670" if self.controle_naam() else "5560"
                continue
            # ---------------------------------------------------- straat, nr, bus
            if lbl == "5670":
                i0 = self.n2[:22]
                n1, i = self.ingave(13, 13, 22, True, i0)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "5560"
                elif n1 in VOLGEND:
                    lbl = "5740"
                elif n1 < 0:
                    continue
                else:
                    if _s(i, 22) != i0:
                        self.i07 = 1
                    self.n2 = _s(i, 22) + self.n2[22:30]
                    t.at(13, 13, 22).p(self.n2[:22])
                    lbl = "5740"
                    if self.c1 != 1 and self.i07 != 0 and not self.controle_adres():
                        lbl = "5670"
                continue
            if lbl == "5740":
                i0 = self.n2[22:26]
                n1, i = self.ingave(13, 38, 4, True, i0)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "5670"
                elif n1 in VOLGEND:
                    lbl = "5800"
                elif n1 < 0:
                    continue
                else:
                    if _s(i, 4) != i0:
                        self.i07 = 1
                    self.n2 = self.n2[:22] + _s(i, 4) + self.n2[26:30]
                    t.at(13, 38, 4).p(self.n2[22:26])
                    lbl = "5800"
                continue
            if lbl == "5800":
                i0 = self.n2[26:30]
                n1, i = self.ingave(13, 45, 4, True, i0)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "5740"
                elif n1 in VOLGEND:
                    lbl = "5880"
                elif n1 < 0:
                    continue
                else:
                    if _s(i, 4) != i0:
                        self.i07 = 1
                    self.n2 = self.n2[:26] + _s(i, 4)
                    t.at(13, 45, 4).p(self.n2[26:30])
                    lbl = "5880"
                continue
            # ---------------------------------------------------- postnr + gemeente
            if lbl == "5880":
                i0 = self.n3
                x = t.bewaar_scherm()
                n1, i = self.ingave(14, 13, 30, True, i0, y29=True)
                t.herstel_scherm(x)
                t.at(14, 13, 30).p(_s(i, 30))
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "5800"
                elif n1 in VOLGEND:
                    lbl = "6000"
                elif n1 < 0:
                    continue
                else:
                    if _s(i, 30) != i0:
                        self.i07 = 1
                    self.n3 = _s(i, 30)
                    lbl = "6000"
                continue
            if lbl == "6000":
                self.i07 = 0  # (de controle op het adres via Google wordt niet nagebootst)
                lbl = "6250" if self.c0 == 1 else "6060"
                continue
            # ---------------------------------------------------- adres opstelling / VIP-nr
            if lbl == "6060":
                x = t.bewaar_scherm()
                self.patroon("INGAVE PATROON ADRES OPSTELLING: Straat nr GEMEENTE")
                i0 = self.n4
                while True:  # 6090
                    n1, i = self.ingave(15, 13, 30, True, i0)
                    if n1 == -20:
                        break
                    if n1 in VORIG or n1 in VOLGEND:
                        break
                    if n1 < 0:
                        continue
                    i = _s(i, 30)
                    if not (i[:1] == "." or i[:2] == "id") and self.c1 != 1 and not self.controle_opst(i):
                        i0 = i
                        continue
                    if i != i0:
                        self.i08 = 1
                    self.n4 = i
                    break
                if n1 == -20:
                    lbl = "9700"
                    continue
                t.herstel_scherm(x)
                if n1 in VORIG:
                    lbl = "5880"
                    continue
                t.at(15, 13, 30).p(self.n4)
                if self.k5 < 4499:
                    self.extra_opstelling()
                lbl = "6250"
                continue
            # ---------------------------------------------------- e-mail
            if lbl == "6250":
                n1, i = self.ingave(16, 13, 37, True, self.em0)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "5880" if (self.c0 == 1 and self.K > 4500) else "6060"
                elif n1 in VOLGEND:
                    lbl = "6370"
                elif n1 < 0:
                    continue
                else:
                    if i.strip() in (".", ""):
                        self.em0 = _s(i, 39)
                    else:
                        i = klein(zonder_spaties(_s(i, 39)))
                        if not self.controle_email(i):
                            continue
                        self.em0 = _s(i, 39)
                    t.at(16, 13, 37).p(self.em0[:37])
                    lbl = "6370"
                continue
            if lbl == "6370":
                lbl = "6410" if self.c0 == 1 else "6480"
                continue
            # ---------------------------------------------------- btw-nr
            if lbl == "6410":
                n1, i = self.ingave(12, 62, 14, True, self.n4[:20])
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "6250"
                elif n1 in VOLGEND:
                    lbl = "6590"
                elif n1 < 0:
                    continue
                else:
                    self.n4 = _s(i, 20) + self.n4[20:30]
                    lbl = "6590"
                continue
            if lbl == "6480":
                x = t.bewaar_scherm()
                self.patroon("INGAVE PATROON BTWNR.: BEXXXXXXXXXX OF 0")
                while True:  # 6484
                    t.at(12, 62, 15).p(self.s0s)
                    n1, i = self.ingave(12, 62, 12, True, self.s0s)
                    if n1 == -20:
                        break
                    if n1 in VORIG or n1 in VOLGEND:
                        break
                    if n1 < 0:
                        continue
                    i = i.rstrip(" ")
                    if i == self.s0s.rstrip(" "):
                        break
                    if i in ("", "0"):
                        self.s1 = 0
                        self.s01 = 0
                        break
                    if i[:2] != "BE" or len(i) != 12 or i[2] not in "01":
                        continue
                    c06 = int(i[2])
                    try:
                        s1 = int(i[3:12])
                    except ValueError:
                        s1 = 0
                    self.s1 = s1
                    if s1 == 0:
                        break
                    self.s01 = c06 * 10 ** 9 + s1
                    if not self.test_btw():
                        continue
                    break
                if n1 == -20:
                    lbl = "9700"
                    continue
                t.herstel_scherm(x)
                if self.c0 == 1 and self.K > 4500:
                    t.at(12, 62, 15).p(self.N[4][:15])
                else:
                    t.at(12, 62, 15).p(self.btw_tekst())
                lbl = "6250" if n1 in VORIG else "6590"
                continue
            # ---------------------------------------------------- tel, gsm, fax
            if lbl in ("6590", "6680", "6770"):
                r, oud = {"6590": (13, self.s2), "6680": (14, self.s12), "6770": (15, self.T1[2])}[lbl]
                n1, n = self.num(r, 61, 15, oud, 9 if lbl != "6680" else 10)
                if n1 == -20:
                    lbl = "9700"
                    continue
                if n1 < 0 and n1 not in VORIG + VOLGEND:
                    continue
                if n1 == 0:
                    if n > 999999999:
                        continue
                    if lbl == "6590":
                        self.s2 = n
                    elif lbl == "6680":
                        self.s12 = n
                    else:
                        self.T1[2] = n
                waarde = {"6590": self.s2, "6680": self.s12, "6770": self.T1[2]}[lbl]
                t.at(r, 61, 15).at(r, 62).p(telnr(waarde))
                vorige = {"6590": "6370", "6680": "6590", "6770": "6680"}[lbl]
                volgende = {"6590": "6680", "6680": "6770", "6770": "6860"}[lbl]
                lbl = vorige if n1 in VORIG else volgende
                continue
            # ---------------------------------------------------- facturatiecode
            if lbl == "6860":
                self.help_betaalcodes()
                lbl = "6870"
            if lbl == "6870":
                t.at(16, 61).p(wnum(self.C[3]))
                n1, n = self.ingave(16, 62, 2, n=self.C[3])
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "6770"
                elif n1 in VOLGEND:
                    lbl = "6950"
                elif n1 < 0:
                    continue
                else:
                    if n < 0 or n > 53 or n in (2, 4, 14, 15) or n != int(n):
                        continue
                    if n >= 20:
                        if self.c0 == 4:
                            continue
                        z1 = n // 10 - 1
                        z = n - z1 * 10 + 1
                        if z < 12 or z > 14:
                            continue
                    self.C[3] = int(n)
                    lbl = "6950"
                continue
            # ---------------------------------------------------- domiciliëring
            if lbl == "6950":
                t2s = self.t3s
                n1, i = self.ingave(17, 62, 14, True, self.t3s)
                if n1 == -20:
                    lbl = "9700"
                    continue
                if n1 in VORIG:
                    lbl = "6860"
                    continue
                if n1 in VOLGEND:
                    lbl = "7060"
                    continue
                if n1 < 0:
                    continue
                self.t3s = _s(i, 14)
                if self.t3s != t2s:
                    if self.t3s.strip() in ("000,0000000,00", ""):
                        self.T1[1] = 0
                    else:
                        ok, v = self.test_bank()
                        if not ok:
                            continue
                        self.T1[1] = v
                lbl = "7060"
                continue
            if lbl == "7060":
                t.at(22, 0, 80).at(23, 0, 80)
                if (self.C[3] != 1 and self.T1[1] == 0) or (self.C[3] == 1 and self.T1[1] != 0):
                    lbl = "7150"
                else:
                    t.at(22, 10).p("FACTUURCODE VERKEERD ")
                    lbl = "6870"
                continue
            # ---------------------------------------------------- attestdatum
            if lbl == "7150":
                n1, n = self.datum_veld(18, 12, 9, 13, 6, self.P[10], 10, nul=True)
                if n1 == -20:
                    lbl = "9700"
                elif n1 < 0 and n1 not in VORIG + VOLGEND:
                    continue
                else:
                    lbl = "6950" if n1 in VORIG else "7240"
                continue
            if lbl == "7240":
                lbl = "7410" if self.c0 == 7 else ("7290" if self.c0 != 4 else "7360")
                continue
            if lbl == "7290":  # korting
                n1, n = self.num(18, 39, 5, self.C[4], 2)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "7150"
                elif n1 in VOLGEND:
                    lbl = "7410"
                elif n1 < 0:
                    continue
                else:
                    self.C[4] = int(n)
                    lbl = "7410"
                continue
            if lbl == "7360":  # agence
                if self.c2 == 0:
                    lbl = "7410"
                    continue
                n1, n = self.num(18, 39, 5, self.C[5], 2)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "7150"
                elif n1 in VOLGEND:
                    lbl = "7410"
                elif n1 < 0:
                    continue
                else:
                    self.C[5] = int(n)
                    lbl = "7410"
                continue
            # ---------------------------------------------------- echt & waar
            if lbl == "7410":
                n1, n = self.num(18, 61, 5, self.c8, 6)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "7150" if self.c0 == 7 else ("7290" if self.c0 != 4 else ("7360" if self.c2 == 1 else "7150"))
                elif n1 in VOLGEND:
                    lbl = "7480"
                elif n1 < 0:
                    continue
                else:
                    if n not in (0, 1):
                        continue
                    self.c8 = int(n)
                    lbl = "7480"
                continue
            if lbl == "7480":
                lbl = "8060" if self.c0 == 4 else ("7520" if self.c0 == 7 else "9700")
                continue
            # ---------------------------------------------------- huurders
            if lbl == "7520":
                lbl = "7670" if (self.w == 2 and self.P[5] != 0) else "7560"
                continue
            if lbl == "7560":
                n1, n = self.datum_veld(19, 12, 10, 13, 9, self.P[5], 5)
                if n1 == -20:
                    lbl = "9700"
                elif n1 < 0 and n1 not in VORIG + VOLGEND:
                    continue
                else:
                    lbl = "7410" if n1 in VORIG else "7670"
                continue
            if lbl == "7670":
                n1, n = self.num(19, 61, 5, self.C[4], 2)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "7410" if (self.w == 2 or self.c0 != 7) else "7560"
                elif n1 in VOLGEND:
                    lbl = "7740"
                elif n1 < 0:
                    continue
                else:
                    self.C[4] = int(n)
                    lbl = "7740"
                continue
            if lbl == "7740":
                lbl = self.huur_toestellen()
                continue
            # ---------------------------------------------------- abonnees
            if lbl == "8060":
                n1, n = self.datum_veld(19, 12, 10, 13, 9, self.P[8], 8, nul=False)
                if n1 == -20:
                    lbl = "9700"
                elif n1 < 0 and n1 not in VORIG + VOLGEND:
                    continue
                else:
                    lbl = "7410" if n1 in VORIG else "8170"
                continue
            if lbl == "8170":
                c5 = self.C[4] // 10
                n1, n = self.num(19, 39, 5, c5, 2)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "8060"
                elif n1 in VOLGEND:
                    lbl = "8240"
                elif n1 < 0:
                    continue
                else:
                    if n not in (0, 1):
                        continue
                    self.C[4] = int(n) * 10 + self.C[4] % 10
                    lbl = "8240"
                continue
            if lbl == "8240":
                self.help_vast_recht()
                lbl = "8250"
            if lbl == "8250":
                h4 = 1 if self.w == 1 else self.C[4] % 10
                n1, n = self.num(19, 61, 5, h4, 2)
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "8170"
                elif n1 in VOLGEND:
                    lbl = "8320"
                elif n1 < 0:
                    continue
                else:
                    if n not in (0, 1, 2, 3):
                        continue
                    self.C[4] = self.C[4] // 10 * 10 + int(n)
                    lbl = "8320"
                continue
            if lbl == "8320":
                lbl = self.abo_toestellen()
                continue
            # ---------------------------------------------------- opzegdatum abonnee
            if lbl == "9510":
                try:
                    d09 = int(self.n4[23:29])
                except ValueError:
                    d09 = 0
                t.at(10, 50).p("OPZEGDATUM:")
                while True:
                    t.at(10, 61).p(wnum(d09))
                    n1, n = self.ingave(10, 62, 6, n=d09)
                    if n1 == -20 or n1 in VORIG + VOLGEND:
                        break
                    if n1 < 0:
                        continue
                    if not datum_ok(int(n)):
                        continue
                    d09 = int(n)
                    self.n4 = self.n4[:23] + cnv(d09, "######") + self.n4[29:]
                    break
                if n1 == -20:
                    lbl = "9700"
                elif n1 in VORIG:
                    lbl = "5260"
                else:
                    self.T2[3] = self.t7
                    lbl = "9700"
                continue
            # ---------------------------------------------------- einde ingaves
            if lbl == "9700":
                if self.w == 1 and self.n1.rstrip(" ") == "z":
                    self.c = 0
                if self.c == 0:
                    self.n7 = self.n6
                else:
                    self.n7 = (self.n3[:4] + self.n2[:22] + self.n2[22:26] + self.n2[26:30])[:30].ljust(30)
                self.K = round(self.k5 + self.c, 9)
                self.C[8] = 2
                return

    def datum_veld(self, r, k, w, cur, y6, oud, p_idx, nul=True):
        """Datumveld (attest 7150, startdatum huur 7560, onderhoud 8060): P(p_idx)."""
        t = self.t
        while True:
            t.at(r, k, w).p(wnum(oud))
            n1, n = self.ingave(r, cur, y6, n=oud)
            if n1 == 0:
                d09 = int(n)
                if d09 != self.P[p_idx]:
                    if d09 == 0 and nul:
                        self.P[p_idx] = 0
                    elif datum_ok(d09):
                        self.P[p_idx] = d09
                    else:
                        continue
            if n1 == -20 or (n1 < 0 and n1 not in VORIG + VOLGEND):
                return n1, n
            t.at(r, cur).p(dtekst(self.P[p_idx]))
            return n1, n

    def extra_opstelling(self):
        """EXTRA INGAVES ADRES OPSTELLING/SLEUTELADRES (9880), enkel bij abonnees."""
        t = self.t
        n4 = self.n4
        if self.w == 1 or (self.N[4][:2] == "id" and n4[:2] != "id"):
            plm = wlen(n4)
            pl1 = 1
            while pl1 <= plm and not cijfer(n4[pl1 - 1]):
                pl1 += 1
            if pl1 <= plm:
                self.n014[1] = _s(n4[:pl1 - 1], 22) + self.n014[1][22:30]
                rest = n4[pl1:wlen(n4)]
                g = rest.find(" ") + 1
                pl2 = g if g else wlen(n4) - pl1
                self.n014[1] = self.n014[1][:22] + _s(n4[pl1 - 1:pl1 - 1 + pl2], 4) + self.n014[1][26:30]
                self.n014[2] = _s(n4[pl1 + pl2:wlen(n4)], 30)
        x = t.bewaar_scherm()
        t.kleur("cyaan")
        t.at(3, 10).box(6, 55)
        for r in range(3, 9):
            t.at(r, 10, 55)
        t.at(3, 11).p("ADRES OPSTELLING")
        t.at(4, 11).p("STRAAT : ")
        t.at(4, 45).p("NR: ")
        t.at(4, 55).p("BUS: ")
        t.at(5, 11).p("POSTNR + GEMEENTE : ")
        t.at(7, 11).p("SLEUTEL ADRES")
        t.at(8, 11).p("STRAAT + NR       : ")
        t.kleur()
        n14 = self.n014
        t.at(4, 20).p(n14[1][:20])
        t.at(4, 49).p(n14[1][22:26])
        t.at(4, 60).p(n14[1][26:30])
        t.at(5, 31).p(n14[2])
        t.at(8, 31).p(n14[3])
        lbl = "10110"
        while lbl != "10400":
            if lbl == "10110":
                n1, i = self.ingave(4, 20, 22, True, n14[1][:22])
                if n1 == -20 or n1 in VORIG:
                    lbl = "10400"
                elif n1 in VOLGEND:
                    lbl = "10140"
                elif n1 == 0:
                    n14[1] = _s(i, 22) + n14[1][22:30]
                    lbl = "10140"
            elif lbl == "10140":
                n1, i = self.ingave(4, 49, 4, True, n14[1][22:26])
                if n1 == -20:
                    lbl = "10400"
                elif n1 in VORIG:
                    lbl = "10110"
                elif n1 in VOLGEND:
                    lbl = "10170"
                elif n1 == 0:
                    n14[1] = n14[1][:22] + _s(i, 4) + n14[1][26:30]
                    lbl = "10170"
            elif lbl == "10170":
                n1, i = self.ingave(4, 60, 4, True, n14[1][26:30])
                if n1 == -20:
                    lbl = "10400"
                elif n1 in VORIG:
                    lbl = "10140"
                elif n1 in VOLGEND:
                    lbl = "10230"
                elif n1 == 0:
                    n14[1] = n14[1][:26] + _s(i, 4)
                    lbl = "10230"
            elif lbl == "10230":
                n1, i = self.ingave(5, 31, 30, True, n14[2], y29=True)
                if n1 == -20:
                    lbl = "10400"
                elif n1 in VORIG:
                    lbl = "10170"
                elif n1 in VOLGEND:
                    lbl = "10340"
                elif n1 == 0:
                    n14[2] = _s(i, 30)
                    t.at(5, 31, 30).p(n14[2])
                    lbl = "10340"
            elif lbl == "10340":
                n1, i = self.ingave(8, 31, 30, True, n14[3])
                if n1 == -20 or n1 in VOLGEND:
                    lbl = "10400"
                elif n1 in VORIG:
                    lbl = "10230"
                elif n1 == 0:
                    n14[3] = _s(i, 30)
                    lbl = "10400"
        t.herstel_scherm(x)

    def huur_toestellen(self):
        """Ingeven toestel info huurders (7720-8000): geeft het volgende label."""
        t = self.t
        j, r = 1, 1
        if self.c0 == 7:
            r = self.huur_codes(r)
        lbl = "7750"
        while True:
            if lbl == "7750":
                t1, t2, t3, t4 = self.toon_huur(j)
                lbl = "7760"
            if lbl == "7760":
                t.at(20, 16, 5).p(wnum(t1))
                n1, n = self.ingave(20, 17, 2, n=t1)
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    j -= 1
                    if j <= 0:
                        return "7670"
                    lbl = "7750"
                    continue
                if n1 in VOLGEND:
                    lbl = "7800"
                    continue
                if n1 < 0:
                    continue
                t1 = int(n)
                if t1 == 99:
                    return "9700"
                lbl = "7800"
            if lbl == "7800":
                t.at(21, 16, 10).p(wnum(t3))
                n1, n = self.ingave(21, 17, 2, n=t3)
                if n1 == -20:
                    return "9700"
                if n1 == -17:
                    r = max(1, r - 27)
                    r = self.huur_codes(r)
                    continue
                if n1 == -16:
                    r += 9
                    if r > 40:
                        r = 1
                    r = self.huur_codes(r)
                    continue
                if n1 == -19:
                    lbl = "7760"
                    continue
                if n1 == -18:
                    lbl = "7870"
                elif n1 < 0:
                    continue
                else:
                    t3 = int(n)
                    lbl = "7870"
            if lbl == "7870":
                if t3 != 0 and t3 < 40 and t3 != self.t03:
                    t2 = self.hw[t3]
                t.at(20, 54, 10).p(wnum(t2))
                lbl = "7920"
            if lbl == "7920":
                self.t03 = t3
                t.at(21, 54, 10).p(wnum(t4))
                n1, n = self.ingave(21, 55, 2, n=t4)
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    lbl = "7800"
                    continue
                if n1 < 0 and n1 not in VOLGEND:
                    continue
                if n1 == 0:
                    t4 = int(n)
                if self.e3 == 0 and E1 == 1:
                    t2 = round(t2 * E0)
                if self.e3 == 1:
                    t2 = t2 * 100
                self.Tt[j * 2 - 1] = t1 + round(t2) / 10 ** 5
                self.Tt[j * 2] = t3 + t4 / 10 ** 5
                j += 1
                if j > 4:
                    return "9700"
                lbl = "7750"

    def abo_toestellen(self):
        """Toestellen abonnees (8300-9490): geeft het volgende label."""
        t = self.t
        j, r = 1, 1
        self.t6 = 0
        self.t7 = 0
        at0 = 0
        if self.w == 2:
            at0 = sum(1 for x in self.Tt[1:9] if x != 0)
        lbl = "8430"
        while True:
            if lbl == "8430":
                r = self.abo_codes(r)
                lbl = "8440"
            if lbl == "8440":
                cdg0, cdot = self.toon_toestel(j)
                n1, n = self.ingave(20, 25, 8, n=self.Tt[j])
                if n1 == -20:
                    return "9700"
                if n1 == -17:
                    r = max(1, r - 27)
                    lbl = "8430"
                    continue
                if n1 == -16:
                    r += 9
                    if r > 99:
                        r = 1
                    lbl = "8430"
                    continue
                if n1 == -19:
                    j -= 1
                    if j <= 0:
                        return "8250"
                    continue
                if n1 == -18:
                    lbl = "8550"
                elif n1 < 0:
                    continue
                else:
                    if n != 0:
                        if n > 99.99999 or wmod(n, 1) == 0 or n < 0:
                            continue
                        if wi(wmod(n * 100, 1) * 100) == 0:
                            continue
                    self.Tt[j] = n
                    if n == 0:
                        lbl = "9170"
                    else:
                        lbl = "8550"
            if lbl == "8550":
                t5 = wi(wmod(self.Tt[j] * 100, 1) * 100)
                if t5 > 50:
                    t5 -= 50
                if (t5 == 3 or t5 > 36) and t5 < 43:
                    self.t7 = 2 if self.t6 == 1 else 1
                else:
                    self.t6 = 1
                    if self.t7 == 1:
                        self.t7 = 2
                lbl = "8650" if wi(self.Tt[j]) == 1 else "9480"
            if lbl == "8650":  # serienr
                n1, i = self.ingave(20, 40, 15, True, _s(self.n02[j], 15))
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    lbl = "8430"
                    continue
                if n1 == 0:
                    self.n02[j] = _b(i, 15) + bytes(self.n02[j])[15:17]
                elif n1 not in VOLGEND:
                    continue
                lbl = "8710"
            if lbl == "8710":  # typenr
                n1, i = self.ingave(20, 62, 15, True, self.n012[j])
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    lbl = "8650"
                    continue
                if n1 == 0:
                    self.n012[j] = _s(i, 15)
                elif n1 not in VOLGEND:
                    continue
                self.help_extra_toestel()
                lbl = "8780"
            if lbl == "8780":  # bouwjaar
                bj = self.S011[j][1]
                n1, n = self.num(21, 8, 5, bj, 4, cur=9)
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    lbl = "8710"
                    continue
                if n1 == 0:
                    if n != 0 and n // 100 not in (19, 20):
                        continue
                    self.S011[j][1] = int(n)
                    t.at(21, 8, 5).p(wnum(self.S011[j][1]))
                elif n1 not in VOLGEND:
                    continue
                lbl = "8860"
            if lbl == "8860":  # vermogen
                vm = self.S011[j][2] / 10
                n1, n = self.num(21, 24, 6, vm, 5, cur=25)
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    self.help_extra_toestel()
                    lbl = "8780"
                    continue
                if n1 == 0:
                    if n >= 1000 or wmod(n * 10, 1) != 0:
                        continue
                    self.S011[j][2] = round(n * 10)
                    t.at(21, 24, 6).p(wnum(self.S011[j][2] / 10))
                elif n1 not in VOLGEND:
                    continue
                lbl = "8950"
            if lbl == "8950":  # vloeibaar gas
                cdg0 = self.S0[j][2] // 100 % 10
                t.at(21, 39).p(wnum(cdg0))
                n1, n = self.ingave(21, 40, 1, n=cdg0)
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    lbl = "8860"
                    continue
                if n1 == 0:
                    if not 0 <= n <= 3 or n != int(n):
                        continue
                    s = self.S0[j][2]
                    self.S0[j][2] = s // 1000 * 1000 + int(n) * 100 + s % 100
                elif n1 not in VOLGEND:
                    continue
                lbl = "9020"
            if lbl == "9020":  # toe/open
                cdot = self.S0[j][2] // 1000 % 10
                t.at(21, 57).p(wnum(cdot))
                n1, n = self.ingave(21, 58, 1, n=cdot)
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    lbl = "8950"
                    continue
                if n1 == 0:
                    if not 0 <= n <= 2 or n != int(n):
                        continue
                    s = self.S0[j][2]
                    self.S0[j][2] = s // 10 ** 4 * 10 ** 4 + int(n) * 1000 + s % 1000
                elif n1 not in VOLGEND:
                    continue
                lbl = "9100"
            if lbl == "9100":  # volgende facturatiejaar
                s0111 = self.S0111[j]
                n1, n = self.num(21, 72, 5, s0111, 4, cur=73)
                if n1 == -20:
                    return "9700"
                if n1 in VORIG:
                    lbl = "9020"
                    continue
                if n1 in VOLGEND:
                    j = 8
                    lbl = "9480"
                    continue
                if n1 < 0:
                    continue
                if (n < 2000 or n > 2099) and n != 0:
                    continue
                self.S0111[j] = int(n)
                t.at(21, 72, 4).p(wnum(self.S0111[j]))
                lbl = "9480"
            if lbl == "9170":  # toestelcode 0
                if self.w == 1:
                    for i9 in range(j + 1, 9) if j < 8 else ():
                        self.wis_toestel(i9)
                    j = 8
                elif j > at0:
                    j = 8
                else:
                    for i9 in range(j, 8):
                        self.Tt[i9] = self.Tt[i9 + 1]
                        self.S0[i9][1:] = list(self.S0[i9 + 1][1:])
                        self.n02[i9] = self.n02[i9 + 1]
                        self.S011[i9][1], self.S011[i9][2] = self.S011[i9 + 1][1], self.S011[i9 + 1][2]
                        self.S0111[i9] = self.S0111[i9 + 1]
                        self.n012[i9] = self.n012[i9 + 1]
                    self.wis_toestel(8)
                    if j == at0:
                        j = 8
                    else:
                        j -= 1
                        at0 -= 1
                        if j <= 0:
                            j = 8
                lbl = "9480"
            if lbl == "9480":
                j += 1
                if j > 8:
                    self.T2[3] = self.t7
                    return "9700"
                lbl = "8430"

    def wis_toestel(self, i9):
        self.Tt[i9] = 0
        self.S0[i9][1:] = [0, 0]
        self.n02[i9] = b" " * 15 + pack([0], 2) + pack([0], 2)
        self.S011[i9][1] = self.S011[i9][2] = 0
        self.S0111[i9] = 0
        self.n012[i9] = " " * 15


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    try:
        Kliwijs1(t, d1).run()
    finally:
        vergeet_cache()
