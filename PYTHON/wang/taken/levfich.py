"""
BH 4 - UITPRINTEN LEVERANCIERSFICHES (LEVFICH, D52, "-ALAIN- NR. 4 - MENU.BH - 230492").

Zoals regels 970-1720: eerste en laatste leveranciersnr (standaard A(7) en A(9) uit KLIENTA); voor elke
leverancier met C(8)<>0 (gewijzigd sinds de vorige fiche) het lopende blad: kop (2440-2590) en vanaf
P(2) alle inkomende facturen langs de ketting FI1(6) (nieuwe structuur, D22, regels 3450-3970) met
btw, totaal, saldo en lopend saldo. Na 50 lijnen een nieuw blad; is het saldo dan 0, dan begint het
lopende blad voortaan daar (C(1) = bladnr, P(2) = volgende factuur). Op het einde C(8) = 0.
Elk afgesloten deel wordt zoals in global5 bewaard als LEVCR\\LEV-nnnnn-cc.TXT (in de SERVER2012-kopie).
De leverancier wordt NIET in de platter maar in de werkkopie (overlay D19) aangepast. De wijzigingslijst
op D16 (CHANGE) en het bezet zetten worden niet nagebootst.
"""
import os

from .. import config
from ..prijzen import wround
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu, tab, wnum
from ..relaties import dc, ifact, relatie, schrijf_relatie, telnr
from ..wangbestand import tekst

E0 = 40.3399
P1_ = "€ -#,###,###.##"
P2_ = ("    ##,##,## !  ##### ! ####### !-###,###.##! # !-###,###.##! # !-###,###.##! # ! ###,###.##! ###,###.##"
       "!-###,###.##! ##,##,## ! # !-#,###,###.##")
P3_ = ("    ##,##,## !CN##### ! ####### !-###,###.##! # !-###,###.##! # !-###,###.##! # !-###,###.##!-###,###.##"
       "!-###,###.##! ##,##,## ! # !-#,###,###.##")
A8 = "-" * 59
A9 = "*" * 58


def _btw():
    v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
    return v[:50] + [0.0] * (50 - len(v[:50]))


def _bank(nr):
    lb = dc("D18", "LEVBANK")
    tel = int(nr) - 20000 + 1
    if not 1 <= tel <= 1000:
        return "", ""
    return (tekst(lb[1000 + tel - 1]) if isinstance(lb[1000 + tel - 1], bytes) else "",
            tekst(lb[3000 + tel - 1]) if isinstance(lb[3000 + tel - 1], bytes) else "")


def _b9(f2):
    """DATUM CONVERSIE (3080): btw-tabel 1 sinds 01/1996, anders 2."""
    jj = int(f2) % 100
    jaar = 2000 + jj if jj < 80 else 1900 + jj
    d8 = jaar * 100 + int(f2) // 100 % 100
    return 2 if d8 < 199601 else 1


class Fiche:
    """De afdruk van één leverancier, met de archivering per afgesloten deel (6130/6020)."""

    def __init__(self, rap, r, d1):
        self.rap, self.r, self.d1 = rap, r, d1
        self.deel = []
        self.c0 = r["C"][1]
        self.lf = False

    def p(self, s=""):
        self.rap.p(s)
        regels = str(s).split("\n")
        if self.lf:  # PRINT HEX(0A): enkel LF, geen CR/LF
            regels[0] = "\n" + regels[0]
            self.lf = False
        self.deel += regels

    def hex0a(self):
        self.rap.p("")
        self.lf = True

    def blad(self):
        self.rap.blad()
        self.deel.append("\f")

    def archiveer(self):
        """ARCHIVEREN PRINT-FILE: J:\\LEVCR\\LEV-nnnnn-cc.TXT -> SERVER2012-kopie."""
        map_ = os.path.join(config.J_MAP, "LEVCR")
        os.makedirs(map_, exist_ok=True)
        pad = os.path.join(map_, f"LEV-{int(self.r['K']):5d}-{int(self.c0):02d}.TXT")
        tekst_ = "\r\n".join(self.deel).replace("\r\n\f\r\n", "\r\n\f").replace("\f\r\n", "\f")
        if not tekst_.endswith("\f"):
            tekst_ += "\r\n"
        with open(pad, "w", encoding="cp1252", errors="replace", newline="") as f:
            f.write(tekst_)
        self.deel = []
        self.c0 = self.c0 + 1 if self.c0 < 99 else 1


def kop(f, c, s1, s_):
    r = f.r
    n = r["N"]
    f.p("\x0eLEVERANCIERFICHE - ALAIN " + wnum(f.d1) + "  Blz. :" + wnum(c) + "     " + wnum(r["K"]))
    f.hex0a()
    t08 = telnr(r["S"][2]) if r["S"][2] else " "
    f.p(tab(tab(tab("Naam : " + n[1], 42) + "BTW nr :" + s_, 66) + "REG NR. : " + wnum(r["P"][8]), 92)
        + "Tel nr :" + t08)
    f.p(tab(tab(tab("Adres: " + n[2], 42) + "vor cum:" + pu(P1_, s1[3]), 66) + "Cum goed:" + pu(P1_, s1[4]), 92)
        + "cum BTW:" + pu(P1_, s1[5]))
    stad = r["N_ruw"][3][:29].decode("latin-1").replace("\xa0", "_").rstrip()
    f.p(tab(tab("Stad : " + stad, 42) + "Adr opst: " + n[4], 92) + "Saldo  :" + pu(P1_, s1[6]))
    t1, t2 = _bank(r["K"])
    f.p("Bet rekeningen: " + t1 + "  " + t2)
    f.p(A9 + A9)  # 2530: IF B66=0 THEN PRINT HEX(0A): PRINT A9$;A9$ (de 2de PRINT loopt altijd)
    f.p("\x1b!\x01" + pu(P2_, "Dat fact", "Factnr", "Facnrlev", "      Goed", "C", "      Goed", "C", "      Goed",
                         "C", "       BTW", "    Totaal", "     Saldo", "Bet dat", "C", "  Tot Saldo"))
    f.p(" " + A8 + A8 + A8[:26])


def fiche(f, btw):
    """Regels 1250-1690 voor één leverancier. Geeft (gewijzigd, melding)."""
    r = f.r
    k = r["K"]
    s = list(r["S"])
    e3 = r["T2"][2]
    if e3 == 1:  # EURO KOMMA
        for u in range(3, 7):
            s[u] = s[u] / 100
    s1 = list(s)
    if e3 != 1:
        for u in range(3, 7):
            s1[u] = wround(s1[u] / E0, 2)
    c = r["C"][1]
    s_ = " "
    if r["S"][1] != 0:
        s01 = 0 if r["S"][1] == 97 else r["S"][1]
        if s01 == 999999922:
            s_ = "IN AANVRAAG"
        else:
            s_ = "BE" + (f"{int(r['C'][6] / 10) * 10 ** 9 + s01:010d}" if s01 else "")
    p2 = r["P"][2]
    saldo = 0.0
    kop(f, c, s1, s_)
    l9 = 0
    while p2:
        fi = ifact(p2)
        if fi is None or fi[0][5] != int(k):
            f.p("\x1b!\x00")
            f.blad()
            nr = fi[0][1] if fi else p2
            return False, f"FACT :{wnum(nr)} BEHOORT NIET AAN DE LEVERANCIERS : {int(k)}"
        fi1, fi2 = fi
        f8 = fi1[6]
        e4 = fi1[8] % 10
        fi3 = list(fi2)
        if e4 == 1:
            for u in range(1, 11):
                fi3[u] = fi3[u] / 100
        else:
            for u in range(1, 11):
                fi3[u] = wround(fi3[u] / E0, 2)
        b4 = fi1[8] // 100 % 10
        b1 = fi1[8] // 10 ** 5 or 6
        b2 = fi1[8] // 10 ** 4 % 10 or 6
        b3 = fi1[8] // 10 ** 3 % 10 or 6
        b9 = _b9(fi1[2])
        b = (wround(fi3[1] * btw[(b9 - 1) * 10 + b1 - 1], 2) + wround(fi3[2] * btw[(b9 - 1) * 10 + b2 - 1], 2)
             + wround(fi3[3] * btw[(b9 - 1) * 10 + b3 - 1], 2))
        t = fi3[1] + fi3[2] + fi3[3] + b
        saldo += fi3[10]
        c1, c2, c3 = fi1[9] // 1000, fi1[9] % 1000, fi1[10] // 1000
        if c1 == 26:
            t += fi3[4]
        elif c2 == 26:
            t += fi3[5]
        elif c3 == 26:
            t += fi3[6]
        img = P2_ if fi3[1] + fi3[2] + fi3[3] >= 0 else P3_
        f.p(pu(img, fi1[2], fi1[1], fi2[13], fi3[1], b1, fi3[2], b2, fi3[3], b3, b, t, fi3[10], fi1[4], b4,
               wround(saldo, 2)))
        p2 = f8
        if not p2:
            break
        l9 += 1
        if l9 < 50:
            continue
        f.p("\x1b!\x00")
        f.blad()
        c = c + 1 if c < 99 else 1
        if abs(saldo) < 0.005:
            r["C"][1] = c
            r["P"][2] = f8
            schrijf_relatie(r, f"LEVFICH {int(k)} blad {c}")
            f.archiveer()
        kop(f, c, s1, s_)
        l9 = 0
    f.p("\x1b!\x00")
    f.blad()
    r["C"][8] = 0
    schrijf_relatie(r, f"LEVFICH {int(k)} C(8)=0")
    f.archiveer()
    if abs(saldo - s1[6]) >= .04:
        return True, f"SALDO ONJUIST BIJ LEVERNACIER : {int(k)}"
    return True, None


def start(t, d):
    a = dc("D19", "KLIENTA")
    d1 = int(d.datum.strftime("%d%m%y"))
    while True:
        t.cls()
        t.at(0, 10).p("UITPRINTEN VAN LEVERANCIERSFICHE'S - ALAIN")
        keuze = kies_uitvoer(t, 2, 30)
        if keuze == 0:
            return
        k1, k2 = int(a[6]), int(a[8])
        while True:
            t.at(20, 10, 60).p(wnum(k1).strip().ljust(14), wnum(k2).strip())
            t.at(21, 0, 80)
            k1 = t.getal("EERSTE EN LAATSTE LEV NR  (EINDE=0/ANDERE PRINTER=-1): ", 6)
            if k1 in (0, "ESC"):
                return
            if isinstance(k1, (int, float)) and k1 < 0:
                break
            if not isinstance(k1, (int, float)) or not 20000 <= k1 <= 20999:
                k1, k2 = int(a[6]), int(a[8])
                continue
            while True:
                t.at(21, 65, 15)
                k2 = t.getal(None, 6)
                if isinstance(k2, (int, float)) and k1 <= k2 <= 20999:
                    break
                if isinstance(k2, (int, float)) and k2 <= 0:
                    break
            if not isinstance(k2, (int, float)) or k2 <= 0:
                k1, k2 = int(a[6]), int(a[8])
                continue
            break
        if isinstance(k1, (int, float)) and k1 < 0:
            continue
        rap = Rapport("levfich", formulier=0, kopies=1, liggend=True)
        btw = _btw()
        for i in range(int(k1), int(k2) + 1):
            t.at(12, 10, 30).p(i)
            r = relatie(i)
            if r is None or r["K"] == int(r["K"]) or r["C"][8] == 0:
                continue
            f = Fiche(rap, r, d1)
            _, melding = fiche(f, btw)
            if melding:
                druk_return(t, melding[:60], 11, 2)
        lever_af(t, rap, keuze)
        return
