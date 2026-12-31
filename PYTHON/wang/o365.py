"""
Mail versturen met het eigen Office 365-account van de gebruiker (Microsoft Graph, gedelegeerde machtiging
Mail.Send). Voor de webversie (Pi) en elke pc zonder standaard mailprogramma.

Instellingen (geen geheimen): <DATA_MAP>/o365.json = {"client_id": "...", "tenant_id": "..."}, de app-registratie
"BASIC2C" in Entra (openbare clientstromen aan, machtigingen Mail.Send, User.Read, offline_access).
Per BASIC2C-gebruiker (web: WANG_GEBRUIKER, anders het station) wordt na de eerste aanmelding (apparaatcode,
microsoft.com/devicelogin) enkel het vernieuwingstoken bewaard in <DATA_MAP>/geheim/o365/<naam>.json
(rechten 600, nooit in git). BASIC2C ziet of bewaart nooit een wachtwoord.
Teststand ("mail_test", standaard aan): de mail gaat ALTIJD naar het eigen adres van het account, wat de
oproeper ook als bestemming opgeeft.
Webversie: staat bij de gebruiker in GEBRUIKERS een Office 365-adres ("mail" in gebruikers.json), dan moet hij
met dat adres aanmelden; een koppeling met een ander account wordt geweigerd (en een oude koppeling met een
ander adres opnieuw gevraagd).
"""
import base64
import io
import json
import mimetypes
import os
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from . import config

SCOPE = "https://graph.microsoft.com/Mail.Send https://graph.microsoft.com/User.Read offline_access"
GRAPH = "https://graph.microsoft.com/v1.0"
MAX_BIJLAGEN = 3 * 1024 * 1024  # sendMail in één verzoek: bijlagen samen onder 3 MB


class Fout(Exception):
    pass


def instellingen():
    p = os.path.join(config.DATA_MAP, "o365.json")
    try:
        with open(p, encoding="utf-8") as f:
            c = json.load(f)
    except (OSError, ValueError):
        return None
    return c if c.get("client_id") and c.get("tenant_id") else None


def gebruiker():
    return (os.environ.get("WANG_GEBRUIKER") or config.STATION).strip().lower() or "onbekend"


def verwacht_adres():
    """Het Office 365-adres van deze gebruiker uit GEBRUIKERS (webversie), anders ""."""
    naam = os.environ.get("WANG_GEBRUIKER", "").strip().upper()
    if not naam:
        return ""
    try:
        with open(os.path.join(config.DATA_MAP, "gebruikers.json"), encoding="utf-8") as f:
            return (json.load(f).get(naam, {}).get("mail") or "").strip().lower()
    except (OSError, ValueError, AttributeError):
        return ""


def _token_pad():
    naam = "".join(c if c.isalnum() or c in "-_." else "_" for c in gebruiker())
    return os.path.join(config.DATA_MAP, "geheim", "o365", naam + ".json")


def _lees_token():
    try:
        with open(_token_pad(), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def _bewaar_token(d):
    p = _token_pad()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    try:
        os.chmod(os.path.dirname(p), 0o700)
    except OSError:
        pass
    tmp = p + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, p)


def ontkoppel():
    try:
        os.remove(_token_pad())
    except OSError:
        pass


def _post(url, velden):
    data = urllib.parse.urlencode(velden).encode()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, data=data), timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            return json.load(e)
        except ValueError:
            raise Fout(f"AANMELDEN MISLUKT ({e.code})") from e
    except (urllib.error.URLError, OSError) as e:
        raise Fout("GEEN VERBINDING MET MICROSOFT") from e


def _graph(methode, pad, token, inhoud=None):
    data = json.dumps(inhoud).encode() if inhoud is not None else None
    req = urllib.request.Request(GRAPH + pad, data=data, method=methode,
                                 headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            body = r.read()
            return json.loads(body) if body else {}
    except urllib.error.HTTPError as e:
        try:
            m = json.load(e).get("error", {}).get("code", "")
        except ValueError:
            m = ""
        raise Fout(f"MICROSOFT GRAPH FOUT {e.code} {m}".strip()) from e
    except (urllib.error.URLError, OSError) as e:
        raise Fout("GEEN VERBINDING MET MICROSOFT") from e


def _vernieuw(c, tok):
    r = _post(f"https://login.microsoftonline.com/{c['tenant_id']}/oauth2/v2.0/token",
              {"client_id": c["client_id"], "grant_type": "refresh_token",
               "refresh_token": tok["refresh_token"], "scope": SCOPE})
    if "access_token" not in r:
        return None
    _bewaar_token({"refresh_token": r.get("refresh_token", tok["refresh_token"]), "adres": tok.get("adres", "")})
    return r["access_token"]


def _koppel(t, c):
    """Apparaatcode: de gebruiker meldt zich aan op microsoft.com/devicelogin met zijn eigen account."""
    if t is None:
        raise Fout("OFFICE 365 NIET GEKOPPELD")
    basis = f"https://login.microsoftonline.com/{c['tenant_id']}/oauth2/v2.0"
    r = _post(basis + "/devicecode", {"client_id": c["client_id"], "scope": SCOPE})
    if "user_code" not in r:
        raise Fout("AANMELDEN BIJ MICROSOFT MISLUKT: " + str(r.get("error", ""))[:30])
    verwacht = verwacht_adres()
    scherm = t.bewaar_scherm()
    try:
        einde = time.time() + int(r.get("expires_in", 900))
        while True:
            t.wis_rijen(17, 22)
            t.at(17, 0, 80).p("OFFICE 365 KOPPELEN (1 KEER PER GEBRUIKER): ", gebruiker().upper())
            t.at(18, 0, 80).p("Ga naar ", r.get("verification_uri", "https://microsoft.com/devicelogin"))
            t.at(19, 0, 80).p("en geef de code ", r["user_code"], " in. Meld je aan met ",
                              verwacht[:40] if verwacht else "je EIGEN account", ".")
            t.at(21, 0, 80)
            v = t.invoer("DRUK RETURN NA HET AANMELDEN (0=STOPPEN) : ", 4).strip()
            if v in ("0", "ESC", "END"):
                raise Fout("KOPPELEN GESTOPT")
            if time.time() > einde:
                raise Fout("CODE VERLOPEN, OPNIEUW PROBEREN")
            tk = _post(basis + "/token", {"client_id": c["client_id"], "device_code": r["device_code"],
                                          "grant_type": "urn:ietf:params:oauth:grant-type:device_code"})
            if "access_token" in tk:
                me = _graph("GET", "/me?$select=mail,userPrincipalName", tk["access_token"])
                adres = me.get("mail") or me.get("userPrincipalName") or ""
                if verwacht and adres.strip().lower() != verwacht:
                    raise Fout(f"AANGEMELD ALS {adres[:30]}, MOET {verwacht[:30]} ZIJN")
                _bewaar_token({"refresh_token": tk.get("refresh_token", ""), "adres": adres})
                return tk["access_token"]
            fout = tk.get("error", "")
            if fout in ("authorization_pending", "slow_down"):
                t.at(20, 0, 80).p("NOG NIET AANGEMELD - eerst aanmelden, dan RETURN")
                continue
            raise Fout(("AANMELDEN MISLUKT: " + fout)[:60])
    finally:
        t.herstel_scherm(scherm)


def token(t=None):
    c = instellingen()
    if c is None:
        raise Fout("OFFICE 365 NIET INGESTELD (o365.json)")
    tok = _lees_token()
    verwacht = verwacht_adres()
    if verwacht and (tok.get("adres") or "").strip().lower() != verwacht:
        tok = {}  # adres in GEBRUIKERS gewijzigd: opnieuw koppelen
    if tok.get("refresh_token"):
        a = _vernieuw(c, tok)
        if a:
            return a
    return _koppel(t, c)


def eigen_adres(t=None):
    a = token(t)
    adres = _lees_token().get("adres")
    if not adres:
        me = _graph("GET", "/me?$select=mail,userPrincipalName", a)
        adres = me.get("mail") or me.get("userPrincipalName") or ""
    return adres


def _zip(naam, inhoud):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(naam, inhoud)
    return os.path.splitext(naam)[0] + ".zip", b.getvalue()


def _bijlagen(paden):
    """[(naam, inhoud)]; samen te groot voor een mail (bv. alle stocklijsten, 5 MB): elk bestand als .zip."""
    bij = []
    for p in [p for p in paden if p]:
        if not os.path.exists(p):
            raise Fout(f"BIJLAGE ONTBREEKT: {os.path.basename(p)}")
        with open(p, "rb") as f:
            bij.append((os.path.basename(p), f.read()))
    if sum(len(i) for _, i in bij) > MAX_BIJLAGEN:
        bij = [_zip(n, i) for n, i in bij]
        if sum(len(i) for _, i in bij) > MAX_BIJLAGEN:
            raise Fout("BIJLAGEN TE GROOT (MAX 3 MB)")
    return bij


def verstuur(aan, onderwerp, tekst, bijlagen=(), tonen=True, t=None):
    """Zoals mail.verstuur. tonen=True: eerst op het scherm bevestigen (er is geen mailvenster)."""
    a = token(t)
    if config.station().get("mail_test", True):
        aan = eigen_adres(t)  # teststand: nooit naar de klant
    if not aan or "@" not in aan:
        raise Fout("GEEN E-MAILADRES")
    bij = [{"@odata.type": "#microsoft.graph.fileAttachment", "name": naam,
            "contentType": mimetypes.guess_type(naam)[0] or "application/octet-stream",
            "contentBytes": base64.b64encode(inh).decode()} for naam, inh in _bijlagen(bijlagen)]
    if tonen and t is not None:
        scherm = t.bewaar_scherm()
        try:
            t.at(21, 0, 80)
            ok = t.invoer(f"MAIL NAAR {aan[:40]} VERSTUREN (1=JA/0=NEE) : ", 4).strip() == "1"
        finally:
            t.herstel_scherm(scherm)
        if not ok:
            return False
    _graph("POST", "/me/sendMail", a, {
        "message": {"subject": onderwerp, "body": {"contentType": "Text", "content": tekst},
                    "toRecipients": [{"emailAddress": {"address": aan}}], "attachments": bij},
        "saveToSentItems": True})
    return True
