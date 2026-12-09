"""
Taak 4 - WIJZIGEN PRIJSLIJSTEN (WIJSTLI3, D52 nr 2, 26/07/05) - OP DE WERKKOPIE.

Omgezet: 1 = wijz. lijstgegevens, 4 = wijz. alle prijzen, 5 = wijz. diverse gegevens,
         11 = stock wijzigen per lijst, 12 = vaste verkoopprijs.
Niet omgezet: 2/3 boeken verkoop/inkoop, 6/7 promoties, 8 bestellingen, 9 btw-cd per lijst, 10 munt.
"""
from ..gemeen import druk_return
from ..prijzen import Rekenaar
from .werk import kop, veld, vraag_lijst

D1 = ["WIJZ. LIJSTGEGEVENS", "BOEKEN VERKOOP", "BOEKEN INKOOP", "WIJZ. ALLE PRIJZEN", "WIJZ. DIVERSE GEG",
      "INBR. VERKOOPPROMOTIE", "INBR. INKOOPPROMOTIE", "BOEKEN BESTELLINGEN", "WIJZ BTW CD PER LIJST",
      "PRIJZEN IN BFR / EURO", "STOCK WIJZIGEN/LIJST", "VASTE VERKOOPPRIJS"]
OMGEZET = {1, 4, 5, 11, 12}


def start(t, d):
    while True:
        kop(t, "WIJZIGEN LIJSTEN")
        for i in range(1, 7):
            t.at(i + 1, 0).p(f"{i:2d} = {D1[i - 1]}" + ("" if i in OMGEZET else " (-)"))
            t.at(i + 1, 42).p(f"{i + 6:2d} = {D1[i + 5]}" + ("" if i + 6 in OMGEZET else " (-)"))
        t.at(9, 1).p("0 = EINDE")
        t.at(11, 0)
        w0 = t.getal("GEEF JOB NR", 3)
        if w0 in (0, "ESC"):
            return
        if w0 not in range(1, 13):
            continue
        if w0 not in OMGEZET:
            druk_return(t, f"{D1[w0 - 1]} IS NOG NIET OMGEZET", 22, 0)
            continue
        while True:
            kop(t, D1[w0 - 1])
            lijst = vraag_lijst(t, d, 22, 0, "LIJSTNAAM (0=EINDE) : ")
            if lijst is None:
                break
            {1: lijstgegevens, 4: alle_prijzen, 5: diverse, 11: stock, 12: vaste_prijs}[w0](t, d, lijst)


def lijstgegevens(t, d, lijst):
    kop(t, "WIJZ. LIJSTGEGEVENS - LIJST " + lijst.naam + "   (RETURN = ONGEWIJZIGD)")
    h = lijst.hoofd
    oud = list(h["C4"])
    h["B4"] = veld(t, 3, 2, "OMSCHRIJVING :", h["B4"], "t", 50, 15)[:50]
    for x in range(1, 7):
        h["C4"][x - 1] = veld(t, 4 + x, 2, f"PRIJSCODE {x} :", h["C4"][x - 1], "c")
    h["C4"][6] = veld(t, 11, 2, "INKOOPCODE  :", h["C4"][6], "c")
    h["S5"][0] = veld(t, 13, 2, "LIJSTCODES  :", h["S5"][0], "i", 6)
    h["C5"][0] = veld(t, 14, 2, "ARTIKELGROEP:", h["C5"][0], "i", 3)
    gewijzigd = [x for x in range(7) if h["C4"][x] != oud[x]]
    alle = 0
    if gewijzigd:
        t.at(17, 2, 77)
        alle = t.getal("GEWIJZIGDE PRIJSCODES OOK BIJ ALLE ARTIKELS ZETTEN (JA=1) : ", 2, "1")
        if alle == 1:
            for _, a in lijst.gevuld():
                for x in gewijzigd:
                    if a["C6"][x] == oud[x]:
                        a["C6"][x] = h["C4"][x]
    t.at(19, 2, 77)
    if t.getal("BEWAREN IN DE WERKKOPIE (JA=1) : ", 2, "1") == 1:
        d.bewaar_lijst(lijst, "lijstgegevens gewijzigd (WIJSTLI3 job 1)" + (" + artikels" if alle == 1 else ""))


def _per_lijn(t, d, lijst, titel, kolom, soort, reden, waarde, zet):
    """Loopt de lijnen af: toont typenr/omschrijving + huidige waarde; RETURN = ongewijzigd, END = stop."""
    rek = Rekenaar(d, d.datum)
    gewijzigd = 0
    lijnen = list(lijst.gevuld())
    i = 0
    while i < len(lijnen):
        kop(t, f"{titel} - LIJST {lijst.naam}   (RETURN=ONGEWIJZIGD / END=STOP)")
        t.at(2, 0).p(f"{'LN':>3} {'TYPE':<20} {'OMSCHRIJVING':<34}{kolom:>20}")
        for r, (ln, a) in enumerate(lijnen[i:i + 16]):
            t.at(4 + r, 0).p(f"{ln:>3} {a['A6'][:20]:<20} {a['B6'][:33]:<34}")
            hw = waarde(a)
            t.at(4 + r, 58).p(f"{hw:>9.2f}" if soort == "e" else f"{hw:>9}")
            t.at(4 + r, 68)
            v = t.invoer(": ", 10).strip()
            if v.upper() == "END" or v == "ESC":
                i = len(lijnen)
                break
            if v:
                try:
                    x = float(v.replace(",", "."))
                except ValueError:
                    continue
                zet(a, x)
                gewijzigd += 1
                t.at(4 + r, 58, 21).hl().p(f"{waarde(a):>9.2f}" if soort == "e" else f"{waarde(a):>9}").hl(False)
        else:
            i += 16
    if gewijzigd:
        t.at(21, 2, 77)
        if t.getal(f"{gewijzigd} WIJZIGINGEN BEWAREN IN DE WERKKOPIE (JA=1) : ", 2, "1") == 1:
            d.bewaar_lijst(lijst, f"{reden}: {gewijzigd} lijnen")


def alle_prijzen(t, d, lijst):
    def zet(a, x):
        a["P6"][0] = int(round(x * 100))
    _per_lijn(t, d, lijst, "WIJZ. ALLE PRIJZEN", "LIJSTPRIJS EUR", "e", "lijstprijzen gewijzigd (WIJSTLI3 job 4)",
              lambda a: a["P6"][0] / 100, zet)


def vaste_prijs(t, d, lijst):
    def zet(a, x):
        a["P6"][3] = int(round(x * 100))
    _per_lijn(t, d, lijst, "VASTE VERKOOPPRIJS", "VASTE VKP EUR", "e", "vaste verkoopprijzen (WIJSTLI3 job 12)",
              lambda a: a["P6"][3] / 100, zet)


def stock(t, d, lijst):
    def zet(a, x):
        a["S6"][0] = int(round(x))
    _per_lijn(t, d, lijst, "STOCK WIJZIGEN", "STOCK 1", "i", "stock gewijzigd (WIJSTLI3 job 11)",
              lambda a: a["S6"][0], zet)


def diverse(t, d, lijst):
    while True:
        kop(t, "WIJZ. DIVERSE GEG - LIJST " + lijst.naam)
        t.at(21, 2, 77)
        ln = t.getal("LIJNNR (0=EINDE) : ", 3, "", leeg=0)
        if ln in (0, "ESC"):
            return
        if not isinstance(ln, int) or not 1 <= ln <= 44 or lijst.artikels[ln] is None:
            t.at(22, 2, 77).p("LIJN NIET IN GEBRUIK")
            continue
        a = lijst.artikels[ln]
        kop(t, f"WIJZ. DIVERSE GEG - {lijst.naam}/{ln}   (RETURN = ONGEWIJZIGD)")
        a["A6"] = veld(t, 3, 2, "TYPE :", a["A6"], "t", 20, 20)
        a["B6"] = veld(t, 4, 2, "OMSCHRIJVING :", a["B6"], "t", 50, 20)[:50]
        a["A7"] = veld(t, 5, 2, "TYPE LEVERANCIER :", a["A7"], "t", 20, 20)
        a["C7"][3] = veld(t, 7, 2, "BTW CODE :", a["C7"][3], "i", 1, 20)
        a["C7"][0] = veld(t, 8, 2, "RECUPELCODE :", a["C7"][0], "i", 3, 20)
        a["S6"][1] = veld(t, 9, 2, "MINIMUMSTOCK :", a["S6"][1], "i", 6, 20)
        a["S6"][17] = veld(t, 10, 2, "VERPAKKING :", a["S6"][17], "i", 6, 20)
        a["S7"][3] = veld(t, 11, 2, "LEVERANCIERNR :", a["S7"][3], "i", 5, 20)
        a["C6"][6] = veld(t, 12, 2, "INKOOPCODE :", a["C6"][6], "c", 8, 20)
        a["P6"][4] = veld(t, 13, 2, "NETTOPRIJS EUR :", a["P6"][4], "e", 10, 20)
        t.at(20, 2, 77)
        if t.getal("BEWAREN IN DE WERKKOPIE (JA=1) : ", 2, "1") == 1:
            d.bewaar_lijst(lijst, f"lijn {ln} diverse gegevens (WIJSTLI3 job 5)")
        else:
            lijst = d.lijst(lijst.naam)
