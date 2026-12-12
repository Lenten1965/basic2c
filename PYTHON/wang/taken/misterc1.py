r"""
AF 33 - UITPRINTEN VAN BETAALKAART BETALINGEN (MISTERC1, D52).

Zoals global5: na de printerkeuze en "JOB OK" een begin- en einddatum; alle kasverrichtingen (D1F, sector
INT(W0/5)+1000, W0 = 1..89999, W5(1..9) ##########) met betaalcode 5 of 6 (FIX(MOD(W5(4),100)/10)), een
betaaldatum in de periode (vergeleken als jjmmdd) en een bedrag <> 0, gesorteerd op betaaldatum, met de bon
(D1D: datum B(2), factuurcode B(7)) of werkbon (D58: datum U(1), factuurcode W1(6)) erbij.
Alles alleen lezen.
"""
from decimal import ROUND_HALF_UP, Decimal

from ..gemeen import kies_uitvoer, lever_af, pu, wnum
from ..platters import open_platter
from ..wangbestand import unpack
from .uitreks5 import Druk

IMG2060 = "# ######  !  ##,##,##  !  #####  !  ##,##,##  !  ###,###.## ###  ! ## ! ##"
E0 = 40.3399


def _datum_ok(d09):
    j, d, m = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m <= 12:
        return False
    m01 = [0, 31, 29 if j % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return 0 < d <= m01[m]


def _jmd(d):
    return d % 100 * 10 ** 4 + d // 100 % 100 * 100 + d // 10 ** 4


class Misterc1:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self._sec = {}

    def g(self, prompt, lengte, leeg=None):
        while True:
            v = self.t.getal(prompt, lengte, leeg=leeg)
            if isinstance(v, (int, float)):
                return int(v)

    def betaling(self, w0):
        """OPHALEN BETALINGEN (1110): W5(1..9)."""
        s = w0 // 5 + 1000
        if s not in self._sec:
            try:
                self._sec[s] = open_platter("D1F").waarden(s)[0]
            except ValueError:
                self._sec[s] = None
        w = self._sec[s]
        if w is None:
            return None
        return [None] + unpack(bytes(w[w0 % 5]), 10)

    def is_mc(self, w5):
        w4 = int(w5[4] % 100 / 10)
        if w4 not in (5, 6):
            return False
        d9 = _jmd(int(w5[2]))
        return self.d7 <= d9 <= self.d8 and w5[5] != 0

    def run(self):
        t = self.t
        while True:  # 780
            t.cls()
            t.at(0, 0).p("UITPRINTEN VAN BETAALKAART BETAALLIJNEN")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return
            t.at(4, 0, 79)
            y = self.g("JOB OK (JA=RETURN / NEE=0 / ANDERE PRINTER=-1) : ", 3, leeg=1)
            if y == 0:
                return
            if y < 0:
                continue
            if not self.lijst():
                return

    def lijst(self):
        """LIJST BETAALKAART BETALINGEN (1640). False = einde."""
        t = self.t
        while True:
            t.at(6, 10)
            d5 = self.g("GEEF BEGINDATUM (0=EINDE) : ", 7)
            if d5 == 0:
                return False
            if not _datum_ok(d5):
                continue
            self.d7 = _jmd(d5)
            ok = False
            while True:
                t.at(8, 10)
                d6 = self.g("GEEF EINDDATUM  : ", 7)
                if d6 <= 0:
                    break
                self.d8 = _jmd(d6)
                if self.d8 < self.d7:
                    continue
                ok = True
                break
            if ok:
                break
        # OPHALEN ALLE BETAALKAART KASVERRICHTINGEN (1420)
        w6 = []
        for w0 in range(1, 90000):
            w5 = self.betaling(w0)
            if w5 is None or not self.is_mc(w5):
                continue
            t.p(wnum(w0), wnum(w5[2]), eind="\n")
            j = int(w5[2])
            y9 = 2000 if j % 100 < 80 else 1900
            w6.append(((y9 + j % 100) * 10 ** 4 + j // 100 % 100 * 100 + j // 10 ** 4, w0))
        w6.sort()
        w = Druk()
        b0 = 0
        ln0 = bl0 = 0
        for _, w0 in w6:
            w5 = self.betaling(w0)
            if b0 == 0:
                b0, bl0 = 1, 60
                w.p("OVERZICHT BETAALKAART BETALINGEN ", " ")
                w.p()
                w.p("PERIODE : ", wnum(d5), "   TOT  ", wnum(d6))
                w.p()
                w.p(pu(IMG2060, " ", "BONNR", "BONDAT", "KLNR", "BET.DAT", "BEDRAG", " ", "FC", "BC"))
                w.p()
                ln0 = 8
            e3 = int(w5[4]) % 10
            bedrag = w5[5] / 100 if e3 == 1 else float(
                (Decimal(w5[5]) / Decimal(repr(E0))).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
            w54 = int(w5[4] // 10 ** 3)
            c = "L" if w54 == 0 else ("W" if w54 == 1 else " ")
            dat = fc = 0
            if w5[3] != 9999 and w54 in (0, 1):
                try:
                    if w54 == 1:
                        r, _ = open_platter("D58").waarden(int(w5[3]) + 2000)
                        fc = unpack(bytes(r[8]), 2)[5]
                        dat = unpack(bytes(r[9]), 6)[0]
                    else:
                        l1 = int(w5[3])
                        r, _ = open_platter("D1D").waarden(l1 // 2 + 1000)
                        b = unpack(bytes(r[l1 % 2])[:36], 6)
                        fc, dat = b[6] % 10, b[1]
                except (ValueError, IndexError, TypeError):
                    pass
            w4 = int(w5[4] % 100 / 10)
            w.p(pu(IMG2060, c, w5[3], dat, w5[6], w5[2], bedrag, "\x80", fc, w4))
            ln0 += 1
            if ln0 >= bl0:
                w.hx("\f")
                w.hx("\n\n\n")
                ln0, bl0 = 3, 60
        w.hx("\f")
        lever_af(t, w.wang().rapport("misterc1", formulier=0, kopies=1, liggend=False), self.keuze)
        return True


def start(t, d):
    Misterc1(t, d).run()
