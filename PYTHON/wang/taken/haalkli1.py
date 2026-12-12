"""
BH 16 - AFHALEN KEYS VAN KLIENTEN & HUIDIGE BEWONERS (HAALKLI1, D52) + ALFAKLI1 (sorteren) + SPLITS1.

Zoals vanuit het menu (QI<>1). HAALKLI1 maakt sleutels van 15 tekens (2 bytes: HEX(9999) of gepakt
postnr, 10 tekens, 3 bytes PACK(######) nr*10+soort: 2 = abonnee, 5 = andere klant, 0 = huidige
bewoner): naam, btw, tel, gsm (D29/D27), "SIEM"-pers.nr, adres (postnr + straat + huisnr + bus) en
adres opstelling, voor de abonnees A(1)..A(2)+480, de andere klanten A(4)..A(5)+1536 (D19) en de
huidige bewoners A(16)..A(17)+480 (D17). ALFAKLI1 sorteert alles (MAT SORT/MERGE), SPLITS1 zet de
records vanaf de eerste met een "z"-sleutel (lege klant) in VRIJ, verdeelt de rest over KLIKEY
(A sleutels per blok van 240) en maakt de index KIR. KLIKEY, VRIJ en KIR (D19) gaan naar de werkkopie;
het hulpbestand KLIKEY0 (D1A) wordt niet nagebootst.
"""
from ..gemeen import cnv, druk_return, wnum
from ..platters import open_platter, schrijf_reeks
from ..relaties import dc, relatie, schrijf_relatie
from ..wangbestand import pack, unpack
from .haallev import zonder_spaties

AK0, AB0 = 240, 320
N0 = b"\x99\x99"
FF = b"\xff" * 15


class Teller(dict):
    def __missing__(self, k):
        return 0


def _gsm(dev, nr):
    try:
        w, _ = open_platter(dev).waarden(int(nr))
        return unpack(w[11], 9, True)[0] if isinstance(w[11], (bytes, bytearray)) else 0
    except (ValueError, IndexError, FileNotFoundError):
        return 0


def _num_key(v, k2):
    """TEL/GSM-key (1220-1230): 9 of 10 cijfers; bij 10 cijfers blijft positie 12 het 10de cijfer."""
    s = cnv(v, "##########" if v > 99999999 else "#########")
    k = bytearray(N0 + b"\xff" * 13)
    k[2:2 + len(s)] = s.encode("latin-1")
    if len(s) == 9:
        k[11:12] = b" "
    k[12:15] = k2
    return bytes(k)


def _cnv4(s):
    """CONVERT alfa TO getal: spaties tussen de cijfers tellen niet mee ("12 0" = 120, "22 5" = 225)."""
    try:
        return int(float(s.replace(" ", "")))
    except ValueError:
        return None


def _adres_key(n2, n3, k2):
    n1 = n2[:12]
    if n1[:1] == ".":
        return None
    n1 = zonder_spaties(n1.ljust(16))
    k = bytearray(b"\xff" * 15)
    k[2:9] = n1[:7].ljust(7).encode("latin-1", "replace")
    pc = 9999 if not "0" <= n3[:1] <= "9" else _cnv4(n3[:4])
    k[0:2] = pack([9999 if pc is None else pc], 4, False)
    hn = 9999 if not "0" <= n2[22:23] <= "9" else _cnv4(n2[22:26])
    k[9:11] = pack([9999 if hn is None else hn], 4, False)
    bus = 0 if not "0" <= n2[26:27] <= "9" else _cnv4(n2[26:28])
    k[11:12] = pack([bus or 0], 2, False)
    k[12:15] = k2
    return bytes(k)


def keys_van(r, x, gsm, tel):
    """De sleutels van één klant (x = 1 abonnee, 2 andere klant, 3 huidige bewoner)."""
    n = [None] + [b.decode("latin-1") for b in r["N_ruw"][1:5]]
    k0 = int(r["K"])
    k2 = pack([k0 * 10 + {1: 2, 2: 5, 3: 0}[x]], 6, False)
    uit = []
    if not (x == 3 and n[1][:7] == "HUIDIGE"):
        n1 = n[1][:15].ljust(16)
        if n1[:1] == "z":
            tel["j01" if x < 3 else "j001"] += 1
            if x < 3 and k0 > 4499:
                tel["j0001"] += 1
        n1 = zonder_spaties(n1)
        uit.append(("naam" if x < 3 else "naam_hb", N0 + n1[:10].encode("latin-1", "replace") + k2))
    if x < 3 and r["S"][1]:
        uit.append(("btw", N0 + cnv(r["S"][1], "#########").encode() + b" " + k2))
    if r["S"][2]:
        uit.append(("tel" if x < 3 else "tel_hb", _num_key(r["S"][2], k2)))
    if gsm:
        uit.append(("gsm" if x < 3 else "gsm_hb", _num_key(gsm, k2)))
    c0 = int(round(r["K"] % 1, 6) * 10) if x == 2 else tel["c0"]  # INT(MOD(K,1)*10)
    tel["c0"] = c0
    if x == 2 and c0 == 6:
        n4 = n[4]
        if not (ord(n4[:1] or " ") > 64 or n4[:1] in (".", " ") or n4[:2] == "0 "):
            uit.append(("siem", N0 + n4[:6].ljust(9).encode("latin-1", "replace") + b" " + k2))
    a = _adres_key(n[2], n[3], k2)
    if a:
        uit.append(("adres" if x < 3 else "adres_hb", a))
    if x < 3 and not ((c0 == 1 or c0 == 6 or c0 == 9) and x == 2):
        n1 = n[4][:15].ljust(16)
        if n1[:1] != "." and n1[:2] != "id":
            n1 = zonder_spaties(n1)
            uit.append(("opst", N0 + n1[:10].encode("latin-1", "replace") + k2))
    return uit


def alle_keys(t=None, vrijmaken=False):
    a = dc("D19", "KLIENTA")
    tel = Teller()
    keys = []
    reeksen = ((1, int(a[0]), min(int(a[1]) + 2 * AK0, 4999), "D19", 10000, "D29"),
               (2, int(a[3]), min(int(a[4]) + 1536, 19999), "D19", 10000, "D29"),
               (3, int(a[15]), min(int(a[16]) + 2 * AK0, int(a[17])), "D17", 4000, "D27"))
    for x, p1, p2, dev, s0, xdev in reeksen:
        for i in range(p1, p2 + 1):
            r = relatie(i, dev, s0)
            if r is None:
                continue
            if t is not None and i % 50 == 0:
                t.at(20, 0, 80).p(wnum(r["K"]))
            n3 = r["N_ruw"][3]
            if vrijmaken and n3[29:30] != b"z":
                r["N_ruw"][3] = n3[:29] + b"z" + n3[30:]
                schrijf_relatie(r, f"VRIJMAKEN {i}", dev, s0)
                tel["t" if x < 3 else "t1"] += 1
            for soort, k in keys_van(r, x, _gsm(xdev, i + s0), tel):
                tel[soort] += 1
                keys.append(k)
    return keys, tel


def splits(gesorteerd, ab0=AB0):
    """SPLITS1 (SPLITSD met ab0=512): (KLIKEY-records, VRIJ-records, KIR-records) of None (geen plaats meer)."""
    alles = gesorteerd + [FF] * (ab0 * AK0 - len(gesorteerd))
    r120 = [alles[i:i + 120] for i in range(0, len(alles), 120)]
    k = next((n for n, r in enumerate(r120) if r[119][:2] == N0 and r[119][2:3] == b"z"), None)
    if k is None:
        return None
    vrij, j0 = [r120[k]], 1
    while k + j0 < len(r120):
        rec = r120[k + j0]
        if rec[0][:1] == b"\xff" or j0 > 28:
            break
        vrij.append(rec)
        j0 += 1
    rest = [key for r in r120[:k + 1] for key in r]  # DBACKSPACE #2,(J0-1)*8 S + END: tot en met de 1ste z-rec.
    l3 = (k + 2) * 8 + 2  # LIMITS: tot en met het record na de 1ste z-rec. (bewezen met DEPAKEY, SPLITSD)
    a = int((l3 - 2) / 5120 * AK0 + 2)
    klikey = [rest[i:i + a] for i in range(0, len(rest), a)]
    klikey = [b + [FF] * (AK0 - len(b)) for b in klikey]
    kir = [b[0] for b in klikey]
    kir = [kir[i:i + ab0] for i in range(0, len(kir), ab0)]
    kir = [b + [FF] * (ab0 - len(b)) for b in kir]
    return klikey, vrij, kir, a


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("OPHALEN VAN KLANTENKEYS ")
        if t.invoer("(OK=RETURN / EINDE=0) : ", 1) == "0":
            return
        while True:
            t.at(4, 10, 70)
            b = t.getal("BEZETTE KLANTEN VRIJ MAKEN (NEE=2 / JA=1 / NEE=0) : ", 1, "2")
            if b in (0, 1, 2):
                break
        if b == 0:
            continue
        break
    t.at(5, 0).p("VULLEN FILE MET FF")
    keys, tel = alle_keys(t, b == 1)
    if len(keys) > AB0 * AK0:
        druk_return(t, "TE VEEL KEYS", 21, 0)
        return
    blokken = -(-len(keys) // AK0)
    regels = ["", "AANTAL BEZETTE KLIENTEN : " + wnum(tel["t"]),
              "AANTAL BEZETTE HUIDIGE BEWONERS: " + wnum(tel["t1"]),
              "AANTAL KEYS (MAX" + wnum(AB0 * AK0) + " ) : " + wnum(blokken * AK0), "",
              "AANTAL NAAM KEYS KL.      : " + wnum(tel["naam"]), "AANTAL BTW KEYS KL.       : " + wnum(tel["btw"]),
              "AANTAL TEL KEYS KL.       : " + wnum(tel["tel"]), "AANTAL GSM KEYS KL.       : " + wnum(tel["gsm"]),
              "AANTAL SIEM PERS KEYS KL. : " + wnum(tel["siem"]), "AANTAL ADRES KEYS KL.     : " + wnum(tel["adres"]),
              "AANTAL ADRES OPST. KEYS KL: " + wnum(tel["opst"])]
    t.cls()
    for n, r in enumerate(regels):
        t.at(n, 0, 80).p(r)
    t.at(14, 0).p("SORTEREN EN SPLITSEN ...")
    res = splits(sorted(keys))
    if res is None:
        druk_return(t, "GEEN PLAATS MEER VOOR KLANTKEYS", 21, 0)
        return
    klikey, vrij, kir, a = res
    schrijf_reeks("D19", "VRIJ", vrij, "SPLITS1")
    schrijf_reeks("D19", "KLIKEY", klikey, "SPLITS1")
    schrijf_reeks("D19", "KIR", kir, "SPLITS1")
    t.at(15, 0, 80).p(wnum(a) + " KEYS OP " + wnum(AK0))
    druk_return(t, "KLANTENKEYS GESORTEERD", 21, 0)
