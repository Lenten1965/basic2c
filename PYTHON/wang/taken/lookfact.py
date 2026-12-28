"""
Taak 32 - ZOEKEN TYPENR IN FACT HIST (LOOKFACT, D52, "OPVRAGEN STATISTIEK FACTUURLIJNEN", 24/05/91).

Statistiekzone van de uitgaande facturen (nieuwe structuur):
  cijfergeg D24, sector INT(F1/14)+2000, 14 x +####### P0(1..4): factnr, bedrag, tekstpointer, korting
  tekstgeg  D25, sector INT(F2/5)+2000, 5 x (tekst 36, ######## P2(1..3)): factnr (+10^7 = vervolglijn),
            recupel of volgende tekstlijn, aantal/btw-code
  Let op: LOOKFACT zelf leest de tekstzone nog met de oude indeling (P4$(5)9, ######) en vindt bij de
  nieuwe structuur dus verkeerde factuurnummers; hier wordt de indeling van ZOEKKL5 (P4$(5)12) gebruikt.
Jobs zoals op terminal 1:
  1 = consulteren via sector (tekst- of cijfergegevens), 2 = consulteren via typenr (alle factuurlijnen
  waarvan de tekst met het typenr begint, met controle dat de lijn echt bij die factuur hoort, + totaal),
  3 = heruitprinten factuur: in deze versie de bewaarde factuurtekst J:\\UITGFACT\\UFCnnnnn.TXT (formulier 25).
De wijzigjobs 4-7 schrijven in de platters en zijn niet overgenomen. Alles alleen lezen uit de kopieën.
"""
import datetime as dt
import os

from .. import afdruk, config, pdfmail
from ..gemeen import Rapport, druk_return, kies_printer, lever_af
from ..platters import open_platter
from ..relaties import relatie, ufact
from ..wangbestand import tekst, unpack

ST01, ST03 = 2000, 38900   # cijfergeg
ST02, ST04 = 2000, 99999   # tekstgeg
UITGFACT = config.server_pad("UITGFACT")


def _zone(x, breedte=16):
    """PRINT a,b: Wang-printzones van 16 kolommen."""
    s = str(x)
    return s + " " * (breedte - len(s) % breedte if len(s) % breedte else 0) if s else " " * breedte


def _getal(v):
    """PRINT van een getal: spatie voor positieve getallen, geen overbodige decimalen."""
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return f" {v}" if v >= 0 else f"{v}"


def _cijfers(f1):
    w, _ = open_platter("D24").waarden(int(f1) // 14 + ST01)
    p0 = [None] + unpack(w[int(f1) % 14], 8)
    if p0[3] // 10 ** 7 == 1:  # creditlijn (zoals LOOKFAC4 5480)
        p0[2], p0[3], p0[4] = -p0[2], p0[3] % 10 ** 7, -p0[4]
    return p0


def _tekst(f2):
    w, _ = open_platter("D25").waarden(int(f2) // 5 + ST02)
    a = int(f2) % 5
    return tekst(w[a]), [None] + unpack(w[5 + a], 8)


def _fact(f0):
    """OPHALEN FACT. GEG + KLANTGEG: (F02 datum, F07 klant, F10 detail, E4, naam)."""
    f = ufact(f0)
    if f is None:
        return 0, 0, 0, 0, "."
    fu1 = f[0]
    k = relatie(fu1[5]) if fu1[5] else None
    return fu1[2], fu1[5], fu1[10], fu1[9] % 10, (k["N"][1] if k else ".")


def _hoort_bij(f10, factnr, sec, slot, e4):
    """Controle 2270-2390: loopt de lijnen van de factuur af tot de gevonden tekstlijn; geeft P0(2) of None."""
    f1 = f10
    for _ in range(1000):
        try:
            p0 = _cijfers(f1)
        except (ValueError, IndexError):
            return None
        if p0[1] % 10 ** 5 != factnr:
            return None
        p2 = p0[3]
        for _ in range(100):
            if p2 // 5 + ST02 == sec and p2 % 5 == slot:
                return p0[2] / 100 if e4 == 1 else round(p0[2] / 40.3399, 2)
            _, q = _tekst(p2)
            if q[1] // 10 ** 7 == 0:
                break
            p2 = q[2]
        f1 += 1
    return None


def _scherm_of_printer(t):
    t.at(5, 10, 70)
    v = t.getal("PRINTER = 1 / SCHERM = RETURN : ", 2, "", leeg=2)
    if v == 1:
        nr = kies_printer(t, 6, 10)
        if nr is None:
            return None
        t.printer_nr = nr
        t.at(2, 30, 49).p(f"PRINTER : {afdruk.printer_naam(nr)}- /A4"[:49])
        return 4
    return 1 if v == 2 else None


def _job1(t):
    keuze = _scherm_of_printer(t)
    if keuze is None:
        return
    t.at(7, 10, 69)
    y9 = t.getal("TEKST GEG=2 / CIJFERGEG=1 / EINDE=0 : ", 2, "", leeg=0)
    if y9 not in (1, 2):
        return
    while True:
        t.cls()
        if y9 == 2:
            t.p("OPVRAGEN INFO IN TEKST FACT STATISTIEK DA-ZONE D25 VIA SECTORNR")
            van, tot = ST02, ST04
        else:
            t.p("OPVRAGEN INFO IN CIJFER FACT STATISTIEK DA-ZONE D24 VIA SECTORNR")
            van, tot = ST01, ST03
        t.at(10, 10)
        y = t.getal(f"GEEF SECTORNR ( >= {van}  AND < {tot}  ) : ", 6, "", leeg=0)
        if not isinstance(y, int) or y == 0:
            return
        if not van <= y < tot:
            continue
        r = Rapport(f"FACTSTAT_{'TEKST' if y9 == 2 else 'CIJFER'}_{y}")
        r.p(f"SECTOR : {_getal(y)}  BEVAT VOLGENDE INFO")
        r.p()
        w, _ = open_platter("D25" if y9 == 2 else "D24").waarden(y)
        for i in range(5 if y9 == 2 else 14):
            if y9 == 2:
                r.p(f"TEKST : {tekst(w[i])}")
                p = [None] + unpack(w[5 + i], 8)
                n = 3
            else:
                p = [None] + unpack(w[i], 8)
                n = 4
            f0 = p[1] % 10 ** 5
            f02, f07, _, _, naam = _fact(f0) if f0 else (0, 0, 0, 0, ".")
            r.p("".join(_zone(f"{_getal(j)}  = {_getal(p[j])}") for j in range(1, n + 1)))
            r.p(f"FCDAT : {_getal(f02)}".ljust(19) + f" KL : {_getal(f07)}".ljust(10) + f" {naam}")
            r.p()
        if keuze == 4:
            r.p("\f")
            lever_af(t, r, 4)
        else:
            lever_af(t, r, 1)


def _job2(t):
    t.cls()
    t.at(0, 10).p("OPZOEKEN VAN TYPENR IN TEKST FACT STATISTIEK DA-ZONE")
    keuze = _scherm_of_printer(t)
    if keuze is None:
        return
    p = open_platter("D25")
    while True:
        t.at(10, 10, 70)
        typ = t.invoer("GEEF TYPENR (0=EINDE) : ", 20).strip().upper()
        if typ in ("0", "", "ESC"):
            return
        t3 = typ.replace(" ", "").encode("latin-1", "replace")
        r = Rapport(f"FACTHIST_{typ.replace(' ', '')[:12]}")
        r.p(f"HISTORIEK VAN HET ARTIKEL : {typ.replace(' ', '')}".ljust(48) + f"DAT: {dt.date.today():%d%m%y}")
        r.p()
        tot, n = 0.0, 0
        for sec in range(ST02, ST04 + 1):
            if sec % 5000 == 0:
                t.at(12, 10, 60).p(f"SECTOR : {sec}")
            try:
                w, _ = p.waarden(sec)
            except (ValueError, IndexError):
                continue
            for i1 in range(5):
                if w[i1].replace(b" ", b"")[:len(t3)] != t3:
                    continue
                p4 = [None] + unpack(w[5 + i1], 8)
                f0 = p4[1] % 10 ** 5
                if f0 == 0:
                    continue
                f02, f07, f10, e4, naam = _fact(f0)
                if not f10:
                    continue
                bedrag = _hoort_bij(f10, f0, sec, i1, e4)
                if bedrag is None:
                    continue
                tot += bedrag
                n += 1
                r.p(_zone(tekst(w[i1]), 48) + f"BEDRAG : {_getal(bedrag)}")
                r.p("".join(_zone(f"{_getal(j)}  = {_getal(p4[j])}") for j in range(1, 4)) + _getal(sec))
                r.p(f"FCDAT : {_getal(f02)}".ljust(19) + f" KL : {_getal(f07)}".ljust(10) + f" {naam}")
                r.p()
                if keuze == 4 and n % 13 == 0:
                    r.p("\f")
        r.p()
        r.p(f"TOT:{_getal(round(tot, 2))}")
        t.at(12, 10, 60)
        if n == 0:
            druk_return(t, f"{typ} NIET GEVONDEN IN DE FACTUURLIJNEN", 12, 10)
            continue
        if keuze == 4:
            r.p("\f")
        lever_af(t, r, keuze)
        t.cls()
        t.at(0, 10).p("OPZOEKEN VAN TYPENR IN TEKST FACT STATISTIEK DA-ZONE")


def _job3(t):
    """HERUITPRINTEN VAN FACTUREN: bewaarde factuurtekst, van ... tot factuurnummer."""
    t.cls()
    t.at(0, 10).p("HERUITPRINTEN VAN FACTUREN")
    nr = kies_printer(t, 4, 10)
    if nr is None:
        return
    while True:
        t.cls()
        t.at(2, 0).p("RECONSTRUCTIE FACTUUR (BEWAARDE FACTUURTEKST J:\\UITGFACT)")
        t.at(10, 10)
        f0 = t.getal("GEEF FACTUURNR (0=EINDE) : ", 6, "", leeg=0)
        if not isinstance(f0, int) or f0 <= 0:
            return
        t.at(11, 10)
        f9 = t.getal("TOT FACTUURNR (RETURN = ZELFDE) : ", 6, "", leeg=f0)
        if not isinstance(f9, int) or f9 < f0:
            f9 = f0
        gedaan = []
        for f in range(f0, min(f9, f0 + 200) + 1):
            pad = os.path.join(UITGFACT, f"UFC{f:05d}.TXT")
            if os.path.exists(pad):
                uit, _ = afdruk.druk_bestand(pad, nr, formulier=25,
                                             mail_aan=pdfmail.factuur_adres(f) if nr == afdruk.EMAIL else "")
                gedaan.append(os.path.basename(uit))
        druk_return(t, f"{len(gedaan)} FACTUUR/FACTUREN " + ("ALS PDF" if nr in (afdruk.PREVIEW, afdruk.EMAIL) else "AFGEDRUKT") + (f": {gedaan[-1]}" if gedaan else ""), 22, 0)


def start(t, d):
    while True:
        t.cls()
        t.at(0, 10).p("OPZOEKEN & WIJZIGEN IN HISTORIEK DA-ZONE UITGAANDE FACTUREN - ALAIN- ")
        t.at(4, 10).p("WIJZIGEN OF OPVR VIA SECTOR IS MUNT ONAFHANKELIJK")
        t.at(10, 10).p("CONSULTEREN VIA SECTOR  = 1 ")
        t.at(11, 10).p("CONSULTEREN VIA TYPE    = 2")
        t.at(12, 10).p("HERUITPRINTEN FACTUUR   = 3")
        t.kleur("groen")
        t.at(13, 10).p("WIJZ. STAT GEG VIA FACT = 4   (niet in deze versie)")
        t.at(14, 10).p("WIJZ. STAT GEG VIA SECT = 5   (niet in deze versie)")
        t.at(15, 10).p("WIJZ. STAT - FILE       = 6   (niet in deze versie)")
        t.at(16, 10).p("SCHRAPPEN STAT. GEG     = 7   (niet in deze versie)")
        t.kleur(None)
        t.at(19, 10).p("EINDE = 0")
        t.at(19, 50).p("PRINTERSOORT: WINDOWS")
        t.at(21, 10, 69)
        j = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if j in (0, "ESC"):
            return
        {1: _job1, 2: _job2, 3: _job3}.get(j, lambda t: None)(t)
