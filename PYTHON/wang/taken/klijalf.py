"""
Taak 8 - KLANTLIJST (KLIJALF, "alfalijst met klanten - Alain", D52 nr 12, 22/08/84).

Jobs: 1 = alle klanten (op naam of per postnr), 3 = per klantnr, 4 = numerieke lijst, 7 = export (CSV).
      2 (abonn. Depagas), 5 (slechte betalers) en 6 (1 klant per BTW/telnr) zijn niet omgezet.
Selectie zoals regels 1980-2200: het klantnummer K draagt codes in zijn decimalen:
  1ste decimaal = soort klient (K2), 2de = beroep (B01), 3de..8ste = artikelcodes.
Gegevens: EXPORT\\uit\\klanten.csv + K uit EXPORT\\KLANTEN.TSV (CL-export, alleen lezen).
"""
import csv
import io
from decimal import Decimal, InvalidOperation

from ..gemeen import Rapport, druk_return, kies_uitvoer, lever_af, pu, wdatum

JOBS = ["ALLE KLANTEN", "ABONN. DEPAGAS", "PER KLANTNR", "NUM. LIJST", "SLECHTE BETALERS",
        "1 KLANT PER BTWNR/TELNR", "ALLE KLANTEN EXPORT"]
IMG = ("    #####.#########!########################## ########################## #####################!#########"
       "!-##,###,###.##!-##,###,###.##!-##,###,###.##")


def codes(k):
    """K (bv. '1.0506') -> (K, soort K2, beroep B01, artikelcodes [..])."""
    try:
        dk = Decimal(k)
    except (InvalidOperation, TypeError):
        return 0.0, 0, 0, []
    frac = str(dk - int(dk))[2:] if dk != int(dk) else ""
    frac = (frac + "00000000")[:8]
    return float(dk), int(frac[0]), int(frac[1]), [int(c) for c in frac[2:] if c != "0"]


def past(kl, c, b0, art):
    _, k2, b01, acodes = codes(kl.get("K", "0"))
    if c == 1 or (c == 2 and k2 in (5, 6)) or (c == 3 and k2 == 5) or (c == 6 and k2 == 2):
        if b0 == 0 and not art:
            return True
        if not art and b0 == b01:
            return True
        p0 = any(a in acodes for a in art)
        return p0 and (b0 == 0 or b0 == b01)
    if c in (4, 5):
        return k2 == 1
    return (c == 7 and k2 == 7) or (c == 8 and k2 == 3) or (c == 9 and k2 == 9)


def _f(x):
    try:
        return float(x)
    except ValueError:
        return 0.0


def regel(nr, kl):
    k, *_ = codes(kl.get("K", str(nr)))
    adres = f"{kl['straat']} {kl['huisnr']}".strip()
    try:
        tel = int(kl["telefoon"]) if kl["telefoon"] else 0
    except ValueError:
        tel = 0
    return pu(IMG, k or nr, kl["naam"], adres, kl["postcode_gemeente"], tel, _f(kl["cumul_vorig_jaar"]),
              _f(kl["cumul_lopend_jaar"]), _f(kl["saldo"]))


def kop(rap, p, c, b0, art, d):
    rap.p(f"LIJST P: {p}   CODE C: {c}   BEROEP: {b0}   ART: {' '.join(map(str, art))}      {wdatum(d.datum)}")
    rap.p(pu(IMG, "KLIENTNR", "NAAM", "ADRES", "GEMEENTE", "TEL NR", "E   OMZ VR JR", "E   OMZ LP JR", "E      SALDO"))
    rap.p("-" * 150)


def start(t, d):
    while True:
        t.cls()
        t.at(2, 10).p("UITPRINTEN VAN ALFABETISCHE KLANTENLIJST VOLGENS KLANTCOD - ALAIN -")
        for i in range(7, 0, -1):
            t.at(10 - i, 0).p(i, "= ", JOBS[i - 1])
        t.at(11, 0).p(" 0 = EINDE")
        t.at(11, 35)
        p = t.getal("WELKE JOB : ", 2)
        if p in (0, "ESC"):
            return
        if p in (2, 5, 6):
            druk_return(t, f"{JOBS[p - 1]} IS NOG NIET OMGEZET", 21, 0)
            continue
        if p == 3:
            per_klantnr(t, d)
            continue
        if p == 7:
            export(t, d)
            continue
        if p not in (1, 4):
            continue
        sel = selectie(t, d, p)
        if sel is None:
            continue
        keuze = kies_uitvoer(t, 0, 40)
        if keuze == 0:
            continue
        c, c0, b0, art = sel
        kl = d.klanten()
        rij = [(nr, k) for nr, k in kl.items() if k["naam"].strip() and not k["naam"].startswith("z")
               and k.get("geschrapt") != "True" and past(k, c, b0, art)]
        if p == 4:
            rij.sort(key=lambda x: x[0])
        elif c0 == 2:
            rij.sort(key=lambda x: (x[1]["postcode_gemeente"], x[1]["naam"].upper()))
        else:
            rij.sort(key=lambda x: (x[1]["naam"].upper(), x[0]))
        rap = Rapport("klantlijst", liggend=True)  # KLIJALF: /f=0 /LC
        kop(rap, p, c, b0, art, d)
        for i, (nr, k) in enumerate(rij, 1):
            rap.p(regel(nr, k))
            if i % 5 == 0:
                rap.p("")
        rap.p("")
        rap.p(f"AANTAL KLANTEN : {len(rij)}")
        lever_af(t, rap, keuze)


def selectie(t, d, p):
    t.cls()
    t.at(2, 10).p(JOBS[p - 1])
    t.at(5, 0).p("SOORT KLIENT")
    t.at(5, 30).p("BEROEP")
    t.at(5, 60).p("ARTIKELS")
    rijen = [("ALLE KLIENTEN = 1", "PARTICULIER   = 1", "INDOLEC       = 1"),
             ("KL DH+SIEMENS = 2", "PARTICUL VIP  = 2", ""),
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
        t.at(20, 0, 80)
        c = t.getal("KEUZE SOORT KLIENT: ", 3)
        if c in (99, "ESC"):
            return None
        if isinstance(c, int) and 1 <= c <= 9:
            break
    c0 = 1
    if p != 4:
        while True:
            t.at(21, 0, 80)
            c0 = t.getal("Per POSTNR = 2 / Op NAAM = 1 / EINDE =0 : ", 2, "1")
            if c0 == 0:
                return None
            if c0 in (1, 2):
                break
    b0, art = 0, []
    if c in (1, 2, 3, 6):
        t.at(20, 0, 160)
        b0 = t.getal("BEROEP CODE / 0=ALLE / 99=EINDE ", 3, "0")
        if b0 == 99:
            return None
        t.at(20, 0, 160).p("ARTIKELCODE / 0=ALLE / 99=EINDE / MAX 6 ART CD")
        for a0 in range(6):
            t.at(21, (a0 + 1) * 8)
            a = t.getal(None, 3, "", leeg=0)
            if a == 99:
                return None
            if not a:
                break
            art.append(a)
    return c, c0, b0, art


def per_klantnr(t, d):
    keuze = kies_uitvoer(t, 0, 40)
    if keuze == 0:
        return
    rap = Rapport("klanten_per_nr", liggend=True)
    kl = d.klanten()
    while True:
        t.at(20, 10, 60)
        k1 = t.getal("KLIENTNR (0=EINDE) : ", 6)
        if k1 in (0, "ESC"):
            break
        k = kl.get(int(k1)) if isinstance(k1, (int, float)) else None
        if k is None:
            t.at(21, 10, 60).p("KLANT NIET GEVONDEN")
            continue
        t.at(21, 10, 60).p(k["naam"][:40])
        kk, *_ = codes(k.get("K", "0"))
        btw = k["btw_nr"] or ""
        rap.p(f"{kk:<14}{k['naam']:<36}BTW NR:{btw}")
        rap.p(f"{'':14}{(k['straat'] + ' ' + k['huisnr']).strip():<36}TEL NR:{k['telefoon']}")
        rap.p(f"{'':14}{k['postcode_gemeente']:<36}OMZET LJ: {_f(k['cumul_lopend_jaar']):12,.2f}")
        rap.p("")
    if rap.regels:
        lever_af(t, rap, keuze)


def export(t, d):
    kl = d.klanten()
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    w.writerow(["klantnr", "K", "soort", "beroep", "artikelcodes", "naam", "adres", "gemeente", "telefoon", "gsm",
                "email", "btw_nr", "omzet_vorig_jaar", "omzet_lopend_jaar", "saldo"])
    n = 0
    for nr in sorted(kl):
        k = kl[nr]
        if not k["naam"].strip() or k.get("geschrapt") == "True":
            continue
        kk, k2, b, a = codes(k.get("K", "0"))
        w.writerow([nr, k.get("K", ""), k2, b, "".join(map(str, a)), k["naam"], f"{k['straat']} {k['huisnr']}".strip(),
                    k["postcode_gemeente"], k["telefoon"], k.get("gsm", ""), k.get("email", ""), k["btw_nr"],
                    k["cumul_vorig_jaar"].replace(".", ","), k["cumul_lopend_jaar"].replace(".", ","),
                    k["saldo"].replace(".", ",")])
        n += 1
    rap = Rapport("klanten_export")
    rap.p(f"{n} klanten")
    lever_af(t, rap, 2, "csv", buf.getvalue())
