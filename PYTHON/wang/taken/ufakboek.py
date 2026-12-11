"""
BH 38 - UITGAAND FACTUURBOEK (UFAKBOEK, D52, "OPMAKEN UITGAAND FAKTUURBOEK - ALAIN - 'UFAKBOEK' - NR. 38").

Zoals vanuit het menu, job "FACTUURBOEK PRINTEN" (RETURN, A9=0): het maandbestand UFAKAmmj op D23
(U(1..20) maandtotalen, U(25) munt, U(26) bladzijde (negatief = maand afgesloten), U(27) eerste nog niet
geboekte factuur, MOD(U(28),10^5) = eerste vrije factuur) wordt gelezen; vanaf U(27) komen de
uitgaande facturen (D23, nieuwe structuur) per btw-code op bladen van 40 facturen. Een vol blad wordt
afgesloten en U() (zoals DATA SAVE DC) in de werkkopie bewaard; het laatste blad krijgt
"MAAND NIET AFGESLOTEN". Daarna (AANMAKEN PDF FACTUREN, 7580) wordt van elke nieuwe factuur
J:\\UITGFACT\\UFCnnnnn.TXT met WANGprint /f=5 een PDF in UITGFACT\\PDF gemaakt en KLIENTA A1(51) bijgewerkt.
BTW-proefaangifte (2) en maand afsluiten (1) starten de keten van de maandafsluiting (maandafsluiting.py).
"""
import os
import subprocess
import sys

from .. import afdruk, config
from ..gemeen import WangUit, druk_return, kies_uitvoer, lever_af, pu, tab, wnum
from ..platters import schrijf_dc
from ..prijzen import wround
from ..relaties import dc, relatie, ufact

E0 = 40.3399
E1 = 1
C1 = ["JANUARI", "FEBRUARI", "MAART", "APRIL", "MEI", "JUNI", "JULI", "AUGUSTUS", "SEPTEMBER", "OCTOBER",
      "NOVEMBER", "DECEMBER"]
P2_ = ("######!#####!####################!-#,###,###.##!-#,###,###.##!-#,###,###.##!-#,###,###.##!-#,###,###.##"
       "!-#,###,###.##!-#,###,###.##!-#,###,###.##!-#,###,###.##!-##,###.##!")
P3_ = ("!-#,###,###.##!-#,###,###.##!-#,###,###.##!-#,###,###.##!-#,###,###.##!-#,###,###.##!-#,###,###.##"
       "!-#,###,###.##!-#,###,###.##!-##,###.##!")
A8 = "-" * 57
A9 = "*" * 57
L09 = 40


class Fout(Exception):
    pass


def bestandsnaam(d1):
    m = int(d1) // 100 % 100
    return "UFAKA" + f"{m * 10 + int(d1) % 10:03d}"


def _b9(f2):
    jj = int(f2) % 100
    jaar = 2000 + jj if jj < 80 else 1900 + jj
    return 2 if jaar * 100 + int(f2) // 100 % 100 < 199601 else 1


def _btw():
    w = dc("D11", "NBTWCD")
    v = [x for x in w if isinstance(x, float)][:50]
    v[36] = .08  # B9(37)=.08
    t = [x.decode("latin-1") for x in w if isinstance(x, (bytes, bytearray))][:50]
    return v, [x[:10].ljust(10) for x in t]


def _p3(u, a, laatste=None):
    """De 10 bedragen van een totaallijn (a = 0: gewone, a = 10: creditnota's)."""
    return (u[a + 1], u[a + 7], u[a + 2], u[a + 3], u[a + 4], u[a + 6], u[a + 5], u[a + 8], u[a + 9],
            u[laatste or a + 10])


def factuur(nr, e3, btw, e6):
    """OPHALEN (6670), MUNTCD (6850), BEREKENEN (7140) en PRINTEN FACTUURLIJN (7490)."""
    fu = ufact(nr)
    if fu is None:
        raise Fout(f"FOUT BIJ OPHALEN FACTUUR {nr}")
    fu1, fu2 = fu
    e4 = fu1[9] % 10
    fu2 = list(fu2)
    if e4 == 1:  # EURO KOMMA
        e6 = 2
        for u in (1, 2, 3, 6):
            fu2[u] = fu2[u] / 100
    b9 = _b9(fu1[2])
    f001, f7 = fu1[1], fu1[5]
    fu3, fu4 = list(fu2), list(fu2)
    if e4 != E1:
        for u in (1, 2, 3, 6):
            fu3[u] = wround(fu3[u] / E0, 2) if e4 == 0 else wround(fu3[u] * E0, 0)
    if e3 != e4:
        for u in (1, 2, 3, 6):
            fu4[u] = wround(fu4[u] / E0, 2) if e4 == 0 else wround(fu4[u] * E0, 0)
    r = relatie(f7)
    n1 = (r["N_ruw"][1][:21].decode("latin-1") if r else "").ljust(21)
    c1, c2, c3 = fu1[8] // 10 ** 5 % 10, fu1[8] // 10 ** 4 % 10, fu1[8] // 10 ** 3 % 10
    if (c1 == c2 and c1) or (c1 == c3 and c1) or (c2 == c3 and c2):
        raise Fout(f"2 ZELFDE BTW CODEN IN FACTUUR NR:{wnum(f001)}")
    g, g1 = [0.0] * 10, [0.0] * 10
    for k, c in ((1, c1), (2, c2), (3, c3)):
        if c:
            g1[c], g[c] = fu3[k], fu4[k]

    def tar(c):
        return btw[(b9 - 1) * 10 + c - 1]

    b = sum(wround(fu3[k] * tar(c), e6) for k, c in ((1, c1), (2, c2), (3, c3)) if c)
    f = fu3[1] + fu3[2] + fu3[3] + b
    b1 = sum(wround(fu4[k] * tar(c), e6) for k, c in ((1, c1), (2, c2), (3, c3)) if c)
    f00 = fu4[1] + fu4[2] + fu4[3] + b1
    b0 = b2 = 0
    cn = fu3[1] + fu3[2] + fu3[3] < 0
    if cn:
        n1 = n1[:18] + "CN" + n1[20:]
    lijn = pu(P2_, fu1[2], fu1[1], n1, f, g1[6], g1[1], g1[2], g1[3], g1[5], g1[4], g1[8], b, b0)
    return {"f001": f001, "lijn": lijn, "i0": 10 if cn else 0, "e6": e6,
            "t1": [f, g1[1], g1[2], g1[3], g1[4], g1[5], g1[6], g1[8], b, b0],
            "t": [f00, g[1], g[2], g[3], g[4], g[5], g[6], g[8], b1, b2]}


def boek(w, u, d1, bewaar, a9=0):
    """Regels 1440-2450. u = U() (index 1..28), wordt aangepast. Geeft None of een foutmelding.
    a9 = 1 (maand afsluiten): na de laatste factuur wordt de volgende maand geopend (UFAKA met U2(25)=1,
    U2(26) volgende bladzijde, U2(27) eerste factuur, U2(28)=U(28)) en de maand afgesloten (U(26) negatief);
    a9 = 2 (proefaangifte): zoals vanuit het menu, "MAAND NIET AFGESLOTEN"."""
    m = int(d1) // 100 % 100
    f0 = int(u[28] % 10 ** 5)
    e3 = u[25]
    u1 = list(u)
    if e3 != E1:
        for v in range(1, 25):
            u1[v] = wround(u1[v] / E0, 2) if e3 == 0 else wround(u1[v] * E0, 0)
    btw, b9t = _btw()
    b9 = _b9(d1)
    t1s = [None] + ["€  " + b9t[(b9 - 1) * 10 + v - 1] for v in range(1, 9)]
    e6 = 0
    while True:
        t, t1 = [0.0] * 21, [0.0] * 21
        a8 = 3
        n6 = u[27]
        w.p("\x0eUITGAAND FACTUURBOEK - ALAIN -  MAAND:" + C1[m - 1] + "    bladzijde:" + wnum(u[26]))
        w.p("\x1b!\x01\x1b!\x01" + A9 * 3)
        w.lf()
        w.p(pu(P2_, " DATUM", "FACNR", "NAAM", "€  TOT FACT", t1s[6], t1s[1], t1s[2], t1s[3], t1s[5], t1s[4], t1s[8],
               "€   BTW", "€  TAX"))
        w.p(A8 * 3)
        w.lf()
        w.p(tab("", 22) + "OVERDRACHT:" + pu(P3_, *_p3(u1, 0)))
        w.p(tab("", 19) + "CN OVERDRACHT:" + pu(P3_, *_p3(u1, 10)))
        w.p(A8 * 3)
        w.lf()
        while True:
            fa = factuur(int(u[27]), e3, btw, e6)
            e6 = fa["e6"]
            w.p(fa["lijn"])
            for k in range(10):
                t1[fa["i0"] + k + 1] += fa["t1"][k]
                t[fa["i0"] + k + 1] += fa["t"][k]
            u[27] += 1
            if fa["f001"] + 1 >= f0:
                a8 = a9  # A8=A9
                if a8 == 1:  # OPENEN FILE VOLGENDE MAAND (2120-2170)
                    u2 = [0.0] * 28
                    u2[24] = 1.0
                    u2[25] = u[26] + 1 if m < 12 else 1.0
                    u[26] = -u[26]
                    u2[26], u2[27] = float(f0), u[28]
                    j = int(d1) % 10
                    m1, j1 = (m + 1, j) if m < 12 else (1, j + 1 if j < 9 else 0)
                    naam = f"UFAKA{m1 * 10 + j1:03d}"
                    schrijf_dc("D23", naam, u2, "UFAKBOEK afsluiten: " + naam)
                break
            if fa["f001"] - n6 == L09:
                break
        w.p(A8 * 3)
        w.lf()
        w.p(tab("", 21) + "TOTAAL BLAD:" + pu(P3_, *_p3(t1, 0)))
        w.p(tab("", 18) + "CN TOTAAL BLAD:" + pu(P3_, *_p3(t1, 10)))
        for k in range(1, 21):
            u[k] = round(u[k] + t[k], 2)
            u1[k] = round(u1[k] + t1[k], 2)
        w.p(A8 * 3)
        w.lf()
        w.p(tab("", 19) + "TOTAAL MAAND :" + pu(P3_, *_p3(u1, 0)))
        w.p(tab("", 16) + "CN TOTAAL MAAND :" + pu(P3_, *_p3(u1, 10, laatste=10)))  # (sic) U1(10)
        w.lf()
        w.p(A9 * 3)
        u[26] = u[26] - 1 if u[26] < 0 else u[26] + 1
        if a8 in (0, 2):
            w.p("MAAND NIET AFGESLOTEN")
            w.p("\x1b!\x00")
            w.ff()
            return None
        bewaar(u)
        w.p("\x1b!\x00")
        w.ff()
        if a8 == 1:
            return None


def pdf_facturen(t, f0):
    """AANMAKEN PDF FACTUREN (7580): UFCnnnnn.TXT -> UITGFACT\\PDF\\UFCnnnnn.pdf, daarna KLIENTA A1(51)."""
    a1 = list(dc("D19", "KLIENTA"))
    sf0, sf1 = int(a1[50]) + 1, int(f0) - 1
    if sf1 < sf0:
        return
    bron_map = config.server_pad("UITGFACT")
    doel_map = os.path.join(bron_map, "PDF")
    os.makedirs(doel_map, exist_ok=True)
    py = sys.executable.replace("pythonw.exe", "python.exe")
    wp = afdruk.wangprint_py()
    for f01 in range(sf0, sf1 + 1):
        bron = os.path.join(bron_map, f"UFC{f01:5d}.TXT")
        doel = os.path.join(doel_map, f"UFC{f01:5d}.pdf")
        try:
            if os.path.exists(doel):
                os.remove(doel)
            subprocess.run([py, wp, bron, "/k=1", "/f=5", f"/pdf={doel}"], cwd=os.path.dirname(wp), timeout=120,
                           check=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError):
            druk_return(t, f"Fout bij aanmaken pdf bestand {wnum(f01)}", 20, 0)
        t.at(16, 10, 60).p("FACTUUR : " + wnum(f01) + " is afgewerkt")
    a1[50] = float(sf1)
    schrijf_dc("D19", "KLIENTA", a1, "UFAKBOEK A1(51)")


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    m = d1 // 100 % 100
    if dc("D19", "KOSTFAKA"):
        while True:
            t.at(21, 0, 80)
            y = t.getal("ER ZIJN NOG KOSTEN DOOR TE REKENEN (VERDER = 1 / NEE = 0) : ", 2)
            if isinstance(y, (int, float)):
                break
        if y != 1:
            return
    t.cls()
    t.at(0, 10).p("UITPRINTEN UITGAAND FACTUURBOEK - ALAIN -")
    keuze = kies_uitvoer(t, 2, 30)
    if keuze == 0:
        return
    while True:
        t.at(10, 10).p("FACTUURBOEK PRINTEN = RETURN")
        t.at(11, 10).p("BTW PROEFAANGIFTE   = 2")
        t.at(12, 10).p("MAAND AFSLUITEN     = 1")
        t.at(14, 10).p("EINDE = 0")
        t.at(16, 10, 70)
        a10 = t.getal("WELKE JOB (-1=andere printer): ", 2, "3")
        if a10 in (0, "ESC"):
            return
        if isinstance(a10, (int, float)) and a10 < 0:
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            continue
        if a10 in (1, 2):
            from .maandafsluiting import keten
            if keten(t, d1, int(a10), keuze):
                return
            continue
        if a10 == 3:
            break
    m_ = bestandsnaam(d1)
    try:
        u = [None] + [float(x) for x in dc("D23", m_)[:28]]
    except (KeyError, ValueError, IndexError):
        t.cls()
        druk_return(t, " DEZE MAAND NOG NIET GEOPEND (", 0, 0)
        return
    f0 = int(u[28] % 10 ** 5)
    if u[26] < 1:
        t.at(20, 0, 79)
        t.invoer(f"MAAND {C1[m - 1]} REEDS AFGESLOTEN (0=EINDE ) : ", 2)
        return
    if u[27] >= f0:
        druk_return(t, f"NOG GEEN FACTUUR IN DE MAAND {C1[m - 1]}", 20, 0)
        pdf_facturen(t, f0)
        return
    w = WangUit()
    try:
        fout = boek(w, u, d1, lambda u_: schrijf_dc("D23", m_, [float(x) for x in u_[1:29]], "UFAKBOEK " + m_))
    except Fout as e:
        fout = str(e)
    if fout:
        druk_return(t, fout, 20, 0)
    pdf_facturen(t, f0)
    lever_af(t, w.rapport("ufakboek", formulier=0, kopies=1, liggend=True), keuze)
