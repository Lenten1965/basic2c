"""
relaties.py - klanten, leveranciers en facturen rechtstreeks uit de platter-KOPIEËN (alleen lezen).

Recordindeling zoals in de BASIC-programma's (ZOEKLEV, ZOEKKL5, LOOKFACT ...):
  D19 sector nr+10000:  K, N$(6)30, C$8, T$48
      N$(1) naam, N$(2) straat, N$(3) stad, N$(4) filiaal/adres, N$(5) -> S(6) (+#########),
      N$(6) -> P(10) (######), C$ -> C(8) (##), T$: rekeningnrs, STR(T$,34,12) -> T1(2), STR(T$,46,3) -> T2(3)
  D29 sector nr+10000:  lev: K0, N0$(3)24, EM0$(3)39, N01$45 -> S0(9)
  D22 inkomende factuur P3: sector INT(P3/2)+10000, slot MOD(P3,2): FI1(14) ######, FI2(14) +#########
  D23 uitgaande factuur N: sector INT(N/4)+10000, slot MOD(N,4): FU1 (10 x ######), FU2 (+#########)
"""
from .platters import open_platter
from .wangbestand import tekst, unpack


def _t(x):
    return tekst(x) if isinstance(x, (bytes, bytearray)) else x


def relatie(nr, dev="D19", s0=10000):
    """Klant (1-19999) of leverancier (20000-21999) van D19 (huidige bewoners: D17, s0=4000); None als er niets staat."""
    try:
        w, _ = open_platter(dev).waarden(int(nr) + s0)
    except (ValueError, FileNotFoundError):
        return None
    if len(w) < 9 or not isinstance(w[0], float) or int(w[0]) != int(nr):
        return None
    k, n1, n2, n3, n4, n5, n6, c, t = w[:9]
    return {
        "K": w[0], "nr": int(w[0]), "N": [None, _t(n1), _t(n2), _t(n3), _t(n4)],
        "N_ruw": [None, n1, n2, n3, n4, n5, n6],
        "S": [None] + unpack(n5, 9, True), "P": [None] + unpack(n6, 6), "C": [None] + unpack(c, 2),
        "T": t, "T1": [None] + unpack(t[33:45], 12), "T2": [None] + unpack(t[45:48], 2),
    }


def lev_extra(nr):
    """D29: namen, e-mails en tel/fax/gsm per contact (boekhouding, verkoop, service)."""
    try:
        w, _ = open_platter("D29").waarden(int(nr) + 10000)
        if int(w[0]) != int(nr):
            raise ValueError
        return {"N0": [_t(x) for x in w[1:4]], "EM0": [_t(x) for x in w[4:7]],
                "S0": [None] + unpack(w[7], 9, True)}
    except (ValueError, IndexError, FileNotFoundError, TypeError):
        return {"N0": ["", "", ""], "EM0": ["", "", ""], "S0": [None] + [0] * 9}


_cache = {}


def dc(dev, naam, aantal=None):
    """DATA LOAD DC van een catalogusbestand (gecachet per proces)."""
    k = (dev, naam, aantal)
    if k not in _cache:
        _cache[k] = open_platter(dev).dc(naam, aantal)
    return _cache[k]


def vergeet_cache():
    """Na een DATA SAVE in de werkkopie: catalogusbestanden opnieuw lezen."""
    _cache.clear()


def sleutels(dev, naam, aantal):
    """Sleutelbestand zoals LEVKEY1/KLIKEY: [(tekst9, nr)], einde bij HEX(FF)."""
    uit = []
    for b in dc(dev, naam, aantal):
        if not isinstance(b, (bytes, bytearray)) or b[:1] == b"\xff":
            break
        uit.append((b[:9].decode("latin-1"), unpack(b[9:12], 6)[0], b))
    return uit


def ifact(p3):
    """Inkomende factuur (nieuwe structuur) op slot P3: (FI1, FI2) met index 1..14."""
    try:
        w, _ = open_platter("D22").waarden(int(p3) // 2 + 10000)
        b = w[int(p3) % 2]
    except (ValueError, IndexError):
        return None
    return [None] + unpack(b[:42], 6), [None] + unpack(b[42:112], 9, True)


def telnr(t08):
    """TELNR CONVERTEREN NAAR TEXT (ZOEKLEV 3340)."""
    t08 = int(t08 or 0)
    if t08 == 0:
        return "0"
    s = f"{t08:010d}" if t08 > 10 ** 8 else f"{t08:09d}"
    if len(s) > 10:
        return "0"
    if len(s) == 10:
        return f"{s[:4]}/{s[4:6]}.{s[6:8]}.{s[8:10]}"
    if s[:2] in ("09", "03", "02", "04"):
        return f"{s[:2]}/{s[2:5]}.{s[5:7]}.{s[7:9]}"
    return f"{s[:3]}/{s[3:5]}.{s[5:7]}.{s[7:9]}"


def datum6(d):
    s = f"{int(d):06d}"
    return f"{s[:2]}-{s[2:4]}-{s[4:6]}"


def ufact(n):
    """Uitgaande factuur (nieuwe structuur, D23): (FU1 1..10, FU2 1..6) of None.
    FU1: 1 factnr, 2 datum, 4 betaaldatum, 5 klantnr, 6 volgende, 7 vorige, 8 codes, 9 euro (mod 10), 10 detail."""
    try:
        w, _ = open_platter("D23").waarden(int(n) // 4 + 10000)
        b = w[int(n) % 4]
    except (ValueError, IndexError, FileNotFoundError):
        return None
    if not isinstance(b, (bytes, bytearray)) or len(b) < 60:
        return None
    return [None] + unpack(b[:30], 6), [None] + unpack(b[30:60], 9, True)


def ufact_cijfers(f1, st=2000):
    """OPHALEN CIJFERGEG FACT (ZOEKKL5 13240): D24 sector INT(F1/14)+2000 -> P2(1..4)."""
    w, _ = open_platter("D24").waarden(int(f1) // 14 + st)
    return [None] + unpack(w[int(f1) % 14], 8)


def ufact_tekst(t3, st=2000):
    """OPHALEN TEKSTGEG FACT (13330): D25 sector INT(T3/5)+2000 -> (tekst, P4(1..3))."""
    w, _ = open_platter("D25").waarden(int(t3) // 5 + st)
    a = int(t3) % 5
    return _t(w[a]), [None] + unpack(w[5 + a], 8)


def schrijf_relatie(r, reden="", dev="D19", s0=10000):
    """DATA SAVE DA T#1,(nr+10000) K,N$(),C$,T$ naar de werkkopie (overlay). Neemt r["N_ruw"][1..4] (bytes),
    r["S"] (N$(5), +#########), r["P"] (N$(6), ######), r["C"] (C$, ##) en r["T"] over."""
    from .platters import schrijf_da
    from .wangbestand import pack
    n = r["N_ruw"]
    velden = [float(r["K"]), bytes(n[1]), bytes(n[2]), bytes(n[3]), bytes(n[4]),
              pack(r["S"][1:7], 9, True), pack(r["P"][1:11], 6), pack(r["C"][1:9], 2), bytes(r["T"])]
    schrijf_da(dev, int(r["nr"]) + s0, velden, reden)


def onklijn(s0):
    """OPHALEN ONKOSTLIJN (ONKFICH 2120): D18 sector INT(S0/5)+23000, F$(MOD(S0,5)+1) -> F(1..12) (+#######).
    F1 onkostnr, F2 datum nota, F3 doknr, F4 goed, F5 betaaldatum, F6 saldo, F7 onkostrekening,
    F8 volgende lijn, F9 codes (mod 10 = euro), F10 niet aftrekbaar."""
    try:
        w, _ = open_platter("D18").waarden(int(s0) // 5 + 23000)
        b = w[int(s0) % 5]
    except (ValueError, IndexError, FileNotFoundError):
        return None
    if not isinstance(b, (bytes, bytearray)) or len(b) < 48:
        return None
    return [None] + unpack(b[:48], 7, True)
