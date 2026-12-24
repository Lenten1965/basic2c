"""
sloten.py - schrijfsloten in de gedeelde werkkopie (multi user).

Op de Wang zet een programma een record "bezet" met het terminalnummer (HOLD, B5$/B7$); de andere
terminals wachten of krijgen een melding. Hier:

  * slot(naam)  = slot per RECORD (bv. "lijst_0062", "bons_T2AFILE", "0000", "lijstnamen"):
                  bestand werkkopie\\.sloten\\<naam>.slot. Twee stations die verschillende lijsten
                  bewaren, hinderen elkaar niet meer.
  * slot()      = slot op de HELE werkkopie (werkkopie\\.schrijfslot), zoals vroeger. Wordt nog gebruikt
                  door taken die meerdere bestanden tegelijk schrijven. Het hele slot sluit alle
                  recordsloten uit en omgekeerd.

Elk slot wordt gemaakt met O_CREAT|O_EXCL (werkt ook op een Windows-netwerkshare) en bevat
"<STATION> <tijd>". Een slot ouder dan `oud` seconden (station gecrasht, netwerk weg) wordt opgeruimd.
Een slot is herintredend binnen hetzelfde proces: wie al het hele slot heeft, kan ook elk recordslot nemen.
Bovenop het slot blijft de versiecontrole in data.py: wie een verouderde versie bewaart, krijgt
"NIET BEWAARD ... INTUSSEN GEWIJZIGD OP <PC>".
"""
import os
import re
import threading
import time
from contextlib import contextmanager

from . import config

HEEL = ".schrijfslot"
MAP = ".sloten"

_lokaal = threading.local()


class Gelijktijdig(Exception):
    """Een ander station heeft dezelfde gegevens intussen gewijzigd (of houdt ze bezet): niet overschrijven."""


class SlotBezet(Gelijktijdig):
    """Het slot is na de wachttijd nog altijd bezet door een ander station."""


def _gehouden():
    if not hasattr(_lokaal, "sloten"):
        _lokaal.sloten = {}
    return _lokaal.sloten


def _werk():
    return config.WERK


def pad(naam=None):
    if naam is None:
        return os.path.join(_werk(), HEEL)
    veilig = re.sub(r"[^A-Za-z0-9_.-]+", "_", naam)
    return os.path.join(_werk(), MAP, veilig + ".slot")


def _maak(p):
    """Probeert het slotbestand aan te maken. True = gelukt."""
    try:
        fd = os.open(p, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        return False
    try:
        os.write(fd, f"{config.STATION} {time.strftime('%Y-%m-%d %H:%M:%S')}".encode())
    finally:
        os.close(fd)
    return True


def _verwijder(p):
    try:
        os.remove(p)
    except OSError:
        pass


def _oud(p, oud):
    """True als het slot ouder is dan `oud` seconden (of intussen verdwenen)."""
    try:
        return time.time() - os.path.getmtime(p) > oud
    except OSError:
        return True


def _ruim_op(p, oud):
    # Is het slot intussen verdwenen, dan niets wissen: een ander station kan net een nieuw slot gemaakt hebben.
    try:
        leeftijd = time.time() - os.path.getmtime(p)
    except OSError:
        return
    if leeftijd > oud:
        _verwijder(p)


def recordsloten():
    """Alle recordsloten die nu bestaan: [(naam, pad)]."""
    m = os.path.join(_werk(), MAP)
    if not os.path.isdir(m):
        return []
    return [(e.name[:-5], e.path) for e in os.scandir(m) if e.name.endswith(".slot")]


def alle_sloten():
    """[(naam, door, seconden)] van het hele slot en alle recordsloten (voor VRIJART0)."""
    uit = []
    for naam, p in [("WERKKOPIE", pad())] + recordsloten():
        if os.path.exists(p):
            uit.append((naam, door(p), int(time.time() - os.path.getmtime(p)) if os.path.exists(p) else 0))
    return uit


def door(p):
    try:
        with open(p, encoding="utf-8") as f:
            return (f.read().split() or ["ANDER STATION"])[0]
    except OSError:
        return "ANDER STATION"


@contextmanager
def slot(naam=None, wacht=10.0, oud=60.0):
    """Schrijfslot nemen (naam=None = hele werkkopie). Geeft SlotBezet na `wacht` seconden."""
    gehouden = _gehouden()
    if None in gehouden or naam in gehouden:
        # al in ons bezit (herintredend): niets te doen
        gehouden[naam] = gehouden.get(naam, 0) + 1
        try:
            yield
        finally:
            gehouden[naam] -= 1
            if not gehouden[naam]:
                del gehouden[naam]
        return
    p = pad(naam)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    heel = pad()
    eind = time.monotonic() + wacht
    while True:
        if _maak(p):
            if naam is None:
                # hele werkkopie: het slot houden (voorrang) en wachten tot de lopende recordsloten vrij zijn
                while True:
                    bezet = [q for _, q in recordsloten() if not _oud(q, oud)]
                    if not bezet or time.monotonic() > eind:
                        break
                    time.sleep(0.05)
                if not bezet:
                    break
                _verwijder(p)
                raise SlotBezet(f"WERKKOPIE BEZET DOOR {door(bezet[0])}")
            # recordslot: het hele slot heeft voorrang. Behalve als wij al een recordslot hebben (bv. bons_X en
            # dan bons_klanten): wie het hele slot wil, wacht dan op ons; terugtreden zou elkaar blokkeren.
            if gehouden or not os.path.exists(heel) or _oud(heel, oud):
                break
            _verwijder(p)  # terugtreden
            wie = heel
        else:
            _ruim_op(p, oud)
            wie = p
        if time.monotonic() > eind:
            raise SlotBezet(f"{'WERKKOPIE' if naam is None else naam.upper()} BEZET DOOR {door(wie)}")
        time.sleep(0.05)
    gehouden[naam] = 1
    try:
        yield
    finally:
        del gehouden[naam]
        _verwijder(p)
