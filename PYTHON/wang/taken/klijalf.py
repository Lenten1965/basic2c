"""
Taak 8 - KLANTLIJST (KLIJALF, "alfalijst met klanten - Alain", D52 nr 12, 22/08/84).

Alle jobs zoals global5 (KLIJALF.TXT):
  1 = ALLE KLANTEN (1170-2480): selectie soort klient / postnr of naam / beroep / artikelcodes, lijst met
      kop (1470-1500), nieuw blad na 55 klanten en daarna telkens na 54 (7590: FF + 3 lege regels)
  2 = ABONN. DEPAGAS (1320, 2240): alle / niet geschrapte / geschrapte abonnees (klantnr < 4499)
  3 = PER KLANTNR (2500): klant per klant, 4 regels, nieuw blad na 57 regels
  4 = NUM. LIJST: zoals 1, op klantnummer (soort 4 = vanaf 4500)
  5 = SLECHTE BETALERS (4030-4550): betaalcode 6-9 of > 15, in drie groepen (KL SIEM / KL DEPAGAS / rest)
  6 = 1 KLANT PER BTWNR/TELNR (2820-3910): alle klantnrs met hetzelfde BTW- of telefoonnummer, met of
      zonder factuurdetails over een periode (uitgaande facturen, 7280-8360)
  7 = ALLE KLANTEN EXPORT (8380): CSV met de kolommen van global5.
      AFWIJKING op vraag van Alain (16-12-2026): job 7 heeft dezelfde selectie als job 1.
De keuze van de printer gebeurt zoals in de andere omgezette programma's per job (scherm/bestand/printer).
Kleine afwijking: in jobs 3 en 6 drukt global5 het BTW-nummer (S$) af zoals het van een vorige klant was
blijven staan; hier staat het BTW-nummer van de klant zelf.
Gegevens (alleen lezen): EXPORT\\uit\\klanten.csv, EXPORT\\KLANTEN.TSV (K, ruwe adreslijnen),
EXPORT\\KLANTCIJ.TSV (codes C1-C8, S1/S2), EXPORT\\KLANTEXT.TSV (e-mail, gsm), EXPORT\\uit\\facturen_uit.csv.
"""
import csv
import io
import os
from decimal import Decimal, InvalidOperation

from .. import data as datamod
from ..gemeen import Rapport, kies_uitvoer, lever_af, pu, pus
from ..prijzen import E0, wround
from ..scherm import wnum

JOBS = ["ALLE KLANTEN", "ABONN. DEPAGAS", "PER KLANTNR", "NUM. LIJST", "SLECHTE BETALERS",
        "1 KLANT PER BTWNR/TELNR", "ALLE KLANTEN EXPORT"]
IMG = ("    #####.#########!########################## ########################## #####################!#########"
       "!-##,###,###.##!-##,###,###.##!-##,###,###.##")                                          # 2400
IMG_SB = "#####.######  #########################  #########################  ####################  ##  -##,###,###.## ########"  # 4420
IMG_BT = ("##### ########################## ########################## #####################!##############"
          "!###,###,###,###!-##,###,###.##!-##,###,###.##!-##,###,###.##")                        # 3170
P2 = (" ######!######!   #####! #,###,###.##! #! #,###,###.##! #! #,###,###.##! #! ###,###.##!  ###.##"
      "! #,###,###.##! ##!-#,###,###.##!#######! #!-#,###,###.##")
P3 = (" ######!######!KN #####!-#,###,###.##! #!-#,###,###.##! #!-#,###,###.##! #!-###,###.##! -###.##"
      "!-#,###,###.##! ##!-#,###,###.##!#######! #!-#,###,###.##")
L0 = "-" * 62
MT = "€"  # MT$=HEX(80)


def tab(s, n):
    """PRINT ...;TAB(n): aanvullen tot kolom n."""
    return s.ljust(n) if len(s) < n else s


def zone(s):
    """PRINT ..., : naar de volgende zone van 16 kolommen."""
    return s.ljust((len(s) // 16 + 1) * 16)


def codes(k):
    """K (bv. '1.0506') -> (K, soort K2, beroep B01, artikelcodes [..])."""
    try:
        dk = Decimal(k)
    except (InvalidOperation, TypeError):
        return 0.0, 0, 0, []
    frac = str(dk - int(dk))[2:] if dk != int(dk) else ""
    frac = (frac + "00000000")[:8]
    return float(dk), int(frac[0]), int(frac[1]), [int(c) for c in frac[2:] if c != "0"]


def _f(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def _i(x):
    try:
        return int(float(x))
    except (TypeError, ValueError):
        return 0


_CACHE = {}


def _tsv(naam):
    pad = os.path.join(datamod.EXPORT, naam)
    try:
        st = os.stat(pad).st_mtime_ns
    except OSError:
        return {}
    c = _CACHE.get(naam)
    if c and c[0] == st:
        return c[1]
    uit = {}
    with open(pad, encoding="latin-1") as f:
        kop = f.readline().rstrip("\r\n").split("\t")
        for regel in f:
            r = dict(zip(kop, regel.rstrip("\r\n").split("\t")))
            try:
                uit[int(r["NR"])] = r
            except (KeyError, ValueError):
                pass
    _CACHE[naam] = (st, uit)
    return uit


class Klant:
    """De velden van KLIJALF: K, N$(1..4), S(), S1(), C(), P()."""

    def __init__(self, nr, kl, cij, ext):
        self.nr = nr
        self.ks = kl.get("K", str(nr))
        self.K, self.K2, self.B01, self.art = codes(self.ks)
        if not self.K:
            self.K = float(nr)
        self.n1 = kl["naam"]
        self.n2 = kl.get("STRAAT_RUW") or f"{kl['straat']} {kl['huisnr']}".strip()
        self.n3 = kl.get("STAD_RUW") or kl["postcode_gemeente"]
        self.n4 = kl.get("adres_opstelling", "")
        self.s1 = _i(cij.get("S1"))
        self.s2 = _i(cij.get("S2"))
        self.omz_vr = _f(kl["cumul_vorig_jaar"])   # S1(3) (euro, zoals 7210)
        self.omz_lp = _f(kl["cumul_lopend_jaar"])  # S1(4)
        self.saldo = _f(kl["saldo"])               # S1(6)
        self.C = [0] + [_i(cij.get(f"C{i}")) for i in range(1, 9)]
        self.p1 = _i(cij.get("P1"))
        self.p3 = _i(cij.get("P3"))
        self.email = (ext or {}).get("EMAIL", "")
        self.gsm = _i((ext or {}).get("S01_1"))
        self.telefoon = kl["telefoon"]

    def btw(self):
        """1932: S$ = "BE" + CONVERT INT(C(6)/10)*10^9+S(1) TO (#,###,###,###)."""
        if self.s1 == 0:
            return ""
        if self.s1 == 999999922:
            return "IN AANVRAAG"
        return "BE" + pu("#,###,###,###", (self.C[6] // 10) * 10 ** 9 + self.s1)


def klanten(d):
    kl, cij, ext = d.klanten(), _tsv("KLANTCIJ.TSV"), _tsv("KLANTEXT.TSV")
    uit = []
    for nr, k in kl.items():
        if not k["naam"].strip() or k["naam"].startswith("z"):  # 1850: geschrapt
            continue
        uit.append(Klant(nr, k, cij.get(nr, {}), ext.get(nr)))
    return uit


def op_naam(lijst):
    """KLIKEY, naamsleutels: de naam zonder spaties (10 tekens), dan het klantnr."""
    return sorted(lijst, key=lambda k: (k.n1.replace(" ", "")[:10], k.nr))


def op_postnr(lijst):
    return sorted(lijst, key=lambda k: (k.n3[:4], k.n1.replace(" ", "")[:10], k.nr))


def past(k, p, c, b0, art):
    """2010-2200 (jobs 1 en 4)."""
    k2 = k.K2
    if c in (4, 5):
        return k2 == 1
    if c == 7:
        return k2 == 7
    if c == 8:
        return k2 == 3
    if c == 9:
        return k2 == 9
    if c == 2 and k2 not in (5, 6) or c == 3 and k2 != 5 or c == 6 and k2 != 2:
        return False
    if b0 == 0 and not art:
        return True
    if not art and b0 == k.B01:
        return True
    p0 = any(a in k.art for a in art)
    return p0 and (b0 == 0 or b0 == k.B01)


class Blad:
    """Rapport met de bladcontrole van KLIJALF (7590): na BLN01 regels FF + 3 lege regels, BLN01=57, BLN02=3."""

    def __init__(self, naam, bln01=55):
        self.rap = Rapport(naam, liggend=True)  # LS01$=" /LC"
        self.rap.csv = []  # dezelfde lijst voor 3=EXCEL (Alain 17-12-2026)
        self.bln01, self.bln02 = bln01, 0

    def rij(self, *waarden):
        self.rap.csv.append(list(waarden))

    def p(self, s=""):
        self.rap.p(s)

    def controle(self, n=1):
        self.bln02 += n
        if self.bln02 >= self.bln01:
            self.rap.blad()
            for _ in range(3):
                self.rap.p("")
            self.bln01, self.bln02 = 57, 3


# ---------------------------------------------------------------------------------- menu (1030-1150)
def start(t, d):
    while True:
        t.cls()
        for i in range(7, 0, -1):
            t.at(7 - i, 0).p(i, "= ", JOBS[i - 1])
        t.at(8, 0).p(" 0 = EINDE")
        t.at(8, 35)
        p = t.getal("WELKE JOB : ", 2)
        if p in (0, "ESC"):
            return
        if not isinstance(p, int) or not 1 <= p <= 7:
            continue
        if p == 2:
            abonnees(t, d)
        elif p == 3:
            per_klantnr(t, d)
        elif p == 5:
            slechte_betalers(t, d)
        elif p == 6:
            per_btw_tel(t, d)
        elif p == 7:
            export(t, d)
        else:
            alle(t, d, p)


def selectie(t, p, export_=False):
    """1190-1400. Geeft (c, c0, b0, art) of None (terug naar het menu)."""
    t.cls()
    t.at(2, 10).p(JOBS[p - 1])
    t.at(5, 0, 80).p("SOORT KLIENT")
    t.at(5, 30).p("BEROEP")
    t.at(5, 60).p("ARTIKELS")
    rijen = [("ALLE KLIENTEN = 1", "PARTICULIER   = 1", "INDOLEC       = 1"),
             ("KL DH+SIEMENS = 2", "PARTICUL VIP  = 2", "BRUIN+SOLO    = 2"),
             ("KL DHOLLANDER = 3", "ELECTRICIEN   = 3", "KLEIN MAT     = 3"),
             ("BUITENL. BTW  = 4", "KEUKENHANDEL  = 4", "INBOUWMAT     = 4"),
             ("KL SIEM       = 5", "INDUSTRIE     = 5", "INDUSTR/INSTAL= 5"),
             ("KL DEPAGAS    = 6", "INSTALLAT CV  = 6", "VERWARM/WV    = 6"),
             ("HUUR DHOLL    = 7", "LOODGIETER    = 7", "GASTOESTELL   = 7"),
             ("HUUR DEPAGAS  = 8", "BNI KLANT(SAM)= 8", "DHOLL KNOKKE  = 8"),
             ("KL EBES PERS  = 9", "ARCHITECT     = 9", "ONDERD GAS    = 9")]
    for i, (a, b, c) in enumerate(rijen):
        t.at(7 + i, 0).p(a)
        t.at(7 + i, 30).p(b)
        t.at(7 + i, 60).p(c)
    t.at(17, 0).p("EINDE         =99")
    t.at(17, 30).p("EINDE         =99")
    t.at(17, 60).p("EINDE         =99")
    while True:
        while True:  # 1240
            t.at(20, 0, 80)
            c = t.getal("KEUZE SOORT KLIENT: ", 3)
            if c in (99, "ESC"):
                return None
            if isinstance(c, int) and 1 <= c <= 9:
                break
        c0 = 1
        if p != 4:
            while True:  # 1270
                t.at(21, 0, 80)
                c0 = t.getal("Per POSTNR = 2 / Op NAAM = 1 / EINDE =0 : ", 2)
                if c0 in (0, 1, 2, "ESC"):
                    break
            if c0 in (0, "ESC"):
                t.at(21, 0, 80)
                continue
        break
    b0, art = 0, []
    if c == 6:  # 1290 -> 1320: soort 6 vraagt welke abonnees (en wordt dan 1, 2 of 3)
        c = vraag_abonnees(t)
        if c is None:
            return None
        return c, 1, 0, []
    if c in (1, 2, 3):
        t.at(20, 0, 160)
        b0 = t.getal("BEROEP CODE / 0=ALLE / 99=EINDE ", 3, "", leeg=0)
        if b0 in (99, "ESC"):
            return None
        t.at(20, 0, 240).p("ARTIKELCODE / 0=ALLE / 99=EINDE / MAX 6 ART CD")
        for a0 in range(1, 7):
            t.at(21, a0 * 8)
            a = t.getal(None, 3, "", leeg=0)
            if a == "ESC":
                return None
            if a in (0, 99):
                break
            art.append(a)
    return c, c0, b0, art


def vraag_abonnees(t):
    while True:  # 1320
        t.at(20, 0, 240)
        c = t.getal("ALLE ABB =1 / NIET GESCHRAPTE ABB =2 / GESCHRAPTE ABB =3 / EINDE =0 : ", 2)
        if c in (0, "ESC"):
            return None
        if c in (1, 2, 3):
            return c


def kop(b, p, c, b0, art):
    """1470-1500."""
    a = list(art) + [0] * (6 - len(art))
    s = tab(tab(tab("LIJST P:" + wnum(p), 17) + "CODE C:" + wnum(c), 44) + "BEROEP:" + wnum(b0), 71)
    s = tab(s + "ART:" + "".join(wnum(x) for x in a[:6]), 103) + "*=MET VERKGR FILE"
    b.p(s)
    b.p(L0 + L0 + L0[:26])
    b.p(pu(IMG, "KLIENTNR", "NAAM", "ADRES", "GEMEENTE", "TEL NR", MT + "   OMZ VR JR", MT + "   OMZ LP JR",
           MT + "      SALDO"))
    b.p(L0 + L0 + L0[:26])
    b.p("")


def regel(k):
    """2320-2330."""
    n3 = k.n3[:21].ljust(21)
    if int(k.K) > 4500 and k.C[7] == 1:
        n3 = n3[:19] + "*" + n3[20:]
    return pu(IMG, k.K, k.n1, k.n2, n3, k.s2, k.omz_vr, k.omz_lp, k.saldo)


def lijst_druk(t, naam, p, c, b0, art, rij):
    keuze = kies_uitvoer(t, 0, 40)
    if keuze == 0:
        return
    b = Blad(naam)
    kop(b, p, c, b0, art)
    b.rij(*["KLIENTNR", "NAAM", "ADRES", "GEMEENTE", "TEL NR", "OMZ VR JR", "OMZ LP JR", "SALDO"])
    for k in rij:
        b.p(regel(k))
        b.rij(int(k.K), k.n1, " ".join(k.n2.split()), k.n3, k.s2, k.omz_vr, k.omz_lp, k.saldo)
        b.controle()
    b.rap.blad()  # 2460 PRINT HEX(0C)
    lever_af(t, b.rap, keuze)


def alle(t, d, p):
    """Jobs 1 en 4."""
    sel = selectie(t, p)
    if sel is None:
        return
    c, c0, b0, art = sel
    t.cls()
    lijst = klanten(d)
    if p == 4:
        i0 = 4500 if c == 4 else 1
        rij = sorted((k for k in lijst if i0 <= k.nr <= 19999 and past(k, p, c, b0, art)), key=lambda k: k.nr)
    else:
        rij = [k for k in (op_postnr(lijst) if c0 == 2 else op_naam(lijst)) if past(k, p, c, b0, art)]
    lijst_druk(t, "klantlijst", p, c, b0, art, rij)


def abonnees(t, d):
    """Job 2: 1320, 2240-2290."""
    t.cls()
    c = vraag_abonnees(t)
    if c is None:
        return
    rij = []
    for k in op_naam(klanten(d)):
        if int(k.K) >= 4499:
            continue
        heeft_dec = k.K != int(k.K)
        if c == 2 and not heeft_dec or c == 3 and heeft_dec:
            continue
        rij.append(k)
    lijst_druk(t, "abonnees_depagas", 2, c, 0, [], rij)


# ---------------------------------------------------------------------------------- job 3 (2500)
def per_klantnr(t, d):
    keuze = kies_uitvoer(t, 0, 40)
    if keuze == 0:
        return
    b = Blad("klanten_per_nr", 57)
    b.rij("KLIENTNR", "NAAM", "ADRES", "GEMEENTE", "BTW NR", "TEL NR", "OMZET LJ")
    kl, cij, ext = d.klanten(), _tsv("KLANTCIJ.TSV"), _tsv("KLANTEXT.TSV")
    while True:
        t.at(20, 10, 60)
        k1 = t.getal("KLIENTNR (0=EINDE) : ", 6)
        if k1 in (0, "ESC"):
            break
        if not isinstance(k1, (int, float)) or int(k1) not in kl:
            t.at(21, 10, 60).p("KLANT NIET GEVONDEN")
            continue
        nr = int(k1)
        k = Klant(nr, kl[nr], cij.get(nr, {}), ext.get(nr))
        t.at(21, 10, 60).p(k.n1[:40])
        b.p(tab(zone(wnum(k.K)) + k.n1, 50) + "BTW NR:" + k.btw())            # 2740
        b.p(tab(zone("") + k.n2, 50) + "TEL NR:" + wnum(k.s2))
        b.p(zone(tab(zone("") + k.n3, 50) + "OMZET LJ:") + pu("-###.###.##", k.omz_lp))
        b.p("")
        b.rij(int(k.K), k.n1, " ".join(k.n2.split()), k.n3, k.btw(), k.s2, k.omz_lp)
        b.bln02 += 4
        if b.bln02 >= b.bln01:
            b.rap.blad()
            b.bln02 = 0
    if b.rap.regels:
        b.rap.blad()
        lever_af(t, b.rap, keuze)


# ---------------------------------------------------------------------------------- job 5 (4030)
def slechte_betalers(t, d):
    groepen = ([], [], [])
    for k in op_naam(klanten(d)):
        c3 = k.C[3]
        if c3 in (6, 7, 8, 9) or c3 > 15:
            groepen[0 if k.K2 == 5 else (1 if k.K2 == 2 else 2)].append(k)
    keuze = kies_uitvoer(t, 0, 40)
    if keuze == 0:
        return
    # global5 drukt elke groep zonder bladcontrole af (enkel een FF per groep). Een groep van meer dan een
    # blad werd daardoor in WANGprint kleiner afgedrukt: hier na 55 regels een nieuw blad met de kop opnieuw
    # (afwijking, vraag Alain 17-12-2026).
    b = Blad("slechte_betalers")
    b.rij("GROEP", "KLIENTNR", "NAAM", "ADRES", "STAD", "CD", "SALDO", "LST FA")

    def hoofding():  # 4520
        b.p("KLANTEN - ALAIN ")
        b.p("")
        b.p("")
        b.p("6=DOSSIER BIJ ADVOCAAT - 7=ADRES VERKEERD - 8=KL BESTAAT NIET - 9=FALING - 16=ALLEEN KONTANT - "
            "17=MOELIJKE KL - 18=WEIGERT BETALING - 19=AFBETALINGSPLAN")
        b.p("")
        b.p(pu(IMG_SB, "KLIENTNR", "NAAM", "ADRES", "STAD", "CD", "SALDO", "LST FA"))
        b.p("")
        b.bln01, b.bln02 = 55, 7

    for g, rij in enumerate(groepen):
        hoofding()
        for k in rij:
            if b.bln02 >= b.bln01:
                b.rap.blad()
                hoofding()
            b.p(pu(IMG_SB, k.K, k.n1, k.n2, k.n3, k.C[3], k.saldo, k.p3))
            b.rij(("KL SIEM", "KL DEPAGAS", "ANDERE")[g], int(k.K), k.n1, " ".join(k.n2.split()), k.n3, k.C[3],
                  k.saldo, k.p3)
            b.bln02 += 1
        b.rap.blad()
    lever_af(t, b.rap, keuze)


# ---------------------------------------------------------------------------------- job 6 (2820)
def _ddmmjj_ok(n):
    """7060 CONTROLE OP DATUM."""
    j, dd, mm = n % 100, n // 10 ** 4, (n // 100) % 100
    if not 1 <= mm <= 12:
        return False
    m = [31, 29 if j % 4 == 0 else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return 1 <= dd <= m[mm - 1]


def _jjjjmmdd(n):
    """7150 + 3050: DDMMJJ -> JJJJMMDD (JJ < 80 = 20xx)."""
    j = n % 100
    return (2000 + j if j < 80 else 1900 + j) * 10 ** 4 + (n // 100 % 100) * 100 + n // 10 ** 4


def _ddmmjjjj(n):
    j = n % 100
    return (n // 100) * 10 ** 4 + (2000 + j if j < 80 else 1900 + j)


def _facturen():
    pad = os.path.join(datamod.UIT, "facturen_uit.csv")
    st = os.stat(pad).st_mtime_ns
    c = _CACHE.get("facturen_uit")
    if c and c[0] == st:
        return c[1]
    uit = {}
    with open(pad, encoding="utf-8") as f:
        for r in csv.DictReader(f):
            uit[int(r["factuurnr"])] = r
    _CACHE["facturen_uit"] = (st, uit)
    return uit


def _iso_ddmmjj(s):
    try:
        j, m, dd = s.split("-")
        return int(dd) * 10 ** 4 + int(m) * 100 + int(j) % 100
    except ValueError:
        return 0


def per_btw_tel(t, d):
    t.cls()
    t.at(0, 10).p("OVERZICHT VAN 1 KLANT MET VERSCHILLENDE KLANTNRS - VIA TELNR OF BTWNR")
    while True:  # 2870
        t.at(14, 10, 60).p("GEEF B+BTWNR / T+TELNR (0=EINDE) : ")
        s = t.invoer(None, 12).strip()
        if s in ("0", "ESC", ""):
            return
        soort = s[:1].upper()
        if soort not in ("T", "B"):
            continue
        try:
            s1 = int(s[1:])
        except ValueError:
            continue
        if soort == "B":
            if s1 % 100 != 97 - (s1 // 100) % 97:  # 3990 TEST BTWNR
                t.at(21, 1).p("BTW NR ONJUIST")
                continue
            t.at(21, 1, 20)
        while True:  # 2910
            t.at(15, 10, 60)
            s2 = t.getal("MET FACTUURDETAILS=2 / NEE=1 / EINDE=0 : ", 2)
            if s2 in (0, "ESC"):
                break
            if s2 not in (1, 2):
                continue
            d4 = d5 = bj = d7 = d8 = 0
            if s2 == 2:
                per = _periode(t)
                if per is None:
                    continue
                d7, d8 = per
                d4, d5 = _jjjjmmdd(d7), _jjjjmmdd(d8)
            else:
                t.at(17, 10, 70)
                bj = t.getal("GEEF BOEKJAAR (JJJJ / 0=EINDE): ", 4)
                if bj in (0, "ESC"):
                    continue
            _druk_btw_tel(t, d, s1, s2, bj, d7, d8, d4, d5)
            return
        t.at(15, 10, 60)


def _periode(t):
    while True:
        t.at(17, 10, 70).p("GEEF BEGIN & EINDDATUM (DDMMJJ) : ")
        while True:  # 2950
            t.at(17, 45, 10)
            d7 = t.getal(None, 6, "", leeg=0)
            if d7 in (0, "ESC"):
                return None
            if isinstance(d7, int) and _ddmmjj_ok(d7):
                break
        while True:  # 2990
            t.at(17, 55, 10)
            d8 = t.getal(None, 6, "", leeg=0)
            if d8 in (0, "ESC"):
                d8 = None
                break
            if isinstance(d8, int) and _ddmmjj_ok(d8):
                break
        if d8 is None:
            continue
        if _jjjjmmdd(d8) < _jjjjmmdd(d7):
            continue
        return d7, d8


def _druk_btw_tel(t, d, s1, s2, bj, d7, d8, d4, d5):
    keuze = kies_uitvoer(t, 0, 40)
    if keuze == 0:
        return
    b = Blad("klant_btw_tel")
    if s2 == 1:  # 3160
        b.p("")
        b.p(" " * 10 + "BOEKJAAR : " + wnum(bj))
        b.p("")
        b.p(pu(IMG_BT, "KLNR", "NAAM", "ADRES", "GEMEENTE", "TEL NR", "BTW NR", "OMZ VOR JR", "OMZ LOP JR", "SALDO"))
    else:
        b.p("")
        b.p(" " * 10 + "PERIODE : " + pu("##,##,####", _ddmmjjjj(d7)) + " TOT " + pu("##,##,####", _ddmmjjjj(d8)))
        b.p("")
        b.p(pus(IMG_BT, "KLNR", "NAAM", "ADRES", "GEMEENTE", "TEL NR", "BTW NR"))
    b.p(L0 + L0 + L0[:25])
    b.rij("KLNR", "NAAM", "ADRES", "GEMEENTE", "TEL NR", "BTW NR", "OMZ VOR JR", "OMZ LOP JR", "SALDO", "DATUM",
          "FACTNR", "GOED 1", "C", "GOED 2", "C", "GOED 3", "C", "BTW", "TOT FACT", "C", "FACT SALDO", "BET DAT", "C")
    tot = {"T11": 0.0, "T12": 0.0, "T13": 0.0, "T14": 0.0, "T15": 0.0, "T16": 0.0, "T17": 0.0, "S": 0.0}
    t18 = t19 = t20 = 0.0
    h0 = 0
    for k in sorted(klanten(d), key=lambda k: k.nr):  # KLIKEY: de nummersleutels
        if s1 not in (k.s1, k.s2) or k.nr > 19999:
            continue
        t.at(21, 50, 30).p(k.K, " ", str(s1))
        if h0 == 0:  # 3460
            if s2 == 1:
                b.p(pu(IMG_BT, int(k.K), k.n1, k.n2, k.n3, k.s2, k.btw(), k.omz_vr, k.omz_lp, k.saldo))
            else:
                b.p(pus(IMG_BT, int(k.K), k.n1, k.n2, k.n3, k.s2, k.btw()))
            b.rij(int(k.K), k.n1, " ".join(k.n2.split()), k.n3, k.s2, k.btw(), k.omz_vr, k.omz_lp, k.saldo)
            b.p("")
            t18, t19, t20 = t18 + k.omz_vr, t19 + k.omz_lp, t20 + k.saldo
            b.controle(2)
        if s2 == 1:
            continue
        if h0 == 0:  # 3590-3690
            h0 = 1
            if b.bln02 + 2 >= b.bln01:
                b.rap.blad()
                for _ in range(3):
                    b.p("")
                b.bln01, b.bln02 = 57, 3
            b.p(pu(P2, "Klnr", "Datum", "Factnr", "Goed", "C", "Goed", "C", "Goed", "C", " BTW", " Tax", "Tot Fact", "C",
                   "Saldo", "Bet dat", "C", "Tot Saldo"))
            b.p("")
            b.bln02 += 2
        _factuurgeg(d, b, k, d4, d5, tot)
    if b.bln02 + 3 > b.bln01:  # 3820
        b.rap.blad()
    b.p("")
    if s2 == 1:
        b.p(pu(IMG_BT, " ", "TOTAAL", " ", " ", " ", " ", t18, t19, t20))
    else:
        b.p(pu(P2, "TOTAAL", " ", " ", tot["T11"], " ", tot["T12"], " ", tot["T13"], " ", tot["T14"], tot["T15"],
               tot["T16"], " ", tot["T17"], " ", " ", tot["S"]))
    b.rap.blad()
    lever_af(t, b.rap, keuze)


def _factuurgeg(d, b, k, d4, d5, tot):
    """7280 OPHALEN FACTUURGEG: de facturen van de klant (ketting vanaf P(1)) binnen de periode."""
    if k.p1 == 0:
        return
    fac = _facturen()
    t1 = t2 = t3 = t4 = t6 = t7 = 0.0
    f1, gezien = k.p1, set()
    while f1 and f1 not in gezien:
        gezien.add(f1)
        f = fac.get(f1)
        if f is None or int(f["klantnr"]) != int(k.K):
            break  # 7370: FAKTUUR BEHOORT NIET AAN DEZE KLIENT
        f2 = _iso_ddmmjj(f["datum"])
        f02 = _jjjjmmdd(f2)
        if d4 <= f02 <= d5:
            euro = f["munt"] == "EUR"
            e6 = 2 if euro else 0
            basis = [_f(x) for x in f["basis_per_btwcode"].strip("[]").split(",")]
            saldo = _f(f["saldo"])
            if not euro:  # 7760 BFR -> EURO
                basis = [wround(v / E0, 2) for v in basis]
                saldo = wround(saldo / E0, 2)
            cds = [int(x) for x in f["btwcodes"].strip("[]").split(",")]
            c4 = int(f["verkoopcode"]) or 28
            c5 = int(f["betaalcode"])
            b9 = 1 if f02 // 100 >= 199601 else 2  # 7180
            x5 = 0.0
            for v, c in zip(basis, cds):
                if c:
                    x5 += wround(v * d.btw[(b9 - 1) * 10 + c - 1], e6)
            x06 = sum(basis) + x5
            t1, t2, t3, t4, t6, t7 = t1 + basis[0], t2 + basis[1], t3 + basis[2], t4 + x5, t6 + x06, t7 + saldo
            tot["S"] += saldo
            for key, v in (("T11", basis[0]), ("T12", basis[1]), ("T13", basis[2]), ("T14", x5), ("T16", x06),
                           ("T17", saldo)):
                tot[key] += v
            img = P2 if sum(basis) > 0 else P3
            b.p(pu(img, int(f["klantnr"]), f2, int(f["factuurnr"]), basis[0], cds[0], basis[1], cds[1], basis[2],
                   cds[2], x5, " ", x06, c4, saldo, _iso_ddmmjj(f["betaaldatum"]), c5, tot["S"]))
            b.rij(int(f["klantnr"]), "", "", "", "", "", "", "", "", f["datum"], int(f["factuurnr"]), basis[0],
                  cds[0], basis[1], cds[1], basis[2], cds[2], x5, x06, c4, saldo, f["betaaldatum"], c5)
            b.controle()
        f1 = int(f["volgende_factuur_klant"])
    b.p(pu(P2, " ", " ", " ", t1, " ", t2, " ", t3, " ", t4, 0, t6, " ", t7, " ", " ", tot["S"]))  # 7520
    b.controle()


# ---------------------------------------------------------------------------------- job 7 (8380)
def export(t, d):
    """8380 met de selectie van job 1 (afwijking op vraag van Alain). CSV met de kolommen van 8440."""
    sel = selectie(t, 7)
    if sel is None:
        return
    c, c0, b0, art = sel
    lijst = klanten(d)
    rij = [k for k in (op_postnr(lijst) if c0 == 2 else op_naam(lijst)) if past(k, 1, c, b0, art)]
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(["KLNR", "NAAM", "ADRES", "GEMEENTE", "ADRES OPSTELLING", "BTWNR", "TEL NR", "GSM NR", "OMZ VR JR E",
                "OMZ LP JR E", "SALDO     E", "E-MAIL ADRES", "C3", "CD"])
    for k in rij:
        bt1 = 0  # 8512
        if k.K >= 4500:
            bt1 = 1 if int(round((k.K % 1) * 10, 6)) == 1 else 2
        n4 = "." if bt1 == 1 else (k.n4 or ".")
        if bt1 == 1:
            s = k.n4
        else:
            s = k.btw()
        w.writerow([int(k.K), k.n1, " ".join(k.n2.split()), k.n3[:29], n4, s, k.telefoon, f"0{k.gsm}" if k.gsm else "",
                    f"{k.omz_vr:.2f}".replace(".", ","), f"{k.omz_lp:.2f}".replace(".", ","),
                    f"{k.saldo:.2f}".replace(".", ","), k.email, k.C[3], 0 if k.K == int(k.K) else 1])
    rap = Rapport("klanten_export")
    rap.p(f"{len(rij)} klanten")
    lever_af(t, rap, 2, "csv", buf.getvalue())
