r"""
AF 27 - LIJST VAN DUBBELE BTW- EN TEL-NRS (BTWIDEM, D52, "SCHRIJVEN VAN ALFALIJST MET KLIDH 'BTWIDEM'").

Zoals global5:
  1 = DUBBELE BTW NRS, 3 = DUBBELE TEL NRS: de sleutels "9999" uit KLIKEY (D19) doorlopen; bij een sleutel die
      overeenkomt met het nummer van de klant (S(1) btw / S(2) tel) en gelijk is aan de vorige sleutel, de klant
      afdrukken, en na de groep de eerste klant van de groep (met lege lijn);
  2 = VERKEERDE BTW NRS: alle klanten 1-19999 met een btw-nr waarvan de controle (mod 97) niet klopt.
Eerst de printerkeuze (zoals de andere omgezette programma's); de lijst wordt na elke job afgeleverd.
"""
from ..gemeen import kies_uitvoer, lever_af, wnum
from ..platters import open_platter
from ..relaties import dc
from ..wangbestand import unpack
from .uitreks5 import Druk

L09 = 50


def _t(b, n=30):
    if isinstance(b, (bytes, bytearray)):
        b = bytes(b).decode("latin-1")
    return (b or "")[:n].ljust(n)


def _num(b):
    n = 0
    for ch in b:
        if chr(ch) in "0123456789 +-.":
            n += 1
        else:
            break
    return n


class Btwidem:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))

    def klant(self, l):
        """OPHALEN KLANT (1510)."""
        w, _ = open_platter("D19").waarden(l)
        self.k = float(w[0])
        self.n = [None] + [_t(x) for x in w[1:5]]
        self.n[3] = self.n[3][:29]
        self.s = [None] + unpack(w[5], 9, True)
        self.pp = [None] + unpack(w[6], 6)
        self.c = [None] + unpack(w[7], 2)

    def run(self):
        t = self.t
        while True:  # 570
            t.cls()
            t.at(0, 10).p("LIJST VAN DUBBELE BTW -EN TEL NRS")
            self.keuze = kies_uitvoer(t, 2, 30)
            if self.keuze == 0:
                return
            while True:  # 630
                t.at(4, 10).p("1 = DUBBELE BTW NRS")
                t.at(5, 10).p("2 = VERKEERDE BTW NRS")
                t.at(6, 10).p("3 = DUBBELE TEL NRS")
                t.at(8, 10, 69)
                j = t.getal("EINDE=0 (ANDERE PRINTER=-1) : ", 3)
                if isinstance(j, (int, float)) and j <= 3:
                    break
            j = int(j)
            if j == 0:
                return
            if j < 0:
                continue
            self.w = Druk()
            if j == 2:
                self.verkeerd()
            else:
                self.dubbel(1 if j == 1 else 2)
            self.w.hx("\f")
            lever_af(t, self.w.wang().rapport("btwidem", formulier=0, kopies=1, liggend=True), self.keuze)

    def lijn(self, x):
        w = self.w
        w.t(wnum(self.k)).tab(18).p(self.n[1].rstrip(" "))
        w.tab(5).t(self.n[2].rstrip(" ")).tab(36).t(self.n[3].rstrip(" ")).tab(68).t(wnum(self.s[x])).tab(80).t(
            wnum(self.s[4])).tab(95).p(wnum(self.pp[3]))

    def dubbel(self, x):
        """OPZOEKEN DUBBELE BTW / TEL NRS (710-1170)."""
        t, w = self.t, self.w
        s0 = ptr = 0
        bln0 = 0
        vorige = None
        for o in dc("D19", "KLIKEY"):
            if not isinstance(o, (bytes, bytearray)):
                continue
            o = bytes(o)[:15]
            if o[:1] == b"\xff":
                continue
            if unpack(o[:2], 4)[0] != 9999:
                continue
            k1 = unpack(o[12:15], 6)[0]
            if int(k1 // 10) > 19999:
                continue
            try:
                self.klant(int(k1 // 10) + 10000)
            except ValueError:
                continue
            if self.s[x] in (0, 97):
                continue
            tekst = o[2:12]
            if _num(tekst) == 0:
                continue
            try:
                k0 = float(tekst.decode("latin-1").strip())
            except ValueError:
                continue
            z = Druk()
            z.t(wnum(self.k)).komma().t(wnum(k0)).komma().t(wnum(self.s[x]))
            t.p(z.tekst()[:79], eind="\n")
            if k0 != self.s[x]:
                vorige = o
                continue
            if vorige is not None and o[2:11] == vorige[2:11]:
                if s0 == 0:
                    w.t("OVERZICHT DUBBLE ", "BTW" if x == 1 else "TEL", "NRS").komma().p(wnum(self.d1))
                    w.hx("\n")
                    w.t("Klantnr").komma().p("NAAM")
                    w.tab(5).t("Adres").tab(36).t("Gemeente").tab(68).t("BTW-nr").tab(80).t("Omzet lop jr").tab(
                        95).p("Llste fact")
                    s0 = 1
                    bln0 = 0
                self.lijn(x)
                ptr = 1
                bln0 += 2
                if bln0 >= L09:
                    w.hx("\f")
                    w.hx("\n\n")
                    bln0 = 0
                continue
            if vorige is not None and ptr:
                k1v = unpack(vorige[12:15], 6)[0]
                try:
                    self.klant(int(k1v // 10) + 10000)
                    self.lijn(x)
                except ValueError:
                    pass
                w.hx("\n")
                ptr = 0
                bln0 += 3
                if bln0 >= L09:
                    w.hx("\f")
                    w.hx("\n\n")
                    bln0 = 0
            vorige = o

    def verkeerd(self):
        """UITPRINTEN LIJST FOUTE BTW NRS (1210-1490)."""
        t, w = self.t, self.w
        w.tab(5).t("OVERZICHT FOUTIEVE BTW-NRS").komma().p(wnum(self.d1))
        w.hx("\n")
        s0 = bln0 = 0
        for i in range(1, 20000):
            if i % 250 == 0:
                t.p(wnum(i), eind="\n")
            try:
                self.klant(i + 10000)
            except ValueError:
                continue
            if self.s[1] == 0:
                continue
            s01 = int(self.c[6] // 10) * 10 ** 9 + self.s[1]
            if s01 % 100 == 97 - (s01 // 100) % 97:
                continue
            if s0 == 0:
                w.t("Klantnr").komma().t("Naam").tab(80).t("BTW-nr").tab(92).p("Tel nr")
                w.komma().t("adres").tab(40).t("Gemeente").tab(92).p("Omzet lop jr")
                s0 = 1
            w.t(wnum(self.k)).komma().t(self.n[1].rstrip(" ")).tab(80).t(wnum(s01)).tab(92).p(wnum(self.s[2]))
            w.komma().t(self.n[2].rstrip(" ")).tab(40).t(self.n[3].rstrip(" ")).tab(92).p(wnum(self.s[4]))
            w.hx("\n")
            bln0 += 3
            if bln0 >= L09:
                w.hx("\f")
                w.hx("\n\n")
                bln0 = 0


def start(t, d):
    Btwidem(t, d).run()
