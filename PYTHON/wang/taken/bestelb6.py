r"""
Taak 18 - MAKEN BESTELBRIEF (BESTELB6, D52, "MAKEN VAN BESTELBRIEF").

Bestellijst T1 (Depagas & Marnix) of T2 (Mieke), dan
  3 = DIREKT PER ARTIKEL (typenr, lijst/lijn "0062/01", of 99 = vreemd artikel)
  2 = LIJSTEN PER GROEP / 1 = LIJSTEN AFZONDERLIJK (max 20): alle artikels van de leverancier met
      stock + backorders < minimumstock (S6(1)+S7(1) < S6(2)) worden een voor een voorgesteld.
Leverancier 20000-20999 (of naam via zoeklev) of 99 = vreemde leverancier (adres ingeven), besteldatum,
aanhef (1-3 / 99 andere), per artikel aantal, extra korting %, opmerking; afsluitzin (1-3 / 99).
WERKKOPIE: de brief komt in PYTHON\werkkopie\bestel\T<t6>\<ref>.json (ref = volgende nr uit /BLIJST),
bij stockartikels: S7(1) backorders += aantal, S7(2) besteldatum en S7(3) ref als die nog leeg waren
(10700-10720) via de werkkopie van de lijst. Daarna afdruk (zoals COPBEST6). Niets naar de Wang.
Niet omgezet: artikels uit lijst '0000', e-mail/archief-DOS-bestand.
"""
import copy
import datetime as dt

from .. import afdruk, artindex, bestel, pdfmail
from ..data import Gelijktijdig
from ..gemeen import druk_return, kies_druk, pu
from ..relaties import relatie
from . import copbest6

A0 = ["Gelieve volgende bestelling te noteren :",
      "In gevolge ons telefonisch gesprek, bevestigen wij volgende bestelling :",
      "Wir bestellen hiermit,an unsere allgemeine Lieferbedinungen,folgendes Material:",
      " In afwachting van een vlotte levering, verblijven wij,",
      "Graag ontvingen wij tevens de nodige dokumentatie van deze artikels,",
      " Dank in Voraus fur eine schnelle Lieferung,"]
R9540 = "#################### ################################## #### #### ######## ##.##"


def netto(a):
    """10730: nettoprijs per stuk in euro."""
    p6, c6 = a["P6"], a["C6"]
    if p6[4]:
        return p6[4] / 100
    x = round(c6[6] / 10 ** 5 * p6[0] / 100, 2)
    return round((1 - c6[7] / 10 ** 5) * x, 2)


def _datum6(s):
    s = s.strip()
    if len(s) != 6 or not s.isdigit():
        return None
    try:
        dt.date(2000 + int(s[4:]), int(s[2:4]), int(s[:2]))
    except ValueError:
        return None
    return int(s)


def te_bestellen(d, lijsten, lev):
    """1860-2120: (lijst, lijn) met S6(1)+S7(1) < S6(2) van leverancier lev (99 = alle)."""
    uit = []
    for naam in lijsten:
        l = d.lijst(naam)
        if l is None:
            continue
        for i, a in l.gevuld():
            if a["S6"][0] + a["S7"][0] >= a["S6"][1]:
                continue
            if lev != 99 and a["S7"][3] not in (lev, 0):
                continue
            uit.append((naam, i))
    return uit


class Brief:
    def __init__(self, t6, ref, lev, datum, adres, aanhef):
        self.t6 = t6
        self.hoofd = {"ref": ref, "lev": lev, "datum": datum, "munt": 1, "adres": adres, "filenr": f"W{ref}",
                      "afw": 0, "aanhef": aanhef, "slot": ""}
        self.lijnen = []
        self.stock = {}  # naam -> Lijst (diepe kopie)
        self.totaal = 0.0

    def stockartikel(self, d, naam, i, aantal, korting, opm):
        l = self.stock.get(naam) or copy.deepcopy(d.lijst(naam))
        self.stock[naam] = l
        a = l.artikels[i]
        a["S7"][0] += aantal
        if a["S7"][1] == 0:
            a["S7"][1] = self.hoofd["datum"]
            a["S7"][2] = self.hoofd["ref"]
        p = netto(a)
        self.lijnen.append({"typenr": a["A6"].rstrip(), "oms": opm or ".", "prijs": p, "ptr": int(naam) * 100 + i,
                            "aantal": aantal, "f4": 0, "korting": korting, "geleverd": 0,
                            "b1": [int(naam) * 100 + i, aantal, int(korting * 100), 0, 0]})
        self.totaal += aantal * p

    def vreemd(self, typenr, oms, aantal, prijs, korting, opm):
        self.lijnen.append({"typenr": typenr, "oms": opm or oms or ".", "prijs": prijs, "ptr": 0, "aantal": aantal,
                            "f4": 2, "korting": korting, "geleverd": 0,
                            "b1": [0, aantal, 2 * 10 ** 5 + int(korting * 100), 0, 0]})
        self.totaal += round(aantal * prijs, 2)

    def bewaar(self, d):
        with d.lock, d.schrijfslot():
            bestel.bewaar(self.t6, {"hoofd": self.hoofd, "lijnen": self.lijnen})
            d.log(f"BESTELBRIEF T{self.t6} {self.hoofd['ref']}: {len(self.lijnen)} lijnen, lev {self.hoofd['lev']}")
        for naam, l in self.stock.items():
            d.bewaar_lijst(l, f"BESTELB6: backorders bestelbrief {self.hoofd['ref']}")


def _artikel_scherm(t, a, rij=11):
    t.wis_rijen(rij, rij + 8)
    t.at(rij, 0).p(f" TYPENR           : {a['A6']}")
    t.at(rij + 1, 0).p(f" OMSCHRIJVING     : {a['B6']}"[:79])
    t.at(rij + 2, 0).p(f" Netto Prs        : {netto(a):.2f} EUR")
    t.at(rij + 3, 0).p(f" Aant in STOCK    : {max(a['S6'][0], 0):<10} MIN STOCK : {a['S6'][1]:<6} BACKORDERS : {a['S7'][0]}")
    t.at(rij + 4, 0).p(f" BACKORDERS (-)   : {abs(min(a['S6'][0], 0)):<10} LLSTE BEST: "
                      + (pu("##,##,##", a["S7"][1]) if a["S7"][1] else "0") + f"  REF : {a['S7'][2]}")


def _aantal(t, rij=16):
    t.at(rij, 0, 79)
    x4 = t.getal(" Aant te bestellen: ", 4, "", leeg=0)
    if x4 == "ESC":
        return "ESC"
    if not isinstance(x4, int) or x4 <= 0:
        return None
    t.at(rij + 1, 0, 79)
    k5 = t.getal(" EXTRA KORTING %  : ", 3, "", leeg=0)
    k5 = k5 if isinstance(k5, int) and 0 <= k5 < 100 else 0
    t.at(rij + 2, 0, 79)
    opm = t.invoer(" OPMERKING        : ", 35).strip()
    return x4, k5, opm


def _kop(t, b):
    t.cls()
    t.at(0, 0).p(f"TE PLAATSEN BESTELLING BIJ LEVERC. : {b.hoofd['lev']}").at(0, 50).p(f"BESTELBRIEF REF : {b.hoofd['ref']}")
    t.at(1, 0).p(pu(R9540, "TYPE", "! OMSCHRIJVING", "! ST", "! BO", "!BESTELD", "!E.K."))
    for k, ln in enumerate(b.lijnen[-7:]):
        t.at(3 + k, 0).p(pu(R9540, ln["typenr"], ln.get("_oms", ""), "", "", ln["aantal"], ln["korting"]))
    t.at(21, 10, 69).p(f"TOTAAL VAN DE BESTELLING IS : {b.totaal:.2f} EUR")


def _direct(t, d, b):
    while True:
        _kop(t, b)
        t.at(20, 4, 75)
        n1 = t.invoer("TYPE OF LIJSTNR/LIJNNR (99=VREEMD ARTIKEL / 0=EINDE): ", 20).strip().upper()
        if n1 in ("", "0", "ESC"):
            return
        if n1 == "99":
            t.wis_rijen(11, 19)
            t.at(11, 0)
            typenr = t.invoer(" TYPENR           : ", 20).strip()
            if typenr in ("", ".", "0"):
                continue
            t.at(12, 0)
            oms = t.invoer(" OMSCHRIJVING     : ", 35).strip()
            t.at(13, 0)
            x4 = t.getal(" Aant te bestellen: ", 4, "", leeg=0)
            if not isinstance(x4, int) or x4 <= 0:
                continue
            t.at(14, 0)
            pr = t.invoer(" Afgesproken prijs: ", 10).strip().replace(",", ".")
            try:
                pr = float(pr or 0)
            except ValueError:
                pr = 0.0
            t.at(15, 0)
            k5 = t.getal(" EXTRA KORTING %  : ", 3, "", leeg=0)
            t.at(16, 0)
            opm = t.invoer(" OPMERKING        : ", 35).strip()
            b.vreemd(typenr, oms, x4, pr, k5 if isinstance(k5, int) else 0, opm or oms)
            b.lijnen[-1]["_oms"] = oms
            continue
        if len(n1) >= 6 and n1[4] == "/":
            naam, lijn = n1[:4], n1[5:]
            if not lijn.isdigit():
                continue
            i = int(lijn)
        else:
            hits = [h for h in artindex.zoek(n1)]
            if not hits:
                druk_return(t, f"TYPENR {n1} NIET GEVONDEN", 22, 10)
                continue
            if len(hits) > 1:
                from . import zkart as ZK
                h = ZK.kies(t, hits)
                if h is None:
                    continue
                hits = [h]
            naam, i = hits[0][1], hits[0][2]
        l = b.stock.get(naam) or d.lijst(naam)
        a = l.artikels[i] if l and 1 <= i <= 44 else None
        if not a or a["A6"].startswith("."):
            druk_return(t, f"OPGEG. LIJNNR: {i} NIET IN GEBRUIK BIJ LIJST: {naam}", 20, 10)
            continue
        if b.hoofd["lev"] not in (99, a["S7"][3]) and a["S7"][3]:
            t.at(10, 2).p(f"OPGEG. ARTIKEL: {a['A6']}  HEEFT LEVERC.NR.: {a['S7'][3]}")
            t.at(11, 2)
            if t.getal("OK=RETURN / NEE=0 : ", 1, "", leeg=1) != 1:
                continue
        _artikel_scherm(t, a)
        x = _aantal(t)
        if x and x != "ESC":
            b.stockartikel(d, naam, i, *x)
            b.lijnen[-1]["_oms"] = a["B6"]


def _overlopen(t, d, b, sel):
    lijst = te_bestellen(d, sel, b.hoofd["lev"])
    if not lijst:
        druk_return(t, "GEEN ARTIKELS ONDER MINIMUMSTOCK BIJ DEZE LEVERANCIER", 22, 10)
        return
    for k, (naam, i) in enumerate(lijst):
        _kop(t, b)
        a = (b.stock.get(naam) or d.lijst(naam)).artikels[i]
        t.at(9, 0).p(f"ARTIKEL {k + 1} VAN {len(lijst)}  (LIJST {naam} LIJN {i})")
        _artikel_scherm(t, a)
        t.at(20, 0).p("0 = OVERSLAAN, ESC = STOPPEN")
        x = _aantal(t)
        if x == "ESC":
            break
        if x:
            b.stockartikel(d, naam, i, *x)
            b.lijnen[-1]["_oms"] = a["B6"]


def _lijsten(t, d, a2):
    namen = sorted(n for n in d.lijstnamen() if n not in (".", ""))
    if a2 == 1:
        t.at(14, 5).p("LIJSTNUMMERS (MAX20, . = EINDE)")
        sel = []
        for k in range(20):
            t.at(16 + k // 10, (k % 10) * 8 + 1)
            n = t.invoer("", 4).strip()
            if n in ("", ".", "0"):
                break
            n = n.zfill(4) if n.isdigit() else n
            if n in namen:
                sel.append(n)
        return sel
    t.at(14, 5)
    l5 = t.invoer("EERSTE EN LAATSTE LIJSTNR: ", 4).strip()
    t.at(14, 40)
    l6 = t.invoer("", 4).strip()
    if not l5 or not l6:
        return []
    l5, l6 = l5.zfill(4) if l5.isdigit() else l5, l6.zfill(4) if l6.isdigit() else l6
    return [n for n in namen if l5 <= n <= l6]


def _leverancier(t):
    while True:
        t.cls()
        t.at(10, 10, 69)
        n2 = t.invoer("GEEF LEVERANCIERNR / VREEMDE=99 / EINDE=0 : ", 6).strip()
        if n2 in ("", "0", "ESC"):
            return None
        if not n2.isdigit():
            druk_return(t, "GEEF HET LEVERANCIERNUMMER (ZOEKEN OP NAAM: TAAK 14)", 20, 10)
            continue
        lev = int(n2)
        if lev == 99:
            t.cls()
            t.at(2, 10).p("INGEVEN ADRESGEGEVENS LEVERANCIER")
            adres = []
            for k in range(3):
                t.at(5 + k, 10)
                adres.append(t.invoer(f"ADRES {k + 1} : ", 30).strip())
            return 99, adres
        if not 20000 <= lev <= 20999:
            continue
        k = relatie(lev)
        if not k:
            druk_return(t, f"LEVERANCIER {lev} NIET GEVONDEN", 20, 10)
            continue
        t.at(12, 10).p(k["N"][1]).at(13, 10).p(k["N"][2]).at(14, 10).p(k["N"][3][:29])
        t.at(16, 10)
        if t.getal("JUIST (JA=RETURN / NEE=0) : ", 1, "", leeg=1) == 1:
            return lev, [k["N"][1], k["N"][2], k["N"][3][:29]]


def _zin(t, keuzes, standaard, tekst):
    t.cls()
    for k, z in enumerate(keuzes):
        t.at(4 + 2 * k, 0).p(f"{k + 1}- {z}")
    t.at(12, 10)
    m = t.getal(tekst, 2, str(standaard), leeg=standaard)
    if m == 0:
        return None
    if isinstance(m, int) and 1 <= m <= len(keuzes):
        return keuzes[m - 1]
    t.at(14, 10)
    return t.invoer("GEEF ZIN (MAX 70 KAR.) ", 70).strip()


def start(t, d):
    while True:
        t.cls()
        t.at(0, 0).p("MAKEN BESTELBRIEF")
        t.at(2, 10).p("1 = BESTELLIJST T1 (Depagas & Marnix)").at(3, 10).p("2 = BESTELLIJST T2 (Mieke)")
        t.at(5, 10).p("0 = EINDE")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - bestelbrief en backorders gaan naar PYTHON\\werkkopie ").omgekeerd(False)
        t.at(8, 10)
        t6 = t.getal("WELKE JOB :", 1, "", leeg=0)
        if t6 not in (1, 2):
            return
        t.cls()
        t.at(0, 50).p(f"BESTELBRIEF REF : {bestel.teller(t6)}")
        t.at(5, 10).p("3 = DIREKT PER ARTIKEL").at(6, 10).p("2 = LIJSTEN PER GROEP")
        t.at(7, 10).p("1 = LIJSTEN AFZONDERLIJK(MAX 20)").at(9, 10).p("0 = EINDE")
        t.at(11, 10)
        a2 = t.getal("WELKE JOB : ", 1, "", leeg=0)
        if a2 not in (1, 2, 3):
            continue
        sel = _lijsten(t, d, a2) if a2 in (1, 2) else []
        if a2 in (1, 2) and not sel:
            continue
        lev = _leverancier(t)
        if not lev:
            continue
        t.cls()
        t.at(10, 10)
        d6 = _datum6(t.invoer("BESTELDATUM (DDMMJJ)  : ", 6, f"{dt.date.today():%d%m%y}") or "")
        if not d6:
            continue
        aanhef = _zin(t, A0[:3], 3 if lev[0] == 20254 else 1, "Geef nr van de gekozen aanhef (99=andere/0=EINDE) : ")
        if aanhef is None:
            continue
        b = Brief(t6, bestel.teller(t6), lev[0], d6, lev[1], aanhef.rstrip(" :"))
        if a2 in (1, 2):
            _overlopen(t, d, b, sel)
        _direct(t, d, b)
        if not b.lijnen:
            continue
        slot = _zin(t, A0[3:], 3 if lev[0] == 20254 else 1, "Geef nr van de gekozen afsluitzin (99=andere) : ")
        b.hoofd["slot"] = (slot or A0[3]).strip()
        t.cls()
        t.at(10, 10)
        if t.getal(f"BESTELBRIEF {b.hoofd['ref']} ({len(b.lijnen)} LIJNEN) BEWAREN IN DE WERKKOPIE (JA=1) : ",
                   1, "", leeg=0) != 1:
            continue
        for ln in b.lijnen:
            ln.pop("_oms", None)
        try:
            b.bewaar(d)
        except Gelijktijdig as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
            continue
        nr_pr = kies_druk(t, 18, 0)
        if nr_pr:
            pad, _ = afdruk.druk_af(copbest6.regels(d, b.hoofd, b.lijnen) + ["\f"], nr_pr, f"BESTEL{b.hoofd['ref']}", formulier=2,
                                    archief=("BESTELBON", f"BESTEL{b.hoofd['ref']}"),
                                    mail_aan=pdfmail.lev_adres(b.hoofd["lev"]) if nr_pr == afdruk.EMAIL else "")  # BESTELB6: /f=2
            druk_return(t, ("BESTELBRIEF BEWAARD - " + afdruk.melding(nr_pr, pad))[:69], 20, 10)
        else:
            druk_return(t, "BEWAARD, NIET AFGEDRUKT", 20, 10)
