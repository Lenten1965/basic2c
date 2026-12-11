"""
BH 35 - BINNENKOMENDE CODA FILE (NEWFLOP5, D52, "NEWFLOP5-D52 - NR 35 -MENU.BH - NIEUWE LAY OUT 14/3/07").

Zoals global5:
  * RETURN: een nieuw CODA-bestand (J:\\CODA-IN\\<jaar>\\CODAnnn.COD, hier in de SERVER2012-kopie) wordt naar de
    eerste vrije DA-zone van D18 (27000/28000/29000/30000, eerste record "1" = afgewerkt) gekopieerd
    (128 tekens per record, 2 sectoren per record), afgedrukt (PDF) en daarna eventueel verwerkt;
  * NR(27/28/29/30000): verwerken: per opname 2.1 met OGM (fact nr + klant nr) de betaling boeken op de
    uitgaande factuur (D23: betaaldatum = datum van het CODA-bestand, betaalcode 2, saldo), de klant (D19:
    S(6), C(8), C(2) volgens de vervallen facturen) en het financieel dagboek (FINBKA0/1: lijn code 34,
    gesplitst per 99.999,99, B(40) - bedrag); bij discount ook rekening 200 (D19 31200) en een lijn code 63.
    Een verwerkte opname krijgt "0" als eerste teken; als alles verwerkt is wordt de zone als afgewerkt
    geboekt (het eerste record krijgt dan, zoals in global5, de inhoud van de eindopname met "1" vooraan);
  * 3 = OGM-bedrag (B(40)) bijstellen, 4 = zone als afgewerkt boeken, 5 = UITFCBT0, 6 = CODA-bestand op
    het scherm tonen (via DA-zone 31000).
Niet nagebootst: het bezet zetten van het dagboek (B(39)) en van de klant, de printerkeuze (alles gaat naar
PDF). Zoeken op naam gebruikt de huidige KLIKEY-sleutels (zie ANOMALIEN.md).
"""
import os
import re

from .. import config
from ..gemeen import druk_return, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_da_reeks, schrijf_dc
from ..relaties import dc, telnr
from ..wangbestand import pack, unpack
from .uitfcbt0 import _b2e, _btw, _e2b
from .uitreks5 import Druk, change, dagnr

E1 = 1      # bedragen in euro
D9 = 1
E6 = 1      # bankfile in euro
P1_S = "€-###,###.##"
C3_S = [None] + [s[:20] for s in (
    "      ", "Klant best opdr", "Reserve", "Eigen fakturatie(huurders)", "Reserve", "Reserve",
    "Dossier bij advocaat", "Adres verkeerd", "Klant bestaat niet meer", "Klant failliet", "Geen korting",
    "Betaling norm 30 dagen", "Betaling 60 dagen", "Betaling 90 dagen", "   ", "   ",
    "Alleen lev mits cont betaling", "Nooit leveren(moeilijk)", "Weigert vorige fact te betalen",
    "Geen cheques aanvaarden")]
C13_S = [None, "  ", "2% cont", "3% cont", "  ", "  "]
L01 = "*" * 62
L2 = "_" * 62
I2820 = "#### ! ##,##,##! #############.###! #####!"
I2830 = "#####! ############################"
I2910 = ("#### ####! ################! ##,##,##! #! #############.###! ##########################! "
         "##########################! ##.###")
ZONES = (27000, 28000, 29000, 30000)


def _bron(regel):
    """Teksten tussen aanhalingstekens van een regel van de NEWFLOP5-bron (firmagegevens staan niet in de code)."""
    pad = os.path.join(config.BRON_MAP, "SRC", "D52", "NEWFLOP5.TXT")
    try:
        with open(pad, encoding="latin-1") as f:
            for r in f:
                if r.startswith(regel + " "):
                    return re.findall(r'"([^"]*)"', r)
    except OSError:
        pass
    return []


_V = (_bron("1350") + ["", "", ""])[:3]
B1_S = _V[0][:9]                       # DIM B1$9
R1_S = [None, _V[1], _V[2]]            # rekeningnummer (oud / IBAN)
N7_S = (_bron("2230") + [""])[0]      # naam van de firma in de beginopname


class _Stop(Exception):
    pass


def _s(r, a, n=1):
    """STR(B7$(),a,n)."""
    return r[a - 1:a - 1 + n].decode("latin-1")


def _dmj(d):
    """DATUM CONVERTEREN NAAR TEKST (11440)."""
    s = f"{int(d):6d}"
    return s[:2] + "-" + s[2:4] + "-" + s[4:6]


def _rest(r, k):
    return (24 - r) * 80 - k


class Newflop5:
    def __init__(self, t, d, d1):
        self.t, self.d, self.d1 = t, d, d1
        f2 = d1 // 100 * 10 ** 4 + (2000 if d1 % 100 < 80 else 1900) + d1 % 100
        self.nd = f"{f2 % 10 ** 4:04d}"
        self.p2 = dagnr(d1)
        self.b_naam, self.a4 = ("FINBKA0", 24900) if d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.b = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        self.b9t = _btw()
        self.a0 = [x.decode("latin-1") if isinstance(x, bytes) else str(x) for x in dc("D18", "VERKGR")]
        self.h = {}
        self.y2 = "CODA"
        self.f4 = ""
        self.x2 = []
        self.d2 = 0
        self.l0 = 2

    # ------------------------------------------------------------------ algemeen
    def ch(self, n5, sector, sleutel):
        """CHANGE, telkens een nieuwe sector (W0..W5)."""
        if self.h.get(sleutel) != sector:
            change(n5, sector, "NEWFLOP5")
            self.h[sleutel] = sector

    def stop(self, tekst=""):
        raise _Stop(tekst)

    def bewaar_b(self):
        schrijf_dc("D18", self.b_naam, [float(x) for x in self.b[1:41]], f"NEWFLOP5 {self.b_naam}")

    def rec(self, sector):
        """DATA LOAD DA T#8,(sector) B7$()."""
        v, _ = open_platter("D18").waarden(sector)
        return b"".join(bytes(x) for x in v)[:128].ljust(128)

    def bewaar_rec(self, sector, r):
        schrijf_da("D18", sector, [bytes([c]) for c in r], "NEWFLOP5 CODA")

    # ------------------------------------------------------------------ menu (1360)
    def menu(self):
        t = self.t
        while True:
            t.cls()
            t.pl("BANKBESTANDEN- Y2K - (BEDRAGEN BANK IN EURO !!!)")
            t.pl("")
            t.pl("NIEUWE CODA FILE VERWERKEN= RETURN")
            t.pl("                             ")
            t.pl("INBR OGM BEDRAGEN         = 3")
            t.pl("FILE ALS AFGEWERKT BOEKEN = 4")
            t.pl("BETALINGEN INBRENGEN      = 5")
            t.pl("DISPLAY CODA FILE         = 6")
            t.pl("BESTAANDE FILE VERWERKEN  = NR(27/28/29/30000)")
            t.pl("")
            t.pl("0=EINDE")
            while True:
                t.at(11, 0, 80)
                l0 = t.getal("WELKE JOB : ", 6, leeg=2)
                if not isinstance(l0, (int, float)):
                    continue
                self.l0 = l0
                if l0 in (0, 2, 3, 4, 5, 6) or l0 in ZONES:
                    break
            if l0 == 0 or l0 == 5:
                self.bewaar_b()  # VRIJMAKEN FIN DB (8150)
                return l0
            t.at(12, 0)
            if l0 == 2:
                self.nieuw()
            elif l0 == 3:
                self.ogm_bedrag()
            elif l0 == 4:
                self.afgewerkt()
            elif l0 == 6:
                self.toon_file()
            else:
                self.m0 = int(l0)
                self.l8 = self.m0
                if self.verwerken():
                    self.lijst_en_verwerken()

    def ogm_bedrag(self):
        """INBRENGEN OGM BEDRAG (1440)."""
        t = self.t
        g5 = self.b[40]
        while True:
            t.at(13, 0).pl("HUIDIG - OGM BEDRAG : ", g5, " EURO")
            t.pl("")
            b7 = t.getal("NIEUW - OGM BEDRAG  : ", 12, leeg=0)
            if isinstance(b7, (int, float)):
                break
        self.b[40] = self.b[40] + b7
        self.bewaar_b()

    def afgewerkt(self):
        """FILE ALS AFGEW BOEKEN (7740)."""
        t = self.t
        while True:
            s09 = 0
            t.at(13, 0, 80)
            l0 = t.getal("WELKE FILE (27/28/29/30000) - EINDE=0 : ", 6)
            if not isinstance(l0, (int, float)):
                continue
            if l0 == 0:
                return
            if l0 < 27000 or l0 > 30000:
                continue
            l0 = int(l0)
            l8 = l0
            r = self.rec(l8)
            t.at(15, 0, _rest(15, 0)).p("FILE GEG : ", "FILE", l8).p(" " * (16 - (11 + 4 + len(wnum(l8))) % 16)
                                                                      if (11 + 4 + len(wnum(l8))) % 16 else "")
            t.p("DATUM : ", _s(r, 59, 6)).pl("").pl("")
            if r[:1] == b"1":
                t.pl("FILE IS REEDS ALS AFGEWERKT GEBOEKT")
                continue
            while True:
                l8 += 2
                r = self.rec(l8)
                if r[:1] == b"0":
                    continue
                if r[:1] != b"9":
                    s09 = 1
                break
            if s09:
                t.pl("FILE BEVAT NOG INFO")
                x = t.invoer("MAG DEZE FILE ALS AFGEWERKT AANZIEN WORDEN - JA/NEEN : ", 4, "NEEN")
                if x != "JA":
                    t.pl("").pl("FILE NIET AFGEWERKT")
                    continue
            self.bewaar_rec(l0, b"1" + r[1:])
            t.pl("FILE AFGEWERKT")
            return

    # ------------------------------------------------------------------ nieuwe CODA file (1550)
    def nieuw(self):
        t = self.t
        l0 = 27000
        while True:
            if self.rec(l0)[:1] == b"1":
                break
            t.p("FILE ", l0, "NOG NIET AFGEWERKT (DRUK RETURN) : ")
            t.invoer(None, 4)
            t.pl("")
            l0 += 1000
            if l0 >= 31000:
                t.p("GEEN VRIJE PLAATS VOOR FILE OP 2200 (DRUK RETURN) : ")
                t.invoer(None, 4)
                return
        t.cls()
        t.at(2, 30).p("PRINTER : PDF")
        self.m0 = l0
        if self.y2 == "CODA":
            self.lijst_dir()
            y02 = self.y2
            while True:
                t.at(4, 0)
                y = t.invoer("GEEF NAAM CODA BESTAND TE VERWERKEN (EINDE=0 / ANDERE PRINTER=-1): ", 12, self.y2)
                self.y2 = y[:12]
                if y[:1] == "0":
                    self.y2 = "CODA"
                    return
                if y[:2] == "-1":
                    continue
                if y[:4] != "CODA":
                    continue
                self.f4 = y
                if self.bestaat(self.f4):
                    break
                t.pl("").p("CODA FILE ", self.f4, " NIET AANWEZIG OM TE VERWERKEN (DRUK RETURN): ")
                t.invoer(None, 4)
                self.y2 = y02
        else:
            # Volgende coda file ophalen (1890)
            n = len(self.f4)
            if n - 8 <= 0:
                self.stop("fout in filenaam")
            try:
                f4 = int(self.f4[4:n - 4])
            except ValueError:
                self.stop("fout in filenaam")
            f5 = str(f4 + 1)
            self.f4 = (self.f4[:4] + f5 + self.f4[4 + len(f5):])[:16].rstrip()
            if not self.bestaat(self.f4):
                while True:
                    t.at(4, 10)
                    y = t.getal("GEEN CODA-BESTAND MEER OM TE VERWERKEN (DRUK RETURN) : ", 4, leeg=0)
                    if isinstance(y, (int, float)):
                        break
                self.y2 = "CODA"
                return
            t.cls()
            while True:
                t.at(4, 10)
                y = t.getal("CODABESTAND: " + self.f4 + " WORDT NU VERWERKT (0=EINDE) : ", 4, leeg=1)
                if isinstance(y, (int, float)):
                    break
            if y != 1:
                self.y2 = "CODA"
                return
        self.kopieer(self.m0)
        self.lijst_en_verwerken()

    def lijst_dir(self):
        """BEPALEN VAN LAATSTE CODA-FILE OP SCHIJF (8200/9010): dir J:\\coda-in\\<jaar>\\CODA*.COD /OD."""
        map_ = config.server_pad("CODA-IN", self.nd)
        try:
            namen = [n for n in os.listdir(map_) if n.upper().startswith("CODA") and n.upper().endswith(".COD")]
        except OSError:
            namen = []
        namen.sort(key=lambda n: os.path.getmtime(os.path.join(map_, n)))
        self.x2 = [n[:12].rstrip() for n in namen][:400]
        if self.x2:
            self.y2 = self.x2[-1]

    def bestaat(self, f4):
        """CONTROLE OP BESTAAN FILE-NAAM (10020)."""
        f4 = f4.rstrip()
        return any(x.startswith(f4) for x in self.x2)

    def kopieer(self, l0):
        """BESTAND COPIEREN NAAR DA-ZONE (10180)."""
        t = self.t
        pad = os.path.join(config.server_pad("CODA-IN", self.nd), self.f4)
        try:
            with open(pad, "rb") as f:
                inhoud = f.read()
        except OSError:
            self.stop("FOUT BIJ OPENEN " + self.f4)
        eerste = inhoud[:256]
        if not eerste:
            self.stop("FOUT IN LEZEN DOS-FILE - RECORDLENGTE=0")
        if b"\r\n\x1a" in eerste:
            self.stop("FOUT - FILE BEVAT SLECHTS 1 RECORD")
        p = eerste.find(b"\r\n")
        c0 = p if p >= 0 else -1
        t.pl("REC:", c0)
        if c0 != 128:
            t.pl("FOUT : RECORDLENGTE<>128 - NIET MOGELIJK BIJ CODA FILE")
            self.stop()
        y5 = c0 + 2
        j2, h9 = 1, 0
        schrijf = {}
        pos = 0
        while pos + y5 <= len(inhoud):
            r = inhoud[pos:pos + 128]
            pos += y5
            # WEGSCHRIJVEN DATA IN DA (8260)
            if not 27000 <= l0 <= 31999:
                self.stop("FOUT SECTORADRES")
            bewaar = True
            if h9:
                bewaar = False
                if r[:1] == b"0":
                    if _s(r, 35, 16) != N7_S or _s(r, 72, 11)[:9] != B1_S:
                        self._schrijf(schrijf)
                        self.fout("FILE BEHOORT NIET AAN ONZE FIRMA")
                elif r[:1] == b"1":
                    self.controle_rek(r, schrijf)
                else:
                    h9 = 0
                    l0 -= 2
                    if not 27000 <= l0 <= 31999:
                        self.stop("FOUT SECTORADRES")
                    bewaar = True
            if bewaar:
                t.pl("SECT : ", j2, " WORDT GEST.")
                schrijf[l0] = r
                l0 += 2
            if r[:2] == b"21":
                j2 += 1
            if r[:1] == b"9":
                h9 = 1
        self._schrijf(schrijf)
        self.l8 = self.m0

    def _schrijf(self, schrijf):
        if schrijf:
            schrijf_da_reeks("D18", [(s, [bytes([c]) for c in r]) for s, r in sorted(schrijf.items())],
                             f"NEWFLOP5 {self.f4}")
            schrijf.clear()

    def controle_rek(self, r, schrijf=None):
        """Opname '1': rekeningnummer controleren (2330/8480)."""
        c = _s(r, 2)
        if c == "0":
            r7, srt1 = _s(r, 6, 12), 1
        elif c == "2":
            r7, srt1 = _s(r, 6, 16), 2
        else:
            if schrijf is not None:
                self._schrijf(schrijf)
            self.fout("VERKEERD REKENING NR")
        if r7 != R1_S[srt1]:
            if schrijf is not None:
                self._schrijf(schrijf)
            self.fout("VERKEERD REKENING NR")

    def fout(self, tekst):
        """FOUT OPVANG (3910-3970): melding, STOP."""
        self.stop(tekst)

    # ------------------------------------------------------------------ afdrukken (2050)
    def lijst_en_verwerken(self):
        while True:
            self.afdrukken()
            t = self.t
            while True:
                l5 = t.getal("GEGEVENS NU VERWERKEN=RETURN/LATER=1? ", 4, leeg=0)
                if isinstance(l5, (int, float)):
                    break
            if l5 == 1:
                return
            if not self.verwerken():
                return

    def beginopname(self, l8):
        """Beginopname '0' en opname '1' lezen en controleren (2110-2350). Geeft de sector van opname 1."""
        r = self.rec(l8)
        if r[:1] != b"0":
            self.fout("BEGINOPNAME RECORD VERKEERDE STRUCTUUR")
        self.n7 = _s(r, 35, 16)
        self.d7 = int(_s(r, 6, 6)) if _s(r, 6, 6).strip().isdigit() else 0
        self.p7, self.t7, self.v7 = _s(r, 12, 3), _s(r, 15, 2), _s(r, 128)
        self.l7 = l8
        if self.n7 != N7_S or _s(r, 72, 11)[:9] != B1_S:
            self.fout("FILE BEHOORT NIET AAN ONZE FIRMA")
        l8 += 2
        r = self.rec(l8)
        if r[:1] != b"1":
            self.fout("FOUT IN CODA FILE STRUCTUUR")
        self.controle_rek(r)
        self.r7 = _s(r, 6, 16) if _s(r, 2) == "2" else _s(r, 6, 12)
        return l8

    def afdrukken(self):
        """Printen gegevens (2050-3780)."""
        l8 = self.beginopname(self.l8)
        o = Druk()
        o.t("\x0e", wnum(self.d7)).komma()
        o.t("BINNENK BET", wnum(self.l7)).komma()
        o.p("    ", self.f4)
        o.t(self.p7.rstrip()).komma()
        o.t(self.r7.rstrip()).komma()
        o.p(self.n7.rstrip())
        o.p(L01 + L01)
        o.p(pu(I2910, "NR", " ", "KENNR,REFNR", "DATUM", "C", "BEDRAG", ".   ", "OGM", "FACT"))
        o.p(pu(I2910, "NR", " ", "IBAN OPDR", ".", ".", "BIC", "NAAM", "STRAAT+NR", "KLNR"))
        g3, l09 = 0.0, 0
        f1 = f2 = r8 = r9 = n8 = ""

        def regel():
            nonlocal l09
            l09 += 1
            if l09 >= 34:
                l09 = 0
                o.hx("\x0c")
                o.hx("\n\n")

        while True:
            l8 += 2
            r = self.rec(l8)
            k = r[:2]
            if r[:1] == b"0":
                continue
            if r[:1] == b"9":
                break
            if k == b"21":
                if _s(r, 7, 4) == "0000":
                    continue
                g2 = int(_s(r, 33, 15)) / 10 ** 3
                g3 += g2
                f1, f2 = _s(r, 66, 5), _s(r, 71, 5)
                o.p(L2 + L2)
                o.p(pu(I2910, _s(r, 3, 4), _s(r, 7, 4), _s(r, 11, 13), _s(r, 48, 6), _s(r, 57), g2, ".",
                       _s(r, 66, 12), f1))
                regel()
            elif self.v7 != "2":
                if k == b"23":
                    r8, r9, n8 = _s(r, 11, 16), ".", _s(r, 48, 26)
                    o.p(pu(I2910, _s(r, 3, 4), _s(r, 7, 4), r8, ".", ".", r9, n8, _s(r, 74, 26), f2))
                    regel()
            elif k == b"22":
                r9 = _s(r, 99, 12)
            elif k == b"23":
                r8 = _s(r, 11, 16)
                if _s(r, 128) != "1":
                    o.p(pu(I2910, _s(r, 3, 4), _s(r, 7, 4), r8, ".", ".", r9, _s(r, 48, 26), _s(r, 74, 26), f2))
                    regel()
            elif k == b"31":
                n8 = _s(r, 44, 26)
                if _s(r, 126) != "1":
                    o.p(pu(I2910, _s(r, 3, 4), _s(r, 7, 4), r8, ".", ".", r9, n8, _s(r, 74, 26), f2))
                    regel()
            elif k == b"32":
                o.p(pu(I2910, _s(r, 3, 4), _s(r, 7, 4), r8, ".", ".", r9, n8, _s(r, 11, 26), f2))
                regel()
        b0 = pu("############.###", g3)
        o.p(L01 + L01)
        o.p(pu(I2910, " ", _s(r, 65, 4), _s(r, 61, 4), ".", ".", b0))
        o.p(L01 + L01)
        o.hx("\x0c")
        lever_af(self.t, o.wang().rapport("newflop5_" + self.f4.split(".")[0].lower(), formulier=0, kopies=1), 4)

    # ------------------------------------------------------------------ verwerken (4000)
    def verwerken(self):
        """VERWERKEN VAN GEGEVENS. Geeft True als er opnieuw afgedrukt moet worden (nog onverwerkte data)."""
        t = self.t
        m0 = self.m0
        l8 = m0
        s6 = 0
        r = self.rec(l8)
        if r[:1] == b"1":
            t.pl("FILE REEDS VERWERKT")
            return False
        self.d2 = int(_s(r, 6, 6)) if _s(r, 6, 6).strip().isdigit() else 0
        v7 = _s(r, 128)
        if _s(r, 35, 16) != N7_S or _s(r, 72, 11)[:9] != B1_S:
            self.fout("FILE BEHOORT NIET AAN ONZE FIRMA")
        s7 = 0
        while True:
            l8 += 2
            r = self.rec(l8)
            k = r[:2]
            if r[:1] == b"0":
                continue
            if r[:1] == b"9":
                break
            nieuw = None
            if k == b"21":
                if _s(r, 7, 4) == "0000":
                    continue
                nieuw, s7, onverwerkt = self.opname21(r)
                if onverwerkt:
                    s6 = 1
            elif k == b"23" or (v7 == "2" and k in (b"31", b"32")):
                if s7 == 0:
                    continue
                if k == b"23":
                    t.pl("REK NR KL:", _s(r, 11, 12))
                    t.pl("NAAM :", _s(r, 48, 26).rstrip())
                    if v7 == "1":
                        t.pl("STR :", _s(r, 74, 26).rstrip())
                nieuw = b"0" + r[1:]
            if nieuw is not None:
                self.bewaar_rec(l8, nieuw)
        if s6 == 1:
            t.cls()
            self.l8 = m0
            return True
        self.bewaar_rec(m0, b"1" + r[1:])
        return False

    def opname21(self, r):
        """Record 21 verwerken (4340). Geeft (nieuw record of None, S7, onverwerkt)."""
        t = self.t
        t.cls()
        t.p("BETALING NR: ", _s(r, 7, 4)).p(" " * 4).pl("  CODE : ", _s(r, 57))
        t.pl("")
        self.r21 = r
        try:
            b = int(_s(r, 33, 15)) / 10 ** 3
        except ValueError:
            self.stop("OGMBEDRAG ONJUIST")
        if _s(r, 57) not in ("5", "9"):
            self.fout("FOUT IN CODA FILE STRUCTUUR")
        try:
            o = int(_s(r, 66, 12))
        except ValueError:
            self.stop("OGM NR ONJUIST")
        g1 = o // 100 % 97
        if g1 == 0:
            g1 = 97
        if g1 != o % 100:
            t.pl("OGM NR ONJUIST")
            self.stop()
        f0, k0 = o // 10 ** 7, o // 100 % 10 ** 5
        self.k0 = k0
        t.p("KLIENTNR:", k0).p(" " * ((16 - (9 + len(wnum(k0))) % 16) % 16)).pl("FACT NR:", f0)
        if not (k0 == 0 or k0 > 19999 or f0 == 0 or f0 > 99999):
            self.f0 = f0
            if self.boeken(0) != 0:
                return b"0" + r[1:], 1, False
        # Opzoeken Klant & Opzoeken facturen (4760)
        while True:
            f0 = t.getal("FACTUURNR INBR/ZOEKEN KL=1/RET=VOLGENDE BETALING? ", 6, leeg=0)
            if not isinstance(f0, (int, float)):
                continue
            f0 = int(f0)
            if f0 == 0:
                return None, 0, True
            if f0 == 1:
                self.zoeken()
                continue
            t.cls()
            self.f0 = f0
            if self.boeken(1) == 0:
                return None, 0, True
            return b"0" + r[1:], 0, False

    # ------------------------------------------------------------------ klant / factuur
    def klant(self, nr):
        """OPHALEN KLANT (6240)."""
        self.L = int(nr) + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.kw = list(w)
        self.K = float(w[0])
        self.N = [None] + [bytes(x).decode("latin-1") for x in w[1:7]]
        self.N[3] = self.N[3][:29] + " "
        self.s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.p = [None] + unpack(bytes(w[6]), 6)[:10]
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        tt = bytes(w[8])
        self.t1 = [None] + unpack(tt[33:45], 12)[:2]
        self.e3 = int(unpack(tt[45:48], 2)[1])
        if self.e3 == 1:
            for u in range(3, 7):
                self.s[u] = self.s[u] / 100
        s1 = list(self.s)
        if self.e3 != E1:
            for v in range(3, 7):
                s1[v] = _b2e(s1[v]) if self.e3 == 0 else _e2b(s1[v])
        self.s1 = s1

    def klant_bewaar(self, met_change=True):
        """VRIJMAKEN / WEGSCHRIJVEN KLIENT (8060)."""
        if not 10000 <= self.L <= 29999:
            self.stop("KLIENTSECTOR FOUT")
        w = list(self.kw)
        n3 = self.N[3][:29].encode("latin-1")
        w[3] = n3 + b"z"
        s = list(self.s)
        if self.e3 == 1:
            for u in range(3, 7):
                s[u] = round(s[u] * 100)
        w[5] = pack(s[1:7], 9, True)
        w[7] = pack(self.cc[1:9], 2)
        schrijf_da("D19", self.L, w, f"NEWFLOP5 klant {int(self.K)}")
        if met_change:
            self.ch(9, self.L, "kl")

    def toon_klant(self):
        """DISPLAY VAN KLANT GEGEVENS (10930) met MASKER KLANTGEG (11260)."""
        t = self.t
        K, N, S, S1, P, C = self.K, self.N, self.s, self.s1, self.p, self.cc
        t.cls()
        t.kleur("groen")
        t.at(1, 10).p("NAAM---:", N[1].rstrip())
        t.at(1, 49).p("KLNR M. /W:" if int(K) > 21999 else "BTW nr----:")
        t.at(2, 10).p("STRAAT-:").at(2, 49).p("TEL. nr   :").at(3, 10).p("STAD---:").at(3, 49).p("FAX  nr   :")
        t.at(4, 10).p("ADR OPST:")
        t.at(4, 49).p("CUM vor jr:")
        t.at(5, 10).p("REK NR  :").at(5, 49).p("CUM lop jr:").at(6, 49).p("Ll LEV/DEP:")
        if int(K) < 4500:
            t.at(0, 16).p("---->  KLIENT PRIJSCD :")
        t.at(0, 49).p("Dat attest:")
        t.at(9, 0).kleur("olijf").p("SALDO   :").kleur("groen").at(9, 53).p("AANT UITREK:")
        t.kleur(None)
        t.at(0, 0).p(K)
        if int(K) < 4500:
            t.at(0, 39).p(C[4] % 10)
        t.at(0, 60).p(P[10] if P[10] == 0 else _dmj(P[10]))
        t.at(1, 18).p(N[1].rstrip()).at(1, 60)
        if S[1] == 0:
            t.p(S[1])
        else:
            t.p(("BE" + pu("#,###,###,###", int(C[6] / 10) * 10 ** 9 + S[1])).rstrip())
        t.at(2, 18).p(N[2].rstrip())
        t.at(2, 60).p(telnr(S[2]))
        t.at(3, 18).p(N[3][:29].rstrip())
        t.at(3, 60).p(telnr(self.t1[2]))
        t.at(4, 19).p(N[4][:23].rstrip())
        t.at(4, 60)
        if int(K) != 4499:
            t.p(pu(P1_S, S1[3]))
        t.at(5, 19).p(pu("###,#######,##", self.t1[1]))
        t.at(5, 60)
        if int(K) != 4499:
            t.p(pu(P1_S, S1[4]))
        t.at(6, 60).p(P[7])
        t.at(6, 67).p(" / ", P[9])
        c3 = int(C[3])
        if c3 != 0:
            if c3 > 20:
                z1 = c3 // 10 - 1
                z = c3 - z1 * 10 + 1
            else:
                z, z1 = c3 + 1, 1
        else:
            z = z1 = 1
        if z <= 0:
            z = 1
        if z1 <= 0:
            z1 = 1
        self.c03 = max(z - 1, 0)
        t.at(9, 9).kleur("olijf").p(pu(P1_S, S1[6])).kleur(None)
        t.at(9, 22).p((C3_S[z] if 1 <= z <= 20 else "").rstrip())
        if z1 > 1:
            t.p("(", (C13_S[z1] if 1 <= z1 <= 5 else "").rstrip(), ")")
        t.at(9, 65).p(C[2])
        if int(K) < 4500 and int(C[4] / 10) == 1:
            t.at(9, 70).kleur("olijf").p(" ALL IN ").kleur(None)

    def factuur(self, f1):
        """OPHALEN FACTUUR - NIEUWE STRUCTUUR (15610)."""
        l2, l6 = f1 // 4 + 10000, f1 % 4
        w, _ = open_platter("D23").waarden(l2)
        b = bytes(w[l6])
        fu1 = [None] + unpack(b[:30], 6)[:10]
        fu2 = [None] + unpack(b[30:60], 9, True)[:6]
        e4 = int(fu1[9]) % 10
        if e4 == 1:
            for u in (1, 2, 3, 6):
                fu2[u] = fu2[u] / 100
        self.fl2, self.fl6, self.fw = l2, l6, list(w)
        self.fu1, self.fu2, self.e4 = fu1, fu2, e4
        self.f6, self.f7, self.f8, self.f11 = fu2[6], int(fu1[5]), int(fu1[6]), int(fu1[7])
        self.f01, self.f02 = int(fu1[1]), int(fu1[2])
        fu3 = list(fu2)
        if E1 != e4:
            for u in (1, 2, 3, 6):
                fu3[u] = _b2e(fu3[u]) if e4 == 0 else _e2b(fu3[u])
        self.fu3 = fu3
        c8 = int(fu1[8])
        self.cc5 = (c8 // 10 ** 5 % 10, c8 // 10 ** 4 % 10, c8 // 10 ** 3 % 10, c8 % 100 or 17, c8 // 100 % 10)
        f2 = self.f02 // 100 * 10 ** 4 + (2000 if self.f02 % 100 < 80 else 1900) + self.f02 % 100
        b9 = 2 if f2 % 10 ** 4 * 100 + f2 // 10 ** 4 % 100 < 199601 else 1
        x1 = fu3[1] + fu3[2] + fu3[3]
        x5 = 0
        for c, v in zip(self.cc5[:3], fu3[1:4]):
            if c != 0:
                x5 += round(v * self.b9t[(b9 - 1) * 10 + c], 2)
        self.x1, self.x5, self.x06 = x1, x5, x1 + x5
        self.f06 = fu3[6]

    def toon_factuur(self):
        """DISPLAY FACTUUR GEG - NIEUWE STRUCTUUR (14690) met MASKER (11710)."""
        t = self.t
        c1, c2, c3, c4, c5 = self.cc5
        t.kleur("groen")
        t.at(11, 0, 80).box(1, 79, 11, 0)
        t.at(11, 1).p("FACT NR  :").at(11, 30).p("FAKT DAT : ")
        t.at(12, 0, _rest(12, 0)).p("1`BEDR+CD:").at(13, 0).p("2`BEDR+CD:").at(14, 0).p("3`BEDR+CD:")
        t.at(12, 30).p("TOT EXCL:").at(13, 30).p("TOT BTW :").at(14, 30).p("TOTAAL  :")
        t.at(12, 55).p("BET DT+CD: ").at(14, 55).p("SALDO    :")
        t.kleur(None)
        t.at(11, 11).p(self.fu1[1]).at(11, 41).p(_dmj(self.fu1[2])).at(11, 60)
        c4 = min(c4, 98)
        t.p((self.a0[c4 - 1] if 0 < c4 <= len(self.a0) else "")[:19].rstrip())
        for r, b, c in ((12, self.fu3[1], c1), (13, self.fu3[2], c2), (14, self.fu3[3], c3)):
            t.at(r, 10).p(pu(P1_S, b)).at(r, 24).p(c)
        t.at(12, 39).p(pu(P1_S, self.x1)).at(13, 39).p(pu(P1_S, self.x5)).at(14, 39).p(pu(P1_S, self.x06))
        t.at(12, 66).p(_dmj(self.fu1[4])).at(12, 77).p(c5)
        t.at(14, 65).hl().p(pu(P1_S, self.fu3[6])).hl(False)
        t.at(15, 0)

    def factuur_bewaar(self):
        """BOEKEN BETALING - NIEUWE STRUCTUUR (14920) + WEGSCHR. UITG. FACT (14460)."""
        fu1, fu2 = list(self.fu1), list(self.fu2)
        if self.e4 == 1:
            for u in (1, 2, 3, 6):
                fu2[u] = round(fu2[u] * 100)
        w = list(self.fw)
        w[self.fl6] = pack(fu1[1:11], 6) + pack(fu2[1:7], 9, True)
        schrijf_da("D23", self.fl2, w, f"NEWFLOP5 factuur {int(fu1[1])}")
        self.ch(23, self.fl2, "fu")

    # ------------------------------------------------------------------ boeken (6400)
    def boeken(self, k1):
        """BOEKEN BETALING FACTUUR. k1=0: OGM, k1=1: factuurnr ingegeven. Geeft J0 (0 = niet geboekt)."""
        t = self.t
        f0 = self.f0
        self.factuur(f0)
        if not (self.f7 == 0 or self.f7 > 19999):
            self.klant(self.f7)
            self.toon_klant()
            k1 = int(self.K) if k1 == 0 else self.k0
            self.toon_factuur()
        if not (self.f7 == 0 or self.f7 > 19999) and f0 == self.f01 and k1 == self.f7:
            return self.betaling()
        t.pl("FACTUUR NIET VAN KLIENT")
        if not (self.f7 == 0 or self.f7 > 19999):
            self.klant_bewaar()
        return 0

    def betaling(self):
        t = self.t
        r = self.r21
        s1 = int(_s(r, 33, 15)) / 10 ** 3
        b = s1
        if E6 != self.e4:
            b = _b2e(b) if self.e4 == 1 else _e2b(b)
        v = self.f6 - b
        if abs(v) >= 1e-9:
            while True:
                t.at(16, 0).p("BETAALD BEDRAG : ", pu(P1_S, s1))
                t.at(17, 0).p("VERSCHIL       : ", pu(P1_S, self.f06 - s1))
                if self.f06 == 0:
                    while True:
                        t.at(19, 0)
                        j0 = t.getal("FACTUUR REEDS BETAALD (DRUK RETURN) : ", 12, leeg=0)
                        if isinstance(j0, (int, float)):
                            break
                    self.klant_bewaar()
                    return 0
                while True:
                    t.at(19, 0)
                    j0 = t.getal("FOUT=0/GEDEELT BET=1/DISCONT=BEDR : ", 12, leeg=2)
                    if isinstance(j0, (int, float)):
                        break
                if j0 == 0:
                    self.klant_bewaar()
                    return 0
                if j0 == 1:
                    v = 0
                    break
                if abs(j0 - (self.f06 - s1)) < 1e-9:
                    v = self.f6 - b
                    b = self.f6
                    break
        else:
            v = 0
        # Boeken betaling (6790)
        c = 2
        self.fu1[4] = self.d2
        self.fu1[8] = int(self.fu1[8]) // 10 ** 3 * 10 ** 3 + int(self.fu1[8]) % 100 + c * 100
        self.fu2[6] = round(self.fu2[6] - b, 10)
        self.factuur_bewaar()
        s2 = b
        if self.e4 != self.e3:
            s2 = _b2e(s2) if self.e3 == 1 else _e2b(s2)
        self.s[6] = round(self.s[6] - s2, 10)
        s9 = self.vervallen()
        if self.cc[8] == 0:
            self.cc[8] = 1
        if s9 != 1:
            self.cc[2] = 0
        self.klant_bewaar()
        # BIJBOEKEN FINANCIEEL DAGBOEK (6940)
        s3 = b if self.e4 == D9 else (_b2e(b) if D9 == 1 else _e2b(b))
        v3 = v if self.e4 == D9 else (_b2e(v) if D9 == 1 else _e2b(v))
        mb2 = round(s3 - v3, 10)
        while True:
            if abs(mb2) > 99999.99:
                mb0 = (1 if mb2 > 0 else -1) * 99999.99
                mb1 = round(mb2 - mb0, 10)
            else:
                mb0, mb1 = mb2, 0
            self.b[40] = round(self.b[40] - mb0, 10)
            self.lijn(34 if self.f0 else 59, mb0)
            if mb1 == 0:
                break
            mb2 = mb1
        if v != 0:
            self.discount(v, v3)
        return 2

    def vervallen(self):
        """OPZOEKEN VERVALLEN FACTUREN (15670/15820)."""
        s9 = 0
        if abs(self.s[6]) < .1:
            return s9
        f1 = int(self.p[2])
        for _ in range(100000):
            l2, l6 = f1 // 4 + 10000, f1 % 4
            w, _ = open_platter("D23").waarden(l2)
            bb = bytes(w[l6])
            fu1 = [None] + unpack(bb[:30], 6)[:10]
            fu2 = [None] + unpack(bb[30:60], 9, True)[:6]
            f6 = fu2[6] / 100 if int(fu1[9]) % 10 == 1 else fu2[6]
            f8 = int(fu1[6])
            if abs(f6) >= .1:
                v03 = self.p2 - dagnr(int(fu1[2])) + 1
                d03 = 60 if self.c03 == 12 else 90 if self.c03 == 13 else 30
                if v03 >= d03 + 30:
                    s9 = 2 if (s9 == 0 or s9 == 2) and f6 < 0 else 1
                if s9 == 1:
                    break
            if f8 == 0:
                break
            f1 = f8
        return s9

    def lijn(self, x4, x5):
        """OPHALEN NIEUWE LIJN FIN DB (7550) + WEGSCHRIJVEN LIJN FIN DB (7620/7660)."""
        bb = self.b
        l7 = int(bb[3]) % 1000 // 10 + self.a4
        l9 = int(bb[3]) % 10
        velden, _ = open_platter("D18").waarden(l7)
        velden = list(velden)
        d = [None, bb[3], self.f0, self.d2, x4, x5, D9]
        bb[3] += 1
        if D9 == 1:
            d[5] = round(d[5] * 100)
        self.bewaar_b()
        velden[l9] = pack(d[1:7], 7, True)
        schrijf_da("D18", l7, velden, f"NEWFLOP5 {self.b_naam} lijn {int(d[1])}")
        self.ch(8, l7, "fin")

    def discount(self, v, v3):
        """BIJBOEKEN REKENING DISCOUNT 200 / BIJBOEKEN VORIGE NOTA (7110-7490)."""
        bb = self.b
        n = int(bb[2])
        l2, l4 = n // 5 + 23000, n % 5
        ov, _ = open_platter("D18").waarden(l2)
        ov = list(ov)
        o = [None, bb[2], self.d2, self.f0, v3, self.d2, 0, 21200, 21200, D9, 0, 0, 0]
        if D9 == 1:
            o[4] = round(o[4] * 100)
        ov[l4] = pack(o[1:13], 7, True)
        schrijf_da("D18", l2, ov, f"NEWFLOP5 onkostlijn {n}")
        self.ch(8, l2, "onk")
        m2 = 31200
        rw, _ = open_platter("D19").waarden(m2)
        rw = list(rw)
        s = [None] + unpack(bytes(rw[5]), 9, True)[:6]
        p = [None] + unpack(bytes(rw[6]), 6)[:10]
        c = [None] + unpack(bytes(rw[7]), 2)[:8]
        e7 = int(unpack(bytes(rw[8])[45:48], 2)[1])
        if e7 == 1:
            for u in range(3, 7):
                s[u] = s[u] / 100
        if p[3] != 0:
            q = int(p[3])
            l2_, l4_ = q // 5 + 23000, q % 5
            pv, _ = open_platter("D18").waarden(l2_)
            pv = list(pv)
            po = [None] + unpack(bytes(pv[l4_]), 7, True)[:12]
            po[8] = bb[2]
            pv[l4_] = pack(po[1:13], 7, True)
            schrijf_da("D18", l2_, pv, f"NEWFLOP5 onkostlijn {q}")
            self.ch(8, l2_, "onk2")
        v4 = v if e7 == self.e4 else (_b2e(v) if e7 == 1 else _e2b(v))
        s[4] = round(s[4] + v4, 10)
        if c[8] == 0:
            c[8] = 1
        p[3] = bb[2]
        if p[1] == 0:
            p[1] = p[3]
        if p[2] == 0:
            p[2] = p[3]
        if e7 == 1:
            for u in range(3, 7):
                s[u] = round(s[u] * 100)
        rw[5] = pack(s[1:7], 9, True)
        rw[6] = pack(p[1:11], 6)
        rw[7] = pack(c[1:9], 2)
        n3 = bytes(rw[3])
        rw[3] = n3[:29] + b"z" + n3[30:]
        schrijf_da("D19", m2, rw, "NEWFLOP5 onkostrekening 200")
        self.ch(9, m2, "rek")
        bb[2] += 1
        self.lijn(63, v3)

    # ------------------------------------------------------------------ klant zoeken (5040)
    def zoeken(self):
        """ZOEKEN VAN KLIENT MET DE NAAM OF SIEM PERS NR (5040): enkel tonen van klant en facturen."""
        from .zoekkl5 import _opzoekkey, _treffers
        t = self.t
        while True:
            n1 = t.invoer("NAAM/KLNR/TEL NR/SI NR (0=EINDE)? ", 30, "0")
            if n1 == "0":
                return
            if len(n1) >= 2 and "A" <= n1[0] <= "Z" and "a" <= n1[1] <= "z":
                s8 = 3
            elif not n1[:1].isdigit():
                s8 = 0
            elif len(n1) > 4 and not n1[4:5].isdigit():
                s8 = 1
            else:
                try:
                    m1 = float(n1)
                except ValueError:
                    continue
                if m1 <= 33000:
                    self.toon_klant_facturen(int(m1))
                    continue
                s8 = 2
            n4 = n1.upper() if s8 == 0 else n1.lower() if s8 == 1 else n1
            n4 = n4[:12].replace(" ", "")
            x = 9
            while True:
                gevonden = list(_treffers(_opzoekkey(n4[:x], s8), n4[:x], s8))
                nr = gevonden[0] if len(gevonden) == 1 else self.kies(gevonden) if gevonden else None
                if nr is not None:
                    self.toon_klant_facturen(nr)
                    break
                t.cls()
                t.pl("Klient  ", n1, " niet gevonden")
                t.pl("Wenst U een lijst van alle klienten met dezelfde beginletter ?")
                while True:
                    t.pl("Indien ja geef het aantal beginletters")
                    x = t.getal(None, 4, leeg=0)
                    if isinstance(x, (int, float)) and x <= 9:
                        break
                x = int(x)
                if x == 0:
                    break

    def kies(self, lijst):
        """Display van gevonden keys (5630-5790). None = niet gekozen."""
        t = self.t
        a = 0
        while True:
            t.cls()
            for i, nr in enumerate(lijst[a:a + 9], start=a + 1):
                try:
                    self.klant(nr)
                except (ValueError, IndexError):
                    continue
                t.p(i).at(t.r, 3).p(self.K).at(t.r, 18).p(self.N[1].rstrip()).at(t.r, 51).pl(self.N[4][:12])
                t.at(t.r, 16).pl(self.N[2].rstrip(), "  ", self.N[3][:29].rstrip())
            if a + 9 >= len(lijst):
                t.pl("ALLE KLIENTEN OP SCHERM")
            while True:
                n = t.getal("Als de gewenste klient op scherm is,nummer inbr,anders EXEC? ", 4, leeg=0)
                if isinstance(n, (int, float)) and n <= min(a + 9, len(lijst)):
                    break
            if n > 0:
                return lijst[int(n) - 1]
            if a + 9 >= len(lijst):
                return None
            a += 9

    def toon_klant_facturen(self, nr):
        t = self.t
        try:
            self.klant(nr)
        except (ValueError, IndexError):
            return
        f1 = self.p[3]
        self.toon_klant()
        t.pl("")
        if self.p[3] == 0:
            t.pl("NOG GEEN FACTUREN")
            return
        while True:
            self.factuur(int(f1))
            self.toon_factuur()
            if self.f11 == 0:
                return
            while True:
                t.at(22, 0)
                v9 = t.getal("RET=VOLG KL/1=VOR FACT/2=VOL FACT : ", 4, leeg=0)
                if isinstance(v9, (int, float)):
                    break
            if v9 == 0:
                return
            f1 = self.f11 if v9 == 1 else self.f8
            if f1 == 0:
                return

    # ------------------------------------------------------------------ display (16090)
    def toon_file(self):
        self.lijst_dir()
        while self.toon_een():
            pass

    def toon_een(self):
        t = self.t
        y02 = self.y2
        while True:
            t.cls()
            t.p("DISPLAY CODA FILE")
            t.at(4, 0)
            y = t.invoer("GEEF NAAM CODA BESTAND TE DISPLAYEN (EINDE=0): ", 12, self.y2)
            self.y2 = y[:12]
            if y[:1] == "0":
                return False
            if y[:4] != "CODA":
                continue
            self.f4 = y
            if self.bestaat(self.f4):
                break
            t.pl("").p("CODA FILE ", self.f4, " NIET AANWEZIG OM TE VERWERKEN (DRUK RETURN): ")
            t.invoer(None, 4)
            self.y2 = y02
        self.m0 = 31000
        self.kopieer(31000)
        l8 = self.beginopname(31000)
        t.cls()
        t.p(self.d7).p(" " * ((16 - len(wnum(self.d7)) % 16) % 16))
        t.p("BINNENK BET", self.l7).p(" " * ((16 - (11 + len(wnum(self.l7))) % 16) % 16)).pl("    ", self.f4)
        t.p(self.p7.rstrip()).p(" " * (16 - len(self.p7.rstrip()) % 16))
        t.p(self.r7.rstrip()).p(" " * ((16 - len(self.r7.rstrip()) % 16) % 16)).pl(self.n7.rstrip())
        t.pl(L01 + L01[:17])
        t.pl(pu(I2820, "NR", "DATUM", "BEDRAG", "FACT") + pu(I2830, "KLNR", "NAAM"))
        t.pl(L01 + L01[:17])
        g3, l09 = 0.0, 0
        f2 = ""

        def wacht():
            nonlocal l09
            l09 += 1
            if l09 >= 15:
                l09 = 0
                t.p("DRUK RETURN : ")
                t.invoer(None, 4)
                t.at(5, 0, 1360)
                t.at(5, 0)

        while True:
            l8 += 2
            r = self.rec(l8)
            k = r[:2]
            if r[:1] == b"0":
                continue
            if r[:1] == b"9":
                break
            if k == b"21":
                if _s(r, 7, 4) == "0000":
                    continue
                g2 = int(_s(r, 33, 15)) / 10 ** 3
                g3 += g2
                f2 = _s(r, 71, 5)
                t.p(pu(I2820, _s(r, 7, 4), _s(r, 48, 6), g2, _s(r, 66, 5)))
            elif self.v7 != "2":
                if k == b"23":
                    t.pl(pu(I2830, f2, _s(r, 48, 26)))
                    wacht()
            elif k == b"23":
                if _s(r, 128) != "1":
                    t.p(pu(I2820, _s(r, 7, 4), f2))
            elif k == b"31":
                t.pl(pu(I2830, f2, _s(r, 44, 26)))
                wacht()
        t.pl(L01 + L01[:17])
        t.pl(pu(I2820, ".", ".", pu("############.###", g3)))
        t.pl(L01 + L01[:17])
        t.p("DRUK RETURN : ")
        t.invoer(None, 4)
        return True

    # ------------------------------------------------------------------ start
    def run(self):
        t = self.t
        if not (int(self.b[1]) % 100 == self.d1 % 100 and self.b[5] > 0):
            druk_return(t, "STOP fout in jaartal", 22, 0)
            return None
        while True:
            try:
                return self.menu()
            except _Stop as e:
                druk_return(t, ("STOP " + str(e)).rstrip()[:60], 22, 0)
                self.bewaar_b()
                return None


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    q = Newflop5(t, d, d1).run()
    if q == 5:
        from .uitfcbt0 import start as uitfcbt0
        uitfcbt0(t, d)
