"""
Taak 1 - PRIJSLIJSTEN (PRIJSLS2, D52 nr 6, 26/07/05).

Jobs zoals op de Wang:
  1 = prijslijst (per prijscode van de lijst)      2 = promotie / special deal lijst
  3 = einde reekslijst                             5 = netto lijsten
  7 = export voor Excel (typenr;omschrijving;excl;incl)
  4 (Siemens personeel) stond op de Wang al uit; 6 (SONOS rapport) is niet omgezet.
De prijsberekening volgt regels 4800-5480 (zie wang/prijzen.py).
"""
from ..data import NAMEN_PRIJSCD
from ..gemeen import (COND_AAN, COND_UIT, LIJN, SO, Rapport, druk_return, kies_uitvoer, lever_af, pu, vraag_lijsten, wdatum)
from ..prijzen import Rekenaar, artikel_codes

P1 = "##!#####################!##################################################!##,###.##!##,###.##!# ###"
P2 = "##!#####################!##################################################!##,###.##!##,###.##!#.###"
P3 = "##!#####################!##################################################!##,###.##!#!##,###.##!##,###.##!#"
P4 = " ## #################### ################################################## ##,###.## -###"


def _promo(lijst, a):
    """C$='*': het artikel wijkt af van de prijscodes van het lijsthoofd of heeft een oude lijstprijs."""
    return any(lijst.hoofd["C4"][i] != a["C6"][i] for i in range(6)) or a["P6"][1] != 0


def start(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN PRIJS - , PROMOTIE - EN EINDE REEKSLIJSTEN")
        t.at(3, 10).p("1 = PRIJSLIJST (7= VR export EXCEL en bij CD3=excl. RECUPEL)")
        t.at(4, 10).p("2 = PROMOTIE/SPECIAL DEAL LIJST")
        t.at(5, 10).p("3 = EINDE REEKSLIJST")
        t.at(6, 10).p("4 = SIEMENS PERSONEEL")
        t.at(7, 10).p("5 = NETTO LIJSTEN")
        t.at(8, 10).p("6 = SONOS RAPPORT")
        t.at(10, 10, 320).p("EINDE = 0")
        t.at(10, 60)
        a3 = t.getal("WELKE JOB : ", 2)
        if a3 in (0, "ESC"):
            return
        if a3 == 4:
            continue
        if a3 == 6:
            druk_return(t, "SONOS RAPPORT IS NIET OMGEZET", 21, 10)
            continue
        if a3 not in (1, 2, 3, 5, 7):
            continue
        a03, einddatum = 2, ""
        if a3 == 2:
            t.at(14, 10, 69)
            einddatum = t.invoer("EINDDATUM PROMOTIE (DDMMJJ) : ", 6)
            t.at(15, 10, 69)
            a03 = t.getal("PROMOTIE=2 / SPECIAL DEAL=1 / EINDE=0 : ", 2, "2")
            if a03 == 0:
                continue
        c0 = 0
        if a3 in (1, 2, 3, 7):
            t.at(14 if a3 != 2 else 16, 5, 180)
            c0 = t.getal("ALLE PRIJSCODEN=RETURN / PRIJSCODE-NR : ", 2, "", leeg=0)
        namen = vraag_lijsten(t, d, rij=17 if a3 == 2 else 16)
        if not namen:
            continue
        keuze = 2 if a3 == 7 else kies_uitvoer(t, 1, 0)
        if keuze == 0:
            continue
        maak(t, d, a3, a03, c0, namen, keuze, einddatum)


def maak(t, d, a3, a03, c0, namen, keuze, einddatum):
    rek = Rekenaar(d, d.datum)
    # global5 drukt op staand A4 (LC$=" ", geen /LC): kop in expanded print, de tabel condensed
    rap = Rapport({1: "prijslijst", 2: "promotielijst", 3: "einde_reeks", 5: "netto_lijst", 7: "prijslijst_excel"}[a3],
                  liggend=False)
    csv_regels = []
    t.at(20, 10, 69).p("UITPRINTEN VAN LIJST : ")
    for naam in namen:
        lijst = d.lijst(naam)
        t.at(20, 33, 10).p(naam)
        if lijst is None:
            continue
        K = lijst.lijstcodes
        if c0:
            posities = [x for x in range(1, 7) if K[x - 1] == c0][:1]
        elif a3 in (2, 3):
            posities = [x for x in range(1, 5) if K[x - 1]]
        elif a3 == 5:
            posities = [1]
        else:
            posities = [x for x in range(1, 7) if K[x - 1]]
        for x1 in posities:
            k = K[x1 - 1]
            naam_cd = NAMEN_PRIJSCD[k - 1] if 1 <= k <= 9 else f"PRIJSCODE {k}"
            regels = []
            for i, a in lijst.gevuld():
                c = artikel_codes(a)
                pr = rek.prijs(lijst, a, x1)
                promo = _promo(lijst, a)
                if a3 == 2:
                    if a03 == 1 and c["status"] != 4:
                        continue
                    if a03 == 2 and not promo:
                        continue
                if a3 == 3 and not (c["status"] == 1 and (a["S6"][0] or a["S6"][6] or a["S6"][12])):
                    continue
                regels.append((i, a, c, pr, promo))
            if not regels:
                continue
            if a3 == 7:
                for i, a, c, pr, promo in regels:
                    oms = a["B6"].replace(";", " ")
                    excl = pr.excl - (pr.recupel if c0 == 3 else 0)
                    f = lambda v: f"{v:.2f}".replace(".", ",")  # noqa: E731
                    csv_regels.append(";".join([a["A6"], oms, f(excl), "" if c0 == 3 else f(pr.incl)]))
                continue
            if a3 in (2, 3):
                kop = "PROMOTIELIJST" if (a3 == 2 and a03 == 2) else ("SPECIAL DEAL" if a3 == 2 else "EINDE REEKS MATERIAAL")
                rap.p(f"{kop}   {lijst.hoofd['A4']}  {lijst.hoofd['B4']}")
                rap.p(f"{'':40}{naam_cd}" + (", incl. BTW" if k == 1 else ", excl. BTW"))
                rap.p("")
                rap.p("LIJN:")
                for i, a, c, pr, promo in regels:
                    rap.p(pu(P4, c["lijn"] or i, a["A6"], a["B6"], pr.incl if k == 1 else pr.excl, a["S6"][0]))
                if a3 == 2 and einddatum:
                    rap.p("")
                    rap.p(f"        Deze promotie blijft geldig tot : {einddatum[:2]}/{einddatum[2:4]}/{einddatum[4:]}")
                rap.blad()
                continue
            # 1 = prijslijst, 5 = netto lijst
            rap.p(f"{SO}{lijst.hoofd['A4']}  {lijst.hoofd['B4']}")
            if a3 == 5:
                rap.p("")
                rap.p(f"{'NETTO- & LIJSTPRIJS ZIJN EXCLUSIEF BTW':<65}{wdatum(d.datum)}")
                rap.p("VERKOOPPRIJS IS INCLUSIEF BTW & RECUPEL")
                rap.p("")
                rap.p("C * = VASTE PRIJS")
                rap.p(COND_AAN + LIJN[:109])
                rap.p(pu(P3, "NR", "TYPE", "OMSCHRIJVING", "NETTO PRS", "C", "LIJST PRS", "VERKOOP PRS", "C"))
            else:
                code = (d.datum.year % 100) * 10000 + int(round(lijst.coef(x1) * 1000)) + k
                rap.p("")
                rap.p(f"CODE:{code:<25}{naam_cd:<35}{wdatum(d.datum)}")
                rap.p("")
                if lijst.hoofd["C5"][1] == 2 and k == 7:
                    rap.p("VERMELDE PRIJZEN ZIJN INCLUSIEF PLAATSING")
                elif lijst.met_toeslag != 1:
                    rap.p("VERMELDE PRIJZEN ZIJN INCLUSIEF RECUPELBIJDRAGE")
                rap.p("")
                breed = 101 if lijst.met_toeslag == 1 else 97
                rap.p(COND_AAN + LIJN[:breed])
                if lijst.met_toeslag == 1:
                    rap.p(pu(P2, "NR", "TYPE", "OMSCHRIJVING", "EXCL BTW", "INCL BTW", "TOESL"))
                else:
                    rap.p(pu(P1, "NR", "TYPE", "OMSCHRIJVING", "EXCL BTW", "INCL BTW", "BTW"))
            rap.p(LIJN[:109 if a3 == 5 else 97])
            n = 0
            for i, a, c, pr, promo in regels:
                a2 = a["A6"][:20].ljust(20) + ("*" if promo else " ")
                b2 = a["B6"]
                if a3 == 5:
                    if c["status"] == 1:
                        b2 = b2[:49].ljust(49) + "E"
                    ink, vast = rek.inkoop(lijst, a)
                    lp = lijst.bedrag(a["P6"][0])
                    p1 = rek.prijs(lijst, a, 1)
                    rap.p(pu(P3, c["lijn"] or i, a2, b2, ink, "*" if vast else " ", lp, p1.incl,
                             "*" if a["P6"][3] else " "))
                else:
                    c0x = a["C6"][x1 - 1] / 10 ** 5
                    c07 = a["C6"][6] / 10 ** 5 or 1
                    c1x = lijst.coef(x1)
                    c17 = lijst.coef(7) or 1
                    marge = "   "
                    if c0x / c07 < c1x / c17:
                        marge = "R  "
                    elif c0x / c07 > c1x / c17:
                        marge = "G  "
                    if pr.expliciet:
                        marge = marge[0] + "* "
                    if lijst.met_toeslag == 1:
                        tsl = d.toeslag[c["toeslag"] - 1] if 1 <= c["toeslag"] <= 55 else 1
                        rap.p(pu(P2, c["lijn"] or i, a2, b2, pr.excl, pr.incl, tsl))
                    else:
                        rap.p(pu(P1, c["lijn"] or i, a2, b2, pr.excl, pr.incl, c["btw"], marge))
                n += 1
                if n % 5 == 0:
                    rap.p(" " * (109 if a3 == 5 else 97))
            rap.p(LIJN[:109 if a3 == 5 else 97] + COND_UIT)
            rap.blad()
    if a3 == 7:
        if not csv_regels:
            druk_return(t, "GEEN ARTIKELS GEVONDEN", 21, 10)
            return
        lever_af(t, rap, 2, "csv", "\n".join(csv_regels) + "\n")
    else:
        lever_af(t, rap, keuze)
