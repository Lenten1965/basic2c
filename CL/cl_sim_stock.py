"""
cl_sim_stock.py - Python-nabootsing van CL-STOCK en CL-ART0, ALLEEN LEZEN op kopieën van de platters.

  python cl_sim_stock.py <kopie D91 stock.bs2> <kopie D95 stockl2.bs2> [uitvoermap]

Schrijft dezelfde TSV-bestanden als de BASIC-programma's (standaard naar ..\\EXPORT\\SIM):
  STLHOOFD.TSV  STLCIJF.TSV  START.TSV  STARTCIJ.TSV  STARTST.TSV   (stocklijsten D91)
  ART0000.TSV   ART0000B.TSV                                         ("0000"-bestand D95)

Stocklijst op D91 = DC-bestand met de lijstnaam (4 tekens, uit LIJSTEN), 1 lijsthoofd + 44 artikels,
één record per sector. Formaten (uit STOCKLS0, regels 4940-5140):
  hoofd   B5$,A4$,A5$,B4$,P4$(########),P5$(16 cijfers),H4$,C4$(######),S4$(+#######),S5$(######),C5$(####)
  artikel B7$,A6$,A7$,B6$,P6$(########),P7$(16 cijfers),H6$,C6$(######),S6$(+#####),S7$(######),C7$(####)
"0000" op D95 = DC-bestand, per record A3$(2)124 (één artikel), formaten uit ARTNEW1/ARTHAAL6.
"""
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)
from wangdisk import unpack, tekst  # noqa: E402

SECTOR = 256
Q = "\t"


def getal(x, dec=0):
    """Zelfde uitvoer als DEFFN'201: geen spaties, geen voorloopnullen."""
    w = round(abs(x) * 10 ** dec)
    if w >= 10 ** 13:
        return "?"
    s = str(w).rjust(dec + 1, "0")
    if dec:
        s = s[:-dec] + "." + s[-dec:]
    return ("-" if x < 0 and w > 0 else "") + s


def alfa(b):
    """Zoals CL-STOCK een alfaveld schrijft: stuurtekens (< 20h) worden spatie, afsluitende spaties weg."""
    return bytes(c if c >= 0x20 else 0x20 for c in b).decode("latin-1").rstrip(" ")


def barcode(b):
    """16 cijfers; BASIC drukt hoog en laag deel af zodat er geen precisie verloren gaat."""
    return str(unpack(b, 16)[0])


class Image:
    def __init__(self, pad):
        self.f = open(pad, "rb")

    def sector(self, n):
        self.f.seek(n * SECTOR)
        return self.f.read(SECTOR)

    def velden(self, n):
        """Velden van één sector (record of deel van een record) als lijst bytes/float."""
        b = self.sector(n)
        i, uit = 2, []
        while i < len(b):
            c = b[i]
            if c == 0xFD:
                return uit
            if c == 0x08:
                uit.append(b[i + 1:i + 9])
                i += 9
            elif c > 0x80:
                k = c - 0x80
                uit.append(b[i + 1:i + 1 + k])
                i += 1 + k
            else:
                raise ValueError(f"onbekend veldtype {c:02x} op sector {n}")
        raise ValueError(f"geen recordeinde op sector {n}")

    def catalogus(self):
        """Naam -> (begin, einde) uit de catalogusindex (16 bytes per item, type 0x10 = data)."""
        # sector 0, byte 1 = aantal indexsectoren; item: 10, ?, begin(2), einde(2), hoge byte begin, hoge byte einde, naam(8)
        cat = {}
        for s in range(self.sector(0)[1]):
            b = self.sector(s)
            for j in range(0, 256, 16):
                if s == 0 and j == 0:
                    continue
                e = b[j:j + 16]
                if e[0] != 0x10:
                    continue
                naam = e[8:16].decode("latin-1").rstrip()
                begin = (e[6] << 16) | int.from_bytes(e[2:4], "big")
                einde = (e[7] << 16) | int.from_bytes(e[4:6], "big")
                cat[naam] = (begin, einde)
        return cat


def stocklijsten(img, uit):
    cat = img.catalogus()
    # LIJSTEN: één record L$(1000)4 over meerdere sectoren
    b, e = cat["LIJSTEN"]
    namen = []
    s = b
    while len(namen) < 1000 and s <= e:
        namen += img.velden(s)
        s += 1
    namen = namen[:1000]
    f1 = open(os.path.join(uit, "STLHOOFD.TSV"), "w", encoding="latin-1", newline="\r\n")
    f2 = open(os.path.join(uit, "STLCIJF.TSV"), "w", encoding="latin-1", newline="\r\n")
    f3 = open(os.path.join(uit, "START.TSV"), "w", encoding="latin-1", newline="\r\n")
    f4 = open(os.path.join(uit, "STARTCIJ.TSV"), "w", encoding="latin-1", newline="\r\n")
    f5 = open(os.path.join(uit, "STARTST.TSV"), "w", encoding="latin-1", newline="\r\n")
    f1.write(Q.join(["IDX", "LIJST", "BEZET", "A5", "OMSCHRIJVING", "H4", "BARCODE"] + [f"P4_{i}" for i in range(1, 7)] + [f"C4_{i}" for i in range(1, 9)]) + "\n")
    f2.write(Q.join(["LIJST"] + [f"S4_{i}" for i in range(1, 19)] + [f"S5_{i}" for i in range(1, 7)] + [f"C5_{i}" for i in range(1, 8)]) + "\n")
    f3.write(Q.join(["LIJST", "LIJN", "BEZET", "TYPENR", "TYPENR_LEV", "OMSCHRIJVING", "H6", "BARCODE"] + [f"P6_{i}" for i in range(1, 7)]) + "\n")
    f4.write(Q.join(["LIJST", "LIJN"] + [f"C6_{i}" for i in range(1, 9)] + [f"S7_{i}" for i in range(1, 7)] + [f"C7_{i}" for i in range(1, 8)]) + "\n")
    f5.write(Q.join(["LIJST", "LIJN"] + [f"S6_{i}" for i in range(1, 19)]) + "\n")
    nl = na = nf = 0
    for idx, n in enumerate(namen, start=1):
        if n[:1] in (b".", b"\xff") or n.strip() == b"":
            continue
        naam = n.decode("latin-1").rstrip()
        if naam not in cat:
            nf += 1
            continue
        b0 = cat[naam][0]
        h = img.velden(b0)
        B5, A4, A5, B4, P4, P5, H4, C4, S4, S5, C5 = h
        lijst = alfa(A4)
        rij = [getal(idx), lijst, alfa(B5), alfa(A5), alfa(B4), alfa(H4), barcode(P5)]
        rij += [getal(v) for v in unpack(P4, 8)] + [getal(v) for v in unpack(C4, 6)]
        f1.write(Q.join(rij) + "\n")
        rij = [lijst] + [getal(v) for v in unpack(S4, 7, True)] + [getal(v) for v in unpack(S5, 6)] + [getal(v) for v in unpack(C5, 4)]
        f2.write(Q.join(rij) + "\n")
        nl += 1
        for j in range(1, 45):
            B7, A6, A7, B6, P6, P7, H6, C6, S6, S7, C7 = img.velden(b0 + j)
            if A6.rstrip(b" ") == b".":
                continue
            k = [lijst, getal(j)]
            f3.write(Q.join(k + [alfa(B7), alfa(A6), alfa(A7), alfa(B6), alfa(H6), barcode(P7)] + [getal(v) for v in unpack(P6, 8)]) + "\n")
            f4.write(Q.join(k + [getal(v) for v in unpack(C6, 6)] + [getal(v) for v in unpack(S7, 6)] + [getal(v) for v in unpack(C7, 4)]) + "\n")
            f5.write(Q.join(k + [getal(v) for v in unpack(S6, 5, True)]) + "\n")
            na += 1
    for f in (f1, f2, f3, f4, f5):
        f.close()
    print(f"stocklijsten: {nl}, artikels: {na}, lijstnaam zonder bestand: {nf}")


def art0000(img, uit):
    cat = img.catalogus()
    b, e = cat["0000"]
    f1 = open(os.path.join(uit, "ART0000.TSV"), "w", encoding="latin-1", newline="\r\n")
    f2 = open(os.path.join(uit, "ART0000B.TSV"), "w", encoding="latin-1", newline="\r\n")
    f1.write(Q.join(["REC", "TYPENR", "TYPENR_LEV", "OMSCHRIJVING", "PRIJSGROEP", "BARCODE", "LIJSTPRIJS", "VERKOOPPRIJS", "NETTOPRIJS"] + [f"C3_{i}" for i in range(1, 5)]) + "\n")
    f2.write(Q.join(["REC"] + [f"D3_{i}" for i in range(1, 5)] + [f"D4_{i}" for i in range(1, 11)] + ["PRIJSGROEP_LEV"]) + "\n")
    n = leeg = 0
    for r in range(1, 200000):
        s = b + r - 1
        if s > e:
            break
        if img.sector(s)[0] == 0xA0:  # einde-bestandsmarkering (DATA SAVE END)
            break
        v = img.velden(s)
        if len(v) != 2:
            continue
        a1, a2 = v
        t = a1[:20]
        if t.rstrip(b" ") in (b".", b""):
            leeg += 1
            continue
        k = getal(r)
        f1.write(Q.join([k, alfa(a1[:20]), alfa(a1[20:40]), alfa(a1[40:90]), alfa(a1[102:108]), barcode(a1[116:124])]
                        + [getal(x) for x in unpack(a1[90:102], 8)] + [getal(x) for x in unpack(a1[108:116], 4)]) + "\n")
        f2.write(Q.join([k] + [getal(x) for x in unpack(a2[:16], 8)] + [getal(x) for x in unpack(a2[16:26], 2)] + [alfa(a2[26:32])]) + "\n")
        n += 1
    f1.close()
    f2.close()
    print(f"0000-artikels: {n}, lege records: {leeg}")


def main():
    d91, d95 = sys.argv[1], sys.argv[2]
    uit = sys.argv[3] if len(sys.argv) > 3 else os.path.join(HIER, "..", "EXPORT", "SIM")
    os.makedirs(uit, exist_ok=True)
    stocklijsten(Image(d91), uit)
    art0000(Image(d95), uit)


if __name__ == "__main__":
    main()
