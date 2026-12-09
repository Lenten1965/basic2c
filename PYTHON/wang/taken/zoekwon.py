"""
Taak 30 - OPZOEKEN WONINGEN (ZOEKWON, D52, "ZOEKEN WONING OP NAAM OF POSTNR+STR+NR+BNR").

Woningen 30000-36999 staan op D17 (sector nr+4000), zelfde recordindeling als een klant:
  K (nr + breuk: 1e cijfer maatschappij M01$, 2e cijfer soort M02$), N$(1-3) naam/straat/stad,
  N$(4) -> N(10) ###### (N(1-4) aanvangdatum, N(5-8) einddatum, N(9-10) aantal aanrekeningen),
  N$(5) -> S(6) (S(1) = klnr dep.*10^4 + klnr maatsch., S(2)/S(3) tel/gsm, S(4) cum lop jr),
  N$(6) -> P(10) (P(8) dat aanr., P(9) laatste dep.), C$ -> C(8) (C(3) betaalcd, C(4) 60/36/99 tarief),
  T$: 4 toestellen T(1-8) ##.##### (aantal.waarde / type.btwcd), STR(T$,34,12) rekeningnr, STR(T$,46,3) T2.
Zoeken: WOONKEY (D17, sleutels zoals KLIKEY), op nr, naam, tel/gsm of postnr+straat.
HUURPSE (D19): H$() toesteltypes, H() huur, O() onderhoud, H(99) index.
De onderhoudsmodules vanaf regel 4350 (BTW-codes wijzigen, tellen, ...) zijn NIET overgenomen.
"""
import bisect

from ..platters import open_platter
from ..relaties import dc, relatie
from ..wangbestand import tekst, unpack
from .lstwrkb2 import nb, tel_tekst
from .zoekkl5 import _pack4

E = "€"
Z01 = ["klint best opdr", " ", "huurders eig fakt (afz)", " ", "via maatschappij", "Toestel waarborg",
       "adres verkeerd", "klint bestaat niet meer", "klint failliet", "geen korting(bv lev)",
       "bet normaal 30 dagen", "2% kontante bet", "3% kontante bet", "4% kontante bet", "5% kontante bet",
       "alleen KONTANTE bet", "klient nooit lev(moeil)", "weigert bet vor fakt", " "]
M01 = ["VIVENDO", " ", "OOSTENDSE HAARD", "HEIST BEST", "B.M.H.", "VIVENDO (H&K)", "ZEEMANSHAARD", " ", " ", " "]
M02 = ["Huurwoning WV in huur", "Koopwoning WV in huur", "Huurwoning WV in ondh.", "Koopwoning WV in ondh.",
       "Huurwoning zonder contract", "Koopwoning zonder contract", " ", "Woning WV in huur", "Woning WV in onderh", " "]

_keys = None
_huur = None


def _sleutels():
    global _keys
    if _keys is None:
        _keys = [b for b in dc("D17", "WOONKEY") if isinstance(b, bytes) and b[:1] != b"\xff"]
    return _keys


def _huurps():
    global _huur
    if _huur is None:
        h = dc("D19", "HUURPSE")
        s = [tekst(x) for x in h if isinstance(x, (bytes, bytearray))][:99]
        n = [x for x in h if isinstance(x, float)]
        _huur = ([None] + s, [None] + n[:99], [None] + n[99:198], [None] + n[198:297])
    return _huur


def _grenzen():
    a = [x for x in dc("D19", "KLIENTA") if isinstance(x, float)]
    return int(a[18]), int(a[20])


def woning(nr):
    """OPZOEKEN VIA WONINGNR (1020)."""
    try:
        w, _ = open_platter("D17").waarden(int(nr) + 4000)
    except (ValueError, FileNotFoundError):
        return None
    if len(w) < 9 or not isinstance(w[0], float) or int(w[0]) != int(nr):
        return None
    k = w[0]
    N = [None] + [tekst(x) for x in w[1:4]]
    S = [None] + unpack(w[5], 9, True)
    t = w[8]
    T2 = [None] + unpack(t[45:48], 2)
    S1 = list(S)
    for i in (4, 5, 6):
        S1[i] = S[i] / 100 if T2[2] == 1 else round(S[i] / 40.3399, 2)
    k2 = round(k - int(k), 6)
    c1 = int(round(k2 * 10, 6))
    k8 = int(round((k2 * 10 - c1) * 10, 6))
    return {"K": k, "nr": int(k), "N": N, "Nn": [None] + unpack(w[4], 6), "S": S, "S1": S1,
            "P": [None] + unpack(w[6], 6), "C": [None] + unpack(w[7], 2),
            "T": [None] + [v / 10 ** 5 for v in unpack(t[:32], 7)], "T1": [None] + unpack(t[33:45], 12),
            "T2": T2, "K2": k2, "C1": c1, "K8": k8, "K9": 1 if k8 in (3, 4, 9) else 0,
            "L2": S[1] // 10 ** 4, "L6": S[1] % 10 ** 4, "E3": T2[2]}


def _dtekst(d):
    s = f"{int(d):06d}"
    return f"{s[:2]}-{s[2:4]}-{s[4:]}"


# ------------------------------------------------------------------ scherm
def toon(t, w):
    """WONING OP SCHERM (1170-1700)."""
    t.cls()
    t.kleur("geel")
    t.at(0, 16).p("NAAM---:").at(0, 50).p("KLNR DEP. :")
    t.at(1, 16).p("STRAAT-:").at(1, 50).p("KLNR MAAT.:")
    t.at(2, 16).p("STAD---:")
    t.at(3, 50).p("CUM lop jr:")
    t.at(4, 16).p("REK NR :").at(4, 50).p("Dat Aanr. :")
    t.at(5, 16).p("TEL NR :").at(5, 50).p("Llst Dep  :")
    t.at(6, 16).p("GSM NR :")
    t.kleur(None)
    N, S, S1, P, C, T, T1 = w["N"], w["S"], w["S1"], w["P"], w["C"], w["T"], w["T1"]
    t.at(0, 0).p(nb(w["K"])).at(0, 24).p(N[1]).at(0, 61).p(nb(w["L2"]))
    t.at(1, 24).p(N[2][:15]).at(1, 40).p(N[2][22:26]).at(1, 44).p(N[2][26:30]).at(1, 61).p(nb(w["L6"]))
    if w["T2"][1] == 1:
        t.at(2, 2).kleur("geelblok").p("BUDGETM.").kleur(None)
    t.at(2, 24).p(N[3][:25])
    t.at(3, 61).p(f"{S1[4]:>9,.2f} {E}")
    if not T1[1]:
        t.at(4, 24).p(nb(0))
    else:
        r = f"{T1[1]:012d}"
        t.at(4, 24).p(f"{r[:3]}-{r[3:10]}-{r[10:]}")
    if P[8]:
        t.at(4, 62).p(_dtekst(P[8]))
    else:
        t.at(4, 61).p(nb(0))
    t.at(5, 25).p(tel_tekst(S[2])).at(5, 61).p(nb(P[9]))
    t.at(6, 25).p(tel_tekst(S[3]))
    z = C[3] if C[3] else 19
    if z == 20:
        z = 19
    if 1 <= z <= 19 and Z01[z - 1].strip():
        t.at(7, 35).kleur("geelblok").p(Z01[z - 1]).kleur(None)
    if 19999 < w["nr"] < 21999:
        return
    Hn, H, O, _W = _huurps()
    Nn = w["Nn"]
    k9 = w["K9"]
    c5 = 0
    if w["L6"]:
        m = relatie(w["L6"])
        if m is not None:
            c5 = m["C"][4] // 10
    rij = 9
    for j1 in range(1, 5):
        n1 = Nn[9 + j1 // 3] // 1000 if j1 % 2 == 0 else Nn[9 + j1 // 3] % 1000
        if int(T[j1 * 2]) == 0:
            rij += 3
            continue
        x0 = int(T[j1 * 2 - 1])
        w9 = round((T[j1 * 2 - 1] - x0) * 10 ** 5)
        w0 = int(T[j1 * 2])
        z0 = round((T[j1 * 2] - w0) * 10 ** 5)
        w9 = w9 / 100 if w["E3"] == 1 else round(w9 / 40.3399, 2)
        if w0 > 40 and w["K2"] == 0:
            k9 = 1
        ondh = w0 > 40 and k9 == 1
        p0 = a0 = k0 = 0
        if k9 and w0 > 40:
            p0 = round(O[w0 - 40] * H[99] + 1e-9, 2)
        else:
            if C[4] == 60:
                p0 = round(w9 / 45 + 1e-9, 2)
            if C[4] == 36:
                p0 = round(w9 / 30 + 1e-9, 2)
            if C[4] == 99:
                p0 = round(H[w0] * H[99] + 1e-9, 2) if 1 <= w0 <= 99 else 0
                a0 = 0
                k0 = w9 - round(.50 * p0 * n1, 2) + a0
            else:
                a0 = round(w9 / 25 + 1e-9, 2)
                k0 = w9 - round(.72 * p0 * n1, 2) + a0
            k0 = min(max(k0, round(w9 * .5, 2)), w9)
        t.kleur("geel")
        t.at(rij, 40).p("Aanv:").at(rij, 62).p("Dat eind:")
        t.at(rij + 1, 1).p("Waarde:").at(rij + 1, 20).p("Ondh:" if ondh else "Huur:").at(rij + 1, 40).p("Aanr:")
        if ondh:
            t.at(rij + 1, 62).p("BTW cd  :")
        else:
            t.at(rij + 1, 50).p("Rw:").at(rij + 1, 62).p("Koopw   :")
        t.kleur(None)
        naam = Hn[w0 - 40] if ondh else (Hn[w0] if 1 <= w0 <= 99 else "")
        t.at(rij, 0).p(nb(x0) + "X").at(rij, 5).p(naam)
        if Nn[j1]:
            t.at(rij, 46).p(_dtekst(Nn[j1]))
        else:
            t.at(rij, 45).p(nb(0))
        if Nn[j1 + 4]:
            t.at(rij, 72).p(_dtekst(Nn[j1 + 4]))
        else:
            t.at(rij, 71).p(nb(0))
        t.at(rij + 1, 8).p(nb(w9) + E).at(rij + 1, 25).p(nb(p0) + E).at(rij + 1, 45).p(nb(n1))
        if ondh:
            t.at(rij + 1, 71).p(nb(z0))
        else:
            t.at(rij + 1, 53).p(nb(a0) + E).at(rij + 1, 71).p(nb(round(k0, 2)) + E)
        rij += 3
    t.at(rij, 0)
    if w["C1"]:
        t.p("MAATSCHAPPIJ : " + M01[w["C1"] - 1])
    if w["K8"]:
        t.at(rij, 40).p(M02[w["K8"] - 1])
    if C[5] // 10 == 1 or c5 == 1:
        t.at(rij, 71).kleur("geelblok").p(" ALL IN ").kleur(None)


# ------------------------------------------------------------------ zoeken
def _key(n4, s8):
    """Opzoekkey (2530-2630): postnr gepakt + 7 tekens, of 9999 + 10 tekens (naam/tel)."""
    if s8 == 1:
        return _pack4(n4[:4]) + n4[4:11].encode("latin-1", "replace")
    return b"\x99\x99" + n4[:10].encode("latin-1", "replace")


def _voldoet(w, n4, s8, x9):
    """CONTROLE OP GEVONDEN KLANT (4320)."""
    def zonder(s):
        return s.replace(" ", "")
    if s8 == 2:
        for v in (w["S"][2], w["S"][3]):
            s = f"{v:010d}"
            if s[:2] == "00":
                s = s[1:]
            if s[:x9] == n4[:x9]:
                return True
        return False
    n = w["N"][1] if s8 == 0 else w["N"][3][:4] + w["N"][2]
    return zonder(n)[:x9] == n4[:x9]


def treffers(n2, n4, s8):
    keys = _sleutels()
    i = bisect.bisect_left(keys, n2)
    while i < len(keys) and keys[i][:len(n2)] == n2:
        k1 = unpack(keys[i][12:15], 6)[0]
        i += 1
        w = woning(k1 // 10)
        if w is not None and _voldoet(w, n4, s8, len(n4)):
            yield w


def _kies(t, n2, n4, s8):
    gen = treffers(n2, n4, s8)
    gevonden, klaar, a = [], False, 0
    while True:
        while not klaar and len(gevonden) < a + 11:
            try:
                gevonden.append(next(gen))
            except StopIteration:
                klaar = True
        if not gevonden:
            return "NIET"
        if len(gevonden) == 1 and klaar:
            return gevonden[0]
        t.cls()
        y = 0
        for i, w in enumerate(gevonden[a:a + 10], start=a + 1):
            t.at(y, 0).p(i).at(y, 3).p(nb(w["K"])).at(y, 18).p(w["N"][1])
            t.at(y + 1, 16).p(w["N"][2] + "  " + w["N"][3][:29])
            y += 2
        laatste = klaar and a + 10 >= len(gevonden)
        if laatste:
            t.at(y, 0).p("ALLE KLIENTEN OP SCHERM")
            y += 1
        t.at(y, 0).p("Als de gewenste woning op scherm is,nummer inbr,anders RETURN")
        t.at(y + 1, 0).p("( ^ = VORIGE PAG /  END = EINDE)  : ")
        v = t.invoer(None, 4).strip().upper()
        if v in ("END", "ESC"):
            return None
        if v in ("^", "PGUP"):
            if a == 0:
                return None
            a -= 10
            continue
        if v.isdigit() and int(v):
            if int(v) <= len(gevonden):
                return gevonden[int(v) - 1]
            continue
        if laatste:
            return None
        a += 10


def _zoek(t, n1, s8):
    n4 = (n1.upper() if s8 == 0 else n1.lower() if s8 == 1 else n1).replace(" ", "")
    while True:
        w = _kies(t, _key(n4, s8), n4, s8)
        if w != "NIET":
            return w
        t.cls()
        t.p(f"Woning  {n4} niet gevonden")
        t.at(1, 0).p("Wenst U een lijst van alle woningen met dezelfde beginletter ?")
        t.at(2, 0)
        x = t.getal("Indien ja geef het aantal beginletters :? ", 2, "", leeg=0)
        if not isinstance(x, int) or x <= 0 or x > 9:
            return None
        if s8 == 1 and x < 4:
            return None
        n4 = n4[:x]


def analyse(n1, grenzen=None):
    """(s8, woningnr): 0 naam, 1 postnr+straat, 2 tel, None = woningnr."""
    num = 0
    while num < len(n1) and n1[num].isdigit():
        num += 1
    if num < 4:
        return 0, None
    if len(n1) > 4 and not n1[4:].replace(" ", "").isdigit():
        return 1, None
    try:
        n01 = int(n1)
    except ValueError:
        return 0, None
    a19, a21 = grenzen or _grenzen()
    if n01 < a19:
        return -1, None
    if n01 > a21:
        return 2, None
    return None, n01


def start(t, d):
    t.cls()
    grenzen = _grenzen()
    while True:
        t.at(22, 0, 80).at(22, 5)
        n1 = t.invoer("WONING - NAAM/NR/POSTNR+STR+NR (0=EINDE)? ", 30).strip()
        if n1 in ("0", "ESC", "END"):
            return
        if not n1:
            continue
        s8, nr = analyse(n1, grenzen)
        if s8 == -1:
            continue
        w = woning(nr) if s8 is None else _zoek(t, n1, s8)
        if w is None:
            t.cls()
            continue
        toon(t, w)
