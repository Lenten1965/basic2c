"""
data.py - gegevens voor de Python-versie van MENU.TZA.

Bronnen (alleen lezen):
  * stocklijsten, LIJSTEN, TOESLAG, RECUPEL8, NBTWCD: een KOPIE van platter D91 (stock.bs2),
    standaard de nieuwste BACKUP\\STOCK_D91_*.BS2. De echte platter wordt nooit geopend.
  * klanten en leveranciers: EXPORT\\KLANTEN.TSV / KLANTCIJ.TSV en EXPORT\\uit\\*.csv (CL-export).
  * het grote "0000"-artikelbestand: EXPORT\\uit\\artikels_0000.csv.

Schrijven gebeurt uitsluitend in PYTHON\\werkkopie (JSON per gewijzigde lijst + logboek).
De lijst-structuren gebruiken dezelfde namen als in de BASIC-programma's:
  hoofd   B5 A4 A5 B4 P4(6) P5 H4 C4(8) S4(18) S5(6) C5(7)
  artikel B7 A6 A7 B6 P6(6) P7 H6 C6(8) S6(18) S7(6) C7(7)
"""
import copy
import csv
import datetime as dt
import glob
import json
import os
import threading
import time

from .wangbestand import Platter, tekst, unpack, wang_getal

from . import config, sloten
from .config import STATION, WERK, schrijf_json
from .sloten import Gelijktijdig  # noqa: F401  (hier altijd geïmporteerd door de taken)

PYMAP = config.PROGMAP
BASIS = config.BRON_MAP
EXPORT = os.path.join(BASIS, "EXPORT")
UIT = os.path.join(EXPORT, "uit")


HOOFDVELDEN = ["B5", "A4", "A5", "B4", "P4", "P5", "H4", "C4", "S4", "S5", "C5"]
ARTVELDEN = ["B7", "A6", "A7", "B6", "P6", "P7", "H6", "C6", "S6", "S7", "C7"]

NAMEN_PRIJSCD = ["AANBEVOLEN VERKOOPPRIJS", "FABRIEKSPRIJS", "NETTOPRIJS VOORTVERKOPER", "WITTE PRIJS",
                 "VERKOOPPRIJS", "ELEKTRO PIETERS PRIJS", "VERKOOPPRIJS GEPLAATST",
                 "NETTOPR VOORTVERKOPER (6 STUK)", "UITSL SIEMENS PERSONEEL"]


def instellingen():
    return config.INSTELLINGEN


def d91_pad():
    pad = instellingen().get("d91_kopie")
    if pad:
        return pad if os.path.isabs(pad) else os.path.join(BASIS, pad)
    kand = sorted(glob.glob(os.path.join(BASIS, "BACKUP", "STOCK_D91_*.BS2")))
    if not kand:
        raise FileNotFoundError("geen kopie van D91 gevonden in BACKUP (STOCK_D91_*.BS2)")
    return kand[-1]


def _hoofd(v):
    B5, A4, A5, B4, P4, P5, H4, C4, S4, S5, C5 = v
    return {"B5": tekst(B5), "A4": tekst(A4), "A5": tekst(A5), "B4": tekst(B4),
            "P4": unpack(P4, 8), "P5": unpack(P5, 16)[0], "H4": tekst(H4), "C4": unpack(C4, 6),
            "S4": unpack(S4, 7, True), "S5": unpack(S5, 6), "C5": unpack(C5, 4)}


def _artikel(v):
    B7, A6, A7, B6, P6, P7, H6, C6, S6, S7, C7 = v
    return {"B7": tekst(B7), "A6": tekst(A6), "A7": tekst(A7), "B6": tekst(B6),
            "P6": unpack(P6, 8), "P7": unpack(P7, 16)[0], "H6": tekst(H6), "C6": unpack(C6, 6),
            "S6": unpack(S6, 5, True), "S7": unpack(S7, 6), "C7": unpack(C7, 4)}


def s4_plus(s4, i, delta):
    """S4(i) = S4(i) + delta, met delta in de eenheid van P6 (centen; BEF bij een BEF-lijst).
    S4 staat op de platter in tienden van die eenheid: de Wang-programma's doen S4*10/100 ("EURO KOMMA",
    euro) of S4*10 (BEF) bij het lezen en ROUND(S4*100/10) / ROUND(S4/10) bij het wegschrijven."""
    v = s4[i] + delta / 10
    s4[i] = int(v + 0.5 + 1e-9) if v >= 0 else -int(-v + 0.5 + 1e-9)


def leeg_artikel():
    return {"B7": "", "A6": ".", "A7": ".", "B6": "", "P6": [0] * 6, "P7": 0, "H6": ".",
            "C6": [0] * 8, "S6": [0] * 18, "S7": [0] * 6, "C7": [0] * 7}


def is_leeg(a):
    return a is None or a["A6"].strip() in (".", "")


class Lijst:
    """Een stocklijst: hoofd + 44 artikels (index 1..44, None of leeg_artikel = lege lijn)."""

    def __init__(self, naam, hoofd, artikels, werkkopie=False):
        self.naam = naam
        self.hoofd = hoofd
        self.artikels = artikels  # lijst van 45, index 0 ongebruikt
        self.werkkopie = werkkopie
        self.versie = None  # versie van het werkbestand bij het lezen (None = kwam van de platter)

    # afgeleide gegevens zoals in PRIJSLS2 / STOCKLS0
    @property
    def euro(self):
        return self.hoofd["S5"][2] // 10 ** 5 == 1

    @property
    def lijstcodes(self):
        """K(1..6): cijfers van S5(1) -> welke prijscodes (1..9) op de prijslijst komen."""
        s = self.hoofd["S5"][0]
        return [(s // 10 ** (6 - x)) % 10 for x in range(1, 7)]

    @property
    def met_toeslag(self):  # L7
        return (self.hoofd["S5"][2] // 10 ** 4) % 10

    @property
    def met_siemenscd(self):  # L8
        return (self.hoofd["S5"][2] // 10 ** 3) % 10

    @property
    def soort(self):  # M2
        return self.hoofd["C5"][1] % 10

    def coef(self, x):
        """C4(x)/10^5 van het lijsthoofd (x = 1..8)."""
        return self.hoofd["C4"][x - 1] / 10 ** 5

    def bedrag(self, centen):
        return centen / 100 if self.euro else float(centen)

    def gevuld(self):
        for i in range(1, 45):
            a = self.artikels[i]
            if not is_leeg(a):
                yield i, a

    def naar_json(self):
        return {"naam": self.naam, "hoofd": self.hoofd, "artikels": self.artikels[1:]}

    @staticmethod
    def van_json(d):
        return Lijst(d["naam"], d["hoofd"], [None] + d["artikels"], werkkopie=True)


class Data:
    """Alle gegevens, lui geladen. Eén instantie per station; de werkkopie is gedeeld tussen de stations
    (schrijfsloten per record + versiecontrole)."""

    def __init__(self):
        self.lock = threading.RLock()
        self.pad_d91 = d91_pad()
        self.platter = Platter(self.pad_d91)
        cat = self.platter.catalogus()
        velden, _ = self.platter.record(cat["LIJSTEN"][0])
        self._lijsten_orig = [n if n.strip() and n[0] not in ".ÿ" else "." for n in (tekst(v) for v in velden)][:1000]
        # TOESLAG, RECUPEL8 en SIECODE kunnen in de werkkopie gewijzigd zijn (LIJSTIN0 jobs 5-8): die komen uit
        # de overlay werkkopie\\platters\\D91.json (platters.schrijf_da), de D91-kopie zelf blijft ongewijzigd.
        from . import platters
        platters._omleiding.setdefault("D91", (self.pad_d91, "D91"))
        btw = self.platter.getallen("NBTWCD")
        self.btw = [x for x in btw if isinstance(x, float)][:50]
        self.btw_tekst = [tekst(x) for x in btw if not isinstance(x, float)][:50]
        self._cache = {}
        self._klanten = None
        self._lev = None
        self._art0 = None
        os.makedirs(os.path.join(WERK, "lijsten"), exist_ok=True)
        self._namen_versie = None

    # ---------- bron
    def bron_tekst(self):
        d = dt.datetime.fromtimestamp(os.path.getmtime(self.pad_d91))
        return f"{os.path.basename(self.pad_d91)} ({d:%d/%m/%y %H:%M})"

    # ---------- LIJSTEN
    def lijstnamen(self):
        p = os.path.join(WERK, "lijstnamen.json")
        self._namen_versie = _versie(p)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                return json.load(f)
        return list(self._lijsten_orig)

    def bewaar_lijstnamen(self, namen):
        p = os.path.join(WERK, "lijstnamen.json")
        with self.schrijfslot("lijstnamen"):
            if _versie(p) != self._namen_versie:
                raise Gelijktijdig("LIJSTNAMEN INTUSSEN GEWIJZIGD OP EEN ANDER STATION")
            schrijf_json(p, namen)
            self._namen_versie = _versie(p)

    def lijst_bestaat(self, naam):
        return naam in self.lijstnamen()

    def heeft_werkkopie(self):
        return os.path.exists(os.path.join(WERK, "lijstnamen.json")) or bool(
            glob.glob(os.path.join(WERK, "lijsten", "*.json"))) or bool(
            glob.glob(os.path.join(WERK, "platters", "*.json")))

    def is_gewijzigd(self, naam):
        return os.path.exists(self._werkpad(naam))

    def _werkpad(self, naam):
        return os.path.join(WERK, "lijsten", naam.replace("/", "_") + ".json")

    def lijst(self, naam):
        """Lijst ophalen: eerst de werkkopie, anders de D91-kopie. None als de lijst niet bestaat."""
        with self.lock:
            p = self._werkpad(naam)
            if os.path.exists(p):
                v = _versie(p)
                with open(p, encoding="utf-8") as f:
                    l = Lijst.van_json(json.load(f))
                l.versie = v
                return l
            if naam not in self.lijstnamen():
                return None
            if naam in self._cache:
                return copy.deepcopy(self._cache[naam])
            l = self._lees_platter(naam)
            if l is not None:
                self._cache[naam] = l
                return copy.deepcopy(l)
            return None

    def lijst_alleen_lezen(self, naam):
        """Zoals lijst(), maar zonder kopie en zonder cache: voor het snel opbouwen van de zoekindex."""
        p = self._werkpad(naam)
        if os.path.exists(p):
            return self.lijst(naam)
        return self._cache.get(naam) or self._lees_platter(naam)

    def _lees_platter(self, naam):
        with self.lock:
            cat = self.platter.catalogus()
            if naam not in cat:
                return None
            b = cat[naam][0]
            hoofd = _hoofd(self.platter.velden(b))
            arts = [None]
            for j in range(1, 45):
                a = _artikel(self.platter.velden(b + j))
                arts.append(None if is_leeg(a) else a)
            return Lijst(naam, hoofd, arts)

    def bewaar_lijst(self, lijst, reden):
        """Schrijft ALLEEN naar PYTHON\\werkkopie, nooit naar de platter."""
        p = self._werkpad(lijst.naam)
        with self.lock, self.schrijfslot(f"lijst_{lijst.naam}"):
            nu = _versie(p)
            if nu != lijst.versie:
                raise Gelijktijdig(f"LIJST {lijst.naam} INTUSSEN GEWIJZIGD OP {_door(p)}")
            inhoud = lijst.naar_json()
            inhoud["gewijzigd_door"] = STATION
            inhoud["gewijzigd_op"] = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"
            schrijf_json(p, inhoud)
            lijst.versie = _versie(p)
            self.log(f"{lijst.naam}: {reden}")

    def schrijfslot(self, naam=None, wacht=10.0, oud=60.0):
        """Schrijfslot in de gedeelde werkkopie (zie sloten.py).
        naam=None: de hele werkkopie (zoals vroeger); naam="lijst_0062", "0000", ...: alleen dat record,
        zodat stations die verschillende gegevens bewaren elkaar niet ophouden."""
        return sloten.slot(naam, wacht=wacht, oud=oud)

    def werk_stempel(self):
        """Verandert telkens er iets in de werkkopie bewaard wordt (voor de zoekindex)."""
        st = []
        for root in (WERK, os.path.join(WERK, "lijsten")):
            if os.path.isdir(root):
                for e in os.scandir(root):
                    if e.is_file() and not e.name.startswith(".") and not e.name.endswith(".tmp"):
                        st.append((e.name, e.stat().st_mtime_ns))
        return tuple(sorted(st))

    def verkoopgroepen(self):
        """VERKGR (A$(98)35, op D18 = plat8.bs2): namen van de artikel-/verkoopgroepen, uit de nieuwste kopie."""
        if getattr(self, "_verkgr", None) is None:
            self._verkgr = []
            kand = sorted(glob.glob(os.path.join(BASIS, "BACKUP", "PLAT8_D18_*.BS2")))
            if kand:
                p = Platter(kand[-1])
                try:
                    v, _ = p.record(p.catalogus()["VERKGR"][0])
                    self._verkgr = [tekst(x) for x in v]
                except (KeyError, ValueError):
                    pass
                p.sluit()
        return self._verkgr

    def schrap_werkbestand(self, naam):
        p = self._werkpad(naam)
        with self.schrijfslot(f"lijst_{naam}"):
            if os.path.exists(p):
                os.remove(p)

    def log(self, tekst_):
        # één write per regel: meerdere stations kunnen tegelijk aan het gedeelde logboek toevoegen
        regel = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {STATION:<12} {tekst_}\n"
        with open(os.path.join(WERK, "wijzigingen.log"), "a", encoding="utf-8") as f:
            f.write(regel)

    def alle_lijsten(self):
        for n in self.lijstnamen():
            if n in (".", "", "9999"):
                continue
            l = self.lijst(n)
            if l is not None:
                yield l

    # ---------- prijsgegevens (D91 + overlay in de werkkopie)
    def d91(self):
        """De D91-kopie met de wijzigingen uit de werkkopie (overlay) erover."""
        from . import platters
        with self.lock:
            pad = platters.overlay_pad("D91")  # werkkopie\\platters\\D91.json
            try:
                st = os.stat(pad)
                st = (st.st_mtime_ns, st.st_size)
            except OSError:
                st = None
            if st != getattr(self, "_d91_stempel", "?"):
                ov = {}
                if st is not None:
                    with open(pad, encoding="utf-8") as f:
                        ov = {int(k): bytes.fromhex(v) for k, v in json.load(f).items()}
                self.platter.overlay = ov  # in één keer: andere threads lezen ondertussen gewoon verder
                self.platter._cat = None
                self._d91_stempel = st
                self._prijs_cache = {}
            return self.platter

    def _gecached(self, sleutel_, f):
        nu = time.monotonic()
        if nu - getattr(self, "_d91_gezien", 0) > 2:  # de overlay hoogstens om de 2 s opnieuw nakijken
            self._d91_gezien = nu
            self.d91()
        if sleutel_ not in self._prijs_cache:
            self._prijs_cache[sleutel_] = f()
        return self._prijs_cache[sleutel_]

    @property
    def toeslag(self):
        """T2(1..55) uit TOESLAG: 1-7 = toeslagcoeff., 8 = referentie koperkoers, 9 = koperfactor, 10-15 = zilver."""
        p = self.platter
        return self._gecached("TOESLAG", lambda: [wang_getal(v) for v in p.record(p.catalogus()["TOESLAG"][0])[0]][:55])

    @property
    def recupel(self):
        """R00(i,j) = recupel[(i-1)*2 + j-1] uit RECUPEL8 (euro)."""
        return self._gecached("RECUPEL8", lambda: self.platter.getallen("RECUPEL8")[:200])

    def recupel_bestand(self, naam="RECUPEL8"):
        """RECUPEL8/RECUPEL6: (R00 100x2 als lijst van 200, R01(100), R00$(100) tekst)."""
        p = self.d91()
        v, _ = p.ruwe_velden(p.catalogus()[naam][0])
        return [float(x) for x in v[:200]], [float(x) for x in v[200:300]], [tekst(x) for x in v[300:400]]

    def siecode(self):
        """SIECODE: 10 records van 100 prijzen (Siemens/BSH-prijscode 1..1000 -> T1)."""
        p = self.d91()
        b, e = p.catalogus()["SIECODE"]
        uit = []
        for k in range(10):
            uit += [float(x) for x in p.ruwe_velden(b + 4 * k)[0]][:100]
        return uit

    def recupel_bedrag(self, code, kolom):
        if not 1 <= code <= 100:
            return 0.0
        return self.recupel[(code - 1) * 2 + kolom - 1]

    def recupel_kolom(self, datum):
        """R11: 1 vanaf de omschakeldatum in R00(100,1) (JJJJMM), anders 2."""
        jjjjmm = datum.year * 100 + datum.month
        return 1 if jjjjmm >= self.recupel[198] else 2

    def btw_procent(self, code):
        if 1 <= code <= 10:
            return self.btw[code - 1]
        return 0.0

    # ---------- klanten, leveranciers, 0000
    def klanten(self):
        if self._klanten is None:
            k = {}
            with open(os.path.join(UIT, "klanten.csv"), encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    k[int(r["nr"])] = r
            ruw = os.path.join(EXPORT, "KLANTEN.TSV")
            if os.path.exists(ruw):
                with open(ruw, encoding="latin-1") as f:
                    kop = f.readline().rstrip("\r\n").split("\t")
                    for regel in f:
                        d = dict(zip(kop, regel.rstrip("\r\n").split("\t")))
                        try:
                            nr = int(d["NR"])
                        except ValueError:
                            continue
                        if nr in k:
                            k[nr]["K"] = d.get("K", "0")
                            k[nr]["STRAAT_RUW"] = d.get("STRAAT", "")
                            k[nr]["STAD_RUW"] = d.get("STAD", "")
            self._klanten = k
        return self._klanten

    def leveranciers(self):
        if self._lev is None:
            self._lev = {}
            with open(os.path.join(UIT, "leveranciers.csv"), encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    self._lev[int(r["nr"])] = r
        return self._lev

    def artikels_0000(self):
        """Het "0000"-bestand (export) met de wijzigingen uit werkkopie/0000.json erover
        (taak 28 jobs 2, 3, 6): {"wijz": {rec: rij of null (gewist)}}."""
        p = os.path.join(WERK, "0000.json")
        v = _versie(p)
        if self._art0 is None or getattr(self, "_art0_v", None) != v:
            basis = []
            q = os.path.join(UIT, "artikels_0000.csv")
            if os.path.exists(q):
                with open(q, encoding="utf-8") as f:
                    basis = list(csv.DictReader(f))
            w = self.wijz_0000()
            uit = []
            gezien = set()
            for r in basis:
                gezien.add(r["rec"])
                if r["rec"] in w:
                    if w[r["rec"]] is not None:
                        uit.append(w[r["rec"]])
                else:
                    uit.append(r)
            uit += [x for k, x in w.items() if k not in gezien and x is not None]
            self._art0, self._art0_v = uit, v
        return self._art0

    def wijz_0000(self):
        try:
            with open(os.path.join(WERK, "0000.json"), encoding="utf-8") as f:
                return json.load(f).get("wijz", {})
        except (OSError, ValueError):
            return {}

    def bewaar_0000(self, wijz, reden):
        """wijz = {rec: rij of None}; samengevoegd met wat er al in de werkkopie staat."""
        p = os.path.join(WERK, "0000.json")
        with self.lock, self.schrijfslot("0000"):
            w = self.wijz_0000()
            w.update(wijz)
            schrijf_json(p, {"wijz": w})
            self.log(f"0000: {len(wijz)} artikels - {reden}")
        self._art0 = None


def _versie(p):
    try:
        st = os.stat(p)
        return (st.st_mtime_ns, st.st_size)
    except FileNotFoundError:
        return None


def _door(p, slot=False):
    """Welk station schreef dit bestand (of heeft het slot)?"""
    try:
        with open(p, encoding="utf-8") as f:
            if slot:
                return f.read().strip() or "ANDER STATION"
            return json.load(f).get("gewijzigd_door", "ANDER STATION")
    except (OSError, ValueError):
        return "ANDER STATION"


def sleutel(t):
    """Zoeksleutel voor een typenummer zoals ARTKEY: zonder spaties, hoofdletters, 17 tekens."""
    return t.replace(" ", "").upper()[:17]


_data = None


def data():
    global _data
    if _data is None:
        _data = Data()
    return _data
