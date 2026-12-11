r"""
AF 6 - UITPRINTEN INVESTERINGEN (INVESTLI, D52, "UITPRINTEN VAN INVESTERINGEN - ALAIN - D52 -NR6- INVESTLI-
17/12/84- MENU.AF").

Zoals global5 (E1=1: bedragen in euro):
  1 = investeringen tot en met vorig jaar (1 verkocht/buiten gebruik, 2 compleet afgeschreven en nog in gebruik,
      3 nog lopend, 4 alle); alle gekozen lijsten komen in één afdruk, die bij 0 (einde) wordt afgeleverd.
  2 = investeringen lopend jaar.
Per lijst: de investeringen 16000 .. A(29)-1 (D19 sector + 18000), totalen en overzicht per code.
Bij lijst 1/3 en bij lopend jaar worden de afschrijvingen per aard bijgeboekt in de onkostenrekeningen
21140-21145 (D19 sector + 10000, bij lopend jaar + 8): S(1) = bedrag in afschrijving, S(2) = tot afgeschreven,
S(4) = afschrijving lopend jaar. Alles in de werkkopie (overlay); de afdruk gaat naar de PDF (afdruk.ALLES_PDF).
automatisch() = de automatische print-out (QJ<>0) van de jaarafsluiting.
"""
from .. import config
from ..gemeen import Rapport, WangUit, kies_uitvoer, lever_af, pu, tab, wnum
from ..platters import open_platter, schrijf_da
from ..relaties import dc, vergeet_cache
from ..wangbestand import pack, unpack
from .uitreks5 import Druk

C9S = ["Gebouwen", "Machines", "Meubilair", "Informatica", "Bureelmat.", "Auto's", " "]
C9 = [21140, 21141, 21142, 21143, 21144, 21145, 0]
L01 = "*" * 66
L02 = "-" * 66
P_ = "###,###.##"
P2 = (" #####!######!######!####################!###,###.##!###,###.##!###,###.##!###!##!###,###.##!##!###,###.##"
      "!######!##################")
P3 = " ############                            !###,###.##!###,###.##!###,###.##!      !###,###.##!  !###,###.##!"
KOPPEN = {1: "INVESTERINGEN DIE VERKOCHT OF BUITEN GEBRUIK GESTELD ZIJN (BEDRAGEN IN EURO)",
          2: "INVESTERINGEN DIE COMPLEET AFGESCHREVEN ZIJN EN NOG IN GEBRUIK (BEDRAGEN IN EURO)",
          3: "NOG LOPENDE INVESTERINGEN (BEDRAGEN IN EURO)",
          4: "ALLE INVESTERINGEN TOT EN MET VORIG JAAR (BEDRAGEN IN EURO)"}


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def _g(x):
    x = round(x, 9)
    return int(x) if float(x).is_integer() else x


def conversie(f2):
    if f2 % 100 < 80:
        return f2 // 100 * 10 ** 4 + 2000 + f2 % 100
    return f2 // 100 * 10 ** 4 + 1900 + f2 % 100


class Investli:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.t0 = int(config.station().get("terminal", 1))
        self.t9 = pack([self.t0], 2).decode("latin-1")
        try:
            term = dc("D91", "TERMINAL")
        except (KeyError, FileNotFoundError):
            term = dc("D11", "TERMINAL")
        self.t0s = [None] + [_s(x, 20) for x in term[:20]]
        self.d2 = conversie(d1)
        self.jr = f"{self.d2 % 10 ** 4:04d}"
        self.A = [None] + list(dc("D19", "KLIENTA")[:55])
        self.c0 = [None] + [float(x) for x in dc("D19", "INVESTCD")[:28]]
        self.w = Druk()

    # ------------------------------------------------------------------ menu (970)
    def run(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 20).p("UITPRINTEN VAN INVESTERINGEN - ALAIN - " + self.jr)
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return
            t.at(10, 10).box(6, 50)
            t.at(12, 15).p("1 = INVESTERINGEN TOT EN MET VORIG JAAR")
            t.at(13, 15).p("2 = INVESTERINGEN LOPEND JAAR")
            t.at(15, 15).p("0 = EINDE (-1=ANDERE PRINTER)")
            while True:
                t.at(19, 15)
                j9 = t.getal("WELKE JOB? ", 3, leeg=0)
                if isinstance(j9, (int, float)) and -1 <= j9 <= 2:
                    break
            if j9 == 0:
                return
            if j9 < 0:
                continue
            self.j9 = int(j9)
            if self.j9 == 1:
                self.vorig_jaar()
            else:
                self.j8 = 0
                self.lijst()
                self.afleveren("investeringen_lopend_jaar")

    def vorig_jaar(self):
        """1140-1280."""
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("OVERZICHT INVESTERINGEN TOT EN MET VORIG JAAR - ALAIN - " + self.jr)
            t.at(13, 5).p("1 = LIJST VERKOCHTE & BUITEN GEBRUIK GESTELDE INVESTERINGEN")
            t.at(14, 5).p("2 = LIJST COMPLEET AFGESCHREVEN INVESTERINGEN (NOG IN GEBRUIK)")
            t.at(15, 5).p("3 = LIJST NOG LOPENDE INVESTERINGEN")
            t.at(16, 5).p("4 = ALLE INVESTERINGEN TOT EN MET VORIG JAAR")
            t.at(18, 5).p("0 = EINDE")
            while True:
                t.at(20, 5)
                j8 = t.getal("WELKE JOB : ? ", 3, leeg=0)
                if isinstance(j8, (int, float)) and 0 <= j8 <= 4:
                    break
            if j8 == 0:
                self.afleveren("investeringen_tem_vorig_jaar")
                return
            self.j8 = int(j8)
            self.lijst()

    def afleveren(self, naam):
        """CLOSE PRINT DEVICE: de verzamelde afdruk naar de PDF."""
        if not self.w.tekst():
            return
        u = WangUit()
        u.stukken = [self.w.tekst()]
        rap = u.rapport(naam)
        self.w = Druk()
        lever_af(self.t, rap, self.keuze)

    # ------------------------------------------------------------------ OPHALEN & PRINTEN INFO (1390)
    def lijst(self):
        t, w, j9, j8 = self.t, self.w, self.j9, self.j8
        T, T1, T3 = [0] * 11, [0] * 11, [0] * 11
        s = s2 = 0
        tt1 = tt2 = tt3 = tt4 = tt5 = 0
        pag = 1
        p = open_platter("D19")
        vergeet_cache()
        self.A = [None] + list(dc("D19", "KLIENTA")[:55])
        for i in range(16000, int(self.A[29])):
            v, _ = p.waarden(i + 18000)
            k = float(v[0])
            n1, n2 = _s(v[1], 30), _s(v[2], 30)
            S = [None] + unpack(bytes(v[5]), 9, True)[:6]
            P = [None] + unpack(bytes(v[6]), 6)[:10]
            C = [None] + unpack(bytes(v[7]), 2)[:8]
            if k == 0:
                continue
            t.pl(wnum(k))
            e3 = C[7]
            if e3 == 1:
                S = [None] + [_g(x / 100) for x in S[1:]]
            S1 = list(S)
            if e3 != 1:
                S1 = [None] + [round(x / 40.3399 + 1e-9, 2) for x in S[1:]]
            if s != 1:
                s = 1
                w.t("\x0e", "INVESTERINGEN - ALAIN -     GEDAAN", " VOOR " if j9 == 1 else " IN ", self.jr,
                    " OP DATUM :", wnum(self.d1)).tab(52).p("PAG :", wnum(pag))
                w.p(L01 + L01)
                w.hx("\n")
                w.p("BEDRAGEN IN EURO" if j8 == 0 else KOPPEN[j8])
                w.hx("\n")
                w.p(pu(P2, "INV NR", "DAT IN", "FACTNR", "OMSCHRIJVING AANKOOP", "AANKOOP PR", "BEDR N AFS",
                       "BEDR AFSCH", "%A", "#A", "TOT AFGESCH", "CD", "AFSC LOP J", "DATOUT", "OMSCHRIJV. VERKOOP"))
                w.p(L02 + L02)
            p6 = conversie(int(P[6]))
            if j9 == 1 and p6 % 10 ** 4 >= self.d2 % 10 ** 4:
                continue
            if j9 == 2 and p6 % 10 ** 4 != self.d2 % 10 ** 4:
                continue
            c = 20 + int(C[1]) + 1 if C[4] == 8 else int(C[4]) + 10
            c0 = self.c0[c] if 0 < c < len(self.c0) else 0
            k1 = int(round(k % 1 * 10, 6))
            if P[8] != 0:
                S1[4] = 0
            else:
                if S1[6] == 0 or S1[5] >= S1[3]:
                    S1[4] = 0
                if S1[4] + S1[5] > S1[3]:
                    S1[4] = _g(S1[3] - S1[5])
                if not (j8 in (0, 4) or (j8 == 1 and S1[4] == 0 and n2.rstrip(" ") != ".")
                        or (j8 == 2 and S1[4] == 0 and P[8] == 0 and n2[0] == ".")
                        or (j8 == 3 and S1[4] != 0)):
                    continue
            w.p(pu(P2, int(k), P[6], P[5], n1[:20], S1[1], S1[2], S1[3], int(c0 * 100 + 1e-9), C[1], S1[5], k1,
                   S1[4], P[8], n2[:18]))
            s2 += 1
            if not (P[8] != 0 or n2[0] != ".") and not S1[5] >= S1[3]:
                T[k1] += S1[3]
                T1[k1] += S1[5]
                T3[k1] += S1[4]
                tt1 += S1[1]
                tt2 += S1[2]
                tt3 += S1[3]
                tt4 += S1[4]
                tt5 += S1[5]
            if s2 >= 48:
                w.p(L02 + L02)
                w.hx("\f")
                s = s2 = 0
                pag += 1
        # 2000 overdracht en afsluit
        w.p(L02 + L02)
        w.p(pu(P3, "TOTALEN : ", tt1, tt2, tt3, tt5, tt4))
        w.p(L02 + L02)
        if s2 > 35:
            w.hx("\f")
        w.t("\n", "\x0e", "OVERZICHT VAN DE INVESTERINGEN PER CODE", " VOOR " if j9 == 1 else " IN ").p(self.jr)
        w.hx("\n")
        for i1 in range(1, 8):
            w.tab(15 * (i1 - 1) + 10).t(" CD ", wnum(i1))
        w.p()
        for i1 in range(1, 8):
            w.tab(15 * (i1 - 1) + 12).t(C9S[i1 - 1].ljust(16)[:11])
        w.p()
        w.p(L02 + L02)
        reeksen = [("BEDR AFSC", T)] + ([] if j9 == 2 else [("TOT AFGES", T1)]) + [("AFSC LOP", T3)]
        for kop, arr in reeksen:
            w.t(kop)
            for i1 in range(1, 8):
                w.tab(15 * (i1 - 1) + 10).t(pu(P_, _g(arr[i1])))
            if kop == "AFSC LOP":
                w.p()
            w.hx("\n")
        w.p(L01 + L01)
        w.hx("\f")
        # 2420 bijboeken onkostenrekeningen
        if j9 == 2 or j8 == 3:
            self.bijboeken(T, T1, T3, 8 if j9 == 2 else 0)

    def bijboeken(self, T, T1, T3, plus):
        t = self.t
        p = open_platter("D19")
        for l2 in range(1, 7):
            sector = C9[l2 - 1] + 10000 + plus
            while True:
                v, _ = p.waarden(sector)
                rec = list(v)
                n3 = _s(rec[3], 30)
                z = n3[29]
                if z == "z":
                    break
                t8 = 0
                if z != "b":
                    try:
                        t8 = unpack(z.encode("latin-1"), 2)[0]
                    except (IndexError, ValueError):
                        z = "z"
                        break
                if t8 == self.t0:
                    z = None
                    break
                t.at(20, 0).p("INVESTERING :" + wnum(int(float(rec[0]))) + _s(rec[1], 30) + "  BEZET DR TERM " + wnum(t8))
                if 1 <= t8 <= 19:
                    t.p("(" + self.t0s[t8] + ")")
                t.at(21, 0, 79)
                t.invoer("DRUK RETURN : ? ", 10)
            if z is not None:
                rec[3] = _s(n3[:29] + self.t9, 30).encode("latin-1")
                schrijf_da("D19", sector, rec, f"INVESTLI {C9[l2 - 1]} bezet")
            S = unpack(bytes(rec[5]), 9, True)[:6]
            e4 = unpack(bytes(rec[8])[45:48], 2)[1]
            if e4 == 1:
                S = [_g(x / 100) for x in S]
            else:
                S = [round(x / 40.3399 + 1e-9, 2) for x in S]
            S[0], S[1], S[3] = T[l2], T1[l2], T3[l2]
            if e4 == 1:
                S = [round(x * 100) for x in S]
            else:
                S = [round(x * 40.3399) for x in S]
            rec[5] = _s(pack(S, 9, True), 30).encode("latin-1")
            rec[3] = _s(_s(rec[3], 30)[:29] + "z", 30).encode("latin-1")
            schrijf_da("D19", sector, rec, f"INVESTLI {C9[l2 - 1]}")
        vergeet_cache()


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    try:
        Investli(t, d1).run()
    finally:
        vergeet_cache()


def automatisch(t, d1, map_):
    """AUTOMATISCHE PRINTOUT & OPSLAAN BESTANDEN (2660, QJ<>0, vanuit PREAFSL): alle lijsten tot en met
    vorig jaar en de lijst lopend jaar (met het bijboeken van de onkostenrekeningen), zonder printout bewaard
    als "Investeringen tem vorig jaar.txt" en "Investeringen lopend jaar.txt" in map_ (I:/platters/JJJJ)."""
    import os
    x = Investli(t, d1)
    x.keuze = 4
    os.makedirs(map_, exist_ok=True)
    x.j9 = 1
    for j8 in range(1, 5):
        x.j8 = j8
        x.lijst()
    _bewaar(x.w, os.path.join(map_, "Investeringen tem vorig jaar.txt"))
    x.w = Druk()
    x.j9, x.j8 = 2, 0
    x.lijst()
    _bewaar(x.w, os.path.join(map_, "Investeringen lopend jaar.txt"))


def _bewaar(druk, pad):
    """STOCKEREN PRINTER.TXT: het printbestand zoals de file printer het schreef."""
    with open(pad, "wb") as f:
        f.write(druk.tekst().encode("latin-1", "replace"))
