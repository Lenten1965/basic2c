r"""
AF 35 - PAY-FILE OPERATIES (PAYDISK5, D52, "MAKEN MS DOS BESTAND VOOR BANK MET BETALINGSGEG", SEPA new version).

Zoals global5 (SEPA=3: pain.001.001.03 voor overschrijvingen, pain.008.001.02 voor domiciliëringen):
  10 = BEWERKEN DOM DATA (DOMSEPA-bestand op D19: inbrengen, wijzigen, wissen, uitprinten)
   9 = INITIALISEREN PAY-FILE (PAYNEW op D18: 201 lege records, teller 1)
   8 = VERWIJDEREN / HERACTIVEREN PC BANKING BESTAND (nog niet verstuurd bestand in CODA-OUT\XML\<jaar>)
   7 = AFBOEKEN PC BANKING-BESTAND (de records van een verstuurd bestand uit HISTORIEK leegmaken)
   6 = DISPL. HISTORIEK-FILE (een XML-bestand uit CODA-OUT\HISTORIEK\<jaar> tonen of afdrukken)
   5 = VRIJMAKEN PAY-FILE
   4 = OVERDRACHT PAY-FILE NAAR PC BANKING: CODA-OUT\XML\<jaar>\SEPAddmmjj-hhmmss.XML (overschrijvingen) en
       DOMddmmjj-hhmmss.XML (domiciliëringen: eerst DOM80-conversie, dan eerste SEPA-keer FRST, dan RCUR),
       met een kopie in CODA-OUT\HISTORIEK\<jaar>; daarna alle records afgeboekt (verwerkingscode 1)
   3 = DISPLAY PAY-FILE GEG
   2 = VERBETEREN PAY-FILE (SEPA-overschrijving, domiciliëring)
   1 = MANUEEL ELEMENTEN TOEVOEGEN AAN PAYFILE (SEPA-overschrijving, domiciliëring)
Cheques (code 4) zijn niet omgezet. CODA-OUT is de map in de SERVER2012-kopie (J:\CODA-OUT in global5); in de
werkkopie, nooit op J:. Het bezet zetten van PAYNEW en klanten wordt niet nagebootst.
"""
import datetime
import glob
import os
import shutil
import time

from .. import config
from ..gemeen import kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_da_reeks, schrijf_reeks
from ..relaties import dc, vergeet_cache
from ..wangbestand import pack, unpack
from .uitreks5 import Druk

QT = '"'
I3070 = "### ## ## ########################## ###### ###,###.##  #########################################################################################"
I3080 = "### ## ## ########################## #################### ########### ###### ###,###.##  #########################################################################################"
I3090 = "          ###### ###,###.##  ##################################################"
I3100 = "### ## ## ########################## ################################## ########### ###,###.## "
I3110 = "### ## ## ##########################"
I3120 = "    ################################## ########### ###,###.## "
I3130 = "    ########################################"
I3140 = "          #########################################################################################"
I3150 = "          ############################################################"
I3620 = "## ## ## ############################ ################### ############ ######.##"
I3630 = "## ## ## ############################## ###,#######,##. ##### ######.##"
I26010 = "## ################### ################ ############ ################ ######### ################################### ################################### ################################### ########### #"
M = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


class _Stop(Exception):
    pass


class _Terug(Exception):
    """GOTO 1060 / 1030: terug naar het hoofdmenu."""


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = bytes(b).decode("latin-1")
    return (b or "")[:n].ljust(n)


def _b(s, n):
    return _s(s, n).encode("latin-1", "replace")


def _r(s):
    """PRINT van een alfavariabele: zonder afsluitende spaties (leeg = 1 spatie)."""
    return s.rstrip(" ") or " "


def _len(s):
    return len(s.rstrip(" ")) or 1


def _cat(*delen):
    """A$ & B$: de logische lengtes (zonder afsluitende spaties) aan elkaar."""
    return "".join(d.rstrip(" ") or " " for d in delen)


def _zonder_spaties(s, n=34):
    """SPATIES VERWIJDEREN (16340)."""
    return s.replace(" ", "")[:n].ljust(n)


def _datum_ok(d09):
    """CONTROLE OP DATUM (DDMMJJ) (11700)."""
    d09 = int(d09)
    j, d, m = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m <= 12:
        return False
    mm = list(M)
    mm[2] = 29 if j % 4 == 0 else 28
    return 0 < d <= mm[m]


def _datum8_ok(d09):
    """CONTROLE OP DATUM (DDMMJJJJ) (11840)."""
    d09 = int(d09)
    j, d, m = d09 % 10 ** 4, d09 // 10 ** 6, d09 // 10 ** 4 % 100
    if not 0 < m <= 12:
        return False
    mm = list(M)
    mm[2] = 29 if j % 4 == 0 else 28
    return 0 < d <= mm[m]


def g0(v, gf0):
    """GETAL --> STRING (15820) met G0=1: CONVERT met beeld (voorloopnullen), nullen vooraan weg."""
    if gf0 == 1:
        g2 = f"{int(round(v)):011d}"[-11:]
    else:
        g2 = f"{abs(v):014.2f}"[-14:]
    if g2[0] == " ":
        g2 = g2[1:]
    pos = next((i for i, ch in enumerate(g2[1:]) if ch != "0"), None)
    g3 = g2[pos + 1:] if pos is not None else g2
    if g3.strip() == "":
        return "0"
    if g3 == "+":
        return "+0"
    if g3 == ".00":
        return "0.00"
    return g3


def _iban_be(bn):
    """TEST OP BELGISCH BANKREKNR (4460) zonder BIC: (ok, iban_of_None)."""
    if len(bn.rstrip()) == 14:
        try:
            d6, d7, d8 = int(bn[:3]), int(bn[4:11]), int(bn[12:14])
        except ValueError:
            return False
        d5 = (d6 * 10 ** 7 + d7) % 97 or 97
        return d5 == d8
    if len(bn.rstrip()) != 16 or bn[:2] != "BE":
        return False
    try:
        bn1, bn3 = int(bn[14:16]), int(bn[2:4])
    except ValueError:
        return False
    return 98 - (bn1 * 10 ** 8 + bn1 * 10 ** 6 + 111400) % 97 == bn3


def _mod97_stappen(controle, stappen):
    """De mod-97-rekening van de buitenlandse IBAN-controles (27060-27840)."""
    n = int(controle[:stappen[0]]) % 97
    pos = stappen[0]
    for lengte in stappen[1:]:
        n = int(f"{n:02d}" + controle[pos:pos + lengte]) % 97
        pos += lengte
    return 98 - n


def _letters(s):
    return "".join(f"{ord(ch) - 64 + 9:02d}" for ch in s)


def iban_buitenland(bn, lcd):
    """CONTROLE OP NL/GB/DE/FR/LU IBAN NR: True = goed. Een niet-numeriek stuk = ERR in global5."""
    lengte = {2: 18, 3: 22, 4: 22, 5: 27, 6: 20}[lcd]
    land = {2: "NL", 3: "GB", 4: "DE", 5: "FR", 6: "LU"}[lcd]
    b = bn.rstrip()
    if b[:2] != land or len(b) != lengte:
        return False
    try:
        if lcd == 2:
            c = f"{int(_letters(b[4:8])):08d}" + b[8:18] + "232100"
            n09 = _mod97_stappen(c, [10, 8, 6])
        elif lcd == 3:
            c = f"{int(_letters(b[4:8])):08d}" + b[8:22] + "161100"
            n09 = _mod97_stappen(c, [9, 7, 7, 5])
        elif lcd == 4:
            c = b[4:22] + "131400"
            n09 = _mod97_stappen(c, [10, 8, 6])
        elif lcd == 5:
            n6 = "".join(_letters(ch) if ord(ch) >= 65 else ch for ch in b[14:27])
            c = b[4:14] + n6 + "152700"
            n09 = _mod97_stappen(c, [9, 7, 7, 7])
        else:
            c = b[4:20] + "213000"
            n09 = _mod97_stappen(c, [10, 8, 4])
    except ValueError as e:
        raise _Stop("ERR (CONVERT IBAN)") from e
    return f"{n09:02d}" == b[2:4]


ISO_OK = set("abcdefghijklmnopqrstuvwxyz0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ /-?:().,'+")


def iso(s, n=99):
    """AANPASSEN STRING NAAR ISO KARAKTERSET (24770): elk ander teken (tot LEN) wordt een spatie."""
    s = s[:n]
    lengte = len(s.rstrip(" "))
    return "".join(ch if i >= lengte or ch in ISO_OK else " " for i, ch in enumerate(s))


class Xml:
    """SELECT PRINT 21E(180) naar een DOS-bestand."""

    def __init__(self, pad):
        self.pad = pad
        self.deel = []

    def p(self, *items):
        s = "".join(items)
        while len(s) > 180:
            self.deel.append(s[:180] + "\r\n")
            s = s[180:]
        self.deel.append(s + "\r\n")

    def sluit(self):
        with open(self.pad, "wb") as f:
            f.write("".join(self.deel).encode("latin-1", "replace"))


class Paydisk5:
    def __init__(self, t, d, coda=None):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        self.nd = f"{2000 + self.d1 % 100 if self.d1 % 100 < 80 else 1900 + self.d1 % 100:04d}"
        self.coda = coda or os.path.join(config.J_MAP, "CODA-OUT")
        if os.path.splitdrive(os.path.abspath(self.coda))[0].upper() == "J:":
            raise RuntimeError("PAYDISK5 schrijft nooit op J:")
        self.pay_b = open_platter("D18").catalogus()["PAYNEW"][0]
        self.dom_b = open_platter("D19").catalogus()["DOMSEPA"][0]
        w = list(dc("D18", "BANKEN"))
        self.banken = [(_s(w[i], 11), _s(w[i + 1], 70), _s(w[i + 2], 2)) for i in range(0, len(w) - 2, 3)]
        self.c9 = 0
        self.y2 = 0
        self.n4 = None
        self.dom = None

    # ------------------------------------------------------------------ invoer
    def g(self, prompt, lengte, leeg=None):
        while True:
            v = self.t.getal(prompt, lengte, leeg=leeg)
            if isinstance(v, (int, float)):
                return v

    def lin(self, oud, n, prompt=None):
        """LINPUT X$ (zonder -): leeg veld; RETURN laat X$ ongewijzigd."""
        v = self.t.invoer(prompt, n)
        return _s(v, n) if v else oud

    def lin_min(self, oud, n, prompt=None):
        """LINPUT -X$: de huidige tekst staat klaar."""
        v = self.t.invoer(prompt, n, oud.rstrip(" "))
        return _s(v, n)

    def ret(self, tekst, r=None, k=0, n=80):
        if r is not None:
            self.t.at(r, k, n)
        return self.t.invoer(tekst, 4)

    # ------------------------------------------------------------------ PAYNEW
    def pay(self, i):
        w, _ = open_platter("D18").waarden(self.pay_b + i)
        return {"n": [None] + [_s(x, 30) for x in w[0:3]], "iban": _s(w[3], 34), "bic": _s(w[4], 11),
                "r": [None] + unpack(bytes(w[5]), 8)[:4], "b": _s(w[6], 89), "c": [None] + unpack(bytes(w[7]), 4)[:2]}

    @staticmethod
    def _velden(rec):
        return [_b(rec["n"][1], 30), _b(rec["n"][2], 30), _b(rec["n"][3], 30), _b(rec["iban"], 34),
                _b(rec["bic"], 11), pack([int(round(x)) for x in rec["r"][1:5]], 8), _b(rec["b"], 89),
                pack([int(round(x)) for x in rec["c"][1:3]], 4)]

    def pay_schrijf(self, i, rec, reden="PAYDISK5"):
        schrijf_da("D18", self.pay_b + i, self._velden(rec), f"{reden} PAYNEW {i}")

    @staticmethod
    def leeg_rec():
        """INIT PAY RECORD (11060)."""
        return {"n": [None, ".", ".", "."], "iban": ".", "bic": ".", "r": [None, 0, 0, 0, 0], "b": ".",
                "c": [None, 0, 0]}

    def bezet(self):
        """BEZET PLAATSEN PAYNEW-FILE (5140): C9 = teller (het bezet zetten zelf wordt niet nagebootst)."""
        self.c9 = int(self.pay(0)["c"][2])

    def vrijmaken(self):
        """VRIJMAKEN PAYNEW-FILE (4100): C(1)=0, C(2)=C9."""
        rec = self.pay(0)
        rec["c"][1], rec["c"][2] = 0, self.c9
        self.pay_schrijf(0, rec, "PAYDISK5 teller")

    def vrije_plaats(self, c8):
        """OPZOEKEN VRIJE PLAATS IN PAY FILE (11270): vanaf C9+1, met C8 als vlag zoals global5."""
        while True:
            self.c9 += 1
            if self.c9 > 200:
                if c8 == 1:
                    self.ret("PAY-BESTAND IS VOL - VOLGENDE BETALING WORDT NIET GESTOCKEERD (DRUK RETURN) : ", 20)
                else:
                    self.c9, c8 = 0, 1
                    continue
            if self.pay(self.c9)["c"][2] == 0:
                return

    # ------------------------------------------------------------------ klant / DOMSEPA / banken
    def klant(self, k00):
        """OPHALEN KLANT (16010): (K0, N0$(), T01(), T02())."""
        w, _ = open_platter("D19").waarden(int(k00) + 10000)
        t0 = bytes(w[8])
        return (float(w[0]), [None] + [_s(x, 30) for x in w[1:7]], [None] + unpack(t0[33:45], 12)[:2],
                [None] + unpack(t0[45:48], 2)[:3], list(w))

    def domsepa(self, nr):
        """OPHALEN DOMSEPA GEGEVENS (11930): record T02(1)."""
        nr = max(int(nr), 1)
        w, _ = open_platter("D19").waarden(self.dom_b + nr - 1)
        namen = [("ref1", 19), ("iban0", 16), ("dom80", 12), ("ref2", 35), ("dat0", 8), ("naam", 35),
                 ("straat", 35), ("stad", 35), ("bic0", 11), ("stat", 1)]
        d = {k: _s(w[i], n) for i, (k, n) in enumerate(namen)}
        d["nr"] = nr
        return d

    def domsepa_schrijf(self, d):
        namen = [("ref1", 19), ("iban0", 16), ("dom80", 12), ("ref2", 35), ("dat0", 8), ("naam", 35),
                 ("straat", 35), ("stad", 35), ("bic0", 11), ("stat", 1)]
        schrijf_da("D19", self.dom_b + d["nr"] - 1, [_b(d[k], n) for k, n in namen], f"PAYDISK5 DOMSEPA {d['nr']}")

    def bic(self, banknr, vanaf=4):
        """OPZOEKEN BIC CODE (4820): bankcode = STR(BANKNR$,5,3)."""
        try:
            bn0 = int(banknr[vanaf:vanaf + 3])
        except ValueError:
            return " "
        return self.banken[bn0][0] if 0 <= bn0 < len(self.banken) else " "

    def test_be(self, bn):
        """TEST OP BELGISCH BANKREKNR (4460): (R4, D4)."""
        t = self.t
        t.at(21, 50, 20)
        if not _iban_be(bn):
            t.at(21, 50).p("REKENINGNR. ONJUIST")
            return 1, 1
        b = self.bic(bn).rstrip()
        if b in ("VRIJ", "nav", "NAV", "NAP"):
            t.at(21, 50).p("BIC ONJUIST")
            return 1, 0
        return 0, 0

    # ------------------------------------------------------------------ hoofdmenu
    def run(self):
        try:
            self._run()
        except _Stop as e:
            self.t.at(22, 0, 80).p(("STOP " + str(e))[:60] + " (DRUK RETURN) : ")
            self.t.invoer(None, 4)

    def _run(self):
        t = self.t
        while True:  # 1060
            t.cls()
            t.at(2, 10).p("PAY-FILE OPERATIES -             SEPA new version")
            t.at(4, 9).p("10 = BEWERKEN DOM DATA")
            t.at(5, 10).p("9 = INITIALISEREN PAY-FILE")
            t.at(6, 10).p("8 = VERWIJDEREN / HERACTIVEREN PC BANKING BESTAND")
            t.at(7, 10).p("7 = AFBOEKEN PC BANKING-BESTAND")
            t.at(8, 10).p("6 = DISPL. HISTORIEK-FILE")
            t.at(9, 10).p("5 = VRIJMAKEN PAY-FILE")
            t.at(10, 10).p("4 = OVERDRACHT PAY-FILE NAAR PC BANKING")
            t.at(11, 10).p("3 = DISPLAY PAY-FILE GEG")
            t.at(12, 10).p("2 = VERBETEREN PAY-FILE")
            t.at(13, 10).p("1 = MANUEEL ELEMENTEN TOEVOEGEN AAN PAYFILE")
            t.at(15, 10).p("0 = EINDE")
            t.at(18, 10)
            y9 = int(self.g("WELKE JOB : ", 3, leeg=0))
            if y9 == 0:
                return
            if not 0 < y9 <= 10:
                continue
            self.y9 = y9
            try:
                [self.toevoegen, self.verbeteren, self.display, self.overdracht, self.vrijmaken_job,
                 self.historiek, self.afboeken, self.verwijderen, self.init_job, self.domsepa_job][y9 - 1]()
            except _Terug:
                pass

    # ------------------------------------------------------------------ 4 overdracht (1120)
    def overdracht(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("MAKEN VAN BESTAND BETAAL GEGEVENS - ", QT, "PC BANKING", QT, "   ")
        t.at(10, 10)
        if self.g("OK = RETURN / 0 = EINDE : ", 3, leeg=1) == 0:
            return
        self.bezet()
        recs = {i: self.pay(i) for i in range(1, 201)}
        self.tel(recs)
        for i8 in (1, 2, 3):  # cheques worden niet elektronisch overgedragen
            while True:
                self.maak(recs, i8)
                if i8 != 3:
                    break
                r0, r1, r2 = self.r0, self.r1, self.r2
                if self.domcon == 1:
                    if r0[3] == r1[3]:
                        break
                    self.domcon = 0
                    r0[3] -= r1[3]
                    if r0[3] <= 0:
                        break
                    self.som0[3] -= self.som1[3]
                    if self.som0[3] <= 0:
                        break
                    continue
                if self.domfirst != 1 or r0[3] == r2[3]:
                    break
                self.domfirst = 0
                r0[3] -= r2[3]
                if r0[3] <= 0:
                    break
                self.som0[3] -= self.som2[3]
                if self.som0[3] <= 0:
                    break
        # AFBOEKEN PAYNEW-FILE (5460): alle 200 records verwerkingscode 1
        reeks = []
        for i in range(1, 201):
            rec = recs[i]
            rec["c"][1] = 1
            reeks.append((self.pay_b + i, self._velden(rec)))
        schrijf_da_reeks("D18", reeks, "PAYDISK5 afboeken PAYNEW")
        self.vrijmaken()
        self.ret("BESTANDEN OVERGEZET(DRUK RETURN) : ", 20, 10, 0)

    def tel(self, recs):
        """BEPALEN SOORT/AANTAL/SOM VERRICHTINGEN IN PAYFILE (11410)."""
        self.r0, self.r1, self.r2 = [0] * 11, [0] * 11, [0] * 11
        self.som0, self.som1, self.som2 = [0.0] * 11, [0.0] * 11, [0.0] * 11
        self.domcon = self.domfirst = 0
        self.datum3 = "."
        for i in range(1, 201):
            rec = recs[i]
            p = rec["r"][4] / 100
            if p == 0 or rec["c"][1] != 0:
                continue
            c2 = int(rec["c"][2]) % 10
            if not 1 <= c2 <= 4:
                continue
            if c2 != 3 and rec["iban"][:1] == ".":
                continue
            self.r0[c2] += 1
            self.som0[c2] += p
            if c2 != 3:
                continue
            if self.datum3 == ".":
                self.datum3 = rec["b"][36:42]
            k00 = rec["r"][3]
            k0, _, _, t02, _ = self.klant(k00)
            if int(k0) != k00:
                raise _Stop("fout in ophalen klant")
            if t02[1] == 0:
                raise _Stop("FOUT GEEN LINK TUSSEN KLANT EN DOMSEPA BESTAND")
            d = self.domsepa(t02[1])
            try:
                k000 = int(d["ref1"].strip())
            except ValueError as e:
                raise _Stop("ERR (CONVERT REF1$)") from e
            if k000 != k00:
                raise _Stop("FOUT IN LINK TUSSEN KLANT EN DOMSEPA BESTAND - VERKEERD KLANTNR")
            if d["stat"] == "0":
                self.domcon = 1
                self.r1[c2] += 1
                self.som1[c2] += p
            if d["stat"] == "1":
                self.domfirst = 1
                self.r2[c2] += 1
                self.som2[c2] += p
            if d["stat"] not in "012":
                raise _Stop("FOUT IN STATUS")

    def maak(self, recs, i8):
        """OPHALEN PAY-FILE GEGEVENS - MAKEN XML BESTAND (1650)."""
        self.x = None
        self.i07 = 1
        for i7 in range(1, 201):
            rec = recs[i7]
            p = rec["r"][4] / 100
            if p == 0 or rec["c"][1] != 0:
                continue
            c2 = int(rec["c"][2]) % 10
            if c2 != i8 or rec["iban"][:1] == ".":
                continue
            if i8 == 3:
                k00 = rec["r"][3]
                k0, _, _, t02, _ = self.klant(k00)
                if int(k0) != k00:
                    raise _Stop("fout in ophalen klant")
                self.domsepa(t02[1])
            if i8 == 1:
                if self.r0[1] == 0:
                    continue
                if self.x is None:
                    self.refh = "betaling leveranciers"
                    self.open_sepa()
                    self.sepa_hoofd()
                self.sepa_betaling(rec, p)
            elif i8 == 3:
                if self.r0[3] == 0:
                    continue
                self.refh = "domicilieringen"
                if self.domcon == 1:
                    if self.x is None:
                        self.open_dom()
                        self.dom_hoofd(conversie=True)
                    self.dom80_betaling(rec, p)
                else:
                    if self.x is None:
                        self.open_dom()
                        self.dom_hoofd(conversie=False)
                    self.dom_betaling(rec, p)
        if i8 == 1 and self.r0[1] != 0:
            x = self.x
            x.p("</PmtInf>")
            x.p("</CstmrCdtTrfInitn>")
            x.p("</Document>")
            self.sluit()
            if self.r0[1] != self.i07 - 1:
                raise _Stop("Aantal betalingen in XML klopt niet")
        if i8 == 3 and self.r0[3] != 0:
            x = self.x
            x.p("</PmtInf>")
            x.p("</CstmrDrctDbtInitn>")
            x.p("</Document>")
            self.sluit()
            if self.domcon == 1:
                if self.r1[3] != self.i07 - 1:
                    raise _Stop("Aantal domicilieringen DOMCON in XML klopt niet")
            elif self.domfirst == 1:
                if self.r2[3] != self.i07 - 1:
                    raise _Stop("Aantal domicilieringen DOMFIRST in XML klopt niet")
            elif self.r0[3] != self.i07 - 1:
                raise _Stop("Aantal domicilieringen in XML klopt niet")

    def _tijd(self):
        nu = datetime.datetime.now()
        self.datum = nu.strftime("%Y-%m-%d")
        self.tijd0 = nu.strftime("%H%M%S")
        self.tijd = nu.strftime("%H:%M:%S")
        d1 = f"{self.d1:06d}"
        self.ref = f"{d1[:2]},{d1[2:4]},{d1[4:]}-{self.tijd0}"

    def open_sepa(self):
        """MAKEN XML BESTAND-SEPA-2014 BETALINGEN (14510)."""
        self._tijd()
        d1 = f"{self.d1:06d}"
        self.memo = f"20{d1[4:]}-{d1[2:4]}-{d1[:2]}"
        self.i07 = 1
        map_ = os.path.join(self.coda, "XML", self.nd)
        os.makedirs(map_, exist_ok=True)
        self.x = Xml(os.path.join(map_, f"SEPA{self.d1:06d}-{self.tijd0}.XML"))

    def open_dom(self):
        """MAKEN XML BESTAND-SEPA-2014 DOMICILIERING (24200): een andere naam dan het vorige DOM-bestand."""
        n = 0
        while True:
            self._tijd()
            naam = f"DOM{self.d1:06d}-{self.tijd0}.XML"
            if naam != self.n4:
                break
            n += 1
            if n >= 1000:
                raise _Stop("fout in bestandsnaam")
            time.sleep(0.25)
        self.n4 = naam
        self.i07 = 1
        map_ = os.path.join(self.coda, "XML", self.nd)
        os.makedirs(map_, exist_ok=True)
        self.x = Xml(os.path.join(map_, naam))

    def sluit(self):
        """$CLOSE + COPY naar J:\\CODA-OUT\\HISTORIEK\\<jaar>\\ (NAKIJKEN MAP maakt de map niet aan)."""
        self.x.sluit()
        hist = os.path.join(self.coda, "HISTORIEK", self.nd)
        if os.path.isdir(hist):
            shutil.copy2(self.x.pad, os.path.join(hist, os.path.basename(self.x.pad)))
        self.x = self.x

    def initg(self, x):
        x.p("<InitgPty>")
        x.p("<Nm>DHOLLANDER A.</Nm>")
        x.p("<Id>")
        x.p("<OrgId>")
        x.p("<Othr>")
        x.p("<Id>0519841707</Id>")
        x.p("<Issr>KBO-BCE</Issr>")
        x.p("</Othr>")
        x.p("</OrgId>")
        x.p("</Id>")
        x.p("</InitgPty>")
        x.p("</GrpHdr>")

    def sepa_hoofd(self):
        """XML HEADER - SEPA BETALING VERSIE 3 (27860)."""
        x = self.x
        x.p("<?xml version=", QT, "1.0", QT, " encoding=", QT, "UTF-8", QT, "?>")
        x.p()
        x.p("<Document xmlns=", QT, "urn:iso:std:iso:20022:tech:xsd:pain.001.001.03", QT, " xmlns:xsi=", QT,
            "http://www.w3.org/2001/XMLSchema-instance", QT, ">")
        x.p()
        x.p("<CstmrCdtTrfInitn>")
        x.p("<GrpHdr>")
        x.p("<MsgId>", self.ref, "</MsgId>")
        x.p("<CreDtTm>", self.datum, "T", self.tijd, "</CreDtTm>")
        x.p("<NbOfTxs>", g0(self.r0[1], 1), "</NbOfTxs>")
        self.initg(x)
        for s in ("<PmtInf>", f"<PmtInfId>{self.refh}</PmtInfId>", "<PmtMtd>TRF</PmtMtd>",
                  "<BtchBookg>true</BtchBookg>", "<PmtTpInf>", "<SvcLvl>", "<Cd>SEPA</Cd>", "</SvcLvl>",
                  "</PmtTpInf>", f"<ReqdExctnDt>{self.memo}</ReqdExctnDt>", "<Dbtr>", "<Nm>DHOLLANDER ALAIN</Nm>",
                  "<PstlAdr>", "<Ctry>BE</Ctry>", "<AdrLine>ST.PIETERSKAAI 16</AdrLine>",
                  "<AdrLine>8000 BRUGGE</AdrLine>", "</PstlAdr>", "</Dbtr>", "<DbtrAcct>", "<Id>",
                  "<IBAN>BE90280055968532</IBAN>", "</Id>", "</DbtrAcct>", "<DbtrAgt>", "<FinInstnId>",
                  "<BIC>GEBABEBB</BIC>", "</FinInstnId>", "</DbtrAgt>"):
            x.p(s)

    def sepa_betaling(self, rec, p):
        """XML BETALINGEN - SEPA BETALING VERSIE 3 (28500)."""
        x = self.x
        bic = _zonder_spaties(rec["bic"], 11)
        iban = _zonder_spaties(rec["iban"], 34)
        x.p("<CdtTrfTxInf>")
        x.p("<PmtId>")
        x.p("<EndToEndId>", f"{self.ref}-{self.i07:03d}", "</EndToEndId>")
        self.i07 += 1
        x.p("</PmtId>")
        x.p("<Amt>")
        x.p("<InstdAmt Ccy=", QT, "EUR", QT, ">", g0(p, 2), "</InstdAmt>")
        x.p("</Amt>")
        x.p("<CdtrAgt>")
        x.p("<FinInstnId>")
        x.p("<BIC>", _r(bic), "</BIC>")
        x.p("</FinInstnId>")
        x.p("</CdtrAgt>")
        x.p("<Cdtr>")
        x.p("<Nm>", _r(iso(rec["n"][1])), "</Nm>")
        x.p("<PstlAdr>")
        x.p("<Ctry>", iban[:2], "</Ctry>")
        x.p("<AdrLine>", _r(iso(rec["n"][2])), "</AdrLine>")
        x.p("<AdrLine>", _r(iso(rec["n"][3])), "</AdrLine>")
        x.p("</PstlAdr>")
        x.p("</Cdtr>")
        x.p("<CdtrAcct>")
        x.p("<Id>")
        x.p("<IBAN>", _r(iban), "</IBAN>")
        x.p("</Id>")
        x.p("</CdtrAcct>")
        x.p("<RmtInf>")
        x.p("<Ustrd>", _r(rec["b"]), "</Ustrd>")
        x.p("</RmtInf>")
        x.p("</CdtTrfTxInf>")

    def dom_hoofd(self, conversie):
        """DOM80 - XML CONVERTIE (21050) / XML - DOM (22870)."""
        x = self.x
        x.p("<?xml version=", QT, "1.0", QT, " encoding=", QT, "UTF-8", QT, " ?>")
        x.p("<Document xmlns=", QT, "urn:iso:std:iso:20022:tech:xsd:pain.008.001.02", QT, " xmlns:xsi=", QT,
            "http://www.w3.org/2001/XMLSchema-instance", QT, ">")
        x.p("<CstmrDrctDbtInitn>")
        x.p("<GrpHdr>")
        x.p("<MsgId>DOM80CON</MsgId>" if conversie else "<MsgId>DOM-SEPA</MsgId>")
        x.p("<CreDtTm>", self.datum, "T", self.tijd, "</CreDtTm>")
        if conversie:
            n = self.r1[3]
        else:
            n = self.r2[3] if self.domfirst == 1 else self.r0[3]
        x.p("<NbOfTxs>", g0(n, 1), "</NbOfTxs>")
        self.initg(x)
        x.p("<PmtInf>")
        x.p("<PmtInfId>", self.refh, "</PmtInfId>")
        x.p("<PmtMtd>DD</PmtMtd>")
        x.p("<BtchBookg>true</BtchBookg>")
        if conversie:
            x.p("<NbOfTxs>", g0(self.r1[3], 1), "</NbOfTxs>")
            x.p("<CtrlSum>", g0(self.som1[3], 2), "</CtrlSum>")
        for s in ("<PmtTpInf>", "<SvcLvl>", "<Cd>SEPA</Cd>", "</SvcLvl>", "<LclInstrm>", "<Cd>CORE</Cd>",
                  "</LclInstrm>"):
            x.p(s)
        x.p("<SeqTp>FRST</SeqTp>" if conversie or self.domfirst == 1 else "<SeqTp>RCUR</SeqTp>")
        x.p("</PmtTpInf>")
        try:
            d001 = int(self.datum3.strip())
        except ValueError as e:
            raise _Stop("ERR (CONVERT DATUM3$)") from e
        if not _datum_ok(d001):
            raise _Stop("FOUT IN DATUM BIJ DOM")
        d002 = self.uitvoering(d001)
        g2 = f"{(2000 + d002 % 100) * 10 ** 4 + d002 // 100 % 100 * 100 + d002 // 10 ** 4:08d}"
        x.p("<ReqdColltnDt>", g2[:4], "-", g2[4:6], "-", g2[6:8], "</ReqdColltnDt>")
        x.p("<Cdtr>")
        x.p("<Nm>DHOLLANDER A</Nm>")
        if conversie:
            x.p("<PstlAdr>")
            x.p("<Ctry>BE</Ctry>")
            x.p("<AdrLine>st.-pieterskaai 16</AdrLine>")
            x.p("<AdrLine>8000 BRUGGE</AdrLine>")
            x.p("</PstlAdr>")
        x.p("</Cdtr>")
        for s in ("<CdtrAcct>", "<Id>", "<IBAN>BE90280055968532</IBAN>", "</Id>", "</CdtrAcct>", "<CdtrAgt>",
                  "<FinInstnId>", "<BIC>GEBABEBB</BIC>", "</FinInstnId>", "</CdtrAgt>", "<ChrgBr>SLEV</ChrgBr>",
                  "<CdtrSchmeId>", "<Id>", "<PrvtId>", "<Othr>", "<Id>BE44ZZZ0519841707</Id>", "<SchmeNm>",
                  "<Prtry>SEPA</Prtry>", "</SchmeNm>", "</Othr>", "</PrvtId>", "</Id>", "</CdtrSchmeId>"):
            x.p(s)

    @staticmethod
    def uitvoering(d001):
        """BEREKENEN UITVOERINGSDATUM DOMICILIERING (12010): 12 dagen later."""
        d01, m01, j01 = d001 // 10 ** 4, d001 // 100 % 100, d001 % 100
        mm = list(M)
        mm[2] = 29 if j01 % 4 == 0 else 28
        d02 = d01 + 12
        if d02 > mm[m01]:
            d02 -= mm[m01]
            m01 += 1
            if m01 > 12:
                j01 += 1
                m01 = 1
        return d02 * 10 ** 4 + m01 * 100 + j01

    def _dom_klant(self, rec):
        k00 = rec["r"][3]
        k0, _, t01, t02, _ = self.klant(k00)
        if int(k0) != k00:
            raise _Stop("fout in ophalen klant")
        return t01, self.domsepa(t02[1])

    def _dom_lijn(self, x, d, p, mandaat_extra):
        x.p("<EndToEndId>", f"{self.ref}-{self.i07:03d}", "</EndToEndId>")
        self.i07 += 1
        x.p("</PmtId>")
        x.p("<InstdAmt Ccy=", QT, "EUR", QT, ">", g0(p, 2), "</InstdAmt>")
        x.p("<DrctDbtTx>")
        x.p("<MndtRltdInf>")
        x.p("<MndtId>", _r(d["ref2"]), "</MndtId>")
        x.p("<DtOfSgntr>", d["dat0"][4:8], "-", d["dat0"][2:4], "-", d["dat0"][:2], "</DtOfSgntr>")
        for s in mandaat_extra:
            x.p(s)
        x.p("</MndtRltdInf>")
        x.p("</DrctDbtTx>")
        x.p("<DbtrAgt>")
        x.p("<FinInstnId>")
        x.p("<BIC>", _r(d["bic0"]), "</BIC>")
        x.p("</FinInstnId>")
        x.p("</DbtrAgt>")
        x.p("<Dbtr>")
        x.p("<Nm>", _r(iso(d["naam"])), "</Nm>")
        x.p("</Dbtr>")
        x.p("<DbtrAcct>")
        x.p("<Id>")
        x.p("<IBAN>", _r(d["iban0"]), "</IBAN>")
        x.p("</Id>")
        x.p("</DbtrAcct>")
        x.p("<RmtInf>")

    def dom80_betaling(self, rec, p):
        """DOM80-XML-CONVERTIE - BETALING - FIRST (21920)."""
        t01, d = self._dom_klant(rec)
        if d["stat"] != "0":
            return
        if f"{int(t01[1]):012d}" != d["dom80"]:
            raise _Stop("FOUT in DOM80 nummer")
        x = self.x
        x.p("<DrctDbtTxInf>")
        x.p("<PmtId>")
        x.p("<InstrId>xxxxx</InstrId>")
        extra = ["<AmdmntInd>true</AmdmntInd>", "<AmdmntInfDtls>", f"<OrgnlMndtId>DOM80{_r(d['dom80'])}</OrgnlMndtId>",
                 "<OrgnlCdtrSchmeId>", "<Id>", "<PrvtId>", "<Othr>", "<Id>DOM8000519841707</Id>", "<SchmeNm>",
                 "<Prtry>SEPA</Prtry>", "</SchmeNm>", "</Othr>", "</PrvtId>", "</Id>", "</OrgnlCdtrSchmeId>",
                 "</AmdmntInfDtls>"]
        self._dom_lijn(x, d, p, extra)
        x.p("<Ustrd>", _r(rec["b"]), "</Ustrd>")
        x.p("</RmtInf>")
        x.p("</DrctDbtTxInf>")

    def dom_betaling(self, rec, p):
        """XML - DOM BETALING (23630)."""
        _, d = self._dom_klant(rec)
        if self.domfirst == 1 and d["stat"] != "1":
            return
        if self.domfirst == 0 and d["stat"] != "2":
            return
        x = self.x
        x.p("<DrctDbtTxInf>")
        x.p("<PmtId>")
        self._dom_lijn(x, d, p, [])
        x.p("<Ustrd>", _r(rec["b"]), "</Ustrd>")
        x.p("</RmtInf>")
        x.p("</DrctDbtTxInf>")

    # ------------------------------------------------------------------ 3 display (2490)
    def display(self):
        t = self.t
        while True:  # 2520
            t.cls()
            t.p("DISPLAY VAN PAYFILE-GEG")
            t.at(2, 10).p("5 = ALLES")
            t.at(3, 10).p("4 = CHEQUE-LIJST")
            t.at(4, 10).p("3 = DOMICILIERINGS-LIJST")
            t.at(5, 10).p("2 = NIET SEPA OVERSCHRIJVINGEN (NOG NIET IN GEBRUIK)")
            t.at(6, 10).p("1 = SEPA OVERSCHRIJVINGEN")
            t.at(8, 10).p("0 = EINDE")
            t.at(11, 10)
            y2 = int(self.g("WELKE JOB : ", 3))
            if y2 == 0:
                return
            if y2 not in (1, 2, 3, 4, 5):
                continue
            while True:
                t.at(13, 10, 69)
                y3 = int(self.g("OP PRINTER = 2 / OP SCHERM = 1 /EINDE = 0 (ANDERE PRINTER=-1): ", 3, leeg=1))
                if y3 in (0, 1, 2, 3):
                    break
            if y3 == 0:
                continue
            keuze = 0
            if y3 != 1:
                keuze = kies_uitvoer(t, 1, 30)
                if keuze == 0:
                    continue
            if self.display_lijst(y2, y3, keuze):
                return

    def display_lijst(self, y2, y3, keuze):
        t = self.t
        w = Druk() if y3 != 1 else None

        def uit(s):
            if w is not None:
                w.p(s)
            else:
                t.p(s, eind="\n")

        if y3 == 1:
            t.cls()
        else:
            w.p("OVERZICHT PAY-FILE OP ", wnum(self.d1), "\n")
        bl1 = 0
        if y2 in (1, 2, 5):  # Y2=5: ON Y2 GOTO valt door naar 2750 (REM "1 & 2": ...)
            if y3 == 1:
                uit(pu(I3110, "NR", "VC", "BC", "NAAM"))
                uit(pu(I3120, "IBANNR", "BIC CD", "BEDRAG"))
                uit(pu(I3130, "MEDEDELING"))
                bl1 += 3
            else:
                uit(pu(I3100, "NR", "VC", "BC", "NAAM / MEDEDELING", "IBANNR", "BIC CD", "BEDRAG"))
        elif y2 == 3:
            if y3 == 1:
                uit(pu(I3070, "NR", "VC", "BC", "NAAM / MEDEDELING", "KLNR", "BEDRAG"))
                bl1 = 1
            else:
                uit(pu(I3070, "NR", "VC", "BC", "NAAM", "KLNR", "BEDRAG", "MEDEDELING"))
        elif y2 == 4:
            if y3 == 1:
                uit(pu(I3080, "NR", "VC", "BC", "NAAM", "IBANNR", "BICCD"))
                uit(pu(I3090, "CHQNR", "BEDRAG", "MEDEDELING"))
            else:
                uit(pu(I3080, "NR", "VC", "BC", "NAAM", "IBANR", "BICCD", "CHQNR", "BEDRAG", "MEDEDELING"))
        i5, p1 = 0, 0.0
        for i in range(1, 201):
            rec = self.pay(i)
            c = rec["c"]
            c2 = int(c[2]) % 10
            if c2 != y2 and y2 != 5:
                continue
            p = rec["r"][4] / 100
            i5 += 1
            r3, r2 = rec["r"][3], rec["r"][2]
            b = rec["b"]
            if y2 in (1, 5) and c2 == 1 and b[:3] == "FAC":
                b1 = "F:" + "/".join(b[8 + 7 * k:15 + 7 * k] for k in range(5))
                b2 = "D:" + "/".join(b[56 + 6 * k:62 + 6 * k] for k in range(5))
            else:
                b1, b2 = b, " "
            b3 = _cat(b1, b2)[:89]
            n1 = rec["n"][1]
            if y2 in (1, 2, 5):
                if y3 == 1:
                    uit(pu(I3110, i5, c[1], c2, n1))
                    uit(pu(I3120, rec["iban"], rec["bic"], p))
                    if _len(b3) > 41:
                        uit(pu(I3130, b3[:41]))
                        uit(pu(I3130, b3[41:_len(b3)]))
                        bl1 += 4
                    else:
                        uit(pu(I3130, b3))
                        bl1 += 3
                else:
                    uit(pu(I3100, i5, c[1], c2, n1, rec["iban"], rec["bic"], p))
                    uit(pu(I3140, b3))
            elif y2 == 3:
                if y3 == 1:
                    uit(pu(I3070, i5, c[1], c2, n1, r3, p))
                    uit(pu(I3150, b3))
                    bl1 += 2
                else:
                    uit(pu(I3070, i5, c[1], c2, n1, r3, p, b3))
            elif y2 == 4:
                if y3 == 1:
                    uit(pu(I3080, i5, c[1], c[2], n1, rec["iban"], rec["bic"]))
                    uit(pu(I3090, r2, p, b3))
                else:
                    uit(pu(I3080, i5, c[1], c2, n1, rec["iban"], rec["bic"], r2, p, b3))
            p1 += p
            if y3 != 1:
                bl0 = 40 if y2 == 4 else 20
                if i5 % bl0 == 0:
                    w.hx("\f")
                    w.hx("\n\n")
                    i5 = 0
            elif bl1 >= 20:
                if self.t.invoer("DRUK RETURN (EINDE=0) : ", 4) == "0":
                    return False
                t.cls()
                i5 = bl1 = 0
        if y2 == 4:
            uit(pu(I3090, "TOTAAL", p1) if y3 == 1 else pu(I3080, " ", " ", " ", "TOTAAL", " ", " ", " ", p1))
        elif y2 not in (1, 2):
            uit(pu(I3070, " ", " ", " ", "TOTAAL", " ", p1))
        elif y3 == 1:
            uit(pu(I3120, "TOTAAL", " ", p1))
        else:
            w.hx("\n")
            uit(pu(I3100, " ", " ", " ", "TOTAAL", " ", " ", p1, " "))
        if y3 == 1:
            self.t.invoer("EINDE FILE (DRUK RETURN) : ", 4)
        else:
            w.hx("\f")
            lever_af(t, w.wang().rapport("paydisk5", formulier=0, kopies=1, liggend=True), keuze)
        return False

    # ------------------------------------------------------------------ 5 vrijmaken (5590)
    def vrijmaken_job(self):
        t = self.t
        rec = self.pay(0)
        if rec["c"][1] == 0:
            t.p(eind="\n")
            t.invoer("PAYNEW-FILE IS NIET BEZET (DRUK RETURN) : ", 4)
            return
        while True:
            t.at(20, 0, 79).p("BANK-FILE BEZET DR TERM: ", wnum(rec["c"][1]))
            t.at(21, 0, 79)
            y3 = self.g("VRIJMAKEN =1 / EINDE=0 : ", 2)
            break
        if y3 == 0:
            return
        rec["c"][1] = 0
        self.pay_schrijf(0, rec, "PAYDISK5 vrijmaken")

    # ------------------------------------------------------------------ 9 init (3920)
    def init_job(self):
        t = self.t
        t.cls()
        t.at(2, 10)
        if t.invoer("INITIALISEREN PAYNEW-FILE (JOB UITVOEREN=1) : ", 2) != "1":
            return
        recs = [self._velden(self.leeg_rec()) for _ in range(201)]
        h = self.leeg_rec()
        h["c"][2] = 1
        recs[0] = self._velden(h)
        schrijf_reeks("D18", "PAYNEW", recs, "PAYDISK5 initialiseren PAYNEW")
        vergeet_cache()
        t.p(eind="\n")
        t.invoer("PAYNEW-FILE genitialiseerd (DRUK RETURN) : ", 4)

    # ------------------------------------------------------------------ XML-bestanden (18790)
    def keuze_file(self):
        """KEUZE FILE (2430): Y2 = 1 of 3."""
        t = self.t
        while True:
            t.at(3, 10).p("4 = CHEQUE-LIJST")
            t.at(4, 10).p("3 = DOMICILIERINGS-LIJST")
            t.at(5, 10).p("2 = NIET SEPA OVERSCHRIJVING (NOG NIET IN GEBRUIK)")
            t.at(6, 10).p("1 = SEPA OVERSCHRIJVINGEN")
            t.at(8, 10).p("0 = EINDE")
            t.at(11, 10)
            y2 = int(self.g("WELKE JOB : ", 3))
            if y2 == 0:
                raise _Terug()
            if y2 in (1, 3):
                self.y2 = y2
                return

    def keuze_xml(self, y3):
        """KEUZE XML-BESTAND (18790): kiest het bestand en leest het (X3$()). Geeft het pad terug."""
        t = self.t
        if self.y9 == 6:
            t.cls()
            t.at(1, 10).p("DISPLAY XML BANK FILE")
        self.keuze_file()
        y2 = self.y2
        while True:  # 18860
            t.at(14, 10)
            d09 = int(self.g("GEEF BETAALDATUM (DDMMJJ / 0=EINDE) : ", 7))
            if d09 == 0:
                raise _Terug()
            if not _datum_ok(d09):
                continue
            y8 = d09
            soort = "DOM" if y2 == 3 else "SEPA"
            if self.y9 == 8:
                map_ = os.path.join(self.coda, "XML", self.nd)
                if y2 != 3:
                    namen = []  # global5 zet de datum op de verkeerde plaats (STR(N1$,21,6)): nooit gevonden
                else:
                    namen = self._dir(map_, f"DOM{y8:06d}-")
            else:
                jaar = self.nd if y8 % 100 == self.d1 % 100 else f"{2000 + y8 % 100:04d}"
                map_ = os.path.join(self.coda, "HISTORIEK", jaar)
                namen = self._dir(map_, f"{soort}{y8:06d}-")
            if not namen:
                t.at(20, 10, 69)
                t.invoer("GEEN BANK-FILE AANWEZIG OP DEZE DATUM (DRUK RETURN) : ", 4)
                t.at(20, 10, 69)
                continue
            i1 = 1
            if len(namen) > 1:
                t.cls()
                t.p("VOLGENDE BANK-BESTANDEN ZIJN AANWEZIG ")
                for i, x2 in enumerate(namen, 1):
                    t.at(2 + i, 10)
                    if y2 != 3:
                        t.p(wnum(i), " = ", x2[:10], ".", x2[18:21], " om ", x2[11:13], ":", x2[13:15])
                    else:
                        t.p(wnum(i), " = ", x2[:10], ".", x2[17:20], " om ", x2[10:12], ":", x2[12:14], ":",
                            x2[14:16])
                t.p(eind="\n")
                while True:
                    i1 = int(self.g("WELK BESTAND  (0=EINDE) : ", 3))
                    if 0 <= i1 <= len(namen):
                        break
                if i1 == 0:
                    continue
            pad = os.path.join(map_, namen[i1 - 1])
            keuze = 0
            if self.y9 not in (7, 8, 11):
                while True:
                    t.at(18, 10, 69)
                    y3 = int(self.g("OP PRINTER = 2 / OP SCHERM = 1 /EINDE = 0 (ANDERE PRINTER=-1): ", 3, leeg=1))
                    if y3 in (0, 1, 2):
                        break
                if y3 == 0:
                    continue
                if y3 == 2:
                    keuze = kies_uitvoer(t, 1, 30)
                    if keuze == 0:
                        continue
            self.y3, self.keuze = y3, keuze
            with open(pad, "rb") as f:
                self.x3 = [None] + [r[:256] for r in f.read().decode("latin-1").split("\r\n")]
            return pad

    @staticmethod
    def _dir(map_, begin):
        """dir <map><zoekstring>*.XML /OD."""
        namen = [os.path.basename(p) for p in glob.glob(os.path.join(map_, begin + "*.XML"))]
        namen = [n for n in namen if n.upper().startswith(begin.upper())]
        namen.sort(key=lambda n: os.path.getmtime(os.path.join(map_, n)))
        return namen

    def _x3(self, i):
        return self.x3[i] if 0 < i < len(self.x3) else ""

    def _zoek(self, i0, begin, fout="FOUT IN XML-bestand"):
        while self._x3(i0)[:len(begin)] != begin:
            i0 += 1
            if i0 > 9999:
                raise _Stop(fout)
        return i0

    @staticmethod
    def _tussen(lijn, begin, eind):
        pe = lijn.find(eind) + 1
        return lijn[begin - 1:pe - 1] if pe > 0 else lijn[begin - 1:]

    def analyse_sepa(self, w):
        """ANALYSE VAN XML BESTAND - SEPA BETALINGEN (16390): kop; daarna (behalve bij 7/8) de opdrachten."""
        t = self.t
        if self.y3 == 1:
            t.cls()
        i0 = self._zoek(1, "<CreDtTm>")
        self.datum0 = self._x3(i0)[9:28]
        i0 = self._zoek(i0, "<DbtrAcct>")
        i0 = self._zoek(i0, "<IBAN>")
        self.i0 = i0
        self.nr0, self.som = 1, 0.0
        self.lijst = []
        dt = self.datum0
        w("BESTANDSDATUM (YYYY-MM-DD): " + _r(dt[:10]) + "  " + _r(dt[10:11]) + "  " + _r(dt[11:]))
        w("REK.NR. OPDRACHTGEVER : " + _r(self._x3(i0)[6:22]))  # 16620: na REM "...": PRINT ...
        w("")
        if self.y9 in (7, 8):
            return
        self.opdrachten_sepa()
        self.toon_opdrachten(w, dom=False)

    def opdrachten_sepa(self):
        """OPZOEKEN BETAALGEG - SEPA BETALING (18290)."""
        i0 = self.i0
        o1 = len(self.x3)
        while True:
            while self._x3(i0)[:13] != "<CdtTrfTxInf>":
                i0 += 1
                if i0 > 9999 or i0 >= o1:
                    return
            i00 = i0
            while True:
                while self._x3(i00)[:9] != "<InstdAmt":
                    i00 += 1
                    if i00 > 9999 or i00 > o1:
                        return
                e = {}
                e["bedrag"] = self._tussen(self._x3(i00), 21, "</InstdAmt>")[:20]
                self.som += float(e["bedrag"] or 0)
                i00 = self._zoek(i00, "<BIC>", "fout bij BIC")
                e["bic"] = self._tussen(self._x3(i00), 6, "</BIC>")[:11]
                i00 = self._zoek(i00, "<Nm>", "fout in naam")
                e["naam"] = self._tussen(self._x3(i00), 5, "</Nm>")[:35]
                i00 = self._zoek(i00, "<IBAN>", "fout bij IBAN")
                e["iban"] = self._tussen(self._x3(i00), 7, "</IBAN>")[:34]
                i00 = self._zoek(i00, "<Ustrd>", "fout bij INFO")
                if "</Ustrd>" not in self._x3(i00):
                    raise _Stop("Fout in file Ustrd")
                e["info"] = self._tussen(self._x3(i00), 8, "</Ustrd>")[:200]
                e["mand"] = e["dom80"] = ""
                self.lijst.append(e)
                self.nr0 += 1

    def analyse_dom(self, w):
        """ANALYSE VAN XML BESTAND - GEDOMICILIEERDE BETALINGEN (16860)."""
        t = self.t
        if self.y3 == 1:
            t.cls()
        self.nr0, self.som, somtot = 1, 0.0, 0.0
        self.lijst = []
        i0 = self._zoek(1, "<MsgId>")
        soort = self._tussen(self._x3(i0), 8, "</MsgId>")
        self.domcon = 1 if soort == "DOM80CON" else 0
        i0 = self._zoek(i0, "<CreDtTm>")
        self.datum0 = self._x3(i0)[9:28]
        if self.domcon == 1:
            i0 = self._zoek(i0, "<CtrlSum>", "fout in CtrlSum")
            somtot = float(self._tussen(self._x3(i0), 10, "</CtrlSum>") or 0)
        i0 = self._zoek(i0, "<ReqdColltnDt>", "FOUT IN XML-bestand ReqColltnDt")
        datum4 = self._x3(i0)[14:24]
        i0 = self._zoek(i0, "<CdtrAcct>")
        i0 = self._zoek(i0, "<IBAN>")
        iban0 = self._x3(i0)[6:22]
        self.i0 = i0
        dt = self.datum0
        w("BESTANDSDATUM (YYYY-MM-DD): " + _r(dt[:10]) + "  " + _r(dt[10:11]) + "  " + _r(dt[11:]))
        if self.domcon == 1:
            w("TOTAAL BEDRAG GEDOMICILIEERD : " + wnum(somtot))
        w("DATUM DOMICILIERING  : " + _r(datum4))
        w("REK.NR. OPDRACHTGEVER : " + _r(iban0))
        w("")
        if self.y9 in (7, 8):
            return
        self.opdrachten_dom()
        self.toon_opdrachten(w, dom=True)

    def opdrachten_dom(self):
        """OPZOEKEN BETAALGEG - GEDOMICILIEERDE BETALINGEN (17610)."""
        i0 = self.i0
        o1 = len(self.x3)
        while True:
            while self._x3(i0)[:14] != "<DrctDbtTxInf>":
                i0 += 1
                if i0 > 9999 or i0 >= o1:
                    return
            i00 = i0
            while True:
                while self._x3(i00)[:9] != "<InstdAmt":
                    i00 += 1
                    if i00 > 9999 or i00 > o1:
                        return
                e = {"dom80": "", "mand": ""}
                e["bedrag"] = self._tussen(self._x3(i00), 21, "</InstdAmt>")[:20]
                self.som += float(e["bedrag"] or 0)
                i00 = self._zoek(i00, "<MndtId>", "FOUT in XML - MndtID")
                e["mand"] = self._tussen(self._x3(i00), 9, "</MndtId>")[:35]
                if self.domcon == 1:
                    i00 = self._zoek(i00, "<OrgnlMndtId>", "FOUT in XML -OrgnlMndtID")
                    e["dom80"] = self._x3(i00)[13:30]
                i00 = self._zoek(i00, "<BIC>", "fout bij BIC")
                e["bic"] = self._tussen(self._x3(i00), 6, "</BIC>")[:11]
                i00 = self._zoek(i00, "<Nm>", "fout in naam")
                e["naam"] = self._tussen(self._x3(i00), 5, "</Nm>")[:35]
                i00 = self._zoek(i00, "<IBAN>", "fout bij IBAN")
                e["iban"] = self._tussen(self._x3(i00), 7, "</IBAN>")[:34]
                i00 = self._zoek(i00, "<Ustrd>", "fout bij INFO")
                if "</Ustrd>" not in self._x3(i00):
                    raise _Stop("Fout in file Ustrd")
                e["info"] = self._tussen(self._x3(i00), 8, "</Ustrd>")[:200]
                self.lijst.append(e)
                self.nr0 += 1

    def toon_opdrachten(self, w, dom):
        """Display opdrachten (16670 / 17410)."""
        t = self.t
        y3 = self.y3
        ln0, ln1 = 5, (18 if y3 == 1 else 44)
        lijst = self.lijst or [{"naam": "", "iban": "", "bic": "", "bedrag": "", "info": "", "mand": "", "dom80": ""}]
        stop = False
        for e in lijst:
            w("NAAM : " + _r(e["naam"]))
            w("IBAN : " + _r(e["iban"]).ljust(43) + "BIC  : " + _r(e["bic"]))
            if dom:
                b = "BEDRAG:" + _r(e["bedrag"])
                w(b.ljust(49) + ("DOM80: " + _r(e["dom80"]) if self.domcon == 1 else "MNDREF:" + _r(e["mand"])))
                w("INFO: " + _r(e["info"]))
            else:
                w("BEDRAG:" + _r(e["bedrag"]))
                info = e["info"]
                if y3 == 1 and len(info.rstrip()) >= 71:
                    w("INFO  :" + info[:71])
                    w(" " * 7 + _r(info[71:99]))
                else:
                    w("INFO  :" + _r(info))
            w("")
            ln0 += 5
            if ln0 >= ln1:
                if y3 != 1:
                    self.druk.hx("\f")
                    ln0, ln1 = 0, 44
                else:
                    ln0, ln1 = 0, 17
                    t.at(22, 0, 79)
                    if t.invoer("DRUK RETURN VOOR VERVOLG (0=EINDE) : ", 4) == "0":
                        stop = True
                        break
                    t.cls()
        if dom and not stop:
            ln0 += 2
            if ln0 >= ln1:
                if y3 != 1:
                    self.druk.hx("\f")
                else:
                    t.at(22, 0, 79)
                    if t.invoer("DRUK RETURN VOOR VERVOLG (0=EINDE) : ", 4) == "0":
                        stop = True
                    else:
                        t.cls()
        if not stop:
            w("")
            w("TOT. BEDRAG: " + wnum(self.som))
        if y3 == 1:
            if not stop:
                t.p(" " * 35)
                t.invoer("GEEN VERDERE INFO (DRUK RETURN) : ", 4)
        else:
            self.druk.hx("\f")
            lever_af(t, self.druk.wang().rapport("paydisk5", formulier=0, kopies=1), self.keuze)

    def _schrijver(self):
        if self.y3 == 1:
            return lambda s: self.t.p(s, eind="\n")
        self.druk = Druk()
        return lambda s: self.druk.p(s)

    def lees_xml(self):
        pad = self.keuze_xml(1)
        w = self._schrijver()
        if self.y2 == 3:
            self.analyse_dom(w)
        else:
            self.analyse_sepa(w)
        return pad

    # ------------------------------------------------------------------ 6 historiek
    def historiek(self):
        self.lees_xml()

    # ------------------------------------------------------------------ 7 afboeken (5760)
    def afboeken(self):
        t = self.t
        while True:
            t.cls()
            t.p("AFBOEKEN PC BANKING-BESTAND NA VERWERKING IN PC BANKING")
            self.y3 = 1
            self.lees_xml()
            t.p(eind="\n")
            y6 = self.g("MAG DIT BESTAND AFGEBOEKT WORDEN (JA=1 / NEE = 0) : ", 2, leeg=0)
            if y6 == 1:
                break
        self.bezet()
        self.pas_records_aan()
        self.c9 = 0
        self.vrije_plaats(getattr(self, "c8", 0))
        self.vrijmaken()
        t.p(eind="\n")
        t.invoer("BESTAND AFGEBOEKT ALS ZIJNDE VERSTUURD (DRUK RETURN) : ", 4)

    def pas_records_aan(self):
        """Betaalgegevens + OPZOEKEN SPECIFIEK RECORD IN PAY-FILE (10730) voor elke opdracht."""
        if self.y2 == 3:
            self.opdrachten_dom()
        else:
            self.opdrachten_sepa()
        lijst = self.lijst or [{"dom80": "", "mand": "", "iban": "", "bedrag": "0"}]
        for e in lijst:
            if self.y2 == 3:
                r1 = e["dom80"][5:17] if self.domcon == 1 else e["mand"]
            else:
                r1 = e["iban"]
            try:
                p = float(e["bedrag"] or 0)
            except ValueError as ex:
                raise _Stop("ERR (CONVERT BEDRAG$)") from ex
            self.specifiek(r1, p)

    def specifiek(self, r1, p):
        """OPZOEKEN SPECIFIEK RECORD IN PAY-FILE (10730): het eerste passende record leegmaken (7) of
        heractiveren (8)."""
        for i7 in range(1, 201):
            rec = self.pay(i7)
            c2 = int(rec["c"][2]) % 10
            if c2 == 0 or c2 != self.y2:
                continue
            d = None
            if c2 == 3:
                k00 = rec["r"][3]
                if k00 == 0:
                    raise _Stop("Fout in klantnr")
                k0, _, _, t02, _ = self.klant(k00)
                if int(k0) != k00:
                    raise _Stop("fout in ophalen klant")
                d = self.domsepa(t02[1])
            p3 = rec["r"][4] / 100
            if c2 == 3:
                r12 = d["dom80"] if self.domcon == 1 else d["ref2"]
                ok = r12.rstrip() == r1.rstrip() and round(p, 2) == round(p3, 2)
            else:
                ok = rec["iban"].rstrip() == r1.rstrip() and round(p, 2) == round(p3, 2)
            if not ok:
                continue
            if self.y9 == 7:
                rec = self.leeg_rec()
                if self.y2 == 3 and d["stat"] != "2":  # 11210 REM "voor aanpassen": IF STAT$="2" THEN 11250
                    d["stat"] = "2"
                    self.domsepa_schrijf(d)
            elif self.y9 == 8:
                rec["c"][1] = 0
            self.pay_schrijf(i7, rec, f"PAYDISK5 job {self.y9}")
            return

    # ------------------------------------------------------------------ 8 verwijderen / heractiveren (6160)
    def verwijderen(self):
        t = self.t
        while True:  # 6180
            t.cls()
            t.p("VERWIJDEREN PC BANKING-BESTAND NOG VOOR HET VERSTUREN MET PC BANKING", eind="\n")
            t.p(eind="\n")
            t.p("HERACTIVEREN IS ENKEL MOGELIJK WANNEER PC BANKING BESTAND NIET WERD AFGEBOEKT")
            while True:
                t.at(16, 10).p("2 = BETALINGEN DEFINIIEF VERWIJDEREN")
                t.at(17, 10).p("1 = BETALINGEN HERACTIVEREN IN PAY BESTAND")
                t.at(19, 10).p("0=EINDE")
                t.at(21, 10)
                y7 = int(self.g("WELKE JOB : ", 3))
                if y7 in (0, 1, 2):
                    break
            if y7 == 0:
                return
            self.y3 = 1
            pad = self.lees_xml()
            t.p(eind="\n")
            if y7 == 2:
                if self.g("MAG BESTAND DEFINITEF GESCHRAPT WORDEN (JA=1 / NEE = 0) : ", 2, leeg=0) != 1:
                    continue
                self._wis(pad)
                continue
            if self.g("MAG DIT BESTAND HERACTIVEERD WORDEN (JA=1 / NEE = 0) : ", 2, leeg=0) != 1:
                continue
            self.bezet()  # 6350 REM "1" : GOSUB 5140
            self.pas_records_aan()
            self.vrijmaken()
            self._wis(pad)

    def _wis(self, pad):
        if os.path.splitdrive(os.path.abspath(pad))[0].upper() == "J:":
            raise _Stop("NOOIT OP J: WISSEN")
        try:
            os.remove(pad)
        except OSError:
            pass

    # ------------------------------------------------------------------ 1 manueel toevoegen (6520)
    def toevoegen(self):
        t = self.t
        while True:  # 6540
            t.cls()
            t.at(0, 10).p("MANUEEL ELEMENTEN TOEVOEGEN AAN PAYFILE")
            t.at(3, 10).p("4 = CHEQUE")
            t.at(4, 10).p("3 = DOMICILIERING")
            t.at(5, 10).p("2 = NIET SEPA OVERSCHRIJVING (NOG NIET IN GEBRUIK)")
            t.at(6, 10).p("1 = SEPA OVERSCHRIJVING")
            t.at(8, 10).p("0 = EINDE")
            t.at(11, 10)
            y7 = int(self.g("WELKE JOB : ", 3, leeg=1))
            if y7 == 0:
                return
            if y7 not in (1, 3, 4):
                continue
            if y7 == 4:
                self.ret("CHEQUES: NIET OMGEZET (DRUK RETURN) : ", 20)
                continue
            self.bezet()
            gevonden = False
            while self.c9 <= 200:
                rec = self.pay(self.c9)
                if rec["c"][2] == 0:
                    gevonden = True
                    break
                self.c9 += 1
            if not gevonden:
                self.ret("PAY-BESTAND IS VOL (DRUK RETURN) : ", 20, 10, 0)
            else:
                nieuw = self.sepa_invoer(rec) if y7 == 1 else self.dom_invoer(rec)
                if nieuw is not None:
                    self.pay_schrijf(self.c9, nieuw, "PAYDISK5 manueel")
                    self.vrije_plaats(self.c9)
            self.vrijmaken()

    def iban_invoer(self, r2, r, k, n):
        """IBAN ingeven (7450-7630 / 8100-8280): (R2$, BIC$ of None, LCD) of None bij '.'."""
        t = self.t
        while True:
            t.at(r, k, n)
            r2 = self.lin(r2, 34)
            if r2[:1] == ".":
                return None
            r2 = _zonder_spaties(r2, 34)
            if "-" in r2:
                t.at(21, 0, 80)
                t.invoer("GEEN KOPPELTEKENS GEBRUIKEN IN HET IBANNR", 4)
                continue
            r2 = r2.upper()
            land = r2[:2]
            lcd = {"BE": 1, "NL": 2, "GB": 3, "DE": 4, "FR": 5, "LU": 6}.get(land, 0)
            if lcd == 0:
                t.at(21, 0, 80)
                t.invoer("BUITENLANDS IBANNR KAN NIET GECONTROLEERD WORDEN ", 4)
            elif lcd == 1:
                _, d4 = self.test_be(r2)
                if d4 == 1:
                    continue
            else:
                if not iban_buitenland(r2, lcd):
                    t.at(21, 0, 80).p(f"FOUT IN {['', '', 'NEDERLANDS', 'BRITS', 'DUITS', 'FRANS', 'LUXEMBURGS'][lcd]} IBAN NR")
                    continue
            bic = None
            if lcd == 1:
                bic = self.bic(r2)
                if bic.rstrip() in ("VRIJ", "nav", "NAV", "NAP"):
                    t.at(21, 1).p("BIC ONJUIST")  # global5 springt hier naar 8100 (verbeteren); hier opnieuw
                    continue
            return r2, bic, lcd

    def sepa_invoer(self, rec):
        """MANUEEL SEPA OVERSCHRIJVING TOEVOEGEN AAN PAYFILE (7370)."""
        t = self.t
        for r, s in ((12, "Bankcd     : "), (13, "Naam       : "), (14, "Str+nr     : "), (15, "Gemeente   : "),
                     (16, "IBANNR     : "), (17, "Bedrag     : "), (18, "Mededeling : ")):
            t.at(r, 0).p(s)
        t.at(16, 50).p("BIC CODE   : ")
        c2 = 1
        t.at(12, 12).p(wnum(c2))
        n = list(rec["n"])
        iban, bic = rec["iban"], rec["bic"]
        r2 = "."
        stap = 1
        p = 0
        b = rec["b"]
        while True:
            if stap in (1, 2, 3):
                t.at(12 + stap, 12)
                n[stap] = self.lin_min(n[stap], 30)
                if n[stap][:1] == ".":
                    if stap == 1:
                        return None
                    stap -= 1
                    continue
                stap += 1
                continue
            if stap == 4:
                res = self.iban_invoer(r2, 16, 12, 34)
                if res is None:
                    stap = 3
                    continue
                r2, b_bic, lcd = res
                if lcd == 1:
                    bic = b_bic
                    t.at(16, 62, 11).p(_r(bic))
                iban = r2
                t.at(21, 0, 50)
                if lcd != 1:
                    t.at(21, 0, 80).p("BUITENLANDS BICCODE KAN NIET GECONTROLEERD WORDEN")
                    t.at(16, 50).p("BIC CODE   :")
                    t4 = self.lin(bic, 11)
                    if t4.rstrip() == ".":
                        bic = _s(".", 11)
                    if bic != t4:
                        bic = t4.upper()
                        t.at(21, 0, 50)
                    if not (iban.rstrip() != "." and bic.rstrip() != "."):
                        if not (iban.rstrip() == "." and bic.rstrip() == "."):
                            t.at(21, 0, 80)
                            t.invoer("ZOWEL IBAN ALS BICCODE MOETEN INGEVULD WORDEN", 4)
                        continue
                stap = 5
                continue
            if stap == 5:
                t.at(17, 12)
                p = self.g("", 12, leeg=p)
                if p == 0:
                    r2 = "."
                    stap = 4
                    continue
                if p < 0:
                    continue
                stap = 6
                continue
            if stap == 6:
                t.at(18, 12)
                b = self.lin(_s(".", 89), 89)
                if b[:1] == ".":
                    stap = 5
                    continue
                nieuw = dict(rec)
                nieuw["n"] = n
                nieuw["iban"], nieuw["bic"], nieuw["b"] = r2, bic, b
                nieuw["c"] = [None, 0, c2]
                nieuw["r"] = list(rec["r"])
                nieuw["r"][4] = round(p * 100)
                return nieuw

    def _dom_check(self, kl0, r=21):
        """controle of klant mandaat heeft (6900): DOMSEPA-record of None."""
        t = self.t
        k0, n0, _, t02, _ = self.klant(kl0)
        if int(k0) != kl0:
            t.at(r, 0, 80).p("fout in ophalen klant")
            return None, None
        if t02[1] == 0:
            t.at(r, 0, 80).p("FOUT GEEN LINK TUSSEN KLANT EN DOMSEPA BESTAND")
            return None, None
        d = self.domsepa(t02[1])
        try:
            k000 = int(d["ref1"].strip())
        except ValueError as e:
            raise _Stop("ERR (CONVERT REF1$)") from e
        if k000 != kl0:
            t.at(r, 0, 80).p("FOUT IN LINK TUSSEN KLANT EN DOMSEPA BESTAND - VERKEERD KLANTNR")
            return None, None
        return d, n0

    def dom_invoer(self, rec):
        """MANUEEL DOMICILIERING TOEVOEGEN AAN PAYFILE (6820)."""
        t = self.t
        t.at(13, 0).p("Bankcd     : ")
        t.at(13, 50).p("Kl.nr XXXXX: ")
        for r, s in ((14, "Naam       : "), (15, "Str+nr     : "), (16, "Gemeente   : "), (17, "Mandaatnr. : "),
                     (18, "Bedrag     : "), (19, "Mededeling : ")):
            t.at(r, 0).p(s)
        c2 = 3
        t.at(13, 12).p(wnum(c2))
        n = list(rec["n"])
        r_ = list(rec["r"])
        p = 0
        stap = 0
        while True:
            if stap == 0:
                t.at(13, 64)
                kl0 = int(self.g("", 6, leeg=0))
                if kl0 == 0:
                    return None
                if kl0 < 0 or kl0 > 19999:
                    continue
                r_[3] = kl0
                d, n0 = self._dom_check(kl0)
                if d is None:
                    continue
                stap = 1
                continue
            if stap in (1, 2, 3):
                oud = n0[stap] if stap < 3 else n0[3][:29]
                t.at(13 + stap, 12)
                n[stap] = self.lin_min(oud, 30)
                if n[stap][:1] == ".":
                    stap -= 1
                    continue
                stap += 1
                continue
            if stap == 4:
                iban, bic = d["iban0"], d["bic0"]
                t.at(18, 12)
                p = self.g("", 12, leeg=p)
                if p == 0:
                    continue
                if p < 0:
                    continue
                stap = 5
                continue
            if stap == 5:
                b = "GEDOMICILIEERDE FACTNR.: .      van      ".ljust(89)
                while True:
                    t.at(19, 12)
                    b = self.lin(b[:60], 60) + b[60:]
                    if b[25] == ".":
                        break
                    if b[25] == " " or b[37] == " ":
                        continue
                    try:
                        d09 = int(b[36:42])
                    except ValueError:
                        continue
                    if not _datum_ok(d09):
                        continue
                    nieuw = dict(rec)
                    nieuw["n"] = n
                    nieuw["iban"], nieuw["bic"], nieuw["b"] = iban, bic, b
                    nieuw["c"] = [None, 0, c2]
                    r_[4] = round(p * 100)
                    nieuw["r"] = r_
                    return nieuw
                stap = 4

    # ------------------------------------------------------------------ 2 verbeteren (3280)
    def verbeteren(self):
        t = self.t
        while True:  # 3300
            t.cls()
            t.at(0, 10).p("VERBETEREN VAN PAY-FILE GEGEVENS")
            t.at(3, 10).p("4 = CHEQUE")
            t.at(4, 10).p("3 = DOMICILIERING")
            t.at(5, 10).p("2 = NIET SEPA OVERSCHRIJVING (NOG NIET IN GEBRUIK)")
            t.at(6, 10).p("1 = SEPA OVERSCHRIJVING")
            t.at(8, 10).p("0 = EINDE")
            t.at(11, 10)
            y7 = int(self.g("WELKE JOB : ", 3, leeg=1))
            if y7 == 0:
                return
            if y7 not in (1, 3, 4):
                continue
            if y7 == 4:
                self.ret("CHEQUES: NIET OMGEZET (DRUK RETURN) : ", 20)
                continue
            self.bezet()
            self.verbeter_lijst(y7)
            self.vrijmaken()
            return

    def verbeter_lijst(self, y7):
        t = self.t
        i5, i6 = 1, 0
        s = {}
        i = 0
        while i < 200:
            i += 1
            if i6 != 1 and (i5 - 1) % 10 == 0:
                i6 = i5
                s = {}
                t.cls()
                if y7 == 1:
                    t.p(pu(I3620, "NR", "VC", "BC", "NAAM", "IBANNR", "BICCD", "BEDRAG"))
                else:
                    t.p(pu(I3630, "NR", "VC", "BC", "NAAM", "MANDAATNR", "KLNR", "BEDRAG"))
            rec = self.pay(i)
            c2 = int(rec["c"][2]) % 10
            p = rec["r"][4] / 100
            if c2 == y7:
                s[(i5 - 1) % 10 + 1] = i
                t.at((i5 - 1) % 10 + 1, 0, 160)
                if y7 == 1:
                    t.p(pu(I3620, i5, rec["c"][1], c2, rec["n"][1], rec["iban"], rec["bic"], p))
                else:
                    kl0 = rec["r"][3]
                    d, _ = self._dom_check(int(kl0))
                    if d is None:
                        t.invoer(None, 4)
                    else:
                        t.p(pu(I3630, i5, rec["c"][1], c2, rec["n"][1], d["ref2"], kl0, p))
                i5 += 1
            if not ((i5 - 1) % 10 != 0 and i != 200) and i5 != 1:
                while True:  # 3650 / 3670
                    t.at(11, 0, 0)
                    t.at(17, 10)
                    y4 = self.g("WELKE BETALING WIJZIGEN (RET=VOLGENDE SERIE / 0=EINDE) : ", 4, leeg=999)
                    if y4 == 999:
                        break
                    if y4 == 0:
                        i = 200
                        break
                    if y4 > 200 or y4 > i5 - 1 or y4 < i6:
                        continue
                    nr = s.get((int(y4) - 1) % 10 + 1)
                    if nr is None:
                        continue
                    r = self.pay(nr)
                    if y7 == 1:
                        r = self.verbeter_sepa(r, int(y4))
                    else:
                        r = self.verbeter_dom(r, int(y4))
                    self.pay_schrijf(nr, r, "PAYDISK5 verbeteren")
                i6 = 0
        if i5 == 1:
            t.p(eind="\n")
            t.invoer("GEEN INFO AANWEZIG (DRUK RETURN) : ", 4)

    def verbeter_sepa(self, rec, y4):
        """VERBETEREN BINNENLANDSE BETALING - PAYFILE (7820)."""
        t = self.t
        c, n = list(rec["c"]), list(rec["n"])
        c2 = int(c[2]) % 10
        p = rec["r"][4] / 100
        iban, bic, b = rec["iban"], rec["bic"], rec["b"]
        r_ = list(rec["r"])
        while True:  # 7870
            t.at(11, 0, 80).p("NR :", wnum(y4))
            t.at(12, 0, 80).p("-1- Verwerkingscd : ", wnum(c[1]))
            t.at(12, 40).p("-2- Bankcd : ", wnum(c2))
            t.at(13, 0, 80).p("-3- Naam       : ", _r(n[1]))
            t.at(14, 0, 80).p("-4- Str        : ", _r(n[2]))
            t.at(15, 0, 80).p("-5- Gemeente   : ", _r(n[3]))
            t.at(16, 0, 80).p("-6- Rekeningnr : ", _r(iban))
            t.at(16, 50, 30).p("BIC CODE: ", _r(bic))
            t.at(17, 0, 80).p("-7- Bedrag     : ", wnum(p))
            t.at(18, 0, 160).p("-8- Mededeling : ", _r(b))
            t.at(20, 0, 240)
            y5 = int(self.g("Geef Nr te wijzigen (99=ALLES WISSEN / 0=EINDE) : ", 3, leeg=0))
            if y5 == 0:
                break
            if y5 == 99:
                n = [None, ".", ".", "."]
                iban = bic = b = "."
                p, c2 = 0, 0
                r_ = [None, 0, 0, 0, 0]
                c = [None, 0, 0]
                break
            if not 1 <= y5 <= 8:
                continue
            t.at(21, 0, 80)
            if y5 == 1:
                c[1] = self.g("Verwerkingscd : " + wnum(c[1]), 3, leeg=c[1])
            elif y5 == 2:
                c2 = int(self.g("Bankcd : " + wnum(c2), 3, leeg=c2))
                c[2] = int(c[2]) // 10 * 10 + c2
            elif 3 <= y5 <= 5:
                n[y5 - 2] = self.lin_min(n[y5 - 2], 30, ["Naam : ", "Str+nr : ", "Gemeente: "][y5 - 3])
            elif y5 == 6:
                t.p("IBANNR : ")
                v = self.lin_min(_zonder_spaties(iban), 34)
                if v[:1] == ".":
                    iban = bic = "."
                    break
                res = self._iban_verbeter(v)
                if res is not None:
                    iban, nbic = res
                    if nbic is not None:
                        bic = nbic
            elif y5 == 7:
                p = self.g("Bedrag : " + wnum(p), 12, leeg=p)
            elif y5 == 8:
                t.p("-8- Mededeling : ")
                b = self.lin_min(b, 89)
        t.at((y4 - 1) % 10 + 1, 0)
        t.p(pu(I3620, y4, c[1], c2, n[1], iban, bic, p))
        r_[4] = round(p * 100)
        return {"n": n, "iban": iban, "bic": bic, "r": r_, "b": b, "c": c}

    def _iban_verbeter(self, r2):
        """8110-8390: (IBAN, BIC of None) of None."""
        t = self.t
        while True:
            r2 = _zonder_spaties(r2, 34)
            if "-" in r2:
                t.at(21, 0, 80)
                t.invoer("GEEN KOPPELTEKENS GEBRUIKEN IN HET IBANNR", 4)
            else:
                r2 = r2.upper()
                lcd = {"BE": 1, "NL": 2, "GB": 3, "DE": 4, "FR": 5, "LU": 6}.get(r2[:2], 0)
                fout = False
                if lcd == 0:
                    t.at(22, 1)
                    t.invoer("BUITENLANDS IBANNR KAN NIET GECONTROLEERD WORDEN ", 4)
                elif lcd == 1:
                    fout = self.test_be(r2)[1] == 1
                else:
                    fout = not iban_buitenland(r2, lcd)
                if not fout:
                    if lcd == 1:
                        bic = self.bic(r2)
                        if bic.rstrip() not in ("VRIJ", "nav", "NAV", "NAP"):
                            t.at(22, 1, 50)
                            return r2, bic
                        t.at(22, 1).p("BIC ONJUIST")
                    else:
                        t.at(22, 1).p("BUITENLANDS BICCODE KAN NIET GECONTROLEERD WORDEN")
                        t.at(21, 50)
                        t4 = self.lin(" " * 11, 11, "BICCODE: ")
                        if t4.rstrip() == ".":
                            return _s(".", 34), _s(".", 11)
                        return r2, t4.upper()
            t.at(21, 0, 80)
            r2 = self.lin_min(r2, 34, "IBANNR : ")
            if r2[:1] == ".":
                return _s(".", 34), _s(".", 11)

    def verbeter_dom(self, rec, y4):
        """VERBETEREN DOMICILIERING - PAYFILE (8490)."""
        t = self.t
        c, n = list(rec["c"]), list(rec["n"])
        c2 = int(c[2]) % 10
        p = rec["r"][4] / 100
        iban, bic, b = rec["iban"], rec["bic"], rec["b"]
        r_ = list(rec["r"])
        kl0 = int(r_[3])
        d, _ = self._dom_check(kl0) if kl0 else (None, None)
        ref2 = d["ref2"] if d else " "
        while True:  # 8540
            t.at(11, 0, 0).p("NR :", wnum(y4))
            t.at(12, 0).p("-1- Verwerkingscd : ", wnum(c[1]))
            t.at(12, 40).p("-2- Bankcd : ", wnum(c2))
            t.at(13, 0).p("-3- Naam       : ", _r(n[1]))
            t.at(14, 0).p("-4- Str        : ", _r(n[2]))
            t.at(15, 0).p("-5- Gemeente   : ", _r(n[3]))
            t.at(16, 0).p("-6- Mandaatnr. : ", _r(ref2))
            t.at(17, 0).p("-7- Bedrag     : ", wnum(p))
            t.at(18, 0).p("-8- Mededeling : ", _r(b))
            t.at(19, 0).p("-9- Klantnr.   : ", wnum(kl0))
            t.at(19, 40).p("-10- Datum uitvoering(XXXXXX):", b[36:42])
            t.at(20, 0)
            y5 = int(self.g("Geef Nr te wijzigen (99=ALLES WISSEN / 0=EINDE) : ", 3, leeg=0))
            if y5 == 0:
                break
            if y5 == 99:
                n = [None, ".", ".", "."]
                iban = bic = b = "."
                p, c2 = 0, 0
                r_ = [None, 0, 0, 0, 0]
                c = [None, 0, 0]
                break
            if not 1 <= y5 <= 10 or y5 == 6:
                continue
            t.at(21, 0, 80)
            if y5 == 1:
                c[1] = self.g("Verwerkingscd : " + wnum(c[1]), 3, leeg=c[1])
            elif y5 == 2:
                c2 = int(self.g("Bankcd : " + wnum(c2), 3, leeg=c2))
                c[2] = int(c[2]) // 10 * 10 + c2
            elif 3 <= y5 <= 5:
                n[y5 - 2] = self.lin_min(n[y5 - 2], 30, ["Naam : ", "Str+nr : ", "Gemeente: "][y5 - 3])
            elif y5 == 7:
                p = self.g("Bedrag : " + wnum(p), 12, leeg=p)
            elif y5 == 8:
                t.at(18, 17)
                b = self.lin_min(b[:60], 60) + b[60:]
            elif y5 == 9:
                while True:
                    t.at(19, 16)
                    k = int(self.g("", 6, leeg=kl0))
                    if k == 0:
                        break
                    if k < 0 or k > 19999:
                        continue
                    r_[3] = k
                    dd, _ = self._dom_check(k)
                    if dd is None:
                        continue
                    kl0, d, ref2 = k, dd, dd["ref2"]
                    iban, bic = dd["iban0"], dd["bic0"]
                    break
            elif y5 == 10:
                t.at(19, 70)
                b = b[:36] + self.lin(b[36:42], 6) + b[42:]
        t.at((y4 - 1) % 10 + 1, 0)
        t.p(pu(I3630, y4, c[1], c2, n[1], ref2, kl0, p))
        r_[4] = round(p * 100)
        return {"n": n, "iban": iban, "bic": bic, "r": r_, "b": b, "c": c}

    # ------------------------------------------------------------------ 10 DOMSEPA (24890)
    def domsepa_job(self):
        t = self.t
        while True:  # 24930
            t.cls()
            t.at(0, 10).p("INBRENGEN & WIJZIGEN DOMICILIERINGEN")
            t.at(4, 10)
            nr01 = int(self.g("GEEF NR TE WIJZIGEN", 4))
            if nr01 <= 0:
                self.domsepa_lijst()
                return
            if nr01 >= 100:
                continue
            d = self.domsepa(nr01)
            nieuw = 1 if d["iban0"].rstrip() == "." else 0
            self.domsepa_wijzig(d, nieuw)

    def domsepa_wijzig(self, d, nieuw):
        t = self.t
        velden = [("ref1", "- 1 KLANTNR     : "), ("iban0", "- 2 IBANNR      : "), ("dom80", "- 3 DOM80 NR    : "),
                  ("ref2", "- 4 MANDAAT REF : "), ("dat0", "- 5 DATUM START : "), ("naam", "- 6 NAAM        : "),
                  ("straat", "- 7 STRAAT      : "), ("stad", "- 8 STAD        : "), ("bic0", "- 9 BIC CD      : "),
                  ("stat", "-10 STATUS      : ")]
        lengte = {"ref1": 19, "iban0": 16, "dom80": 12, "ref2": 35, "dat0": 8, "naam": 35, "straat": 35,
                  "stad": 35, "bic0": 11, "stat": 1}

        def v(k):
            return d[k].rstrip()

        while True:  # 25030
            t.cls()
            t.at(0, 10).p("DOMCIELIERING : ", wnum(d["nr"]))
            if nieuw == 1 and v("naam") != "." and v("straat") != "." and v("stad") != "." and v("ref1") != ".":
                d["ref2"] = _s(_cat(d["stad"][:4], d["naam"][:2], d["straat"][:2], d["ref1"]), 35)
                d["stat"] = "1"
            for i, (k, s) in enumerate(velden):
                t.at(2 + i, 0).p(s, _r(d[k]))
            t.at(13, 0)
            nr1 = int(self.g("WAT WIJZIGEN (WISSEN=99 / 0=EINDE / <0 NIETS WIJZIGEN) : ", 3))
            if nr1 < 0:
                return
            if nr1 == 0:
                if all(v(k) != "." for k in lengte if k != "dom80"):
                    if nieuw == 1:
                        self.domsepa_klant(d)
                    self.domsepa_schrijf(d)
                    return
                t.at(15, 40).p("GEGEVENS ZIJN NIET COMPLEET")
                continue
            if nr1 == 99:
                t.at(15, 0)
                if t.invoer("DEZE GEGEVENS WISSEN (JA=1/NEE=RETURN) : ", 2) != "1":
                    continue
                try:
                    int(d["ref1"][:5])
                except ValueError:
                    t.at(15, 40).p("FOUT IN KLANTNR")
                    continue
                k00 = int(d["ref1"][:5])
                for k in lengte:
                    d[k] = _s(".", lengte[k])
                self.domsepa_klant(d, k00=k00)
                self.domsepa_schrijf(d)
                return
            if not 1 <= nr1 <= 10:
                continue
            t.at(15, 0)
            k, s = velden[nr1 - 1]
            if k == "ref1":
                while True:
                    r = self.lin_min(d["ref1"][:5], 5, "- 1 KLNR.(XXXXX): ")
                    if len(r.rstrip()) != 5:
                        continue
                    try:
                        k00 = int(r)
                    except ValueError:
                        t.at(15, 40).p("FOUT IN KLANTNR")
                        continue
                    if 0 <= k00 <= 19999:
                        break
                d["ref1"] = _s(r[:5] + d["ref1"][5:], 19)
                _, n0, _, _, _ = self.klant(k00)
                if nieuw == 1:
                    d["naam"], d["straat"], d["stad"] = _s(n0[1], 35), _s(n0[2], 35), _s(n0[3][:29], 35)
            elif k == "iban0":
                while True:
                    iban = self.lin_min(d["iban0"], 16, s).upper()
                    bic1 = self.controle_iban(iban)
                    if bic1 is not None:
                        break
                    t.at(15, 40).p("IBANNR VERKEERD")
                    t.at(15, 0)
                d["iban0"] = _s(iban, 16)
                if nieuw == 1:
                    d["bic0"] = _s(bic1, 11)
            elif k == "dom80":
                if nieuw != 1:
                    d["dom80"] = self.lin_min(d["dom80"], 12, s)
            elif k == "ref2":
                if v("ref1") == "." or v("naam") == "." or v("stad") == ".":
                    continue
                if nieuw == 1:
                    d["ref2"] = _s(_cat(d["stad"][:4], d["naam"][:2], d["straat"][:2], d["ref1"]), 35)
                d["ref2"] = self.lin_min(d["ref2"], 35, s)
            elif k == "dat0":
                while True:
                    dat = self.lin_min(d["dat0"], 8, "- 5 DATUM START (DDMMJJJJ): ")
                    try:
                        d09 = int(dat)
                    except ValueError:
                        t.at(15, 40).p("FOUT IN DATUM")
                        t.at(15, 0)
                        continue
                    if _datum8_ok(d09):
                        break
                    t.at(15, 0)
                d["dat0"] = dat
            elif k in ("naam", "stad"):
                d[k] = self.lin_min(d[k], 35, s).upper()
            elif k == "straat":
                d[k] = self.lin_min(d[k], 35, s).lower()
            elif k == "bic0":
                d[k] = self.lin_min(d[k], 11, s)
            elif k == "stat":
                if nieuw == 1:
                    d["stat"] = "1"
                while True:
                    st = self.lin_min(d["stat"], 1, "-10 STATUS (0/1/2): ")
                    if st in ("0", "1", "2"):
                        d["stat"] = st
                        break
                    t.at(15, 40).p("STATUS IS VERKEERD")
                    t.at(15, 0)

    def controle_iban(self, iban1):
        """CONTROLE OP INGEBRACHTE IBANNR (26680): BIC1$ of None (FT0=1)."""
        try:
            bn1 = int(iban1[14:16])
            bn2 = 98 - (bn1 * 10 ** 8 + bn1 * 10 ** 6 + 111400) % 97
            if iban1[2:4] != f"{bn2:02d}":
                return None
            bn0 = int(iban1[4:7])
        except ValueError:
            return None
        bic, _, be = self.banken[bn0] if 0 <= bn0 < len(self.banken) else (" ", " ", " ")
        if be.rstrip() == ".":
            be = "BE"
            if be != iban1[:2]:
                return None
        return _zonder_spaties(bic, 11)

    def domsepa_klant(self, d, k00=None):
        """Aanpassen klantgeg (25700): T02(1)=NR01 (0 bij wissen), C0(3)=1 bij de klant."""
        wis = k00 is not None
        if k00 is None:
            try:
                k00 = int(d["ref1"][:5])
            except ValueError:
                return
        k0, _, _, _, w = self.klant(k00)
        t0 = bytearray(bytes(w[8]))
        t02 = unpack(bytes(t0[45:48]), 2)[:3]
        c0 = unpack(bytes(w[7]), 2)[:8]
        t02[0] = 0 if wis else d["nr"]
        c0[2] = 1
        t0[45:48] = pack(t02, 2)
        w[8] = bytes(t0)
        w[7] = pack(c0, 2)
        schrijf_da("D19", k00 + 10000, w, f"PAYDISK5 klant {k00} DOMSEPA")

    def domsepa_lijst(self):
        """Print out (25870)."""
        t = self.t
        t.at(20, 10)
        y = t.invoer("UITPRINTEN DOMSEPA BESTAND (JA=1/EINDE=0/ANDERE PRINTER=-1) : ", 3)
        if y != "1":
            return
        keuze = kies_uitvoer(t, 1, 30)
        if keuze == 0:
            return
        w = Druk()
        w.p("OVERZICHT DOMICIELIERINGEN BIJ DE Fa DHOLLANDER")
        w.hx("\n")
        w.p(pu(I26010, "NR", "REFERTE", "IBANNR", "DOM80 NR", "MANDAAT REF", "STARTDAT", "NAAM", "STRAAT",
               "GEMEENTE", "BIC CD", "S"))
        w.hx("\n")
        ln0 = 5
        for nr in range(1, 401):
            try:
                d = self.domsepa(nr)
            except ValueError:
                break
            if d["naam"].rstrip() == ".":
                continue
            w.p(pu(I26010, nr, d["ref1"], d["iban0"], d["dom80"], d["ref2"], d["dat0"], d["naam"], d["straat"],
                   d["stad"], d["bic0"], d["stat"]))
            ln0 += 1
            if ln0 >= 60:
                w.hx("\f")
                w.hx("\n")
                ln0 = 2
        w.hx("\f")
        lever_af(t, w.wang().rapport("domsepa", formulier=0, kopies=1, liggend=True), keuze)


def start(t, d):
    Paydisk5(t, d).run()
