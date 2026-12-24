"""
MN 14 - INGEVEN DATUM BOEKHOUDING (DATUMBH, D52) en MN 15 - INGEVEN DATUM SUBMENUS (DATUMIN, D52).

Zoals global5: scherm met de huidige datum in een kader, kalender van de maand (dag omkaderd) en de
volgende maand vanaf rij 12, "Geef datum:" (DD/MM/JJ) op rij 6. Controle op maand/dag (februari: 29 enkel
als het jaar deelbaar is door 4); een datum vóór de vorige of meer dan 5 dagen erna vraagt bevestiging
(OK = 1 / NEE = RETURN). Daarna "Druk TAB om datum te aanvaarden / RETURN om datum te wijzigen".
TAB (de EDIT-toets van de Wang) = ESC of END hier: terug naar het hoofdmenu.

DATUMBH zet enkel de datum van de sessie (COM D1). DATUMIN schrijft de datum (JJMMDD) in het bestand
DATUM op D11 (in Python: de werkkopie) en neemt de vorige datum uit dat bestand.
Python: in global5 nemen de submenu's op de terminals buiten 1/2/8 de datum uit DATUM en verandert DATUMIN
D1 niet; in Python geldt voor alle menu's de datum van de sessie, dus zetten beide programma's die datum.
"""
import datetime as dt

from ..platters import schrijf_dc
from ..relaties import dc, vergeet_cache
from ..wangbestand import tekst

MAANDEN = [("JANUARI", 31), ("FEBRUARI", 28), ("MAART", 31), ("APRIL", 30), ("MEI", 31), ("JUNI", 30),
           ("JULI", 31), ("AUGUSTUS", 31), ("SEPTEMBER", 30), ("OCTOBER", 31), ("NOVEMBER", 30),
           ("DECEMBER", 31)]


def _maand(m, y):
    """'50: naam en aantal dagen (februari +1 als MOD(Y,4)=0)."""
    naam, n = MAANDEN[m - 1]
    if y % 4 == 0 and m == 2:
        n += 1
    return naam, n


def _toon_maand(t, i0, m, y, r, c):
    """'76(I0,I1,I4,R,C): kalender van maand m van jaar y op rij r, kolom c; dag i0 omkaderd."""
    naam, i2 = _maand(m, y)
    i3, i1, i4 = y, m, y
    if i1 <= 2:
        i1, i4 = i1 + 12, i4 - 1
    w = (2 + (13 * i1 + 3) // 5 + (5 * i4) // 4 - i4 // 100 + i4 // 400) % 7 + 1
    d = 2 - w
    t.at(r, c, 28)
    t.at(r, c + int((28 - len(naam) - 5) / 2)).p(naam, i3)
    t.at(r + 1, c).p(" ZO  MA  DI  WO  DO  VR  ZA  ")
    for wk in range(1, 7):
        t.at(r + 1 + wk, c)
        for i in range(1, 8):
            if d == i0 and d != 0:
                t.box(1, 3)
            t.p(f" {d:2d} " if 0 < d <= i2 else "    ")
            d += 1


def _kalender(t, m, dag, j):
    """'75(12): rijen 12-21 wissen en de maand (met de dag omkaderd) en de volgende maand tonen."""
    t.wis_rijen(12, 21)
    y = j + 2000 if j < 80 else j + 1900
    _toon_maand(t, dag, m, y, 12, 1)
    m = m % 12 + 1
    if m == 1:
        y += 1
    _toon_maand(t, 0, m, y, 12, 45)


def _geldig(dd, mm, jj):
    if not (1 <= mm <= 12 and 1 <= dd <= 31):
        return False
    if mm == 2:
        return not (dd > 29 or (jj % 4 != 0 and dd == 29))
    if mm in (4, 6, 9, 11):
        return dd <= 30
    return True


class Datum:
    def __init__(self, t, d, submenus):
        self.t, self.d, self.sub = t, d, submenus

    def _vorige(self):
        if self.sub:  # DATUMIN: V2$ uit het bestand DATUM (JJMMDD)
            try:
                v = tekst(dc("D11", "DATUM")[0]).strip()
                return int(v[4:6]), int(v[2:4]), int(v[0:2])
            except (KeyError, IndexError, ValueError):
                pass
        x = self.d.datum
        return x.day, x.month, x.year % 100

    def _kop(self, dd, mm, jj):
        """'202"""
        t = self.t
        t.cls()
        t.at(21, 45).p("Geef Datum in en druk RETURN")
        t.at(22, 45).p("Druk TAB voor hoofdmenu")
        t.at(0, 25).hl().p("*** Ingeven BOEKHOUD DATUM ***" if not self.sub else "*** Ingeven DATUM ***").hl(False)
        t.at(0, 60).p("Fa DHOLLANDER")
        t.at(2, 0).box(1, 9)
        t.at(2, 1).p(f"{dd:02d}/{mm:02d}/{jj:02d}")

    def _bevestig(self, tekst_):
        t = self.t
        while True:
            t.at(21, 0)
            s = t.invoer(tekst_, 10)
            if s in ("ESC", "END") or s.startswith("F") and s[1:].isdigit():
                s = ""
            try:
                y0 = float(s.strip()) if s.strip() else 0
                break
            except ValueError:
                continue
        t.at(21, 0, 80)
        return y0 == 1

    def run(self):
        t = self.t
        dd, mm, jj = self._vorige()
        d2 = jj * 10000 + mm * 100 + dd
        _, n = _maand(mm, jj)
        e_dd, e_mm, e_jj = dd + 5, mm, jj
        if e_dd > n:
            e_dd, e_mm = e_dd - n, mm + 1
            if e_mm > 12:
                e_mm, e_jj = 1, jj + 1
        d4 = e_jj * 10000 + e_mm * 100 + e_dd
        voorstel = f"{dd:02d}/{mm:02d}/{jj:02d}"
        self._kop(dd, mm, jj)
        _kalender(t, mm, dd, jj)
        while True:
            # 370-400
            t.at(21, 45).p("Geef Datum in en druk RETURN")
            t.at(22, 45).p("Druk TAB voor hoofdmenu")
            t.at(6, 4).p("Geef datum:")
            s = t.invoer(None, 8, voorstel)
            if s in ("ESC", "END"):
                return
            s = (s + " " * 8)[:8]
            try:
                n_mm, n_dd, n_jj = int(s[3:5]), int(s[0:2]), int(s[6:8])
            except ValueError:
                continue
            if not _geldig(n_dd, n_mm, n_jj):
                continue
            d3 = n_jj * 10000 + n_mm * 100 + n_dd
            if d3 < d2 and not self._bevestig("NIEUWE DATUM KLEINER DAN VORIGE (OK = 1 / NEE = RETURN) : "):
                continue
            if d3 >= d2 and d3 > d4 and not self._bevestig(
                    "NIEUWE DATUM TE GROOT TOV VORIGE (OK = 1 / NEE = RETURN) : "):
                continue
            # 720-800
            nieuw = dt.date(2000 + n_jj if n_jj < 80 else 1900 + n_jj, n_mm, n_dd)
            if self.sub:
                schrijf_dc("D11", "DATUM", [f"{n_jj:02d}{n_mm:02d}{n_dd:02d}".encode("latin-1")], "DATUMIN")
                vergeet_cache()
            self.d.datum = nieuw
            voorstel = f"{n_dd:02d}/{n_mm:02d}/{n_jj:02d}"
            t.at(2, 1).p(voorstel)
            _kalender(t, n_mm, n_dd, n_jj)
            # 860-990
            t.at(21, 38).p("Druk TAB om datum te aanvaarden")
            t.at(22, 38, 42).p("Druk RETURN om datum te wijzigen ")
            while True:  # KEYIN: enkel RETURN en TAB tellen
                t.at(23, 79)
                k = t.invoer(None, 1)
                if k in ("ESC", "END"):
                    return
                if k == "":
                    break
            t.at(21, 38, 42)
            t.at(22, 38, 42)


def start(t, d):
    Datum(t, d, False).run()


def start_in(t, d):
    Datum(t, d, True).run()
