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
    python gebruikers.py menu        (keuzemenu in de terminal; op de Pi: sudo basic2c-gebruikers)

Hetzelfde beheer in een venster: gebruikers_gui.py (PC multi user, GEBRUIKERS.bat) en in de browser:
de knop GEBRUIKERS naast BACKUP (enkel beheerders). Alle drie gebruiken de functies hieronder
(toevoegen, wijzigen, verwijderen), met dezelfde regels:
  * wachtwoord minstens 8 tekens;
  * er blijft altijd minstens een actieve beheerder over (anders kan niemand nog BACKUP/GEBRUIKERS openen).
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
MIN_WACHTWOORD = 8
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


class Fout(Exception):
    """Een wijziging die niet mag (de melding is voor de gebruiker bedoeld)."""


def _station_pad(station):
    return os.path.join(config.STATIONS, station + ".json")


def overzicht():
    """Alle gebruikers, gesorteerd, met hun station, terminal en printer (uit stations/<STATION>.json)."""
    uit = []
    for naam, g in sorted(lees().items()):
        st_naam = station_van({**g, "naam": naam})
        st = config._lees_veilig(_station_pad(st_naam))
        uit.append({"naam": naam, "station": st_naam, "eigen_station": bool(g.get("station")),
                    "terminal": st.get("terminal"), "printer": st.get("printer"),
                    "actief": bool(g.get("actief", True)), "beheerder": bool(g.get("beheerder")),
                    "mail": g.get("mail", "")})
    return uit


def keuzes():
    """Printers (printers.json) en terminals (terminals.json) om uit te kiezen; enkel lezen."""
    try:
        prn = [{"nr": p.get("nr"), "omschrijving": p.get("omschrijving", "")}
               for p in config._lees(config.PRINTERS) if p.get("omschrijving")]
    except (OSError, ValueError, AttributeError, TypeError):
        prn = []
    term = {str(k): v.get("menu", "") for k, v in sorted(config.terminals().items()) if isinstance(v, dict)}
    return {"printers": prn, "terminals": term}


def _controleer_wachtwoord(wachtwoord):
    if len(wachtwoord or "") < MIN_WACHTWOORD:
        raise Fout(f"Wachtwoord: minstens {MIN_WACHTWOORD} tekens.")


def _getal(waarde, wat, hoogste=99):
    if waarde in (None, ""):
        return None
    try:
        n = int(waarde)
    except (TypeError, ValueError):
        raise Fout(f"{wat}: een getal.")
    if not 0 <= n <= hoogste:
        raise Fout(f"{wat}: 0 tot {hoogste}.")
    return n


def _mail(waarde):
    """Office 365-adres van de gebruiker ("" = geen). Bij het koppelen van Office 365 (PYTHON/wang/o365.py)
    moet de gebruiker met dit adres aanmelden; in de teststand gaat elke mail naar dit adres."""
    m = (waarde or "").strip().lower()
    if m and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", m):
        raise Fout("Office 365-adres: geen geldig e-mailadres.")
    return m


def _heeft_beheerder(tabel):
    return any(g.get("beheerder") and g.get("actief", True) for g in tabel.values())


def _blijft_beheerder(had, tabel):
    if had and not _heeft_beheerder(tabel):
        raise Fout("Er moet minstens een actieve beheerder blijven.")


def _station_instellen(station, terminal, printer):
    pad = _station_pad(station)
    st = config._lees_veilig(pad) or dict(config.STATION_STANDAARD)
    if terminal is not None:
        st["terminal"] = terminal
    if printer is not None:
        st["printer"] = printer
    config.schrijf_json(pad, st)
    return st


def toevoegen(naam, wachtwoord, terminal=None, printer=None, station=None, beheerder=False, mail=None):
    naam = normaal(naam)
    if not geldige_naam(naam):
        raise Fout("Naam: enkel letters, cijfers, _ . - (max. 30).")
    _controleer_wachtwoord(wachtwoord)
    terminal, printer = _getal(terminal, "Terminal"), _getal(printer, "Printer")
    tabel = lees()
    if naam in tabel:
        raise Fout(f"{naam} bestaat al.")
    g = {"hash": maak_hash(wachtwoord), "actief": True}
    if station and normaal(station) != f"WEB-{naam}":
        if not geldige_naam(station):
            raise Fout("Station: enkel letters, cijfers, _ . - (max. 30).")
        g["station"] = normaal(station)
    if beheerder:
        g["beheerder"] = True
    if _mail(mail):
        g["mail"] = _mail(mail)
    tabel[naam] = g
    bewaar(tabel)
    _station_instellen(station_van({**g, "naam": naam}), terminal, printer)
    return naam


def wijzigen(naam, wachtwoord=None, terminal=None, printer=None, actief=None, beheerder=None, mail=None):
    """Enkel wat niet None is wordt gewijzigd. Een nieuw wachtwoord of uitschakelen maakt de
    onthouden toestellen en open sessies van die gebruiker ongeldig (zie wang_web.ingelogd)."""
    naam = normaal(naam)
    tabel = lees()
    if naam not in tabel:
        raise Fout(f"{naam} bestaat niet.")
    had = _heeft_beheerder(tabel)
    g = tabel[naam]
    if wachtwoord:
        _controleer_wachtwoord(wachtwoord)
        g["hash"] = maak_hash(wachtwoord)
    if actief is not None:
        g["actief"] = bool(actief)
    if beheerder is not None:
        g["beheerder"] = bool(beheerder)
    if mail is not None:
        if _mail(mail):
            g["mail"] = _mail(mail)
        else:
            g.pop("mail", None)
    _blijft_beheerder(had, tabel)
    terminal, printer = _getal(terminal, "Terminal"), _getal(printer, "Printer")
    bewaar(tabel)
    if terminal is not None or printer is not None:
        _station_instellen(station_van({**g, "naam": naam}), terminal, printer)


def printer_wissen(naam):
    """Geen eigen printer meer: de printer volgt dan uit de terminaltabel (terminals.json)."""
    naam = normaal(naam)
    g = lees().get(naam)
    if g is None:
        raise Fout(f"{naam} bestaat niet.")
    pad = _station_pad(station_van({**g, "naam": naam}))
    st = config._lees_veilig(pad)
    if "printer" in st:
        del st["printer"]
        config.schrijf_json(pad, st)


def verwijderen(naam):
    """De gebruiker verdwijnt; zijn stationsbestand blijft staan (een PC kan het delen)."""
    naam = normaal(naam)
    tabel = lees()
    if naam not in tabel:
        raise Fout(f"{naam} bestaat niet.")
    had = _heeft_beheerder(tabel)
    del tabel[naam]
    _blijft_beheerder(had, tabel)
    bewaar(tabel)


# ---- opdrachtregel ----

def _vraag_wachtwoord(leeg_mag=False):
    while True:
        w1 = getpass.getpass("Wachtwoord" + (" (leeg = ongewijzigd)" if leeg_mag else "") + ": ")
        if leeg_mag and not w1:
            return None
        if len(w1) < MIN_WACHTWOORD:
            print(f"Minstens {MIN_WACHTWOORD} tekens.")
            continue
        if getpass.getpass("Nog eens: ") != w1:
            print("Niet gelijk, opnieuw.")
            continue
        return w1


def _toon_lijst():
    print(f"Bestand: {BESTAND}")
    print(f"  {'NR':>3} {'NAAM':15} {'STATION':20} {'TERM':>4} {'PRN':>4}  TOESTAND")
    lijst = overzicht()
    for i, g in enumerate(lijst, 1):
        print(f"  {i:>3} {g['naam']:15} {g['station']:20} {g['terminal'] if g['terminal'] is not None else '-':>4}"
              f" {g['printer'] if g['printer'] is not None else '-':>4}  {'actief' if g['actief'] else 'NONACTIEF'}"
              f"{'  beheerder' if g['beheerder'] else ''}")
    if not lijst:
        print("  (nog geen gebruikers)")
    return lijst


def _kies(lijst, wat):
    k = input(f"{wat}: nummer of naam (leeg = terug): ").strip()
    if not k:
        return None
    if k.isdigit() and 1 <= int(k) <= len(lijst):
        return lijst[int(k) - 1]["naam"]
    return normaal(k)


def _ja(vraag, standaard=False):
    a = input(f"{vraag} ({'J/n' if standaard else 'j/N'}): ").strip().upper()
    return standaard if not a else a.startswith("J")


def menu():
    """Keuzemenu voor de terminal (op de Pi: sudo basic2c-gebruikers)."""
    while True:
        print("\n=== BASIC2C GEBRUIKERS ===")
        lijst = _toon_lijst()
        print("\n 1 TOEVOEGEN   2 WIJZIGEN   3 ACTIEF/NONACTIEF   4 VERWIJDEREN   0 STOPPEN")
        try:
            k = input("Keuze: ").strip()
            if k == "0" or k.upper() in ("Q", "STOP"):
                return 0
            if k == "1":
                naam = input("Naam: ").strip()
                if not naam:
                    continue
                w = _vraag_wachtwoord()
                t = input("Terminal (leeg = 1): ").strip()
                p = input("Printer (leeg = volgens terminal): ").strip()
                b = _ja("Beheerder (BACKUP en GEBRUIKERS in de browser)")
                m = input("Office 365-adres (leeg = geen): ").strip()
                print(f"{toevoegen(naam, w, t or None, p or None, beheerder=b, mail=m)} toegevoegd.")
            elif k == "2":
                naam = _kies(lijst, "Wijzigen")
                if not naam:
                    continue
                g = next((x for x in lijst if x["naam"] == naam), None)
                if not g:
                    raise Fout(f"{naam} bestaat niet.")
                w = _vraag_wachtwoord(leeg_mag=True)
                t = input(f"Terminal [{g['terminal']}]: ").strip()
                p = input(f"Printer [{g['printer'] if g['printer'] is not None else '-'}]: ").strip()
                b = _ja("Beheerder", g["beheerder"])
                m = input(f"Office 365-adres [{g['mail'] or '-'}] (- = wissen): ").strip()
                wijzigen(naam, w, t or None, p or None, beheerder=b,
                         mail=("" if m == "-" else m) if m else None)
                print("Bewaard.")
            elif k == "3":
                naam = _kies(lijst, "Actief/nonactief")
                g = next((x for x in lijst if x["naam"] == naam), None) if naam else None
                if naam and not g:
                    raise Fout(f"{naam} bestaat niet.")
                if g:
                    wijzigen(naam, actief=not g["actief"])
                    print(f"{naam} is nu {'NONACTIEF' if g['actief'] else 'actief'}.")
            elif k == "4":
                naam = _kies(lijst, "Verwijderen")
                if naam and _ja(f"{naam} echt verwijderen"):
                    verwijderen(naam)
                    print(f"{naam} verwijderd.")
        except Fout as e:
            print(f"NIET BEWAARD: {e}")
        except (EOFError, KeyboardInterrupt):
            print()
            return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Gebruikers van de BASIC2C-webterminal")
    sub = ap.add_subparsers(dest="opdracht", required=True)
    sub.add_parser("lijst")
    sub.add_parser("menu")
    t = sub.add_parser("toevoegen")
    t.add_argument("naam")
    t.add_argument("--station")
    t.add_argument("--terminal", type=int)
    t.add_argument("--printer", type=int)
    t.add_argument("--beheerder", action="store_true")
    for o in ("wachtwoord", "verwijderen", "uitschakelen", "inschakelen", "beheerder", "geenbeheerder"):
        sub.add_parser(o).add_argument("naam")
    a = ap.parse_args(argv)

    if a.opdracht == "lijst":
        _toon_lijst()
        return 0
    if a.opdracht == "menu":
        return menu()
    try:
        if a.opdracht == "toevoegen":
            if normaal(a.naam) in lees():
                raise Fout(f"{normaal(a.naam)} bestaat al (gebruik 'wachtwoord' om het wachtwoord te wijzigen).")
            naam = toevoegen(a.naam, _vraag_wachtwoord(), a.terminal, a.printer, a.station, a.beheerder)
            g = next(x for x in overzicht() if x["naam"] == naam)
            print(f"{naam} toegevoegd: station {g['station']}, terminal {g['terminal']}.")
            return 0
        if normaal(a.naam) not in lees():
            raise Fout(f"{normaal(a.naam)} bestaat niet.")
        if a.opdracht == "wachtwoord":
            wijzigen(a.naam, wachtwoord=_vraag_wachtwoord())
        elif a.opdracht == "verwijderen":
            verwijderen(a.naam)
        elif a.opdracht in ("beheerder", "geenbeheerder"):
            wijzigen(a.naam, beheerder=a.opdracht == "beheerder")
        else:
            wijzigen(a.naam, actief=a.opdracht == "inschakelen")
    except Fout as e:
        print(e)
        return 1
    print("Bewaard.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
