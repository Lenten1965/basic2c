"""
BH 13 - UITPRINTEN KLIENTFICHES (KLFICHE, D52).

In global5 kunnen de klantfiches enkel uitgeprint worden bij het afsluiten van de maand (regels 930-960:
vanuit het menu, A9=0 en Q=0, toont KLFICHE de titel en de printerkeuze en keert dan terug naar het menu).
Hier precies hetzelfde. Het afdrukken bij het maandafsluiten komt met de afsluitketting (A9=1).
"""
from ..gemeen import kies_uitvoer


def start(t, d):
    t.cls()
    t.at(0, 10).p("UITPRINTEN KLIENTFICHES - ALAIN")
    kies_uitvoer(t, 2, 30)
