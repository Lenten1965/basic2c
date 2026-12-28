"""
lokaaldruk.py - afdrukken vanuit de webversie op de printers van de pc waar de browser op draait.

Op die pc staat een klein printprogramma (BASIC2C_LOKAAL_AFDRUKKEN.bat, een keer uitvoeren). Een browser mag zelf
niet zonder venster afdrukken met de lade en het formulier van global5; daarom:
  1. het terminalproces geeft een WANGprint-tekstbestand en de argumenten (/k= /f= /p= /pn= ...);
  2. de browser opent de link  basic2cprint:<sleutel>  en Windows start het printprogramma;
  3. het printprogramma haalt met die sleutel het bestand op (GET druk/<sleutel>), start WANGprint.exe en meldt
     het resultaat (POST druk/<sleutel>). Het antwoord noemt de volgende afdruk, als er nog een klaarstaat: een
     browser start zo'n programma maar een keer per toets of klik, en een reeks facturen moet toch door.
De sleutel is een toevalsgetal, geldt voor een afdruk, een keer, en vervalt na 5 minuten.
"""
import asyncio
import collections
import json
import os
import secrets
import time

from aiohttp import web

GELDIG = 300        # seconden dat een afdruk klaarstaat
START_WACHT = 20    # zo lang krijgt het printprogramma om te starten
BEZIG_MAX = 240     # langer bezig: we rekenen er niet meer op
NAWACHT = 5         # zo lang blijft het printprogramma wachten op een volgende afdruk
MAX_PRINTERS = 100

KLAAR = {}          # sleutel -> Afdruk


class Afdruk:
    def __init__(self, pc, pad=None, args=()):
        self.pc, self.pad, self.args = pc, pad, list(args)
        self.sleutel = secrets.token_urlsafe(24)
        self.sinds = time.time()
        self.opgehaald = False

    @property
    def naam(self):
        return os.path.basename(self.pad) if self.pad else ""


def printerlijst(x):
    """De lijst van de browser of het printprogramma: enkel tekst, begrensd."""
    if not isinstance(x, list):
        return []
    return [p[:200] for p in x if isinstance(p, str) and p.strip()][:MAX_PRINTERS]


def _opruimen():
    nu = time.time()
    for k in [k for k, a in KLAAR.items() if nu - a.sinds > GELDIG]:
        del KLAAR[k]


class Pc:
    """De pc achter een browservenster (een websocket)."""

    def __init__(self, ws):
        self.ws = ws
        self.printers = None         # None = LOKALE PRINTERS niet aangevinkt
        self.wachtrij = collections.deque()
        self.bezig_tot = 0           # zo lang mag het printprogramma nog bezig zijn
        self.er_is_werk = asyncio.Event()
        self.term = None

    async def _stuur(self, bericht):
        try:
            await self.ws.send_str(json.dumps(bericht))
        except (ConnectionError, RuntimeError):
            pass

    async def nieuw(self, pad=None, args=()):
        a = Afdruk(self, pad, args)
        _opruimen()
        KLAAR[a.sleutel] = a
        self.wachtrij.append(a)
        self.er_is_werk.set()
        if time.time() >= self.bezig_tot:
            await self.start()

    async def start(self):
        """De browser het printprogramma laten starten voor de eerste afdruk in de rij."""
        while self.wachtrij and self.wachtrij[0].sleutel not in KLAAR:
            self.wachtrij.popleft()  # vervallen
        if not self.wachtrij:
            return
        self.bezig_tot = time.time() + START_WACHT
        await self._stuur({"soort": "druk", "sleutel": self.wachtrij[0].sleutel, "aantal": len(self.wachtrij),
                           "naam": self.wachtrij[0].naam, "wacht": START_WACHT})

    async def bericht(self, m, term):
        """Van de browser: vinkje aan/uit, test, opnieuw proberen of toch een PDF."""
        self.term = term
        actie = m.get("actie")
        if actie == "aan":
            self.printers = printerlijst(m.get("printers"))
        elif actie == "uit":
            self.printers = None
        elif actie == "test":
            await self.nieuw()
        elif actie == "opnieuw":
            await self.start()
        elif actie == "pdf":         # alles wat nog niet opgehaald is
            rij, self.wachtrij = list(self.wachtrij), collections.deque()
            self.bezig_tot = 0
            for a in rij:
                if KLAAR.pop(a.sleutel, None) and a.pad:
                    await term.toets({"soort": "pdf", "pad": a.pad, "args": a.args})
        if actie in ("aan", "uit") and (term.actief in (None, self.ws) or term.actief not in term.klanten):
            await term.zet_printers(self.ws)


def _zoek(request):
    _opruimen()
    a = KLAAR.get(request.match_info["sleutel"])
    if a is None:
        raise web.HTTPNotFound(text="Deze afdruk bestaat niet (meer).")
    return a


async def ophalen(request):
    """Het printprogramma haalt een afdruk op: het bestand, met de WANGprint-argumenten in de kop X-Druk."""
    a = _zoek(request)
    if a.opgehaald:
        raise web.HTTPGone(text="Deze afdruk werd al opgehaald.")
    inhoud = b""
    if a.pad:
        try:
            with open(a.pad, "rb") as f:
                inhoud = f.read()
        except OSError:
            raise web.HTTPNotFound(text="Het afdrukbestand is weg.")
    a.opgehaald = True
    a.sinds = time.time()
    if a in a.pc.wachtrij:
        a.pc.wachtrij.remove(a)
    a.pc.bezig_tot = time.time() + BEZIG_MAX
    await a.pc._stuur({"soort": "drukbezig", "naam": a.naam, "wacht": BEZIG_MAX})
    kop = json.dumps({"soort": "druk" if a.pad else "printers", "naam": a.naam, "args": a.args})
    return web.Response(body=inhoud, content_type="application/octet-stream",
                        headers={"X-Druk": kop, "Cache-Control": "no-store"})


async def gedrukt(request):
    """Het printprogramma meldt het resultaat; het antwoord is de sleutel van de volgende afdruk of leeg."""
    a = _zoek(request)
    if not a.opgehaald:
        raise web.HTTPConflict()
    try:
        m = await request.json()
        if not isinstance(m, dict):
            raise ValueError
    except ValueError:
        raise web.HTTPBadRequest()
    KLAAR.pop(a.sleutel, None)
    pc = a.pc
    await pc._stuur({"soort": "gedrukt", "ok": m.get("ok") is True, "melding": str(m.get("melding", ""))[:200],
                     "naam": a.naam, "test": not a.pad, "printers": printerlijst(m.get("printers"))})
    if m.get("ok") is not True and a.pad and pc.term and not pc.term.klaar:
        # niet afgedrukt: de afdruk niet laten verdwijnen
        await pc.term.toets({"soort": "pdf", "pad": a.pad, "args": a.args})
    if not a.pad:
        pc.bezig_tot = 0
        return web.Response(text="")
    pc.bezig_tot = time.time() + BEZIG_MAX
    if not pc.wachtrij:
        pc.er_is_werk.clear()
        try:
            await asyncio.wait_for(pc.er_is_werk.wait(), NAWACHT)
        except asyncio.TimeoutError:
            pass
    volgende = next((x.sleutel for x in pc.wachtrij if x.sleutel in KLAAR), "")
    if not volgende:
        pc.bezig_tot = 0
    return web.Response(text=volgende)
