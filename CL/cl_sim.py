"""
cl_sim.py - bootst de CL-programma's na in Python, rechtstreeks op de .bs2-bestanden.

ALLEEN LEZEN: de platters worden met open(..., "rb") geopend; er wordt nooit
naar een platter geschreven. Uitvoer: dezelfde TSV-bestanden (zelfde kolommen)
als CL-BTW/CL-KLANT/CL-LEV/CL-UFACT/CL-IFACT, standaard in EXPORT\\SIM.

Waarvoor:
  - vergelijken met de uitvoer van de echte CL-programma's (controle);
  - reserveroute als BASIC-2C ooit niet meer draait.

Gebruik:
  python cl_sim.py [map-met-platters] [uitvoermap]
  standaard: \\\\Server2012\\nplplatv6\\platters  en  ..\\EXPORT\\SIM
"""
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from wangdisk import Platter, unpack, tekst  # noqa: E402

PLAT = sys.argv[1] if len(sys.argv) > 1 else "//Server2012/nplplatv6/platters"
UIT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(HIER, "..", "EXPORT", "SIM")
TAB = "\t"


def getal(x, dec=0):
    """Zelfde opmaak als DEFFN'201 in de CL-programma's."""
    w = round(abs(x) * 10 ** dec)
    s = str(w).rjust(dec + 1, "0")
    if dec:
        s = s[:-dec] + "." + s[-dec:]
    return ("-" if x < 0 and w else "") + s


def schrijf(naam, kop, rijen):
    with open(os.path.join(UIT, naam), "w", encoding="latin-1", newline="\r\n") as f:
        f.write(TAB.join(kop) + "\n")
        n = 0
        for r in rijen:
            f.write(TAB.join(r) + "\n")
            n += 1
    print(f"{naam}: {n} rijen")


def relaties(d19, d29, van, tot, lev):
    rel, cijf, extra = [], [], []
    for nr in range(van, tot + 1):
        try:
            r = d19.record(nr + 10000)
            if int(r[0]) != nr:
                continue
            k, n1, n2, n3, n4, n5, n6, c, t = r[:9]
            S, P, C = unpack(n5, 9, True), unpack(n6, 6), unpack(c, 2)
            T1, T2 = unpack(t[33:45], 12), unpack(t[45:48], 2)
        except (ValueError, IndexError):
            continue
        rij = [getal(nr), getal(k, 4), tekst(n1), tekst(n2), tekst(n3[:29]), n3[29:30].hex().upper(), tekst(n4)]
        if lev:
            for b in (t[0:16], t[16:32]):
                rij.append(tekst(b) if b[:1].isupper() else "")
        rel.append(rij)
        cijf.append([getal(nr)] + [getal(v) for v in S + P + C + T1 + T2] + [t[32:33].hex().upper()])
        try:
            x = d29.record(nr + 10000)
            if int(x[0]) != nr:
                continue
        except (ValueError, IndexError):
            continue
        if lev:
            namen, mails, s0 = x[1:4], x[4:7], unpack(x[7], 9, True)
            for j in range(3):
                if tekst(namen[j]) or tekst(mails[j]) or s0[j] or s0[j + 3] or s0[j + 6]:
                    extra.append([getal(nr), getal(x[0], 4), getal(j + 1), tekst(namen[j]), tekst(mails[j]),
                                  getal(s0[j]), getal(s0[j + 3]), getal(s0[j + 6])])
        else:
            s1 = unpack(x[11], 9, True)
            extra.append([getal(nr), getal(x[0], 4), tekst(x[10])] + [getal(v) for v in s1])
    return rel, cijf, extra


def ufact(d23, d24, d25):
    kop, lijn = [], []
    for sec in range(10000, 35000):
        try:
            r = d23.record(sec)
        except ValueError:
            continue
        for j in range(4):
            n = (sec - 10000) * 4 + j
            U, V = unpack(r[j][:30], 6), unpack(r[j][30:60], 9, True)
            if U[0] == 0 or n == 0:
                continue
            kop.append([getal(n)] + [getal(v) for v in U + V])
            a, m = U[9], 0
            while a and m < 500:
                try:
                    p2 = unpack(d24.record(a // 14 + 2000)[a % 14], 8)
                except (ValueError, IndexError):
                    break
                if p2[0] % 10 ** 5 != n % 10 ** 5:
                    break
                m += 1
                t3, deel = p2[2] % 10 ** 7, 0
                while deel < 50:
                    deel += 1
                    try:
                        rr = d25.record(t3 // 5 + 2000)
                        p4 = unpack(rr[5 + t3 % 5], 8)
                    except (ValueError, IndexError):
                        break
                    lijn.append([getal(n), getal(m), getal(deel), getal(a)] + [getal(v) for v in p2]
                                + [getal(t3)] + [getal(v) for v in p4] + [tekst(rr[t3 % 5])])
                    if p4[0] // 10 ** 7 == 1 and p4[1]:
                        t3 = p4[1]
                        continue
                    break
                a += 1
    return kop, lijn


def ifact(d22):
    kop, bed = [], []
    for sec in range(10000, 60000):
        try:
            r = d22.record(sec)
        except ValueError:
            continue
        for j in range(2):
            n = (sec - 10000) * 2 + j
            U, V = unpack(r[j][:42], 6), unpack(r[j][42:112], 9, True)
            if U[0] == 0 or n == 0:
                continue
            kop.append([getal(n)] + [getal(v) for v in U])
            bed.append([getal(n)] + [getal(v) for v in V])
    return kop, bed


def main():
    os.makedirs(UIT, exist_ok=True)
    p = lambda x: Platter(os.path.join(PLAT, x))
    d19, d29 = p("plat9.bs2"), p("plat29.bs2")

    kop_rel = ["NR", "K", "NAAM", "STRAAT", "STAD", "STAT30HEX"]
    kop_cijf = (["NR"] + [f"S{i}" for i in range(1, 7)] + [f"P{i}" for i in range(1, 11)]
                + [f"C{i}" for i in range(1, 9)] + ["T1_1", "T1_2", "T2_1", "T2_2", "T2_3", "T33HEX"])

    rel, cijf, extra = relaties(d19, d29, 1, 19999, lev=False)
    schrijf("KLANTEN.TSV", kop_rel + ["ADRES2"], rel)
    schrijf("KLANTCIJ.TSV", kop_cijf, cijf)
    schrijf("KLANTEXT.TSV", ["NR", "K0", "EMAIL", "S01_1", "S01_2"], extra)

    rel, cijf, extra = relaties(d19, d29, 20000, 21499, lev=True)
    schrijf("LEVERANC.TSV", kop_rel + ["FILIAAL", "IBAN1", "IBAN2"], rel)
    schrijf("LEVCIJF.TSV", kop_cijf, cijf)
    schrijf("LEVCONT.TSV", ["NR", "K0", "CONTACT", "NAAM", "EMAIL", "TEL", "FAX", "GSM"], extra)

    kop, lijn = ufact(p("platbh1.bs2"), p("platbh3.bs2"), p("platbh4.bs2"))
    schrijf("UFACT.TSV", ["SLOT", "FACTNR", "DATUM", "FU1_3", "BETAALDATUM", "KLANTNR", "VOLGENDE", "VORIGE",
                          "CODES", "MUNT", "LIJNADRES", "BASIS1", "BASIS2", "BASIS3", "KORTING", "FU2_5", "SALDO"], kop)
    schrijf("UFLIJN.TSV", ["SLOT", "LIJN", "DEEL", "CIJFADRES", "P2_1", "P2_2", "P2_3", "P2_4", "TEKSTADRES",
                           "P4_1", "P4_2", "P4_3", "TEKST"], lijn)

    kop, bed = ifact(p("platbh2.bs2"))
    schrijf("IFACT.TSV", ["SLOT", "FACTNR", "DATUM", "VERVALDATUM", "BETAALDATUM", "LEVNR", "VOLGENDE", "VORIGE",
                          "CODES", "GOEDCD12", "GOEDCD3", "FI1_11", "FI1_12", "FI1_13", "BOEKDATUM"], kop)
    schrijf("IFACTBED.TSV", ["SLOT", "BTWBEDR1", "BTWBEDR2", "BTWBEDR3", "FI2_4", "FI2_5", "FI2_6", "BTW_AFTREK",
                             "BTW_NIETAFTREK", "BTW_VERWORPEN", "SALDO", "FI2_11", "FI2_12", "LEVFACTNR", "FI2_14"], bed)


if __name__ == "__main__":
    main()
