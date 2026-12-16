"""
Taak 2 - STOCKLIJSTEN (STOCKLS0, D52 nr 5, 26/07/05).

  1 = stocklijsten   2 = in bestelling   3 = te bestellen
Te bestellen (regels 2050-2100): stock 1 + in bestelling < minimumstock ->
  B = min - stock - in bestelling (negatieve stock telt mee), minstens de verpakking S6(18).
Inkoopprijs P = nettoprijs P6(5) of lijstprijs x inkoopcode C6(7) (regel 2330).
"""
from ..gemeen import COND_AAN, COND_UIT, LIJN, SO, Rapport, ddmmjj_naar_tekst, kies_uitvoer, lever_af, pu, vraag_lijsten, wdatum
from ..prijzen import artikel_codes, wround

IMG = "##!####################!##################################################!##,###.##!#!-####!####!####!######!########!######!-#####!-#####!##,###.##!#"
KOP = ("NR", "TYPE", "OMSCHRIJVING", "LSTPRS E", "B", "MAG1", "MIN1", "IN B", "BEST D", "BEST CD", "LEV",
       "OMZ LJ", "OMZ VJ", "INK PRS", "*")


def te_bestellen(a):
    stock, mini, inb = a["S6"][0], a["S6"][1], a["S7"][0]
    if stock + inb >= mini:
        return 0
    b = mini + abs(stock) - inb if stock < 0 else mini - stock - inb
    return max(b, a["S6"][17])


def start(t, d):
    while True:
        t.cls()
        t.at(0, 5).p("UITPRINTEN VAN STOCKLIJSTEN / BESTELLIJSTEN / LIJST TE BESTELLEN ARTIKELEN")
        t.at(4, 10).p("3 = TE BESTELLEN")
        t.at(5, 10).p("2 = IN BESTELLING")
        t.at(6, 10).p("1 = STOCKLIJSTEN")
        t.at(8, 10).p("0 = EINDE")
        t.at(8, 50)
        a = t.getal("WELKE JOB : ", 2)
        if a in (0, "ESC"):
            return
        if a not in (1, 2, 3):
            continue
        namen = vraag_lijsten(t, d, rij=12, kol=10)
        if not namen:
            continue
        keuze = kies_uitvoer(t, 1, 0)
        if keuze == 0:
            continue
        maak(t, d, a, namen, keuze)


def maak(t, d, a_job, namen, keuze):
    rap = Rapport({1: "stocklijst", 2: "in_bestelling", 3: "te_bestellen"}[a_job], liggend=True)  # STOCKLS0: /f=0 /LC
    t.at(18, 10, 60).p("LIJST : ")
    tot_stock = tot_inb = tot_best = 0.0
    if a_job != 1:
        rap.p(SO + ("LIJST VAN ARTIKELS IN BESTELLING OP " + wdatum(d.datum) if a_job == 2
                    else "LIJST VAN TE BESTELLEN ARTIKELEN OP " + wdatum(d.datum)))
        rap.p(f" VAN LIJST NR {namen[0]} TOT {namen[-1]}")
        rap.p("")
        rap.p(COND_AAN + LIJN[:len(pu(IMG, *KOP))])
        rap.p(pu(IMG, *KOP))
        rap.p(LIJN[:len(pu(IMG, *KOP))])
    for naam in namen:
        lijst = d.lijst(naam)
        t.at(18, 18, 10).p(naam)
        if lijst is None:
            continue
        if a_job == 1:
            # 1840-1950: expanded print (SO geldt tot het einde van de regel), daarna condensed
            rap.p(f"{SO}  STOCKLIJST OPGEMAAKT OP {wdatum(d.datum)}")
            rap.p("")
            rap.p(f"{SO}  LIJSTNR:{lijst.hoofd['A4']}  {lijst.hoofd['B4']}")
            rap.p("")
            rap.p(COND_AAN + LIJN[:len(pu(IMG, *KOP))])
            rap.p(pu(IMG, *KOP))
            rap.p(LIJN[:len(pu(IMG, *KOP))])
        sw = iw = bw = 0.0
        n = 0
        for i, a in lijst.gevuld():
            c = artikel_codes(a)
            if a_job == 2 and a["S7"][0] == 0:
                continue
            b = te_bestellen(a)
            if a_job == 3 and b == 0:
                continue
            lp = lijst.bedrag(a["P6"][0])
            ink = lijst.bedrag(a["P6"][4]) if a["P6"][4] else wround(lp * a["C6"][6] / 10 ** 5, 2)
            oms = a["B6"]
            if c["status"] == 1:
                oms = oms[:49].ljust(49) + "E"
            rap.p(pu(IMG, c["lijn"] or i, a["A6"], oms, lp, c["btw"], a["S6"][0], a["S6"][1], a["S7"][0],
                     ddmmjj_naar_tekst(a["S7"][1]), a["S7"][2], a["S7"][3], a["S6"][2], a["S6"][3], ink,
                     "*" if b else " "))
            sw += a["S6"][0] * ink
            iw += a["S7"][0] * ink
            bw += b * ink
            n += 1
            if n % 5 == 0:
                rap.p("")
        if a_job == 1:
            rap.p(LIJN[:len(pu(IMG, *KOP))])
            rap.p(f"  REELE STOCK (INKOOPWAARDE, NEG. STOCK AFGETROKKEN) : {sw:14,.2f} EUR")
            rap.p(f"  IN BESTELLING                                     : {iw:14,.2f} EUR")
            rap.p(f"  TE BESTELLEN (* = ONDER MINIMUMSTOCK)              : {bw:14,.2f} EUR" + COND_UIT)
            rap.blad()
        tot_stock += sw
        tot_inb += iw
        tot_best += bw
    if a_job != 1:
        rap.p(LIJN[:len(pu(IMG, *KOP))])
        if a_job == 2:
            rap.p(f"  TOTAAL BEDRAG IN BESTELLING : {tot_inb:14,.2f} EUR")
        else:
            rap.p(f"  TOTAAL BEDRAG TE BESTELLEN  : {tot_best:14,.2f} EUR")
        rap.p(COND_UIT)
    lever_af(t, rap, keuze)
