"""
Taak 13 - OPZOEKEN KLANTEN (ZOEKKL5, D52).

Invoer op rij 22: naam (of begin), klantnummer, telefoon/btw-nummer, postnummer+straat,
adresopstelling (Hoofdletters+kleine letters, bv. SUEREbvba) of F<nr> = uitgaand factuurnummer.
Zoeken in KLIKEY (D19, blokken van 240 sleutels van 15 tekens: 2 bytes gepakt postnr of 9999,
10 tekens tekst, 3 bytes gepakt klantnr*10+soort) zoals regels 1900-3420; 10 per scherm,
met de CONTROLE OP GEVONDEN KLANT (11820).
Detailscherm volgens MASKER KLANTGEG (11450) en 4010-5370, laatste uitgaande factuur
(nieuwe structuur, D23/D24/D25) met:
  0/RETURN = volgende klant, 1 = vorige fact, 5 = volgende fact, PGUP/PGDN = 10 facturen terug/verder,
  3 = verkoopcijfers (A#nnnnn op D14), 4 = detail factuur, 6 = lijst facturen (16 = op printer),
  7 = factuur (J:\\UITGFACT\\UFCnnnnn.TXT) op scherm (17 = op printer), F9 = functietoetsen.
2 (datum onderhoudsbrief wijzigen) en F8 (extra toestel-info: D27/D37/D39/D47/D49) schrijven of
gebruiken platters die niet gekopieerd zijn: in deze versie niet beschikbaar.
Alles alleen lezen, uit de platterkopieën in BACKUP. Er wordt geen klant "bezet" gezet.
"""
import bisect
import datetime as dt
import os
import subprocess

from .. import afdruk, config, pdfmail
from ..gemeen import kies_druk, pu, toon_tekst
from ..platters import open_platter
from ..relaties import dc, relatie, telnr, ufact, ufact_cijfers, ufact_tekst
from ..wangbestand import tekst, unpack

E0 = 40.3399
P1_ = "€-###,###.##"
P2_ = "€#,###.##"
P5_ = "####.## ##################################### -###,###.## E   -###,###.## E  #"
P6_ = "## ! ######################## ! -###,###.##  ! -###,###.##  !##.##"
LIJST_IMG = " #######!##,##,##!-###,###.##!-##,###.##!-###,###.##!##,##,##!#!-###,###.##"
T_IMG = "T : ##.##### ##.##### ##.##### ##.##### ##.##### ##.##### ##.##### ##.#####"
UITGFACT = config.server_pad("UITGFACT")

# C3$(20): betaalcodes. De bronlijst (regel 520) is na 255 tekens afgekapt; de rest is onbekend.
C3 = ["      ", "Klant best opdr", "Reserve", "Eigen fakturatie(huurders)", "Reserve", "Eigenaar Verwittigen",
      "Dossier bij advocaat", "Adres verkeerd", "Klant bestaat niet meer", "Klant failliet", "Geen korting",
      "Betaling norm 30 dagen", "Betaling 60 dagen"] + [f"Betaalcode {i}" for i in range(13, 20)]
C13 = ["     ", "2% cont", "3% cont", "4% cont", "   "]
C14 = ["OUD (PRS 2)", "NIEUW (PRS 1)", "GEEN VAST RECHT", "PRS INCL ADM.KOST"]
L01 = "*" * 80
L2 = "-" * 80


def _p(img, v):
    return img[0] + pu(img[1:], v)


def _bfr_euro(v):
    return round(v / E0, 2)


# ------------------------------------------------------------------ sleutels
_keys = None


def _sleutels():
    """KLIKEY zonder de HEX(FF)-opvulling van de blokken; gesorteerd zoals op schijf."""
    global _keys
    if _keys is None:
        _keys = [b for b in dc("D19", "KLIKEY") if isinstance(b, bytes) and b[:1] != b"\xff"]
    return _keys


def _pack4(n):
    s = f"{int(n):04d}"
    return bytes([int(s[0]) << 4 | int(s[1]), int(s[2]) << 4 | int(s[3])])


def _opzoekkey(n4, s8):
    """OPZOEKKEY VORMEN (9360): N2$ = gepakt postnr (of 9999) + tekst."""
    if s8 == 1 and len(n4) >= 4 and n4[:4].isdigit():
        n02 = n4[4:]
        ac0 = 1 if n02[:1] == "'" else 0
        rest = n02[ac0:]
        n = 0
        while n < len(rest) and rest[n].isalpha():
            n += 1
        x7 = n + ac0
        if n == len(rest) or n >= 7 or x7 <= 0:
            x7 = 7
        return _pack4(n4[:4]) + n4[4:4 + x7].encode("latin-1", "replace")
    return b"\x99\x99" + n4[:10].encode("latin-1", "replace")


def _controle(k, n4, s8):
    """CONTROLE OP GEVONDEN KLANT (11820): True als de klant aan de ingave voldoet."""
    if s8 == 2:
        return True
    if s8 == 1:
        n = (k["N"][3][:4] + k["N"][2]).lower()
    elif s8 == 3:
        n = k["N"][4]
    else:
        n = k["N"][1]
    return n.replace(" ", "")[:len(n4)] == n4[:len(n4)]


def _treffers(n2, n4, s8):
    """Generator van (klantnr*10) voor alle sleutels die met N2$ beginnen en de controle doorstaan."""
    keys = _sleutels()
    i = bisect.bisect_left(keys, n2)
    while i < len(keys) and keys[i][:len(n2)] == n2:
        k1 = unpack(keys[i][12:15], 6)[0]
        i += 1
        if s8 != 2:
            k = _klant(k1 // 10)
            if k is None or not _controle(k, n4, s8):
                continue
        yield k1 // 10


# ------------------------------------------------------------------ klant
def _klant(k4):
    """OPHALEN KLANT (13420) zonder bezet te zetten."""
    if k4 < 20000:
        h0, dev, s0, g1 = 1, "D19", 10000, 5 if k4 < 4499 else 1
    elif 22000 <= k4 <= 29999:
        h0, dev, s0, g1 = 2, "D17", 4000, 2
    else:
        return None
    r = relatie(k4, dev, s0)
    if r is None:
        return None
    K = r["K"]
    r.update(H0=h0, G1=g1, K7=int(K), K5=round(K % 1, 6))
    r["K2"] = int(round(K % 1 * 10)) if g1 == 1 else 0
    t = r["T"]
    r["Tt"] = [None] + [v / 10 ** 5 for v in unpack(t[:32], 7)]  # ##.##### -> T(8)
    S, C = r["S"], r["C"]
    r["KBL0"], r["S$"] = 0, ""
    if h0 != 2:
        if g1 == 1 and r["K2"] == 1:
            r["KBL0"], r["S$"] = 1, r["N"][4]
        elif S[1] != 0:
            r["S$"] = "IN AANVRAAG" if S[1] == 999999922 else "BE" + pu("#,###,###,###", int(C[6] / 10) * 10 ** 9 + S[1])
    e3 = r["T2"][2]
    S1 = list(S)
    for u in range(3, 7):
        S1[u] = S1[u] / 100 if e3 == 1 else _bfr_euro(S1[u])
    r["S1"] = S1
    # OPHALEN EXTRA INFO KLANT (13970): D29 (D27/D37/D39/D47/D49 zijn niet gekopieerd)
    r["EM0"], r["S01"], r["S0"] = "", [None, 0, 0], [[0, 0]] * 9
    if h0 == 1:
        try:
            w, _ = open_platter("D29").waarden(k4 + s0)
            if int(w[0]) == k4:
                v = unpack(w[1], 6)
                r["S0"] = [None] + [[v[2 * i], v[2 * i + 1]] for i in range(8)]
                r["N02"] = [None] + list(w[2:10])
                r["EM0"] = tekst(w[10])
                r["S01"] = [None] + unpack(w[11], 9, True)
        except (ValueError, IndexError, TypeError, FileNotFoundError):
            pass
    r["BG0"] = int(r["S01"][2]) % 10
    r["N"][3] = r["N"][3][:29].rstrip()
    return r


def _betaalcd(r):
    """BEPALEN BETAALCD (10040): (Z, Z1, alarm)."""
    c3 = r["C"][3]
    if c3 != 0:
        if c3 > 20:
            z1 = max(1, int(c3 / 10) - 1)
            z = max(1, c3 - z1 * 10 + 1)
        else:
            z, z1 = c3 + 1, 1
    else:
        z, z1 = 1, 1
    return z, z1, (7 <= z <= 11 or 17 <= z <= 20)


def _toon_betaalcd(t, r, rij, kol, fd0):
    """DISPLAY BETAALCD (9960): alarmcodes in rood, andere (alleen bij FD0=1) in olijf."""
    z, z1, alarm = _betaalcd(r)
    if z > 20:
        return
    txt = C3[z - 1] if fd0 else C3[z - 1][:80 - kol]
    if alarm:
        t.at(rij, kol).kleur("rood").p(txt).kleur(None)
    elif fd0:
        t.at(rij, kol).kleur("olijf").p(txt)
        if z1 > 1:
            t.p("(", C13[z1 - 1] if z1 <= 5 else "", ")")
        t.kleur(None)


# ------------------------------------------------------------------ facturen
def _btw():
    v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
    return v[:50] + [0.0] * (50 - len(v[:50]))


def _fact(f1, k7=None):
    """OPHALEN + BEREKENEN FACTUUR, nieuwe structuur (18180/18370)."""
    f = ufact(f1)
    if f is None:
        return None
    fu1, fu2 = f
    if k7 is not None and fu1[5] != k7:
        return None
    e4 = fu1[9] % 10
    fu3 = list(fu2)
    for u in (1, 2, 3, 4, 6):
        fu3[u] = fu3[u] / 100 if e4 == 1 else _bfr_euro(fu3[u])
    c8 = fu1[8]
    c1, c2, c3, c5, c4 = c8 // 10 ** 5 % 10, c8 // 10 ** 4 % 10, c8 // 10 ** 3 % 10, c8 // 100 % 10, c8 % 100
    if c4 == 0:
        c4 = 28
    f2 = fu1[2]  # DATUM CONVERSIE (16380)
    jj = f2 % 100
    jjjj = 2000 + jj if jj < 80 else 1900 + jj
    b9 = 2 if jjjj * 100 + f2 // 100 % 100 < 199601 else 1
    btw = _btw()
    x1 = fu3[1] + fu3[2] + fu3[3]
    x5 = 0
    for c, b in ((c1, fu3[1]), (c2, fu3[2]), (c3, fu3[3])):
        if c:
            x5 += round(b * btw[(b9 - 1) * 10 + c - 1], 2)
    return {"FU1": fu1, "FU3": fu3, "E4": e4, "C": (c1, c2, c3, c4, c5), "X1": x1, "X5": x5, "X06": x1 + x5,
            "F01": fu1[1], "F02": fu1[6], "F03": fu1[7], "F04": fu1[10]}


def _datum(d):
    """DATUM CONVERTEREN NAAR TEKST (10250)."""
    if not d:
        return "0"
    s = f"{int(d):06d}"
    return f"{s[:2]}-{s[2:4]}-{s[4:6]}"


def _masker_fact(t):
    t.kleur("groen")
    t.at(17, 0, 80).box(1, 79, 17, 0)
    t.at(17, 1).p("FACT NR  :").at(17, 30).p("FAKT DAT : ")
    t.at(18, 0, 80).p("1`BEDR+CD:").at(18, 30).p("TOT EXCL:").at(18, 55).p("BET DT+CD: ")
    t.at(19, 0, 80).p("2`BEDR+CD:").at(19, 30).p("TOT BTW :").at(19, 55).p("KORT CONT: ")
    t.at(20, 0, 80).p("3`BEDR+CD:").at(20, 30).p("TOTAAL  :").at(20, 55).p("SALDO    : ")
    t.kleur(None)


def _toon_fact(t, f, d):
    """DISPLAY FACTUURGEG - NIEUWE STRUCTUUR (11030)."""
    _masker_fact(t)
    fu1, fu3 = f["FU1"], f["FU3"]
    c1, c2, c3, c4, c5 = f["C"]
    groepen = d.verkoopgroepen()
    c4 = min(c4, 98)
    t.at(17, 11).p(fu1[1]).at(17, 41).p(_datum(fu1[2]))
    t.at(17, 60).p(groepen[c4 - 1][:19] if 0 < c4 <= len(groepen) else "")
    for r, b, c in ((18, fu3[1], c1), (19, fu3[2], c2), (20, fu3[3], c3)):
        t.at(r, 10).p(_p(P1_, b)).at(r, 24).p(c)
    t.at(18, 39).p(_p(P1_, f["X1"])).at(19, 39).p(_p(P1_, f["X5"])).at(20, 39).p(_p(P1_, f["X06"]))
    t.at(18, 66).p(_datum(fu1[4])).at(18, 77).p(c5)
    t.at(19, 65).p(_p(P1_, fu3[4]))
    t.at(20, 65).kleur("olijf").p(_p(P1_, fu3[6])).kleur(None)


def _tiende(f, richting, k7):
    """OPSPOREN VAN VOLGENDE/VORIGE 10' FACTUUR (11190/11280)."""
    sleutel = "F02" if richting > 0 else "F03"
    if not f or not f[sleutel]:
        return None
    for _ in range(11):
        n = f[sleutel]
        if not n:
            break
        g = _fact(n, k7)
        if g is None:
            break
        f = g
    return f


def _detail_fact(t, f):
    """Op scherm brengen detailgeg factuur (8900-9340)."""
    t.wis_rijen(18, 23)
    if not f or not f["F04"]:
        t.at(18, 0).p("GEEN DETAIL GEG BESCHIKBAAR")
        return
    e4 = f["E4"]
    f1, i1, r1, k8 = f["F04"], 0, 0.0, 0.0

    def regel(*w):
        nonlocal i1
        if i1 >= 4:
            t.at(22, 10, 70)
            if t.invoer("DRUK RETURN VOOR VERVOLG / 0=EINDE : ", 2).strip() == "0":
                return False
            t.wis_rijen(18, 23)
            i1 = 0
        t.at(18 + i1, 0).p(pu(P5_, *w))
        i1 += 1
        return True

    def bedrag(v):
        return v / 100 if e4 == 1 else _bfr_euro(v)

    while True:
        try:
            p2 = ufact_cijfers(f1)
        except (ValueError, IndexError):
            break
        if p2[1] % 10 ** 5 != f["F01"]:
            break
        if p2[3] // 10 ** 7 == 1:
            p2[2], p2[3], p2[4] = -p2[2], p2[3] % 10 ** 7, -p2[4]
        t3 = p2[3]
        eerste = True
        while True:
            txt, p4 = ufact_tekst(t3)
            vervolg = p4[1] // 10 ** 7 != 0
            e9 = bedrag(p2[2]) if eerste else 0
            k9 = bedrag(p2[4]) if eerste else 0
            a0 = (p4[3] // 100) / 100
            e = e9 if a0 == 0 else round(e9 / a0, 2)
            r = 0 if vervolg else (p4[2] / 100 if e4 == 1 else _bfr_euro(p4[2]))
            if not regel(a0, txt, e, e9, p4[3] % 10):
                return
            if vervolg and p4[2]:
                t3, eerste = p4[2], False
                continue
            if not vervolg:
                r1 += r
                k8 += k9
            break
        f1 += 1
    if r1 and not regel(1, "RECUPEL BIJDRAGE", r1, r1, 9):
        return
    if k8 and not regel(1, "KORTING ", k8, k8, 9):
        return
    if i1:
        t.at(22, 10, 70)
        t.invoer("DRUK RETURN : ", 2)


def _lijst_facturen(t, k, d, printer):
    """LIJST VAN FACTUREN (17010)."""
    kop = pu(LIJST_IMG, "FACTNR", "DATUM", "TOT EXCL", "TOT BTW", "TOT FACT", "BET DAT", "C", "SALDO")
    regels = []
    n = k["P"][3]
    while n:
        f = _fact(n, k["K7"])
        if f is None:
            break
        fu1 = f["FU1"]
        regels.append((n, pu(LIJST_IMG, fu1[1], fu1[2], f["X1"], f["X5"], f["X06"], fu1[4], f["C"][4], f["FU3"][6])))
        n = f["F03"]
    if printer:
        nr = kies_druk(t)
        if nr is None:
            return
        uit = [f"{k['K']:g}" + " " * 12 + k["N"][1], "", kop] + [r for _, r in regels] + ["\f"]
        pad, _ = afdruk.druk_af(uit, nr, f"KLFACT{k['K7']}", mail_aan=k.get("EM0", ""))
        t.at(22, 0, 80).p(afdruk.melding(nr, pad)[:79])
        return
    blad = 0
    while True:
        t.wis_rijen(7, 23)
        t.at(7, 0).kleur("olijf").p("SALDO   :").at(7, 9).p(_p(P1_, k["S1"][6]))
        t.at(7, 30).p(C3[_betaalcd(k)[0] - 1]).kleur(None)
        t.at(8, 0).p(kop)
        deel = regels[blad * 11:(blad + 1) * 11]
        for i, (_, rg) in enumerate(deel):
            t.at(10 + i, 0).p(rg)
        laatste = (blad + 1) * 11 >= len(regels)
        t.at(22, 0, 80)
        v = t.invoer("NR=FCT OP SCHERM / GEEN VERDERE INFO (DRUK RETURN) : " if laatste else
                     "NR=FCT OP SCHERM / RETURN=VOLG PAG / 0=EINDE : ", 2).strip().upper()
        if v in ("PGUP", "^"):
            blad = max(0, blad - 1)
        elif v.isdigit() and 1 <= int(v) <= len(deel):  # klik op een lijn -> factuur op scherm
            _txt_fact(t, deel[int(v) - 1][0], False)
        elif laatste or v in ("0", "END", "ESC"):
            return
        else:
            blad += 1


def _txt_fact(t, f01, printer):
    """TXT FACTUUR OP SCHERM / PRINTER (22650/22750): J:\\UITGFACT\\UFCnnnnn.TXT via WANGprint, formulier 25."""
    if not f01:
        return
    pad = os.path.join(UITGFACT, f"UFC{int(f01):05d}.TXT")
    if not os.path.exists(pad):
        t.at(22, 0, 80).p(f"{pad} NIET GEVONDEN - DRUK RETURN : ")
        t.invoer(None, 2)
        return
    if printer:
        nr = kies_druk(t)
        if nr is None:
            return
        uit, _ = afdruk.druk_bestand(pad, nr, formulier=25,
                                     mail_aan=pdfmail.factuur_adres(f01) if nr == afdruk.EMAIL else "")
        t.at(22, 0, 80).p(afdruk.melding(nr, uit)[:79])
        return
    cmd = afdruk.opdracht(pad, afdruk.PREVIEW, formulier=25)
    if os.path.exists(cmd[0]):
        subprocess.Popen(cmd, cwd=os.path.dirname(cmd[0]))
        return
    with open(pad, encoding="latin-1") as fh:
        regels = ["".join(c if c >= " " else " " for c in r) for r in fh.read().splitlines()]
    toon_tekst(t, f"FACTUUR {f01}", regels)


# ------------------------------------------------------------------ verkoopcijfers
def _verkoopcijfers(t, k, d):
    """Ophalen & Display verkoopgeg (7080): A#nnnnn op D14, kolom per even/oneven jaar."""
    from .inverkgr import pointer, verkoopfile  # werkkopie (taak 27) heeft voorrang
    if k["G1"] != 1 or pointer(k) != 1:
        return
    a8s = verkoopfile(k["K7"])
    if a8s is None:
        return
    jaar = dt.date.today().year % 10
    j0, j01 = (2, 1) if jaar % 2 == 0 else (1, 2)
    groepen = d.verkoopgroepen()
    regels = []
    for i, b in enumerate(a8s, start=1):
        a8 = [None] + list(b)
        if a8[j0] == 0 and a8[j01] == 0:
            continue
        if int(a8[3]) == 9:
            n = int(round(a8[3] % 1 * 100))
            a8_ = "P" + str(n if 0 <= n <= 6 else 0)
        else:
            a8_ = "C" + f"{a8[3]:.2f}"[:4]
        regels.append(pu(P6_, i, (groepen[i - 1] if i <= len(groepen) else "")[:25], a8[j01], a8[j0], a8_))
    kop = [f" {k['K7']}  {k['N'][1]}  UITSPL. ZAKENCIJFER VIA ARTIKELGROEP ",
           " " + pu(P6_, "GR", "OMSCH", "Vor.jr  E", "Huid.jr  E", "CD"), " " + L2[:79]]
    blad = 0
    while True:
        t.cls()
        for i, r in enumerate(kop):
            t.at(1 + i, 0).p(r)
        deel = regels[blad * 17:(blad + 1) * 17]
        for i, r in enumerate(deel):
            t.at(4 + i, 1).p(r)
        if (blad + 1) * 17 >= len(regels):
            rij = 4 + len(deel)
            t.at(rij, 1).p(L2[:79])
            t.at(rij + 1, 1).p(pu(P6_, " ", "TOTALEN", k["S1"][3], k["S1"][4], " "))
            t.at(rij + 3, 1)
            v = t.invoer("DRUK RETURN (OPNIEUW=1) : " if blad else "DRUK RETURN : ", 2).strip()
            if v == "1" and blad:
                blad = 0
                continue
            return
        t.at(22, 1)
        if t.invoer("DRUK RETURN VOOR VERVOLG : ", 2).strip() == "0":
            return
        blad += 1


# ------------------------------------------------------------------ detail
def _masker_klant(t, k):
    """MASKER KLANTGEG (11450)."""
    g1, c = k["G1"], k["C"]
    t.cls()
    t.kleur("groen")
    if g1 == 5:
        t.at(0, 16).p("-> SRT CONTRACT:")
    t.at(0, 49).p("WON/DEP NR:" if g1 == 2 else "BTW nr----:")
    t.at(1, 1).p("NAAM----:").at(1, 49).p("TEL. nr   :")
    t.at(2, 1).p("STRAAT--:").at(2, 49).p("GSM  nr   :")
    t.at(3, 1).p("STAD----:").at(3, 49).p("FAX  nr   :")
    if k["KBL0"] != 1:
        t.at(4, 1).p("ADR OPST:")
    if g1 != 2 and k["K2"] != 7 and k["K7"] != 4499:
        t.at(4, 49).p("CUM vor jr:")
    # 11530: IF ... THEN geldt in BASIC-2C enkel voor het eerste statement (DOMICIL.:); de rest loopt altijd
    if c[3] == 1 and k["T2"][1] != 0:
        t.at(5, 1).p("DOMICIL.:")
    t.at(5, 28).p("ATTEST DAT.:")
    if k["K2"] == 7:
        t.at(5, 49).p("CUM Huur  :")
    elif g1 != 2 and k["K7"] != 4499:
        t.at(5, 49).p("CUM lop jr:")
    t.at(6, 1).p("E-MAIL  :").at(6, 49).p("Ll LEV/DEP:")
    if g1 == 2:
        t.at(7, 1).p("CD EIGENAAR : ").at(7, 49).p("MAATSCH.  : ")
    if k["K2"] == 7:
        t.at(8, 49).p("Dat lst aanr:")
    if g1 != 2:
        t.at(9, 0).kleur("olijf").p("SALDO   :").at(9, 53).p("AANT UITREK:")
    t.kleur(None)


def _toestellen(t, k):
    """Display toestellen (4910-5240) voor huidige bewoners en abonnees."""
    T, P = k["Tt"], k["P"]
    t.at(10, 0).box(1, 79, 10, 0)
    t.at(10, 0).p(pu(T_IMG, *T[1:9]))
    toep = dc("D19", "TOEPRSE")
    t1 = [tekst(x) for x in toep[:99]]
    t2 = [tekst(x) for x in toep[99:148]]
    t3 = [tekst(x) for x in toep[148:158]]
    rij = 11
    srt1, srt2 = "N", "OND"

    def deco(u0):
        u = int(u0)
        u1 = int(round(u0 % 1 * 100, 6))
        u2 = int(round(u0 * 100 % 1 * 100, 6))
        u3 = int(round(u0 * 10 ** 4 % 1 * 10, 6)) or 10
        if u2 >= 50:
            u2 -= 50
        return u, (t1[u1 - 1] if 0 < u1 <= 99 else ""), (t2[u2 - 1] if 0 < u2 <= 49 else ""), (t3[u3 - 1] if 0 < u3 <= 10 else "")

    for i in (1, 3, 5, 7):
        if not T[i]:
            break
        u, a, b, c = deco(T[i])
        t.at(rij, 0).p(f" {u}").at(rij, 4).p(a, b, " ", c)
        if T[i + 1]:
            v, a, b, c = deco(T[i + 1])
            t.at(rij, 40).p(f" {v}").at(rij, 44).p(a, b, " ", c)
        rij += 1
    t.at(rij, 0).p(L01)
    rij += 1
    t.at(rij, 0)
    vandaag = dt.date.today()
    if P[8]:
        m1, j1 = P[8] % 10 ** 4 // 100, P[8] % 100
        j, m = vandaag.year % 100, vandaag.month
        d6 = max(0, (1200 if j < 80 else 0) + j * 12 + m - ((1200 if j1 < 80 else 0) + j1 * 12 + m1))
        t.p(f"VOR ONDERH : {d6} MND  {srt2}.DAT:{_datum(P[8])}")
    else:
        t.p("NOG GEEN ONDERHOUD")
    if P[4]:
        m3, m0 = P[5] // 10 % 10, P[5] % 10
        b = {1: "VOORMIDDAG", 2: "NAMIDDAG", 7: "WEIGERT UITV", 8: "ZAL VERWITT", 9: "AFWEZIG"}.get(m0, "")
        b1 = {7: "WEIGERT UITV", 8: "ZAL VERWITT", 9: "AFWEZIG"}.get(m3, "")
        if m3:
            t.at(rij, 35).p(f"({b1})")
        t.at(rij, 50).p(f"{srt1}-BRIEF:{_datum(P[4]) if P[4] >= 10 else 'ZND DATUM'} {b}")


def _functies(t):
    """Display van de Functietoetsen (5690)."""
    for r in range(4, 15):
        t.at(r, 35, 40)
    t.box(11, 40, 4, 35)
    t.kleur("groen")
    items = ["VOLGENDE FACTUUR", "WIJZIGEN ONDERHOUD", "VERKOOPSTATISTIEK", "DETAIL FACTUUR", "VORIGE FACTUUR",
             "LIJST ALLE FACTUREN (SHT=PRINTER)", "FACTUUR OP SCHERM (SHT=PRINTER)", "EXTRA TOESTEL-INFO",
             "DISPLAY FUNCTIETOETSEN"]
    for i, s in enumerate(items, start=1):
        t.box(1, 4, 4 + i, 37)
        t.at(4 + i, 38).p(f"F{i}").at(4 + i, 43).p(s)
    t.kleur(None)


def _toon_klant(t, k, toestellen=True):
    """Klantgegevens bovenaan het scherm (MASKER KLANTGEG + 4010-5370)."""
    k7 = k["K7"]
    _masker_klant(t, k)
    S, S1, P, C, N = k["S"], k["S1"], k["P"], k["C"], k["N"]
    t.at(0, 0).kleur("olijf").p(f"{k['K']:g}").kleur(None)
    if k["K5"] == 0 or N[1] == "z":
        t.at(0, 10, 35).kleur("olijf").p("KLIENT GESCHRAPT").kleur(None)
    if k["G1"] == 5:
        opz = N[4][23:29].strip() if k["K5"] == 0 else ""
        if opz:
            t.at(0, 27).p(f"(OPZEGDATUM: {opz[:2]}/{opz[2:4]}/{opz[4:6]})")
        else:
            c14 = C[4] % 10
            t.at(0, 32).p(C14[c14] if 0 <= c14 <= 3 else c14)
    t.at(0, 60)
    if k["KBL0"] == 1:
        t.p(N[4])
    elif k["G1"] == 2:
        t.p(f"{S[1] // 10 ** 4}/{S[1] % 10 ** 4}")
    else:
        t.p(S[1] if S[1] in (0, 97) else k["S$"])
    t.at(1, 11).p(N[1]).at(1, 60).p(telnr(S[2]))
    t.at(2, 11).p(N[2][:22], " ", N[2][22:30]).at(2, 60).p(telnr(k["S01"][1]))
    t.at(3, 11).p(N[3][:29])
    if k["BG0"] == 1:
        t.p("  ").kleur("olijf").p("BUDGETM.").kleur(None)
    t.at(3, 60).p(telnr(k["T1"][2]))
    if k["KBL0"] != 1:
        t.at(4, 11).p(N[4] if k["G1"] != 5 or k["K5"] != 0 else N[4][:23])
    if k["G1"] != 2 and k7 != 4499 and k["K2"] != 7:
        t.at(4, 60).p(_p(P1_, S1[3]))
    if C[3] == 1 and k["T2"][1] != 0:
        t.at(5, 11).p("JA")
    t.at(5, 40).p(_datum(P[10]) if P[10] else 0)
    if k["G1"] != 2 and k7 != 4499:
        t.at(5, 60).p(_p(P1_, S1[4]))
    t.at(6, 11).p(k["EM0"])
    t.at(6, 60).p(P[7]).at(6, 67).p(f" / {P[9]}")
    if k["G1"] != 2:
        t.at(9, 9).kleur("olijf").p(_p(P1_, S1[6])).kleur(None)
    _toon_betaalcd(t, k, 9, 22, 1)
    if k["H0"] == 1:
        t.at(9, 65).kleur("rood" if C[2] > 2 else "olijf").p(C[2]).kleur(None)
    if toestellen and k["G1"] in (2, 5) and k["K2"] != 7:
        _toestellen(t, k)


def _detail(t, k, d, f=None):
    """Display van klant detail geg (4010-6480). Geeft terug: None = nieuwe zoekopdracht."""
    k7 = k["K7"]
    if f is None and k["P"][3]:
        f = _fact(k["P"][3], k7)
    while True:
        _toon_klant(t, k)
        P = k["P"]
        if not P[3]:
            t.at(20, 0, 80).p("NOG GEEN FACTUREN BIJ DH A.")
        elif f:
            _toon_fact(t, f, d)
        t.at(22, 0, 80)
        v = t.invoer("0=VOLG KL/1=VOR FCT/2=DAT WIJZ/3=VERK.CIJF/4=DET.FCT/5=VOLG.FCT/ F9=FUNCTIES: ", 2)
        v = v.strip().upper()
        if v.startswith("F") and v[1:].isdigit():
            n = int(v[1:])
            if n == 9:
                _functies(t)
                t.at(22, 0, 80)
                v = t.invoer("0=VOLG KL/1=VOR FCT/2=DAT WIJZ/3=VERK.CIJF/4=DET.FCT/5=VOLG.FCT/ F9=FUNCTIES: ", 2)
                v = v.strip().upper()
                if v.startswith("F") and v[1:].isdigit():
                    v = v[1:]
                if v == "F9":
                    continue
            else:
                v = str(n)
        if v == "PGDN":
            f = _tiende(f, +1, k7) or f
            continue
        if v == "PGUP":
            f = _tiende(f, -1, k7) or f
            continue
        if v in ("", "0", "END", "ESC") or not v.isdigit():
            return None
        n = int(v)
        if n == 1:
            g = _fact(f["F03"], k7) if f and f["F03"] else None
            if g is None:
                return None
            f = g
        elif n == 5:
            g = _fact(f["F02"], k7) if f and f["F02"] else None
            if g is None:
                return None
            f = g
        elif n == 2:
            t.at(21, 0, 80).p("WIJZIGEN ONDERHOUD: NIET IN DEZE VERSIE (ALLEEN LEZEN) - DRUK RETURN : ")
            t.invoer(None, 2)
        elif n == 3:
            _verkoopcijfers(t, k, d)
        elif n == 4:
            _detail_fact(t, f)
        elif n in (6, 16):
            if P[3]:
                _lijst_facturen(t, k, d, n == 16)
        elif n in (7, 17):
            _txt_fact(t, f["F01"] if f else 0, n == 17)
        elif n == 8:
            if k["G1"] != 1:
                t.at(21, 0, 80).p("EXTRA TOESTEL-INFO: NIET IN DEZE VERSIE (D37/D39 NIET GEKOPIEERD) - RETURN : ")
                t.invoer(None, 2)


# ------------------------------------------------------------------ zoeken
def _kies(t, n1, n2, n4, s8):
    """Display van gevonden keys (2740-3420): 10 per scherm. Geeft klantnr of None."""
    gen = _treffers(n2, n4, s8)
    gevonden = []
    klaar = False

    def haal(tot):
        nonlocal klaar
        while not klaar and len(gevonden) < tot:
            try:
                gevonden.append(next(gen))
            except StopIteration:
                klaar = True

    a = 0
    while True:
        haal(a + 11)
        if not gevonden:
            return "NIET"
        if len(gevonden) == 1 and klaar:
            return gevonden[0]
        t.cls()
        y = 0
        deel = gevonden[a:a + 10]
        for i, nr in enumerate(deel, start=a + 1):
            k = _klant(nr)
            if k is None:
                continue
            N = k["N"]
            t.at(y, 0).p(i).at(y, 4).p(f"{k['K']:g}").at(y, 20)
            if s8 == 0:
                t.kleur("olijf").p(N[1]).kleur(None)
            else:
                t.p(N[1])
            t.at(y, 50)
            if k["G1"] == 5 and k["K5"] == 0 and N[4][23:29].strip():
                o = N[4][23:29]
                t.p(N[4][:21]).at(y, 71).p(f"{o[:2]}/{o[2:4]}/{o[4:6]}")
            elif N[4] not in (".", "idem"):
                if s8 == 3:
                    t.kleur("olijf").p(N[4][:29]).kleur(None)
                else:
                    t.p(N[4][:29])
            if k["BG0"] == 1:
                t.at(y + 1, 2).kleur("olijf").p("BUDG.").kleur(None)
            t.at(y + 1, 15)
            if s8 == 1:
                t.kleur("olijf").p(N[2]).at(y + 1, 47).p(N[3]).kleur(None)
            else:
                t.p(N[2]).at(y + 1, 47).p(N[3])
            _toon_betaalcd(t, k, y + 1, min(79, 50 + len(N[3])), 0)
            y += 2
        laatste = klaar and a + 10 >= len(gevonden)
        if laatste:
            t.at(y, 0).p("ALLE KLANTEN OP SCHERM")
            y += 1
        t.at(y, 0).p("Als de gewenste klant op scherm is,nummer inbr,anders RETURN")
        t.at(y + 1, 0).p("( ^ = VORIGE PAG /  END = EINDE)  : ")
        t.box(1, 2, y + 1, 1)
        t.box(1, 4, y + 1, 19)
        v = t.invoer(None, 4).strip().upper()
        if v in ("END", "ESC"):
            return None
        if v in ("^", "PGUP"):
            if a == 0:
                return None
            a = max(0, a - 10)
            continue
        if v.isdigit() and int(v) != 0:
            if int(v) <= len(gevonden):
                return gevonden[int(v) - 1]
            continue
        if laatste:
            return None
        a += 10


def _zoek(t, n1, s8):
    if s8 == 0:
        n1 = n1.upper()
    elif s8 == 1:
        n1 = n1.lower()
    n4 = n1.replace(" ", "")
    while True:
        n2 = _opzoekkey(n4, s8)
        nr = _kies(t, n1, n2, n4, s8)
        if nr != "NIET":
            return nr
        t.cls()
        t.p(f"Klant  {n4} niet gevonden")
        t.at(1, 0).p("Wens je een lijst van alle klanten met dezelfde beginletter ?")
        t.at(2, 0)
        x = t.getal("Indien ja geef het aantal beginletters :? ", 2, "", leeg=0)
        if not isinstance(x, int) or x <= 0 or x > 9:
            return None
        n4 = n4[:x]


def _analyse(n1):
    """Nakijken ingave (1490-1880): (s8, klantnr of None, factuur of None)."""
    if n1[:1] in "Ff" and len(n1) <= 6 and n1[1:].isdigit() and 0 < int(n1[1:]) <= 99999:
        f = _fact(int(n1[1:]))
        if f:
            return 4, f["FU1"][5], f
    if len(n1) >= 2:
        i8, i9 = n1[0], n1[1]
        if i9 == "." and len(n1) >= 3:
            i9 = n1[2]
        if "A" <= i8 <= "Z" and "a" <= i9 <= "z":
            return 3, None, None
    num = 0
    while num < len(n1) and n1[num].isdigit():
        num += 1
    if num < 4:
        return 0, None, None
    if len(n1) > 4 and not n1[4:5].isdigit():
        return 1, None, None
    try:
        m2 = int(n1.replace(" ", ""))
    except ValueError:
        return 0, None, None
    if m2 <= 0 or 19999 < m2 < 22000:
        return -1, None, None
    if m2 > 29999:
        return 2, None, None
    return 5, m2, None


def start(t, d):
    t.cls()
    while True:
        t.at(22, 0, 80).at(22, 0)
        n1 = t.invoer("ALAIN - KL NAAM/NR/Tel/Btw/Siem. nr/Postnr+straat/Fxxxxx(0=EINDE)", 30).strip()
        if n1 in ("0", "ESC", "END"):
            return
        if not n1 or n1 == ".":
            continue
        s8, nr, f = _analyse(n1)
        if s8 == -1:
            continue
        if nr is None:
            nr = _zoek(t, n1, s8)
        if nr is None:
            t.cls()
            continue
        k = _klant(nr)
        if k is None:
            t.at(21, 0, 80).p(f"FOUT BIJ OPHALEN KLANT {nr} - KLANT NR NIET OK")
            continue
        _detail(t, k, d, f)
        t.cls()
