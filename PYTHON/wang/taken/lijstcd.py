"""
Taak 7 - LIJSTNAMEN (LIJSTCD0, D52 nr 7, 26/07/05): lijst der lijsthoofden.

  4 = lijsten elektriciteit (soort 0, 3, 4)   3 = lijsten gas (soort 1, 2)
  2 = alle lijsten                           1 = beperkte serie
Per lijst één regel (A0=0 zoals op de Wang): prijscodes uit C4(), lijstcodes S5(1), aantal lijnen C5(7),
artikelgroep C5(1), max. stock / stock S4(1)/S4(2), teldatum S5(2), soort lijst C5(2).
"""
from ..gemeen import SO, Rapport, druk_return, kies_uitvoer, lever_af, pu, vraag_lijsten, wdatum

P1 = ("###!#####!##################################################!#!#!#!#!#!#!##!#.#####!#.#####!#.#####!#.#####"
      "!#.#####!#.#####!#.#####!#.#####!######!##!##!#,###,###.##!#,###,###.##!######!##!#")
SOORT = {1: "BEPERKTE SERIE", 2: "ALLE LIJSTEN", 3: "GAS", 4: "ELECTRICITEIT"}


def start(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("UITPRINTEN van LIJST DER LIJSTHOOFDEN")
        t.at(10, 10).p("4 = LIJSTEN ELECTRICITEIT")
        t.at(11, 10).p("3 = LIJSTEN GAS")
        t.at(12, 10).p("2 = ALLE LIJSTEN")
        t.at(13, 10).p("1 = BEPERKTE SERIE")
        t.at(15, 10).p("0 = EINDE")
        t.at(18, 10)
        a9 = t.getal("WELKE JOB : ", 2)
        if a9 in (0, "ESC"):
            return
        if a9 not in (1, 2, 3, 4):
            continue
        if a9 == 1:
            t.cls()
            t.at(2, 10).p("INGAVE SERIE LIJSTEN")
            namen = vraag_lijsten(t, d, rij=16)
            if not namen:
                continue
        else:
            namen = [n for n in d.lijstnamen() if n not in (".", "", "9999")]
        keuze = kies_uitvoer(t, 1, 40)
        if keuze == 0:
            continue
        maak(t, d, a9, namen, keuze)


def maak(t, d, a9, namen, keuze):
    rap = Rapport("lijstnamen", liggend=True)  # LIJSTCD0: /f=0 /LC
    kop = pu(P1, "NR", "LIJST", "LIJSTTEKST", "T", "W", "S", "N", " ", " ", " ", "IN CD", "E CD", "CD 1", "CD 2",
             "CD 3", "CD 4", "CD 5", "CD 6", "LIJSTC", "LN", "GC", "MAX STOCK E", "STOCK     E", "TELDAT", "L")

    def hoofding(blz):
        # LIJSTCD0 regels 2200-2350 (HOOFDING), met blz-nummer
        rap.p(f"{SO}LIJSTEN {SOORT[a9]} OP DAT : {wdatum(d.datum)} BLZ:{blz}")
        rap.p("")
        rap.p("T = Lijst met TOESLAG")
        rap.p("W = Lijst met SIEMENSCD")
        rap.p("S = Lijst met STATISTIEK")
        rap.p("N = Lijst met NEGATIEF STOCK")
        rap.p("L = LIJSTCD")
        rap.p("")
        rap.p(kop)
        rap.p("-" * len(kop))

    A8 = 65  # LIJSTCD0 regel 980: printer, lijn per lijst -> 65 lijsten per blad, dan FF + hoofding
    l0, b0 = 1, 1
    hoofding(b0)
    alle = d.lijstnamen()
    t.at(20, 10, 60).p("LIJSTNR : ")
    n = 0
    for naam in namen:
        t.at(20, 20, 10).p(naam)
        lijst = d.lijst(naam)
        if lijst is None:
            continue
        h = lijst.hoofd
        soort = h["C5"][1] % 10
        if a9 == 3 and soort not in (1, 2):
            continue
        if a9 == 4 and soort not in (0, 3, 4):
            continue
        s53 = h["S5"][2]
        k2 = [(s53 // 10 ** (i - 1)) % 10 for i in range(1, 7)]
        k = [lijst.coef(x) for x in range(1, 9)]
        s4 = [v / 10 if lijst.euro else v for v in h["S4"][:2]]
        ster = "*" if h["S4"][1] > h["S4"][0] and h["S4"][0] != 0 else " "
        idx = alle.index(naam) + 1 if naam in alle else 0
        rap.p(pu(P1, idx, h["A4"], h["B4"], k2[4], k2[3], k2[1], k2[0], " ", " ", " ", k[6], k[7], k[0], k[1], k[2],
                 k[3], k[4], k[5], h["S5"][0], h["C5"][6], h["C5"][0], s4[0], s4[1], h["S5"][1], h["C5"][1], ster))
        n += 1
        l0 += 1
        if l0 >= A8:  # VERVOLG PAG (regels 1980-2130)
            l0, b0 = 1, b0 + 1
            rap.blad()
            hoofding(b0)
    if n == 0:
        druk_return(t, "GEEN LIJSTEN GEVONDEN", 21, 10)
        return
    lever_af(t, rap, keuze)
