"""
wang_web.py - BASIC2C multi user in de browser.

Gebruikers loggen in met naam en wachtwoord (gebruikers.py) en krijgen hun EIGEN Wang-terminal in de
browser: 80 x 24, dezelfde schermen en dezelfde taken als het PC-menu (wang_menu.py). Achter elke
ingelogde gebruiker draait een eigen terminalproces (terminal_proces.py) als eigen station
(WANG_STATION=WEB-<NAAM>), op dezelfde gedeelde gegevens (data_map) met hetzelfde schrijfslot en
dezelfde versiecontrole als de multi-user-versie op meerdere PC's.

    python wang_web.py                          http://<server>:8080
    python wang_web.py --poort 8443 --cert server.crt --sleutel server.key      (https)

Opnieuw inloggen (andere browser, ander toestel) brengt je terug naar dezelfde terminal, zoals
een Wang-terminal die bleef aanstaan. Job 0 in het menu sluit de terminal; daarna start een klik een nieuwe.
Een terminal zonder browser erop stopt na --inactief minuten (standaard 240).
"""
import argparse
import asyncio
import base64
import hashlib
import ipaddress
import json
import logging
import os
import re
import secrets
import ssl
import sys
import time
from urllib.parse import quote

from aiohttp import ClientError, ClientSession, ClientTimeout, WSMsgType, web

import gebruikers

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "pi"))
import usbbackup  # noqa: E402  (planning en instellingen van de USB-backup; de backup zelf draait als root)

HIER = os.path.dirname(os.path.abspath(__file__))
STATIC = os.path.join(HIER, "static")
KOEKJE = "wang_sessie"
SESSIE_DUUR = 12 * 3600          # na 12 uur opnieuw inloggen
ONTHOUD_DUUR = 90 * 86400        # "dit toestel onthouden": 90 dagen, verlengd bij elk gebruik (Alain 17-12-2026)
MAX_POGINGEN, BLOKKEER = 5, 300  # 5 foute pogingen per IP -> 5 minuten geblokkeerd

log = logging.getLogger("wang_web")


class TerminalSessie:
    """Een draaiend terminalproces voor een gebruiker, met de browsers die ernaar kijken."""

    def __init__(self, naam, station):
        self.naam, self.station = naam, station
        self.proc = None
        self.klanten = set()
        self.laatste_scherm = None
        self.bestanden = {}          # sleutel -> pad (enkel wat dit proces zelf aanbood)
        self.zonder_klant_sinds = time.time()
        self.klaar = False

    async def start(self):
        env = dict(os.environ, WANG_STATION=self.station, PYTHONIOENCODING="utf-8")
        self.proc = await asyncio.create_subprocess_exec(
            sys.executable, os.path.join(HIER, "terminal_proces.py"),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, env=env, limit=2 ** 22)
        log.info("terminal gestart voor %s (station %s, pid %s)", self.naam, self.station, self.proc.pid)
        asyncio.create_task(self._lees())

    async def _lees(self):
        while True:
            regel = await self.proc.stdout.readline()
            if not regel:
                break
            try:
                m = json.loads(regel)
            except ValueError:
                continue
            if m.get("soort") == "scherm":
                self.laatste_scherm = regel.decode("utf-8")
                await self._naar_allen(self.laatste_scherm)
            elif m.get("soort") == "open":
                sleutel = secrets.token_urlsafe(16)
                self.bestanden[sleutel] = m["pad"]
                if m["pad"].lower().endswith(".pdf"):
                    taak = asyncio.create_task(pdf_naar_eigen_map(self.naam, m["pad"]))
                    KOPIEEN.add(taak)               # vasthouden tot de kopie klaar is
                    taak.add_done_callback(KOPIEEN.discard)
                await self._naar_allen(json.dumps({"soort": "open", "url": f"bestand/{sleutel}",
                                                   "naam": os.path.basename(m["pad"])}))
            elif m.get("soort") == "kassa":
                # QR-betaling: de browser opent bckassa:<bedrag>/<referentie> (zie QR-Betaling\\installeer.bat)
                await self._naar_allen(json.dumps({"soort": "kassa", "bedrag": str(m.get("bedrag", "")),
                                                   "referentie": str(m.get("referentie", ""))}))
            elif m.get("soort") == "einde":
                break
        await self.proc.wait()
        self.klaar = True
        log.info("terminal van %s gestopt (code %s)", self.naam, self.proc.returncode)
        await self._naar_allen(json.dumps({"soort": "einde"}))
        if TERMINALS.get(self.naam) is self:
            del TERMINALS[self.naam]

    async def _naar_allen(self, tekst):
        for ws in list(self.klanten):
            try:
                await ws.send_str(tekst)
            except (ConnectionError, RuntimeError):
                self.klanten.discard(ws)

    async def toets(self, bericht):
        if self.proc and self.proc.returncode is None:
            self.proc.stdin.write((json.dumps(bericht) + "\n").encode("utf-8"))
            try:
                await self.proc.stdin.drain()
            except ConnectionError:
                pass

    async def stop(self):
        if self.proc and self.proc.returncode is None:
            try:
                self.proc.stdin.close()
            except (ConnectionError, RuntimeError):
                pass
            try:
                await asyncio.wait_for(self.proc.wait(), 5)
            except asyncio.TimeoutError:
                self.proc.kill()


KOPIEEN = set()  # lopende kopieën van PDF's naar de eigen map
TERMINALS = {}   # gebruikersnaam -> TerminalSessie
SESSIES = {}     # sha256(koekje) -> {"naam", "station", "tot", "onthouden", "pw"}
FOUTEN = {}      # ip -> [aantal, sinds]
# Onthouden toestellen overleven een herstart van de server/Pi. Enkel de hash van het koekje staat in het bestand.
TOESTELLEN = os.path.join(gebruikers.config.DATA_MAP, "toestellen.json")


def _h(koekje):
    return hashlib.sha256(koekje.encode("utf-8")).hexdigest()


def sessie_sleutel(request):
    return _h(request.cookies.get(KOEKJE, ""))


def bewaar_toestellen():
    nu = time.time()
    try:
        gebruikers.config.schrijf_json(TOESTELLEN, {k: v for k, v in SESSIES.items()
                                                    if v.get("onthouden") and v["tot"] > nu})
        try:
            os.chmod(TOESTELLEN, 0o600)
        except OSError:
            pass
    except OSError as e:
        log.warning("toestellen.json niet bewaard: %s", e)


def laad_toestellen():
    try:
        with open(TOESTELLEN, encoding="utf-8") as f:
            SESSIES.update({k: v for k, v in json.load(f).items() if v.get("tot", 0) > time.time()})
    except (OSError, ValueError):
        pass


def ingelogd(request):
    s = SESSIES.get(sessie_sleutel(request))
    if not s or s["tot"] < time.time():
        return None
    g = gebruikers.lees().get(gebruikers.normaal(s["naam"]))
    if not g or not g.get("actief", True) or g.get("hash", "")[-16:] != s.get("pw"):
        # verwijderd, nonactief of nieuw wachtwoord (ook via GEBRUIKERS): opnieuw aanmelden
        SESSIES.pop(sessie_sleutel(request), None)
        if s.get("onthouden"):
            bewaar_toestellen()
        return None
    return s


def koekje_pad(request):
    """Achter nginx onder een subpad (bv. /BASIC2C) zet nginx X-Forwarded-Prefix: het koekje geldt dan enkel daar."""
    pad = "/" + request.headers.get("X-Forwarded-Prefix", "").strip("/")
    return pad if pad == "/" else pad + "/"


def is_https(request):
    return request.secure or request.headers.get("X-Forwarded-Proto", "") == "https"


async def pagina(request):
    s = ingelogd(request)
    if not s:
        raise web.HTTPFound("login")
    r = web.FileResponse(os.path.join(STATIC, "terminal.html"))
    if s.get("onthouden") and s["tot"] - time.time() < ONTHOUD_DUUR - 86400:
        # onthouden toestel: bij gebruik weer 90 dagen (hoogstens een keer per dag wegschrijven)
        s["tot"] = time.time() + ONTHOUD_DUUR
        r.set_cookie(KOEKJE, request.cookies[KOEKJE], httponly=True, samesite="Strict", secure=is_https(request),
                     max_age=ONTHOUD_DUUR, path=koekje_pad(request))
        bewaar_toestellen()
    return r


async def login_pagina(request):
    if ingelogd(request):
        raise web.HTTPFound("./")
    return web.FileResponse(os.path.join(STATIC, "login.html"))


async def login(request):
    ip = request.remote or "?"
    if ip in ("127.0.0.1", "::1"):  # achter nginx: het echte adres van de browser
        ip = request.headers.get("X-Real-IP", ip)
    aantal, sinds = FOUTEN.get(ip, (0, 0))
    if aantal >= MAX_POGINGEN and time.time() - sinds < BLOKKEER:
        raise web.HTTPFound("login?fout=blok")
    form = await request.post()
    naam, wachtwoord = str(form.get("naam", ""))[:40], str(form.get("wachtwoord", ""))[:200]
    g = await asyncio.get_running_loop().run_in_executor(None, gebruikers.controleer, naam, wachtwoord)
    if not g:
        FOUTEN[ip] = (aantal + 1 if time.time() - sinds < BLOKKEER else 1, time.time())
        log.warning("foute login voor %r vanaf %s", naam, ip)
        raise web.HTTPFound("login?fout=1")
    FOUTEN.pop(ip, None)
    sleutel = secrets.token_urlsafe(32)
    onthouden = bool(form.get("onthouden"))
    duur = ONTHOUD_DUUR if onthouden else SESSIE_DUUR
    SESSIES[_h(sleutel)] = {"naam": g["naam"], "station": gebruikers.station_van(g), "tot": time.time() + duur,
                            "onthouden": onthouden, "pw": g.get("hash", "")[-16:], "ip": ip,
                            "sinds": time.strftime("%Y-%m-%d %H:%M")}
    if onthouden:
        bewaar_toestellen()
    log.info("%s ingelogd vanaf %s%s", g["naam"], ip, " (toestel onthouden)" if onthouden else "")
    r = web.HTTPFound("./")
    r.set_cookie(KOEKJE, sleutel, httponly=True, samesite="Strict", secure=is_https(request), max_age=duur,
                 path=koekje_pad(request))
    raise r


async def afmelden(request):
    s = SESSIES.pop(sessie_sleutel(request), None)
    if s and s.get("onthouden"):
        bewaar_toestellen()  # afmelden = dit toestel vergeten: de volgende keer opnieuw het wachtwoord
    r = web.HTTPFound("login")
    r.del_cookie(KOEKJE, path=koekje_pad(request))
    raise r


async def wie(request):
    s = ingelogd(request)
    if not s:
        raise web.HTTPUnauthorized()
    return web.json_response({"naam": s["naam"], "station": s["station"],
                              "beheerder": gebruikers.is_beheerder(s["naam"]),
                              "bestanden": await bestanden_aan(request)})


# ---- pagina BACKUP (enkel beheerders): instellingen van de USB-backup, toestand, NU BACKUP MAKEN ----

BACKUP_INSTELLINGEN = os.path.join(gebruikers.config.DATA_MAP, "usb_backup.json")


def beheerder(request, post=False):
    s = ingelogd(request)
    if not s:
        raise web.HTTPUnauthorized()
    if not gebruikers.is_beheerder(s["naam"]):
        raise web.HTTPForbidden(text="Enkel voor beheerders (python gebruikers.py beheerder NAAM).")
    if post:   # geen verzoeken van een andere site
        herkomst = request.headers.get("Origin")
        if herkomst and herkomst.split("://", 1)[-1] not in (request.host, request.headers.get("X-Forwarded-Host")):
            raise web.HTTPForbidden()
    return s


async def backup_pagina(request):
    if not ingelogd(request):
        raise web.HTTPFound("login")
    beheerder(request)
    return web.FileResponse(os.path.join(STATIC, "backup.html"))


def _backup_gegevens():
    c = usbbackup.lees_instellingen(BACKUP_INSTELLINGEN)
    volgend = usbbackup.volgend_moment(c)
    try:
        with open(usbbackup.LOGBOEK, encoding="utf-8") as f:
            logboek = f.readlines()[-40:]
    except OSError:
        logboek = []
    return {"instellingen": c, "status": usbbackup.lees_status(), "sticks": usbbackup.sticks(),
            "label": usbbackup.LABEL, "terminals_open": sum(1 for t in TERMINALS.values() if not t.klaar),
            "volgend": volgend.isoformat(timespec="minutes") if volgend else None,
            "timer": os.path.exists("/etc/systemd/system/basic2c-usbbackup.timer"),
            "logboek": "".join(logboek)}


async def backup_gegevens(request):
    beheerder(request)
    return web.json_response(await asyncio.get_running_loop().run_in_executor(None, _backup_gegevens))


async def backup_bewaren(request):
    s = beheerder(request, post=True)
    try:
        nieuw = await request.json()
    except ValueError:
        raise web.HTTPBadRequest()
    oud = usbbackup.lees_instellingen(BACKUP_INSTELLINGEN)
    c = usbbackup.geldig({**nieuw, "nu": oud["nu"]})
    if nieuw.get("nu_backup"):
        c["nu"] = time.time()
    gebruikers.config.schrijf_json(BACKUP_INSTELLINGEN, c)
    log.info("USB-backup: instellingen bewaard door %s%s", s["naam"], " (NU BACKUP MAKEN)" if nieuw.get("nu_backup") else "")
    return web.json_response(await asyncio.get_running_loop().run_in_executor(None, _backup_gegevens))


# ---- HANDLEIDING.html (alle aangemelde gebruikers); de pagina heeft haar stijl en script ingebouwd ----

HANDLEIDING = os.path.join(os.path.dirname(HIER), "HANDLEIDING.html")


async def handleiding_pagina(request):
    if not ingelogd(request):
        raise web.HTTPFound("login")
    try:
        with open(HANDLEIDING, encoding="utf-8") as f:
            html = f.read()
    except OSError:
        raise web.HTTPNotFound(text="HANDLEIDING.html ontbreekt")
    # strikte CSP houden: enkel precies deze ingebouwde <style> en <script> toelaten (via hun hash)
    def hashes(tag):
        return " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(b.encode("utf-8")).digest()).decode()
                        for b in re.findall(r"<%s>(.*?)</%s>" % (tag, tag), html, re.S))
    csp = (f"default-src 'self'; style-src 'self' {hashes('style')}; script-src 'self' {hashes('script')}; "
           "frame-ancestors 'none'")
    return web.Response(text=html, content_type="text/html", charset="utf-8",
                        headers={"Content-Security-Policy": csp, "Cache-Control": "no-cache"})


# ---- knop BESTANDEN: filebrowser met de aanmelding van BASIC2C (pi/bestanden_activeren.sh) ----
# nginx vraagt bij elk verzoek aan /bestanden-wie wie er aangemeld is en geeft die naam door aan filebrowser
# (auth.method=proxy). Geen tweede wachtwoord, en wie nonactief wordt of afmeldt, is er meteen uit.
# Gewone gebruikers: filebrowser maakt hun map <archief>/<NAAM> en toont enkel die. Beheerders delen een
# filebrowser-gebruiker die het hele archief ziet; de knop opent hun eigen map.

FB_PAD = "/BASIC2C/BESTANDEN"     # baseURL van filebrowser
FB_ADRES = "http://127.0.0.1:8081" + FB_PAD
FB_KOP = "X-Basic2c-Gebruiker"
FB_BEHEERDER = "beheerder"      # kleine letters: kan nooit een BASIC2C-naam zijn (die zijn in hoofdletters)


# Via de externe link (damme-rpi) mag BESTANDEN enkel vanuit de zaak: dan heeft de bezoeker hetzelfde
# internetadres als deze Pi. De Pi leert dat adres door zelf de externe link te openen (/mijn-adres), dus het
# volgt vanzelf als de provider het wijzigt. Optioneel in <data_map>/bestanden.json:
#   {"extern_url": "https://.../BASIC2C", "extra_adressen": ["1.2.3.4"]}      ("extern_url": "" = extern uit)
BESTANDEN_INSTELLINGEN = os.path.join(gebruikers.config.DATA_MAP, "bestanden.json")
EXTERN_URL = "https://hs-adcom.giradns.com/BASIC2C"
ZAAK_VERS, ZAAK_OPNIEUW, ZAAK_OUD = 600, 60, 3600   # seconden: nakijken, sneller bij een onbekend adres, vergeten
NEP_ADRES = "192.0.2.1"                             # voorbeeldadres: bestaat nergens echt
ZAAK = {"adres": None, "gelukt": 0.0, "geprobeerd": 0.0}
ZAAK_SLOT = asyncio.Lock()


def _publiek(adres):
    try:
        a = ipaddress.ip_address((adres or "").strip())
    except ValueError:
        return None
    return str(a) if a.is_global else None


async def zoek_zaakadres(url):
    """Vraagt via de externe link welk adres damme-rpi van deze Pi ziet. We sturen een vals X-Real-IP mee:
    krijgen we dat terug, dan zou elke bezoeker zijn adres kunnen vervalsen en blijft BESTANDEN extern dicht."""
    ZAAK["geprobeerd"] = time.time()
    try:
        async with ClientSession(timeout=ClientTimeout(total=8, connect=4)) as c:
            async with c.get(url.rstrip("/") + "/mijn-adres", allow_redirects=False,
                             headers={"X-Real-IP": NEP_ADRES, "X-Forwarded-For": NEP_ADRES}) as r:
                r.raise_for_status()
                adres = _publiek((await r.json())["adres"])
    except (ClientError, asyncio.TimeoutError, OSError, ValueError, KeyError, TypeError) as e:
        log.warning("BESTANDEN extern: internetadres van de zaak niet gevonden: %s", e)
        return
    if adres != ZAAK["adres"]:
        log.info("BESTANDEN extern: internetadres van de zaak is %s", adres or "niet bruikbaar, extern blijft dicht")
    ZAAK.update(adres=adres, gelukt=time.time())


async def vanuit_de_zaak(adres):
    adres = _publiek(adres)
    if not adres:
        return False
    c = gebruikers.config._lees_veilig(BESTANDEN_INSTELLINGEN)
    if adres in [_publiek(str(a)) for a in c.get("extra_adressen") or []]:
        return True
    url = c.get("extern_url", EXTERN_URL)
    if not url:
        return False
    async with ZAAK_SLOT:
        wacht = ZAAK_VERS if adres == ZAAK["adres"] else ZAAK_OPNIEUW
        if time.time() - ZAAK["geprobeerd"] > wacht:
            await zoek_zaakadres(url)
        return adres == ZAAK["adres"] and time.time() - ZAAK["gelukt"] < ZAAK_OUD


async def bestanden_aan(request):
    """Mag deze bezoeker bij BESTANDEN? nginx zet X-Bestanden: 1 = eigen netwerk of Tailscale, 0 = via de
    externe link; ontbreekt de kop, dan is filebrowser hier niet geactiveerd."""
    kop = request.headers.get("X-Bestanden")
    return kop == "1" or (kop == "0" and await vanuit_de_zaak(request.headers.get("X-Real-IP")))


async def mijn_adres(request):
    return web.json_response({"adres": request.headers.get("X-Real-IP", "")}, headers={"Cache-Control": "no-store"})


def fb_naam(naam):
    return FB_BEHEERDER if gebruikers.is_beheerder(naam) else gebruikers.normaal(naam)


def _token_naam(token):
    """De gebruiker in een token van filebrowser; de handtekening kijkt filebrowser zelf na."""
    try:
        deel = token.split(".")[1]
        return json.loads(base64.urlsafe_b64decode(deel + "=" * (-len(deel) % 4)))["user"]["username"]
    except (IndexError, KeyError, TypeError, ValueError):
        return None


async def bestanden_wie(request):
    s = ingelogd(request)
    if not s:
        raise web.HTTPUnauthorized()
    if not await bestanden_aan(request):
        raise web.HTTPForbidden()
    naam = fb_naam(s["naam"])
    pad = request.headers.get("X-Bestanden-Pad", "")
    if pad.startswith(FB_PAD + "/api/") and pad != FB_PAD + "/api/login":
        # een tabblad dat nog openstaat van een vorige gebruiker van deze browser: weigeren
        for token in (request.headers.get("X-Auth"), request.cookies.get("auth")):
            if token and _token_naam(token) != naam:
                raise web.HTTPUnauthorized()
    return web.Response(status=204, headers={FB_KOP: naam})


def pdf_naam(pad):
    """Naam in de eigen map. Uit SERVER2012 met de map ervoor (LEVBON-039988.pdf): hetzelfde nummer kan ook
    een offerte of factuur zijn."""
    naam, map_ = os.path.basename(pad), os.path.dirname(pad)
    boven = os.path.dirname(map_)
    if os.path.basename(map_).upper() == "PDF" and os.path.realpath(boven) != os.path.realpath(os.path.dirname(HIER)):
        return f"{os.path.basename(boven)}-{naam}"
    return naam


async def pdf_naar_eigen_map(naam, pad):
    """Een kopie van elke gemaakte PDF in <archief>/<NAAM>/PDF. Het origineel blijft waar het staat. Loopt via
    filebrowser (de mappen zijn van alain, deze server draait als wang). Lukt het niet, of is BESTANDEN niet
    geactiveerd, dan merkt de gebruiker daar niets van: enkel een regel in het logboek."""
    fb = fb_naam(naam)
    doel = ("/" + gebruikers.normaal(naam) if fb == FB_BEHEERDER else "") + "/PDF/" + pdf_naam(pad)
    try:
        async with ClientSession(timeout=ClientTimeout(total=60, connect=5)) as c:
            async with c.post(FB_ADRES + "/api/login", headers={FB_KOP: fb}) as r:
                r.raise_for_status()
                kop = {"X-Auth": await r.text(), FB_KOP: fb}
            with open(pad, "rb") as f:
                async with c.post(f"{FB_ADRES}/api/resources{quote(doel)}?override=true", headers=kop, data=f) as r:
                    r.raise_for_status()
    except (ClientError, asyncio.TimeoutError, OSError, ValueError) as e:
        log.warning("PDF niet gekopieerd naar de map van %s (%s): %s", naam, os.path.basename(pad), e)


async def bestanden(request):
    s = ingelogd(request)
    if not s:
        raise web.HTTPFound("login")
    if not await bestanden_aan(request):
        raise web.HTTPForbidden(text="BESTANDEN is hier niet beschikbaar.")
    if not gebruikers.is_beheerder(s["naam"]):
        raise web.HTTPFound("BESTANDEN/files/")
    eigen = gebruikers.normaal(s["naam"])
    try:
        async with ClientSession(timeout=ClientTimeout(total=10)) as c:
            async with c.post(FB_ADRES + "/api/login", headers={FB_KOP: FB_BEHEERDER}) as r:
                r.raise_for_status()
                kop = {"X-Auth": await r.text(), FB_KOP: FB_BEHEERDER}
            async with c.get(f"{FB_ADRES}/api/resources/{eigen}/", headers=kop) as r:
                bestaat = r.status == 200
            if not bestaat:
                async with c.post(f"{FB_ADRES}/api/resources/{eigen}/", headers=kop) as r:
                    r.raise_for_status()
    except (ClientError, asyncio.TimeoutError) as e:
        log.warning("BESTANDEN: filebrowser antwoordt niet goed: %s", e)
        raise web.HTTPBadGateway(text="filebrowser antwoordt niet. Vraag de beheerder.")
    raise web.HTTPFound(f"BESTANDEN/files/{eigen}/")


# ---- pagina GEBRUIKERS (enkel beheerders): toevoegen, wijzigen, actief/nonactief, verwijderen ----

async def gebruikers_pagina(request):
    if not ingelogd(request):
        raise web.HTTPFound("login")
    beheerder(request)
    return web.FileResponse(os.path.join(STATIC, "gebruikers.html"))


def _gebruikers_gegevens(ik):
    lijst = gebruikers.overzicht()
    for g in lijst:
        t = TERMINALS.get(g["naam"])
        g["terminal_open"] = bool(t and not t.klaar)
    return {"gebruikers": lijst, "ik": ik, "min_wachtwoord": gebruikers.MIN_WACHTWOORD, **gebruikers.keuzes()}


async def gebruikers_gegevens(request):
    s = beheerder(request)
    return web.json_response(_gebruikers_gegevens(s["naam"]))


async def _afsluiten(naam):
    """Na verwijderen, nonactief of nieuw wachtwoord: sessies weg en de open terminal sluiten."""
    weg = [k for k, v in SESSIES.items() if v["naam"] == naam]
    for k in weg:
        del SESSIES[k]
    if weg:
        bewaar_toestellen()
    t = TERMINALS.get(naam)
    if t and not t.klaar:
        await t.stop()


async def gebruikers_bewaren(request):
    s = beheerder(request, post=True)
    try:
        m = await request.json()
    except ValueError:
        raise web.HTTPBadRequest()
    actie, naam = m.get("actie"), gebruikers.normaal(str(m.get("naam", "")))
    tekst = lambda k: (str(m[k]) if m.get(k) not in (None, "") else None)  # noqa: E731
    loop = asyncio.get_running_loop()
    try:
        if naam == s["naam"] and (actie == "verwijderen" or m.get("actief") is False or m.get("beheerder") is False):
            raise gebruikers.Fout("Je kunt jezelf niet verwijderen, nonactief zetten of het beheer afnemen.")
        if actie == "toevoegen":
            naam = await loop.run_in_executor(None, lambda: gebruikers.toevoegen(
                naam, str(m.get("wachtwoord", "")), tekst("terminal"), tekst("printer"), tekst("station"),
                bool(m.get("beheerder"))))
            if m.get("printer") == "":
                gebruikers.printer_wissen(naam)   # "(volgens terminal)"
        elif actie == "wijzigen":
            await loop.run_in_executor(None, lambda: gebruikers.wijzigen(
                naam, tekst("wachtwoord"), tekst("terminal"), tekst("printer"), m.get("actief"), m.get("beheerder")))
            if m.get("printer") == "":
                gebruikers.printer_wissen(naam)   # "(volgens terminal)"
        elif actie == "verwijderen":
            gebruikers.verwijderen(naam)
        else:
            raise web.HTTPBadRequest()
    except gebruikers.Fout as e:
        return web.json_response({"fout": str(e)}, status=400)
    log.info("gebruikers: %s %s door %s%s", actie, naam, s["naam"], " (nieuw wachtwoord)" if m.get("wachtwoord") else "")
    if naam == s["naam"] and m.get("wachtwoord"):
        s["pw"] = gebruikers.lees()[naam]["hash"][-16:]   # eigen wachtwoord gewijzigd: aangemeld blijven
        if s.get("onthouden"):
            bewaar_toestellen()
    elif actie == "verwijderen" or m.get("actief") is False or m.get("wachtwoord"):
        await _afsluiten(naam)
    return web.json_response(_gebruikers_gegevens(s["naam"]))


async def websocket(request):
    s = ingelogd(request)
    if not s:
        raise web.HTTPUnauthorized()
    herkomst = request.headers.get("Origin")
    if herkomst and herkomst.split("://", 1)[-1] not in (request.host, request.headers.get("X-Forwarded-Host")):
        raise web.HTTPForbidden()
    ws = web.WebSocketResponse(heartbeat=30, max_msg_size=64 * 1024)
    await ws.prepare(request)
    term = TERMINALS.get(s["naam"])
    if term is None or term.klaar:
        term = TerminalSessie(s["naam"], s["station"])
        TERMINALS[s["naam"]] = term
        await term.start()
    term.klanten.add(ws)
    # versie van de browserbestanden: na een update herlaadt de pagina zichzelf (terminal.js)
    v = max(os.path.getmtime(os.path.join(STATIC, f)) for f in ("terminal.js", "stijl.css", "terminal.html"))
    await ws.send_str(json.dumps({"soort": "versie", "v": int(v)}))
    if term.laatste_scherm:
        await ws.send_str(term.laatste_scherm)
    try:
        async for msg in ws:
            if msg.type != WSMsgType.TEXT:
                continue
            if s["tot"] < time.time() or sessie_sleutel(request) not in SESSIES:
                break  # sessie verlopen of afgemeld
            try:
                m = json.loads(msg.data)
            except ValueError:
                continue
            if m.get("soort") == "toets":
                await term.toets({"soort": "toets", "tekst": m.get("tekst"), "naam": m.get("naam")})
    finally:
        term.klanten.discard(ws)
        if not term.klanten:
            term.zonder_klant_sinds = time.time()
    return ws


async def bestand(request):
    s = ingelogd(request)
    if not s:
        raise web.HTTPUnauthorized()
    term = TERMINALS.get(s["naam"])
    pad = term and term.bestanden.get(request.match_info["sleutel"])
    if not pad or not os.path.isfile(pad):
        raise web.HTTPNotFound()
    naam = os.path.basename(pad)
    # Alain 17-12: alles als download; ?open=1 (alleen PDF) toont het bestand in een nieuw tabblad
    wijze = "inline" if request.query.get("open") == "1" and naam.lower().endswith(".pdf") else "attachment"
    return web.FileResponse(pad, headers={"Content-Disposition": f'{wijze}; filename="{naam}"'})


@web.middleware
async def veilig(request, handler):
    r = await handler(request)
    r.headers.setdefault("X-Frame-Options", "DENY")
    r.headers.setdefault("X-Content-Type-Options", "nosniff")
    r.headers.setdefault("Referrer-Policy", "no-referrer")
    r.headers.setdefault("Content-Security-Policy",
                         "default-src 'self'; connect-src 'self' ws: wss:; frame-ancestors 'none'")
    return r


async def opruimen(app, inactief):
    while True:
        await asyncio.sleep(60)
        nu = time.time()
        oud = [k for k, v in SESSIES.items() if v["tot"] < nu]
        for k in oud:
            del SESSIES[k]
        if oud:
            bewaar_toestellen()
        for term in list(TERMINALS.values()):
            if not term.klanten and nu - term.zonder_klant_sinds > inactief * 60:
                log.info("terminal van %s gestopt: %d minuten zonder browser", term.naam, inactief)
                await term.stop()


def maak_app(inactief=240):
    app = web.Application(middlewares=[veilig], client_max_size=64 * 1024)
    app.router.add_get("/", pagina)
    app.router.add_get("/login", login_pagina)
    app.router.add_post("/login", login)
    app.router.add_post("/afmelden", afmelden)
    app.router.add_get("/wie", wie)
    app.router.add_get("/ws", websocket)
    app.router.add_get("/bestand/{sleutel}", bestand)
    app.router.add_get("/backup", backup_pagina)
    app.router.add_get("/backup/gegevens", backup_gegevens)
    app.router.add_post("/backup/bewaren", backup_bewaren)
    app.router.add_get("/handleiding", handleiding_pagina)
    app.router.add_get("/bestanden", bestanden)
    app.router.add_get("/bestanden-wie", bestanden_wie)
    app.router.add_get("/mijn-adres", mijn_adres)
    app.router.add_get("/gebruikers", gebruikers_pagina)
    app.router.add_get("/gebruikers/lijst", gebruikers_gegevens)
    app.router.add_post("/gebruikers/bewaren", gebruikers_bewaren)
    app.router.add_static("/static/", STATIC)

    async def geen_oude_versie(request, response):
        # na bijwerken.sh meteen de nieuwe terminal.js/stijl.css gebruiken (de browser vraagt telkens na)
        if request.path.startswith("/static/") or request.path in ("/", "/backup", "/gebruikers"):
            response.headers["Cache-Control"] = "no-cache"

    app.on_response_prepare.append(geen_oude_versie)

    async def bij_start(app):
        laad_toestellen()
        app["opruimer"] = asyncio.create_task(opruimen(app, inactief))

    async def bij_stop(app):
        app["opruimer"].cancel()
        await asyncio.gather(*(t.stop() for t in list(TERMINALS.values())), return_exceptions=True)

    app.on_startup.append(bij_start)
    app.on_shutdown.append(bij_stop)
    return app


def main():
    ap = argparse.ArgumentParser(description="BASIC2C webterminal (multi user)")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--poort", type=int, default=8080)
    ap.add_argument("--cert", help="certificaat (PEM) voor https")
    ap.add_argument("--sleutel", help="private sleutel (PEM) voor https")
    ap.add_argument("--inactief", type=int, default=240, help="minuten zonder browser voor een terminal stopt")
    a = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    if not gebruikers.lees():
        print(f"Nog geen gebruikers in {gebruikers.BESTAND}.\n"
              f"Eerst: python {os.path.join(HIER, 'gebruikers.py')} toevoegen NAAM")
        return 1
    ctx = None
    if a.cert:
        ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
        ctx.load_cert_chain(a.cert, a.sleutel)
    web.run_app(maak_app(a.inactief), host=a.host, port=a.poort, ssl_context=ctx, access_log=None)
    return 0


if __name__ == "__main__":
    sys.exit(main())
