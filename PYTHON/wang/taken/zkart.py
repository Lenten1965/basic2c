"""
Taak 6 - CONSULTEREN ARTIKELS (ZKART0, "OPZOEKEN ARTIKELS", D52 nr 3, 26/07/05).

Invoer op rij 21: "TYPE OF LIJST/LNNR -  F9 = FUNCTIES (0=EINDE) : "
  * lijst/lijn  (bv. 0062/12)  -> dat artikel
  * typenummer (of het begin ervan) -> zoeken in alle stocklijsten (sleutel zonder spaties, hoofdletters),
    bij meerdere treffers een keuzelijst; niets gevonden -> het "0000"-artikelbestand.
Schermindeling volgens regels 3740-4290 (labels) en 1650-2410 (waarden). Alleen lezen.
F4 = prijzen tonen/verbergen, F9 = functietoetsen. De andere functies (barcode, statistiek, foto, ...)
zijn niet omgezet.
"""
from .. import artindex
from ..data import sleutel
from ..gemeen import ddmmjj_naar_tekst, druk_return
from ..prijzen import Rekenaar, artikel_codes, wround

DR0 = 15
TITEL = "OPZOEKEN VAN ARTIKELS   - NEW"


def labels(t, toon_prijzen):
    t.cls()
    t.at(0, 0).box(1, 46)
    t.at(0, 2).kleur("groen").p("STOCKLIJST NR:")
    t.at(0, 30).p("LIJN NR:")
    t.at(2, 0).p("TYPE   : ")
    t.at(2, 35).p("ART CODE : ")
    t.at(3, 0).p("OMSCHR : ")
    t.at(5, 0).kleur("olijf").p("Aantal in STOCK   :").kleur("groen")
    t.at(5, 35).p("IN BESTELLING      :")
    t.at(6, 0).p("BACKORDERS STOCK  :")
    t.at(6, 35).p("BESTELDATUM        :")
    t.at(7, 0).p("MIN STOCK / VERPAK:")
    t.at(7, 35).p("BESTELCODE         :")
    t.at(8, 0).p("MAGAZIJN          :")
    t.at(8, 35).p("LIJSTPRIJS         :")
    t.at(9, 0).p("RECUPELCODE       :")
    t.at(10, 0).p("BEBATCODE         :")
    t.at(10, 35).p("OMZET LOPEND JAAR  :")
    t.at(11, 0).p("AUTEUR CODE       :")
    t.at(11, 35).p("OMZET VORIG JAAR   :")
    t.at(12, 0).p("In CONSIGNATIE    :")
    t.at(12, 35).p("LEVERANCIERNUMMER  :")
    t.at(13, 0).p("BTW CODE          :")
    t.at(13, 35).p("LEVERC. KORT.GRP   :")
    t.kleur(None)
    if toon_prijzen:
        t.at(DR0, 0).box(3, 79)
        t.at(DR0, 40).box(3, 39)
        t.kleur("groen")
        t.at(DR0 - 1, 25).p("PRIJZEN IN ")
        t.at(DR0 - 1, 36).p("€")
        t.at(DR0 - 1, 41).p(" (RECUPEL INCL.)")
        t.kleur(None)


def toon(t, d, rek, lijst, lijn, toon_prijzen):
    a = lijst.artikels[lijn]
    c = artikel_codes(a)
    labels(t, toon_prijzen)
    t.at(0, 17).p(lijst.hoofd["A4"])
    t.at(0, 38).p(lijn)
    if a["S6"][1] == 0:
        t.at(0, 50).omgekeerd(True).p("ALLEEN OP BESTELLING").omgekeerd(False)

    c7 = a["C7"][5] or lijst.hoofd["C5"][0]
    t.at(2, 10).p(a["A6"])
    t.at(2, 45).p(c7)
    groepen = d.verkoopgroepen()
    if isinstance(c7, int) and 1 <= c7 <= len(groepen) and groepen[c7 - 1].strip():
        t.p(" ", groepen[c7 - 1].strip()[:24])
    t.at(3, 10).p(a["B6"])
    t.at(4, 35).kleur("groen").p("LAATSTE LEVERING   :").kleur(None)
    if a["A7"].strip() not in ("", "."):
        t.at(4, 0).kleur("groen").p("TYPE LV: ").kleur(None)
        t.at(4, 10).p(a["A7"])
    t.at(4, 56).p(ddmmjj_naar_tekst(a["S7"][4]) or 0)
    s = a["S6"][0]
    t.at(5, 19).omgekeerd(True).p(max(s, 0)).omgekeerd(False)
    t.at(5, 56).p(a["S7"][0])
    t.at(6, 19).p(abs(s) if s < 0 else 0)
    t.at(6, 56).p(ddmmjj_naar_tekst(a["S7"][1]) or 0)
    t.at(7, 19).p(a["S6"][1])
    t.at(7, 25).p("/ ", a["S6"][17])
    t.at(7, 56).p(a["S7"][2])
    t.at(8, 19).p(a["S6"][4])
    lp = lijst.bedrag(a["P6"][0])
    t.at(8, 57).p(f"{lp:.2f} €")
    if lijst.soort in (1, 2):
        t.at(9, 35).kleur("groen").p("PLAATSINGSPRIJS    :").kleur(None)
        t.at(9, 57).p(f"{lijst.bedrag(a['P6'][2]):.2f} €")
    rec = rek.recupel(a)
    if c["recupel_x"] != 1:
        t.at(9, 12).p("(", c["recupel_x"], "X)")
    btwp = d.btw_procent(c["btw"])
    t.at(9, 19).p(c["recupel"])
    if c["recupel"]:
        t.at(9, 23).p(f"({wround(rec * (1 + btwp), 1):.2f} €)")
    t.at(10, 19).p(c["bebat"])
    t.at(10, 23).p(f"({c['bebat']} €)")
    t.at(10, 56).p(a["S6"][2])
    t.at(11, 19).p(c["auteur"])
    t.at(11, 23).p(f"({wround(c['auteur'] * 1.5, 2):g} %)")
    t.at(11, 56).p(a["S6"][3])
    t.at(12, 19).p(a["S6"][5])
    lev = a["S7"][3]
    t.at(12, 56).p(lev)
    if 20000 <= lev < 20999:
        l = d.leveranciers().get(lev)
        if l:
            t.p(" ", l["naam"][:15])
    btw = c["btw"]
    t.at(13, 19).p(btw)
    if 1 <= btw <= len(d.btw_tekst):
        t.p("(", d.btw_tekst[btw - 1].strip(), ")")
    h6 = a["H6"]
    t.at(13, 57).p(h6[:4])
    if h6[4:8].strip() not in ("", "."):
        t.p(" / ", h6[4:8])
    if c["status"] == 1:
        t.at(14, 60).omgekeerd(True).p(" EINDE REEKS ").omgekeerd(False)
    elif c["status"] == 4:
        t.at(14, 60).omgekeerd(True).p(" SPECIAL DEAL ").omgekeerd(False)
    if a["P6"][1]:
        t.at(14, 5).omgekeerd(True).p(" PROMOTIE ").omgekeerd(False)
    elif a["C6"][6] != lijst.hoofd["C4"][6] or a["P6"][4]:
        t.at(14, 5).omgekeerd(True).p(" INKOOPPROMOTIE ").omgekeerd(False)
    if not toon_prijzen:
        return
    K = lijst.lijstcodes
    for x1 in range(1, 7):
        rij = DR0 - 1 + (x1 - 1) % 3 + 1
        kol = 0 if x1 <= 3 else 40
        k = K[x1 - 1]
        cf = a["C6"][x1 - 1] / 10 ** 5
        t.at(rij, kol + 1).kleur("groen").p(f"P{x1}")
        t.at(rij, kol + 4).p(f"({k}):CD").p(round(cf, 3)).kleur(None)
        t.at(rij, kol + 18).p("=")
        if k == 0:
            continue
        pr = rek.prijs(lijst, a, x1)
        if pr.incl == 0 and pr.excl == 0:
            continue
        tekst = f"{pr.excl:8.2f} /{pr.incl:8.2f}"
        if pr.expliciet:
            tekst += "*"
        t.at(rij, kol + 19).p(tekst[:20])
    ink, vast = rek.inkoop(lijst, a)
    lpr = lijst.bedrag(a["P6"][0])
    cink = round(ink / lpr, 2) if vast and lpr else round(a["C6"][6] / 10 ** 5, 3)
    t.kleur("cyaan" if vast else "groen")
    t.at(DR0 + 4, 1).p("PRIJS 0:CD").p(cink)
    t.at(DR0 + 4, 18).p("=")
    if not vast:
        t.kleur(None)
    t.at(DR0 + 4, 19).p(f"{ink:8.2f} /{wround(ink * (1 + d.btw_procent(btw)), 2):8.2f}")
    t.kleur(None)
    if a["P6"][1]:
        t.at(DR0 + 4, 40).p("OUDE LIJSTPRS:")
        t.at(DR0 + 4, 54).p(f"{lijst.bedrag(a['P6'][1]):,.2f}")
    t.at(DR0 + 5, 1).kleur("groen").p("Kosten (R+BE+AUT)= ").kleur(None)
    t.at(DR0 + 5, 19).p(f"{rec:8.2f} /{wround(rec * (1 + d.btw_procent(btw)), 2):8.2f}")
    if lijst.met_toeslag and c["toeslag"] != 1:
        t.at(DR0 + 5, 60).p("TOESL CD   :")
        t.at(DR0 + 5, 72).p(c["toeslag"])


def toon_0000(t, r):
    t.cls()
    t.at(0, 0).hl().p("ARTIKEL UIT HET 0000-BESTAND (NIET IN EEN STOCKLIJST)").hl(False)
    rijen = [("TYPE", r["typenr"]), ("TYPE LEVERANCIER", r["typenr_leverancier"]), ("OMSCHRIJVING", r["omschrijving"]),
             ("PRIJSGROEP", r["prijsgroep"]), ("PRIJSGROEP LEV.", r.get("prijsgroep_leverancier", "")),
             ("BARCODE", r["barcode"]), ("LIJSTPRIJS", f"{float(r['lijstprijs']):,.2f} EUR"),
             ("VERKOOPPRIJS", f"{float(r['verkoopprijs']):,.2f} EUR"),
             ("NETTOPRIJS", f"{float(r['nettoprijs']):,.2f} EUR"), ("RECUPELCODE", r["recupelcode"]),
             ("MIN. BESTELLING", r["min_bestelling"]), ("VERPAKKINGSEENHEID", r["verpakkingseenheid"]),
             ("BESTELDATUM", r["besteldatum"]), ("RECORD IN 0000", r["rec"])]
    for i, (lbl, v) in enumerate(rijen):
        t.at(2 + i, 0).p(f"{lbl:<18}: ")
        t.p(str(v)[:58])


def kies(t, treffers):
    """Keuzelijst zoals regels 6900-7000: 10 artikels per blad, 2 rijen per artikel.
    Waarden op olijfgrond, omschrijving in magenta = einde reeks (C7(5) mod 10 = 1, GOSUB 10400)."""
    per = 10
    blad = 0
    while True:
        t.cls()
        y = 0
        deel = treffers[blad * per:(blad + 1) * per]
        for n, (_, naam, lijn, typ, oms, st, status, vp) in enumerate(deel, start=blad * per + 1):
            t.at(y, 0).p(n)
            t.at(y, 4).p("Type:")
            t.kleur("olijf").p(" ", typ.rstrip(), " ").kleur(None)
            t.at(y, 53).p("St:")
            t.kleur("olijf").p(f"{st:4d}").kleur(None)
            t.at(y, 62).p("VP inc:")
            t.kleur("olijf").p(f"{vp:8.2f}").kleur(None).p("€")
            t.at(y + 1, 4).p("Omschr:")
            t.kleur("magenta" if status == 1 else None).p(oms.rstrip()[:48]).kleur(None)
            t.at(y + 1, 62).p("Lijst:", naam, "/", f"{lijn:02d}")
            y += 2
        t.at(y, 0).p("Als gewenste artikel op scherm is,nummer inbr,anders RETURN")
        t.at(y + 1, 2).box(1, 3)
        t.at(y + 1, 21).box(1, 5)
        t.at(y + 1, 0).p("(  ^  = VORIGE PAG /  END  = EINDE)  : ")
        v = t.invoer(None, 4).strip().upper()
        if v in ("END", "0", "ESC"):
            return None
        if v in ("^", "PGUP"):
            blad = max(0, blad - 1)
            continue
        if v.isdigit() and 1 <= int(v) <= len(treffers):
            return treffers[int(v) - 1]
        if (blad + 1) * per < len(treffers):
            blad += 1
        else:
            return None


def startscherm(t):
    t.cls()
    t.at(1, 20).hl().p(TITEL).hl(False)
    # Het kader met de functietoetsen verschijnt pas bij F9 (Alain, 15-12-2026)
    # functies(t)


def functies(t):
    j8 = 35
    t.wis_rijen(4, 14)
    t.at(4, j8).box(11, 42)
    tekst = ["BARCODE INGEVEN / VERBETEREN", "STATISTIEK", "VERANDEREN MUNT", "PRIJZEN TONEN / VERBERGEN",
             "TRADEPLACE INFO", "BIJKOMENDE ARTIKELINFO", "ARTIKEL FOTO", "ARTIKEL TECHISCHE GEVENS",
             "DISPLAY FUNCTIETOETSEN"]
    for i, s in enumerate(tekst, 1):
        t.at(4 + i, j8 + 2).box(1, 4)
        t.at(4 + i, j8 + 3).kleur("geel").p(f"F{i}")
        t.at(4 + i, j8 + 8).p(s if i in (4, 9) else s + " (-)").kleur(None)


def start(t, d):
    rek = Rekenaar(d, d.datum)
    toon_prijzen = True
    huidig = None
    startscherm(t)
    while True:
        t.at(21, 0, 80)
        t.at(21, 21).box(1, 3)
        t.at(21, 0).p("TYPE OF LIJST/LNNR -  F9 = FUNCTIES (0=EINDE) : ")
        v = t.invoer(None, 20).strip()
        t.at(22, 0, 80)
        if v in ("0", "ESC"):
            return
        if v == "":
            continue
        if v == "F9":
            functies(t)
            continue
        if v == "F4":
            toon_prijzen = not toon_prijzen
            if huidig:
                toon(t, d, rek, huidig[0], huidig[1], toon_prijzen)
            continue
        if v.startswith("F") and v[1:].isdigit():
            t.at(22, 10).p("FUNCTIE NIET OMGEZET IN DEZE VERSIE")
            continue
        if "/" in v:
            naam, _, ln = v.partition("/")
            naam = naam.strip().upper()
            naam = naam.zfill(4) if naam.isdigit() else naam
            lijst = d.lijst(naam)
            if lijst is None:
                t.at(22, 10, 70).p(f"OPGEGEVEN LIJST : {naam} NIET TE VINDEN ")
                continue
            try:
                lijn = int(ln)
            except ValueError:
                t.at(22, 10, 70).p(f"OPGEGEVEN LIJNNR {ln} GEEN GELDIG NR")
                continue
            if not 1 <= lijn <= 44 or lijst.artikels[lijn] is None:
                t.at(22, 10, 70).p(f"OPGEGEVEN LIJN NIET IN GEBRUIK : {naam}/{lijn}")
                continue
            huidig = (lijst, lijn)
            toon(t, d, rek, lijst, lijn, toon_prijzen)
            continue
        # zoeken op typenummer: gesorteerde index + bisect (zie artindex.py)
        t.at(22, 10, 70).p("EVEN GEDULD - ZOEKEN")
        k = sleutel(v)
        treffers = artindex.zoek(k)
        exact = [r for r in treffers if r[0] == k]
        treffers = exact or treffers
        t.at(22, 10, 70)
        if not treffers:
            nul = [r for r in d.artikels_0000() if sleutel(r["typenr"]) == k] or \
                  [r for r in d.artikels_0000() if sleutel(r["typenr"]).startswith(k)][:1]
            if nul:
                huidig = None
                toon_0000(t, nul[0])
            else:
                t.at(22, 10, 70).p(f"TYPE {v} NIET GEVONDEN")
            continue
        keuze = treffers[0] if len(treffers) == 1 else kies(t, treffers)
        if keuze is None:
            startscherm(t) if huidig is None else toon(t, d, rek, huidig[0], huidig[1], toon_prijzen)
            continue
        lijst = d.lijst(keuze[1])
        huidig = (lijst, keuze[2])
        toon(t, d, rek, lijst, keuze[2], toon_prijzen)
