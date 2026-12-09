r"""
Taak 19 - COPY BESTELBRIEF (COPBEST6, D52, "KOPIE VAN BESTELBRIEF").

Bestellijst T1 (Depagas & Marnix) of T2 (Mieke), bestelbriefnr, dan:
  COPY OM OP TE ZENDEN=RETURN / NEE=1   (1 = 'De bestelling omhelsde', geen slotformule)
  ZONDER PRIJZEN=RETURN / MET=1         (prijs alleen bij extra korting, zoals 2420)
  ALLE LIJNEN=RETURN / BACKORDERS=1     (backorders: geleverd < besteld)
Afdruk 1800-2590: leverancier (D19, of het adres bij levnr 99), ref, besteldatum, aanhef, lijnen
"#### ###### ## ...", extra korting, omschrijving, slot. Gira (20254) in het Duits. Alleen lezen.
"""
import os

from .. import afdruk, bestel, config
from ..gemeen import druk_return, pu
from ..relaties import relatie

A0 = {3: "Wir bestellen hiermit,an unsere allgemeine Lieferbedinungen,folgendes Material:",
      6: " Dank in Voraus fur eine schnelle Lieferung,"}


def _artikel(d, ln):
    """2040-2390: typenr + omschrijving uit onze stock (F4=0), anders zoals op de brief."""
    if ln["f4"] == 0 and ln["ptr"]:
        naam, lijn = f"{ln['ptr'] // 100:04d}", ln["ptr"] % 100
        try:
            l = d.lijst(naam)
            a = l.artikels[lijn] if l and 1 <= lijn <= 44 else None
        except Exception:  # noqa: BLE001
            a = None
        if a and a["A6"].rstrip() == ln["typenr"]:
            return a["A6"].rstrip(), a["B6"].rstrip()
    return ln["typenr"], ""


def regels(d, hoofd, lijnen, b=2, b1=2, b2=2):
    as0 = hoofd["lev"] == 20254
    r = ["", "", ""]
    if hoofd["lev"] == 99:
        n = hoofd["adres"]
    else:
        k = relatie(hoofd["lev"])
        n = [k["N"][1], k["N"][2], k["N"][3][:29]] if k else ["", "", ""]
    for x in n:
        r.append(" " * 44 + x.rstrip())
    r.append("")
    r.append(f"     Onze REF.  : {hoofd['ref']}")
    r.append("     Besteldatum: " + pu("##,##,##", hoofd["datum"]).replace(",", "/"))
    r += ["", ""]
    r.append("     " + ("Sehr geerhte Frau" if as0 else "Geachte Mevrouw, Heer,"))
    r += ["", ""]
    z = ("Volgende backorders op deze bestelling" if b2 == 1 else "De bestelling omhelsde : " if b == 1
         else hoofd.get("aanhef") or (A0[3] if as0 else "Gelieve volgende bestelling te noteren"))
    r.append("     " + z)
    r += ["", ""]
    for ln in lijnen:
        if b2 == 1 and ln["geleverd"] >= ln["aantal"]:
            continue
        a6, b6 = _artikel(d, ln)
        z = f"{a6}, {b6}".rstrip(", ") if b6 else a6 + ", "
        if ln["korting"] and b1 == 1 and ln["prijs"]:
            z += f" aan {ln['prijs']:.2f} EUR"
        r.append(pu("#### ###### ## ####################################################", " ", ln["aantal"], "x", z))
        if as0:
            r.append("")
        if ln["korting"]:
            r.append(pu("               ################  ##.## %", "Extra korting : ", ln["korting"]))
        if ln["oms"] not in (".", "") and ln["oms"] != a6:
            r.append(" " * 14 + ln["oms"])
    r += ["", ""]
    z = ("Einde van de bestelbrief." if b == 1 else hoofd.get("slot")
         or (A0[6] if as0 else "In afwachting van een vlotte levering, verblijven wij,"))
    r.append("     " + z)
    if b != 1:
        r += ["", "", " " * 49 + ("M.F.G" if as0 else "Hoogachtend")]
    return r


def start(t, d):
    nr_pr = config.station().get("printer", afdruk.PREVIEW)
    while True:
        t.cls()
        t.at(0, 0).p("KOPIE VAN BESTELBRIEF")
        t.at(2, 10).p("1 = BESTELLIJST T1 (Depagas & Marnix)").at(3, 10).p("2 = BESTELLIJST T2 (Mieke)")
        t.at(5, 10).p("0 = EINDE")
        t.at(8, 10)
        t6 = t.getal("WELKE JOB :", 1, "", leeg=0)
        if t6 not in (1, 2):
            return
        while True:
            t.wis_rijen(10, 23)
            t.at(10, 10)
            n0 = t.invoer("GEEF BESTELBRIEFNR. (-1=ANDERE PRINTER) : ", 5).strip()
            if n0 in ("", "0", "ESC"):
                break
            if n0 == "-1":
                from ..gemeen import kies_printer
                n = kies_printer(t, 21, 0)
                if n:
                    nr_pr = n
                continue
            f = bestel.zoek(t6, n0)
            if not f:
                druk_return(t, "OPGEGEVEN NR ONVINDBAAR", 20, 10)
                continue
            t.at(12, 10, 69)
            b = t.getal("COPY OM OP TE ZENDEN=RETURN / NEE=1 / EINDE=0 : ", 1, "", leeg=2)
            if b not in (1, 2):
                continue
            t.at(14, 10, 69)
            b1 = t.getal("ZONDER PRIJZEN=RETURN / MET=1 / EINDE=0 : ", 1, "", leeg=2)
            if b1 not in (1, 2):
                continue
            t.at(16, 10, 69)
            b2 = t.getal("ALLE LIJNEN=RETURN / BACKORDERS=1 / EINDE=0 : ", 1, "", leeg=2)
            if b2 not in (1, 2):
                continue
            hoofd, lijnen = bestel.lees(f)
            if not afdruk.beschikbaar(nr_pr):
                druk_return(t, "PRINTER VAN DIT STATION NIET OP DEZE PC", 22, 0)
                continue
            pad, _ = afdruk.druk_af(regels(d, hoofd, lijnen, b, b1, b2) + ["\f"], nr_pr, f"BESTEL{n0}", formulier=22,
                                    archief=("BESTELBON", f"BESTEL{n0}"))  # COPBEST6: /f=22
            druk_return(t, f"AFGEDRUKT: {os.path.basename(pad)}"[:69], 20, 10)
