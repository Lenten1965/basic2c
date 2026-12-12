r"""
AF 19 - INBRENGEN TEKSTEN VOOR PUBLICITEIT (TEKSTIN, D52, "INBRENGEN TEKSTEN VOOR PUBLICITEIT-'TEKSTIN'- D52- NR. 19 -
MENU.AF").

Zoals global5: eerst de printerkeuze, dan de lijst van de brieven (PUBLI op D17: P$(30)30 = "PUBLBRnn omschrijving"),
  3 = nieuwe brief inbrengen (nr < 30, omschrijving, 36 lijnen van max. 61 tekens; lijn 1 = betreft, 2 = aanspreking),
  2 = brief volledig wijzigen (alle 36 lijnen opnieuw), 1 = brief verbeteren (per lijnnr), 0 = einde;
daarna eventueel de brief uitschrijven (alle afdrukken samen bij het einde).
Brieven PUBLBRnn (D17, B$(36)62) die al bestaan worden in de werkkopie (overlay) aangepast; een nieuwe brief kan in
de overlay geen catalogusbestand krijgen en komt in werkkopie\publi\PUBLBRnn.json (zie lees_brief()).
"""
import json
import os

from .. import config
from ..gemeen import WangUit, kies_uitvoer, lever_af, wnum
from ..platters import open_platter, schrijf_dc
from ..relaties import dc, vergeet_cache
from .uitreks5 import Druk

MAP = os.path.join(config.WERK, "publi")


def _s(b, n):
    if isinstance(b, (bytes, bytearray)):
        b = b.decode("latin-1")
    return (b or "")[:n].ljust(n)


def lees_publi():
    w = dc("D17", "PUBLI")
    return [_s(x, 15) for x in w[:30]], [_s(x, 30) for x in w[30:60]]


def schrijf_publi(cs, ps, reden):
    schrijf_dc("D17", "PUBLI", [x.encode("latin-1") for x in cs] + [x.encode("latin-1") for x in ps], reden)
    vergeet_cache()


def lees_brief(naam):
    """DATA LOAD DC OPEN T#1,N$: DATA LOAD DC #1,B$() (36 lijnen van 62); None als de brief niet bestaat."""
    pad = os.path.join(MAP, naam + ".json")
    if os.path.exists(pad):
        with open(pad, encoding="utf-8") as f:
            return [_s(x, 62) for x in json.load(f)]
    try:
        return [_s(x, 62) for x in dc("D17", naam, 36)]
    except KeyError:
        return None


def schrijf_brief(naam, b, reden):
    if naam in open_platter("D17").catalogus() and not os.path.exists(os.path.join(MAP, naam + ".json")):
        schrijf_dc("D17", naam, [x.encode("latin-1") for x in b], reden)
        vergeet_cache()
    else:
        config.schrijf_json(os.path.join(MAP, naam + ".json"), [x.rstrip(" ") for x in b])


def wlen(s):
    """LEN() van een alfavariabele: tot het laatste niet-spatie teken, minstens 1."""
    return max(1, len(s.rstrip(" ")))


class Tekstin:
    def __init__(self, t, d):
        self.t = t
        self.druk = Druk()
        self.b = [" " * 62] * 36  # B$(): blijft staan van de vorige brief (zoals global5)

    def run(self):
        t = self.t
        t.cls()
        t.at(2, 10).p("PUBLICITEITSBRIEVEN     DH. W. & A. ")
        self.keuze = kies_uitvoer(t, 2, 30)
        if self.keuze == 0:
            return
        try:
            self.lus()
        finally:
            if not self.druk.leeg():
                u = WangUit()
                u.stukken = [self.druk.tekst()]
                lever_af(t, u.rapport("tekstin", formulier=0, kopies=1, liggend=False), self.keuze)

    def lijst(self):
        t = self.t
        self.cs, self.ps = lees_publi()
        t.cls()
        for i in range(1, 16):
            t.p(wnum(i), self.ps[i - 1].rstrip(" "))
            t.k = max(t.k, 40)
            t.p(wnum(i + 15), self.ps[i + 14].rstrip(" "), eind="\n")
        t.p(eind="\n")

    def getal(self, prompt, leeg=None):
        while True:
            v = self.t.getal(prompt, 6, leeg=leeg)
            if isinstance(v, (int, float)):
                return int(v)
            if leeg is not None and v in ("", None):
                return leeg

    def linput(self, cur=""):
        v = self.t.invoer(None, 62, cur.rstrip(" "))
        if v in ("ESC", "END") or (v.startswith("F") and v[1:].isdigit()):
            return cur
        return v

    def lus(self):
        t = self.t
        self.lijst()
        while True:
            w = self.getal("INBR NIEUWE BRIEF=3/VOLL WIJZ BRIEF=2/BRIEF VERB=1/EINDE=0? ", leeg=0)
            if w == 0:
                return
            if w not in (1, 2, 3):
                continue
            if w in (2, 3):
                while True:
                    n = self.getal("INBRENGEN TEKST VOOR BRIEF NR (<29) : ? ")
                    if 1 <= n <= 29:
                        break
                naam = f"PUBLBR{n:02d}"
                b0 = lees_brief(naam)
                if w == 3 and b0 is not None:
                    t.p("BRIEF ", naam, " BESTAAT REEDS (DRUK RETURN) ", eind="")
                    t.invoer(None, 2)
                    continue
                if w == 2 and b0 is None:
                    t.p("BRIEF ", naam, " BESTAAT NIET (DRUK RETURN) ", eind="")
                    t.invoer(None, 2)
                    continue
                t.p("OMSCHRIJVING BRIEF")
                self.n0 = self.linput(getattr(self, "n0", ""))[:20]
                n0 = self.n0
                t.at(20, 10).p("LIJN 1 = BETREFT  / LIJN 2 = AANSPREKING ")
                t.p(eind="\n")
                b = []
                for i in range(36):
                    while True:
                        s = self.linput(self.b[i])
                        t.p(eind="\n")
                        if len(s.rstrip(" ")) < 62:
                            break
                        t.p("TEKST TE LANG,LIJN HERINBRENGEN", eind="\n")
                    b.append(_s(s, 62))
                self.b = b
                schrijf_brief(naam, b, f"TEKSTIN {naam}")
                p = list(self.ps[n - 1])
                p[0:8] = naam
                p[9:29] = n0.ljust(20)
                self.ps[n - 1] = "".join(p)[:30]
                schrijf_publi(self.cs, self.ps, f"TEKSTIN PUBLI {naam}")
            else:
                n = self.getal("NR VAN TE WIJZIGEN BRIEF? ")
                naam = f"PUBLBR{n:02d}"
                b = lees_brief(naam)
                if b is not None:
                    self.b = b
                if b is None:
                    t.p("BRIEF ", naam, " BESTAAT NIET (DRUK RETURN) ", eind="")
                    t.invoer(None, 2)
                    continue
                while True:
                    lw = self.getal("LIJNNR TE WIJZ (EINDE=0)? ", leeg=0)
                    if lw == 0:
                        break
                    if 1 <= lw <= 36:
                        b[lw - 1] = _s(self.linput(b[lw - 1]), 62)
                        t.p(eind="\n")
                schrijf_brief(naam, b, f"TEKSTIN {naam}")
            if self.getal("UITSCHRIJVEN BRIEF=RET/0=NIET? ", leeg=1) != 0:
                self.uitschrijven(n, b)
            self.lijst()

    def uitschrijven(self, n, b):
        """900-1000."""
        w = self.druk
        w.tab(40).p(self.ps[n - 1].rstrip(" "))
        w.t(wnum(1)).tab(10).p(b[0].rstrip(" "))
        w.hx("\n\n\n")
        for i in range(2, 37):
            if wlen(b[i - 1]) > 1:
                w.t(wnum(i)).tab(10).p(b[i - 1].rstrip(" "))
            else:
                w.p()
        w.hx("\f")


def start(t, d):
    Tekstin(t, d).run()
