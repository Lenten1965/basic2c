r"""
AF 22 - REKENINGUITTREKSELS EMAILEN (AANMAIL, D52, "AUTOMATISCH VERSTUREN REKENINGUITTREKSEL PER EMAIL Y2K -
ALAIN - 'AANMAIL'- D52 -NR 22 - 13/08/13").

Zoals FCTMAIL1, maar met het bestand AANMAIL (D18, FE(1000,2): FE(1,2) = eerste vrije record, FE(i,1) klant,
FE(i,2) datum aanmaning ddmmjj; AANPDF vult het):
  1 = EMAILS VERSTUREN: per lijn (van achter naar voor) de klant (D19/D29, of D14/D49 boven 19999) tonen,
      MAIL--ddmmjj-hhmmss.ML in MAIL-OUT\AANMANING\<jaar> schrijven en KLANT\<jaar>\Annnnn-ddmmjj.pdf mailen
      (het .txt-bestand moet bestaan); daarna de lijn uit AANMAIL wissen;
  2 = VRIJMAKEN FILE, 3 = VERBETEREN FILE (klantnr en aanmaningsdatum per record).
Afwijkingen zoals bij FCTMAIL1: mail via het standaard mailprogramma, zolang "mail_test" aan staat naar het
eigen adres van de pc; alles in de SERVER2012-kopie. Bestaat de PDF niet, dan geen mail (global5 zou WANGprint
oproepen met de naam van de PDF zelf).
"""
import datetime as dt
import os

from .. import config, mail
from ..gemeen import pu, wnum
from ..platters import open_platter, schrijf_dc
from ..relaties import dc
from ..wangbestand import unpack
from .fctmail1 import FC0_S, Fctmail1, _Stop, _t
from .uitreks5 import Druk


def _datum_ok(d09):
    """CONTROLE OP DATUM (6440)."""
    j, d, m = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m <= 12:
        return False
    m01 = [0, 31, 29 if j % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return 0 < d <= m01[m]


class Aanmail(Fctmail1):
    BESTAND = "AANMAIL"

    def __init__(self, t, d1):
        super().__init__(t, d1)
        self.fe = [float(x) for x in dc("D18", self.BESTAND)[:2000]]
        self.fe += [0.0] * (2000 - len(self.fe))

    def bewaar(self):
        self.zet(1, 1, 0)
        schrijf_dc("D18", self.BESTAND, self.fe, "AANMAIL AANMAIL")

    def openen(self, rij=20):
        t = self.t
        while True:
            self.fe = [float(x) for x in dc("D18", self.BESTAND)[:2000]]
            self.fe += [0.0] * (2000 - len(self.fe))
            f11 = int(self.fe_(1, 1))
            if f11 == 0 or f11 == self.t0:
                return True
            t.at(rij, 1, 79).p("AANMAIL - FILE IS BEZET DR TERM: ", f11)
            if 1 <= f11 <= 19:
                t.p("(", self.termnaam(self.t0), ")")
            t.at(rij + 1, 1, 79).p("DRUK RETURN (0=EINDE): ")
            if t.invoer(None, 4).strip() != "":
                return False

    def run(self):
        t = self.t
        t.cls()
        t.at(0, 5).p("AUTOMATISCH EMAILEN REKENINGUITTREKSELS ALAIN -")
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
                elif z == 2:
                    self.vrijmaken()
                else:
                    self.verbeteren()
        except _Stop as e:
            t.at(22, 0, 80).p(("STOP " + str(e)).rstrip()[:60] + " (DRUK RETURN) : ")
            t.invoer(None, 4)

    def vrijmaken(self):
        t = self.t
        self.fe = [float(x) for x in dc("D18", self.BESTAND)[:2000]]
        f11 = int(self.fe_(1, 1))
        if f11 == 0:
            t.p("BESTAND IS NIET BEZET (DRUK RETURN) : ")
            t.invoer(None, 4)
            return
        t.at(20, 0, 79).p("AANMAIL - FILE IS BEZET DR TERM: ", f11)
        if 1 <= f11 <= 19:
            t.p("(", self.termnaam(f11), ")")
        t.at(21, 0, 79).p("VRIJMAKEN=1 (0=EINDE): ")
        if t.invoer(None, 4).strip() == "1":
            self.bewaar()

    def versturen(self):
        """1130-1310. True = terug naar de keuze, False = einde."""
        t = self.t
        t.cls()
        t.at(0, 2).p("VERSTUREN EMAILS")
        if not self.fe_(1, 2) > 2:
            t.at(21, 1, 79).p("NIETS te MAILEN (DRUK RETURN) : ")
            t.invoer(None, 4)
            return False
        if self.vraag(2, 10, "ZIJN PDF AANMANINGEN AANGEMAAKT (JA=1 / EINDE=0): ", 2, (0, 1)) == 0:
            return False
        tel1 = sum(1 for i in range(2, 1001) if self.fe_(i, 1) != 0 and self.fe_(i, 2) != 0)
        t.at(4, 10).p("ER ZIJN ", wnum(tel1), " MAILS TE VERSTUREN")
        while True:
            self.sw0 = self.vraag(6, 10, "ALLES VERSTUREN=2 / PER REKENINGUITTREKSEL=1 / EINDE = 0: ", None,
                                  (0, 1, 2))
            if self.sw0 == 0:
                return True
            self.sw1 = self.vraag(8, 10, "ZONDER VERZENDKNOP=2 / MET=1 / EINDE = 0: ", None, (0, 1, 2))
            if self.sw1 != 0:
                break
        self.ds = "1" if self.sw1 == 1 else "2"
        if not self.openen():
            return False
        if config.station().get("mail_test", True) and not config.station().get("mail_eigen_adres") and not mail.via_o365():
            self.eigen_adres()
        self.mailen()
        return False

    def mailen(self):
        """1350-2040."""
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
                t.at(20, 0, 79).p("Fout in datum aanmaning bij klant:", wnum(k))
                t.invoer(None, 4)
                i -= 1
                continue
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
            t.cls()
            t.at(0, 2).p("KLANTNR : ").p(" " * 4).p(wnum(K))
            t.at(2, 2).p("NAAM        : ", n[1].rstrip())
            t.at(3, 2).p("STRAAT      : ", n[2].rstrip())
            t.at(4, 2).p("GEMEENTE    : ", n[3].rstrip())
            t.at(6, 2).p("EMAIL ADRES : ", em0.rstrip())
            t.at(10, 2).p("DATUM AANMANING: ", pu("##,##,##", f))
            while em0.strip() in ("", "."):
                t.at(13, 2)
                em0 = t.invoer("GEEF EMAIL ADRES: ", 39, em0.rstrip()).ljust(39)
                t.at(13, 0, 80)
            verwijder = False
            if self.sw0 != 2:
                t.at(13, 2)
                if t.invoer("EMAIL VERSTUREN (1=JA/0=NEE) : ", 4).strip() != "1":
                    t.at(14, 2)
                    if t.invoer("EMAIL REKENINGUITTREKSEL VERWIJDEREN (1=JA/0=NEE) : ", 4).strip() != "1":
                        i -= 1
                        continue
                    verwijder = True
            if not verwijder:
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
                r = self.mail_aan(int(K), f, em0, fc0)
                if r is None:  # ER0=1: geen aanmaningsbestand, lijn blijft staan
                    i -= 1
                    continue
                if not r:  # ER=1: I=0, stoppen
                    break
            self.zet(i, 1, 0)
            self.zet(i, 2, 0)
            self.zet(1, 2, self.fe_(1, 2) - 1)
            tel0 += 1
            if tel0 >= 10:
                t.at(20, 10).p("DRUK RETURN VOOR VOLGENDE SERIE :")
                t.invoer(None, 4)
                tel0 = 0
            i -= 1
        # Nakijken eerste vrije record (2000)
        tel1 = 2
        for j in range(2, 1001):
            if self.fe_(j, 1) != 0 and self.fe_(j, 2) != 0:
                tel1 = j + 1
        self.zet(1, 2, tel1)
        self.bewaar()

    def mail_aan(self, k, datum, em0, fc0):
        """AANMAKEN DOS-BESTAND (5380) + AFSLUITEN & MAIL VERSTUREN (5960). None = ER0, False = ER=1."""
        t = self.t
        klant_map = os.path.join(config.J_MAP, "KLANT", self.nd)
        naam = f"A{k:05d}-{int(datum):06d}"
        nfk = os.path.join(klant_map, naam + ".pdf")
        if not os.path.exists(os.path.join(klant_map, naam + ".txt")):
            t.at(20, 0, 79).p("Aanmaningsbestand bestaat niet bij klant:", wnum(k), " (DRUK RETURN): ")
            t.invoer(None, 4)
            return None
        nu = dt.datetime.now()
        dmj = f"{self.d1:06d}"
        n006 = em0.replace("\xa0", "_").rstrip()
        mapje = os.path.join(config.J_MAP, "MAIL-OUT", "AANMANING", self.nd)
        os.makedirs(mapje, exist_ok=True)
        o = Druk()
        o.p("TO     :", n006)
        o.p("FROM   :", self.em[self.t0 - 1] if 1 <= self.t0 <= len(self.em) else "")
        o.p("CC     :")
        o.p("BCC    :")
        o.p("SUBJECT: REKENINGUITTREKSEL KLANT: ", wnum(k), " Datum: ", dmj)
        o.p("PRIOR  : high")
        o.p("BESTAND: ", naam + ".pdf")
        o.p("MESSAGE: ")
        o.hx("\n\n")
        o.p("Geachte Heer, Mevrouw,")
        o.hx("\n\n")
        o.p("Hierbij sturen wij u in bijlage Uw rekeninguittreksel.")
        o.hx("\n\n")
        if fc0 != 3:
            o.p(FC0_S + "\n\n")
        o.p("m.v.g")
        o.hx("\n\n")
        o.p("De boekhouding.")
        o.hx("\n\n")
        o.p("Zie hierbij de link naar onze Algemene Verkoopsvoorwaarden:")
        o.hx("\n")
        o.p("http://dhollander-vvw.ddns.net")
        o.bewaar(os.path.join(mapje, f"MAIL--{dmj}-{nu:%H%M%S}.ML"))
        m0 = f"{k:05d}-{dmj}"
        if not os.path.exists(nfk):
            t.at(20, 0, 79).p("Fout bij aanmaken Axxxxx.pdf file - email wordt niet verzonden(DRUK RETURN): ")
            t.invoer(None, 4)
            return False
        # emailAanmaning.vbs -> standaard mailprogramma
        st = config.station()
        aan = st.get("mail_eigen_adres", "") if st.get("mail_test", True) else n006
        extra = " " if fc0 == 3 else FC0_S
        tekst = ("\r\nGeachte Heer, Mevrouw,\r\n\r\nHierbij sturen wij U in bijlage Uw rekeninguittreksel.\r\n\r\n"
                 + extra + "\r\n\r\nm.v.g.\r\n\r\nDe boekhouding.\r\n\r\n\r\n"
                 "Zie hierbij de link naar onze Algemene Verkoopsvoorwaarden:\r\n\r\n"
                 "https://dhollander.be/algemene-verkoopsvoorwaarden")
        try:
            mail.verstuur(aan, "Rekeninguittreksel van: " + m0, tekst, [nfk], tonen=self.ds == "1", t=self.t)
        except mail.MailFout as e:
            t.at(19, 0, 79).p(f"MAIL: {e}"[:79])
            t.at(20, 0, 79).p("Fout bij versturen e-mail (DRUK RETURN): ")
            t.invoer(None, 4)
            return False
        return True

    def verbeteren(self):
        """VERBETEREN 'AANMAIL' (2070)."""
        t = self.t
        if not self.openen():
            return
        t.cls()
        t.p("Overzicht AANMAIL bestand")
        while True:
            t.at(2, 0, 40).p("Terminal nr    - FE(1,1):", wnum(self.fe_(1, 1)))
            y0 = t.getal(None, 6, leeg=self.fe_(1, 1))
            if not isinstance(y0, (int, float)):
                continue
            if y0 < 0:
                break
            if y0 != self.t0:
                continue
            self.zet(1, 1, y0)
            klaar = False
            while True:
                t.at(2, 40, 40).p("1' vrij record - FE(1,2):", wnum(self.fe_(1, 2)))
                y0 = t.getal(None, 6, leeg=self.fe_(1, 2))
                if not isinstance(y0, (int, float)):
                    continue
                if y0 < 0:
                    break
                if y0 < 2 or y0 > 999:
                    continue
                self.zet(1, 2, y0)
                self.records()
                klaar = True
                break
            if klaar:
                break
        self.bewaar()

    def records(self):
        t = self.t
        bl0 = 1
        t.at(4, 0, 79)
        for j in range(1, 4):
            t.at(4, (j - 1) * 25).p("REC NR").at(4, (j - 1) * 25 + 8).p("KLANTNR").at(4, (j - 1) * 25 + 16).p(
                "AANM DAT!")

        def lijn(r, j, rc0):
            k = (j - 1) * 25
            t.at(r, k + 1).p(wnum(rc0)).at(r, k + 8).p(wnum(self.fe_(rc0, 1))).at(r, k + 16).p(
                pu("##,##,##", self.fe_(rc0, 2))).at(r, k + 24).p("!")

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

        st0, st1 = blok()
        while True:
            t.at(20, 0, 80)
            y = t.getal("GEEF REC NR (VOLGENDE=RETURN / EINDE<=0): ", 6, leeg=1)
            if not isinstance(y, (int, float)):
                continue
            if y <= 0:
                return
            if y == 1:
                bl0 += 1
                st0, st1 = blok()
                continue
            if y < st0 or y > st1:
                continue
            i = int(y)
            t.at(21, 0, 79).p("MAIL RECORD :", wnum(i))
            while True:
                t.at(21, 20, 59).p("Klnr.(0=EINDE / <0 LN WISSEN)-FE(x,1):", wnum(self.fe_(i, 1)))
                y0 = t.getal(None, 6, leeg=self.fe_(i, 1))
                if not isinstance(y0, (int, float)):
                    continue
                if y0 == 0 and self.fe_(i, 2) != 0:
                    return
                if y0 <= 0:
                    self.zet(i, 1, 0)
                    self.zet(i, 2, 0)
                    break
                if y0 < 1 or y0 > 19999:
                    continue
                self.zet(i, 1, y0)
                terug = False
                while True:
                    t.at(22, 20, 59).p("Aanm.datum(DDMMJJ)-FE(x,2):", wnum(self.fe_(i, 2)))
                    y0 = t.getal(None, 6, leeg=self.fe_(i, 2))
                    if not isinstance(y0, (int, float)):
                        continue
                    if y0 <= 0:
                        terug = True
                        break
                    if not _datum_ok(int(y0)):
                        continue
                    self.zet(i, 2, y0)
                    break
                if not terug:
                    break
            ln = (i - 1) % 14
            if ln == 0:
                ln = 14
            kn = ((i - 2) // 14) % 3 + 1
            t.at(ln + 5, (kn - 1) * 25 + 1, 25)
            lijn(ln + 5, kn, i)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Aanmail(t, d1).run()
