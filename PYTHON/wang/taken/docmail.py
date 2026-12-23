"""
MN 4 - BONS EN FACTUREN MAILEN (DOCMAIL). Nieuw in Python, bestaat niet in global5 (Alain 23-12-2026: om het
mailen vanuit de webversie te testen en om los een dubbel te mailen).

Een factuur of een leveringsbon opzoeken in de SERVER2012-kopie en mailen naar een op te geven adres:
  factuur      UITGFACT\\PDF\\UFCnnnnn.pdf (+ UITGFACT\\XML\\UFCnnnnn.XML als die bestaat)
  leveringsbon LEVBON\\PDF\\nnnnnn.pdf (de laatste afdruk: nnnnnn_2.pdf, _3, ... als die er zijn)
Er wordt niets gewijzigd (geen wachtrij, geen PEPPOL). Mailen gaat via mail.verstuur: in de webversie met het
eigen Office 365-account van de gebruiker, op een Windows-pc via het standaard mailprogramma.
Teststand ("mail_test", standaard aan): de mail gaat niet naar het opgegeven adres maar naar het eigen adres
(Office 365: het adres van het account; pc: "mail_eigen_adres" van het station). Het scherm toont waarheen.
"""
import os
import re

from .. import config, mail
from ..gemeen import druk_return

SOORTEN = {1: "FACTUUR", 2: "LEVERINGSBON"}


def bestanden(soort, nr):
    """De bijlagen voor factuur (soort 1) of leveringsbon (soort 2) nr; [] als er geen PDF is."""
    if soort == 1:
        pdf = config.server_pad("UITGFACT", "PDF", f"UFC{nr:05d}.pdf")
        xml = config.server_pad("UITGFACT", "XML", f"UFC{nr:05d}.XML")
        if not os.path.exists(pdf):
            return []
        return [pdf] + ([xml] if os.path.exists(xml) else [])
    map_ = config.server_pad("LEVBON", "PDF")
    try:
        namen = os.listdir(map_)
    except OSError:
        return []
    patroon = re.compile(rf"{nr:06d}(?:_(\d+))?\.pdf$", re.I)
    gevonden = [(int(m.group(1) or 1), n) for n in namen if (m := patroon.match(n))]
    return [os.path.join(map_, max(gevonden)[1])] if gevonden else []


class DocMail:
    def __init__(self, t):
        self.t = t

    def test_adres(self):
        """Waar de mail in de teststand werkelijk heen gaat ("" = niet in teststand)."""
        st = config.station()
        if not st.get("mail_test", True):
            return ""
        if mail.via_o365():
            from .. import o365
            return o365.eigen_adres(self.t)  # koppelt de eerste keer (apparaatcode)
        if not st.get("mail_eigen_adres"):
            t = self.t
            while True:
                t.at(22, 0, 80)
                a = t.invoer("EIGEN E-MAILADRES VAN DEZE PC (TEST): ", 50).strip()
                if "@" in a:
                    break
            sb = config.station_bestand()
            sb["mail_eigen_adres"] = a
            config.bewaar_station(sb)
            t.at(22, 0, 80)
            return a
        return st["mail_eigen_adres"]

    def run(self):
        t = self.t
        while True:
            t.cls()
            t.at(0, 5).p("BONS EN FACTUREN MAILEN (DUBBEL)")
            if config.station().get("mail_test", True):
                t.at(0, 45).p("** TESTSTAND **")
            t.at(2, 0, 80)
            soort = t.getal("1=FACTUUR / 2=LEVERINGSBON (0=EINDE) : ", 2, leeg=0)
            if not isinstance(soort, (int, float)) or soort <= 0:
                return
            if soort not in SOORTEN:
                continue
            soort = int(soort)
            t.at(4, 0, 80)
            nr = t.getal(("FACTUURNR" if soort == 1 else "BONNR") + " (0=TERUG) : ", 7, leeg=0)
            if not isinstance(nr, (int, float)) or nr <= 0 or nr > 999999:
                continue
            nr = int(nr)
            bij = bestanden(soort, nr)
            if not bij:
                druk_return(t, f"GEEN PDF GEVONDEN VOOR {SOORTEN[soort]} {nr}"
                            + (" (EERST AF FCTPDF)" if soort == 1 else ""), 22, 0)
                continue
            t.at(6, 0).p("BIJLAGEN :")
            for i, b in enumerate(bij):
                t.at(6 + i, 11, 69).p(os.path.basename(b), "  ", f"{os.path.getsize(b) // 1024} KB")
            while True:
                t.at(10, 0, 80)
                aan = t.invoer("NAAR E-MAILADRES (0=TERUG) : ", 60).strip()
                if aan in ("", "0", "ESC") or "@" in aan:
                    break
            if aan in ("", "0", "ESC"):
                continue
            try:
                test = self.test_adres()
            except Exception as e:  # o365.Fout (koppelen mislukt, gestopt, ander account)
                t.at(21, 0, 80).p(("OFFICE 365: " + str(e))[:79])
                druk_return(t, "NIET VERSTUURD", 22, 0)
                continue
            if test:
                t.at(12, 0, 80).p("TESTSTAND: de mail gaat NIET naar ", aan[:40])
                t.at(13, 0, 80).p("           maar naar ", test[:50])
            naam = "Factuur" if soort == 1 else "Leveringsbon"
            onderwerp = f"{naam} {nr}" if soort == 1 else f"{naam} {nr:06d}"
            tekst = (f"Beste,\n\nIn bijlage vindt u {naam.lower()} {nr}.\n\nMet vriendelijke groeten.\n")
            if test:
                onderwerp = "TEST - " + onderwerp
                tekst = f"(Testmail uit BASIC2C, bedoeld voor {aan})\n\n" + tekst
            try:
                ok = mail.verstuur(test or aan, onderwerp, tekst, bij, tonen=True, t=t)
            except mail.MailFout as e:
                t.at(21, 0, 80).p(("FOUT BIJ VERSTUREN: " + str(e))[:79])
                druk_return(t, "NIET VERSTUURD", 22, 0)
                continue
            if ok is False:
                druk_return(t, "NIET VERSTUURD", 22, 0)
            elif mail.via_o365():
                druk_return(t, f"VERSTUURD NAAR {(test or aan)[:45]}", 22, 0)
            else:
                druk_return(t, "MAIL KLAARGEZET IN HET MAILPROGRAMMA", 22, 0)


def start(t, d=None):
    DocMail(t).run()
