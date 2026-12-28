"""
pdfmail.py - een afdruk als PDF mailen (uitvoerkeuze 6=MAIL en printer 4 = E-MAIL, Alain 28-12-2026).

Het scherm vraagt het mailadres, het onderwerp en de tekst (met een voorstel) en toont alles nog eens voor het
vertrekt. Versturen gaat via mail.verstuur: op een Windows-pc met het standaard mailprogramma (dat zijn eigen
venster toont, daar kan nog alles gewijzigd worden), in de webversie met Office 365.
Teststand ("mail_test", standaard aan): de mail gaat niet naar het ingevulde adres maar naar het eigen adres.
"""
import os
import re

from . import config, mail
from .gemeen import druk_return

TEKSTLIJNEN = 8
STOP = ("ESC", "F1")
# begin van de bestandsnaam -> naam in het onderwerp en de tekst
SOORTEN = [("UFC", "Factuur"), ("BONCOPY", "Kopie leveringsbon"), ("BONLIJNEN", "Bonlijnen"), ("BONS", "Bons"),
           ("BON", "Leveringsbon"), ("OFFCOPY", "Offerte"), ("OFF", "Offerte"), ("BESTEL", "Bestelbon"),
           ("KLFACT", "Facturen klant"), ("LEVFACT", "Facturen leverancier"), ("FACTLIJNEN", "Factuurlijnen"),
           ("FACTUREN", "Facturen klant")]


def omschrijving(naam):
    """Leesbare naam van een afdruk: BON39988 -> 'Leveringsbon 39988', UFC23807 -> 'Factuur 23807'."""
    naam = re.sub(r"_\d{8}_\d{6}(_.*)?$", "", naam)
    for begin, woord in SOORTEN:
        m = re.fullmatch(begin + r"(\d*)", naam, re.I)
        if m:
            return f"{woord} {m.group(1)}".strip()
    return naam.replace("_", " ").capitalize()


def eigen_adres(t):
    """Waar de mail in de teststand werkelijk heen gaat; "" als de teststand uit staat."""
    st = config.station()
    if not st.get("mail_test", True):
        return ""
    if mail.via_o365():
        from . import o365
        return o365.eigen_adres(t)  # koppelt de eerste keer (apparaatcode)
    if st.get("mail_eigen_adres"):
        return st["mail_eigen_adres"]
    while True:
        t.at(22, 0, 80)
        a = t.invoer("EIGEN E-MAILADRES VAN DEZE PC (TEST): ", 40).strip()
        if a in ("", "0") + STOP:
            raise mail.MailFout("GEEN EIGEN E-MAILADRES")
        if geldig(a):
            break
    sb = config.station_bestand()
    sb["mail_eigen_adres"] = a
    config.bewaar_station(sb)
    t.at(22, 0, 80)
    return a


def geldig(adres):
    return re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[^@\s,;]+", adres) is not None


def _vraag_adres(t, voorstel):
    while True:
        t.at(4, 0, 80)
        a = t.invoer("NAAR E-MAILADRES : ", 60, voorstel).strip()
        if a in ("", "0") + STOP:
            return None
        if geldig(a):
            t.at(22, 0, 80)
            return a
        t.at(22, 0, 80).p("GEEN GELDIG E-MAILADRES (0 = NIET MAILEN)")
        voorstel = a


def _vraag_onderwerp(t, voorstel):
    t.at(6, 0, 80)
    v = t.invoer("ONDERWERP        : ", 60, voorstel).strip()
    return None if v in STOP else v or voorstel


def _vraag_tekst(t, lijnen):
    """Lijn per lijn; RETURN houdt een lijn zoals ze is, een spatie maakt ze leeg (DEL wist ze eerst)."""
    lijnen = (lijnen + [""] * TEKSTLIJNEN)[:TEKSTLIJNEN]
    t.at(8, 0, 80).p("TEKST (RETURN = LIJN BEHOUDEN, DEL = LIJN WISSEN, F1 = KLAAR) :")
    for i, ln in enumerate(lijnen):
        t.at(9 + i, 2, 78).p(ln)
    for i, ln in enumerate(lijnen):
        t.at(9 + i, 2, 78)
        v = t.invoer(None, 76, ln)
        if v in STOP:
            t.at(9 + i, 2, 78).p(ln)
            break
        lijnen[i] = v.rstrip()
    while lijnen and not lijnen[-1]:
        lijnen.pop()
    return lijnen


def mail_pdf(t, pdf, adres="", onderwerp=None):
    """Vraagt adres, onderwerp en tekst en mailt de PDF. True = verstuurd (of klaargezet in het mailprogramma)."""
    oms = onderwerp or omschrijving(os.path.splitext(os.path.basename(pdf))[0])
    lijnen = ["Beste,", "", f"In bijlage vindt u: {oms}.", "", "Met vriendelijke groeten."]
    scherm = t.bewaar_scherm()
    try:
        t.cls()
        t.at(0, 5).p("PDF MAILEN")
        if config.station().get("mail_test", True):
            t.at(0, 45).p("** TESTSTAND **")
        t.at(2, 0).p("BIJLAGE          : ", os.path.basename(pdf)[:45], f"  {os.path.getsize(pdf) // 1024 + 1} KB")
        aan = _vraag_adres(t, (adres or "").strip())
        if aan is None:
            return _niet(t)
        onderw = _vraag_onderwerp(t, oms)
        if onderw is None:
            return _niet(t)
        lijnen = _vraag_tekst(t, lijnen)
        while True:
            t.at(20, 0, 80)
            k = t.getal("1=VERSTUREN 2=ADRES 3=ONDERWERP 4=TEKST WIJZIGEN 0=NIET MAILEN : ", 2, "1", leeg=1)
            if k == 1:
                break
            if k == 2:
                aan = _vraag_adres(t, aan) or aan
            elif k == 3:
                onderw = _vraag_onderwerp(t, onderw) or onderw
            elif k == 4:
                lijnen = _vraag_tekst(t, lijnen)
            elif k in (0, "ESC"):
                return _niet(t)
        try:
            test = eigen_adres(t)
            tekst = "\r\n".join(lijnen) + "\r\n"
            if test:
                t.at(18, 0, 80).p("TESTSTAND: gaat NIET naar ", aan[:50])
                t.at(19, 0, 80).p("           maar naar ", test[:55])
                onderw = "TEST - " + onderw
                tekst = f"(Testmail uit BASIC2C, bedoeld voor {aan})\r\n\r\n" + tekst
            # het mailprogramma van de pc toont zelf nog een venster; Office 365 heeft geen venster (al bevestigd)
            ok = mail.verstuur(test or aan, onderw, tekst, [pdf], tonen=not mail.via_o365(), t=t)
        except Exception as e:  # noqa: BLE001  (mail.MailFout, o365.Fout)
            t.at(21, 0, 80).p(("FOUT BIJ VERSTUREN: " + str(e))[:79])
            return _niet(t)
        if ok is False:
            return _niet(t)
        druk_return(t, f"VERSTUURD NAAR {(test or aan)[:45]}" if mail.via_o365()
                    else "MAIL DOORGEGEVEN AAN HET MAILPROGRAMMA", 22, 0)
        return True
    finally:
        t.herstel_scherm(scherm)


def _niet(t):
    druk_return(t, "NIET GEMAILD, DE PDF IS WEL BEWAARD", 22, 0)
    return False


def klant_adres(nr):
    """E-mailadres van klant nr (D29, zoals 'OPHALEN EXTRA INFO KLANT'), "" als er geen is."""
    from .taken import zoekkl5
    try:
        k = zoekkl5._klant(int(nr))
        return _alleen_adres(k["EM0"]) if k else ""
    except Exception:  # noqa: BLE001  (geen kopie van de platter, ...): dan zelf intikken
        return ""


def lev_adres(nr):
    """Eerste e-mailadres van leverancier nr op D29 (boekhouding, verkoop, service): verkoop eerst."""
    from .relaties import lev_extra
    try:
        em = lev_extra(int(nr))["EM0"]
    except Exception:  # noqa: BLE001
        return ""
    return next((a for a in map(_alleen_adres, (em[1], em[0], em[2])) if a), "")


def factuur_adres(factnr):
    """E-mailadres van de klant van uitgaande factuur factnr."""
    from .relaties import ufact
    try:
        f = ufact(int(factnr))
        return klant_adres(f[0][5]) if f else ""
    except Exception:  # noqa: BLE001
        return ""


def _alleen_adres(x):
    x = (x or "").replace("\xa0", "_").strip()
    return x if geldig(x) else ""
