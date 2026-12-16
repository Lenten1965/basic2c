"""
gebruikers.py - wie mag inloggen op de webterminal.

Bestand: <data_map>/gebruikers.json (NIET in git; data_map zoals in PYTHON/wang/config.py).
Wachtwoorden worden nooit bewaard, alleen een PBKDF2-SHA256-hash met een eigen zout per gebruiker.
Elke gebruiker is een eigen station (standaard WEB-<NAAM>): zijn instellingen staan, zoals voor een PC,
in <data_map>/stations/<STATION>.json (terminal, printer, uitvoer_map, pdf_test).

    python gebruikers.py lijst
    python gebruikers.py toevoegen NAAM [--terminal 2] [--printer 6] [--station WEB-NAAM]
    python gebruikers.py wachtwoord NAAM
    python gebruikers.py uitschakelen NAAM / inschakelen NAAM
    python gebruikers.py beheerder NAAM / geenbeheerder NAAM     (beheerder: mag de pagina BACKUP gebruiken)
    python gebruikers.py verwijderen NAAM
"""
import argparse
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "PYTHON"))

from wang import config  # noqa: E402

BESTAND = os.path.join(config.DATA_MAP, "gebruikers.json")
ITERATIES = 310_000
_NEP_HASH = None


def normaal(naam):
    return (naam or "").strip().upper()


def geldige_naam(naam):
    return re.fullmatch(r"[A-Z0-9_.-]{1,30}", normaal(naam)) is not None


def lees():
    if not os.path.exists(BESTAND):
        return {}
    with open(BESTAND, encoding="utf-8") as f:
        return json.load(f)


def bewaar(tabel):
    config.schrijf_json(BESTAND, tabel)
    try:
        os.chmod(BESTAND, 0o600)
    except OSError:
        pass


def maak_hash(wachtwoord):
    zout = secrets.token_bytes(16)
    h = hashlib.pbkdf2_hmac("sha256", wachtwoord.encode("utf-8"), zout, ITERATIES)
    return f"pbkdf2_sha256${ITERATIES}${zout.hex()}${h.hex()}"


def klopt(wachtwoord, opgeslagen):
    try:
        _, it, zout, h = opgeslagen.split("$")
        test = hashlib.pbkdf2_hmac("sha256", wachtwoord.encode("utf-8"), bytes.fromhex(zout), int(it))
        return hmac.compare_digest(test.hex(), h)
    except (ValueError, AttributeError):
        return False


def controleer(naam, wachtwoord):
    """Geeft het gebruikersrecord (met 'naam') als naam + wachtwoord kloppen, anders None.
    Rekent ook bij een onbekende naam een hash uit, zodat de tijd niets verraadt."""
    global _NEP_HASH
    g = lees().get(normaal(naam))
    if not g or not g.get("actief", True):
        _NEP_HASH = _NEP_HASH or maak_hash("x")
        klopt(wachtwoord or "", _NEP_HASH)
        return None
    if not klopt(wachtwoord or "", g.get("hash", "")):
        return None
    return {**g, "naam": normaal(naam)}


def is_beheerder(naam):
    return bool(lees().get(normaal(naam), {}).get("beheerder"))


def station_van(g):
    return g.get("station") or f"WEB-{g['naam']}"


def _vraag_wachtwoord():
    while True:
        w1 = getpass.getpass("Wachtwoord: ")
        if len(w1) < 8:
            print("Minstens 8 tekens.")
            continue
        if getpass.getpass("Nog eens: ") != w1:
            print("Niet gelijk, opnieuw.")
            continue
        return w1


def _station_instellen(station, terminal, printer):
    pad = os.path.join(config.STATIONS, station + ".json")
    st = config._lees(pad) or dict(config.STATION_STANDAARD)
    if terminal is not None:
        st["terminal"] = terminal
    if printer is not None:
        st["printer"] = printer
    config.schrijf_json(pad, st)
    return st


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gebruikers van de BASIC2C-webterminal")
    sub = ap.add_subparsers(dest="opdracht", required=True)
    sub.add_parser("lijst")
    t = sub.add_parser("toevoegen")
    t.add_argument("naam")
    t.add_argument("--station")
    t.add_argument("--terminal", type=int)
    t.add_argument("--printer", type=int)
    for o in ("wachtwoord", "verwijderen", "uitschakelen", "inschakelen", "beheerder", "geenbeheerder"):
        sub.add_parser(o).add_argument("naam")
    a = ap.parse_args(argv)
    tabel = lees()

    if a.opdracht == "lijst":
        print(f"Bestand: {BESTAND}")
        for naam, g in sorted(tabel.items()):
            st = config._lees(os.path.join(config.STATIONS, station_van({**g, "naam": naam}) + ".json"))
            print(f"  {naam:15} station {station_van({**g, 'naam': naam}):20} terminal {st.get('terminal', '?'):>3}"
                  f"  {'' if g.get('actief', True) else '(uitgeschakeld)'}{' beheerder' if g.get('beheerder') else ''}")
        return 0

    naam = normaal(a.naam)
    if not geldige_naam(naam):
        print("Naam: enkel letters, cijfers, _ . - (max. 30)")
        return 1
    if a.opdracht == "toevoegen":
        if naam in tabel:
            print(f"{naam} bestaat al (gebruik 'wachtwoord' om het wachtwoord te wijzigen).")
            return 1
        g = {"hash": maak_hash(_vraag_wachtwoord()), "actief": True}
        if a.station:
            g["station"] = normaal(a.station)
        tabel[naam] = g
        bewaar(tabel)
        st = _station_instellen(station_van({**g, "naam": naam}), a.terminal, a.printer)
        print(f"{naam} toegevoegd: station {station_van({**g, 'naam': naam})}, terminal {st['terminal']}.")
        return 0
    if naam not in tabel:
        print(f"{naam} bestaat niet.")
        return 1
    if a.opdracht == "wachtwoord":
        tabel[naam]["hash"] = maak_hash(_vraag_wachtwoord())
    elif a.opdracht == "verwijderen":
        del tabel[naam]
    elif a.opdracht in ("beheerder", "geenbeheerder"):
        tabel[naam]["beheerder"] = a.opdracht == "beheerder"
    else:
        tabel[naam]["actief"] = a.opdracht == "inschakelen"
    bewaar(tabel)
    print("Bewaard.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
