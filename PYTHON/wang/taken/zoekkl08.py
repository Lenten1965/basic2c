"""
Taak 31 - OPZOEKEN BONS BIJ KLANT (ZOEKKL08, D52, "ZOEKEN VAN FACT & WERKBON & LEVBON BIJ KLIENT").

Zoeken van de klant zoals ZOEKKL5 (zelfde KLIKEY-zoekfunctie en klantscherm, zie zoekkl5.py), met
"BEDRAG EXCL. BTW OPENSTAANDE LEVERINGSBONS" en het keuzemenu:
  6 = OFFERTEN   5 = FACTUURLIJNEN   4 = FACTUREN   3 = WERKBONS   2 = LEVERINGSBONS   1 = LEV.BONS DETAIL
  (+10) -> PRINTER (alleen de printers van deze pc).
Bonhoofd D1D sector INT(m/2)+1000 (2 per sector): B(10) ######, B3(2) ######## (1 incl, 2 excl),
  omschrijving STR(B$,39,24); B(2) datum, B(3)/B(4) korting, B(6) klant, B(7) euro*10^5 + soort*10
  (9 = offerte) + factuurcd, B(8) volgende bon, B(9) eerste lijn, B(10) kasboek.
Bonlijn D1E sector INT(l/2)+1000: L(12) ########, tekst 49-119; L(1) bonnr, L(2) volgende lijn,
  L(3) btwcd, L(4) aantal, L(6) prijs, L(8) recupel. Klant: P(7) = laatste bon, P(3) = laatste factuur.
3 (werkbons) wordt niet meer gebruikt en is niet omgezet. Alles alleen lezen uit de kopieën.
"""
import os

from .. import afdruk, bonwerk, config
from ..gemeen import pu
from ..platters import open_platter
from ..relaties import ufact_cijfers, ufact_tekst
from ..wangbestand import tekst, unpack
from . import zoekkl5 as Z
from .kasverk0 import _kasboek

E0 = 40.3399
IMG_BONS = "##!######!##,##,##!########################!######!#,###,###.##!#,###,###.## ###"
IMG_LIJN = "######!##,##,##!####!#########################################!#,###,###.## ###"
IMG_DET = "###!##############################################        !######.##!######.##!#"
IMG_FCT = "##!######!##,##,##!-#,###,###.##!-#,###,###.##!-#,###,###.##!#!##,##,##"
IMG_FLN = "######!##,##,##!####.##!########################!-#,###,###.##!-#,###,###.##!#"


def _euro(v, d9):
    return v / 100 if d9 == 1 else round(v / E0, 2)


def _werkbon(w):
    """Bon uit de werkkopie (bonwerk.py) in dezelfde vorm als bonhoofd()."""
    j, m, d = (int(x) for x in w["datum"].split("-"))
    B = [None, w.get("fact_nr", w["nr"]), d * 10 ** 4 + m * 100 + j % 100, 0, 0, w.get("volgende_bon_klant", 0),
         w["klantnr"], 10 ** 5 + (w.get("levering") or {}).get("afhaalcd", 0) % 9 * 10 + w["factuurcd"],
         w.get("vorige_bon_klant", 0) or 0, 0, 0]
    return {"nr": w["nr"], "B": B, "d9": 1, "incl": w["totaal"], "excl": w["excl"],
            "korting": round(w["korting_goederen"] + w["korting_contant"], 2), "oms": w["omschrijving"],
            "fcd": w["factuurcd"], "offerte": bool(w.get("offerte")), "werk": w,
            "betaald": round(sum(b["bedrag"] for b in w["betalingen"] if b["code"] != 4), 2)}


def werkbons():
    return {w["nr"]: _werkbon(w) for w in bonwerk.bons() if not w.get("kasverkoop")}


def bonhoofd(m4):
    wb = werkbons().get(int(m4))
    if wb:
        return wb
    w, _ = open_platter("D1D").waarden(int(m4) // 2 + 1000)
    b = w[int(m4) % 2]
    B = [None] + unpack(b[:30], 6)
    B3 = unpack(b[30:38], 8)
    d9 = B[7] // 10 ** 5
    return {"nr": int(m4), "B": B, "d9": d9, "incl": _euro(B3[0], d9), "excl": _euro(B3[1], d9),
            "korting": _euro(B[3], d9) + _euro(B[4], d9), "oms": tekst(b[38:62]),
            "fcd": B[7] % 10, "offerte": (B[7] // 10) % 10 == 9}


def bonlijn(l7, d9):
    w, _ = open_platter("D1E").waarden(int(l7) // 2 + 1000)
    b = w[int(l7) % 2]
    L = [None] + unpack(b[:48], 8)
    return {"L": L, "tekst": tekst(b[48:119]), "prijs": _euro(L[6], d9), "recupel": _euro(L[8], d9)}


def betaald(w0):
    """OPHALEN ALLE BETALINGEN (15300)."""
    t1, n = 0.0, 0
    while w0 and n < 100:
        n += 1
        try:
            W1 = _kasboek(w0)
        except (ValueError, IndexError, TypeError):
            break
        w6 = int((W1[4] % 100) / 10)
        if 0 < w6 <= 5 and w6 != 4:
            t1 += W1[5] / 100 if W1[4] % 10 == 1 else round(W1[5] / E0, 2)
        w0 = W1[8]
    return t1


def bons(k):
    """Alle bons van de klant, nieuwste eerst: eerst die uit de werkkopie, dan de keten P(7) -> B(8)."""
    m4, gezien = k["P"][7], set()
    for wb in werkbons().values():
        if wb["B"][6] == k["K7"]:
            gezien.add(wb["nr"])
            yield wb
    keten = set()
    while m4 and m4 not in keten:
        keten.add(m4)
        try:
            b = bonhoofd(m4)
        except (ValueError, IndexError, TypeError):
            break
        if b.get("werk") and (m4 in gezien or b["B"][6] != k["K7"]):
            m4 = b["B"][8]  # in de werkkopie gewijzigde bon (CONLBN6): al getoond of van een andere klant
            continue
        if b["B"][6] != k["K7"]:
            break
        yield b
        m4 = b["B"][8]


def openstaand(k):
    """BEDRAG OPENSTAANDE LEVERINGSBONS (13450): excl. BTW van de bons met factuurcd 0."""
    return round(sum(b["excl"] for b in bons(k) if b["fcd"] == 0), 2)


def lijnen(b):
    if b.get("werk"):
        for ln in (x for x in b["werk"]["lijnen"] if x["btw"] != 9):
            L = [None, b["nr"], 0, ln["btw"], ln["aantal"], 0, 0, 0, 0, 0, 0, 0, 0]
            yield {"L": L, "tekst": ln["tekst"], "prijs": ln["prijs"], "recupel": ln["recupel"]}
        return
    l7, gezien = b["B"][9], set()
    while l7 and l7 not in gezien:
        gezien.add(l7)
        r = bonlijn(l7, b["d9"])
        if r["L"][1] != b["nr"]:
            break
        yield r
        l7 = r["L"][2]


def bonregel(i, b):
    nr = ("P" if b["offerte"] else " ") + f"{b['nr']:5d}"
    return pu(IMG_BONS, i, nr, b["B"][2], b["oms"], "P" if b["offerte"] else str(b["fcd"]), b["incl"],
              (b["betaald"] if b.get("werk") else betaald(b["B"][10]))
              + sum(x["bedrag"] for x in bonwerk.extra_betalingen(b["nr"]) if x["code"] != 4))


def detail_regels(b):
    """DETAIL BON (15450)."""
    r, r1 = [], 0.0
    for ln in lijnen(b):
        L = ln["L"]
        r1 += L[4] * ln["recupel"]
        r.append(pu(IMG_DET, L[4], ln["tekst"], ln["prijs"], ln["prijs"] * L[4], L[3] % 10))
    if r1:
        r.append(pu(IMG_DET, " ", "RECUPEL", " ", r1, " "))
    if b["korting"]:
        r.append(pu(IMG_DET, " ", "KORTING", " ", b["korting"], " "))
    r.append(pu(IMG_DET, " ", "TOTAAL (EXCL BTW ! INCL BTW) ", b["excl"], b["incl"], " "))
    return r


def factuurlijnen(k):
    """Overzicht alle factuurlijnen (10750): (factnr, regel)."""
    n, gezien = k["P"][3], set()
    while n and n not in gezien:
        gezien.add(n)
        f = Z._fact(n, k["K7"])
        if f is None:
            break
        e4, f1, r1 = f["E4"], f["F04"], 0.0
        fu1 = f["FU1"]
        while f1:
            try:
                p2 = ufact_cijfers(f1)
            except (ValueError, IndexError):
                break
            if p2[1] % 10 ** 5 != f["F01"]:
                break
            if p2[3] // 10 ** 7 == 1:
                p2[2], p2[3] = -p2[2], p2[3] % 10 ** 7
            t3, eerste = p2[3], True
            while True:
                txt, p4 = ufact_tekst(t3)
                vervolg = p4[1] // 10 ** 7 != 0
                e9 = _euro(p2[2], e4) if eerste else 0
                a0 = (p4[3] // 100) / 100
                e = e9 if a0 == 0 else round(e9 / a0, 2)
                yield fu1[1], pu(IMG_FLN, fu1[1], fu1[2], a0, txt[:24], e, e9, p4[3] % 10)
                if vervolg and p4[2]:
                    t3, eerste = p4[2], False
                    continue
                if not vervolg:
                    r1 += _euro(p4[2], e4)
                break
            f1 += 1
        if r1:
            yield fu1[1], pu(IMG_FLN, fu1[1], " ", 1, "RECUPEL BJDRAGE", r1, r1, 9)
        n = f["F03"]


def factuurregels(k):
    n, gezien, i = k["P"][3], set(), 0
    while n and n not in gezien:
        gezien.add(n)
        f = Z._fact(n, k["K7"])
        if f is None:
            break
        i += 1
        fu1 = f["FU1"]
        yield fu1[1], pu(IMG_FCT, i, fu1[1], fu1[2], f["X1"], f["X06"], f["FU3"][6], f["C"][4], fu1[4])
        n = f["F03"]


# ------------------------------------------------------------------ scherm
def _menu(t):
    t.wis_rijen(16, 23)
    t.at(16, 0).p("OVERZICHT VAN").at(16, 20).p("6 = OFFERTEN")
    t.at(17, 20).p("5 = FACTUURLIJNEN").at(18, 20).p("4 = FACTUREN")
    t.at(19, 0).p("(+10) -> PRINTER").at(19, 20).p("3 = WERKBONS")
    t.at(20, 20).p("2 = LEVERINGSBONS").at(21, 20).p("1 = LEV.BONS DETAIL")
    t.at(16, 45, 29)
    return t.invoer("WELKE JOB (FUNCT=F9/EINDE=0): ", 3).strip().upper()


def _kop(t, k):
    Z._toon_klant(t, k, toestellen=False)
    if k["H0"] == 1:
        t.at(10, 0, 80).p(f"BEDRAG EXCL. BTW OPENSTAANDE LEVERINGSBONS: {openstaand(k):g} €")


def _melding(t, tekst_):
    t.at(20, 45, 34).kleur("geelblok").p(tekst_).kleur(None)


def _blader(t, kop, items, detail=None, per=10, einde="DETAIL=NR / EINDE=0 : ",
            verder="DETAIL=NR / VOLGENDE SERIE=RETURN / EINDE=0 : "):
    """10 lijnen per scherm op rij 12-21 met kader-kop op rij 11; items = [(sleutel, regel)]."""
    a = 0
    while True:
        t.wis_rijen(10, 23)
        t.box(1, 79, 11, 0)
        t.at(11, 1).p(kop)
        deel = items[a:a + per]
        for i, (_, r) in enumerate(deel):
            t.at(12 + i, 0).p(r[:80])
        laatste = a + per >= len(items)
        t.at(22, 0, 80)
        v = t.invoer(einde if laatste else verder, 3).strip().upper()
        if v in ("PGUP", "^"):
            a = max(0, a - per)
            continue
        if v.isdigit() and int(v) and detail:
            n = int(v)
            if 1 <= n <= len(deel):
                detail(deel[n - 1][0])
            continue
        if laatste or v in ("0", "END", "ESC"):
            return
        a += per


def _detail_bon(t, b):
    regels = detail_regels(b)
    a = 0
    while True:
        t.wis_rijen(10, 23)
        t.box(1, 79, 11, 0)
        t.at(11, 2).p(f"DETAIL GEG BONNR : {b['nr']:6d}     ALLE BEDRAGEN IN EURO")
        t.at(12, 0).p(pu(IMG_DET, "A", "TYPE + OMSCHR", "ST PR", "LIJN TOT", "B"))
        deel = regels[a:a + 9]
        for i, r in enumerate(deel):
            t.at(13 + i, 0).p(r)
        if a + 9 >= len(regels):
            t.at(13 + len(deel), 0)
            t.invoer("(0=EINDE) : ", 2)
            return
        t.at(22, 0, 80)
        if t.invoer("VOLGENDE LIJNEN (JA=RETURN / EINDE=0) : ", 2).strip() == "0":
            return
        a += 9


def _afdrukken(t, k, naam, kop, regels):
    nr = config.station().get("printer", afdruk.PREVIEW)
    if not afdruk.beschikbaar(nr):
        t.at(22, 0, 80).p("PRINTER VAN DIT STATION NIET OP DEZE PC - DRUK RETURN : ")
        t.invoer(None, 2)
        return
    uit = [f"{k['K']:g}" + " " * 12 + k["N"][1], k["N"][2], k["N"][3], "", kop, ""] + regels + ["\f"]
    pad, _ = afdruk.druk_af(uit, nr, f"{naam}{k['K7']}")
    t.at(22, 0, 80).p(f"AFGEDRUKT: {os.path.basename(pad)} - DRUK RETURN : ")
    t.invoer(None, 2)


def _job(t, k, j9, printer):
    if j9 in (2, 6):
        lijst = [b for b in bons(k) if b["offerte"] == (j9 == 6)]
        if not lijst:
            _melding(t, "GEEN OFFERTEN BIJ DEZE KLANT" if j9 == 6 else "LEVERINGSBONS BIJ DEZE KLANT")
            return
        kop = pu(IMG_BONS, " ", "BONNR", "DATUM", "OMSCHRIJVING", "FCT CD", "TOT BON €", "BET BEDR.", "€")
        items = [(b, bonregel(i + 1 - (i // 10) * 10, b)) for i, b in enumerate(lijst)]
        if printer:
            return _afdrukken(t, k, "BONS", kop, [r for _, r in items])
        _blader(t, kop, items, lambda b: _detail_bon(t, b))
    elif j9 == 1:
        kop = pu(IMG_LIJN, "BONNR", "DATUM", "AANT", "TYPENR + OMSCHRIJVING", "EENHEID PR ", "€")
        items = []
        for b in bons(k):
            if b["offerte"]:
                continue
            for ln in lijnen(b):
                items.append((b, pu(IMG_LIJN, f" {b['nr']:5d}", b["B"][2], ln["L"][4], ln["tekst"], ln["prijs"])))
        if not items:
            _melding(t, "GEEN LEVERINGSBONS BIJ DEZE KLANT")
            return
        if printer:
            return _afdrukken(t, k, "BONLIJNEN", kop, [r for _, r in items])
        _blader(t, kop, items, None, einde="DRUK RETURN (0=EINDE) : ",
                verder="VOLGENDE LIJNEN (JA=RETURN / EINDE=0) : ")
    elif j9 in (4, 5):
        if not k["P"][3]:
            _melding(t, "NOG GEEN FACTUREN BIJ DH A.")
            return
        if j9 == 4:
            kop = pu(IMG_FCT, "LN", "FACT NR", "DATUM", "TOTAAL EXCL.", "TOTAAL INCL.", "SALDO", "C", "BET.DAT.")
            items = list(factuurregels(k))
        else:
            kop = pu(IMG_FLN, "FACTNR", "FACT DAT", "AANTAL", "OMSCHRIJVING", "EENHEID PR.", "TOTAAL EXCL.", "B")
            items = list(factuurlijnen(k))
        if printer:
            return _afdrukken(t, k, "FACTUREN" if j9 == 4 else "FACTLIJNEN", kop, [r for _, r in items])
        _blader(t, kop, items, (lambda f01: Z._txt_fact(t, f01, False)) if j9 == 4 else None)
    elif j9 == 3:
        _melding(t, "WERKBONS: NIET MEER IN GEBRUIK")


def _klantscherm(t, k, d):
    while True:
        _kop(t, k)
        v = _menu(t)
        if v == "F9":
            Z._functies(t)
            t.at(22, 0, 80)
            t.invoer("DRUK RETURN : ", 2)
            continue
        if v in ("F3",):
            Z._verkoopcijfers(t, k, d)
            continue
        if v in ("", "0", "END", "ESC") or not v.isdigit():
            return
        n = int(v)
        j8, j9 = n // 10, n % 10
        if j8 not in (0, 1) or not 1 <= j9 <= 6:
            continue
        _job(t, k, j9, j8 == 1)


def start(t, d):
    t.cls()
    while True:
        t.at(21, 0, 160).at(21, 0).p("FACTUREN / LEVERINGS- WERKBONS - ALAIN -")
        t.at(22, 0)
        n1 = t.invoer("VIA NAAM/NR kl/Tel/Btw/Siem. nr/Postnr+straat(0=EINDE)? ", 30).strip()
        if n1 in ("0", "ESC", "END"):
            return
        if not n1 or n1 == ".":
            continue
        s8, nr, f = Z._analyse(n1)
        if s8 == -1:
            continue
        if nr is None:
            nr = Z._zoek(t, n1, s8)
        if nr is None:
            t.cls()
            continue
        k = Z._klant(nr)
        if k is None:
            t.at(20, 0, 80).p(f"FOUT BIJ OPHALEN KLANT {nr} - KLANT NR NIET OK")
            continue
        _klantscherm(t, k, d)
        t.cls()
