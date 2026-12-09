"""
cl_lees.py - zet de ruwe CL-export (TSV, zoals het Wang-systeem ze bewaart) om
naar bruikbare bestanden:

  uit/klanten.csv, uit/leveranciers.csv, uit/leverancier_contacten.csv,
  uit/facturen_uit.csv, uit/factuurlijnen_uit.csv, uit/facturen_in.csv   (UTF-8, kopregel, ';' niet nodig: ',' met quotes)
  uit/facturen_uit.jsonl   (één factuur per regel, met klant en lijnen genest)
  uit/controle.txt         (tellingen en sleutelcontroles)

Gebruik:  python cl_lees.py [map-met-TSV] [uitvoermap]
          standaard ..\\EXPORT  en  ..\\EXPORT\\uit

Omzettingen (zie Kadaster):
  datum   DDMMJJ als getal -> JJJJ-MM-DD (JJ < 80 -> 20JJ, anders 19JJ), 0 -> leeg
  bedrag  munt 1 = euro in centen -> /100 ; munt 0 = BEF (hele frank, ongewijzigd)
  CODES uitgaand  xxx x xx : btw-code 1..3, betaalcode, verkoopcode
  lijn    P2_1 = goederencode*100000 + factuurnr ; P2_3 = teken*10^7 + tekstadres
          P4_3 = aantal*100 (6 cijfers), reserve, btw-code ; P4_1 >= 10^7 -> P4_2 = volgend tekstdeel
          tekst die met "/" (0x2F) begint = onbekend artikel (met de hand ingetikt)
"""
import csv
import json
import os
import sys
from collections import defaultdict

HIER = os.path.dirname(os.path.abspath(__file__))
IN = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HIER, "..", "EXPORT")
UIT = sys.argv[2] if len(sys.argv) > 2 else os.path.join(IN, "uit")


def lees(naam):
    pad = os.path.join(IN, naam)
    if not os.path.exists(pad):
        print(f"ontbreekt: {naam}")
        return []
    with open(pad, encoding="latin-1", newline="") as f:
        r = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
        kop = [k.replace("\xa0", "_").strip() for k in next(r)]
        rijen = []
        for i, rij in enumerate(r, start=2):
            rij = [v.replace("\xa0", "_").strip() for v in rij]
            if len(rij) < len(kop):
                rij += [""] * (len(kop) - len(rij))
            elif len(rij) > len(kop):
                print(f"{naam} regel {i}: {len(rij)} kolommen i.p.v. {len(kop)}")
            rijen.append(dict(zip(kop, rij)))
        return rijen


def num(x):
    try:
        return float(x) if "." in x else int(x)
    except (ValueError, TypeError):
        return 0


def datum(x):
    d = num(x)
    if not d:
        return ""
    dd, mm, jj = d // 10000, d // 100 % 100, d % 100
    if not (1 <= dd <= 31 and 1 <= mm <= 12):
        return f"?{d}"
    return f"{2000 + jj if jj < 80 else 1900 + jj:04d}-{mm:02d}-{dd:02d}"


def bedrag(x, munt):
    v = num(x)
    return round(v / 100, 2) if munt == 1 else v


def schrijf_csv(naam, rijen):
    if not rijen:
        return
    with open(os.path.join(UIT, naam), "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rijen[0].keys()))
        w.writeheader()
        w.writerows(rijen)
    print(f"{naam}: {len(rijen)} rijen")


def relaties(prefix, extra_kol):
    hoofd, cijf = lees(f"{prefix[0]}.TSV"), {r["NR"]: r for r in lees(f"{prefix[1]}.TSV")}
    uit = {}
    for r in hoofd:
        c = cijf.get(r["NR"], {})
        nr, k = num(r["NR"]), num(r["K"])
        munt = num(c.get("T2_2"))
        c6, s1 = num(c.get("C6")), num(c.get("S1"))
        rij = {
            "nr": nr,
            "subcode": round((k - nr) * 10) if isinstance(k, float) else 0,
            "geschrapt": r["NAAM"].strip().lower() == "z",
            "naam": r["NAAM"],
            "straat": r["STRAAT"][:22].strip(),
            "huisnr": r["STRAAT"][22:].strip(),
            "postcode_gemeente": r["STAD"],
            extra_kol: "" if r.get(extra_kol.upper()) in (".", "idem") else r.get(extra_kol.upper(), ""),
            "btw_nr": f"BE{c6 // 10}{s1:09d}" if s1 else "",
            "telefoon": f"0{num(c.get('S2'))}" if num(c.get("S2")) else "",
            "cumul_vorig_jaar": bedrag(c.get("S3"), munt),
            "cumul_lopend_jaar": bedrag(c.get("S4"), munt),
            "saldo": bedrag(c.get("S6"), munt),
            "eerste_factuur": num(c.get("P1")),
            "laatste_factuur": num(c.get("P3")),
            "betaalcode": num(c.get("C3")),
            "kortingcode": num(c.get("C4")),
            "fax": f"0{num(c.get('T1_2'))}" if num(c.get("T1_2")) else "",
            "munt": "EUR" if munt == 1 else "BEF",
        }
        if "IBAN1" in r:
            rij["iban1"], rij["iban2"] = r["IBAN1"], r["IBAN2"]
        uit[nr] = rij
    return uit


def main():
    os.makedirs(UIT, exist_ok=True)
    controle = []

    klanten = relaties(("KLANTEN", "KLANTCIJ"), "adres_opstelling")
    for r in lees("KLANTEXT.TSV"):
        k = klanten.get(num(r["NR"]))
        if k:
            k["email"] = r["EMAIL"]
            k["gsm"] = f"0{num(r['S01_1'])}" if num(r["S01_1"]) else ""
    for k in klanten.values():
        k.setdefault("email", "")
        k.setdefault("gsm", "")
    schrijf_csv("klanten.csv", list(klanten.values()))

    lev = relaties(("LEVERANC", "LEVCIJF"), "filiaal")
    schrijf_csv("leveranciers.csv", list(lev.values()))
    schrijf_csv("leverancier_contacten.csv", [
        {"levnr": num(r["NR"]), "contact": {"1": "boekhouding", "2": "vertegenwoordiger", "3": "service"}.get(r["CONTACT"], r["CONTACT"]),
         "naam": r["NAAM"], "email": r["EMAIL"],
         "telefoon": f"0{num(r['TEL'])}" if num(r["TEL"]) else "",
         "fax": f"0{num(r['FAX'])}" if num(r["FAX"]) else "",
         "gsm": f"0{num(r['GSM'])}" if num(r["GSM"]) else ""} for r in lees("LEVCONT.TSV")])

    # uitgaande facturen
    koppen, facturen = lees("UFACT.TSV"), {}
    for r in koppen:
        munt, codes = num(r["MUNT"]) % 10, num(r["CODES"])
        facturen[num(r["SLOT"])] = {
            "factuurnr": num(r["FACTNR"]),
            "datum": datum(r["DATUM"]),
            "betaaldatum": datum(r["BETAALDATUM"]),
            "klantnr": num(r["KLANTNR"]),
            "btwcodes": [codes // 10 ** 5 % 10, codes // 10 ** 4 % 10, codes // 10 ** 3 % 10],
            "betaalcode": codes // 100 % 10,
            "verkoopcode": codes % 100,
            "basis_per_btwcode": [bedrag(r[f"BASIS{i}"], munt) for i in (1, 2, 3)],
            "korting_contant": bedrag(r["KORTING"], munt),
            "saldo": bedrag(r["SALDO"], munt),
            "volgende_factuur_klant": num(r["VOLGENDE"]),
            "vorige_factuur_klant": num(r["VORIGE"]),
            "munt": "EUR" if munt == 1 else "BEF",
            "lijnen": [],
        }
    lijnen = defaultdict(dict)
    for r in lees("UFLIJN.TSV"):
        slot, lijn, deel = num(r["SLOT"]), num(r["LIJN"]), num(r["DEEL"])
        f = facturen.get(slot)
        munt = 1 if not f or f["munt"] == "EUR" else 0
        if deel == 1:
            p21, p23, p43 = num(r["P2_1"]), num(r["P2_3"]), num(r["P4_3"])
            teken = -1 if p23 // 10 ** 7 == 1 else 1
            lijnen[slot][lijn] = {
                "lijn": lijn,
                "goederencode": p21 // 10 ** 5,
                "aantal": (p43 // 100) / 100,
                "btwcode": p43 % 10,
                "bedrag_excl": teken * bedrag(r["P2_2"], munt),
                "korting": teken * bedrag(r["P2_4"], munt),
                "recupel": 0,
                "tekst": [],
            }
        l = lijnen[slot].get(lijn)
        if not l:
            continue
        l["tekst"].append(r["TEKST"])
        if num(r["P4_1"]) // 10 ** 7 == 0:
            l["recupel"] += bedrag(r["P4_2"], munt)
    regels = []
    for slot, ls in lijnen.items():
        for l in ls.values():
            tekst = "\n".join(t for t in l["tekst"] if t not in ("", "."))
            l["onbekend_artikel"] = tekst.startswith("/")
            l["tekst"] = tekst[1:] if l["onbekend_artikel"] else tekst
            if slot in facturen:
                facturen[slot]["lijnen"].append(l)
            regels.append({"factuurnr": slot, **l})
    schrijf_csv("factuurlijnen_uit.csv", regels)
    schrijf_csv("facturen_uit.csv", [{k: (json.dumps(v) if isinstance(v, list) else v)
                                      for k, v in f.items() if k != "lijnen"} for f in facturen.values()])
    with open(os.path.join(UIT, "facturen_uit.jsonl"), "w", encoding="utf-8") as fj:
        for f in facturen.values():
            k = klanten.get(f["klantnr"], {})
            fj.write(json.dumps({**f, "klant": {"nr": f["klantnr"], "naam": k.get("naam", ""),
                                                "btw_nr": k.get("btw_nr", "")}}, ensure_ascii=False) + "\n")

    # inkomende facturen
    bed = {r["SLOT"]: r for r in lees("IFACTBED.TSV")}
    fin = []
    for r in lees("IFACT.TSV"):
        b, codes = bed.get(r["SLOT"], {}), num(r["CODES"])
        munt = codes % 10
        fin.append({
            "factuurnr": num(r["FACTNR"]), "datum": datum(r["DATUM"]), "vervaldatum": datum(r["VERVALDATUM"]),
            "betaaldatum": datum(r["BETAALDATUM"]), "boekdatum": datum(r["BOEKDATUM"]),
            "levnr": num(r["LEVNR"]), "factuurnr_leverancier": num(b.get("LEVFACTNR")),
            "btwcodes": json.dumps([codes // 10 ** 5 % 10, codes // 10 ** 4 % 10, codes // 10 ** 3 % 10]),
            "basis_btwcode1": bedrag(b.get("BTWBEDR1"), munt), "basis_btwcode2": bedrag(b.get("BTWBEDR2"), munt),
            "basis_btwcode3": bedrag(b.get("BTWBEDR3"), munt),
            "btw_aftrekbaar": bedrag(b.get("BTW_AFTREK"), munt), "btw_niet_aftrekbaar": bedrag(b.get("BTW_NIETAFTREK"), munt),
            "btw_verworpen": bedrag(b.get("BTW_VERWORPEN"), munt), "saldo": bedrag(b.get("SALDO"), munt),
            "goederencodes_ruw": f'{r["GOEDCD12"]}/{r["GOEDCD3"]}',
            "fi2_4_6_ruw": f'{b.get("FI2_4")}/{b.get("FI2_5")}/{b.get("FI2_6")}',
            "volgende_factuur_lev": num(r["VOLGENDE"]), "vorige_factuur_lev": num(r["VORIGE"]),
            "munt": "EUR" if munt == 1 else "BEF",
        })
    schrijf_csv("facturen_in.csv", fin)

    # controles op de sleutels
    zonder_klant = sum(1 for f in facturen.values() if f["klantnr"] not in klanten)
    zonder_lev = sum(1 for f in fin if f["levnr"] not in lev)
    slot_ongelijk = sum(1 for s, f in facturen.items() if f["factuurnr"] != s)
    keten_fout = sum(1 for k in klanten.values() if k["eerste_factuur"] and
                     facturen.get(k["eerste_factuur"], {}).get("klantnr") != k["nr"])
    controle += [
        f"klanten: {len(klanten)} (geschrapt {sum(k['geschrapt'] for k in klanten.values())})",
        f"leveranciers/onkostenrek.: {len(lev)}",
        f"uitgaande facturen: {len(facturen)}, lijnen: {len(regels)}",
        f"  factuur zonder bestaande klant: {zonder_klant}",
        f"  factuurnr <> slot: {slot_ongelijk}",
        f"  klant waarvan eerste factuur (P1) niet bij die klant hoort: {keten_fout}",
        f"  lijnen 'onbekend artikel': {sum(r['onbekend_artikel'] for r in regels)}",
        f"inkomende facturen: {len(fin)}, zonder bestaande leverancier: {zonder_lev}",
    ]
    with open(os.path.join(UIT, "controle.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(controle) + "\n")
    print("\n".join(controle))


if __name__ == "__main__":
    main()
