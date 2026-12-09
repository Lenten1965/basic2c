"""
Taak 23 - UITPRINTEN KASVERKOPEN (KASVERK0, D52, "AFSLUITBON VAN KASVERKOPEN", 26/05/05).

Per toonzaal/afdeling een stuurbestand op D1D (T1AFILE, T2AFILE, T3AFILE, WEKLIENT, KLIENTD, T1GFILE):
A2(34) = eerste vrije bonlijn, A2(35)-48 = eerste lijn van de nog niet afgesloten kasverkopen.
Is er iets ingebracht, dan wordt de lijst van de nog niet afgesloten kasverkopen afgedrukt
(klant 4499, bonlijnen D1E, betalingen uit het kasboek D1F) zoals regels 1090-1890 met
"LN NIET AFGESL.KASVERKN".
NIET overgenomen (schrijft): het afsluiten van de bon (keuze 2: bonhoofd, klant, bonlijnen, kasboek)
en het "bezet" zetten van het stuurbestand (A2(55)). Alles alleen lezen uit de kopieën.
"""
import datetime as dt

from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu
from ..platters import open_platter
from ..relaties import dc, relatie
from ..wangbestand import tekst, unpack

E0 = 40.3399
BESTANDEN = {1: "T1AFILE", 2: "T2AFILE", 3: "T3AFILE", 4: "WEKLIENT", 5: "KLIENTD", 6: "T1GFILE"}
P1_ = "     #####! ########################################## ! ##,###.##! ##,###.##!#"
P3_ = "                              ########  ################      ####  !#,###.##!"
KOP_ = "     BTW NR: ###,###,###      BON NR:#####      BRUGGE: ##,##,##"


def _btw():
    v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
    return v[:50] + [0.0] * (50 - len(v[:50]))


def _bonlijn(f6):
    w, _ = open_platter("D1E").waarden(int(f6) // 2 + 1000)
    b = w[int(f6) % 2]
    return [None] + unpack(b[:48], 8), tekst(b[48:119])


def _kasboek(w8):
    w, _ = open_platter("D1F").waarden(int(w8) // 5 + 1000)
    return [None] + unpack(w[int(w8) % 5], 10)


def bon(start, eind, titel="LN NIET AFGESL.KASVERKN", bonnr=0):
    """Regels 1140-1890: de kasverkoopbon als lijst tekstregels."""
    k = relatie(4499) or {"N": [None, "", "", "", ""], "S": [None, 0]}
    vandaag = int(f"{dt.date.today():%d%m%y}")
    r = []
    r.append(" " * 47 + f" klient nr: 4499")
    r.append(" " * 47 + k["N"][1])
    r.append((" " * 12 + k["N"][4]).ljust(47) + k["N"][2][3:29])
    r.append(" " * 47 + k["N"][3][:29])
    r += ["", ""]
    r.append(pu(KOP_, k["S"][1], bonnr, vandaag))
    r.append("")
    r.append("     VOOR LEVERING VOLGENS BON NR OF BEST VAN: " + titel)
    r.append("     " + "*" * 74)
    r.append(pu(P1_, "AANT", "OMSCHRIJVING", "PR/ST   E", "PRIJS   E", "C"))
    r.append("     " + "*" * 74)
    E, E2 = [0.0] * 10, [0.0] * 10
    w1 = []
    f6 = start
    e6 = None
    for _ in range(5000):
        L, oms = _bonlijn(f6)
        if L[1]:
            w1.append(L[1])
        e9 = L[3] // 10 ** 7
        if e6 is None:
            e6 = e9
        l6, l8 = L[6], L[8]
        if e6 == 1:
            l6, l8 = l6 / 100, l8 / 100
        else:
            l6, l8 = round(l6 / E0, 2), round(l8 / E0, 2)
        l3 = L[3] % 100 or 3
        e = round(L[4] * l6, 2)
        rr = round(L[4] * l8, 2)
        E[l3] += e
        E2[l3] += rr
        r.append(pu(P1_, L[4], oms, l6, e, l3))
        if L[2] == 0 or L[2] >= eind:
            break
        f6 = L[2]
    r1 = sum(E2[1:10])
    if r1:
        r.append(pu(P1_, 1, "/RECUPEL BIJDRAGE", r1, r1, 9))
    btw = _btw()
    E = [a + b for a, b in zip(E, E2)]
    e8 = sum(E[1:9])
    b8 = sum(round(E[i] * btw[i - 1], 2) for i in range(1, 9))  # B9 = 1 (na 1996)
    t8 = b8 + e8
    r.append("")
    r.append(" " * 67 + "-" * 10)
    r.append(pu(P3_, "*", "EXCL BTW", "EURO", e8))
    r.append(pu(P3_, "*", "BTW", "EURO", b8))
    r.append(" " * 67 + "-" * 10)
    r.append(pu(P3_, "*", "TOTAAL", "EURO", t8))
    r.append(" " * 67 + "*" * 10)
    t1 = 0.0
    for w8 in w1:  # OPHALEN VAN ALLE KASBOEKLIJNEN BIJ EEN BON (1940)
        for _ in range(500):
            W = _kasboek(w8)
            w4 = W[4] % 100 // 10
            if 0 < w4 <= 5 and w4 != 4:
                t1 += W[5] / 100 if W[4] % 10 == 1 else round(W[5] / E0, 2)
            if not W[8]:
                break
            w8 = W[8]
    r.append(pu(P3_, "*", "BETAALD", "EURO", t1))
    r.append(pu(P3_, "*", "SALDO", "EURO", t8 - t1))
    r.append(" " * 67 + "*" * 10)
    r.append("\f")
    return r


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("UITPRINTEN Y2K BON KASVERKOPEN  - ALAIN -  ")
        t.at(6, 10).p("6 = TEST EUROBON")
        t.at(7, 10).p("5 = DEPAGAS       ")
        t.at(8, 10).p("4 = DEPANNAGE WIT (S)")
        t.at(9, 10).p("3 = TOONZAAL 3 (MX)")
        t.at(10, 10).p("2 = TOONZAAL 2 (M)")
        t.at(11, 10).p("1 = TOONZAAL 1 (NIET IN GEBRUIK)")
        t.at(13, 10).p("0 = EINDE")
        t.at(15, 10)
        s2 = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if s2 not in BESTANDEN:
            return
        naam = BESTANDEN[s2]
        a2 = [None] + dc("D1D", naam)[:55]
        t.cls()
        t.at(0, 10).p("UITPRINTEN KASVERKOPEN")
        if a2[55] and a2[55] != 1:
            t.at(19, 10, 69).p(f"(BESTAND {naam} IS OP DE WANG IN GEBRUIK DOOR TERMINAL {int(a2[55])})")
        eerste, vrij = int(a2[35]) - 48, int(a2[34])
        if vrij == eerste:
            druk_return(t, "GEEN KASVERKOPEN INGEBRACHT", 22, 10)
            continue
        t.at(20, 0)
        if t.invoer("BON KASVERKOPEN NOG NIET AFGESLOTEN (DRUK RETURN / 0=EINDE) : ", 2).strip() == "0":
            continue
        t.at(21, 0, 80)
        y = t.getal("BON KASVERKOPEN AFSLUITEN=2 / NEE=1 / EINDE=0 : ", 2, "", leeg=0)
        if y == 2:
            druk_return(t, "AFSLUITEN: NIET IN DEZE VERSIE (ALLEEN LEZEN) - ENKEL AFDRUK", 22, 0)
        elif y != 1:
            continue
        keuze = kies_uitvoer(t, 2, 30)
        if not keuze:
            continue
        r = Rapport(f"KASVERKOPEN_{naam}", formulier=2)  # KASVERK0: /f=2
        for rg in bon(eerste, vrij):
            r.p(rg)
        lever_af(t, r, keuze)
