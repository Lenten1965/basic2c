"""
cl_lees_stock.py - zet de ruwe stock-export van CL-STOCK en CL-ART0 om naar bruikbare bestanden.

  uit/stocklijsten.csv     één rij per stocklijst (lijsthoofd)
  uit/stockartikels.csv    één rij per artikel in een stocklijst (sleutel lijst + lijn)
  uit/artikels_0000.csv    het grote "0000"-artikelbestand van D95 (sleutel rec)
  uit/stocklijsten.jsonl   één lijst per regel, met de artikels genest
  uit/controle_stock.txt   tellingen en de koppeling met de factuurlijnen

Gebruik:  python cl_lees_stock.py [map-met-TSV] [uitvoermap]   (standaard ..\\EXPORT en ..\\EXPORT\\uit)

Omzettingen (uit STOCKLS0 en het Kadaster):
  euro-lijst  S5_3 / 10^5 = 1  -> prijzen P6_1..5 in centen (/100), stockwaarden S4 /10
  prijscodes  C4/C6 = coëfficiënt x 100000
  datums      DDMMJJ -> JJJJ-MM-DD
  "0000"      prijzen x100 ; D3_3 besteldatum
Koppeling met factuurlijnen: het deel vóór de eerste komma van de lijntekst is het typenummer.
Er wordt vergeleken zonder spaties en in hoofdletters (zoals ARTKEY, 17 tekens).
"""
import csv
import json
import os
import sys
from collections import defaultdict

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
import cl_lees  # noqa: E402
from cl_lees import lees, num, datum, schrijf_csv  # noqa: E402

UIT = cl_lees.UIT


def sleutel(t):
    return t.replace(" ", "").upper()[:17]


def coef(x):
    return round(num(x) / 100000, 5)


def main():
    os.makedirs(UIT, exist_ok=True)
    hoofd = lees("STLHOOFD.TSV")
    cijf = {r["LIJST"]: r for r in lees("STLCIJF.TSV")}
    art = lees("START.TSV")
    acij = {(r["LIJST"], r["LIJN"]): r for r in lees("STARTCIJ.TSV")}
    ast = {(r["LIJST"], r["LIJN"]): r for r in lees("STARTST.TSV")}

    lijsten, euro = [], {}
    for h in hoofd:
        c = cijf.get(h["LIJST"], {})
        e = num(c.get("S5_3", "0")) // 10 ** 5 == 1
        euro[h["LIJST"]] = e
        s4 = [num(c.get(f"S4_{i}", "0")) for i in range(1, 19)]
        s4 = [round(v / 10, 2) if e else v * 10 for v in s4]
        rij = {
            "lijst": h["LIJST"], "index_lijsten": num(h["IDX"]), "omschrijving": h["OMSCHRIJVING"],
            "munt": "EUR" if e else "BEF",
            "artikelgroep": num(c.get("C5_1", "0")), "soort_lijst": num(c.get("C5_2", "0")),
            "aantal_lijnen": num(c.get("C5_7", "0")),
        }
        for i in range(1, 9):
            rij[f"prijscode_{i}"] = coef(h[f"C4_{i}"])
        for i in range(1, 19):
            rij[f"s4_{i}"] = s4[i - 1]
        for i in range(1, 7):
            rij[f"s5_{i}"] = num(c.get(f"S5_{i}", "0"))
        lijsten.append(rij)

    artikels = []
    for a in art:
        k = (a["LIJST"], a["LIJN"])
        c, s = acij.get(k, {}), ast.get(k, {})
        e = euro.get(a["LIJST"], False)
        p = [num(a[f"P6_{i}"]) for i in range(1, 7)]
        p5 = [round(v / 100, 2) if e else v for v in p[:5]]
        rij = {
            "lijst": a["LIJST"], "lijn": num(a["LIJN"]), "typenr": a["TYPENR"], "typenr_leverancier": a["TYPENR_LEV"],
            "omschrijving": a["OMSCHRIJVING"], "barcode": a["BARCODE"] if a["BARCODE"] != "0" else "",
            "kortingsgroep_lev": a["H6"],
            "lijstprijs": p5[0], "oude_lijstprijs": p5[1], "plaatsingsprijs": p5[2],
            "verkoopprijs": p5[3], "nettoprijs": p5[4], "gn8": p[5],
        }
        for i in range(1, 7):
            rij[f"prijscode_{i}"] = coef(c.get(f"C6_{i}", "0"))
        rij["inkoopcode"] = coef(c.get("C6_7", "0"))
        rij["extra_inkoopkorting"] = num(c.get("C6_8", "0"))
        namen = ["stock", "min_stock", "omzet_lopend_jaar", "omzet_vorig_jaar", "stockplaats"]
        for g in range(3):
            for j, n in enumerate(namen):
                rij[f"{n}_{g + 1}"] = num(s.get(f"S6_{g * 6 + j + 1}", "0"))
        rij["consignatie"] = num(s.get("S6_6", "0"))
        rij["gewicht_kg"] = num(s.get("S6_12", "0"))
        rij["verpakking_min_bestelling"] = num(s.get("S6_18", "0"))
        rij["in_bestelling"] = num(c.get("S7_1", "0"))
        rij["besteldatum"] = datum(c.get("S7_2", "0"))
        rij["bestelcode"] = num(c.get("S7_3", "0"))
        rij["levnr"] = num(c.get("S7_4", "0"))
        rij["laatste_levering"] = datum(c.get("S7_5", "0"))
        rij["s7_6"] = num(c.get("S7_6", "0"))
        for i, n in enumerate(["recupelcode", "siemenscode", "toeslagcode", "btwcode", "artikelcode", "artikelgroep", "c7_7"], start=1):
            rij[n] = num(c.get(f"C7_{i}", "0"))
        artikels.append(rij)

    a0 = lees("ART0000.TSV")
    b0 = {r["REC"]: r for r in lees("ART0000B.TSV")}
    nul = []
    for a in a0:
        b = b0.get(a["REC"], {})
        rij = {
            "rec": num(a["REC"]), "typenr": a["TYPENR"], "typenr_leverancier": a["TYPENR_LEV"],
            "omschrijving": a["OMSCHRIJVING"], "prijsgroep": a["PRIJSGROEP"],
            "barcode": a["BARCODE"] if a["BARCODE"] != "0" else "",
            "lijstprijs": num(a["LIJSTPRIJS"]) / 100, "verkoopprijs": num(a["VERKOOPPRIJS"]) / 100,
            "nettoprijs": num(a["NETTOPRIJS"]) / 100,
            "min_bestelling": num(a["C3_1"]), "stukprijs": num(a["C3_2"]), "recupelcode": num(a["C3_3"]),
            "verpakkingseenheid": num(a["C3_4"]),
            "gn8": num(b.get("D3_1", "0")), "gewicht": num(b.get("D3_2", "0")),
            "besteldatum": datum(b.get("D3_3", "0")), "bestelcode_aantal": num(b.get("D3_4", "0")),
            "status": num(b.get("D4_1", "0")), "bebatcode": num(b.get("D4_2", "0")),
            "lalcode": num(b.get("D4_3", "0")), "toeslag_cu_ag": num(b.get("D4_4", "0")),
        }
        for i in range(5, 11):
            rij[f"d4_{i}"] = num(b.get(f"D4_{i}", "0"))
        rij["prijsgroep_leverancier"] = b.get("PRIJSGROEP_LEV", "")
        nul.append(rij)

    schrijf_csv("stocklijsten.csv", lijsten)
    schrijf_csv("stockartikels.csv", artikels)
    schrijf_csv("artikels_0000.csv", nul)

    per_lijst = defaultdict(list)
    for a in artikels:
        per_lijst[a["lijst"]].append(a)
    with open(os.path.join(UIT, "stocklijsten.jsonl"), "w", encoding="utf-8") as f:
        for l in lijsten:
            f.write(json.dumps(dict(l, artikels=per_lijst.get(l["lijst"], [])), ensure_ascii=False) + "\n")

    # koppeling met de factuurlijnen
    controle = [f"stocklijsten: {len(lijsten)}", f"stockartikels: {len(artikels)}", f"0000-artikels: {len(nul)}"]
    in_stock = {sleutel(a["typenr"]) for a in artikels}
    in_nul = {sleutel(a["typenr"]) for a in nul}
    pad = os.path.join(UIT, "factuurlijnen_uit.csv")
    if os.path.exists(pad):
        tel = defaultdict(int)
        with open(pad, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r["onbekend_artikel"] == "True":
                    tel["onbekend artikel (/)"] += 1
                    continue
                t = r["tekst"]
                if "," not in t:
                    tel["zonder typenummer (geen komma)"] += 1
                    continue
                k = sleutel(t.split(",", 1)[0])
                if k in in_stock:
                    tel["typenr in een stocklijst"] += 1
                elif k in in_nul:
                    tel["typenr in 0000-bestand"] += 1
                else:
                    tel["typenr nergens gevonden"] += 1
        controle.append("factuurlijnen uitgaand, koppeling op typenummer:")
        controle += [f"  {k}: {v}" for k, v in sorted(tel.items())]
    with open(os.path.join(UIT, "controle_stock.txt"), "w", encoding="utf-8") as f:
        f.write("\n".join(controle) + "\n")
    print("\n".join(controle))


if __name__ == "__main__":
    main()
