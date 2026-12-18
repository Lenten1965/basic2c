"""
AF 3 > 3 - INBRENGEN BETALINGEN UITGAANDE FAKTUREN EURO (UITFCBTY, D52, "- ALAIN - 'UITFCBTY' - NR. 36"),
gestart vanuit FINVERE (keuze 3 "INBRENGEN BETALINGEN").

UITFCBTY is de oudere versie van UITFCBT0 (BH 36): dezelfde boekingen (factuur, klant, financieel dagboek,
discount op rekening 200), zie uitfcbt0.py. Verschillen met UITFCBT0, zoals global5:
  * het betaald bedrag is een gewoon getal (geen "K<bedrag>" of "%<korting>", geen kader BETALINGSINFO);
    prompt "BETAALD BEDRAG (KN=NEG/SCHR. BETALING OMGK TEKEN): " op kolom 16 en het voorstel ervoor;
  * geen "KL: ... TOTAAL REEDS BETAALD" bovenaan;
  * het rekeningnummer van de klant als ###,###,### (zonder "BE" en controlegetal);
  * een factuur waarvan het eerste goederenbedrag 0 is, wordt niet geweigerd (geen IF F2(1)=0);
  * Betaalcode/Betaaldatum op kolom 16; "Verschil met betaling" komt zonder de regel "BETAALD BEDRAG :";
  * klantcode C3=19: "Geen cheques aanvaarden" (UITFCBT0: "Afbetalingsplan").
"""
from ..gemeen import fin_betaalcd, pu, wnum
from .uitfcbt0 import C3 as C3_0, Uitfcbt0, datum_ok

C3 = C3_0[:19] + ["Geen cheques aanvaarden"]


class Uitfcbty(Uitfcbt0):
    NAAM = "UITFCBTY"
    C3 = C3

    def factuur(self, fn):
        super().factuur(fn)
        return True  # geen IF F2(1)=0

    def een(self):
        self.sb0 = 0  # geen "KL: ... TOTAAL REEDS BETAALD" (SB0 bestaat niet in UITFCBTY)
        return super().een()

    def toon(self):
        super().toon()
        self.t.at(4, 63, 16).p(pu("###,###,###", self.s[1]))
        self.t.at(16, 0)

    def betaling(self):
        """1840-1960."""
        t, fn = self.t, self.fn
        while True:  # 1840
            self.codes()
            while True:
                t.at(17, 0, 50).p(fin_betaalcd(self.c))
                t.at(17, 16)
                c = t.getal("Betaalcode         : ", 2, leeg=self.c)
                if isinstance(c, (int, float)):
                    break
            self.c = c = int(c)
            if c == 0 and fn == 0:
                return True
            if c == 0:
                self.klant_bewaar()
                return True
            if c not in (2, 9):
                continue
            self.wis_codes()
            d09 = self.d2
            while True:  # 1920-1950
                t.at(18, 0, 50).p(wnum(d09))
                t.at(18, 16)
                d = t.getal("Betaaldatum        : ", 7, leeg=d09)
                if not isinstance(d, (int, float)):
                    d09 = self.d2
                    continue
                d09 = int(d)
                if d09 == 0 or datum_ok(d09):
                    break
            if d09 == 0:
                continue
            self.d2 = d09
            r = self.bedrag()
            if r is None:
                continue
            return r

    def bedrag(self):
        """1970-2210: None = terug naar 1840."""
        t, f1 = self.t, self.f1
        while True:  # 1970
            b = -(self.t1 - f1[4]) if self.fn != 0 and self.s0 == 1 else f1[4]
            while True:  # 1980
                t.at(19, 0, 79).p(wnum(b) + " " + "€  ")
                t.at(19, 16)
                x = t.getal("BETAALD BEDRAG (KN=NEG/SCHR. BETALING OMGK TEKEN): ", 14, leeg=b)
                if isinstance(x, (int, float)):
                    b = x
                    break
            if b == 0:
                return None
            if self.s0 and (b > 0) - (b < 0) == (self.t1 > 0) - (self.t1 < 0):
                continue
            break
        self.b3 = b
        if self.fn == 0:
            return self.dagboek()
        v = round(-(self.t1 + b) if self.s0 else f1[4] - b, 10)
        if v != 0:
            t.at(20, 0)
            while True:  # 2090
                t.pl("Verschil met betaling:" + wnum(v))
                while True:
                    j = t.getal("FOUT=0/GEDEELT BET=1/DISCONT=BEDR : ", 14, leeg=self.j)
                    if isinstance(j, (int, float)):
                        break
                t.pl("")
                self.j = j
                if j == 0:
                    self.klant_bewaar()
                    return True
                if j == 1:
                    v = 0
                    break
                if j != v:
                    continue
                if self.s0:
                    v, b = round(-(self.t1 + b), 10), -self.t1
                else:
                    v, b = round(f1[4] - b, 10), f1[4]
                break
        self.v = v
        return self.boeken(b)


def start(t, d):
    d1 = int(d.datum.strftime("%d%m%y"))
    Uitfcbty(t, d1).run(d)
