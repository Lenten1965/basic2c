"""
Taak 26 - UITPRINTEN LIJSTWIJZIGINGEN (LIJCH0, D52 nr 9, 26/07/05).

Per lijst (groep of afzonderlijk) alle artikels waarvan de wijzigingsvlag H = INT(C7(7)/100)
niet 0 of 2 is (1 = gewijzigd, 3 = nieuw, ...), met de prijs incl. BTW en recupel volgens de
laatste prijscode-positie van de lijst met soort 1 (X2), de stock ST1/ST2/ST3 (S6(1), S6(7), S6(13))
en de vlaggen:  R/G = winstmarge kleiner/groter dan het lijsthoofd,  E = einde reeks.
NIET overgenomen (schrijft): het "bezet" zetten van lijst/artikel en het terugzetten van de
wijzigingsvlag na het laatste exemplaar (regels 1590-1640 en 1910-1940). Deze versie leest alleen.
"""
from ..gemeen import COND_AAN, COND_UIT, SO, Rapport, druk_return, kies_uitvoer, lever_af, pu, titel, vraag_lijsten
from ..prijzen import Rekenaar, artikel_codes

P1 = " #####!##!####################!#################################################!###,###,###.##!### !###!###!##"
STREEP = "*" * 112


def _x2(lijst):
    """Regel 2180: X2 = laatste positie 1..6 met prijscode 1."""
    x2 = 1
    for x, k in enumerate(lijst.lijstcodes, 1):
        if k == 1:
            x2 = x
    return x2


def maak(d, namen):
    rek = Rekenaar(d, d.datum)
    rap = Rapport("lijstwijzigingen", liggend=False)  # LIJCH0 0900: LS01$=" " = staand A4, 1740 condensed
    datum = int(d.datum.strftime("%d%m%y"))
    aantal = 0
    for naam in namen:
        lijst = d.lijst(naam)
        if lijst is None:
            continue
        x2 = _x2(lijst)
        c1 = lijst.coef(x2) / (lijst.coef(7) or 1)
        for i, a in lijst.gevuld():
            c7 = a["C7"][6]
            h = c7 // 100
            if h in (0, 2):
                continue
            if not rap.regels:
                rap.p(f"{SO}LIJST ARTIKELWIJZIGINGEN - DAT :{datum}")
                rap.p("")
                rap.p("RECUPELBIJDRAGE INBEGREPEN")
                rap.p("")
                rap.p(COND_AAN + pu(P1, "LIJST", "NR.", "TYPE", "OMSCHRIJVING", "PRIJS INCL  E", "ST1", "ST2", "ST3"))
                rap.p(STREEP)
            c = artikel_codes(a)
            vlag = [" ", " "]
            if c["status"] == 1:
                vlag[1] = "E"
            c0 = (a["C6"][x2 - 1] / 10 ** 5) / ((a["C6"][6] / 10 ** 5) or 1)
            if c0 < c1:
                vlag[0] = "R"
            if c0 > c1:
                vlag[0] = "G"
            pr = rek.prijs(lijst, a, x2)
            rap.p(pu(P1, lijst.hoofd["A4"], c7 % 100, a["A6"], a["B6"], pr.incl,
                     a["S6"][0], a["S6"][6], a["S6"][12], "".join(vlag)))
            aantal += 1
    if rap.regels:
        rap.p(STREEP + COND_UIT)
        rap.blad()
    return rap, aantal


def start(t, d):
    while True:
        t.cls()
        titel(t, "UITPRINTEN VAN DE LIJSTWIJZIGINGEN")
        t.at(21, 10).p("ALLEEN LEZEN: de wijzigingsvlaggen worden NIET teruggezet")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        namen = vraag_lijsten(t, d, rij=16)
        if not namen:
            continue
        t.at(22, 10, 69).p("EVEN GEDULD ...")
        rap, n = maak(d, namen)
        t.at(22, 10, 69)
        if not n:
            druk_return(t, "GEEN GEWIJZIGDE ARTIKELS", 21, 10)
            continue
        lever_af(t, rap, keuze)
