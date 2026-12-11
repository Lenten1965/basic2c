r"""
AF 1 - VERBETEREN INFO (VERBET, D52, "VERBETEREN - ALAIN - 'VERBET' - NR. 1 - MENU.AF - D52 - 290492").

Rechtstreeks verbeteren van de getallen in de bestanden, zoals global5 (S0=1 en S00=1: nieuwe structuur
inkomende en uitgaande facturen; CHANGE staat in de bron uit, 7390 N9=0: GOTO 7490):
  1 = klant (D19 + extra info D29/D39/D49: 4 bladzijden), 2 = uitgaande factuur (D23), 3 = leverancier of
  onkostenrekening (D19 + extra info D29), 4 = inkomende factuur (D22), 5 = onkostennota (D18), 6 = lijn financieel
  dagboek (D18), 7 = financieel boek (FINBKA0/1), 8 = factuurboek (UFAKA.../IFAKA...), 9 = aankoopbestand (AANKOP##).
Alles schrijft naar de werkkopie (overlay). Een klant/leverancier wordt bij het ophalen bezet gezet (positie 30 van
N$(3)) en bij het wegschrijven vrijgemaakt ("z"), zoals op de Wang.
De "speciale modules" (7840-10760, enkel met de hand bereikbaar) zijn niet omgezet.
INPUT met enkel RETURN laat de waarde ongewijzigd (zoals op de Wang).
"""
from .. import config
from ..gemeen import pu, wnum
from ..platters import open_platter, schrijf_da
from ..relaties import dc, vergeet_cache
from ..wangbestand import pack, unpack

B_S = ["JAAR", "NR ONKOSTNOTA", "NR LIJN FIN DB", "NR LIJN LOP BLAD", "BLZ LOP BLAD", "OVDERD PRIV", "OVERD KAS",
       "OVERD PC", "OVERD SP FORTIS", "OVERD FORTIS", "OVERDR BvR", "OVERD TG KL", "OVERD TRANSFER", "OVERDR TE BET F",
       "OVERD TE BET ONK", "+ PRIVAAT", "+ KAS", "+ PC", "+ SP FORTIS", "+ FORTIS", "+ BvR", "+ TG KLANTEN",
       "+ TRANSFER", "+ TE BET F", "+ TE BET ONK", "- PRIVAAT", "- KAS", "- PC", "- SP FORTIS", "- FORTIS", "- BvR",
       "- TEGOED KLANTEN", "- TRANSFER", "- TE BET F", "- TE BET ONK", "RESERVE", "BEF/EURO", "RESERVE",
       "VRIJ/BEZET", "OGM"]
B1_S = ["TOT FACTUREN", "TOT FACT 6%", "TOT FACT 12%", "TOT FACT 21%", "TOT FACT 0% EG", "TOT FACT 0% KB",
        "TOT FACT 0%", "TOT FACT 0% N-EG", "TOT BTW FACT", "TOT TAKS FACT", "TOT CREDIETNOTA", "TOT CN 6%",
        "TOT CN 12%", "TOT CN 21%", "TOT CN 0% EG", "TOT CN 0% KB", "TOT CN 0%", "TOT CN 0% N-EG", "TOT BTW CN",
        "TOT TAKS CN", "TOT KAS 6%", "TOT KAS 12%", "TOT KAS 21%", "TOT KAS 0%", "MUNT CD", "BLZ LOP. BLAD",
        "1' FACT LOP. BLAD", "MAX FACTNR/1' VRIJ FACTNR"]
B2_S = ["MAAND", "1'VRIJ FACTNR", "1' FACT LOP. BLAD", "MUNTCD/BLZ.LOP.BLAD", "TOT FACTUREN", "TOT FACT GOEDEREN",
        "TOT FACT DIENSTEN/KOSTEN", "TOT FACT INVENSTERING", "TOT FACT NIET AFTR. GOEDEREN",
        "TOT FACT INTRACOMM. VERWERVING", "TOT FACT 0% KB", "TOT BTW AFTR.", "TOT BTW NIET AFTR.",
        "TOT BTW VERWORPEN", "TOT BTW FACT 0%", "TOT BTW FACT INTRACOMM. VERW", "TOT CREDIETNOTA", "TOT CN GOEDEREN",
        "TOT CN DIENSTEN/KOSTEN", "TOT CN INVENSTERING", "TOT CN NIET AFTR. GOEDEREN",
        "TOT CN INTRACOMM. VERWERVING", "TOT CN 0% KB", "TOT BTW CN", "TOT BTW CN NIET AFTR.",
        "TOT BTW CN VERWORPEN BTW", "TOT BTW CN 0%", "TOT BTW CN INTRACOMM. VERW"]
B3_S = ["JAAR", "STATUS FILE", "MUNT CODE", "1' FACT LOP. BLAD", "BLZ.LOP.BLAD", "CD 1: SIEMENS VERWARMING",
        "CD 2: SIEMENS INST. & INDUSTRIE", "CD 3: SIEMENS HUISHOUD", "CD 4: SIEMENS BALAY", "CD 5: SIEMENS BRUIN",
        "CD 6: SIEMENS KLEIN", "CD 7: SIEMENS ONDERDELEN", "CD 8: SIEMENS DIVERSE", "CD 9: PHILPS HUISHOUD",
        "CD10: PHILIPS BRUIN", "CD11: PHILIPS KLEIN", "CD12: DIVERSE HUISHOUD", "CD13: DIVERSE BRUIN",
        "CD14: DIVERSE INST. & INDUSTRIE", "CD15: KENWOOD HIFI", "CD16: KENWOOD AUTORADIO", "CD17: COMPUTER+TEL+FAX",
        "CD18: RENOVA", "CD19: NESTOR MARTIN", "CD20: STIGA", "CD21: DIVERSE GASTOESTELLEN",
        "CD22: DIVERSE ALGEMEEN", "CD23: NOVY", "CD24: KOSTEN DOORGEREK. ALS GOEDEREN",
        "CD25: MAANDTOT GOEDEREN+ONDERAANNEMING"] + ["RESERVE"] * 15 + [
        "PRIVAAT", "ONDERAANNEMING", "COMMISSIENOTA", "POINTER UITSCHRIJVEN"]


class Stop(Exception):
    pass


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _b(s, n):
    return _s(s, n).encode("latin-1", "replace")


def _g(x):
    """Getal zoals de Wang het bijhoudt: geheel als het kan."""
    x = round(x, 9)
    return int(x) if float(x).is_integer() else x


def _jaar(v):
    return v + 2000 if v != 0 else v


class Verbet:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.t0 = int(config.station().get("terminal", 1))
        try:
            term = dc("D91", "TERMINAL")
        except (KeyError, FileNotFoundError):
            term = dc("D11", "TERMINAL")
        self.t0s = [None] + [_s(x, 20) for x in term[:20]]
        self.e_s = ""  # E$ is op de Wang leeg tot een keuze hem zet
        self.e3 = 0
        # variabelen die van het ene record naar het volgende blijven staan (zoals op de Wang)
        self.T = [None] + [0.0] * 8
        self.k011, self.coor_s = 0.0, b" " * 20
        self.cdbr = [None] + [0] * 8
        self.cdon = [None] + [0] * 8
        self.cdauda = [None] + [0] * 8
        self.cdonda = [None] + [0] * 8
        self.cdot = [None] + [0] * 8
        self.cdg0 = [None] + [0] * 8
        self.s011_jr = 0
        if self.d1 % 10 % 2 != 0:
            self.b_naam, self.b4 = "FINBKA1", 25000
        else:
            self.b_naam, self.b4 = "FINBKA0", 24900

    # ------------------------------------------------------------------ hulp
    def komma(self):
        """PRINT ...,: naar de volgende zone van 16 kolommen."""
        t = self.t
        t.p(" " * (16 - t.k % 16))

    def tab(self, n):
        t = self.t
        if t.k < n:
            t.p(" " * (n - t.k))

    def nl(self, n=1):
        self.t.p("\n" * n)

    def wis_vanaf(self, r):
        """AT(r,0,): wissen tot het einde van het scherm."""
        self.t.wis_rijen(r, 23)
        self.t.at(r, 0)

    def getal(self, oud, prompt=""):
        """INPUT X (met '? '); RETURN = ongewijzigd. Na de ingave een nieuwe regel."""
        t = self.t
        v = t.getal(prompt + "? ", 14, leeg=oud)
        while not isinstance(v, (int, float)):
            v = t.getal(None, 14, leeg=oud)
        self.nl()
        return v

    def linput(self, oud, n):
        """LINPUT -X$: de huidige tekst verbeteren."""
        v = self.t.invoer(None, n, oud.rstrip(" "))
        self.nl()
        return _s(v, n) if v not in ("ESC",) and not (v.startswith("F") and v[1:].isdigit()) else oud

    def stop(self, tekst):
        t = self.t
        self.nl()
        t.p("STOP " + tekst)
        self.nl()
        t.invoer("(DRUK RETURN) ", 1)
        raise Stop()

    # ------------------------------------------------------------------ menu
    def run(self):
        t = self.t
        try:
            while True:  # 1150
                t.cls()
                t.pl("BOEKHOUDING - ALAIN -")
                t.p("Verbeteren van")
                self.komma()
                t.pl("KLIENTEN ------ 1")
                for s in ("UITG FACT ----- 2", "LEVERANC/ONKF - 3", "INK FACT ------ 4", "ONK NOTA'S ---- 5",
                          "LIJN FIN DAGB - 6", "FINBOEK-------- 7", "FACTUURBOEK --- 8", "SPLGOED#------- 9",
                          "MENU----------- 0"):
                    self.komma()
                    t.pl(s)
                v = t.getal("? ", 6, leeg=0)
                if not isinstance(v, (int, float)):
                    return
                self.nl()
                if v == 0:
                    return
                v = int(v)
                self.v = v
                if v == 2 or v == 5:
                    self.fact_onk()
                elif v == 3:
                    self.lev()
                elif v == 4:
                    self.ink()
                elif v == 6:
                    self.fin_lijn()
                elif v == 7:
                    self.finboek()
                elif v == 8:
                    self.dagboek()
                elif v == 9:
                    self.aankoop()
                else:
                    self.klanten()
        except Stop:
            return

    # ------------------------------------------------------------------ 1 = klanten
    def klanten(self):
        t = self.t
        while True:  # 1230
            t.cls()
            k1 = t.getal(wnum(0) + "KLIENTNR(0=EINDE): ? ", 8, leeg=0)
            while not isinstance(k1, (int, float)):
                k1 = t.getal(None, 8, leeg=0)
            self.nl()
            if k1 == 0:
                return
            if k1 > 19999:
                continue
            try:
                if self.ophalen(int(k1)) == 1:
                    continue
            except (ValueError, IndexError):
                continue
            self.unpack_kl(True)
            self.e3 = self.T2[2]
            if self.e3 == 1:
                for u in range(3, 7):
                    self.S[u] = self.S[u] / 100
            self.e_s = " EURO" if self.e3 == 1 else " BEF"
            self.display_wijzig()
            if self.e3 == 1:
                for u in range(3, 7):
                    self.S[u] = round(self.S[u] * 100)
            self.C[8] = 2
            self.pack_kl(True)
            self.wegschrijven()

    def unpack_kl(self, met_t):
        n = self.N
        self.S = [None] + unpack(_b(n[5], 30), 9, True)[:6]
        self.P = [None] + unpack(_b(n[6], 30), 6)[:10]
        self.C = [None] + unpack(self.cs, 2)[:8]
        if met_t:
            self.T = [None] + [x / 10 ** 5 for x in unpack(self.Ts[:32], 7)[:8]]
        self.T1 = [None] + unpack(self.Ts[33:45], 12)[:2]
        self.T2 = [None] + unpack(self.Ts[45:48], 2)[:3]

    def pack_kl(self, met_t):
        n = self.N
        n[5] = pack([round(x) for x in self.S[1:7]], 9, True).decode("latin-1")
        n[6] = pack([round(x) for x in self.P[1:11]], 6).decode("latin-1")
        self.cs = pack([round(x) for x in self.C[1:9]], 2)
        ts = bytearray(self.Ts.ljust(48, b" "))
        if met_t:
            ts[:32] = pack([round(x * 10 ** 5) for x in self.T[1:9]], 7)
        ts[33:45] = pack([round(x) for x in self.T1[1:3]], 12)
        ts[45:48] = pack([round(x) for x in self.T2[1:4]], 2)
        self.Ts = bytes(ts)

    # ------------------------------------------------------------------ 3 = leverancier / onkostenrekening
    def lev(self):
        t = self.t
        while True:  # 3060
            t.cls()
            k1 = t.getal(wnum(0) + "LEVERANC/ONKF NR(0=EINDE): ? ", 8, leeg=0)
            while not isinstance(k1, (int, float)):
                k1 = t.getal(None, 8, leeg=0)
            self.nl()
            if k1 == 0:
                return
            if k1 < 20000 or k1 > 21499:
                continue
            s01 = 3 if k1 < 21000 else (1 if 21140 <= k1 <= 21154 else 2)
            try:
                if self.ophalen(int(k1)) == 1:
                    continue
            except (ValueError, IndexError):
                continue
            self.unpack_kl(False)
            self.e3 = self.T2[2]
            if self.e3 == 1:
                for u in range(s01, 7):
                    self.S[u] = self.S[u] / 100
            self.e_s = " EURO" if self.e3 == 1 else " BEF"
            self.display_wijzig()
            if self.e3 == 1:
                for u in range(s01, 7):
                    self.S[u] = round(self.S[u] * 100)
            self.pack_kl(False)
            self.wegschrijven()

    # ------------------------------------------------------------------ ophalen / wegschrijven
    def ophalen(self, k1):
        """OPH & BEZET PL KL/LEV/ONK (6260): 1 = niet gelukt (0 bij bezet door een andere terminal)."""
        t = self.t
        self.L = k1 + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.cs = bytes(w[7])
        self.Ts = bytes(w[8])
        while True:  # 6300
            z = self.N[3][29]
            if z == "z":
                break
            t8 = 0
            if z != "b":
                try:
                    t8 = unpack(z.encode("latin-1"), 2)[0]
                except (IndexError, ValueError):
                    break
            if t8 == self.t0:
                break
            t.at(20, 10).p("KL / LEV / ONK " + wnum(int(self.K)) + " BEZET DR TERM: " + wnum(t8))
            if 1 <= t8 <= 19:
                t.p("(" + self.t0s[t8] + ")")
            t.at(21, 0).p("DRUK RETURN (0=EINDE): ")
            if t.invoer("? ", 10).strip() == "0":
                return 1
        self.bezet()
        self.N[3] = self.N[3][:29] + " "
        self.k2 = int(self.K)
        if self.k2 > 20999:
            return 0
        if self.k2 > 19999:
            self.extra_lev()
        else:
            self.extra_kl()
        return 0

    def bezet(self):
        """6330: STR(N$(3),30,1)=T9$ en wegschrijven (tenzij het al deze terminal was, 6320 -> 6340)."""
        z = self.N[3][29]
        if z not in ("z", "b"):
            try:
                if unpack(z.encode("latin-1"), 2)[0] == self.t0:
                    return
            except (IndexError, ValueError):
                pass
        self.N[3] = self.N[3][:29] + pack([self.t0], 2).decode("latin-1")
        schrijf_da("D19", self.L, self.velden(), f"VERBET {int(self.K)} bezet")

    def velden(self):
        return [self.K] + [_b(self.N[i], 30) for i in range(1, 7)] + [self.cs, self.Ts]

    def extra_kl(self):
        """OPHALEN EXTRA INFO KLANT (6420)."""
        L = self.L
        w, _ = open_platter("D29").waarden(L)
        self.k0 = float(w[0])
        s0 = unpack(bytes(w[1]), 6)[:16]
        self.S0 = [None] + [[None, s0[j * 2], s0[j * 2 + 1]] for j in range(8)]
        self.n02 = [None] + [bytes(x).ljust(17, b" ") for x in w[2:10]]
        self.em0 = _s(w[10], 39)
        self.S01 = [None] + unpack(bytes(w[11]), 9, True)[:2]
        self.S011 = [None] + [[None, 0, 0, 0, 0] for _ in range(8)]
        self.bj = [None] + [0] * 8
        self.vm = [None] + [0] * 8
        self.n012 = [None] + [" " * 15] * 8
        if int(self.k0) < 4499:
            w, _ = open_platter("D39").waarden(L)
            self.k011 = float(w[0])
            s = unpack(bytes(w[1]), 4)[:32]
            self.S011 = [None] + [[None] + s[j * 4:j * 4 + 4] for j in range(8)]
            self.n012 = [None] + [_s(x, 15) for x in w[2:10]]
            self.coor_s = bytes(w[10])
            self.decodeer()
        w, _ = open_platter("D49").waarden(L)
        self.k0111 = float(w[0])
        self.n014 = [None] + [_s(x, 30) for x in w[1:8]]
        try:
            self.S0111 = [None] + unpack(_b(self.n014[7], 30), 6)[:10]
        except ValueError:
            self.S0111 = [None] + [0] * 10

    def decodeer(self):
        """DECODEREN EXTRA GEG TOESTELLEN (6660)."""
        for i in range(1, 9):
            s = self.S0[i][2]
            self.cdot[i] = s // 1000 % 10
            self.cdg0[i] = s // 100 % 10
            try:
                r1 = unpack(self.n02[i][15:16], 2)[0]
            except (IndexError, ValueError):
                r1 = 0
            try:
                r2 = unpack(self.n02[i][16:17], 2)[0]
            except (IndexError, ValueError):
                r2 = 0
            self.bj[i] = self.S011[i][1]
            self.vm[i] = _g(self.S011[i][2] / 10)
            self.cdbr[i] = r1 % 10
            self.cdon[i] = r1 // 10
            self.cdauda[i] = r2 % 10
            self.cdonda[i] = r2 // 10

    def extra_lev(self):
        """OPHALEN EXTRA INFO LEVERANCIERS (6810)."""
        w, _ = open_platter("D29").waarden(self.L)
        self.k10 = float(w[0])
        self.n10 = [None] + [_s(x, 24) for x in w[1:4]]
        self.em10 = [None] + [_s(x, 39) for x in w[4:7]]
        self.S10 = [None] + unpack(bytes(w[7]), 9, True)[:9]

    def wegschrijven(self):
        """WEGSCHR & VRIJMAKEN KL/LEV/ONK (6870)."""
        self.N[3] = self.N[3][:29] + "z"
        schrijf_da("D19", self.L, self.velden(), f"VERBET {int(self.K)}")
        if self.k2 > 20999:
            return
        if self.k2 > 19999:
            s10 = [round(x) for x in self.S10[1:10]]
            schrijf_da("D29", self.L, [self.k10] + [_b(x, 24) for x in self.n10[1:4]]
                       + [_b(x, 39) for x in self.em10[1:4]] + [pack(s10, 9, True)], f"VERBET {self.k2} D29")
            return
        L = self.L
        n02 = [None]
        for i in range(1, 9):
            r1 = self.cdon[i] * 10 + self.cdbr[i]
            r2 = self.cdonda[i] * 10 + self.cdauda[i]
            r1 = r1 if 0 <= r1 <= 99 else 0
            r2 = r2 if 0 <= r2 <= 99 else 0
            n02.append(self.n02[i][:15] + pack([round(r1)], 2) + pack([round(r2)], 2))
            self.S011[i][1] = self.bj[i]
            self.S011[i][2] = self.vm[i] * 10
        self.n02 = n02
        s0 = [round(v) for j in range(1, 9) for v in self.S0[j][1:3]]
        schrijf_da("D29", L, [self.k0, pack(s0, 6)] + self.n02[1:9]
                   + [_b(self.em0, 39), pack([round(x) for x in self.S01[1:3]], 9, True)], f"VERBET {self.k2} D29")
        s011 = [round(v) for j in range(1, 9) for v in self.S011[j][1:5]]
        schrijf_da("D39", L, [self.k011, pack(s011, 4)] + [_b(x, 15) for x in self.n012[1:9]]
                   + [self.coor_s], f"VERBET {self.k2} D39")
        self.n014[7] = pack([round(x) for x in self.S0111[1:11]], 6).decode("latin-1")
        schrijf_da("D49", L, [self.k0111] + [_b(x, 30) for x in self.n014[1:8]], f"VERBET {self.k2} D49")

    # ------------------------------------------------------------------ display & wijzigen (3190)
    def display_wijzig(self):
        t = self.t
        lbl = "3190"
        while True:
            if lbl == "3190":
                t.p(wnum(self.K))
                self.komma()
                self.komma()
                t.pl(self.N[1])
                self.nl()
                lbl = "3250"
            if lbl == "3250":
                self.gewoon()
                if self.k2 >= 21000:
                    w = self.getal(0, wnum(0) + "WELK GETAL TE WIJZIGEN(0=EINDE): ")
                    if w == 0:
                        return
                    self.wijzig_gewoon(w)
                    t.cls()
                    lbl = "3190"
                    continue
                self.nl()
                w = self.getal(0, wnum(0) + "WELK GETAL TE WIJZIGEN(99=VERVOLG/0=EINDE): ")
                if w == 0:
                    return
                if w != 99:
                    self.wijzig_gewoon(w)
                    t.cls()
                    lbl = "3190"
                    continue
                lbl = "3420"
            if lbl == "3420":
                if self.k2 > 19999:
                    self.toon_lev()
                    self.nl()
                    w = self.getal(0, wnum(0) + "WELK GETAL TE WIJZIGEN(99=VERVOLG/0=EINDE): ")
                    if w == 0:
                        return
                    if w == 99:
                        lbl = "3250"
                        continue
                    self.wijzig_lev(w)
                    continue
                self.toon_extra1()
                w = self.vraag22()
                if w == 0:
                    return
                if w == 99:
                    lbl = "3700"
                    continue
                self.wijzig_extra1(w)
                continue
            if lbl == "3700":
                self.toon_extra2()
                w = self.vraag22()
                if w == 0:
                    return
                if w == 99:
                    lbl = "3840"
                    continue
                self.wijzig_extra2(w)
                continue
            if lbl == "3840":
                self.toon_extra3()
                w = self.vraag22()
                if w == 0:
                    return
                if w == 99:
                    lbl = "3250"
                    continue
                self.wijzig_extra3(w)
                continue

    def vraag22(self):
        t = self.t
        t.at(22, 0).p(wnum(0) + "WELK GETAL TE WIJZIGEN(99=VERVOLG/0=EINDE): ")
        return self.getal(0)

    def gewoon(self):
        """Display gewone info (3250)."""
        t = self.t
        S, P, C, T1, T2, T = self.S, self.P, self.C, self.T1, self.T2, self.T
        self.wis_vanaf(2)
        rijen = [(3, f"1=S1{wnum(S[1])}", f"7=P1{wnum(P[1])}", f"17=C1{wnum(C[1])}", f"25=T1(1){wnum(T1[1])}",
                  f"30=T(1){wnum(T[1])}"),
                 (4, f"2=S2{wnum(S[2])}", f"8=P2{wnum(P[2])}", f"18=C2{wnum(C[2])}", f"26=T1(2){wnum(T1[2])}",
                  f"31=T(2){wnum(T[2])}"),
                 (5, f"3=S3{wnum(S[3])}", f"9=P3{wnum(P[3])}", f"19=C3{wnum(C[3])}", None, f"32=T(3){wnum(T[3])}"),
                 (6, f"4=S4{wnum(S[4])}", f"10=P4{wnum(P[4])}", f"20=C4{wnum(C[4])}", f"27=T2(1){wnum(T2[1])}",
                  f"33=T(4){wnum(T[4])}"),
                 (7, f"5=S5{wnum(S[5])}", f"11=P5{wnum(P[5])}", f"21=C5{wnum(C[5])}", f"28=T2(2){wnum(T2[2])}",
                  f"34=T(5){wnum(T[5])}"),
                 (8, f"6=S6{wnum(S[6])}", f"12=P6{wnum(P[6])}", f"22=C6{wnum(C[6])}", f"29=T2(3){wnum(T2[3])}",
                  f"35=T(6){wnum(T[6])}"),
                 (9, None, f"13=P7{wnum(P[7])}", f"23=C7{wnum(C[7])}", None, f"36=T(7){wnum(T[7])}"),
                 (10, None, f"14=P8{wnum(P[8])}", f"24=C8{wnum(C[8])}", None, f"37=T(8){wnum(T[8])}")]
        for r, a, b, c, d, e in rijen:
            for k, s in ((0, a), (16, b), (30, c), (40, d), (63, e)):
                if s is not None:
                    t.at(r, k).p(s)
        t.at(11, 16).p(f"15=P9{wnum(P[9])}")
        t.at(12, 16).pl(f"16=P10{wnum(P[10])}")
        self.nl(2)
        t.pl("ALLE BEDRAGEN IN " + self.e_s)
        self.nl()

    def wijzig_gewoon(self, w):
        """4030-4200: PRINT oud;"   NIEUWE x",: INPUT x."""
        w = int(w)
        if w <= 6:
            self.S[w] = self.vraag_nieuw(self.S[w], "   NIEUWE S")
        elif w <= 16:
            self.P[w - 6] = self.vraag_nieuw(self.P[w - 6], "   NIEUWE P")
        elif w <= 24:
            self.C[w - 16] = self.vraag_nieuw(self.C[w - 16], "   NIEUWE C")
        elif w <= 26:
            self.T1[w - 24] = self.vraag_nieuw(self.T1[w - 24], "   NIEUWE T1")
        elif w <= 29:
            self.T2[w - 26] = self.vraag_nieuw(self.T2[w - 26], "   NIEUWE T2")
        elif w <= 37:
            self.T[w - 29] = self.vraag_nieuw(self.T[w - 29], "   NIEUWE T")

    def vraag_nieuw(self, oud, tekst):
        """PRINT oud;tekst,: INPUT x  (op regel 22 voor de extra info)."""
        t = self.t
        t.p(wnum(oud) + tekst)
        self.komma()
        return self.getal(oud)

    # extra info klanten - 1
    def toon_extra1(self):
        t = self.t
        self.wis_vanaf(2)
        t.at(2, 3).p("LLst ONDERH.DAT")
        t.at(2, 25).p("TOESTELCD'S")
        t.at(2, 61).p("CDAUDA()")
        t.at(2, 71).p("CDONDA()")
        for i in range(1, 9):
            r = 2 + i
            t.at(r, 0).p(f"T{i}")
            t.at(r, 3).p(f"{i}=S0({i},1){wnum(self.S0[i][1])}")
            t.at(r, 20).p(f"{i + 8:2d}=S0({i},2){wnum(self.S0[i][2])}")
            if i <= 2:
                t.at(r, 40).p(f"{16 + i}=S01({i}){wnum(self.S01[i])}")
            t.at(r, 60).p(f"T{i}")
            t.at(r, 64).p(f"{67 + i}={wnum(self.cdauda[i])}")
            t.at(r, 71).p(f"{75 + i}={wnum(self.cdonda[i])}")
        t.at(11, 5).p("SERIE NR N02$()")
        t.at(11, 25).p("TYPE NR N012$()")
        t.at(11, 45).p("BJ()")
        t.at(11, 55).p("VM()")
        t.at(11, 64).p("CDBR()")
        t.at(11, 71).p("CDON()")
        for i in range(1, 9):
            r = 11 + i
            t.at(r, 0).p(f"T{i}")
            t.at(r, 3).p(f"{18 + i}=" + _s(self.n02[i][:15], 15))
            t.at(r, 23).p(f"{26 + i}=" + self.n012[i])
            t.at(r, 43).p(f"{34 + i}={wnum(self.bj[i])}")
            t.at(r, 53).p(f"{42 + i}={wnum(self.vm[i])}")
            t.at(r, 64).p(f"{50 + i}={wnum(self.cdbr[i])}")
            t.at(r, 71).p(f"{58 + i}={wnum(self.cdon[i])}")
        t.at(21, 0).p("67=EM0$    " + self.em0)

    def wijzig_extra1(self, w):
        """4300-4540."""
        t = self.t
        t.at(22, 0, 80)
        w = int(w)
        if w <= 8:
            self.S0[w][1] = self.vraag_nieuw(self.S0[w][1], f"   NIEUWE S0({wnum(w)},1)")
        elif w <= 16:
            self.S0[w - 8][2] = self.vraag_nieuw(self.S0[w - 8][2], f"   NIEUWE S0({wnum(w - 8)},2)")
        elif w <= 18:
            self.S01[w - 16] = self.vraag_nieuw(self.S01[w - 16], f"   NIEUWE S01({wnum(w - 16)})")
            if w - 16 == 2 and int(self.S01[2] / 10 ** 8) == 1 and self.em0.rstrip(" ") == ".":
                t.p(" NIEUWE EM0$")
                self.komma()
                self.em0 = self.linput(self.em0, 39)
        elif w <= 26:
            i = w - 18
            t.p(_s(self.n02[i][:15], 15) + f"   NIEUWE N02$({wnum(i)})")
            self.komma()
            nieuw = self.linput(_s(self.n02[i][:15], 15), 15)
            self.n02[i] = _b(nieuw, 15) + self.n02[i][15:17]
        elif w <= 34:
            i = w - 26
            t.p(self.n012[i] + f"   NIEUWE N012$({wnum(i)})")
            self.komma()
            self.n012[i] = self.linput(self.n012[i], 15)
        elif w <= 42:
            self.bj[w - 34] = self.vraag_nieuw(self.bj[w - 34], f"   NIEUW BJ({wnum(w - 34)})")
        elif w <= 50:
            self.vm[w - 42] = self.vraag_nieuw(self.vm[w - 42], f"   NIEUW VM({wnum(w - 42)})")
        elif w <= 58:
            self.cdbr[w - 50] = self.vraag_nieuw(self.cdbr[w - 50], f"   NIEUW CDBR({wnum(w - 50)})")
        elif w <= 66:
            self.cdon[w - 58] = self.vraag_nieuw(self.cdon[w - 58], f"   NIEUW CDON({wnum(w - 58)})")
        elif w <= 67:
            t.p(" NIEUWE EM0$")
            self.komma()
            self.em0 = self.linput(self.em0, 39)
        elif w <= 75:
            self.cdauda[w - 67] = self.vraag_nieuw(self.cdauda[w - 67], f" NIEUWE CDAUDA({wnum(w - 67)})")
        elif w <= 83:
            self.cdonda[w - 75] = self.vraag_nieuw(self.cdonda[w - 75], f" NIEUWE CDONDA({wnum(w - 65)})")

    # extra info klanten - 2
    def toon_extra2(self):
        t = self.t
        self.wis_vanaf(2)
        t.at(2, 3).p("VOR.ONDH. ATT.JR")
        t.at(2, 21).p("HUID.ONDH ATT.JR")
        t.at(2, 40).p("AUDIT ATT.JR")
        t.at(2, 60).p("VOLG FACT.JR")
        for i in range(1, 9):
            r = 2 + i
            s3, s4 = self.S011[i][3], self.S011[i][4]
            t.at(r, 0).p(f"T{i}")
            t.at(r, 3).p(f"{i}=S011({i},3)" + wnum(_jaar(s3 // 100)))
            t.at(r, 20).p(f"{i + 8:2d}=S011({7 if i == 8 else i},3)" + wnum(_jaar(s3 % 100)))
            t.at(r, 40).p(f"{i + 16}=S011({i},4)" + wnum(s4 % 100 + 2000 if s4 % 100 != 0 else s4))
            t.at(r, 60).p(f"{i + 24}=S0111({i}) " + wnum(self.S0111[i]))

    def jaar_vraag(self, oud_jaar, tekst):
        """4590-4660: (ok, jaar)."""
        t = self.t
        s = oud_jaar
        while True:
            t.at(22, 0, 80)
            v = self.vraag_nieuw(s, tekst)
            if (v < 2000 or v > 2099) and v != 0:
                s = v
                continue
            return v

    def wijzig_extra2(self, w):
        w = int(w)
        if w <= 8:
            s3 = self.S011[w][3]
            v = self.jaar_vraag(_jaar(s3 // 100), f"   NIEUWE S011({wnum(w)},3)")
            if v != s3 // 100:
                self.S011[w][3] = int(v) % 100 * 100 + s3 % 100
        elif w <= 16:
            i = w - 8
            s3 = self.S011[i][3]
            v = self.jaar_vraag(_jaar(s3 % 100), f"   NIEUWE S011({wnum(i)},3)")
            if v != s3 % 100:
                self.S011[i][3] = s3 // 100 * 100 + int(v) % 100
        elif w <= 24:
            i = w - 16
            s4 = self.S011[i][4]
            v = self.jaar_vraag(_jaar(s4 % 100), f"   NIEUWE S011({wnum(i)},4)")
            if v != s4 % 100:
                self.S011[i][4] = s4 // 100 * 100 + int(v) % 100
        elif w <= 32:
            i = w - 24
            self.S0111[i] = self.jaar_vraag(self.S0111[i], f"   NIEUWE S0111({wnum(i)})")

    # extra info klanten - 3
    def toon_extra3(self):
        t = self.t
        self.wis_vanaf(2)
        t.at(2, 0).p("1 = STRAAT ADRES OPSTELLING - N014$(1): ")
        t.at(2, 45).p(self.n014[1])
        t.at(3, 0).p("2 = GEMEENTE ADRES OPSTELLING - N014$(2): ")
        t.at(3, 45).p(self.n014[2])
        t.at(4, 0).p("3 = ADRES SLEUTEL - N014$(3):")
        t.at(4, 45).p(self.n014[3])
        t.at(6, 3).p("JAAR VOLGENDE FACTUUR NIEUWE TOESTELLEN DEPAGAS")
        for i in range(1, 9):
            t.at(6 + i, 3).p(f"T{wnum(i)} - {wnum(3 + i)} = S0111({wnum(i)}): {wnum(self.S0111[i])}")
        t.at(17, 3).p(" 12 = CD NIET THUIS - S0111(10) :" + wnum(self.S0111[10]))

    def wijzig_extra3(self, w):
        t = self.t
        w = int(w)
        t.at(22, 0, 80)
        if w <= 3:
            self.n014[w] = self.linput(self.n014[w], 30)
        elif w <= 11:
            while True:
                v = self.vraag_nieuw(self.S0111[w - 3], f"   NIEUWE S0111({wnum(w - 3)}) - (JJJJ)")
                # 4730: IF S111<2000 OR S011>2099 THEN 4720 (S011 = de vorige jaarwaarde, zoals de bron)
                if v != 0 and (v < 2000 or self.s011_jr > 2099):
                    continue
                self.S0111[w - 3] = v
                break
        elif w <= 12:
            while True:
                v = self.vraag_nieuw(self.S0111[10], "   NIEUWE S0111(10) - XX")
                if v != 0 and not (0 <= v % 10 <= 5 and 0 <= v // 10 <= 5):
                    continue
                self.S0111[10] = v
                break

    # extra info leveranciers
    def toon_lev(self):
        t = self.t
        self.wis_vanaf(3)
        s = self.S10
        for a in range(3):
            t.p(f"{a + 1}=S10({a + 1}){wnum(s[a + 1])}")
            self.tab(20)
            t.p(f"{a + 4}=S10({a + 4}){wnum(s[a + 4])}")
            self.tab(40)
            t.pl(f"{a + 7}=S10({a + 7}){wnum(s[a + 7])}")
        self.nl()
        for a in range(3):
            t.pl(f"{10 + a}=N10$({a + 1})  " + self.n10[a + 1])
        self.nl()
        for a in range(3):
            t.pl(f"{13 + a}=EM10$({a + 1})  " + self.em10[a + 1])

    def wijzig_lev(self, w):
        t = self.t
        w = int(w)
        if w <= 9:
            self.S10[w] = self.vraag_nieuw(self.S10[w], f"   NIEUWE S10({wnum(w)})")
        elif w <= 12:
            t.p(self.n10[w - 9] + f"   NIEUWE N10$({wnum(w - 9)})")
            self.komma()
            self.n10[w - 9] = self.linput(self.n10[w - 9], 24)
        elif w <= 15:
            t.pl(self.em10[w - 12] + f"   NIEUWE EM10$({wnum(w - 12)})")
            self.em10[w - 12] = self.linput(self.em10[w - 12], 39)

    # ------------------------------------------------------------------ 2/5 = uitgaande factuur / onkostennota
    def fact_onk(self):
        t = self.t
        v = self.v
        naam = "UITG FACT" if v == 2 else "ONK NOTA"
        while True:  # 1380
            t.cls()
            n = t.getal(wnum(0) + naam + " (0=EINDE): ? ", 8, leeg=0)
            while not isinstance(n, (int, float)):
                n = t.getal(None, 8, leeg=0)
            self.nl()
            if n <= 0:
                return
            if n > 99999:
                continue
            if v == 5 and n >= 9500:
                continue
            n = int(n)
            if v == 2:
                self.L2, self.L6 = n // 4 + 10000, n % 4 + 1
                w, _ = open_platter("D23").waarden(self.L2)
                self.fu = [bytes(x) for x in w[:4]]
                r = self.fu[self.L6 - 1]
                self.FU1 = [None] + unpack(r[:30], 6)[:10]
                self.FU2 = [None] + unpack(r[30:60], 9, True)[:6]
                self.e3 = self.FU1[9] % 10
                idx = (1, 2, 3, 4, 6)
                if self.e3 == 1:
                    for u in idx:
                        self.FU2[u] = self.FU2[u] / 100
            else:
                self.L2, self.L6 = n // 5 + 23000, n % 5 + 1
                w, _ = open_platter("D18").waarden(self.L2)
                self.es = [bytes(x) for x in w[:5]]
                self.E = [None] + unpack(self.es[self.L6 - 1], 7, True)[:12]
                self.e3 = self.E[9] % 10
                idx = (4, 6, 10, 11)
                if self.e3 == 1:
                    for u in idx:
                        self.E[u] = self.E[u] / 100
            self.e_s = " EURO" if self.e3 == 1 else " BEF"
            if v == 2:
                if self.FU1[1] != n and self.FU1[1] != 0:
                    self.stop("FOUT IN LEZEN SECTORNR")
                while True:  # 1510
                    self.nl()
                    f1, f2 = self.FU1, self.FU2
                    t.p(f"1:FU1(1)={wnum(f1[1])}")
                    self.tab(18)
                    t.p(f"2:FU1(2)={wnum(f1[2])}")
                    self.tab(36)
                    t.p(f"3:FU1(3)={wnum(f1[3])}")
                    self.tab(54)
                    t.pl(f"4:FU1(4)={wnum(f1[4])}")
                    t.p(f"5:FU1(5)={wnum(f1[5])}")
                    self.tab(18)
                    t.p(f"6:FU1(6)={wnum(f1[6])}")
                    self.tab(36)
                    t.p(f"7:FU1(7)={wnum(f1[7])}")
                    self.tab(54)
                    t.pl(f"8:FU1(8)={wnum(f1[8])}")
                    t.p(f"9:FU1(9)={wnum(f1[9])}")
                    self.tab(18)
                    t.pl(f"10:FU1(10)={wnum(f1[10])}")
                    self.nl()
                    t.p(f"11:FU2(1)={wnum(f2[1])}")
                    self.tab(18)
                    t.p(f"12:FU2(2)={wnum(f2[2])}")
                    self.tab(36)
                    t.p(f"13:FU2(3)={wnum(f2[3])}")
                    self.tab(54)
                    t.pl(f"14:FU2(4)={wnum(f2[4])}")
                    t.p(f"15:FU2(5)={wnum(f2[5])}")
                    self.tab(18)
                    t.pl(f"16:FU2(6)={wnum(f2[6])}")
                    self.nl(2)
                    t.pl("ALLE BEDRAGEN IN " + self.e_s)
                    self.nl()
                    while True:
                        h = self.getal(0, wnum(0) + "HOEVEELSTE FU DIENT GEWIJZIGD(0=EINDE): ")
                        if h <= 16:
                            break
                    if h == 0:
                        break
                    h = int(h)
                    if h > 10:
                        f2[h - 10] = self.vraag_nieuw(f2[h - 10], "   VERBETERD GETAL")
                    else:
                        f1[h] = self.vraag_nieuw(f1[h], "   VERBETERD GETAL")
                if self.e3 == 1:
                    for u in idx:
                        self.FU2[u] = round(self.FU2[u] * 100)
                r = pack([round(x) for x in self.FU1[1:11]], 6) + pack([round(x) for x in self.FU2[1:7]], 9, True)
                self.fu[self.L6 - 1] = r
                schrijf_da("D23", self.L2, self.fu, f"VERBET UITG FACT {n}")
            else:
                if self.E[1] != n:
                    self.stop("FOUT IN LEZEN SECTORNR")
                while True:  # 1640
                    self.nl()
                    e = self.E
                    for a in (1, 5, 9):
                        for j in range(a, a + 4):
                            t.p(f"F{j}={wnum(e[j])}")
                            if j < a + 3:
                                self.komma()
                        self.nl()
                    self.nl(2)
                    h = None
                    while True:
                        t.pl("ALLE BEDRAGEN IN " + self.e_s)
                        self.nl()
                        h = self.getal(0, wnum(0) + "HOEVEELSTE F DIENT GEWIJZIGD(0=EINDE): ")
                        if h <= 12:
                            break
                    if h == 0:
                        break
                    h = int(h)
                    e[h] = self.vraag_nieuw(e[h], "   VERBETERD GETAL")
                if self.e3 == 1:
                    for u in idx:
                        self.E[u] = round(self.E[u] * 100)
                self.es[self.L6 - 1] = pack([round(x) for x in self.E[1:13]], 7, True)
                schrijf_da("D18", self.L2, self.es, f"VERBET ONK NOTA {n}")

    # ------------------------------------------------------------------ 4 = inkomende factuur
    def ink(self):
        t = self.t
        while True:  # 1790
            t.cls()
            n = t.getal(wnum(0) + "INK FACTNR(0=EINDE): ? ", 8, leeg=0)
            while not isinstance(n, (int, float)):
                n = t.getal(None, 8, leeg=0)
            self.nl()
            if n <= 0:
                return
            if n > 99999:
                continue
            n = int(n)
            L2, L6 = n // 2 + 10000, n % 2 + 1
            w, _ = open_platter("D22").waarden(L2)
            fi = [bytes(x) for x in w[:2]]
            r = fi[L6 - 1]
            fi1 = [None] + unpack(r[:42], 6)[:14]
            fi2 = [None] + unpack(r[42:112], 9, True)[:14]
            self.e3 = fi1[8] % 10
            if self.e3 == 1:
                for u in range(1, 11):
                    fi2[u] = fi2[u] / 100
            self.e_s = " EURO" if self.e3 == 1 else " BEF"
            while True:  # 1830
                t.cls()
                t.p("GEG INK. FACT : " + wnum(n))
                t.at(2, 0)
                for i in range(1, 15):
                    t.p(f"{wnum(i)} = FI1({wnum(i)}) :{wnum(fi1[i])}")
                    self.tab(35)
                    t.pl(f"{wnum(i + 14)} = FI2({wnum(i)}) :{wnum(fi2[i])}")
                self.nl(2)
                t.pl("ALLE BEDRAGEN IN " + self.e_s)
                self.nl()
                while True:
                    w = self.getal(0, wnum(0) + "WELKE FI WIJZIGEN (0=EINDE) : ")
                    if w <= 28:
                        break
                if w == 0:
                    break
                w = int(w)
                if w > 14:
                    fi2[w - 14] = self.vraag_nieuw(fi2[w - 14], "   VERBETERD GETAL")
                else:
                    fi1[w] = self.vraag_nieuw(fi1[w], "   VERBETERD GETAL")
            if self.e3 == 1:
                for u in range(1, 11):
                    fi2[u] = round(fi2[u] * 100)
            fi[L6 - 1] = pack([round(x) for x in fi1[1:15]], 6) + pack([round(x) for x in fi2[1:15]], 9, True)
            schrijf_da("D22", L2, fi, f"VERBET INK FACT {n}")

    # ------------------------------------------------------------------ 6 = lijn financieel dagboek
    def fin_lijn(self):
        t = self.t
        while True:  # 4900
            t.cls()
            ln = t.getal(wnum(0) + "WELK LIJNNR FIN DAGB TE WIJZ(0=EINDE): ? ", 10, leeg=0)
            while not isinstance(ln, (int, float)):
                ln = t.getal(None, 10, leeg=0)
            self.nl()
            if ln == 0:
                return
            ln = int(ln)
            L2, L6 = ln % 1000 // 10 + self.b4, ln % 10 + 1
            w, _ = open_platter("D18").waarden(L2)
            f1 = [bytes(x) for x in w[:10]]
            d = [None] + unpack(f1[L6 - 1], 7, True)[:6]
            self.e3 = d[6]
            if self.e3 == 1:
                d[5] = d[5] / 100
            self.e_s = " EURO" if self.e3 == 1 else " BEF"
            while True:  # 4970
                self.nl()
                t.p(f"1=LIJNNR:{wnum(d[1])}")
                self.tab(20)
                t.p(f"2=DOK NR:{wnum(d[2])}")
                self.tab(40)
                t.pl(f"3=DATUM :{wnum(d[3])}")
                t.p(f"4=CODE  :{wnum(d[4])}")
                self.tab(20)
                t.p(f"5=BEDR  :{wnum(d[5])}")
                self.tab(40)
                t.pl(f"6=MUNTCD:{wnum(d[6])}")
                self.nl()
                t.pl("ALLE BEDRAGEN IN " + self.e_s)
                self.nl()
                while True:
                    w = self.getal(0, wnum(0) + "WELK GETAL TE WIJZ(0=END)")
                    if w <= 6:
                        break
                if w == 0:
                    break
                w = int(w)
                d[w] = self.vraag_nieuw(d[w], "   NIEUW GETAL")
            if self.e3 == 1:
                d[5] = round(d[5] * 100)
            f1[L6 - 1] = pack([round(x) for x in d[1:7]], 7, True)
            schrijf_da("D18", L2, f1, f"VERBET FIN LIJN {ln}")

    # ------------------------------------------------------------------ 7 = financieel boek
    def finboek(self):
        t = self.t
        p = open_platter("D18")
        begin = p.catalogus()[self.b_naam][0]
        w, _ = p.waarden(begin)
        rec = list(w)
        b = [None] + [_g(float(x)) for x in rec[:40]]
        if int(b[1]) % 100 != self.d1 % 100:
            self.stop("Fout in jaartal fin. dagboek")
        while True:  # 5230
            t.cls()
            for i in range(1, 21):
                t.p(wnum(i))
                self.tab(4)
                t.p(B_S[i - 1])
                self.tab(23)
                t.p(pu("-#############", b[i]) if i < 6 else pu("+##,###,###.##", b[i]))
                self.tab(40)
                t.p(wnum(i + 20))
                self.tab(44)
                t.p(B_S[i + 19])
                self.tab(63)
                if 35 < i + 20 < 40:
                    t.pl(pu("-#############", b[i + 20]))
                else:
                    t.pl(pu("+##,###,###.##", b[i + 20]))
            self.nl()
            t.pl("ALLE BEDRAGEN IN " + self.e_s)
            self.nl()
            w = self.getal(0, wnum(0) + "WELK GETAL TE WIJZIGEN(0=EINDE): ")
            if w == 0:
                break
            w = int(w)
            if not 1 <= w <= 40:
                continue
            t.p(B_S[w - 1] + " = ")
            if (w == 40 or w > 5) and w < 36:
                t.p(pu("-##,###,###.##", b[w]))
            else:
                t.p(wnum(b[w]))
            t.p("      NIEUW GETAL")
            b[w] = self.getal(b[w])
        b[39] = 0
        for i in range(40):
            rec[i] = float(b[i + 1])
        schrijf_da("D18", begin, rec, f"VERBET {self.b_naam}")
        vergeet_cache()

    # ------------------------------------------------------------------ 8 = factuurboek
    def dagboek(self):
        t = self.t
        while True:  # 5600
            m = t.invoer("UFAKA... (UITG) IFAKA... (INK) : ", 8)
            self.nl()
            if m[:2] not in ("UF", "IF"):
                return
            dev = "D23" if m[:2] == "UF" else "D22"
            p = open_platter(dev)
            try:
                begin = p.catalogus()[m.rstrip(" ")][0]
                w, _ = p.waarden(begin)
            except (KeyError, ValueError):
                continue
            break
        rec = list(w)
        u = [None] + [_g(float(x)) for x in rec[:28]]
        u += [0] * (29 - len(u))
        labels = B1_S if m[:2] == "UF" else B2_S
        t.cls()
        t.pl(("UITGAAND FACTUURBOEK : " if m[:2] == "UF" else "INKOMEND FACTUURBOEK : ") + m)
        for i in range(1, 29):
            t.p(wnum(i))
            self.tab(5)
            t.p(labels[i - 1])
            self.tab(40)
            t.p(wnum(u[i]))
            self.tab(55)
            u[i] = self.getal(u[i])
        for i in range(min(28, len(rec))):
            rec[i] = float(u[i + 1])
        schrijf_da(dev, begin, rec, f"VERBET {m.rstrip()}")
        vergeet_cache()

    # ------------------------------------------------------------------ 9 = aankoopbestand
    def aankoop(self):
        t = self.t
        while True:  # 6120
            m1 = t.invoer("AANKOP## : ", 8)
            self.nl()
            if m1[:6] != "AANKOP":
                continue
            p = open_platter("D22")
            try:
                begin = p.catalogus()[m1.rstrip(" ")][0]
                w, _ = p.waarden(begin)
            except (KeyError, ValueError):
                continue
            break
        rec = list(w)
        a = [None] + [_g(float(x)) for x in rec[:49]]
        a += [0] * (50 - len(a))
        self.e3 = a[3]
        self.e_s = " EURO" if self.e3 == 1 else " BEF"
        t.cls()
        t.p("AANKOOPFILE :" + m1)
        self.komma()
        t.pl("ALLE BEDRAGEN IN " + self.e_s)
        self.nl()
        for i in range(1, 50):
            t.p(wnum(i))
            self.tab(5)
            t.p(B3_S[i - 1])
            self.tab(45)
            t.p(wnum(a[i]))
            self.tab(55)
            a[i] = self.getal(a[i])
        for i in range(min(49, len(rec))):
            rec[i] = float(a[i + 1])
        schrijf_da("D22", begin, rec, f"VERBET {m1.rstrip()}")
        vergeet_cache()


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    try:
        Verbet(t, d1).run()
    finally:
        vergeet_cache()
