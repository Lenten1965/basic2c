r"""
kopie_platters.py - neemt een alleen-lezen kopie van de live Wang-platters naar BASIC2C\BACKUP.

    python kopie_platters.py            alle platters die de Python-programma's gebruiken
    python kopie_platters.py D19 D23    enkel deze
De live platters worden enkel gelezen (gekopieerd), nooit gewijzigd.
"""
import sys

from wang.platters import kopie_nemen

STANDAARD = ["D11", "D14", "D16", "D17", "D18", "D19", "D1B", "D1D", "D1E", "D1F", "D22", "D23", "D24",
             "D25", "D29", "D52", "D58", "D59", "D5A", "D91", "D93", "D95"]

if __name__ == "__main__":
    kopie_nemen(sys.argv[1:] or STANDAARD)
