"""
BH 5 - UITPRINTEN LEVERANCIERSSTAAT (LEVSTAAT, D52).

Zoals regels 1100-2470: "MET FACTUURDETAILS=2 / NEE=1"; leveranciers in de volgorde van LEVKEY1 (D19),
enkel sleutels die de (hoofdletter-, spatieloze) naam zijn, met saldo S(6)<>0. Per leverancier de
openstaande inkomende facturen (FI2(10), ketting FI1(6) vanaf P(2), D22) verdeeld over 3 maand / 2 maand /
1 maand / lopende maand volgens de ouderdom t.o.v. de datum (30/60/90 dagen, regels 2920-2960), totaal,
controle met het saldo ("SALDO ONJUIST" achteraan de totaallijn, zoals global5 enkel voor de laatste
leverancier). Bladen van 36 (35 met details) en daarna 44 regels.
Afdruk: WANGprint /k=1 /f=0 /LS; het bestand wordt zoals in global5 bewaard als
LEVCR\\<jaar>\\STAAT-ddmmjj-hhmmss.TXT (SERVER2012-kopie). Alleen lezen.
"""
import datetime as dt
import os

from .. import config
from ..gemeen import WangUit, cnv, druk_return, kies_uitvoer, lever_af, pu, pus
from ..prijzen import wround
from ..relaties import dc, ifact, relatie
from ..wangbestand import unpack

E0 = 40.3399
P2_ = (" #####.# ! ################################## ! -###,###.##! -###,###.##! -###,###.##! -###,###.##!-###,###.##"
       "!  ################")
P3_ = ("                                       TOTAAL   -###,###.##! -###,###.##! -###,###.##! -###,###.##!-###,###.##"
       "! ################################")
D2_ = [31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334, 0]
A9 = "*" * 56
A8 = "-" * 56


def _jaar4(f2):
    """DATUM CONVERSIE (3130): DDMMJJ -> DDMMJJJJ."""
    f2 = int(f2)
    return f2 // 100 * 10 ** 4 + (2000 if f2 % 100 < 80 else 1900) + f2 % 100


def _dagnr(f2, d2):
    f3 = f2 // 10 ** 4 % 100 - 1
    basis = (f2 % 10 ** 4 - 1) * 365.2425 + f2 // 10 ** 6
    return basis + d2[f3 - 1] if f3 > 0 else basis


def _naam_sleutel(n1):
    """VERWIJDEREN SPATIES + KLEIN NAAR GROTE LETTERS (3660-3780)."""
    s = n1.rstrip(" ").replace(" ", "")
    return "".join(chr(ord(c) - 32) if 96 < ord(c) < 123 else c for c in s)


def _overslaan(kb):
    """Regels 1430-1450: z, HEX(FF), of een sleutel waarvan de eerste 4 tekens een getal zijn."""
    if kb[:1] in (b"z", b"\xff"):
        return True
    try:
        float(kb[:4].decode("latin-1").strip() or "x")
    except ValueError:
        return False
    return kb[:1] in b"0123456789+-. "


def staat(d1, i1, uit, melding):
    d2 = list(D2_)
    if (d1 % 100) % 4 == 0:
        for i in range(2, 11):
            d2[i] += 1
    d6 = _dagnr(_jaar4(d1), d2)
    bln01 = 35 if i1 == 2 else 36
    bln02 = 0
    t = [0.0] * 6
    x_ = " "
    uit.p(pu("                - ALAIN -    Rekeninguittreksel opgesteld op ##,##,##", d1))
    uit.lf()
    uit.p(A9 + A9)
    uit.lf()
    mt = "€"
    uit.p(pus(P2_, "NR LEV", "LEVERANCIER", mt + "   3 MAAND", mt + "   2 MAAND", mt + "   1 MAAND", mt + "   LOP MND",
              mt + "    TOTAAL"))
    if i1 == 2:
        uit.p(pus(P2_, " ", "FACTUURNR         FACTUURDAT", " ", " ", " ", " ", " "))
    uit.p(A8 + A8)
    uit.p("")
    n_ = [" "] * 30
    for kb in dc("D19", "LEVKEY1", 6999):
        if not isinstance(kb, (bytes, bytearray)) or _overslaan(kb):
            continue
        l4 = unpack(kb[9:12], 6)[0]
        r = relatie(l4)
        if r is None:
            melding(f"VERKEERDE LEVERANCIER : {l4}")
            continue
        n9 = _naam_sleutel(r["N_ruw"][1].decode("latin-1"))
        n2 = kb[:9].decode("latin-1").rstrip(" ") or " "
        if n2 != n9[:len(n2)]:
            continue
        s = list(r["S"])
        if s[6] == 0:
            continue
        n01 = list(r["N_ruw"][1].decode("latin-1").replace("\xa0", "_").ljust(40))
        c4 = r["C"][4]
        z5 = c4 not in (0, 96, 97, 98, 99)
        if z5:
            n01[30:34] = list(f"({c4 if c4 < 10 else ' '}%)")
        n01 = "".join(n01).rstrip()
        if r["P"][2] == 0:
            melding("SALDO <>0 en GEEN FACTUREN OP SCHIJF")
            continue
        e3 = r["T2"][2]
        s1 = s[6] / 100 if e3 == 1 else wround(s[6] / E0, 2)
        k = r["K"]
        b, b1 = [0.0] * 6, [0.0] * 6
        x_ = " "
        p2 = r["P"][2]
        fout = False
        while p2:
            fi = ifact(p2)
            if fi is None or fi[0][5] != int(k):
                melding(f"FACT :{fi[0][1] if fi else p2} BEHOORT NIET AAN DE LEVERANCIERS : {int(l4)}")
                fout = True
                break
            fi1, fi2 = fi
            sb = 0.0
            if fi2[10] != 0:
                e4 = fi1[8] % 10
                sb = fi2[10] / 100 if e4 == 1 else wround(fi2[10] / E0, 2)
                f2 = _jaar4(fi1[2])
                if i1 == 2:
                    n_[0:5] = list(cnv(fi1[1], "#####"))
                    n_[19:27] = list(cnv(fi1[2], "##,##,##"))
                d5 = d6 - _dagnr(f2, d2)
                o = 4 if d5 >= 90 else 3 if d5 >= 60 else 2 if d5 >= 30 else 1
            p2 = fi1[6]
            if sb == 0:
                continue
            if i1 == 2:
                bln03 = 2 if b1[5] == 0 else 1
                if bln02 + bln03 >= bln01:
                    uit.ff()
                    uit.lf(2)
                    bln02, bln01 = 0, 44
                b1[o] = sb
                if b1[5] == 0:
                    uit.p(pus(P2_, k, n01))
                b1[5] += sb
                uit.p(pus(P2_, "  ", "".join(n_), b1[4], b1[3], b1[2], b1[1], b1[5]))
                bln02 += bln03
                b1[o] = 0
            b[o] += sb
        if fout:
            continue
        b[5] = b[1] + b[2] + b[3] + b[4]
        if abs(b[5] - s1) > .01:
            x_ = "SALDO ONJUIST"
        uit.p(pus(P2_, k, n01, b[4], b[3], b[2], b[1], b[5]))
        if i1 == 2:
            uit.lf()
        bln02 += 1 if i1 == 1 else 2
        if bln02 >= bln01:
            uit.ff()
            uit.lf(2)
            bln02, bln01 = 0, 44
        t = [a + c for a, c in zip(t, b)]
    if bln02 + 4 > bln01:
        uit.ff()
        uit.lf(2)
    uit.p(" " * 46 + A8 + A8[:10])
    uit.p("")
    uit.p(pu(P3_, t[4], t[3], t[2], t[1], t[5], x_))
    uit.ff()


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    while True:
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN LEVERANCIERSSTAAT - ALAIN")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        while True:
            t.at(16, 0, 80)
            i1 = t.getal("MET FACTUURDETAILS=2 / NEE=1 (EINDE=0 / ANDERE PRINTER=-1) : ", 2, "1")
            if i1 in (0, "ESC"):
                return
            if isinstance(i1, (int, float)) and (i1 < 0 or i1 in (1, 2)):
                break
        if i1 < 0:
            continue
        t.at(18, 50).p("LEV : ")
        uit = WangUit()
        staat(d1, int(i1), uit, lambda m: druk_return(t, m[:60], 11, 2))
        # ARCHIVEREN PRINT-FILE (5820): J:\LEVCR\<jaar>\STAAT-ddmmjj-hhmmss.TXT
        jaar = str(_jaar4(d1) % 10 ** 4)
        uit.bewaar(os.path.join(config.J_MAP, "LEVCR", jaar, f"STAAT-{d1:06d}-{dt.datetime.now():%H%M%S}.TXT"))
        lever_af(t, uit.rapport("levstaat", formulier=0, kopies=1, liggend="LS"), keuze)
        return
