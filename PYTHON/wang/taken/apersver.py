"""
PS 11 - APERSVER (D52, "OVERZICHT AFWEZIGHEDEN PERSONEEL ALAIN").

Na de datum:
  2 = INGEVEN AFWEZIGHEDEN   (per dag of periode een verlofcode in het jaaroverzicht van het
                              personeelslid, D19 sector nr*2+37000 (+1000 oneven jaar))
  1 = OVERZICHT AANWEZIGHEDEN: 1 = op scherm (twee maanden kalender), 2 = op printer (jaaroverzicht
                              met de totalen per code en per maand)
  0 = EINDE (keuze: menu of PERSBETA)
Schrijven gaat naar de werkkopie. De wijzigingslog (CHANGE) staat in de bron zelf uit (6830 GOTO 6930).
"""
import datetime as dt

from ..gemeen import Rapport, kies_uitvoer, lever_af, pu, tab, wnum
from ..platters import open_platter, schrijf_da
from ..relaties import dc
from ..wangbestand import pack, tekst, unpack
from .apersinb import Pers

M_ = ["", "JANUARI", "FEBRUARI", "MAART", "APRIL", "MEI", "JUNI", "JULI", "AUGUSTUS", "SEPTEMBER", "OKTOBER",
      "NOVEMBER", "DECEMBER"]
RUST_SCHERM = "░"   # HEX(81) / HEX(8B): grafisch teken op het Wang-scherm
RUST_PRINT = "•"    # HEX(95) op de printer


def _maanden(jaar):
    """I2() (dagen per maand) en D2() (dagen vóór de maand) voor een jaar (SCHRIKKEL JAAR 5540)."""
    i2 = [0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    if jaar % 4 == 0:
        i2[2] = 29
    d2 = [0] * 13
    for m in range(2, 13):
        d2[m] = d2[m - 1] + i2[m - 1]
    return i2, d2


def _weekdag(m, j):
    """'76: dag van de week van de 1e van de maand (1 = maandag)."""
    if m <= 2:
        m, j = m + 12, j - 1
    t = (2 + (13 * m + 3) // 5 + 5 * j // 4 - j // 100 + j // 400) % 7
    return 7 if t == 0 else t


def _klein(c):
    """BIN(VAL(A$)+32): Wang maakt zo een kleine letter (een cijfer wordt een ander teken)."""
    return chr((ord(c) + 32) & 0xFF) if c else c


class Lijn:
    """Printregel zoals de Wang hem telt: TAB rekent ook de stuurtekens mee (die hier wegvallen)."""

    def __init__(self):
        self.s = ""
        self.kol = 0

    def p(self, s, stuur=0):
        self.s += s
        self.kol += len(s) + stuur
        return self

    def tab(self, k):
        if self.kol < k:
            self.s += " " * (k - self.kol)
            self.kol = k
        return self


class Apersver:
    def __init__(self, t, d):
        self.t, self.d = t, d
        dd = d.datum
        self.d1 = dd.day * 10 ** 4 + dd.month * 100 + dd.year % 100
        w = dc("D19", "VERLOFCD")
        self.v1 = [""] + [tekst(x)[:2].ljust(2) for x in w[:20]]
        self.v2 = [""] + [tekst(x) for x in w[20:40]]
        self.v1[19], self.v1[20] = RUST_SCHERM * 2, " " + RUST_SCHERM  # 710: V1$(19)=HEX(8181), V1$(20)=HEX(2081)
        self.a14 = int(float(dc("D19", "KLIENTA")[13]))
        self.u8 = f"{dd.day:02d}/{dd.month:02d}/{dd.year % 100:02d}"
        self.u7 = f"{dd.day:02d}{dd.month:02d}{dd.year % 100:02d}"
        self.namen = []
        self.v3 = [[0] * 5 for _ in range(124)]
        self.l2 = None
        self.keuze = 0

    # ------------------------------------------------------------------ hulp
    def datum_ok(self, s):
        """VALIDEREN INGEGEVEN DATUM (1950): DD MM JJ als tekst."""
        try:
            dag, mnd, jj = int(s[0:2]), int(s[2:4]), int(s[4:6])
        except ValueError:
            return None
        if not (1 <= mnd <= 12 and 1 <= dag <= 31):
            return None
        if mnd == 2 and (dag > 29 or (jj % 4 != 0 and dag == 29)):
            return None
        if mnd in (4, 6, 9, 11) and dag > 30:
            return None
        return dag, mnd, jj

    def pers(self, nr):
        """PERSONEELSINFO OPHALEN (4410): None als het lid niet (meer) telt."""
        try:
            p = Pers(nr)
        except ValueError:
            return None
        if p.N[1][:1] == "z":
            return None
        if int(p.K) == p.K and p.P[10] != 0 and p.P[10] % 100 != self.d1 % 100:
            return None
        p.T6 = p.T[2] % 10 ** 3 / 10
        p.T7 = p.T[2] // 10 ** 3 / 10
        p.T8 = p.T[3] % 10 ** 3 / 10
        p.T9 = p.T[3] // 10 ** 3 / 10
        return p

    def laad_v3(self, p, jaar):
        self.l2 = int(p.K) * 2 + 37000 + (jaar % 2) * 1000
        w, _ = open_platter("D19").waarden(self.l2)
        self.v3 = [[0] * 5 for _ in range(124)]
        for j in range(4):
            for i, v in enumerate(unpack(bytes(w[j])[:123].ljust(123, b"\0"), 2), 1):
                self.v3[i][j + 1] = v
        self.v3_jaar = jaar

    def code(self, dagnr):
        if dagnr < 1 or dagnr > 492:
            return 0
        return self.v3[(dagnr - 1) % 123 + 1][(dagnr - 1) // 123 + 1]

    def niet_in_dienst(self, nr):
        t = self.t
        try:
            p = Pers(nr)
            k, n = p.K, p.N[1]
        except ValueError:
            k, n = nr, ""
        t.at(6, 0).p(wnum(k) + "  " + n + "   PERSONEELSLID NIET MEER IN DIENST (DRUK RETURN) : ")
        t.invoer(None, 4)
        t.at(6, 0, 80)

    def lees_namen(self):
        """OPLEZEN NAMEN,NR PERSONEEL (4880)."""
        self.namen = []
        for i6 in range(1, self.a14 + 1):
            p = self.pers(i6)
            if p is not None:
                self.namen.append((int(p.K), p.N[1][:25]))

    def toon_namen(self):
        """OVERZICHT PERSONEEL OP SCHERM (4790): 45 namen in 3 kolommen."""
        t = self.t
        for i in range(45):
            t.at(7 + i % 15, (i // 15) * 27, 27)
            if i < len(self.namen) and self.namen[i][0]:
                t.p(wnum(self.namen[i][0]) + "=" + self.namen[i][1][:20])

    def kop(self):
        t = self.t
        t.cls()
        t.at(0, 25).hl().p("*** OVERZICHT AFWEZIGHEDEN PERS ")
        t.at(0, 60).p("Fa DHOLLANDER A. *").hl(False)
        t.at(2, 0).p("DATUM : ")
        t.at(2, 11).p(self.u8)
        t.box(1, 9, 2, 10)

    # ------------------------------------------------------------------ start
    def start(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("INGEVEN & OVERZICHT AFWEZIGHEDEN PERSONEEL ALAIN")
        while True:
            t.at(6, 4).p("Geef Datum : ")
            v = t.invoer(None, 8, self.u8)
            s = (v + "        ")[:8]
            ok = self.datum_ok(s[0:2] + s[3:5] + s[6:8])
            if ok:
                break
        dag, mnd, jj = ok
        self.u8 = f"{dag:02d}/{mnd:02d}/{jj:02d}"
        self.u7 = f"{dag:02d}{mnd:02d}{jj:02d}"
        self.y = 2000 + jj if jj < 80 else 1900 + jj
        self.m = mnd
        i2, d2 = _maanden(self.y)
        self.j2 = d2[mnd] + dag
        self.lees_namen()
        while True:
            t.at(10, 10).p("2 = INGEVEN AFWEZIGHEDEN")
            t.at(11, 10).p("1 = OVERZICHT AANWEZIGHEDEN")
            t.at(13, 10).p("0 = EINDE")
            t.at(16, 10, 60)
            s1 = t.getal("WELKE JOB : ? ", 2, "", leeg=0)
            if s1 not in (1, 2):
                return self.einde()
            self.s1 = s1
            if s1 == 1:
                self.overzicht()
            else:
                self.ingeven()
            t.cls()
            t.at(2, 10).p("INGEVEN & OVERZICHT AFWEZIGHEDEN PERSONEEL ALAIN")

    def einde(self):
        """2360 PROGRAMMA MENU."""
        t = self.t
        t.cls()
        t.at(0, 0).p("0 = MENU")
        t.at(1, 0)
        y2 = t.getal("1 = UITPRINTEN PERS /BETALEN VOORSCH. LONEN? ", 3, "", leeg=0)
        if y2 != 0:
            from . import persbeta
            return persbeta.start(t, self.d)

    # ------------------------------------------------------------------ overzicht (1140)
    def overzicht(self):
        t = self.t
        while True:
            t.cls()
            t.at(2, 10).p("OVERZICHT AFWEZIGHEDEN PERSONEEL ALAIN")
            t.at(4, 0).p("DATUM : ")
            t.at(4, 11).p(self.u8)
            t.box(1, 9, 4, 10)
            while True:
                t.at(10, 10).p("2 = OP PRINTER")
                t.at(11, 10).p("1 = OP SCHERM")
                t.at(13, 10).p("0 = EINDE")
                t.at(16, 10, 60)
                s0 = t.getal("WELKE JOB : ? ", 2, "", leeg=0)
                if s0 == 0:
                    return
                if s0 in (1, 2):
                    break
            if s0 == 2:
                self.afdruk()
            else:
                self.scherm_overzicht()

    def scherm_overzicht(self):
        t = self.t
        while True:
            self.kop()
            self.toon_namen()
            while True:
                t.at(4, 0, 79)
                i6 = t.getal("GEEF PERSONEELSNR : ? ", 3, "", leeg=0)
                if i6 == 0:
                    return
                if isinstance(i6, int) and 0 < i6 <= 98:
                    break
                self.toon_namen()
            t.wis_rijen(4, 23)
            if not self.kalender(i6):
                continue
            return

    # ------------------------------------------------------------------ kalender op het scherm
    def maand(self, dag, m, j, r, c):
        """DEFFN'76 met S0=1: een maand op het scherm."""
        t = self.t
        i2, d2 = _maanden(j)
        tt = 3 - (_weekdag(m, j) + 1)
        t.at(r, c, 28)
        t.at(r, c + (28 - len(M_[m]) - 5) // 2).p(M_[m] + wnum(j))
        t.at(r + 1, c).p(" MA  DI  WO  DO  VR  ZA  ZO  ")
        for w in range(6):
            for i in range(7):
                rr, kk = r + 2 + w * 2, c + i * 4
                t.at(rr, kk)
                if tt == dag and tt != 0:
                    t.box(1, 3, rr, kk)
                if 0 < tt <= i2[m]:
                    t.p(pu(" ## ", tt))
                    j1 = self.code(d2[m] + tt)
                else:
                    t.p("    ")
                    j1 = 0
                t.at(rr + 1, kk)
                if j1 == 0:
                    t.p("    ")
                else:
                    f0, f1 = (j1 - 1) // 20, (j1 - 1) % 20 + 1
                    cd = self.v1[f1] if 1 <= f1 <= 20 else "  "
                    if f1 in (19, 20):
                        t.p(" " + (RUST_SCHERM * 2 if f1 == 19 else " " + RUST_SCHERM) + " ")
                    else:
                        t.p(" ")
                        t.hl(f0 in (0, 1)).p(cd[0])
                        t.hl(f0 in (0, 2)).p(cd[1])
                        t.hl(False).p(" ")
                tt += 1

    def twee_maanden(self, p, dag, m, j):
        """Linker maand (m, j) en de volgende; bij een jaarwissel het jaaroverzicht van het nieuwe jaar."""
        self.t.wis_rijen(8, 19)
        self.maand(dag, m, j, 8, 1)
        m2, j2 = (m % 12) + 1, j
        if m2 == 1:
            j2 = j + 1
            self.laad_v3(p, j2)
        self.maand(0, m2, j2, 8, 45)
        return m2, j2

    def toon_codes(self):
        """DISPLAY AFWEZIGHEIDS CODES (4660)."""
        t = self.t
        i1 = 1
        for i in range(1, 21):
            if self.v1[i].rstrip() == ".":
                continue
            kol = 35 + ((i1 - 1) // 6) * 25
            if kol > 80:
                continue
            t.at(2 + (i1 - 1) % 6, kol).p(pu("## = ", self.v1[i]) + self.v2[i][:15])
            i1 += 1

    def kalender(self, i6):
        """1260-1930: kalender van een personeelslid met bladeren. False = terug naar de namenlijst."""
        t = self.t
        while True:
            p = self.pers(i6)
            if p is None:
                self.niet_in_dienst(i6)
                if self.s1 == 1:
                    return False
                return None
            self.laad_v3(p, self.y)
            t.at(4, 0, 40).p("PERSONEELSNR : " + wnum(p.K))
            t.at(5, 0, 40).p("NAAM : " + p.N[1])
            self.toon_codes()
            dag, _, jj = int(self.u8[0:2]), int(self.u8[3:5]), int(self.u8[6:8])
            m1, y1 = self.twee_maanden(p, dag, self.m, self.y)
            while True:
                t.at(22, 0, 79)
                y0 = t.getal("GEEF MAANDNR.(+99 VOLGENDE / -99 VORIGE) : ? ", 4, "", leeg=0)
                if y0 == 0:
                    break
                if y0 == 99:
                    m, j = (m1 % 12) + 1, y1 + (1 if m1 == 12 else 0)
                elif y0 == -99:
                    m, j = m1 - 3, y1
                    if m <= 0:
                        m, j = 11, y1 - 1
                elif isinstance(y0, int) and 1 <= y0 <= 12:
                    m, j = y0, y1
                else:
                    continue
                if j != getattr(self, "v3_jaar", None):
                    self.laad_v3(p, j)
                m1, y1 = self.twee_maanden(p, 0, m, j)
            # 1680: personeelsnr kiezen
            while True:
                t.at(22, 0, 79)
                y0 = t.getal("GEEF PERSONEELSNR.(+99 VOLGENDE / -99 VORIGE) : ? ", 4, "", leeg=0)
                if y0 == 0:
                    return True
                if y0 == 99:
                    if i6 + 1 > 98:
                        continue
                    i6 += 1
                elif y0 == -99:
                    if i6 - 1 < 1:
                        continue
                    i6 -= 1
                elif isinstance(y0, int) and 0 < y0 <= 98:
                    i6 = y0
                else:
                    continue
                t.at(22, 0, 79)
                break
            if self.s1 == 2:
                return i6

    # ------------------------------------------------------------------ ingeven (5000)
    def ingeven(self):
        t = self.t
        i6 = None
        while True:
            if i6 is None:
                t.cls()
                t.at(0, 0).p("INGEVEN VAN AFWEZIGHEDEN PERSONEEL FA DHOLLANDER A")
                t.at(0, 60).p("DATUM : ")
                t.at(0, 71).p(self.u8)
                t.box(1, 9, 0, 70)
                self.toon_namen()
                while True:
                    t.at(2, 0, 79)
                    i6 = t.getal("GEEF PERSONEELSNR : ? ", 3, "", leeg=0)
                    if i6 == 0:
                        return
                    if isinstance(i6, int) and 0 < i6 <= 98:
                        break
            p = self.pers(i6)
            if p is None:
                self.niet_in_dienst(i6)
                i6 = None
                continue
            self.laad_v3(p, self.y)
            i2, d2 = _maanden(self.y)
            t.wis_rijen(2, 23)
            for i in range(1, 21):
                t.at(2 + (i - 1) % 10, 10 + ((i - 1) // 10) * 35).p(pu("## = ## =>", i, self.v1[i]) + self.v2[i][:15])
            t.at(14, 0, 40).p("PERSONEELSNR : " + wnum(p.K))
            t.at(14, 40, 40).p("NAAM : " + p.N[1])
            while True:
                while True:
                    t.at(16, 0, 80)
                    j5 = t.getal("DAG INGEVEN = 1 / PERIODE = 2 / EINDE = 0 : ? ", 2, "", leeg=0)
                    if j5 in (0, 1, 2):
                        break
                if j5 == 0:
                    break
                if j5 == 1:
                    j6 = self._datum(18, "GEEF DATUM (DDMMJJ) : ")
                    j7 = j6
                else:
                    j6 = self._datum(18, "GEEF BEGINDATUM (DDMMJJ) : ")
                    j7 = self._datum(19, "GEEF EINDDATUM  (DDMMJJ) : ")
                while True:
                    t.at(20, 10, 70)
                    v = t.input("GEEF AFWEZIGHEIDSCD (0=SCHRAPPEN CODE / .1 = VM / .2 = NM) : ", 6)
                    try:
                        j3 = float(v.replace(",", ".")) if v else 0.0
                    except ValueError:
                        continue
                    if j3 < 0 or j3 > 20.2:
                        continue
                    if j3 != 0 and self.v1[int(j3)].rstrip() == ".":
                        continue
                    break
                waarde = int(j3 + round(j3 % 1, 6) * 200)
                d5 = d2[j6 // 100 % 100] + j6 // 10 ** 4
                d6 = d2[j7 // 100 % 100] + j7 // 10 ** 4
                while True:
                    if 1 <= d5 <= 492:
                        self.v3[(d5 - 1) % 123 + 1][(d5 - 1) // 123 + 1] = waarde
                    if j5 == 1:
                        break
                    d5 += 1
                    if d5 > d6:
                        break
            velden = [pack([self.v3[i][j] for i in range(1, 124)], 2) for j in range(1, 5)]
            schrijf_da("D19", self.l2, velden, "APERSVER AFWEZIGHEDEN")
            t.wis_rijen(2, 23)
            volgende = self.kalender(i6)
            if volgende is None or volgende is True:
                i6 = None
            else:
                i6 = volgende

    def _datum(self, rij, prompt):
        t = self.t
        while True:
            t.at(rij, 10, 70).p(prompt)
            v = t.invoer(None, 6, self.u7[:6])
            s = (v + "      ")[:6]
            ok = self.datum_ok(s)
            if ok:
                self.u7 = s
                return int(s)
            print("\a", end="")

    # ------------------------------------------------------------------ afdrukken (3220)
    def afdruk(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("OVERZICHT AFWEZIGHEDEN PERSONEEL OP PRINTER")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return
            self.toon_namen()
            while True:
                t.at(4, 10, 69)
                i6 = t.getal("GEEF PERSONEELSNR (ALLE=99 / EINDE=0 / ANDERE PRINTER=-1) : ? ", 3, "", leeg=0)
                if i6 == 0:
                    return
                if isinstance(i6, int) and -99 <= i6 <= 99:
                    break
            if i6 < 0:
                continue
            reeks = range(1, self.a14 + 1) if i6 == 99 else [i6]
            r = Rapport("AFWEZIGHEDEN PERSONEEL", liggend=True)
            for nr in reeks:
                p = self.pers(nr)
                if p is None:
                    if i6 != 99:
                        self.niet_in_dienst(nr)
                    continue
                t.at(6, 50).hl().p("PRINTEN PERS.NR: " + wnum(int(p.K))).hl(False)
                self.jaar(r, p)
            lever_af(t, r, self.keuze)

    def jaar(self, r, p):
        y1 = self.y
        self.laad_v3(p, y1)
        i2, d2 = _maanden(y1)
        T1 = [[0.0] * 21 for _ in range(13)]
        T2, T3, T4 = [0.0] * 21, [0.0] * 21, [0.0] * 21
        v1 = [s.replace("\x95", RUST_PRINT).replace("\x81", RUST_PRINT) for s in self.v1]
        v1[19] = RUST_PRINT * 2
        v1[20] = " " + RUST_PRINT
        L = Lijn().p("PERSNR: " + wnum(p.K)).tab(20).p("NAAM : " + p.N[1]).tab(70).p("DATUM : " + self.u8)
        r.p(L.s)
        r.p()
        r.p()
        T4[1], T4[2], T4[9], T4[10] = p.T6, p.T7, p.T8, p.T9
        L = Lijn().p("", 3).tab(20)
        for _ in range(6):
            L.p("|Ma|Di|Wo|Do|Vr|Za|Zo")
        r.p(L.p("|").s)
        prefix = 0
        for i in range(1, 13):
            tt = _weekdag(i, y1)
            L = Lijn().p("", prefix).p(M_[i])
            if tt != 1:
                L.tab(17 if i == 1 else 20)
                for _ in range(tt - 1):
                    L.p("|  ")
            D = [0.0] * 50
            for i9 in range(1, i2[i] + 1):
                if tt == 1 and i != 1:
                    L.tab(20)
                else:
                    L.tab(20 + (tt - 2) * 3)
                L.p("|" + pu("##", i9))
                j0 = d2[i] + i9
                j1 = self.code(j0)
                if j1 == 0:
                    continue
                f0, f1 = (j1 - 1) // 20, (j1 - 1) % 20 + 1
                f3 = 1 if f0 != 0 else 2
                D[tt + i9 - 1] = f1 + f0 / 10
                if f1 < 19:
                    T1[i][f1] += f3 * .5
                    T2[f1] += f3 * .5
                    if j0 <= self.j2:
                        T3[f1] += f3 * .5
            for _ in range(43 - i2[i] - tt):
                L.tab(22 + (tt - 2) * 3).p("|  ")
            r.p(L.p("|").s)
            L = Lijn().p("", 3).tab(20)
            for i8 in range(1, 43):
                L.p("|")
                d = D[i8]
                if d == 0:
                    L.p("  ")
                elif d in (19, 20):
                    L.p(v1[int(d)][:2].ljust(2))
                else:
                    f2 = int(round(d % 1 * 10))
                    cd = v1[int(d)]
                    a = cd[0] if f2 in (0, 1) else _klein(cd[0])
                    b = _klein(cd[1]) if f2 == 1 else cd[1]
                    L.p(a + b)
            r.p(L.p("|").s)
            prefix = 3
        r.p()
        L = Lijn().p("", 3)
        r.p()
        r.p(Lijn().p("BETEKENIS GEBRUIKTE AFKORTINGEN : ").tab(60).p("OVERZICHT MAANDEN").s)
        L = Lijn().p("", 3).tab(53).p("MND ! ")
        for i9 in range(1, 21):
            L.p(pu(" ## !", v1[i9]))
        r.p(L.s)
        for i8 in range(1, 21):
            L = Lijn().tab(5).p(v1[i8]).tab(10).p("=").tab(15).p(self.v2[i8].rstrip())
            if i8 <= 12:
                L.tab(50).p(pu("##.#! ", M_[i8]))
                for i9 in range(1, 21):
                    L.p(pu("##.#!", T1[i8][i9]))
            elif i8 == 14:
                L.tab(50).p(pu("##.#! ", "T1  "))
                for i9 in range(1, 21):
                    L.p(pu("##.#!", T2[i9]))
            elif i8 == 15:
                L.tab(50).p(pu("##.#! ", "T2  "))
                for i9 in range(1, 21):
                    L.p(pu("##.#!", T3[i9]))
            elif i8 == 16:
                L.tab(50).p(pu("##.#! ", "T3  "))
                for i9 in range(1, 21):
                    L.p(pu("##.#!", T4[i9]))
            elif i8 == 18:
                L.tab(48).p("RIJ T1 = TOT AFWEZIGHEDEN+GEPLANDE AFWEZIGHEDEN")
            elif i8 == 19:
                L.tab(48).p("RIJ T2 = TOT AFWEZIGHEDEN")
            elif i8 == 20:
                L.tab(48).p("RIJ T3 = TOT TOEGESTANE AFWEZIGHEDEN")
            r.p(L.s)
        r.p()
        r.p(Lijn().p("OPM : XX = GANS DE DAG").tab(40).p("Xx= VOORMIDDAG").tab(80).p("xX = NAMIDDAG").s)
        r.p()
        r.p("\f")


def start(t, d):
    Apersver(t, d).start()
