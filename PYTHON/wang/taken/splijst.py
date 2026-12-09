"""
Taak 9 - STOCKLIJSTEN SPEC. (SPLIJST0, "SPECIAAL VERBETEREN/SCHRAPPEN STOCKLIJSTEN", D52 nr 19) - OP DE WERKKOPIE.

  1 = lijsten schrappen   2 = lijsten verbeteren (ruwe velden, zonder controles)   3 = lijsten herbenoemen
Zoals op de Wang: "LIJSTEN WIJZIGEN ZONDER CONTROLES !!!". Alles gaat naar PYTHON\\werkkopie.
"""
from ..gemeen import druk_return, normaliseer_lijst
from .werk import kop, veld

ARR_ART = {"P6": 6, "C6": 8, "S6": 18, "S7": 6, "C7": 7}
ARR_HFD = {"C4": 8, "S4": 18, "S5": 6, "C5": 7}


def start(t, d):
    while True:
        kop(t, "")
        t.at(2, 10).p("LIJSTEN WIJZIGEN ZONDER CONTROLES !!!")
        t.at(10, 10).p("LIJSTEN SCHRAPPEN   = 1")
        t.at(11, 10).p("LIJSTEN VERBETEREN  = 2")
        t.at(12, 10).p("LIJSTEN HERBENOEMEN = 3")
        t.at(15, 10)
        y = t.getal("WELKE JOB (EINDE=0) : ", 2)
        if y in (0, "ESC"):
            return
        if y not in (1, 2, 3):
            continue
        while True:
            kop(t, "")
            t.at(2, 0)
            n0 = t.invoer("GEEF LIJSTNAAM : ", 4)
            if n0 in ("", "0", "ESC"):
                break
            n0 = normaliseer_lijst(n0)
            lijst = d.lijst(n0)
            if lijst is None:
                druk_return(t, f"LIJST : {n0} NIET GEVONDEN", 21, 10)
                continue
            [schrappen, verbeteren, herbenoemen][y - 1](t, d, lijst)


def schrappen(t, d, lijst):
    t.at(8, 10).p("LIJSTNR : ", lijst.hoofd["A4"])
    t.at(10, 10).p(lijst.hoofd["B4"])
    t.at(12, 10)
    if t.getal("DEZE LIJST SCHRAPPEN (JA = 1) :", 2, "") != 1:
        return
    s1 = sum(1 for _ in lijst.gevuld())
    if s1:
        t.at(14, 10).p(f"LIJST : {lijst.naam} BEVAT NOG {s1} ARTIKELS")
        t.at(16, 10)
        if t.getal("LIJST TOCH SCHRAPPEN (JA = 1 / NEE = RETURN): ", 2, "", leeg=0) != 1:
            return
    namen = d.lijstnamen()
    namen.remove(lijst.naam)
    namen.append(".")
    d.bewaar_lijstnamen(namen)
    d.schrap_werkbestand(lijst.naam)
    d.log(f"{lijst.naam}: lijst geschrapt uit LIJSTEN (SPLIJST0 job 1), {s1} artikels")
    druk_return(t, f"LIJST {lijst.naam} GESCHRAPT IN DE WERKKOPIE", 20, 10)


def verbeteren(t, d, lijst):
    while True:
        kop(t, f"VERBETEREN LIJST {lijst.naam} - ZONDER CONTROLES")
        t.at(2, 0)
        n = t.getal("GEEF LIJNNR (99=END / 0=LIJSTHOOFD) : ", 3)
        if n in (99, "ESC"):
            return
        if n == 0:
            h = lijst.hoofd
            h["A4"] = veld(t, 4, 0, "Nieuw Lijst nr :", h["A4"], "t", 4, 26)
            h["B4"] = veld(t, 5, 0, "Nieuw Lijst omschrijving :", h["B4"], "t", 50, 26)[:50]
            arrays(t, h, ARR_HFD)
            d.bewaar_lijst(lijst, "lijsthoofd verbeterd (SPLIJST0 job 2)")
            continue
        if not isinstance(n, int) or not 1 <= n <= 44:
            continue
        a = lijst.artikels[n]
        if a is None:
            t.at(4, 0).p("LIJN IS LEEG")
            t.invoer(" (DRUK RETURN) ", 2)
            continue
        a["A6"] = veld(t, 4, 0, "Nieuw type  nr :", a["A6"], "t", 20, 22)
        a["A7"] = veld(t, 5, 0, "Nieuw typenr leverc :", a["A7"], "t", 20, 22)
        a["B6"] = veld(t, 6, 0, "Nieuw omschrijving :", a["B6"], "t", 50, 22)[:50]
        arrays(t, a, ARR_ART)
        d.bewaar_lijst(lijst, f"lijn {n} verbeterd (SPLIJST0 job 2)")


def arrays(t, rec, velden):
    """'P6() WIJZ = NR (NEE = 0)': element per element aanpassen, ruwe waarden zoals op schijf."""
    r = 8
    for naam, n in velden.items():
        while True:
            t.at(r, 0, 80 * (22 - r))
            t.at(r, 0).p(f"{naam}() = " + " ".join(str(x) for x in rec[naam])[:68])
            t.at(r + 1, 0)
            nr = t.getal(f"{naam}() WIJZ = NR (NEE = 0): ", 3, "", leeg=0)
            if nr in (0, "ESC"):
                break
            if isinstance(nr, int) and 1 <= nr <= n:
                rec[naam][nr - 1] = veld(t, r + 2, 0, f"{naam}({nr}) :", rec[naam][nr - 1], "i", 14, 12)
        r = min(r + 3, 17)


def herbenoemen(t, d, lijst):
    t.at(8, 10).p("LIJSTNR : ", lijst.hoofd["A4"])
    t.at(10, 10).p(lijst.hoofd["B4"])
    t.at(12, 10)
    if t.getal("DEZE LIJST HERBENOEMEN (JA = 1) :", 2, "") != 1:
        return
    namen = d.lijstnamen()
    while True:
        t.at(14, 10, 60)
        n1 = t.invoer("GEEF NIEUWE LIJSTNAAM : ", 4).strip().upper()
        if n1 in ("", "ESC"):
            return
        if len(n1) != 4 or " " in n1:
            continue
        if n1 in namen:
            t.at(21, 10, 60).p(f"LIJST : {n1} BESTAAT REEDS")
            continue
        break
    oud = lijst.naam
    namen[namen.index(oud)] = n1
    namen.sort(key=lambda x: (x == ".", x))
    lijst.naam = n1
    lijst.hoofd["A4"] = n1
    d.bewaar_lijstnamen(namen)
    d.schrap_werkbestand(oud)
    d.bewaar_lijst(lijst, f"herbenoemd van {oud} (SPLIJST0 job 3)")
    druk_return(t, f"LIJST {oud} HERBENOEMD TOT {n1} IN DE WERKKOPIE", 20, 10)
