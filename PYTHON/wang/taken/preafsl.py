r"""
AF 14 / AL 10 - VERZAMELEN BOEKHOUDGEGEVENS VOOR HET AFSLUITEN VAN HET BOEKJAAR (PREAFSL, D52,
"VERZAMELEN BOEKHOUDGEGEVENS - PREAFSL - MENU.AL").

Zoals global5: datum 3112JJ, nakijken of de bestanden in I:\platters\JJJJ (hier SERVER2012\nplplatv6\platters\JJJJ)
al bestaan, dan de keten met QJ = JJJJ, zonder printout:
  INVESTLI  -> Investeringen tem vorig jaar.txt, Investeringen lopend jaar.txt (+ bijboeken onkostenrekeningen)
  VERFICHE  -> Leveranciersfiches.txt, Onkostenfiches.txt (op de kopie van de platters na afsluiten december)
  LEVALFA   -> Omzet Leveranciers.txt
  INVERKGR  -> Omzet voortverkopers.txt
  BELAST0   -> Proefbalans.txt (nog niet omgezet: de keten stopt daar met een melding)
"""
import os

from .. import config
from ..gemeen import druk_return, wnum

BESTANDEN = ["Investeringen lopend jaar", "Investeringen tem vorig jaar", "Klantenstaat", "Leveranciersfiches",
             "Leveranciersstaat", "Omzet Leveranciers", "Omzet voortverkopers", "Onkostenfiches", "Proefbalans"]


def i_map(nd):
    return os.path.join(config.SERVER_MAP, "nplplatv6", "platters", nd)


def bewaar_druk(druk, pad):
    """STOCKEREN PRINTER.TXT: het printbestand zoals de file printer het schreef."""
    os.makedirs(os.path.dirname(pad), exist_ok=True)
    with open(pad, "wb") as f:
        f.write(druk.tekst().encode("latin-1", "replace"))


def vraag01(t, rij, kol, prompt, wis=0):
    while True:
        t.at(rij, kol, wis) if wis else t.at(rij, kol)
        y = t.invoer(prompt, 2).strip()
        if y in ("0", "1"):
            return y


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    t.cls()
    t.at(2, 10).p("VERZAMELEN BOEKHOUDGEGEVENS VOOR HET AFSLUITEN VAN BOEKJAAR")
    t.at(4, 0).p("Volgende gegevens worden opgeslagen in de map I:\\platters\\JJJJ - GEEN PRINTOUT")
    for r, s in enumerate(("INVESTERINGEN TEM VORIG JAAR", "INVESTERINGEN LOPEND JAAR",
                           "LEVERANCIERSFICHE VOOR BOEKHOUDER", "ONKOSTENFICHES VOOR BOEKHOUDER", "OMZET LEVERANCIERS",
                           "OMZET VOORTVERKOPERS", "PROEFBALANS"), 6):
        t.at(r, 10).p(s)
    if vraag01(t, 14, 10, "GEGEVENS VERZAMELEN=1 / EINDE=0: ") == "0":
        return
    while True:  # 100
        while True:
            t.at(16, 10, 69)
            d2 = t.getal("DATUM(3112## / EINDE=0) : ", 8, leeg=0)
            if not isinstance(d2, (int, float)):
                continue
            if d2 == 0:
                return
            d2 = int(d2)
            if d2 // 100 != 3112:
                continue
            if abs(d2 % 100 - d1 % 100) <= 1:
                break
            t.at(18, 10)
            t.invoer("JAARTAL VERSCHILT MEER DAN 1 JAAR TOV VAN MENUDATUM (DRUK RETURN): ", 4)
            t.at(18, 10, 69)
        d1 = d2
        jjjj = (2000 if d1 % 100 < 80 else 1900) + d1 % 100
        nd = f"{jjjj:04d}"
        map_ = i_map(nd)
        er1 = 0
        if os.path.isdir(map_):
            for fl0 in BESTANDEN:
                if os.path.exists(os.path.join(map_, fl0 + ".txt")):
                    er1 = 1
                    t.at(20, 0, 79)
                    if vraag01(t, 20, 0, "BESTAND: " + fl0 + ".txt BESTAAT REEDS (1=VERDER/0=EINDE): ") == "0":
                        break
        if er1:
            t.cls()
            t.at(10, 10).p("BESTAANDE GEGEVENS BESTANDEN WORDEN OVERSCHREVEN")
            if vraag01(t, 12, 10, "1=VERDER / 0=EINDE: ") == "0":
                continue
        break
    keten(t, d1, jjjj, map_)


def keten(t, d1, qj, map_):
    """De programma's na elkaar met QJ = jaar (LOAD ... 30)."""
    from . import investli, inverkgr, levalfa, verfiche
    t.cls()
    t.at(0, 10).p("UITPRINTEN VAN INVESTERINGEN - ALAIN - " + f"{qj:04d}")
    t.at(2, 0)
    investli.automatisch(t, d1, map_)
    t.cls()
    t.at(0, 10).p("FICHES VOOR BOEKHOUDER " + f"{qj:04d}")
    t.at(2, 0)
    if not verfiche.automatisch(t, d1, qj):
        return
    t.cls()
    t.at(0, 10).p("UITPRINTEN VAN ALFABETISCHE LEVERANCIERSLIJST - ALAIN")
    bewaar_druk(levalfa.lijst_druk(d1, 2), os.path.join(map_, "Omzet Leveranciers.txt"))
    t.cls()
    t.at(0, 10).p("PRINTEN ZAKENCIJFERS")
    a = inverkgr.dc("D19", "KLIENTA")
    bewaar_druk(inverkgr.job4_druk(int(a[2]), int(a[4]), 1, d1), os.path.join(map_, "Omzet voortverkopers.txt"))
    druk_return(t, "BELAST0 (PROEFBALANS) IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
