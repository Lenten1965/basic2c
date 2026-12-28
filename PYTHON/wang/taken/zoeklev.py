"""
Taak 14 - OPZOEKEN LEVERANCIERS (ZOEKLEV, D52, "ZOEKEN LEVERANC. MET DE NAAM OF NR", 23/04/92).

Invoer op rij 22: naam (of begin), leveranciersnummer 20000-20999, telefoon/btw-nummer,
postnummer+straat, of F<nr> = inkomend factuurnummer. Zoeken in LEVKEY1 (D19, 6999 sleutels van
9 tekens + gepakt nummer, gesorteerd) zoals regels 1290-1440; 10 per scherm.
Detailscherm volgens 2750 (masker) en 2400-2590, laatste inkomende factuur (nieuwe structuur, D22)
met 1 = vorige, 2 = volgende, 3 = lijst facturen (13 = op printer), F1 = extra info (D29 + LEVBANK).
Alles alleen lezen, uit de platterkopieën in BACKUP.
"""
from .. import afdruk, pdfmail
from ..gemeen import kies_druk, pu
from ..relaties import datum6, dc, ifact, lev_extra, relatie, sleutels, telnr

Z = ["", "lev bestaat niet meer", "leverancier failliet", "korting niet gekend", "bet normaal 30 dagen",
     " % contante betaling", "NOOIT KORTING", "BETALING 30 DAGEN"]
N02 = ["Boekh.", "Vert.", "Serv."]
P_ = "€-#,###,###.##"   # P$  (HEX(8B) = euroteken)
P1_ = "€-###,###.##"    # P1$
LIJST_IMG = "#######!########!##,##,##!-##,###.##!-##,###.##!-##,###.##!##,##,##!#!-##,###.##"


def _p(img, v):
    return img[0] + pu(img[1:], v)


def _btw():
    v = [x for x in dc("D11", "NBTWCD") if isinstance(x, float)]
    return v[:50] + [0.0] * (50 - len(v[:50]))


def _status(c4):
    if c4 == 0:
        z = 3
    elif c4 == 99:
        z = 2
    elif c4 == 98:
        z = 1
    elif c4 == 97:
        z = 6
    elif c4 == 96:
        z = 7
    else:
        z = 5
    return Z[z] if c4 == 0 or 96 <= c4 <= 99 else f"{c4} {Z[z]}"


def _lev(nr):
    r = relatie(nr)
    if r is None or not 20000 <= r["nr"] <= 21999:
        return None
    S = list(r["S"])
    if r["T2"][2] == 1:  # EURO KOMMA (3970)
        for i in range(3, 7):
            S[i] = S[i] / 100
    r["S1"] = S
    c6 = r["C"][6]
    s01 = int(c6 / 10) * 10 ** 9 + S[1]
    r["S$"] = "BE" + pu("#,###,###,###", s01)
    r["tel"] = r["nr"] - 20000 + 1
    r["X"] = lev_extra(r["nr"])
    return r


def _iban4(b):
    """IBAN IN 4X4 FORMAAT (12580)."""
    return f"{b[:4]} {b[4:8]} {b[8:12]} {b[12:16]}"


def _bank(r, j):
    lb = dc("D18", "LEVBANK")
    n = 1000
    tel = r["tel"]
    iban = lb[n * (2 * j - 1) + tel - 1] if 1 <= tel <= n else b""
    bic = lb[n * 2 * j + tel - 1] if 1 <= tel <= n else b""
    from ..wangbestand import tekst
    return tekst(iban) if isinstance(iban, bytes) else "", tekst(bic) if isinstance(bic, bytes) else ""


# ------------------------------------------------------------------ facturen
def _fact(p3, levnr):
    f = ifact(p3)
    if f is None:
        return None
    fi1, fi2 = f
    if fi1[5] != levnr:
        return None
    fi3 = list(fi2)
    if fi1[8] % 10 == 1:  # EURO KOMMA
        for i in range(1, 11):
            fi3[i] = fi3[i] / 100
    c1, c2, c3, c4 = fi1[8] // 10 ** 5, fi1[8] // 10 ** 4 % 10, fi1[8] // 10 ** 3 % 10, fi1[8] // 100 % 10
    # DATUM CONVERSIE (4010) -> btw-tabel 1 (vanaf 1996) of 2
    f2 = fi1[2]
    jj = f2 % 100
    jjjj = 2000 + jj if jj < 80 else 1900 + jj
    b9 = 2 if jjjj * 100 + f2 // 100 % 100 < 199601 else 1
    c6, c7, c8 = fi1[9] // 1000, fi1[9] % 1000, fi1[10] // 1000
    t = fi3[4] if c6 == 26 else fi3[5] if c7 == 26 else fi3[6] if c8 == 26 else 0
    btw = _btw()
    x1 = t + fi3[1] + fi3[2] + fi3[3]
    x = 0
    for c, b in ((c1, fi3[1]), (c2, fi3[2]), (c3, fi3[3])):
        if c:
            x += round(b * btw[(b9 - 1) * 10 + c - 1], 2)
    return {"FI1": fi1, "FI3": fi3, "C": (c1, c2, c3, c4), "T": t, "X1": x1, "X5": x, "X06": x1 + x}


def _masker_fact(t):
    t.kleur("groen")
    t.at(16, 0, 80).box(1, 79, 16, 0)
    t.at(16, 1).p("FACT NR  :").at(16, 30).p("FAKT DAT : ").at(16, 58).p("FAKTNR. LEV:")
    t.at(18, 0, 80).p("1` BEDR+CD:").at(18, 30).p("TOT EXCL:").at(18, 55).p("BET DT+CD: ")
    t.at(19, 0, 80).p("2` BEDR+CD:").at(19, 30).p("TOT BTW :").at(19, 55).p("KORTING  :")
    t.at(20, 0, 80).p("3` BEDR+CD:").at(20, 30).p("TOTAAL  :").at(20, 55).p("SALDO    :")
    t.kleur(None)


def _toon_fact(t, f):
    _masker_fact(t)
    fi1, fi3, (c1, c2, c3, c4) = f["FI1"], f["FI3"], f["C"]
    t.at(16, 11).p(fi1[1]).at(16, 41).p(datum6(fi1[2])).at(16, 70).p(f["FI3"][13])
    for r, b, c in ((18, fi3[1], c1), (19, fi3[2], c2), (20, fi3[3], c3)):
        t.at(r, 11).p(_p(P1_, b)).at(r, 24).p(c)
    t.at(18, 39).p(_p(P1_, f["X1"])).at(19, 39).p(_p(P1_, f["X5"])).at(20, 39).p(_p(P1_, f["X06"]))
    t.at(18, 66).p(datum6(fi1[4])).at(18, 77).p(c4)
    t.at(19, 65).p(_p(P1_, f["T"]))
    t.at(20, 65).kleur("olijf").p(_p(P1_, fi3[10])).kleur(None)


def _lijst_facturen(t, r, p3, printer):
    regels = [pu(LIJST_IMG, "FACTNR", "F.NR LEV", "DATUM", "TOT EXCL", "TOT BTW", "TOT FACT", "BET DAT", "C",
                 "SALDO")]
    kop = regels[0]
    while p3:
        f = _fact(p3, r["nr"])
        if f is None:
            break
        fi1 = f["FI1"]
        regels.append(pu(LIJST_IMG, fi1[1], f["FI3"][13], fi1[2], f["X1"], f["X5"], f["X06"], fi1[4],
                         fi1[8] // 100 % 10, f["FI3"][10]))
        p3 = fi1[7]
    if printer:
        nr = kies_druk(t)
        if nr is None:
            return
        afdruk.druk_af([f"LEVERANCIER : {r['K']:g}  {r['N'][1]}", ""] + regels + ["\f"], nr, "LEVFACT",
                       mail_aan=pdfmail.lev_adres(r["nr"]) if nr == afdruk.EMAIL else "")
        return
    regels = regels[1:]
    blad = 0
    while True:
        t.wis_rijen(8, 22)
        t.at(8, 0).p(kop)
        for i, rg in enumerate(regels[blad * 11:(blad + 1) * 11]):
            t.at(10 + i, 0).p(rg)
        laatste = (blad + 1) * 11 >= len(regels)
        t.at(22, 0, 80)
        v = t.invoer("GEEN VERDERE INFO (DRUK RETURN) : " if laatste else "RETURN=VOLG PAG / 0=EINDE : ", 2)
        if v in ("PGUP", "^"):
            blad = max(0, blad - 1)
        elif laatste or v in ("0", "END", "ESC"):
            return
        else:
            blad += 1


def _extra(t, r):
    t.cls()
    x = r["X"]
    t.kleur("groen")
    t.at(2, 1).p("LEVERANCNR:").at(4, 1).p("NAAM      :")
    t.at(6, 1).p("NAAM BOEKHOUDING : ").at(7, 1).p("NAAM VERT./BESTEL: ").at(8, 1).p("NAAM SERVICE AFD.: ")
    t.at(10, 1).p("E-MAIL BOEKH.    : ").at(11, 1).p("E-MAIL VERT./BEST: ").at(12, 1).p("EMAIL SERVICE AFD: ")
    for i in range(3):
        t.at(14 + i, 0).p(f"{N02[i]:<6}", " TEL : ").at(14 + i, 35).p(" FAX : ").at(14 + i, 55).p(" GSM : ")
    t.at(18, 0).p("BIC CD1 : ").at(18, 40).p("BIC CD2 : ")
    t.at(19, 0).p("IBAN NR1:").at(19, 40).p("IBAN NR2:")
    t.at(20, 0).p("BANKNAAM: ").at(20, 40).p("BANKNAAM: ")
    t.kleur(None)
    t.at(2, 12).p(r["K"]).at(4, 13).p(r["N"][1])
    for i in range(3):
        t.at(6 + i, 20).p(x["N0"][i]).at(10 + i, 20).p(x["EM0"][i])
        t.at(14 + i, 13).p(telnr(x["S0"][i + 1])).at(14 + i, 42).p(telnr(x["S0"][i + 4]))
        t.at(14 + i, 62).p(telnr(x["S0"][i + 7]))
    for j, kol in ((1, 9), (2, 49)):
        iban, bic = _bank(r, j)
        t.at(18, kol).p(bic).at(19, kol).p(iban)
    t.at(22, 0, 80)
    t.invoer("F1=ALGEMENE INFO : ", 2)


def _detail(t, r, p3=None):
    """MASKER DISPLAY LEV + gegevens + factuurgedeelte (2400-2590, 3400-3800)."""
    while True:
        t.cls()
        t.kleur("groen")
        t.at(0, 10).p("NAAM---:").at(0, 50).p("BTW nr----:")
        t.at(1, 10).p("STRAAT-:").at(1, 50).p("TEL nr----:")
        t.at(2, 10).p("STAD---:").at(2, 50).p("FAX nr----:")
        t.at(3, 10).p("FILIAAL:").at(3, 50).p("CUM vor jr:")
        t.at(4, 10).p("REK NR :").at(4, 50).p("CUM lop jr:")
        t.at(6, 16).kleur("olijf").p("SALDO  :").kleur("groen")
        t.at(8, 0).p("CD GOEDEREN OF ONKOSTENREK : ")
        t.at(10, 0).p("% NIET AFTREKB. GOEDEREN   : ")
        t.at(11, 0).p("% NIET AFTREKB. BTW        : ")
        t.kleur(None)
        S1, P, C, T = r["S1"], r["P"], r["C"], r["T"]
        t.at(0, 0).p(r["K"]).at(0, 18).p(r["N"][1]).at(0, 61)
        t.p(S1[1] if S1[1] == 0 else r["S$"])
        t.at(1, 18).p(r["N"][2]).at(1, 61).p(telnr(r["S"][2]))
        t.at(2, 18).p(r["N"][3][:26]).at(2, 61).p(telnr(r["T1"][2]))
        t.at(3, 18).p(r["N"][4]).at(3, 61).p(_p(P_, S1[3]))
        bank = T[:16].decode("latin-1")
        t.at(4, 18).p(_iban4(bank) if bank[:2] == "BE" else _bank(r, 1)[0])
        t.at(4, 61).p(_p(P_, S1[4]))
        t.at(6, 24).kleur("olijf").p(_p(P_, S1[6])).kleur(None)
        t.at(6, 55).p(_status(C[4]))
        t.at(8, 30).p(P[4]).at(8, 40).p(P[5]).at(8, 50).p(P[6]).at(8, 60).p(P[7])
        t.at(10, 29).p(P[10] / 100).at(11, 29).p(P[9] / 100)
        if P[2] == 0:
            t.at(13, 0).p("NOG GEEN FACTUREN")
        if p3 is None:
            p3 = P[3]
        f = _fact(p3, r["nr"]) if p3 else None
        if f:
            _toon_fact(t, f)
        t.at(22, 0, 80)
        v = t.invoer("RET=VOLG LEV/1=VORIGE FACT/2=VOLG. FACT/3=LIJST FACT(PR->+10)/F1=EXTRA INFO:", 2).strip()
        if v == "F1":
            _extra(t, r)
            continue
        if v in ("3", "13"):
            _lijst_facturen(t, r, P[3], v == "13")
            continue
        if v == "1" and f and f["FI1"][7]:
            p3 = f["FI1"][7]
            continue
        if v == "2" and f and f["FI1"][6]:
            p3 = f["FI1"][6]
            continue
        return


def _zoek(t, n1, s8):
    """Alfabetisch opzoeken (1290-1900)."""
    keys = sleutels("D19", "LEVKEY1", 6999)
    n1 = n1.replace(" ", "")
    x = min(len(n1), 9)
    n2 = n1[:9]
    while True:
        treffers = [k for k in keys if k[0][:x] == n2[:x]][:549]
        if treffers:
            break
        t.cls()
        t.p(f"Leverancier  {n1} niet gevonden")
        t.at(1, 0).p("Wenst U een lijst van alle leveranciers met dezelfde beginletter ?")
        t.at(2, 0)
        x = t.getal("Indien ja geef het aantal beginletters : ", 2, "", leeg=0)
        if not isinstance(x, int) or x == 0 or x > 9:
            return
        n2 = n1[:x]
    if len(treffers) == 1:
        return treffers[0][1]
    a = 0
    while True:
        t.cls()
        y = 0
        deel = treffers[a:a + 10]
        for i, (_, nr, _) in enumerate(deel, start=a + 1):
            r = relatie(nr)
            if r is None:
                continue
            t.at(y, 0).p(i).at(y, 4).p(r["K"]).at(y, 20)
            if s8 == 0:
                t.kleur("olijf").p(r["N"][1]).kleur(None)
            else:
                t.p(r["N"][1])
            t.at(y, 50).p(r["N"][4][:12])
            t.at(y + 1, 15)
            if s8 == 1:
                t.kleur("olijf").p(r["N"][2]).at(y + 1, 47).p(r["N"][3][:29]).kleur(None)
            else:
                t.p(r["N"][2]).at(y + 1, 47).p(r["N"][3][:29])
            y += 2
        if a + 10 >= len(treffers):
            t.at(y, 0).p("ALLE LEVERANCIERS OP SCHERM")
            y += 1
        t.at(y, 0).p("Als de gewenste leverancier op scherm is,nummer inbr,anders RETURN")
        t.at(y + 1, 1).box(1, 2).at(y + 1, 19).box(1, 4)
        t.at(y + 1, 0).p("( ^ = VORIGE PAG /  END = EINDE)  : ")
        v = t.invoer(None, 4).strip().upper()
        if v in ("END", "ESC"):
            return None
        if v in ("^", "PGUP"):
            a = max(0, a - 10)
            continue
        if v.isdigit() and int(v) != 0:
            if int(v) <= len(treffers):
                return treffers[int(v) - 1][1]
            continue
        if a + 10 >= len(treffers):
            return None
        a += 10


def start(t, d):
    t.cls()
    while True:
        t.at(22, 0, 80).at(22, 10)
        n1 = t.invoer("ALAIN -  LEV. NAAM / NR / TEL / BTW (0=EINDE) : ", 30).strip()
        if n1 in ("0", "ESC", "END"):
            return
        if not n1:
            continue
        nr, p3, s8 = None, None, 0
        if n1[:1] in "Ff" and len(n1) <= 6 and n1[1:].isdigit() and 0 < int(n1[1:]) <= 99999:
            f = ifact(int(n1[1:]))
            if f:
                nr, p3 = f[0][5], int(n1[1:])
        if nr is None:
            if n1[:4].isdigit():
                if len(n1) > 4 and not n1[4:].replace(" ", "").isdigit():
                    nr = _zoek(t, n1.lower(), 1)  # postnr + straat
                elif n1.isdigit() and 20000 <= int(n1) <= 20999:
                    nr = int(n1)
                else:
                    nr = _zoek(t, n1, 2)  # btw- of telefoonnummer
            else:
                nr = _zoek(t, n1.upper(), 0)
        if nr is None:
            t.cls()
            continue
        r = _lev(nr)
        if r is None:
            t.at(21, 10, 70).p(f"LEVERANCIER {nr} NIET GEVONDEN")
            continue
        _detail(t, r, p3)
        t.cls()
