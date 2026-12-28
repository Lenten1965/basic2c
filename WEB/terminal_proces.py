"""
terminal_proces.py - een Wang-terminal zonder venster, voor de webserver (wang_web.py).

De webserver start dit programma EEN KEER PER INGELOGDE GEBRUIKER, met WANG_STATION=<station van die
gebruiker>. Zo is elke browser een eigen station, net zoals elke PC in de multi-user-versie:
eigen terminalnummer, eigen printer, eigen uitvoermap, en hetzelfde schrijfslot en dezelfde
versiecontrole op de gedeelde werkkopie. De code van de taken is precies die van de PC-versie.

Verkeer met de webserver: JSON, een bericht per regel.
  stdin  (server -> terminal):  {"soort": "toets", "tekst": "A"} / {"soort": "toets", "naam": "ENTER"}
                                {"soort": "printers", "lijst": [...]}  de Windows-printers van de pc met de
                                browser waarop getypt wordt (LOKALE PRINTERS aangevinkt), of null
                                {"soort": "pdf", "pad": ..., "args": [...]}  afdruk die de pc niet kon doen, als PDF
                                {"soort": "stop"}
  stdout (terminal -> server):  {"soort": "scherm", ...}   het hele 80x24-scherm (enkel bij wijziging)
                                {"soort": "open", "pad": ...}   bestand/PDF om in de browser te openen
                                {"soort": "druk", "pad": ..., "args": [...]}  afdrukken op de pc van de gebruiker
                                {"soort": "kassa", "bedrag": "12,50", "referentie": "BON1"}  QR-kassa op de pc
                                {"soort": "einde"}            het menu werd verlaten (job 0)
Alles wat de taken zelf naar stdout zouden printen, gaat naar stderr (het logboek van de server).
"""
import json
import os
import sys
import threading
import time

HIER = os.path.dirname(os.path.abspath(__file__))
# WANGprint (Qt) maakt de PDF's zonder scherm, ook als de server niet als systemd-dienst gestart werd
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.join(os.path.dirname(HIER), "PYTHON"))

# eigen kanaal naar de server; gewone print() van de taken gaat naar stderr
_kanaal = os.fdopen(os.dup(1), "w", encoding="utf-8", buffering=1)
os.dup2(2, 1)
sys.stdout = sys.stderr
_schrijf = threading.Lock()


def stuur(bericht):
    with _schrijf:
        try:
            _kanaal.write(json.dumps(bericht, ensure_ascii=False) + "\n")
            _kanaal.flush()
        except (BrokenPipeError, ValueError, OSError):
            os._exit(0)  # server is weg


from wang import afdruk, qrbetaling  # noqa: E402
from wang.menu import hoofd  # noqa: E402
from wang.scherm import KOLOMMEN, RIJEN, Afgebroken, Terminal  # noqa: E402


def _open_in_browser(pad):
    """Vervangt afdruk.open_bestand: de PDF of het rapport gaat naar de browser i.p.v. een programma op de server."""
    if pad and os.path.exists(pad):
        stuur({"soort": "open", "pad": os.path.abspath(pad)})


afdruk.open_bestand = _open_in_browser
afdruk.WEB = True


def _kassa_in_browser(bedrag, referentie):
    """QR-betaling: de browser start BancontactKassa.exe op de pc van de gebruiker (link bckassa:)."""
    stuur({"soort": "kassa", "bedrag": bedrag, "referentie": referentie})


qrbetaling.WEB = _kassa_in_browser


def _druk_op_pc(pad, args):
    """Afdruk voor een printer van de pc met de browser: die haalt het bestand op en start WANGprint."""
    stuur({"soort": "druk", "pad": os.path.abspath(pad), "args": args[1:]})


afdruk.DRUK_LOKAAL = _druk_op_pc


def _toch_pdf(pad, args):
    """De pc drukte niet af (geen printprogramma, printer weg): dezelfde afdruk als PDF in de browser."""
    try:
        pdf = afdruk._pdf_pad(pad)
        afdruk.maak_pdf(afdruk.pdf_opdracht([pad] + args, pdf), pdf)
        _open_in_browser(pdf)
    except Exception as e:  # noqa: BLE001
        print(f"PDF van {pad} mislukt: {e}", file=sys.stderr)


def beeld(t):
    """Het scherm als JSON: per rij de tekst + de attributen als (attribuut, aantal)-reeksen."""
    with t.lock:
        rijen = []
        for rij in t.cel:
            tekst = "".join(c for c, _ in rij)
            reeksen = []
            for _, a in rij:
                if reeksen and reeksen[-1][0] == a:
                    reeksen[-1][1] += 1
                else:
                    reeksen.append([a, 1])
            rijen.append([tekst, reeksen])
        cursor = None
        if t.invoer_actief:
            cursor = list(t.inv_cursor)
        return {"soort": "scherm", "rijen": rijen, "dozen": [list(d) for d in t.dozen], "cursor": cursor,
                "afm": [RIJEN, KOLOMMEN], "ftoetsen": sorted(getattr(t, "ftoetsen", ()))}


def ververs(t):
    vorig = None
    while not t.gestopt:
        time.sleep(0.03)
        if t.vuil:
            t.vuil = False
            b = beeld(t)
            if b != vorig:
                stuur(b)
                vorig = b


def lees(t):
    for regel in sys.stdin:
        try:
            m = json.loads(regel)
        except ValueError:
            continue
        if m.get("soort") == "toets":
            naam = m.get("naam")
            tekst = m.get("tekst")
            if naam:
                t.toets(naam=str(naam)[:8])
            elif tekst:
                for ch in str(tekst)[:200]:
                    if ch.isprintable():
                        t.toets(tekst=ch)
        elif m.get("soort") == "printers":
            lijst = m.get("lijst")
            afdruk.LOKAAL = [str(x) for x in lijst] if isinstance(lijst, list) else None
        elif m.get("soort") == "pdf":
            threading.Thread(target=_toch_pdf, args=(m["pad"], list(m["args"])), daemon=True).start()
        elif m.get("soort") == "stop":
            break
    t.stop()  # stdin dicht = server gestopt of gebruiker afgemeld


def main():
    t = Terminal()
    threading.Thread(target=ververs, args=(t,), daemon=True).start()
    threading.Thread(target=lees, args=(t,), daemon=True).start()
    try:
        hoofd(t)
    except Afgebroken:
        return
    t.vuil = True
    time.sleep(0.1)
    stuur({"soort": "einde"})


if __name__ == "__main__":
    main()
