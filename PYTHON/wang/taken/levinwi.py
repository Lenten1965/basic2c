"""
BH 1 - INBRENGEN/WIJZIGEN LEVERANCIERS (LEVINWI, D52, "-ALAIN-'LEVINWI'- D52 - NR.1 -10/08/84 -MENU.BH").

Jobs zoals global5: 6 = BIC-file importeren, 5 = code wissen, 4 = vrijmaken, 3 = inbrengen, 2 = wijzigen,
1 = volledig wissen, 0 = einde.
Gegevens:
  * D19 sector nr+10000: K, N$(6)30, C$8, T$48 (relaties.py). Positie 30 van N$(3) = bezet ("z" = vrij).
  * D29 sector nr+10000: K0, N0$(3)24, EM0$(3)39, N01$45 -> S0(9) (namen, e-mails, tel/fax/gsm per afdeling).
  * D19 LEVKEY1: K$(6999)12, gesorteerde sleutels (9 tekens + PACK(######) levnr) voor naam, adres, btw, tel.
  * D18 LEVBANK: K0(1000), IBAN1$(1000)34, BIC1$(1000)11, IBAN2$(1000)34, BIC2$(1000)11.
  * D18 BANKEN: BIC$10, BANKN$70, BE$2 per bankcode (de cijfers 5-7 van een Belgisch IBAN).
  * D19 KLIENTA: A(7) eerste, A(8) eerste vrije en A(9) laatste leveranciersnr.
  * D18 AANKGRPN: A9$(500)50, de goederencodes die naast de ingave getoond worden.
De ingaveloop (9440) kent zoals op de Wang: RETURN = verder (een leeg getalveld blijft ongewijzigd),
pijl omhoog / PGUP = vorig veld, pijl omlaag = volgend veld zonder wijziging, PGDN = volgend veld (bij de
goederencodes: volgende bladzijde codes), END (of ESC) = alles wegschrijven, F1 op de naam = extra info.
Alles wordt geschreven in de werkkopie (overlay). Het bezet zetten van een leverancier (8080) wordt niet
nagebootst: bij het wegschrijven krijgt positie 30 van N$(3) zoals op de Wang een "z".
"""
from .. import config
from ..gemeen import cnv, druk_return, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc, schrijf_reeks
from ..relaties import dc, telnr
from ..wangbestand import pack, tekst, unpack
from .haallev import zonder_spaties
from .uitreks5 import change

N02 = ["Boekh.", "Vert. ", "Serv. "]
TOETS = {"F1": -1, "F2": -2, "F3": -3, "F4": -4, "F5": -5, "F6": -6, "F7": -7, "F8": -8, "F9": -9,
         "PGDN": -16, "OP": -19, "NEER": -18, "PGUP": -17, "END": -20, "ESC": -20}
VOLGENDE, VORIGE = (-18, -16), (-19, -17)


class Stop(Exception):
    """STOP in het programma: terug naar het jobmenu."""


def _s(b, n):
    """Alfaveld van n tekens (Wang: aanvullen met spaties)."""
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _b(s, n):
    return _s(s, n).encode("latin-1", "replace")


def wlen(s):
    """LEN(): lengte zonder de spaties achteraan (minstens 1)."""
    return max(1, len(s.rstrip(" ")))


def groot(s):
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def klein(s):
    return "".join(chr(ord(c) + 32) if "A" <= c <= "Z" else c for c in s)


def ingave(t, y0, y1, y6, alfa, i0="", n=0, y44=0):
    """INGAVE LOOP (9440): geeft (N1, waarde). N1 = 0 bij RETURN, anders de code van de functietoets."""
    t.at(y0, y1)
    voorstel = i0.rstrip(" ") if alfa and i0.strip() not in ("", "0") else ""
    v = t.invoer(None, y6, voorstel)
    if v in TOETS:
        return TOETS[v], (i0 if alfa else n)
    if v.startswith("F") and v[1:].isdigit():
        return -int(v[1:]), (i0 if alfa else n)
    if alfa:
        return 0, _s(v if v else " ", max(y6, len(i0)))
    s = v.strip()
    if not s:
        return 0, n
    if y44 and "." in s:
        s = s.replace(".", "")
    try:
        x = float(s.replace(",", "."))
        return 0, int(x) if x.is_integer() else x
    except ValueError:
        return 0, 0  # CONVERT ... ERROR N=0


def mod97(controle, stukken):
    """De Wang-controle per stuk (CONVERT ... MOD(...,97)): rest (##) + volgend stuk."""
    rest = None
    for b, l in stukken:
        s = (f"{rest:02d}" if rest is not None else "") + controle[b - 1:b - 1 + l]
        try:
            rest = int(s.replace(" ", "")) % 97
        except ValueError:
            return -1
    return 98 - rest


def _letters(s):
    n = 0
    for i, c in enumerate(s[:4]):
        n += (ord(c) - 64 + 9) * 10 ** (8 - (i + 1) * 2)
    return cnv(n, "########")


def iban_buitenland(lcd, nr):
    """CONTROLE OP NEDERLANDS/BRITS/DUITS/FRANS/LUXEMBURGS IBAN NR (13770-14550): (fout, melding)."""
    nr = nr.rstrip(" ")
    land, lengte, melding = {2: ("NL", 18, "FOUT IN NEDERLANDS IBAN NR"), 3: ("GB", 22, "FOUT IN BRITS IBAN NR"),
                             4: ("DE", 22, "FOUT IN DUITS IBAN NR"), 5: ("FR", 27, "FOUT IN FRANS IBAN NR"),
                             6: ("LU", 20, "FOUT IN LUXEMBURGS IBAN NR")}[lcd]
    if nr[:2] != land or len(nr) != lengte:
        return True, melding
    if lcd == 2:
        c, st = _letters(nr[4:8]) + nr[8:18] + "232100", ((1, 10), (11, 8), (19, 6))
    elif lcd == 3:
        c, st = _letters(nr[4:8]) + nr[8:22] + "161100", ((1, 9), (10, 7), (17, 7), (24, 5))
    elif lcd == 4:
        c, st = nr[4:22] + "131400", ((1, 10), (11, 8), (19, 6))
    elif lcd == 5:
        n6 = ""
        for ch in nr[14:27]:
            n6 += cnv(ord(ch) - 64 + 9, "##") if ord(ch) >= 65 else ch
        c, st = nr[4:14] + n6[:16] + "152700", ((1, 9), (10, 7), (17, 7), (24, 7))
    else:
        c, st = nr[4:20] + "213000", ((1, 10), (11, 8), (19, 4))
    n09 = mod97(c, st)
    if n09 >= 0 and cnv(n09, "##") == nr[2:4]:
        return False, ""
    return True, melding


def iban_be(banknr):
    """VORMEN IBAN NR (13170) uit een oud rekeningnummer xxx-xxxxxxx-xx: IBAN$ (19 tekens)."""
    iban = list(" " * 19)
    try:
        bn1 = int(banknr[12:14])
    except ValueError:
        return "".join(iban)
    bn2 = 98 - (bn1 * 10 ** 8 + bn1 * 10 ** 6 + 111400) % 97
    iban[0:2] = "BE"
    iban[2:4] = cnv(bn2, "##")
    iban[5:8] = banknr[:3]
    iban[8] = banknr[4]
    iban[10:14] = banknr[5:9]
    iban[15:17] = banknr[9:11]
    iban[17:19] = banknr[12:14]
    return "".join(iban)


class Levinwi:
    def __init__(self, t):
        self.t = t
        self.t0 = int(config.station().get("terminal", 1))
        self.a = list(dc("D19", "KLIENTA"))
        self.t0s = [_s(x, 20) for x in dc("D11", "TERMINAL")[:20]]
        self.a9s = [_s(x, 50) for x in dc("D18", "AANKGRPN")[:500]]
        alle = [bytes(x) for x in dc("D19", "LEVKEY1")]
        self.keys, self.keys_rest = alle[:6999], alle[6999:]  # K$(6999); de rest van het bestand blijft
        self.lb = list(dc("D18", "LEVBANK"))
        self.banken = []
        w = [x for x in dc("D18", "BANKEN")]
        for i in range(0, len(w) - 2, 3):
            self.banken.append((_s(w[i], 10), _s(w[i + 1], 70), _s(w[i + 2], 2)))
        self.a9 = self.goederen_pagina()
        # variabelen die op de Wang van de ene leverancier naar de volgende blijven staan
        self.b1 = self.b2 = " " * 11
        self.n07 = " " * 30
        self.i2 = 0

    # ------------------------------------------------------------------ bestanden
    def lees(self, nr):
        """OPHALEN (8000/8130): D19 en D29 van leverancier nr."""
        L = nr + 10000
        try:
            w, _ = open_platter("D19").waarden(L)
        except ValueError:
            w = []
        w = list(w) + [None] * (9 - len(w))
        self.K = float(w[0]) if isinstance(w[0], float) else float(nr)
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.n_ruw = [None] + [bytes(x) if isinstance(x, (bytes, bytearray)) else b" " * 30 for x in w[1:7]]
        c = bytes(w[7]) if isinstance(w[7], (bytes, bytearray)) else b"\x00" * 8
        self.T = _s(w[8], 48)
        self.S = [None] + unpack(self.n_ruw[5], 9, True)[:6]
        self.P = [None] + unpack(self.n_ruw[6], 6)[:10]
        self.C = [None] + unpack(c, 2)[:8]
        self.T1 = [None] + unpack(self.T[33:45].encode("latin-1"), 12)[:2]
        self.T2 = [None] + unpack(self.T[45:48].encode("latin-1"), 2)[:3]
        for lst, n in ((self.S, 6), (self.P, 10), (self.C, 8), (self.T1, 2), (self.T2, 3)):
            lst += [0] * (n + 1 - len(lst))
        self.K00 = int(self.K)
        try:
            x, _ = open_platter("D29").waarden(L)
            self.K0 = float(x[0])
            self.N0 = [_s(v, 24) for v in x[1:4]]
            self.EM0 = [_s(v, 39) for v in x[4:7]]
            self.S0 = [None] + unpack(bytes(x[7]), 9, True)[:9]
        except (ValueError, IndexError, TypeError):
            self.K0, self.N0, self.EM0, self.S0 = 0.0, ["."] * 3, ["."] * 3, [None] + [0] * 9
            self.N0 = [_s(v, 24) for v in self.N0]
            self.EM0 = [_s(v, 39) for v in self.EM0]
        self.S0 += [0] * (10 - len(self.S0))

    def bezet(self, nr, j0):
        """8020-8090: geeft True als de leverancier bezet is door een andere terminal (F9=1)."""
        t = self.t
        while True:
            self.lees(nr)
            if j0 == 4:
                return False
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
            t.p("LEVERANCIER " + wnum(int(self.K)) + " " + self.N[1] + " IS BEZET DR TERM: " + wnum(t8))
            if 1 <= t8 <= 19:
                t.p("(" + self.t0s[t8 - 1] + ")")
            t.at(t.r + 1, 0)
            y = t.invoer("DRUK RETURN : ", 1)
            if y.strip() == "":
                continue
            return True
        self.N[3] = self.N[3][:29] + " "
        return False

    def bewaar(self):
        """WEGSCHRIJVEN VAN LEV GEG (7860) + EXTRA INFO (7940) + CHANGE."""
        L = int(self.K) + 10000
        self.N[3] = self.N[3][:29] + "z"
        t = list(self.T)
        t[33:45] = pack(self.T1[1:3], 12).decode("latin-1")
        t[45:48] = pack(self.T2[1:4], 2).decode("latin-1")
        self.T = "".join(t)[:48]
        velden = [float(self.K)] + [_b(self.N[i], 30) for i in range(1, 5)] + [
            pack(self.S[1:7], 9, True), pack(self.P[1:11], 6), pack(self.C[1:9], 2), _b(self.T, 48)]
        schrijf_da("D19", L, velden, f"LEVINWI {int(self.K)}")
        change(9, L, "LEVINWI")
        if self.K0 == 0:
            self.K0 = self.K
        schrijf_da("D29", L, [float(self.K0)] + [_b(x, 24) for x in self.N0] + [_b(x, 39) for x in self.EM0]
                   + [pack(self.S0[1:10], 9, True)], f"LEVINWI {int(self.K)} EXTRA INFO")

    def bewaar_bank(self, tel, i1, b1, i2, b2):
        if 1 <= tel <= 1000:
            self.lb[1000 + tel - 1] = _b(i1, 34)
            self.lb[2000 + tel - 1] = _b(b1, 11)
            self.lb[3000 + tel - 1] = _b(i2, 34)
            self.lb[4000 + tel - 1] = _b(b2, 11)
        schrijf_dc("D18", "LEVBANK", self.lb, "LEVINWI LEVBANK")

    def bewaar_keys(self):
        schrijf_dc("D19", "LEVKEY1", self.keys + self.keys_rest, "LEVINWI LEVKEY1")

    def bewaar_klienta(self):
        schrijf_dc("D19", "KLIENTA", self.a, "LEVINWI KLIENTA A(8)")

    # ------------------------------------------------------------------ sleutels
    def k1(self):
        return pack([int(self.K)], 6)

    def sleutel(self, n1):
        """UITHALEN VAN DE SPATIE EN FORMATIE VAN KEY (5720)."""
        n2 = zonder_spaties(_s(n1, 12))
        return n2[:9].encode("latin-1", "replace") + self.k1()

    def sleutel_getal(self, v):
        return cnv(v, "#########").encode("latin-1") + self.k1()

    def verwijder(self, n3):
        """OPZOEKEN EN VERWIJDEREN VAN OUDE KEY (5420)."""
        try:
            i1 = self.keys.index(n3)
        except ValueError:
            self.t.at(20, 0, 80).p("FOUT IN ALFA BESTAND !!!!!S.T.O.P.")
            self.t.invoer(" (STOP) DRUK RETURN : ", 1)
            raise Stop()
        self.i2 = 1
        del self.keys[i1]
        self.keys.append(b"z" + b" " * 8 + self.k1())

    def inschuiven(self, n3):
        """INSCHUIVEN VAN NIEUWE KEY (5590)."""
        for i, k in enumerate(self.keys):
            if not n3 > k:
                break
        else:
            self.t.at(20, 0, 80)
            self.t.invoer(" GEEN PLAATS MEER IN ALFA-FILE (DRUK RETURN) ", 1)
            raise Stop()
        self.i2 = i + 1
        self.keys.insert(i, n3)
        self.keys.pop()

    def keys_aanpassen(self, n4, n7, s1, s2):
        """AANPASSEN KEY - GEG (3630)."""
        if n4 != self.N[1]:
            self.verwijder(self.sleutel(n4))
            self.inschuiven(self.sleutel(self.N[1]))
        if n7 != self.n07:
            if n7[:1] != ".":
                self.verwijder(self.sleutel(n7[:12]))
            self.inschuiven(self.sleutel(self.n07[:12]))
        for oud, nieuw in ((s1, self.S[1]), (s2, self.S[2])):
            if oud == nieuw:
                continue
            if oud != 0:
                self.verwijder(self.sleutel_getal(oud))
            if nieuw != 0:
                self.inschuiven(self.sleutel_getal(nieuw))

    # ------------------------------------------------------------------ bank
    def bic(self, banknr, van=5):
        """OPZOEKEN BIC CODE (13080): bankcode = cijfers 5-7 van het IBAN -> (BIC$, BANKN$, BE$)."""
        try:
            bn0 = int(banknr[van - 1:van + 2])
        except ValueError:
            return " " * 10, " " * 70, "  "
        if 0 <= bn0 < len(self.banken):
            return self.banken[bn0]
        return " " * 10, " " * 70, "  "

    def test_be(self, t4):
        """TEST OP BANKREKNR (6860): (D4, eventueel omgezet T4$)."""
        n = t4.rstrip(" ")
        d4 = 0
        if len(n) == 14:
            try:
                d6, d7, d8 = int(n[:3]), int(n[4:11]), int(n[12:14])
                d5 = (d6 * 10 ** 7 + d7) % 97 or 97
                if d5 == d8:
                    t4 = _s(zonder_spaties(iban_be(n)), 34)
                else:
                    d4 = 1
            except ValueError:
                d4 = 1
        elif len(n) == 16 and n[:2] == "BE":
            try:
                bn1, bn3 = int(n[14:16]), int(n[2:4])
                if 98 - (bn1 * 10 ** 8 + bn1 * 10 ** 6 + 111400) % 97 != bn3:
                    d4 = 1
            except ValueError:
                d4 = 1
        else:
            d4 = 1
        if d4:
            self.t.at(21, 1).p("REKENINGNR. ONJUIST")
        else:
            self.t.at(21, 1, 20)
        return d4, t4

    def test_iban(self, t4):
        """1960-1970: (LCD, D4, T4$)."""
        land = t4[:2]
        lcd = {"BE": 1, "NL": 2, "GB": 3, "DE": 4, "FR": 5, "LU": 6}.get(land, 0)
        if lcd == 0:
            return 0, 0, t4
        if lcd == 1:
            d4, t4 = self.test_be(t4)
            return lcd, d4, t4
        fout, melding = iban_buitenland(lcd, t4)
        if fout:
            self.t.at(21, 1).p(melding)
        return lcd, 1 if fout else 0, t4

    # ------------------------------------------------------------------ schermen
    def masker(self, j0):
        """DISPLAY LEV MASKER (4170)."""
        t = self.t
        t.at(6, 1).p("LEVERANCNR:")
        t.at(6, 30).p("CD MET PUNT")
        t.at(8, 1).p("NAAM      :")
        if j0 in (2, 3):
            t.at(8, 55).p("DRUK F1 VR EXTRA INFO")
        t.at(9, 1).p("STRAAT    :")
        t.at(10, 1).p("POSTNR ST :")
        t.at(11, 1).p("FILIAAL   : ")
        t.at(12, 1).p("BTW NUMM  :")
        t.at(12, 30).p("TEL NUMM :")
        t.at(12, 55).p("FAX NUMM :")
        t.at(13, 1).p("1`BET REK :")
        t.at(13, 45).p("1`BICCD :")
        t.at(14, 1).p("2`BET REK :")
        t.at(14, 45).p("2`BICCD :")
        t.at(15, 1).p("% KORT CONT BET:")
        for i in (1, 2):
            t.at(15 + i, 0).p(wnum(i) + "` GOED.CD OF ONKOSTNR : ")
            t.at(15 + i, 40).p(wnum(i + 2) + "` GOED.CD OF ONKOSTNR: ")
        t.at(19, 1).p("% NIET AFTREKB. GOEDEREN: ")
        t.at(19, 45).p("% NIET AFTREKB. BTW: ")

    def toon_data(self):
        """DISPLAY LEV DATA (4410)."""
        t = self.t
        t.at(6, 12).p(wnum(self.K))
        t.at(6, 42).p(wnum(self.c))
        t.at(8, 12).p(self.N[1])
        t.at(9, 12).p(self.N[2])
        t.at(10, 12).p(self.n6)
        t.at(11, 12).p(self.N[4])
        t.at(12, 12, 10).p(self.s_txt)
        t.at(12, 41, 10).p(telnr(self.S[2]))
        t.at(12, 65, 10).p(telnr(self.T1[2]))
        t.at(13, 12).p(self.t1s)
        t.at(13, 55).p(self.b1)
        t.at(14, 12).p(self.t2s)
        t.at(14, 55).p(self.b2)
        t.at(15, 17).p(wnum(self.C[4]))
        for i in (1, 2):
            t.at(15 + i, 26).p(wnum(self.P[3 + i]))
        for i in (1, 2):
            t.at(15 + i, 65).p(wnum(self.P[5 + i]))
        t.at(19, 26).p(wnum(self.P[10] / 100))
        t.at(19, 65).p(wnum(self.P[9] / 100))

    def masker_extra(self):
        t = self.t
        t.cls()
        t.at(2, 1).p("LEVERANCNR:")
        t.at(4, 1).p("NAAM      :")
        t.at(6, 1).p("NAAM BOEKHOUDING : ")
        t.at(7, 1).p("NAAM VERT./BESTEL: ")
        t.at(8, 1).p("NAAM SERVICE AFD.: ")
        t.at(10, 1).p("E-MAIL BOEKH.    : ")
        t.at(11, 1).p("E-MAIL VERT./BEST: ")
        t.at(12, 1).p("EMAIL SERVICE AFD: ")
        for i in range(3):
            t.at(14 + i, 0).p(N02[i].ljust(6)[:6])
            t.p(" TEL : ")
            t.at(14 + i, 35).p(" FAX : ")
            t.at(14 + i, 55).p(" GSM : ")

    def toon_extra(self):
        t = self.t
        t.at(2, 12).p(wnum(self.K))
        t.at(4, 13).p(self.N[1])
        for i in range(3):
            t.at(6 + i, 20).p(self.N0[i])
            t.at(10 + i, 20).p(self.EM0[i])
        for i in range(1, 4):
            t.at(13 + i, 13).p(telnr(self.S0[i]))
            t.at(13 + i, 42).p(telnr(self.S0[i + 3]))
            t.at(13 + i, 62).p(telnr(self.S0[i + 6]))

    def email_ok(self, adres):
        """EMAIL ADRES NAKIJKEN (14570): True = goed of bevestigd."""
        s = adres.rstrip(" ")
        goed = s.count("@") == 1
        if goed:
            pl0 = s.index("@") + 1
            goed = s[pl0 + 1:].count(".") == 1
        if goed:
            return True
        t = self.t
        x = t.bewaar_scherm()
        while True:
            t.at(4, 0, 240).box(3, 79)
            t.at(5, 1)
            em2 = t.invoer("IS EMAIL ADRES CORRECT (JA=1/NEE=0): ", 1)
            if em2 in ("1", "0"):
                break
        t.herstel_scherm(x)
        return em2 == "1"

    def extra_ingave(self):
        """INGEVEN & VERBETEREN EXTRA GEG LEV (4710)."""
        t = self.t
        velden = [("N0", 0, 6, 20, 24), ("N0", 1, 7, 20, 24), ("N0", 2, 8, 20, 24),
                  ("EM0", 0, 10, 20, 39), ("EM0", 1, 11, 20, 39), ("EM0", 2, 12, 20, 39),
                  ("S0", 1, 14, 14, 9), ("S0", 4, 14, 43, 9), ("S0", 7, 14, 63, 10),
                  ("S0", 2, 15, 14, 9), ("S0", 5, 15, 43, 9), ("S0", 8, 15, 63, 10),
                  ("S0", 3, 16, 14, 9), ("S0", 6, 16, 43, 9), ("S0", 9, 16, 63, 10)]
        i = 0
        while 0 <= i < len(velden):
            soort, ix, y0, y1, y6 = velden[i]
            if soort == "S0":
                t.at(y0, y1 - 1, 14).p(wnum(self.S0[ix]))
                n1, n = ingave(t, y0, y1, y6, False, n=self.S0[ix], y44=1)
            else:
                lst = self.N0 if soort == "N0" else self.EM0
                n1, n = ingave(t, y0, y1, y6, True, i0=lst[ix])
            if n1 == -20 or (n1 in VORIGE and i == 0):
                return
            if n1 in VORIGE:
                i -= 1
                continue
            if n1 in VOLGENDE:
                i += 1
                continue
            if n1 < 0:
                continue
            if soort == "S0":
                self.S0[ix] = n
            elif soort == "N0":
                self.N0[ix] = _s(n, 24)
            else:
                s = n
                if s.strip() == ".":
                    s = " "
                elif s.strip():
                    s = klein(zonder_spaties(s))
                    if not self.email_ok(s):
                        continue
                self.EM0[ix] = _s(s, 39)
            i += 1

    def goederen_pagina(self):
        """INLEZEN GOEDEREN CODES VR DISPLAY (8500): A9(r01) = eerste code per bladzijde van 9."""
        a9, r1 = [None, 1], 0
        for r in range(1, 501):
            if not (r <= 23 or r >= 26) or self.a9s[r - 1][:1] != ".":
                r1 += 1
                if r1 != 1 and (r1 - 1) % 9 == 0:
                    a9.append(r)
                    if len(a9) - 1 > 100:
                        raise Stop()
        return a9

    def goederen(self, r01):
        """GOEDEREN CODES (8330)."""
        t = self.t
        t.at(0, 40, 39).box(11, 39)
        t.at(0, 43).p("GOEDEREN CODES (VOLGENDE PDOWN)")
        t.at(1, 42, 38)
        r1, r = 1, self.a9[r01]
        while True:
            if not (r <= 23 or r >= 26):
                r1 += 1
                t.at(r1, 40, 39)
            elif self.a9s[r - 1][:1] != ".":
                r1 += 1
                t.at(r1, 40, 39).p(pu("  CD### = ", r) + self.a9s[r - 1][:30])
            r += 1
            if r > 500:
                while (r1 - 1) % 9 != 0:
                    r1 += 1
                    t.at(r1, 40, 39)
                return
            if r1 != 1 and (r1 - 1) % 9 == 0:
                return

    def kortingen(self):
        """DISPLAY KORTING CD (8680)."""
        t = self.t
        t.at(0, 40, 39).box(10, 39)
        t.at(0, 46).p("KORTINGS CODES")
        t.at(1, 40, 39)
        for r in range(1, 6):
            t.at(r, 40, 39)
            t.at(r, 42).p(pu("CD## = #", r, r) + " %")
        for r1, (r, s) in enumerate(((96, "BETALING OP 30 DAGEN"), (97, "NOOIT KORTING"), (98, "GESTOPT"),
                                     (99, "FAILLIET")), 6):
            t.at(r1, 40, 39)
            t.at(r1, 42).p(pu("CD## = ", r) + s)

    # ------------------------------------------------------------------ inbrengen en wijzigen
    def inbrengen(self, j0):
        """INBRENGEN EN WIJZIGEN LEV (780-3610)."""
        t = self.t
        a = self.a
        while True:  # 780
            if j0 == 3:  # opzoeken vrije plaats (830)
                for k in self.keys:
                    if k[:1] in (b"z", b" "):
                        a[7] = float(unpack(k[9:12], 6)[0])
                        break
                else:
                    t.at(20, 0, 80)
                    t.invoer(" GEEN PLAATS MEER IN ALFA-FILE (DRUK RETURN) ", 1)
                    return
            while True:  # 890
                t.cls()
                t.p("INBRENGEN EN WIJZ VAN LEVERANCIERS-eerste vrij nr:" + wnum(a[7]))
                while True:
                    t.at(2, 0, 79)
                    n01 = t.getal("JUISTE NR=RETURN / ANDERS NR INBR (niet hoger dan :" + wnum(a[8])
                                  + ") / 0=EINDE: ", 6, leeg=int(a[7]))
                    if not isinstance(n01, (int, float)):
                        continue
                    if n01 == 0:
                        return
                    if a[6] <= n01 <= a[8]:
                        break
                n01 = int(n01)
                if self.bezet(n01, j0):
                    continue
                t.at(4, 0).p(wnum(self.K).ljust(16) + self.N[1])
                if self.ingeven(j0) == "780":
                    break

    def uit_levbank(self):
        """0980/5990 ... REM GOTO 960: TEL=K00-20000+1: T1$=IBAN1$(TEL): T2$=IBAN2$(TEL): B1$=BIC1$(TEL):
        B2$=BIC2$(TEL) - een REM loopt maar tot de dubbelpunt, dus IBAN/BIC komen uit LEVBANK."""
        tel = self.K00 - 20000 + 1
        if not 1 <= tel <= 1000:
            return
        self.t1s = _s(self.lb[1000 + tel - 1], 34)
        self.t2s = _s(self.lb[3000 + tel - 1], 34)
        self.b1 = _s(self.lb[2000 + tel - 1], 11)
        self.b2 = _s(self.lb[4000 + tel - 1], 11)

    def ingeven(self, j0):
        """Ophalen, tonen en ingeven (980-3610). Geeft '780' of '890' terug."""
        t = self.t
        self.c = round(self.K % 1, 4)
        if j0 == 3:
            self.c = .1
        self.t1s, self.t2s = _s(self.T[:16], 34), _s(self.T[16:32], 34)
        self.uit_levbank()
        n4, n5 = self.N[1], self.N[2]
        self.n6 = self.N[3]
        n7 = (self.n6[:4] + n5.rstrip(" "))[:30].ljust(30)
        n8 = self.N[4]
        self.n04, self.n05, self.n06, self.n08 = n4, n5, self.n6, n8
        c06 = int(self.C[6] / 10)
        s1, s2 = self.S[1], self.S[2]
        self.s01 = c06 * 10 ** 9 + s1
        self.s_txt = "BE" + cnv(self.s01, "#,###,###,###")
        self.s0_txt = "BE" + cnv(self.s01, "##########")
        self.masker(j0)
        if j0 == 2:
            self.toon_data()
        t.at(6, 12).p(wnum(self.K))
        t.at(6, 42).p(wnum(self.c))
        lbl = "1140"
        lcd = 0
        t4 = ""
        r01 = 1
        while True:
            if lbl == "1140":  # naam
                n1, i = ingave(t, 8, 12, 30, True, i0=self.n04)
                if n1 < 0:
                    if n1 == -1:  # F1: extra info
                        x = t.bewaar_scherm()
                        self.masker_extra()
                        self.toon_extra()
                        self.extra_ingave()
                        t.herstel_scherm(x)
                        continue
                    self.bewaar()
                    return "890"
                self.n04 = i
                if self.n04.rstrip(" ") == "z":
                    self.bewaar()
                    return "890"
                self.n04 = groot(self.n04)
                lbl = "1400"
            elif lbl == "1400":  # straat
                n1, i = ingave(t, 9, 12, 30, True, i0=self.n05)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "1140"
                elif n1 in VOLGENDE:
                    self.n05 = klein(self.n05)
                    lbl = "1460"
                elif n1 < 0:
                    continue
                else:
                    self.n05 = klein(i)
                    lbl = "1460"
            elif lbl == "1460":  # postnr stad
                n1, i = ingave(t, 10, 12, 30, True, i0=self.n06)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "1400"
                elif n1 in VOLGENDE:
                    lbl = "1500"
                elif n1 < 0:
                    continue
                else:
                    self.n06 = i
                    lbl = "1490"
            elif lbl == "1490":
                self.n06 = groot(self.n06)
                lbl = "1500"
            elif lbl == "1500":
                self.n07 = (self.n06[:4] + self.n05.rstrip(" "))[:30].ljust(30)
                lbl = "1510"
            elif lbl == "1510":  # filiaal
                n1, i = ingave(t, 11, 12, 30, True, i0=self.n08)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "1460"
                elif n1 in VOLGENDE:
                    lbl = "1570"
                elif n1 < 0:
                    continue
                else:
                    self.n08 = i
                    lbl = "1570"
            elif lbl == "1570":  # btw-nr
                t.at(12, 12, 15).p(self.s0_txt)
                n1, i = ingave(t, 12, 13, 12, True, i0=self.s0_txt, y44=1)
                if n1 == -20:
                    lbl = "3360"
                    continue
                if n1 in VORIGE:
                    lbl = "1490"
                    continue
                if n1 in VOLGENDE:
                    lbl = "1670"
                    continue
                if n1 < 0:
                    continue
                i = i.rstrip(" ")
                if i != self.s0_txt.rstrip(" "):
                    if i[:2] != "BE" or len(i) != 12 or i[2] not in "01":
                        continue
                    c06 = int(i[2])
                    try:
                        self.S[1] = int(i[3:12])
                    except ValueError:
                        self.S[1] = 0
                    if self.S[1] != 0:
                        self.s01 = c06 * 10 ** 9 + self.S[1]
                        if self.s01 % 100 != 97 - (self.s01 // 100) % 97:
                            t.at(21, 1).p("BTW NR ONJUIST")
                            continue
                        t.at(21, 1, 20)
                    self.C[6] = c06 * 10 + self.C[6] % 10
                    self.s_txt = "BE" + cnv(self.s01, "#,###,###,###")
                    self.s0_txt = "BE" + cnv(self.s01, "##########")
                t.at(12, 12, 10).p(self.s_txt)
                lbl = "1670"
            elif lbl == "1670":  # tel
                t.at(12, 41, 14).p(wnum(self.S[2]))
                n1, n = ingave(t, 12, 42, 9, False, n=self.S[2], y44=1)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "1570"
                elif n1 in VOLGENDE:
                    lbl = "1780"
                elif n1 < 0:
                    continue
                else:
                    self.S[2] = n
                    t.at(12, 41, 10).p(telnr(self.S[2]))
                    lbl = "1780"
            elif lbl == "1780":  # fax
                t.at(12, 65, 14).p(wnum(self.T1[2]))
                n1, n = ingave(t, 12, 66, 9, False, n=self.T1[2], y44=1)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "1670"
                elif n1 in VOLGENDE:
                    lbl = "1900"
                elif n1 < 0:
                    continue
                elif n > 999999999:
                    continue
                else:
                    self.T1[2] = n
                    t.at(12, 65, 10).p(telnr(self.T1[2]))
                    lbl = "1900"
            elif lbl in ("1900", "1910"):  # 1e IBAN
                if lbl == "1900":
                    t4 = self.t1s
                    t.at(13, 12).p(t4)
                n1, i = ingave(t, 13, 12, 32, True, i0=t4)
                if n1 == -20:
                    lbl = "3360"
                    continue
                if n1 in VORIGE:
                    lbl = "1780"
                    continue
                if n1 in VOLGENDE:
                    lbl = "1960"
                    continue
                if n1 < 0:
                    lbl = "1910"
                    continue
                t4 = _s(i, 34)
                if t4.strip() in (".", ""):
                    self.t1s = t4 = _s(".", 34)
                    self.b1 = _s(".", 11)
                if self.t1s != t4:
                    t4 = groot(t4)
                    lbl = "1960"
                elif self.t1s.rstrip(" ") == ".":
                    lbl = "2170"
                elif self.t1s[:2] == "BE":
                    lbl = "2220"
                else:
                    lbl = "2080"
            elif lbl == "1960":
                lcd, d4, t4 = self.test_iban(t4)
                if lcd == 0:
                    t.at(21, 1).p("BUITENLANDS IBANNR KAN NIET GECONTROLEERD WORDEN ")
                    t.invoer(None, 1)
                elif d4 == 1:
                    lbl = "1910"
                    continue
                if lcd == 1:
                    bic, _, _ = self.bic(t4)
                    if bic.rstrip(" ") in ("VRIJ", "nav", "NAV", "NAP"):
                        t.at(21, 1).p("BIC ONJUIST")
                        lbl = "1900"
                        continue
                    self.b1 = _s(bic, 11)
                    t.at(13, 55).p(self.b1)
                self.t1s = t4
                t.at(21, 1, 50)
                lbl = "2260" if lcd == 1 else "2080"
            elif lbl == "2080":  # 1e BIC (buitenland)
                t.at(21, 1).p("BUITENLANDS BICCODE KAN NIET GECONTROLEERD WORDEN")
                t4 = self.b1
                t.at(13, 55).p(t4)
                lbl = "2100"
            elif lbl == "2100":
                n1, i = ingave(t, 13, 55, 11, True, i0=t4)
                if n1 == -20:
                    lbl = "3360"
                    continue
                if n1 in VORIGE:
                    lbl = "1900"
                    continue
                if n1 in VOLGENDE:
                    lbl = "2260"
                    continue
                if n1 < 0:
                    continue
                t4 = _s(i, 34)
                if t4.rstrip(" ") == ".":
                    self.b1 = _s(".", 11)
                if self.b1.rstrip(" ") == t4.rstrip(" "):
                    lbl = "2170"
                    continue
                t4 = groot(t4)
                self.b1 = _s(t4, 11)
                t.at(21, 1, 50)
                lbl = "2170"
            elif lbl == "2170":  # controle
                a_, b_ = self.t1s.rstrip(" ") == ".", self.b1.rstrip(" ") == "."
                if a_ == b_:
                    lbl = "2220"
                else:
                    t.at(21, 1, 50)
                    t.invoer("ZOWEL IBAN ALS BICCODE MOETEN INGEVULD WORDEN", 1)
                    lbl = "2080"
            elif lbl == "2220":
                t.at(13, 12, 32).p(self.t1s[:32])
                t.at(13, 55, 11).p(self.b1)
                lbl = "2260"
            elif lbl in ("2260", "2290"):  # 2e IBAN
                if lbl == "2260":
                    t4 = self.t2s
                    t.at(14, 12).p(t4)
                n1, i = ingave(t, 14, 12, 32, True, i0=t4)
                if n1 == -20:
                    lbl = "3360"
                    continue
                if n1 in VORIGE:
                    lbl = "1900"
                    continue
                if n1 in VOLGENDE:
                    lbl = "2340"
                    continue
                if n1 < 0:
                    lbl = "2290"
                    continue
                t4 = _s(i, 34)
                if t4.rstrip(" ") == ".":
                    self.t2s = _s(".", 34)
                    self.b2 = _s(".", 11)
                if self.t2s != t4:
                    t4 = groot(t4)
                    lbl = "2340"
                elif self.t2s.rstrip(" ") == ".":
                    lbl = "2550"
                elif self.t2s[:2] == "BE":
                    lbl = "2600"
                else:
                    lbl = "2460"
            elif lbl == "2340":
                lcd, d4, t4 = self.test_iban(t4)
                if lcd == 0:
                    lbl = "2360"
                    continue
                if d4 == 1:
                    lbl = "2290"
                    continue
                lbl = "2380"
            elif lbl == "2360":
                t.at(21, 1).p("BUITENLANDS IBANNR KAN NIET GECONTROLEERD WORDEN")
                t.invoer(None, 1)
                lbl = "2380"
            elif lbl == "2380":
                if lcd == 1:
                    bic, _, _ = self.bic(t4)
                    if bic.rstrip(" ") in ("VRIJ", "nav", "NAV", "NAP"):
                        t.at(21, 1).p("BIC ONJUIST")
                        lbl = "2260"
                        continue
                    self.b2 = _s(bic, 11)
                    t.at(14, 55).p(self.b2)
                self.t2s = _s(t4, 34)
                t.at(21, 1, 50)
                lbl = "2640" if lcd == 1 else "2460"
            elif lbl == "2460":  # 2e BIC (buitenland)
                t.at(21, 1).p("BUITENLANDS BICCODE KAN NIET GECONTROLEERD WORDEN")
                t4 = self.b2
                t.at(14, 55).p(t4)
                lbl = "2480"
            elif lbl == "2480":
                n1, i = ingave(t, 14, 55, 11, True, i0=t4)
                if n1 == -20:
                    lbl = "3360"
                    continue
                if n1 in VORIGE:
                    lbl = "1900"
                    continue
                if n1 in VOLGENDE:
                    lbl = "2640"
                    continue
                if n1 < 0:
                    continue
                t4 = _s(i, 34)
                if t4.rstrip(" ") == ".":
                    self.b2 = _s(".", 11)
                if self.b2.rstrip(" ") == t4.rstrip(" "):
                    lbl = "2550"
                    continue
                t4 = groot(t4)
                self.b2 = _s(t4, 11)
                t.at(21, 1, 50)
                lbl = "2550"
            elif lbl == "2550":
                a_, b_ = self.t2s.rstrip(" ") == ".", self.b2.rstrip(" ") == "."
                if a_ == b_:
                    lbl = "2600"
                else:
                    t.at(21, 1, 50)
                    t.invoer("ZOWEL IBAN ALS BICCODE MOETEN INGEVULD WORDEN", 1)
                    lbl = "2360"
            elif lbl == "2600":
                t.at(14, 12, 32).p(self.t2s[:32])
                t.at(14, 55, 11).p(self.b2)
                lbl = "2640"
            elif lbl == "2640":  # korting contant
                x = t.bewaar_scherm()
                self.kortingen()
                t.at(15, 17).p(wnum(self.C[4]))
                n1, n = ingave(t, 15, 18, 2, False, n=self.C[4], y44=1)
                t.herstel_scherm(x)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "2260"
                elif n1 in VOLGENDE:
                    lbl = "2750"
                elif n1 < 0:
                    continue
                elif n > 99 or 5 < n < 96:
                    continue
                else:
                    self.C[4] = n
                    t.at(15, 17).p(wnum(self.C[4]))
                    lbl = "2750"
            elif lbl == "2750":  # goederencodes 1 en 2
                x = t.bewaar_scherm()
                r01 = 1
                self.goederen(r01)
                n1 = self.codes(15, 26, 3, r01_box=[r01])
                if n1 == -20:
                    lbl = "3360"
                    continue
                if n1 == 0:
                    lbl = "2980"
                    continue
                t.herstel_scherm(x)
                for i in (1, 2):
                    t.at(15 + i, 26).p(wnum(self.P[3 + i]))
                if n1 in VORIGE[:1]:
                    lbl = "2640"
                    continue
                x = t.bewaar_scherm()
                self.goederen(r01)
                lbl = "2980"
            elif lbl == "2960":
                x = t.bewaar_scherm()
                self.goederen(r01)
                lbl = "2980"
            elif lbl == "2980":  # goederencodes 3 en 4
                n1 = self.codes(15, 65, 5, r01_box=[r01])
                if n1 == -20:
                    lbl = "3360"
                    continue
                if n1 != 0:
                    t.herstel_scherm(x)
                    for i in (1, 2):
                        t.at(15 + i, 65).p(wnum(self.P[5 + i]))
                    if n1 in VORIGE[:1]:
                        lbl = "2750"
                        continue
                t.herstel_scherm(x)
                for i in (1, 2):
                    t.at(15 + i, 26).p(wnum(self.P[3 + i]))
                    t.at(15 + i, 65).p(wnum(self.P[5 + i]))
                self.p1, self.p2 = self.P[10] / 100, self.P[9] / 100
                lbl = "3210"
            elif lbl == "3210":
                t.at(19, 26).p(wnum(self.p1))
                n1, n = ingave(t, 19, 27, 3, False, n=self.p1, y44=1)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "2960"
                elif n1 in VOLGENDE:
                    lbl = "3250"
                elif n1 < 0:
                    continue
                elif n % 1 != 0:
                    continue
                else:
                    self.p1 = n
                    lbl = "3250"
            elif lbl == "3250":
                t.at(19, 65).p(wnum(self.p2))
                n1, n = ingave(t, 19, 66, 3, False, n=self.p2, y44=1)
                if n1 == -20:
                    lbl = "3360"
                elif n1 in VORIGE:
                    lbl = "3210"
                elif n1 in VOLGENDE:
                    lbl = "3290"
                elif n1 < 0:
                    continue
                elif n % 1 != 0:
                    continue
                else:
                    self.p2 = n
                    lbl = "3290"
            elif lbl == "3290":
                self.P[10], self.P[9] = self.p1 * 100, self.p2 * 100
                lbl = "3360"
            elif lbl == "3360":
                return self.wegschrijven(n4, n7, s1, s2)

    def codes(self, r, k, p0, r01_box):
        """2780-2890 / 2980-3090: twee goederencodes of onkostnrs met bladeren in de codes. Geeft N1."""
        t = self.t
        r02 = len(self.a9) - 1
        i = 1
        n1 = 0
        while i <= 2:
            t.at(r + i, k).p(wnum(self.P[p0 - 1 + i]))
            while True:  # 2800
                n1, n = ingave(t, r + i, k + 1, 3, False, n=self.P[p0 - 1 + i], y44=1)
                if n1 in (-17, -16):
                    r01 = r01_box[0]
                    r01 = r01 + 1 if n1 == -16 else r01 - 1
                    if r01 > r02:
                        r01 = 1
                    if r01 <= 0:
                        r01 = r02
                    r01_box[0] = r01
                    self.goederen(r01)
                    continue
                break
            if n1 == -20:
                return -20
            if n1 == -18:
                i += 1
                continue
            if n1 == 0:
                self.P[p0 - 1 + i] = n
                i += 1
                continue
            # -19 en de andere toetsen (2820)
            if i == 1:
                return n1
            i = 1
        return n1

    def wegschrijven(self, n4, n7, s1, s2):
        """Wegschr Lev Geg (3360-3610)."""
        t = self.t
        a = self.a
        self.K = int(self.K) + self.c
        self.C[8] = 1
        if self.C[1] == 0:
            self.C[1] = 1
        tt = list(self.T)
        tt[0:16] = self.t1s[:16] if self.t1s[:2] == "BE" else ".".ljust(16)
        tt[16:32] = self.t2s[:16] if self.t2s[:2] == "BE" else ".".ljust(16)
        self.T = "".join(tt)
        self.N[1], self.N[2], self.N[3], self.N[4] = self.n04, self.n05, self.n06, self.n08
        self.bewaar()
        self.bewaar_bank(self.K00 - 20000 + 1, self.t1s, self.b1, self.t2s, self.b2)
        self.i2 = 0
        self.keys_aanpassen(n4, n7, s1, s2)
        if self.i2:
            self.bewaar_keys()
        if int(self.K) != a[7]:
            return "780"
        while True:  # 3550
            a[7] += 1
            if a[7] > a[8]:
                t.at(20, 0, 80)
                t.invoer("Geen plaats meer voor Leveranciers (STOP) DRUK RETURN ", 1)
                return "890"
            try:
                w, _ = open_platter("D19").waarden(int(a[7]) + 10000)
                n1 = _s(w[1], 30)
            except (ValueError, IndexError):
                n1 = " "
            if n1[:1] == "z":
                break
        self.bewaar_klienta()
        return "890"

    # ------------------------------------------------------------------ wissen, vrijmaken, code wissen
    def wissen(self, j0):
        """VOLLEDIG WISSEN OF VRIJMAKEN OF CODE WISSEN VAN LEVERANCIERS (5900)."""
        t = self.t
        a = self.a
        while True:
            t.cls()
            n01 = t.getal("GEEF LEVERANCIERNR (Niet hoger dan :" + wnum(a[8]) + ") / 0=EINDE: ", 6, leeg=0)
            if not isinstance(n01, (int, float)):
                continue
            if n01 == 0:
                return
            if not a[6] <= n01 <= a[8]:
                continue
            if self.bezet(int(n01), j0):
                continue
            t.at(1, 0).p(wnum(self.K).ljust(16) + self.N[1])
            n4, n5 = self.N[1], self.N[2]
            n6 = self.N[3][:29]
            n7 = (n6[:4] + n5.rstrip(" "))[:30].ljust(30)
            self.c = round(self.K % 1, 4)
            self.t1s, self.t2s = _s(self.T[:16], 34), _s(self.T[16:32], 34)
            self.uit_levbank()
            self.n6 = self.N[3]
            c06 = int(self.C[6] / 10)
            self.s01 = c06 * 10 ** 9 + self.S[1]
            self.s_txt = "BE" + cnv(self.s01, "#,###,###,###")
            self.masker(j0)
            self.toon_data()
            if j0 == 4:
                if self.N[3][29] == "z":
                    t.at(20, 0, 79)
                    t.invoer("DEZE LEVERANCIER IS NIET BEZET (DRUK RETURN) : ", 1)
                    continue
                z = self.N[3][29]
                t8 = 0
                if z != "b":
                    try:
                        t8 = unpack(z.encode("latin-1"), 2)[0]
                    except (IndexError, ValueError):
                        t8 = 0
                t.at(20, 0, 79).p("LEVERANCIER " + wnum(int(self.K)) + " " + self.N[1] + " IS BEZET DR TERM: "
                                  + wnum(t8))
                if 1 <= t8 <= 19:
                    t.p("(" + self.t0s[t8 - 1] + ")")
                if self.ja(21, "IS DIT DE VRIJ TE MAKEN LEVERANCIER (JA=1 / NEE=RETURN) : "):
                    self.bewaar()
                continue
            if j0 == 5:
                if self.ja(20, "CODE LEVERANCIER WISSEN (JA=1 / NEE=RETURN) : "):
                    self.K = float(int(self.K))
                self.bewaar()
                continue
            # j0 == 1: schrappen
            if self.S[6] != 0:
                t.at(20, 0, 79)
                t.invoer("LEVERANCIER KAN NIET GESCHRAPT WORDEN , SALDO IS VERSCH. NUL !!!!!", 1)
                continue
            if self.P[1] != 0:
                t.at(20, 0, 79)
                t.invoer("LEVERANCIER KAN NIET GESCHRAPT WORDEN , ER ZIJN NOG FACTUREN !!!!!", 1)
                continue
            if not self.ja(20, "LEVERANCIER VOLLEDIG WISSEN (JA=1 / NEE=RETURN) : "):
                self.bewaar()
                continue
            if self.N[1].rstrip(" ") != ".":
                self.verwijder(self.sleutel(self.N[1]))
            self.verwijder(self.sleutel(n7[:12]))
            if self.S[1] != 0:
                self.verwijder(self.sleutel_getal(self.S[1]))
            if self.S[2] != 0:
                self.verwijder(self.sleutel_getal(self.S[2]))
            self.N[1:5] = [_s("z", 30), _s(".", 30), _s(".", 30), _s(".", 30)]
            self.T = _s(".", 48)
            self.S = [None] + [0] * 6
            self.P = [None] + [0] * 10
            self.C = [None] + [0] * 8
            self.K = float(int(self.K))
            self.T1 = [None, 0, 0]
            self.T2 = [None, 0, 1, 0]
            self.C[1] = 1
            self.K0 = 0
            self.S0 = [None] + [0] * 9
            self.N0 = [_s(".", 24)] * 3
            self.EM0 = [_s(".", 39)] * 3
            self.bewaar()
            self.bewaar_bank(self.K00 - 20000 + 1, ".", ".", ".", ".")
            self.bewaar_keys()
            if int(self.K) <= a[7]:
                a[7] = float(int(self.K))
                self.bewaar_klienta()

    def ja(self, rij, vraag):
        t = self.t
        while True:
            t.at(rij, 0, 79)
            j1 = t.getal(vraag, 2, leeg=0)
            if isinstance(j1, (int, float)):
                return j1 == 1

    # ------------------------------------------------------------------ BIC-file importeren
    def bic_import(self):
        """BANKEN.TXT OMVORMEN NAAR BANKEN-FILE (12860): D19 BANKEN (records van 83 tekens: nr, BIC, naam)
        -> D18 BANKEN (1000 records BIC$10, BANKN$70, BE$2)."""
        t = self.t
        try:
            w = open_platter("D19").dc("BANKEN")
        except KeyError:
            druk_return(t, "BANKEN NIET GEVONDEN OP D19", 21, 0)
            return
        regels = [b"".join(bytes(x) for x in w[i:i + 83]) for i in range(0, len(w) - 82, 83)]
        recs = []
        for b8 in regels[:1000]:
            s = b8.decode("latin-1")
            recs.append([_b(s[3:13], 10), _b(s[13:83], 70), _b(".", 2)])
            t.at(min(t.r + 1, 22), 0, 80).p(s[:3] + " " + s[3:13] + " " + s[13:83].rstrip()[:60])
        while len(recs) < 1000:
            recs.append([_b(".", 10), _b(".", 70), _b(".", 2)])
        schrijf_reeks("D18", "BANKEN", recs, "LEVINWI BIC FILE")
        self.banken = [(_s(r[0], 10), _s(r[1], 70), _s(r[2], 2)) for r in recs]
        t.invoer("FILE GECONVERTEERD (DRUK RETURN):", 1)

    # ------------------------------------------------------------------ menu
    def run(self):
        t = self.t
        t.pijltoetsen = True
        try:
            while True:
                t.cls()
                t.at(2, 10).p("WISSEN EN WIJZIGEN VAN LEVERANCIERS  - ALAIN -")
                for r, s in ((6, "6 = BIC FILE IMPORTEREN"), (7, "5 = CODE WISSEN"), (8, "4 = VRIJMAKEN"),
                             (9, "3 = INBRENGEN"), (10, "2 = WIJZIGEN"), (11, "1 = VOLLEDIG WISSEN VAN LEVERANC."),
                             (13, "EINDE = 0")):
                    t.at(r, 10).p(s)
                t.at(16, 10, 69)
                j0 = t.getal("WELKE JOB", 2, leeg=0)
                if not isinstance(j0, (int, float)):
                    continue
                if j0 == 0:
                    return
                if not 0 < j0 <= 6:
                    continue
                try:
                    if j0 == 6:
                        self.bic_import()
                    elif j0 in (1, 4, 5):
                        self.wissen(int(j0))
                    else:
                        self.inbrengen(int(j0))
                except Stop:
                    self.__init__(t)
                    t.pijltoetsen = True
        finally:
            t.pijltoetsen = False


def start(t, d=None):
    Levinwi(t).run()
