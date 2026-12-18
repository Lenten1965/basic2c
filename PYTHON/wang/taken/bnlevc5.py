"""
Taak 15 - MAKEN LEVERINGSBONS (BNLEVC5, D52, "LEVERINGSBONS EURO - ALAIN").

WERKKOPIE: de bon, de betalingen (kasboek), de tellers van het stuurbestand en de klantverwijzing gaan
naar PYTHON\\werkkopie\\bons (zie bonwerk.py), de stock naar PYTHON\\werkkopie\\lijsten. De Wang-platters
worden NIET gewijzigd. De bon wordt afgedrukt naar een printer van deze pc (standaard 6 = PDF).

Verloop zoals in BNLEVC5:
  afdeling (6200)  ->  klant: naam/adres/nr/tel/btw, 99999 = geen klant (nieuwe gegevens), 4499 = kasverkoop
  -> "bestelling van" (1355)  ->  bonlijnen (1515-3410): typenr, lijst/lijn of /tekst, aantal,
     prijs C(coëfficiënt) / P(prijsnr) / bedrag (xx/ = BTW inbegrepen) / F = fout, BTW-code,
     recupel bij /-artikels, "PRIJS TE LAAG"-controle; 0 = bon afsluiten
  -> kortingen (3570), totalen, recupellijn, facturatiecode, betalingen (max. 4), leveringsgegevens,
     afhaler  ->  afdruk (1380-1500, 3230-3280, 4145-4830)  ->  wegschrijven (4860-5145).
Niet omgezet: wit/bruincode (Wxxx) bij /-artikels, Electrabel-vraag (stond al uit), muisklik,
VFU/Epson, extra kopies (BONCOPY0), afsluiten kasverkopen (KASVERK0), depannageklant aanmaken
(de gegevens van een nieuwe klant staan alleen op de bon).
"""
import datetime as dt

from .. import qrbetaling, artindex, bonwerk, config
from ..data import Gelijktijdig, s4_plus, sleutel
from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu
from ..prijzen import Rekenaar, artikel_codes, wround
from . import zkart as ZK
from . import zoekkl5 as Z5
from .zkart4 import _verkoopfile

AFDELINGEN = {2: "T2AFILE", 3: "T3AFILE", 4: "WEKLIENT", 5: "KLIENTD", 6: "T1GFILE"}
BETAAL = ["CONTANT", "CHEQUE", "BET.CHEQ", ".", "Betaalkrt", "Sum Up", "QR CODE"]  # 7 = QR CODE (Alain, 15-12-2026)
FACT = ["Wachten", "Te factureren", "Project", "Waarborg", "-", "Foutief", "Wordt afgeh.",
        "Bon znd fact", "Spec. factuur", "Gefactureerd"]
AFHAAL = ["    ", "Wordt Nu afgehaald", "Klaar zetten", "Te leveren", "Opbellen indien binnen",
          "Leveren op afroep", "Te plaatsen ", "Wordt afgehaald", " ", " "]
P1_ = "     ####! ############################################! ##,###.##! ##,###.##!#"
P04_ = "                              ########  ################     #### ! ##,###.##!"
KOP_ = "     BTW NR: ################ BON NR: #####          BRUGGE: ##,##,####"
KOPOFF_ = "     BTW NR: ################   OFF.NR: #####          BRUGGE: ##,##,####"
_OFF = {"aan": False}  # OFFERTE0: zelfde programma, OFB0=1 (geen stock en kas)
STER = "*" * 74
STREEP = "-" * 11
MAX_LIJN = 90


def _n(x):
    """Getal zoals PRINT in Wang BASIC (zonder overbodige nullen)."""
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return f"{round(x, 2):g}" if isinstance(x, float) else str(x)


# ------------------------------------------------------------------ klant
def _klant_scherm(t, k, bonnr, nieuw=None):
    """DISPLAY KLANTGEG (5545)."""
    t.cls()
    t.kleur("groen")
    t.at(0, 42).p("BONNR :").at(0, 62).p("KortCD:").at(1, 42).p("BTW NR:").at(1, 62).p("TEL.:")
    t.at(2, 42).p("SALDO :").at(2, 62).p("Rek.uit:")
    t.kleur(None)
    if k:
        N, C = k["N"], k["C"]
        t.at(0, 0).p(f"{k['K']:g}").at(0, 10).p(N[1][:30]).at(0, 49).p(bonnr)
        t.at(1, 10).p(N[2][:30]).at(1, 49).p(k.get("S$", "")[:16]).at(1, 67).p(Z5.telnr(k["S"][2]))
        t.at(2, 10).p(N[3][:30]).at(2, 49).kleur("olijf").p(f"{k['S1'][6]:.2f}€").at(2, 70).p(C[2]).kleur(None)
        if k.get("KBL0") != 1:
            t.at(3, 10).p(N[4][:30])
        Z5._toon_betaalcd(t, k, 3, 42, 1)
        t.at(0, 69).p(C[4] if C[4] < 9 else C[4] - 10)
        if k["P"][10]:
            t.at(4, 0).kleur("olijf").p("KLANT MET ATTEST ").kleur(None)
    elif nieuw:
        t.at(0, 0).p("0").at(0, 10).p(nieuw["naam"]).at(0, 49).p(bonnr)
        t.at(1, 10).p(nieuw["straat"]).at(1, 49).p(nieuw["btw"] or "").at(1, 67).p(nieuw["tel"] or "")
        t.at(2, 10).p(nieuw["stad"])
    t.at(4, 42, 37).p("PRINTER : ", _printer_naam())


def _printer_naam():
    from .. import afdruk
    nr = config.station().get("printer", afdruk.PREVIEW)
    try:
        return (afdruk.printers()[nr - 1]["omschrijving"] or f"PRINTER {nr}")[:24]
    except (IndexError, KeyError, OSError, ValueError):
        return f"PRINTER {nr}"


def _nieuwe_klant(t):
    """Ingeven nieuwe klant (825-1290). Geeft dict of None (0 = terug)."""
    v = {}
    for rij, lbl, sl, lengte in ((3, "NAAM : ", "naam", 30), (4, "ADRES: ", "straat", 30),
                                 (5, "STAD : ", "stad", 30), (6, "Tel. nr : ", "tel", 10),
                                 (7, "BTW. nr : ", "btw", 10), (8, "Email adres: ", "email", 39)):
        t.at(rij, 0, 70)
        x = t.invoer(lbl, lengte).strip()
        if x == "0" and sl in ("naam", "straat", "stad"):
            return None
        if sl == "naam":
            x = x.upper()
            if x in ("", "."):
                x = "."
        elif sl == "stad":
            x = x.upper()
        elif sl == "email":
            x = x.replace(" ", "").lower()
            x = "" if x in ("", ".") else x
        v[sl] = x
        t.at(rij, len(lbl), 40).p(x)
    return v


def _kies_klant(t):
    """Ingeven klantgeg (780-815): (klant, nieuw, kasverkoop) of None = einde."""
    while True:
        t.cls()
        t.at(0, 0).p(("OFFERTEBON" if _OFF["aan"] else "LEVERINGSBON") + " - FA DHOLLANDER A.").at(0, 40, 39).p("PRINTER : ", _printer_naam())
        t.at(1, 0, 80)
        n1 = t.invoer("Naam/adres/NR kl/tel/btw/99999=geen kl/4499=Kasverkp(0=EINDE):", 16).strip()
        if n1 in ("0", "ESC", "END"):
            return None
        if not n1:
            continue
        if n1.startswith("99999"):
            nieuw = _nieuwe_klant(t)
            if nieuw is None:
                continue
            return None, nieuw, False
        s8, nr, _ = Z5._analyse(n1)
        if s8 == -1:
            continue
        if nr is None:
            nr = Z5._zoek(t, n1, s8)
        k = Z5._klant(nr) if nr else None
        if k is None:
            if nr:
                druk_return(t, f"KLANT {nr} NIET GEVONDEN", 22, 0)
            continue
        return k, None, k["K7"] == 4499 and not _OFF["aan"]


# ------------------------------------------------------------------ prijzen
def _standaard_code(k, a0, lijst, a):
    """Prijscode voorstellen (1755-1945): ('P', n) of ('C', coëfficiënt)."""
    c6 = [x / 10 ** 5 for x in a["C6"][:6]]
    if k and k["K7"] >= 4500:
        if a0 is not None:
            u6 = a["C7"][5] or lijst.hoofd["C5"][0]
            c0 = a0[u6] if isinstance(u6, int) and 1 <= u6 <= 98 else 0
            if c0 and int(c0) == 9:
                n = int(round(c0 % 1 * 100))
                if 1 <= n <= 6:
                    return "P", n
            elif c0:
                return "C", c0
        c4 = k["C"][4]
        if 0 < c4 < 7:
            return "C", c6[c4 - 1]
    if config.station().get("terminal", 1) in (4, 11, 13, 14):
        return "C", c6[0]
    return "P", 1


def _code_tekst(code):
    s, v = code
    if s == "P":
        return f"P{v}"
    t_ = f"{v:.5f}".rstrip("0").rstrip(".")
    return "C" + (t_ if t_ else "0")


def _lees_prijs(x):
    """'C1.2' / 'P3' / '12.5' / '12.5/' / 'F' -> ('C'|'P'|'B'|'I'|'F', waarde) of None bij foute invoer."""
    x = x.strip().upper().replace(",", ".")
    if not x:
        return None
    if "F" in x:
        return "F", 0
    try:
        if x[0] == "C":
            v = float(x[1:])
            return None if v >= 3 or v < 0 else (("C", v) if v else ("B", 0.0))
        if x[0] == "P":
            v = int(x[1:])
            return None if not 0 <= v <= 6 else (("P", v) if v else ("B", 0.0))
        if "/" in x:
            v = float(x[:x.index("/")])
            return None if v < 0 or round(v, 2) != v else ("I", v)
        v = float(x)
        return None if v < 0 or round(v, 2) != v else ("B", v)
    except ValueError:
        return None


def _toon_artikel(t, d, rek, lijst, lijn, a):
    """Display Artikelgeg detail (9470-9600)."""
    c = artikel_codes(a)
    t.wis_rijen(13, 20)
    t.at(13, 20).p("ALLE PRIJZEN IN ").kleur("geelblok").p("€").kleur(None).p(
        f" (RECUPEL INCL.)- BTW% : {d.btw_procent(c['btw']) * 100:g}%")
    K = lijst.lijstcodes
    for x in range(1, 4):
        r = 13 + x
        for x1, kol in ((x, 0), (x + 3, 40)):
            t.at(r, kol + 1).kleur("groen").p(f"P{x1}({K[x1 - 1]}):CD").kleur(None).p(round(a["C6"][x1 - 1] / 10 ** 5, 3))
            t.at(r, kol + 18).p("=")
            if K[x1 - 1]:
                pr = rek.prijs(lijst, a, x1)
                t.at(r, kol + 19).kleur("cyaan" if pr.expliciet else None).p(
                    f"{pr.excl:8.2f} /{pr.incl:8.2f}").kleur(None)
    t.kleur("groen")
    t.at(17, 0).p("Lijst/Ln: ").at(18, 0).p("Typenr  : ").at(19, 0).p("Omschr  : ")
    t.at(17, 40).p("Stock :").at(17, 60).p("Recupel :").at(18, 40).p("Lstprs: ").at(18, 65).p("Grp: ")
    t.at(19, 65).p("Ink:").kleur(None)
    t.at(17, 11).p(f"{lijst.naam}/{lijn}").at(18, 11).p(a["A6"][:28])
    t.at(19, 11).kleur("magenta" if c["status"] == 1 else None).p(a["B6"][:30]).kleur(None)
    rec = rek.recupel(a)
    t.at(17, 48).kleur("geelblok").p(a["S6"][0]).kleur(None).at(17, 70).p(
        f"{wround(rec * (1 + d.btw_procent(c['btw'])), 2):g}€")
    t.at(18, 48).p(f"{lijst.bedrag(a['P6'][0]):g}€").at(18, 70).p(a["H6"][:4])
    t.at(19, 69).p(f"{rek.inkoop(lijst, a)[0]:g}€")


def _zoek_artikel(t, d, v):
    """OPZOEKEN ARTIKEL (7825): typenr of lijst/lijn -> (lijst, lijn) of None."""
    if "/" in v:
        naam, _, ln = v.partition("/")
        naam = naam.strip().upper()
        naam = naam.zfill(4) if naam.isdigit() else naam
        lijst = d.lijst(naam)
        if lijst is None:
            t.at(22, 0, 80).p(f"OPGEGEVEN LIJST : {naam} NIET TE VINDEN ")
            return None
        try:
            lijn = int(ln)
        except ValueError:
            t.at(22, 0, 80).p(f"OPGEGEVEN LIJNNR {ln} GEEN GELDIG NR")
            return None
        if not 1 <= lijn <= 44 or lijst.artikels[lijn] is None:
            t.at(22, 0, 80).p(f"OPGEGEVEN LIJN NIET IN GEBRUIK : {naam}/{lijn}")
            return None
        return lijst, lijn
    k = sleutel(v)
    treffers = artindex.zoek(k)
    exact = [r for r in treffers if r[0] == k]
    treffers = exact or treffers
    if not treffers:
        t.at(22, 0, 80).p(f"TYPE {v} NIET GEVONDEN")
        return None
    keuze = treffers[0] if len(treffers) == 1 else ZK.kies(t, treffers)
    if keuze is None:
        return None
    return d.lijst(keuze[1]), keuze[2]


# ------------------------------------------------------------------ bon
class Bon:
    def __init__(self, d, naam, a2, k, nieuw, kas, datum):
        self.d, self.naam, self.a2 = d, naam, a2
        self.k, self.nieuw, self.kas = k, nieuw, kas
        self.datum = datum
        self.nr = a2[3]
        self.lijnen = []          # dicts
        self.rek = Rekenaar(d, datum)
        self.a0 = _verkoopfile(k)[0] if k else None
        self.oms = ""
        self.kop = 0              # rij van de eerste bonlijn op het scherm
        self.offerte = _OFF["aan"]

    # schermlijnen (3160-3210)
    def toon_lijnen(self, t):
        t.wis_rijen(5, 17)
        t.at(5, 0).box(1, 79)
        t.at(5, 1).p("A").at(5, 6).p("Type & Omschr").at(5, 59).p("€ Prs").at(5, 68).p("Tot").at(5, 76).p("BTW")
        start = max(0, len(self.lijnen) - 11)
        for i, ln in enumerate(self.lijnen[start:]):
            r = 6 + i
            t.at(r, 0).p(_n(ln["aantal"])).at(r, 6).p(ln["tekst"][:52])
            t.at(r, 59).p(_n(ln["prijs"])).at(r, 68).p(_n(ln["totaal"])).at(r, 77).p(ln["btw"])

    def regels_aantal(self):
        return sum(1 for ln in self.lijnen if ln["btw"] != 9)


def _lijn(t, d, bon, standaard_btw):
    """Eén bonlijn (1515-3410). Geeft 'EINDE', None (geannuleerd) of de lijn."""
    t.wis_rijen(18, 23)
    t.at(18, 20).kleur("geelblok").p("ALLE PRIJZEN IN €").kleur(None)
    t.at(18, 60).p(f"Vrij LN :{MAX_LIJN - bon.regels_aantal()}")
    t.at(19, 0)
    v = t.invoer("Type,Lijst/Lijnnr,Tekst(1`pos=/),0=End: ", 38).rstrip()
    if not v.strip():
        return None
    if len(v.strip()) < 3 and v.strip().isdigit() and int(v.strip()) < 51:
        return "EINDE"
    vrij = v.startswith("/")
    lijst = lijn = a = None
    btw = standaard_btw
    if not vrij:
        t.at(22, 0, 80).p("EVEN GEDULD - ZOEKEN")
        r = _zoek_artikel(t, d, v.strip())
        _klant_scherm(t, bon.k, bon.nr, bon.nieuw)
        bon.toon_lijnen(t)
        t.at(18, 20).kleur("geelblok").p("ALLE PRIJZEN IN €").kleur(None)
        t.at(19, 0).p("Type,Lijst/Lijnnr,Tekst(1`pos=/),0=End: ", v.strip()[:38])
        if r is None:
            t.at(22, 0)
            t.invoer("DRUK RETURN : ", 2)
            return None
        lijst, lijn = r
        a = lijst.artikels[lijn]
        btw = artikel_codes(a)["btw"] or standaard_btw
        _toon_artikel(t, d, bon.rek, lijst, lijn, a)
    while True:
        # Aantal (1680)
        t.at(21, 0, 79).kleur("geelblok").p("0").kleur(None).at(21, 5)
        x = t.getal("AANT 0=onj : ", 4, "", leeg=0)
        if not isinstance(x, (int, float)) or x == 0:
            return None
        if x != int(x):
            continue
        aantal = int(x)
        # Prijs (1735-2290)
        code = _standaard_code(bon.k, bon.a0, lijst, a) if a else None
        while True:
            t.at(21, 22, 57)
            if vrij:
                p = t.invoer("ONDERD CD(Wxxx)-PRIJS(xx/=BTW inb)-F=FOUT: ", 10).strip().upper()
                if p[:1] in ("W", "B"):
                    t.at(22, 0, 79).p("WIT/BRUINCODE NIET IN DEZE VERSIE")
                    continue
                keuze = _lees_prijs(p)
                if keuze and keuze[0] in ("C", "P"):
                    keuze = None
            else:
                p = t.invoer("C(x.xx)-P(x)-PRIJS(xx/=BTW inb)-F=FOUT: ", 8, _code_tekst(code))
                keuze = _lees_prijs(p)
            t.at(22, 0, 79)
            if keuze is not None:
                break
        if keuze[0] == "F":
            continue
        break
    # BTW-code (2345-2420)
    while True:
        t.at(22, 0, 49).kleur("geelblok").p(btw).kleur(None).at(22, 5)
        b = t.getal("BTW OK ? (OK=RETURN) : ", 1, "", leeg=0)
        if b == 0:
            break
        if isinstance(b, int) and 1 <= b <= 8 and b != 7:
            btw = b
            break
    t.at(22, 0, 79)
    pct = d.btw_procent(btw)
    soort, waarde = keuze
    r4 = bon.rek.recupel(a) if a else 0.0
    if soort == "P":
        pr = bon.rek.prijs(lijst, a, waarde, btwcode=btw)
        h8 = pr.excl - (r4 if pr.excl else 0)
    elif soort == "C":
        pr = bon.rek.prijs(lijst, a, 1, btwcode=btw, coef=waarde)
        h8 = pr.excl - (r4 if pr.excl else 0)
    elif soort == "I":
        h8 = wround(waarde / (1 + pct), 2)
    else:
        h8 = waarde
    if vrij:
        # Recupel (2715-2800)
        t.at(22, 0, 79).kleur("geelblok").p("0").kleur(None).at(22, 5)
        x = t.getal("RECUPEL BIJDRAGE (BTW INCL.) : ", 5, "", leeg=0)
        r4 = wround(x / (1 + pct), 2) if isinstance(x, (int, float)) else 0.0
    p0 = h8 - r4 if soort == "I" else h8
    if p0 < 0:
        return None
    p0 = wround(p0, 2)
    if a and p0:
        ink = bon.rek.inkoop(lijst, a)[0]
        c3 = round(p0 / ink, 3) if ink else 0
        if 0 < c3 < 1:
            while True:
                t.at(22, 0, 79)
                j = t.getal(" PRIJS TE LAAG (OK=1 / NEE=0) : ", 1, "2")
                if j in (0, 1):
                    break
            if j == 0:
                return None
    tekst_ = v.strip() if vrij else f"{a['A6']},{a['B6']}"
    return {"aantal": aantal, "tekst": tekst_[:71], "prijs": p0, "totaal": wround(p0 * aantal, 2),
            "recupel": wround(r4, 2), "btw": btw, "code": _code_tekst((soort, waarde)) if soort in "CP" else "",
            "lijst": lijst.naam if a else None, "lijn": lijn, "verkgroep": (a["C7"][5] or lijst.hoofd["C5"][0]) if a else 0}


def _korting(t, prompt, e8, t3, maxi):
    while True:
        t.at(20, 0, 80)
        x = t.getal(prompt, 10, "", leeg=0)
        if x == 99:
            return None
        if not isinstance(x, (int, float)):
            continue
        if x == 0:
            return 0.0
        if x < 0:
            x = round(abs(x) / e8, 4) if e8 else 0
        if t3 and round(e8 * x / t3, 2) > maxi:
            continue
        return x


def _afsluiten(t, d, bon):
    """Bon afsluiten (3515-4135). Geeft de afsluitgegevens of None (99 = terug naar de bonlijnen)."""
    pct = {b: d.btw_procent(b) for b in range(1, 10)}
    E = {b: 0.0 for b in range(1, 10)}
    E2 = {b: 0.0 for b in range(1, 10)}
    f6 = 0
    for ln in bon.lijnen:
        E[ln["btw"]] += ln["totaal"]
        E2[ln["btw"]] += ln["recupel"] * ln["aantal"]
        if ln["prijs"] == 0:
            f6 = 1
    e8 = round(sum(E.values()), 2)
    b8 = sum(round(E[b] * pct[b], 2) for b in E)
    t3 = e8 + b8
    r10 = round(sum(E2.values()), 2)
    t.wis_rijen(18, 23)
    t.at(19, 0).p("SUBTOT EXCL:").kleur("geelblok").p(f"{e8:.2f}").kleur(None)
    t.at(19, 25).p("BTW:").kleur("geelblok").p(f"{b8:.2f}").kleur(None)
    t.at(19, 45).p("SUBTOT:").kleur("geelblok").p(f"{t3:.2f}").kleur(None)
    t.at(19, 65).p("RECUP:").kleur("geelblok").p(f"{r10:.2f}").kleur(None)
    k0 = k02 = 0.0
    if not bon.kas and not f6:
        while True:
            k0 = _korting(t, "KORTING GOEDEREN (99=fout/0=geen/.xx=%/Neg get=bedr): ", e8, t3, .4)
            if k0 is None:
                return None
            e8b = e8 - round(e8 * k0, 2)
            if bon.k and bon.k["K7"] == 15886:
                k02 = .02
                break
            k02 = _korting(t, "KORTING CONTANT (99=fout/0=geen/.xx=%/Neg get=bedr)", e8b, t3, .05)
            if k02 is not None:
                break
    # totalen (3640-3710)
    k8 = e8
    if k0 or k02:
        for b in E:
            E[b] = round(E[b] * (1 - k0), 2)
    e8 = sum(E.values())
    E1 = {b: round(E[b] * (1 - k02), 2) if k02 else E[b] for b in E}
    e9 = sum(E1.values())
    k7, k9 = k8 - e8, e8 - e9
    k8 = k7 + k9
    for b in E1:
        E1[b] += E2[b]
    B = {b: round(E1[b] * pct[b], 2) for b in E1}
    b8 = round(sum(B.values()), 2)
    e9 = round(sum(E1.values()), 2)
    t3 = round(e9 + b8, 2)
    if r10:
        bon.lijnen.append({"aantal": 1, "tekst": "/RECUPEL BIJDRAGE", "prijs": r10, "totaal": r10, "recupel": 0.0,
                           "btw": 9, "code": "", "lijst": None, "lijn": None, "verkgroep": 0})
        bon.toon_lijnen(t)
    t.at(20, 0, 80).p("TOT KORT:").kleur("geelblok").p(f"{k8:.2f}").kleur(None)
    t.at(20, 20).p("TOT EXCL:").kleur("geelblok").p(f"{e9:.2f}").kleur(None)
    t.at(20, 40).p("BTW:").kleur("geelblok").p(f"{b8:.2f}").kleur(None)
    t.at(20, 60).p("TOT:").kleur("geelblok").p(f"{t3:.2f}").kleur(None)
    s = bool(bon.k and bon.k["S"][1])
    if bon.offerte:  # 3965: F0=2, N007=9, INFO (30), geen betalingen of levering
        t.at(23, 0, 79)
        info = t.invoer("INFO: ", 30).rstrip()
        return {"korting_goederen": round(k7, 2), "korting_contant": round(k9, 2), "k0": k0, "k02": k02,
                "excl": e9, "btw_bedrag": b8, "totaal": t3, "recupel": r10,
                "per_btw": {b: E1[b] for b in E1 if E1[b]}, "factuurcd": 2, "betalingen": [], "saldo": t3,
                "betaald": False, "f6": f6, "levering": {"afhaalcd": 9, "adres": ".", "datum": "",
                                                         "afhaler": [info or ".", ".", "."]}}
    # facturatiecode (3770-3855)
    if bon.kas:
        f0 = 8
    else:
        f0 = 0 if t3 == 0 else (7 if t3 < 75 and not s else 1)
        if t3:
            term = config.station().get("terminal", 1)
            t01 = 2 if term == 14 else (1 if term in (1, 2, 3, 8, 11, 12) else 0)
            toegelaten = {0: (0, 1, 3, 7), 2: (0, 1, 2, 3, 7)}.get(t01, (0, 1, 2, 3, 5, 6, 7, 8))
            _codes(t, "FACTURATIE CODES", [(i, FACT[i] if not (i == 7 and t01 != 1) else "KASVERKOOP")
                                           for i in range(10 if t01 == 1 else 8) if i in toegelaten])
            while True:
                t.at(21, 0, 80)
                x = t.getal(f"{f0} FACTUURCD :", 2, "", leeg=f0)
                if x not in toegelaten:
                    continue
                if s and x == 7:
                    t.at(21, 0, 80)
                    t.invoer(f"FACTUURCD: {x} niet mogelijk i.g.v klant MET BTW. - NR. (DRUK RETURN) : ", 2)
                    continue
                if f6 and x in (1, 7):
                    t.at(21, 0, 80)
                    t.invoer(f"FACTUURCD: {x} niet mogelijk i.g.v niet alle prijzen ok.(DRUK RETURN) : ", 2)
                    continue
                f0 = x
                break
            _wis_codes(t, bon)
    # betalingen (3870-4010)
    bet = []
    t7 = t3
    if not f6:
        _codes(t, "BETAAL CD'S", [(0, "NIET")] + [(i, bonwerk.BETAALVORM[i]) for i in range(1, 8)])
        while len(bet) < 4:
            t.at(21, 0, 80)
            c7 = t.getal(f"0 BETAALCODE {len(bet) + 1} : ", 2, "", leeg=0)
            if not isinstance(c7, int) or not 0 <= c7 <= 7:
                continue
            if c7 == 0:
                if bon.kas and not bet:
                    continue
                break
            voorstel = round(t7 / 5, 2) * 5 if c7 == 1 else t7
            while True:
                t.at(21, 49, 30)
                c8 = t.getal(" Betaald bedrag : ", 10, f"{voorstel:.2f}", leeg=voorstel)
                if isinstance(c8, (int, float)) and c8 > 0 and not (c8 - round(t3 / 5, 2) * 5 > .05 and c7 != 3):
                    break
            if c7 == qrbetaling.CODE:  # QR CODE: BancontactKassa toont de QR-code en wacht op de betaling
                t.at(22, 0, 80).p(f"QR-BETALING {c8:.2f} EUR - WACHTEN OP DE KASSA ...")
                ok, melding = qrbetaling.betaal(c8, f"BON{bon.nr}", t)
                t.at(22, 0, 80)
                if not ok:
                    t.invoer(f"{melding} (DRUK RETURN) : ", 2)
                    t.at(22, 0, 80)
                    continue
            b = {"code": c7, "bedrag": round(c8, 2), "rek": "", "cheque": "", "emittent": ""}
            if c7 == 2:
                while True:
                    t.at(22, 0, 78)
                    rek = t.invoer("CHEQUE REK.NR. (xxx-xxxxxxx-xx): ", 14).strip()
                    if len(rek) == 14 and rek[3] == "-" and rek[11] == "-":
                        break
                while True:
                    t.at(22, 0, 79)
                    cq = t.invoer("CHEQUE NR. (xxxxxx): ", 6).strip()
                    if len(cq) == 6 and cq.isdigit():
                        break
                t.at(22, 0, 78)
                naam = bon.k["N"][1] if bon.k else (bon.nieuw or {}).get("naam", ".")
                b.update(rek=rek, cheque=cq, emittent=t.invoer("NAAM EMITTENT : ", 30, naam).strip())
                t.at(22, 0, 79)
            bet.append(b)
            t7 = round(t7 - c8, 2)
            if abs(t7) <= .05:
                t7 = 0.0
                break
        if not bet and f0 in (1, 7):
            bet.append({"code": 4, "bedrag": t3, "rek": "", "cheque": "", "emittent": "", "auto": True})
        _wis_codes(t, bon)
    r05 = any(not b.get("auto") for b in bet)
    lev = {"afhaalcd": 0, "adres": "idem", "datum": "", "afhaler": ["Idem", ".", "."]}
    if not bon.kas:
        _codes(t, "AFHAAL CODES", [(i, AFHAAL[i]) for i in range(1, 10)], breedte=30)
        t.at(21, 0, 80)
        n7 = t.invoer(" LEVERINGSADRES:", 40, "idem").strip()
        if n7[:1].isdigit():
            lev["afhaalcd"] = int(n7[0])
            n7 = n7[1:].strip() or "idem"
            if n7 == "dem":
                n7 = "idem"
        lev["adres"] = n7 or "idem"
        if lev["afhaalcd"] in (3, 4, 7):
            while True:
                t.at(21, 0, 80).p("Leveringsadres : ", lev["adres"]).at(22, 0, 80).p(AFHAAL[lev["afhaalcd"]], " DATUM:")
                x = t.invoer(None, 8).strip()
                try:
                    dt.datetime.strptime(x.replace("/", "").replace(".", "").replace(",", ""), "%d%m%y")
                    lev["datum"] = x
                    break
                except ValueError:
                    continue
        if t3 > 0:
            t.at(23, 0, 79)
            n = t.invoer(" NAAM AFHALER : ", 30, "Idem").strip() or "Idem"
            lev["afhaler"][0] = n
            if not n.startswith("Idem"):
                t.at(23, 0, 79)
                lev["afhaler"][1] = t.invoer(" ADRES AFHALER : ", 30, ".").strip() or "."
                if not lev["afhaler"][1].startswith("."):
                    t.at(23, 0, 79)
                    lev["afhaler"][2] = t.invoer(" GEMEENTE AFHALER : ", 30, ".").strip() or "."
        _wis_codes(t, bon)
    return {"korting_goederen": round(k7, 2), "korting_contant": round(k9, 2), "k0": k0, "k02": k02,
            "excl": e9, "btw_bedrag": b8, "totaal": t3, "recupel": r10, "per_btw": {b: E1[b] for b in E1 if E1[b]},
            "factuurcd": f0, "betalingen": bet, "saldo": t7, "betaald": r05, "f6": f6, "levering": lev}


def _codes(t, titel, items, breedte=20):
    t.wis_rijen(6, 17)
    t.at(6, 0).box(12, breedte)
    t.at(6, 2).p(titel)
    for i, (nr, oms) in enumerate(items):
        t.at(8 + i, 2).p(f"{nr} = {oms}"[:breedte - 3])


def _wis_codes(t, bon):
    bon.toon_lijnen(t)


# ------------------------------------------------------------------ afdruk
def afdruk_regels(bon, sl, d):
    """De bon als tekstregels (1425-1500, 3260-3270, 4165-4830)."""
    r = []
    k, nw = bon.k, bon.nieuw or {}
    if k:
        N = k["N"]
        knr, naam, straat, stad = _n(k["K"]), N[1], N[2], N[3]
        tel = Z5.telnr(k["S"][2]) if k["S"][2] else "0"
        btwnr, email = k.get("S$", ""), k.get("EM0", "")
        n4 = N[4] if k.get("KBL0") != 1 else ""
    else:
        knr, naam, straat, stad = "0", nw.get("naam", "."), nw.get("straat", "."), nw.get("stad", ".")
        tel, btwnr, email, n4 = nw.get("tel") or "0", nw.get("btw", ""), nw.get("email", ""), ""
    r.append(" " * 45 + f"klient nr: {knr}")
    r.append(" " * 45 + "M. " + naam[:30])
    if n4 and n4.strip() not in ("idem", "."):
        r.append((" " * 13 + n4).ljust(45)[:45] + straat)
    else:
        r.append(" " * 45 + straat)
    r.append(("     Tel NR:" + tel).ljust(45) + stad[:29])
    r.append("     E-mail: " + (email or ""))
    r.append("")
    r.append(pu(KOPOFF_ if bon.offerte else KOP_, btwnr, bon.nr, int(f"{bon.datum:%d%m%Y}")))
    r.append("")
    r.append(("     OFFERTE: " if bon.offerte else "     VOOR LEVERING VOLGENS BONNR OF BEST VAN: ") + bon.oms)
    r.append("     " + STER)
    r.append(pu(P1_, "AANT", "OMSCHRIJVING", "PR/ST  €", "PRIJS  €", "C"))
    r.append("     " + STER)
    for ln in bon.lijnen:
        if ln["prijs"] == 0 and ln["btw"] != 9:
            r.append(pu(P1_, ln["aantal"], ln["tekst"], "*", "*", ln["btw"]))
        else:
            r.append(pu(P1_, ln["aantal"], ln["tekst"], ln["prijs"], ln["totaal"], ln["btw"]))
    if not sl["f6"]:
        if sl["korting_goederen"] or sl["korting_contant"]:
            r.append(" " * 66 + STREEP)
            if sl["k0"]:
                r.append(pu(P04_, "*", "KORTING GOEDEREN", "€", sl["korting_goederen"]))
            if sl["k02"]:
                r.append(pu(P04_, "*", "KORTING CONTANT ", "€", sl["korting_contant"]))
        r.append(" " * 66 + STREEP)
        r.append(pu(P04_, "*", "EXCL BTW", "€", sl["excl"]))
        r.append(pu(P04_, "*", "BTW", "€", sl["btw_bedrag"]))
        r.append(" " * 66 + STREEP)
        r.append(pu(P04_, "*", "TOTAAL", "€", sl["totaal"]))
        r.append(" " * 66 + "*" * 11)
        if sl["betaald"]:
            per = {}
            for b in sl["betalingen"]:
                per[b["code"]] = per.get(b["code"], 0) + b["bedrag"]
            for c in sorted(per):
                r.append(pu(P04_, BETAAL[c - 1], "ONTVANGEN" if c == 2 else "BETAALD", "€", per[c]))
            r.append(" " * 66 + STREEP)
            r.append(pu(P04_, "*", "SALDO", "€", sl["saldo"]))
            r.append(" " * 66 + "*" * 11)
    lev = sl["levering"]
    a = lev["afhaalcd"]
    if bon.offerte:
        r += ["", " " * 13 + "INFO : " + lev["afhaler"][0], "", ""]
    else:
        r += ["", "", " " * 13 + "LEVERINGSADRES: " + lev["adres"]]
    if bon.offerte:
        pass
    elif 2 < a < 8:
        r.append(" " * 13 + AFHAAL[a] + (f" op {lev['datum']}" if a in (4, 7) else ""))
    else:
        r.append(" " * 13 + "LEVERINGSDATUM: " + lev["datum"])
        r.append("")
    bt = d.btw_tekst
    r.append(" " * 13 + "CODE BTW : " + ",".join(f"{i}={bt[i - 1].strip()}" for i in range(1, 6) if i <= len(bt)) + ",")
    r.append(" " * 24 + ",".join(f"{i}={bt[i - 1].strip()}" for i in (6, 8) if i <= len(bt)) + "9= Diverse")
    if bon.offerte:
        return _blad(r, bon.nr)
    r.append(" " * 13 + "OPENINGSUREN : ma t/m vr 8/12h en 13/18h")
    if sl["f6"]:
        r += ["", " " * 13 + "-*- PRIJZEN VOLGEN OP DE FACTUUR", ""]
    if sl["factuurcd"] == 1 and not sl["f6"] and k and k["K7"] >= 4500 and not sl["betaald"] and \
            Z5._betaalcd(k)[0] == 5:
        r += ["", " " * 13 + "FACTUUR VOLGT"]
    if sl["betaald"]:
        for b in sl["betalingen"]:
            if b["rek"]:
                r += ["", (" " * 13 + "Rek. Nr. : " + b["rek"]).ljust(45) + "Cheq. Nr. : " + b["cheque"]]
    r.append(" " * 13 + f"FC.: {sl['factuurcd']}")
    if not sl["betaald"]:
        r += ["", "", " " * 13 + "VOOR ONTVANGST", "", ""]
        af = lev["afhaler"]
        if af[0].startswith("Idem"):
            r.append(" " * 13 + "GEG AFHALER : " + (naam[:30] if naam[:1] not in (".", " ") else ""))
        else:
            r.append(" " * 13 + "GEG AFHALER : " + af[0][:30])
            r.append(" " * 27 + af[1][:30])
            r.append(" " * 27 + af[2][:30])
        if a == 7:
            r += ["", "     PLAATSING UITGEVOERD op ../../..  van: ..... u tot ..... u technieker : ..........."]
    r += ["", " " * 13 + "BIC CODE: GEBABEBB" + " " * 9 + "IBAN CODE: BE90 2800 5596 8532"]
    return _blad(r, bon.nr)


def _blad(r, nr):
    # vervolgbladen (5230): max. 52 bruikbare lijnen per blad
    uit, n = [], 0
    for rg in r:
        if n >= 52:
            uit += [" " * 13 + "ZIE VERVOLG", "\f", " " * 45 + f"VERVOLG BON NR : {nr}", "", ""]
            n = 4
        uit.append(rg)
        n += 1
    return uit


# ------------------------------------------------------------------ wegschrijven
def _stock(d, bon):
    """Aanpassen stockgeg (3015-3145) in de werkkopie van de lijst."""
    per_lijst = {}
    for ln in bon.lijnen:
        if ln["lijst"] and ln["lijn"]:
            per_lijst.setdefault(ln["lijst"], []).append(ln)
    for naam, lns in per_lijst.items():
        lijst = d.lijst(naam)
        h = lijst.hoofd
        a5 = h["S5"][2] % 10
        for ln in lns:
            a = lijst.artikels[ln["lijn"]]
            if a is None:
                continue
            a0 = ln["aantal"]
            s6 = a["S6"]
            s6[0] -= a0
            if s6[0] < 0 and a5 == 0:
                s6[0] = 0
            s6[2] += a0
            p6 = a["P6"]
            ink = p6[4] if p6[4] else p6[0] * a["C6"][6] / 10 ** 5
            s4 = h["S4"]
            s4_plus(s4, 1, -round(a0 * ink))
            if s4[1] < 0 and a5 == 0:
                s4[1] = 0
            p = ln["prijs"] * 100 if lijst.euro else round(ln["prijs"] * bonwerk_E0)
            s4_plus(s4, 2, round(a0 * p))
            s4_plus(s4, 4, round(a0 * (p - ink)))
            s6[0] = max(-99999, min(99999, s6[0]))
            s6[2] = max(-99999, min(99999, s6[2]))
            for i in (1, 2, 4):
                s4[i] = max(-9999999, min(9999999, s4[i]))
        d.bewaar_lijst(lijst, f"BON {bon.naam} {bon.nr}: stock " +
                       ", ".join(f"{ln['lijn']}:-{ln['aantal']}" for ln in lns))


bonwerk_E0 = 40.3399


def _bewaar(t, d, bon, sl):
    a2 = dict(bon.a2)
    nlijnen = len(bon.lijnen)
    if bon.kas:
        a2[34] += nlijnen
    else:
        a2[7] += nlijnen
        a2[3] += 1
        if a2[3] >= a2[2] - 10:
            a2[3] = a2[1]
    a2[12] += len(sl["betalingen"])
    inhoud = _inhoud(bon, sl)
    try:
        if not bon.offerte:
            _stock(d, bon)
        bon.nr = bonwerk.bewaar_bon(d, bon.naam, inhoud, a2, begin=bon.a2)
    except (Gelijktijdig, RuntimeError, OSError) as e:
        druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
        return False
    return True


def _inhoud(bon, sl):
    k = bon.k
    return {
        "nr": bon.nr, "offerte": bon.offerte, "afdeling": bon.naam, "kasverkoop": bon.kas, "datum": f"{bon.datum:%Y-%m-%d}",
        "klantnr": k["K7"] if k else 0, "klant": _n(k["K"]) if k else "0",
        "naam": k["N"][1] if k else (bon.nieuw or {}).get("naam", "."),
        "nieuwe_klant": bon.nieuw, "omschrijving": bon.oms,
        "vorige_bon_klant": bonwerk.klant_laatste_bon(k["K7"], k["P"][7]) if k else 0,
        "lijnen": bon.lijnen, **{x: sl[x] for x in ("korting_goederen", "korting_contant", "excl", "btw_bedrag",
                                                       "totaal", "recupel", "factuurcd", "betalingen", "saldo",
                                                       "levering")},
        "per_btw": {str(b): v for b, v in sl["per_btw"].items()},
    }


# ------------------------------------------------------------------ hoofdprogramma
def _afdeling(t):
    """FILE KEUZE (6200-6215)."""
    t.cls()
    t.at(0, 10).p("MAKEN OFFERTEBON  - ALAIN -  " if _OFF["aan"] else "Y2K V2 LEVERINGSBONS  - ALAIN -  ")
    t.at(6, 10).p("6 = TEST EUROBON").at(7, 10).p("5 = DEPAGAS       ").at(8, 10).p("4 = ELEKTR. WIT (SAM)")
    t.at(9, 10).p("3 = TOONZAAL 3 (MX)").at(10, 10).p("2 = TOONZAAL 2 (M)")
    t.at(11, 10).p("1 = TOONZAAL 1 (NIET GEBRUIKEN)").at(13, 10).p("0 = EINDE")
    _werk_balk(t)
    while True:
        t.at(15, 10, 60)
        m4 = t.getal("WELKE JOB : ", 2, "", leeg=0)
        if m4 == 0 or m4 == "ESC":
            return None
        if m4 in AFDELINGEN:
            return AFDELINGEN[m4]


def _werk_balk(t):
    t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - bons, kasboek en stock gaan naar PYTHON\\werkkopie, NIET naar de Wang "[:79]).omgekeerd(False)


def start(t, d, offerte=False):
    _OFF["aan"] = offerte
    try:
        _start(t, d)
    finally:
        _OFF["aan"] = False


def _start(t, d):
    t.werkkopie = True
    naam = _afdeling(t)
    if naam is None:
        return
    datum = getattr(d, "datum", None) or dt.date.today()
    while True:
        a2 = bonwerk.stuur(naam)
        if a2[12] >= a2[11] - 10:
            druk_return(t, f"FILE KASBOEK : {naam} IS VOL -- KASLIJST AFSLUITEN", 22, 0)
            return
        r = _kies_klant(t)
        if r is None:
            return
        k, nieuw, kas = r
        bon = Bon(d, naam, a2, k, nieuw, kas, datum)
        _klant_scherm(t, k, bon.nr, nieuw)
        t.at(5, 0, 80)
        oms = t.invoer("0=andere kl/bestell van =RET/andere dat of tekst: ", 24,
                       f"{datum.day},{datum:%m},{datum:%y}").rstrip()
        if oms.strip() == "0":
            continue
        bon.oms = oms.strip()[:24]
        standaard_btw = 3
        bon.toon_lijnen(t)
        while True:
            ln = _lijn(t, d, bon, standaard_btw)
            if ln == "EINDE":
                if not bon.lijnen:
                    break
                sl = _afsluiten(t, d, bon)
                if sl is None:
                    continue
                break
            t.wis_rijen(13, 23)
            if ln:
                bon.lijnen.append(ln)
            bon.toon_lijnen(t)
            if bon.regels_aantal() >= MAX_LIJN:
                t.at(21, 0, 80)
                while t.getal("MAX AANTAL LIJNEN PER BON BEREIKT (99=AFSLUITEN) ", 3, "", leeg=0) != 99:
                    t.at(21, 0, 80)
                sl = _afsluiten(t, d, bon)
                if sl is not None:
                    break
        if not bon.lijnen:
            continue
        if not _bewaar(t, d, bon, sl):
            continue
        if not bon.kas:
            rap = Rapport(f"{'OFF' if bon.offerte else 'BON'}{bon.nr}", formulier=2, kopies=2,  # BNLEVC5: /k=2 /f=2
                          archief=("OFFERTE", f"OFF{int(bon.nr):06d}") if bon.offerte
                          else ("LEVBON", f"{int(bon.nr):06d}"))
            for rg in afdruk_regels(bon, sl, d):
                rap.p(rg) if rg != "\f" else rap.blad()
            rap.blad()
            t.cls()
            t.at(0, 0).p(f"{'OFFERTE' if bon.offerte else 'BON'} {bon.nr} BEWAARD IN DE WERKKOPIE - TOTAAL {sl['totaal']:.2f} €")
            _werk_balk(t)
            keuze = kies_uitvoer(t, 2, 30)
            if keuze:
                lever_af(t, rap, keuze)
        else:
            druk_return(t, f"KASVERKOOP BEWAARD IN DE WERKKOPIE - TOTAAL {sl['totaal']:.2f} €", 22, 0)
