"""
BH 25 - INKOMEND FACTUURBOEK (INKFAKBK, D52, "OPMAKEN INKOMEND FACTUURBOEK -ALAIN- 'INKFAKBK' - NR. 25").

Zoals vanuit het menu (Q=0, A9=0): het maandbestand IFAKAmmj op D22 (I(1..28): I(2) eerste vrije factuur,
I(3) eerste nog niet geboekte factuur, I(4) = munt*10^4 + bladnr (negatief = maand afgesloten),
I(5..28) de maandtotalen) wordt gelezen; vanaf I(3) komen de inkomende facturen (D22, nieuwe structuur)
op bladen van 39 facturen met overdracht, totaal blad en totaal maand. Een vol blad wordt afgesloten:
de nieuwe I() wordt (zoals DATA SAVE DC) in de werkkopie bewaard. Het laatste, onvolledige blad wordt
afgedrukt met "MAAND NIET AFGESLOTEN" en niet bewaard. Het afsluiten van de maand (A9/Q, keten van de
maandafsluiting) is nog niet omgezet.
"""
from ..gemeen import WangUit, druk_return, kies_uitvoer, lever_af, pu, tab, wnum
from ..platters import schrijf_dc
from ..prijzen import wround
from ..relaties import dc, ifact, relatie

E0 = 40.3399
E1 = 1
C1 = ["JANUARI", "FEBRUARI", "MAART", "APRIL", "MEI", "JUNI", "JULI", "AUGUSTUS", "SEPTEMBER", "OKTOBER",
      "NOVEMBER", "DECEMBER"]
P2_ = ("######!#####!#############!-###,###.##!#########!-###,###.##!-##,###.##!-###,###.##!-#,###.##!-###,###.##"
       "!-##,###.##!-###,###.##!-###,###.##!-#,###.##!-#,###.##!")
P3_ = ("-###,###.##!         !-###,###.##!-##,###.##!-###,###.##!-#,###.##!-###,###.##!-##,###.##!-###,###.##"
       "!-###,###.##!-#,###.##!-#,###.##!")
A8 = "-" * 80
A9 = "*" * 80
L09 = 40


class Fout(Exception):
    pass


def bestandsnaam(d1):
    """M$ = "IFAKA" + CONVERT M*10+J TO (###)  (regel 470)."""
    m = int(d1) // 100 % 100
    j = int(d1) % 10
    return "IFAKA" + f"{m * 10 + j:03d}"


def _btw():
    v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
    v = v[:50] + [0.0] * (50 - len(v[:50]))
    v[36] = .08  # B9(37)=.08
    return v


def _b9(f2):
    jj = int(f2) % 100
    jaar = 2000 + jj if jj < 80 else 1900 + jj
    return 2 if jaar * 100 + int(f2) // 100 % 100 < 199601 else 1


def _p3(i, a):
    """De 11 bedragen van een totaallijn (a = 5: gewone, a = 17: creditnota's)."""
    return (i[a], i[a + 1], i[a + 2], i[a + 3], i[a + 4], i[a + 5], i[a + 6], i[a + 10] + i[a + 11],
            i[a + 7], i[a + 8], i[a + 9])


def factuur(nr, e3, btw):
    """OPHALEN FACTUUR (3750) + reconstructie (1580-2150). Geeft een dict met lijn en totalen."""
    fi = ifact(nr)
    if fi is None or fi[0][1] != nr:
        raise Fout("FOUT bij ophalen fact")
    fi1, fi2 = fi
    f01, f02, f07 = fi1[1], fi1[2], fi1[5]
    e4 = fi1[8] % 10
    if e4 == 1:
        e6 = 2
        fi2 = [None] + [x / 100 for x in fi2[1:11]] + fi2[11:]
    else:
        e6 = 0
    f3 = [None] + fi2[1:10]
    f4 = list(f3)
    b1, b2, b3 = fi1[8] // 10 ** 5, fi1[8] // 10 ** 4 % 10, fi1[8] // 10 ** 3 % 10
    s1, s2, s3 = fi1[9] // 1000, fi1[9] % 1000, fi1[10] // 1000
    if E1 != e4:
        f3 = [None] + [wround(x / E0, 2) if e4 == 0 else wround(x * E0, 0) for x in f3[1:]]
    if e3 != e4:
        f4 = [None] + [wround(x / E0, 2) if e4 == 0 else wround(x * E0, 0) for x in f4[1:]]
    b9 = _b9(f02)
    n1 = "LEVER. GEVEEGD"
    if f07 > 0:
        r = relatie(f07)
        if r is not None:
            n1 = r["N"][1]
    s = {k: [0.0, 0.0, 0.0] for k in range(4, 10)}  # S1(k,1), S1(k,2) -> index 1, 2
    bb = {5: [0.0, 0.0, 0.0], 6: [0.0, 0.0, 0.0]}  # B1(5/6, 1/2)

    if 411 <= s1 <= 419:
        s[5][1], s[5][2] = f4[4], f3[4]
    if s1 < 26 or 402 < s1 < 411:
        s[7][1], s[7][2] = f4[4], f3[4]
    if s2 < 26 or 402 < s2 < 411:
        s[7][1] += f4[5]
        s[7][2] += f3[5]
    if s3 < 26 or 402 < s3 < 411:
        s[7][1] += f4[6]
        s[7][2] += f3[6]
    if 25 < s1 < 251:
        s[8][1], s[8][2] = f4[4], f3[4]
    if 25 < s2 < 251:
        s[8][1] += f4[5]
        s[8][2] += f3[5]
    if 25 < s3 < 251:
        s[8][1] += f4[6]
        s[8][2] += f3[6]
    if s2 == 402:
        s[9][1], s[9][2] = f4[5], f3[5]
    b01 = b02 = b03 = 9  # B9 (tabel) is nooit 3
    b1 = b1 or 6
    b2 = b2 or 6
    b3 = b3 or 6

    def tar(code):
        return btw[(b9 - 1) * 10 + code - 1]

    b = sum(wround(f4[k] * tar(c), e6) for k, c in ((1, b1), (1, b01), (2, b2), (2, b02), (3, b3), (3, b03)))
    b4 = sum(wround(f3[k] * tar(c), 2) for k, c in ((1, b1), (1, b01), (2, b2), (2, b02), (3, b3), (3, b03)))
    g0 = f4[1] + f4[2] + f4[3]
    g1 = f3[1] + f3[2] + f3[3]
    f = g0 + b
    f1 = g1 + b4
    if b2 == 5:
        bb[5][1] = wround(f4[2] * tar(3), e6)
        bb[5][2] = wround(f3[2] * tar(3), 2)
        s[4][1] += f4[2]
        s[4][2] += f3[2]
    if s1 == 26:
        f += f4[4]
        f1 += f3[4]
    if s2 == 26:
        f += f4[5]
        f1 += f3[5]
    if s3 == 26:
        f += f4[6]
        f1 += f3[6]
    for code, k in ((b2, 2), (b1, 1), (b3, 3)):
        if code == 4:
            s[6][1] += f4[k]
            s[6][2] += f3[k]
            bb[6][1] += wround(f4[k] * tar(3), e6)
            bb[6][2] += wround(f3[k] * tar(3), 2)
    c = s1 * 10 ** 6 + s2 * 10 ** 3 + s3
    lijn = pu(P2_, f02, f01, n1, f1, c, s[7][2], s[8][2], s[5][2], s[9][2], s[6][2], s[4][2], bb[5][2] + bb[6][2],
              f3[7], f3[8], f3[9])
    ok = abs(s[7][2] + s[8][2] + s[5][2] + s[9][2] + b4 - f1) <= 1
    t = [f, s[7][1], s[8][1], s[5][1], s[9][1], s[6][1], s[4][1], f4[7], f4[8], f4[9], bb[5][1], bb[6][1]]
    t1 = [f1, s[7][2], s[8][2], s[5][2], s[9][2], s[6][2], s[4][2], f3[7], f3[8], f3[9], bb[5][2], bb[6][2]]
    return {"f01": f01, "lijn": lijn, "ok": ok, "cn": g1 < 0, "t": t, "t1": t1}


def boek(u, i, d1, bewaar, a9=0):
    """Regels 1360-2770. i = I() (index 1..28), wordt aangepast. bewaar(i) = DATA SAVE DC.
    Geeft None of een foutmelding. a9 = 1: na de laatste factuur wordt de maand afgesloten (I(4) negatief)
    en de volgende maand geopend (IFAKA met I2(1) maand, I2(2)=I2(3)=I(2), I2(4) munt/bladzijde);
    a9 = 2 (proefaangifte): zoals vanuit het menu."""
    m = int(d1) // 100 % 100
    e3 = int(i[4] // 10 ** 4)
    i1 = list(i)
    if e3 != E1:
        for v in range(5, 29):
            i1[v] = wround(i1[v] / E0, 2) if e3 == 0 else wround(i1[v] * E0, 0)
    btw = _btw()
    while True:
        t = [0.0] * 29
        t1 = [0.0] * 29
        a8 = 3
        l0 = 1
        n6 = i[3]
        u.p("\x0eINKOMEND FACTUURBOEK -ALAIN- MAAND:" + C1[m - 1] + "               BLZ.:" + wnum(int(i[4] % 10 ** 4)))
        u.lf()
        u.p("\x1b!\x01" + A9 + A9)
        u.lf()
        u.p(pu(P2_, "DATUM", "FACNR", "NAAM", "€  TOT FACT", "CODEN", "€      GOED", "€   KOSTEN", "€    INVEST",
               "€  NAGOED", "€  INTRA COM", "€  GD 0%KB", "€  BTWKB1", "€    A BTW", "€   NABTW", "€  BTW VW"))
        u.p(A8 + A8)
        u.lf()
        u.p(tab("", 16) + "OVERDRACHT:" + pu(P3_, *_p3(i1, 5)))
        u.p(tab("", 13) + "CN OVERDRACHT:" + pu(P3_, *_p3(i1, 17)))
        u.p(A8 + A8)
        u.lf()
        while True:
            fa = factuur(int(i[3]), e3, btw)
            u.p(fa["lijn"])
            if not fa["ok"]:
                u.ff()
                return "FOUT IN SOM LIJN INKOMEND FACTUURBOEK"
            a = 17 if fa["cn"] else 5
            for k in range(12):
                t[a + k] += fa["t"][k]
                t1[a + k] += fa["t1"][k]
            i[3] = i[3] + 1 if i[3] + 1 < 99999 else 1
            l0 += 1
            if fa["f01"] + 1 == i[2]:
                a8 = a9  # A8=A9
                break
            if fa["f01"] - n6 == L09 or l0 == L09:
                break
        u.p(A8 + A8)
        u.lf()
        u.p(tab("", 15) + "TOTAAL BLAD:" + pu(P3_, *_p3(t1, 5)))
        u.p(tab("", 12) + "CN TOTAAL BLAD:" + pu(P3_, *_p3(t1, 17)))
        for k in range(5, 29):
            i[k] = round(i[k] + t[k], 2)
            i1[k] = round(i1[k] + t1[k], 2)
        u.p(A8 + A8)
        u.lf()
        u.p(tab("", 13) + "TOTAAL MAAND :" + pu(P3_, *_p3(i1, 5)))
        u.p(tab("", 10) + "CN TOTAAL MAAND :" + pu(P3_, *_p3(i1, 17)))
        u.lf()
        u.p(A9 + A9)
        i[4] += 1
        if a8 in (0, 2):
            u.p("\x1b!\x00MAAND NIET AFGESLOTEN")
            u.ff()
            return None
        if a8 == 1:
            i[4] = -i[4]
        bewaar(i)
        u.p("\x1b!\x00\f")  # PRINT HEX(0C) na HEX(1B2100); : FF + CR/LF
        if a8 == 1:  # OPENEN NIEUWE MAAND BIJ AFSLUITEN (2690-2770)
            i2 = [0.0] * 29
            j = int(d1) % 10
            if m < 12:
                i2[4], m1, j1 = -i[4], m + 1, j
            else:
                i2[4], m1, j1 = 10001.0, 1, (0 if j == 9 else j + 1)
            i2[2] = i2[3] = i[2]
            i2[1] = float(m1 * 10 + j1)
            naam = f"IFAKA{m1 * 10 + j1:03d}"
            schrijf_dc("D22", naam, [float(x) for x in i2[1:29]], "INKFAKBK afsluiten: " + naam)
            return None


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    m_ = bestandsnaam(d1)
    t.cls()
    t.at(0, 10).p("PRINTEN INKOMEND FACTUURBOEK - ALAIN")
    keuze = kies_uitvoer(t, 2, 30)
    if keuze == 0:
        return
    while True:
        t.at(10, 0, 80)
        y = t.getal("PRINTEN INK. FACTUURBOEK (RETURN=OK / EINDE=0 / ANDERE PRINTER=-1) : ", 2, "2")
        if y in (0, "ESC"):
            return
        if isinstance(y, (int, float)) and y < 0:
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            continue
        if isinstance(y, (int, float)):
            break
    try:
        i = [None] + [float(x) for x in dc("D22", m_)[:28]]
    except (KeyError, ValueError, IndexError):
        t.cls()
        druk_return(t, " DEZE MAAND NOG NIET GEOPEND (", 0, 0)
        return
    if i[4] < 0:
        t.at(11, 0, 80)
        t.invoer("MAAND REEDS AFGESLOTEN (0=EINDE ) : ", 2)
        return
    if i[2] == i[3]:
        t.at(11, 0, 80)
        druk_return(t, "BLAD WERD AFGESLOTEN MET LAATSTE FACTUUR", 11, 0)
        return
    u = WangUit()
    try:
        fout = boek(u, i, d1, lambda i_: schrijf_dc("D22", m_, [float(x) for x in i_[1:29]], "INKFAKBK " + m_))
    except Fout as e:
        fout = str(e)
    if fout:
        druk_return(t, fout, 20, 0)
    lever_af(t, u.rapport("inkfakbk", formulier=0, kopies=1, liggend=True), keuze)
