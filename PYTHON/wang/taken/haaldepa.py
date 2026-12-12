"""
ST 36 - ALFABETISCHE SORT DEPAN. KL (HAALDEPA, D52, "AFHALEN KEYS VAN DEPANAGES") + ALFADEP1 (sorteren)
+ SPLITSD (splitsen).

Zoals vanuit het menu (QI<>1). HAALDEPA maakt sleutels van 15 tekens (2 bytes HEX(9999) of gepakt postnr,
10 tekens, 3 bytes PACK(######) INT(K*10)) voor de depannageklanten 39001-69999 (D14, sector nr-10000):
naam, adres (postnr + straat + huisnr + bus) en telefoon; daarna de adressen opstelling W$(4) van de
werkbons 1-41999 (D58, sector nr+2000) met het klantnr K(5) (klant D19, huidige bewoner D17 of
depannageklant D14). Vooraf:
  BEZETTE DEPANNAGE KLANTEN VRIJ MAKEN = 1: elke depannageklant zonder "z" op positie 30 van N$(3) krijgt
      die "z" terug (werkkopie D14);
  DEPANNAGE KLANTEN ZONDER BONS WISSEN = 1: een klant met een breuk in het klantnr (ingebracht via een
      leveringsbon) zonder P(6), P(7) en P(9) wordt na bevestiging leeggemaakt ("z", werkkopie D14).
ALFADEP1 sorteert alles (MAT SORT/MERGE), SPLITSD zet de records vanaf de eerste met een "z"-sleutel in
DEPAVRIJ, verdeelt de rest over DEPAKEY (A sleutels per blok van 240) en maakt de index DEPAKIR (512 per
record). DEPAKEY, DEPAVRIJ en DEPAKIR (D57) gaan naar de werkkopie; het hulpbestand KLIKEY0 (D1A) wordt niet
nagebootst. Daarna terug naar het menu (zoals op de Wang, zonder te wachten).
"""
from .. import config
from ..gemeen import cnv, druk_return, wnum
from ..platters import open_platter, schrijf_reeks
from ..relaties import dc, relatie, schrijf_relatie
from ..wangbestand import pack, unpack
from .haalkli1 import FF, N0, Teller, _adres_key, splits
from .haallev import zonder_spaties

AK0, AB0 = 240, 512
P1, P2 = 39001, 69999


def _klant(h5):
    """OPHALEN KLANT VIA KLANTNR (2960): (record of None, H0)."""
    if h5 < 20000:
        return relatie(h5, "D19", 10000), 1
    if 21999 < h5 < 36999:
        return relatie(h5, "D17", 4000), 2
    return relatie(h5, "D14", -10000), 3


def _k2(k):
    return pack([int(k * 10 + 1e-7)], 6, False)


def _tel_key(s2, k2):
    """TELEFOON-key (1290-1300): CONVERT S(2) TO S$,(##########); begint S$ met 00, dan vanaf het 2de cijfer."""
    s = cnv(s2, "##########").replace(" ", "0")
    deel = s[1:11] if s[:2] == "00" else s[:10]
    return N0 + deel.ljust(10).encode("latin-1") + k2


def _hoofd_klein(n1):
    """1490: 1ste teken hoofdletter, 2de (of 3de na een punt) kleine letter."""
    i8 = ord(n1[:1] or " ")
    c9 = n1[2:3] if n1[1:2] == "." else n1[1:2]
    i9 = ord(c9 or " ")
    return 64 < i8 < 91 and 96 < i9 < 123


class Haaldepa:
    def __init__(self, t):
        self.t = t
        self.tel = Teller()
        self.t0 = int(config.station().get("terminal", 1))
        self.keys = []
        self.terminals = [bytes(x).decode("latin-1").rstrip() if isinstance(x, (bytes, bytearray)) else ""
                          for x in dc("D11", "TERMINAL")[:20]]

    def vraag(self):
        t = self.t
        while True:
            t.cls()
            t.at(2, 10).p("OPHALEN VAN DEPANNAGEKEYS ")
            if t.invoer("(OK=RETURN / 0=EINDE) : ", 1) == "0":
                return None
            while True:
                while True:
                    t.at(4, 10)
                    b = t.getal("BEZETTE DEPANNAGE KLANTEN VRIJ MAKEN (NEE=2 / JA=1 / EINDE=0) : ", 1)
                    if isinstance(b, (int, float)):
                        break
                if b == 0:
                    break
                if b not in (1, 2):
                    continue
                if b == 2:
                    return 2, 2
                while True:
                    t.at(6, 10)
                    b0 = t.getal("DEPANNAGE KLANTEN ZONDER BONS WISSEN (JA=1 / NEE=0) : ", 1, leeg=0)
                    if isinstance(b0, (int, float)):
                        break
                if b0 in (1, 2):
                    return 1, int(b0)
            # b = 0: terug naar 470

    def bewaar(self, r, reden):
        """WEGSCHRIJVEN KLANT (3070): STR(N$(3),30,1)="z"."""
        n3 = bytes(r["N_ruw"][3])
        r["N_ruw"][3] = n3[:29] + b"z" + n3[30:]
        schrijf_relatie(r, reden, "D14", -10000)

    def depannage(self, b, b0):
        t, tel = self.t, self.tel
        j01 = 1
        for i in range(P1, P2 + 1):
            r = relatie(i, "D14", -10000)
            if r is None:
                t.p("")
                t.p("K: 0")
                t.p("I: " + wnum(i))
                t.invoer("FOUT IN KLANTNR : ", 1)
                continue
            if i % 100 == 0:
                t.at(20, 0, 80).p(wnum(r["K"]))
            n3 = bytes(r["N_ruw"][3])
            if n3[29:30] != b"z" and b == 1:  # VRIJMAKEN EN TERUGSCHRIJVEN DEPANNAGE KLANT (2200)
                try:
                    t8 = unpack(n3[29:30], 2)[0]
                except (ValueError, IndexError):
                    t8 = 0
                if t8 != self.t0:
                    tekst = f"DEP KL {wnum(int(r['K']))} BEZET DR TERM :{wnum(t8)}"
                    if 1 <= t8 <= 19:
                        tekst += f"({self.terminals[t8 - 1]}) - DRUK RETURN: "
                    t.p("")
                    t.invoer(tekst, 1)
                self.bewaar(r, f"HAALDEPA vrijmaken {i}")
                tel["t"] += 1
            n1 = bytes(r["N_ruw"][1]).decode("latin-1")
            if n1[:1] == "z":
                j01 += 1
                if j01 > 1000:
                    continue
            p = r["P"]
            if not (p[6] or p[7] or p[9]) and b0 != 2 and round(r["K"] % 1, 6) != 0:
                t.p(wnum(r["K"]))
                for k in (1, 2, 3):
                    t.p(bytes(r["N_ruw"][k]).decode("latin-1").rstrip(" ") or " ")
                if t.invoer("MAG KLANT GESCHRAPT WORDEN(JA=1/NEE=0) : ", 1, "0") == "1":
                    r["S"] = [None] + [0] * 6
                    r["P"] = [None] + [0] * 10
                    r["C"] = [None] + [0] * 8
                    r["N_ruw"][1] = b"z".ljust(30)
                    for k in (2, 3, 4):
                        r["N_ruw"][k] = b".".ljust(30)
                    r["K"] = float(int(r["K"]))
                    r["T"] = b".".ljust(32) + bytes(r["T"])[32:]
                    self.bewaar(r, f"HAALDEPA klant {i} geschrapt")
            self.keys_klant(r)

    def keys_klant(self, r):
        tel = self.tel
        k2 = _k2(r["K"])
        n = [None] + [bytes(x).decode("latin-1") for x in r["N_ruw"][1:4]]
        n1 = zonder_spaties(n[1][:12].ljust(15))
        self.keys.append(N0 + n1[:10].encode("latin-1", "replace") + k2)
        tel["naam"] += 1
        a = _adres_key(n[2], n[3], k2)
        if a:
            self.keys.append(a)
            tel["adres"] += 1
        if r["S"][2]:
            self.keys.append(_tel_key(r["S"][2], k2))
            tel["telnr"] += 1

    def werkbons(self):
        t, tel = self.t, self.tel
        p = open_platter("D58")
        for i in range(1, 42000):
            if i % 500 == 0:
                t.at(20, 0, 80).p("w" + wnum(i))
            try:
                w, _ = p.waarden(i + 2000)
            except ValueError:
                continue
            k = unpack(bytes(w[7]), 10)
            if len(k) < 5 or k[4] == 0:
                continue
            r, h0 = _klant(int(k[4]))
            if r is None:
                continue
            k2 = _k2(r["K"])
            w4 = bytes(w[4]).decode("latin-1")
            if w4.rstrip(" ") in (".", "") or len(w4.rstrip(" ")) < 2 or w4[:2] == "id":
                continue
            if h0 == 1 and w4 == bytes(r["N_ruw"][4]).decode("latin-1"):
                continue
            n1 = zonder_spaties(w4[:12].ljust(15))
            if not _hoofd_klein(n1):
                continue
            self.keys.append(N0 + n1[:10].encode("latin-1", "replace") + k2)
            tel["opst"] += 1

    def run(self):
        t = self.t
        keuze = self.vraag()
        if keuze is None:
            return
        b, b0 = keuze
        t.p("VULLEN KLIKEY0 - FILE MET FF")
        self.depannage(b, b0)
        tel = self.tel
        t.p("AANTAL KEYS OP BASIS DEPANNAGE KLANTEN : " + wnum(len(self.keys)))
        self.werkbons()
        if len(self.keys) > AB0 * AK0:
            druk_return(t, "TE VEEL ADRES OPST KEYS (DRUK RETURN): ", 21, 0)
            return
        t.p("")
        t.p("")
        t.p("MAX AANTAL KEYS " + wnum(AK0 * AB0))
        t.p("AANTAL BEZETTE DEPANNAGE KLANTEN: " + wnum(tel["t"]))
        t.p("TOTAAL AANTAL KEYS : " + wnum(len(self.keys)))
        res = splits(sorted(self.keys), AB0)
        if res is None:
            druk_return(t, "GEEN PLAATS MEER VOOR DEPANNAGE KEYS (DRUK RETURN): ", 21, 0)
            return
        depakey, vrij, kir, a = res
        schrijf_reeks("D57", "DEPAVRIJ", vrij, "SPLITSD")
        schrijf_reeks("D57", "DEPAKEY", depakey, "SPLITSD")
        schrijf_reeks("D57", "DEPAKIR", kir, "SPLITSD")
        t.p(wnum(a) + " KEYS OP " + wnum(AK0))


def start(t, d):
    Haaldepa(t).run()
