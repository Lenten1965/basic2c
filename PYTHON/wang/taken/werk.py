"""
werk.py - hulpstukken voor de schrijvende taken (3, 4, 9). Alles gaat naar PYTHON\\werkkopie.
"""
from ..data import leeg_artikel
from ..gemeen import normaliseer_lijst, werkkopie_balk


def kop(t, tekst):
    t.cls()
    t.at(0, 0).omgekeerd(True).p(" WERKKOPIE ").omgekeerd(False)
    t.at(0, 12).p(tekst)
    werkkopie_balk(t)


def vraag_lijst(t, d, rij=10, kol=10, tekst="LIJST NUMMER : "):
    """Vraagt een bestaande lijstnaam. None = einde."""
    while True:
        t.at(rij, kol, 70)
        n = t.invoer(tekst, 4)
        if n in ("", ".", "0", "ESC"):
            return None
        n = normaliseer_lijst(n)
        l = d.lijst(n)
        if l is not None:
            return l
        t.at(rij + 2, kol, 70).p(f"DEZE LIJST ({n}) IS NIET IN GEBRUIK")


def veld(t, r, k, label, huidig, soort="t", lengte=None, breedte=22):
    """Toont label + huidige waarde en vraagt een nieuwe. RETURN = ongewijzigd.
    soort: 't' tekst, 'i' geheel getal, 'g' getal (komma of punt), 'c' coëfficiënt x.xxxxx"""
    t.at(r, k, 79 - k).p(label)
    h = huidig
    if soort == "c":
        h = f"{huidig / 10 ** 5:.5f}".rstrip("0").rstrip(".") if huidig else "0"
    elif soort == "e":
        h = f"{huidig / 100:.2f}"
    t.at(r, k + breedte).p(str(h))
    lengte = lengte or (20 if soort == "t" else 12)
    while True:
        t.at(r, k + breedte + max(12, len(str(h)) + 2))
        v = t.invoer(": ", lengte)
        if v == "" or v == "ESC":
            return huidig
        if soort == "t":
            return v
        try:
            x = float(v.replace(",", "."))
        except ValueError:
            continue
        if soort == "i":
            return int(round(x))
        if soort == "c":
            return int(round(x * 10 ** 5))
        if soort == "e":
            return int(round(x * 100))
        return x


def nieuw_artikel(lijst, lijn):
    a = leeg_artikel()
    a["C6"] = list(lijst.hoofd["C4"])
    a["C7"][6] = lijn
    a["C7"][2] = 1
    a["C7"][3] = 3
    a["S6"][17] = 1
    return a
