"""
BH 38 - AUTOMATISCH VERSTUREN FACTUREN PER EMAIL (FCTMAIL1, D52, "'FCTMAIL1'- D52 -NR 22 - 13/08/13").

Zoals global5: het bestand FACMAIL (D18, FE(1000,2): FE(1,2) = eerste vrije record, FE(i,1) klant,
FE(i,2) factuur; KLIFAK5/FACTBON1 vullen het) wordt van achter naar voor afgewerkt:
  * 1 = EMAILS VERSTUREN: per factuur de klant (D19 + e-mailadres en "enkel per e-mail" uit D29) tonen,
    eventueel vragen, MAIL--ddmmyy-hhmmss.ML in MAIL-OUT\\UITGFACT\\<jaar> schrijven, de PDF
    (UITGFACT\\PDF\\UFCnnnnn.pdf, anders met WANGprint uit UFCnnnnn.TXT) en de XML (UITGFACT\\XML) als
    bijlage meesturen, en bij een XML ook naar PEPPOL; daarna de lijn uit FACMAIL wissen;
  * 2 = VRIJMAKEN FILE (FE(1,1) = 0), 3 = VERBETEREN FILE (records bekijken en aanpassen).
Afwijkingen (voorlopig, zie config.py en ANOMALIEN.md): de mail gaat via het standaard mailprogramma van de
pc (i.p.v. emailFacturen.vbs/Outlook) en zolang "mail_test" aan staat naar het eigen adres van de pc;
PEPPOL loopt via BASIC2C\\PEPPOL\\OUT\\peppol_txt.py en zolang "peppol_test" aan staat altijd met --test.
Alles leest/schrijft in de SERVER2012-kopie (nooit J:). Het bezet zetten van FACMAIL wordt niet nagebootst.
"""
import datetime as dt
import os
import shutil
import subprocess
import sys

from .. import afdruk, config, mail
from ..gemeen import pu, wnum
from ..platters import open_platter, schrijf_dc
from ..relaties import dc
from ..wangbestand import unpack
from .uitreks5 import Druk

FC0_S = "Het origineel exemplaar wordt per post verstuurd."


class _Stop(Exception):
    pass


def _t(b):
    return bytes(b).decode("latin-1") if isinstance(b, (bytes, bytearray)) else str(b or "")


class Fctmail1:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        f2 = d1 // 100 * 10 ** 4 + (2000 if d1 % 100 < 80 else 1900) + d1 % 100
        self.nd = f"{f2 % 10 ** 4:04d}"
        st = config.station()
        self.t0 = int(st.get("terminal", 1))
        self.fe = [float(x) for x in dc("D18", "FACMAIL")[:2000]]
        self.fe += [0.0] * (2000 - len(self.fe))
        try:
            self.em = [_t(x).rstrip() for x in dc("D91", "TERMMAIL")]
        except Exception:
            self.em = []
        try:
            self.t0s = [_t(x).rstrip() for x in dc("D91", "TERMINAL")]
        except Exception:
            self.t0s = []
        self.sw0 = self.sw1 = 0
        self.uitgfact = config.server_pad("UITGFACT")
        self.wp_map = os.path.join(config.uitvoer_map(), "wangprint")

    # FE(i,j), 1-based
    def fe_(self, i, j):
        return self.fe[(i - 1) * 2 + j - 1]

    def zet(self, i, j, v):
        self.fe[(i - 1) * 2 + j - 1] = float(v)

    def bewaar(self):
        """WEGSCHRIJVEN EN VRIJMAKEN 'FACMAIL' (2770)."""
        self.zet(1, 1, 0)
        schrijf_dc("D18", "FACMAIL", self.fe, "FCTMAIL1 FACMAIL")

    def termnaam(self, n):
        return self.t0s[n - 1] if 1 <= n <= len(self.t0s) else ""

    def openen(self, rij=20):
        """OPENEN EN BEZET PLAATSEN 'FACMAIL' (2590). False = S0=1 (niet verder)."""
        t = self.t
        while True:
            self.fe = [float(x) for x in dc("D18", "FACMAIL")[:2000]]
            self.fe += [0.0] * (2000 - len(self.fe))
            f11 = int(self.fe_(1, 1))
            if f11 == 0 or f11 == self.t0:
                return True
            t.at(rij, 1, 79).p("FACMAIL - FILE IS BEZET DR TERM: ", f11)
            if 1 <= f11 <= 19:
                t.p("(", self.termnaam(self.t0), ")")
            t.at(rij + 1, 1, 79).p("DRUK RETURN (0=EINDE): ")
            if t.invoer(None, 4).strip() != "":
                return False

    # ------------------------------------------------------------------ menu (930)
    def run(self):
        t = self.t
        t.cls()
        t.at(0, 5).p("AUTOMATISCH EMAILEN FACTUREN - ALAIN -")
        t.at(2, 30, 49).p("PRINTER : PDF- /A4")
        try:
            while True:
                while True:
                    t.at(20, 0, 239).at(20, 0)
                    z = t.getal("3=VERBETEREN FILE / 2=VRIJMAKEN FILE / 1=EMAILS VERSTUREN (0=EINDE) : ", 3, leeg=1)
                    if isinstance(z, (int, float)):
                        break
                if z <= 0:
                    return
                if z == 1:
                    if not self.versturen():
                        return
                if z == 2:
                    self.vrijmaken()
                else:
                    self.verbeteren()
        except _Stop as e:
            t.at(22, 0, 80).p(("STOP " + str(e)).rstrip()[:60] + " (DRUK RETURN) : ")
            t.invoer(None, 4)

    def vrijmaken(self):
        """Vrijmaken 'FACMAIL' - file (1030)."""
        t = self.t
        self.fe = [float(x) for x in dc("D18", "FACMAIL")[:2000]]
        f11 = int(self.fe_(1, 1))
        if f11 == 0:
            t.p("BESTAND IS NIET BEZET (DRUK RETURN) : ")
            t.invoer(None, 4)
            return
        t.at(20, 0, 79).p("FACMAIL - FILE IS BEZET DR TERM: ", f11)
        if 1 <= f11 <= 19:
            t.p("(", self.termnaam(f11), ")")
        t.at(21, 0, 79).p("VRIJMAKEN=1 (0=EINDE): ")
        if t.invoer(None, 4).strip() == "1":
            self.bewaar()

    # ------------------------------------------------------------------ versturen (1130)
    def vraag(self, rij, kol, tekst, leeg, geldig):
        t = self.t
        while True:
            t.at(rij, kol)
            v = t.getal(tekst, 3, leeg=leeg)
            if isinstance(v, (int, float)) and v in geldig:
                return int(v)

    def versturen(self):
        """True = terug naar de keuze (980), False = einde (3130)."""
        t = self.t
        t.cls()
        t.at(0, 2).p("VERSTUREN EMAILS")
        if not self.fe_(1, 2) > 2:
            t.at(21, 1, 79).p("NIETS te MAILEN (DRUK RETURN) : ")
            t.invoer(None, 4)
            return False
        stap = 1170
        while True:
            if stap == 1170:
                if self.vraag(2, 10, "IS UITGAAND FACTUURBOEK UITGESCHREVEN (JA=1 / EINDE=0): ", 2, (0, 1)) == 0:
                    return False
                stap = 1185
            elif stap == 1185:
                sw4 = self.vraag(4, 10, "ZIJN FACTUREN GECONVERTEERD NAAR XML (JA=1 / EINDE=0): ", 2, (0, 1))
                stap = 1170 if sw4 == 0 else 1220
            elif stap == 1220:
                tel1 = sum(1 for i in range(2, 1001) if self.fe_(i, 1) != 0 and self.fe_(i, 2) != 0)
                t.at(4, 10).p("ER ZIJN ", tel1, " MAILS TE VERSTUREN")
                stap = 1240
            elif stap == 1240:
                self.sw0 = self.vraag(6, 10, "ALLES VERSTUREN=2 / PER FACTUUR=1 / EINDE = 0: ", self.sw0, (0, 1, 2))
                if self.sw0 == 0:
                    return True
                stap = 1260
            elif stap == 1260:
                self.sw1 = self.vraag(8, 10, "ZONDER VERZENDKNOP=2 / MET=1 / EINDE = 0: ", self.sw1, (0, 1, 2))
                stap = 1240 if self.sw1 == 0 else 1282
            elif stap == 1282:
                sw5 = self.vraag(10, 10, "PEPPOL: NIET=3 / KLANT=2 / TEST=1 / EINDE = 0: ", 0, (0, 1, 2, 3))
                stap = 1260 if sw5 == 0 else 1285
            elif stap == 1285:
                sw6 = self.vraag(12, 10, "PDF MEESTUREN: NIET=2 / WEL=1 / EINDE = 0: ", 0, (0, 1, 2))
                if sw6 == 0:
                    stap = 1282
                    continue
                break
        self.ds = "1" if self.sw1 == 1 else "2"
        self.pp0 = 0 if sw5 == 3 else sw5
        self.pp1 = "--test" if self.pp0 == 1 else " "
        self.pp2 = "--pdf" if sw6 == 1 else " "
        if not self.openen():
            return False
        if config.station().get("mail_test", True) and not config.station().get("mail_eigen_adres") and not mail.via_o365():
            self.eigen_adres()
        self.mailen()
        return False

    def eigen_adres(self):
        """Voorlopig: het eigen e-mailadres van deze pc (testadres) 1 keer vragen en bewaren."""
        t = self.t
        while True:
            t.at(22, 0, 80)
            a = t.invoer("EIGEN E-MAILADRES VAN DEZE PC (TEST): ", 50).strip()
            if "@" in a:
                break
        st = config.station_bestand()  # alleen het eigen stationsbestand (niet de terminaltabel)
        st["mail_eigen_adres"] = a
        config.bewaar_station(st)
        t.at(22, 0, 80)

    def mailen(self):
        """Vanaf nu emailen (1370-2130)."""
        t = self.t
        emnr = tel0 = 0
        tm3 = 0
        tm1 = self.minuut()
        i = int(self.fe_(1, 2)) - 1
        while i >= 2:
            k = int(self.fe_(i, 1))
            f = int(self.fe_(i, 2))
            if k == 0 and f == 0:
                i -= 1
                continue
            if 0 < k <= 19999:
                dev, dev2, s0 = "D19", "D29", 10000
            elif k == 0:
                raise _Stop("VERKEERD KLANTNR")
            elif f != 0:
                dev, dev2, s0 = "D14", "D49", -10000
            else:
                raise _Stop("Fout in fact nr")
            try:
                w, _ = open_platter(dev).waarden(k + s0)
                K = float(w[0])
                n = [None] + [_t(x) for x in w[1:7]]
                n[3] = n[3][:29]
                x, _ = open_platter(dev2).waarden(k + s0)
                em0 = _t(x[10])
                s01 = [None] + unpack(bytes(x[11]), 9, True)
            except (ValueError, IndexError, FileNotFoundError, OSError, TypeError) as e:
                raise _Stop(f"KLANT {k} NIET TE LEZEN") from e
            fc0 = int(s01[2] // 10 ** 8)
            w, _ = open_platter("D23").waarden(f // 4 + 10000)
            b = bytes(w[f % 4])
            fu1 = [None] + unpack(b[:30], 6)[:10]
            f01 = int(fu1[1])
            if f01 != f:
                raise _Stop("FOUT LINK - VERKEERDE FACT")
            # Display klantgeg (1590)
            t.cls()
            t.at(0, 2).p("KLANTNR : ").p(" " * 4).p(K)
            t.at(2, 2).p("NAAM        : ", n[1].rstrip())
            t.at(3, 2).p("STRAAT      : ", n[2].rstrip())
            t.at(4, 2).p("GEMEENTE    : ", n[3].rstrip())
            t.at(6, 2).p("EMAIL ADRES : ", em0.rstrip())
            t.at(10, 2).p("FACTUURNR    : ", f)
            t.at(11, 2).p("FACTUURDATUM : ", pu("##,##,##", fu1[2]))
            while em0.strip() in ("", "."):
                t.at(13, 2)
                em0 = t.invoer("GEEF EMAIL ADRES: ", 39, em0.rstrip()).ljust(39)
                t.at(13, 0, 80)
            verwijder = False
            if self.sw0 != 2:
                t.at(13, 2)
                if t.invoer("EMAIL VERSTUREN (1=JA/0=NEE) : ", 4).strip() != "1":
                    t.at(14, 2)
                    if t.invoer("EMAIL FACTUUR VERWIJDEREN (1=JA/0=NEE) : ", 4).strip() != "1":
                        i -= 1
                        continue
                    verwijder = True
            if not verwijder:
                # Controle op aantal mails in 5 min (1790)
                tm2 = self.minuut()
                if tm1 - tm2 <= 5:
                    emnr += 1
                    while emnr >= 150:
                        t.at(20, 10)
                        if t.invoer("MEER DAN 150 MAILS IN 5 MIN. - 5 MIN. WACHTEN !! (1=VERDER): ", 4, "0") != "1":
                            continue
                        tm3 = self.minuut()
                        if tm3 - tm2 > 5:
                            tm1, emnr = tm3, 1
                else:
                    tm1 = tm2 if tm3 == 0 else tm3
                    emnr = 1
                if not self.mail(f01, em0, fc0):
                    break
            # 1950
            self.zet(i, 1, 0)
            self.zet(i, 2, 0)
            self.zet(1, 2, self.fe_(1, 2) - 1)
            tel0 += 1
            if tel0 >= 10:
                t.at(20, 10).p("DRUK RETURN VOOR VOLGENDE SERIE :")
                t.invoer(None, 4)
                tel0 = 0
            i -= 1
        tel1 = sum(1 for j in range(2, 1001) if self.fe_(j, 1) != 0 and self.fe_(j, 2) != 0)
        if tel1 == 0:
            self.zet(1, 2, 2)
        self.bewaar()

    @staticmethod
    def minuut():
        n = dt.datetime.now()
        return n.hour * 60 + n.minute

    # ------------------------------------------------------------------ mail (5650 + 6130)
    def mail(self, f01, em0, fc0):
        """AANMAKEN DOS-BESTAND - MAIL & BIJLAGE + AFSLUITEN, PDF, MAIL, PEPPOL. False = ER=1."""
        t = self.t
        nu = dt.datetime.now()
        dmj = f"{self.d1:06d}"
        n006 = em0.replace("\xa0", "_").rstrip()
        mapje = os.path.join(config.J_MAP, "MAIL-OUT", "UITGFACT", self.nd)
        os.makedirs(mapje, exist_ok=True)
        o = Druk()
        o.p("TO     :", n006)
        o.p("FROM   :", self.em[self.t0 - 1] if 1 <= self.t0 <= len(self.em) else "")
        o.p("CC     :")
        o.p("BCC    :")
        o.p("SUBJECT: COPY FACTUUR: ", wnum(f01), " ", dmj)
        o.p("PRIOR  : high")
        o.p("BESTAND:c:\\wangprint\\info.pdf")
        o.p("MESSAGE: ")
        o.hx("\n\n")
        o.p("Geachte Heer, Mevrouw,")
        o.hx("\n\n")
        o.p("Hierbij sturen wij u in bijlage onze e-factuur/creditnota.")
        o.hx("\n\n")
        if fc0 != 3:
            o.p(FC0_S + "\n\n")
        o.p("m.v.g")
        o.hx("\n\n")
        o.p("De boekhouding.")
        o.hx("\n\n")
        o.p("Zie hierbij de link naar onze Algemene Verkoopsvoorwaarden:")
        o.hx("\n")
        o.p("https://www.dhollander.be/algemene-verkoopsvoorwaarden")
        o.bewaar(os.path.join(mapje, f"MAIL--{dmj}-{nu:%H%M%S}.ML"))
        m0 = f"{f01:05d}-{dmj}"
        nr5 = f"{f01:05d}"
        os.makedirs(self.wp_map, exist_ok=True)
        fn = os.path.join(self.wp_map, f"F{nr5}.pdf")
        xml_doel = os.path.join(self.wp_map, f"F{nr5}.xml")
        # NAKIJKEN OF PDF / XML FACTUUR BESTAAT (6960/7050)
        er0 = 0
        try:
            shutil.copyfile(os.path.join(self.uitgfact, "PDF", f"UFC{nr5}.pdf"), fn)
        except OSError:
            er0 = 1
        xml = 0
        try:
            shutil.copyfile(os.path.join(self.uitgfact, "XML", f"UFC{nr5}.XML"), xml_doel)
            xml = 1
        except OSError:
            pass
        if er0:
            # PDF bestand aanmaken (6400): WANGprint UFCnnnnn.TXT /f=25 (enkel per e-mail: /f=5)
            bron = os.path.join(self.uitgfact, f"UFC{nr5}.TXT")
            try:
                if os.path.exists(fn):
                    os.remove(fn)
                py = sys.executable.replace("pythonw.exe", "python.exe")
                wp = afdruk.wangprint_py()
                subprocess.run([py, wp, bron, "/k=1", f"/f={5 if fc0 == 3 else 25}", f"/pdf={fn}"],
                               cwd=os.path.dirname(wp), timeout=120, check=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                if not os.path.exists(fn):
                    raise OSError(fn)
            except (OSError, subprocess.SubprocessError):
                t.at(20, 0, 79).p("Fout bij aanmaken Fxxxxx.pdf file - email wordt niet verzonden(DRUK RETURN): ")
                t.invoer(None, 4)
                return False
        # VBS script om mail te sturen (6660) -> standaard mailprogramma
        st = config.station()
        aan = st.get("mail_eigen_adres", "") if st.get("mail_test", True) else n006
        extra = " " if fc0 == 3 else FC0_S
        tekst = ("\r\nGeachte Heer, Mevrouw,\r\n\r\nHierbij sturen wij u in bijlage onze e-factuur/creditnota.\r\n\r\n"
                 + extra + "\r\n\r\nm.v.g.\r\n\r\nDe boekhouding.\r\n\r\n\r\n"
                 "Zie hierbij de link naar onze Algemene Verkoopsvoorwaarden:\r\n\r\n"
                 "https://dhollander.be/algemene-verkoopsvoorwaarden")
        try:
            mail.verstuur(aan, "e-factuur/creditnota:" + m0, tekst, [fn, xml_doel if xml else None],
                          tonen=self.ds == "1", t=self.t)
        except mail.MailFout as e:
            t.at(19, 0, 79).p(f"MAIL: {e}"[:79])
            t.at(20, 0, 79).p("Fout bij versturen e-mail (DRUK RETURN): ")
            t.invoer(None, 4)
            return False
        # Versturen naar PEPPOL (6740)
        if self.pp0 == 0 or xml == 0:
            return True
        ok, reden = self.peppol(nr5)
        if not ok:
            t.at(19, 0, 79).p(("PEPPOL: " + reden)[:79])
            t.at(20, 0, 79).p("Fout bij versturen naar PEPPOL (DRUK RETURN): ")
            t.invoer(None, 4)
            return False
        return True

    def peppol(self, nr5):
        """c:\\wangprint\\peppol nnnnn PP1$ PP2$ -> PEPPOL\\OUT\\peppol_txt.py (voorlopig altijd --test)."""
        script = os.path.join(config.BRON_MAP, "PEPPOL", "OUT", "peppol_txt.py")
        args = [nr5]
        if self.pp1.strip() or config.station().get("peppol_test", True):
            args.append("--test")
        if self.pp2.strip():
            args.append("--pdf")
        env = dict(os.environ, PEPPOL=f'["{self.uitgfact}", "PDF", "XML"]')
        py = sys.executable.replace("pythonw.exe", "python.exe")
        try:
            r = subprocess.run([py, script] + args, cwd=os.path.dirname(script), env=env, timeout=300,
                               capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, subprocess.SubprocessError) as e:
            return False, str(e) or "PROGRAMMA NIET GESTART"
        try:
            with open(os.path.join(self.wp_map, f"peppol_{nr5}.log"), "wb") as f:
                f.write(r.stdout + r.stderr)
        except OSError:
            pass
        if r.returncode == 0:
            return True, ""
        # reden: de laatste foutregel (ERROR / mislukt / Python-fout), zie ook peppol_nnnnn.log
        regels = [x.strip() for x in (r.stdout + r.stderr).decode("utf-8", "replace").splitlines() if x.strip()]
        fouten = ([x for x in regels if "ERROR" in x or "Error" in x] or [x for x in regels if "mislukt" in x]
                  or regels or ["ONBEKENDE FOUT"])
        return False, fouten[-1]

    # ------------------------------------------------------------------ verbeteren (2150)
    def verbeteren(self):
        t = self.t
        if not self.openen():
            return
        t.cls()
        t.p("Overzicht FACMAIL bestand")
        stap = 2230
        while True:
            if stap == 2230:
                t.at(2, 0, 40).p("Terminal nr    - FE(1,1):", self.fe_(1, 1))
                y0 = t.getal(None, 6, leeg=self.fe_(1, 1))
                if not isinstance(y0, (int, float)):
                    continue
                if y0 < 0:
                    break
                if y0 != self.t0:
                    continue
                self.zet(1, 1, y0)
                stap = 2250
            elif stap == 2250:
                t.at(2, 40, 40).p("1' vrij record - FE(1,2):", self.fe_(1, 2))
                y0 = t.getal(None, 6, leeg=self.fe_(1, 2))
                if not isinstance(y0, (int, float)):
                    continue
                if y0 < 0:
                    stap = 2230
                    continue
                if y0 < 2 or y0 > 999:
                    continue
                self.zet(1, 2, y0)
                self.records()
                break
        self.bewaar()

    def records(self):
        """Display mail records (2320-2460)."""
        t = self.t
        bl0 = 1
        t.at(4, 0, 79)
        for j in range(1, 4):
            t.at(4, (j - 1) * 25).p("REC NR").at(4, (j - 1) * 25 + 8).p("KLANTNR").at(4, (j - 1) * 25 + 16).p(
                "FACT NR !")

        def blok():
            st0 = st1 = 0
            t.at(6, 0, 18 * 80)
            for j in range(1, 4):
                for i in range(2, 16):
                    rc0 = (bl0 - 1) * 42 + (j - 1) * 14 + i
                    if j == 1 and i == 2:
                        st0 = rc0
                    if rc0 <= 999:
                        lijn(4 + i, j, rc0)
                        st1 = rc0
            return st0, st1

        def lijn(r, j, rc0):
            k = (j - 1) * 25
            t.at(r, k + 1).p(rc0).at(r, k + 8).p(self.fe_(rc0, 1)).at(r, k + 16).p(self.fe_(rc0, 2)).at(r, k + 24).p(
                "!")

        st0, st1 = blok()
        while True:
            t.at(20, 0, 80)
            y = t.getal("GEEF REC NR (VOLGENDE=RETURN / EINDE<=0): ", 6, leeg=1)
            if not isinstance(y, (int, float)):
                continue
            if y <= 0:
                return False
            if y == 1:
                bl0 += 1
                st0, st1 = blok()
                continue
            if y < st0 or y > st1:
                continue
            i = int(y)
            t.at(21, 0, 79).p("MAIL RECORD :", i)
            while True:
                t.at(21, 20, 59).p("Klnr.(0=EINDE / <0=LN WISSEN)-FE(x,1):", self.fe_(i, 1))
                y0 = t.getal(None, 6, leeg=self.fe_(i, 1))
                if not isinstance(y0, (int, float)):
                    continue
                if y0 == 0 and self.fe_(i, 2) != 0:
                    return False
                if y0 <= 0:
                    self.zet(i, 1, 0)
                    self.zet(i, 2, 0)
                    break
                if y0 < 1 or y0 > 19999:
                    continue
                self.zet(i, 1, y0)
                terug = False
                while True:
                    t.at(22, 20, 59).p("Factuurnr.(<=0 Terug) - FE(x,2):", self.fe_(i, 2))
                    y0 = t.getal(None, 6, leeg=self.fe_(i, 2))
                    if not isinstance(y0, (int, float)):
                        continue
                    if y0 <= 0:
                        terug = True
                        break
                    if y0 < 1 or y0 > 99999:
                        continue
                    self.zet(i, 2, y0)
                    break
                if not terug:
                    break
            # 2450: de lijn opnieuw tonen
            ln = (i - 1) % 14
            if ln == 0:
                ln = 14
            kn = ((i - 2) // 14) % 3 + 1
            t.at(ln + 5, (kn - 1) * 25 + 1, 25)
            lijn(ln + 5, kn, i)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Fctmail1(t, d1).run()
