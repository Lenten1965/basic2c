"""
Taak 22 - STAT UITG FACT (LOOKFAC4, D52, "OPVRAGEN STATISTIEK FACTUURLIJNEN - ALAIN", 24/05/91).

Job 1 "VOLGENS KLANT & GOEDEREN CD": overloopt de klanten (D19), per klant de keten van uitgaande
facturen vanaf P(1) (D23, volgende = FU1(6)), en per factuur in de periode de cijferlijnen (D24) met
goederencode = INT(P0(1)/10^5) en het recupelbedrag uit de tekstlijnen (D25). De korting wordt a rato
over de goederencodes verdeeld (3420). Uitvoer zoals 3880-4930:
  - zonder klantdetail (1): globale lijsten per klantgroep (partikulieren per klantcode, VIP, alle
    partikulieren, voortverkopers met pointer, alle voortverkopers, alle klanten) x 98 goederencodes;
  - met klantdetail (2) en enkele codes: per klant een lijn CD1..CD6, TOT CD 1-6, CD7 (rest), TOT;
  - met klantdetail en alle codes (99): per klant een detailblad + de globale lijsten.
"HERSTELLEN VAN POINTER VERKOOPFILE" (5680) schrijft en zit niet in het menu: niet overgenomen.
De lijst "SPEC SERIE VOORTVERK" (regel 1110) is in de bron na 255 tekens afgekapt; de zichtbare
nummers worden gebruikt.
"""
from .. import afdruk
from ..gemeen import Rapport, druk_return, kies_printer, lever_af, pu
from ..platters import open_platter
from ..relaties import dc, relatie, ufact
from ..wangbestand import unpack

E0 = 40.3399
KLGR = ["SPECIFIEKE KL", "VOORTVERK. MET POINTER", "ALLE", "VIA KLANTCODE", "SPEC. SERIE VOORTVERK",
        "ALLE VOORTVERKOPERS", "VOORTVERKOPERS STEFAN", " ", " "]
K_SPEC = [21, 59, 102, 116, 118, 119, 131, 147, 148, 150, 151, 152, 153, 154, 161, 168, 169, 182, 201, 212, 229,
          234, 235, 268, 271, 276, 300, 302, 316, 317, 328, 338, 354, 357, 358, 405, 413, 414, 508, 552, 557, 641,
          642, 643, 703, 704, 705, 842, 844, 845, 956, 1033, 1058, 1272, 1291, 1292, 1293, 1294, 1295]
K_STEF = [4669, 4682, 4836, 4860, 6186, 7677, 7787, 7895, 8051, 8409, 8918, 9228, 9460, 9963, 10292, 10686, 10739,
          11028, 11110, 11065, 11384, 12074, 12184, 12455, 12745, 12858, 12910, 13014, 14856, 14994, 14995, 15616,
          15683, 15752, 16070]
P9_ = " #####!####################!-###,###.#!-###,###.#!-###,###.#!-###,###.#!-###,###.#!-###,###.#!-#,###,###.!-#,###,###.!-###,###,###!"
IMG_4980 = "## ######################### ########## -##,###,###.## ! ## ######################### ########## -##,###,###.##"
TOT_ = "-###,###,###."


def _jjjj(d):
    """DATUM CONVERSIE (6480): DDMMJJ -> DDMMJJJJ."""
    return d // 100 * 10 ** 4 + (2000 if d % 100 < 80 else 1900) + d % 100


def _sorteer(d8):
    """DDMMJJJJ -> JJJJMMDD."""
    return d8 % 10 ** 4 * 10 ** 4 + d8 // 10 ** 4 % 100 * 100 + d8 // 10 ** 6


def _cijfers(f1):
    w, _ = open_platter("D24").waarden(int(f1) // 14 + 2000)
    p0 = [None] + unpack(w[int(f1) % 14], 8)
    if p0[3] // 10 ** 7 == 1:
        p0[2], p0[3], p0[4] = -p0[2], p0[3] % 10 ** 7, -p0[4]
    return p0


def _tekst(f4):
    w, _ = open_platter("D25").waarden(int(f4) // 5 + 2000)
    return [None] + unpack(w[5 + int(f4) % 5], 8)


def _euro(v, e3):
    return v / 100 if e3 == 1 else round(v / E0, 2)


class Stat:
    def __init__(self, s9, a0, a02, n1n2):
        self.s9, self.a0, self.a02, self.n1n2 = s9, a0, a02, n1n2
        self.T4 = [[0.0] * 10 for _ in range(101)]
        self.T5 = [[0.0] * 10 for _ in range(101)]
        self.T6, self.T7, self.T8, self.T9 = ([0.0] * 101 for _ in range(4))
        self.T3 = [0.0] * 8
        self.t3 = self.t6 = self.t8 = self.t9 = 0.0

    def klant(self, k, d4, d5):
        """Alle facturen van 1 klant (2500-3830). Geeft (T, T02, S0) of None als er niets is."""
        K = k["K"]
        k3 = int(round(K % 1 * 10, 6))
        k4 = int(round(K * 10 % 1 * 10, 6))
        c7 = k["C"][7] % 10
        T = [0.0] * 101
        T02 = [0.0] * 101
        s0 = 0
        f0 = k["P"][1]
        gezien = set()
        while f0 and f0 not in gezien:
            gezien.add(f0)
            f = ufact(f0)
            if f is None:
                break
            fu1, fu2 = f
            if fu1[5] != k["nr"]:
                break
            d6 = _sorteer(_jjjj(fu1[2]))
            if d6 > d5:
                break
            f0 = fu1[6]
            if d6 < d4:
                continue
            e3 = fu1[9] % 10
            e8 = sum(_euro(fu2[i], e3) for i in (1, 2, 3))
            cn = e8 < 0
            if not fu1[10]:
                continue
            T1 = [0.0] * 101
            k8 = p4 = 0.0
            p9 = 0
            f1 = fu1[10]
            p0 = _cijfers(f1)
            if p0[1] % 10 ** 5 != fu1[1]:
                continue
            for _ in range(2000):
                b2, b4 = _euro(p0[2], e3), _euro(p0[4], e3)
                k8 += b4
                if p0[2] != 0:
                    p9 = p0[1] // 10 ** 5
                    if p9 != 0:
                        als_recupel = False
                        if self.s9 == 2 and self.a0 == 2:
                            if p9 == 64:
                                als_recupel = True
                            elif not self.n1n2[0] <= p9 <= self.n1n2[1]:
                                p9 = 99
                        elif self.s9 == 2 and self.a0 == 1:
                            if p9 not in self.a02[:6]:
                                if p9 == 64:
                                    als_recupel = True
                                else:
                                    p9 = 99
                        if not als_recupel:
                            T1[p9] += b2
                        s0 = 1
                        # recupel uit de tekstlijnen (3200-3300)
                        f4, p3 = p0[3], 0.0
                        for _ in range(100):
                            if not f4:
                                break
                            p2 = _tekst(f4)
                            if p2[1] // 10 ** 7 == 0:
                                p3 += _euro(p2[2], e3)
                                break
                            f4 = p2[2]
                        p4 += p3
                f1 += 1
                p0 = _cijfers(f1)
                if p0[1] % 10 ** 5 != fu1[1]:
                    break
            # alle lijnen van de factuur verwerkt (3390)
            kk3 = k3
            if int(K) < 4500 or k3 == 0:
                kk3 = 4
            kk4 = k4
            for i2 in range(1, 101):
                if T1[i2] == 0:
                    continue
                n = k8 + e8 - p4
                p2 = round(T1[i2] * (1 - k8 / n), 2) if n else T1[i2]
                if self.s9 == 2 and self.a0 != 99:
                    if i2 != 64:
                        T[i2] += p2
                    continue
                if self.s9 == 2:
                    T02[i2] += p2
                if not (int(K) >= 4500 and kk4 > 2):
                    if int(K) < 4500:
                        kk4 = 1
                    if kk4 in (0, 1):
                        self.T4[i2][kk3] += p2
                        self.T4[99][kk3] += p2
                    elif kk4 == 2:
                        self.T5[i2][kk3] += p2
                        self.T5[99][kk3] += p2
                    self.T8[i2] += p2
                    self.T8[99] += p2
                    self.T9[i2] += p2
                    self.T9[99] += p2
                else:
                    if c7 == 1:
                        self.T7[i2] += p2
                        self.T7[99] += p2
                    else:
                        self.T6[i2] += p2
                        self.T6[99] += p2
                    self.T9[i2] += p2
                    self.T9[99] += p2
            if self.s9 == 2 and self.a0 != 99:
                T[64] += p4
                if p9 == 99:
                    self.t9 += p4
            else:
                if self.s9 == 2:
                    T02[64] += p4
                if int(K) > 4500 and kk4 > 2 and c7 == 1:
                    self.T7[64] += p4
                elif kk4 in (0, 1) or int(K) < 4500:
                    self.T4[64][kk3] += p4
                elif kk4 == 2:
                    self.T5[64][kk3] += p4
                else:
                    self.T6[64] += p4
                if int(K) < 4500 or kk4 in (0, 1) or (kk4 == 2 and c7 != 1):
                    self.T8[64] += p4
                    self.T9[64] += p4
        return T, T02, s0


def _kop(r, d7, d8):
    r.p("OVERZICHT UITGAANDE FACTUREN - ALAIN - VAN " + pu("##,##,####", d7) + " TOT " + pu("##,##,####", d8))
    r.p()


def _tabel(r, groepen, waarden):
    t4 = 0.0
    for i in range(1, 50):
        a, b = groepen[i - 1] if i <= len(groepen) else "", groepen[i + 48] if i + 49 <= len(groepen) else ""
        r.p(pu(IMG_4980, i, a[:25], a[25:35], waarden[i], i + 49, b[:25], b[25:35], waarden[i + 49]))
        t4 += waarden[i] + waarden[i + 49]
    r.p()
    r.p("ALGEMEEN TOTAAL : " + pu(TOT_, round(t4)))
    r.p("RECUPEL         : " + pu(TOT_, round(waarden[64])))
    r.p("TOT. EXCL RECUP.: " + pu(TOT_, round(t4) - round(waarden[64])))
    r.p("\f")


def _globaal(r, st, groepen, d7, d8):
    """UITPRINTEN GLOBALE LIJSTEN (4410-4930)."""
    for j in range(1, 10):
        if st.T4[99][j]:
            _kop(r, d7, d8)
            r.p(f"PARTIKULIEREN MET KLANTCD :  {j}")
            r.p()
            r.p("ALLE BEDRAGEN IN EURO")
            r.p()
            _tabel(r, groepen, [st.T4[i][j] for i in range(101)])
    for j in range(1, 10):
        if st.T5[99][j]:
            _kop(r, d7, d8)
            r.p(f"PARTIKULIEREN VIP MET KLANTCD :  {j}")
            r.p()
            r.p("ALLE BEDRAGEN IN EURO")
            r.p()
            _tabel(r, groepen, [st.T5[i][j] for i in range(101)])
    lijsten = [("ALLE PARTIKULIEREN", st.T8, st.T8[99]), ("VOORTVERKOPERS MET POINTER : ", st.T7, st.T7[99]),
               ("ALLE VOORTVERKOPERS", [a + b for a, b in zip(st.T6, st.T7)], st.T6[99] + st.T7[99]),
               ("ALLE KLANTEN", st.T9, 1)]
    for naam, w, test in lijsten:
        if test:
            _kop(r, d7, d8)
            r.p(naam)
            r.p()
            r.p("ALLE BEDRAGEN IN EURO")
            r.p()
            _tabel(r, groepen, w)


def _datum(t, rij, kol):
    while True:
        t.at(rij, kol, 10)
        d = t.getal(None, 6, "", leeg=0)
        if not isinstance(d, int) or d == 0:
            return 0
        dd, mm = d // 10 ** 4, d // 100 % 100
        if 1 <= dd <= 31 and 1 <= mm <= 12:
            return d


def _job1(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("OPZOEKEN VAN GOEDERENCODE IN FACTURATIE STATISTIEK DA ZONE")
        t.at(5, 10, 70)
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
        t.at(6, 10, 69)
        s9 = t.getal("ZONDER KLANT DETAIL=1 / MET=2 / EINDE=0 : ", 2, "", leeg=2)
        if s9 not in (1, 2):
            return
        a0, a02, n1n2 = 99, [100] * 6 + [99], (0, 0)
        if s9 == 2:
            t.at(8, 10).p("GOEDERENCD")
            t.at(9, 10, 70)
            a0 = t.getal("ALLE = 99 / IN GROEP = 2 / AFZONDERLIJK = 1 / EINDE = 0 : ", 2, "", leeg=0)
            if a0 not in (1, 2, 99):
                continue
            if a0 == 1:
                t.at(10, 5, 75).p("GROEPCODES (MAX 6) : ")
                codes = []
                for i in range(6):
                    t.at(11, i * 8 + 1)
                    c = t.getal(None, 3, "", leeg=0)
                    if not isinstance(c, int) or c == 0:
                        break
                    codes.append(c)
                if not codes:
                    continue
                a02 = codes + [100] * (6 - len(codes)) + [99]
            elif a0 == 2:
                t.at(10, 10, 70).p("EERSTE EN LAATSTE GROEPSCD (Max 6): ")
                t.at(10, 50)
                n1 = t.getal(None, 3, "", leeg=0)
                t.at(10, 60)
                n2 = t.getal(None, 3, "", leeg=0)
                if not isinstance(n1, int) or not isinstance(n2, int) or n1 == 0 or n2 < n1 or n2 - n1 > 6:
                    continue
                n1n2 = (n1, n2)
                a02 = [n1 + i if n1 + i <= n2 else 100 for i in range(6)] + [99]
        t.at(17, 10, 70).p("GEEF BEGIN & EINDDATUM (DDMMJJ) : ")
        d7 = _datum(t, 17, 45)
        if not d7:
            continue
        d8 = _datum(t, 17, 55)
        if not d8:
            continue
        d7, d8 = _jjjj(d7), _jjjj(d8)
        d4, d5 = _sorteer(d7), _sorteer(d8)
        if d5 < d4:
            continue
        a3, k0, p5 = 3, 0, 0
        if s9 == 2:
            t.cls()
            for i, s in enumerate(["VOORTVERK STEF       = 7", "ALLE VOORTVERKOPERS  = 6", "SPEC SERIE VOORTVERK = 5",
                                   "VIA KLANTCD          = 4", "ALLE KLANTEN         = 3", "VOORVERK. MET POINTER= 2",
                                   "SPECIFIEKE KLANT     = 1"]):
                t.at(3 + i, 10).p(s)
            t.at(11, 10).p("EINDE = 0: ")
            t.at(14, 10, 60)
            a3 = t.getal("WELK SOORT KLANT : ", 2, "", leeg=0)
            if a3 not in range(1, 8) or (a0 == 99 and a3 in (2, 3, 4, 6)):
                continue
            if a3 == 1:
                t.at(20, 10, 70)
                k0 = t.getal("GEEF KLIENTNR (0=EINDE) : ", 6, "", leeg=0)
                if not isinstance(k0, int) or k0 == 0:
                    continue
            if a3 == 4:
                t.at(21, 10, 70)
                p5 = t.getal("GEEF KLANTCD : ", 2, "", leeg=0)
                if not isinstance(p5, int) or not 0 <= p5 <= 9:
                    continue
        reeks = {1: [k0], 5: K_SPEC, 7: K_STEF}.get(a3) or range(4500 if a3 in (2, 4, 6) else 1, 20000)
        _rapport(t, d, keuze, s9, a0, a02, n1n2, a3, p5, reeks, d7, d8, d4, d5)


def _rapport(t, d, keuze, s9, a0, a02, n1n2, a3, p5, reeks, d7, d8, d4, d5):
    groepen = d.verkoopgroepen()
    st = Stat(s9, a0, a02, n1n2)
    r = Rapport(f"STAT_UITG_FACT_{d7:08d}_{d8:08d}", liggend=True)  # LOOKFAC4: /LC
    hoofd = False
    t.cls()
    t.at(10, 10).box(5, 50, 10, 10)
    t.at(11, 15).p("INFO WORDT OPGEHAALD")
    for n, nr in enumerate(reeks):
        if n % 250 == 0:
            t.at(13, 15, 40).p(f"KLANT {nr}")
        k = relatie(nr)
        if k is None or not k["P"][1]:
            if a3 == 1:
                druk_return(t, f"KLIENT : {nr} HEEFT NOG GEEN FACTUREN")
                return
            continue
        K = k["K"]
        k3 = int(round(K % 1 * 10, 6))
        k4 = int(round(K * 10 % 1 * 10, 6))
        if s9 == 2:
            if a3 == 4 and k3 != p5:
                continue
            if a3 == 2 and k["C"][7] % 10 != 1:
                continue
            if a3 == 6 and k4 < 3:
                continue
        T, T02, s0 = st.klant(k, d4, d5)
        if s9 == 2 and a0 != 99:
            if not hoofd:
                hoofd = True
                r.p("OVERZICHT UITGAANDE FACTUREN - ALAIN -")
                r.p("PERIODE :" + pu("##,##,####", d7) + "   TOT   " + pu("##,##,####", d8))
                r.p()
                r.p("KLANT GROEP :" + KLGR[a3 - 1] + (f" {p5}" if a3 == 4 else ""))
                for i in range(7):
                    c = a02[i]
                    oms = groepen[c - 1] if 0 < c < 99 and c <= len(groepen) else ("VERZ. REST" if i == 6 else " ")
                    r.p(f"CD :  {i + 1}  {c} ={oms}")
                r.p()
                r.p("ALLE BEDRAGEN IN EURO  EXCL RECUPEL")
                r.p()
                r.p(pu(P9_, "KLNR", "NAAM", "CD1", "CD2", "CD3", "CD4", "CD5", "CD6", "TOT CD 1-6", "CD7", "TOT"))
                r.p()
            if s0 or a3 in (5, 7):
                t2 = sum(T[a02[i]] for i in range(7) if a02[i] <= 100)
                t5 = sum(T[a02[i]] for i in range(6) if a02[i] <= 100)
                for i in range(7):
                    st.T3[i + 1] += T[a02[i]]
                st.t3 += t2
                st.t6 += t5
                st.t8 += T[64]
                r.p(pu(P9_, int(K), k["N"][1], *[T[a02[i]] for i in range(6)], round(t5), round(T[a02[6]]), round(t2)))
        elif s9 == 2 and any(T02):
            r.p("OVERZICHT UITGAANDE FACTUREN - ALAIN -")
            r.p("PERIODE :" + pu("##,##,####", d7) + "   TOT   " + pu("##,##,####", d8))
            r.p()
            r.p("ALLE BEDRAGEN IN EURO")
            r.p()
            r.p(f"Klantnr :  {K:g}".ljust(29) + f" Naam: {k['N'][1]}")
            r.p()
            _tabel(r, groepen, T02)
    if s9 == 2 and a0 != 99:
        r.p()
        r.p(pu(P9_, "TOT", " ", *st.T3[1:7], round(st.t6), round(st.T3[7]), round(st.t3)))
        r.p()
        r.p("TOTAAL RECUPEL                 : " + pu("###,###.##", st.t8))
        r.p("TOTAAL RECUPEL DEZE KLANTGROEP : " + pu("###,###.##", st.t8 - st.t9))
        r.p("\f")
    else:
        _globaal(r, st, groepen, d7, d8)
    lever_af(t, r, keuze)


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("OPZOEKEN IN FACTUUR HISTORIEK DA-ZONE - ALAIN -")
        t.at(10, 10).p("VOLGENS KLANT & GOEDEREN CD = 1")
        t.at(17, 10).p("EINDE = 0")
        t.at(19, 10)
        j = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if j != 1:
            return
        _job1(t, d)
