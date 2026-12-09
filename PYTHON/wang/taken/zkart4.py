"""
Taak 39 - CONSULT ARTIKELS SPEC. (ZKART4, D52, "OPZOEKEN VAN ARTIKELS 'NEW' - OOK IN '0000'").

Zelfde scherm als ZKART0 (zkart.py), plus prijzen geldig voor een klant (in global5 met de
rechtermuisknop, hier met K in het invoerveld): "GEEF KLANTNR", "IS DIT DE BEDOELDE KLANT",
daarna staat bovenaan "PRIJZEN GELDIG VOOR KLANT : naam" en toont rij DR0+2 "SP VVP" de prijs voor
die klant (21840-22340, 3000-3230):
  verkoopfile A#nnnnn (D14) per verkoopgroep U6: C00 = 9.0n -> prijsnr n van de lijst,
  anders C00 = prijscoëfficiënt op de lijstprijs. Alleen voor klanten met verkoopfile (C(7) mod 10 = 1, nr > 4499).
Niet omgezet: kortingsgroep per leverancier (A##nnnnn) en het offertebestand OFFERTE.TXT. Alleen lezen.
"""
from ..relaties import dc
from ..wangbestand import unpack
from . import zkart as ZK
from . import zoekkl5 as Z5

KLANT = {"k": None, "A0": None, "H4": {}}


def _verkoopfile(k):
    """A0(1..98) en kortingsgroepen {levcode: cd} van de klant, of (None, {})."""
    from .inverkgr import pointer, verkoopfile  # werkkopie (taak 27) heeft voorrang
    if k["K7"] <= 4499 or pointer(k) != 1:
        return None, {}
    v = verkoopfile(k["K7"])
    if v is None:
        return None, {}
    a0 = [None] + [r[2] for r in v]
    return a0, {}


def _kies_klant(t):
    t.box(5, 69, 5, 10)
    for r in range(5, 11):
        t.at(r, 10, 69)
    t.at(6, 12)
    v = t.invoer("GEEF KLANTNR (0=EINDE):", 10).strip()
    if v in ("", "0"):
        return None
    s8, nr, _ = Z5._analyse(v)
    if nr is None and s8 != -1:
        nr = Z5._zoek(t, v, s8)
    k = Z5._klant(nr) if nr else None
    if k is None:
        t.at(8, 12).p("KLANTNR. VOLDOET NIET (DRUK RETURN): ")
        t.invoer(None, 2)
        return None
    Z5._toon_klant(t, k, toestellen=False)
    while True:
        t.at(14, 10, 70)
        j = t.invoer("IS DIT DE BEDOELDE KLANT (JA=1/NEE=0) : ", 2).strip()
        if j in ("0", "1"):
            return k if j == "1" else None


def _sp_vvp(t, d, rek, lijst, a):
    k, a0 = KLANT["k"], KLANT["A0"]
    t.at(0, 0, 46).p("PRIJZEN GELDIG VOOR KLANT : ", k["N"][1][:18])
    if a0 is None:
        return
    u6 = a["C7"][5] or lijst.hoofd["C5"][0]
    c00 = a0[u6] if isinstance(u6, int) and 1 <= u6 <= 98 else 0
    if not c00:
        return
    rij = ZK.DR0 - 1 + 3
    t.at(rij, 0, 39)
    if int(c00) == 9:
        x1 = int(round(c00 % 1 * 100))
        if not 1 <= x1 <= 6:
            return
        cf = a["C6"][x1 - 1] / 10 ** 5
        pr = rek.prijs(lijst, a, x1)
        if pr.excl == 0:
            pr = rek.prijs(lijst, a, 1)
    else:
        cf = c00
        pr = rek.prijs(lijst, a, 3, coef=c00)
    t.at(rij, 1).kleur("cyaan").p("SP VVP").at(rij, 7).p(":CD").p(round(cf, 3)).at(rij, 18).p("=")
    t.at(rij, 19).p(f"{pr.excl:8.2f} /{pr.incl:8.2f}").kleur(None)


def start(t, d):
    orig = ZK.toon

    def toon(t_, d_, rek, lijst, lijn, toon_prijzen):
        orig(t_, d_, rek, lijst, lijn, toon_prijzen)
        if KLANT["k"] is not None and toon_prijzen:
            _sp_vvp(t_, d_, rek, lijst, lijst.artikels[lijn])

    orig_invoer = t.invoer

    def invoer(prompt=None, lengte=None, voorstel=""):
        v = orig_invoer(prompt, lengte, voorstel)
        if lengte == 20 and v.strip().upper() == "K":
            k = _kies_klant(t)
            KLANT["k"] = k
            KLANT["A0"], KLANT["H4"] = _verkoopfile(k) if k else (None, {})
            ZK.startscherm(t)
            if k:
                t.at(0, 0).p("PRIJZEN GELDIG VOOR KLANT : ", k["N"][1])
            return ""
        return v

    ZK.toon, ZK.TITEL = toon, "OPZOEKEN VAN ARTIKELS 'NEW' - OOK IN '0000'  (K = KLANT)"
    t.invoer = invoer
    KLANT.update(k=None, A0=None, H4={})
    try:
        ZK.start(t, d)
    finally:
        ZK.toon, ZK.TITEL = orig, "OPZOEKEN VAN ARTIKELS   - NEW"
        t.invoer = orig_invoer
