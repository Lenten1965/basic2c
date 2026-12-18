r"""
Taak 28 - PRIJSLIJSTEN VERWERKEN (FILEART1, D52, "OPZOEKEN VAN ARTIKELS MET TYPE VANUIT OVERGEZETTE ARTIKEL-FILE").

Omgezet: job 1 = overgezet artikelbestand verwerken, in vereenvoudigde vorm.
  - Leverancier kiezen uit de vaste tabellen van de Wang (huishoud zonder/met kortingsgroep, andere);
    elke leverancier heeft zijn vaste recordlayout (DATA 13235-13495: begin/lengte per veld).
  - Bestand uit PYTHON\werkkopie\prijsfiles (gezet door taak 29), testrecord tonen, dan verwerken.
  - Per record: typenr exact opzoeken in onze stock. Niet gevonden (of meerdere) -> lijst NIET GEVONDEN.
    Gevonden -> nieuwe lijstprijs (per stuk, eventueel uit verkoopprijs), controle prijsverschil > 10%
    (1 = doorgaan, 2 = vragen, 3 = overslaan), dan in de WERKKOPIE: P6(1) lijstprijs, P6(4) verkoopprijs,
    P6(5) nettoprijs (als het bestand ze geeft), S6(18) verpakking, S7(4) leverancier; stockwaarde in de
    lijsthoofding (S4 2/8/14) bijgewerkt zoals op de Wang. Prijswijzigingen -> lijst PRIJSWIJZIGINGEN.
  - Niet overgenomen: prijscodes (C6) herberekenen, kortingsgroepen uit '0000', opnemen in '0000'.
    Proefdraaien zonder bewaren kan (alleen de lijsten maken).
Ook omgezet (werkkopie):
  5 = ARTIKEL KORTINGSGROEPEN (9955): KORTGRP2 op D95, 10 blokken van 99 groepen (naam 4 + voorletter 2,
      VK-codes 1-6, INK-code, artikelgroep, leveranciernr) -> PYTHON\werkkopie\kortgrp2.json
  7 = ONZE ARTIKELS AANPASSEN VIA LEV KORTINGSGROEP (10685): prijscodes C6, artikelgroep C7(6), leverancier
      S7(4) en inkoopcode C6(7) (met correctie stockwaarde S4) uit de kortingsgroep, per lijstbereik
  8 = PARAMETERS (17555): PRSPARAM op D95 (PA 1-100) -> PYTHON\werkkopie\prsparam.json
  2 = ARTIKELS UIT 'NOTFOUND' AUTOMATISCH IN STOCK OPNEMEN (6470): NOTFOUND = de niet gevonden records van de
      laatste (bewaarde) job 1, in PYTHON\werkkopie\notfound.json. Zelf lijstnr + vanaf lijn, of nieuwe lijsten
      vanaf een lijstnr met interval. Het artikel krijgt de prijscodes van zijn kortingsgroep (KORTGRP2) of van de
      lijsthoofding, en wordt uit '0000' geschrapt.
  3 = SCHRAPPEN VAN ELEMENTEN IN '0000' VIA NOTFOUND (9700)
  4 = ALFAB SORT '0000' (ARTHAAL6): niet nodig, Python zoekt op typenr zonder volgorde.
  6 = VERBETEREN ARTIKEL IN '0000' (11105): op typenr, REC<nr> of 99 = nieuw; 99 bij een veld = wissen.
'0000' = EXPORT\uit\artikels_0000.csv met de wijzigingen uit PYTHON\werkkopie\0000.json erover (Data.artikels_0000).
"""
import copy
import json
import os

from .. import artindex
from ..data import Gelijktijdig, s4_plus
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af
from ..config import WERK, schrijf_json
from ..platters import open_platter
from .gbflopp1 import DOEL, overgezet

KG_PAD = os.path.join(WERK, "kortgrp2.json")
NF_PAD = os.path.join(WERK, "notfound.json")
PA_PAD = os.path.join(WERK, "prsparam.json")


def _txt(b):
    return b.decode("latin-1") if isinstance(b, bytes) else str(b)


def kortgroepen():
    """KORTGRP2: lijst van 990 dicts {nr, naam, vl, vk[6], ink, artgr, lev, x10} (werkkopie heeft voorrang)."""
    try:
        with open(KG_PAD, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    v = open_platter("D95").dc("KORTGRP2")
    uit = []
    for blok in range(len(v) // 1089):
        b = v[blok * 1089:(blok + 1) * 1089]
        for i in range(99):
            h = b[99 + i * 10:99 + i * 10 + 10]
            n = _txt(b[i]).ljust(6)
            uit.append({"nr": blok * 99 + i + 1, "naam": n[:4], "vl": n[4:6], "vk": list(h[:6]), "ink": h[6],
                        "artgr": int(h[7]), "lev": int(h[8]), "x10": h[9]})
    return uit


def zoek_groep(groepen, naam):
    naam = naam[:4].upper()
    for g in groepen:
        if g["naam"].upper() == naam and naam.strip() not in ("", "."):
            return g
    return None


def parameters():
    """PRSPARAM: (PA[1..100], PA$[1..100]) als lijsten met index 0 ongebruikt."""
    try:
        with open(PA_PAD, encoding="utf-8") as f:
            j = json.load(f)
            return j["pa"], j["tekst"]
    except (OSError, ValueError, KeyError):
        pass
    v = open_platter("D95").dc("PRSPARAM", 200)
    return [0] + [int(x) for x in v[:100]], [""] + [_txt(x).rstrip() for x in v[100:200]]


def pas_aan(a, h, g, prsgr, prsgr0, p21, p22):
    """10845-11045 voor een artikel a in lijsthoofd h met groep g. Geeft True als iets wijzigde."""
    c6, c7, s7, s6, p6, s4 = a["C6"], a["C7"], a["S7"], a["S6"], a["P6"], h["S4"]
    ch = False
    if p21:
        n = round(g["vk"][2] * 10 ** 5)
        if c6[2] != n:
            c6[2], ch = n, True
    else:
        for x1 in range(1, 7):
            if prsgr != 99 and ((prsgr0 and prsgr == x1) or (not prsgr0 and prsgr != x1)):
                continue
            if p22 and x1 in (3, 5):
                continue
            n = round(g["vk"][x1 - 1] * 10 ** 5)
            if c6[x1 - 1] != n:
                c6[x1 - 1], ch = n, True
    if g["artgr"] and c7[5] != g["artgr"]:
        c7[5], ch = g["artgr"], True
    if g["lev"] and s7[3] != g["lev"]:
        s7[3], ch = g["lev"], True
    n = round(g["ink"] * 10 ** 5)
    if c6[6] != n and (prsgr == 99 or (prsgr0 and prsgr != 7) or (not prsgr0 and prsgr == 7)):
        oud = c6[6] / 10 ** 5
        if not p6[4]:
            for k, st in ((1, 0), (7, 6), (13, 12)):
                if s6[st]:
                    s4_plus(s4, k, -round(s6[st] * (oud - g["ink"]) * p6[0]))
        c6[6], ch = n, True
    return ch

# (naam, levnr, layout) - DATA 0610-0680 en 12480-12495
HUIS_ZONDER = [("SIEMENS(SE)", 20367, "BSH"), ("SIEMENS BOILERS", 20367, "BSHB"), ("PHILIPS BRUIN", 20040, "PHILIPS"),
               ("BOSE", 20243, "BOSE"), ("SAMSUNG", 20040, "SAMSUNG"), ("DIMPLEX", 20224, "ATAG")]
HUIS_MET = [("ATAG(GORENJE)", 20468, "ATAG"), ("BOSCH", 20367, "BOSCH"), ("PHILIPS KLEIN", 20040, "PHILIPS"),
            ("SMEG", 20112, "SMEG"), ("NOVY", 20224, "SMEG"), ("LIEBHERR", 20489, "SMEG"), ("DOMO", 20182, "DOMO"),
            ("BORETTI", 20488, "PIONEER")]
ANDERE = [("SIEMENS", 20550, "SIEMENSLS"), ("GIRA", 20254, "GIRA"), ("ESYLUX", 20605, "ESYLUX"),
          ("LEGRAND", 20096, "LEGRAND"), ("NIKO", 20151, "NIKO"), ("BASALTE", 20609, "BASALTE"),
          ("PREFLEXIBEL", 20526, "PREFLEX"), ("GEWISS", 20392, "GEWISS"), ("HUPPERTZ", 20146, "HUPPERTZ"),
          ("VECOLUX", 20704, "VECOLUX"), ("SIEDLE", 20120, "SIEDLE"), ("ABB", 20078, "ABB"),
          ("ARTSOUND", 20270, "ARTSOUND"), ("KEF", 20633, "KEF"), ("BRUCK-BEG", 20266, "BRUCK")]
AFKORT = {"HUIS_ZONDER": ["S", "S", "P", "B", "SA", "D"], "HUIS_MET": ["B", "P", "SM", "N", "LH", "DO", "PI"],
          "ANDERE": ["S", "G", "EL", "LG", "NI", "BA", "PR", "GW", "H", " ", "SI", "AB", "AS", "KE", "BR"]}

# recordlengte en 20 x (begin, lengte); velden: 1 type, 2 type lev, 3 omschr, 4 lijstprs, 5 verkoopprs,
# 6 nettoprs, 7 stukprs, 8 verpakking, 9 recupel, 10 bebat, 11 kortgrp, 12 btw, 13 barcd, 14 toeslag,
# 15 GN8, 16 gewicht, 17 status, 18 prijscd 3, 19 min bestel, 20 lev kortgrp
_L = {
    "BSH": (116, "1,20,0,20,21,50,71,9,80,9,89,9,98,1,99,1,100,3,0,1,0,5,0,2,103,13,0,0,0,0,0,0,116,1,0,0,0,1,0,0"),
    "BSHB": (122, "1,20,21,20,41,50,91,9,100,9,109,9,118,1,119,1,120,3,0,1,0,5,0,2,0,13,0,0,0,0,0,0,0,1,0,0,0,1,0,0"),
    "BOSCH": (121, "1,20,0,20,21,50,71,9,80,9,89,9,98,1,99,1,100,3,0,1,116,5,0,2,103,13,0,0,0,0,0,0,121,1,0,0,0,1,0,0"),
    "SIEDLE": (119, "1,20,21,20,41,50,91,9,0,9,0,9,100,1,101,1,0,3,0,1,102,5,0,2,107,13,0,0,0,0,0,0,0,1,0,0,0,1,0,0"),
    "ESYLUX": (103, "1,20,0,20,21,50,71,9,0,9,0,9,80,1,81,1,82,3,85,1,86,5,0,2,91,13,0,0,0,0,0,0,0,1,0,0,0,1,0,0"),
    "LEGRAND": (131, "1,20,21,20,41,50,91,9,0,9,0,9,100,1,101,4,105,3,108,1,109,5,0,2,119,13,0,0,0,0,0,0,0,1,0,0,0,1,114,5"),
    "ABB": (132, "1,20,21,20,41,50,91,9,0,9,0,9,100,5,105,5,0,3,0,1,110,5,0,2,120,13,0,0,0,0,0,0,0,1,0,0,0,1,115,5"),
    "SIEMENSLS": (127, "1,20,21,20,41,50,91,9,0,9,0,9,100,5,105,5,0,0,0,0,110,5,0,0,115,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "PHILIPS": (93, "1,20,21,20,41,50,91,9" + ",0" * 32),
    "BOSE": (116, "1,20,0,20,21,50,71,9,80,9,89,9,98,1,99,1,114,3,113,1,0,5,0,0,100,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "ARTSOUND": (133, "1,20,21,20,41,50,91,9,0,9,100,9,109,1,110,1,111,3,114,1,115,5,0,0,120,13,0,0,0,0,0,0,133,1,0,0,0,0,0,0"),
    "PIONEER": (131, "1,20,21,20,41,50,91,9,0,9,100,9,109,1,110,1,111,3,0,1,114,5,0,0,119,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "SAMSUNG": (112, "1,20,0,20,21,50,71,9,0,9,80,9,89,1,90,1,91,3,0,1,0,5,0,0,94,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "KEF": (119, "1,20,21,20,41,50,91,9,0,9,109,9,100,1,101,1,0,3,0,1,102,5,0,0,107,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "ANDERE": (128, "1,20,21,20,41,50,91,9" + ",0" * 32),
    "GIRA": (100, "1,20,0,0,21,50,71,9,0,0,0,0,80,1,81,1,0,0,0,0,82,5,0,0,87,13,0,0,0,0,0,0,100,1,0,0,0,0,0,0"),
    "BASALTE": (119, "1,20,21,20,41,50,91,9,0,9,0,9,100,1,101,1,0,0,0,0,102,5,0,0,107,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "PREFLEX": (121, "1,20,21,20,41,50,91,9,0,9,0,9,100,1,101,3,0,0,0,0,104,5,0,0,109,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "BRUCK": (128, "1,20,21,20,41,50,91,9,0,9,0,9,100,1,101,1,102,3,0,0,105,5,0,0,115,13,0,0,0,0,0,0,0,0,0,0,0,0,110,5"),
    "VECOLUX": (119, "1,20,21,20,41,50,91,9,0,0,0,0,100,1,101,1,0,3,0,1,102,5,0,0,107,13,0,0,0,0,0,1,0,0,0,0,0,0,0,0"),
    "NIKO": (127, "1,20,21,20,41,50,91,9,0,0,0,0,100,3,103,3,106,3,109,1,110,5,0,0,115,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "ATAG": (140, "1,20,21,20,41,50,91,9,100,9,109,9,118,1,119,1,120,3,0,1,123,5,0,0,128,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "SMEG": (123, "1,20,21,20,41,50,91,9,0,9,0,9,100,1,101,1,102,3,0,1,105,5,0,0,110,13,0,0,0,0,0,0,123,1,0,0,0,0,0,0"),
    "DOMO": (133, "1,20,21,20,41,50,91,9,100,9,0,9,109,1,110,3,113,3,0,1,129,5,0,0,116,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "GEWISS": (86, "1,20,0,20,21,50,71,9,0,9,0,9,80,1,81,1,0,3,0,1,82,5,0,0,0,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
    "HUPPERTZ": (131, "1,20,21,20,41,50,91,9,0,9,0,9,100,5,105,5,110,3,113,1,127,5,0,0,113,13,0,0,0,0,0,0,0,0,0,0,0,0,0,0"),
}
NAMEN = {1: "TYPE", 2: "TYPE LEV", 3: "OMSCHR", 4: "LIJST PRS", 5: "AANBEV. VERKOOPPRS", 6: "NETTO PRIJS",
         7: "STUKPRIJS", 8: "VERPAKKINGEENHEID", 9: "RECUPEL CD", 13: "BARCD", 20: "LEV. KORTINGSGROEP"}

R5355 = "#################### ################################################## ########.## ########.## ####"


def layout(code):
    r, s = _L[code]
    v = [int(x) for x in s.split(",")]
    return r, {i + 1: (v[2 * i], v[2 * i + 1]) for i in range(20)}


def velden(rec, f1):
    uit = {}
    for k, (b, ln) in f1.items():
        uit[k] = rec[b - 1:b - 1 + ln].strip() if b and ln else ""
    return uit


def getal(s):
    """GOSUB 7215: eerst gewoon, anders '.' (duizendtallen) weg en ',' -> '.'."""
    s = (s or "").strip()
    if not s:
        return 0.0
    try:
        return float(s)
    except ValueError:
        try:
            return float(s.replace(".", "").replace(",", "."))
        except ValueError:
            return 0.0


def lees_bestand(naam, r):
    p = os.path.join(DOEL, naam + ".txt")
    with open(p, "rb") as f:
        regels = f.read().splitlines()
    return [x.decode("cp1252", "replace").ljust(r) for x in regels if x.strip()]


def nieuwe_prijzen(v, b7, recupel_incl=0.0):
    """4005-4380: lijstprijs P9(1), verkoopprijs P9(2), nettoprijs P9(3) per stuk (euro)."""
    p = getal(v[4])
    p6 = getal(v[5])
    if b7 == 2:
        p6 = round(p6 / 1.21, 2)
    elif b7 == 3:
        p6 = round((p6 - recupel_incl) / 1.21, 2)
    if p == 0 and p6 != 0:
        p = p6
    p8 = getal(v[6])
    s1 = int(getal(v[7]) or 1)
    f = 10 if s1 in (2, 10) else 100 if s1 in (3, 100) else 1000 if s1 in (4, 1000) else 1
    return round(p / f, 4), round(p6 / f, 4), round(p8 / f, 4)


def verwerk(d, recs, f1, lev, b7, a7, bewaren, vraag=None, nf=None):
    """Geeft (gewijzigd, niet_gevonden, tellers). gewijzigd: (typenr, omschr, nieuw, oud, lijst)."""
    gewijzigd, nietgev = [], []
    tel = {"records": 0, "gevonden": 0, "niet": 0, "overgeslagen": 0}
    lijsten = {}
    for rec in recs:
        v = velden(rec, f1)
        t = v[1]
        if not t:
            continue
        tel["records"] += 1
        tr = [x for x in artindex.zoek(t) if artindex.sleutel(x[3]) == artindex.sleutel(t)]
        if len(tr) != 1:
            if not tr and nf is not None:
                nf.append(rec)
            tel["niet"] += 1
            nietgev.append((t + ("+" if tr else ""), v[3], getal(v[4])))
            continue
        tel["gevonden"] += 1
        _, naam, i, *_ = tr[0]
        l = lijsten.get(naam) or copy.deepcopy(d.lijst(naam))
        lijsten[naam] = l
        a = l.artikels[i]
        p9 = nieuwe_prijzen(v, b7)
        if p9[0] == 0:
            tel["overgeslagen"] += 1
            nietgev.append((t + "*", v[3], 0.0))
            continue
        oud = a["P6"][0] / 100
        if oud and (p9[0] / oud > 1.1 or oud / p9[0] > 1.1) and a7 != 1:
            if a7 == 3 or not (vraag and vraag(a, oud, p9[0], v)):
                tel["overgeslagen"] += 1
                nietgev.append((t + "*", v[3], p9[0]))
                continue
        nieuw_c = [round(x * 100) for x in p9]
        if abs(nieuw_c[0] - a["P6"][0]) > 1:
            gewijzigd.append((a["A6"], a["B6"], p9[0], oud, naam))
            c7 = a["C6"][6] / 10 ** 5
            s6, p6, s4 = a["S6"], a["P6"], l.hoofd["S4"]
            for st, kol in ((s6[0], 1), (s6[6], 7), (s6[12], 13)):
                if not st:
                    continue
                oudw = st * p6[4] if p6[4] else st * p6[0] * c7
                nieuww = st * nieuw_c[2] if nieuw_c[2] else st * nieuw_c[0] * c7
                s4_plus(s4, kol, round(nieuww - oudw))
            p6[0] = nieuw_c[0]
        if nieuw_c[1]:
            a["P6"][3] = nieuw_c[1]
        if nieuw_c[2]:
            a["P6"][4] = nieuw_c[2]
        if v[8]:
            a["S6"][17] = int(getal(v[8]))
        if lev:
            a["S7"][3] = lev
    if bewaren:
        for naam, l in lijsten.items():
            d.bewaar_lijst(l, "FILEART1: prijzen uit leveranciersbestand")
    return gewijzigd, nietgev, tel


def _kies_lev(t):
    t.cls()
    t.at(4, 10)
    srt = t.getal("HUISHOUD=2 / ANDERE=1 : ", 1, "", leeg=0)
    if srt not in (1, 2):
        return None
    if srt == 2:
        t.at(5, 10)
        b2 = t.getal("BESTAND --- MET KORTINGS GRP=2 / ZONDER=1 : ", 1, "", leeg=0)
        if b2 not in (1, 2):
            return None
        tab = HUIS_MET if b2 == 2 else HUIS_ZONDER
    else:
        tab = ANDERE
    for i, (n, _, _) in enumerate(tab):
        t.at(7 + i // 2, 10 if i % 2 == 0 else 50).p(f"{i + 1:2d} = {n}")
    t.at(17, 10)
    b11 = t.getal("WELKE LEVERANCIER : ", 2, "", leeg=0)
    if not isinstance(b11, int) or not 1 <= b11 <= len(tab):
        return None
    return tab[b11 - 1]


def notfound():
    try:
        with open(NF_PAD, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def zoek_0000(d, typenr):
    k = artindex.sleutel(typenr)
    return [r for r in d.artikels_0000() if artindex.sleutel(r["typenr"]) == k]


def _nf_bereik(t, nf, rij):
    t.at(rij, 10, 69).p(f"NOTFOUND: {len(nf['recs'])} ELEMENTEN UIT {nf['bestand']} (LEVERANCIER {nf['lev']})")
    t.at(rij + 1, 10, 69)
    m7 = t.getal("AANTAL ELEMENT IN FILE 'NOTFOUND' OVERSLAAN (0=geen): ", 5, "0", leeg=0)
    t.at(rij + 2, 10, 69)
    t2 = t.getal("AANTAL ELEMENT VERWERKEN (RETURN=ALLE / 0=EINDE): ", 5, "", leeg=len(nf["recs"]))
    if not isinstance(m7, int) or not isinstance(t2, int) or t2 <= 0:
        return None
    return nf["recs"][m7:m7 + t2]


def job3(t, d):
    t.cls()
    t.at(2, 10).p("SCHRAPPEN VAN ELEMENTEN IN '0000' VIA NOTFOUND")
    t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\0000.json ").omgekeerd(False)
    nf = notfound()
    if not nf or not nf["recs"]:
        druk_return(t, "GEEN NOTFOUND - EERST JOB 1 (BEWAREN IN DE WERKKOPIE)", 20, 5)
        return
    recs = _nf_bereik(t, nf, 8)
    if not recs:
        return
    _, f1 = layout(nf["layout"])
    weg = {}
    for rec in recs:
        h = zoek_0000(d, velden(rec, f1)[1])
        if len(h) == 1:
            weg[h[0]["rec"]] = None
    t.at(13, 10, 69)
    if t.getal(f"{len(weg)} ELEMENTEN IN '0000' SCHRAPPEN (JA=1) : ", 1, "", leeg=0) == 1 and weg:
        d.bewaar_0000(weg, "geschrapt via NOTFOUND")
        druk_return(t, f"{len(weg)} ELEMENTEN GESCHRAPT IN '0000' (WERKKOPIE)", 20, 5)


def artikel_uit_rec(lijst, lijn, v, nf, groepen):
    """3140 + 5485: stockartikel uit een record van het leveranciersbestand."""
    from .werk import nieuw_artikel
    a = nieuw_artikel(lijst, lijn)
    a["A6"] = v[1][:20]
    a["A7"] = (v[2] or v[1])[:20]
    a["B6"] = v[3][:50]
    p9 = nieuwe_prijzen(v, nf.get("b7", 1))
    a["P6"][0], a["P6"][3], a["P6"][4] = (round(x * 100) for x in p9)
    if v[8]:
        a["S6"][17] = int(getal(v[8])) or 1
    a["S7"][3] = nf["lev"]
    kg = (v[20] or v[11])[:4].upper()
    g = zoek_groep(groepen, kg) if kg else None
    if g:
        a["H6"] = (g["naam"] + g["vl"])[:6]
        pas_aan(a, lijst.hoofd, g, 99, False, 0, 0)
    elif kg:
        a["H6"] = kg
    return a


def job2(t, d):
    t.cls()
    t.at(0, 10).p("ARTIKELS IN FILE 'NOTFOUND' AUTOMATISCH IN STOCK OPNEMEN")
    t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - wijzigingen gaan naar PYTHON\\werkkopie ").omgekeerd(False)
    nf = notfound()
    if not nf or not nf["recs"]:
        druk_return(t, "GEEN NOTFOUND - EERST JOB 1 (BEWAREN IN DE WERKKOPIE)", 20, 5)
        return
    t.at(5, 10).p("2 = TELKENS ZELF LIJSTNR INGEVEN")
    t.at(6, 10).p("1 = AUTOM. CREEREN VANAF BEPAALD LIJSTNR")
    t.at(8, 10)
    a8 = t.getal("WELKE JOB : ", 1, "", leeg=0)
    if a8 not in (1, 2):
        return
    from .endart0 import Nieuw
    nieuw = None
    doel = None
    vrij = []
    if a8 == 1:
        t.at(10, 10)
        c2 = t.invoer("GEEF BEGIN LIJSTNR (0 = EINDE) : ", 4).strip()
        if not c2.isdigit() or int(c2) == 0 or f"{int(c2):04d}" in d.lijstnamen():
            druk_return(t, "GEEF EEN NOG NIET GEBRUIKT LIJSTNR", 20, 5)
            return
        t.at(11, 10)
        c0 = t.getal("GEEF LIJST INTERVAL : ", 2, "5", leeg=5)
        t.at(12, 10)
        c3 = t.getal("AANTAL LIJNEN PER LIJST : ", 2, "40", leeg=40)
        t.at(13, 10)
        model = t.invoer("HOOFDING OVERNEMEN VAN LIJST : ", 4).strip().zfill(4)
        ml = d.lijst(model)
        if not (isinstance(c0, int) and isinstance(c3, int) and 1 <= c3 <= 44 and ml):
            druk_return(t, "ONGELDIGE INGAVE (MODEL-LIJST MOET BESTAAN)", 20, 5)
            return
        nieuw = Nieuw(d, int(c2), c0, c3)
    else:
        t.at(10, 10)
        c2 = t.invoer("GEEF LIJSTNR : ", 4).strip().zfill(4)
        doel = d.lijst(c2)
        if not doel:
            druk_return(t, f"LIJST {c2} BESTAAT NIET", 20, 5)
            return
        doel = copy.deepcopy(doel)
        t.at(11, 10).p(f"OMSCHR. : {doel.hoofd['B4']}")
        t.at(12, 10)
        m6 = t.getal("GEEF LIJNNR VANAF WELKE PLAATS : ", 2, "1", leeg=1)
        if not isinstance(m6, int) or not 1 <= m6 <= 44:
            return
        vrij = [k for k in range(m6, 45) if doel.artikels[k] is None or not doel.artikels[k].get("A6", "").strip(". ")]
        t.at(13, 10).p(f"{len(vrij)} LIJNEN VRIJ VANAF {m6}")
    recs = _nf_bereik(t, nf, 15)
    if not recs:
        return
    _, f1 = layout(nf["layout"])
    groepen = kortgroepen()
    weg = {}
    n = 0
    for rec in recs:
        v = velden(rec, f1)
        if not v[1] or v[1].startswith("."):
            continue
        if a8 == 2:
            if not vrij:
                break
            k = vrij.pop(0)
            doel.artikels[k] = artikel_uit_rec(doel, k, v, nf, groepen)
            doel.hoofd["C5"][6] += 1
        else:
            if nieuw.lijst is None or nieuw.lijst.hoofd["C5"][6] >= nieuw.per:
                nieuw._volgende(ml)
            l = nieuw.lijst
            k = next(x for x in range(1, 45) if l.artikels[x] is None)
            l.artikels[k] = artikel_uit_rec(l, k, v, nf, groepen)
            l.hoofd["C5"][6] += 1
        n += 1
        h = zoek_0000(d, v[1])
        if len(h) == 1:
            weg[h[0]["rec"]] = None
    t.at(20, 10, 69)
    if t.getal(f"{n} ARTIKELS OPNEMEN (WERKKOPIE) (JA=1) : ", 1, "", leeg=0) != 1:
        return
    if a8 == 2:
        d.bewaar_lijst(doel, "FILEART1 job 2: artikels uit NOTFOUND")
        nm = doel.naam
    else:
        nieuw.bewaar("FILEART1 job 2: nieuwe lijst voor NOTFOUND")
        nm = ", ".join(l.naam for l in nieuw.klaar)
    if weg:
        d.bewaar_0000(weg, "opgenomen in stock (NOTFOUND)")
    druk_return(t, f"{n} ARTIKELS OPGENOMEN IN {nm} - NADIEN ALFABETISCH SORTEREN (TAAK 21)"[:70], 22, 2)


V0000 = [("typenr", "TYPENR 1"), ("typenr_leverancier", "TYPENR 2"), ("omschrijving", "OMSCHRIJVING"),
         ("lijstprijs", "LIJSTPRIJS"), ("verkoopprijs", "VERKOOPPRIJS"), ("nettoprijs", "NETTOPRIJS"),
         ("stukprijs", "STUKPRIJS"), ("verpakkingseenheid", "VERPAKKING"), ("recupelcode", "RECUPELCD"),
         ("min_bestelling", "MIN BESTELLING"), ("prijsgroep", "ONZE ARTIKELGRP"),
         ("prijsgroep_leverancier", "LEV. ARTIKELGRP"), ("toeslag_cu_ag", "TOESLAGCD"), ("barcode", "BARCD"),
         ("gn8", "GN8 CODE"), ("gewicht", "GEWICHT (kg)"), ("besteldatum", "BESTELDATUM"),
         ("bestelcode_aantal", "BESTELCODE"), ("status", "STATUS"), ("bebatcode", "BEBATCD")]


def job6(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("VERBETEREN ARTIKEL IN '0000'-FILE")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\0000.json ").omgekeerd(False)
        t.at(20, 0)
        n01 = t.invoer("GEEF TYPENR (REC<nr>=PLAATS / 99=NIEUW ART. / 0=EINDE): ", 20).strip().upper()
        if n01 in ("", "0", "ESC"):
            return
        alle = d.artikels_0000()
        if n01 == "99":
            nr = max((int(r["rec"]) for r in alle), default=0) + 1
            r = {k: "" for k in alle[0]} if alle else {}
            r.update({"rec": str(nr), "typenr": "", "omschrijving": "", "lijstprijs": "0", "verpakkingseenheid": "1"})
        else:
            if n01.startswith("REC") and n01[3:].isdigit():
                hits = [x for x in alle if x["rec"] == n01[3:]]
            else:
                k = artindex.sleutel(n01)
                hits = [x for x in alle if artindex.sleutel(x["typenr"]).startswith(k)][:20]
            if not hits:
                druk_return(t, "ARTIKEL NIET GEVONDEN", 21, 0)
                continue
            if len(hits) > 1:
                t.cls()
                for i, h in enumerate(hits, 1):
                    t.at(i - 1, 0).p(f"{i:>2} {h['typenr']:<20} {h['omschrijving'][:40]:<40} {h['lijstprijs']:>10}")
                t.at(22, 0)
                n = t.getal("Als gewenste artikel op scherm is, nummer inbr, anders RETURN : ", 2, "", leeg=0)
                if not isinstance(n, int) or not 1 <= n <= len(hits):
                    continue
                hits = [hits[n - 1]]
            r = dict(hits[0])
        oud = dict(r)
        while True:
            t.cls()
            t.at(0, 0).p(f"ARTIKEL IN '0000' - REC {r['rec']}")
            for i, (k, lab) in enumerate(V0000, 1):
                t.at(i, 0).p(f"{i:>2} {lab:<16}: {r.get(k, '')}"[:79])
            t.at(22, 0, 79)
            n = t.getal("Geef nr te wijzigen (99=ALLES WISSEN / 0=EINDE): ", 2, "", leeg=0)
            if n == 99:
                t.at(22, 0, 79)
                if t.getal(f"ARTIKEL {r['typenr']} WISSEN UIT '0000' (JA=1) : ", 1, "", leeg=0) == 1:
                    d.bewaar_0000({r["rec"]: None}, f"{r['typenr']} gewist")
                break
            if not isinstance(n, int) or not 1 <= n <= len(V0000):
                if r != oud and r["typenr"].strip():
                    d.bewaar_0000({r["rec"]: r}, f"{r['typenr']} verbeterd")
                break
            k, lab = V0000[n - 1]
            t.at(22, 0, 79)
            w = t.invoer(f"GEEF NIEUWE {lab}: ", 50, r.get(k, "")).strip()
            if k == "typenr":
                w = w.upper().replace("-", " ").replace("/", " ").replace(",", ".")
            if k in ("lijstprijs", "verkoopprijs", "nettoprijs", "gewicht"):
                w = str(getal(w))
            r[k] = w


def job5(t, d):
    groepen = kortgroepen()
    while True:
        t.cls()
        t.at(0, 0).p("AANPASSEN ARTIKEL KORTINGSGROEPEN")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\kortgrp2.json ").omgekeerd(False)
        t.at(2, 10)
        m = t.invoer("WELKE CD AANPASSEN (0=EINDE) : ", 4).strip().upper()
        if m in ("", "0", "ESC"):
            return
        g = groepen[int(m) - 1] if m.isdigit() and 1 <= int(m) <= len(groepen) else zoek_groep(groepen, m)
        if not g:
            continue
        t.at(5, 0).p(f"{'NR':>3} {'OMSCHR':<6} VL {'INK':>7} " + " ".join(f"VK {i:<4}" for i in range(1, 7))
                     + " ARTGRP LEVCNR")
        t.at(6, 0).p(f"{g['nr']:>3} {g['naam']:<6} {g['vl']:<2} {g['ink']:7.3f} "
                     + " ".join(f"{x:7.3f}" for x in g["vk"]) + f" {g['artgr']:>6} {g['lev']:>6}")
        nieuw = copy.deepcopy(g)
        t.at(8, 0)
        nieuw["naam"] = t.invoer("NIEUWE OMSCHR : ", 4, g["naam"].rstrip()).upper()[:4].ljust(4)
        t.at(9, 0)
        nieuw["vl"] = t.invoer("NIEUWE VOORLET: ", 2, g["vl"].rstrip())[:2].ljust(2)

        def num(r, lab, w):
            t.at(r, 0).p(f"{w}").at(r, 10)
            x = t.invoer(lab, 10, "").strip().replace(",", ".")
            try:
                return float(x) if x else w
            except ValueError:
                return w
        nieuw["ink"] = num(10, "NIEUWE INK CD : ", g["ink"])
        nieuw["vk"] = [num(11 + i, f"NIEUWE VERK CD {i + 1} : ", g["vk"][i]) for i in range(6)]
        nieuw["artgr"] = int(num(17, "NIEUWE ARTGROEP ", g["artgr"]))
        nieuw["lev"] = int(num(18, "NIEUW LEVERC.NR ", g["lev"]))
        if nieuw != g:
            groepen[g["nr"] - 1] = nieuw
            with d.lock, d.schrijfslot():
                schrijf_json(KG_PAD, groepen)
                d.log(f"KORTGRP2 {g['nr']} {nieuw['naam']}: {nieuw}")


def job7(t, d):
    t.cls()
    t.at(0, 0).p("PRIJSCODES AANPASSEN IN ONZE STOCK OP BASIS VAN ARTIKELKGROEP LEV")
    t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - wijzigingen gaan naar PYTHON\\werkkopie ").omgekeerd(False)
    namen = sorted(n for n in d.lijstnamen() if n != ".")
    t.at(5, 10)
    g1 = t.invoer("GEEF BEGIN LIJST : ", 4).strip()
    t.at(5, 45)
    g2 = t.invoer("EIND LIJST : ", 4, g1).strip()
    if not (g1.isdigit() and g2.isdigit()):
        return
    lijsten = [n for n in namen if int(g1) <= int(n) <= int(g2)]
    groepen = kortgroepen()
    t.at(7, 10)
    ag = t.invoer("GEEF ARTIKELGROEP (99=ALLE / 0=EINDE) : ", 4).strip().upper()
    if ag in ("", "0"):
        return
    if ag != "99" and not zoek_groep(groepen, ag):
        druk_return(t, f"KORTINGSGROEP {ag} NIET GEVONDEN", 20, 10)
        return
    t.at(8, 10)
    prsgr = t.getal("GEEF PRIJSCD TE WIJZIGEN (99=ALLE/7=INK/<0 ALLE UITGEZ.DEZE /0=EINDE): ", 3, "", leeg=0)
    if not isinstance(prsgr, int) or prsgr == 0 or (abs(prsgr) > 7 and prsgr != 99):
        return
    prsgr0 = prsgr < 0
    prsgr = abs(prsgr)
    pa, _ = parameters()
    t.at(10, 10).p(f"{len(lijsten)} LIJSTEN ({g1}-{g2}), P21={pa[21]} P22={pa[22]}")
    t.at(12, 10)
    if t.getal("VANAF NU AANPASSINGEN IN DE STOCKLIJSTEN (WERKKOPIE) (JA=1) : ", 1, "", leeg=0) != 1:
        return
    n_art = n_l = 0
    for naam in lijsten:
        l = copy.deepcopy(d.lijst(naam))
        ch0 = False
        for i, a in l.gevuld():
            k = a["H6"][:4]
            if k.strip() in ("", ".") or (ag != "99" and k.upper() != ag[:4]):
                continue
            g = zoek_groep(groepen, k)
            if g and pas_aan(a, l.hoofd, g, prsgr, prsgr0, pa[21], pa[22]):
                ch0 = True
                n_art += 1
        if ch0:
            d.bewaar_lijst(l, f"FILEART1 job 7: prijscodes via kortingsgroep {ag}")
            n_l += 1
    druk_return(t, f"{n_art} ARTIKELS IN {n_l} LIJSTEN AANGEPAST (WERKKOPIE)", 20, 5)


def job8(t, d):
    pa, tekst = parameters()
    gewijzigd = False
    while True:
        t.cls()
        t.at(0, 10).p("AANPASSEN PARAMETERS")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\prsparam.json ").omgekeerd(False)
        r = 2
        for i in range(1, 101):
            if tekst[i].strip() not in ("", ".") and r < 20:
                t.at(r, 0).p(f"{i:>3} {pa[i]} {tekst[i][:72]}")
                r += 1
        t.at(21, 0)
        j = t.getal("NR = PARAMETER / 999 = ALLE OP 0 / 0=EINDE : ", 3, "", leeg=0)
        if not isinstance(j, int) or j == 0:
            break
        if j == 999:
            pa = [0] * 101
            gewijzigd = True
            continue
        if not 1 <= j <= 100:
            continue
        t.cls()
        t.at(10, 0).p(f"PARAMETER: {j}")
        t.at(11, 0).p("OMSCHRIJVING:")
        t.at(12, 0)
        tekst[j] = t.invoer("", 78, tekst[j]).rstrip()
        t.at(13, 0).p(f"WAARDE : {pa[j]}").at(13, 50)
        v = t.getal("NIEUWE WAARDE: ", 1, str(pa[j]), leeg=pa[j])
        if v in (0, 1):
            pa[j] = v
        gewijzigd = True
    if gewijzigd:
        with d.lock, d.schrijfslot():
            schrijf_json(PA_PAD, {"pa": pa, "tekst": tekst})
            d.log("PRSPARAM gewijzigd")


def start(t, d):
    while True:
        t.cls()
        t.at(0, 20).p("OPZOEKEN VAN ARTIKELS VANAF GECOPIEERD ARTIKEL BESTAND")
        t.at(5, 10).p("8 = PARAMETERS AANPASSEN")
        t.at(6, 10).p("7 = ONZE ARTIKELS AANPASSEN VIA LEV KORTINGSGROEP")
        t.at(8, 10).p("5 = ARTIKEL KORTINGSGROEPEN")
        t.at(7, 10).p("6 = ARTIKEL VERBETEREN IN '0000'")
        t.at(9, 10).p("4 = ALFAB SORT '0000'  (NIET NODIG)")
        t.at(10, 10).p("3 = ARTIKELS SCHRAPPEN IN '0000' VIA NOTFOUND")
        t.at(11, 10).p("2 = ARTIKELS IN FILE 'NOTFOUND' AUTOMATISCH IN STOCK OPNEMEN")
        t.at(12, 10).p("1 = OVERGEZETTE ARTIKEL BESTAND VERWERKEN")
        t.at(14, 10).p("0 = EINDE")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - wijzigingen gaan naar PYTHON\\werkkopie, NIET naar de Wang ").omgekeerd(False)
        t.at(16, 10)
        b10 = t.getal("WELKE JOB : ", 1, "", leeg=0)
        if b10 in (0, "ESC"):
            return
        if b10 == 4:
            druk_return(t, "IN PYTHON NIET NODIG: '0000' WORDT OP TYPENR GEZOCHT", 20, 10)
            continue
        if b10 in (2, 3, 5, 6, 7, 8):
            try:
                {2: job2, 3: job3, 5: job5, 6: job6, 7: job7, 8: job8}[b10](t, d)
            except Gelijktijdig as e:
                druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
            continue
        if b10 != 1:
            druk_return(t, "DEZE JOB IS NOG NIET OMGEZET NAAR PYTHON", 20, 10)
            continue
        lev = _kies_lev(t)
        if not lev:
            continue
        naam_lev, levnr, code = lev
        r, f1 = layout(code)
        t.cls()
        t.at(2, 10).p("OVERGEZETTE ARTIKEL BESTAND VERWERKEN")
        t.at(4, 10).p(f"LEVERANCIER : {naam_lev}  ({levnr}, layout {code}, record {r})")
        t.at(15, 10)
        a7 = t.getal("BIJ TE GROOT PRIJSVERSCHIL (3=OVERSLAAN/2=VRAGEN/1=DOORGAAN): ", 1, "3", leeg=3)
        t.at(17, 10)
        b7 = t.getal("VERKOOPPRIJS (3=INCL BTW&RECUPEL / 2=INCL BTW / 1=EXCL BTW): ", 1, "1", leeg=1)
        files = overgezet()
        t.at(19, 10).p(("BESTANDEN: " + ", ".join(files))[:68] if files else "GEEN BESTANDEN - EERST TAAK 29")
        t.at(20, 10)
        f0 = t.invoer("GEEF FILE NAAM : ", 8, "LEVFILE").strip().upper()
        if f0 in ("", ".", "0") or f0 not in files:
            if f0 not in ("", ".", "0"):
                druk_return(t, f"OPGEGEVEN FILE : '{f0}' NIET GEVONDEN", 21, 10)
            continue
        recs = lees_bestand(f0, r)
        if not recs:
            druk_return(t, "BESTAND IS LEEG", 21, 10)
            continue
        v = velden(recs[0], f1)
        t.cls()
        t.at(6, 1).p("TEST RECORD")
        ln = 8
        for k, n in NAMEN.items():
            if f1[k][0]:
                t.at(ln, 10).p(f"{n}: {v[k]}")
                ln += 1
        t.at(22, 10)
        if t.getal("ALLES OK = 1 / FOUT = RETURN : ", 1, "", leeg=0) != 1:
            continue
        t.at(22, 10, 69)
        bew = t.getal("1 = IN DE WERKKOPIE AANPASSEN / 2 = ALLEEN LIJSTEN (PROEF) : ", 1, "2", leeg=2)

        def vraag(a, oud, nieuw, v):
            t.cls()
            t.p("oude info").at(1, 0).p(f"type 1:{a['A6']:<20} {oud:12.2f}").at(2, 0).p(a["B6"])
            t.at(4, 0).p("nieuwe info").at(5, 0).p(f"type 1:{v[1]:<20} {nieuw:12.2f}").at(6, 0).p(v[3])
            t.at(8, 0)
            return t.getal("TE GROOT PRIJSVERSCHIL (TOCH AANPASSEN=1 / OVERSLAAN=RETURN): ", 1, "", leeg=0) == 1

        try:
            t.cls()
            t.at(10, 10).p("BEZIG MET VERWERKEN ...")
            nf = []
            gew, niet, tel = verwerk(d, recs, f1, levnr, b7, a7, bew == 1, vraag, nf)
            if bew == 1:
                with d.lock, d.schrijfslot():
                    schrijf_json(NF_PAD, {"bestand": f0, "layout": code, "lev": levnr, "b7": b7, "recs": nf})
                    d.log(f"NOTFOUND: {len(nf)} records uit {f0}")
        except Gelijktijdig as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
            continue
        rap = Rapport(f"PRS{f0}", liggend=True)  # FILEART1: /LC
        rap.p(f"PRIJSWIJZIGINGEN {naam_lev} - BESTAND {f0}" + ("" if bew == 1 else "  (PROEF, NIET BEWAARD)"))
        rap.p(f"{'TYPENR':<20} {'OMSCHRIJVING':<50} {'NIEUW':>11} {'OUD':>11} LIJST")
        for g in gew:
            rap.p(f"{g[0]:<20.20} {g[1]:<50.50} {g[2]:11.2f} {g[3]:11.2f} {g[4]}")
        rap.p("")
        rap.p(f"NIET GEVONDEN / NIET VERWERKT ({len(niet)})   + = meerdere, * = prijsfout of te groot verschil")
        for n in niet:
            rap.p(f"{n[0]:<21.21} {n[1]:<50.50} {n[2]:11.2f}")
        rap.p("")
        rap.p(f"RECORDS: {tel['records']}  GEVONDEN: {tel['gevonden']}  NIET GEVONDEN: {tel['niet']}  "
              f"OVERGESLAGEN: {tel['overgeslagen']}  PRIJSWIJZIGINGEN: {len(gew)}")
        t.cls()
        t.at(4, 10).p(f"RECORDS VERWERKT    : {tel['records']}")
        t.at(5, 10).p(f"GEVONDEN            : {tel['gevonden']}")
        t.at(6, 10).p(f"NIET GEVONDEN       : {tel['niet']}")
        t.at(7, 10).p(f"OVERGESLAGEN        : {tel['overgeslagen']}")
        t.at(8, 10).p(f"PRIJSWIJZIGINGEN    : {len(gew)}" + ("  (BEWAARD IN WERKKOPIE)" if bew == 1 else "  (PROEF)"))
        keuze = kies_uitvoer(t, 14, 10)
        if keuze:
            lever_af(t, rap, keuze)
