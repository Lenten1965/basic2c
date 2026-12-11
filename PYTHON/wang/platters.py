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
from .wangbestand import Platter, record_sectoren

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
_omleiding = {}  # dev -> (pad van een andere .bs2, naam van de overlay), zie omleiden()


def _stam(dev):
    return os.path.splitext(KAART[dev])[0].upper()


def kopie_pad(dev):
    """Nieuwste kopie van een platter in BACKUP (None als er geen is)."""
    dev = dev.upper()
    if dev in _omleiding:
        return _omleiding[dev][0]
    kand = glob.glob(os.path.join(BACKUP, f"*_{dev}_*.BS2"))
    kand = [k for k in kand if "voor" not in os.path.basename(k).lower()]
    return max(kand, key=os.path.getmtime) if kand else None


def open_platter(dev):
    """Platter-object (alleen lezen) op de nieuwste kopie; gedeeld binnen het proces.
    De sectoren die Python 'wegschreef' (schrijf_da) komen uit de overlay in de werkkopie."""
    dev = dev.upper()
    pad = kopie_pad(dev)
    if pad is None:
        raise FileNotFoundError(f"geen kopie van {dev} ({KAART.get(dev, '?')}) in BACKUP - eerst kopie_platters.py")
    with _lock:
        p = _open.get(dev)
        if p is None or p[0] != pad:
            p = (pad, Platter(pad))
            _open[dev] = p
        _ververs_overlay(dev, p[1])
        return p[1]


# ------------------------------------------------------------------ overlay (DATA SAVE DA in de werkkopie)
# werkkopie\platters\<DEV>.json = {"sector": "hex van 256 bytes"}. De .bs2-kopie zelf blijft ongewijzigd.
_ov_stempel = {}


def overlay_pad(dev):
    dev = dev.upper()
    naam = _omleiding[dev][1] if dev in _omleiding else dev
    return os.path.join(config.WERK, "platters", f"{naam}.json")


class omleiden:
    """with omleiden({"D19": (pad, "NPL2025_D19"), ...}): zoals $DEVICE(/Dxx)=<ander bestand> - de
    programma's lezen dan dat bestand (alleen lezen) en DATA SAVE gaat naar een eigen overlay."""

    def __init__(self, kaart):
        self.kaart = {k.upper(): v for k, v in kaart.items()}

    def __enter__(self):
        from . import relaties
        self.oud = dict(_omleiding)
        _omleiding.update(self.kaart)
        relaties.vergeet_cache()
        return self

    def __exit__(self, *a):
        from . import relaties
        _omleiding.clear()
        _omleiding.update(self.oud)
        relaties.vergeet_cache()


def _ververs_overlay(dev, plat):
    pad = overlay_pad(dev)
    try:
        st = os.stat(pad)
        stempel = (pad, st.st_mtime_ns, st.st_size)
    except OSError:
        stempel = (pad, None)
    if _ov_stempel.get(dev) == stempel and plat.overlay is not None:
        return
    ov = {}
    if stempel[1] is not None:
        import json
        with open(pad, encoding="utf-8") as f:
            ov = {int(k): bytes.fromhex(v) for k, v in json.load(f).items()}
    plat.overlay = ov
    plat._cat = None
    _ov_stempel[dev] = stempel


def schrijf_da(dev, sector, velden, reden=""):
    """DATA SAVE DA T#x,(sector) velden - naar de overlay in de werkkopie (nooit naar een platter).
    velden: float = getal, bytes = alfaveld (lengte = DIM-lengte). Een bestaand record moet even veel
    sectoren beslaan (anders zou het volgende record overschreven worden)."""
    import json
    from .data import data
    dev = dev.upper()
    d = data()
    with d.schrijfslot(f"platter_{dev}"):  # slot per platter (multi user); overlay wordt hieronder opnieuw gelezen
        plat = open_platter(dev)
        try:
            _, secs = plat.ruwe_velden(sector)
            oud = [plat.sector(x) for x in secs]
        except ValueError:
            oud = []
        nieuw = record_sectoren(velden, oud)
        if oud and len(nieuw) != len(oud):
            raise ValueError(f"{dev} sector {sector}: record past niet ({len(nieuw)} i.p.v. {len(oud)} sectoren)")
        ov = dict(plat.overlay)
        for i, b in enumerate(nieuw):
            ov[sector + i] = b
        pad = overlay_pad(dev)
        config.schrijf_json(pad, {str(k): v.hex() for k, v in sorted(ov.items())})
        _ververs_overlay(dev, plat)
    from . import relaties
    relaties.vergeet_cache()
    d.log(f"{dev} sector {sector} bewaard {reden}".rstrip())


def schrijf_da_reeks(dev, records, reden=""):
    """Meerdere DATA SAVE DA T#x,(sector) velden na elkaar, in één keer naar de overlay.
    records: [(sector, velden), ...]; zelfde regels als schrijf_da."""
    from .data import data
    dev = dev.upper()
    d = data()
    with d.schrijfslot():
        plat = open_platter(dev)
        ov = dict(plat.overlay)
        for sector, velden in records:
            try:
                _, secs = plat.ruwe_velden(sector)
                oud = [ov.get(x) or plat.sector(x) for x in secs]
            except ValueError:
                oud = []
            nieuw = record_sectoren(velden, oud)
            if oud and len(nieuw) != len(oud):
                raise ValueError(f"{dev} sector {sector}: record past niet ({len(nieuw)} i.p.v. {len(oud)} sectoren)")
            for i, b in enumerate(nieuw):
                ov[sector + i] = b
        config.schrijf_json(overlay_pad(dev), {str(k): v.hex() for k, v in sorted(ov.items())})
        _ververs_overlay(dev, plat)
    from . import relaties
    relaties.vergeet_cache()
    d.log(f"{dev} {len(records)} records bewaard {reden}".rstrip())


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


def schrijf_dc(dev, naam, velden, reden=""):
    """DBACKSPACE #x,BEG : DATA SAVE DC #x,velden - het eerste record van catalogusbestand `naam`."""
    begin, _ = open_platter(dev).catalogus()[naam]
    schrijf_da(dev, begin, velden, reden or naam)


def schrijf_reeks(dev, naam, records, reden=""):
    """DATA LOAD DC OPEN + DATA SAVE DC #x,rec (voor elk record) + DATA SAVE DC #x,END in één keer naar de
    overlay: de records komen na elkaar vanaf het begin van catalogusbestand `naam`; de END-sector krijgt
    HEX(A0) + (sectoren sinds het begin + 2) in de eerste 3 bytes, zoals BASIC-2C dat doet."""
    from .data import data
    dev = dev.upper()
    d = data()
    with d.schrijfslot():
        plat = open_platter(dev)
        begin, einde = plat.catalogus()[naam]
        ov = dict(plat.overlay)
        s = begin
        for rec in records:
            try:
                _, secs = plat.ruwe_velden(s)
                oud = [plat.sector(x) for x in secs]
            except ValueError:
                oud = []
            nieuw = record_sectoren(rec, oud)
            if oud and len(nieuw) != len(oud):
                raise ValueError(f"{dev} {naam} sector {s}: record past niet")
            for i, b in enumerate(nieuw):
                ov[s + i] = b
            s += len(nieuw)
        if s > einde:
            raise ValueError(f"{dev} {naam}: bestand te klein")
        eind = bytearray(ov.get(s) or plat.sector(s))
        eind[0:3] = bytes([0xA0]) + (s - begin + 2).to_bytes(2, "big")
        ov[s] = bytes(eind)
        config.schrijf_json(overlay_pad(dev), {str(k): v.hex() for k, v in sorted(ov.items())})
        _ververs_overlay(dev, plat)
    from . import relaties
    relaties.vergeet_cache()
    d.log(f"{dev} {naam} {len(records)} records bewaard {reden}".rstrip())


def kopieer_platters(doelmap, melding=print):
    """copy i:\\platters\\*.* <doelmap> (UFAKBOEK 8260 / FINDBK 7100, afsluiten december): elke platter zoals
    de programma's hem zien (de kopie in BACKUP met de werkkopie-overlay erin verwerkt), onder zijn live naam.
    Geeft het aantal gekopieerde platters; OSError bij een fout."""
    os.makedirs(doelmap, exist_ok=True)
    n = 0
    for dev, naam in KAART.items():
        bron = kopie_pad(dev)
        if not bron:
            continue
        doel = os.path.join(doelmap, naam)
        tmp = doel + ".tmp"
        shutil.copyfile(bron, tmp)
        plat = open_platter(dev)
        if plat.overlay:
            with open(tmp, "r+b") as f:
                for sector, b in sorted(plat.overlay.items()):
                    f.seek(sector * 256)
                    f.write(b)
        if os.path.exists(doel):
            os.chmod(doel, 0o666)
        os.replace(tmp, doel)
        melding(f"{dev} {naam}")
        n += 1
    return n
