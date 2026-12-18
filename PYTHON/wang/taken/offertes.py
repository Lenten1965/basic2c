r"""
Taak 38 - OFFERTE BONS (OFFERTES, D52, "HULP PROGRAMMA OFFERTES").

Submenu: 1 = maken (OFFERTE0), 2 = printen (OFFCOPY0), 3 = wijzigen (CONLOFF1, vereenvoudigd: lijnen schrappen/toevoegen), 4 = converteren naar
leveringsbon of CSV-bestand (CONVOFF1). Maken gebruikt bnlevc5 in offerte-modus: geen stock en geen kas,
factuurcode 2, afhaalcode 9; bewaard in PYTHON\werkkopie\bons (zelfde bonnummering als de leveringsbons).
"""
import datetime as dt
import os

from .. import afdruk, artindex, config
from ..data import Gelijktijdig, sleutel
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af
from . import bnlevc5, boncopy0
from . import zoekkl5 as Z5


def _lijnen(off):
    """Offertelijnen met lijst/lijn (1230-1460). Geeft (lijnen, fout)."""
    uit = []
    for ln in off["lijnen"]:
        if ln is None:
            return None, "BONGEGEVENS ZIJN REEDS OVERSCHREVEN"
        if ln["btw"] == 9:
            continue
        x = dict(aantal=ln["aantal"], tekst=ln["tekst"], prijs=ln["prijs"], totaal=round(ln["prijs"] * ln["aantal"], 2),
                 recupel=ln["recupel"], btw=ln["btw"], code=ln.get("code", ""), lijst=ln.get("lijst"),
                 lijn=ln.get("lijn"), verkgroep=ln.get("verkgroep", 0), typenr="")
        if ln["tekst"].startswith("/"):
            x["typenr"] = ln["tekst"]
            x["lijst"] = x["lijn"] = None
        else:
            typ = ln["tekst"].split(",")[0].strip() if "," in ln["tekst"] else ""
            if not typ:
                return None, "BEVAT ARTIKEL MET VERKEERD TYPENR."
            if not x["lijst"]:
                hits = [r for r in artindex.zoek(typ) if r[0] == sleutel(typ)]
                if not hits:
                    return None, f"TYPENR {typ} NIET GEVONDEN"
                x["lijst"], x["lijn"] = hits[0][1], hits[0][2]
            x["typenr"] = typ
        uit.append(x)
    return uit, None


def _csv(t, nr, lijnen):
    """CONVERTEREN NAAR CSV-BESTAND (20480): aantal;typenr per lijn, in de uitvoermap i.p.v. C:\\WANGPRINT."""
    pad = os.path.join(config.uitvoer_map(), "BESTELLING.CSV")
    t.cls()
    t.at(2, 10).p(f"OFFERTEBON: {nr} CONVERTEREN NAAR CSV-BESTAND")
    t.at(4, 10).p(f"BESTAND: {pad}"[:69])
    t.at(10, 10)
    if t.getal("JOB UITVOEREN (JA=1 / EINDE=0): ", 1, "", leeg=0) != 1:
        return
    with open(pad, "w", encoding="cp1252", errors="replace", newline="") as f:
        for ln in lijnen:
            f.write(f"{ln['aantal']:g};{ln['typenr']}\r\n")
    if afdruk.WEB:  # Alain 17-12: in de webversie elk gemaakt bestand meteen downloaden
        afdruk.open_bestand(pad)
    druk_return(t, "CONVERTEREN IS VOLTOOID", 20, 10)


def _naar_lev(t, d, naam, off, lijnen):
    """CONVERTEREN NAAR LEVERINGSBON (20690): nieuwe bon met dezelfde lijnen, prijzen en kortingen,
    stock afgeboekt, factuurcode en afhaalcode 0, geen betalingen. Alleen in de werkkopie."""
    t.cls()
    t.at(2, 10).p(f"OFFERTEBON: {off['nr']} CONVERTEREN NAAR LEVERINGSBON")
    bnlevc5._werk_balk(t)
    t.at(10, 10)
    if t.getal("JOB UITVOEREN (JA=1 / EINDE=0): ", 1, "", leeg=0) != 1:
        return
    k = Z5._klant(off["klantnr"]) if off["klantnr"] else None
    a2 = bnlevc5.bonwerk.stuur(naam)
    bon = bnlevc5.Bon(d, naam, a2, k, off.get("nieuw"), False, getattr(d, "datum", None) or dt.date.today())
    bon.offerte = False
    bon.oms = off["omschrijving"]
    bon.lijnen = [{x: ln[x] for x in ("aantal", "tekst", "prijs", "totaal", "recupel", "btw", "code", "lijst", "lijn",
                                      "verkgroep")} for ln in lijnen]
    pct = {b: d.btw_procent(b) for b in range(1, 10)}
    E = {b: 0.0 for b in range(1, 10)}
    E2 = {b: 0.0 for b in range(1, 10)}
    for ln in bon.lijnen:
        E[ln["btw"]] += ln["totaal"]
        E2[ln["btw"]] += ln["recupel"] * ln["aantal"]
    e6 = sum(E.values())
    k0 = off["korting_g"] / e6 if off["korting_g"] and e6 else 0.0
    E = {b: round(v * (1 - k0), 2) for b, v in E.items()}
    e7 = sum(E.values())
    k02 = off["korting_c"] / e7 if off["korting_c"] and e7 else 0.0
    E1 = {b: round(v * (1 - k02), 2) for b, v in E.items()}
    k7, k9 = e6 - e7, e7 - sum(E1.values())
    r10 = round(sum(E2.values()), 2)
    for b in E1:
        E1[b] += E2[b]
    b8 = round(sum(round(E1[b] * pct[b], 2) for b in E1), 2)
    e9 = round(sum(E1.values()), 2)
    t3 = round(e9 + b8, 2)
    if r10:
        bon.lijnen.append({"aantal": 1, "tekst": "/RECUPEL BIJDRAGE", "prijs": r10, "totaal": r10, "recupel": 0.0,
                           "btw": 9, "code": "", "lijst": None, "lijn": None, "verkgroep": 0})
    sl = {"korting_goederen": round(k7, 2), "korting_contant": round(k9, 2), "k0": k0, "k02": k02, "excl": e9,
          "btw_bedrag": b8, "totaal": t3, "recupel": r10, "per_btw": {b: E1[b] for b in E1 if E1[b]},
          "factuurcd": 0, "betalingen": [], "saldo": t3, "betaald": False,
          "f6": int(any(ln["prijs"] == 0 for ln in bon.lijnen)),
          "levering": {"afhaalcd": 0, "adres": off.get("levadres") or "idem", "datum": off.get("levdatum", ""),
                       "afhaler": list(off.get("afhaler") or ["Idem", ".", "."])}}
    if not bnlevc5._bewaar(t, d, bon, sl):
        return
    rap = Rapport(f"BON{bon.nr}", formulier=2, kopies=2, archief=("LEVBON", f"{int(bon.nr):06d}"))  # CONVOFF1: /k=2 /f=2
    for rg in bnlevc5.afdruk_regels(bon, sl, d):
        rap.p(rg) if rg != "\f" else rap.blad()
    rap.blad()
    t.cls()
    t.at(0, 0).p(f"OFFERTE {off['nr']} GECONVERTEERD NAAR BON {bon.nr} (WERKKOPIE) - TOTAAL {t3:.2f} \u20ac")
    bnlevc5._werk_balk(t)
    keuze = kies_uitvoer(t, 2, 30)
    if keuze:
        lever_af(t, rap, keuze)


def wijzigen(t, d):
    """CONLOFF1 (vereenvoudigd): offerte ophalen, lijnen schrappen en/of toevoegen, opnieuw afsluiten en
    onder hetzelfde nummer in de werkkopie bewaren. Geen stock of kas (offerte)."""
    naam = bnlevc5._afdeling(t)
    if naam is None:
        return
    a2 = bnlevc5.bonwerk.stuur(naam)
    t.cls()
    t.at(0, 5).p("CONSULTEREN/VERBETEREN OFFERTE BONS - ALAIN -")
    bnlevc5._werk_balk(t)
    t.at(20, 0, 79)
    m0 = t.getal("OFFERTENR (0=EINDE) : ", 7, "", leeg=0)
    if not isinstance(m0, int) or m0 <= 0:
        return
    if not a2[1] <= m0 <= a2[2]:
        druk_return(t, f"OFFERTE {m0} HOORT NIET BIJ {naam} ({a2[1]}-{a2[2]})", 22, 0)
        return
    off = boncopy0.lees_bon(m0, offerte=True)
    if off is None or off == "GEEN OFFERTE":
        druk_return(t, f"BON : {m0} " + ("BESTAAT NIET" if off is None else "IS GEEN OFFERTE BON"), 22, 10)
        return
    oud = off
    if off["bron"] == "werkkopie":
        off = boncopy0._werk_naar_bon(oud)
        off["lijnen"] = [x for x in oud["lijnen"] if x["btw"] != 9]
    lijnen, fout = _lijnen(off)
    if fout:
        druk_return(t, f"LET OP: {fout} (LIJNEN ZONDER STOCKLINK)"[:70], 22, 0)
        lijnen = [dict(aantal=ln["aantal"], tekst=ln["tekst"], prijs=ln["prijs"],
                       totaal=round(ln["prijs"] * ln["aantal"], 2), recupel=ln["recupel"], btw=ln["btw"], code="",
                       lijst=None, lijn=None, verkgroep=0) for ln in off["lijnen"] if ln and ln["btw"] != 9]
    k = Z5._klant(off["klantnr"]) if off["klantnr"] else None
    bnlevc5._OFF["aan"] = True
    try:
        bon = bnlevc5.Bon(d, naam, a2, k, oud.get("nieuwe_klant"), False,
                          dt.date(2000 + off["datum_int"] % 100, off["datum_int"] // 100 % 100, off["datum_int"] // 10 ** 4))
        bon.nr = m0
        bon.oms = off["omschrijving"]
        bon.lijnen = [{x: ln[x] for x in ("aantal", "tekst", "prijs", "totaal", "recupel", "btw", "code", "lijst",
                                          "lijn", "verkgroep")} for ln in lijnen]
        bnlevc5._klant_scherm(t, k, bon.nr, oud.get("nieuwe_klant"))
        while True:
            bon.toon_lijnen(t)
            t.at(21, 0, 80)
            x = t.getal(f"LIJN TE SCHRAPPEN (1-{len(bon.lijnen)}) / RETURN = LIJNEN TOEVOEGEN : ", 3, "", leeg=0)
            if not isinstance(x, int) or x == 0:
                break
            if 1 <= x <= len(bon.lijnen):
                del bon.lijnen[x - 1]
        sl = None
        while True:
            ln = bnlevc5._lijn(t, d, bon, 3)
            if ln == "EINDE":
                if not bon.lijnen:
                    return
                sl = bnlevc5._afsluiten(t, d, bon)
                if sl is None:
                    continue
                break
            t.wis_rijen(13, 23)
            if ln:
                bon.lijnen.append(ln)
            bon.toon_lijnen(t)
        inhoud = bnlevc5._inhoud(bon, sl)
        try:
            bnlevc5.bonwerk.herbewaar_bon(d, naam, inhoud)
        except (Gelijktijdig, RuntimeError, OSError) as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
            return
        rap = Rapport(f"OFF{bon.nr}", formulier=2, kopies=2, archief=("OFFERTE", f"OFF{int(bon.nr):06d}"))  # gewijzigde offerte (zoals OFFERTE0): /k=2 /f=2
        for rg in bnlevc5.afdruk_regels(bon, sl, d):
            rap.p(rg) if rg != "" else rap.blad()
        rap.blad()
        t.cls()
        t.at(0, 0).p(f"OFFERTE {bon.nr} GEWIJZIGD IN DE WERKKOPIE - TOTAAL {sl['totaal']:.2f} €")
        bnlevc5._werk_balk(t)
        keuze = kies_uitvoer(t, 2, 30)
        if keuze:
            lever_af(t, rap, keuze)
    finally:
        bnlevc5._OFF["aan"] = False


def converteren(t, d):
    """CONVOFF1: 1 = naar leveringsbon, 2 = naar Excel-bestelling (CSV)."""
    while True:
        t.cls()
        t.at(0, 5).p("CONVERTEREN VAN OFFERTEBONS - ALAIN -")
        t.at(10, 10).p("2 = CONVERTEREN NAAR EXCEL BESTELLING").at(11, 10).p("1 = CONVERTEREN NAAR LEVERINGSBON")
        t.at(13, 10).p("0 = EINDE").at(15, 10, 69)
        jb = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if jb not in (1, 2):
            return
        naam = bnlevc5._afdeling(t) if jb == 1 else None
        if jb == 1 and naam is None:
            continue
        t.cls()
        t.at(0, 5).p("CONVERTEREN VAN OFFERTEBONS - ALAIN -")
        t.at(20, 0, 79)
        m0 = t.getal("OFFERTENR (0=EINDE) : ", 7, "", leeg=0)
        if not isinstance(m0, int) or m0 <= 0:
            continue
        off = boncopy0.lees_bon(m0, offerte=True)
        if off is None:
            druk_return(t, f"OFFERTE : {m0} BESTAAT NIET", 22, 10)
            continue
        if off == "GEEN OFFERTE":
            druk_return(t, f"BON : {m0} IS GEEN OFFERTE BON", 22, 10)
            continue
        if off["bron"] == "werkkopie":
            nw = off
            off = boncopy0._werk_naar_bon(off)
            off["lijnen"] = [x for x in nw["lijnen"] if x["btw"] != 9]
        lijnen, fout = _lijnen(off)
        if fout:
            druk_return(t, f"BON : {m0} KAN NIET GECONVERTEERD WORDEN: {fout}"[:70], 22, 0)
            continue
        if jb == 2:
            _csv(t, m0, lijnen)
        else:
            try:
                _naar_lev(t, d, naam, off, lijnen)
            except Gelijktijdig as e:
                druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)


def start(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("BON OFFERTES")
        t.at(9, 10).p("4 = CONVERTEREN NAAR LEVERINGSBON of CSV BESTAND").at(10, 10).p("3 = WIJZIGEN")
        t.at(11, 10).p("2 = PRINTEN").at(12, 10).p("1 = MAKEN")
        t.at(14, 10)
        y = t.invoer("WELKE JOB (0=EINDE) : ", 2).strip()
        if y in ("0", "", "ESC"):
            return
        if y == "1":
            bnlevc5.start(t, d, offerte=True)
        elif y == "2":
            boncopy0.start(t, d, offerte=True)
        elif y == "4":
            converteren(t, d)
        elif y == "3":
            wijzigen(t, d)
