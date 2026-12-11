"""
test_scherm.py - laat een taak zonder venster lopen met vooraf opgegeven invoer en toont het scherm als tekst.

    python test_scherm.py 1 "1" "" "1" "0001" "" "2" ...   (eerste argument = jobnummer in het menu)
Elke invoer wordt na elkaar aan de vragen gegeven; daarna volgt "0" (einde) tot het menu stopt.
"""
import datetime as dt
import sys

from wang.data import data
from wang.menu import hoofd
from wang.scherm import Afgebroken, Terminal


class ScriptTerminal(Terminal):
    def __init__(self, invoer, toon=True):
        super().__init__()
        self.rest = list(invoer)
        self.toon = toon
        self.stappen = 0

    def invoer(self, prompt=None, lengte=None, voorstel="", schaduw=""):
        if prompt is not None:
            self.p(prompt)
        self.stappen += 1
        if self.stappen > 400:
            raise Afgebroken()
        v = self.rest.pop(0) if self.rest else "0"
        if v == "" and voorstel:
            v = voorstel
        if self.toon:
            print("=" * 80)
            for r in range(24):
                print(self.tekst_op(r).rstrip())
            print(f">>> invoer: {v!r}")
        self.p(v)
        return v


def main():
    t = ScriptTerminal(sys.argv[1:])
    try:
        hoofd(t)
    except Afgebroken:
        print("(gestopt)")


if __name__ == "__main__":
    main()
