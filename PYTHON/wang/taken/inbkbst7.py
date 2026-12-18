r"""
Taak 20 - INBOEKEN BESTELLINGEN (INBKBST7, D52, "INBOEKEN VAN BESTELLINGEN").

Omgezet (alleen lezen uit de kopie):
  3 = LIJST LOPENDE BESTELBRIEVEN (9900): nr, leverancier, naam, datum, file, afgewerkt, per bestellijst
  8 = OVERZICHT ARTIKELS IN BESTELLING (25180): T1, T2 of alle; backorder / volledig geleverd / alle,
      gesorteerd op typenr: typenr, bestelbrief, datum, aantal besteld, geleverd, gefactureerd.
  6 = FACTURATIE (2000, "CONTROLEREN FACTUUR OP BASIS BESTELBRIEF"): per geleverde, nog niet gefactureerde
      lijn het aantal gefactureerd ingeven (B1(5) += aantal). Is alles geleverd en gefactureerd, dan kan de
      bestelbrief gewist (gearchiveerd) worden. WERKKOPIE: de brief gaat naar werkkopieestel\D91\<file>.json,
      wissen = markering in werkkopieestel\gewist.json.
  1 = INBOEKEN GOEDEREN VIA BESTELBRIEF (1330): per nog niet volledig geleverde lijn het aantal geleverd;
      artikel (5350): stock S6(1) += aantal, waarde lijsthoofd S4(2), backorders S7(1) verminderd (of S7(1..3)
      op 0), laatste levering S7(5) = leveringsdatum; bestelbrief B1(4) += aantal, volledig geleverd -> AFW = 1.
  5 = INBOEKEN GOEDEREN zonder bestelbrief (14070): typenr of lijst/lijn, aantal, leveringsdatum.
  Stock gaat naar de werkkopie van de lijsten (Data.bewaar_lijst), de brief naar werkkopie\bestel.
  2 = WISSEN VAN BESTELBRIEVEN (1720): waarschuwing als nog niet alles geleverd is; markering in de werkkopie.
  7 = VERBETEREN BESTELBRIEF (21870): per lijn typenr, omschrijving, prijs, besteld, geleverd, gefactureerd,
      lijst/lijn, F4-code en extra korting wijzigen (werkkopie).
Niet omgezet: 4 verbeteren lijst lopende bestellingen (de /BLIJST-index zelf), artikels uit lijst '0000'
(opnemen in onze stock), historiek artikels (D18), gearchiveerde bestelbrieven.
"""
import copy

from .. import artindex, bestel
from ..data import Gelijktijdig, s4_plus
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu
from ..relaties import relatie

R10020 = "   ####  ! ##### ! ############################## ! ##,##,## ! #### ! ####"
R5310 = "##########################################!##.##!####!####!####!###,###.##!####"
R26430 = " #################### !  #### ! ##,##,## ! #### ! #### ! ####"
NAAM = {1: "Depagas & Marnix", 2: "Mieke"}


def lopende(t6, datum):
    r = Rapport(f"BLIJST{t6}")
    r.p(f"LIJST LOPENDE BESTELBRIEVEN (/BLIJST{t6}) OP DATUM : {datum:%d%m%y}")
    r.p("")
    r.p(NAAM[t6])
    r.p("")
    r.p(pu(R10020, "NR", "LEV.NR", "NAAM", "DATUM", "FILE", "AFW"))
    r.p("")
    for _, f in bestel.bestellijst(t6):
        x = bestel.lees(f)
        if not x:
            continue
        h = x[0]
        naam = ""
        if h["lev"] == 99:
            naam = h["adres"][0]
        elif 20000 <= h["lev"] <= 20999:
            k = relatie(h["lev"])
            naam = k["N"][1] if k else ""
        r.p(pu(R10020, h["ref"], h["lev"], naam, h["datum"], f, h["afw"]))
    return r


def artikels(lijsten, j02):
    rij = []
    for t6 in lijsten:
        for _, f in bestel.bestellijst(t6):
            x = bestel.lees(f)
            if not x:
                continue
            h, ls = x
            for ln in ls:
                vol = ln["geleverd"] >= ln["aantal"]
                if (j02 == 1 and vol) or (j02 == 2 and not vol):
                    continue
                rij.append((ln["typenr"], h["ref"], h["datum"], ln["aantal"], ln["geleverd"], ln["b1"][4]))
    rij.sort(key=lambda x: x[0])
    r = Rapport("BESTART")
    r.p(pu(R26430, "TYPENR", "B NR", "DATUM", "A B", "A G", "A F"))
    r.p("")
    for x in rij:
        r.p(pu(R26430, *x))
    return r


def _kies_brief(t, titel):
    """1100-1290: bestellijst + bestelbriefnr -> (filenr, hoofd, lijnen, naam) of None."""
    t.cls()
    t.at(2, 10).p(titel)
    t.at(4, 10).p("1 = Depagas & Marnix (T1)").at(5, 10).p("2 = Mieke (T2)")
    t.at(7, 10)
    t6 = t.getal("WELKE BESTELLIJST : ", 1, "", leeg=0)
    if t6 not in (1, 2):
        return None
    while True:
        t.at(10, 10, 69)
        n5 = t.invoer("GEEF BESTELBRIEFNR. (0=EINDE) : ", 5).strip()
        if n5 in ("", "0", "ESC"):
            return None
        f = bestel.zoek(t6, n5)
        if not f:
            t.at(20, 10, 69).p(f"BESTELBRIEF {n5} NIET GEVONDEN")
            continue
        h, ls = bestel.lees(f)
        naam = h["adres"][0] if h["lev"] == 99 else ((relatie(h["lev"]) or {"N": ["", ""]})["N"][1])
        return n5, f, h, ls, naam


R5300 = "##### ####### ## ################################################# #########"


def boek(l, i, n8, n7):
    """5410-5470: n8 stuks geleverd op datum n7 (DDMMJJ) bij artikel i van lijst l (werkkopie)."""
    a = l.artikels[i]
    p6, c6, s7 = a["P6"], a["C6"], a["S7"]
    j1 = a["S6"][0] + n8
    s4 = l.hoofd["S4"]
    s4_plus(s4, 1, round(n8 * p6[4]) if p6[4] else round(n8 * p6[0] * c6[6] / 10 ** 5))
    if n8 >= s7[0]:
        s7[0] = s7[1] = s7[2] = 0
    else:
        s7[0] = max(0, s7[0] - n8)
    s7[4] = n7
    a["S6"][0] = j1


def _zoek_art(t, d, typenr):
    """Typenr -> (naam, lijn) of None (keuzelijst bij meerdere)."""
    from ..artindex import sleutel
    hits = artindex.zoek(typenr)
    exact = [h for h in hits if sleutel(h[3]) == sleutel(typenr)]
    hits = exact or hits
    if not hits:
        return None
    if len(hits) > 1:
        from . import zkart as ZK
        h = ZK.kies(t, hits)
        if h is None:
            return None
        hits = [h]
    return hits[0][1], hits[0][2]


def _datum6(t, rij, kol, tekst):
    import datetime as dt
    while True:
        t.at(rij, kol, 79 - kol)
        v = t.invoer(tekst, 6, f"{dt.date.today():%d%m%y}").strip()
        if v in ("0", "", "ESC"):
            return None
        try:
            dt.date(2000 + int(v[4:6]), int(v[2:4]), int(v[:2]))
            return int(v)
        except (ValueError, IndexError):
            continue


def _info(t, a, extra=""):
    t.wis_rijen(10, 19)
    t.at(10, 2).p(f"Typenr           : {a['A6']}")
    t.at(11, 2).p(f"Omschrijving     : {a['B6']}"[:77])
    t.at(12, 2).p(f"Aantal in stock  : {max(a['S6'][0], 0)}")
    t.at(13, 2).p(f"Backorders stock : {abs(min(a['S6'][0], 0))}")
    t.at(14, 2).p(f"In bestelling    : {a['S7'][0]}")
    t.at(15, 2).p(f"Bestelcode       : {a['S7'][2]}")
    t.at(16, 2).p("Besteldatum      : " + (pu(" ##,##,##", a["S7"][1]) if a["S7"][1] else "0"))
    if extra:
        t.at(17, 2).p(extra)


def _bewaar_lijsten(d, lijsten, reden):
    for l in lijsten.values():
        d.bewaar_lijst(l, reden)


def inboeken_brief(t, d):
    while True:
        x = _kies_brief(t, "INBOEKEN VAN BESTELLINGEN")
        if not x:
            return
        n5, f, h, ls, naam = x
        t.cls()
        for j, r in enumerate(h["adres"] if h["lev"] == 99 else [naam]):
            t.at(j, 45).p(r)
        t.at(4, 5).p(f"Onze REF. : {h['ref']}").at(5, 5).p(f"BESTELDAT : {h['datum']}")
        t.at(12, 10)
        if t.getal("IS DIT DE BEDOELDE BESTELLING (JA=RETURN / NEE=0) : ", 1, "", leeg=1) != 1:
            continue
        n7 = _datum6(t, 14, 10, "GEEF LEVERINGSDATUM (DDMMJJ) : ")
        if not n7:
            continue
        t.cls()
        t.at(0, 0).p(pu(R5300, "STOCK", "BESTELD", " ", "TYPE, OMSCHRIJVING", "AANT IN"))
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - stock en bestelbrief gaan naar PYTHON\\werkkopie ").omgekeerd(False)
        lijsten, s0, rij, stop = {}, 0, 2, False
        for ln in ls:
            b1 = ln["b1"]
            if b1[1] - b1[3] <= 0:
                continue
            if stop:
                s0 = 1
                continue
            plaats = None
            if ln["f4"] == 0 and ln["ptr"]:
                nm, i = f"{ln['ptr'] // 100:04d}", ln["ptr"] % 100
                l = lijsten.get(nm) or d.lijst(nm)
                if l and 1 <= i <= 44 and l.artikels[i] and l.artikels[i]["A6"].rstrip() == ln["typenr"]:
                    plaats = (nm, i)
            if plaats is None and ln["f4"] != 1:
                plaats = _zoek_art(t, d, ln["typenr"])
            if plaats is None:
                s0 = 1
                t.at(rij, 0, 80).p(pu("-#### ####### ## ##################################################", 0,
                                      b1[1] - b1[3], " ", ln["typenr"] + "  (NIET IN STOCK - NIET GEBOEKT)"))
                rij = rij + 1 if rij < 8 else 2
                continue
            nm, i = plaats
            l = lijsten.get(nm) or copy.deepcopy(d.lijst(nm))
            a = l.artikels[i]
            _info(t, a, f"In bestelling (brief): {b1[1] - b1[3]}")
            t.at(18, 2, 77)
            n = t.getal("Aantal geleverd  : ", 4, "", leeg=0)
            if n == "ESC":
                stop, s0 = True, 1
                continue
            n = n if isinstance(n, int) and n > 0 else 0
            if n:
                boek(l, i, n, n7)
                lijsten[nm] = l
                b1[3] += n
                ln["geleverd"] = b1[3]
            if b1[1] - b1[3] != 0:
                s0 = 1
            t.at(rij, 0, 80).p(pu("-#### ####### ## ##################################################",
                                  a["S6"][0], b1[1] - b1[3], " ", f"{a['A6'].rstrip()}, {a['B6']}", ) + f" {n:>5}")
            rij = rij + 1 if rij < 8 else 2
        t.wis_rijen(10, 19)
        if s0 == 0:
            h["afw"] = 1
        try:
            if lijsten or s0 == 0:
                with d.lock, d.schrijfslot():
                    bestel.bewaar_brief(h, ls)
                    d.log(f"BESTELBRIEF {n5} ({f}): goederen ingeboekt")
                _bewaar_lijsten(d, lijsten, f"INBKBST7: inboeken bestelbrief {n5}")
        except Gelijktijdig as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 21, 1)
            continue
        druk_return(t, "Einde van de bestelbrief" + (" - VOLLEDIG GELEVERD" if s0 == 0 else ""), 21, 1)


def inboeken_direct(t, d):
    t.cls()
    t.at(0, 10).p("INBOEKEN GOEDEREN")
    t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - stock gaat naar PYTHON\\werkkopie ").omgekeerd(False)
    n7 = None
    while True:
        t.at(22, 10, 69)
        n1 = t.invoer("GEEF TYPENR of LIJST/LIJNNR (0=EINDE) : ", 20).strip().upper()
        if n1 in ("", "0", "ESC"):
            return
        if len(n1) >= 6 and n1[4] == "/" and n1[5:].isdigit():
            plaats = (n1[:4], int(n1[5:]))
        else:
            plaats = _zoek_art(t, d, n1)
            if not plaats:
                t.at(20, 10, 69).p(f"TYPENR {n1} NIET GEVONDEN")
                continue
        nm, i = plaats
        l0 = d.lijst(nm)
        if not l0 or not 1 <= i <= 44 or not l0.artikels[i] or l0.artikels[i]["A6"].startswith("."):
            t.at(20, 10, 69).p(f"LIJST {nm} LIJN {i} NIET IN GEBRUIK")
            continue
        l = copy.deepcopy(l0)
        a = l.artikels[i]
        _info(t, a)
        t.at(21, 0, 79)
        n8 = t.getal("AANTAL GELEVERD (0=END) : ", 4, str(a["S7"][0] or ""), leeg=0)
        if not isinstance(n8, int) or n8 <= 0:
            continue
        n7 = _datum6(t, 21, 40, "LEVERINGSDATUM (DDMMJJ): ") if not n7 else n7
        if not n7:
            continue
        boek(l, i, n8, n7)
        try:
            d.bewaar_lijst(l, f"INBKBST7: {n8} x {a['A6'].rstrip()} ingeboekt")
        except Gelijktijdig as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 20, 1)
            continue
        t.at(20, 10, 69).p(f"{a['A6'].rstrip()}: {n8} INGEBOEKT, STOCK NU {a['S6'][0]}")


def wissen(t, d):
    while True:
        x = _kies_brief(t, "WISSEN VAN BESTELBRIEVEN")
        if not x:
            return
        n5, f, h, ls, naam = x
        t.at(12, 10).p(f"{naam}  REF {h['ref']}  BESTELDAT {h['datum']}")
        t.at(20, 0, 79)
        if any(ln["b1"][1] - ln["b1"][3] > 0 for ln in ls):
            t.p(f"BESTELLING : {n5} KAN NIET GEWIST WORDEN")
            t.at(21, 0, 79)
            y = t.getal("ER ZIJN NOG ELEMENTEN AANWEZIG (DRUK RETURN/WISSEN = 1 ) : ", 1, "", leeg=0)
        else:
            y = t.getal(f"BESTELBRIEF {n5} WISSEN (JA=1 / NEE=RETURN) : ", 1, "", leeg=0)
        if y == 1:
            with d.lock, d.schrijfslot():
                bestel.wis(f)
                d.log(f"BESTELBRIEF {n5} ({f}): gewist (werkkopie)")
            druk_return(t, f"BESTELBRIEF {n5} GEWIST IN DE WERKKOPIE", 22, 1)


B01 = ["TYPENR", "OMSCHRIJVING", "PRIJS", "BESTELD", "GELEVERD", "GEFACTUREERD", "LIJST/LIJN", "F4 (0/1/2)",
       "EXTRA KORTING"]


def verbeteren(t, d):
    while True:
        x = _kies_brief(t, "VERBETEREN VAN BESTELBRIEF")
        if not x:
            return
        n5, f, h, ls, naam = x
        gewijzigd = False
        k = 0
        while k < len(ls):
            deel = ls[k:k + 3]
            t.cls()
            t.at(0, 0).p(f"VERBETEREN BESTELBRIEF : {n5}   {naam}")
            for j, ln in enumerate(deel):
                b1, r0, nr0 = ln["b1"], j * 7 + 1, j * 9
                t.at(r0, 0).p(f"LIJN : {k + j + 1}")
                t.at(r0, 13).p(f"{nr0 + 1}={B01[0]}").at(r0, 30).p(f": {ln['typenr']}")
                t.at(r0 + 1, 13).p(f"{nr0 + 2}={B01[1]}").at(r0 + 1, 30).p(f": {ln['oms']}")
                t.at(r0 + 2, 13).p(f"{nr0 + 3}={B01[2]}").at(r0 + 2, 30).p(f": {ln['prijs']}")
                ptr = f"{b1[0] // 100}/{b1[0] % 100}" if ln["f4"] == 0 else str(b1[0])
                for i, (lab, w, lab2, w2) in enumerate([(B01[3], b1[1], B01[6], ptr), (B01[4], b1[3], B01[7], ln["f4"]),
                                                       (B01[5], b1[4], B01[8], ln["korting"])]):
                    t.at(r0 + 3 + i, 13).p(f"{nr0 + 4 + i}={lab}").at(r0 + 3 + i, 30).p(f": {w}")
                    t.at(r0 + 3 + i, 43).p(f"{nr0 + 7 + i}={lab2}").at(r0 + 3 + i, 64).p(f": {w2}")
            t.at(23, 0).omgekeerd(True).p(" WERKKOPIE ").omgekeerd(False)
            t.at(22, 0, 79)
            i02 = t.getal("GEEF NUMMER TE WIJZIGEN (RET=VOLG./0=EINDE) : ", 2, "", leeg=99)
            if i02 == 99:
                k += 3
                continue
            if not isinstance(i02, int) or i02 <= 0:
                break
            j, veld = (i02 - 1) // 9, (i02 - 1) % 9
            if j >= len(deel):
                continue
            ln, b1 = deel[j], deel[j]["b1"]
            t.at(22, 0, 79)
            v = t.invoer(f"GEEF NIEUWE WAARDE VOOR {B01[veld]} : ", 35).strip()
            if v == "":
                continue
            try:
                if veld == 0:
                    ln["typenr"] = v
                elif veld == 1:
                    ln["oms"] = v
                elif veld == 2:
                    ln["prijs"] = float(v.replace(",", "."))
                elif veld == 6:
                    n = int(v.replace("/", "")) if "/" not in v else int(v.split("/")[0]) * 100 + int(v.split("/")[1])
                    b1[0] = ln["ptr"] = n
                elif veld == 8:
                    ln["korting"] = float(v.replace(",", "."))
                    b1[2] = ln["f4"] * 10 ** 5 + int(round(ln["korting"] * 100))
                elif veld == 7:
                    ln["f4"] = int(v)
                    b1[2] = ln["f4"] * 10 ** 5 + int(round(ln["korting"] * 100))
                else:
                    b1[{3: 1, 4: 3, 5: 4}[veld]] = int(v)
                    ln["aantal"], ln["geleverd"] = b1[1], b1[3]
            except ValueError:
                continue
            gewijzigd = True
        if gewijzigd:
            with d.lock, d.schrijfslot():
                bestel.bewaar_brief(h, ls)
                d.log(f"BESTELBRIEF {n5} ({f}): verbeterd")


def facturatie(t, d):
    while True:
        x = _kies_brief(t, "CONTROLEREN FACTUUR OP BASIS BESTELBRIEF")
        if not x:
            return
        n5, f, h, ls, naam = x
        t.cls()
        t.at(0, 0).p(f"BESTELBRIEF: {n5}").at(0, 25).p(naam)
        t.at(1, 0).p(pu(R5310, "TYPE , OPMERKING", "EK %", "BEST.", "GEL.", "GEF.", "NETTO ST/PR", "A.F"))
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - gefactureerde aantallen gaan naar PYTHON\\werkkopie ").omgekeerd(False)
        s0 = s01 = 0
        gewijzigd = False
        ln0 = 3
        stop = False
        for ln in ls:
            b1 = ln["b1"]
            if b1[1] - b1[3] > 0:
                s0 = 1
            if stop or b1[3] == 0 or b1[4] >= b1[3]:
                continue
            s01 = 1
            pr0 = round(ln["prijs"] * (1 - ln["korting"] / 100), 2)
            if ln0 > 20:
                t.wis_rijen(3, 21)
                ln0 = 3
            t.at(ln0, 0, 80).p(pu(R5310, f"{ln['typenr']},{ln['oms']}", ln["korting"], b1[1], b1[3], b1[4], pr0, ""))
            while True:
                t.at(ln0, 75)
                n = t.getal("", 4, "", leeg=0)
                if n == "ESC":
                    stop = True
                    break
                if isinstance(n, int) and 0 <= n and b1[4] + n <= 9999:
                    break
            if stop:
                break
            if n == 0:
                s0 = 1
            else:
                b1[4] += n
                gewijzigd = True
            ln0 += 1
        if gewijzigd:
            with d.lock, d.schrijfslot():
                bestel.bewaar_brief(h, ls)
                d.log(f"BESTELBRIEF {n5} ({f}): facturatie gecontroleerd")
        if s01 == 0:
            druk_return(t, "Niets nieuw geleverd van deze bestelbrief", 22, 1)
        if s0 == 0 and not stop:
            t.at(22, 1, 79)
            if t.getal("Mag bestelbrief definitief gewist worden (WISSEN=1 / NEE=RETURN) : ", 1, "", leeg=0) == 1:
                with d.lock, d.schrijfslot():
                    bestel.wis(f)
                    d.log(f"BESTELBRIEF {n5} ({f}): gewist (werkkopie)")
                druk_return(t, f"BESTELBRIEF {n5} GEWIST IN DE WERKKOPIE", 22, 1)


def start(t, d):
    import datetime as dt
    while True:
        t.cls()
        for r, tekst in enumerate(["1 = INBOEKEN GOEDEREN VIA BESTELBRIEF", "2 = WISSEN VAN BESTELBRIEVEN",
                                   "3 = LIJST LOPENDE BESTELBRIEVEN", "4 = VERBETEREN LIJST LOP. BEST  (NOG NIET)",
                                   "5 = INBOEKEN GOEDEREN", "6 = FACTURATIE",
                                   "7 = VERBETEREN BESTELBRIEF", "8 = OVERZICHT ARTIKELS IN BESTELLING"]):
            t.at(4 + r, 10).p(tekst)
        t.at(13, 10).p("0 = EINDE")
        t.at(15, 10, 70)
        g0 = t.getal("WELKE JOB : ", 1, "", leeg=0)
        if g0 in (0, "ESC"):
            return
        if g0 in (1, 2, 5, 6, 7):
            {1: inboeken_brief, 2: wissen, 5: inboeken_direct, 6: facturatie, 7: verbeteren}[g0](t, d)
            continue
        if g0 not in (3, 8):
            druk_return(t, "DEZE JOB IS NOG NIET OMGEZET NAAR PYTHON", 20, 10)
            continue
        t.cls()
        if g0 == 3:
            t.at(0, 10).p("LIJST LOPENDE BESTELLINGEN")
            t.at(4, 10).p("1 = Depagas & Marnix (T1)").at(5, 10).p("2 = Mieke (T2)")
            t.at(7, 10)
            t6 = t.getal("WELKE BESTELLIJST : ", 1, "", leeg=0)
            if t6 not in (1, 2):
                continue
            rap = lopende(t6, getattr(d, "datum", None) or dt.date.today())
        else:
            t.at(0, 10).p("OVERZICHT ARTIKELS IN BESTELLING")
            t.at(3, 10).p("3 = ALLE BESTELBRIEVEN").at(4, 10).p("2 = ACTUELE BESTELLING T2 (Mieke)")
            t.at(5, 10).p("1 = ACTUELE BESTELLING Depagas & Marnix").at(7, 10).p("0 = EINDE")
            t.at(9, 10)
            j001 = t.getal("WELKE JOB : ", 1, "", leeg=0)
            if j001 not in (1, 2, 3):
                continue
            t.at(12, 10).p("3 = ALLE ARTIKELS IN BESTELBRIEVEN")
            t.at(13, 10).p("2 = ALLE ARTIKELS DIE VOLLEDIG GELEVERD ZIJN")
            t.at(14, 10).p("1 = ALLE ARTIKELS IN BACKORDER").at(16, 10).p("0 = EINDE")
            t.at(18, 10)
            j02 = t.getal("WELKE JOB : ", 1, "", leeg=0)
            if j02 not in (1, 2, 3):
                continue
            t.at(20, 10).p("BEZIG ...")
            rap = artikels([1, 2] if j001 == 3 else [j001], j02)
        keuze = kies_uitvoer(t, 21, 10)
        if keuze:
            lever_af(t, rap, keuze)
