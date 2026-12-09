"""
Taak 35 - UITPRINTEN VAN WERKBONS (LSTWRKB2, D52 nr 38, "EURO - UITLISTEN WERKBONS - Y2K").

Groep (T1): 1 = DEPAGAS (WGKLIENT), 2 = ELECTR. WIT (WEKLIENT), 3 = ELECTR. BRUIN (WBKLIENT),
4 = ELECTR. VERWARMING (WVKLIENT); stuurbestand op D1D: A(18)..A(22) = bereik werkbonnrs, A(21) = volgende nr.

Gegevens (alleen lezen uit de kopieën):
  D58 sector 2000+W : W, W$(6)30, W1$ -> K(5) ##########, W2$ -> W(10) ##, W3$ -> U(6) ######
        W$(1) naam, W$(2) straat, W$(3) gemeente, W$(4) adresopstelling, W$(5) toestel, W$(6) defect
        K(1) btw/maatsch.nr, K(2) telnr, K(3)/10^5 = eerste depannage, K(5) klantnr
        W(2) cd oproep, W(3) cd waarborg, W(4) status (1 afgewerkt, 8 geannuleerd), W(5) soort klant,
        W(6) factuurcd, W(7) technieker, W(8) klantcode;  U(1) datum in, U(2) datum gevraagd (of code
        71-88), U(3) uur in, U(4) uur gevraagd
  D59 sector INT((z-1)/2)+2000, 2 per sector: 2 x 38 tekens + M(16) ######
        depannage: M(3) datum, M(4) techniekers, M(5)/M(6) uren, M(7) uren*100, M(8) euro/verpl,
        M(10) vervolgdatum, M(11) volgende depannage, M(12) eerste stuk, M(13) tarief/btwcd, M(15) kasboek
        stuk: M(2) volgend stuk, M(3) btwcd, M(4) aantal, M(6) prijs, M(9)=1 gratis, M(10) recupel
  D58 "WERKBE": G() tarieven (111-114 loon, 115-118 verplaatsing, 119 datum nieuw tarief, 120-122 %),
        G$() namen (techniekers, codes 71-109)
  D1F kasboek (betalingen), D19/D17/D14 klant, D29 extra info (e-mail, budgetmeter)

Jobs: 1 afgewerkte, 2 niet afgewerkte, 3 af te werken op datum per technieker, 7 werkbons op datum per
technieker, 8 werkbon per nr. NIET in deze versie: 4/5/6 (planning per technieker, dag- en week-
planning) en 9 (blanco werkbons: schrijft in de klant en de werkbonnen). BTW-attest en extra formulier
(WRKnnnnn.TXT) ook niet. Niets wordt bezet gezet.
"""
import datetime as dt

from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu
from ..platters import open_platter
from ..relaties import dc, relatie
from ..wangbestand import tekst, unpack
from .kasverk0 import _btw, _kasboek

E0 = 40.3399
GROEPEN = {1: ("WGKLIENT", "GAS"), 2: ("WEKLIENT", "ELEKT. WIT"), 3: ("WBKLIENT", "ELEKT. BR"),
           4: ("WVKLIENT", "ELEKT. VW")}
P6280 = " ##### ! ###### ! ############################## ! ######"
P6290 = " #####! ######! ##############################!########################## ! ########################## !######!####!####!####"
P6300 = "              ! ##############################!"
P6310 = " #####!######! ##############################!##########################! ##########################!##.##!####!#########"
P6320 = "             ! ##############################!"
P_BEDR = "###.##!######.##!######.##! #!"
P_STUK = "!########################################## !###.##!######.##!######.##! #!"
P_TOT = "######.##!"
LIJN75 = "-" * 75


def nb(x):
    """PRINT van een getal zoals op de Wang: tekenpositie + getal + spatie."""
    x = round(x, 6)
    s = str(int(abs(x))) if x == int(x) else f"{abs(x):.6f}".rstrip("0")
    return (" " if x >= 0 else "-") + s + " "


# ------------------------------------------------------------------ gegevens
class Tabel:
    def __init__(self):
        g = dc("D58", "WERKBE")
        self.G = [None] + [x for x in g if isinstance(x, float)][:122]
        s = [tekst(x) if isinstance(x, (bytes, bytearray)) else str(x) for x in g if not isinstance(x, float)]
        self.G_ = [None] + s[:122]
        self.btw = _btw()

    def naam(self, i):
        return self.G_[int(i)].strip() if 1 <= int(i) <= 122 else ""


def stuur(t1):
    a = [x for x in dc("D1D", GROEPEN[t1][0]) if isinstance(x, float)]
    return [None] + a


def werkbon(n):
    try:
        w, _ = open_platter("D58").waarden(int(n) + 2000)
        if not isinstance(w[0], float):
            return None
        return {"W": int(w[0]), "W_": [None] + [tekst(x) for x in w[1:7]], "K": [None] + unpack(w[7], 10),
                "Wc": [None] + unpack(w[8], 2), "U": [None] + unpack(w[9], 6)}
    except (ValueError, IndexError, TypeError):
        return None


def depannage(z):
    w, _ = open_platter("D59").waarden((int(z) - 1) // 2 + 2000)
    b = w[(int(z) - 1) % 2]
    return b[:124].decode("latin-1") if isinstance(b, (bytes, bytearray)) else str(b), [None] + unpack(b[76:124], 6)


def _d8(f2):
    """DATUM CONVERSIE: DDMMJJ -> JJJJMMDD."""
    f2 = int(f2)
    jj = f2 % 100
    jjjj = 2000 + jj if jj < 80 else 1900 + jj
    return jjjj * 10000 + (f2 // 100 % 100) * 100 + f2 // 10000


def datum_tekst(d):
    if not d:
        return " "
    s = f"{int(d):06d}"
    return f"{s[:2]}-{s[2:4]}-{s[4:]}"


def tel_tekst(t):
    if not t:
        return "0"
    s = f"{int(t):010d}" if t > 10 ** 8 else f"{int(t):09d}"
    if len(s) == 10:
        return f"{s[:4]}/{s[4:6]}.{s[6:8]}.{s[8:]}"
    if s[:2] in ("09", "03", "02", "04"):
        return f"{s[:2]}/{s[2:5]}.{s[5:7]}.{s[7:]}"
    return f"{s[:3]}/{s[3:5]}.{s[5:7]}.{s[7:]}"


def klant_info(wb):
    """OPHALEN KLANT INFO (13010): klant, saldo S6, all-in G1$, e-mail, budgetmeter."""
    k5 = wb["K"][5]
    info = {"S6": 0.0, "G1": " ", "EM": "", "budget": False, "H1": 0, "S1": [None] + [0] * 6, "P": [None] + [0] * 10}
    if not k5:
        return info
    if k5 < 20000:
        h, h1, dev, s0 = 1, 1, "D19", 10000
    elif 21999 < k5 < 36999:
        h, h1, dev, s0 = 2, (4 if k5 > 29999 else 2), "D17", 4000
    else:
        h, h1, dev, s0 = 3, 3, "D14", -10000
    k = relatie(k5, dev, s0)
    if k is None:
        return info
    info["H1"] = h1
    s = list(k["S"])
    e5 = k["T2"][2] if h != 3 else 0
    s6 = s[6] / 100 if e5 == 1 else round(s[6] / E0, 2)
    info["S6"] = s6
    info["P"] = k["P"]
    c = k["C"]
    c5 = c[4] // 10 if h != 2 else (c[5] // 10 if wb["Wc"][5] == 4 else 0)
    if c5 == 1:
        info["G1"] = "A"
    if h == 3:
        info["EM"] = tekst(k["T"][:32]) if isinstance(k["T"], (bytes, bytearray)) else str(k["T"])[:32]
    t2_1 = k["T2"][1] if h != 3 else 0
    s01_2 = 0
    if h1 == 1:
        try:
            w, _ = open_platter("D29").waarden(int(k5) + 10000)
            if int(w[0]) == int(k5):
                info["EM"] = tekst(w[10]).strip()
                s01_2 = unpack(w[11], 9, True)[1]
        except (ValueError, IndexError, TypeError):
            pass
    info["budget"] = (t2_1 == 1 and h1 == 4) or s01_2 == 1
    if 22000 <= k5 <= 36999 and s[1] % 10 ** 4:
        m = relatie(10000 + s[1] % 10 ** 4 - 10000)  # maatschappij (D19)
        if m is not None and m["C"][4] // 10 == 1 and (wb["Wc"][5] != 5 or c[4] == 1):
            info["G1"] = "A"
    return info


# ------------------------------------------------------------------ werkbon afdrukken (8220-11900)
class WerkbonDruk:
    def __init__(self, tab, grp):
        self.tab, self.grp = tab, grp
        self.r = []

    def regel(self, s=""):
        self.r.append(s.rstrip())

    def maak(self, wb, ki):
        tab, G = self.tab, self.tab.G
        W, W_, K, Wc, U = wb["W"], wb["W_"], wb["K"], wb["Wc"], list(wb["U"])
        U[3], U[4] = U[3] / 100, U[4] / 100
        r = self.regel
        TB0, TB1, TB2, TB3, TB4 = 40, 12, 10, 68, 55
        i0 = G[120]
        # vervolgdepannage?
        m1, m3, m6, mtekst = 0, 0, 0, ""
        z = K[3] // 10 ** 5
        while z:
            b, M = depannage(z)
            if M[10]:
                m1, m3, m6, mtekst = 1, M[10], M[9] // 1000, b[38:73]
                break
            z = M[11]
        m = K[3] // 10 ** 5
        m2 = 1 if (m and not m1) else 0
        blz0 = 38 if m1 else 48
        self.ln, self.p2 = 0, 0

        def vervolg():
            if self.ln > blz0:
                self.p2 += 1
                r("")
                r(" " * TB2 + f"VOOR VERVOLG ZIE PAG. {self.p2}")
                r("\f")
                r(" " * TB1 + ("VERVOLG" if m1 else "") + f" WERKBON : {W}")
                r(" " * 37 + f"PAG. {self.p2}")
                r("")
                r(" " * 37 + "Klient :" + W_[1])
                r("")
                r("")
                self.ln = 10

        def tab_(s, kol):
            return s.ljust(kol) if len(s) < kol else s + " "

        # hoofding / klant
        r(" " * TB1 + self.grp + f" WERKBON : {nb(W)}")
        r(" " * TB0 + "Klient :" + W_[1])
        if ki["budget"]:
            r(" " * 28 + "BUDGETMETER" + " " * (TB0 - 39) + "            " + W_[2])
        else:
            r(" " * TB0 + "         " + W_[2])
        r(" " * TB0 + "         " + W_[3])
        r(" " * TB0 + "Adr. Opst.: " + W_[4])
        em = ki["EM"].strip()
        r(" " * TB0 + "E-Mail adres : " + (em if em not in ("", ".") else "..............................."))
        r("")
        self.ln += 8
        s = " " * TB2 + "CD Kl:" + ("......." if Wc[8] == 0 else tab_(tab.naam(Wc[8]), 30 - TB2 - 6) + ki["G1"])
        s = tab_(s, TB0) + "Klient  :" + (nb(K[5]) if K[5] and Wc[5] != 1 else " NEE")
        r(s + "   Tel. nr : " + (tel_tekst(K[2]) if K[2] else "..........."))
        s = " " * TB2 + "CD Op:" + ("......." if Wc[2] == 0 else tab.naam(Wc[2]))
        s = tab_(s, TB0)
        k1 = K[1]
        if Wc[5] in (4, 5):
            if Wc[5] == 4:
                lab = "Klnr. M.:" if k1 % 10 ** 4 else "Won.nr. :"
                val = nb(k1 % 10 ** 4 if k1 % 10 ** 4 else k1 // 10 ** 4)
            else:
                lab, val = "Klnr.HB.:", nb(k1)
        elif 22000 <= k1 <= 29999:
            lab, val = "Klnr.HB.:", nb(k1)
        else:
            lab = "BTW nr. : "
            sv = 0 if k1 == 97 else k1
            val = ("BE" + f"{int(sv):011d}") if sv else ""
        r(s + lab + (val if k1 else "................................."))
        r("")
        self.ln += 4
        s = " " * TB2 + "Dat. in : " + (datum_tekst(U[1]) if U[1] else (nb(0) if not m1 else "../../.."))
        tb0 = 48
        m03, m006 = (m3, m6) if m1 else (U[2], U[4])
        if m03 >= 88:
            dg = datum_tekst(m03)
        elif 75 < m03 < 88:
            dg = tab.naam(m03)
        elif m03 == 0:
            dg = "../../.."
        else:
            dg = nb(m03)
        r(tab_(s, tb0) + "Dat gevraagd : " + dg)
        s = " " * TB2 + "Uur in  : " + (pu("##.##", U[3]) if U[3] else ".....")
        if 75 < m006 < 88:
            ug = tab.naam(m006)
        elif m006 == 0:
            ug = "....."
        elif m006 == 88:
            ug = ""
        else:
            ug = nb(m006)
        r(tab_(s, tb0) + "Uur gevraagd : " + ug)
        r(" " * TB2 + "Toestel : " + W_[5])
        s = " " * TB2 + "Defect  : " + W_[6]
        r(tab_(s, tb0) + "CD Waarborg  : " + (tab.naam(Wc[3]) if 0 < Wc[3] < 123 else ""))
        r(" " * TB2 + "Vervolg : " + mtekst if m1 else "")
        self.ln += 6

        # depannages, betalingen
        T3, T4, T1, T6 = [0.0] * 10, [0.0] * 10, [0.0] * 10, [0.0] * 10
        T8 = [[0.0, 0.0] for _ in range(46)]
        T9 = [[0.0, 0.0] for _ in range(46)]
        S00 = []
        B6, B4 = [0.0] * 7, 0.0
        b7, e3 = 2, 1
        z = m
        while z:
            b, M = depannage(z)
            e3 = M[8] // 10 ** 5
            if e3 == 1:
                M[14] = M[14] / 100
            m9, m8 = M[8] % 100, (M[8] // 10 ** 4) % 10
            b7 = 1 if _d8(M[3]) < G[119] else 2
            w7 = (M[13] // 100) % 100
            if w7 == 1:
                g7 = round(G[w7 + 110] * (1 + (b7 - 1) * i0) + 1e-9, 2)
            elif w7 == 2:
                g7 = round(G[w7 + 110] * (1 + (b7 - 1) * G[121]) + 1e-9, 2)
            elif w7 == 3:
                g7 = round(G[w7 + 110] * (1 + (b7 - 1) * G[122]) + 1e-9, 2)
            elif w7 == 4:
                g7 = G[w7 + 110]
            else:
                g7 = 0.0
            l4 = round(M[7] / 100 * g7 + 1e-9, 2)
            if not (m9 == 0 and l4 == 0):
                w8 = M[13] % 10 or 3
                T3[w8] += m9
                T8[(w8 - 1) * 5 + m8 + 1][0] += m9
                l7 = round(m9 * G[115 + m8] + 1e-9, 2)
                T4[w8] += l7
                T8[(w8 - 1) * 5 + m8 + 1][1] += l7
                T1[w8] += l4
                if 1 <= w7 <= 5:
                    T9[(w8 - 1) * 5 + w7][1] += l4
                    T9[(w8 - 1) * 5 + w7][0] += M[7] / 100
                T6[w8] += M[7] / 100
            S00.append(M[12])
            # betalingen (9510)
            m7, n = M[15], 0
            while m7 and n < 50:
                n += 1
                try:
                    W1 = _kasboek(m7)
                except (ValueError, IndexError, TypeError):
                    break
                if int(W1[3]) != W:
                    break
                b5 = int((W1[4] % 100) / 10)
                if b5 < 0 or b5 == 4 or b5 > 6:
                    b5 = 0
                if b5:
                    w5 = W1[5] / 100 if W1[4] % 10 == 1 else round(W1[5] / E0, 2)
                    B6[b5] += w5
                    B4 += w5
                m7 = W1[8]
            # uitgevoerde depannage
            s = " " * TB2 + "Dat.uitv:" + (datum_tekst(M[3]) if M[3] else "../../..")
            s += " van:" + (pu("##.##", M[5] / 100) if M[5] else " .....")
            s += " u tot:" + (pu("##.##", M[6] / 100) if M[6] else " ..... ")
            s += " u    technieker: "
            s += (f"{nb(M[4] % 100)}/{nb(M[4] % 10 ** 4 // 100)}/{nb(M[4] // 10 ** 4)}" if M[4] else "...............")
            r(s)
            r(" " * TB2 + "Uitgevoerde herstellingen : " + b[:38].rstrip())
            self.ln += 2
            vervolg()
            z = M[11]
        r("")
        self.ln += 2
        vervolg()
        if m1:
            for _ in range(2):
                r(" " * TB2 + "Dat.uitv: ../../..  van: ..... u tot: ......u    technieker:...............")
            r((" " * TB2 + "Dat.afw.: ../../..  om : ..... u ").ljust(TB2 + 49) + "KM St. :.............")
            r("")
            r(" " * TB2 + "Uitgevoerde herstellingen : ...............................................")
            for _ in range(3):
                r(" " * TB2 + "." * 75)
            self.ln += 5
            vervolg()
        # kostenraming
        r(" " * TB2 + "ALLE PRIJZEN IN EURO" + " " * 25 + "-" * 30)
        r(" " * TB2 + "!Kostenraming - kosten voor herstelling     !Aantal!St.Pr   €!Totaal  €!CD!")
        r(" " * TB2 + "!" + "-" * 74)
        self.ln += 3
        vervolg()
        for i9 in range(1, 46):
            if T8[i9][0]:
                g8 = 1 + (i9 - 1) % 5
                r(" " * TB2 + "!Vast recht : ............................. !"
                  + pu(P_BEDR, T8[i9][0], G[114 + g8], T8[i9][1], (i9 - 1) // 5 + 1))
                self.ln += 1
                vervolg()
        h3 = sum(T4)
        if m2 != 1:
            r(" " * TB2 + "!Vast recht : ............................. ! .... ! ........! ........! .!")
            self.ln += 1
            vervolg()
        for i9 in range(1, 46):
            if T9[i9][0]:
                g8 = 1 + (i9 - 1) % 5
                if g8 in (2, 3):
                    g7 = round(G[g8 + 110] * (1 + (b7 - 1) * G[119 + g8]) + 1e-9, 2)
                else:
                    g7 = round(G[g8 + 110] * (1 + (b7 - 1) * i0) + 1e-9, 2)
                r(" " * TB2 + "!Loon : ................................... !"
                  + pu(P_BEDR, T9[i9][0], g7, T9[i9][1], (i9 - 1) // 5 + 1))
                self.ln += 1
                vervolg()
        h5 = sum(T1)
        if m2 != 1:
            r(" " * TB2 + "!Loon : ................................... ! .... ! ........! ........! .!")
            self.ln += 1
            vervolg()
        T5, T7 = [0.0] * 10, [0.0] * 10
        for m0 in S00:
            n = 0
            while m0 and n < 200:
                n += 1
                b, M = depannage(m0)
                if M[4]:
                    h6, u06 = (M[6] / 100, M[10] / 100) if e3 == 1 else (round(M[6] / E0, 2), round(M[10] / E0, 2))
                    h7, u7 = M[4] * h6, M[4] * u06
                    if M[9] == 1:
                        h7 = 0
                    oms = b[:38] if b[:1] == "/" else b[:15] + b[38:65]
                    r(" " * TB2 + pu(P_STUK, oms, M[4], h6, h7, M[3]))
                    c = M[3] or 3
                    T5[c] += h7
                    T7[c] += u7
                    self.ln += 1
                    vervolg()
                m0 = M[2]
        h8, u8 = sum(T5), sum(T7)
        if u8:
            r(" " * TB2 + pu(P_STUK, "RECUPEL BIJDRAGE", 1, u8, u8, 9))
            self.ln += 1
            vervolg()
        if m2 != 1:
            r(" " * TB2 + "!Stukken : ................................ ! .... ! ........! ........! .!")
            for _ in range(3 if m1 else 5):
                r(" " * TB2 + "! ......................................... ! .... ! ........! ........! .!")
            self.ln += 1 + (3 if m1 else 5)
            vervolg()
        r(" " * TB2 + LIJN75)
        # totalen
        tb0 = TB3 + 5
        if m2 == 1:
            h0 = h3 + h5 + h8 + u8
            r(" " * TB4 + "TOTAAL EXCL. BTW  !" + pu(P_TOT, h0))
        else:
            h0 = 0
            r(" " * TB4 + "TOTAAL EXCL. BTW  ! ........!")
        r(" " * tb0 + "-----------")
        self.ln += 3
        vervolg()
        b3 = 0.0
        for i9 in range(1, 10):
            b3 += round((T1[i9] + T4[i9] + T5[i9] + T7[i9]) * tab.btw[i9 - 1] + 1e-9, 2)
        if m1:
            b3 = 0
        if m2 != 1:
            r((" " * TB2 + "(Niet)afgewerkt-(Geen)waarborg-Faktuur").ljust(TB4) + "BTW               ! ........!")
            p10 = ki["P"][10]
            s = " " * TB2 + "Huur/Onderhoud" + (f"-Attest datum:{pu('##,##,##', p10)}" if p10 else "-Woning ouder dan 10 jr: J/N")
            r(tab_(s, tb0) + "-----------")
            self.ln += 2
        else:
            s = " " * TB2 + ("" if Wc[4] in (1, 7) else "NIET ") + "AFGEWERKT--"
            s += tab.naam(Wc[3]) if Wc[3] else "CD = 0        "
            r(tab_(s, TB4) + "BTW               !" + pu(P_TOT, b3))
            r(" " * tb0 + "-----------")
            self.ln += 2
        vervolg()
        t4 = b3 + h0 if m2 == 1 else 0
        if m2 != 1:
            r((" " * TB2 + "Betaald - Niet betaald").ljust(TB4) + "TOTAAL TE BETALEN ! ........!")
            r((" " * 15 + "reden : .....................").ljust(tb0) + "-----------")
            self.ln += 4
            vervolg()
            if U[2] == 78:
                r(" " * TB2 + "TOESTEL AFGEHAALD OP : ../../..")
        b1 = []
        for i, naam in ((1, "KAS"), (2, "CHEQUE"), (3, "BET. CHEQ"), (5, "Betaalkrt"), (6, "Sum Up")):
            if B6[i]:
                b1.append(naam)
        if B4:
            s = " " * (TB2 + 2) + " ".join(b1) + " Betaald : " + nb(round(B4, 2))
        else:
            s = " " * TB2 + ("Niet betaald" if m else "")
        r(tab_(s, TB4) + "TOTAAL            !" + pu(P_TOT, t4))
        self.ln += 1
        s6 = ki["S6"]
        k5 = int(K[5])
        if not (s6 <= 0 or Wc[6] == 9 or k5 in (4518, 15000, 4000)):
            r(" " * TB4 + "OPENSTAAND SALDO  !" + pu(P_TOT, s6))
            r(" " * tb0 + "-----------")
            t4 += s6
            self.ln += 1
            vervolg()
        if m and abs(B4 - t4) >= .5:
            r(" " * TB4 + "SALDO TE BETALEN  !" + pu(P_TOT, t4 - B4))
            r(" " * tb0 + "-----------")
            r("")
            r("")
            self.ln += 3
            vervolg()
        if m and not m1:
            s = " " * TB2 + f"FACTUURCD : {nb(Wc[6])}"
            if Wc[10] // 10:
                s = tab_(s, TB4 + 2) + "SITUATIEVERSLAG OPGEMAAKT"
            r(s)
        else:
            r((" " * 15 + "Handtekening technieker").ljust(55) + "Handtekening klient")
            r("")
            r("")
            r((" " * 15 + ".......................").ljust(55) + ".......................")
            self.ln += 4
            vervolg()
        r(" " * TB2 + LIJN75)
        r("")
        r((" " * 3 + "Firma DHOLLANDER A.").ljust(25) + "WERKBON " + (nb(W) if W else "....."))
        r(" " * TB2 + "St.-Pieterskaai 16 - 8000 BRUGGE - Tel.(050)31 80 56 - HR Brugge 75936")
        r(" " * TB2 + "Ondergetekende verklaart ontvangen te hebben de som van :")
        r((" " * TB2 + "Handtekening technieker,").ljust(62) + "............. ")
        r("\f")
        return self.r


# ------------------------------------------------------------------ lijsten (jobs 1, 2, 3, 7)
def lijst(tab, grp, a, j0, y3=2, kl0=0, bd1=0, ed1=99999999, y003=10, d2=0, t=0, datum=0, melding=None):
    rap = Rapport({1: "werkbons_afgewerkt", 2: "werkbons_niet_afgewerkt", 3: "werkbons_per_technieker",
                   7: "werkbons_op_datum"}[j0])
    s1 = False
    n = 0
    for i in range(int(a[18]), int(a[22]) + 1):
        if melding and i % 500 == 0:
            melding(i)
        wb = werkbon(i)
        if wb is None or wb["W_"][1][:1] in (".", "z", ""):
            continue
        Wc, U, K = wb["Wc"], wb["U"], wb["K"]
        if j0 in (1, 2) and y3 == 3 and K[5] != kl0:
            continue
        ki = None
        if y3 == 1:
            if K[5] == 0:
                continue
            ki = klant_info(wb)
            if ki["G1"] != "A":
                continue
        if j0 in (1, 2):
            if j0 == 1 and y003 != 10 and y003 != Wc[6]:
                continue
            if bd1:
                if not (bd1 <= _d8(U[1]) <= ed1) or _d8(U[2]) > ed1:
                    continue
        if j0 == 1 and Wc[4] != 1:
            continue
        if j0 != 1 and Wc[4] in (1, 8):
            continue
        if j0 in (3, 7) and (U[2] != d2 or t != Wc[7]):
            continue
        n += 1
        if j0 == 7:
            ki = ki or klant_info(wb)
            for regel in WerkbonDruk(tab, grp).maak(wb, ki):
                rap.p(regel) if regel != "\f" else rap.blad()
            continue
        if not s1:
            s1 = True
            if j0 == 1:
                rap.p(f"LIJST VAN AFGEWERKTE WERKBONS OP DATUM  : {nb(datum)}   FACTURATIECD : "
                      + ("ALLE" if y003 == 10 else nb(y003)))
            elif j0 == 2:
                rap.p(f"LIJST VAN NIET AFGEWERKTE WERKBONS OP DATUM :{nb(datum)}")
            else:
                rap.p("LIJST PER TECHNIEKER VAN DE GEPLANDE DEPANNAGES OP DATUM")
            rap.p("")
            if j0 == 1:
                rap.p(pu(P6280, "WRKB ", "DAT IN", "NAAM", "DAT AF"))
                rap.p("*" * 57)
            elif j0 == 2:
                rap.p(pu(P6290, "WRKB ", "DAT IN", "NAAM", "TOESTEL", "AARD DEPANNAGE", "DAT ?", "UUR?", "CD T ", "CD AF"))
                rap.p("*" * 132)
            else:
                rap.p(f" NAAM TECHNIEKER  : {tab.naam(t) if t else 'ONBEKEND'}"
                      + f"              DEPANNAGE DATUM : {nb(d2)}")
                rap.p("")
                rap.p(pu(P6310, "WRKB ", "DAT IN", "NAAM", "TOESTEL", "AARD DEPANAGE", "UUR?", "DUUR", "TEL"))
                rap.p(pu(P6320, "STRAAT + NR"))
                rap.p(pu(P6320, "GEMEENTE"))
                rap.p(pu(P6320, "ADRES OPSTELLING"))
                rap.p("*" * 121)
        W_ = wb["W_"]
        if j0 == 1:
            rap.p(pu(P6280, wb["W"], U[1], W_[1], U[2]))
        elif j0 == 2:
            rap.p(pu(P6290, wb["W"], U[1], W_[1][:25], W_[5][:25], W_[6][:25], U[2], U[4] / 100, Wc[7], Wc[4]))
            for i1 in (2, 3, 4):
                rap.p(pu(P6300, W_[i1]))
        else:
            u4 = U[4] / 100
            us = {81: "VM", 82: "NM", 88: " "}.get(u4, f"{u4:5.2f}")
            rap.p(pu(P6310, wb["W"], U[1], W_[1][:25], W_[5][:25], W_[6][:25], us, U[5], K[2]))
            for i1 in (2, 3, 4):
                rap.p(pu(P6320, W_[i1]))
    if n and j0 != 7:
        rap.blad()
    return rap, n


# ------------------------------------------------------------------ scherm
def _datum(t, rij, kol, tekst_, voorstel=""):
    while True:
        t.at(rij, kol, 50)
        v = t.getal(tekst_, 7, voorstel, leeg=0)
        if v in (0, "ESC"):
            return 0
        try:
            dt.date(2000 + v % 100 if v % 100 < 80 else 1900 + v % 100, v // 100 % 100, v // 10000)
            return v
        except ValueError:
            continue


def start(t, d):
    tab = Tabel()
    vandaag = int(dt.date.today().strftime("%d%m%y"))
    while True:
        t.cls()
        t.at(2, 20).p(" EURO  -  UITLISTEN WERKBONS - Y2K")
        t.at(8, 10).p("1 = DEPAGAS")
        t.at(9, 10).p("2 = ELECTR. WIT")
        t.at(10, 10).p("3 = ELECTR. BRUIN")
        t.at(11, 10).p("4 = ELECTR. VERWARMING")
        t.at(14, 10).p("0 = EINDE")
        t.at(16, 10)
        t1 = t.getal("WELKE JOB : ", 2)
        if t1 in (0, "ESC"):
            return
        if t1 not in GROEPEN:
            continue
        grp = GROEPEN[t1][1]
        while True:
            a = stuur(t1)
            t.cls()
            t.at(0, 10).p(f"LAATSTE WERKBONNR : {nb(a[21] - 1)}")
            t.at(0, 50).p(grp)
            t.box(5, 10, 12, 60)
            opties = ["1 = LIJST AFGEWERKTE WERKBONS", "2 = LIJST NIET AFGEWERKTE WERKBONS ",
                      "3 = LIJST AF TE WERKEN WERKBONS op DATUM per TECHNIEKER",
                      "4 = LIJST WERKBONS per TECHNIEKER", "5 = DAGPLANNING", "6 = WEEKPLANNING",
                      "7 = WERKBONS op DATUM per TECHNIEKER", "8 = WERKBON PER NR ", "9 = PRINTEN BLANCO WERKBONS"]
            for i, o in enumerate(opties):
                t.at(6 + i, 15).p(o)
            t.at(16, 15).p("0 = EINDE")
            t.at(20, 15)
            j0 = t.getal(" WELKE JOB : ", 2)
            if j0 in (0, "ESC"):
                break
            if j0 in (4, 5, 6, 9):
                druk_return(t, "NIET IN DEZE VERSIE" + (" (SCHRIJFT)" if j0 == 9 else ""), 21, 15)
                continue
            if j0 == 8:
                _job8(t, tab, grp)
                continue
            if j0 not in (1, 2, 3, 7):
                continue
            t.cls()
            keuze = kies_uitvoer(t, 1, 30)
            if keuze == 0:
                continue
            kw = {}
            if j0 in (1, 2):
                t.at(6, 10).p("LIJST " + ("(NIET) " if j0 == 2 else "") + "AFGEWERKTE WERKBONS")
                t.at(8, 10).p("3 = KLANT")
                t.at(9, 10).p("2 = ALLE KLANTEN")
                t.at(10, 10).p("1 = ALL-IN KLANTEN")
                t.at(12, 10)
                y3 = t.getal("0 = EINDE : ", 2)
                if y3 not in (1, 2, 3):
                    continue
                kw["y3"] = y3
                if y3 == 3:
                    t.at(13, 10)
                    kl0 = t.getal("GEEF KLANTNR : ", 6)
                    if not isinstance(kl0, int) or kl0 <= 0:
                        continue
                    kw["kl0"] = kl0
                t.at(15, 10).p("INGEVEN PERIODE")
                t.at(17, 10).p("2 = ALLE WERKBONS ")
                t.at(18, 10).p("1 = PERIODE")
                t.at(20, 10)
                y03 = t.getal("0 = EINDE : ", 2, "1")
                if y03 not in (1, 2):
                    continue
                if y03 == 1:
                    bd2 = _datum(t, 20, 10, "BEGINDATUM : ")
                    if not bd2:
                        continue
                    ed2 = _datum(t, 21, 10, "EINDDATUM  : ")
                    if not ed2 or _d8(ed2) < _d8(bd2):
                        continue
                    kw["bd1"], kw["ed1"] = _d8(bd2), _d8(ed2)
                if j0 == 1:
                    t.at(15, 40).p("INGEVEN FACTUURCD")
                    t.at(17, 40).p("10= ALLE CDS")
                    t.at(18, 40).p("0-9 = FACTUURCD")
                    t.at(20, 40)
                    y003 = t.getal("99 = EINDE : ", 3, "10")
                    if y003 == 99 or not isinstance(y003, int) or not 0 <= y003 <= 10:
                        continue
                    kw["y003"] = y003
            else:
                d2 = _datum(t, 20, 10, f"{nb(vandaag)} DATUM VOOR UITVOEREN DEPANNAGE : ", str(vandaag))
                if not d2:
                    continue
                for i in range(1, 50):
                    n = tab.naam(i)
                    if n and i < 50:
                        t.at(3 + (i - 1) % 15, 2 + ((i - 1) // 15) * 26, 26).p(f"{i:2d} {n}"[:25])
                t.at(21, 10)
                tt = t.getal("  TECHNIEKERNR. : ", 3, leeg=0)
                if not isinstance(tt, int):
                    continue
                kw["d2"], kw["t"] = d2, tt
            t.at(22, 10, 69).p("EVEN GEDULD ...")
            rap, n = lijst(tab, grp, a, j0, datum=vandaag,
                           melding=lambda i: t.at(22, 30, 20).p(f"WERKBON {i}"), **kw)
            t.at(22, 10, 69)
            if not n:
                druk_return(t, "GEEN WERKBONS GEVONDEN", 21, 10)
                continue
            lever_af(t, rap, keuze)


def _job8(t, tab, grp):
    t.cls()
    t.at(0, 10).p("PRINTEN WERKBON")
    keuze = kies_uitvoer(t, 1, 30)
    if keuze == 0:
        return
    while True:
        t.at(10, 10, 70)
        w0 = t.getal("GEEF WERKBONNR (0=EINDE) : ", 6)
        if w0 in (0, "ESC") or not isinstance(w0, int):
            return
        if w0 < 0 or w0 > 39990:
            continue
        wb = werkbon(w0)
        if wb is None or wb["W_"][1][:1] in (".", "z", ""):
            t.at(21, 10, 69).p(f"WERKBON {w0} BESTAAT NIET")
            continue
        rap = Rapport(f"werkbon_{w0}", archief=("WRKBON", f"WRK{int(w0):05d}"))
        for regel in WerkbonDruk(tab, grp).maak(wb, klant_info(wb)):
            rap.p(regel) if regel != "\f" else rap.blad()
        lever_af(t, rap, keuze)
        t.at(21, 10, 69)
