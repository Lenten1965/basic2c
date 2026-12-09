"""
BH 14 - UITPRINTEN KLIENTENSTAAT (KLISTAAT, D52).

Zoals regels 790-1970: "PRINTEN KLIENTENSTAAT (OK=RETURN / 0=EINDE / -1=ANDERE PRINTER)"; alle klanten
A(1)..A(5) (KLIENTA, D19) met saldo S(6)<>0: de openstaande uitgaande facturen (FU2(6), ketting FU1(6) vanaf
P(2), D23 nieuwe structuur) per ouderdom in maanden t.o.v. de datum (lopende maand, 1, 2, 3+ maand),
totaal en "SALDO ONJUIST" als het niet klopt met het saldo. Bladen van 45 en daarna 55 regels.
Afdruk: WANGprint /k=1 /f=0 /LC; het bestand wordt zoals in global5 bewaard als
KLANTEN\\<jaar>\\STAAT-ddmmjj-hhmmss.TXT (SERVER2012-kopie). Alleen lezen.
"""
import datetime as dt
import os

from .. import config
from ..gemeen import WangUit, druk_return, kies_uitvoer, lever_af, pu, pus
from ..prijzen import wround
from ..relaties import dc, relatie, ufact

E0 = 40.3399
P2_ = ("#####.########! ##############################!-###,###.##!-###,###.##!-###,###.##!-###,###.##!-#,###,###.##"
       "!####!##########")
P3_ = "                                       TOTAAL  -###,###.##!-###,###.##!-###,###.##!-###,###.##!-#,###,###.##"
A9 = "*" * 57
A8 = "-" * 57


def _jaar4(f2):
    f2 = int(f2)
    return f2 // 100 * 10 ** 4 + (2000 if f2 % 100 < 80 else 1900) + f2 % 100


def _maandnr(d):
    """O = jaar*12 + maand (jaar < 80 -> +1200), regels 1060-1070 en 1610-1620."""
    d = int(d)
    o = d % 100 * 12 + d // 100 % 100
    return o + 1200 if d % 100 < 80 else o


def staat(d1, uit, melding, voortgang=lambda i: None):
    a = dc("D19", "KLIENTA")
    k1, k2 = int(a[0]), int(a[4])
    bln01, bln02 = 45, 0
    t = [0.0] * 6
    o2 = _maandnr(d1)
    uit.p(pu("                    Klientenstaat - ALAIN- opgesteld op ##,##,##", d1))
    uit.lf()
    uit.p(A9 + A9)
    uit.lf()
    mt = "€"
    uit.p(pus(P2_, "  KLIENTNUMMER", "KLIENT", mt + "   3 MAAND", mt + "   2 MAAND", mt + "   1 MAAND",
              mt + "   LOP MND", mt + "    TOTAAL", "UITR"))
    uit.p(A8 + A8)
    uit.lf()
    for i in range(k1, k2 + 1):
        if i % 250 == 0:
            voortgang(i)
        r = relatie(i)
        if r is None:
            continue
        s = r["S"]
        if s[6] == 0:
            continue
        e3 = r["T2"][2]
        s1 = s[6] / 100 if e3 == 1 else wround(s[6] / E0, 2)
        b = [0.0] * 6
        x_ = " "
        f1 = r["P"][2]
        while True:
            fu = ufact(f1)
            if fu is None or fu[0][5] != int(r["K"]):
                melding(f"Factuur behoort niet tot klant : {fu[0][5] if fu else f1} {int(r['K'])}")
                break
            fu1, fu2 = fu
            e4 = fu1[9] % 10
            f6 = fu2[6] / 100 if e4 == 1 else fu2[6]
            if f6 != 0:
                if e4 != 1:
                    f6 = wround(f6 / E0, 2)
                o = o2 - _maandnr(fu1[2]) + 1
                o = min(max(o, 1), 4)
                b[o] += f6
            if fu1[6] == 0:
                break
            f1 = fu1[6]
        b[5] = b[1] + b[2] + b[3] + b[4]
        if abs(b[5] - s1) >= .04:
            x_ = "SALDO ONJUIST"
        uit.p(pu(P2_, r["K"], r["N"][1], b[4], b[3], b[2], b[1], b[5], r["C"][2], x_))
        t = [x + y for x, y in zip(t, b)]
        bln02 += 1
        if bln02 >= bln01:
            uit.ff()
            uit.lf(2)
            bln01, bln02 = 55, 0
    if bln02 + 4 > bln01:
        uit.ff()
        uit.lf(2)
    uit.p(" " * 45 + A8 + A8[:11])
    uit.p("")
    uit.p(pu(P3_, t[4], t[3], t[2], t[1], t[5]))
    uit.ff()


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    while True:
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN KLIENTENSTAAT- ALAIN -")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        t.at(10, 10, 70)
        y0 = t.getal("PRINTEN KLIENTENSTAAT (OK=RETURN / 0=EINDE /-1=ANDERE PRINTER) : ", 2, "1")
        if y0 in (0, "ESC"):
            return
        if isinstance(y0, (int, float)) and y0 < 0:
            continue
        t.at(16, 50, 10).p("KLNR: ")
        uit = WangUit()
        staat(d1, uit, lambda m: druk_return(t, m[:60], 11, 2), lambda i: t.at(16, 55, 10).p(i))
        jaar = str(_jaar4(d1) % 10 ** 4)
        uit.bewaar(os.path.join(config.J_MAP, "KLANTEN", jaar, f"STAAT-{d1:06d}-{dt.datetime.now():%H%M%S}.TXT"))
        lever_af(t, uit.rapport("klistaat", formulier=0, kopies=1, liggend=True), keuze)
        return
