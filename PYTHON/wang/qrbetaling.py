"""
qrbetaling.py - betaling met QR-code (Bancontact) via het programma in BASIC2C\\QR-Betaling.

BancontactKassa.exe --bedrag 12,50 --referentie BON37062 toont de QR-code op het tweede scherm en
wacht tot de klant betaald heeft. Afsluitcode 0 = gelukt, 1 = niet gelukt, 2 = fout.
Gebruikt door de leveringsbon (BNLEVC5, betaalcode 7) en BONBETALINGEN (CONLBN6 nr 2).
"""
import os
import subprocess
import sys

from . import config

# Webversie: terminal_proces.py zet hier een functie (bedrag, referentie) die de browser vraagt de kassa
# op de pc van de gebruiker te starten (link bckassa:<bedrag>/<referentie>). De uitkomst ziet de server
# niet: na de betaling wordt gevraagd of ze gelukt is.
WEB = None

CODE = 7          # betaalcode QR CODE (4 is in global5 al "te factureren", 7 was vrij)
NAAM = "QR CODE"


def kassa():
    """Pad van BancontactKassa.exe: eerst in BASIC2C\\QR-Betaling, dan de standaardinstallatie."""
    for p in (config.INSTELLINGEN.get("bancontact_kassa"),
              os.path.join(config.BRON_MAP, "QR-Betaling", "BancontactKassa", "BancontactKassa.exe"),
              r"C:\wangprint\BancontactKassa.exe"):
        if p and os.path.exists(p):
            return p
    return None


def referentie_web(referentie):
    return "".join(c if c.isalnum() or c in "-_" else "-" for c in str(referentie))[:40] or "BASIC2C"


def betaal(bedrag, referentie, t=None):
    """Start de kassa en wacht. Geeft (gelukt, melding). t = terminal (nodig in de webversie)."""
    if WEB is not None and t is not None:
        WEB(f"{bedrag:.2f}".replace(".", ","), referentie_web(referentie))
        r, k = t.r, 0
        while True:
            t.at(r, k, 80)
            a = t.invoer(f"QR {bedrag:.2f} EUR OP DE KASSA VAN DEZE PC - BETALING GELUKT (J/N) : ", 2).strip().upper()
            if a in ("J", "N"):
                break
        t.at(r, k, 80)
        return (True, "QR-BETALING GELUKT") if a == "J" else (False, "QR-BETALING NIET GELUKT")
    exe = kassa()
    if sys.platform != "win32" or not exe:
        return False, "QR-KASSA (BancontactKassa.exe) NIET GEVONDEN OP DEZE PC"
    cmd = [exe, "--bedrag", f"{bedrag:.2f}".replace(".", ","), "--referentie", str(referentie)]
    try:
        r = subprocess.run(cmd, cwd=os.path.dirname(exe))
    except OSError as e:
        return False, f"QR-KASSA START NIET: {e}"[:70]
    if r.returncode == 0:
        return True, "QR-BETALING GELUKT"
    if r.returncode == 1:
        return False, "QR-BETALING NIET GELUKT"
    return False, "QR-BETALING: FOUT (ZIE MELDING VAN DE KASSA)"
