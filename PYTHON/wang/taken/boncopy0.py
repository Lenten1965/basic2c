"""
Taak 16 - DUBBELS VAN BONS (BONCOPY0, D52, "OPMAKEN VAN DUBBELS LEVERINGSBONS Y2K").

Bonnr ingeven -> aantal exemplaren -> "COPY'S ALLEEN TOEGELATEN WANNEER ORIGINELE BON VERLOREN IS"
(2 = copy zonder prijs / 1 = copy) -> afdruk zoals regels 1520-4090: klant, "COPY BONNR" (of "FACTNR"
bij factuurcode 9), bonlijnen, recupel, kortingen, totalen, betalingen uit het kasboek, leveringsgegevens.
Leest de kopieën D1D (bonhoofd, +21000 = afhaler), D1E (bonlijnen), D1F (kasboek), klant D19/D29,
en eerst de bons uit de werkkopie (bnlevc5). Alleen lezen; afdruk naar een printer van deze pc.
"""
import os

from .. import afdruk, bonwerk, config
from ..gemeen import druk_return, pu
from ..platters import open_platter
from ..wangbestand import tekst, unpack
from . import zoekkl5 as Z5
from .bnlevc5 import AFHAAL, BETAAL, P04_, P1_, STER, STREEP
from .kasverk0 import _kasboek

E0 = 40.3399
KOP_ = "     BTW NR: ################   ##########:#####      BRUGGE: ##,##,##"


def _eur(v, d9):
    return v / 100 if d9 == 1 else round(v / E0, 2)


def lees_bon(z, offerte=False):
    """Bon z als dict (zelfde velden als een werkkopie-bon) of None / 'OFFERTE' / 'GEEN OFFERTE'."""
    for w in bonwerk.bons():
        if w["nr"] == z and not w.get("kasverkoop"):
            if bool(w.get("offerte")) != offerte:
                return "GEEN OFFERTE" if offerte else "OFFERTE"
            return dict(w, bron="werkkopie")
    try:
        v, _ = open_platter("D1D").waarden(z // 2 + 1000)
    except (ValueError, IndexError, KeyError):
        return None
    b = v[z % 2]
    B = [None] + unpack(b[:30], 6)
    if not B[1]:
        return None
    if ((B[7] // 10) % 10 == 9) != offerte:
        return "GEEN OFFERTE" if offerte else "OFFERTE"
    d9 = B[7] // 10 ** 5
    try:
        v2, _ = open_platter("D1D").waarden(z // 2 + 21000)
        b2 = v2[z % 2]
    except (ValueError, IndexError, KeyError):
        b2 = b""
    lijnen, l7, gezien = [], B[9], set()
    while l7 and l7 not in gezien:
        gezien.add(l7)
        w, _ = open_platter("D1E").waarden(l7 // 2 + 1000)
        r = w[l7 % 2]
        L = [None] + unpack(r[:48], 8)
        if L[1] != z:
            lijnen.append(None)  # BONGEGEVENS ZIJN REEDS OVERSCHREVEN
            break
        if L[4]:
            lijnen.append({"aantal": L[4], "tekst": tekst(r[48:119]), "prijs": _eur(L[6], d9),
                           "recupel": _eur(L[8], d9), "btw": L[3] % 100})
        l7 = L[2]
    bet, w0 = [], B[10]
    while w0 and len(bet) < 20:
        try:
            W = _kasboek(w0)
        except (ValueError, IndexError, TypeError):
            break
        c6 = (W[4] // 10) % 10
        rek = ""
        if c6 == 2:
            r = W[7] * 100 + (97 if W[7] % 97 == 0 else W[7] % 97)
            rek = pu("###,#######,##", r)
        bet.append({"code": c6, "bedrag": _eur(W[5], W[4] % 10), "rek": rek, "cheque": str(W[9])})
        w0 = W[8]
    return {"nr": z, "bron": "platter", "B": B, "d9": d9, "datum_int": B[2], "klantnr": B[6],
            "omschrijving": tekst(b[38:62]), "levdatum": tekst(b[62:77]), "levadres": tekst(b[77:124]),
            "afhaler": [tekst(b2[0:30]), tekst(b2[30:60]), tekst(b2[60:90])], "gasfles": b2[91:92] == b"X",
            "korting_g": _eur(B[3], d9), "korting_c": _eur(B[4], d9), "factuurcd": B[7] % 10,
            "afhaalcd": (B[7] // 10) % 10, "lijnen": lijnen, "betalingen": bet}


def _werk_naar_bon(w):
    j, m, d = (int(x) for x in w["datum"].split("-"))
    lev = w["levering"]
    return {"nr": w["nr"], "bron": "werkkopie", "datum_int": d * 10 ** 4 + m * 100 + j % 100,
            "klantnr": w["klantnr"], "nieuw": w.get("nieuwe_klant"), "omschrijving": w["omschrijving"],
            "levdatum": lev["datum"], "levadres": lev["adres"], "afhaler": lev["afhaler"], "gasfles": False,
            "korting_g": w["korting_goederen"], "korting_c": w["korting_contant"], "factuurcd": w["factuurcd"],
            "afhaalcd": lev["afhaalcd"], "offerte": bool(w.get("offerte")), "lijnen": [x for x in w["lijnen"] if x["btw"] != 9],
            "betalingen": [b for b in w["betalingen"] if b["code"] != 4]}


def afdruk_regels(bon, d, zonder_prijs=False):
    if bon["bron"] == "werkkopie" and "levering" in bon:
        bon = _werk_naar_bon(bon)
    pct = {b: d.btw_procent(b) for b in range(1, 10)}
    k = Z5._klant(bon["klantnr"]) if bon["klantnr"] else None
    r = []
    if k:
        N, S = k["N"], k["S"]
        tel = k["S01"][1] if k.get("S01") and k["S01"][1] else S[2]
        knr, btwnr, email = f"{k['K']:g}", k.get("S$", ""), k.get("EM0", "")
    else:
        nw = bon.get("nieuw") or {}
        N = [None, nw.get("naam", "."), nw.get("straat", "."), nw.get("stad", "."), "."]
        tel, knr, btwnr, email = 0, "0", nw.get("btw", ""), nw.get("email", "")
    r.append(" " * 45 + f"klient nr: {knr}")
    r.append(" " * 45 + "M. " + N[1])
    if N[4].strip() not in (".", "idem", "") and k and k.get("KBL0") != 1:
        r.append((" " * 13 + N[4]).ljust(45)[:45] + N[2])
    else:
        r.append(" " * 45 + N[2])
    r.append(("     Tel NR:" + (Z5.telnr(tel) if tel else "0")).ljust(45) + N[3][:29])
    r.append("     E-mail:" + (email or ""))
    r.append("")
    off = bon.get("offerte") or bon.get("afhaalcd") == 9
    b_ = "OFFERTE NR" if off else ("FACTNR" if bon["factuurcd"] == 9 else "COPY BONNR")
    r.append(pu(KOP_, btwnr, b_, bon["nr"], bon["datum_int"]))
    r.append("")
    r.append(("     OFFERTE: " if off else "     VOOR LEVERING VOLGENS BON NR OF BEST VAN: ") + bon["omschrijving"])
    r.append("     " + STER)
    r.append(pu(P1_, "AANT", "OMSCHRIJVING", "PR/ST  €", "PRIJS  €", "C"))
    r.append("     " + STER)
    E = {b: 0.0 for b in range(1, 10)}
    E2 = {b: 0.0 for b in range(1, 10)}
    p9 = zonder_prijs
    for ln in bon["lijnen"]:
        if ln is None:
            r += ["", " " * 13 + "BONGEGEVENS ZIJN REEDS OVERSCHREVEN"]
            return r
        e5 = ln["prijs"] * ln["aantal"]
        E[ln["btw"]] = E.get(ln["btw"], 0) + e5
        E2[ln["btw"]] = E2.get(ln["btw"], 0) + ln["recupel"] * ln["aantal"]
        if zonder_prijs or ln["prijs"] == 0:
            r.append(pu(P1_, ln["aantal"], ln["tekst"], "*", "*", ln["btw"]))
            p9 = True
        else:
            r.append(pu(P1_, ln["aantal"], ln["tekst"], ln["prijs"], e5, ln["btw"]))
    r0 = round(sum(E2.values()), 2)
    if r0:
        r.append(pu(P1_, 1, "/RECUPEL BIJDRAGE", r0, r0, 9))
    e6 = sum(E.values())
    e7, k7, k9 = e6, 0.0, 0.0
    k0, k2 = bon["korting_g"], bon["korting_c"]
    if k0 and e6:
        f = k0 / e6
        for b in E:
            E[b] = round(E[b] * (1 - f), 2)
        e7 = sum(E.values())
        k7 = e6 - e7
    if k2 and e7:
        f = k2 / e7
        for b in E:
            E[b] = round(E[b] * (1 - f), 2)
        k9 = e7 - sum(E.values())
    for b in E:
        E[b] += E2[b]
    e8 = sum(E.values())
    b8 = sum(round(E[b] * pct[b], 2) for b in E)
    t8 = round(e8 + b8, 2)
    if not p9:
        if k7 or k9:
            r.append(" " * 66 + STREEP)
            if k0:
                r.append(pu(P04_, "*", "KORTING GOEDEREN", "€", k7))
            if k2:
                r.append(pu(P04_, "*", "KORTING CONTANT ", "€", k9))
        r.append(" " * 66 + STREEP)
        r.append(pu(P04_, "*", "EXCL BTW", "€", e8))
        r.append(pu(P04_, "*", "BTW", "€", b8))
        r.append(" " * 66 + STREEP)
        r.append(pu(P04_, "*", "TOTAAL", "€", t8))
        r.append(" " * 66 + "*" * 11)
    c9, t = 0.0, t8
    for b in bon["betalingen"]:
        if not b["bedrag"] or b["code"] in (0, 4):
            continue
        c9 += b["bedrag"]
        if not p9:
            r.append(pu(P04_, BETAAL[b["code"] - 1], "ONTVANGEN" if b["code"] == 2 else "BETAALD", "€", b["bedrag"]))
    if c9 and not p9:
        t = 0.0 if abs(t8 - c9) < .05 else round(t8 - c9, 2)
        r += [" " * 66 + STREEP, pu(P04_, "*", "SALDO", "€", t), " " * 66 + "*" * 11]
    a = bon["afhaalcd"]
    if off:  # OFFCOPY0 3040-3060 en 3190: INFO, BTW-codes, einde
        bt = d.btw_tekst
        r += ["", "", (" " * 13 + "INFO: ").ljust(27) + bon["afhaler"][0], ""]
        r.append(" " * 13 + "CODE BTW : " + ",".join(f"{i}={bt[i - 1].strip()}" for i in range(1, 6) if i <= len(bt)) + ",")
        r.append(" " * 24 + ",".join(f"{i}={bt[i - 1].strip()}" for i in (6, 8) if i <= len(bt)) + ",9= DIVERSE")
        return _blad(r, bon["nr"])
    r += ["", "", " " * 13 + "LEVERINGSADRES: " + bon["levadres"]]
    if 2 < a < 9:
        r.append(" " * 13 + AFHAAL[a] + (" op " + bon["levdatum"] if a in (4, 7) else ""))
    else:
        r += [" " * 13 + "LEVERINGSDATUM: " + bon["levdatum"], ""]
    bt = d.btw_tekst
    r.append(" " * 13 + "CODE BTW : " + ",".join(f"{i}={bt[i - 1].strip()}" for i in range(1, 6) if i <= len(bt)) + ",")
    r.append(" " * 24 + ",".join(f"{i}={bt[i - 1].strip()}" for i in (6, 8) if i <= len(bt)) + ",9= DIVERSE")
    r.append(" " * 13 + "OPENINGSUREN : ma t/m vr 8/12h en 13/18h")
    r.append(" " * 13 + f"FC. : {bon['factuurcd']}")
    if p9:
        r.append(" " * 13 + "-*- PRIJZEN VOLGEN OP DE FACTUUR")
    elif k and k["K7"] >= 4500 and round(k["K"] * 10 % 1 * 10) == 5 and not c9:
        r += ["", " " * 13 + "FACTUUR VOLGT"]
    for b in bon["betalingen"]:
        if b.get("rek"):
            r += ["", (" " * 13 + "Rek. Nr. : " + b["rek"]).ljust(45) + "CHEQ.NR : " + b.get("cheque", "")]
    if t or p9:
        af = bon["afhaler"]
        r += ["", "", " " * 13 + "VOOR ONTVANGST", "", "", (" " * 13 + "NAAM AFHALER: ").ljust(27) + af[0],
              " " * 27 + af[1], " " * 27 + af[2]]
    if a == 7:
        r += ["", "     PLAATSING UITGEVOERD op ../../..  van: ..... u tot ..... u technieker : ..........."]
    if bon.get("gasfles"):
        r += ["", " " * 13 + "Vervoer overschrijdt niet de in ADR 1.1.3.6", " " * 13 + "voorgeschreven vrijstellingsgrenzen."]
    r += ["", " " * 13 + "BIC CODE: GEBABEBB" + " " * 9 + "IBAN CODE: BE90 2800 5596 8532"]
    return _blad(r, bon["nr"])


def _blad(r, nr):
    uit, n = [], 0
    for rg in r:
        if n >= 52:
            uit += [" " * 17 + "ZIE VERVOLG", "\f", " " * 45 + f"VERVOLG BON NR : {nr}", "", ""]
            n = 4
        uit.append(rg)
        n += 1
    return uit


def start(t, d, offerte=False):
    """offerte=True = OFFCOPY0 (COPY'S MAKEN VAN OFFERTEBONS): enkel offertes, altijd met prijs."""
    t.cls()
    t.at(0, 5 if offerte else 10).p("COPY'S MAKEN VAN OFFERTEBONS - ALAIN -" if offerte else "OPMAKEN VAN DUBBELS LEVERINGSBONS")
    nr_pr = config.station().get("printer", afdruk.PREVIEW)
    try:
        oms = afdruk.printers()[nr_pr - 1]["omschrijving"] or f"PRINTER {nr_pr}"
    except (IndexError, KeyError, OSError, ValueError):
        oms = f"PRINTER {nr_pr}"
    t.at(2, 30, 49).p(f"PRINTER : {oms}- /A4"[:49])
    while True:
        t.wis_rijen(20, 23)
        t.at(20, 0)
        z = t.getal(("OFFERTENR" if offerte else "BONNR") + " (0=EINDE /-1=ANDERE PRINTER) : ", 7, "", leeg=0)
        if z in (0, "ESC") or not isinstance(z, int):
            return
        if z < 0:
            from ..gemeen import kies_printer
            n = kies_printer(t, 21, 0)
            if n:
                nr_pr = n
                t.at(2, 30, 49).p(f"PRINTER : {afdruk.printers()[n - 1]['omschrijving']}- /A4"[:49])
            continue
        bon = lees_bon(z, offerte)
        if bon is None:
            t.at(22, 10, 70).p(f"BON : {z} BESTAAT NIET")
            continue
        if bon == "GEEN OFFERTE":
            t.at(22, 10, 70).p(f"BON : {z} IS GEEN OFFERTE BON")
            continue
        if bon == "OFFERTE":
            t.at(22, 10, 70).p(f"BON : {z} IS EEN OFFERTE")
            continue
        while True:
            t.at(20, 50, 29)
            d2 = t.getal("AANTAL EXEMPLAREN : ", 2, "1", leeg=1)
            if isinstance(d2, int) and 0 <= d2 <= 5:
                break
        if d2 == 0:
            continue
        y = 1
        if not offerte:
            t.at(21, 0).p("COPY'S ALLEEN TOEGELATEN WANNEER ORIGINELE BON VERLOREN IS !!!!!!!")
            t.at(22, 0)
            y = t.getal("(2 = COPY ZONDER PRIJS / 1 = COPY / 0 = EINDE) : ", 2, "", leeg=0)
        if y not in (1, 2):
            continue
        if not afdruk.beschikbaar(nr_pr):
            druk_return(t, "PRINTER VAN DIT STATION NIET OP DEZE PC", 22, 0)
            continue
        regels = afdruk_regels(bon, d, y == 2) + ["\f"]
        pad, _ = afdruk.druk_af(regels, nr_pr, f"{'OFFCOPY' if offerte else 'BONCOPY'}{z}", kopies=d2,
                                    formulier=22,  # BONCOPY0: /f=22
                                    archief=("OFFERTE", f"OFF{int(z):06d}") if offerte else ("LEVBON", f"{int(z):06d}"))
        t.wis_rijen(21, 23)
        t.at(22, 10, 70).p(f"AFGEDRUKT: {os.path.basename(pad)}"[:69])
