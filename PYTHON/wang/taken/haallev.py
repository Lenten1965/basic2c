"""
BH 6 - OPHALEN VAN KEYS VAN LEVERANCIERS (HAALLEV, D52, "-ALAIN-'HAALLEV'- D52 -NR 6 - 230492").

Zoals vanuit het menu (QI<>1): voor elke leverancier 20000-20990 op D19 sleutels van 12 tekens
(9 tekens + PACK(######) levnr): naam (zonder spaties, hoofdletters), btw-nr, telefoon en adres
(4 tekens gemeente + straat, zonder spaties); gesorteerd (MAT SORT) weggeschreven in LEVKEY1 op D19
(460 x 16 plaatsen, de rest HEX(FF)). Met "bezette leveranciers vrijmaken" = 1 krijgt elke leverancier
zonder "z" op positie 30 van N$(3) die "z" terug. Alles in de werkkopie.
"""
from ..gemeen import druk_return, cnv, wnum
from ..platters import open_platter, schrijf_da
from ..relaties import relatie, schrijf_relatie
from ..wangbestand import pack

PLAATSEN = 460 * 16


def zonder_spaties(s):
    """VERWIJDEREN SPATIES (1510): elke spatie vóór de laatste niet-spatie verdwijnt."""
    return s.rstrip().replace(" ", "").ljust(len(s))


def hoofdletters(s):
    return "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in s)


def maak_keys(nrs, sleutels, t=None, vrijmaken=False, rij=20, naam="LEVERANCIER"):
    """Gemeenschappelijk voor HAALLEV/HAALKLI1: (keys, aantal 'z'-records)."""
    keys, tel = [], 0
    for i in nrs:
        r = relatie(i)
        if r is None:
            continue
        if t is not None:
            t.at(rij, 10, 40).p(f"{naam} : " + wnum(r["K"]))
        n3 = r["N_ruw"][3]
        if n3[29:30] != b"z" and vrijmaken:
            r["N_ruw"][3] = n3[:29] + b"z" + n3[30:]
            schrijf_relatie(r, f"VRIJMAKEN {i}")
        k1 = pack([r["K"]], 6, False)
        for s9 in sleutels(r):
            if s9 is None:
                continue
            if s9 == "z":
                tel += 1
            keys.append(s9.ljust(9)[:9].encode("latin-1", "replace") + k1)
            if len(keys) > PLAATSEN:
                return None, tel
    return keys, tel


def lev_sleutels(r):
    n1 = r["N_ruw"][1][:12].decode("latin-1").ljust(16)
    if n1.rstrip() == "z":
        yield "z"
    else:
        yield hoofdletters(zonder_spaties(n1))
    for v in (r["S"][1], r["S"][2]):
        yield cnv(v, "#########")[:9] if v else None
    n3 = r["N_ruw"][3].decode("latin-1")
    if n3[:1] != ".":
        yield zonder_spaties((n3[:4] + r["N_ruw"][2].decode("latin-1"))[:12].ljust(16))
    else:
        yield None


def schrijf_keys(dev, naam, keys, reden):
    """MAT SORT + DATA SAVE DC #x,O$() over het bestaande sleutelbestand (zelfde sectoren)."""
    p = open_platter(dev)
    begin, _ = p.catalogus()[naam]
    oud, _ = p.ruwe_velden(begin)
    rest = len(oud) - len(keys)
    schrijf_da(dev, begin, sorted(keys) + [b"\xff" * 12] * rest, reden)


def start(t, d):
    while True:
        t.cls()
        t.at(2, 5).p("OPHALEN VAN KEYS VAN LEVERANCIERS - ALAIN ")
        if t.invoer("(OK=RETURN / EINDE=0) : ", 1) == "0":
            return
        while True:
            t.at(4, 5, 75)
            b = t.getal("BEZETTE LEVERANCIERS VRIJMAKEN (NEE=2 / JA=1 / EINDE=0) : ", 1, "2")
            if b in (0, 1, 2):
                break
        if b != 0:
            break
    t.at(10, 10).p("Ogenblikje aub,info wordt opgehaald")
    keys, tel = maak_keys(range(20000, 20991), lev_sleutels, t, b == 1)
    if keys is None:
        druk_return(t, "TE VEEL KEYS", 21, 0)
        return
    n = len(keys)
    t.at(22, 0, 80).p("AANTAL KEYS: " + wnum(((n - 1) % 460 + 1) * ((n - 1) // 460 + 1) if n else 0))  # K4*K5
    t.at(23, 0, 80).p("AANTAL VRIJE SECTOREN: " + wnum(tel))
    t.at(12, 10).p("Info wordt gesorteerd")
    t.at(14, 10).p("Info wordt herschikt")
    t.at(16, 10).p("Info wordt weggeschreven ")
    schrijf_keys("D19", "LEVKEY1", keys, "HAALLEV LEVKEY1")
