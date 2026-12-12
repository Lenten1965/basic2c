"""
ST 31 - ALFABETISCHE SORT. ARTIKELS (ARTHAAL7, D52, "OPHALEN VAN DE KEYS VOOR DE ARTIKELS", 16/07/05).

Zoals vanuit het menu (QI<>1): "VRIJMAKEN BEZETTE ARTIKEL" (JA=RETURN / NEE=2) en "STOPPEN BIJ BEZETTE
ARTIKEL", dan voor alle lijsten van LIJSTEN tot "9999": bezette lijsthoofden en artikels (B5$/B7$ <> "z")
worden vrijgemaakt (werkkopie), en per artikel de sleutels (17 tekens + PACK(######) lijst*100+lijn):
typenr A6$ en typenr leverancier A7$ (zonder spaties, '-' en '/', in hoofdletters; A7$ alleen als het
verschilt van A6$) en de barcode B6 (13 cijfers). Daarna het overzicht zoals 2450-2560.
Op de Wang worden de sleutels gesorteerd en in ARTKEY/ARTKIR (D91) gezet; Python zoekt met zijn eigen
index (artindex.py, uit de lijsten zelf), die hier opnieuw opgebouwd wordt. ARTKEY/ARTKIR worden niet
nagebootst. Daarna terug naar het menu (zoals op de Wang laadt het menu FILEWIJ0 alleen bij QI=1).
"""
from .. import artindex, config
from ..data import Gelijktijdig
from ..gemeen import cnv, druk_return, wnum
from ..wangbestand import pack

MAX_KEYS = 98304


def _zonder(a1, teken):
    """VERWIJDEREN SPATIES / '-' / '/' (4640-4730): elk teken vóór de laatste niet-spatie verdwijnt."""
    while True:
        l0 = len(a1.rstrip(" "))  # LEN() telt de afsluitende spaties niet mee
        p0 = a1.find(teken) + 1
        if l0 <= p0 or p0 == 0:
            return a1
        a1 = a1[:p0 - 1] + a1[p0:l0] + " " + a1[l0:]


def _sleutel(a):
    a1 = _zonder(a.ljust(20)[:20], " ")
    a1 = _zonder(a1, "-")
    a1 = _zonder(a1, "/")
    a1 = "".join(chr(ord(c) - 32) if "a" <= c <= "z" else c for c in a1)
    return a1.replace("_", "\xa0")  # de Wang-underscore is HEX(A0) (wangbestand.alfa maakt er '_' van)


class Arthaal7:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.t0 = int(config.station().get("terminal", 1))

    def g(self, rij, prompt, voorstel):
        t = self.t
        while True:
            t.at(rij, 10)
            v = t.getal(prompt, 2, voorstel, leeg=1)
            if isinstance(v, (int, float)):
                return int(v)

    def vraag(self):
        t = self.t
        while True:  # 650
            t.cls()
            t.at(2, 10).p("OPHALEN VAN ARTIKELKEYS ")
            if t.invoer("(OK=RETURN / EINDE=0) : ", 1) == "0":
                return None
            while True:  # 680
                y1 = self.g(4, "VRIJMAKEN BEZETTE ARTIKEL (NEE=2 / JA=RETURN / EINDE=0) : ", "1")
                if y1 == 0:
                    break
                if y1 not in (1, 2):
                    continue
                if y1 == 2:
                    return y1, 2
                while True:  # 700
                    y2 = self.g(6, "STOPPEN BIJ BEZETTE ARTIKEL (NEE=2 / JA=RETURN / EINDE=0) : ", "1")
                    if y2 in (0, 1, 2):
                        break
                if y2 == 0:
                    continue
                return y1, y2

    def bezet(self, soort, naam, b, y1, y2):
        """VRIJ MAKEN LIJSTHOOFD/ARTIKEL (3460/3540): True = vrijmaken (B$ = "z")."""
        if y1 == 2:
            return False
        if y2 != 2 and b[:1] != "b":
            try:
                t8 = int(b[:1].encode("latin-1")[0] >> 4) * 10 + (b[:1].encode("latin-1")[0] & 15)
            except (IndexError, UnicodeEncodeError):
                t8 = 0
            if t8 != self.t0:
                t = self.t
                tekst = f"{soort} : {naam} BEZET DR TERM {wnum(t8)}"
                t.at(11, 2).p(tekst)
                t.at(12, 2)
                t.invoer("DRUK RETURN (0=EINDE) : ", 1)
        return True

    def run(self):
        t, d = self.t, self.d
        keuze = self.vraag()
        if keuze is None:
            return
        y1, y2 = keuze
        t.at(8, 10).p("VULLEN VAN FILE 'WERK8194' MET FF")
        t.at(12, 10).p("LIJST: ")
        tel = dict.fromkeys(("t1", "t2", "t3", "t03", "t4", "t5", "t6", "t7", "t07"), 0)
        keys = []
        namen = list(d.lijstnamen())[:1000]
        fout = None
        for i, naam in enumerate(namen, 1):
            if naam == "9999":
                tel["t5"] = 999 - i
                break
            if naam[:1] == "\xff":
                break
            try:
                l_nr = int(naam)
            except ValueError:
                fout = "FOUT IN LIJSTNAAM"
                break
            lijst = d.lijst(naam)
            if lijst is None:
                continue
            t.at(12, 20).p(naam)
            gewijzigd = False
            if lijst.hoofd["B5"][:1] != "z":
                if self.bezet("LIJST", lijst.hoofd["A4"], lijst.hoofd["B5"], y1, y2):
                    lijst.hoofd["B5"] = "z"
                    gewijzigd = True
                tel["t1"] += 1
            for i1 in range(1, 45):
                a = lijst.artikels[i1] if i1 < len(lijst.artikels) else None
                if a is None or a["A6"].rstrip(" ") == ".":
                    tel["t7"] += 1
                    tel["t07"] += 1
                    continue
                if a["A7"].rstrip(" ") == ".":
                    tel["t07"] += 1
                if a["B7"][:1] != "z":
                    if self.bezet("ARTIKEL", a["A6"], a["B7"], y1, y2):
                        a["B7"] = "z"
                        gewijzigd = True
                    tel["t2"] += 1
                p1 = pack([l_nr * 100 + a["C7"][6] % 100], 6, False)
                a3 = _sleutel(a["A6"])
                keys.append(a3[:17].encode("latin-1", "replace") + p1)
                tel["t3"] += 1
                tel["t6"] += 1
                if a["A7"].rstrip(" ") not in (".",) and a["A7"] != a["A6"]:
                    a1 = _sleutel(a["A7"])
                    if a3[:20] != a1[:20]:
                        keys.append(a1[:17].encode("latin-1", "replace") + p1)
                        tel["t03"] += 1
                        tel["t6"] += 1
                b6 = int(a["P7"])
                if b6 != 0:
                    if b6 >= 10 ** 13:
                        fout = "fout in barcd"
                        break
                    keys.append(cnv(b6, "#############").replace(" ", "0").ljust(17).encode() + p1)
                    tel["t4"] += 1
                    tel["t6"] += 1
            if gewijzigd:
                try:
                    d.bewaar_lijst(lijst, "ARTHAAL7 vrijmaken")
                except Gelijktijdig as e:
                    fout = str(e)
            if fout:
                break
        if fout:
            t.p(fout)
            t.p("Programma 'SORTEREN ARTIKELS' is niet correct verlopen")
            t.invoer("DRUK RETURN: ", 1)
            return
        keys.sort()
        self.keys = keys
        r = len(keys) // 120 + 1
        a_ = int(r * 10 / 8192 * 120) + 2
        t.cls()
        t.at(14, 0).p("UITSPLITSEN WERK8194 NAAR ARTKEY")
        t.at(15, 10).p(wnum(a_) + " KEYS OP 120")
        artindex.index()
        t.at(17, 0).p("VULLEN VAN ARTKIR")
        regels = [("AANTAL BEZETTE LIJSTHOOFDEN : ", tel["t1"]), ("AANTAL BEZETTE ARTIKELS : ", tel["t2"]),
                  ("AANTAL GEVONDEN ARTIKELS : ", tel["t3"]),
                  ("AANTAL GEVONDEN ARTIKELS met LEV TYPE : ", tel["t03"]),
                  ("AANTAL GEVONDEN BARCODES : ", tel["t4"]),
                  ("AANTAL LEGE PLAATSEN IN BESTAANDE LIJSTEN : ", tel["t7"]),
                  ("AANTAL LEGE TYPENR 2 IN BESTAANDE LIJSTEN : ", tel["t07"]),
                  ("AANTAL NOG BESCHIKBARE LIJSTEN : ", tel["t5"]),
                  ("TOTAAL AANTAL LEGE PLAATSEN VOOR ARTIKELS : ", tel["t7"] + tel["t5"] * 44),
                  ("MAX AANTAL KEYS MOGELIJK : ", MAX_KEYS), ("AANTAL KEYS AANGEMAAKT :", tel["t6"]),
                  ("AANTAL VRIJE KEYS AANGEMAAKT :", MAX_KEYS - tel["t6"])]
        t.cls()
        for r, (tekst, v) in enumerate(regels):
            t.at(2 + r, 0).p(tekst + wnum(v))
        t.at(2 + len(regels), 0)
        t.invoer("DRUK RETURN : ", 1)


def start(t, d):
    Arthaal7(t, d).run()
