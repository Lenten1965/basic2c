"""
Taak 17 - CONSULTEREN LEV.BON (CONLBN6, D52, "CONSULTEREN/VERBETEREN BONS EURO").

Alleen het consulteren is omgezet:
  1 = BONS            bonhoofd + klant + alle bonlijnen (scherm 1095-1240), totalen per BTW-code
  2 = BONBETALINGEN   alle betalingen uit het kasboek (DISPLAY ALLE BETALINGEN 2685-2775)
Wijzigen van bonlijnen/klant, betalingen inbrengen/verbeteren (2-5) schrijven in de platters en
zitten NIET in deze versie. Leest de kopieën D1D (bonhoofd), D1E (bonlijnen), D1F (kasboek).
"""
from ..gemeen import pu
from . import zoekkl5 as Z5
from .kasverk0 import _kasboek
from .zoekkl08 import E0, bonhoofd, lijnen

IMG_LN = "#### ! #################################################!##,###.##!##,###.##! ##"
FACT_CD = ["Wachten", "Te factureren", "Project", "Waarborg", "-", "Foutief", "Wordt afgeh.",
           "Bon znd fact", "Spec. factuur", "Gefactureerd"]
LIJN = "-" * 80


def betalingen(b):
    """[(datum, bedrag, betaalcd)] uit de kasboekketen B(10), max. 20."""
    if b.get("werk"):
        j, m, d = (int(x) for x in b["werk"]["datum"].split("-"))
        return [(d * 10 ** 4 + m * 100 + j % 100, x["bedrag"], x["code"]) for x in b["werk"]["betalingen"]]
    r, w0 = [], b["B"][10]
    while w0 and len(r) < 20:
        try:
            W = _kasboek(w0)
        except (ValueError, IndexError, TypeError):
            break
        bedrag = W[5] / 100 if W[4] % 10 == 1 else round(W[5] / E0, 2)
        r.append((W[2], bedrag, int((W[4] % 100) / 10)))
        w0 = W[8]
    return r


def _bon(t, m0):
    try:
        b = bonhoofd(m0)
    except (ValueError, IndexError, TypeError):
        b = None
    if b is None or not b["B"][2]:
        t.at(22, 0, 80).p(f"BON {m0} BESTAAT NIET (DRUK RETURN) : ")
        t.invoer(None, 2)
        return None
    if b["offerte"]:
        t.at(22, 10, 69).p("DIT IS EEN OFFERTEBON (DRUK RETURN)")
        t.invoer(None, 2)
        return None
    return b


def _klant(b):
    return Z5._klant(b["B"][6]) if b["B"][6] else None


def toon_bon(t, b):
    B, k = b["B"], _klant(b)
    t.cls()
    t.at(0, 0).p(f"BON NR: {b['nr']}".ljust(16), f"FACT NR: {B[1]}".ljust(16), "BON DATUM:",
                 pu("##,##,##", B[2]), " ")
    if b["fcd"] >= 7:
        t.kleur("geelblok").p(" BON BEHANDELD ").kleur(None)
    t.at(0, 62).p(FACT_CD[b["fcd"]])
    if k:
        N, S = k["N"], k["S"]
        t.at(2, 0).p(f"{k['K']:g}").at(2, 18).p(N[1])
        if k.get("S$", "").strip():
            t.at(2, 50).p("BTW NR   :", k["S$"])
        t.at(3, 18).p(N[2]).at(3, 50).p("TEL NR   : ", Z5.telnr(S[2]))
        t.at(4, 18).p(N[3])
        if B[6] != 4499:
            t.at(4, 50).p("CUM VR JR:", Z5._p(Z5.P1_, k["S1"][3]))
        if N[4].strip() not in (".", "idem", ""):
            t.at(5, 19).p(N[4])
            if B[6] != 4499:
                t.at(5, 50).p("CUM LP JR:", Z5._p(Z5.P1_, k["S1"][4]))
    else:
        t.at(2, 0).p("GEEN KLANT (0)")
    t.at(7, 0).p("VOLGENS BESTELLING VAN : ", b["oms"])
    t.at(8, 0).p(" AANT!       TYPE/OMSCHRIJVING                          !PR/ST  €!PRIJS  €!BTW")
    t.at(9, 0).p(LIJN)
    regels, r1 = [], 0.0
    for ln in lijnen(b):
        L = ln["L"]
        r1 += L[4] * ln["recupel"]
        regels.append(pu(IMG_LN, L[4], ln["tekst"], ln["prijs"], ln["prijs"] * L[4], L[3] % 100))
    if r1:
        regels.append(pu(IMG_LN, " ", "RECUPEL", " ", r1, " "))
    if b["korting"]:
        regels.append(pu(IMG_LN, " ", "KORTING", " ", b["korting"], " "))
    regels.append(pu(IMG_LN, " ", "TOTAAL EXCL. BTW  /  INCL. BTW", b["excl"], b["incl"], " "))
    a = 0
    while True:
        t.wis_rijen(10, 23)
        deel = regels[a:a + 10]
        for i, r in enumerate(deel):
            if a + i == len(regels) - 1:
                t.kleur("olijf")
            t.at(10 + i, 0).p(r)
            t.kleur(None)
        laatste = a + 10 >= len(regels)
        t.at(21, 0, 80)
        v = t.invoer("2=BETALINGEN / " + ("EINDE=RETURN : " if laatste else "VOLGENDE LIJNEN=RETURN / EINDE=0 : "),
                     2).strip().upper()
        if v == "2":
            toon_betalingen(t, b)
            continue
        if v in ("PGUP", "^"):
            a = max(0, a - 10)
            continue
        if laatste or v in ("0", "END", "ESC"):
            return
        a += 10


def toon_betalingen(t, b):
    t.wis_rijen(14, 23)
    k = _klant(b)
    bet = betalingen(b)
    tot = sum(x for _, x, c in bet if c != 4)
    t.at(14, 0).p(f"Bnr:{b['nr']}").at(14, 15).p(k["N"][1] if k else ".")
    t.at(14, 50).p("T:", f"{b['incl']:8.2f}").at(14, 65).p("B:", f"{tot:8.2f}")
    if not bet:
        t.at(19, 10).p(f" NOG GEEN BETALINGEN BIJ BON {b['nr']}")
    for i, (d, x, c) in enumerate(bet[:6]):
        r = 16 + i
        t.at(r, 0).p(f"BETALING {i + 1}:").at(r, 15).p("dat : ", pu("##,##,##", d) if d else "0")
        t.at(r, 35).p(f"bet bedr : {x:.2f} €").at(r, 60).p(f"bet code : {c}")
    if b["fcd"] == 9:
        t.at(22, 0).p(f"BON : {b['nr']} REEDS GEFACTUREERD")
    elif abs(tot - b["incl"]) <= .05:
        t.at(22, 0).p(f"BON : {b['nr']} VOLLEDIG BETAALD")
    t.at(23, 0, 80)
    t.invoer("DRUK RETURN : ", 2)


def start(t, d):
    while True:
        t.cls()
        t.at(1, 10).p("CONSULTEREN VAN Y2K BONS - KASBOEKINGEN  - ALAIN -")
        t.box(8, 40, 3, 7)
        t.at(4, 10).p("BONS                     = 1")
        t.at(5, 10).p("BONBETALINGEN            = 2")
        t.at(6, 10).kleur("grijs").p("VERBETEREN BONBETALINGEN = 3")
        t.at(7, 10).p("BON GROEPSBETALING       = 4")
        t.at(8, 10).p("ANDERE KASVERRICHTINGEN  = 5").kleur(None)
        t.at(10, 10, 69)
        v = t.invoer("EINDE = 0 : ", 2).strip()
        if v in ("0", "", "END", "ESC"):
            return
        if v in ("3", "4", "5"):
            t.at(12, 10).kleur("geelblok").p("ALLEEN CONSULTEREN IN DEZE VERSIE (DRUK RETURN)").kleur(None)
            t.invoer(None, 2)
            continue
        if v not in ("1", "2"):
            continue
        while True:
            t.at(12, 0, 79)
            m0 = t.invoer("BONNR (0=EINDE) : ", 7).strip()
            if not m0.isdigit() or int(m0) == 0:
                break
            b = _bon(t, int(m0))
            if b is None:
                continue
            if v == "1":
                toon_bon(t, b)
                t.cls()
                t.at(1, 10).p("CONSULTEREN VAN Y2K BONS - KASBOEKINGEN  - ALAIN -")
            else:
                toon_betalingen(t, b)
