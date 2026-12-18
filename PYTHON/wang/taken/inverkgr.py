r"""
Taak 27 - VOORTVERKOPERS (INVERKGR, D52, "VERKOOPCIJFERS VOORTVERKOPERS").

Omgezet (alleen lezen, uit de kopie):
  2 = PRINTEN ARTIKEL GROEPEN (VERKGR op D18, 98 groepen: tekst + lijstnrs)
  4 = PRINTEN ZAKENCIJFER per voortverkoper (C(7) eindigt op 1, omzet >= 1240 tenzij 1 klant):
      verkoopfile A#nnnnn op D14 (98 x vorig/lopend jaar/prijscode), met of zonder prijscoeff.
  5 = LIJST KLANTEN MET FILE POINTER (C(7) eindigt op 1, omzet vorig/huidig jaar)
  8 = LIJST VOORTVERK. ZONDER FILE POINTER (voortverkoper K.5 met C(7) <> 1)
Schrijvend, op de WERKKOPIE (PYTHON\werkkopie\verkoop): 1 artikelgroepen inbrengen (VERKGR.json),
3 verkopen inbrengen bij klant (A#nnnnn.json, bedrag bij te voegen lopend jaar + prijscoeff, zet de
pointer C(7)=1 in pointers.json), 6 wissen jaargegevens even/oneven jaar bij alle voortverkopers,
9 wissen verkoopfile + pointer bij een voortverkoper, 10 prijscoeff bij klant (onze stockartikels: standaard,
per groep, of van een referentieklant).
Lezend: 7 omzet klanten met pointer volgens verkoopgroep (max 7 groepen, vorig/huidig jaar, % t.o.v. vorig
jaar a rato van de dag van het jaar).
Kortingsfiles per klant voor '0000'-artikels (A##nnnnn op D14: blokken van 99 x (groep 4 tek, cd1, cd2, cd3);
A##00000 = standaard), werkkopie A##nnnnn.json:
 10 ook voor '0000' (speciale file aanmaken uit A##00000, standaard / per groep / van referentieklant),
 11 A##-files aanpassen aan KORTGRP2 (D95): verdwenen groepen schrappen, nieuwe bijvoegen (standaard = VK-code 3),
    afwijkende codes aanpassen,
 12 printen kortingscodes (KORTGRP2 gesorteerd, of per klant / KNX-klanten / alle / reeks, alles of afwijkend),
 13 1 kortingsgroep aanpassen bij alle KNX-klanten (standaard, andere standaardgroep of andere groep bij de klant),
 14 KNX-gegevens: klantnrs (KNXKLANT) en kortingsgroepen (KNXGRP), werkkopie knx.json.
"""
import datetime as dt
import json
import os

from ..config import WERK, schrijf_json

from ..gemeen import COND_AAN, Rapport, druk_return, kies_uitvoer, lever_af, pu
from ..relaties import dc
from ..wangbestand import unpack
from . import zoekkl5 as Z5

P02 = "#####.######### ######################### ######################### ######################### -#,###,###.##! -#,###,###.## ##"
P3 = " ## #################### ######### -###,###.##  -###,###.## ##.###!## #################### ######### -###,###.##  -###,###.## ##.###"
P4 = " ## #################### #########  -###,###.##  -###,###.## !## #################### #########  -###,###.##  -###,###.##"
S0 = 1240
MT = "\x80"
L0 = "-" * 63


MAP = os.path.join(WERK, "verkoop")
A0 = [0.0] * 19 + [9.03] * 79  # standaard prijscode per groep (DATA 330-370: groepen 20-98 = 9.03 = P3)


def _lees(naam, standaard=None):
    try:
        with open(os.path.join(MAP, naam), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return standaard


def _schrijf(d, naam, inhoud, log):
    os.makedirs(MAP, exist_ok=True)
    with d.lock, d.schrijfslot():
        schrijf_json(os.path.join(MAP, naam), inhoud)
        d.log(log)


def groepen():
    w = _lees("VERKGR.json")
    if w:
        return w
    return [b.decode("latin-1") if isinstance(b, bytes) else str(b) for b in dc("D18", "VERKGR", 98)]


def pointer(k):
    """C(7) mod 10 van de klant, met de werkkopie (pointers.json) voorrang."""
    p = _lees("pointers.json", {})
    return p.get(str(k["K7"]), k["C"][7] % 10)


def verkoopfile(k7):
    w = _lees(f"A#{k7:05d}.json", False)
    if w is None:
        return None  # gewist in de werkkopie
    if w:
        return w
    try:
        return [[v / 100 for v in unpack(b, 10, True)] for b in dc("D14", f"A#{k7:05d}", 98)]
    except KeyError:
        return None


def _cd(x):
    if int(x) == 9:
        n = int(round(x % 1 * 100))
        return "P" + str(n if 0 <= n <= 6 else 0)
    return "C" + f"{x:.3f}"[:5]


def job2():
    a = groepen()
    r = Rapport("VERKGR")
    for i in range(49):
        g1, g2 = a[i].ljust(35), a[i + 49].ljust(35)
        r.p(pu("  ## ######################### ##########  ## ######################### ##########",
               i + 1, g1[:25], g1[25:35], i + 50, g2[:25], g2[25:35]))
    return r


def _jaren():
    jr = dt.date.today().year % 100
    return jr % 2, 1 - jr % 2  # index vorig, lopend (A8(MOD(jr,2)+1) / A8(2-MOD(jr,2)))


def job4_druk(k2, k3, y9, d1):
    """PRINTEN ZAKENCIJFERS (2820-3360): het printbestand (Druk) zoals global5 het schrijft."""
    from ..gemeen import cnv, pus, wnum
    from .uitreks5 import Druk
    a = groepen()
    iv, il = d1 % 100 % 2, 1 - d1 % 100 % 2
    d = Druk()
    lb1, lb2 = MT + "  VORIG JR ", MT + "  LOP JR  "
    for k1 in range(k2, k3 + 1):
        k = Z5._klant(k1)
        if not k or pointer(k) != 1:
            continue
        s1 = k["S1"]
        if k2 != k3 and s1[3] + s1[4] < S0:
            continue
        v = verkoopfile(k["K7"])
        if v is None:
            continue
        n = [None] + [x.decode("latin-1") if isinstance(x, (bytes, bytearray)) else str(x) for x in k["N"][1:]]
        d.p("VOORTVERKOPERS - ALAIN -", wnum(d1))
        d.hx("\n")
        d.p(pus(P02, k["K"], n[1], n[2], n[3][:25], s1[3], s1[4]))
        d.p(L0 + L0)
        if y9 == 1:
            d.p(pu(P3, "NR", "ARTIKELGROEPEN", "LIJSTNRS", lb1, lb2, "CD", "NR", "ARTIKELGROEPEN", "LIJSTNRS", lb1,
                   lb2, "CD"))
        else:
            d.p(pu(P4, "NR", "ARTIKELGROEPEN", "LIJSTNRS", lb1, lb2, "NR", "ARTIKELGROEPEN", "LIJSTNRS", lb1, lb2))
        d.hx("\n")
        t6 = t7 = 0
        for i in range(49):
            a8, a7 = v[i], v[i + 49]
            g1, g2 = a[i].ljust(35), a[i + 49].ljust(35)
            a5 = [a8[iv], a8[il], a7[iv], a7[il]]
            t6 += a5[0] + a5[2]
            t7 += a5[1] + a5[3]
            if y9 != 1:
                d.p(pu(P4, i + 1, g1[:25], g1[25:35], a5[0], a5[1], i + 50, g2[:25], g2[25:35], a5[2], a5[3]))
                continue
            cd = []
            for x, img in ((a8[2], "#.###"), (a7[2], "#.##")):
                if int(x) == 9:
                    p = int(x % 1 * 100 + 1e-9)
                    cd.append("P" + str(p if 0 <= p <= 6 else 0))
                else:
                    cd.append("C" + cnv(x, img))
            d.p(pu(P3, i + 1, g1[:25], g1[25:35], a5[0], a5[1], cd[0], i + 50, g2[:25], g2[25:35], a5[2], a5[3],
                   cd[1]))
        d.hx("\n")
        if y9 == 1:
            d.p(pu(P3, " ", " ", " ", " ", " ", " ", " ", "TOTALEN :", MT, round(t6, 2), round(t7, 2), " "))
        else:
            d.p(pu(P4, " ", " ", " ", " ", " ", " ", "TOTALEN :", MT, round(t6, 2), round(t7, 2)))
        d.hx("\f")
    return d


def job4(k2, k3, y9, d1=None):
    from ..gemeen import WangUit
    if d1 is None:
        d1 = int(dt.date.today().strftime("%d%m%y"))
    w = WangUit()
    w.stukken = [job4_druk(k2, k3, y9, d1).tekst().replace("\x80", "\u20ac")]
    return w.rapport(f"ZAKENC{k2}")


def job5(k2, k3, met_pointer=True):
    r = Rapport("VOORTVERK" if met_pointer else "VOORTZONDER")
    if met_pointer:
        r.p("LIJST VAN KLIENTEN DHOLLANDER A. MET VERKOOPSGROEPENFILE - ALAIN-")
        r.p("")
        r.p(pu(P02, " ", " ", " ", " ", "E OMZ VR JR", "E OMZ H JR"))
    else:
        r.p("LIJST VAN VOORTVERKOPER KLIENTEN ZONDER VERKOOPSGROEPENFILE - ALAIN- ")
    r.p("")
    t1 = t2 = 0
    for k1 in range(k2, k3 + 1):
        k = Z5._klant(k1)
        if not k:
            continue
        c7 = pointer(k)
        if met_pointer:
            if c7 != 1:
                continue
        elif not (round(k["K"] % 1 * 10) == 5 and c7 != 1):
            continue
        s1 = k["S1"]
        r.p(pu(P02, k["K"], k["N"][1], k["N"][2], k["N"][3][:25], s1[3], s1[4]))
        t1 += s1[3]
        t2 += s1[4]
    r.p("")
    if met_pointer:
        r.p(pu(P02, "TOTAAL", " ", " ", " ", t1, t2))
    return r


def _klant_ok(t, rij=5):
    t.at(rij, 0, 79)
    k1 = t.getal("KLIENTNR.(EINDE=0) : ", 6, "", leeg=0)
    if not isinstance(k1, int) or not 4500 <= k1 <= 19999:
        return None if k1 in (0, "ESC") else False
    k = Z5._klant(k1)
    if not k:
        t.at(rij + 2, 0, 79).p(f"KLANT {k1} NIET GEVONDEN")
        return False
    t.wis_rijen(rij + 5, rij + 9)
    t.at(rij + 5, 0).p(f"{k['K']}  {k['N'][1]}")
    t.at(rij + 6, 8).p(k["N"][2]).at(rij + 6, 50).p(f"VERKGR CD  : {pointer(k)}")
    t.at(rij + 7, 8).p(k["N"][3][:29]).at(rij + 7, 50).p(f"Omzet Lop.j: {k['S1'][4]:.2f}")
    t.at(rij + 9, 0, 79)
    if t.getal("KLANT OK (JUIST=RET./ ONJUIST=0) : ", 1, "", leeg=1) != 1:
        return False
    return k


def _zet_pointer(d, k, c7):
    p = _lees("pointers.json", {})
    p[str(k["K7"])] = c7
    _schrijf(d, "pointers.json", p, f"VOORTVERKOPER {k['K7']}: pointer C(7)={c7}")


def job1(t, d):
    a = list(groepen())
    t.cls()
    t.at(2, 10).p("INGEVEN VERKOOPGROEPEN")
    i = 1
    while True:
        t.wis_rijen(5, 9)
        t.at(5, 0)
        x = t.getal("LIJNNR(EINDE=0) : ", 2, str(i), leeg=i)
        if not isinstance(x, int) or not 1 <= x <= 98:
            return
        i = x
        oud = a[i - 1].ljust(35)
        t.at(6, 0)
        tekst = t.invoer("TEKST : ", 25, oud[:25].rstrip())
        t.at(7, 0)
        nrs = t.invoer("LIJSTNRS : ", 10, oud[25:35].rstrip())
        nieuw = (tekst[:25].ljust(25) + nrs[:10].ljust(10))
        if nieuw != oud:
            a[i - 1] = nieuw
            _schrijf(d, "VERKGR.json", a, f"VERKGR lijn {i}: {nieuw.rstrip()}")
        i = i + 1 if i < 98 else 1


def job3(t, d):
    iv, il = _jaren()
    a = groepen()
    while True:
        t.cls()
        t.at(2, 10).p("INGEVEN VERKOPEN")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - verkoopcijfers gaan naar PYTHON\\werkkopie\\verkoop ").omgekeerd(False)
        k = _klant_ok(t)
        if k is None:
            return
        if not k:
            continue
        v = verkoopfile(k["K7"]) or [[0.0, 0.0, A0[i]] for i in range(98)]
        if pointer(k) != 1:
            _zet_pointer(d, k, 1)
        a1 = 1
        while True:
            t.wis_rijen(17, 21)
            t.at(17, 17)
            x = t.getal("GOED CODE NR (EINDE=0) : ", 2, str(a1), leeg=a1)
            if not isinstance(x, int) or not 1 <= x <= 98:
                break
            a1 = x
            t.at(17, 50).p(a[a1 - 1][:29])
            r = v[a1 - 1]
            t.at(19, 0).p(f"{r[il]:.2f}").at(19, 17)
            b2 = t.invoer("BEDRAG BIJ TE VOEGEN (EUR): ", 12).strip().replace(",", ".")
            try:
                b2 = float(b2 or 0)
            except ValueError:
                continue
            t.at(20, 0).p(f"{r[2]}").at(20, 17)
            c = t.invoer("PRIJSCOEFF.: ", 8, f"{r[2]}").strip().replace(",", ".")
            try:
                c = float(c)
            except ValueError:
                c = r[2]
            if b2 or c != r[2]:
                r[il] = round(r[il] + b2, 2)
                r[2] = c
                _schrijf(d, f"A#{k['K7']:05d}.json", v, f"VERKOOPFILE {k['K7']} groep {a1}: +{b2:.2f}, coeff {c}")
            a1 = a1 + 1 if a1 < 98 else 1


def wis_jaar(d, j4, wie=""):
    """WISSEN JAAR GEG. VOORTVERKOPERS: bij elke klant 4500-19999 met pointer 1 kolom j4 (1/2) op nul; een
    ontbrekende verkoopfile wordt aangemaakt met de standaardkortingen A0. Geeft het aantal klanten."""
    n = 0
    for k1 in range(4500, 20000):
        k = Z5._klant(k1)
        if not k or pointer(k) != 1:
            continue
        v = verkoopfile(k["K7"]) or [[0.0, 0.0, A0[i]] for i in range(98)]
        for r in v:
            r[j4 - 1] = 0.0
        _schrijf(d, f"A#{k['K7']:05d}.json", v, f"{wie} VERKOOPFILE {k['K7']}: jaar {j4} gewist".lstrip())
        n += 1
    return n


def job6(t, d):
    t.cls()
    t.at(2, 0).p("WISSEN JAARGEGEVENS ALLE VOORTVERKOPERS")
    t.at(4, 10).p("2 = EVEN JAAR").at(5, 10).p("1 = ONEVEN JAAR").at(7, 10).p("0 = EINDE")
    t.at(10, 10)
    j4 = t.getal("WELKE JOB : ", 1, "", leeg=0)
    if j4 not in (1, 2):
        return
    t.at(12, 10)
    if t.getal(f"GEGEVENS {'ONEVEN' if j4 == 1 else 'EVEN'} JAAR WORDEN GEWIST (JA=1 / NEE=RETURN) : ", 1, "",
               leeg=0) != 1:
        return
    t.at(14, 10).p("BEZIG ...")
    n = wis_jaar(d, j4)
    druk_return(t, f"JAARGEGEVENS GEWIST BIJ {n} VOORTVERKOPERS (WERKKOPIE)", 16, 10)


def job9(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("SCHRAPPEN POINTER EN FILE BIJ VOORTVERKOPERS")
        k = _klant_ok(t)
        if k is None:
            return
        if not k:
            continue
        if pointer(k) != 1:
            druk_return(t, f"KLIENT: {k['K7']} HEEFT GEEN POINTER", 20, 0)
            continue
        _schrijf(d, f"A#{k['K7']:05d}.json", None, f"VERKOOPFILE {k['K7']}: gewist")
        _zet_pointer(d, k, 0)
        druk_return(t, f"POINTER EN VERKOOPFILE {k['K7']} GESCHRAPT (WERKKOPIE)", 20, 0)


def _coef_tekst(c):
    if int(c) == 9:
        n = round(c % 1 * 100)
        return f"P{n if 1 <= n <= 6 else 1}"
    return f"{c:.3f}"


def job10(t, d):
    a = groepen()
    while True:
        t.cls()
        t.at(2, 0).p("AANPASSEN PRIJSCOEFFICIENT PER VOORTVERKOPER")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\verkoop ").omgekeerd(False)
        k = _klant_ok(t, 4)
        if k is None:
            return
        if not k:
            continue
        if pointer(k) != 1:
            druk_return(t, f"KLIENT: {k['K7']} HEEFT GEEN POINTER", 20, 0)
            continue
        v = verkoopfile(k["K7"]) or [[0.0, 0.0, A0[i]] for i in range(98)]
        t.at(15, 0, 79)
        a04 = t.getal("ONZE PRIJSCOEFF=2 / '0000' PRIJSCOEFF=1 / EINDE=0 : ", 1, "2", leeg=2)
        if a04 == 1:
            job10_0000(t, d, k)
            continue
        if a04 != 2:
            continue
        t.at(16, 0, 79)
        a02 = t.getal("ANDERE KLANT ALS REF.=3 / INGEVEN COEF=2 / STANDAARD COEF=1 / EINDE=0 : ", 1, "2", leeg=2)
        if a02 == 1:
            t.at(17, 0, 79)
            if t.getal("ALLE CODES WORDEN GERESET NAAR STANDAARD WAARDEN (JA=1 / NEE=0) : ", 1, "", leeg=0) != 1:
                continue
            for i in range(19, 98):
                v[i][2] = A0[i]
        elif a02 == 3:
            t.at(17, 0, 79)
            k5 = t.getal("GEEF REFERENTIE KLANTNR (0=EINDE) : ", 6, "", leeg=0)
            ref = verkoopfile(k5) if isinstance(k5, int) and k5 != k["K7"] else None
            if not ref:
                druk_return(t, "Klant heeft geen verkoop file", 20, 0)
                continue
            for i in range(98):
                v[i][2] = ref[i][2]
        elif a02 == 2:
            i = 20
            while True:
                t.wis_rijen(17, 21)
                t.at(17, 0).p(str(i)).at(17, 17)
                x = t.getal("GEEF ARTIKEL GROEP (EINDE=0) : ", 2, str(i), leeg=i)
                if not isinstance(x, int) or not 20 <= x <= 98:
                    break
                i = x
                r = v[i - 1]
                if r[2] == 0:
                    r[2] = A0[i - 1]
                t.at(19, 0).p(f"{a[i - 1][:25]:<38} {_coef_tekst(r[2])}").at(19, 47)
                w = t.invoer("GEEF NIEUWE PRIJSCOEFF: ", 6, _coef_tekst(r[2])).strip().upper().replace(",", ".")
                try:
                    if w.startswith("P"):
                        n = int(w[1:])
                        if 1 <= n <= 6:
                            r[2] = 9 + n / 100
                    elif 0 <= float(w) <= 1.99:
                        r[2] = float(w)
                except ValueError:
                    continue
                i = i + 1 if i < 98 else 20
        else:
            continue
        _schrijf(d, f"A#{k['K7']:05d}.json", v, f"VERKOOPFILE {k['K7']}: prijscoeff (job 10, keuze {a02})")
        rap = Rapport(f"COEF{k['K7']}")
        rap.p(f"PRIJSCOEFF KLANT {k['K7']} {k['N'][1]}")
        for i in range(19, 98):
            if a[i].strip(" .") or v[i][2]:
                rap.p(f"{i + 1:>3} {a[i][:25]:<25} {_coef_tekst(v[i][2])}")
        keuze = kies_uitvoer(t, 21, 0)
        if keuze:
            lever_af(t, rap, keuze)


def job7(t, d):
    a = groepen()
    iv, il = _jaren()
    t.cls()
    t.at(0, 10).p("OMZET KLIENTEN MET POINTER VOLGENS VERK.GROEP")
    t.at(4, 0).p("3 = CIJFERS VORIG & HUIDIG JAAR").at(5, 0).p("2 = VORIG JAAR").at(6, 0).p("1 = HUIDIG JAAR")
    t.at(8, 0)
    a02 = t.getal("WELKE JOB : ", 1, "", leeg=0)
    if a02 not in (1, 2, 3):
        return
    t.at(10, 10)
    a1 = t.getal("IN GROEP = 2 / AFZONDERLIJK = 1 / EINDE = 0 : ", 1, "", leeg=0)
    if a1 == 1:
        gr = []
        t.at(12, 5).p("GROEPSCODES (MAX 7) : ")
        for i in range(7):
            t.at(13, i * 8 + 1)
            x = t.getal("", 2, "", leeg=0)
            if not isinstance(x, int) or x == 0:
                break
            if 1 <= x <= 98:
                gr.append(x)
    elif a1 == 2:
        t.at(12, 10)
        m1 = t.getal("EERSTE EN LAATSTE GROEPSCD (Max 7) : ", 2, "", leeg=0)
        t.at(12, 60)
        m2 = t.getal("", 2, str(m1), leeg=m1)
        if not (isinstance(m1, int) and isinstance(m2, int) and 1 <= m1 <= m2 <= 98 and m2 - m1 < 7):
            return
        gr = list(range(m1, m2 + 1))
    else:
        return
    if not gr:
        return
    t.at(15, 10)
    m3 = t.getal("GEEF MIN EN MAX ZAKENCIJFER (EUR) : ", 9, "", leeg=0)
    t.at(15, 55)
    m4 = t.getal("", 9, "", leeg=0)
    if not isinstance(m3, int) or not isinstance(m4, int):
        return
    m3 = m3 or 1
    if m4 < m3:
        return
    m5 = 2 if a02 == 3 else 1
    t.at(17, 10)
    k2 = t.getal("GEEF ONDER EN BOVENGRENS KLIENTEN : ", 6, "4500", leeg=4500)
    t.at(17, 60)
    k3 = t.getal("", 6, "19999", leeg=19999)
    if not isinstance(k2, int) or not isinstance(k3, int):
        return
    t.at(19, 10).p("BEZIG ...")
    basis = {1: "HUIDIG", 2: "VORIG", 3: "H & V."}[a02]
    dag = d.datum.timetuple().tm_yday if getattr(d, "datum", None) else dt.date.today().timetuple().tm_yday
    rap = Rapport("OMZETGR")
    rap.p(f"LIJST KLIENTEN - ALAIN - MET ZAKENCIJFER(EUR) TUSSEN : {m3} EN {m4}  BASIS {basis}  JAAR"
          f"                OP DAT: {dt.date.today():%d/%m/%y}")
    rap.p("")
    rap.p(COND_AAN + f"{'KLNR':>5} {'KLIENTNAAM':<20}" + "".join(f" {a[g - 1][:21]:<21}" for g in gr) + f" {'LIJNTOTALEN':<21}     %")
    rap.p(" " * 26 + "".join("    Vor.jr   Huid.jr " for _ in range(len(gr) + 1)))
    tot = [0.0] * (2 * len(gr))
    n = 0
    for k1 in range(k2, k3 + 1):
        k = Z5._klant(k1)
        if not k or k["N"][1][:1] == "z" or pointer(k) != 1:
            continue
        v = verkoopfile(k["K7"])
        if not v:
            continue
        rij = []
        for g in gr:
            rij += [v[g - 1][iv], v[g - 1][il]]
        som = (sum(rij[0::2]) if a02 != 1 else 0) + (sum(rij[1::2]) if a02 != 2 else 0)
        if not m3 <= som <= m4 * m5:
            continue
        n += 1
        tot = [x + y for x, y in zip(tot, rij)]
        vj, hj = sum(rij[0::2]), sum(rij[1::2])
        p = hj * 100 / (vj * dag / 365) if vj else 9999
        rap.p(f"{k['K7']:>5} {k['N'][1][:20]:<20}" + "".join(f" {x:9.0f}" + ("" if i % 2 == 0 else " ")
                                                         for i, x in enumerate(rij))
              + f" {vj:9.0f} {hj:9.0f}  {p:5.0f}")
    vj, hj = sum(tot[0::2]), sum(tot[1::2])
    p = hj * 100 / (vj * dag / 365) if vj else 9999
    rap.p("")
    rap.p(f"{'':>5} {'TOTALEN':<20}" + "".join(f" {x:9.0f}" + ("" if i % 2 == 0 else " ")
                                               for i, x in enumerate(tot)) + f" {vj:9.0f} {hj:9.0f}  {p:5.0f}")
    rap.p(f"{n} KLIENTEN")
    keuze = kies_uitvoer(t, 21, 10)
    if keuze:
        lever_af(t, rap, keuze)


# ---------- A##-files ('0000'-kortingscodes per klant) en KNX
def a2_bestand(k7):
    """[[groep, cd1, cd2, cd3], ...] (n x 99), of None."""
    w = _lees(f"A##{k7:05d}.json", False)
    if w is None:
        return None
    if w:
        return w
    try:
        v = dc("D14", f"A##{k7:05d}")
    except KeyError:
        return None
    uit = []
    for b in range(len(v) // 396):
        blok = v[b * 396:(b + 1) * 396]
        for i in range(99):
            n = blok[i].decode("latin-1") if isinstance(blok[i], bytes) else str(blok[i])
            uit.append([n.rstrip() or ".", *blok[99 + i * 3:99 + i * 3 + 3]])
    return uit


def a2_klanten():
    from ..platters import open_platter
    nrs = {int(n[3:]) for n in open_platter("D14").catalogus() if n.startswith("A##") and n[3:].isdigit()}
    if os.path.isdir(MAP):
        for f in os.listdir(MAP):
            if f.startswith("A##") and f.endswith(".json"):
                if _lees(f, False) is None:
                    nrs.discard(int(f[3:8]))
                else:
                    nrs.add(int(f[3:8]))
    nrs.discard(0)
    return sorted(nrs)


def _a2_zoek(a2, groep):
    groep = groep.upper()[:4]
    for r in a2:
        if r[0].upper() == groep:
            return r
    return None


def knx():
    w = _lees("knx.json")
    if w:
        return w
    kl = [int(x) for x in dc("D14", "KNXKLANT")]
    gr = [(x.decode("latin-1") if isinstance(x, bytes) else str(x)).strip() for x in dc("D14", "KNXGRP")]
    return {"klanten": kl, "groepen": gr}


def _kg2():
    from .fileart1 import kortgroepen
    return [g for g in kortgroepen() if g["naam"].strip(" .")]


def _coef_in(t, oud, rij, kol=0):
    t.at(rij, kol, 79 - kol).p(f"{_coef_tekst(oud)}  ")
    w = t.invoer("GEEF NIEUWE PRIJSCOEFF: ", 6, _coef_tekst(oud)).strip().upper().replace(",", ".")
    try:
        if w.startswith("P"):
            n = int(w[1:])
            return 9 + n / 100 if 1 <= n <= 6 else oud
        x = float(w)
        return x if 0 <= x <= 1.99 else oud
    except ValueError:
        return oud


def job10_0000(t, d, k):
    a2 = a2_bestand(k["K7"])
    if a2 is None:
        t.at(17, 0, 79)
        if t.getal("SPECIALE FILE AANMAKEN (JA=1/NEE=0): ", 1, "", leeg=0) != 1:
            return
        a2 = a2_bestand(0)
    t.at(17, 0, 79)
    a02 = t.getal("ANDERE KLANT ALS REF.=3 / INGEVEN COEF=2 / STANDAARD COEF=1 / EINDE=0 : ", 1, "2", leeg=2)
    if a02 == 1:
        t.at(18, 0, 79)
        if t.getal("ALLE CODES WORDEN GERESET NAAR STANDAARD WAARDEN (JA=1 / NEE=0) : ", 1, "", leeg=0) != 1:
            return
        a2 = a2_bestand(0)
    elif a02 == 3:
        t.at(18, 0, 79)
        k5 = t.getal("GEEF REFERENTIE KLANTNR (0=EINDE) : ", 6, "", leeg=0)
        ref = a2_bestand(k5) if isinstance(k5, int) and k5 not in (0, k["K7"]) else None
        if not ref:
            druk_return(t, "Klant heeft geen verkoop file", 20, 0)
            return
        a2 = ref
    elif a02 == 2:
        t.at(1, 50).p("Px    --> PRIJSCODE 1 TOT 6").at(2, 50).p("x.xxx --> PRIJSCOEFFICIENT")
        while True:
            t.wis_rijen(18, 21)
            t.at(18, 17)
            g = t.invoer("GEEF KORTINGSGROEP (EINDE=0) : ", 5).strip().upper()
            if g in ("", "0"):
                break
            r = _a2_zoek(a2, g)
            if not r:
                t.at(19, 0, 79).p(f"KORTINGSGROEP {g} NIET GEVONDEN")
                continue
            r[1] = _coef_in(t, r[1], 20)
    else:
        return
    _schrijf(d, f"A##{k['K7']:05d}.json", a2, f"A##{k['K7']:05d}: '0000'-prijscodes (job 10, keuze {a02})")
    druk_return(t, f"'0000'-PRIJSCODES KLANT {k['K7']} BEWAARD (WERKKOPIE)", 22, 0)


def job11(t, d):
    t.cls()
    t.at(2, 10).p("A##-FILES KLANTEN AANPASSEN")
    t.at(4, 10).p("NIEUWE GROEPEN KORTGRP2 AANVULLEN BIJ KLANT")
    t.at(5, 10).p("VERDWENEN GROEPEN KORTGRP2 SCHRAPPEN BIJ KLANT")
    t.at(6, 10).p("BESTAANDE GROEPEN NAKIJKEN OP VERSCHILLEN")
    t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\verkoop ").omgekeerd(False)
    t.at(10, 10)
    j00 = t.getal("ALLE KLANTEN = 2 / GROEP KLANTEN = 1 / EINDE=0 : ", 1, "", leeg=0)
    if j00 not in (1, 2):
        return
    k2, k3 = 4500, 19999
    if j00 == 1:
        b = _bereik(t)
        if not b:
            return
        k2, k3 = b
    t.at(14, 10)
    wis = t.getal("GROEPEN NIET IN KORTGRP2 SCHRAPPEN (JA=1/NEE=0) : ", 1, "1", leeg=1) == 1
    t.at(15, 10)
    bij = t.getal("GROEPEN VAN KORTGRP2 BIJVOEGEN BIJ KLANT (JA=1/NEE=0) : ", 1, "1", leeg=1) == 1
    t.at(16, 10)
    cd = t.getal("AFWIJKENDE CODES = STANDAARD (CD 3) ZETTEN (JA=1/NEE=0) : ", 1, "0", leeg=0) == 1
    t.at(18, 10).p("BEZIG ...")
    kg = {g["naam"].upper(): g for g in _kg2()}
    rap = Rapport("A2NAZICHT")
    rap.p(f"A##-FILES AANPASSEN AAN KORTGRP2 - {dt.date.today():%d/%m/%y}")
    n_k = 0
    for k7 in a2_klanten():
        if not k2 <= k7 <= k3:
            continue
        a2 = a2_bestand(k7)
        if a2 is None:
            continue
        oud = json.dumps(a2)
        notities = []
        for r in a2:
            if r[0] in (".", ""):
                continue
            g = kg.get(r[0].upper())
            if not g:
                notities.append(f"{r[0]:<5} niet in KORTGRP2" + (" - geschrapt" if wis else ""))
                if wis:
                    r[:] = [".", 0, 0, 0]
            elif r[1] != g["vk"][2]:
                notities.append(f"{r[0]:<5} klant {_coef_tekst(r[1])} / lev {_coef_tekst(g['vk'][2])}"
                                + (" - aangepast" if cd else ""))
                if cd:
                    r[1] = g["vk"][2]
        if bij:
            aanw = {r[0].upper() for r in a2}
            for n, g in kg.items():
                if n not in aanw:
                    vrij = next((r for r in a2 if r[0] in (".", "")), None)
                    if vrij is None:
                        a2.extend([[".", 0, 0, 0] for _ in range(99)])
                        vrij = next(r for r in a2 if r[0] == ".")
                    vrij[:] = [g["naam"], g["vk"][2], 0, 0]
                    notities.append(f"{g['naam']:<5} bijgevoegd ({_coef_tekst(g['vk'][2])})")
        if notities:
            k = Z5._klant(k7)
            rap.p("")
            rap.p(f"{k7:>5} {k['N'][1] if k else ''}")
            for x in notities:
                rap.p("      " + x)
        if json.dumps(a2) != oud:
            _schrijf(d, f"A##{k7:05d}.json", a2, f"A##{k7:05d}: aangepast aan KORTGRP2 (job 11)")
            n_k += 1
    rap.p("")
    rap.p(f"{n_k} KLANTFILES AANGEPAST (WERKKOPIE)")
    t.at(18, 10, 69).p(f"{n_k} KLANTFILES AANGEPAST (WERKKOPIE)")
    keuze = kies_uitvoer(t, 20, 10)
    if keuze:
        lever_af(t, rap, keuze)


def job12(t, d):
    t.cls()
    t.at(0, 10).p("PRINTEN KORTINGSCODES BIJ KLANT")
    t.at(10, 10).p("2 = GESORTEERDE LIJST ALLE STANDAARDCODES")
    t.at(11, 10).p("1 = GESORTEERDE LIJST KORTINGSCODES BIJ KLANT")
    t.at(14, 10)
    j01 = t.getal("WELKE JOB: ", 1, "", leeg=0)
    kg = _kg2()
    if j01 == 2:
        rap = Rapport("KORTGRP2")
        rap.p(f"GESORTEERDE PRIJSGROEPEN VAN 'KORTGRP2'-FILE MET STANDAARD KORTING (CD3) op : {dt.date.today():%d/%m/%y}")
        rap.p("")
        lijn = []
        for g in sorted(kg, key=lambda g: g["naam"]):
            lijn.append(f"{g['naam']:<4} {g['nr']:>4} {_coef_tekst(g['vk'][2]):>6}")
            if len(lijn) == 5:
                rap.p("  |  ".join(lijn))
                lijn = []
        if lijn:
            rap.p("  |  ".join(lijn))
    elif j01 == 1:
        t.at(4, 0, 79)
        y09 = t.getal("GRP KNX=3/ ALLE AFWIJKENDE CD's=2/ ALLE CD's=1/ EINDE=0 : ", 1, "1", leeg=1)
        if y09 not in (1, 2, 3):
            return
        t.at(6, 0, 79)
        j00 = t.getal("KLANTNR / KLANTEN KNX=3 / ALLE KLANTEN=2 / GROEP KLANTEN=1 / EINDE=0 : ", 6, "", leeg=0)
        kx = knx()
        if j00 == 1:
            b = _bereik(t)
            if not b:
                return
            klanten = [k for k in a2_klanten() if b[0] <= k <= b[1]]
        elif j00 == 2:
            klanten = a2_klanten()
        elif j00 == 3:
            klanten = [k for k in kx["klanten"] if k]
        elif isinstance(j00, int) and 4500 <= j00 <= 19999:
            klanten = [j00]
        else:
            return
        std = {g["naam"].upper(): g["vk"][2] for g in kg}
        orde = [g for g in kx["groepen"] if g] if y09 == 3 else sorted(std)
        rap = Rapport("A2CODES")
        rap.p(f"KORTINGSCODES '0000'-ARTIKELS BIJ KLANT - {dt.date.today():%d/%m/%y}"
              + ("  (ALLEEN AFWIJKEND VAN STANDAARD CD3)" if y09 == 2 else ""))
        for k7 in klanten:
            a2 = a2_bestand(k7)
            if not a2:
                continue
            per = {r[0].upper(): r[1] for r in a2 if r[0] not in (".", "")}
            lijn = []
            for g in orde:
                c = per.get(g.upper())
                if c is None or (y09 == 2 and c == std.get(g.upper())):
                    continue
                lijn.append(f"{g:<4} {_coef_tekst(c):>6}")
            if not lijn:
                continue
            k = Z5._klant(k7)
            rap.p("")
            rap.p(f"{k7:>5} {k['N'][1] if k else ''}")
            for i in range(0, len(lijn), 6):
                rap.p("      " + "  ".join(lijn[i:i + 6]))
    else:
        return
    keuze = kies_uitvoer(t, 18, 10)
    if keuze:
        lever_af(t, rap, keuze)


def job13(t, d):
    t.cls()
    t.at(2, 10).p("1 CODE IN A##-FILES KLANTEN KNX AANPASSEN")
    t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\verkoop ").omgekeerd(False)
    std = a2_bestand(0)
    t.at(6, 10)
    g = t.invoer("GEEF TE WIJZIGEN KORTINGSGROEP (EINDE=0) : ", 5).strip().upper()
    if g in ("", "0"):
        return
    rs = _a2_zoek(std, g)
    if not rs:
        druk_return(t, f"KORTINGSGROEP: {g} NIET GEVONDEN IN A##00000 FILE", 19, 0)
        return
    t.at(8, 10).p("3 = STANDAARD KORTING").at(9, 10).p("2 = ANDERE STANDAARD KORTINGGROEP REFERENTIE")
    t.at(10, 10).p("1 = ANDERE KORTINGSGROEP BIJ KLANT ALS REFERENTIE")
    t.at(13, 10)
    j03 = t.getal("WELKE JOB:", 1, "", leeg=0)
    if j03 not in (1, 2, 3):
        return
    ref = None
    if j03 in (1, 2):
        t.at(16, 10)
        ref = t.invoer("GEEF REFERENTIE KORTINGSGROEP (EINDE=0) : ", 5).strip().upper()
        if ref in ("", "0", g):
            return
        if j03 == 2:
            r2 = _a2_zoek(std, ref)
            if not r2:
                druk_return(t, f"KORTINGSGROEP: {ref} NIET GEVONDEN IN A##00000 FILE", 19, 0)
                return
            nieuw_std = r2[1:4]
    t.at(18, 10).p("BEZIG ...")
    rap = Rapport("KNXCODE")
    rap.p(f"KORTINGSGROEP {g} AANGEPAST BIJ KNX-KLANTEN - {dt.date.today():%d/%m/%y}")
    n = 0
    for k7 in [k for k in knx()["klanten"] if k]:
        k = Z5._klant(k7)
        a2 = a2_bestand(k7) if k and pointer(k) == 1 else None
        naam = k["N"][1] if k else ""
        if a2 is None:
            rap.p(f"{k7:>5} {naam:<30} GEEN A##-FILE - niet gewijzigd")
            continue
        rk = _a2_zoek(a2, g)
        if not rk:
            rap.p(f"{k7:>5} {naam:<30} GROEP {g} NIET BIJ KLANT - niet gewijzigd")
            continue
        if j03 == 3:
            nw = rs[1:4]
        elif j03 == 2:
            nw = nieuw_std
        else:
            rr = _a2_zoek(a2, ref)
            if not rr:
                rap.p(f"{k7:>5} {naam:<30} GROEP {ref} NIET BIJ KLANT - niet gewijzigd")
                continue
            nw = rr[1:4]
        if list(rk[1:4]) == list(nw):
            continue
        rap.p(f"{k7:>5} {naam:<30} {_coef_tekst(rk[1])} -> {_coef_tekst(nw[0])}")
        rk[1:4] = list(nw)
        _schrijf(d, f"A##{k7:05d}.json", a2, f"A##{k7:05d}: groep {g} aangepast (job 13)")
        n += 1
    rap.p(f"{n} KLANTEN AANGEPAST (WERKKOPIE)")
    t.at(18, 10, 69).p(f"{n} KLANTEN AANGEPAST (WERKKOPIE)")
    keuze = kies_uitvoer(t, 20, 10)
    if keuze:
        lever_af(t, rap, keuze)


def job14(t, d):
    while True:
        kx = knx()
        t.cls()
        t.at(0, 10).p("KNX GEGEVENS")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - PYTHON\\werkkopie\\verkoop\\knx.json ").omgekeerd(False)
        t.at(4, 10).p("2 = KNX KLANTNRS").at(5, 10).p("1 = KNX KORTINGGROEPEN")
        t.at(7, 10)
        job0 = t.getal("WELKE JOB(0=EINDE): ", 1, "", leeg=0)
        if job0 not in (1, 2):
            return
        sl, maxi, titel = ("klanten", 100, "KNX KLANTNRS (MAX 100)") if job0 == 2 else ("groepen", 40,
                                                                                    "KNX KORTINGSGROEPEN (MAX 40)")
        while True:
            lst = kx[sl]
            t.cls()
            t.at(0, 10).p(titel)
            t.at(4, 10).p("3 = PRINTEN").at(5, 10).p("2 = WIJZIGEN / WISSEN").at(6, 10).p("1 = NIEUW INBRENGEN")
            t.at(8, 10)
            job1 = t.getal("WELKE JOB(0=EINDE): ", 1, "", leeg=0)
            if job1 not in (1, 2, 3):
                break
            if job1 == 3:
                rap = Rapport("KNX" + sl.upper())
                rap.p(f"{titel} - OP DATUM: {dt.date.today():%d/%m/%y}")
                for i, x in enumerate(lst, 1):
                    if x:
                        k = Z5._klant(x) if sl == "klanten" else None
                        rap.p(f"{i:>3} ! {x!s:>5} ! {k['N'][1] if k else ''}")
                keuze = kies_uitvoer(t, 18, 10)
                if keuze:
                    lever_af(t, rap, keuze)
                continue
            t.at(12, 10, 69)
            w = t.invoer("GEEF KLANTNR: " if sl == "klanten" else "GEEF GROEP: ", 6).strip().upper()
            if w in ("", "0"):
                continue
            if sl == "klanten":
                if not w.isdigit() or not 4500 <= int(w) <= 19999:
                    continue
                w = int(w)
                k = Z5._klant(w)
                t.at(14, 10).p(f"{w} {k['N'][1] if k else 'ONBEKENDE KLANT'}")
            if job1 == 1:
                if w in lst:
                    druk_return(t, f"{w} IS REEDS AANWEZIG", 21, 10)
                    continue
                vrij = [i for i, x in enumerate(lst) if not x]
                if not vrij and len(lst) >= maxi:
                    druk_return(t, "GEEN PLAATS MEER", 21, 10)
                    continue
                t.at(16, 10)
                if t.getal("MAG TOEGEVOEGD WORDEN (JA=1 / NEE=0): ", 1, "", leeg=0) != 1:
                    continue
                if vrij:
                    lst[vrij[0]] = w
                else:
                    lst.append(w)
            else:
                if w not in lst:
                    druk_return(t, f"{w} IS NIET AANWEZIG", 21, 10)
                    continue
                t.at(16, 10, 69)
                n = t.invoer("GEEF NIEUW (WISSEN=99 / EINDE=0): ", 6).strip().upper()
                if n in ("", "0"):
                    continue
                i = lst.index(w)
                if n == "99":
                    lst[i] = 0 if sl == "klanten" else ""
                else:
                    if sl == "klanten":
                        if not n.isdigit() or not 4500 <= int(n) <= 19999:
                            continue
                        n = int(n)
                    if n in lst:
                        druk_return(t, f"{n} IS REEDS AANWEZIG", 21, 10)
                        continue
                    lst[i] = n
            if sl == "klanten":  # KLANTNRS WORDEN GESORTEERD BIJ WEGSCHRIJVEN
                kx[sl] = sorted(x for x in lst if x) + [0] * sum(1 for x in lst if not x)
            _schrijf(d, "knx.json", kx, f"KNX {sl} gewijzigd")


def _bereik(t):
    t.at(10, 5).p("4500       19999")
    t.at(12, 0)
    k2 = t.getal("GEEF EERSTE EN LAATSTE KLIENTNR : ", 6, "", leeg=0)
    if not isinstance(k2, int) or k2 <= 0:
        return None
    t.at(12, 50)
    k3 = t.getal("TOT : ", 6, str(k2), leeg=k2)
    if not isinstance(k3, int) or k3 < k2:
        return None
    return k2, k3


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("VERKOOPCIJFERS VOORTVERKOPERS - ALAIN -")
        for r, tekst in enumerate(["1 = INBRENGEN ARTIKEL GROEPEN", "2 = PRINTEN ARTIKEL GROEPEN",
                                   "3 = INBRENGEN VERKOPEN BIJ KLANT", "4 = PRINTEN ZAKENCIJFER",
                                   "5 = LIJST KLANTEN MET FILE POINTER", "6 = WISSEN JAARGEG. BIJ ALLE VOORTVERKOPERS",
                                   "7 = OMZET KLIENTEN MET POINTER VOLGENS VERK.GROEP", "8 = LIJST VOORTVERK. ZONDER FILE POINTER",
                                   "9 = WISSEN VERKOOPFILE BIJ BEPAALDE VOORTVERKOPER",
                                   "10 = INGEVEN PRIJSCOEFF BIJ KLANT", "11 = CONTROLE OP KORTINGSCODES BIJ KLANT",
                                   "12 = PRINTEN KORTINGSCODES BIJ KLANT", "13 = 1 CD AANPASSEN BIJ KLANTEN KNX",
                                   "14 = GEGEVENS KNX"]):
            t.at(4 + r, 10).p(f"{tekst:>2}")
        t.at(19, 10)
        j0 = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if j0 in (0, "ESC"):
            return
        if j0 in (1, 3, 6, 7, 9, 10, 11, 12, 13, 14):
            {1: job1, 3: job3, 6: job6, 7: job7, 9: job9, 10: job10, 11: job11, 12: job12, 13: job13,
             14: job14}[j0](t, d)
            continue
        if j0 not in (2, 4, 5, 8):
            druk_return(t, "DEZE JOB IS NOG NIET OMGEZET NAAR PYTHON", 21, 10)
            continue
        t.cls()
        if j0 == 2:
            rap = job2()
        else:
            b = _bereik(t)
            if not b:
                continue
            if j0 == 4:
                t.at(14, 0)
                y9 = t.getal("UITPRINTEN MET PRIJSCOEFF. (JA=1 /NEE=RETURN) : ", 1, "", leeg=2)
                t.at(16, 0).p("BEZIG ...")
                rap = job4(b[0], b[1], y9, int(d.datum.strftime("%d%m%y")))
            else:
                t.at(16, 0).p("BEZIG ...")
                rap = job5(b[0], b[1], j0 == 5)
        keuze = kies_uitvoer(t, 18, 10)
        if keuze:
            lever_af(t, rap, keuze)
