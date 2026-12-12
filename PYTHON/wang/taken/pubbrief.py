r"""
AF 20 - UITPRINTEN PUBLICITEITSBRIEVEN (PUBBRIEF, D52, "PUBLICITEITSBR-'PUBBRIEF'- D52-  NR. 20 -MENU.AF").

Zoals global5 (X0 = 0, L0 = 0: geen adresfile DCKLANT, geen overzichtslijst): eerst de printerkeuze, dan
  7 = situatieverslagen (brief PUBLBR02), 6 = adres op omslagen, 5 = adresstroken van 1 publiciteitsadres,
  4 = vervolgbrieven, 3 = adresstroken, 2 = brief op papier zonder briefhoofd, 1 = papier met briefhoofd, 0 = einde.
Bij 1/2/3/6 de adressen: 1 = publiciteitsadressen (D17, per nr of reeks met code), 2/4/5/6/9 = klanten volgens de
1e decimaal (4 = abonnees), per nummer / alfabetisch / per postnr (KLIKEY), per beroep en artikelcodes of per nr,
7 = de klanten van PUBLZAK, 10 = klanten depannages (D14). Klanten met betaalcode 7-9, 17, 18 krijgen niets, bij 16/19
wordt voor een adresstrook gevraagd. Max. 30 postnrs. Alle afdrukken samen als één printjob (zoals de printer pas bij
het einde of na vervolgbrieven/situatieverslagen gesloten wordt). Brieven via tekstin.lees_brief().
"""
from ..gemeen import WangUit, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter
from ..relaties import dc
from ..wangbestand import unpack
from .tekstin import lees_brief
from .uitreks5 import Druk

IMG2750 = " " * 55 + "####### ##,##,##"
N1, N2, N3, N4 = "FIRMA DHOLLANDER A.", "st. pieterskaai 16", "8000 BRUGGE", "RPR BRUGGE  TEL:050/318056"
V1, V2, V3 = "A. DHOLLANDER", "St. Pieterskaai 16", "8000 BRUGGE"


def _s(b, n=30):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _r(b, n=99):
    return _s(b, n).rstrip(" ")


def _num(b):
    """NUM(): aantal tekens vooraan die in een getal mogen staan."""
    n = 0
    for ch in b:
        if chr(ch) in "0123456789 +-.":
            n += 1
        else:
            break
    return n


class _Terug(Exception):
    pass


class Pubbrief:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        self.w = Druk()
        self.l9 = 0
        self.t1 = self.t2 = 0
        self.l2 = 1
        self.b = [" " * 62] * 36
        self.n0 = ""
        self.a1 = 0
        self.a0 = [0] * 6
        self.m = 0
        self.t8 = 0
        self.tt = 2
        self.v2 = 0

    def g(self, prompt, lengte=6, leeg=None):
        while True:
            v = self.t.getal(prompt, lengte, leeg=leeg)
            if isinstance(v, (int, float)):
                return v

    def afleveren(self):
        """CLOSE PRINT DEVICE."""
        if self.w.leeg():
            return
        u = WangUit()
        u.stukken = [self.w.tekst()]
        self.w = Druk()
        lever_af(self.t, u.rapport("pubbrief", formulier=0, kopies=1, liggend=False), self.keuze)

    # ------------------------------------------------------------------ hoofdmenu (710-1340)
    def run(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("UITPRINTEN PUBLICITEITS BRIEVEN - ALAIN")
        w = dc("D17", "PUBLI")
        self.ps = [_s(x, 30) for x in w[30:60]]
        self.a = [None] + list(dc("D19", "KLIENTA")[:55])
        self.keuze = kies_uitvoer(t, 2, 30)
        if self.keuze == 0:
            return
        try:
            self.menu()
        finally:
            self.afleveren()

    def menu(self):
        t = self.t
        while True:  # 910
            self.t8 = 0
            t.cls()
            for r, s in enumerate(("7 = SITUATIE-VERSLAGEN", "6 = ADRES OP OMSLAGEN PRINTEN",
                                   "5 = ADRESSTROOK (1 per ADRES)", "4 = VERVOLGBRIEF", "3 = ADRES STROOK",
                                   "2 = PAPIER ZONDER BRIEFHOOFD", "1 = PAPIER MET BRIEFHOOFD"), 1):
                t.at(r, 0).p(s)
            t.at(9, 0)
            b = int(self.g("0 = EINDE : ", 2))
            if b == 0:
                return
            if not 0 < b <= 7:
                continue
            self.bb = b
            if b == 7:
                self.f, l3, self.l2, self.l9, self.t2 = 2, 1, 2, 1, 0
                if not self.lees_brief():
                    continue
                self.reeks("AANTAL SITUATIE-VERSLAGEN : ", (12, 0))
                continue
            if b == 5:
                self.stroken_1_adres()
                continue
            if b == 6:
                if not self.omslagen_start():
                    continue
                self.adressen()
                continue
            if b == 3:
                self.adressen()
                continue
            while True:
                t.at(12, 10)
                f = int(self.g("UITSCHRIJVEN VAN BRIEF NR. : ", 3))
                if 0 <= f <= 99:
                    self.f = f
                    if self.lees_brief():
                        break
            t.at(13, 10)
            self.t1 = int(self.g("LIJNNR MET NAAM(0=GEEN) : ", 3, leeg=self.t1))
            t.at(14, 10)
            self.t2 = int(self.g("EXTRA TUSSENLIJNEN NA LIJN 2 (JA=1/NEE=0) : ", 2, leeg=self.t2))
            t.at(16, 10)
            l3 = int(self.g("EERSTE LIJN PRINTEN (JA=RETURN /NEEN=1) : ", 2, leeg=0))
            self.l2 = 1 if l3 == 0 else 2
            self.l9 = 1
            if b == 4:
                self.reeks("AANTAL VERVOLGBRIEVEN : ", None)
                continue
            self.adressen()

    def lees_brief(self):
        b = lees_brief(f"PUBLBR{self.f:02d}")
        if b is None:
            self.t.p("BRIEFNR IS ONGELDIG (DRUK RETURN) : ")
            self.t.invoer(None, 2)
            return False
        self.b = b
        return True

    def reeks(self, prompt, at):
        """Vervolgbrieven / situatieverslagen (1110-1340)."""
        t = self.t
        if at:
            t.at(*at)
        else:
            t.p(eind="\n")
        a = int(self.g(prompt, 4, leeg=0))
        self.w.t("\x1bCH")  # SET PAGE LENGHT - 72 LIJNEN
        for _ in range(a):
            self.publi_brief()
        self.afleveren()

    # ------------------------------------------------------------------ adressen (1380-2700)
    def adressen(self):
        try:
            self._adressen()
        except _Terug:  # FILE OK = 0: terug naar de keuze (910)
            pass

    def _adressen(self):
        t = self.t
        while True:  # 1380
            self.b0 = self.s = self.p1 = 0
            for r, s in enumerate(("10 = KL. DEPANNAGES", " 9 = KL. ELECTRABEL", " 7 = VOLGENS ZAKENCIJFER",
                                   " 6 = KL SIEMENS", " 5 = KL DHOLLANDER", " 4 = KL ABONNEES", " 2 = KL DEPAGAS",
                                   " 1 = ADRESSEN UIT PUBLI-BESTAND"), 1):
                t.at(r, 40).p(s)
            t.at(10, 40)
            s = int(self.g("0 = EINDE : ", 3))
            if s == 0:
                return
            if not 0 < s <= 10:
                continue
            self.s = s
            t.p(eind="\n")
            p1 = int(self.g("AANTAL POSTNR (0=GEEN-MAX 30)? ", 3, leeg=0))
            if p1 > 30:
                continue
            self.p0 = []
            for p2 in range(1, p1 + 1):
                t.p(wnum(p2).ljust(16))
                self.p0.append(t.invoer(None, 4)[:4].ljust(4))
                t.p(eind="\n")
            self.p1 = p1
            if s == 1:
                self.publiciteit()
            else:
                self.klanten()

    def postok(self, stad):
        return self.p1 == 0 or _s(stad, 4) in self.p0[:30]

    def publiciteit(self):
        t = self.t
        while True:  # 1490
            t9 = int(self.g(" PER NR = 1 / REEKS = RET. : ", 2, leeg=2))
            if t9 == 0:
                return
            if t9 == 1:
                while True:
                    k1 = int(self.g("GEEF NR : ", 6))
                    if k1 == 0:
                        break
                    self.publi_reeks(k1, k1, None)
                continue
            while True:
                c = self.g("CODE (.xx)? ", 6, leeg=0)
                if c < 1:
                    break
            t.p(wnum(self.a[23]), wnum(self.a[24]), " EERSTE EN LAATSTE ADRESNR")
            k1 = int(self.g("? ", 6, leeg=self.a[23]))
            if k1 == 0:
                return
            k2 = int(self.g("? ", 6, leeg=self.a[24]))
            self.publi_reeks(k1, k2, round(c, 6))
            return

    def publi_lees(self, i):
        w, _ = open_platter("D17").waarden(int(i // 2) + 10000)
        a = int(i) % 2
        self.pk = float(w[a])
        self.pn = [_s(x, 25) for x in w[2 + a * 4:6 + a * 4]]
        self.pt = float(w[10 + a])

    def publi_reeks(self, k1, k2, c):
        b = self.bb
        for i in range(k1, k2 + 1):
            try:
                self.publi_lees(i)
            except ValueError:
                continue
            if c is not None and round(round(self.pk, 6) % 1, 6) != c:
                continue
            if not self.postok(self.pn[2]):
                continue
            if b == 2:
                self.zonder_hoofd()
            if b in (1, 2):
                self.publi_adr()
                self.publi_brief()
            if b == 3:
                self.stroken_publi()
            if b == 6:
                self.n0s = self.pn + [""]
                self.omslag()

    def klanten(self):
        t = self.t
        s = self.s
        self.y0, self.dev = 10000, "D19"
        if s == 7:
            w = dc("D19", "PUBLZAK")
            d9, n3, n4, a3 = w[0], w[1], w[2], w[3:10]
            k1 = [int(x) for x in w[10:510]]
            t.p("\n")
            t.p("GEGEVENS ADRES-FILE", eind="\n")
            t.p("DATUM : ", wnum(d9), eind="\n")
            t.p("MIN. ZAKENCIJFER : ", wnum(n3), eind="\n")
            t.p("MAX. ZAKENCIJFER : ", wnum(n4), eind="\n")
            t.p("VERKOOPGROEPEN : ", *[wnum(x) + "    " for x in a3], eind="\n")
            if self.g("FILE OK =RETURN  / NEE = 0 :", 2, leeg=1) == 0:
                raise _Terug
            self.k9 = 0
            for i in k1[:500]:
                if i == 0:
                    break
                self.klant(i)
            return
        if s == 10:
            for i in range(36001, 48900):
                try:
                    w, _ = open_platter("D14").waarden(i - 10000)
                except ValueError:
                    continue
                self.n0s = [_s(x) for x in w[1:5]]
                self.omslag()
            return
        while True:  # 1910
            self.k9 = int(self.g("KL PER BEROEP OF ART=2/ALLE KLIENTEN=1/KL PER NR =0? ", 2, leeg=0))
            if self.k9 <= 2:
                break
        if self.k9 == 0:
            while True:  # 2250
                i = int(self.g("KLIENTNR/0=EINDE? ", 6, leeg=0))
                if i == 0:
                    return
                self.y0, self.dev = (10000, "D19") if i <= 21999 else (4000, "D17")
                self.klant(i)
        if self.k9 == 2:
            self.b0 = int(self.g("BEROEP CD/0=ALLE? ", 3, leeg=0))
            self.a1 = int(self.g("AANTAL ART CD (MAX 6 / 0=ALLE) : ? ", 2, leeg=1))
            if self.a1:
                for a2 in range(1, self.a1 + 1):
                    if a2 <= 6:
                        self.a0[a2 - 1] = int(self.g("ART CD : ? ", 3, leeg=0))
        while True:  # 2010
            c0 = int(self.g("PER NUMMER = 3 / ALFABET. = 2 / Per POSTNR = 1 / EINDE =0 : ", 2, leeg=3))
            if 0 <= c0 <= 3:
                break
        if c0 == 0:
            return
        if c0 == 3:
            if s == 4:
                k1, k2 = int(self.a[1]), int(self.a[2])
                self.k9 = 1
            else:
                k1, k2 = int(self.a[4]), int(self.a[5])
            for i in range(k1, k2 + 1):
                self.klant(i)
            return
        for b in dc("D19", "KLIKEY"):
            if not isinstance(b, (bytes, bytearray)):
                continue
            b = bytes(b)[:12]
            if b[:1] == b"\xff":
                continue
            n = _num(b)
            if c0 == 1 and not 1 <= n <= 4:
                continue
            if c0 == 2 and n != 0:
                continue
            k3 = int(unpack(b[9:12], 6)[0] / 10)
            if k3 > 19999:
                continue
            self.klant(k3)

    def klant(self, i):
        """2330-2630."""
        t = self.t
        try:
            w, _ = open_platter(self.dev).waarden(int(i) + self.y0)
        except ValueError:
            return
        k01 = float(w[0])
        self.k01 = k01
        self.n0s = [_s(x) for x in w[1:5]]
        c0 = [None] + unpack(w[7], 2)
        t.p(wnum(k01), eind="\n")
        b9 = int(round(k01 * 100, 6)) % 10
        a9 = round(round(k01 * 100, 6) % 1, 6)
        p0 = 0
        for a0 in self.a0:
            if a0 == 0:
                continue
            for j in range(1, 7):
                if a0 == int(round(a9 * 10 ** j, 6)) % 10:
                    p0 = 1
        s0 = 0
        if 6 < c0[3] < 10 or c0[3] in (17, 18):
            return
        if c0[3] in (16, 19):
            s0 = 1
        if self.k9 != 0:
            if self.s == 4 and round(k01 % 1, 6) == 0:
                return
            if self.s != 4 and int(round(k01 * 10, 6)) % 10 != self.s:
                return
            b0, a1 = self.b0, self.a1
            if not ((b0 == 0 and a1 == 0) or (b0 == b9 and a1 == 0) or (b0 == 0 and p0 == 1)
                    or (b0 == b9 and p0 == 1)):
                return
        if not self.postok(self.n0s[2]):
            return
        b = self.bb
        if b == 2:
            self.zonder_hoofd()
        if b in (1, 2):
            self.klant_brief()
        if b == 3 and s0 == 0:
            self.stroken_klant()
        if b == 3 and s0 == 1:
            t.at(22, 0)
            if self.g(_r(self.n0s[0]) + " ALLEEN CONTANTE BETALING (GEEN ETIK=0/WEL=RET):", 2, leeg=1) == 1:
                self.stroken_klant()
        if b == 6:
            self.omslag()

    # ------------------------------------------------------------------ afdrukken
    def publi_adr(self):
        """PUBLI ADR (2720)."""
        w = self.w
        w.tab(35).t("ref:", wnum(self.pk)).tab(55).p("M. ", _r(self.pn[0]))
        w.tab(55).p(_r(self.pn[1]))
        w.hx("\n")
        w.tab(55).p(_r(self.pn[2]))
        w.hx("\n\n\n\n")
        w.p(pu(IMG2750, "BRUGGE,", self.d1))
        w.hx("\n\n\n\n\n")
        self.n0 = self.pn[0][:16]

    def publi_brief(self):
        """PUBLI BRIEF (2810)."""
        w = self.w
        w.hx("\n" * 8)
        for tt in range(self.l2, 37):
            s = self.b[tt - 1]
            if len(s.rstrip(" ")) > 1:
                w.tab(11)
                if tt == self.t1:
                    w.t("M. ", self.n0.rstrip(" "), " ")
                w.p(s.rstrip(" "))
            else:
                w.hx("\n")
            if tt == 1:
                w.hx("\n\n\n\n")
            if tt == 2 and self.t2 == 1:
                w.hx("\n\n")
        w.hx("\f")

    def zonder_hoofd(self):
        w = self.w
        w.tab(10).p(N1)
        w.tab(10).p(N2)
        w.tab(10).p(N3)
        w.hx("\n")
        w.tab(10).p(N4)
        w.hx("\n\n\n\n")

    def stroken_publi(self):
        """3080-3250."""
        t, w = self.t, self.w
        while self.t8 == 0:
            t.at(5, 10)
            t8 = int(self.g("MET M. = 3 / T.A.V = 2 / NIETS = RET : ", 2, leeg=1))
            if 1 <= t8 <= 3:
                self.t8 = t8
        w.tab(4)
        if self.t8 == 1:
            w.t(" ")
        elif self.t8 == 3:
            w.t("M. ")
        w.p(_r(self.pn[0]))
        if self.t8 == 2:
            w.tab(4).p("T.a.v.", _r(self.pn[3]))
        w.tab(4).p(_r(self.pn[1]))
        w.hx("\n")
        w.tab(4).p(_r(self.pn[2]))
        w.hx("\n" if self.t8 == 2 else "\n\n")
        if self.l9 > 7:
            w.hx("\f")
            self.l9 = 1
        else:
            w.hx("\n\n\n")
            self.l9 += 1

    def stroken_klant(self):
        w = self.w
        w.tab(4).p("M.  ", _r(self.n0s[0]))
        w.tab(4).p(_r(self.n0s[1]))
        w.tab(4).p(_r(self.n0s[2], 29))
        w.hx("\n" * 6)

    def klant_brief(self):
        """3430-3540."""
        w = self.w
        w.tab(55).p("kl nr:", wnum(self.k01))
        w.hx("\n")
        w.tab(55).p("M. ", _r(self.n0s[0]))
        w.tab(55).p(_r(self.n0s[1]))
        w.hx("\n")
        w.tab(55).p(_r(self.n0s[2], 29))
        w.hx("\n\n\n")
        if self.s in (6, 8):
            w.tab(24).p(_r(self.n0s[3]))
        w.p(pu(IMG2750, "BRUGGE,", self.d1))
        w.hx("\n\n\n")
        self.n0 = self.n0s[0][:16]
        self.publi_brief()

    def stroken_1_adres(self):
        """MEERDERE ADRESSTROKEN VAN 1 ADRES (3560)."""
        t = self.t
        t.p(eind="\n")
        a0 = int(self.g("AANTAL ADRESSTROKEN? ", 4, leeg=0))
        k = int(self.g("KLIENTNR? ", 6, leeg=0))
        try:
            self.publi_lees(k)
        except ValueError:
            return
        w = self.w
        for _ in range(a0):
            w.tab(4).p("M.  ", _r(self.pn[0]))
            w.tab(4).p(_r(self.pn[1]))
            w.hx("\n")
            w.tab(4).p(_r(self.pn[2]))
            w.hx("\n" * 6)

    def omslagen_start(self):
        """BRIEFOMSLAGEN (3760-3880). False = einde (99)."""
        t = self.t
        t.cls()
        t.at(2, 10).p("UITPRINTEN VAN BRIEFOMSLAGEN")
        self.tt, self.l9 = 2, 1
        while True:
            t.at(5, 10)
            t8 = int(self.g("MET M. = 3 / T.A.V = 2 / NIETS = 1 / EINDE =99 : ", 3, leeg=0))
            if t8 == 99:
                return False
            if not 0 <= t8 <= 3:
                continue
            self.t8 = t8
            while True:
                t.at(7, 10)
                m = int(self.g("MET DRUKWERK = 1 /NEE =0 / EINDE =99 : ", 3, leeg=0))
                if m == 99 or 0 <= m <= 1:
                    break
            if m == 99:
                continue
            self.m = m
            break
        while True:
            t.at(16, 10)
            v2 = int(self.g("PLAATS PAPIER (TEST BRIEFOMSL.=RETURN / OK = 0 )", 2, leeg=1))
            if 0 <= v2 <= 1:
                self.v2 = v2
                if v2 == 0:
                    return True
                self.n0s = [""] * 4
                self.omslag(test=True)

    def omslag(self, test=False):
        """BRIEFOMSLAG UITPRINTEN (3900-4270)."""
        w = self.w
        w.t("\x1b!\x01")
        if self.m == 1:
            w.tab(5).p("   ______________ ")
            w.tab(5).p("!              !")
            w.tab(5).p("!   DRUKWERK   !")
            w.tab(5).p("!______________!")
            w.hx("\n" * 6)
        else:
            w.hx("\n" * 10)
        w.t("\x1b!\x00")
        n0 = self.n0s
        if self.t8 == 2:
            w.tab(48).p("Aan ", _r(n0[0]))
        elif self.t8 == 3:
            w.tab(48).p("M. ", _r(n0[0]))
        else:
            w.tab(48).p(_r(n0[0]))
        if self.t8 == 2:
            w.tab(46).p("T.A.V. ", _r(n0[3]))
        w.tab(46).p(_r(n0[1]))
        w.tab(46).p(_r(n0[2], 29))
        if self.t8 == 0:
            w.hx("\n")
        w.tab(2).p(" _____________________ ")
        w.tab(2).p("!                     !")
        for v in (V1, V2, V3):
            w.tab(2).t("! ", v).tab(23).p(" !")
        w.tab(2).p("!_____________________!")
        self.l9 += 1
        if self.l9 < 4:
            w.hx("\n\n\n\n")
        else:
            w.hx("\f")


def start(t, d):
    Pubbrief(t, d).run()
