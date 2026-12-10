"""
BH 39 - FINANCIEEL DAGBOEK (FINDBK, D52, "UITSCHRIJVEN FINANCIEEL DAGBOEK - ALAIN - 'FINDBK' - NR. 39").

Zoals vanuit het menu (A9=0, Q=0): FINBKA0 (even jaar) of FINBKA1 (oneven) op D18 met B(1) jaar,
B(3) eerste vrije lijn, B(4) eerste niet uitgeschreven lijn, B(5) bladzijde, B(6..35) de saldi per
rekening (begin, +, -), B(37) munt. Vanaf B(4) worden de lijnen (D18, sector 24900/25000 +
INT(MOD(A1,1000)/10)) per code uit FINCODE op 1 of 2 regels geschreven; na meer dan 40 regels wordt het
blad afgesloten (B(4), B(5) en de saldi in de werkkopie), het laatste blad krijgt
"BLAD NIET AFGESLOTEN". Daarna de controle van de openstaande saldi van klanten, leveranciers en
onkostenrekeningen tegen het dagboek. Het bezet zetten (B(39)) wordt niet nagebootst. De centralisatie
hoort bij de maandafsluiting (maandafsluiting.py). Het afgedrukte deel wordt zoals in global5 gearchiveerd
als J:\\FINDK\\JJJJ\\FIN-ccccc.TXT (ccccc = eerste bladzijde).
"""
import os

from .. import config
from ..gemeen import WangUit, druk_return, kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter, schrijf_dc
from ..prijzen import wround
from ..relaties import dc, relatie
from ..wangbestand import unpack

E0 = 40.3399
E1 = 1
MT = " €"
P2_ = ("#####!####!##!#####!################!### -##,###,###.##!### -##,###,###.##!### -##,###,###.##"
       "!### -##,###,###.##!### -##,###,###.##!")
P3_ = ("                         OVERDRACHT  ## +###,###,###.##!## +###,###,###.##!## +###,###,###.##"
       "!## +###,###,###.##!## +###,###,###.##!")
A8 = "-" * 66
A9 = "*" * 66
L09 = 40


def _conv(v, van):
    if van == E1:
        return v
    return wround(v / E0, 2) if van == 0 else wround(v * E0, 0)


def _cnv_getal(s):
    """CONVERT alfa TO getal (fout -> 0)."""
    try:
        return int(float(s.strip()))
    except ValueError:
        return 0


class Lijnen:
    def __init__(self, b4):
        self.b4, self.sector, self.w = b4, None, None

    def lijn(self, a1):
        """OPHALEN LIJN FIN. DAGBK (1430-1460): D(1..6)."""
        l7 = int(a1 % 1000) // 10 + self.b4
        if l7 != self.sector:
            self.w, _ = open_platter("D18").waarden(l7)
            self.sector = l7
        return [None] + unpack(self.w[int(a1) % 10], 7, True)


def blad_afsluiting(w, b1):
    """PRINTEN BLAD AFSLUITING (3220)."""
    w.p(A8 + A8)
    for s, d in (("B", 0), ("+", 10), ("-", 20)):
        w.p(pu(P3_, *sum(((f"{k}{s}", b1[5 + k + d]) for k in (1, 3, 5, 7, 9)), ())))
    w.p(pu(P3_, *sum(((f"{k}S", b1[5 + k] + b1[15 + k] + b1[25 + k]) for k in (1, 3, 5, 7, 9)), ())))
    w.lf()
    for s, d in (("B", 0), ("+", 10), ("-", 20)):
        w.p(pu(P3_, *sum(((f"{k}{s}", b1[5 + k + d]) for k in (2, 4, 6, 8, 10)), ())))
    w.p(pu(P3_, *sum(((f"{k}S", b1[5 + k] + b1[15 + k] + b1[25 + k]) for k in (2, 4, 6, 8, 10)), ())))
    w.p(A9 + A9)


def boek(w, b, bewaar, lijnen, codes, a9=0):
    """Regels 1270-2080. b = B() (index 1..40), wordt aangepast. a9 = 1 (maand afsluiten): het laatste blad
    wordt ook afgesloten, zonder "BLAD NIET AFGESLOTEN"."""
    c_, c1_ = codes
    e3 = b[37]
    b1 = list(b)
    for v in range(6, 37):
        b1[v] = _conv(b1[v], e3)
    a1 = b[4]
    while True:  # 1350
        l9 = 0
        w.p("\x0eFINANCIEELDAGBOEK - ALAIN - " + wnum(b[1]) + "       BLADZIJDE:" + wnum(b[5]))
        w.p(A9 + A9)
        w.p("LN NR!DAT !CO! DOK !   OMSCHRIJVING !" + MT + " 1      PRIVAAT !" + MT + " 3     POSTCHEQ !" + MT
            + " 5     FORTIS   !" + MT + " 7      TE GOED !" + MT + "  9    TE BET F !")
        w.p("     !    !DE!  NR !                !" + MT + " 2          KAS !" + MT + " 4    FORT.SP   !" + MT
            + " 6    KBC       !" + MT + " 8    TRANSF.REK!" + MT + " 10    TE BET ON!")
        w.p(A8 + A8)
        while True:  # 1410
            d = lijnen.lijn(a1)
            d[3] = d[3] // 100
            e4 = d[6]
            if e4 == 1:
                d[5] = d[5] / 100
            d1 = _conv(d[5], e4)
            d2 = d[5] if e3 == e4 else (wround(d[5] / E0, 2) if e4 == 0 else wround(d[5] * E0, 0))
            code = int(d[4])
            c2s = c1_[code - 1] if 1 <= code <= 99 else "     "
            c1 = _cnv_getal(c2s[:1])
            c3s, c4s = c2s[:2], c2s[2:5]
            c3 = _cnv_getal(c2s[2:4])
            c2 = ord(c2s[1:2] or " ")
            c4 = ord(c2s[4:5] or " ")
            c5, c6 = (c1 + 1) // 2, (c3 + 1) // 2
            oms = c_[code - 1] if 1 <= code <= 99 else ""
            for cx, cxs, cy, ck in ((c1, c3s, c2, c5), (c3, c4s, c4, c6)):
                if cx < 1:
                    continue
                l9 += 1
                t1s, t1 = [" "] * 6, [0.0] * 6
                t1s[ck], t1[ck] = cxs, d1
                w.p(pu(P2_, d[1], d[3], d[4], d[2], oms, t1s[1], t1[1], t1s[2], t1[2], t1s[3], t1[3], t1s[4],
                       t1[4], t1s[5], t1[5]))
                k = cx + (25 if cy == 45 else 15)
                tk = -1 if cy == 45 else 1
                b[k] = round(b[k] + tk * d2, 2)
                b1[k] = round(b1[k] + tk * d1, 2)
            a8 = 0
            a1 += 1
            if a1 == b[3]:
                if a9:  # 1920-1990: laatste lijn bij het afsluiten van de maand: blad afsluiten
                    a8 = 1
                    b[4], b[5] = a1, b[5] + 1
                    bewaar(b)
                break
            a8 = 1
            if l9 > L09:
                b[4], b[5] = a1, b[5] + 1
                bewaar(b)
                break
        blad_afsluiting(w, b1)
        if a8 == 0 or b[4] == b[3]:
            if a8:
                w.ff()
            if a9 == 1:
                return
            w.p("BLAD NIET AFGESLOTEN")
            w.ff()
            return
        w.ff()


def saldi(t, b):
    """Controle op openstaande saldi (2130-2550): (T klanten, T1 leveranciers, T2 onkosten, E2)."""
    a = dc("D19", "KLIENTA")
    e3 = b[37]
    tot, e2 = [0.0, 0.0, 0.0], e3
    for n, (v, tot_) in enumerate(((1, a[4]), (a[6], a[8]), (a[9], a[11]))):
        for i in range(int(v), int(tot_) + 1):
            if i % 100 == 0:
                t.at(18 + n, 50, 10).p(wnum(i))
            r = relatie(i)
            if r is None:
                continue
            s6 = r["S"][6]
            e2 = r["T2"][2]
            if e2 == 1:
                s6 = s6 / 100
            if e2 != e3:
                s6 = wround(s6 / E0, 2) if e2 == 0 else wround(s6 * E0, 0)
            tot[n] += s6
    return [round(x, 2) for x in tot], e2


def verschillen(t, keuze_printer, d1, b, b1, tot, e2):
    """UITPRINTEN VAN VERSCHILLEN (3410): geeft de regels; op het scherm of naar de afdruk."""
    def zone(s):
        return s + " " * (-len(s) % 16)

    tt = [x if e2 == E1 else (wround(x / E0, 2) if e2 == 0 else wround(x * E0, 0)) for x in tot]
    regels = []
    eerste = zone(wnum(d1))
    for n, (k, naam) in enumerate(((12, "SALDO KLIENTEN - ALAIN - O.K."), (14, "SALDO LEVERANCIERS - ALAIN - O.K."),
                                   (15, "SALDO ONKOSTENREK. - ALAIN - O.K."))):
        finb = b1[k] + b1[k + 10] + b1[k + 20]
        if round(tot[n], 2) == round(b[k] + b[k + 10] + b[k + 20], 2):
            s = naam
        else:
            s = zone("T=" + wnum(tt[n])) + zone("FINB=" + wnum(round(finb, 2))) + "VERSCHIL:" + wnum(round(finb - tt[n], 2))
        regels.append((eerste if n == 0 else "") + s)
    return regels


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    t.cls()
    t.at(0, 2).p("FINANCIEEL DAGBOEK - ALAIN -")
    keuze = kies_uitvoer(t, 2, 30)
    if keuze == 0:
        return
    while True:
        t.at(10, 0, 80)
        y = t.getal("PRINTER FINANCIEEL DAGBOEK (RETURN=OK /EINDE=0 /ANDERE PRINTER=-1) : ", 2, "2")
        if y in (0, "ESC"):
            return
        if isinstance(y, (int, float)) and y < 0:
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            continue
        if isinstance(y, (int, float)):
            break
    b4s, b4 = ("FINBKA0", 24900) if d1 % 10 % 2 == 0 else ("FINBKA1", 25000)
    b = [None] + [float(x) for x in dc("D18", b4s)[:40]]
    if not (int(b[1]) % 100 == d1 % 100 and b[5] > 0):
        druk_return(t, "fout in jaartal", 20, 0)
        return
    w = WangUit()
    c0 = int(b[5])
    if b[3] - b[4] > 0:
        w_codes = dc("D18", "FINCODE")
        codes = ([x.decode("latin-1") for x in w_codes[:99]], [x.decode("latin-1") for x in w_codes[99:198]])
        boek(w, b, lambda b_: schrijf_dc("D18", b4s, [float(x) for x in b_[1:41]], "FINDBK " + b4s),
             Lijnen(b4), codes)
        tot, e2 = saldi(t, b)
        b1 = [None] + [_conv(x, b[37]) if 6 <= i <= 36 else x for i, x in enumerate(b[1:], 1)]
        if any(abs(tot[n] - (b[k] + b[k + 10] + b[k + 20])) > .1 for n, k in enumerate((12, 14, 15))):
            t.cls()
            t.at(2, 10).p("UITPRINTEN FINANCIEEL DAGBOEK - ALAIN - ")
            t.at(10, 10)
            yv = t.getal("VERSCHIL IN FINANCIEEL DAGBOEK ---- SCHERM =RETURN / 1 =PRINTER : ", 2, "0")
            regels = verschillen(t, yv == 1, d1, b, b1, tot, e2)
            if yv == 1:
                for r in regels:
                    w.p(r)
                w.lf()
                w.ff()
            else:
                for n, r in enumerate(regels):
                    t.at(12 + n, 0, 80).p(r[:80])
                t.at(16, 0, 80)
                t.invoer("DRUK RETURN : ", 1)
        # AFSLUITEN PRINTFILE (5930) -> ARCHIVEREN PRINT-FILE (6050): J:\FINDK\JJJJ\FIN-ccccc.TXT
        jj = d1 % 100
        w.bewaar(os.path.join(config.J_MAP, "FINDK", f"{2000 + jj if jj < 80 else 1900 + jj:04d}", f"FIN-{c0:05d}.TXT"))
    else:
        w.p("FIN. DAGBOEK VOLLEDIG UITGESCHREVEN")
    lever_af(t, w.rapport("findbk", formulier=0, kopies=1, liggend=True), keuze)
