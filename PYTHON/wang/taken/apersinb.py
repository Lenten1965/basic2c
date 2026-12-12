"""
PS 9 - APERSINB (D52, "INBRENGEN & WIJZIGEN PERSONEEL EN RMZ - ALAIN").

Jobs zoals in het menu van de bron (2-5, 7 en 8 staan daar uit):
   1 = INBR OF WIJZ PERSONEEL (fiche D19 sector nr+31500)
   6 = AANPASSEN LONEN (indexaanpassing P(4)-P(8))
   9 = INGEVEN VERLOFCODES (VERLOFCD)        10 = INGEVEN WET. FEESTDAGEN (FEESTDAG, even/oneven jaar)
  11 = INGEVEN VERLOFDAGEN (VERLOFG0-2, verkopers, lijst groepen)
  12 = VERLOF FILES VERWERKEN (jaaroverzicht per personeelslid, D19 sector nr*2+37000(+1000 oneven jaar))
  13 = AFWEZIGH. INGEVEN /OPVR (APERSVER)    14 = INGEVEN MAX VERLOF/I.R.
Alles wordt naar de werkkopie geschreven. De wijzigingslog (CHANGE, D16) staat in de bron zelf uit (6810 GOTO 6910).
"""
from .. import config
from ..gemeen import Rapport, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..relaties import dc, vergeet_cache
from ..wangbestand import pack, tekst, unpack

E0 = 40.3399
E1 = 1
E_ = "EURO"
S0 = 31500
D_CUM = [0, 0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
D_MND = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
V1_VERK = [4, 11, 25, 0]
L01 = "*" * 63


def _getal(v):
    try:
        return float(str(v).replace(",", "."))
    except ValueError:
        return None


class Pers:
    """Personeelslid: DATA LOAD DA T#1,(nr+31500) K,N$(),C$,T$."""

    def __init__(self, nr):
        self.nr = int(nr)
        self.sector = self.nr + S0
        w, _ = open_platter("D19").waarden(self.sector)
        self.K = float(w[0]) if isinstance(w[0], float) else 0.0
        self.N_ruw = [None] + [bytes(x) for x in w[1:7]]
        self.N = [None] + [tekst(x) for x in w[1:5]]
        self.S = [None] + unpack(self.N_ruw[5], 9, True)
        self.P = [None] + unpack(self.N_ruw[6], 6)
        self.C = [None] + unpack(bytes(w[7]), 2)
        self.T_ = bytearray(bytes(w[8]).ljust(48, b" "))
        self.T = [None] + unpack(bytes(self.T_[14:44]), 6)
        self.T2 = [None] + unpack(bytes(self.T_[45:48]), 2)

    def rekening(self):
        return tekst(bytes(self.T_[:14]))

    def zet_rekening(self, s):
        self.T_[:14] = s.replace("_", "\xa0")[:14].ljust(14).encode("latin-1", "replace")

    def zet_naam(self, i, s):
        self.N_ruw[i] = s.replace("_", "\xa0")[:30].ljust(30).encode("latin-1", "replace")
        self.N[i] = tekst(self.N_ruw[i])

    def bewaar(self, reden):
        self.T_[14:44] = pack([int(x) for x in self.T[1:11]], 6)
        self.T_[45:48] = pack([int(x) for x in self.T2[1:4]], 2)
        velden = [float(self.K)] + [bytes(self.N_ruw[i]) for i in range(1, 5)]
        velden += [pack([int(round(x)) for x in self.S[1:7]], 9, True), pack([int(round(x)) for x in self.P[1:11]], 6),
                   pack([int(x) for x in self.C[1:9]], 2), bytes(self.T_)]
        schrijf_da("D19", self.sector, velden, reden)


class Apersinb:
    def __init__(self, t, d):
        self.t, self.d = t, d
        dd = d.datum
        self.d1 = dd.day * 10 ** 4 + dd.month * 100 + dd.year % 100
        self.y6 = self.d1 % 100
        self.D = list(D_CUM)
        self.D2 = list(D_MND)
        if self.y6 % 4 == 0:
            self.D2[2] = 29
            for i in range(3, 13):
                self.D[i] += 1
        self.k1 = 0

    def klienta(self):
        w = dc("D19", "KLIENTA")
        return [None] + [float(x) for x in w[:55]], list(w[55:110])

    def pers_reeks(self):
        a, _ = self.klienta()
        return range(int(a[13]), int(a[14]) + 1)

    # ------------------------------------------------------------------ menu
    def start(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 0).p("EINDE                  = 0")
            t.at(0, 45).p("FA ALAIN DHOLLANDER  -Y2K")
            regels = ["INBR OF WIJZ PERSONEEL = 1", "AANPASSEN LONEN        = 6", "INGEVEN VERLOFCODES    = 9",
                      "INGEVEN WET. FEESTDAGEN= 10", "INGEVEN VERLOFDAGEN    = 11",
                      "VERLOF FILES VERWERKEN = 12", "AFWEZIGH. INGEVEN /OPVR= 13", "INGEVEN MAX VERLOF/I.R.= 14"]
            for i, s in enumerate(regels):
                t.at(1 + i, 0).p(s)
            while True:
                t.at(10, 0, 79)
                a = t.getal("GEKOZEN JOB : ", 3, "", leeg=0)
                if a == 0:
                    return self.volgend()
                if a in (1, 6, 9, 10, 11, 12, 13, 14):
                    break
            if a == 13:
                return _laad(t, self.d, "apersver")
            {1: self.job1, 6: self.job6, 9: self.job9, 10: self.job10, 11: self.job11, 12: self.job12,
             14: self.job14}[a]()

    def volgend(self):
        """3470: VOLGEND PROGRAMMA."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 0).p("VOLGEND PROGRAMMA")
            t.at(1, 0).p("MENU           =RET")
            t.at(2, 0).p("PERS LIJST/BET VOORSCHOT   = 2")
            t.at(3, 0)
            w = t.getal("PROGRAMMA NR ? ", 3, "", leeg=0)
            if w == 0:
                return
            if w == 2:
                return _laad(t, self.d, "persbeta")

    # ------------------------------------------------------------------ helpers
    def _input(self, prompt, waarde, rij=None, kol=0, breedte=14):
        """PRINT waarde;: INPUT "prompt",var - RETURN laat de waarde staan."""
        t = self.t
        while True:
            if rij is not None:
                t.at(rij, kol, 80 - kol)
            v = t.input(prompt or None, breedte)
            if v == "":
                return waarde
            g = _getal(v)
            if g is not None:
                return g

    def _euro_in(self, p):
        """6560-6580: S9(2..6), P9(4..8) in euro."""
        e3 = p.T2[2]
        s9, p9 = list(p.S), list(p.P)
        if e3 == 1:
            for i in range(2, 7):
                s9[i] = s9[i] / 100
            for i in range(4, 9):
                p9[i] = p9[i] / 100
        elif E1 == 1:
            for i in range(2, 7):
                s9[i] = round(s9[i] / E0, 2)
            for i in range(4, 9):
                p9[i] = round(p9[i] / E0, 2)
        return s9, p9

    def _euro_uit(self, p, s9, p9):
        """6630-6650."""
        e3 = p.T2[2]
        s, pp = list(s9), list(p9)
        if not (e3 == 1 and E1 == 1) and e3 == 0 and E1 == 1:
            for i in range(2, 7):
                s[i] = round(s[i] * E0)
            for i in range(4, 9):
                pp[i] = round(pp[i] * E0)
        if e3 == 1:
            for i in range(2, 7):
                s[i] = round(s[i] * 100)
            for i in range(4, 9):
                pp[i] = round(pp[i] * 100)
        p.S, p.P = s, pp

    # ------------------------------------------------------------------ job 1
    def job1(self):
        t = self.t
        while True:
            a, a_ = self.klienta()
            t.cls()
            t.at(0, 0).p(wnum(self.k1).ljust(16) + "EERSTE VRIJ NR:" + wnum(a[14]))
            t.at(1, 0)
            k1 = self._input("PERSONEEL NR (EINDE=0)", 0, 1, 0, 6)
            if k1 == 0:
                return
            if int(k1) > a[14]:
                continue
            self.k1 = k1
            if int(k1) == a[14]:
                a[14] = int(k1) + 1
                schrijf_dc("D19", "KLIENTA", [float(x) for x in a[1:56]] + [bytes(x) for x in a_], "APERSINB KLIENTA")
                vergeet_cache()
            try:
                p = Pers(k1)
            except ValueError:
                t.at(22, 0, 80).p("GEEN RECORD OP SECTOR " + str(int(k1) + S0))
                t.invoer(None, 4)
                continue
            s9, p9 = self._euro_in(p)
            while True:
                self._fiche(p, s9, p9)
                t.at(18, 0, 80)
                w = self._input("WELK NR TE WIJZ/K=50(EINDE=0)", 0, 18, 0, 4)
                if w == 40:
                    continue
                if w == 0:
                    break
                w = int(w)
                t.at(19, 0, 80)
                if w <= 4:
                    v = t.invoer(None, 30, p.N[w].rstrip())
                    p.zet_naam(w, v)
                elif w == 5:
                    while True:
                        t.at(19, 0, 80).p("VEGEN=.")
                        v = t.invoer(None, 14, p.rekening().rstrip())
                        v = v or " "
                        if (len(v.rstrip()) == 1 and v[0] != ".") or (len(v.rstrip()) > 1 and v[0] == "."):
                            continue
                        p.zet_rekening(v)
                        break
                elif w == 6:
                    while True:
                        rr = p.T2[1] * 10 ** 9 + s9[1]
                        t.at(19, 0, 80).p(wnum(rr))
                        v = self._input("NIEUW RIJKSREGISTERNR: ", rr, breedte=12)
                        if v <= 99999999999:
                            p.T2[1] = int(v // 10 ** 9)
                            s9[1] = int(v % 10 ** 9)
                            break
                elif w <= 11:
                    while True:
                        t.at(19, 0, 80).p(wnum(s9[w - 5]))
                        v = self._input("NIEUWE S", s9[w - 5])
                        if v <= 999999999:
                            s9[w - 5] = v
                            break
                elif w <= 21:
                    t.at(19, 0, 80).p(wnum(p9[w - 11]))
                    p9[w - 11] = self._input("NIEUWE P", p9[w - 11])
                elif w <= 29:
                    t.at(19, 0, 80).p(wnum(p.C[w - 21]))
                    p.C[w - 21] = int(self._input("NIEUWE C", p.C[w - 21]))
                elif w <= 39:
                    t.at(19, 0, 80).p(wnum(p.T[w - 29]))
                    p.T[w - 29] = int(self._input("NIEUWE T", p.T[w - 29]))
                elif w <= 42:
                    t.at(19, 0, 80).p(wnum(p.T2[w - 39]))
                    p.T2[w - 39] = int(self._input("NIEUWE T2", p.T2[w - 39]))
                else:
                    t.at(19, 0, 80).p(wnum(p.K))
                    p.K = self._input("PERS NR (IN DIENST +.1)-UIT DIENST AUTOM NA RMZ", p.K)
            self._euro_uit(p, s9, p9)
            p.bewaar("APERSINB PERSONEEL")
            self.k1 = int(k1) + 1

    def _fiche(self, p, s9, p9):
        t = self.t
        t.cls()
        t.at(0, 0).p("K:" + wnum(p.K))
        t.at(0, 10).p("1 = " + p.N[1])
        t.at(0, 48).p("4 = " + p.N[4])
        s = " " * 10 + "2 = " + p.N[2]
        s += " " * (16 - len(s) % 16)
        t.at(1, 0).p(s.ljust(48)[:max(48, len(s))] + "5 = " + p.rekening())
        t.at(2, 10).p("3 = " + p.N[3])
        t.at(4, 0).p("ALLE BEDRAGEN IN " + E_)
        for i in range(1, 7):
            v = p.T2[1] * 10 ** 9 + s9[1] if i == 1 else s9[i]
            t.at(i + 5, 0).p(wnum(i + 5) + "=S" + wnum(i) + "=" + wnum(v))
        for i in range(1, 11):
            t.at(i + 5, 24).p(wnum(i + 11) + "=P" + wnum(i) + "=" + wnum(p9[i]))
        for i in range(1, 9):
            t.at(i + 5, 44).p(wnum(i + 21) + "=C" + wnum(i) + "=" + wnum(p.C[i]))
        for i in range(1, 11):
            t.at(i + 5, 60).p(wnum(i + 29) + "=T" + wnum(i) + "=" + wnum(p.T[i]))
        for i in range(1, 4):
            t.at(i + 12, 0).p(wnum(i + 39) + "=T2" + wnum(i) + "=" + wnum(p.T2[i]))

    # ------------------------------------------------------------------ job 6
    def job6(self):
        t = self.t
        t.cls()
        p0 = self._input("% VERHOGING", 0, 0, 0, 8)
        k1 = 1
        while True:
            t.at(1, 0, 80).p(wnum(k1).ljust(16))
            k1 = int(self._input("EERSTE PERS NR/0=EINDE:", 0, breedte=4))
            if k1 == 0:
                return
            while True:
                try:
                    p = Pers(k1)
                except ValueError:
                    p = None
                if p is not None and p.K % 1 != 0 and p.P[10] == 0:
                    s9, p9 = self._euro_in(p)
                    t.cls()
                    t.at(0, 0).p(wnum(p.K).ljust(16) + p.N[1])
                    t.at(2, 0).p("ALLE BEDRAGEN IN : " + E_)
                    for i, s in enumerate(["LOON", "LOON OVERUR 1", "LOON OVERUR 2", "OVERUR ZW 1", "OVERUR ZW 2"]):
                        s = s + " " * (16 - len(s) % 16)
                        t.at(4 + i, 0).p(s + wnum(p9[4 + i]))
                    for i, s in enumerate([" NIEUW LOON", " NIEUW LOON OVERUR 1", " NIEUW LOON OVERUR 2",
                                           " NIEUW OVERUR ZW 1", " NIEUW OVERUR ZW 2"]):
                        z = int(p9[4 + i] + p9[4 + i] * p0 / 100 + .7)
                        t.at(4 + i, 30).p(wnum(z))
                        p9[4 + i] = self._input(s + "", z)
                    self._euro_uit(p, s9, p9)
                    p.bewaar("APERSINB LONEN")
                k1 += 1
                if k1 >= 100:
                    return
                break

    # ------------------------------------------------------------------ job 9 en 10
    def job9(self):
        t = self.t
        w = dc("D19", "VERLOFCD")
        v1 = [tekst(x) for x in w[:20]]
        v2 = [tekst(x) for x in w[20:40]]
        while True:
            t.cls()
            t.at(0, 0).p("WIJZIGEN VERLOFCODES")
            for i in range(20):
                t.at(1 + i, 0).p(pu("   ## : ##  =  ##############################", i + 1, v1[i], v2[i]))
            while True:
                t.at(21, 10, 70)
                y = t.getal("WELKE CD WIJZIGEN : ", 3, "", leeg=0)
                if isinstance(y, int) and 0 <= y <= 20:
                    break
            if y == 0:
                break
            t.at(22, 10, 70).p("GEEF NIEUWE GEG : ")
            v1[y - 1] = t.invoer(None, 2, v1[y - 1].rstrip())[:2].ljust(2)
            t.at(22, 40)
            v2[y - 1] = t.invoer(None, 30, v2[y - 1].rstrip())[:30].ljust(30)
        enc = lambda s, n: s.replace("_", "\xa0")[:n].ljust(n).encode("latin-1", "replace")
        schrijf_dc("D19", "VERLOFCD", [enc(s, 2) for s in v1] + [enc(s, 30) for s in v2], "APERSINB VERLOFCD")
        vergeet_cache()

    def _feestdagen(self):
        w = dc("D19", "FEESTDAG")
        fd = [[float(w[i * 2]), float(w[i * 2 + 1])] for i in range(21)]
        fs = [[tekst(w[42 + i * 2]), tekst(w[42 + i * 2 + 1])] for i in range(21)]
        return fd, fs, w

    def job10(self):
        t = self.t
        fd, fs, w = self._feestdagen()
        i0 = 1 if self.d1 % 2 == 0 else 0
        while True:
            t.cls()
            t.at(0, 0).p("WIJZIGEN FEESTDAGEN")
            for i in range(20):
                t.at(1 + i, 0).p(pu("   ## : ###### =  ##############################", i + 1, fd[i][i0], fs[i][i0]))
            while True:
                t.at(21, 10, 70)
                y = t.getal("WELKE FEESTDAG WIJZ.: ", 3, "", leeg=0)
                if isinstance(y, int) and 0 <= y <= 20:
                    break
            if y == 0:
                break
            t.at(22, 10, 70).p("GEEF NIEUWE GEG : ")
            fs[y - 1][i0] = t.invoer(None, 30, fs[y - 1][i0].rstrip())[:30].ljust(30)
            t.at(22, 60).p(wnum(fd[y - 1][i0]))
            t.at(22, 70)
            fd[y - 1][i0] = self._input("", fd[y - 1][i0], breedte=8)
        enc = lambda s: s.replace("_", "\xa0")[:30].ljust(30).encode("latin-1", "replace")
        velden = [float(x) for r in fd for x in r] + [enc(x) for r in fs for x in r]
        schrijf_dc("D19", "FEESTDAG", velden, "APERSINB FEESTDAG")
        vergeet_cache()

    # ------------------------------------------------------------------ job 11
    def job11(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 0).p("WIJZIGEN VASTE VERLOFDAGEN")
            for r, s in [(5, "1 = GROEP 0"), (6, "2 = GROEP 1"), (7, "3 = GROEP 2"), (8, "4 = VERKOPERS"),
                         (9, "5 = LIJST GROEPEN"), (11, "0 = EINDE")]:
                t.at(r, 10).p(s)
            while True:
                t.at(14, 10, 60)
                y = t.getal("WELKE JOB : ", 2, "", leeg=0)
                if isinstance(y, int) and 0 <= y <= 5:
                    break
            if y == 0:
                return
            if y == 4:
                self.verkopers()
            elif y == 5:
                self.lijst_groepen()
            else:
                self.groep(y - 1)

    def groep(self, g):
        t = self.t
        naam = f"VERLOFG{g}"
        v0 = [0.0] + [float(x) for x in dc("D19", naam)[:50]]
        v0 += [0.0] * (51 - len(v0))
        while True:
            t.cls()
            t.at(0, 0).p("OVERZICHT VASTE VERLOFDAGEN GROEP : " + wnum(g))
            for i in range(1, 16):
                t.at(i, 0).p(pu("## = ######.#             ## = ######.#             ## = ######.#",
                                i, v0[i], i + 15, v0[i + 15], i + 30, v0[i + 30]))
            while True:
                t.at(16, 10, 70)
                y = t.getal("DAG INGEVEN = 1 / PERIODE = 2 / FILE WISSEN = 3 : ", 2, "", leeg=0)
                if isinstance(y, int) and 0 <= y <= 3:
                    break
            if y == 0:
                break
            if y == 3:
                v0 = [0.0] * 51
                break
            while True:
                t.at(17, 10, 70)
                y5 = t.getal("FEESTDAG = 3 / INHAALRUST = 2 / VERLOF = 1 : ", 2, "", leeg=1)
                if isinstance(y5, int) and 0 <= y5 <= 3:
                    break
            if y5 == 0:
                continue
            frac = {1: .1, 2: .9, 3: .3}[y5]
            if y == 1:
                while True:
                    t.at(18, 10, 70)
                    y4 = t.getal("WELKE DAG WIJZIGEN : ", 3, "", leeg=0)
                    if isinstance(y4, int) and 0 <= y4 <= 45:
                        break
                if y4 == 0:
                    break
                t.at(22, 10, 70).p("GEEF NIEUWE DAG GEG : ")
                t.at(22, 35).p(wnum(v0[y4]))
                v0[y4] = int(self._input("", v0[y4], breedte=8)) + frac
                continue
            while True:
                t.at(18, 10, 70)
                y1 = int(self._input("GEEF BEGINDATUM (DDMMJJ) : ", 0, breedte=6))
                t.at(19, 10, 70)
                y2 = int(self._input("GEEF EINDDATUM (DDMMJJ)  : ", 0, breedte=6))
                d04 = self.D[y1 // 100 % 100 if 1 <= y1 // 100 % 100 <= 12 else 1] + y1 // 10 ** 4
                d05 = self.D[y2 // 100 % 100 if 1 <= y2 // 100 % 100 <= 12 else 1] + y2 // 10 ** 4
                if d05 >= d04:
                    break
            i = 1
            gevonden = False
            while i <= 45:
                if v0[i] == 0:
                    if d05 == d04:
                        gevonden = True
                        break
                    j = 1
                    while i + j <= 50 and v0[i + j] == 0:
                        j += 1
                        if j > d05 - d04:
                            gevonden = True
                            break
                    if gevonden:
                        break
                i += 1
            if not gevonden:
                t.at(22, 0, 79).p("GEEN PLAATS MEER OM PERIODES BIJ TE VOEGEN : ")
                t.invoer(None, 4)
                break
            d03, m03, j03 = y1 // 10 ** 4, y1 // 100 % 100, y1 % 100
            v0[i] = y1 + frac
            for i1 in range(1, d05 - d04 + 1):
                d03 += 1
                if d03 > self.D2[m03]:
                    m03, d03 = m03 + 1, 1
                if i + i1 <= 50:
                    v0[i + i1] = d03 * 10 ** 4 + m03 * 100 + j03 + frac
        schrijf_dc("D19", naam, [float(x) for x in v0[1:51]], "APERSINB " + naam)
        vergeet_cache()

    def verkopers(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("VERKOOPSTEAM : ")
        t.at(4, 10).p("NR")
        t.at(4, 20).p("NAAM")
        t.at(4, 50).p("EERSTE VERLOFDAG VAN 14-DAAGSE")
        lijst = []
        for i, nr in enumerate(V1_VERK, 1):
            try:
                p = Pers(nr)
            except ValueError:
                continue
            if int(p.K) == p.K or p.P[10] != 0:
                continue
            t.at(5 + i, 10).p(wnum(int(p.K)))
            t.at(5 + i, 20).p(p.N[1])
            t.at(5 + i, 60).p(wnum(p.T[4]))
            lijst.append((i, p))
        for i, p in lijst:
            t.at(5 + i, 70)
            p.T[4] = int(self._input("", p.T[4], breedte=8))
            p.bewaar("APERSINB VERKOPERS")

    def lijst_groepen(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("LIJST VAN DE VERSCHILLENDE GROEPEN")
        keuze = kies_uitvoer(t, 4, 10)
        if keuze == 0:
            return
        G = [[] for _ in range(5)]
        for i2 in self.pers_reeks():
            try:
                p = Pers(i2)
            except ValueError:
                continue
            if int(p.K) == p.K or p.P[10] != 0:
                continue
            g0 = int(round(p.K * 10 % 1 * 10, 6)) + 1
            if g0 <= 4:
                G[g0].append((int(p.K), i2))
        r = Rapport("GROEPEN PERSONEEL")
        for i2 in range(1, 5):
            r.p("GROEP " + wnum(i2 - 1) + " BESTAAT UIT VOLGENDE PERSONEELSLEDEN : ")
            r.p()
            for k, nr in G[i2]:
                if k == 0:
                    continue
                p = Pers(k)
                r.p(pu(" ###.#######      ###############################", p.K, p.N[1]))
            r.p()
            r.p()
            r.p()
        r.p("\f")
        lever_af(t, r, keuze)

    # ------------------------------------------------------------------ job 12
    def _dagnr(self, dg0, i3, i4):
        """BEPALEN VAN DAGNR 1' VAN DE MAAND (6030)."""
        if i3 <= 2:
            i3, i4 = i3 + 12, i4 - 1
        t = (2 + (13 * i3 + 3) // 5 + 5 * i4 // 4 - i4 // 100 + i4 // 400 + dg0 - 1) % 7
        return 7 if t == 0 else t

    def job12(self):
        t = self.t
        t.cls()
        t.at(0, 0).p("GEZAMELIJKE FILEGEG VERWERKEN PER PERSONEELSLID")
        while True:
            t.at(10, 10, 60)
            y = t.getal("VERWERKEN = 1 / EINDE = 0 : ", 2, "", leeg=0)
            if y == 0:
                return
            if y == 1:
                break
        t.cls()
        while True:
            t.at(10, 10, 70)
            y = t.getal("FORMATEREN JAAROVERZICHT PERSONEEL (JA=1 / 0=EINDE) : ", 2, "", leeg=0)
            if y == 0:
                return
            if y == 1:
                break
        leeg = [bytes(123)] * 4
        i5, i6 = (37000, 37999) if self.y6 % 2 == 0 else (38000, 38900)
        t.cls()
        for i in range(i5, i6 + 1, 2):
            schrijf_da("D19", i, leeg, "APERSINB FORMATEREN")
            if i % 100 == 0:
                t.at(10, 10, 40).p("SCHRIJVEN SECTOR : " + wnum(i))
        fd, _, _ = self._feestdagen()
        i0 = 1 if self.d1 % 2 == 0 else 0
        groepen = {}
        jaar = self.y6 + (2000 if self.y6 < 80 else 1900)
        t0 = self._dagnr(1, 1, jaar)
        for i2 in self.pers_reeks():
            try:
                p = Pers(i2)
            except ValueError:
                continue
            if int(p.K) == p.K or p.P[10] != 0:
                continue
            k3 = round(p.K % 1, 7)
            K = []
            for _ in range(7):
                K.append(int(round(k3 * 10, 6)))
                k3 = round(k3 * 10 % 1, 7)
            K = [None] + K
            t4 = 0
            l2 = i2 * 2 + 37000 + (self.y6 % 2) * 1000
            V3 = [[0] * 5 for _ in range(124)]
            t.at(15, 10, 70).p("FEESTDAGEN FILE WORDT VERWERKT VOOR PERS. : " + wnum(p.K) + "  " + p.N[1])

            def zet(dag, waarde, alleen_leeg=False):
                u1, u2 = (dag - 1) % 123 + 1, (dag - 1) // 123 + 1
                if u2 <= 4 and (not alleen_leeg or V3[u1][u2] == 0):
                    V3[u1][u2] = waarde

            for i in range(20):
                f = int(fd[i][i0])
                if f:
                    m03, d03 = f // 100 % 100, f // 10 ** 4
                    if 1 <= m03 <= 12:
                        zet(self.D[m03] + d03, 3)
            t.at(16, 10, 70).p("VASTE VERLOFDAGEN FILE WORDT VERWERKT")
            y = int(round(p.K % 1 * 100, 6)) % 10
            if y <= 2:
                if y not in groepen:
                    groepen[y] = [float(x) for x in dc("D19", f"VERLOFG{y}")[:50]] + [0.0] * 50
                for v in groepen[y][:45]:
                    u0 = int(v)
                    if u0:
                        m03, d03 = u0 // 100 % 100, u0 // 10 ** 4
                        if 1 <= m03 <= 12:
                            zet(self.D[m03] + d03, int(round(v % 1 * 10, 6)), True)
            T = t0
            t1 = 7 - T
            for i1 in range(t1, 367, 7):
                if not (K[7] != 0 or (K[4] != 0 and i1 > t4) or i1 <= 1):
                    zet(i1, 19)
                zet(i1 + 1, 19)
            if K[3] != 0:
                t1 = K[3] - T + 1 if T <= K[3] else K[3] - T + 8
                for i1 in range(t1, 367, 7):
                    if i1 > 1:
                        zet(i1, 19)
            for kk, w in ((5, 20), (6, 20)):
                if K[kk] != 0:
                    t1 = K[kk] - T + 1 if T <= K[kk] else K[kk] - T + 8
                    for i1 in range(t1, 367, 7):
                        if i1 > 1:
                            zet(i1, w)
            if K[4] != 0:
                s = 0
                t5 = 0
                for i1 in range(t4, 367, 7):
                    if s == 0 and i1 > 1:
                        zet(i1, 19, True)
                    if s != 2:
                        i7 = i1 + (6 - t5)
                        if i7 > 1:
                            zet(i7, 19)
                    s = 0 if s == 2 else (2 if s == 1 else 1)
            velden = [pack([V3[i][j] for i in range(1, 124)], 2) for j in range(1, 5)]
            schrijf_da("D19", l2, velden, "APERSINB JAAROVERZICHT")

    # ------------------------------------------------------------------ job 14
    def job14(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 0).p("INGEVEN EN VERBETEREN MAX VERLOF /INHAALRUST")
            while True:
                t.at(3, 10, 69)
                y = t.getal("GEEF PERSONEELSNR ( 99 = ALLE / 0 = EINDE ) : ", 3, "", leeg=0)
                if isinstance(y, int) and 0 <= y <= 99:
                    break
            if y == 0:
                return
            reeks = self.pers_reeks() if y == 99 else [y]
            for i2 in reeks:
                try:
                    p = Pers(i2)
                except ValueError:
                    continue
                if p.K % 1 == 0 or p.P[10] != 0:
                    if y != 99:
                        t.at(21, 0, 79).p("PERSNR." + wnum(p.K) + " : " + p.N[1].rstrip()
                                          + " NIET MEER IN DIENST (DRUK RETURN) : ")
                        t.invoer(None, 4)
                        t.at(21, 0, 79)
                    continue
                t7 = p.T[2] // 10 ** 3 / 10
                t6 = p.T[2] % 10 ** 3 / 10
                t9 = p.T[3] // 10 ** 3 / 10
                t8 = p.T[3] % 10 ** 3 / 10
                if t6 == 0:
                    t6 = 20
                if t8 == 0:
                    t8 = 12
                t.at(10, 10, 70).p(wnum(p.K).ljust(30) + p.N[1])
                t.at(13, 0, 35).p("MAX VERLOF           : " + wnum(t6))
                t.at(14, 0, 35).p("MAX EXTRA VERLOF     : " + wnum(t7))
                t.at(15, 0, 35).p("MAX INHAALRUST       : " + wnum(t8))
                t.at(16, 0, 35).p("MAX EXTRA INHAALRUST : " + wnum(t9))
                t6 = self._input("", t6, 13, 40, 8)
                t7 = self._input("", t7, 14, 40, 8)
                t8 = self._input("", t8, 15, 40, 8)
                t9 = self._input("", t9, 16, 40, 8)
                p.T[2] = int(round(t7 * 10 ** 4 + t6 * 10))
                p.T[3] = int(round(t9 * 10 ** 4 + t8 * 10))
                p.bewaar("APERSINB MAX VERLOF")


def _laad(t, d, naam):
    """LOAD T/D52,"..." - het volgende programma."""
    import importlib
    try:
        m = importlib.import_module("wang.taken." + naam)
    except ImportError:
        t.at(22, 0, 80).p(naam.upper() + " IS NOG NIET OMGEZET (DRUK RETURN)")
        t.invoer(None, 4)
        return
    return m.start(t, d)


def start(t, d):
    Apersinb(t, d).start()
