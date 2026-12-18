"""
Taak 3 - INBR NIEUWE LIJSTEN (LIJSTIN0, D52 nr 1, 26/07/05) - OP DE WERKKOPIE.

  1 = nieuwe lijsten inbrengen        2 = lijnen verplaatsen (binnen een lijst / tussen lijsten)
  3 = lijnen schrappen                4 = lijnen bijvoegen
  5 = Siemens-prijscodes (SIECODE) inbrengen, via BSH-B3 (D1B) of met de hand, + afdruk
  6 = alle artikels met een Siemens-prijscode aanpassen     7 = koperkoers en zilvertoeslag (TOESLAG) + afdruk
  8 = recupelbijdragen (RECUPEL8 + omgerekend RECUPEL6) + afdruk
Niets gaat naar de Wang-platters: lijsten in PYTHON\\werkkopie\\lijsten, SIECODE/TOESLAG/RECUPEL in de overlay
PYTHON\\werkkopie\\platters\\D91.json (+ wijzigingen.log).
"""
import datetime as dt

from .. import platters
from ..data import Lijst, is_leeg, s4_plus
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, normaliseer_lijst, pu
from ..prijzen import E0, wround
from ..wangbestand import tekst
from .werk import kop, nieuw_artikel, veld, vraag_lijst

MENU = ["NIEUWE LIJSTEN INBR =  1", "LIJNEN VERPLAATSEN  =  2", "LIJNEN SCHRAPPEN    =  3",
        "LIJNEN BIJVOEGEN    =  4", "SIEM PRIJSCD INBR   =  5", "PRIJSCD VERWERKEN   =  6",
        "AG/CU TOESLAGCD INBR=  7", "RECUPELBIJDRAGE INBR=  8"]


def start(t, d):
    while True:
        kop(t, "INBRENGEN VAN NIEUWE LIJSTEN")
        t.at(7, 27).box(13, 27)
        for i, s in enumerate(MENU):
            t.at(8 + i, 29).p(s)
        t.at(19, 29).p("EINDE               = RET")
        t.at(21, 29, 50)
        w = t.getal("JOB NR  ", 2, "", leeg=0)
        if w in (0, "ESC"):
            return
        job = {1: nieuwe_lijst, 2: verplaatsen, 3: schrappen, 4: bijvoegen, 5: siemens_inbrengen,
               6: siemens_verwerken, 7: toeslag, 8: recupel}.get(w)
        if job:
            job(t, d)


def nieuwe_lijst(t, d):
    kop(t, "NIEUWE LIJST INBRENGEN")
    namen = d.lijstnamen()
    while True:
        t.at(3, 2, 70)
        n = t.invoer("LIJST NUMMER : ", 4)
        if n in ("", "0", ".", "ESC"):
            return
        n = normaliseer_lijst(n)
        if len(n) != 4 or " " in n:
            continue
        if n in namen:
            t.at(20, 10, 60).p("DEZE LIJSTNAAM REEDS IN GEBRUIK")
            continue
        if "." not in namen:
            druk_return(t, "GEEN PLAATS MEER IN LIJSTEN", 20, 10)
            return
        break
    t.at(20, 10, 60)
    hoofd = {"B5": "", "A4": n, "A5": ".", "B4": "", "P4": [0] * 6, "P5": 0, "H4": ".", "C4": [0] * 8,
             "S4": [0] * 18, "S5": [0] * 6, "C5": [0] * 7}
    hoofd["B4"] = veld(t, 4, 2, "OMSCHRIJVING :", "", "t", 50, 15)[:50]
    for x in range(1, 7):
        hoofd["C4"][x - 1] = veld(t, 5 + x, 2, f"PRIJSCODE {x} :", 0, "c")
    hoofd["C4"][6] = veld(t, 12, 2, "INKOOPCODE  :", 0, "c")
    hoofd["C4"][7] = veld(t, 13, 2, "EXTRA KORT  :", 0, "c")
    hoofd["S5"][0] = veld(t, 15, 2, "LIJSTCODES (6 cijfers, bv 123906) :", 123906, "i", 6, 36)
    l7 = veld(t, 7, 40, "LIJST MET TOESLAG (1) :", 0, "i", 1, 26)
    l8 = veld(t, 9, 40, "LIJST MET SIEMENSCD (1):", 0, "i", 1, 26)
    hoofd["C5"][0] = veld(t, 11, 40, "ARTIKEL GROEP :", 0, "i", 3, 26)
    hoofd["C5"][1] = veld(t, 17, 40, "SOORT STOCK LIJST :", 0, "i", 2, 26)
    hoofd["S5"][2] = 100000 + (1 if l7 else 0) * 10 ** 4 + (1 if l8 else 0) * 10 ** 3  # munt = euro
    t.at(21, 2, 77)
    if t.getal("LIJST BEWAREN IN DE WERKKOPIE (JA=1) : ", 2, "1") != 1:
        return
    lijst = Lijst(n, hoofd, [None] * 45, werkkopie=True)
    namen.remove(".")
    namen.append(n)
    namen.sort(key=lambda x: (x == ".", x))
    d.bewaar_lijstnamen(namen)
    d.bewaar_lijst(lijst, "nieuwe lijst (LIJSTIN0 job 1)")
    druk_return(t, f"LIJST {n} BEWAARD IN DE WERKKOPIE", 22, 10)


def schrappen(t, d):
    kop(t, "SCHRAPPEN VAN LIJNEN")
    lijst = vraag_lijst(t, d, 3, 20)
    if lijst is None:
        return
    t.at(5, 20).p("SCHRAPPEN VAN LIJNEN IN LIJST ", lijst.naam)
    while True:
        t.at(8, 20, 59)
        p3 = t.getal("WELK LIJNNR TE SCHRAPPEN (RETURN = EINDE)", 3, "", leeg=0)
        if p3 in (0, "ESC"):
            return
        if not isinstance(p3, int) or not 1 <= p3 <= 44:
            continue
        a = lijst.artikels[p3]
        t.at(10, 10, 69)
        if a is None:
            t.p("ARTIKEL REEDS GESCHRAPT !!!")
            continue
        t.p(f"{a['A6']}  {a['B6'][:40]}")
        s6 = a["S6"]
        if s6[0] or s6[6] or s6[12]:  # 4740
            druk_return(t, "STOCK STAAT NIET OP NUL !!! EERST BIJWERKEN", 22, 0)
            continue
        if s6[5]:  # 4760: alleen een melding
            druk_return(t, "ER ZIJN NOG ART. IN CONSIGNATIE", 22, 10)
        t.at(11, 10, 69)
        if t.getal("SCHRAPPEN (JA=1) : ", 2, "") == 1:
            lijst.artikels[p3] = None
            lijst.hoofd["C5"][6] = max(0, lijst.hoofd["C5"][6] - 1)  # 5030
            d.bewaar_lijst(lijst, f"lijn {p3} ({a['A6']}) geschrapt (LIJSTIN0 job 3)")
            t.at(11, 10, 69).p("GESCHRAPT IN DE WERKKOPIE")


def bijvoegen(t, d):
    kop(t, "BIJVOEGEN NIEUWE LIJN")
    lijst = vraag_lijst(t, d, 3, 10)
    if lijst is None:
        return
    while True:
        kop(t, "BIJVOEGEN NIEUWE LIJN BIJ LIJST : " + lijst.naam)
        vrij = [i for i in range(1, 45) if lijst.artikels[i] is None]
        if not vrij:
            druk_return(t, "DEZE LIJST HEEFT GEEN LIJNEN MEER VRIJ", 10, 10)
            return
        t.at(2, 2).p(lijst.hoofd["B4"])
        t.at(21, 10, 69)
        p3 = t.getal("LIJNNR BIJ TE VOEGEN", 3, str(vrij[0]), leeg=0)
        if p3 in (0, "ESC"):
            return
        if not isinstance(p3, int) or not 1 <= p3 <= 44:
            continue
        if lijst.artikels[p3] is not None:
            t.at(21, 50).p("LIJN IN GEBRUIK")
            t.invoer(" ", 2)
            continue
        t.at(21, 10, 69)
        a = nieuw_artikel(lijst, p3)
        a["A6"] = veld(t, 5, 2, "TYPE  :", "", "t", 20, 16) or "."
        if a["A6"] == ".":
            continue
        a["B6"] = veld(t, 6, 2, "OMSCHRIJVING :", "", "t", 50, 16)[:50]
        a["A7"] = veld(t, 7, 2, "TYPE LEVERANC:", ".", "t", 20, 16)
        a["P6"][0] = veld(t, 8, 2, "PRIJS (EUR) :", 0, "e", 10, 16)
        a["C7"][3] = veld(t, 9, 2, "BTW CODE :", 3, "i", 1, 16)
        a["C6"][6] = veld(t, 16, 2, "INKOOPCODE :", lijst.hoofd["C4"][6], "c", 8, 16)
        a["C7"][0] = veld(t, 18, 2, "RECUPELCD :", 0, "i", 3, 16)
        a["S6"][0] = veld(t, 14, 40, "STOCK :", 0, "i", 6, 20)
        a["S6"][1] = veld(t, 15, 40, "MINIMUMSTOCK :", 0, "i", 6, 20)
        a["S7"][3] = veld(t, 20, 40, "LEVERANCIERNUMMER :", 0, "i", 5, 20)
        t.at(21, 10, 69)
        if t.getal("LIJN BEWAREN IN DE WERKKOPIE (JA=1) : ", 2, "1") == 1:
            lijst.artikels[p3] = a
            lijst.hoofd["C5"][6] += 1
            d.bewaar_lijst(lijst, f"lijn {p3} ({a['A6']}) bijgevoegd (LIJSTIN0 job 4)")


# ====================================================================== job 2: lijnen verplaatsen (3420, 12750)
def _einde_reeks(a):
    return a is not None and a["C7"][4] % 10 == 1


def _zet_lijn(a, lijn):
    a["C7"][6] = a["C7"][6] // 100 * 100 + lijn  # C7(7)=FIX(C7(7)/100)*100+P5


def verplaatsen(t, d):
    while True:
        kop(t, "LIJNEN VERPLAATSEN")
        t.at(4, 10, 69)
        m = t.getal("BINNEN EEN LIJST = 2 / TUSSEN LIJSTEN = 1 / EINDE = 0 : ", 2, "", leeg=0)
        if m in (0, "ESC"):
            return
        if m == 2:
            _binnen(t, d)
        elif m == 1:
            _tussen(t, d)


def _binnen(t, d):
    while True:
        kop(t, "LIJNEN VERPLAATSEN")
        lijst = vraag_lijst(t, d, 10, 10)
        if lijst is None:
            return
        if lijst.hoofd["C5"][6] >= 44 or all(not is_leeg(lijst.artikels[i]) for i in range(1, 45)):
            druk_return(t, "GEEN PLAATS OM LIJNEN TE VERPLAATSEN IN DEZE LIJST", 12, 10)
            continue
        break
    while True:  # 3600
        kop(t, "LIJNEN VERPLAATSEN OP LIJST: ")
        t.at(0, 41).kleur("wit").p(lijst.hoofd["A4"]).kleur(None)
        t.at(2, 0).kleur("groen").p("Omschrijving : ").kleur("wit").p(lijst.hoofd["B4"]).kleur(None)
        for i in range(1, 45):
            j1, j2 = (i - 1) % 15 + 1, (i - 1) // 15
            a = lijst.artikels[i]
            t.at(j1 + 3, j2 * 25).p(f" {i} =")
            if _einde_reeks(a):
                t.kleur("cyaan")
            t.p("." if is_leeg(a) else a["A6"][:20]).kleur(None)
        t.at(20, 20, 55).p("LIJNNR TE VERPLAATSEN (RETURN = EINDE) : ")
        t.at(20, 62)
        p3 = t.getal(None, 2, "", leeg=0)
        if p3 in (0, "ESC"):
            return
        if not isinstance(p3, int) or not 1 <= p3 <= 44:
            continue
        a = lijst.artikels[p3]
        if is_leeg(a):
            druk_return(t, "LIJN IS LEEG", 22, 20)
            continue
        while True:
            t.at(21, 20, 55).p("NIEUW LIJNNR : ")
            t.at(21, 36)
            p5 = t.getal(None, 2, "", leeg=0)
            if p5 in (0, "ESC"):
                break
            if not isinstance(p5, int) or not 1 <= p5 <= 44:
                continue
            if not is_leeg(lijst.artikels[p5]):
                t.at(22, 40).p("LIJN BEZET")
                continue
            _zet_lijn(a, p5)
            lijst.artikels[p5], lijst.artikels[p3] = a, None
            d.bewaar_lijst(lijst, f"lijn {p3} ({a['A6']}) verplaatst naar lijn {p5} (LIJSTIN0 job 2)")
            break


def _stockwaarde(a):
    """13390-13410: P01..P03 = waarde stock 1/2/3 (centen)."""
    p6, s6 = a["P6"], a["S6"]
    if p6[4]:
        return [round(s6[k] * p6[4]) for k in (0, 6, 12)]
    c = a["C6"][6] / 10 ** 5
    return [round(s6[k] * c * p6[0]) for k in (0, 6, 12)]


def _omzet_per_lijst(l):
    """19950: per lijn O0(i,1..6) omzet stock 1..3 (lop/vor jaar) en O0(i,8) = aandeel netto prijs;
    O01..O06 = sommen. Eén keer per paar lijsten berekend (12900), zoals in global5."""
    o0, tot = {}, 0
    for i in range(1, 45):
        a = l.artikels[i]
        if is_leeg(a):
            continue
        p04 = a["P6"][4] if a["P6"][4] else round(a["P6"][0] * a["C6"][6] / 10 ** 5)
        s6 = a["S6"]
        o0[i] = [s6[2], s6[3], s6[8], s6[9], s6[14], s6[15], p04, 0.0]
        tot += p04
    som = [0.0] * 6
    for v in o0.values():
        v[7] = v[6] / tot if tot else 0.0
        for k in range(6):
            som[k] += v[k] * v[7]
    return o0, som


def _arato(s4, v, som):
    """20650: O1(stock, 1..4) = omzet lop, omzet vor, winst lop, winst vor a rato (uit de huidige S1)."""
    if v is None:
        return [[0.0] * 4 for _ in range(3)]
    o1 = []
    for st in range(3):
        b, lop, vor = 6 * st, 2 * st, 2 * st + 1
        r = [s4[b + 2] * v[7] * v[lop] / som[lop] if som[lop] else 0.0,
             s4[b + 3] * v[7] * v[vor] / som[vor] if som[vor] else 0.0,
             s4[b + 4] * v[7] * v[lop] / som[lop] if som[lop] else 0.0,
             s4[b + 5] * v[7] * v[vor] / som[vor] if som[vor] else 0.0]
        o1.append(r)
    return o1


def _munt(a, van_euro, naar_euro):
    """13930: prijzen omrekenen als de lijsten een andere munt hebben."""
    if van_euro == naar_euro:
        return
    for x in range(6):
        v = a["P6"][x]
        a["P6"][x] = round(v * E0 / 100) if van_euro else round(v * 100 / E0)


def _toon_tussen(t, oud, nieuw):
    t.cls()
    for i in range(5):
        t.at(4 + i + 1, 0).hl().p("LIJST"[i]).at(4 + i + 1, 40).p("LIJST"[i]).hl(False)
    for i in range(4):
        t.at(11 + i, 0).hl().p(oud.naam[i]).at(11 + i, 40).p(nieuw.naam[i]).hl(False)
    for i in range(1, 45):
        j1, j2 = (i - 1) % 22 + 1, (i - 1) // 22
        for l, k in ((oud, 1), (nieuw, 41)):
            a = l.artikels[i]
            t.at(j1, j2 * 19 + k).p(f" {i} =")
            if _einde_reeks(a):
                t.kleur("magenta" if l is oud else "cyaan")
            t.p(("." if is_leeg(a) else a["A6"])[:15]).kleur(None)


def _tussen(t, d):
    while True:
        kop(t, "LIJNEN VERPLAATSEN TUSSEN LIJSTEN")
        t.at(9, 10, 69).p("LIJST VAN WAARUIT MEN WIL VERPLAATSEN")
        oud = vraag_lijst(t, d, 10, 10)
        if oud is None:
            return
        while True:
            t.at(9, 10, 69).p("LIJST WAARNAARTOE MEN WIL VERPLAATSEN")
            nieuw = vraag_lijst(t, d, 10, 10)
            if nieuw is None:
                break
            if nieuw.naam == oud.naam:
                continue
            if nieuw.hoofd["C5"][6] >= 44 or all(not is_leeg(nieuw.artikels[i]) for i in range(1, 45)):
                druk_return(t, f"GEEN PLAATS OM LIJNEN TE VERPLAATSEN IN LIJST : {nieuw.naam}", 20, 10)
                continue
            _tussen_lijnen(t, d, oud, nieuw)
            return


def _tussen_lijnen(t, d, oud, nieuw):
    o0, som = _omzet_per_lijst(oud)  # 12900
    while True:
        _toon_tussen(t, oud, nieuw)
        t.at(0, 0, 24).p("GEEF LIJNNR(END=0): ")
        t.at(0, 21)
        p3 = t.getal(None, 2, "", leeg=0)
        if p3 in (0, "ESC"):
            return
        if not isinstance(p3, int) or not 1 <= p3 <= 44:
            continue
        a = oud.artikels[p3]
        if is_leeg(a):
            druk_return(t, "LIJN IS LEEG", 0, 25)
            continue
        t.at(0, 25, 20)
        while True:
            t.at(0, 40, 39).p("GEEF LIJNNR : ")
            t.at(0, 54)
            p5 = t.getal(None, 2, "", leeg=0)
            if p5 in (0, "ESC"):
                p5 = None
                break
            if not isinstance(p5, int) or not 1 <= p5 <= 44:
                continue
            if not is_leeg(nieuw.artikels[p5]):
                t.at(0, 65).p("LIJN IS BEZET")
                continue
            break
        if p5 is None:
            continue
        w = _stockwaarde(a)
        o1 = _arato(oud.hoofd["S4"], o0.get(p3), som)  # 13690
        so, sn = oud.hoofd["S4"], nieuw.hoofd["S4"]
        for st in range(3):  # 20210 / 20430 (W=2: ook omzet en winst)
            b = 6 * st
            s4_plus(so, b + 1, -w[st])  # w in centen, S4 in tienden
            s4_plus(sn, b + 1, w[st])
            for k in range(4):
                x = round(o1[st][k])
                so[b + 2 + k] -= x
                sn[b + 2 + k] += x
        oud.hoofd["C5"][6] = max(0, oud.hoofd["C5"][6] - 1)
        nieuw.hoofd["C5"][6] += 1
        _munt(a, oud.euro, nieuw.euro)
        _zet_lijn(a, p5)
        oud.artikels[p3], nieuw.artikels[p5] = None, a
        reden = f"lijn {p3} ({a['A6']}) van lijst {oud.naam} naar lijst {nieuw.naam} lijn {p5} (LIJSTIN0 job 2)"
        d.bewaar_lijst(oud, reden)
        d.bewaar_lijst(nieuw, reden)


# ====================================================================== SIECODE (D91, 10 records van 100 prijzen)
def _siecode_records(d):
    b, _ = d.d91().catalogus()["SIECODE"]
    return b, [d.siecode()[k * 100:(k + 1) * 100] for k in range(10)]


def _bewaar_siecode(d, recs, gewijzigd, reden):
    b, _ = d.d91().catalogus()["SIECODE"]
    platters.schrijf_da_reeks("D91", [(b + 4 * k, [float(x) for x in recs[k]]) for k in sorted(gewijzigd)],
                              reden)


def _decimalen_ok(x):
    return abs(x * 100 - round(x * 100)) < 1e-6


def siemens_inbrengen(t, d):
    """5490: VIA FILE = 2 (BSH-B3) / BEDRAGEN INGEVEN = 1, daarna 5760 afdruk."""
    while True:
        kop(t, "INBRENGEN VAN NIEUWE PRIJSCODEN SIEMENS")
        t.at(10, 10, 69)
        i1 = t.getal("VIA FILE = 2 / BEDRAGEN INGEVEN = 1 (0=EINDE): ", 2, "", leeg=0)
        if i1 in (0, "ESC"):
            return
        if i1 == 1:
            _siecode_hand(t, d)
            break
        if i1 == 2:
            _siecode_bestand(t, d)
            break
    siemens_afdruk(t, d)


def _siecode_hand(t, d):
    _, recs = _siecode_records(d)
    i1 = 0
    while True:
        i1 += 1
        kop(t, "INBRENGEN VAN NIEUWE PRIJSCODEN SIEMENS")
        t.at(10, 10, 69).p(f" {i1}")
        t.at(10, 16)
        v = t.getal("Geef CD te wijzigen (0=EINDE): ", 5, str(i1))  # RETURN = volgende code (INPUT laat I1 staan)
        if v in (0, "ESC"):
            return
        if not isinstance(v, int) or not 1 <= v <= 1000:
            continue
        i1 = v
        k, i3 = (i1 - 1) // 100, (i1 - 1) % 100
        oud = recs[k][i3]
        t.cls()
        t.at(0, 0).p("NR.: " + pu("###", i1) + "W   *     OUDE PRIJS    : " + pu("##,###.##", oud))
        while True:
            t.at(0, 45, 34).p("    *     NIEUWE PRIJS   :")
            t.at(0, 72)
            n = t.getal(None, 8, "", leeg=oud)
            if n == "ESC":
                n = oud
                break
            if isinstance(n, str) or not _decimalen_ok(n) or n < 0:
                continue
            if oud and abs((n - oud) / oud) > .25:  # 5700
                continue
            break
        if n != oud:
            recs[k][i3] = float(n)
            _bewaar_siecode(d, recs, [k], f"SIECODE code {i1}: {oud:.2f} -> {n:.2f} (LIJSTIN0 job 5)")


def _bsh_b3():
    """BSH-B3 op D1B (kopie): records van 29 tekens, code in 1-20, prijs in 21-29."""
    p = platters.open_platter("D1B")
    s, e = p.catalogus()["BSH-B3"]
    while s <= e:
        try:
            w, s = p.waarden(s)
        except ValueError:
            return
        yield b"".join(x if isinstance(x, bytes) else b"?" for x in w).decode("latin-1")


def _siecode_bestand(t, d):
    """20910: BSH-onderdelen uit BSH-B3 importeren."""
    _, recs = _siecode_records(d)
    gewijzigd, aantal = set(), 0
    kop(t, "INBRENGEN VAN NIEUWE PRIJSCODEN SIEMENS")
    for rec in _bsh_b3():
        t.at(12, 10, 30).p("CD:" + rec[:29])
        try:
            i1 = int(rec[:20].strip())
            n = float(rec[20:29].strip().replace(",", "."))
        except ValueError:
            continue  # 20970/20980: ERROR -> volgend record
        if not 1 <= i1 <= 1000:
            continue
        k, i3 = (i1 - 1) // 100, (i1 - 1) % 100
        oud = recs[k][i3]
        t.at(14, 0, 79).p("NR.: " + pu("###", i1) + "W   *     OUDE PRIJS    : " + pu("##,###.##", oud))
        t.at(14, 45).p("    *     NIEUWE PRIJS   :" + pu("##,###.##", n))
        if not _decimalen_ok(n):
            druk_return(t, "TE VEEL CIJFERS NA DE KOMMA", 20, 0)
            continue
        if n < 0:
            druk_return(t, "BEDRAG NEGATIEF", 20, 0)
            continue
        if oud and abs((n - oud) / oud) > .25:
            t.at(20, 0, 79)
            if t.invoer("TE GROOT VERSCHIL MET OUDE PRIJS (TOCH AANPASSEN = 1 / NEE = RETURN) : ", 2) != "1":
                t.at(20, 0, 79)
                continue
            t.at(20, 0, 79)
        if n != oud:
            recs[k][i3] = n
            gewijzigd.add(k)
            aantal += 1
    if gewijzigd:
        _bewaar_siecode(d, recs, gewijzigd, f"SIECODE: {aantal} prijzen uit BSH-B3 (LIJSTIN0 job 5)")
    druk_return(t, f"{aantal} PRIJSCODES GEWIJZIGD IN DE WERKKOPIE", 22, 10)


def _wang_getal(x):
    """PRINT van een getal: spatie (teken) + getal, zonder overbodige nullen."""
    s = f"{x:.10f}".rstrip("0").rstrip(".") if isinstance(x, float) else str(x)
    if s.startswith("0."):
        s = s[1:]
    return s if s.startswith("-") else " " + s


def siemens_afdruk(t, d):
    """5760: UITPRINTEN SIECODE-FILE. 15700: T3=ROUND(T1*C5,2), B3=ROUND(T3*1.21,2), T3=ROUND(B3/1.21,2)."""
    while True:
        kop(t, "UITPRINTEN SIEMENS PRIJSCD'S")
        t.at(2, 10).p("PRIJS INCLUSIEF BTW = 3")
        t.at(3, 10).p("PRIJS EXCLUSIEF BTW = 2")
        t.at(4, 10).p("LIJSTPRIJS BTW EXCL = 1")
        t.at(6, 10).p("EINDE = 0")
        t.at(9, 10)
        m = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if m in (0, "ESC"):
            return
        if m not in (1, 2, 3):
            continue
        c5 = 1.55
        if m != 1:
            t.at(9, 30, 49)
            c5 = t.getal(f"{_wang_getal(c5)}  PRIJSCOEFFICIENT (1.29=VOORTVERK): ", 6, "1.55")
            if c5 in (0, "ESC") or isinstance(c5, str):
                continue
        keuze = kies_uitvoer(t, 12, 10)
        if keuze == 0:
            continue
        rap = _siemens_rapport(d, m, c5)
        lever_af(t, rap, keuze)


def _siemens_rapport(d, m, c5):
    rap = Rapport("siemens_prijscodes", liggend=False)  # 21210: LS$=" " = staand A4
    datum = int(dt.date.today().strftime("%d%m%y"))
    t1 = d.siecode()
    reeks = [(i + 1, v) for i, v in enumerate(t1) if v]
    for b in range(0, len(reeks), 240):  # T3(2,240): per 240 een blad (6000)
        t3 = reeks[b:b + 240]
        soort = "LIJSTPRIJS" if m == 1 else ("VERKOOPPRS" if c5 == 1.55 else "VOORTVERKOPERSPRS")
        rap.p(f"  {soort} SIEMENSCDS ONDERDELEN OP {_wang_getal(datum)}")
        rap.p("")
        rap.p("  ALLE PRIJZEN IN EURO " + ("(EXCL." if m != 3 else "(INCL.") + " BTW)")
        rap.p("")
        for i in range(60):
            r = ""
            for i3 in range(4):
                i4 = i3 * 60 + i
                if i4 >= len(t3):
                    continue
                code, prijs = t3[i4]
                if m != 1:
                    t3_ = wround(prijs * c5, 2)
                    b3 = wround(wround(t3_ * 1.21, 2), 2)
                    t3_ = wround(b3 / 1.21, 2)
                else:
                    t3_ = b3 = wround(prijs, 2)
                if i3 == 0:  # 6100: alleen in de eerste kolom staat de code (zoals in global5)
                    r = r.ljust(5) + pu("###", code) + "W ="
                r += pu("#,###.##", b3 if m == 3 else t3_)
                r = r.ljust(i3 * 20 + 25)
            rap.p(r.rstrip())
        rap.blad()
    return rap


def siemens_verwerken(t, d):
    """6210: alle artikels met een Siemens-prijscode C7(2) krijgen P6(1) = SIECODE-prijs; S4 stockwaarde mee."""
    kop(t, "PRIJSCD VERWERKEN")
    t.at(10, 10, 69)
    c = t.getal("ALLE ARTIKELS MET SIEMENSPRIJSCD WORDEN AANGEPAST / 0=EINDE", 2, "1", leeg=0)
    if c != 1:
        return
    t1 = d.siecode()
    t.at(20, 10).p("LIJST : ")
    lijsten = artikels = 0
    for naam in d.lijstnamen():
        if naam in (".", "9999") or not naam.strip():
            continue
        lijst = d.lijst(naam)
        if lijst is None:
            continue
        t.at(20, 30, 10).p(naam)
        if not lijst.met_siemenscd or lijst.hoofd["C5"][1] != 0:  # 6340
            continue
        aantal = 0
        for j in range(1, 45):
            a = lijst.artikels[j]
            if is_leeg(a):
                continue
            h8 = a["C7"][1]
            if h8 == 0:
                continue
            while not (1 <= h8 <= 1000 and t1[h8 - 1]):  # 6470
                t.at(21, 0, 79)
                v = t.getal(f"ARTIKEL : {a['A6']} HEEFT VERKEERDE SIEMENSCD, GEEF NIEUWE CD : ", 5, "")
                if isinstance(v, int):
                    h8 = v
                    a["C7"][1] = v
            t.at(21, 0, 79)
            nieuw = round(t1[h8 - 1] * 100) if lijst.euro else round(t1[h8 - 1] * E0)
            p6, s6 = a["P6"], a["S6"]
            c7 = a["C6"][6] / 10 ** 5
            for x, k in enumerate((0, 6, 12)):  # 6490-6520
                if p6[4]:
                    delta = round(s6[k] * (nieuw - p6[4]))
                else:
                    delta = round(s6[k] * c7 * (nieuw - p6[0]))
                s4_plus(lijst.hoofd["S4"], 1 + 6 * x, delta)
            if p6[0] != nieuw or h8 != a["C7"][1]:
                aantal += 1
            p6[0] = nieuw
        if aantal:
            d.bewaar_lijst(lijst, f"{aantal} prijzen uit SIECODE (LIJSTIN0 job 6)")
            lijsten += 1
            artikels += aantal
    druk_return(t, f"{artikels} ARTIKELS IN {lijsten} LIJSTEN AANGEPAST (WERKKOPIE)", 22, 10)


# ====================================================================== job 7: TOESLAG (6630)
def toeslag(t, d):
    t2 = list(d.toeslag)
    t.cls()
    t.at(0, 0).p("INBRENGEN KOPERKOERS")
    t.at(2, 0).p("*  REFERENTIE KOPERKOERS : " + pu("##.##", t2[7]))
    t.at(2, 32)
    v = t.getal("  *  NIEUWE REFER. KOERS ", 8, "", leeg=t2[7])
    if v == "ESC":
        return
    t2[7] = float(v)
    nk = t2[8] * t2[7]
    t.at(3, 0).p("*  NIEUWE KOPERKOERS     : " + pu("##.##", nk))
    t.at(3, 32)
    v = t.getal("  *  NIEUWE KOPERKOERS   ", 8, "", leeg=nk)
    if v == "ESC":
        return
    t2[8] = wround(float(v) / t2[7], 4) if t2[7] else t2[8]
    t.at(6, 0).p("INBRENGEN ZILVERTOESLAG")
    for i in range(10, 16):
        r = 8 + i - 10
        t.at(r, 0).p(f"NR.: {_wang_getal(i)}   *  OUDE ZILV TOESLAG: " + pu("##.####", t2[i - 1]))
        t.at(r, 41)
        v = t.getal("  *  NIEUWE ZILV TOESLAG ", 8, "", leeg=t2[i - 1])
        if v == "ESC":
            return
        t2[i - 1] = float(v)
    if t2 != list(d.toeslag):
        platters.schrijf_dc("D91", "TOESLAG", [float(x) for x in t2], "TOESLAG (LIJSTIN0 job 7)")
    t.at(15, 0).p("BEWAARD IN DE WERKKOPIE")
    keuze = kies_uitvoer(t, 17, 10)
    if keuze == 0:
        return
    rap = Rapport("zilvercodes", liggend=False)
    datum = int(dt.date.today().strftime("%d%m%y"))
    rap.p("ZILVER-CODES".ljust(16) + _wang_getal(datum))  # PRINT "ZILVER-CODES  ",D1: komma = volgende zone van 16
    rap.p("")
    for i, x in enumerate(t2, 1):
        rap.p(pu("     CD### = ##.#####", i, x))
    rap.blad()
    lever_af(t, rap, keuze)


# ====================================================================== job 8: RECUPEL (23570)
def _recupel_incl(d, r003, r11):
    """19540 (E1=1, U7=1): bedrag incl. btw (code 3), op 1 decimaal tenzij klein."""
    r3 = 2 if (r11 == 1 and r003 <= .3) or r003 == .45 else 1
    btw = d.btw_procent(3)
    while True:
        rb0 = wround(r003 * (btw + 1), r3)
        if round(rb0 * 100) % 10 in (0, 2, 4, 5, 6):
            return rb0
        r3 = 1


def _recupel_ruw(d, naam):
    p = d.d91()
    v, _ = p.ruwe_velden(p.catalogus()[naam][0])
    return [float(x) for x in v[:200]], [float(x) for x in v[200:300]], list(v[300:400])


def recupel(t, d):
    r11 = d.recupel_kolom(dt.date.today())
    while True:
        r00, r01, r00s = _recupel_ruw(d, "RECUPEL8")
        t.cls()
        t.at(0, 0).p("INBRENGEN RECUPELBEDRAGEN")
        t.at(2, 10, 69)
        i00 = t.getal("RECUPEL BEDRAGEN - GROEP2(OUD)=2 / GROEP1(NIEUW)=1 /EINDE=0 : ", 2, "", leeg=0)
        if i00 == "ESC" or isinstance(i00, (int, float)) and i00 < 0:
            return
        if i00 == 0:
            _recupel_afdruk(t, d, 1)
            return
        if i00 not in (1, 2):
            continue
        t.at(4, 10, 69)
        i02 = t.getal("ALLE INFO WIJZIGEN=2 / BEDRAGEN=1 /EINDE=0 : ", 2, "", leeg=0)
        if i02 not in (1, 2):
            continue
        if not _recupel_invoer(t, d, i00, i02, r00, r01, r00s, r11):
            continue
        _recupel_bewaar(d, i00, r00, r01, r00s)
        _recupel_afdruk(t, d, i00)
        return


def _recupel_invoer(t, d, i00, i02, r00, r01, r00s, r11):
    """23690-23940: 5 schermen van 20 codes. GRP 99 = naar het einde, -1 = lijn terug. ESC = stoppen zonder bewaren."""
    def idx(code):
        return (code - 1) * 2 + i00 - 1

    def toon(rij, code):
        t.at(rij, 0, 79).p(pu("### #.####         ##############################", code, r01[code - 1],
                              tekst(r00s[code - 1])))
        t.at(rij, 50)
        if code != 100:
            t.p(pu("###,###.## €", _recupel_incl(d, r00[idx(code)], r11)))
        else:
            t.p(_wang_getal(int(r00[idx(code)])))

    i6, r = 1, 1
    while i6 <= 5:
        if r == 1:
            t.cls()
            t.at(0, 0).p(f"INBRENGEN RECUPELBEDRAGEN (GROEP {i00} ) ALLE BEDRAGEN INCLUSIEF BTW (EURO)")
            t.at(2, 0).p(" CD").at(2, 5).p("GRP").at(2, 50).p("OUD BEDRAG").at(2, 65).p("NIEUW BEDRAG")
            for rr in range(1, 21):
                toon(2 + rr, (i6 - 1) * 20 + rr)
        code = (i6 - 1) * 20 + r
        rij = 2 + r
        toon(rij, code)
        if i02 == 2:
            t.at(rij, 11)
            v = t.getal(None, 7, "", leeg=r01[code - 1])
            if v == "ESC":
                return False
            if v == 99:  # 23850: naar de laatste lijn (code 100)
                i6, r = 5, 20
                continue
            if v == -1:  # 23860
                r = max(1, r - 1)
                continue
            r01[code - 1] = float(v)
            toon(rij, code)
            t.at(rij, 19)
            s = t.invoer(None, 30, tekst(r00s[code - 1]))
            if s == "ESC":
                return False
            if s != "-1":
                r00s[code - 1] = s.encode("latin-1", "replace")[:30].ljust(30)
        oud = _recupel_incl(d, r00[idx(code)], r11) if code != 100 else r00[idx(code)]
        while True:
            t.at(rij, 65, 14)
            v = t.getal(None, 9, "", leeg=oud)
            if v == "ESC":
                return False
            if isinstance(v, str) or v < 0 or not _decimalen_ok(v):
                continue
            break
        if v != oud or code == 100:
            r00[idx(code)] = wround(v / (1 + d.btw_procent(3)), 2) if code != 100 else float(v)
        r += 1
        if r > 20:
            r, i6 = 1, i6 + 1
    return True


def _recupel_bewaar(d, i00, r00, r01, r00s):
    """23950 + 23970: RECUPEL8 bewaren en de BEF-versie RECUPEL6 omrekenen (alleen groep i00, codes 1-99)."""
    b06, _, _ = _recupel_ruw(d, "RECUPEL6")
    for r in range(99):
        b06[r * 2 + i00 - 1] = float(wround(r00[r * 2 + i00 - 1] * E0, 0))
    platters.schrijf_dc("D91", "RECUPEL8", r00 + r01 + r00s, f"RECUPEL8 groep {i00} (LIJSTIN0 job 8)")
    platters.schrijf_dc("D91", "RECUPEL6", b06 + r01 + r00s, f"RECUPEL6 groep {i00} (LIJSTIN0 job 8)")


def _recupel_afdruk(t, d, i00):
    """24090: RECUPELCODES GROEP x."""
    t.at(22, 0, 79)
    keuze = kies_uitvoer(t, 12, 10)
    if keuze == 0:
        return
    r00, r01, r00s = _recupel_ruw(d, "RECUPEL8")
    r11 = d.recupel_kolom(dt.date.today())
    datum = int(dt.date.today().strftime("%d%m%y"))
    rap = Rapport("recupelcodes", liggend=False)
    kop_ = f"RECUPELCODES GROEP {i00}  (ALLE BEDRAGEN IN EURO)"
    rap.p(kop_.ljust((len(kop_) // 16 + 1) * 16) + _wang_getal(datum))
    rap.p("")
    rap.p(" " * 12 + "EXCL BTW    " + " INCL BTW")
    for r in range(1, 101):
        v = r00[(r - 1) * 2 + i00 - 1]
        if r != 100:
            regel = pu("CD###= #,###.## E  #,###.## E", r, v, _recupel_incl(d, v, r11))
        else:
            regel = pu("CD###=              ####,##   ", r, int(v))
        regel = regel.ljust(35) + tekst(r00s[r - 1])
        if r01[r - 1]:
            regel = regel.ljust(70) + _wang_getal(r01[r - 1])
        rap.p(regel.rstrip())
    rap.blad()
    lever_af(t, rap, keuze)
