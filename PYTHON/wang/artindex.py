"""
artindex.py - snelle typenummer-index, de Python-tegenhanger van ARTKEY + ARTKIR op D91.

Op de Wang (ZKART0 regels 5970-6460):
  * ARTKEY = gesorteerd sleutelbestand in blokken van 120 sleutels x 20 bytes (10 sectoren per blok):
    17 tekens typenummer zonder spaties + 3 bytes gepakt lijst*100+lijn; 255 = einde van een blok.
  * ARTKIR = "kirkey"-tabel S$(1024): de eerste sleutel van elk blok (index op de index).
  Zoeken: eerst lineair in ARTKIR het juiste blok, dan DSKIP 10*I1 sectoren en in dat blok verder;
  bij invoegen schuift het blok op, vandaar het regelmatig reorganiseren.

Hier: één gesorteerde lijst (sleutel, lijst, lijn) in het geheugen; prefix zoeken met bisect
(O(log n), < 1 ms). De lijst wordt één keer opgebouwd uit de D91-kopie + werkkopie en bewaard in
PYTHON\\cache\\artindex.pkl; ze wordt vanzelf vernieuwd als de D91-kopie of de werkkopie verandert.
"""
import bisect
import os
import pickle
import threading

from .config import CACHE as CACHEMAP
from .data import data, sleutel
from .prijzen import Rekenaar, artikel_codes

CACHE = os.path.join(CACHEMAP, "artindex.pkl")
_lock = threading.Lock()
_index = None  # (stempel, sleutels[], rijen[])


def _stempel(d):
    st = os.stat(d.pad_d91)
    return (d.pad_d91, st.st_mtime_ns, d.werk_stempel())


def _bouw(d):
    rek = Rekenaar(d, d.datum)
    rijen = []
    for naam in d.lijstnamen():
        if naam in (".", "", "9999"):
            continue
        l = d.lijst_alleen_lezen(naam)
        if l is None:
            continue
        for i, a in l.gevuld():
            try:
                vp = rek.prijs(l, a, 1).incl
            except Exception:  # noqa: BLE001
                vp = 0.0
            rijen.append((sleutel(a["A6"]), naam, i, a["A6"], a["B6"], a["S6"][0],
                          artikel_codes(a)["status"], vp))
    rijen.sort()
    return rijen


def index():
    """Geeft (sleutels, rijen); bouwt of laadt de index indien nodig."""
    global _index
    d = data()
    with _lock:
        st = _stempel(d)
        if _index is not None and _index[0] == st:
            return _index[1], _index[2]
        rijen = None
        if os.path.exists(CACHE):
            try:
                with open(CACHE, "rb") as f:
                    c_st, c_rijen = pickle.load(f)
                if c_st == st:
                    rijen = c_rijen
            except Exception:  # noqa: BLE001
                rijen = None
        if rijen is None:
            rijen = _bouw(d)
            os.makedirs(os.path.dirname(CACHE), exist_ok=True)
            tmp = CACHE + ".tmp"
            try:
                with open(tmp, "wb") as f:
                    pickle.dump((st, rijen), f)
                os.replace(tmp, CACHE)  # gedeelde map: andere stations lezen nooit een half bestand
            except OSError:
                pass
        _index = (st, [r[0] for r in rijen], rijen)
        return _index[1], _index[2]


def zoek(tekst):
    """Alle artikels waarvan het typenummer (zonder spaties, hoofdletters) begint met `tekst`, gesorteerd."""
    sleutels, rijen = index()
    k = sleutel(tekst)
    i = bisect.bisect_left(sleutels, k)
    uit = []
    while i < len(rijen) and sleutels[i].startswith(k):
        uit.append(rijen[i])
        i += 1
    return uit


def op_achtergrond():
    """Bij het starten van het menu: index alvast klaarzetten (laden of opbouwen)."""
    threading.Thread(target=lambda: _veilig(index), daemon=True).start()


def _veilig(f):
    try:
        f()
    except Exception:  # noqa: BLE001
        pass
