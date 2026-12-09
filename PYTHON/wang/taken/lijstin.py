"""
Taak 3 - INBR NIEUWE LIJSTEN (LIJSTIN0, D52 nr 1, 26/07/05) - OP DE WERKKOPIE.

  1 = nieuwe lijsten inbrengen     3 = lijnen schrappen     4 = lijnen bijvoegen
  2 (lijnen verplaatsen), 5 (Siemens prijscd), 6 (prijscd verwerken), 7 (Ag/Cu-toeslag) en
  8 (recupelbijdrage) zijn niet omgezet.
Niets gaat naar de Wang-platters: alleen PYTHON\\werkkopie (JSON per lijst + wijzigingen.log).
"""
from ..data import Lijst
from ..gemeen import druk_return, normaliseer_lijst
from .werk import kop, nieuw_artikel, veld, vraag_lijst

MENU = ["NIEUWE LIJSTEN INBR =  1", "LIJNEN VERPLAATSEN  =  2", "LIJNEN SCHRAPPEN    =  3",
        "LIJNEN BIJVOEGEN    =  4", "SIEM PRIJSCD INBR   =  5", "PRIJSCD VERWERKEN   =  6",
        "AG/CU TOESLAGCD INBR=  7", "RECUPELBIJDRAGE INBR=  8"]


def start(t, d):
    while True:
        kop(t, "INBRENGEN VAN NIEUWE LIJSTEN")
        t.at(7, 27).box(13, 27)
        for i, s in enumerate(MENU):
            t.at(8 + i, 29).p(s)
        t.at(19, 29).p("EINDE               = RET")
        t.at(21, 29, 50)
        w = t.getal("JOB NR  ", 2, "", leeg=0)
        if w in (0, "ESC"):
            return
        if w == 1:
            nieuwe_lijst(t, d)
        elif w == 3:
            schrappen(t, d)
        elif w == 4:
            bijvoegen(t, d)
        elif w in (2, 5, 6, 7, 8):
            druk_return(t, "DEZE JOB IS NOG NIET OMGEZET", 22, 10)


def nieuwe_lijst(t, d):
    kop(t, "NIEUWE LIJST INBRENGEN")
    namen = d.lijstnamen()
    while True:
        t.at(3, 2, 70)
        n = t.invoer("LIJST NUMMER : ", 4)
        if n in ("", "0", ".", "ESC"):
            return
        n = normaliseer_lijst(n)
        if len(n) != 4 or " " in n:
            continue
        if n in namen:
            t.at(20, 10, 60).p("DEZE LIJSTNAAM REEDS IN GEBRUIK")
            continue
        if "." not in namen:
            druk_return(t, "GEEN PLAATS MEER IN LIJSTEN", 20, 10)
            return
        break
    t.at(20, 10, 60)
    hoofd = {"B5": "", "A4": n, "A5": ".", "B4": "", "P4": [0] * 6, "P5": 0, "H4": ".", "C4": [0] * 8,
             "S4": [0] * 18, "S5": [0] * 6, "C5": [0] * 7}
    hoofd["B4"] = veld(t, 4, 2, "OMSCHRIJVING :", "", "t", 50, 15)[:50]
    for x in range(1, 7):
        hoofd["C4"][x - 1] = veld(t, 5 + x, 2, f"PRIJSCODE {x} :", 0, "c")
    hoofd["C4"][6] = veld(t, 12, 2, "INKOOPCODE  :", 0, "c")
    hoofd["C4"][7] = veld(t, 13, 2, "EXTRA KORT  :", 0, "c")
    hoofd["S5"][0] = veld(t, 15, 2, "LIJSTCODES (6 cijfers, bv 123906) :", 123906, "i", 6, 36)
    l7 = veld(t, 7, 40, "LIJST MET TOESLAG (1) :", 0, "i", 1, 26)
    l8 = veld(t, 9, 40, "LIJST MET SIEMENSCD (1):", 0, "i", 1, 26)
    hoofd["C5"][0] = veld(t, 11, 40, "ARTIKEL GROEP :", 0, "i", 3, 26)
    hoofd["C5"][1] = veld(t, 17, 40, "SOORT STOCK LIJST :", 0, "i", 2, 26)
    hoofd["S5"][2] = 100000 + (1 if l7 else 0) * 10 ** 4 + (1 if l8 else 0) * 10 ** 3  # munt = euro
    t.at(21, 2, 77)
    if t.getal("LIJST BEWAREN IN DE WERKKOPIE (JA=1) : ", 2, "1") != 1:
        return
    lijst = Lijst(n, hoofd, [None] * 45, werkkopie=True)
    namen.remove(".")
    namen.append(n)
    namen.sort(key=lambda x: (x == ".", x))
    d.bewaar_lijstnamen(namen)
    d.bewaar_lijst(lijst, "nieuwe lijst (LIJSTIN0 job 1)")
    druk_return(t, f"LIJST {n} BEWAARD IN DE WERKKOPIE", 22, 10)


def schrappen(t, d):
    kop(t, "SCHRAPPEN VAN LIJNEN")
    lijst = vraag_lijst(t, d, 3, 20)
    if lijst is None:
        return
    t.at(5, 20).p("SCHRAPPEN VAN LIJNEN IN LIJST ", lijst.naam)
    while True:
        t.at(8, 20, 59)
        p3 = t.getal("WELK LIJNNR TE SCHRAPPEN (RETURN = EINDE)", 3, "", leeg=0)
        if p3 in (0, "ESC"):
            return
        if not isinstance(p3, int) or not 1 <= p3 <= 44:
            continue
        a = lijst.artikels[p3]
        t.at(10, 10, 69)
        if a is None:
            t.p("ARTIKEL REEDS GESCHRAPT !!!")
            continue
        t.p(f"{a['A6']}  {a['B6'][:40]}")
        t.at(11, 10, 69)
        if t.getal("SCHRAPPEN (JA=1) : ", 2, "") == 1:
            lijst.artikels[p3] = None
            d.bewaar_lijst(lijst, f"lijn {p3} ({a['A6']}) geschrapt (LIJSTIN0 job 3)")
            t.at(11, 10, 69).p("GESCHRAPT IN DE WERKKOPIE")


def bijvoegen(t, d):
    kop(t, "BIJVOEGEN NIEUWE LIJN")
    lijst = vraag_lijst(t, d, 3, 10)
    if lijst is None:
        return
    while True:
        kop(t, "BIJVOEGEN NIEUWE LIJN BIJ LIJST : " + lijst.naam)
        vrij = [i for i in range(1, 45) if lijst.artikels[i] is None]
        if not vrij:
            druk_return(t, "DEZE LIJST HEEFT GEEN LIJNEN MEER VRIJ", 10, 10)
            return
        t.at(2, 2).p(lijst.hoofd["B4"])
        t.at(21, 10, 69)
        p3 = t.getal("LIJNNR BIJ TE VOEGEN", 3, str(vrij[0]), leeg=0)
        if p3 in (0, "ESC"):
            return
        if not isinstance(p3, int) or not 1 <= p3 <= 44:
            continue
        if lijst.artikels[p3] is not None:
            t.at(21, 50).p("LIJN IN GEBRUIK")
            t.invoer(" ", 2)
            continue
        t.at(21, 10, 69)
        a = nieuw_artikel(lijst, p3)
        a["A6"] = veld(t, 5, 2, "TYPE  :", "", "t", 20, 16) or "."
        if a["A6"] == ".":
            continue
        a["B6"] = veld(t, 6, 2, "OMSCHRIJVING :", "", "t", 50, 16)[:50]
        a["A7"] = veld(t, 7, 2, "TYPE LEVERANC:", ".", "t", 20, 16)
        a["P6"][0] = veld(t, 8, 2, "PRIJS (EUR) :", 0, "e", 10, 16)
        a["C7"][3] = veld(t, 9, 2, "BTW CODE :", 3, "i", 1, 16)
        a["C6"][6] = veld(t, 16, 2, "INKOOPCODE :", lijst.hoofd["C4"][6], "c", 8, 16)
        a["C7"][0] = veld(t, 18, 2, "RECUPELCD :", 0, "i", 3, 16)
        a["S6"][0] = veld(t, 14, 40, "STOCK :", 0, "i", 6, 20)
        a["S6"][1] = veld(t, 15, 40, "MINIMUMSTOCK :", 0, "i", 6, 20)
        a["S7"][3] = veld(t, 20, 40, "LEVERANCIERNUMMER :", 0, "i", 5, 20)
        t.at(21, 10, 69)
        if t.getal("LIJN BEWAREN IN DE WERKKOPIE (JA=1) : ", 2, "1") == 1:
            lijst.artikels[p3] = a
            d.bewaar_lijst(lijst, f"lijn {p3} ({a['A6']}) bijgevoegd (LIJSTIN0 job 4)")
