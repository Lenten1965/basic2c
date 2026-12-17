"""
Taak 17 - CONSULTEREN LEV.BON (CONLBN6, D52, "CONSULTEREN/VERBETEREN BONS EURO").

Eerst de kassa (FILE SELECTIE 7715; sommige terminals hebben een vaste kassa, zie conlbn6w.py).
  1 = BONS            wijzigen van klant, bonlijnen, kortingen, factuurcode en levering (conlbn6w.py),
                      in de werkkopie (PYTHON\\werkkopie\\bons), zoals global5
  2 = BONBETALINGEN   alle betalingen uit het kasboek (DISPLAY ALLE BETALINGEN 2685-2775)
Bij 2 kan een betaling ingebracht worden (BIJVOEGEN KASLN 2785-3000): die gaat naar de werkkopie
(PYTHON\\werkkopie\\bons\\betalingen.json), nooit naar D1F. Betaalcode 7 = QR CODE (BancontactKassa).
3 = verbeteren (correctie in betalingen.json "_verbeterd"), 4 = groepsbetaling (verdeeld over de bons),
5 = andere kasverrichtingen ("_kas"): allemaal in de werkkopie. Leest de kopieën D1D (bonhoofd), D1E (bonlijnen), D1F (kasboek).
"""
from .. import bonwerk, qrbetaling
from ..gemeen import pu
from . import zoekkl5 as Z5
from .kasverk0 import _kasboek
from .zoekkl08 import E0, bonhoofd, lijnen

IMG_LN = "#### ! #################################################!##,###.##!##,###.##! ##"
FACT_CD = ["Wachten", "Te factureren", "Project", "Waarborg", "-", "Foutief", "Wordt afgeh.",
           "Bon znd fact", "Spec. factuur", "Gefactureerd"]
LIJN = "-" * 80


def _ddmmjj(iso):
    j, m, d = (int(x) for x in iso.split("-"))
    return d * 10 ** 4 + m * 100 + j % 100


def betalingen(b):
    """[(datum, bedrag, betaalcd)] uit de kasboekketen B(10) + wat in BASIC2C ingebracht of verbeterd werd."""
    r = _betalingen(b)
    for i, x in bonwerk.verbeteringen(b["nr"]).items():
        if i < len(r):
            r[i] = (_ddmmjj(x["datum"]), x["bedrag"], x["code"])
    return r


def _betalingen(b):
    extra = [(_ddmmjj(x["datum"]), x["bedrag"], x["code"]) for x in bonwerk.extra_betalingen(b["nr"])]
    if b.get("werk"):
        d = _ddmmjj(b["werk"]["datum"])
        return [(_ddmmjj(x["datum"]) if x.get("datum") else d, x["bedrag"], x["code"])
                for x in b["werk"]["betalingen"]] + extra
    r, w0 = [], b["B"][10]
    while w0 and len(r) < 20:
        try:
            W = _kasboek(w0)
        except (ValueError, IndexError, TypeError):
            break
        bedrag = W[5] / 100 if W[4] % 10 == 1 else round(W[5] / E0, 2)
        r.append((W[2], bedrag, int((W[4] % 100) / 10)))
        w0 = W[8]
    return r + extra


def _bon(t, m0):
    try:
        b = bonhoofd(m0)
    except (ValueError, IndexError, TypeError):
        b = None
    if b is None or not b["B"][2]:
        t.at(22, 0, 80).p(f"BON {m0} BESTAAT NIET (DRUK RETURN) : ")
        t.invoer(None, 2)
        return None
    if b["offerte"]:
        t.at(22, 10, 69).p("DIT IS EEN OFFERTEBON (DRUK RETURN)")
        t.invoer(None, 2)
        return None
    return b


def _klant(b):
    return Z5._klant(b["B"][6]) if b["B"][6] else None


def toon_bon(t, b):
    B, k = b["B"], _klant(b)
    t.cls()
    t.at(0, 0).p(f"BON NR: {b['nr']}".ljust(16), f"FACT NR: {B[1]}".ljust(16), "BON DATUM:",
                 pu("##,##,##", B[2]), " ")
    if b["fcd"] >= 7:
        t.kleur("geelblok").p(" BON BEHANDELD ").kleur(None)
    t.at(0, 62).p(FACT_CD[b["fcd"]])
    if k:
        N, S = k["N"], k["S"]
        t.at(2, 0).p(f"{k['K']:g}").at(2, 18).p(N[1])
        if k.get("S$", "").strip():
            t.at(2, 50).p("BTW NR   :", k["S$"])
        t.at(3, 18).p(N[2]).at(3, 50).p("TEL NR   : ", Z5.telnr(S[2]))
        t.at(4, 18).p(N[3])
        if B[6] != 4499:
            t.at(4, 50).p("CUM VR JR:", Z5._p(Z5.P1_, k["S1"][3]))
        if N[4].strip() not in (".", "idem", ""):
            t.at(5, 19).p(N[4])
            if B[6] != 4499:
                t.at(5, 50).p("CUM LP JR:", Z5._p(Z5.P1_, k["S1"][4]))
    else:
        t.at(2, 0).p("GEEN KLANT (0)")
    t.at(7, 0).p("VOLGENS BESTELLING VAN : ", b["oms"])
    t.at(8, 0).p(" AANT!       TYPE/OMSCHRIJVING                          !PR/ST  €!PRIJS  €!BTW")
    t.at(9, 0).p(LIJN)
    regels, r1 = [], 0.0
    for ln in lijnen(b):
        L = ln["L"]
        r1 += L[4] * ln["recupel"]
        regels.append(pu(IMG_LN, L[4], ln["tekst"], ln["prijs"], ln["prijs"] * L[4], L[3] % 100))
    if r1:
        regels.append(pu(IMG_LN, " ", "RECUPEL", " ", r1, " "))
    if b["korting"]:
        regels.append(pu(IMG_LN, " ", "KORTING", " ", b["korting"], " "))
    regels.append(pu(IMG_LN, " ", "TOTAAL EXCL. BTW  /  INCL. BTW", b["excl"], b["incl"], " "))
    a = 0
    while True:
        t.wis_rijen(10, 23)
        deel = regels[a:a + 10]
        for i, r in enumerate(deel):
            if a + i == len(regels) - 1:
                t.kleur("olijf")
            t.at(10 + i, 0).p(r)
            t.kleur(None)
        laatste = a + 10 >= len(regels)
        t.at(21, 0, 80)
        v = t.invoer("2=BETALINGEN / " + ("EINDE=RETURN : " if laatste else "VOLGENDE LIJNEN=RETURN / EINDE=0 : "),
                     2).strip().upper()
        if v == "2":
            toon_betalingen(t, b)
            continue
        if v in ("PGUP", "^"):
            a = max(0, a - 10)
            continue
        if laatste or v in ("0", "END", "ESC"):
            return
        a += 10


def toon_betalingen(t, b, d=None):
    """DISPLAY ALLE BETALINGEN; met d (Data) daarna een betaling inbrengen zoals CONLBN6 nr 2."""
    while _toon_betalingen(t, b) and d is not None and _nieuwe_betaling(t, d, b):
        pass


BETAAL_CDS = [(1, "CONTANT"), (2, "CHEQUE"), (3, "BET.CHEQ"), (5, "Betaalkrt"), (6, "Sum Up"),
              (qrbetaling.CODE, qrbetaling.NAAM)]


def _kader_codes(t, r=3, k=52):
    t.at(r, k).box(10, 22)
    t.at(r + 1, k + 2).p("BETAAL CD'S")
    for i, (c, oms) in enumerate(BETAAL_CDS):
        t.at(r + 3 + i, k + 2).p(f"{c} = {oms}")


def _wis_kader(r=3, k=52):
    def wis(t):
        for x in range(r, r + 11):
            t.at(x, k, 80 - k)
    return wis


def vraag_betaling(t, rest, referentie, code=1, bedrag=None, rij=21):
    """BIJVOEGEN KASLN (6800-6890): betaalcode + bedrag vragen; bij 7 = QR CODE de kassa laten betalen.
    rest = nog te betalen (voorstel; contant afgerond op 5 cent). Geeft (code, bedrag) of None (0 = einde)."""
    while True:
        t.at(rij, 0, 80)
        c = t.getal(f"{code} BETAALCODE (0=EINDE) : ", 2, "", leeg=code)  # RETURN = {code}
        if c in (0, "ESC"):
            return None
        if c not in [x for x, _ in BETAAL_CDS]:
            continue
        if c == 2:
            t.at(rij + 1, 0, 80).p("CHEQUES INBRENGEN: NIET IN DEZE VERSIE")
            continue
        voorstel = bedrag if bedrag is not None else (round(rest / 5, 2) * 5 if c == 1 else rest)
        t.at(rij + 1, 0, 80)
        g6 = t.getal("BETAALD BEDRAG IN EUR (0=END): ", 10, f"{voorstel:.2f}", leeg=voorstel)
        if not isinstance(g6, (int, float)) or g6 <= 0:
            continue
        g6 = round(g6, 2)
        if rest and g6 > round(rest / 5, 2) * 5 + .05 and g6 > rest + .005:
            t.at(rij + 1, 0, 80).p("BETAALD BEDRAG IS GROTER DAN HET TE BETALEN BEDRAG")
            continue
        if c == qrbetaling.CODE:
            t.at(rij + 1, 0, 80).p(f"QR-BETALING {g6:.2f} EUR - WACHTEN OP DE KASSA ...")
            ok, melding = qrbetaling.betaal(g6, referentie, t)
            t.at(rij + 1, 0, 80)
            if not ok:
                t.invoer(f"{melding} (DRUK RETURN) : ", 2)
                continue
        return c, g6


def _nieuwe_betaling(t, d, b):
    """BIJVOEGEN KASLN, in de werkkopie. Geeft True als er een betaling bijkwam."""
    bet = betalingen(b)
    rest = round(b["incl"] - sum(x for _, x, c in bet if c != 4), 2)
    _kader_codes(t)
    try:
        r = vraag_betaling(t, rest, f"BON{b['nr']}")
    finally:
        _wis_kader()(t)
    if r is None:
        return False
    bonwerk.voeg_betaling(d, b["nr"], r[1], r[0], "QR" if r[0] == qrbetaling.CODE else "")
    t.at(22, 0, 80).p(f"BETALING {r[1]:.2f} EUR BEWAARD IN DE WERKKOPIE")
    return True


def verbeteren(t, d, b):
    """VERBETEREN KASLN (3110-3290), als correctie in de werkkopie."""
    while True:
        _toon_betalingen(t, b, vraag=False)
        bet = betalingen(b)
        if not bet:
            t.at(23, 0, 80)
            t.invoer("DRUK RETURN : ", 2)
            return
        if b["fcd"] == 9:
            t.at(23, 0, 80)
            t.invoer("REEDS GEFACTUREERD - DRUK RETURN : ", 2)
            return
        t.at(21, 0, 80)
        n = 1 if len(bet) == 1 else t.getal(" WELKE BETALING WIJZIGEN (0=EINDE): ", 2, "", leeg=0)
        if not isinstance(n, int) or n == 0:
            return
        if not 1 <= n <= len(bet):
            continue
        _, x, c = bet[n - 1]
        _kader_codes(t)
        try:
            t.at(21, 0, 80)
            c0 = t.getal(f"{c} BETAALCD : ", 2, "", leeg=c)  # RETURN = huidige code
            if c0 in (0, "ESC"):
                return
            if c0 not in [y for y, _ in BETAAL_CDS] + [4]:
                continue
            t.at(22, 0, 80)
            g6 = t.getal("BETAALD BEDRAG (EUR): ", 10, f"{x:.2f}", leeg=x)
            if not isinstance(g6, (int, float)) or g6 < 0:
                continue
            if c0 == c and abs(g6 - x) < .005:
                return  # niets gewijzigd: terug naar BONNR (3210 -> 2860)
            if g6 > b["incl"] + .05:
                continue
        finally:
            _wis_kader()(t)
        bonwerk.verbeter_betaling(d, b["nr"], n - 1, g6, c0)
        if len(bet) == 1:
            _toon_betalingen(t, b, vraag=False)
            t.at(23, 0, 80)
            t.invoer("VERBETERD IN DE WERKKOPIE - DRUK RETURN : ", 2)
            return


def _toon_betalingen(t, b, vraag=True):
    """Toont de betalingen; True als er nog een betaling bij mag (niet gefactureerd, niet volledig betaald).
    vraag=False: alleen tonen, zonder melding of DRUK RETURN."""
    t.wis_rijen(14, 23)
    k = _klant(b)
    bet = betalingen(b)
    tot = sum(x for _, x, c in bet if c != 4)
    t.at(14, 0).p(f"Bnr:{b['nr']}").at(14, 15).p(k["N"][1] if k else ".")
    t.at(14, 50).p("T:", f"{b['incl']:8.2f}").at(14, 65).p("B:", f"{tot:8.2f}")
    if not bet:
        t.at(19, 10).p(f" NOG GEEN BETALINGEN BIJ BON {b['nr']}")
    for i, (d, x, c) in enumerate(bet[:6]):
        r = 16 + i
        t.at(r, 0).p(f"BETALING {i + 1}:").at(r, 15).p("dat : ", pu("##,##,##", d) if d else "0")
        t.at(r, 35).p(f"bet bedr : {x:.2f} €").at(r, 60).p(f"bet code : {c}")
    if not vraag:
        return False
    if b["fcd"] == 9:
        t.at(22, 0).p(f"BON : {b['nr']} REEDS GEFACTUREERD")
    elif abs(b["incl"]) < .005 and not bet:
        t.at(22, 0).p(f"BON : {b['nr']} BON ZONDER BEDRAG (TOTAAL 0.00)")
    elif abs(tot - b["incl"]) <= .05:
        t.at(22, 0).p(f"BON : {b['nr']} VOLLEDIG BETAALD")
    elif len(bet) >= 4:
        t.at(22, 0).p(f"TE VEEL BETALINGEN BIJ BONNR.: {b['nr']}")
    else:
        return True
    t.at(23, 0, 80)
    t.invoer("DRUK RETURN : ", 2)
    return False



VERRICHTINGEN = [(5, "UITGAVE MET FACTUUR"), (6, "UITGAVE ZONDER FACTUUR"), (7, "TERUGBETALING"),
                 (8, "INKOMST ZONDER BON"), (9, "ANDERE")]


def kasverrichtingen(t, d):
    """ANDERE KASVERRICHTINGEN (3300-3395): in de werkkopie (betalingen.json "_kas")."""
    t.wis_rijen(12, 23)
    t.at(13, 12).box(8, 32)
    t.at(13, 15).p("VERRICHTINGSCODES")
    for i, (c, oms) in enumerate(VERRICHTINGEN):
        t.at(15 + i, 15).p(f"{c} = {oms}")
    while True:
        t.at(21, 0, 80)
        cv = t.getal("CODE VERRICHTING : ", 2, "", leeg=0)
        if cv in (0, "ESC"):
            return
        if cv in [c for c, _ in VERRICHTINGEN]:
            break
    _kader_codes(t)
    try:
        r = vraag_betaling(t, 0, f"KAS{cv}", bedrag=0.0)
    finally:
        _wis_kader()(t)
    if r is None:
        return
    bonwerk.kasverrichting(d, cv, r[0], r[1])
    t.at(22, 0, 80)
    t.invoer(f"KASVERRICHTING {cv} {r[1]:.2f} EUR BEWAARD IN DE WERKKOPIE (DRUK RETURN) : ", 2)


def groepsbetaling(t, d):
    """BON GROEPSBETALING (5855-6495): één betaling voor meerdere bons van een klant, in de werkkopie."""
    while True:
        t.cls()
        t.at(0, 10).p("BON GROEPSBETALING")
        t.at(2, 0, 69)
        kv = t.invoer("KLANTNR (EINDE=E / GEEN=0) : ", 8).strip().upper()
        if kv in ("E", "ESC", "END"):
            return
        try:
            k0 = int(float(kv or "0"))
        except ValueError:
            continue
        k = Z5._klant(k0) if k0 else None
        t.at(4, 0).p(f"KLNR : {k0}")
        if k:
            t.at(4, 45).p(k["N"][1]).at(5, 45).p(k["N"][2]).at(6, 45).p(k["N"][3][:29])
        gekozen = []   # (bon, al betaald)
        while True:
            t.at(8, 0, 79)
            bv = t.invoer("BONNR (0=EINDE/B=BETAAL) : ", 7).strip().upper()
            if bv == "B":
                break
            if not bv.isdigit() or int(bv) == 0:
                gekozen = []
                break
            m0 = int(bv)
            if any(b["nr"] == m0 for b, _ in gekozen):
                continue
            t.at(9, 0, 80)
            b = _bon(t, m0)
            if b is None:
                continue
            if b["B"][6] != k0:
                t.at(9, 0)
                y = t.getal(f"BON BEHOORT NIET TOT KLANT: {k0} MAAR AAN KLANT: {b['B'][6]} (TERUG =0/OK=1): ", 2,
                            "", leeg=0)
                t.at(9, 0, 80)
                if y != 1:
                    continue
            if b["fcd"] == 9:
                t.at(21, 0, 80)
                t.invoer(f"BON : {m0} IS REEDS GEFACTUREERD (DRUK RETURN) : ", 2)
                t.at(21, 0, 80)
                continue
            t1 = round(sum(x for _, x, c in betalingen(b) if c != 4), 2)
            if t1 >= b["incl"] - .005:
                t.at(9, 0)
                t.invoer(f"BON : {m0} VOLLEDIG BETAALD (DRUK RETURN) : ", 2)
                t.at(9, 0, 80)
                continue
            if not gekozen:
                t.at(10, 0, 69).p(f"{'BON':>7}  {'KLNR':>8}  {'DAT':>8}  {'TOT INCL':>10}  {'BETAALD':>10}")
            rij = 11 + len(gekozen) + 1
            t.at(rij, 0).p(f"{m0:>7}  {b['B'][6]:>8}  {pu('##,##,##', b['B'][2]):>8}  {b['incl']:10.2f}  {t1:10.2f}")
            t.at(21, 0, 80)
            if t.getal("BON OK = 1 / NEE = RETURN : ", 2, "", leeg=0) != 1:
                t.at(rij, 0, 80)
                continue
            gekozen.append((b, t1))
            if len(gekozen) >= 7:
                break
        if not gekozen:
            continue
        tot = round(sum(b["incl"] for b, _ in gekozen), 2)
        t3 = round(sum(x for _, x in gekozen), 2)
        t.at(19, 0, 80).p(f"TOTAAL BONS: {tot:.2f}").at(19, 30).p(f"TOTAAL REEDS BETAALD: {t3:.2f}")
        _kader_codes(t, 2, 56)
        try:
            r = vraag_betaling(t, round(tot - t3, 2), "BONS " + " ".join(str(b["nr"]) for b, _ in gekozen))
        finally:
            _wis_kader(2, 56)(t)
        if r is None:
            continue
        c, g = r
        if g < tot - t3 - .05:
            t.at(20, 0, 80)
            if t.getal("BETAALD BEDRAG IS KLEINER DAN TOTALEN BONS (OK=1/NEE=0): ", 2, "", leeg=0) != 1:
                continue
        # Betalingen boeken bij bons (6340-6480): elke bon zoveel als nog openstaat, tot het bedrag op is
        for b, t1 in gekozen:
            deel = round(min(g, b["incl"] - t1), 2)
            if deel <= 0:
                break
            bonwerk.voeg_betaling(d, b["nr"], deel, c, "GROEP")
            g = round(g - deel, 2)
        t.at(20, 0, 80)
        t.invoer("GROEPSBETALING BEWAARD IN DE WERKKOPIE (DRUK RETURN) : ", 2)

def start(t, d):
    from . import conlbn6w
    naam = conlbn6w.kies_kassa(t)  # FILE SELECTIE (7715): kassa kiezen, of vast volgens het terminalnummer
    if naam is None:
        return
    while True:
        m01 = conlbn6w.laatste_bon(naam)
        t.cls()
        t.at(1, 10).p("CONSULTEREN EN VERBETEREN VAN Y2K BONS - KASBOEKINGEN  - ALAIN -")
        t.at(3, 62).p(f"Lst BONNR: {m01}")
        t.box(8, 40, 3, 7)
        t.at(4, 10).p("BONS                     = 1")
        t.at(5, 10).p("BONBETALINGEN            = 2")
        t.at(6, 10).p("VERBETEREN BONBETALINGEN = 3")
        t.at(7, 10).p("BON GROEPSBETALING       = 4")
        t.at(8, 10).p("ANDERE KASVERRICHTINGEN  = 5")
        t.at(23, 0).kleur("grijs").p(f"WERKKOPIE ({naam}) - wijzigingen gaan naar PYTHON\\werkkopie, NIET naar de Wang"[:79]).kleur(None)
        t.at(10, 10, 69)
        v = t.invoer("EINDE = 0 : ", 2).strip()
        if v in ("0", "", "END", "ESC"):
            return
        if v == "4":
            groepsbetaling(t, d)
            continue
        if v == "5":
            kasverrichtingen(t, d)
            continue
        if v == "1":
            conlbn6w.wijzigen(t, d, naam, m01)
            continue
        if v not in ("2", "3"):
            continue
        while True:
            t.at(12, 0, 79)
            m0 = t.invoer("BONNR (0=EINDE) : ", 7).strip()
            if not m0.isdigit() or int(m0) == 0:
                break
            b = _bon(t, int(m0))
            if b is None:
                continue
            if v == "3":
                verbeteren(t, d, b)
            else:
                toon_betalingen(t, b, d)
