"""
AL 21 - JAARRESULTATEN BTW AANGIFTEN (JRREST, D52, "JAARRESULTATEN FA DHOLLANDER - ALAIN - 'JRREST' - NR.21").

Zoals global5: job 1 = overzicht van de uitgaande factuurboeken UFAKAmj (D23) van januari tot de maand van de
gevraagde datum (per maand FAKT / KAS / KN per btw-tarief), job 2 = de inkomende factuurboeken IFAKAmj (D22)
(goederen, kosten, investeringen, ...). Per job het gevraagde aantal exemplaren; alles komt in één printbestand
dat bij het einde afgeleverd wordt (zoals de file printer van de Wang).
"""
from ..gemeen import druk_return, kies_uitvoer, lever_af, pu, pus, wnum
from ..prijzen import wround
from ..relaties import dc
from .uitreks5 import Druk

E0 = 40.3399
E1 = 1
E_S = "EURO"
MAANDEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
P1 = (" ### !####!+##,###,###.##!+##,###,###.##!+##,###,###.##!+##,###,###.##!+##,###,###.##!+##,###,###.##!"
      "+##,###,###.##!+##,###,###.##!")
P2 = " " * 115 + "!+##,###,###.##!+##,###,###.##!"
P3 = " ### !####! +##,###,###.##!"
P4 = " ### !###########! +##,###,###.##!"
L01 = "*" * 66


def datum_ok(d09):
    j, d, m = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m <= 12:
        return False
    md = list(MAANDEN)
    md[1] = 29 if j % 4 == 0 else 28
    return 0 < d <= md[m - 1]


def _munt(lst, idx, e):
    if e == E1:
        return lst
    for i in idx:
        lst[i] = wround(lst[i] / E0, 2) if e == 0 else wround(lst[i] * E0, 0)
    return lst


class Jrrest:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        b9 = dc("D11", "NBTWCD")
        self.b9s = [None] + [bytes(x).decode("latin-1") for x in b9[50:100]]
        self.w = Druk()

    def run(self):
        t = self.t
        d2 = self.d1
        while True:  # 970
            t.cls()
            t.at(0, 10).p("OVERZICHT UITGAANDE & INKOMENDE FACTUURBOEKEN - ALAIN")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return self.einde()
            while True:  # 1010
                t.at(10, 10).p("1 = UITGAANDE FACTUURBOEKEN")
                t.at(11, 10).p("2 = INKOMENDE FACTUURBOEKEN")
                t.at(13, 10).p("0 = EINDE")
                t.at(16, 10, 69)
                j0 = t.getal("WELKE JOB (ANDERE PRINTER=-1) : ", 3)
                if not isinstance(j0, (int, float)):
                    continue
                j0 = int(j0)
                if j0 == 0:
                    return self.einde()
                if j0 < 0:
                    break
                if j0 not in (1, 2):
                    continue
                while True:  # 1060
                    t.at(18, 10)
                    v = t.getal(wnum(d2) + " GEEF DATUM (DDMMJJ) : ", 7, leeg=d2)
                    if not isinstance(v, (int, float)):
                        continue
                    d2 = int(v)
                    if d2 == 0 or datum_ok(d2):
                        break
                if d2 == 0:
                    continue
                while True:  # 1110
                    t.at(20, 10, 69)
                    e9 = t.getal("AANTAL EXEMPLAREN (0=EINDE) :", 3)
                    if isinstance(e9, (int, float)):
                        break
                e9 = int(e9)
                if e9 == 0:
                    continue
                try:
                    for _ in range(e9):
                        (self.uitgaand if j0 == 1 else self.inkomend)(d2)
                except KeyError as e:
                    druk_return(t, f"BESTAND {e} BESTAAT NIET", 22, 0)

    def einde(self):
        if not self.w.leeg():
            lever_af(self.t, self.w.wang().rapport("jrrest", formulier=0, kopies=1, liggend=True), self.keuze)

    def kop(self, tekst, d2):
        w = self.w
        w.t(tekst).komma().t("DATUM:", wnum(d2)).komma().p("ALLE BEDRAGEN IN ", E_S)
        w.hx("\n")

    def uitgaand(self, d2):
        """UITGAANDE FACTUURBOEKEN (1150)."""
        w, j, m = self.w, d2 % 10, d2 // 100 % 100
        b9 = 1 if _jjjjmm(d2) >= 199601 else 2
        s = self.b9s
        o = (b9 - 1) * 10
        tt = [0.0] * 29
        self.kop("LISTING VAN UITGAANDE FACTUURBOEKEN DH. A", d2)
        w.p(pu(P1, "MND", ".", s[o + 1], s[o + 2], s[o + 3], s[o + 4], s[o + 5], s[o + 6], s[o + 8], "MAANDTOT"))
        t5 = 0.0
        for i in range(1, m + 1):
            m1 = i * 10 + j
            u = [None] + [float(x) for x in dc("D23", f"UFAKA{m1:03d}")[:28]]
            u1 = _munt(list(u), range(1, 25), u[25])
            t1 = sum(u1[k] for k in range(2, 9))
            t2 = sum(u1[k] for k in range(21, 25))
            t3 = sum(u1[k] for k in range(12, 19))
            t4 = t1 + t2 + t3
            t5 += t4
            w.p(pu(P1, m1, "FAKT", *[u1[k] for k in range(2, 9)], t1))
            w.p(pu(P1, m1, "KAS", u1[21], u1[22], u1[23], u1[24], 0, 0, 0, t2))
            w.p(pu(P1, m1, "KN", *[u1[k] for k in range(12, 19)], t3))
            w.p(pu(P2, t4, t5))
            for k in range(1, 29):
                tt[k] += u1[k]
        T = tt
        w.p(pus(P1, "TOT", "FAKT", *[T[k] for k in range(2, 9)]))
        w.p(pus(P1, "TOT", "KAS", T[21], T[22], T[23], T[24], 0, 0, 0))
        w.p(pus(P1, "TOT", "KN", *[T[k] for k in range(12, 19)]))
        w.p(L01 + L01)
        w.p(pus(P1, "TOT", "ONTV", T[2] + T[21], T[3] + T[22], T[4] + T[23], T[5] + T[24], T[6], T[7], T[8]))
        w.p(L01 + L01)
        ontv = sum(T[k] for k in range(2, 9)) + sum(T[k] for k in range(21, 25))
        kn = sum(T[k] for k in range(12, 19))
        w.t(pu(P3, "TOT", "ONTV", ontv))
        w.t(pu(P3, "TOT", "KN: ", kn))
        w.p(pu(P3, "NET", "ONTV", ontv + kn))
        w.hx("\x0c")

    def inkomend(self, d2):
        """INKOMENDE FACTUURBOEKEN (1530)."""
        w, j, m = self.w, d2 % 10, d2 // 100 % 100
        tt = [0.0] * 29
        self.kop("LISTING VAN INKOMENDE FACTUURBOEKEN DH. A", d2)
        w.p(pu(P1, "MND", ".", "GOED.", "KOST.", "INVEST.", "N AFTR G", "INTRA VERW", "0% KB", ".", "MAANDTOT"))
        t5 = 0.0
        for i in range(1, m + 1):
            m1 = i * 10 + j
            ii = [None] + [float(x) for x in dc("D22", f"IFAKA{m1:03d}")[:28]]
            i1 = _munt(list(ii), range(5, 29), int(abs(ii[4]) // 10 ** 4))
            t1 = i1[6] + i1[7]
            t2 = i1[18] + i1[19]
            t4 = t1 + t2
            t5 += t4
            w.p(pu(P1, m1, "FAKT", *[i1[k] for k in range(6, 12)], 0, t1))
            w.p(pu(P1, m1, "KN", *[i1[k] for k in range(18, 24)], 0, t2))
            w.p(pu(P2, t4, t5))
            for k in range(1, 29):
                tt[k] += i1[k]
        T = tt
        w.p(pus(P1, "TOT", "FACT", *[T[k] for k in range(6, 12)], 0))
        w.p(pus(P1, "TOT", "KN", *[T[k] for k in range(18, 24)], 0))
        w.p(L01 + L01)
        w.p(pu(P4, "TOT", "GOED INK FACT :", T[6]))
        w.p(pu(P4, "TOT", "GOED INK KN :", T[18]))
        w.p(pu(P4, "TOT", "GOEDEREN :", T[6] + T[18]))
        w.hx("\x0c")


def _jjjjmm(d2):
    j = d2 % 100
    return ((2000 if j < 80 else 1900) + j) * 100 + d2 // 100 % 100


def start(t, d):
    Jrrest(t, int(d.datum.strftime("%d%m%y"))).run()
