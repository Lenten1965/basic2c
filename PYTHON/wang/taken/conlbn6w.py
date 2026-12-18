"""
CONLBN6 job 1 - WIJZIGEN BONHOOFD / LIJN (665-2495), in de WERKKOPIE.

Verloop zoals global5:
  BONNR (voorstel = laatste bon)  ->  klant (9995) + "KLANT:" (14110: nr / naam / 0 / 99999 = nieuwe gegevens)
  -> "LEV. VOLGENS BONNR. OF BESTEL VAN"  ->  elke bonlijn (1210-1915):
     TE WIJZIGEN: TYPE=1 / AANTAL=2 / PRIJS=3 / BTWCD=4 / OMSCHR=5 / RECU=6 / EXT LN=7 / RET=OK
  -> kortingen (1980-2075, opnieuw te geven als het bonbedrag wijzigde)  ->  totaal + betaald
  -> factuurcode (6590, toegelaten codes volgens het terminalnummer)  ->  levering / afhaler (2215-2350)
  -> bewaren (7160)  ->  vorige / volgende bon van de klant (2375-2495) en opnieuw BONNR.
Een gefactureerde bon (factuurcd 9) kan alleen bekeken worden, zoals op de Wang.

De Wang-platters worden NIET gewijzigd: de gewijzigde bon gaat naar PYTHON\\werkkopie\\bons\\<KASSA>_<bonnr>.json
(dezelfde vorm als de bons van BNLEVC5, zodat alle programma's de gewijzigde bon zien), de stock naar
de werkkopie van de lijsten. Afwijkingen: de stock wordt bij het bewaren van de bon aangepast (op de Wang
per gewijzigde lijn); ESC = alles van deze bon annuleren; het recupelbedrag wordt niet tegen de
recupeltabel gecontroleerd; de klantketting (vorige/volgende bon) van de Wang wordt niet herschreven.
"""
import datetime as dt

from .. import artindex, bonwerk, config
from ..data import Gelijktijdig, s4_plus, sleutel
from ..gemeen import pu
from ..platters import open_platter
from ..prijzen import Rekenaar, artikel_codes, wround
from ..wangbestand import tekst
from . import bnlevc5 as BL
from . import zoekkl5 as Z5
from .kasverk0 import _kasboek
from .zkart4 import _verkoopfile
from .zoekkl08 import E0, bonhoofd, lijnen

IMG_LN = "#### ! #################################################!##,###.##!##,###.##! ##"
FACT_CD = ["Wachten", "Te factureren", "Project", "Waarborg", "-", "Foutief", "Wordt afgeh.",
           "Bon znd fact", "Spec. factuur", "Gefactureerd"]
AFHAAL = [" ", "Wordt Nu afgehaald", "Klaar zetten", "Te leveren", "Opbellen indien binnen",
          "Leveren op afroep", "Te plaatsen ", "Wordt afgehaald", " ", " "]
LIJN = "-" * 80
KASSAS = {1: "T1AFILE", 2: "T2AFILE", 3: "T3AFILE", 4: "WEKLIENT", 5: "KLIENTD", 6: "T1GFILE"}
# 7730 ON T0 GOTO: deze terminals werken altijd met dezelfde kassa (geen keuzemenu)
TERMINAL_KASSA = {3: 5, 4: 1, 5: 4, 6: 2, 10: 4, 14: 3}


class Annuleer(Exception):
    """ESC: de wijzigingen aan deze bon niet bewaren."""


def _esc(x):
    if x == "ESC":
        raise Annuleer
    return x


def terminal():
    try:
        return int(config.station().get("terminal", 1))
    except (TypeError, ValueError):
        return 1


# ------------------------------------------------------------------ kassa (FILE SELECTIE 7715)
def kies_kassa(t):
    """Geeft de naam van het stuurbestand (T2AFILE...) of None (0 = einde)."""
    o2 = TERMINAL_KASSA.get(terminal())
    if o2:
        return KASSAS[o2]
    t.cls()
    t.at(2, 10).p("CONSULTEREN EN VERBETEREN VAN Y2K BONS - ALAIN -  ")
    t.at(6, 10).p("6 = TEST EUROBON").at(7, 10).p("5 = DEPAGAS       ").at(8, 10).p("4 = ELEKTR. WIT (SAM)")
    t.at(9, 10).p("3 = TOONZAAL 3 (MX)").at(10, 10).p("2 = TOONZAAL 2 (M+D)")
    t.at(11, 10).p("1 = TOONZAAL 1 (NIET GEBRUIKEN)").at(13, 10).p("0 = EINDE")
    while True:
        t.at(15, 10, 70)
        o2 = t.getal("WELKE JOB : ", 2, "", leeg=None)
        if o2 in (0, "ESC"):
            return None
        if isinstance(o2, int) and 2 <= o2 <= 6:
            return KASSAS[o2]


def laatste_bon(naam):
    """7885: M0 = A2(3) - 1."""
    try:
        return max(0, int(bonwerk.stuur(naam)[3]) - 1)
    except (KeyError, ValueError, TypeError, OSError):
        return 0


# ------------------------------------------------------------------ bon laden
def _iso(ddmmjj):
    j = ddmmjj % 100
    return f"{2000 + j if j < 80 else 1900 + j:04d}-{ddmmjj // 100 % 100:02d}-{ddmmjj // 10 ** 4:02d}"


def _ddmmjj(iso):
    j, m, d = (int(x) for x in iso.split("-"))
    return d * 10 ** 4 + m * 100 + j % 100


def _zoek_type(tekst_):
    """Typenr van een bonlijn (tekst 'TYPE,omschrijving') -> (lijst, lijn) of (None, None)."""
    if not tekst_ or tekst_.startswith("/") or "," not in tekst_:
        return None, None
    k = sleutel(tekst_.split(",")[0])
    exact = [r for r in artindex.zoek(k) if r[0] == k]
    return (exact[0][1], exact[0][2]) if exact else (None, None)


def _kasboek_betalingen(b):
    r, w0 = [], b["B"][10]
    while w0 and len(r) < 20:
        try:
            W = _kasboek(w0)
        except (ValueError, IndexError, TypeError):
            break
        bedrag = W[5] / 100 if W[4] % 10 == 1 else round(W[5] / E0, 2)
        r.append({"code": int((W[4] % 100) / 10), "bedrag": round(bedrag, 2), "rek": "", "cheque": "",
                  "emittent": "", "datum": _iso(W[2]) if W[2] else ""})
        w0 = W[8]
    return r


def laad(naam, b):
    """De bon als werkkopie-bon (vorm van BNLEVC5). Een bon die al in de werkkopie staat: een kopie daarvan."""
    if b.get("werk"):
        w = dict(b["werk"])
        w["lijnen"] = [dict(x) for x in w["lijnen"] if x["btw"] != 9]
        w["betalingen"] = [dict(x) for x in w["betalingen"]]
        w["levering"] = dict(w.get("levering") or {"afhaalcd": 0, "adres": "idem", "datum": "",
                                                   "afhaler": ["Idem", ".", "."]})
        w["levering"]["afhaler"] = list(w["levering"].get("afhaler") or ["Idem", ".", "."])
        w.setdefault("afdeling", naam)
        return w
    m0, B, d9 = b["nr"], b["B"], b["d9"]
    rec, _ = open_platter("D1D").waarden(m0 // 2 + 1000)
    raw = rec[m0 % 2]
    try:
        r3, _ = open_platter("D1D").waarden(m0 // 2 + 21000)
        b3 = r3[m0 % 2]
        afhaler = [tekst(b3[0:30]) or ".", tekst(b3[30:60]) or ".", tekst(b3[60:90]) or "."]
    except (ValueError, IndexError, TypeError, OSError):
        afhaler = ["Idem", ".", "."]
    ln_ = []
    for ln in lijnen(b):
        L = ln["L"]
        lijst, lijn = _zoek_type(ln["tekst"])
        ln_.append({"aantal": L[4], "tekst": ln["tekst"], "prijs": ln["prijs"], "totaal": wround(ln["prijs"] * L[4], 2),
                    "recupel": ln["recupel"], "btw": L[3] % 100, "code": "", "lijst": lijst, "lijn": lijn,
                    "verkgroep": L[3] // 100 % 100})
    def eur(v):
        return v / 100 if d9 == 1 else round(v / E0, 2)
    return {"nr": m0, "offerte": False, "afdeling": naam, "kasverkoop": False, "datum": _iso(B[2]),
            "klantnr": B[6], "klant": str(B[6]), "naam": "", "nieuwe_klant": None, "omschrijving": b["oms"],
            "vorige_bon_klant": B[8], "volgende_bon_klant": B[5], "fact_nr": B[1], "bron": "D1D",
            "lijnen": ln_, "korting_goederen": eur(B[3]), "korting_contant": eur(B[4]), "excl": b["excl"],
            "btw_bedrag": round(b["incl"] - b["excl"], 2), "totaal": b["incl"], "recupel": 0.0,
            "factuurcd": b["fcd"], "betalingen": _kasboek_betalingen(b), "saldo": 0.0,
            "levering": {"afhaalcd": B[7] // 10 % 10, "datum": tekst(raw[62:77]), "adres": tekst(raw[77:124]),
                         "afhaler": afhaler},
            "per_btw": {}}


# ------------------------------------------------------------------ rekenen
def totalen(d, w):
    """AFSLUITEN BON (2095-2150): kortingen per BTW-tarief, recupel erbij, BTW per tarief."""
    E, E2 = {}, {}
    for ln in w["lijnen"]:
        E[ln["btw"]] = E.get(ln["btw"], 0.0) + ln["prijs"] * ln["aantal"]
        E2[ln["btw"]] = E2.get(ln["btw"], 0.0) + ln["recupel"] * ln["aantal"]
    e8 = sum(E.values())
    kg, kc = w["korting_goederen"], w["korting_contant"]
    if kg or kc:
        if e8:
            if kg:
                k8 = kg / e8
                E = {b: wround(v * (1 - k8), 2) for b, v in E.items()}
                e8 = sum(E.values())
            if kc and e8:
                k7 = kc / e8
                E = {b: wround(v * (1 - k7), 2) for b, v in E.items()}
    for b, v in E2.items():
        E[b] = E.get(b, 0.0) + v
    excl = round(sum(E.values()), 2)
    btw = round(sum(wround(v * d.btw_procent(b), 2) for b, v in E.items() if b), 2)
    return {"excl": excl, "btw_bedrag": btw, "totaal": round(excl + btw, 2), "per_btw": E,
            "recupel": round(sum(E2.values()), 2), "e8": round(sum(ln["prijs"] * ln["aantal"] for ln in w["lijnen"]), 2)}


def betaald(w):
    extra = bonwerk.extra_betalingen(w["nr"])
    return round(sum(x["bedrag"] for x in w["betalingen"] if x["code"] != 4) +
                 sum(x["bedrag"] for x in extra if x["code"] != 4), 2)


# ------------------------------------------------------------------ scherm
class Ctx:
    def __init__(self, d, naam, w, k):
        self.d, self.naam, self.w, self.k = d, naam, w, k
        self.datum = dt.date.today()
        self.rek = Rekenaar(d, self.datum)
        self.a0 = _verkoopfile(k)[0] if k else None
        self.nieuw = w.get("nieuwe_klant")
        self.nr = w["nr"]

    @property
    def gefactureerd(self):
        return self.w["factuurcd"] == 9


def klant_scherm(t, k, w):
    """DISPLAY KLANTGEG (9995) op de rijen 14-19."""
    t.wis_rijen(14, 20)
    if k:
        t.at(14, 4).p(f"KLNR: {k['K7']}").at(14, 20).kleur("geelblok").p(k["N"][1]).kleur(None)
        t.at(15, 20).p(k["N"][2]).at(16, 20).p(k["N"][3][:29])
        t.at(17, 20).kleur("olijf").p("SALDO :").kleur(None).at(17, 28).kleur("geelblok").p(
            pu("###,###.##", k["S1"][6])).kleur(None)
        Z5._toon_betaalcd(t, k, 18, 20, 1)
        if k["P"][10]:
            t.at(19, 20).hl().p("KLANT MET ATTEST ").hl(False)
    else:
        nw = w.get("nieuwe_klant") or {}
        t.at(14, 4).p("KLNR: 0").at(14, 20).p(nw.get("naam", "."))
        if nw:
            t.at(15, 20).p(nw.get("straat", "")).at(16, 20).p(nw.get("stad", "")[:29])


def kop_scherm(t, c):
    """1095-1130."""
    w, k = c.w, c.k
    t.cls()
    t.at(0, 0).p(f"BON NR: {w['nr']}".ljust(16), f"FACT NR: {w.get('fact_nr', 0)}".ljust(16), "BON DATUM:",
                 pu("##,##,##", _ddmmjj(w["datum"])), " ")
    if w["factuurcd"] >= 7:
        t.kleur("olijf").hl().p(" BON BEHANDELD ").hl(False).kleur(None)
    if k:
        N, S = k["N"], k["S"]
        t.at(2, 0).p(f"{k['K']:g}").at(2, 18).p(N[1])
        if k.get("S$", "").strip():
            t.at(2, 50).p("BTW NR   :", k["S$"])
        t.at(3, 18).p(N[2]).at(3, 50).p("TEL NR   : ", Z5.telnr(S[2]))
        t.at(4, 18).p(N[3])
        if k["K7"] != 4499:
            t.at(4, 50).p("CUM VR JR:", Z5._p(Z5.P1_, k["S1"][3]))
        if N[4].strip() not in (".", "idem", ""):
            t.at(5, 19).p(N[4])
            if k["K7"] != 4499:
                t.at(5, 50).p("CUM LP JR:", Z5._p(Z5.P1_, k["S1"][4]))
    else:
        nw = w.get("nieuwe_klant") or {}
        t.at(2, 0).p("0").at(2, 18).p(nw.get("naam", "."))
        t.at(3, 18).p(nw.get("straat", "")).at(4, 18).p(nw.get("stad", ""))
    t.at(7, 0).p("VOLGENS BESTELLING VAN : ", w["omschrijving"])
    t.at(8, 0).p(" AANT!       TYPE/OMSCHRIJVING                          !PR/ST  €!PRIJS  €!BTW")
    t.at(9, 0).p(LIJN)


def toon_lijn(t, rij, ln, laatste):
    t.at(rij, 0, 160)
    if laatste:
        t.kleur("olijf")
    t.at(rij, 0).p(pu(IMG_LN, ln["aantal"], ln["tekst"], ln["prijs"], ln["prijs"] * ln["aantal"], ln["btw"]))
    t.kleur(None)


# ------------------------------------------------------------------ ingaves bij een artikel (10400)
def _artikel(c, ln):
    if ln.get("lijst") and ln.get("lijn"):
        lijst = c.d.lijst(ln["lijst"])
        if lijst is not None and lijst.artikels[ln["lijn"]] is not None:
            return lijst, ln["lijn"], lijst.artikels[ln["lijn"]]
    return None, None, None


def _aantal(t, standaard):
    """17035: AANT 0=onj."""
    while True:
        t.at(21, 0, 79).hl().p(BL._n(standaard)).hl(False).at(21, 5)
        x = _esc(t.getal("AANT 0=onj : ", 4, "", leeg=standaard))
        if not isinstance(x, (int, float)) or x == 0:
            return None
        if x == int(x):
            t.at(22, 0, 79)
            return int(x)


def _prijs(t, c, lijst, a, vrij, oud, w_):
    """17355 / 17495: geeft (soort, waarde) of None (F = annuleren)."""
    while True:
        if vrij:
            if w_ in (3, 7):
                t.at(21, 0, 79)
            else:
                t.at(21, 20, 59)
            if oud is not None:
                t.p(f"{BL._n(oud)} €  ")
            p = _esc(t.invoer("ONDERD CD(Wxxx)-PRIJS(xx/=BTW inb)-F=FOUT: ", 10)).strip().upper()
            if p == "" and oud is not None:
                return "B", oud
            if p[:1] in ("W", "B"):
                t.at(22, 0, 79).p("WIT/BRUINCODE NIET IN DEZE VERSIE")
                continue
            keuze = BL._lees_prijs(p)
            if keuze and keuze[0] in ("C", "P"):
                keuze = None
        else:
            code = BL._standaard_code(c.k, c.a0, lijst, a)
            t.at(21, 22, 57)
            p = _esc(t.invoer("C(x.xx)-P(x)-PRIJS(xx/=BTW inb)-F=FOUT: ", 8, BL._code_tekst(code)))
            keuze = BL._lees_prijs(p)
        t.at(22, 0, 79)
        if keuze is None:
            continue
        if keuze[0] == "F":
            return None
        return keuze


def _btw(t, c, standaard):
    """17165: BTW OK ? (OK=RETURN)."""
    while True:
        _btw_codes(t, c)
        t.at(22, 0, 49).hl().p(standaard).hl(False).at(22, 5)
        b = _esc(t.getal("BTW OK ? (OK=RETURN) : ", 1, "", leeg=0))
        t.at(23, 0, 79)
        if b == 0:
            return standaard
        if isinstance(b, int) and 1 <= b <= 8 and b != 7:
            return b


def _btw_codes(t, c):
    """9340: kader met de BTW-codes."""
    t.at(0, 0, 21).box(11, 20, 0, 0)
    t.at(0, 2).kleur("olijf").p("BTW CODES")
    tekst_ = c.d.btw_tekst
    for i in range(1, 10):
        t.at(1 + i, 0, 21).at(1 + i, 2).p(f"{i} = {tekst_[i - 1].strip() if i <= len(tekst_) else ''}")
    t.kleur(None)


def ingave(t, c, w_, ln, vrij, lijst, lijn, a, tekst_):
    """INGAVES BIJ (NIEUW) ARTIKEL (10400). w_ = 1 (type), 3 (enkel prijs), 7 (nieuwe lijn).
    Geeft de nieuwe lijn of None (geannuleerd)."""
    d = c.d
    aantal = ln["aantal"] if ln else 1
    btw = ln["btw"] if ln and ln["btw"] else 0
    if not btw:
        btw = (artikel_codes(a)["btw"] if a else 0) or 3
    if w_ != 3:
        aantal = _aantal(t, aantal if w_ == 1 else 0) if w_ == 1 else _aantal(t, 0)
        if aantal is None:
            return None
    keuze = _prijs(t, c, lijst, a, vrij, ln["prijs"] if (ln and w_ == 3) else None, w_)
    if keuze is None:
        return None
    if w_ != 3:
        btw = _btw(t, c, btw)
    pct = d.btw_procent(btw)
    soort, waarde = keuze
    r4 = c.rek.recupel(a) if a else (ln["recupel"] if ln and w_ == 3 else 0.0)
    if soort == "P":
        pr = c.rek.prijs(lijst, a, waarde, btwcode=btw)
        h8 = pr.excl - (r4 if pr.excl else 0)
    elif soort == "C":
        pr = c.rek.prijs(lijst, a, 1, btwcode=btw, coef=waarde)
        h8 = pr.excl - (r4 if pr.excl else 0)
    elif soort == "I":
        h8 = wround(waarde / (1 + pct), 2)
    else:
        h8 = waarde
    if vrij and w_ != 3:  # 17255 recupel bij /-artikel
        t.at(22, 0, 79)
        x = _esc(t.getal(" RECUPEL BIJDRAGE (BTW INCL.) : ", 6, "", leeg=0))
        r4 = wround(x / (1 + pct), 2) if isinstance(x, (int, float)) else 0.0
    p0 = h8 - r4 if soort == "I" else h8
    if p0 < 0:
        return None
    p0 = wround(p0, 2)
    if a and p0:  # 10900 controle op te kleine winst
        ink = c.rek.inkoop(lijst, a)[0]
        c3 = round(p0 / ink, 3) if ink else 0
        if 0 < c3 < 1:
            while True:
                t.at(22, 0, 79)
                j = _esc(t.getal(" PRIJS TE LAAG (OK=1 / NEE=0) : ", 1, "2"))
                if j in (0, 1):
                    break
            if j == 0:
                return None
    nieuw = dict(ln) if ln else {}
    nieuw.update({"aantal": aantal, "tekst": tekst_[:71], "prijs": p0, "totaal": wround(p0 * aantal, 2),
                  "recupel": wround(r4, 2), "btw": btw, "code": BL._code_tekst((soort, waarde)) if soort in "CP" else "",
                  "lijst": lijst.naam if a else None, "lijn": lijn if a else None,
                  "verkgroep": (a["C7"][5] or lijst.hoofd["C5"][0]) if a else 0})
    return nieuw


def _zoek(t, c, v):
    scherm = t.bewaar_scherm()
    r = BL._zoek_artikel(t, c.d, v.strip())
    if r is None:
        t.at(22, 0)
        _esc(t.invoer("DRUK RETURN : ", 2))
        t.herstel_scherm(scherm)
        return None
    lijst, lijn = r
    a = lijst.artikels[lijn]
    BL._toon_artikel(t, c.d, c.rek, lijst, lijn, a)
    return lijst, lijn, a, scherm


# ------------------------------------------------------------------ lijnen (1210-1915)
def wijzig_lijnen(t, c):
    w = c.w
    lijnen_ = w["lijnen"]
    if not lijnen_:
        lijnen_.append({"aantal": 0, "tekst": "/LEGE LIJN", "prijs": 0.0, "totaal": 0.0, "recupel": 0.0,
                        "btw": 3, "code": "", "lijst": None, "lijn": None, "verkgroep": 0})
    kop_scherm(t, c)
    rij, i = 10, 0
    while i < len(lijnen_):
        ln = lijnen_[i]
        toon_lijn(t, rij, ln, i == len(lijnen_) - 1)
        t.wis_rijen(19, 23)
        t.at(21, 0)
        x = _esc(t.getal("TE WIJZIGEN:TYPE=1/AANTAL=2/PRIJS=3/BTWCD=4/OMSCHR=5/RECU=6/EXT LN=7/RET=OK:", 2, "", leeg=0))
        if not isinstance(x, int) or not 0 <= x <= 7:
            continue
        if x == 0 or c.gefactureerd:
            i += 1
            rij = rij + 1 if rij < 16 else 10
            continue
        scherm = t.bewaar_scherm()
        vrij = ln["tekst"].startswith("/") or "," not in ln["tekst"]
        if x == 1:  # TYPE (1280-1360, 5340)
            t.at(22, 0, 80)
            oud = ln["tekst"].split(",")[0][:20]
            v = _esc(t.invoer("NIEUW TYPE : ", 20, "", schaduw=oud)).strip()
            if v in ("", "0") or v == oud:
                t.herstel_scherm(scherm)
                continue
            if v.startswith("/"):  # 5555: nieuw type is een /-artikel: enkel het recupelbedrag
                pct = c.d.btw_procent(ln["btw"] or 3)
                t.at(22, 40, 39).p(f"{BL._n(wround(ln['recupel'] * (1 + pct), 2))}  ")
                r = _esc(t.getal("RECUPELBEDRAG  (INCL BTW) : ", 6, "", leeg=wround(ln["recupel"] * (1 + pct), 2)))
                if isinstance(r, (int, float)):
                    ln.update(tekst=v[:71], recupel=wround(r / (1 + pct), 2), lijst=None, lijn=None, code="",
                              btw=ln["btw"] or 3)
                t.herstel_scherm(scherm)
                continue
            z = _zoek(t, c, v)
            if z is None:
                continue
            lijst, lijn, a, _ = z
            n = ingave(t, c, 1, ln, False, lijst, lijn, a, f"{a['A6']},{a['B6']}")
            t.herstel_scherm(scherm)
            if n is not None:
                lijnen_[i] = n
            continue
        if x == 2:  # AANTAL (1370-1435)
            t.at(22, 0, 80).p(f"{BL._n(ln['aantal'])} ")
            a4 = _esc(t.getal("AANTAL : ", 5, "", leeg=ln["aantal"]))
            if isinstance(a4, (int, float)) and a4 >= 0 and a4 == int(a4) and a4 != ln["aantal"]:
                ln["aantal"] = int(a4)
                ln["totaal"] = wround(ln["prijs"] * ln["aantal"], 2)
            t.herstel_scherm(scherm)
            continue
        if x == 3:  # PRIJS (1445-1645)
            lijst, lijn, a = (None, None, None) if vrij else _artikel(c, ln)
            if not vrij and a is None:
                lijst, lijn = _zoek_type(ln["tekst"])
                if lijst:
                    ln.update(lijst=lijst, lijn=lijn)
                    lijst, lijn, a = _artikel(c, ln)
            if not vrij and a is None:
                t.at(22, 0, 80)
                _esc(t.invoer("TYPE NIET GEVONDEN IN DE STOCKLIJSTEN (DRUK RETURN) : ", 2))
                t.herstel_scherm(scherm)
                continue
            if a is not None:
                BL._toon_artikel(t, c.d, c.rek, lijst, lijn, a)
            n = ingave(t, c, 3, ln, vrij, lijst, lijn, a, ln["tekst"])
            t.herstel_scherm(scherm)
            if n is not None:
                n["recupel"] = ln["recupel"]
                n["btw"] = ln["btw"]
                lijnen_[i] = n
            continue
        if x == 4:  # BTW CD (1655-1730)
            b01 = ln["btw"]
            attest = False
            while True:
                _btw_codes(t, c)
                t.at(22, 0, 79).p(f"{b01} ")
                b0 = _esc(t.getal("BTW CD : ", 2, "", leeg=b01))
                if b0 in (b01, 0) or not isinstance(b0, int):
                    break
                if not 1 <= b0 <= 8 or b0 == 7:
                    continue
                if c.k and c.k["P"][10] and not attest and b0 in (2, 3):
                    t.at(22, 50).p("KLANT MET ATTEST")
                    attest = True
                    continue
                tarieven = {x_["btw"] for j, x_ in enumerate(lijnen_) if j != i and x_["aantal"] and
                            (x_["prijs"] or x_["recupel"])}
                if b0 not in tarieven and len(tarieven) >= 3:
                    t.at(22, 50, 29).p(" MEER DAN 3 BTW-TARIEVEN NIET TOEGELATEN")
                    continue
                ln["btw"] = b0
                break
            t.herstel_scherm(scherm)
            continue
        if x == 5:  # OMSCHRIJVING (1740-1750)
            t.at(21, 0, 160).p("NIEUWE OMSCHRIJVING : ")
            t.at(22, 0)
            v = _esc(t.invoer(None, 71, ln["tekst"])).rstrip()
            if v:
                ln["tekst"] = v[:71]
            t.herstel_scherm(scherm)
            continue
        if x == 6:  # RECUPELBEDRAG (1760-1870)
            pct = c.d.btw_procent(ln["btw"] or 3)
            oud = wround(ln["recupel"] * (1 + pct), 2)
            t.at(22, 0, 80).p(BL._n(oud)).at(22, 10)
            r = _esc(t.getal("NIEUW RECUPELBEDRAG  (INCL BTW) : ", 6, "", leeg=oud))
            if isinstance(r, (int, float)) and r >= 0:
                ln["recupel"] = wround(r / (1 + pct), 2)
            t.herstel_scherm(scherm)
            continue
        if x == 7:  # EXT LN (14390): nieuwe lijn achteraan de bon
            t.wis_rijen(19, 23)
            t.at(21, 0)
            v = _esc(t.invoer("GEEF TYPE : ", 20)).strip()
            if v in ("", "0", "."):
                t.herstel_scherm(scherm)
                continue
            if v.startswith("/"):
                n = ingave(t, c, 7, None, True, None, None, None, v)
            else:
                z = _zoek(t, c, v.upper())
                if z is None:
                    continue
                lijst, lijn, a, _ = z
                n = ingave(t, c, 7, None, False, lijst, lijn, a, f"{a['A6']},{a['B6']}")
            t.herstel_scherm(scherm)
            if n is None:
                continue
            lijnen_.append(n)
            i = len(lijnen_) - 1
            rij = rij + 1 if rij < 16 else 10
            continue
    return True


# ------------------------------------------------------------------ kortingen (1980-2075)
def kortingen(t, c, gewijzigd):
    w = c.w
    tot = totalen(c.d, w)
    e8 = tot["e8"]
    sw2 = False
    if gewijzigd and (w["korting_goederen"] or w["korting_contant"]):
        sw2 = True
        w["korting_goederen"] = w["korting_contant"] = 0.0
    dt_plan = w.get("klantnr") == 15886

    def contant_dt():
        w["korting_contant"] = wround((e8 - w["korting_goederen"]) * .02, 2)

    if dt_plan:
        contant_dt()
    while True:
        t.wis_rijen(19, 23)
        t.at(19, 0).p("KORTING GOEDEREN:", pu("##,###.##", w["korting_goederen"]), "€")
        t.at(19, 30).p("KORTING CONTANT:", pu("##,###.##", w["korting_contant"]), "€")
        t.at(19, 58).p("RECUPEL : ", BL._n(tot["recupel"]), "€")
        if sw2:
            keuze = 1
        else:
            t.at(21, 0)
            keuze = _esc(t.getal("TE WIJZIGEN:KORT GOED=1/KORT CONT=2/RET=OK", 2, "", leeg=0))
        if keuze == 0 or c.gefactureerd:
            return
        if keuze == 1:
            while True:
                t.at(22, 0, 80).p(f"{BL._n(w['korting_goederen'])}€")
                k3 = _esc(t.getal("   NIEUWE KORTING GOEDEREN (0=geen/.xx=%/Neg get=bedr): ", 10, "", leeg=5))
                if k3 == 5:
                    break
                if not isinstance(k3, (int, float)) or k3 >= 1:
                    continue
                v = 0.0 if k3 == 0 else (abs(k3) if k3 < 0 else wround(e8 * k3, 2))
                if e8 and v / e8 > .4:
                    continue
                w["korting_goederen"] = v
                break
            if dt_plan:
                contant_dt()
                sw2 = False
                continue
            if not sw2 and not w["korting_contant"]:
                continue
            keuze = 2
        if keuze == 2:
            while True:
                t.at(22, 0, 80).p(f"{BL._n(w['korting_contant'])}€")
                k02 = _esc(t.getal("   NIEUWE KORTING CONTANT (0=geen/.xx%/Neg get=bedr): ", 10, "", leeg=5))
                if k02 == 5:
                    break
                if not isinstance(k02, (int, float)) or k02 >= 1:
                    continue
                basis = e8 - w["korting_goederen"]
                v = 0.0 if k02 == 0 else (abs(k02) if k02 < 0 else wround(basis * k02, 2))
                if basis and v / basis > .05:
                    continue
                w["korting_contant"] = v
                break
            sw2 = False


# ------------------------------------------------------------------ factuurcode (6590)
def factuurcd(t, c, t1):
    w = c.w
    b07 = c.b07
    t.wis_rijen(7, 23)
    if b07 >= 9:
        t.at(8, 0).p(f"FACTUURNUMMER: {w.get('fact_nr', 0)}")
        return b07
    term = terminal()
    t01 = 2 if term == 14 else (1 if term in (1, 2, 3, 8, 11, 12) else 0)
    b7 = b07
    wijzigbaar = not (t01 == 0 and b07 not in (0, 1, 7) or t01 == 2 and b07 not in (0, 1, 2, 7))
    s1 = c.k["S"][1] if c.k else 0
    p6 = any(ln["aantal"] and not ln["prijs"] for ln in w["lijnen"])
    while True:
        if wijzigbaar:
            scherm = t.bewaar_scherm()
            t.at(3, 50, 21).box(11, 20, 3, 50)
            t.at(3, 52).kleur("olijf").p("FACTURATIE CODES")
            for i in range(1, 10):
                t.at(4 + i, 50, 21).at(4 + i, 52).p(f"{i - 1}= {FACT_CD[i - 1]}")
            t.kleur(None)
            t.at(12, 0, 39).p(f"{b7} ")
            x = _esc(t.getal("FACTUUR CODE", 2, "", leeg=b7))
            t.herstel_scherm(scherm)
            if not isinstance(x, int) or not 0 <= x <= 8 or x == 4:
                continue
            if t01 == 0 and x not in (0, 1, 3, 7) or t01 == 2 and x not in (0, 1, 2, 3, 7):
                continue
            if s1 not in (0, 97) and x == 7:
                t.at(21, 0, 79)
                _esc(t.invoer(f"FACTUURCD: {x} niet mogelijk i.g.v. klant MET BTW. - NR (DRUK RETURN) : ", 2))
                t.at(21, 0, 79)
                continue
            if p6 and x in (1, 7):
                t.at(21, 0, 79)
                _esc(t.invoer(f"FACTUURCD: {x} niet mogelijk i.g.v. niet alle prijzen ok.(DRUK RETURN) : ", 2))
                t.at(21, 0, 79)
                continue
            b7 = x
        # 6710: in global5 is T1 bij job 1 altijd 0, waardoor een bon met code 7 nooit code 7 kon houden.
        # Hier telt de echte betaling (niet de automatische kaslijn 4) en mag een bon die al 7 had 7 houden.
        if b7 == 7 and not t1 and b07 != 7:
            t.at(21, 0, 79)
            _esc(t.invoer(f"FACTUURCD: {b7} niet mogelijk i.g.v. geen betaling ingebracht(DRUK RETURN) : ", 2))
            t.at(21, 0, 79)
            if not wijzigbaar:
                break
            continue
        break
    t.at(12, 0).p(f"FACTUURCD : {b7}  ({FACT_CD[b7]})")
    if b7 == 1:  # 6735: leveringsdatum = vandaag als die meer dan 20 dagen verschilt
        try:
            lev = dt.datetime.strptime(w["levering"]["datum"][:8], "%d,%m,%y").date()
            oud = abs((dt.date.today() - lev).days) > 20
        except ValueError:
            oud = True
        if oud:
            w["levering"]["datum"] = f"{dt.date.today():%d,%m,%y}"
    return b7


# ------------------------------------------------------------------ levering / afhaler (2215-2350)
def levering(t, c):
    lev = c.w["levering"]
    while True:
        a = lev.get("afhaalcd", 0)
        t.at(14, 10, 39).p(f"AFHAALCD: {a} ", AFHAAL[a] if a else "")
        t.at(15, 10, 39)
        if 2 < a < 8 and a in (3, 4, 7):
            t.p(("DATUM          : " if a == 3 else "OP DATUM       : ") + lev.get("datum", ""))
        elif not 2 < a < 8:
            t.p("LEVERINGSDATUM: " + lev.get("datum", ""))
        t.at(16, 10, 69).p("LEVERINGSADRES : ", lev.get("adres", ""))
        af = lev["afhaler"]
        t.at(17, 10, 69).p("GEGEVENS AFHALER : ").at(17, 30).p("NAAM    : ", af[0])
        t.at(18, 30, 49).p("STR+NR  : ", af[1])
        t.at(19, 30, 49).p("GEMEENTE: ", af[2])
        t.at(21, 0, 160)
        x = _esc(t.getal("TE WIJZIGEN: DATUM=1/LEV.ADRES=2/AFHALER=3/AFHAALCD=4/RET=OK : ", 2, "", leeg=0))
        if x == 0 or c.gefactureerd:
            return
        if x == 1:
            t.at(15, 26, 15)
            lev["datum"] = _esc(t.invoer(None, 15, lev.get("datum", ""))).rstrip()
        elif x == 2:
            t.at(16, 26, 53)
            lev["adres"] = _esc(t.invoer(None, 47, lev.get("adres", ""))).rstrip()
        elif x == 3:
            t.at(17, 39, 40)
            af[0] = _esc(t.invoer(None, 30, af[0])).rstrip() or "."
            t.at(18, 39, 40)
            af[1] = _esc(t.invoer(None, 30, af[1])).rstrip() or "."
            t.at(19, 39, 40)
            af[2] = _esc(t.invoer(None, 30, af[2])).rstrip() or "."
        elif x == 4:
            scherm = t.bewaar_scherm()
            t.at(7, 48, 31).box(11, 30, 7, 48)
            t.at(7, 50).kleur("olijf").p("AFHAAL CODES")
            for i in range(1, 10):
                t.at(8 + i, 48, 31).at(8 + i, 50).p(f"{i}= {AFHAAL[i]}")
            t.kleur(None)
            while True:
                t.at(19, 48)
                v = _esc(t.invoer("GEEF NIEUWE CD :", 1, str(a))).strip()
                if v.isdigit():
                    a = int(v)
                    break
            if a in (3, 4, 7):
                while True:
                    t.at(19, 48, 31)
                    v = _esc(t.invoer("DATUM (DDMMJJ):", 6)).strip()
                    try:
                        dd = dt.datetime.strptime(v, "%d%m%y").date()
                        lev["datum"] = f"{dd:%d,%m,%y}"
                        break
                    except ValueError:
                        continue
            lev["afhaalcd"] = a
            t.herstel_scherm(scherm)


# ------------------------------------------------------------------ klant (14110)
def wijzig_klant(t, c):
    """VERANDEREN VAN KLANTNR: RETURN = ongewijzigd."""
    w = c.w
    while True:
        t.at(14, 50, 29)
        v = _esc(t.invoer("KLANT: ", 16)).strip()
        if v == "" or v == str(w.get("klantnr", 0)):
            return
        if v == "0":
            c.k, w["nieuwe_klant"] = None, None
        elif v.startswith("99999"):
            scherm = t.bewaar_scherm()
            t.wis_rijen(0, 9)
            t.at(0, 0).box(8, 43, 0, 0)
            t.at(0, 2).kleur("olijf").p("KLANTGEGEVENS").kleur(None)
            nieuw = BL._nieuwe_klant(t)
            t.herstel_scherm(scherm)
            if nieuw is None:
                continue
            c.k, w["nieuwe_klant"] = None, nieuw
        else:
            s8, nr, _ = Z5._analyse(v)
            if s8 == -1:
                continue
            scherm = t.bewaar_scherm()
            if nr is None:
                nr = Z5._zoek(t, v, s8)
            t.herstel_scherm(scherm)
            k = Z5._klant(nr) if nr else None
            if k is None:
                continue
            c.k, w["nieuwe_klant"] = k, None
        w["klantnr"] = c.k["K7"] if c.k else 0
        w["klant"] = BL._n(c.k["K"]) if c.k else "0"
        w["naam"] = c.k["N"][1] if c.k else (w.get("nieuwe_klant") or {}).get("naam", ".")
        c.a0 = _verkoopfile(c.k)[0] if c.k else None
        klant_scherm(t, c.k, w)


# ------------------------------------------------------------------ stock en bewaren
def _stock(d, oud, nieuw, naam, nr):
    """Stock van de werkkopie aanpassen (5145 OUD AANTAL BIJTEL. / 5200 NIEUW AANTAL AFTREK.):
    de oude bonlijnen terug in stock, de nieuwe eruit (alleen het verschil)."""
    def sleutels(lns):
        uit = {}
        for ln in lns:
            if ln.get("lijst") and ln.get("lijn") and ln["btw"] != 9:
                k = (ln["lijst"], ln["lijn"], ln["prijs"])
                uit[k] = uit.get(k, 0) + ln["aantal"]
        return uit
    o, n = sleutels(oud), sleutels(nieuw)
    per_lijst = {}
    for k in set(o) | set(n):
        delta = n.get(k, 0) - o.get(k, 0)
        if delta:
            per_lijst.setdefault(k[0], []).append((k[1], delta, k[2]))
    for naam_l, regels in per_lijst.items():
        lijst = d.lijst(naam_l)
        if lijst is None:
            continue
        h = lijst.hoofd
        a5 = h["S5"][2] % 10
        for lijn, a0, prijs in regels:
            a = lijst.artikels[lijn]
            if a is None:
                continue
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
            p = prijs * 100 if lijst.euro else round(prijs * E0)
            s4_plus(s4, 2, round(a0 * p))
            s4_plus(s4, 4, round(a0 * (p - ink)))
            s6[0] = max(-99999, min(99999, s6[0]))
            s6[2] = max(-99999, min(99999, s6[2]))
        d.bewaar_lijst(lijst, f"CONLBN6 BON {naam} {nr} GEWIJZIGD: stock " +
                       ", ".join(f"{ln}:{-x:+d}" for ln, x, _ in regels))


def bewaar(d, c, oud_lijnen):
    w = c.w
    tot = totalen(d, w)
    lns = [x for x in w["lijnen"] if x["btw"] != 9]
    for ln in lns:
        ln["totaal"] = wround(ln["prijs"] * ln["aantal"], 2)
    if tot["recupel"]:
        lns.append({"aantal": 1, "tekst": "/RECUPEL BIJDRAGE", "prijs": tot["recupel"], "totaal": tot["recupel"],
                    "recupel": 0.0, "btw": 9, "code": "", "lijst": None, "lijn": None, "verkgroep": 0})
    w["lijnen"] = lns
    w.update(excl=tot["excl"], btw_bedrag=tot["btw_bedrag"], totaal=tot["totaal"], recupel=tot["recupel"],
             per_btw={str(b): v for b, v in tot["per_btw"].items() if v})
    w["saldo"] = round(tot["totaal"] - betaald(w), 2)
    w["gewijzigd_door_conlbn6"] = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}"
    _stock(d, oud_lijnen, lns, c.naam, w["nr"])
    bonwerk.herbewaar_bon(d, c.naam, w)


# ------------------------------------------------------------------ hoofdlus (665-2495)
def wijzigen(t, d, naam, laatste):
    """Job 1. laatste = voorstel voor het eerste bonnr (Lst BONNR)."""
    m0 = laatste
    v07 = 0
    while True:
        t.at(12, 0, 79)
        if m0:
            t.p(f"{m0} ")
        x = t.getal("BONNR (0=EINDE) : ", 7, "", leeg=m0)
        if x in (0, "ESC") or not isinstance(x, int) or x < 0:
            return
        if x > 39999:
            continue
        m0 = x
        try:
            b = bonhoofd(m0)
        except (ValueError, IndexError, TypeError, OSError):
            b = None
        if b is None or not b["B"][2]:
            t.at(22, 0, 80).p(f"BON {m0} BESTAAT NIET")
            continue
        if b["offerte"]:
            t.at(22, 10, 69)
            t.invoer("DIT IS EEN OFFERTEBON (DRUK RETURN)", 2)
            t.at(22, 0, 79)
            continue
        t.at(22, 0, 80)
        try:
            vorige, volgende = _een_bon(t, d, naam, b)
        except Annuleer:
            t.cls()
            t.at(22, 0, 80).p(f"BON {m0}: NIETS GEWIJZIGD (ESC)")
            continue
        except (Gelijktijdig, RuntimeError, OSError) as e:
            t.cls()
            t.at(22, 0, 80).p(f"NIET BEWAARD: {e}"[:79])
            continue
        # 2365-2495: vorige / volgende bon van deze klant tonen, voorstel voor het volgende bonnr
        t.cls()
        bv0 = m0
        if vorige or volgende:
            if v07 == 0:
                m0 = volgende or vorige
            else:
                m0 = volgende if vorige == v07 else vorige
            v07 = bv0
            kl = c_naam = ""
            try:
                bb = bonhoofd(bv0)
                kl = bb["B"][6]
                k = Z5._klant(kl) if kl else None
                c_naam = k["N"][1] if k else ""
            except (ValueError, IndexError, TypeError, OSError):
                pass
            t.at(19, 10).p(f"KLANT : {kl} - {c_naam}")
            t.at(20, 15).p(f"VOLGENDE BON : {volgende}").at(20, 45).p("Datum :", _datum(volgende))
            t.at(21, 15).p(f"VORIGE BON   : {vorige}").at(21, 45).p("Datum :", _datum(vorige))


def _datum(nr):
    if not nr:
        return pu("##,##,##", 0)
    try:
        return pu("##,##,##", bonhoofd(nr)["B"][2])
    except (ValueError, IndexError, TypeError, OSError):
        return pu("##,##,##", 0)


def _een_bon(t, d, naam, b):
    w = laad(naam, b)
    k = Z5._klant(w["klantnr"]) if w.get("klantnr") else None
    c = Ctx(d, naam, w, k)
    c.b07 = w["factuurcd"]
    oud_lijnen = [dict(x) for x in w["lijnen"]]
    oud_bedrag = totalen(d, w)["e8"]
    # klant (710-745)
    t.wis_rijen(13, 23)
    klant_scherm(t, k, w)
    t.at(21, 10).p("LEV. VOLGENS BONNR. OF BESTEL VAN : ", w["omschrijving"])
    if not c.gefactureerd:
        wijzig_klant(t, c)
    else:
        t.at(12, 50).kleur("olijf").hl().p(" BON REEDS GEFACTUREERD").hl(False).kleur(None)
    # tekst bovenaan de bon (1065)
    t.at(21, 45, 35)
    v = _esc(t.invoer(None, 24, w["omschrijving"])).rstrip()
    if not c.gefactureerd:
        w["omschrijving"] = v
    wijzig_lijnen(t, c)
    gewijzigd = abs(totalen(d, w)["e8"] - oud_bedrag) > .004
    kortingen(t, c, gewijzigd)
    tot = totalen(d, w)
    t1 = betaald(w)
    t.at(20, 0, 160).p("TOT. BON INCL BTW : ", pu("##,###.##", tot["totaal"]), "€")
    t.at(20, 40).p("BETAALD BEDR.  :", pu("##,###.##", t1), "€")
    t.at(21, 0)
    _esc(t.invoer("DRUK RETURN : ", 2))
    b7 = factuurcd(t, c, t1)
    # 2170-2205: kaslijn "te factureren" als er nog geen betaling is
    if (b7 != c.b07 or abs(tot["totaal"] - b["incl"]) > .004) and not w["betalingen"] and b7 in (1, 7):
        w["betalingen"].append({"code": 4, "bedrag": tot["totaal"], "rek": "", "cheque": "", "emittent": "",
                                "auto": True, "datum": f"{dt.date.today():%Y-%m-%d}"})
    w["factuurcd"] = b7
    levering(t, c)
    if not c.gefactureerd:
        bewaar(d, c, oud_lijnen)
    return w.get("vorige_bon_klant", 0) or 0, w.get("volgende_bon_klant", 0) or 0
