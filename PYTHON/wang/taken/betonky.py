"""
BH 27 - INBRENGEN BETALINGEN ONKOSTEN EURO (BETONKY, D52, "- ALAIN - 'BETONKY' - D52 - NR. 27 -MENU.BH").

Zoals global5: per onkostennota (D18 sector 23000+INT(N/5), F$(MOD(N,5)+1) -> F(12) +#######) de betaling
ingeven (betaalcode 9 = kas, 2 = Fortis), met
  * de onkostenrekening (D19 sector F(7)+10000): saldo S(6) - bedrag, C(8)=1;
  * de nota: F(5) betaaldatum, F(9) betaalcode, F(6) saldo - bedrag;
  * een lijn in het financieel dagboek (FINBKA0 even jaar / FINBKA1 oneven, D18 sector 24900/25000 +
    INT(MOD(W(3),1000)/10)): X(1) lijnnr, X(2) notanr, X(3) datum, X(4) code, X(5) bedrag, X(6)=1 euro;
    W(3)+1.
Nota 0 = voorschot (enkel de lijn in het dagboek), een negatief notanr = annulatie van een betaling.
Na "E" de keuze van het volgende programma (LEVFICH / INFABETY) zoals in global5.
Alles in de werkkopie; het bezet zetten van het dagboek (W(39)) en van de onkostenrekening wordt niet
nagebootst.
"""
from ..gemeen import pu, fin_betaalcd, wnum
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc
from ..wangbestand import pack, unpack
from .uitreks5 import change, datum_ok

E0 = 40.3399
E1 = 1
D9 = 1
E_S = "EURO"
P_S = "E-#,###,###.##"
F_EURO = (4, 6, 10, 11)  # EURO KOMMA (3410): U9 = 4, 5->6, 7->10, 11


def _e2b(v):
    return wround(v * E0, 0)


def _b2e(v):
    return wround(v / E0, 2)


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


class Betonky:
    def __init__(self, t, d1):
        self.t, self.d1, self.d2 = t, d1, d1
        self.b_naam, self.b4 = ("FINBKA0", 24900) if d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
        self.w = [None] + [float(x) for x in dc("D18", self.b_naam)[:40]]
        self.h0 = self.h1 = self.h2 = 0
        self.c = 0
        self.f1 = [None] + [0] * 12

    # ------------------------------------------------------------------ schermen
    def maskers(self):
        t = self.t
        t.at(5, 48).p("CUMUL LOP. JR :")
        t.at(6, 48).p("CUMUL N.AFTR G:")
        t.at(7, 48).p("SALDO         :")
        t.at(9, 1).p("ONK NOTA : ")
        t.at(9, 25).p("ONKOST DAT.: ")
        t.at(9, 50).p("DOCUMENTNR: ")
        t.at(11, 1).p("BEDRAG AFTR.: ")
        t.at(11, 33).p("BTWCD   : ")
        t.at(11, 50).p("TOTAAL BEDRAG:")
        t.at(12, 1).p("BEDRAG N.AFT: ")
        t.at(15, 1).p("BETAAL-DATUM: ")
        t.at(15, 33).p("BETAALCD: ")
        t.at(15, 50).p("SALDO       : ")

    def codes(self):
        t = self.t
        t.at(17, 60).box(4, 19)
        t.at(17, 60).p(" 9 = KAS")
        t.at(18, 60).p(" 2 = FORTIS")
        t.at(20, 60).p(" 0 = EINDE")

    def wis_codes(self):
        t = self.t
        t.dozen = [b for b in t.dozen if b[:2] != (17, 60)]
        t.vuil = True
        t.at(17, 60, 19)
        t.at(18, 60, 19)
        t.at(20, 60, 19)

    # ------------------------------------------------------------------ bestanden
    def lees_nota(self, n):
        self.l2, self.l6 = n // 5 + 23000, n % 5
        velden, _ = open_platter("D18").waarden(self.l2)
        self.f_velden = list(velden)
        f = [None] + unpack(bytes(self.f_velden[self.l6]), 7, True)[:12]
        self.e4 = int(f[9]) % 10
        if self.e4 == 1:
            for u in F_EURO:
                f[u] = f[u] / 100
        f1 = list(f)
        if E1 != self.e4:
            for v in F_EURO:
                f1[v] = _e2b(f1[v]) if self.e4 == 1 else _b2e(f1[v])
        self.f, self.f1 = f, f1

    def lees_rekening(self):
        self.L = int(self.f[7]) + 10000
        w, _ = open_platter("D19").waarden(self.L)
        self.r = list(w)
        self.K = float(w[0])
        self.N = [None] + [_s(x, 30) for x in w[1:7]]
        self.s = [None] + unpack(bytes(w[5]), 9, True)[:6]
        self.cc = [None] + unpack(bytes(w[7]), 2)[:8]
        t2 = [None] + unpack(bytes(w[8])[45:48], 2)[:3]
        self.e3 = int(t2[2])
        if self.e3 == 1:
            for u in range(2, 7):
                self.s[u] = self.s[u] / 100
        s1 = list(self.s)
        if E1 != self.e3:
            for v in range(2, 7):
                s1[v] = _e2b(s1[v]) if self.e3 == 1 else _b2e(s1[v])
        self.s1 = s1

    def toon(self):
        t, f, f1, s1 = self.t, self.f, self.f1, self.s1
        self.maskers()
        t.at(4, 0).p(wnum(self.K))
        t.at(4, 15).p(self.N[1])
        t.at(5, 15).p(self.N[2])
        t.at(5, 63).p(pu(P_S, s1[4]))
        t.at(6, 15).p(self.N[3][:29])
        t.at(6, 63).p(pu(P_S, s1[5]))
        t.at(7, 15).p(self.N[4])
        t.at(7, 63).p(pu(P_S, s1[6]))
        t.at(9, 0).box(7, 79)
        t.at(9, 11).p(wnum(f[1]))
        t.at(9, 38).p(wnum(f[2]))
        t.at(9, 62).p(wnum(f[3]))
        t.at(11, 14).p(pu(P_S, f1[4]))
        t.at(11, 42).p(wnum(int(f[9] / 10 ** 4)))
        t.at(11, 64).p(pu(P_S, f1[11]))
        t.at(12, 14).p(pu(P_S, f1[10]))
        t.at(15, 14).p(wnum(f[5]))
        t.at(15, 42).p(fin_betaalcd(int(f[9] / 100) % 100))
        t.at(15, 63).p(pu(P_S, f1[6]))

    # ------------------------------------------------------------------ verloop
    def vraag_nr(self):
        """840-890: geeft (n, n00) of None voor E."""
        t = self.t
        t.cls()
        t.at(0, 0).p("INBRENGEN BETALINGEN ONK NOTA (KN NEGATIEF INBRENGEN) - ALAIN - Y2K")
        while True:
            t.at(2, 0).p("E")
            t.at(2, 10)
            s = t.invoer("ONK NOTA NR (VOORSCHOT=0/ANNULATIE BETALING<0/E=END) : ", 9).strip() or "E"
            if s == "ESC" or (s[:1] and ord(s[0]) > 57):
                return None
            try:
                n = int(float(s.replace(",", ".")))
            except ValueError:
                continue
            return (abs(n), 1) if n < 0 else (n, 0)

    def ja_nee(self, rij, tekst):
        t = self.t
        while True:
            t.at(rij, 0, 79)
            j = t.getal(tekst, 2, leeg=0)
            if isinstance(j, (int, float)):
                return j

    def run_nota(self, n, n00):
        """Een nota (910-2590). Geeft niets terug; terug naar 840."""
        t = self.t
        if n != 0:
            self.lees_nota(n)
            self.lees_rekening()
            self.toon()
            if n00:
                if self.f[5] == 0:
                    t.at(20, 0, 79)
                    t.invoer("ONKOSTENNOTA NOG NIET BETAALD - DRUK RETURN : ", 1)
                    return
            elif self.f[5] != 0:
                if self.f1[6] == 0:
                    t.at(20, 0, 79)
                    t.invoer("ONKOSTENNOTA VOLLEDIG BETAALD - DRUK RETURN : ", 1)
                    return
                t.at(20, 0, 79).p("ER IS REEDS EEN BETALING OP DEZE NOTA")
                j = self.ja_nee(21, "JUIST=0 / ONJUIST=1 : ")
                t.at(20, 0, 160)
                if j != 0:
                    return
        while True:  # 1580 ingeven betaling
            self.codes()
            while True:
                t.at(17, 0, 50).p(fin_betaalcd(self.c))
                t.at(17, 16)
                c = t.getal("BETAALCODE (0=REEDS GEB) : ", 2, leeg=self.c)
                if isinstance(c, (int, float)):
                    break
            self.c = c
            if c == 0:
                return
            if c not in (2, 9):
                continue
            self.wis_codes()
            while True:  # 1670
                d09 = self.datum()
                if d09 is None:
                    break
                self.d2 = d09
                while True:
                    b = self.bedrag()
                    if b == 0 or n == 0 or n00 == 0 or not self.annulatie_fout(b):
                        break
                if b == 0:
                    continue
                return self.boeken(n, n00, b)

    def datum(self):
        t = self.t
        while True:
            t.at(18, 0, 50).p(wnum(self.d2))
            t.at(18, 16)
            d09 = t.getal("BETAALDATUM (ddmmjj) :", 7, leeg=self.d2)
            if not isinstance(d09, (int, float)):
                continue
            if d09 == 0:
                return None
            if datum_ok(int(d09)):
                return int(d09)

    def bedrag(self):
        t = self.t
        b = self.f1[6]
        while True:
            t.at(19, 0, 79).p(wnum(b) + " " + E_S)
            t.at(19, 16)
            v = t.getal("BETAALD BEDRAG(ANNULATIE OMGEKEERD TEKEN): ", 14, leeg=b)
            if isinstance(v, (int, float)):
                return v

    def annulatie_fout(self, b):
        """1770 REM "vr annulatie betaling" : IF ABS(B)<>ABS(F1(11)) AND ABS(B)<>ABS(F1(11)-F1(6)) THEN 1720:
        IF SGN(B)=SGN(F1(11)) THEN 1720 (een REM loopt maar tot de dubbelpunt: de controle wordt uitgevoerd)."""
        f1 = self.f1
        if abs(b) != abs(f1[11]) and abs(b) != abs(round(f1[11] - f1[6], 10)):
            return True
        sgn = lambda v: (v > 0) - (v < 0)
        return sgn(b) == sgn(f1[11])

    def boeken(self, n, n00, b):
        t = self.t
        if n != 0:
            if n00 == 0 and b != self.f1[6]:
                t.at(20, 0, 79).p("BETAALD BEDRAG VERSCHILT VAN SALDO : " + wnum(round(b - self.f1[6], 10)) + " " + E_S)
                if self.ja_nee(21, "JUIST=0 / ONJUIST=1 : ") != 0:
                    return
            # betaling boeken bij de onkostenrekening (1920)
            t1 = b
            if E1 != self.e3:
                t1 = _b2e(t1) if self.e3 == 1 else _e2b(t1)
            s = list(self.s)
            s[6] = s[6] - t1
            if self.e3 == 1:
                for u in range(2, 7):
                    s[u] = s[u] * 100
            cc = list(self.cc)
            cc[8] = 1
            # betaling boeken bij de onkostennota (2010)
            if self.e4 != self.e3:
                t1 = b
                if E1 != self.e4:
                    t1 = _b2e(t1) if self.e4 == 1 else _e2b(t1)
            f = list(self.f)
            f[5] = self.d2
            f[9] = int(f[9] / 10 ** 4) * 10 ** 4 + self.c * 100 + f[9] % 10
            f[6] = f[6] - t1
            if self.e4 == 1:
                for u in F_EURO:
                    f[u] = f[u] * 100
            velden = list(self.f_velden)
            velden[self.l6] = pack(f[1:13], 7, True)
            schrijf_da("D18", self.l2, velden, f"BETONKY nota {n}")
            if self.h0 != self.l2:
                change(8, self.l2, "BETONKY")
                self.h0 = self.l2
            r = list(self.r)
            n3 = bytes(r[3])
            r[3] = n3[:29] + b"z" + n3[30:]
            r[5] = pack(s[1:7], 9, True)
            r[7] = pack(cc[1:9], 2)
            schrijf_da("D19", self.L, r, f"BETONKY onk {int(self.K)}")
            if self.h1 != self.L:
                change(9, self.L, "BETONKY")
                self.h1 = self.L
        self.dagboek(n, b)

    def dagboek(self, n, b):
        """Bijwerken financieel dagboek (2120-2590)."""
        w = self.w
        l7 = int(w[3]) % 1000 // 10 + self.b4
        l9 = int(w[3]) % 10
        velden, _ = open_platter("D18").waarden(l7)
        velden = list(velden)
        x = [None] + unpack(bytes(velden[l9]), 7, True)[:6]
        t1 = b
        if E1 != D9:
            t1 = _b2e(t1) if D9 == 1 else _e2b(t1)
        x[1], x[2], x[3], x[5], x[6] = w[3], n, self.d2, t1, D9
        c = self.c
        if c == 0:
            x[4] = 73
        elif n != 0:
            x[4] = {9: 46, 1: 47, 3: 48, 2: 49, 7: 50, 8: 74}.get(c, 73)
        else:
            x[4] = {9: 66, 1: 67, 3: 68, 2: 69, 7: 70}.get(c, 78)
        if D9 == 1:
            x[5] = x[5] * 100
        velden[l9] = pack(x[1:7], 7, True)
        schrijf_da("D18", l7, velden, f"BETONKY {self.b_naam} lijn {int(w[3])}")
        if self.h2 != l7:
            change(8, l7, "BETONKY")
            self.h2 = l7
        w[3] += 1
        schrijf_dc("D18", self.b_naam, [float(x) for x in w[1:41]], f"BETONKY {self.b_naam}")

    def run(self, d):
        t = self.t
        if not (int(self.w[1]) % 100 == self.d1 % 100 and self.w[5] > 0):
            t.at(20, 0, 80)
            t.invoer("fout in jaartal (STOP) DRUK RETURN : ", 1)
            return
        while True:
            nr = self.vraag_nr()
            if nr is None:
                break
            self.run_nota(*nr)
        # SELECTIE MENU (2970)
        t.cls()
        t.p("MENU ------------------0  MENU")
        t.at(1, 0).p("BOEKHOUDING -----------1  LEVFICHE/LEVSTAAT/")
        t.at(2, 0).p("                          ONKFICHE/FINBOEK")
        t.at(3, 0).p("INBR BET INK FAKT -----2  INFABETY")
        while True:
            t.at(4, 0).p(wnum(1))
            q = t.getal("PROGRAMMANR? ", 2, leeg=1)
            if isinstance(q, (int, float)):
                break
        if q in (1, 2):
            from ..gemeen import druk_return
            from ..menu import _taak
            naam = "LEVFICH" if q == 1 else "INFABETY"
            f = _taak(naam)
            if f is None:
                druk_return(t, f"{naam} IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
                return
            f(t, d)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Betonky(t, d1).run(d)
