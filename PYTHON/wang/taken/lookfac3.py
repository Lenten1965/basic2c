"""
AL 28 - LOOKFAC3 (D52, "OPVRAGEN STATISTIEK FACTUURLIJNEN - ALAIN", 07/07/94).

Job 1 "VOLGENS TYPENR": tot 6 typenummers (begin van de tekst van een factuurlijn, spaties weg,
naar hoofdletters). Per klant de keten uitgaande facturen vanaf P(1) (D23, volgende = FU1(6)); voor
elke factuur in de periode de cijferlijnen (D24) en hun tekstlijn (D25). Een lijn waarvan de tekst
met typenr I begint, telt bij CD I (bedrag + recupel uit de tekstlijn, aantal = INT(P2(3)/100)/100);
de rest (en lijnen zonder tekst) bij CD 7 "VERZ.REST". De korting van de factuur wordt a rato
verdeeld (2170). Lijst: per klant T1..T7 (aantallen) en CD1..CD7 (bedragen), TOT aantal, BEDRAG.
Alleen lezen. Eigenaardigheden van de bron zijn behouden (zie ANOMALIEN 109).
"""
from .. import afdruk
from ..gemeen import Rapport, druk_return, kies_printer, lever_af, pu, wnum
from ..platters import open_platter
from ..relaties import relatie, ufact, ufact_tekst
from ..wangbestand import unpack

E0 = 40.3399
ST01 = ST02 = 2000
# P9$(230)1, euro-versie (630)
P9_ = ("#####!####################!####!-#,###,###.##!####!-#,###,###.##!####!-#,###,###.##!####!-#,###,###.##!"
       "####!-#,###,###.##!####!-#,###,###.##!######!-##,###,###.##!######!-##,###,###.#!")
K_SPEC = [4584, 4797, 5157, 5315, 5751, 6163, 6186, 6703, 6921, 6995, 7020, 7283, 7749, 7895, 8599, 8708, 9003,
          10186, 11561, 11763, 12020, 12423, 12925, 15000]


def _jjjj(d):
    """DATUM CONVERSIE (3110): DDMMJJ -> DDMMJJJJ."""
    return d // 100 * 10 ** 4 + (2000 if d % 100 < 80 else 1900) + d % 100


def _sorteer(d8):
    """DDMMJJJJ -> JJJJMMDD."""
    return d8 % 10 ** 4 * 10 ** 4 + d8 // 10 ** 4 % 100 * 100 + d8 // 10 ** 6


def _zonder_spaties(s):
    """SPATIES WEGNEMEN (2550) op een veld van 16 tekens: geeft (tekst, L0)."""
    s = s[:16].rstrip()
    s = s.replace(" ", "")
    return s, max(len(s), 1)


def _hoofdletters(s):
    """OMZETTEN KL-> GR LETTERS (3880): alleen a-z."""
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def _cijfers(f1):
    """OPHALEN CIJFERGEG FACT (2840)."""
    w, _ = open_platter("D24").waarden(int(f1) // 14 + ST01)
    p0 = [None] + unpack(w[int(f1) % 14], 8)
    if p0[3] // 10 ** 7 == 1:
        p0[2], p0[3], p0[4] = -p0[2], p0[3] % 10 ** 7, -p0[4]
    return p0


class Lijst:
    def __init__(self, codes, d7, d8, naam):
        self.codes = codes                     # T2$(1..6), "." = leeg
        self.lengtes = [_zonder_spaties(c)[1] for c in codes]
        self.d7, self.d8 = d7, d8
        self.d4, self.d5 = _sorteer(d7), _sorteer(d8)
        self.r = Rapport(naam, liggend=True)
        self.s1 = False
        self.T2 = [0.0] * 8
        self.T3 = [0.0] * 8
        self.t3 = self.t5 = 0.0
        self.fouten = []

    def _code(self, tekst):
        """Controle op typenr (2000-2130): 1..6 of 7 (rest)."""
        t2, l0 = _zonder_spaties(tekst)
        t2 = t2[:15]
        if t2[:1] == "/":
            t2 = _hoofdletters(t2)
        for i2 in range(1, 7):
            c = self.codes[i2 - 1]
            if c != ".":
                l1 = self.lengtes[i2 - 1]
                if l0 >= l1 and c[:l1].ljust(l1) == t2[:l1].ljust(l1):
                    return i2
        return 7

    def klant(self, k):
        """Alle facturen van 1 klant (1600-2420)."""
        T = [0.0] * 8
        T1 = [0.0] * 8
        s0 = False
        f0 = k["P"][1]
        gezien = set()
        while f0 and f0 not in gezien:
            gezien.add(f0)
            f = ufact(f0)
            if f is None:
                break
            fu1, fu2 = f
            e3 = fu1[9]
            if e3 == 1:
                fu2 = [None] + [v / 100 if i in (1, 2, 3, 6) else v for i, v in enumerate(fu2[1:], 1)]
            f001 = fu1[1]
            d6 = _sorteer(_jjjj(fu1[2]))
            if d6 > self.d5:
                break
            if d6 >= self.d4 and fu1[10]:
                # TOTAALBEDRAG FACTUUR (3770): de omrekening BFR -> EURO springt in de bron naar een
                # verkeerde regel, dus E8 = FU2(1)+FU2(2)+FU2(3) zoals ze staan
                e8 = fu2[1] + fu2[2] + fu2[3]
                T4 = [0.0] * 8
                k8 = 0.0
                f1 = fu1[10]
                p0 = _cijfers(f1)
                if p0[1] % 10 ** 5 != f001:
                    self.fouten.append(f"FOUT LINK CIJFERS factuur {f001}")
                    f0 = fu1[6]
                    continue
                while True:
                    if e3 == 1:
                        p0[2], p0[4] = p0[2] / 100, p0[4] / 100
                    p1 = list(p0)
                    if e3 == 0:
                        p1[2], p1[4] = round(p1[2] / E0, 2), round(p1[4] / E0, 2)
                    k8 += p1[4]
                    f3 = p0[3]
                    if f3 == 0:
                        if p1[2] != 0:
                            T4[7] += p1[2]
                            s0 = True
                    else:
                        tekst, p2 = ufact_tekst(f3, ST02)
                        if p2[1] % 10 ** 5 != f001:
                            self.fouten.append(f"FOUT LINK TEKST factuur {f001}")
                        h2 = 0 if p2[1] // 10 ** 7 == 0 else 1
                        if e3 == 1 and h2 == 0:
                            p2[2] = p2[2] / 100
                        i2 = self._code(tekst)
                        if p1[2] != 0:
                            T4[i2] += p1[2]
                            if h2 == 0:
                                T4[i2] += p2[2]
                            T1[i2] += int(p2[3] / 100) / 100
                            s0 = True
                    f1 += 1
                    p0 = _cijfers(f1)
                    if p0[1] % 10 ** 5 != f001:
                        break
                e9 = 0.0
                for i2 in range(1, 8):
                    if T4[i2] == 0:
                        continue
                    t9 = round(T4[i2] * (1 - k8 / (k8 + e8)), 2) if k8 + e8 != 0 else T4[i2]
                    T[i2] += t9
                    e9 += t9
                if abs(e8 - e9) > 5:
                    self.fouten.append(f"FOUT IN LINK - bedrag factuur {f001}")
            f0 = fu1[6]
        r = self.r
        if not self.s1:
            self.s1 = True
            r.p("\x1b!\x01OVERZICHT UITGAANDE FACTUREN - ALAIN - ")
            r.p("PERIODE :" + wnum(self.d7) + "   TOT   " + wnum(self.d8))
            r.p()
            for i in range(1, 8):
                r.p("CD : " + wnum(i) + " " + ("VERZ.REST" if i == 7 else self.codes[i - 1]))
            r.p()
            r.p("ALLE BEDRAGEN IN EURO")
            r.p()
            r.p(pu(P9_, "KLNR", "NAAM", "T1", "CD1", "T2", "CD2", "T3", "CD3", "T4", "CD4", "T5", "CD5", "T6", "CD6",
                   "T7", "CD7", "TOT", "BEDRAG"))
            r.p()
        if s0:
            t2 = sum(T[1:8])
            t4 = sum(T1[1:8])
            for i in range(1, 8):
                self.T2[i] += T1[i]
                self.T3[i] += T[i]
            self.t3 += t2
            self.t5 += t4
            waarden = []
            for i in range(1, 8):
                waarden += [T1[i], T[i]]
            r.p(pu(P9_, int(k["K"]), k["N"][1], *waarden, t4, t2))

    def totaal(self):
        waarden = []
        for i in range(1, 8):
            waarden += [self.T2[i], self.T3[i]]
        self.r.p()
        self.r.p(pu(P9_, "TOT", " ", *waarden, self.t5, self.t3))
        self.r.p("\x1b!\x00")
        self.r.p("\f")


def _typenrs(t):
    """1040-1140: tot 6 typenrs; geeft de lijst, "0" (einde) of "-1" (andere printer)."""
    codes = ["."] * 6
    t.at(10, 10).p("GEEF TYPENR (MAX 6 / 0=EINDE / -1=ANDERE PRINTER) : ")
    i4 = 0
    for i in range(6):
        j4 = i * 15 + 1
        if j4 >= 62:
            j4, i4 = 1, i4 + 1
        t.at(11 + i4, j4)
        v = t.invoer(None, 15, codes[i]) or "."   # LINPUT -T2$(I): voorstel "."
        if (i == 0 and v == "0") or v == "-1":
            return v
        codes[i] = _hoofdletters(v)
        if codes[i] == ".":
            break
    return [_zonder_spaties(c)[0] if c != "." else "." for c in codes]


def _job1(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("OPZOEKEN VAN TYPENR IN TEKST FACT STATISTIEK DA-ZONE   - ALAIN - ")
        t.at(5, 10)
        p0 = t.getal("PRINTER = 1 / SCHERM = RETURN : ", 2, "", leeg=2)
        if p0 not in (1, 2):
            return
        keuze = 1
        if p0 == 1:
            nr = kies_printer(t, 6, 10)
            if nr is None:
                continue
            t.printer_nr = nr
            keuze = 4
            t.at(2, 30, 50).p(f"PRINTER : {afdruk.printers()[nr - 1]['omschrijving'] or nr}- /A4")
        while True:
            codes = _typenrs(t)
            if codes == "-1":
                if p0 == 1:
                    nr = kies_printer(t, 6, 10)
                    if nr is not None:
                        t.printer_nr = nr
                continue
            break
        if codes == "0":
            return
        while True:
            t.at(17, 10, 70).p("GEEF BEGIN & EINDDATUM (DDMMJJ) : ")
            t.at(17, 45)
            d7 = t.getal(None, 6, "", leeg=0)
            if not isinstance(d7, int) or d7 == 0:
                break
            t.at(17, 55)
            d8 = t.getal(None, 6, "", leeg=0)
            if not isinstance(d8, int) or d8 == 0:
                continue
            d7, d8 = _jjjj(d7), _jjjj(d8)
            if _sorteer(d8) < _sorteer(d7):
                continue
            if _soort(t, d, keuze, codes, d7, d8):
                break
        # na de lijst terug naar het begin (2530 GOTO 880)


def _soort(t, d, keuze, codes, d7, d8):
    """1280-2530. True = lijst gemaakt (terug naar het hoofdscherm), False = opnieuw datum vragen."""
    while True:
        t.cls()
        for i, s in enumerate(["ALLE VOORTVERKOPERS  = 6", "SPEC SERIE VOORTVERK = 5", "VIA KLANTCD          = 4",
                               "ALLE KLANTEN         = 3", "VOORVERK. MET POINTER= 2", "SPECIFIEKE KLANT     = 1"]):
            t.at(4 + i, 10).p(s)
        t.at(11, 10).p("EINDE = 0: ")
        t.at(14, 10)
        a3 = t.getal("WELK SOORT KLANT : ", 2, "3", leeg=0)
        if a3 == 0 or not isinstance(a3, int):
            return False
        if not 1 <= a3 <= 6:
            continue
        k0 = p5 = 0
        if a3 == 1:
            t.at(20, 10, 70)
            k0 = t.getal("GEEF KLIENTNR (0=EINDE) : ", 6, "", leeg=0)
            if not isinstance(k0, int) or k0 == 0:
                return False
        if a3 == 4:
            while True:
                t.at(21, 10, 70)
                p5 = t.getal("GEEF KLANTCD : ", 2, "", leeg=0)
                if isinstance(p5, int) and 0 <= p5 <= 9:
                    break
        reeks = {1: [k0], 5: K_SPEC}.get(a3) or range(4500 if a3 in (2, 4, 6) else 1, 20000)
        lijst = Lijst(codes, d7, d8, f"STAT_TYPENR_{d7:08d}_{d8:08d}")
        t.cls()
        t.at(10, 10).box(5, 50, 10, 10)
        t.at(11, 15).p("INFO WORDT OPGEHAALD")
        geen = False
        for n, nr in enumerate(reeks):
            if n % 250 == 0:
                t.at(13, 15, 40).p(f"KLANT {nr}")
            k = relatie(nr)
            if k is None:
                if a3 == 1:
                    druk_return(t, f"KLIENT : {nr} HEEFT NOG GEEN FACTUREN", 21, 10)
                    geen = True
                    break
                continue
            K = k["K"]
            k3 = int(round(K % 1 * 10, 6))
            k4 = int(round(K * 10 % 1 * 10, 6))
            if a3 == 4 and k3 != p5:
                continue
            if a3 == 2 and k["C"][7] % 10 != 1:
                continue
            if a3 == 6 and k4 < 3:
                continue
            if not k["P"][1]:
                if a3 == 1:
                    druk_return(t, f"KLIENT : {nr} HEEFT NOG GEEN FACTUREN", 21, 10)
                    geen = True
                    break
                continue
            lijst.klant(k)
        if not geen:
            lijst.totaal()
            if lijst.fouten:
                druk_return(t, "; ".join(lijst.fouten)[:60])
            lever_af(t, lijst.r, keuze)
            return True


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("OPZOEKEN IN FACTUUR HISTORIEK DA-ZONE  - ALAIN -  ")
        t.at(4, 10).p("ALLE TYPES WORDEN NAAR HOOFDLETTERS GECONVERTEERD")
        t.at(10, 10).p("VOLGENS TYPENR        = 1 ")
        t.at(17, 10).p("EINDE = 0")
        t.at(19, 10)
        j = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if j != 1:
            return
        _job1(t, d)
