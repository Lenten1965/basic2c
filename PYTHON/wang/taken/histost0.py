"""
Taak 33 - ZOEKEN TYPENR IN ART HIST (HISTOST0, D52, "HISTORIEK ARTIKELEN").

Historiek-DA-zone D93 (stockl1.bs2), sectoren 1000-149999, per sector 6 x (A$ typenr 20, A1$ = 5 x +#######):
A1(1) soort beweging (302 inkoop, 317, 321/323 leveringsbon, 336/337 werkbon), A1(2) aantal, A1(3) datum
DDMMJJ, A1(4) bon-/werkbonnr, A1(5) stock na de beweging.
Jobs zoals op terminal 1: 1 = volgens sectornr, 2 = volgens typenr (met bon/werkbon/klant zoals
UITPRINTEN STATISTIEKGEG 3610), 3 = stat inkomende aantallen per productgroep, 4 = volgens datum.
De jobs die schrijven (wijzigen 2070, ',' -> '.' 3290, formatteren 4810) zitten niet in het menu
en zijn niet overgenomen. Alles alleen lezen uit de kopie (kopie_platters.py D93).
"""
from .. import afdruk, config
from ..gemeen import Rapport, druk_return, kies_printer, lever_af, pu, toon_tekst
from ..platters import open_platter
from ..wangbestand import tekst, unpack

BEGIN, EINDE = 1000, 149999
IMG_LB = " #################### -### ###### # ##### ##,##,## -#### -#### ##### ############################# S#####"
IMG_WB = " #################### -### W##### ##### ##,##,## -#### -#### ##### ############################# S#####"
IMG_IN = " #################### -###              ##,##,##   -####-#####                                     S#####"
T9 = ["WM", "WD", "WP", "WT", "HF", "HL", "HS", "HN", "LU", "SN2", "SR", "SK", "KT", "KA", "KS", "KD", "KG", "KK",
      "GS", "GT", "", "", "", "", "",
      "ET", "ER", "EC", "EH", "HB", "HE", "EK", "HO", "LI", "LB", "LE", "LC", "KI", "KF", "KU", "GU", "SN3", "SN5",
      "SN6", "SR5", "", "", "", "", "",
      "3BH", "S9", "T8", "3TS", "C1", "W24", "3FN", "3FS", "F6", "3GV", "3GH", "", "", "", "",
      "3EI", "E3", "3HI", "H5", "3HC", "3EC", "3BT", "B7", "V45", "", "", "", "", "", ""]


def _sector(s):
    """DATA LOAD DA T#16,(s) A$(),A1$() -> [(typenr, A1[1..5])] x 6."""
    try:
        w, _ = open_platter("D93").waarden(s)
    except (ValueError, IndexError):
        return []
    uit = []
    for i in range(6):
        a = w[i] if i < len(w) else b"."
        a1 = unpack(w[6 + i], 7, True) if 6 + i < len(w) else [0] * 5
        uit.append((tekst(a) if isinstance(a, bytes) else str(a), [None] + a1))
    return uit


_hist = None


def alle(melding=None):
    """Alle gevulde plaatsen van de historiekzone als [(sector, typenr, A1)], gesorteerd op sector.
    Eén volledige doorloop duurt ongeveer een minuut; daarom bewaard in cache/hist_d93.pkl en enkel
    opnieuw opgebouwd als er een nieuwere kopie van D93 is (zelfgebouwde index, zoals gevraagd)."""
    global _hist
    import os
    import pickle
    from ..platters import kopie_pad
    pad = kopie_pad("D93")
    st = (os.path.basename(pad), os.path.getmtime(pad), os.path.getsize(pad))
    if _hist and _hist[0] == st:
        return _hist[1]
    cache = os.path.join(config.CACHE, "hist_d93.pkl")
    try:
        with open(cache, "rb") as f:
            c_st, rijen = pickle.load(f)
        if c_st == st:
            _hist = (st, rijen)
            return rijen
    except (OSError, ValueError, EOFError, pickle.UnpicklingError):
        pass
    rijen = []
    for sec in range(BEGIN, EINDE + 1):
        if melding and sec % 5000 == 0:
            melding(sec)
        for a, a1 in _sector(sec):
            if a[:1] != "." and a.strip():
                rijen.append((sec, a, tuple(a1[1:])))
    os.makedirs(config.CACHE, exist_ok=True)
    with open(cache + ".tmp", "wb") as f:
        pickle.dump((st, rijen), f)
    os.replace(cache + ".tmp", cache)
    _hist = (st, rijen)
    return rijen


def _zonder(s):
    return s.replace(" ", "")


# ------------------------------------------------------------------ bon/werkbon/klant (4100-4740)
def _klant(z1, h0):
    dev, x4 = {1: ("D19", 10000), 2: ("D17", 4000), 3: ("D14", -10000)}[h0]
    try:
        w, _ = open_platter(dev).waarden(int(z1) + x4)
        return w[0], tekst(w[1])
    except (ValueError, IndexError, TypeError):
        return 0, "."


def _levbon(a1, t2, l1):
    """OPHALEN BONHOOFD-GEG + BONLIJN-GEG + KLANT: (B1(1), MOD(B1(7),10), K, naam)."""
    z = a1[4]
    try:
        w, _ = open_platter("D1D").waarden(z // 2 + 1000)
        b = w[z % 2]
        b1 = [None] + unpack(b[:30], 6)
    except (ValueError, IndexError, TypeError):
        return 0, 0, 0, "GEG REEDS OVERSCHREVEN"
    zl = b1[9]
    gevonden = False
    for _ in range(500):
        try:
            w, _ = open_platter("D1E").waarden(zl // 2 + 1000)
            l = w[zl % 2]
        except (ValueError, IndexError, TypeError):
            break
        ll = [None] + unpack(l[:48], 8)
        txt = l[48:72].decode("latin-1")
        if "," in txt:
            if _zonder(txt[:txt.index(",")])[:l1] == t2:
                gevonden = True
                break
        if ll[2] == 0 or ll[2] == zl:
            break
        zl = ll[2]
    if not gevonden or (a1[1] != 323 and b1[2] != a1[3]):
        return 0, b1[7] % 10, 0, "GEG REEDS OVERSCHREVEN"
    if b1[6] == 0:
        return b1[1], b1[7] % 10, 0, "."
    k, naam = _klant(b1[6], 1 if b1[6] < 20000 else 3)
    return b1[1], b1[7] % 10, k, naam


def _werkbon(a1, t2, l1):
    """OPHALEN WERKBONGEG (4410): (U(6), K, naam)."""
    try:
        w, _ = open_platter("D58").waarden(a1[4] + 2000)
        wnr = w[0]
        k0 = [None] + unpack(w[7], 10)
        u = [None] + unpack(w[9], 6)
    except (ValueError, IndexError, TypeError):
        return 0, 0, "GEG REEDS OVERSCHREVEN"

    def lijn(z):
        w, _ = open_platter("D59").waarden((z - 1) // 2 + 2000)
        b = w[(z - 1) % 2]
        return b, [None] + unpack(b[76:124], 6)

    try:
        z = k0[3] // 10 ** 5
        stappen = 0
        while z and stappen < 500:
            stappen += 1
            _, m = lijn(z)
            if m[2] != wnr:
                break
            z0, zs = m[1], m[12]
            while zs and stappen < 500:
                stappen += 1
                b1, m1 = lijn(zs)
                if m1[1] != z0:
                    zs = 0
                    break
                if _zonder(b1[:38].decode("latin-1"))[:l1] == t2:
                    if k0[5] == 0:
                        return u[6], 0, "."
                    h0 = 1 if k0[5] < 20000 else 2 if 21999 < k0[5] < 36900 else 3
                    k, naam = _klant(k0[5], h0)
                    return u[6], k, naam
                zs = m1[2]
            z = m[11]
    except (ValueError, IndexError, TypeError):
        pass
    return 0, 0, "GEG REEDS OVERSCHREVEN"


def _stat_regel(typ, a1, s, t2, l1):
    """UITPRINTEN STATISTIEKGEG (3610)."""
    d2 = a1[3]
    if a1[1] in (321, 323):
        b, c, k, naam = _levbon(a1, t2, l1)
        return pu(IMG_LB, typ, a1[1], a1[4], c, b, d2, a1[2], a1[5], k, naam, s)
    if a1[1] in (336, 337):
        u6, k, naam = _werkbon(a1, t2, l1)
        return pu(IMG_WB, typ, a1[1], a1[4], u6, d2, a1[2], a1[5], k, naam, s)
    return pu(IMG_IN, typ, a1[1], d2, a1[2], a1[5], s)


# ------------------------------------------------------------------ jobs
def _scherm_of_printer(t, rij=5):
    t.at(rij, 10, 70)
    v = t.getal("PRINTER = 1 / SCHERM = RETURN : ", 2, "", leeg=2)
    if v == 1:
        nr = kies_printer(t, rij + 1, 10)
        if nr is None:
            return None
        t.printer_nr = nr
        oms = afdruk.printers()[nr - 1]["omschrijving"] or f"PRINTER {nr}"
        t.at(2, 30, 50).p(f"PRINTER : {oms}- /A4")
        return 4
    return 1 if v == 2 else None


def _job1(t):
    keuze = _scherm_of_printer(t)
    if keuze is None:
        return
    while True:
        t.cls()
        t.p("OPVRAGEN INFO DA-ZONE D93 VIA SECTORNR")
        t.at(10, 10)
        y = t.getal("GEEF SECTORNR ( >=1000 AND <150000 ) : ", 7, "", leeg=0)
        if not isinstance(y, int) or y == 0:
            return
        if not BEGIN <= y <= EINDE:
            continue
        r = Rapport(f"HIST_SECTOR_{y}", liggend=True)
        r.p(f"SECTOR :  {y}  BEVAT VOLGENDE INFO")
        r.p()
        for typ, a1 in _sector(y):
            r.p(f"TYPENR. : {typ}")
            r.p("".join(f" {j}  =  {a1[j]}".ljust(14) for j in range(1, 6)))
        if keuze == 4:
            r.p("\f")
            lever_af(t, r, 4)
            continue
        t.cls()
        for i, rg in enumerate(r.regels):
            t.at(i, 10 if i == 0 else 0).p(rg)
        t.at(22, 10, 70)
        t.invoer("DRUK RETURN : ", 2)


def _job2(t):
    t.cls()
    t.at(0, 10).p("OPZOEKEN VAN TYPENR IN HISTORIEK DA-ZONE")
    keuze = _scherm_of_printer(t)
    if keuze is None:
        return
    while True:
        t.at(10, 10, 70)
        typ = t.invoer("GEEF TYPENR (EINDE=0) : ", 20).strip().upper()
        if typ in ("0", "", "ESC"):
            return
        t2 = _zonder(typ)
        l1 = len(t2)
        t.at(12, 10, 70)
        y2 = t.getal("GEEF BEGIN SECTOR (EINDE = 0): ", 7, str(BEGIN))
        if not isinstance(y2, int) or y2 == 0:
            continue
        y2 = max(y2, BEGIN)
        t.at(13, 10, 70)
        y3 = t.getal("GEEF EIND SECTOR             : ", 7, str(EINDE))
        if not isinstance(y3, int) or y3 == 0 or y3 < y2:
            continue
        y3 = min(y3, EINDE)
        import datetime as dt
        r = Rapport(f"HIST_{t2[:12]}", liggend=True)
        r.p(f"HISTORIEK VAN HET ARTIKEL : {typ}".ljust(42) + f"DAT: {dt.date.today():%d%m%y}")
        r.p()
        r.p(pu(IMG_LB, "TYPENR", "CD", "BONNR", "B", "FACT", "DATUM", "AANT", "STOCK", "KLNR", "NAAM", "ECTOR"))
        r.p()
        t.at(20, 10, 70).p("SECTOR :")
        n = 0
        for s, a, a1 in alle(lambda x: t.at(20, 20).p(f"{x} (INDEX OPBOUWEN)")):
            if not y2 <= s <= y3 or _zonder(a)[:l1] != t2:
                continue
            a1 = (None,) + a1
            if True:
                n += 1
                if keuze == 4:
                    r.p(_stat_regel(a, a1, s, t2, l1))
                    if n % 57 == 0:
                        r.p("\f")
                else:
                    r.p(a)
                    r.p("".join(f" {j}={a1[j]}".ljust(12) for j in range(1, 6)).ljust(69) + f"S {s}")
        t.at(20, 10, 70)
        if n == 0:
            druk_return(t, f"{typ} NIET GEVONDEN IN DE HISTORIEK", 20, 10)
            continue
        if keuze == 4:
            r.p("\f")
            lever_af(t, r, 4)
        else:
            toon_tekst(t, f"HISTORIEK VAN HET ARTIKEL : {typ}", r.regels[4:], per_blad=20)
        t.cls()
        t.at(0, 10).p("OPZOEKEN VAN TYPENR IN HISTORIEK DA-ZONE")


def _job3(t):
    t.cls()
    t.at(1, 10).p("STAT INKOMENDE PRODUKTEN")
    keuze = _scherm_of_printer(t)
    if keuze is None:
        return
    t.at(5, 10, 70)
    p1 = t.getal("PERIODE 1   BEGIN (YYMMDD) : ", 6, "", leeg=0)
    p2 = t.getal("  EINDE : ", 6, "", leeg=0)
    t.at(7, 10, 70)
    p3 = t.getal("PERIODE 2   BEGIN (YYMMDD) : ", 6, "", leeg=0)
    p4 = t.getal("  EINDE : ", 6, "", leeg=0)
    p = [x if isinstance(x, int) else 0 for x in (p1, p2, p3, p4)]
    t.at(12, 10, 70)
    y2 = t.getal("GEEF BEGIN SECTOR (EINDE = 0): ", 7, str(BEGIN))
    if not isinstance(y2, int) or y2 == 0:
        return
    t.at(13, 10, 70)
    y3 = t.getal("GEEF EIND SECTOR             : ", 7, str(EINDE))
    if not isinstance(y3, int) or y3 == 0 or y3 < y2:
        return
    t8, t9 = [0] * 80, [0] * 80
    t.at(15, 10).p("SECTOR :")
    for s, a, a1 in alle(lambda x: t.at(15, 20).p(f"{x} (INDEX OPBOUWEN)")):
        if not y2 <= s <= y3:
            continue
        a1 = (None,) + a1
        if True:
            d = a1[3]
            p5 = d % 100 * 10 ** 4 + d // 100 % 100 * 100 + d // 10 ** 4  # JJMMDD
            p6 = 0
            if p[0] % 10 ** 5 <= p5 <= p[1] % 10 ** 5:
                p6 = 1
            if p[2] % 10 ** 5 <= p5 <= p[3] % 10 ** 5:
                p6 = 2
            if not p6:
                continue
            t2 = _zonder(a)
            for i2, code in enumerate(T9):
                if not code or t2[:len(code)] != code:
                    continue
                if a1[1] == 317 or (a1[1] == 302 and a1[2] > 0):
                    if p6 == 1:
                        t8[i2] += a1[2]
                    else:
                        t9[i2] += a1[2]
                break
    r = Rapport("HIST_STAT_INK", liggend=True)
    r.p(f"OVERZICHT AANKOPEN IN DE PERIODES {p[0]}  {p[1]}   EN  {p[2]}  {p[3]}")
    for i2, code in enumerate(T9):
        r.p(f"{code:<9} {t8[i2]:<9} {t9[i2]}")
    r.p("\f")
    lever_af(t, r, keuze)


def _job4(t):
    keuze = _scherm_of_printer(t)
    if keuze is None:
        return
    t.cls()
    t.p("OPVRAGEN INFO DA-ZONE D93 VIA DATUM")
    t.at(10, 10)
    y9 = t.getal("GEEF DATUM (DDMMJJ) : ", 6, "", leeg=0)
    if not isinstance(y9, int) or y9 <= 0:
        return
    import datetime as dt
    r = Rapport(f"HIST_DATUM_{y9:06d}", liggend=True)
    r.p(f"HISTORIEK OP DATUM :  {y9}  DAT :  {dt.date.today():%d%m%y}")
    t.at(20, 10).p("SECTOR :")
    for s, a, a1 in alle(lambda x: t.at(20, 20).p(f"{x} (INDEX OPBOUWEN)")):
        a1 = (None,) + a1
        if a1[3] != y9:
            continue
        if True:
            r.p(a)
            r.p("".join(f" {j}  =  {a1[j]}".ljust(14) for j in range(1, 6)) + f" {s}")
    r.p("\f")
    lever_af(t, r, keuze)


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("OPZOEKEN IN HISTORIEK DA-ZONE")
        t.at(10, 10).p("1 = VOLGENS SECTORNR")
        t.at(11, 10).p("2 = VOLGENS TYPENR")
        t.at(12, 10).p("3 = STAT INK AANTAL SIEM SE")
        t.at(13, 10).p("4 = VOLGENS DATUM")
        t.at(15, 10).p("EINDE = 0")
        t.at(17, 10)
        j = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if j in (0, "ESC"):
            return
        try:
            open_platter("D93")
        except FileNotFoundError:
            druk_return(t, "GEEN KOPIE VAN D93 (stockl1.bs2): kopie_platters.py D93", 22, 0)
            return
        {1: _job1, 2: _job2, 3: _job3, 4: _job4}.get(j, lambda t: None)(t)
