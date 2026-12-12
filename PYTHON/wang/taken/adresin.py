r"""
AF 18 - INBRENGEN EN WIJZIGEN PUBLICITEITSADRESSEN (ADRESIN, D52, "INBRENGEN EN WIJZIGEN ADRESSEN -'ADRESIN'- D52 -
NR.18 -MENU.AF").

Zoals global5: adressen op D17 sector INT(K/2)+10000, twee per record: K(2), N$(8)25 (per adres naam, straat, stad,
beroep), T(2) telefoon; K = adresnr + code (.xx, aangestipt +.001). Codenamen in PUBLI (D17): C$(30)15, P$(30)30.
KLIENTA A(23) eerste, A(24) volgende vrije adresnr.
  1 = adres inbrengen (vanaf de eerste vrije plaats), 2 = lijst (alfabetisch of per nr, per code, aangestipt,
  postnrs), 3 = codenaam wijzigen + adressen, 4 = adres aanstippen, 5 = klantcode inbrengen, 6 = adres schrappen.
Voor elke job eerst de printerkeuze (zoals global5). Alles in de werkkopie (overlay).
De niet bereikbare stukken van het programma (in groep postnrs wijzigen, kopiëren naar DCKLANT) zijn niet omgezet.
"""
from ..gemeen import WangUit, kies_uitvoer, lever_af, tab, wnum
from ..platters import open_platter, schrijf_da
from ..relaties import dc, vergeet_cache
from .uitreks5 import Druk

C1S = ["ALLE", "AFWEZIGEN", "AANWEZIGEN"]


def _s(b, n=25):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _r(b):
    return _s(b, 99).rstrip(" ")


def _frac(k, n):
    return round(round(k, 6) % 1, n)


class Adresin:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        self.k = 0

    # ------------------------------------------------------------------ files
    def lees_files(self):
        """510-560."""
        vergeet_cache()
        w = dc("D17", "PUBLI")
        self.cs = [None] + [_s(x, 15) for x in w[:30]]
        self.ps = [_s(x, 30) for x in w[30:60]]
        self.a = [None] + list(dc("D19", "KLIENTA")[:55])
        self.k = int(self.a[24])

    def lees(self, k):
        """DATA LOAD DA T#1,(INT(K/2)+10000) K(),N$(),T()."""
        self.l = int(k // 2) + 10000
        w, _ = open_platter("D17").waarden(self.l)
        self.kk = [None, float(w[0]), float(w[1])]
        self.n = [None] + [_s(x) for x in w[2:10]]
        self.tt = [None, float(w[10]), float(w[11])]
        self.ai = int(k) % 2

    def wegschr(self):
        """WEGSCHR ADRES (2220)."""
        schrijf_da("D17", self.l, [self.kk[1], self.kk[2]] + [self.n[i].encode("latin-1") for i in range(1, 9)]
                   + [self.tt[1], self.tt[2]], f"ADRESIN {int(self.kk[self.ai + 1])}")

    def nv(self, i):
        return self.n[i + self.ai * 4]

    # ------------------------------------------------------------------ hoofdmenu (510-700)
    def run(self):
        t = self.t
        while True:
            self.lees_files()
            while True:
                t.cls()
                t.at(2, 10).p("PUBLICITEITSADRESSEN  DH.W & A. ")
                t.at(6, 0).p("ADRES INBR=1/UITSCHR=2/CODE INBR=3/AANSTIPPEN ADR=4/CODE KL INBR=5/SCHRAPPEN =6 ")
                t.at(9, 10)
                w = t.getal("0=EINDE? ", 2, leeg=None)
                if not isinstance(w, (int, float)):
                    continue
                w = int(w)
                if w == 0:
                    return
                if w <= 6:
                    break
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                continue
            self.w = w
            if w != 4:
                self.codes()
            if w == 2:
                self.lijst()
            elif w == 4:
                self.aanstippen()
            else:
                self.adressen()

    def vraag_k(self):
        """810: PRINT AT(0,0,70);K;: INPUT "ADRES NUMMER (0=einde)",K."""
        t = self.t
        while True:
            t.at(0, 0, 70).p(wnum(self.k))
            k = t.getal("ADRES NUMMER (0=einde)? ", 6, leeg=self.k)
            if not isinstance(k, (int, float)):
                continue
            if k == 0:
                return False
            if k < 20000:
                self.k = k
                return True

    def toon(self):
        """DISPLAYEN ADRES (850-940)."""
        t, a = self.t, self.ai
        t.at(3, 0).p("ADRES NR:", wnum(self.kk[a + 1]))
        t.at(5, 0).p("Naam").at(5, 10, 30).p(_r(self.nv(1)))
        t.at(6, 0).p("straat").at(6, 10, 30).p(_r(self.nv(2)))
        t.at(7, 0).p("stad").at(7, 10, 30).p(_r(self.nv(3)))
        t.at(9, 0).p("beroep").at(9, 10, 30).p(_r(self.nv(4)))
        t.at(7, 40, 30).p("TEL NR:", wnum(self.tt[a + 1]))

    def linput(self, r, k, i):
        t = self.t
        t.at(r, k)
        v = t.invoer(None, 25, _r(self.n[i]))
        if not (v in ("ESC", "END") or (v.startswith("F") and v[1:].isdigit())):
            self.n[i] = _s(v)

    # ------------------------------------------------------------------ jobs 1, 3, 5, 6 (710-1180)
    def adressen(self):
        t = self.t
        while True:
            if self.w == 1:  # OPZOEKEN VRIJE PLAATS
                while True:
                    self.lees(self.k)
                    if self.nv(1).rstrip(" ") == ".":
                        break
                    self.k += 1
                    if self.k >= 20000:
                        t.at(22, 0).invoer("STOP EINDADRES PUBLICITEIT BEREIKT (DRUK RETURN) ", 2)
                        return
            if not self.vraag_k():
                return
            k = self.k
            self.lees(k)
            a = self.ai
            n3, n4, k0 = self.nv(3), self.nv(4), _frac(self.kk[a + 1], 6)
            self.toon()
            if self.w == 6:
                t.at(10, 1, 79)
                if t.getal("IS DIT HET TE SCHRAPPEN ADRES (NEE=RET / JA = 1) : ", 2, leeg=0) != 1:
                    continue
                for i in range(1, 5):
                    self.n[i + a * 4] = _s(".")
                self.kk[a + 1] = float(int(k))
                self.tt[a + 1] = 0.0
                self.wegschr()
                self.k = k + 1
                continue
            if self.w == 5:
                t.at(3, 30, 40).p(wnum(k0))
                k1 = k0
                if .3 < k0 < .60:
                    k1 = round(k0 - .3, 6)
                if k0 > .6:
                    k1 = round(k0 - .6, 6)
                t.p(wnum(k1))
                c = t.getal("KLIENT=RET/GEEN KL=1? ", 2, leeg=0)
                if c == 0:
                    k0 = k1
            else:
                while True:
                    t.at(3, 30, 40).p(wnum(k0))
                    v = t.getal("CODE met .? ", 6, leeg=k0)
                    if isinstance(v, (int, float)) and v <= .99:
                        k0 = v
                        break
                self.linput(5, 9, 1 + a * 4)
                self.linput(6, 9, 2 + a * 4)
                self.n[3 + a * 4], self.n[4 + a * 4] = n3, n4
                self.linput(7, 9, 3 + a * 4)
                n3 = self.n[3 + a * 4]
                self.linput(9, 9, 4 + a * 4)
                n4 = self.n[4 + a * 4]
                t.at(7, 60, 30)
                v = t.getal("? ", 10, leeg=self.tt[a + 1])
                if isinstance(v, (int, float)):
                    self.tt[a + 1] = float(v)
            self.kk[a + 1] = round(int(self.kk[a + 1]) + k0, 6)
            self.n[3 + a * 4], self.n[4 + a * 4] = n3, n4
            self.wegschr()
            if k >= self.a[24]:
                self.a[24] = float(int(self.kk[a + 1]) + 1)
                p = open_platter("D19")
                begin = p.catalogus()["KLIENTA"][0]
                rec, _ = p.waarden(begin)
                rec = list(rec)
                rec[23] = self.a[24]
                schrijf_da("D19", begin, rec, "ADRESIN KLIENTA A(24)")
                vergeet_cache()
            self.k = k + 1

    # ------------------------------------------------------------------ CODES (1920-2010)
    def codes(self):
        t = self.t
        t.cls()
        t.at(11, 0).p("CD KL BINNEN ZONE 0-30/NIET KL BINNEN ZONE 31-60/NIET KL BUITEN ZONE 61-90")
        t.at(12, 0).box(10, 78)
        for i in range(1, 11):
            t.at(11 + i, 2).p(wnum(i), "-", self.cs[i].rstrip(" "))
            t.at(11 + i, 30).p(wnum(i + 10), "-", self.cs[i + 10].rstrip(" "))
            t.at(11 + i, 60).p(wnum(i + 20), "-", self.cs[i + 20].rstrip(" "))
        if self.w != 3:
            return
        t.at(22, 0, 40)
        w1 = t.getal("   CD NR TE WIJZ/0=EINDE? ", 3, leeg=0)
        if isinstance(w1, (int, float)) and 1 <= w1 <= 30:
            t.at(22, 40)
            v = t.invoer(None, 15, self.cs[int(w1)].rstrip(" "))
            if not (v in ("ESC", "END") or (v.startswith("F") and v[1:].isdigit())):
                self.cs[int(w1)] = _s(v, 15)
        schrijf_dc_publi(self.cs[1:], self.ps)

    # ------------------------------------------------------------------ AANSTIPPEN (2030-2200)
    def aanstippen(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 0, 70).p(wnum(self.k))
            k = t.getal("ADRES NUMMER (0=einde)? ", 6, leeg=self.k)
            if not isinstance(k, (int, float)):
                continue
            if k == 0:
                return
            self.k = k
            self.lees(k)
            self.toon()
            t.at(20, 10)
            if t.invoer("ADRES OK = RETURN / ANDER ADRES = 0 : ", 2).strip() == "0":
                continue
            a = self.ai
            self.kk[a + 1] = round(self.kk[a + 1] + .001, 6)
            self.wegschr()

    # ------------------------------------------------------------------ UITPRINTEN (1200-1880)
    def lijst(self):
        t = self.t
        m1, m2 = self.a[23], self.a[24]
        t.at(7, 0, 160).p(wnum(m1), wnum(m2), "EERSTE EN LAATSTE ADRES NR(0=EINDE) : ")
        m1 = t.getal("? ", 6, leeg=m1)
        if not m1:
            return
        t.at(7, 50)
        m2 = t.getal("? ", 6, leeg=m2)
        while True:  # 1240
            t.at(8, 0, 50)
            c = t.getal("CODE(BV .xx)(0=ALLE/99=EINDE)? ", 6, leeg=0)
            if not isinstance(c, (int, float)):
                continue
            if c == 99:
                return
            c1 = 0
            if c != 0:
                c = _frac(int(c * 100 + 1e-9) / 100, 3)
                t.at(8, 40, 79)
                c1 = t.getal("AANGEST =2 /NIET AANGEST=1 /ALLE=0:? ", 3, leeg=0)
                if c1 == 99:
                    continue
                if c1 == 2:
                    c = round(c + .001, 3)
            while True:
                t.at(9, 0)
                p1 = t.getal("Aantal POSTNRS (0=GEEN-MAX 30) : ? ", 3, leeg=0)
                if isinstance(p1, (int, float)) and 0 <= p1 <= 30:
                    p1 = int(p1)
                    break
            p0 = []
            for p2 in range(1, p1 + 1):
                t.p(wnum(p2).ljust(16))
                p0.append(t.invoer(None, 4)[:4].ljust(4))
            z = t.invoer("ALFALIJST=RET/LIJST PER NR=N? ", 2).strip() or "A"
            self.afdruk(int(m1), int(m2), c, int(c1 or 0), p0, z == "A")

    def selectie(self, kx, c, c1):
        if c1 != 0:
            return c == 0 or c == _frac(kx, 3)
        return c == 0 or c == _frac(int(round(kx * 100, 6)) / 100, 3)

    def afdruk(self, m1, m2, c, c1, p0, alfa):
        t = self.t
        w = Druk()
        sleutels = []
        kop = [False]

        def postok():
            return not p0 or self.nv(3)[:4] in p0

        def lijn(t1):
            w.t(wnum(self.kk[self.ai + 1])).tab(10).t(_r(self.nv(1))).tab(35).t(_r(self.nv(4))).tab(62)
            w.t(_r(self.nv(2))).tab(88).t(_r(self.nv(3))).tab(112).p(t1)

        for x in range(m1, m2 + 1):
            try:
                self.lees(x)
            except ValueError:
                continue
            kx = self.kk[self.ai + 1]
            t.at(1, 1).p(wnum(kx))
            if not self.selectie(kx, c, c1):
                continue
            if alfa:
                if not postok():
                    continue
                sleutels.append(self.nv(1)[:5] + f"{int(kx):05d}"[-5:])
                if len(sleutels) >= 127 * 8:
                    break
            else:
                if postok():
                    lijn("")
        if alfa:
            for s in sorted(sleutels, key=lambda x: x.encode("latin-1")):
                self.lees(int(s[5:]))
                if not kop[0]:
                    kop[0] = True
                    w.t("\x0e", "ADRESSEN ", C1S[c1] if 0 <= c1 <= 2 else "").tab(25).t(wnum(c)).tab(45)
                    w.p("Lijstdat.: ", wnum(self.d1))
                    w.hx("\n\n")
                    w.tab(1).t("NR.").tab(10).t("FIRMANAAM").tab(35).t("CONTACTPERS.").tab(62).t("STRAAT+NR.")
                    w.tab(90).t("GEMEENTE").tab(117).p("TEL.")
                    w.hx("\n\n")
                tv = self.tt[self.ai + 1]
                t1 = "0"
                if tv != 0:
                    t2 = f"{int(tv):08d}"
                    if int(tv / 10 ** 7) in (2, 3):
                        t1 = "0" + t2[:1] + "/" + t2[1:4] + "." + t2[4:6] + "." + t2[6:8]
                    else:
                        t1 = "0" + t2[:2] + "/" + t2[2:4] + "." + t2[4:6] + "." + t2[6:8]
                lijn(t1)
        w.hx("\f")
        u = WangUit()
        u.stukken = [w.tekst()]
        lever_af(t, u.rapport("adresin", formulier=0, kopies=1, liggend=True), self.keuze)


def schrijf_dc_publi(cs, ps):
    from ..platters import schrijf_dc
    schrijf_dc("D17", "PUBLI", [x.encode("latin-1") for x in cs] + [x.encode("latin-1") for x in ps],
               "ADRESIN PUBLI")
    vergeet_cache()


def start(t, d):
    Adresin(t, d).run()
