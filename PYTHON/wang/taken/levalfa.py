"""
BH 3 - UITPRINTEN ALF. LIJST LEVERANCIERS (LEVALFA, D52, "-ALAIN - NR.3 - 23/04/92 - MENU.BH").

Zoals regels 810-1330: printerkeuze, dan "ENKEL LEVERANCIERS MET OMZET=2 / ALLE=1"; de leveranciers in
de volgorde van LEVKEY1 (D19, alfabetisch), sleutels die met "z", HEX(FF) of een cijfer beginnen
overgeslagen. Per leverancier 3 regels (naam + filiaal, adres + btw + LLST + omzet vorig/lopend jaar,
lege regel), nieuw blad (HEX(0C)) na 54 regels, kop in breed schrift (HEX(0E)).
WANGprint zoals global5: /k=1 /f=0 /LC. Alleen lezen (D19-kopie in BACKUP).
De exportlijst (regels 4390-4560) en het doorlinken naar INVERKGR (QJ<>0) horen niet bij het menu.
"""
from ..prijzen import wround
from ..gemeen import Rapport, cnv, kies_uitvoer, lever_af, pu, tab, wnum
from ..relaties import dc, relatie
from ..wangbestand import unpack

E0 = 40.3399
P_ = "-#,###,###.##€!"   # P$ bij euro
IMG = ("          ############################## #############################! ###,###,###,### !###### "
       "! ##,###,###.## ! ##,###,###.## !")
BLN01 = 54


def _numeriek(k):
    """NUM(STR(K$,,9))<>0: de sleutel begint met een getal (tel/btw-sleutels)."""
    s = k[:9].decode("latin-1").lstrip(" ")
    if s[:1] in "+-":
        s = s[1:]
    if s[:1] == ".":
        s = s[1:]
    return s[:1].isdigit()


def leveranciers(y0):
    """(K, N$(), S$, P(3), S1(3), S1(4)) in de volgorde van LEVKEY1 (regels 970-1080)."""
    for kb in dc("D19", "LEVKEY1", 6999):
        if not isinstance(kb, (bytes, bytearray)) or kb[:1] in (b"z", b"\xff") or _numeriek(kb):
            continue
        k = unpack(kb[9:12], 6)[0]
        r = relatie(k)
        if r is None:
            continue
        s = list(r["S"])
        c6 = r["C"][6]
        s1 = int(c6 / 10) * 10 ** 9 + s[1]
        s_ = "BE" + cnv(s1, "#,###,###,###")
        if y0 == 2 and s[3] == 0 and s[4] == 0:
            continue
        e3 = r["T2"][2]
        if e3 == 1:  # EURO KOMMA
            s[3], s[4] = s[3] / 100, s[4] / 100
        s1l = list(s)
        if e3 != 1:  # BFR -> EURO (E1 = 1 sinds 2002)
            s1l[3], s1l[4] = wround(s1l[3] / E0, 2), wround(s1l[4] / E0, 2)
        yield r["K"], r["N_ruw"], s_, r["P"][3], s1l[3], s1l[4]


def _t(b):
    return b.decode("latin-1").replace("\xa0", "_").rstrip() if isinstance(b, (bytes, bytearray)) else str(b)


def lijst_druk(d1, y0):
    """Regels 950-1320: het printbestand (Druk) zoals global5 het schrijft (ook voor I:/platters/JJJJ)."""
    from .uitreks5 import Druk
    a = dc("D19", "KLIENTA")
    p_ = P_.replace("\u20ac", "\x80")
    w = Druk()
    b, bln02 = 0, 0
    for k, n, s_, p3, o3, o4 in leveranciers(y0):
        if bln02 == 0 or bln02 >= BLN01:
            if bln02 >= BLN01:
                bln02 = 0
                w.hx("\f")
            b += 1
            w.t("\x0e").p("Alfab lijst leveranciers - ALAIN ")
            w.hx("\n")
            w.p("van levnr :", wnum(a[6]), "tot", wnum(a[7]), " Blz", wnum(b), " Dat: ", wnum(d1))
            w.tab(85).t("LLST F !").tab(94).t(pu(p_, "OMZ VR JR")).tab(110).p(pu(p_, "OMZ LOP JR"))
            w.p()
        w.t(wnum(k)).tab(10).t(_r(n[1])).tab(45).p(_r(n[4]))
        w.p(pu(IMG, _r(n[2]), _r(n[3]), s_, p3, o3, o4))
        w.hx("\n")
        bln02 += 3
    w.hx("\f")
    return w


def _r(b):
    """PRINT/PRINTUSING van een alfavariabele (bytes zoals op de Wang, zonder afsluitende spaties)."""
    return b.decode("latin-1").rstrip(" ") if isinstance(b, (bytes, bytearray)) else str(b).rstrip(" ")


def lijst(d, y0):
    from ..gemeen import WangUit
    d1 = int(d.datum.strftime("%d%m%y"))
    w = WangUit()
    w.stukken = [lijst_druk(d1, y0).tekst().replace("\x80", "\u20ac").replace("\xa0", "_")]
    rap = w.rapport("levalfa", formulier=0, kopies=1, liggend=True)
    return rap


def start(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN ALFABETISCHE LEVERANCIERSLIJST - ALAIN")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        while True:
            t.at(20, 10, 70)
            y0 = t.getal("ENKEL LEVERANCIERS MET OMZET=2 / ALLE=1 (EINDE=0 / ANDERE PRINTER=-1) : ", 2, "2")
            if y0 in (0, "ESC"):
                return
            if isinstance(y0, (int, float)) and y0 < 0:
                break
            if y0 in (1, 2):
                t.at(21, 10, 60).p("EVEN GEDULD ...")
                lever_af(t, lijst(d, y0), keuze)
                return
        # -1 = andere printer: opnieuw kiezen
