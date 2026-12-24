"""
DP 26 - LIJST verkoop toest > 2j (TOEDEPA, D52, "LIJST AANKOOP TOESTELLEN DEPAGAS").

Zoals global5 (D52-versie, S00=1): alle uitgaande facturen 1..99999 (D23) van klanten vanaf 4500 (geen
abonnee) die minstens 2 jaar oud zijn (maand + jaar*12, jaar met 2 cijfers), met in de statistiek (D24,
sector INT(F10/14)+2000) een goederencode 13 of 66..74 (plaatsing Depagas en gastoestellen). Enkel
particulieren en VIP (eerste decimaal van het klantnr 0, 1 of 2) die geen onderhoudsabonnement hebben:
de sleutel uit postcode (4) + straat zonder spaties (9 tekens), of anders uit N$(4), wordt in KIR/KLIKEY
(D19) gezocht; een gevonden klant < 4500 met dezelfde straat en gemeente (of N$(4)) is een abonnee.
Per klant: klnr, naam, straat, gemeente, omzet lopend jaar en het factuurbedrag (goederen excl.).
Eigenaardigheden die blijven: bij meer dan 1 factuur voor een klant telt het bedrag van de eerste factuur
niet mee (S2 begint pas bij de tweede); facturen van vóór 2000 vallen weg (jaar 99*12).
Afwijking: global5 stopt met een fout als de laatste klant van de lijst meer dan 1 factuur heeft
(CONVERT "zzzzzzz"); hier wordt die klant gewoon afgedrukt. Uitvoer via de gewone keuze (1-4).
"""
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu, pus
from ..platters import open_platter
from ..prijzen import wround
from ..relaties import dc, relatie, ufact
from ..wangbestand import unpack

E0 = 40.3399
I1480 = "##### ! ############################ ! ############################ ! ######################### !-##,###,###.##!-##,###,###.##!"
I1490 = "                                                                                      TOTAAL :  !-##,###,###.##!-##,###,###.##!"


def _b2e(v):
    return wround(v / E0, 2)


def _s(x, n=30):
    if isinstance(x, (bytes, bytearray)):
        x = x.decode("latin-1")
    return (x or "")[:n].ljust(n)


class Toedepa:
    def __init__(self, t, d1):
        self.t, self.d1 = t, d1
        self.c1 = d1 // 100 % 100 + d1 % 100 * 12
        self.kir = [bytes(x)[:12].ljust(12) for x in dc("D19", "KIR")[:256]]
        ky = dc("D19", "KLIKEY")
        self.klikey = [ky[i:i + 304] for i in range(0, len(ky), 304)]
        self.cijfers = {}

    # ------------------------------------------------------------------ gegevens
    def p0(self, f1):
        """OPHALEN CIJFERGEG FACT (5700): P0(1) = goederencode*10^5 + factnr."""
        a = f1 // 14 + 2000
        if a not in self.cijfers:
            w, _ = open_platter("D24").waarden(a)
            self.cijfers[a] = w
        return unpack(bytes(self.cijfers[a][f1 % 14])[:16], 7, True)[0]

    def zoek(self, n5, kl):
        """ZOEKEN KEY - ALAIN (6160): X5 = 1 als de sleutel bij een abonnee (< 4500) hoort."""
        x = len(n5.rstrip(" "))
        if x == 0:
            return False
        s = n5[:x].encode("latin-1")
        i = None
        for j, k in enumerate(self.kir, 1):
            if s <= k[:x]:
                i = j
                break
        if i is None:
            return False
        i = i - 1 if n5.encode("latin-1").ljust(30) == self.kir[i - 1].ljust(30) else i - 2
        r = max(i, 0)
        for rec in self.klikey[r:]:
            for key in rec[:303]:
                key = bytes(key)
                if s <= key[:x]:  # ook een HEX(FF)-einde: groter dan elke sleutel -> niet gevonden
                    return key[:x] == s and self.controle(key, kl)
        return False

    def controle(self, key, kl):
        """CONTROLE OP GEVONDEN KEY (6330)."""
        k4 = unpack(key[9:12], 6)[0] // 10
        if k4 > 4499:
            return False
        r = relatie(k4)
        if r is None:
            return False
        n1, n = [None] + [_s(x) for x in r["N_ruw"][1:5]], kl["Nr"]
        if n1[2] == n[2] and n1[3] == n[3]:
            return True
        return n[4].rstrip() not in (".", "idem") and n1[4] == n[4]

    def abonnee(self, kl):
        """OPZOEKEN OF KLANT REEDS ONDERHOUDSABONNEMENT HEEFT (5890)."""
        n = kl["Nr"]
        n5 = ((n[3][:4] + n[2])[:30]).replace(" ", "")[:9]
        if self.zoek(n5, kl):
            return True
        n5 = n[4].replace(" ", "")[:9]
        return self.zoek(n5, kl)

    def bewaar(self, f7, t_, e3):
        """STOCKEREN VAN DE KLIENTGEG (1510)."""
        r = relatie(f7)
        if r is None:
            return
        k = r["K"]
        c3 = int(round(k * 10 % 1 * 10, 6))
        if c3 not in (0, 1, 2):
            return
        kl = {"Nr": [None] + [_s(x) for x in r["N_ruw"][1:5]]}
        if self.abonnee(kl):
            return
        if e3 == 0:
            t_ = _b2e(t_)
        bedrag = f"{int(wround(t_, 0)):7d}"[-7:]
        self.k0.append(kl["Nr"][1][:18] + f"{int(k):5d}"[-5:] + bedrag)
        if len(self.k0) >= 1999:
            raise OverflowError("TE VEEL GEGEVENS")

    def verzamel(self):
        t = self.t
        self.k0 = []
        t.at(20, 10).p("FACTNR. : ")
        for n in range(1, 100000):
            if n % 500 == 0:
                t.at(20, 20).p(n)
            f = ufact(n)
            if f is None:
                continue
            fu1, fu2 = f
            if fu1[5] < 4500:
                continue
            f2 = int(fu1[2])
            c2 = f2 // 100 % 100 + f2 % 100 * 12
            if c2 + 24 > self.c1:
                continue
            if fu1[10] == 0:
                continue
            e3 = int(fu1[9]) % 10
            tot = fu2[1] + fu2[2] + fu2[3]
            if e3 == 1:
                tot = tot / 100
            f1 = int(fu1[10])
            while True:
                p0 = self.p0(f1)
                c = int(p0 // 10 ** 5)
                if (c != 13 and c < 66) or c > 74:
                    f1 += 1
                    p0 = self.p0(f1)
                    if int(p0) % 10 ** 5 != n:
                        break
                    continue
                self.bewaar(int(fu1[5]), round(tot, 10), e3)
                break
        t.at(20, 20).p(99999)

    # ------------------------------------------------------------------ afdrukken
    def lijst(self):
        k1 = sorted(self.k0, key=lambda x: x.encode("latin-1")) + ["z" * 30]
        rap = Rapport("toedepa", liggend=True)
        rap.p("LIJST KLIENTEN DEPAGAS zonder CONTRACT met AANGEKOCHTE TOESTELLEN GAS ouder dan 2 JAAR    "
              f"OP DATUM :  {self.d1} ")
        rap.p("")
        rap.p("")
        rap.p(pu(I1480, "KLNR.", "NAAM", "STRAAT+NR", "GEMEENTE", "OMZ LOP JR", "CIJFER TOE."))
        rap.p("")
        s = s1 = 0
        bln = 6
        p = 0
        while k1[p][:1] != "z":
            kl = int(k1[p][18:23])
            r = relatie(kl)
            n = [None] + [_s(x) for x in r["N_ruw"][1:5]]
            s4 = r["S"][4]
            e4 = int(r["T2"][2])
            if e4 == 1:
                s4 = s4 / 100
            else:
                s4 = _b2e(s4)
            s += s4
            regel = pus(I1480, int(r["K"]), n[1][:29], n[2], n[3][:29], s4)
            s2 = 0
            s3 = int(k1[p][23:30])
            p += 1
            while k1[p][:1] != "z" and k1[p][:23] == k1[p - 1][:23]:
                s3 = int(k1[p][23:30])
                s2 += s3
                p += 1
            w = s3 if s2 == 0 else s2
            s1 += w
            rap.p(regel + pu("-##,###,### !", w))
            bln += 1
            if bln >= 60:
                rap.p("\f")
                rap.p("")
                rap.p("")
                bln = 3
        rap.p("")
        rap.p(pu(I1490, s, s1))
        rap.blad()
        return rap

    def run(self):
        t = self.t
        while True:  # 770
            t.cls()
            t.at(0, 10).p("LIJST KLIENTEN DEPAGAS MET AANKOOP TOESTELLEN >2 JAAR")
            keuze = kies_uitvoer(t, 2, 30)
            if keuze == 0:
                return
            try:
                self.verzamel()
            except OverflowError as e:
                druk_return(t, str(e), 22, 0)
                return
            lever_af(t, self.lijst(), keuze)


def start(t, d):
    Toedepa(t, int(d.datum.strftime("%d%m%y"))).run()
