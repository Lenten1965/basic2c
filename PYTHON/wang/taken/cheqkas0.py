r"""
Taak 25 - KASBOEK (CHEQKAS0, D52, "LIJST VAN NIET GEFACT.BONS/KASVERRICHT./CHEQUELIJST").

Afdeling (stuurbestand A2() op D1D) kiezen, dan:
  1 = LIJST NIET BEHANDELDE BONS: alle lev.bons A2(1)..A2(2) met de gevraagde factuurcode (720-1310)
  2 = LIJST KASVERRICHTINGEN: kasboek D1F van A2(13) tot A2(12)-1, verdeeld over de kolommen
      kas/cheque/betaalkaart/Sum Up/te factureren... en per BTW-code (1330-4010). Alleen VOORLOPIG:
      definitief afsluiten (A2(13), klantkaarten) schrijft en zit er niet in.
  3 = LIJST CHEQUES: niet omgezet
  4 = LIJST BONS NOG AF TE HALEN (factuurcode 6) / 5 = LIJST OFFERTES (afhaalcode 9) (7970-8760),
      gesorteerd op naam, klantnr of bonnr.
De bons en betalingen uit de werkkopie (taak 15) komen er telkens bij. Alles alleen lezen.
"""
import datetime as dt

from .. import bonwerk
from ..gemeen import SO, Rapport, druk_return, kies_uitvoer, lever_af, pu
from ..relaties import dc
from . import zoekkl5 as Z5
from .boncopy0 import lees_bon
from .kasverk0 import _kasboek
from .zoekkl08 import bonhoofd

AFDELINGEN = {2: ("T2AFILE", "TOONZAAL 2 (M)"), 3: ("T3AFILE", "TOONZAAL 3 + DEP.(VW + BR) (MX)"),
              4: ("WGKLIENT", "DEPANNAGE GAS"), 5: ("WEKLIENT", "DEPANNAGE WIT (S)"),
              6: ("WBKLIENT", "DEPANNAGE BRUIN"), 7: ("WVKLIENT", "DEPANNAGE VERWARMING"),
              8: ("KLIENTD", "DEPAGAS (LEV + DEP)"), 11: ("T1GFILE", "TEST EUROBON")}
L6330 = "  ##### ! ###### ! ###### !#,###,###,###.##! ####################### ########################"
L6340 = "  ##### ! ###### ! ###### ! ############################## ! #,###,###.##! #"
L6350 = "                          ! ############################## ! #,###,###.##!"
KOLOMMEN = ["ZO.FACT KAS", "ZO.FACT CHQ", "MET FACT KAS", "MET FACT CHQ", "BET.FACT KAS", "BET.FACT CHQ",
            "DIR.BET KAS", "DIR.BET CHQ", "UITG. KAS", "UITG. CHQ", "TERUG", "TE FACT.", "BET.CHEQ",
            "BETAALKRT", "SUM UP"]


def _a2(naam):
    a2 = [None] + [int(x) if isinstance(x, (int, float)) else 0 for x in dc("D1D", naam)[:55]]
    return a2


def _naam(k, cache={}):
    if not k:
        return ""
    if k not in cache:
        r = Z5._klant(int(k))
        cache[k] = r["N"][1] if r else ""
    return cache[k]


def _datum(x):
    return f"{x // 10 ** 4:2d},{x // 100 % 100:02d},{x % 100:02d}"


def _bons(a2, naam):
    """(nr, hoofd) van alle bons: platter A2(1)..A2(2) en daarna de werkkopie."""
    werk = {w["nr"] for w in bonwerk.bons(naam) if not w.get("kasverkoop")}
    for i in range(a2[1], a2[2] + 1):
        if i in werk:
            continue
        try:
            b = bonhoofd(i)
        except (ValueError, IndexError, KeyError):
            continue
        if b and b["B"][1]:
            yield b
    for nr in sorted(werk):
        b = bonhoofd(nr)
        if b:
            yield b


# ------------------------------------------------------------------ 1 en 4/5
def lijst_bons(a2, naam, fcd=None, offertes=False, sorteer=3):
    rijen = []
    for b in _bons(a2, naam):
        if offertes:
            if not b["offerte"]:
                continue
        elif b["offerte"] or b["fcd"] != fcd:
            continue
        rijen.append(b)
    if sorteer == 1:
        rijen.sort(key=lambda b: (_naam(b["B"][6])[:5] or "z", b["nr"]))
    elif sorteer == 2:
        rijen.sort(key=lambda b: (b["B"][6], b["nr"]))
    return rijen


def _rapport_bons(rijen, naam, titel, kolom, fcd, vorm):
    r = [f"{SO}{titel}   OP : {dt.date.today():%d%m%y}", ""]  # 1070/8500/8510: HEX(0E) = expanded
    if fcd is not None:
        r += [f"FACTUURCD : {fcd}" + (f"        File:{naam}" if vorm == L6330 else ""), ""]
    if vorm == L6330:
        r.append(pu(L6330, kolom, " DATUM ", "KLNR.", "BEDR INC BTW €", "", ""))
    else:
        r.append(pu(L6340, kolom, " DATUM ", "KLNR.", "KLANTNAAM", "BEDRAG MET BTW", ""))
    r.append("-" * 76)
    t = t1 = 0.0
    n = 0
    for b in rijen:
        B = b["B"]
        if vorm == L6330:
            r.append(pu(L6330, b["nr"], B[2], B[6], b["incl"], _naam(B[6])[:23], b["oms"][:24]))
        else:
            r.append(pu(L6340, b["nr"], B[2], B[6], _naam(B[6])[:30], b["incl"], b["fcd"]))
        t1 += b["incl"]
        n += 1
        if n >= 50:
            r += ["-" * 76, pu(L6350, "SUB TOT", t1), "-" * 76, "\f"]
            t, t1, n = t + t1, 0.0, 0
    t += t1
    r.append("-" * 76)
    if t:
        r += [pu(L6350, "TOTAAL", t), "-" * 76]
    return r


# ------------------------------------------------------------------ 2 kasboek
def _per_btw(nr, d):
    """Bedrag incl. BTW per BTW-code van bon nr (2310-2780)."""
    bon = lees_bon(nr) if nr else None
    if not isinstance(bon, dict):
        return None
    if "levering" in bon:
        from .boncopy0 import _werk_naar_bon
        bon = _werk_naar_bon(bon)
    pct = {b: d.btw_procent(b) for b in range(1, 10)}
    E = {b: 0.0 for b in range(1, 10)}
    E2 = {b: 0.0 for b in range(1, 10)}
    for ln in bon["lijnen"]:
        if ln is None:
            return None
        E[ln["btw"]] += ln["prijs"] * ln["aantal"]
        E2[ln["btw"]] += ln["recupel"] * ln["aantal"]
    e6 = sum(E.values())
    if not e6:
        return None
    for k in (bon["korting_g"], bon["korting_c"]):
        s = sum(E.values())
        if k and s:
            for b in E:
                E[b] = round(E[b] * (1 - k / s), 2)
    return {b: round((E[b] + E2[b]) * (1 + pct[b]), 2) for b in E}


def _kolom(w1, w2):
    """Kolom (1..15) zoals 2950-3230; None = niet meetellen."""
    if w2 == 6:
        return 15
    if w2 == 5:
        return 14
    if w2 == 4:
        return 12
    if w2 == 3:
        return 13
    if w1 in (1, 2):
        return (2 - w1) * 2 + w2
    if w1 in (5, 6):
        return w1 + 4
    if w1 == 7:
        return 11
    if w1 == 8 and w2 < 3:
        return 6 + w2
    if w1 == 9 and w2 < 3:
        return 4 + w2
    return None


def kasverrichtingen(a2, naam, d):
    """(datum, bonnr, bedrag per kolom, bedrag per btw) per kasverrichting."""
    uit = []
    for i in range(a2[13], a2[12]):
        try:
            W = _kasboek(i)
        except (ValueError, IndexError, TypeError):
            continue
        e4 = W[4] % 10
        w5 = W[5] / 100 if e4 == 1 else round(W[5] / 40.3399, 2)
        w1, w2 = W[4] // 100 % 10, W[4] % 100 // 10
        uit.append((W[2], W[3], w1, w2, w5))
    for w in sorted(bonwerk.bons(naam), key=lambda b: b.get("gemaakt", "")):
        j, m, dg = (int(x) for x in w["datum"].split("-"))
        f3 = 1 if w["factuurcd"] == 1 else (2 if w["factuurcd"] == 7 else 8)
        for b in w["betalingen"]:
            uit.append((dg * 10 ** 4 + m * 100 + j % 100, 9999 if w.get("kasverkoop") else w["nr"], f3, b["code"],
                        b["bedrag"]))
    rijen = []
    for dat, nr, w1, w2, w5 in uit:
        if w1 == 4 or w2 == 0 or not w5:
            continue
        if nr in (0, 9999):
            per = {9: w5}
        else:
            if w1 == 8 and False:
                continue
            fcd = None
            try:
                fcd = bonhoofd(nr)["fcd"]
            except (ValueError, IndexError, KeyError, TypeError):
                pass
            if fcd in (2, 5):
                continue
            inc = _per_btw(nr, d)
            if not inc:
                continue
            t4 = sum(inc.values())
            per = {b: round(w5 * inc[b] / t4, 2) for b in inc if inc[b]}
        kol = _kolom(w1, w2)
        if kol is None:
            continue
        rijen.append((dat, nr, min(per), kol, sum(per.values()), per))
    return rijen


def _rapport_kas(rijen, d):
    vorm = "######!#####!#!" + "".join("#######.##!" for _ in KOLOMMEN)
    r = [f"{SO}LIJST KASVERRICHTINGEN -ALAIN-  OP : {dt.date.today():%d%m%y}   (VOORLOPIG)", "", "ALLE BEDRAGEN IN €", ""]
    r.append(pu(vorm, "DATUM", "BONNR", "B", *[k[:10] for k in KOLOMMEN]))
    r.append("-" * len(r[-1]))
    T = [0.0] * 16
    TB = {b: 0.0 for b in range(1, 10)}
    for dat, nr, b, kol, bedrag, per in rijen:
        H = [""] * 15
        H[kol - 1] = bedrag
        T[kol] += bedrag
        for x, v in per.items():
            TB[x] += v
        r.append(pu(vorm, dat, nr, b, *H))
    r.append("-" * len(r[4]))
    r.append(pu(vorm, "TOTAAL", "", "", *T[1:]))
    r.append("")
    bt = d.btw_tekst
    v2 = "################!" + "#######.##!" * 9
    r.append(pu(v2, "", *[(bt[i - 1].strip() if i <= len(bt) else "") for i in range(1, 9)], "DIV"))
    r.append(pu(v2, "TOTAAL INCL ", *[TB[i] for i in range(1, 10)]))
    ex = {i: round(TB[i] / (1 + d.btw_procent(i)), 2) for i in TB}
    r.append(pu(v2, "TOTAAL EXCL ", *[ex[i] for i in range(1, 10)]))
    r.append(pu(v2, "TOTAAL BTW", *[round(TB[i] - ex[i], 2) for i in range(1, 10)]))
    s5 = T[1] + T[3] + T[5] + T[7]
    s6 = T[2] + T[4] + T[6] + T[8]
    s7 = T[9] + T[10] + T[11]
    f = "{:>14,.2f}".format
    r += ["", f"TOTAAL KAS    : {f(s5)}     TOTAAL UITGAVEN : {f(s7)}     NETTO KAS       : {f(s5 - s7)}",
          f"TOTAAL CHEQUE : {f(s6)}     TOT. Betaalkaart: {f(T[14])}     TOT. Sum Upkaart: {f(T[15])}"
          f"     TOTAAL BET.CHEQ : {f(T[13])}",
          "", f"TOTAAL INKOM. : {f(s5 + s6 - s7)}     TOT. TE FACT NB : {f(T[12])}", "",
          f"ALG. TOTAAL   : {f(T[12] + T[14] + T[15] + s5 + s6 - s7)}", "", "", "KAS NIET AFGESLOTEN"]
    return r


# ------------------------------------------------------------------ scherm
def _afdeling(t):
    t.cls()
    t.at(1, 10).p("UITPRINTEN  OVERZICHT BONS / KASBOEK/CHEQUE LIJSTEN - ALAIN -  ")
    for i, (nr, (_, oms)) in enumerate(sorted(AFDELINGEN.items(), reverse=True)):
        t.at(3 + i, 10).p(f"{nr:<2}= {oms}")
    t.at(13, 10).p("0 = EINDE")
    while True:
        t.at(15, 10, 60)
        s2 = t.getal("WELKE JOB : ", 3, "", leeg=0)
        if s2 in (0, "ESC"):
            return None
        if s2 in AFDELINGEN:
            return AFDELINGEN[s2][0]


def _uitvoer(t, naam, regels):
    rap = Rapport(naam, liggend=True)  # CHEQKAS0: /LC
    for rg in regels:
        rap.p(rg) if rg != "\f" else rap.blad()
    keuze = kies_uitvoer(t, 20, 10)
    if keuze:
        lever_af(t, rap, keuze)


def start(t, d):
    naam = _afdeling(t)
    if naam is None:
        return
    while True:
        a2 = _a2(naam)
        t.cls()
        t.at(0, 10).p("UITPRINTEN  OVERZICHT BONS / KASBOEK / CHEQUE LIJSTEN  -  ALAIN -   ")
        t.at(2, 10).p(f"FILE: {naam}   BONS {a2[1]} - {a2[2]}   KASBOEK {a2[13]} - {a2[12] - 1}")
        t.at(9, 8).box(11, 60)
        t.at(10, 10).p(" 1 = LIJST NIET BEHANDELDE BONS ").at(11, 10).p(" 2 = LIJST KASVERRICHTINGEN")
        t.at(12, 10).p(" 3 = LIJST CHEQUES").at(13, 10).p(" 4 = LIJST BONS NOG AF TE HALEN")
        t.at(14, 10).p(" 5 = LIJST OFFERTES").at(16, 10).p(" 0 = EINDE")
        t.at(18, 10, 60)
        y = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if y in (0, "ESC"):
            return
        if y == 1:
            t.at(18, 10, 69)
            b7 = t.getal("GEEF FACTCD WAAROP CONTROLE MOET GEBEUREN (FOUT=99) : ", 2, "", leeg=99)
            if not isinstance(b7, int) or not 0 <= b7 <= 9:
                continue
            t.at(20, 10, 60).p("EVEN GEDULD ...")
            rijen = lijst_bons(a2, naam, fcd=b7)
            _uitvoer(t, f"NIETBEH{naam}", _rapport_bons(
                rijen, naam, "LIJST VAN NOG NIET BEHANDELDE LEV. BONS - ALAIN -", "LEV. BONS", b7, L6330))
        elif y == 2:
            t.at(18, 10, 60).p("EVEN GEDULD ...")
            _uitvoer(t, f"KAS{naam}", _rapport_kas(kasverrichtingen(a2, naam, d), d))
        elif y == 3:
            druk_return(t, "LIJST CHEQUES IS NOG NIET OMGEZET", 22, 0)
        elif y in (4, 5):
            t.at(17, 10).p("BONS GESORTEERD OP : ")
            t.at(18, 10, 69)
            y3 = t.getal("NAAM = 1 / KLANTNR = 2 / BONNR = 3 / EINDE = 0 : ", 2, "", leeg=0)
            if y3 not in (1, 2, 3):
                continue
            t.at(20, 10, 60).p("EVEN GEDULD ...")
            if y == 4:
                rijen = lijst_bons(a2, naam, fcd=6, sorteer=y3)
                regels = _rapport_bons(rijen, naam, "LIJST VAN NOG AF TE HALEN BONS", "BONNR.", 6, L6340)
            else:
                rijen = lijst_bons(a2, naam, offertes=True, sorteer=y3)
                regels = _rapport_bons(rijen, naam, "LIJST VAN OFFERTEN", "OFFNR.", None, L6340)
            _uitvoer(t, f"{'AFHALEN' if y == 4 else 'OFFERTES'}{naam}", regels)
