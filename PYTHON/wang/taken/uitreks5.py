"""
BH 15 - OPMAKEN REKENINGUITTREKSELS / AANMANINGEN (UITREKS5, D52, "NR. 15- D52 -MENU.BH").

Jobs zoals 1500: 1 = nieuwe aanmaningen alle klanten, 2 = aanmaning bij 1 klant (nieuw of herdruk),
3 = heruitprinten vorige aanmaning alle klanten (opnieuw aanmaken; "uit archief" vindt, net als in
global5 met de jaarmap in de dir-opdracht, nooit een bestand), 4 = overzichtslijst achterstallige klanten
(met de keuze alle / Depagas 1-4499 / Dhollander 4500-19999 zoals 1554-1557, ook de vreemde paden).

Per klant (D19 nr+10000) met een open saldo: de facturen (D23, nieuwe structuur) vanaf P(2) langs FU1(6).
Een uittreksel komt er als de oudste openstaande factuur van het lopende blad minstens 60 dagen (30+30,
of 90/120 bij betaalcode 12/13) oud is. Brief, vervolgbladen, afsluiting per aanmaning 1/2/3, intrest
(12 %/jaar vanaf 30 dagen) en forfaitaire schadevergoeding (10 %, min 25 max 125 euro) vanaf aanmaning 2.
Klanten met e-mail (D29: INT(S01(2)/10^8) = 1 of 3) krijgen hun brief in J:\\KLANT\\<jaar>\\Akkkkk-ddmmjj.txt
en komen in de AANMAIL-lijst (D18). De andere brieven gaan samen naar PRINTER.TXT, gearchiveerd als
J:\\KLANT\\<jaar>\\AANMD-ddmmjj-hhmmss.TXT (job 1), Akkkkk-ddmmjj-hhmmss.TXT (job 3), de overzichtslijst als
AANML-ddmmjj-hhmmss.TXT - alles in de SERVER2012-kopie. Na de eerste brief: "SCHIKKING IN ORDE".
Het aanmaningsnummer C(2) gaat naar de werkkopie (D19), de wijziging naar de CHANGE-lijst (D16 5000+).
"""
import datetime as dt
import os
from decimal import ROUND_HALF_UP, Decimal

from .. import config
from ..gemeen import druk_return, kies_uitvoer, lever_af, pus, wnum, WangUit
from ..platters import open_platter, schrijf_da, schrijf_dc
from ..prijzen import wround
from ..relaties import dc, relatie, schrijf_relatie, ufact
from ..wangbestand import unpack

E0 = 40.3399
E_ = "euro"
MT = "\x80"
IMG1100 = ("%#####.######  ##############################            ########### ! ########### ! ########### ! "
           "########### !             !             !")[1:]
P2_ = "               ##,##,##     ######   -###,###.##  -###,###.##   #"
P3_ = "               ##,##,##   KN######    -##,###.##   -##,###.##   #"
P4_ = ("              ######################### ##########################    -###,###.## ! -###,###.## ! "
       "-###,###.## ! -###,###.## ! -###,###.## ! -###,###.##")
P5_ = "                            TOTALEN  -###,###.##  -###,###.##"
IMG5010 = "                  Klientnr. #####.#########"
IMG5090 = "         Rekeninguittreksel opgesteld op ##,##,##  (Boekingen tot ##,##,##)"
MAANDEN = [31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


class Druk:
    """Een printkanaal (PRINTER.TXT of een e-mailbestand) zoals BASIC-2C erin schrijft: PRINT zonder ';' = CR/LF,
    behalve na enkel stuurtekens op een lege regel (PRINT HEX(0A)/HEX(0C) in kolom 0). TAB telt alle tekens
    behalve stuurtekens (ESC telt wel mee)."""

    def __init__(self):
        self.d, self.kol = [], 0

    def t(self, *delen):
        for s in delen:
            for ch in str(s):
                self.d.append(ch)
                if ch >= " " or ch == "\x1b":
                    self.kol += 1
        return self

    def komma(self):
        """PRINT ..., : naar de volgende zone van 16 tekens; precies op een zonegrens blijft de positie
        (KLFICHE: 16 tekens naam + komma = meteen het volgende veld, FINDBK "VOLGNUMMER     :",)."""
        if self.kol and self.kol % 16 == 0:
            return self
        return self.t(" " * ((self.kol // 16 + 1) * 16 - self.kol))

    def tab(self, n):
        if self.kol < n:
            self.t(" " * (n - self.kol))
        return self

    def nl(self):
        self.d.append("\r\n")
        self.kol = 0

    def p(self, *delen):
        self.t(*delen)
        self.nl()

    def hx(self, s):
        """PRINT HEX(..) zonder ';'."""
        self.t(s)
        if self.kol:
            self.nl()

    def tekst(self):
        return "".join(self.d)

    def leeg(self):
        return not self.d

    def bewaar(self, pad):
        os.makedirs(os.path.dirname(pad), exist_ok=True)
        with open(pad, "wb") as f:
            f.write(self.tekst().encode("latin-1", "replace"))

    def wang(self):
        """Als WangUit (cp1252) voor lever_af."""
        w = WangUit()
        w.stukken = [self.tekst().encode("latin-1", "replace").decode("cp1252", "replace")]
        return w


def change(n5, n6, reden=""):
    """CHANGE (5600): D16 sector 5000 = teller N0, sector 5000+INT((N0-1)/14)+1 = D9(14,2) <- (N5, N6)."""
    p = open_platter("D16")
    n0 = int(p.waarden(5000)[0][0])
    n3 = (n0 - 1) // 14 + 1 + 5000
    d9 = list(p.waarden(n3)[0])
    n2 = (n0 - 1) % 14
    d9[n2 * 2], d9[n2 * 2 + 1] = float(n5), float(n6)
    schrijf_da("D16", n3, d9, f"{reden} CHANGE".strip())
    schrijf_da("D16", 5000, [float(n0 + 1)], f"{reden} CHANGE".strip())


def dagnr(d4):
    """ABSOLUUT DAGNR UIT DE DATUM (5250)."""
    d6, m6, jj = d4 // 10 ** 4, d4 // 100 % 100, d4 % 100
    j6 = jj + 2000 if jj < 80 else jj + 1900
    h0 = -1 if m6 <= 2 else 0  # FIX((1/(M6+1)+.7)*(-1))
    j4 = h0 + j6
    h0 = int((m6 + 1 - 12 * h0) * 30.6001)
    return int(h0 + j4 * 365.25) + d6


def datum_ok(d09):
    """CONTROLE OP DATUM (6170)."""
    j, d, m = d09 % 100, d09 // 10 ** 4, d09 // 100 % 100
    if not 0 < m <= 12:
        return False
    md = list(MAANDEN)
    md[1] = 29 if j % 4 == 0 else 28
    return 0 < d <= md[m - 1]


def _r2(x):
    return float(Decimal(repr(x)).quantize(Decimal("0.01"), ROUND_HALF_UP))


class Uitreks:
    def __init__(self, t, d1):
        self.t = t
        self.d1 = d1
        self.nd = f"{2000 + d1 % 100 if d1 % 100 < 80 else 1900 + d1 % 100:04d}"
        self.p2 = dagnr(d1)
        b9 = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
        self.b9 = [None] + (b9[:50] + [0.0] * (50 - len(b9[:50])))
        self.b9[37] = .08
        self.a9 = self.a8 = " "  # nog niet geïnitialiseerd (DIM): blanco
        self.d9 = 0
        self.t1 = self.t2 = self.t3 = self.t4 = self.t5 = self.t9 = 0.0
        self.l0 = 0
        self.ar0 = 1
        self.k01 = 0
        self.fn = 1
        self.pr = Druk()
        self.keuze = None
        self.s1 = 0
        self.ks0 = self.ks1 = 1
        self.k8 = self.k9 = 0
        self.kl0 = 0
        self.d09 = 0

    # ------------------------------------------------------------ printer
    def open_printer(self):
        """OPENEN PRINTER.TXT FILE IN OVERWRITE-MODE (7580)."""
        self.ar0 = 1
        self.pr = Druk()

    def sluit(self):
        """CLOSE PRINT DEVICE / AFSLUITEN PRINTFILE (7850): archiveren (AR0=1) en WANGprint."""
        pr, self.pr = self.pr, Druk()
        if self.k01 == 0 or pr.leeg():
            return
        if self.ar0 == 1:
            nt = dt.datetime.now().strftime("%H%M%S")
            if self.fn != 1:
                naam = f"AANML-{self.d1:06d}-{nt}.TXT"
            elif self.j0 == 1:
                naam = f"AANMD-{self.d1:06d}-{nt}.TXT"
            else:
                naam = f"A{int(self.k):05d}-{self.d1:06d}-{nt}.TXT"
            pr.bewaar(os.path.join(config.J_MAP, "KLANT", self.nd, naam))
        rap = pr.wang().rapport("aanmaning" if self.fn == 1 else "aanmlijst", formulier=2 if self.fn == 1 else 0,
                                kopies=1, liggend=self.fn != 1)
        lever_af(self.t, rap, self.keuze)

    def kies(self, rij=2, kol=30):
        """KEUZE PRINTER (6340) -> uitvoer van de Python-versie."""
        self.keuze = kies_uitvoer(self.t, rij, kol)
        if self.keuze:
            self.open_printer()
        return self.keuze

    # ------------------------------------------------------------ gegevens
    def klant(self, i):
        """OPHALEN KLANTGEG (4530)."""
        self.t.at(22, 10).p(wnum(i))
        r = relatie(i)
        if r is None:
            return None
        if not (self.x == 1 or self.k8 == 1 or self.k9 == 1):
            while True:  # bezet plaatsen (4620-4660)
                b = r["N_ruw"][3][29:30]
                if b == b"z":
                    break
                t8 = 0 if b == b"b" else unpack(b, 2)[0]
                if t8 == self.t0:
                    break
                self.t.at(20, 0, 80).p(f"KLIENT : {wnum(int(r['K']))} BEZET DE TERM {wnum(t8)}")
                self.t.at(21, 0, 80)
                self.t.invoer("DRUK RETURN : ", 4)
                r = relatie(i)
        k = r["K"]
        self.r, self.k = r, k
        self.k3 = 1 if int(round(k % 1, 6) * 100) == 55 else 0
        s = list(r["S"])
        if r["T2"][2] == 1:
            for u in range(3, 7):
                s[u] = s[u] / 100
        self.s = s
        if s[6] < 0:
            self.k3 = 1
        self.p = r["P"]
        self.c = list(r["C"])
        c3 = self.c[3]
        if c3:
            if c3 > 20:
                z1 = c3 // 10 - 1
                z = c3 - z1 * 10 + 1
            else:
                z, z1 = c3 + 1, 1
        else:
            z = z1 = 1
        if z <= 0:
            z = 1
        self.c02 = self.c[2]
        self.c03 = max(z - 1, 0)
        self.em0 = 0
        try:  # OPHALEN EXTRA INFO KLANT (4762): D29
            w, _ = open_platter("D29").waarden(i + 10000)
            s01 = unpack(w[-1], 9, True) if isinstance(w[-1], (bytes, bytearray)) else [0, 0]
            s012 = int(s01[1] // 10 ** 8)
            self.em0 = 1 if s012 in (1, 3) else 0
        except (ValueError, IndexError, FileNotFoundError):
            pass
        return r

    def factuur(self, f1):
        """OPHALEN UITG. FACT - NIEUWE STRUCTUUR (9590) + BEREKENEN (9380)."""
        f = ufact(f1)
        if f is None:
            fu1, fu2 = [None] + [0] * 10, [None] + [0.0] * 6
        else:
            fu1, fu2 = f
        e4 = fu1[9] % 10
        fu2 = list(fu2)
        e6 = 0
        if e4 == 1:
            e6 = 2
            for u in (1, 2, 3, 6):
                fu2[u] = fu2[u] / 100
        self.f6, self.f7, self.f8, self.f02 = fu2[6], int(fu1[5]), int(fu1[6]), int(fu1[2])
        f2 = fu1[2]
        jj = f2 % 100
        jjjj = 2000 + jj if jj < 80 else 1900 + jj
        self.b9s = 2 if jjjj * 100 + f2 // 100 % 100 < 199601 else 1
        self.fu1, self.fu2, self.e4, self.e6 = fu1, fu2, e4, e6

    def bereken(self):
        """BEREKENEN FACTUUR - NIEUWE STRUCTUUR (9380)."""
        fu3 = list(self.fu2)
        if self.e4 != 1:  # BFR -> EURO (9220)
            for u in (1, 2, 3, 6):
                fu3[u] = wround(fu3[u] / E0, 2)
        c8 = self.fu1[8]
        c1, c2, c3 = c8 // 10 ** 5 % 10, c8 // 10 ** 4 % 10, c8 // 10 ** 3 % 10
        x1 = fu3[1] + fu3[2] + fu3[3]
        x5 = 0.0
        for c, b in ((c1, fu3[1]), (c2, fu3[2]), (c3, fu3[3])):
            if c:
                x5 += wround(b * self.b9[(self.b9s - 1) * 10 + c], self.e6)
        self.x06 = _r2(x1 + x5)
        self.f06 = fu3[6]

    def fact_datum(self, f1):
        """CONTROLE OP FACT DATUM (5880)."""
        self.v3 = self.p2 - dagnr(self.f02) + 1
        d03 = 60 if self.c03 == 12 else 90 if self.c03 == 13 else 30
        if self.v3 < d03:
            self.o0 = 1
        elif self.v3 >= d03 + 30:
            self.o0 = 3
        else:
            self.o0 = 2
        if f1 == self.p[2] and self.o0 != 3:
            return
        if self.o0 == 1:
            return
        # IF S9=0 OR S9=2 AND F6<0 (van links naar rechts)
        self.s9 = 2 if (self.s9 == 0 or self.s9 == 2) and self.f6 < 0 else 1

    def controle(self):
        """CONTROLE OF ER EEN UITTREKSEL MOET UITGESCHREVEN WORDEN (5740)."""
        f1 = self.p[2]
        self.s9 = 0
        while True:
            self.factuur(f1)
            if abs(self.f6) >= .1:
                self.fact_datum(f1)
                if self.s9 == 1:
                    return
            if self.f8 == 0:
                return
            f1 = self.f8

    # ------------------------------------------------------------ brief
    def kanaal(self):
        """SELECTIE PRINTER (7180): e-mailklant -> eigen bestand."""
        if self.em0:
            self.mail = Druk()
            return self.mail
        return self.pr

    def aanhef(self):
        """UITPRINTEN BRIEFAANHEF (4930)."""
        if self.y <= 2 and self.y == 2:
            self.y = 3
        o = self.uit = self.kanaal()
        self.pag, self.l7, self.l8 = 1, 1, 15
        self.k01 = 1
        n = self.r["N_ruw"]
        o.tab(45).p("M. ", n[1][:27].decode("latin-1"))
        o.tab(45).p(n[2][:30].decode("latin-1"))
        o.tab(45).p(n[3][:29].decode("latin-1"))
        o.tab(4).p("TEL. (050) 31.80.56")
        o.tab(4).p("FAX  (050) 45.10.28")
        o.tab(4).p("HR. BRUGGE 75.936")
        o.tab(4).p("BTW BE0519.841.707")
        o.tab(4).t("IBAN : BE90 2800 5596 8532")
        o.p(pus(IMG5010, self.k))
        o.tab(4).p("BIC : GEBABEBB")
        o.tab(4).p("boekhouding@dhollander.be")
        o.hx("\n")
        o.p(pus(IMG5090, self.d1, self.d9))
        if not (self.s9 == 2 or self.s[6] < 0):
            if self.k9 != 1 and self.k8 != 1:
                self.c[2] = min(self.c[2] + 1, 99)
            if self.c[2] >= 3:
                o.hx("\n\n")
                o.t("\x0e")
                o.tab(5).t("AANGETEKEND").tab(23).p("AANMANING NR:", wnum(self.c[2]))
                return self._kop_kolommen(o)
        o.hx("\n")
        o.t("\x0e")
        if self.k3 == 0:
            o.tab(23).p("AANMANING NR:", wnum(self.c[2]))
        else:
            o.tab(23).p("SALDOBEVESTIGING")
        self._kop_kolommen(o)

    def _kop_kolommen(self, o):
        o.hx("\n\n")
        o.p(pus(P2_, "Fact dat", "Factnr", MT + "  Bedrag", MT + "  Saldo"))
        o.tab(14).p(self.a8)

    def vervolg(self, kolommen):
        """PRINTEN VERVOLG BLZ - VERSIE1 (4010) / VERSIE2 (4120)."""
        o = self.uit
        self.pag += 1
        if self.pag == 2:
            self.l8 = 25
        self.l7 = 1
        o.hx("\f")
        o.tab(46).p(" VERVOLG :   BLZ. ", wnum(self.pag))
        o.hx("\n" * 7)
        if kolommen:
            o.p(pus(P2_, "Fact dat", "Factnr", MT + "  Bedrag", MT + "  Saldo"))
            o.tab(14).p(self.a8)

    def lijn(self, f1, a_):
        """UITPRINTEN LIJN BRIEF (3900)."""
        if abs(self.x06 - self.f06) < .03:
            self.x06 = self.f06
        img = P3_ if self.f06 < 0 else P2_
        self.uit.p(pus(img, self.f02, f1, self.x06, self.f06, a_))
        self.l7 += 1
        if self.l7 >= self.l8:
            self.vervolg(True)

    def slot(self):
        """UITPRINTEN BRIEF AFSLUIT (3160). Geeft False als de brief opnieuw moet (schikking niet in orde)."""
        o, tt = self.uit, self.tt
        t = _r2(tt[1] + tt[2] + tt[3])
        o.tab(14).p(self.a9)
        o.p(pus(P5_, self.t6, t))
        o.tab(37).p(self.a9[:28].ljust(28))
        o.hx("\n")
        o.tab(9).p("* = VERVALLEN FACTUREN ")
        o.hx("\n")
        c2 = self.c[2]
        if self.s9 == 2 or c2 <= 1:
            o.tab(9).p("Volgens bovenstaand rekeninguittreksel blijft er nog steeds een ")
            o.tab(9).p("saldo van  ", wnum(t), E_, " onbetaald.")
            o.tab(9).p("Gelieve ons de datum en wijze van betaling mee te delen indien")
            o.tab(9).p("sommige fakturen reeds vereffend zijn.")
            o.tab(9).p("Wij hopen dat U een gunstig gevolg aan huidig schrijven zal geven.")
            o.hx("\n")
            o.tab(46).p("HOOGACHTEND")
        elif c2 == 2:
            o.tab(9).p("Wij stellen vast dat ons vorig rekeninguittreksel zonder gevolg")
            o.tab(9).p("bleef. Nochtans zijn alle fakturen voor een saldo van")
            o.tab(9).p(wnum(t), E_, " reeds lang vervallen.")
            o.tab(9).p("Indien de betaling van bovenstaand saldo ons niet bereikt binnen")
            o.tab(9).t("de ACHT dagen , zullen onze factuurvoorwaarden toegepast worden")
            if tt[4] != 0 or tt[5] != 0:
                o.p(" :")
                o.tab(9).p("aanrekening van ", wnum(tt[5]), E_, " intrest + ", wnum(tt[4]), E_, " forfaitaire")
                o.tab(9).p("schadeloosstelling.")
            else:
                o.p(" .")
            o.hx("\n")
            o.tab(46).p("HOOGACHTEND")
        else:
            o.tab(9).p("Onze vorige rekeninguittreksels bleven zonder gevolg. Binnen")
            o.tab(9).p("de ACHT DAGEN zullen wij Uw dossier aan het Advocatenkantoor:")
            o.tab(9).p("Martens, Gistelse Steenweg 300, 8200 Sint-Andries, overmaken.")
            o.tab(9).p("Dit zal belangrijke kosten te uwen laste met zich meebrengen.")
            if not ((self.pag == 1 and self.l7 < 9) or (self.pag != 1 and self.l7 < 18)):
                self.vervolg(False)
            o.tab(9).p("Bijgevolg zijn wij genoodzaakt onze factuurvoorwaarden toe te")
            o.tab(9).p("passen : een intrest van ", wnum(tt[5]), E_, " en een forfaitaire")
            o.tab(9).p("schadeloosstelling van ", wnum(tt[4]), E_, " dient betaald te worden.")
            o.hx("\n")
            o.t("\x0e")
            o.tab(2).p("Dringend te betalen saldo", wnum(_r2(t + tt[4] + tt[5])), E_)
            o.hx("\n")
            o.tab(9).p("Behoudens vergissing of vergetelheid van onzentwege werd deze")
            o.tab(9).p("ingebrekestelling tot U gericht onder alle voorbehoud en")
            o.tab(9).p("zonder nadelige erkentenis.")
            o.hx("\n")
            o.tab(46).p("HOOGACHTEND")
        if self.em0 == 0:
            o.hx("\f")
        else:
            o.hx("\n")
            o.tab(46).p("Dhollander A.")
            o.hx("\f")
            o.bewaar(os.path.join(config.J_MAP, "KLANT", self.nd, f"A{int(self.k):05d}-{self.d1:06d}.txt"))
            self.aanmail()
        # Nakijken schikking na uitprinten eerste aanmaning (3680)
        if self.y >= 2 or self.em0 != 0:
            return True
        self.sluit()
        self.k01 = 0
        self.open_printer()
        if not (self.j0 == 1 or (self.j0 == 3 and self.j1 == 1)):
            self.ar0 = 0
        self.t.at(20, 10, 69)
        self.y = self.t.getal("SCHIKKING IN ORDE = RETURN / OPNIEUW PROBEREN = 1 : ", 2, leeg=2)
        if self.y == 2:
            return True
        if self.k9 != 1 and self.k8 == 0:
            self.c[2] = max(self.c[2] - 1, 0)
        self.x = 0
        self.t1 = self.t2 = self.t3 = self.t4 = self.t5 = self.t6 = self.t9 = 0.0
        return self.y != 1

    def aanmail(self):
        """AANPASSEN AANMAIL BESTAND (11480): D18 AANMAIL, FE(1000,2)."""
        fe = list(dc("D18", "AANMAIL"))
        n = int(fe[1])
        if 1 <= n <= 1000:
            fe[(n - 1) * 2] = float(int(self.k))
            fe[(n - 1) * 2 + 1] = float(self.d1)
        fe[1] = float(n + 1)
        schrijf_dc("D18", "AANMAIL", fe, f"UITREKS5 AANMAIL {int(self.k)}")

    def change(self, n5, n6):
        change(n5, n6, "UITREKS5")

    # ------------------------------------------------------------ overzichtslijst
    def lijst_kop(self):
        """UITPRINTEN HOOFDING OVERZICHTSLIJST (4210). Geeft False bij Y0=0 in job 4."""
        t = self.t
        self.fn = 2
        while True:
            t.cls()
            t.at(0, 10).p("PRINTEN OVERZICHT LISTING")
            if not self.kies(2, 30):
                continue
            while True:
                t.at(10, 10, 69)
                y0 = t.getal("OK = RETURN / ANDERE PRINTER = -1 : ", 3, leeg=1)
                if self.j0 == 4 and y0 == 0:
                    return False
                if y0 in (1, -1):
                    break
            if y0 == 1:
                break
        self.x = 1
        self.k01 = 1
        o = self.pr
        o.t("\x1b!\x01")
        o.tab(5).p("LIJST ACHTERSTALLIGE KLIENTEN - ALAIN - OP  ", wnum(self.d1))
        o.t("\x1b!\x01")
        o.hx("\n")
        o.p(pus(IMG1100, "KLNR", "NAAM", "AANT AANMAN", "MIN DAN", "MIN DAN", "MEER DAN"))
        o.p(pus(P4_, "STRAAT", "STAD", MT + "   30 DAG", MT + "   60 DAG", MT + "   60 DAG", MT + "  INTREST",
                MT + "  SCHADE", MT + "   TOTAAL"))
        o.p(_blank(self.a8) * 3)
        o.hx("\n")
        return True

    def lijst_lijn(self):
        """UITPRINTEN LIJN OVERZICHTSLIJST (3780)."""
        o, tt = self.pr, self.tt
        n = self.r["N_ruw"]
        t = _r2(tt[1] + tt[2] + tt[3])
        o.p(pus(IMG1100, self.k, n[1].decode("latin-1"), self.c[2]))
        o.p(pus(P4_, n[2].decode("latin-1"), n[3][:29].decode("latin-1"), tt[1], tt[2], tt[3], tt[5], tt[4],
                _r2(t + tt[4] + tt[5])))
        self.t9 = _r2(self.t9 + t + tt[4] + tt[5])
        self.t1 = _r2(self.t1 + tt[1])
        self.t2 = _r2(self.t2 + tt[2])
        self.t3 = _r2(self.t3 + tt[3])
        self.t4 = _r2(self.t4 + tt[4])
        self.t5 = _r2(self.t5 + tt[5])
        self.l0 += 1
        if self.l0 >= 28:
            self.l0 = -2
            o.hx("\f")

    def lijst_slot(self):
        """UITPRINTEN SLOT OVERZICHTSLIJST (4430)."""
        o = self.pr
        o.hx("\n")
        o.p(_blank(self.a8) * 3 + self.a8[:12].ljust(12))
        o.hx("\n")
        o.p(pus(P4_, ".", "TOTAAL", self.t1, self.t2, self.t3, self.t5, self.t4, self.t9))
        o.hx("\x1b!\x00")
        o.hx("\f")

    # ------------------------------------------------------------ klantenlus
    def klanten(self, k1, k2):
        """1970-3050: één doorgang (X=0 brieven, X=1 overzichtslijst)."""
        for i in range(int(k1), int(k2) + 1):
            self.s0 = 0
            self.t6 = 0.0
            if self.klant(i) is None:
                continue
            if self.j0 == 4 and self.ks1 != 1 and self.k3 != 1:
                pass
            elif abs(self.s[6]) >= .1:
                self.controle()
                if self.s9 != 0:
                    if self.s9 == 2:
                        self.k3 = 1
                    self.een_klant()
            if self.x == 1 or self.k8 == 1 or self.k9 == 1:
                continue
            self.bewaar_klant()

    def een_klant(self):
        """2160-2840."""
        while True:
            self.tt = [None, 0.0, 0.0, 0.0, 0.0, 0.0]
            self.h = 0
            f1 = self.p[2]
            while True:
                self.factuur(f1)
                if int(self.k) != self.f7:
                    self.t.at(20, 0, 80).p(f"BIJ KLANT:{wnum(int(self.k))} FACTUUR:{wnum(f1)} BEHOORT TOT KLANT -"
                                           f"{wnum(self.f7)}")
                    self.t.invoer(None, 4)
                elif abs(self.f6) >= .1:
                    self.fact_datum(f1)
                    if self.x != 1 and self.s1 == 0 and self.h == 0 and self.o0 != 3:
                        pass
                    else:
                        if self.x != 1 and self.h == 0:
                            self.h = 1
                            self.aanhef()
                        self.bereken()
                        a_, i0, k04 = " ", 0.0, 0.0
                        b = self.f06
                        if self.v3 >= 30:
                            a_ = "*"
                            if self.c[2] != 1:
                                if b > 0:
                                    i0 = wround(.1 * b, 2)
                                if i0 < 25:
                                    i0 = 25.0
                                if i0 > 125:
                                    i0 = 125.0
                                self.tt[4] = _r2(self.tt[4] + i0)
                                v4 = self.v3 - 30
                                if v4 > 0:
                                    if b > 0:
                                        k04 = float((Decimal(repr(b)) * Decimal("0.12") * v4 / 365)
                                                    .quantize(Decimal("0.01"), ROUND_HALF_UP))
                                    self.tt[5] = _r2(self.tt[5] + k04)
                        self.tt[self.o0] = _r2(self.tt[self.o0] + self.f06)
                        if self.x != 1:
                            self.lijn(f1, a_)
                            self.t6 = _r2(self.t6 + self.x06)
                if self.f8 == 0:
                    break
                f1 = self.f8
            if self.x == 1:
                if self.tt[3] != 0:
                    self.lijst_lijn()
                return
            if self.h == 0:
                return
            if self.slot():
                return

    def bewaar_klant(self):
        """Aanpassen klantgeg (2900-2970): N$(3) pos 30 = "z", C$ = PACK(##) C()."""
        r = self.r
        n3 = r["N_ruw"][3]
        if n3[29:30] == b"z" and self.c[2] == r["C"][2]:
            return
        r["N_ruw"][3] = n3[:29] + b"z" + n3[30:]
        r["C"] = list(self.c)
        schrijf_relatie(r, f"UITREKS5 AANMANING {int(self.k)}")
        if self.c02 != self.c[2] and self.h != 0:
            self.change(9, int(self.k) + 10000)

    # ------------------------------------------------------------ hoofdprogramma
    def run(self):
        t = self.t
        while True:  # 1390-1440
            t.cls()
            t.at(0, 0).p("UITPRINTEN VAN REKENINGUITTREKSELS - ALAIN -")
            self.fn = 1
            if not self.kies(2, 30):
                return
            while True:
                r = self.job()
                if r != "terug":
                    return
                break

    def job(self):
        t = self.t
        while True:  # 1500
            self.k8 = 0
            self.ks0 = self.ks1 = 1
            for n, s in enumerate(("4 = PRINTEN OVERZICHTLIJST", "3 = HERUITPRINTEN VORIGE AANMANING ALLE KLANTEN",
                                   "2 = PRINTEN AANMANING BIJ 1 BEPAALDE KLANT",
                                   "1 = PRINTEN NIEUWE AANMANINGEN ALLE KLANTEN")):
                t.at(4 + n, 5).p(s)
            t.at(9, 5).p("0 = EINDE")
            t.at(11, 5)
            j0 = t.getal("WELKE JOB (-1=ANDERE PRINTER) : ", 3, leeg=1)
            if j0 in (0, "ESC"):
                return None
            if not isinstance(j0, (int, float)):
                continue
            if j0 < 0:
                return "terug"
            if j0 > 4:
                continue
            self.j0 = j0
            if j0 == 4:
                while True:  # 1554
                    self.ks0 = self.ks1 = 1
                    t.at(13, 5).p("3 = KLANTEN DHOLLANDER")
                    t.at(14, 5).p("2 = KLANTEN DEPAGAS")
                    t.at(15, 5).p("1 = ALLE KLANTEN")
                    t.at(17, 5).p("0 = EINDE")
                    t.at(19, 5)
                    ks0 = t.getal("WELKE JOB: ", 3, leeg=1)
                    if not isinstance(ks0, (int, float)) or ks0 <= 0:
                        ks0 = None
                        break
                    if ks0 > 3:
                        continue
                    self.ks0 = ks0
                    if ks0 != 3:
                        break
                    while True:
                        t.at(21, 5)
                        ks1 = t.getal("2=ENKEL VOORTVERKOPERS / 1=ALLE KLANTEN / 0=EINDE : ", 3, leeg=1)
                        if isinstance(ks1, (int, float)) and (ks1 <= 0 or ks1 in (1, 2)):
                            break
                    if ks1 <= 0:
                        continue
                    self.ks1 = ks1
                    return self.overzicht()  # GOTO 3070
                if ks0 is None:
                    continue  # GOTO 1480
            if j0 == 3:
                while True:  # 1700
                    self.k8, self.j1 = 1, 1
                    t.at(12, 5, 74)
                    j1 = t.getal("2 = UIT ARCHIEF / 1 = OPNIEUW AANMAKEN : ", 3, leeg=1)
                    if j1 == 0:
                        break
                    if j1 not in (1, 2):
                        continue
                    self.j1 = j1
                    if j1 == 1:
                        break
                    # 1730: de dir-opdracht zoekt "<jaar>\" in de uitvoer -> nooit een archiefbestand
                    t.at(21, 10)
                    t.invoer("GEEN ARCHIEF BESTAND AANWEZIG (DRUK RETURN) : ", 4)
                if j1 == 0:
                    continue
                if not self.datum_lus():
                    continue
                return self.brieven()
            if j0 in (2, 4):  # 1580 (job 4 met keuze 1/2 komt hier ook)
                while True:
                    self.j1 = 1
                    t.at(12, 5)
                    j1 = t.getal("2 = HERUITPRINTEN VORIGE AANMANING / 1 = NIEUWE AANMANING : ", 3, leeg=1)
                    if j1 == 0 or j1 in (1, 2):
                        break
                if j1 == 0:
                    continue
                self.j1 = j1
                self.k8 = 1 if j1 == 2 else 0
                while True:
                    t.at(16, 5, 74)
                    kl0 = t.getal("GEEF KLANTNR (<0 --> ALTIJD PRINTEN / >0 --> INDIEN NODIG) : ", 7,
                                  leeg=self.kl0)
                    if not isinstance(kl0, (int, float)):
                        continue
                    if kl0 != 0 and abs(kl0) > 19999:
                        continue
                    break
                self.kl0 = kl0
                if kl0 != 0:
                    self.s1 = 1 if kl0 < 0 else 0
                    self.kl0 = abs(kl0)
                    self.kk = (self.kl0, self.kl0)
            if not self.datum_lus():
                continue
            return self.brieven()

    def datum_lus(self):
        """BOEKINGSDATUM (1890)."""
        while True:
            self.t.at(18, 5)
            d09 = self.t.getal("BOEKINGSDATUM (DDMMJJ) : ", 7, leeg=self.d09)
            if not isinstance(d09, (int, float)):
                continue
            self.d09 = int(d09)
            if self.d09 == 0:
                return False
            if datum_ok(self.d09):
                self.d9 = self.d09
                return True

    def brieven(self):
        """1940-3140."""
        self.a9, self.a8 = "*" * 51, "_" * 51
        self.em0 = self.l0 = 0
        self.x = 0
        self.t1 = self.t2 = self.t3 = self.t4 = self.t5 = self.t6 = self.t9 = 0.0
        self.y = 0
        if not (self.j0 == 1 or (self.j0 == 3 and self.j1 == 1)):
            self.ar0 = 0
        self.lus()
        if self.ar0 == 0:
            self.sluit()
            return None
        return self.overzicht(eerst_sluiten=self.j0 != 4)

    def bereik(self):
        a = dc("D19", "KLIENTA")
        if self.j0 == 2:
            return getattr(self, "kk", (0, 0))
        if self.j0 == 4:
            if self.ks0 == 1:
                return a[0], a[4]
            return (1, 4499) if self.ks0 == 2 else (4500, 19999)
        return a[0], a[4]

    def lus(self):
        k1, k2 = self.bereik()
        self.klanten(k1, k2)

    def overzicht(self, eerst_sluiten=False):
        """3070-3140."""
        if self.ar0 == 0:
            self.sluit()
            return None
        if eerst_sluiten:
            self.sluit()
        self.fn = 1
        if not self.lijst_kop():
            return None
        self.lus()
        self.lijst_slot()
        self.sluit()
        return None


def _blank(s):
    """PRINT van een alfavariabele: zonder de afsluitende spaties (een lege = één spatie)."""
    return s.rstrip(" ") or " "


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    u = Uitreks(t, d1)
    u.t0 = getattr(t, "term", 0) or 0
    u.j0 = 0
    u.k = 0
    u.run()
