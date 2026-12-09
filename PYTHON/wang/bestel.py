r"""
Bestelbrieven op D91 (BESTELB6 / COPBEST6 / INBKBST7).

/BLIJST1 (T1: Depagas & Marnix) en /BLIJST2 (T2): L03$(300,2)4 = paren (bestelbriefnr, filenr); (1,1) is een teller.
Bestelbrief = DC-bestand "/<filenr>":
  hoofd : B5$(3)1, A3$(3)20, B3$(3)35, P3(3), B4$(3)15  - B4 = UNPACK(######) B4$(1): ref, levnr, datum DDMMJJ, munt (1=euro)
          bij levnr 99 (vreemde leverancier) staat het adres in B3$(1..3)
  lijnen: per record 3 artikels  B0$(3)1, A$(3)20 typenr, B$(3)35 omschr/lev.typenr, P(3) prijs, B1$(3)15
          B1 = UNPACK(######): (1) lijst*100+lijn (of '0000'-nr), (2) besteld, (3) F4*10^5 + extra korting*100,
          (4) geleverd, (5) ...   F4: 0 = onze stock, 1 = lijst '0000', 2 = zelf ingegeven. A$ "." = einde.
Alleen lezen uit de kopie. Nieuwe bestelbrieven (taak 18) staan in PYTHON\werkkopie\bestel\T<t6>\<ref>.json;
bestellijst() en lees() geven die mee (filenr "W<ref>").
"""
import glob
import json
import os

from .config import WERK
from .platters import open_platter
from .wangbestand import tekst, unpack

WERK_BESTEL = os.path.join(WERK, "bestel")


def _t(b):
    return tekst(b) if isinstance(b, bytes) else str(b)


def _werkmap(t6):
    return os.path.join(WERK_BESTEL, f"T{t6}")


def werkbrieven(t6):
    uit = []
    for p in sorted(glob.glob(os.path.join(_werkmap(t6), "*.json"))):
        r = os.path.basename(p)[:-5]
        uit.append((r, "W" + r))
    return uit


def teller(t6):
    """R01 (volgende ref) uit L03$(1,1), verhoogd met de bestelbrieven in de werkkopie."""
    w = open_platter("D91").dc(f"/BLIJST{t6}")
    r01 = unpack(w[0][2:4], 4)[0] if isinstance(w[0], bytes) else 0
    for r, _ in werkbrieven(t6):
        r01 = max(r01, int(r) + 1)
    return r01


def bewaar(t6, brief):
    os.makedirs(_werkmap(t6), exist_ok=True)
    from .config import schrijf_json
    schrijf_json(os.path.join(_werkmap(t6), f"{brief['hoofd']['ref']}.json"), brief)


def _gewist_pad():
    return os.path.join(WERK_BESTEL, "gewist.json")


def gewist():
    try:
        with open(_gewist_pad(), encoding="utf-8") as f:
            return set(json.load(f))
    except (OSError, ValueError):
        return set()


def wis(filenr):
    """Bestelbrief als gewist (gearchiveerd) markeren in de werkkopie."""
    from .config import schrijf_json
    g = gewist()
    g.add(filenr)
    os.makedirs(WERK_BESTEL, exist_ok=True)
    schrijf_json(_gewist_pad(), sorted(g))


def bewaar_brief(hoofd, lijnen):
    """Gewijzigde bestelbrief (geleverd/gefactureerd) in de werkkopie; Wang-brieven onder bestel/D91/<filenr>.json."""
    from .config import schrijf_json
    f = hoofd["filenr"]
    if f.startswith("W"):
        t6 = 1 if os.path.exists(os.path.join(_werkmap(1), f[1:] + ".json")) else 2
        p = os.path.join(_werkmap(t6), f[1:] + ".json")
    else:
        os.makedirs(os.path.join(WERK_BESTEL, "D91"), exist_ok=True)
        p = os.path.join(WERK_BESTEL, "D91", f + ".json")
    schrijf_json(p, {"hoofd": hoofd, "lijnen": lijnen})


def bestellijst(t6):
    """[(briefnr, filenr)] uit /BLIJST<t6>, plus de werkkopie."""
    w = open_platter("D91").dc(f"/BLIJST{t6}")
    uit = []
    for i in range(2, len(w) - 1, 2):
        a, b = _t(w[i]).strip(), _t(w[i + 1]).strip()
        if a and a != "." and b and b != "." and not a.startswith("\xff"):
            uit.append((a, b))
    g = gewist()
    return [x for x in uit + werkbrieven(t6) if x[1] not in g]


def lees(filenr):
    if filenr.startswith("W"):
        for t6 in (1, 2):
            p = os.path.join(_werkmap(t6), filenr[1:] + ".json")
            if os.path.exists(p):
                with open(p, encoding="utf-8") as f:
                    b = json.load(f)
                return b["hoofd"], b["lijnen"]
        return None
    p = os.path.join(WERK_BESTEL, "D91", filenr + ".json")
    if os.path.exists(p):
        with open(p, encoding="utf-8") as f:
            b = json.load(f)
        return b["hoofd"], b["lijnen"]
    w = open_platter("D91").dc("/" + filenr)
    if len(w) < 15:
        return None
    b4 = unpack(w[12], 6)
    hoofd = {"ref": b4[0], "lev": b4[1], "datum": b4[2], "munt": b4[3],
             "adres": [_t(x).rstrip() for x in w[6:9]], "filenr": filenr, "afw": int(w[11] or 0)}
    lijnen = []
    for k in range(15, len(w) - 14, 15):
        rec = w[k:k + 15]
        stop = False
        for i in range(3):
            a = _t(rec[3 + i]).rstrip()
            if a == ".":
                stop = True
                break
            b1 = unpack(rec[12 + i], 6)
            lijnen.append({"typenr": a, "oms": _t(rec[6 + i]).rstrip(), "prijs": rec[9 + i] or 0.0,
                           "ptr": b1[0], "aantal": b1[1], "f4": b1[2] // 10 ** 5,
                           "korting": (b1[2] % 10 ** 4) / 100, "geleverd": b1[3], "b1": b1})
        if stop:
            break
    return hoofd, lijnen


def zoek(t6, briefnr):
    for a, b in bestellijst(t6):
        if a == briefnr:
            return b
    return None
