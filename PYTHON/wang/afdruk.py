"""
afdruk.py - afdrukken zoals global5: tekstbestand schrijven en WANGprint starten.

Op de Wang/Niakwa (zie projectgeheugen wangprint.md):
  * PRINTERS op D11: P09$(20)30 omschrijving, Q09$(20)30 (begin van) Windows-printernaam, P09(20) lade.
  * elke terminal heeft een standaardprinter (PN01); keuze 6 = WINDOWS (Preview) -> '?' = voorbeeld.
  * uitvoer naar c:\\wangprint\\PRINTER.TXT, dan
      wangprint PRINTER.TXT /k=<aantal> /f=<formulier> /p=1<lade> /pn=<Windows-naam> [/LC] [?]

Hier:
  * printertabel = <data_map>\\printers.json (GEDEELD door alle stations); bij de eerste start gevuld uit
    PRINTERS van de D11-kopie (BACKUP\\PLAT1_D11_*.BS2).
  * standaardprinter: zie standaard_printer() (eigen printer van de PC > terminaltabel > zoals in global5).
  * printer 4 = E-MAIL: de afdruk wordt een PDF die gemaild wordt (pdfmail.py); 6 = PDF.
  * het tekstbestand komt in de uitvoermap van het station (nooit gedeeld: twee PC's overschrijven
    elkaars PRINTER.TXT dus niet).
"""
import datetime as dt
import glob
import os
import re
import subprocess
import sys

from . import config, standaardprinters
from .config import schrijf_json

WANGPRINT_STANDAARD = r"C:\Program Files\Dhollander\WANGprint\WANGprint.exe"
# WANGprint 3 (Python) zit mee in BASIC2C\WANGPRINT: gebruikt als WANGprint.exe op deze PC ontbreekt
# (autonome kopie op USB / andere PC) en voor de PDF-teststand.
WANGPRINT_PY = os.path.join(config.BRON_MAP, "WANGPRINT", "wangprint.py")
PREVIEW, EMAIL, KOPIETOESTEL = 6, 4, 3
PROGRAMMA = ""    # het lopende global5-programma (menu._start), voor de standaardprinter
TERMINAL = None   # het scherm van dit proces (menu.hoofd): PDF mailen vraagt het adres daarop
# Alain 10-12-2026: voorlopig geen keuze scherm/bestand/printer en geen printernummer meer: elke afdruk gaat
# met wangprint.py naar een PDF, die meteen opent in de standaard pdf-lezer en bewaard wordt in de map
# Documenten van het toestel (plus de kopie in SERVER2012). Terug naar de keuzes: ALLES_PDF = False.
WEB = False  # True in de webterminal (WEB/terminal_proces.py): bestanden gaan naar de browser
# Webversie met LOKALE PRINTERS aangevinkt: LOKAAL = de Windows-printers van de pc waar de browser op draait en
# DRUK_LOKAAL(pad, opdracht) geeft de afdruk aan die pc (BASIC2C_LOKAAL_AFDRUKKEN.bat). None = alles wordt een PDF.
LOKAAL = None
DRUK_LOKAAL = None
ALLES_PDF = False  # Alain 11-12-2026: keuzes 1-4 terug (RETURN = 4), printer 6 = PDF via wangprint.py


def documenten_map():
    """De standaard map Documenten van het toestel (Windows: ook als die verplaatst is, bv. naar OneDrive)."""
    if sys.platform == "win32":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                pad = os.path.expandvars(winreg.QueryValueEx(k, "Personal")[0])
            if os.path.isdir(pad):
                return pad
        except OSError:
            pass
    else:
        try:
            pad = subprocess.run(["xdg-user-dir", "DOCUMENTS"], capture_output=True, text=True, timeout=5).stdout.strip()
            if pad and os.path.isdir(pad) and pad != os.path.expanduser("~"):
                return pad
        except (OSError, subprocess.SubprocessError):
            pass
    pad = os.path.join(os.path.expanduser("~"), "Documents")
    return pad if os.path.isdir(pad) else os.path.expanduser("~")


PDF_MAP = documenten_map() if ALLES_PDF else os.path.join(config.BRON_MAP, "PDF")


def _uit_d11():
    from .wangbestand import Platter, tekst, wang_getal
    kand = sorted(glob.glob(os.path.join(config.BRON_MAP, "BACKUP", "PLAT1_D11_*.BS2")))
    if not kand:
        return None
    p = Platter(kand[-1])
    try:
        v, _ = p.record(p.catalogus()["PRINTERS"][0])
    finally:
        p.sluit()
    return [{"nr": i + 1, "omschrijving": tekst(v[i]).strip(), "windowsnaam": tekst(v[20 + i]).strip(),
             "lade": int(wang_getal(v[40 + i]))} for i in range(20)]


def printers():
    """De 20 printers (index 0 = nr 1), zoals PRINTERS op D11."""
    if os.path.exists(config.PRINTERS):
        import json
        with open(config.PRINTERS, encoding="utf-8") as f:
            return json.load(f)
    tabel = _uit_d11() or [{"nr": i + 1, "omschrijving": "", "windowsnaam": "", "lade": 0} for i in range(20)]
    tabel[PREVIEW - 1].setdefault("omschrijving", "WINDOWS (Preview)")
    try:
        schrijf_json(config.PRINTERS, tabel)
    except OSError:
        pass
    return tabel


def lokale_printers():
    """Windows-printers op DEZE PC (wat 'wangprint printers' toont); in de webversie die van de pc met de browser."""
    if WEB:
        return list(LOKAAL or [])
    try:
        from PySide6.QtPrintSupport import QPrinterInfo
        return list(QPrinterInfo.availablePrinterNames())
    except Exception:  # noqa: BLE001
        return []


def windows_printer(naam, lokaal=None):
    """Zoals /pn= in WANGprint: de printer waarvan de naam met `naam` begint (anders: die naam bevat)."""
    if not naam:
        return None
    lokaal = lokale_printers() if lokaal is None else lokaal
    for test in (lambda x: x.upper().startswith(naam.upper()), lambda x: naam.upper() in x.upper()):
        hit = [x for x in lokaal if test(x)]
        if hit:
            return hit[-1]  # WANGprint v2: laatste treffer wint
    return None


def alles_pdf():
    """Wordt elke afdruk een PDF? In de teststand, en in de webversie zonder LOKALE PRINTERS."""
    return bool(config.station().get("pdf_test")) or (WEB and LOKAAL is None)


def beschikbaar(nr, lokaal=None):
    """Kan dit station op printer nr afdrukken? (PDF en mail kunnen altijd, en ook alles wat toch een PDF
    wordt: zie alles_pdf)"""
    if nr in (PREVIEW, EMAIL) or alles_pdf():
        return True
    tabel = printers()
    return 1 <= nr <= len(tabel) and windows_printer(tabel[nr - 1]["windowsnaam"], lokaal) is not None


def standaard_printer(programma=None):
    """De printer die RETURN geeft, zoals PN01 in global5, voor het lopende programma. In deze volgorde:
      1. facturen: "printer_facturen" van deze PC, dan "printer" van deze PC (stations\\<PC>.json);
      2. hetzelfde uit de terminaltabel (terminals.json);
      3. zoals in global5: per programma en terminalnummer (standaardprinters.py).
    Bestaat die printer niet op deze PC, of in de webversie zonder LOKALE PRINTERS: 6 = PDF."""
    if WEB and LOKAAL is None:
        return PREVIEW
    programma = PROGRAMMA if programma is None else programma
    term = config.station()["terminal"]
    nr = None
    for bron in (config.station_bestand(), config.terminals().get(term, {})):
        if programma in standaardprinters.FACTUREN:
            nr = nr or bron.get("printer_facturen")
        nr = nr or bron.get("printer")
    nr = nr or standaardprinters.global5(programma, term)
    return nr if beschikbaar(nr) else PREVIEW


def printer_naam(nr):
    """Omschrijving van printer nr voor op het scherm; in de teststand staat erbij dat het een PDF wordt."""
    if nr == PREVIEW:
        return "PDF"
    try:
        naam = printers()[nr - 1]["omschrijving"] or f"PRINTER {nr}"
    except (IndexError, KeyError, OSError, ValueError):
        naam = f"PRINTER {nr}"
    if nr != EMAIL and alles_pdf():
        naam += " (TEST: PDF)"
    return naam


def melding(nr, pad):
    """Wat er met de afdruk gebeurde, voor onderaan het scherm."""
    if nr in (PREVIEW, EMAIL) or pad.lower().endswith(".pdf"):
        return "PDF BEWAARD: " + os.path.basename(pad)
    return ("NAAR DE PRINTER: " if WEB else "AFGEDRUKT: ") + os.path.basename(pad)


def wangprint_pad():
    return config.INSTELLINGEN.get("wangprint") or WANGPRINT_STANDAARD


def wangprint_py():
    return config.station().get("wangprint_py") or config.INSTELLINGEN.get("wangprint_py") or WANGPRINT_PY


def wangprint_prefix():
    """Programma waarmee WANGprint gestart wordt: WANGprint.exe als die er is, anders WANGprint 3 (Python)."""
    exe = wangprint_pad()
    if config.INSTELLINGEN.get("wangprint") or os.path.exists(exe):
        return [exe]
    return [sys.executable, wangprint_py()]


def opdracht(bestand, nr, formulier=0, kopies=1, breed=False):
    """Commandline voor WANGprint, zoals de BASIC-programma's ze opbouwen."""
    tabel = printers()
    pr = tabel[nr - 1] if 1 <= nr <= len(tabel) else {"windowsnaam": "", "lade": 0}
    lokaal = lokale_printers()
    if pr["windowsnaam"] and not any(x.startswith(pr["windowsnaam"]) for x in lokaal):
        # WANGprint 2 zoekt enkel op het begin van de naam (bv. niet in \\\\SERVER\\HP-3015P1): de volledige naam geven
        pr = {**pr, "windowsnaam": windows_printer(pr["windowsnaam"], lokaal) or pr["windowsnaam"]}
    cmd = wangprint_prefix() + [bestand, f"/k={kopies}", f"/f={formulier}"]
    if nr == PREVIEW or not pr["windowsnaam"]:
        cmd.append("?")  # voorbeeld op het scherm
    elif nr == KOPIETOESTEL:
        # global5: lijsten op A3 liggend (als het programma dat doet), anders A4 uit lade 3 (liggend) of 2 (staand)
        if formulier == 0 and PROGRAMMA in standaardprinters.A3_OP_KOPIETOESTEL:
            return cmd + [f"/p=1{pr['lade']}", f"/pn={pr['windowsnaam']}", "/A3", "/LS"]
        cmd += [f"/p=1{3 if breed else 2}", f"/pn={pr['windowsnaam']}"]
    else:
        cmd += [f"/p=1{pr['lade']}", f"/pn={pr['windowsnaam']}"]
    if breed in ("LS", "/LS"):
        cmd.append("/LS")  # zoals LS01$=" /LS" in het global5-programma
    elif breed:
        cmd.append("/LC")  # A4 liggend/compact (Courier 8) voor lijnen breder dan 80
    return cmd


LIGGEND_PER_BLAD = 60  # /LC (A4 liggend, Courier 8): ~62 regels zichtbaar; WANGprint breekt pas bij 11 inch


def _blad_liggend(regels):
    """Zelf een blad (FF) invoegen na LIGGEND_PER_BLAD regels: WANGprint gebruikt de paginalengte van
    staand A4, waardoor bij liggend de regels tussen ~62 en ~85 buiten het blad vielen."""
    uit, n = [], 0
    for r in regels:
        if r == "\f":
            n = 0
        elif n >= LIGGEND_PER_BLAD:
            uit.append("\f")
            n = 0
        uit.append(r)
        if r != "\f":
            n += 1
    return uit


def druk_af(regels, nr, naam="PRINTER", formulier=0, kopies=1, uitvoeren=True, liggend=None, archief=None,
            mail_aan=""):
    """Schrijft het tekstbestand (ANSI, CRLF, FF tussen bladen) en start WANGprint. Geeft (pad, opdracht).
    nr = 4 (E-MAIL): PDF maken en mailen; mail_aan = het voorgestelde adres."""
    pad = os.path.join(config.uitvoer_map(), f"{naam}_{dt.datetime.now():%Y%m%d_%H%M%S}.TXT")
    # Geen eigen paginasprongen (zoals global5): een nieuw blad enkel bij FF in de tekst; WANGprint doet de rest.
    tekst = "\r\n".join(regels).replace("\r\n\f\r\n", "\f").replace("\f\r\n", "\f") + "\r\n"
    with open(pad, "w", encoding="cp1252", errors="replace", newline="") as f:
        f.write(tekst)
    if liggend is None:  # niet opgegeven: liggend (/LC) als een regel niet op staand A4 past
        liggend = max((len(r) for r in regels), default=0) > 80
    return _start(pad, nr, formulier, kopies, liggend, uitvoeren, archief, mail_aan)


def druk_bestand(bron, nr, naam=None, formulier=0, kopies=1, uitvoeren=True, mail_aan=""):
    """Een bestaand WANGprint-tekstbestand (met stuurcodes, bv. J:/UITGFACT/UFCnnnnn.TXT) ongewijzigd
    afdrukken: eerst een kopie in de uitvoermap van het station, het origineel wordt niet aangeraakt."""
    naam = naam or os.path.splitext(os.path.basename(bron))[0]
    pad = os.path.join(config.uitvoer_map(), f"{naam}_{dt.datetime.now():%Y%m%d_%H%M%S}.TXT")
    with open(bron, "rb") as f, open(pad, "wb") as g:
        g.write(f.read())
    return _start(pad, nr, formulier, kopies, False, uitvoeren, mail_aan=mail_aan)


def open_bestand(pad):
    """Opent een bestand (PDF, tekst, CSV) met het standaardprogramma van het systeem (Windows, Mac, Linux).
    De webterminal (WEB/terminal_proces.py) vervangt deze functie: daar gaat het bestand naar de browser."""
    try:
        if sys.platform == "win32":
            os.startfile(pad)  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", pad])
        else:
            subprocess.Popen(["xdg-open", pad])
    except OSError:
        pass


def open_pdf(pdf):
    """Opent de PDF meteen met de standaard pdf-lezer."""
    open_bestand(pdf)


def archief_pdf(map_, naam):
    """Pad om een afdruk als PDF te bewaren in de SERVER2012-kopie, bv. ("LEVBON", "039988") wordt
    global_data/LEVBON/PDF/039988.pdf. Bestaat die al (herdruk, kopie), dan _2, _3, ..."""
    naam = re.sub(r"[^A-Za-z0-9_.-]+", "_", str(naam)).strip("_") or "AFDRUK"
    doel = os.path.join(config.J_MAP, map_, "PDF")
    os.makedirs(doel, exist_ok=True)
    pad, i = os.path.join(doel, f"{naam}.pdf"), 1
    while os.path.exists(pad):
        i += 1
        pad = os.path.join(doel, f"{naam}_{i}.pdf")
    return pad


def _pdf_pad(pad, archief=None):
    """Waar de PDF van tekstbestand `pad` komt. Waar het programma de afdruk bewaart in SERVER2012 (archief, bv.
    LEVBON/PDF/039988.pdf) enkel daar; alle andere in BASIC2C\\PDF\\<naam>_<tijd>.pdf (Alain, 11-12-2026)."""
    if archief:
        try:
            return archief_pdf(*archief)
        except OSError:
            pass
    os.makedirs(PDF_MAP, exist_ok=True)
    pdf = os.path.join(PDF_MAP, os.path.splitext(os.path.basename(pad))[0] + ".pdf")
    if os.path.exists(pdf):  # gedeelde PDF-map: twee stations in dezelfde seconde
        pdf = pdf[:-4] + f"_{config.STATION}.pdf"
    return pdf


def pdf_opdracht(args, pdf):
    """De WANGprint-argumenten `args` (bestand, /k=, /f=, ...) naar een PDF met WANGprint 3 (wangprint.py)."""
    py = sys.executable.replace("pythonw.exe", "python.exe")
    return [py, wangprint_py()] + [c for c in args if c != "?"] + [f"/pdf={pdf}"]


def maak_pdf(cmd, pdf):
    r = subprocess.run(cmd, cwd=os.path.dirname(cmd[1]), timeout=120, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    if not os.path.exists(pdf):
        # zonder PDF zag de gebruiker niets: de fout van WANGprint bewaren en melden
        _log_fout(cmd, r)
        raise OSError(f"WANGPRINT MAAKTE GEEN PDF (code {r.returncode}, zie fouten.log)")


def _start(pad, nr, formulier, kopies, breed, uitvoeren, archief=None, mail_aan=""):
    if nr == EMAIL:
        kopies = 1  # de kopie voor onszelf hoort niet bij de mail
    cmd = opdracht(pad, nr, formulier, kopies, breed=breed)
    args = cmd[len(wangprint_prefix()):]
    if nr in (PREVIEW, EMAIL) or alles_pdf():
        # Printer 6 = WINDOWS (Preview), en elke printer in de teststand ("pdf_test": true): niet afdrukken, maar
        # met WANGprint 3 dezelfde commandline (formulier, kopies, /LC) uitvoeren met /pdf=. Daarna getoond.
        pdf = _pdf_pad(pad, archief)
        cmd = pdf_opdracht(args, pdf)
        if uitvoeren:
            maak_pdf(cmd, pdf)
            if nr == EMAIL:
                from . import pdfmail
                # de PDF kan een archiefnaam hebben (039988.pdf): het onderwerp komt van het rapport (BON39988)
                oms = pdfmail.omschrijving(os.path.splitext(os.path.basename(pad))[0])
                pdfmail.mail_pdf(TERMINAL, pdf, mail_aan, oms)
            elif WEB or config.station().get("pdf_openen", True):
                open_pdf(pdf)
        return pdf, cmd
    if not uitvoeren:
        return pad, cmd
    if archief:  # ook een echte afdruk van een bon, bestelbrief, ... blijft als PDF bewaard in SERVER2012
        try:
            pdf = _pdf_pad(pad, archief)
            maak_pdf(pdf_opdracht(args, pdf), pdf)
        except (OSError, subprocess.SubprocessError):
            pass  # staat in fouten.log; de afdruk zelf gaat door
    if WEB:  # de pc met de browser drukt af
        DRUK_LOKAAL(pad, args)
    elif len(wangprint_prefix()) == 1:  # WANGprint.exe, zoals global5: starten en verder werken
        subprocess.Popen(cmd, cwd=os.path.dirname(pad))
    else:  # WANGprint 3 (Python): wachten, een fout (printer weg, ...) melden
        cmd[0] = cmd[0].replace("pythonw.exe", "python.exe")
        try:
            r = subprocess.run(cmd, cwd=os.path.dirname(wangprint_py()), timeout=600, capture_output=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired as e:
            raise OSError("WANGPRINT ANTWOORDT NIET") from e
        if r.returncode:
            _log_fout(cmd, r)
            raise OSError(f"WANGPRINT FOUT {r.returncode}, zie fouten.log")
    return pad, cmd


def _log_fout(cmd, r):
    with open(os.path.join(config.uitvoer_map(), "fouten.log"), "a", encoding="utf-8") as f:
        f.write(f"--- {dt.datetime.now():%Y-%m-%d %H:%M:%S} WANGprint (afsluitcode {r.returncode})\n"
                f"{' '.join(cmd)}\n{r.stdout.decode(errors='replace')}{r.stderr.decode(errors='replace')}\n")
