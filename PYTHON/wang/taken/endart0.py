r"""
Taak 21 - VERPLAATSEN ARTIKELS (ENDART0, D52, "VERZAMELEN VAN EINDE REEKS ARTIKELEN IN APARTE LIJSTEN").

Menu zoals op de Wang (800-900). Telkens ondergrens en bovengrens lijst (uit LIJSTEN).
  1 = SCHRAPPEN EINDE REEKS ARTIKELS (C7(5) eindigt op 1) zonder stock (S6 1,7,13,6) [3],
      ook zonder omzet (S6 3,4,9,10,15,16) [2], ook laatste levering (S7(5)) ouder dan 3 jaar [1]
  4 = ARTIKELS ALFABETISCH SORTEREN PER LIJST (op typenr zonder spaties, aaneengesloten vanaf lijn 1)
  6 = ARTIKELS PRINTEN MET BEPAALDE (LEVERANCIERS)KORTINGSGROEP (H6$)
  8 = ARTIKELS PRINTEN MET BEPAALDE ARTIKELGROEP (C7(6))
  2 = VERZAMELEN EINDE REEKS ARTIKELS IN NIEUWE LIJSTEN (1160): naar nieuwe lijsten vanaf een eerste nieuw
      lijstnr met interval (max 10), 40 artikels per nieuwe lijst
  3 = ALFABETISCH SORTEREN EN VERPLAATSEN NAAR NIEUWE LIJSTEN (5000): alle (of lijnen n-m) artikels, 37 per lijst
  5 = ARTIKELS UIT LIJST 0040-0044 NAAR DE LIJST VAN EEN GELIJKAARDIG TYPENR (6540), met bevestiging
  7 = VERPLAATSEN ARTIKELS MET BEPAALDE KORTINGSGROEP (10950) naar nieuwe lijsten
Bij verplaatsen (2200, 6120, 5690, 5910): stockwaarde (S4 2/8/14) en omzet/winst a rato van de netto prijs
(S4 3-6/9-12/15-18) gaan van de oude naar de nieuwe lijsthoofding, C5(7) aantal artikels mee. Nieuwe lijsten
krijgen de hoofding (omschrijving, codes) van de oude lijst. Alles schrijft alleen naar PYTHON\werkkopie
(Data.bewaar_lijst / bewaar_lijstnamen).
"""
import copy
import datetime as dt

from ..data import Gelijktijdig, Lijst, is_leeg, s4_plus
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu

R10040 = " #### ## #################### ################################################## ######"


def _grenzen(t, d):
    namen = [n for n in d.lijstnamen() if n not in (".", "")]
    t.at(14, 10, 60)
    n1 = t.invoer("GEEF ONDERGRENS LIJST : ", 4).strip()
    if n1 in ("", "0", "ESC"):
        return None
    t.at(15, 10, 60)
    n2 = t.invoer("GEEF BOVENGRENS LIJST : ", 4).strip()
    if n2 in ("", "0", "ESC"):
        return None
    n1, n2 = n1.zfill(4) if n1.isdigit() else n1, n2.zfill(4) if n2.isdigit() else n2
    sel = [n for n in sorted(namen) if n1 <= n <= n2]
    if not sel:
        druk_return(t, "GEEN LIJSTEN TUSSEN DEZE GRENZEN", 22, 10)
        return None
    return sel


def _einde_reeks(a):
    return a["C7"][4] % 10 == 1


def schrappen(t, d, lijsten, j01):
    jr1 = d.datum.year % 100 - 3 if getattr(d, "datum", None) else dt.date.today().year % 100 - 3
    geschrapt = 0
    for naam in lijsten:
        l = d.lijst(naam)
        if l is None:
            continue
        weg = []
        for i, a in l.gevuld():
            s6 = a["S6"]
            if not _einde_reeks(a):
                continue
            if s6[0] > 0 or s6[6] > 0 or s6[12] > 0 or s6[5] > 0:
                continue
            if j01 <= 2 and any(s6[x] > 0 for x in (2, 3, 8, 9, 14, 15)):
                continue
            if j01 == 1 and a["S7"][4] % 100 >= jr1:
                continue
            weg.append(i)
        if not weg:
            continue
        for i in weg:
            l.artikels[i] = None
        l.hoofd["C5"][6] = max(0, l.hoofd["C5"][6] - len(weg))
        d.bewaar_lijst(l, f"ENDART0: einde reeks geschrapt lijnen {','.join(map(str, weg))}")
        geschrapt += len(weg)
        t.at(20, 30, 40).p(naam)
    return geschrapt


def sorteren(t, d, lijsten):
    n = 0
    for naam in lijsten:
        l = d.lijst(naam)
        if l is None:
            continue
        arts = [a for _, a in l.gevuld()]
        nieuw = sorted(arts, key=lambda a: a["A6"].replace(" ", "").upper())
        oud = [l.artikels[i] for i in range(1, 45) if not is_leeg(l.artikels[i])]
        if nieuw == oud and all(not is_leeg(l.artikels[i]) for i in range(1, len(nieuw) + 1)):
            continue
        l.artikels = [None] + nieuw + [None] * (44 - len(nieuw))
        d.bewaar_lijst(l, "ENDART0: artikels alfabetisch gesorteerd")
        n += 1
        t.at(20, 30, 40).p(naam)
    return n


def _arato(l):
    """2200-2420 + 6120: per lijn O1[(stock, kol)] = aandeel in omzet/winst van de lijsthoofding."""
    o0 = {}
    tot = 0
    for i, a in l.gevuld():
        p04 = a["P6"][4] if a["P6"][4] else round(a["P6"][0] * a["C6"][6] / 10 ** 5)
        s6 = a["S6"]
        o0[i] = [s6[2], s6[3], s6[8], s6[9], s6[14], s6[15], p04]
        tot += p04
    o = [0.0] * 6
    for i, v in o0.items():
        c = v[6] / tot if tot else 0
        v.append(c)
        for k in range(6):
            o[k] += v[k] * c
    s4 = l.hoofd["S4"]
    uit = {}
    for i, v in o0.items():
        c = v[7]
        r = {}
        # (stock 1..3) x (omzet lop, omzet vor, winst lop, winst vor): S4-index (0-based)
        for st, (lop, vor) in enumerate(((0, 1), (2, 3), (4, 5))):
            b = 6 * st
            r[(st, 1)] = s4[b + 2] * c * v[lop] / o[lop] if o[lop] else 0
            r[(st, 2)] = s4[b + 3] * c * v[vor] / o[vor] if o[vor] else 0
            r[(st, 3)] = s4[b + 4] * c * v[lop] / o[lop] if o[lop] else 0
            r[(st, 4)] = s4[b + 5] * c * v[vor] / o[vor] if o[vor] else 0
        uit[i] = r
    return uit


def _waarde(a):
    """2050: waarde stock 1/2/3 (cent)."""
    p6, s6 = a["P6"], a["S6"]
    if p6[4]:
        return [round(s6[k] * p6[4]) for k in (0, 6, 12)]
    c = a["C6"][6] / 10 ** 5
    return [round(s6[k] * p6[0] * c) for k in (0, 6, 12)]


def _hevel(oud_h, nieuw_h, w, o1):
    """5690 (oud, ondergrens 0) en 5910 (nieuw)."""
    so, sn = oud_h["S4"], nieuw_h["S4"]
    for st in range(3):
        b = 6 * st
        s4_plus(so, b + 1, -w[st])  # w in centen, S4 in tienden
        so[b + 1] = max(0, so[b + 1])
        s4_plus(sn, b + 1, w[st])
        for k in range(1, 5):
            x = round(o1.get((st, k), 0))
            so[b + 1 + k] = max(0, so[b + 1 + k] - x)
            sn[b + 1 + k] += x
    oud_h["C5"][6] = max(0, oud_h["C5"][6] - 1)
    nieuw_h["C5"][6] += 1


class Nieuw:
    """Nieuwe lijsten vanaf `start` met `interval`, `per` artikels per lijst (3080-3200, 2560-2770)."""

    def __init__(self, d, start, interval, per):
        self.d, self.nr, self.interval, self.per = d, start, interval, per
        self.lijst = None
        self.klaar = []
        self.namen = d.lijstnamen()

    def _volgende(self, oud):
        while True:
            n = f"{self.nr:04d}"
            self.nr += self.interval
            if n not in self.namen:
                break
        if "." not in self.namen:
            raise Gelijktijdig("GEEN PLAATS MEER IN LIJSTEN")
        self.namen.remove(".")
        self.namen.append(n)
        self.namen.sort(key=lambda x: (x == ".", x))
        oh = oud.hoofd
        h = {"B5": "", "A4": n, "A5": oh["A5"], "B4": oh["B4"], "P4": list(oh["P4"]), "P5": oh["P5"],
             "H4": oh["H4"], "C4": list(oh["C4"]), "S4": [0] * 18, "S5": list(oh["S5"]),
             "C5": list(oh["C5"][:2]) + [0] * 5}
        h["S5"][1] = 0
        for k in (0, 6, 12):
            h["S4"][k] = oh["S4"][k]
        self.lijst = Lijst(n, h, [None] * 45, werkkopie=True)
        self.klaar.append(self.lijst)

    def voeg(self, oud, a, w, o1):
        if self.lijst is None or self.lijst.hoofd["C5"][6] >= self.per:
            self._volgende(oud)
        l = self.lijst
        i = next(k for k in range(1, 45) if is_leeg(l.artikels[k]))
        l.artikels[i] = copy.deepcopy(a)
        _hevel(oud.hoofd, l.hoofd, w, o1)
        l.artikels[i]["C7"][6] = i
        return l.naam, i

    def bewaar(self, reden):
        if not self.klaar:
            return
        self.d.bewaar_lijstnamen(self.namen)
        for l in self.klaar:
            self.d.bewaar_lijst(l, reden)


def verplaats_filter(d, lijsten, filter_, nieuw):
    """Jobs 2 en 7 (1300-2180): per oude lijst de artikels die aan filter_ voldoen naar de nieuwe lijsten."""
    oud_bewaard = []
    n = 0
    for naam in lijsten:
        l0 = d.lijst(naam)
        if l0 is None:
            continue
        l = copy.deepcopy(l0)
        o1 = _arato(l)
        weg = [i for i, a in l.gevuld() if filter_(a)]
        for i in weg:
            nieuw.voeg(l, l.artikels[i], _waarde(l.artikels[i]), o1.get(i, {}))
            l.artikels[i] = None
            n += 1
        if weg:
            oud_bewaard.append(l)
    return n, oud_bewaard


def verplaats_alfa(d, lijsten, nieuw, n5=1, n6=44):
    """Job 3 (5000-5650): artikels alfabetisch (typenr zonder spaties) naar nieuwe lijsten."""
    oud = {}
    arato = {}
    items = []
    for naam in lijsten:
        l0 = d.lijst(naam)
        if l0 is None:
            continue
        oud[naam] = copy.deepcopy(l0)
        arato[naam] = _arato(oud[naam])
        for i, a in oud[naam].gevuld():
            if n5 <= i <= n6:
                items.append((a["A6"].replace(" ", ""), naam, i))
    items.sort()
    for _, naam, i in items:
        l = oud[naam]
        nieuw.voeg(l, l.artikels[i], _waarde(l.artikels[i]), arato[naam].get(i, {}))
        l.artikels[i] = None
    return len(items), [oud[n] for n in oud if any(nm == n for _, nm, _ in items)]


def gelijkaardig(d, typenr, uitsluit):
    """6710-6770: typenr inkorten tot er een ander artikel (buiten `uitsluit`) mee begint."""
    from .. import artindex
    t = typenr.rstrip()
    for k in range(len(t) - 1, 0, -1):
        hits = [h for h in artindex.zoek(t[:k]) if h[1] not in uitsluit]
        if hits:
            return hits
    return []


def lijst_print(d, lijsten, filter_, titel):
    r = [f"LIJST VAN ARIKELS MET {titel} IN LIJSTEN :{lijsten[0]} TOT {lijsten[-1]}", ""]
    for naam in lijsten:
        if naam == "9999":
            continue
        l = d.lijst(naam)
        if l is None:
            continue
        for i, a in l.gevuld():
            if filter_(a):
                r.append(pu(R10040, naam, i, a["A6"], a["B6"], a["H6"][:4]))
    return r


def _uitvoer(t, naam, regels):
    if len(regels) <= 2:
        druk_return(t, "GEEN ARTIKELS GEVONDEN", 22, 10)
        return
    rap = Rapport(naam, liggend=True)  # ENDART0: /LC
    for rg in regels:
        rap.p(rg)
    keuze = kies_uitvoer(t, 18, 10)
    if keuze:
        lever_af(t, rap, keuze)


def job5(t, d):
    """6540-6990: artikels van 0040-0044 naar een vrije lijn in de lijst van een gelijkaardig typenr."""
    bron = [f"{n:04d}" for n in range(40, 45)]
    gewijzigd = {}
    for naam in bron:
        l0 = d.lijst(naam)
        if l0 is None:
            continue
        l = gewijzigd.get(naam) or copy.deepcopy(l0)
        o1 = _arato(l)
        for i, a in list(l.gevuld()):
            hits = gelijkaardig(d, a["A6"], bron)
            t.cls()
            t.at(0, 0).p(f"ARTIKEL : {a['A6']}").at(0, 30).p(a["B6"][:49])
            t.at(1, 0).p(f"UIT LIJST/LIJN : {naam}/{i}")
            doel = None
            if hits:
                for k, h in enumerate(hits[:8]):
                    t.at(3 + k, 2).p(f"{h[3]:<20} {h[1]}/{h[2]:<3} {h[4]}"[:77])
                doel = hits[0][1]
            while True:
                if doel:
                    dl = gewijzigd.get(doel) or d.lijst(doel)
                    vrij = [k for k in range(1, 45) if dl and is_leeg(dl.artikels[k])]
                    if vrij:
                        t.at(14, 0, 79).p(f"LIJST/LIJN: {doel}/{vrij[0]}")
                        t.at(15, 0, 79)
                        y = t.getal("OK=1 / ANDERE LIJST=2 / VOLGEND ARTIKEL=0 / EINDE=-1 : ", 2, "1", leeg=1)
                        if y == 1:
                            break
                        if y in (0, -1, "ESC"):
                            doel = None if y == 0 else "EINDE"
                            break
                    else:
                        t.at(14, 0, 79).p(f"geen plaats op de lijst : {doel} voor art.: {a['A6']}")
                t.at(16, 0, 79)
                v = t.invoer("GEEF LIJSTNR WAAR ARTIKEL MOET BIJGEVOEGD WORDEN(0=VOLGEND ART/-1=EINDE): ", 4).strip()
                if v in ("0", ""):
                    doel = None
                    break
                if v in ("-1", "ESC"):
                    doel = "EINDE"
                    break
                v = v.zfill(4)
                doel = v if v in d.lijstnamen() and v not in bron else None
                if doel is None:
                    t.at(17, 0, 79).p(f"LIJST {v} NIET IN GEBRUIK")
            if doel == "EINDE":
                break
            if not doel:
                continue
            dl = gewijzigd.get(doel) or copy.deepcopy(d.lijst(doel))
            k = next(x for x in range(1, 45) if is_leeg(dl.artikels[x]))
            dl.artikels[k] = copy.deepcopy(a)
            dl.artikels[k]["C7"][6] = k
            _hevel(l.hoofd, dl.hoofd, _waarde(a), o1.get(i, {}))
            l.artikels[i] = None
            gewijzigd[doel] = dl
            gewijzigd[naam] = l
        else:
            continue
        break
    for nm, l in gewijzigd.items():
        d.bewaar_lijst(l, "ENDART0 job 5: artikels uit 0040-0044 verplaatst")
    druk_return(t, f"Verplaatsen gedaan ({len(gewijzigd)} LIJSTEN GEWIJZIGD IN DE WERKKOPIE)", 22, 2)


def start(t, d):
    while True:
        t.cls()
        t.p("VERZAMELEN / VERPLAATSEN / SCHRAPPEN REEKS ARTIKELS")
        items = {8: "ARTIKELS PRINTEN MET BEPAALDE ARTIKELGROEP",
                 7: "ARTIKELS VERPLAATSEN MET BEPAALDE KORTINGSGROEP",
                 6: "ARTIKELS PRINTEN MET BEPAALDE KORTINGSGROEP",
                 5: "ARTIKELS UIT LIJST 0040-0044 --> LIJST",
                 4: "ARTIKELS ALFABETISCH SORTEREN PER LIJST",
                 3: "ARTIKELS ALFABETISCH SORTEREN EN VERPLAATSEN NAAR NIEUWE LIJSTEN",
                 2: "VERZAMELEN EINDE REEKS ARTIKELS IN NIEUWE LIJSTEN",
                 1: "SCHRAPPEN EINDE REEKS ARTIKELS IN BESTAANDE LIJSTEN"}
        for j, tekst in items.items():
            t.at(9 - j, 10).p(f"{j} = {tekst}")
        t.at(10, 10).p("0 = EINDE")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - wijzigingen gaan naar PYTHON\\werkkopie, NIET naar de Wang ").omgekeerd(False)
        t.at(12, 10, 60)
        j0 = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if j0 in (0, "ESC"):
            return
        if j0 == 5:
            try:
                job5(t, d)
            except Gelijktijdig as e:
                druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
            continue
        if j0 not in (1, 2, 3, 4, 6, 7, 8):
            continue
        lijsten = _grenzen(t, d)
        if not lijsten:
            continue
        try:
            if j0 == 1:
                t.cls()
                t.at(4, 0).p("EINDE REEKS ARTIKELS SCHRAPPEN")
                t.at(6, 0).p("3 = alle artikels zonder stock").at(7, 0).p("2 = alle artikels zonder stock & omzet")
                t.at(8, 0).p("1 = alle artikels zonder stock & omzet & llste levering ouder dan 3j")
                t.at(10, 0)
                j01 = t.getal("WELKE JOB(EINDE=0): ", 2, "", leeg=0)
                if j01 not in (1, 2, 3):
                    continue
                t.at(12, 0)
                if t.getal(f"{len(lijsten)} LIJSTEN ({lijsten[0]}-{lijsten[-1]}) - DOORGAAN IN DE WERKKOPIE (JA=1) : ",
                           2, "", leeg=0) != 1:
                    continue
                t.at(20, 10).p("AFWERKEN LIJST : ")
                n = schrappen(t, d, lijsten, j01)
                druk_return(t, f"{n} EINDE REEKS ARTIKELS GESCHRAPT (WERKKOPIE)", 22, 10)
            elif j0 in (2, 3, 7):
                k = ""
                if j0 == 7:
                    t.at(16, 10)
                    k = t.invoer("GEEF KORTINGGROEP : ", 6).strip().upper()
                    if not k:
                        continue
                n5, n6 = 1, 44
                if j0 == 3 and len(lijsten) == 1:
                    t.at(16, 10, 69)
                    if t.getal("ALLE ARTIKELS (NEE=2/JA=1) : ", 1, "1", leeg=1) == 2:
                        t.at(16, 10, 69)
                        n5 = t.getal("BEGIN LIJNNR : ", 2, "1", leeg=1)
                        t.at(16, 40)
                        n6 = t.getal("EIND LIJNNR : ", 2, "44", leeg=44)
                        if not (isinstance(n5, int) and isinstance(n6, int) and 1 <= n5 <= n6 <= 44):
                            continue
                t.at(17, 10, 69)
                n3s = t.invoer("GEEF 1' NIEUWE LIJST  : ", 4).strip()
                if not n3s.isdigit() or f"{int(n3s):04d}" in d.lijstnamen():
                    druk_return(t, "NIEUWE LIJST MOET EEN NOG NIET GEBRUIKT NUMMER ZIJN", 22, 10)
                    continue
                t.at(18, 10, 69)
                n3 = t.getal("GEEF INTERVAL NIEUWE LIJST : ", 2, "1", leeg=1)
                if not isinstance(n3, int) or not 1 <= n3 <= 10:
                    continue
                t.at(19, 10, 69)
                if t.getal("VERPLAATSEN IN DE WERKKOPIE (JA=1) : ", 1, "", leeg=0) != 1:
                    continue
                nieuw = Nieuw(d, int(n3s), n3, 37 if j0 == 3 else 40)
                if j0 == 3:
                    n, oud = verplaats_alfa(d, lijsten, nieuw, n5, n6)
                else:
                    f = _einde_reeks if j0 == 2 else (lambda a: a["H6"][:4].upper() == k[:4])
                    n, oud = verplaats_filter(d, lijsten, f, nieuw)
                nieuw.bewaar(f"ENDART0 job {j0}: nieuwe lijst")
                for l in oud:
                    d.bewaar_lijst(l, f"ENDART0 job {j0}: artikels verplaatst")
                nm = [l.naam for l in nieuw.klaar]
                druk_return(t, f"{n} ARTIKELS OVERGEZET NAAR {', '.join(nm) or '-'} (WERKKOPIE)"[:70], 22, 2)
            elif j0 == 4:
                t.at(17, 10)
                if t.getal(f"{len(lijsten)} LIJSTEN SORTEREN IN DE WERKKOPIE (JA=1) : ", 2, "", leeg=0) != 1:
                    continue
                t.at(20, 10).p("AFWERKEN LIJST : ")
                n = sorteren(t, d, lijsten)
                druk_return(t, f"{n} LIJSTEN GESORTEERD (WERKKOPIE)", 22, 10)
            elif j0 == 6:
                t.cls()
                t.p("LIJST ARTIKELS MET BEPAALDE LEVERANCIERS KORTINGGROEP")
                t.at(10, 10)
                k = t.invoer("GEEF KORTINGGROEP(0=EINDE): ", 6).strip().upper()
                if k in ("", "0"):
                    continue
                _uitvoer(t, f"KORTGRP{k}", lijst_print(d, lijsten, lambda a: a["H6"].upper().startswith(k),
                                                       f"KORTINGGROEP : {k}"))
            elif j0 == 8:
                t.cls()
                t.p("LIJST ARTIKELS MET BEPAALDE ARTIKELGROEP")
                t.at(10, 10)
                ag = t.getal("GEEF ARTIKELGROEP (0=EINDE): ", 3, "", leeg=0)
                if not isinstance(ag, int) or not 1 <= ag <= 98:
                    continue
                _uitvoer(t, f"ARTGRP{ag}", lijst_print(d, lijsten, lambda a: a["C7"][5] == ag,
                                                       f"ARTIKELGROEP : {ag}"))
        except Gelijktijdig as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
