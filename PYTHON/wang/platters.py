"""
platters.py - Wang-schijfadressen (D11, D19, D91, ...) -> .bs2-bestanden, altijd via een KOPIE.

De koppeling komt uit DEFDEVN5 (D11): $DEVICE(/D19)=D1$ & "\\plat9.bs2" enz., D1$ = i:\\platters.
De programma's lezen nooit de live platters: `kopie_nemen()` kopieert ze (alleen lezen) naar
BACKUP\\<NAAM>_<Dxx>_<datum>.BS2 en `open_platter("D19")` opent de nieuwste kopie.
"""
import datetime as dt
import glob
import os
import shutil
import threading

from . import config
from .wangbestand import Platter

LIVE = config.INSTELLINGEN.get("platters_live") or r"\\Server2012\nplplatv6\platters"
BACKUP = os.path.join(config.BRON_MAP, "BACKUP")

KAART = {
    "D11": "plat1.bs2", "D12": "plat2.bs2", "D13": "PLAT3.BS2", "D14": "plat4.bs2", "D15": "PLAT5.BS2",
    "D16": "PLAT6.BS2", "D17": "PLAT7.BS2", "D18": "Plat8.bs2", "D19": "plat9.bs2", "D1A": "plat10.bs2",
    "D1B": "plat11.bs2", "D1C": "PLAT12.BS2", "D1D": "BonHfdGeg.bs2", "D1E": "BonLnGeg.bs2",
    "D1F": "kasgeg.bs2", "D22": "platbh2.bs2", "D23": "platbh1.bs2", "D24": "platbh3.bs2",
    "D25": "platbh4.bs2", "D27": "plat27.bs2", "D29": "plat29.bs2", "D37": "plat37.bs2",
    "D39": "plat39.bs2", "D47": "plat47.bs2", "D49": "plat49.bs2", "D52": "plat52.bs2",
    "D57": "plat57.bs2", "D58": "plat58.bs2", "D59": "plat59.bs2", "D5A": "plat60.bs2",
    "D5B": "plat111.bs2", "D91": "stock.bs2", "D92": "stockl.bs2", "D93": "stockl1.bs2",
    "D95": "stockl2.bs2",
}

_open = {}
_lock = threading.Lock()


def _stam(dev):
    return os.path.splitext(KAART[dev])[0].upper()


def kopie_pad(dev):
    """Nieuwste kopie van een platter in BACKUP (None als er geen is)."""
    dev = dev.upper()
    kand = glob.glob(os.path.join(BACKUP, f"*_{dev}_*.BS2"))
    kand = [k for k in kand if "voor" not in os.path.basename(k).lower()]
    return max(kand, key=os.path.getmtime) if kand else None


def open_platter(dev):
    """Platter-object (alleen lezen) op de nieuwste kopie; gedeeld binnen het proces."""
    dev = dev.upper()
    pad = kopie_pad(dev)
    if pad is None:
        raise FileNotFoundError(f"geen kopie van {dev} ({KAART.get(dev, '?')}) in BACKUP - eerst kopie_platters.py")
    with _lock:
        p = _open.get(dev)
        if p is None or p[0] != pad:
            p = (pad, Platter(pad))
            _open[dev] = p
        return p[1]


def kopie_nemen(devs, datum=None, melding=print):
    """Kopieert live platters (alleen lezen) naar BACKUP. Bestaande kopie van vandaag wordt vervangen."""
    datum = datum or dt.date.today().isoformat()
    os.makedirs(BACKUP, exist_ok=True)
    uit = []
    for dev in devs:
        dev = dev.upper()
        bron = os.path.join(LIVE, KAART[dev])
        doel = os.path.join(BACKUP, f"{_stam(dev)}_{dev}_{datum}.BS2")
        tmp = doel + ".tmp"
        shutil.copyfile(bron, tmp)
        try:
            if os.path.exists(doel):
                os.chmod(doel, 0o666)
            os.replace(tmp, doel)
        except PermissionError:
            os.remove(tmp)
            melding(f"{dev} OVERGESLAGEN: {os.path.basename(doel)} is in gebruik (programma open?)")
            continue
        os.chmod(doel, 0o444)  # alleen lezen
        melding(f"{dev} {KAART[dev]:<15} -> {os.path.basename(doel)}")
        uit.append(doel)
    with _lock:
        _open.clear()
    return uit
