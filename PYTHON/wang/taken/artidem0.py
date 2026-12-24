"""
JO 16 - LIJST DUBBELE ARTIKELS (ARTIDEM0, D52, "LIJST MET DUBBELE ARTIKELS").

Zoals global5: het sleutelbestand ARTKEY (D91, 120 sleutels van 20 tekens per record) wordt doorlopen;
twee opeenvolgende sleutels met dezelfde eerste 17 tekens wijzen naar twee artikels (lijst*100 + plaats
in de laatste 3 tekens). Van elk artikel wordt het typenr zonder spaties, '-' en '/' genomen (of de
barcode als de sleutel bij de barcode hoort); zijn die gelijk, dan komen beide artikels op de lijst
(lijstnr, C7(7) MOD 100, typenr, barcode).
De artikels komen uit de werkkopie als die er is, ARTKEY zelf uit de D91-kopie (Python schrijft ARTKEY
niet, zie ARTHAAL7). global5 leest de artikels met T9=1: niets wordt bezet gezet, dit programma leest alleen.
global5 stopt met "Fout in key bestand" als een sleutel niet bij zijn artikel past: hier wordt dat gemeld
en gaat de lijst verder.
"""
from ..gemeen import SO, WangUit, cnv, druk_return, kies_uitvoer, lever_af, tab, wnum
from ..relaties import dc
from ..wangbestand import unpack


def _zonder(s):
    """' ' & '-' & '/' UIT TYPENR (1330)."""
    return "".join(c for c in s if c not in " -/")


class Artidem:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.a, self.a1 = "", ""
        self.n0 = ""
        self.art = None
        self.fouten = []

    def open(self, p1):
        """OPENEN LIJST/ARTIKEL (1120): zet N0$, A6$/A$/A1$, B6 en C7(7); bij P1=202020 of P3=0 blijft
        alles van het vorige artikel staan (zoals global5)."""
        if p1 == 202020:
            return
        p2, p3 = p1 // 100, p1 % 100
        if p3 == 0:
            return
        self.n0 = f"{p2:04d}"[-4:]
        l = self.d.lijst(self.n0)
        a = l.artikels[p3] if l is not None and 1 <= p3 <= 44 else None
        if a is None:
            a = {"A6": "", "A7": "", "P7": 0, "C7": [0] * 7}
        self.art = a
        self.a = _zonder(a["A6"])
        self.a1 = _zonder(a["A7"]).upper()

    def controle(self, key):
        """870-900: past de sleutel bij typenr, 2e typenr of barcode?"""
        if key[:17] == self.a[:17].ljust(17) or key[:17] == self.a1[:17].ljust(17):
            return
        self.a = cnv(self.art["P7"], "#############")
        if key[:13] != self.a[:13]:
            self.fouten.append(key[:17].rstrip())

    def maak(self):
        t = self.t
        uit = WangUit()
        uit.p(SO + "LIJST DUBBELE TYPENRS - ONZE STOCKLIJSTEN  " + wnum(int(self.d.datum.strftime("%d%m%y"))))
        uit.p("\n\n")  # PRINT HEX(0A0A)
        l9, l09 = 1, 46
        s = " " * 20
        at0 = 0
        t.at(20, 0).p("ARTIKEL : ")
        for b in dc("D91", "ARTKEY"):
            b = bytes(b)
            for i in range(0, len(b) - 19, 20):
                k = b[i:i + 20]
                if k[0] == 255:
                    break
                at0 += 1
                key = k.decode("latin-1")
                if key[:17] != s[:17]:
                    s = key
                    continue
                self.open(unpack(k[17:20], 6)[0])
                if at0 % 200 == 0:
                    t.at(21, 0, 80).p(key[:17])
                self.controle(key)
                a2, b06, n1, c7 = self.a, self.art["P7"], self.n0, self.art["C7"][6] % 100
                a6_2 = self.art["A6"]
                self.open(unpack(s.encode("latin-1")[17:20], 6)[0])
                self.controle(s)
                if self.a == a2:
                    uit.p(tab(tab(tab(self.n0, 17) + wnum(self.art["C7"][6] % 100), 34) + self.art["A6"], 59)
                          + wnum(self.art["P7"]))
                    uit.p(tab(tab(tab(n1, 17) + wnum(c7), 34) + a6_2, 59) + wnum(b06))
                    uit.p("\n")  # PRINT HEX(0A)
                    l9 += 3
                    if l9 > l09:
                        l9, l09 = 1, 50
                        uit.ff()
                s = key
        uit.ff()
        return uit, at0

    def run(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 10).p("LIJST VAN DUBBELE ARTIKELS")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            t.at(10, 10)
            y = t.getal("OPZOEKEN STARTEN=1/ EINDE=0 : ", 2, "1")
            if not y:
                return
            uit, at0 = self.maak()
            if self.fouten:
                druk_return(t, f"FOUT IN KEY BESTAND bij {len(self.fouten)} sleutel(s), bv. {self.fouten[0]}"[:66], 19, 0)
            t.at(22, 0, 80)
            druk_return(t, f"AANTAL KEYS OVERLOPEN: {at0}", 22, 0)
            lever_af(t, uit.rapport("artidem0", liggend=False), keuze)
            return


def start(t, d):
    Artidem(t, d).run()
