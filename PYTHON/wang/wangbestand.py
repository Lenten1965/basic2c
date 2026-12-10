"""
wangbestand.py - leest een BASIC-2C platter (.bs2) rechtstreeks. ALLEEN LEZEN.

Het bestand wordt altijd met open(..., "rb") geopend: er wordt nooit naar een platter geschreven.
Wijzigingen (DATA SAVE DA in Python) gaan naar een overlay in de werkkopie (platters.py): Platter.overlay =
{sector: 256 bytes} wordt bij het lezen vóór het .bs2-bestand geraadpleegd.
Recordformaat (vastgesteld in de CL-reeks, 8-12-2026):
  sector s = bytes s*256 .. s*256+255
  81 nn / 82 nn   begin van een (deel van een) logisch record; 81 = laatste sector van het record
  08 + 8 bytes    getal in Wang-formaat
  80+n + n bytes  alfaveld van n bytes
  FD              einde van de velden in deze sector
"""
SECTOR = 256


def nibbles(b):
    for x in b:
        yield x >> 4
        yield x & 15


def wang_getal(b):
    """Getal in Wang internal format: teken, exponent (eenheden dan tientallen), 13 BCD-cijfers."""
    n = list(nibbles(b))
    s, exp = n[0], n[2] * 10 + n[1]
    mant = 0
    for d in n[3:]:
        mant = mant * 10 + d
    if mant == 0:
        return 0.0
    if s & 8:
        exp = -exp
    w = mant / 10 ** 12 * 10 ** exp
    w = round(w, max(0, 12 - exp)) if exp < 12 else w
    return -w if s & 1 else w


def getal_bytes(v):
    """Omgekeerde van wang_getal: float -> 8 bytes Wang-formaat (13 cijfers mantisse, afgerond)."""
    from decimal import ROUND_HALF_UP, Decimal
    d = Decimal(repr(float(v)))
    if d == 0:
        return bytes(8)
    neg = d < 0
    d = abs(d)
    exp = d.adjusted()
    mant = int((d.scaleb(12 - exp)).quantize(Decimal(1), rounding=ROUND_HALF_UP))
    if mant >= 10 ** 13:
        mant //= 10
        exp += 1
    s = (1 if neg else 0) | (8 if exp < 0 else 0)
    e = abs(exp)
    n = [s, e % 10, e // 10] + [int(c) for c in f"{mant:013d}"]
    return bytes((n[i] << 4) | n[i + 1] for i in range(0, 16, 2))


def pack(waarden, cijfers, teken=False):
    """PACK(...): omgekeerde van unpack (herhaald beeld van `cijfers` BCD-cijfers, evt. tekennibble)."""
    uit = bytearray()
    for w in waarden:
        w = int(round(w))
        n = [int(c) for c in f"{abs(w):0{cijfers}d}"[-cijfers:]]
        if teken:
            n = [1 if w < 0 else 0] + n
        if len(n) % 2:
            n.append(0)
        uit += bytes((n[i] << 4) | n[i + 1] for i in range(0, len(n), 2))
    return bytes(uit)


def unpack(b, cijfers, teken=False):
    """UNPACK(...) van een alfaveld: herhaald beeld van `cijfers` BCD-cijfers (evt. met tekennibble)."""
    nib = cijfers + (1 if teken else 0)
    nbytes = (nib + 1) // 2
    uit = []
    for k in range(0, len(b) - nbytes + 1, nbytes):
        n = list(nibbles(b[k:k + nbytes]))[:nib]
        sg = 1
        if teken:
            sg = -1 if n[0] & 1 else 1
            n = n[1:]
        w = 0
        for d in n:
            w = w * 10 + d
        uit.append(sg * w)
    return uit


def tekst(b):
    """Alfaveld -> str. Stuurtekens worden spatie, de Wang-underscore (A0) wordt '_'."""
    s = bytes(c if c >= 0x20 else 0x20 for c in b).decode("latin-1")
    return s.replace("\xa0", "_").rstrip(" ")


def record_sectoren(velden, oud=()):
    """DATA SAVE DA: velden (float = getal, bytes = alfa) -> lijst van sectoren van 256 bytes.
    Kop 82 nn per sector, 81 nn op de laatste; een veld past altijd volledig in een sector.
    `oud` = de huidige sectoren: de bytes na FD blijven zoals ze waren."""
    sectoren, cur = [], bytearray()
    for v in velden:
        f = (bytes([0x08]) + getal_bytes(v)) if isinstance(v, (int, float)) else bytes([0x80 + len(v)]) + bytes(v)
        if 2 + len(cur) + len(f) + 1 > SECTOR:
            sectoren.append(cur)
            cur = bytearray()
        cur += f
    sectoren.append(cur)
    uit = []
    for i, c in enumerate(sectoren):
        kop = bytes([0x81 if i == len(sectoren) - 1 else 0x82, (i + 1) % 256])
        b = kop + bytes(c) + bytes([0xFD])
        rest = oud[i][len(b):] if i < len(oud) and len(oud[i]) == SECTOR else bytes(SECTOR - len(b))
        uit.append(b + rest)
    return uit


class Platter:
    def __init__(self, pad):
        self.pad = pad
        self.f = open(pad, "rb")  # alleen lezen
        self._cat = None
        self.overlay = {}  # sector -> 256 bytes uit de werkkopie

    def sluit(self):
        self.f.close()

    def sector(self, n):
        if n in self.overlay:
            return self.overlay[n]
        self.f.seek(n * SECTOR)
        return self.f.read(SECTOR)

    def velden(self, n, getypt=False):
        """Velden van één sector. getypt=True: getallen als float, alfa als bytes."""
        b = self.sector(n)
        i, uit = 2, []
        while i < len(b):
            c = b[i]
            if c == 0xFD:
                return uit
            if c == 0x08:
                uit.append(wang_getal(b[i + 1:i + 9]) if getypt else b[i + 1:i + 9])
                i += 9
            elif c > 0x80:
                k = c - 0x80
                uit.append(b[i + 1:i + 1 + k])
                i += 1 + k
            else:
                raise ValueError(f"onbekend veldtype {c:02x} op sector {n}")
        raise ValueError(f"geen recordeinde op sector {n}")

    def record(self, n):
        """Volledig logisch record vanaf sector n (over meerdere sectoren tot de 81-sector)."""
        uit = []
        while True:
            b = self.sector(n)
            uit += self.velden(n)
            if b[0] == 0x81:
                return uit, n + 1
            n += 1

    def ruwe_velden(self, n):
        """Het logisch record vanaf sector n als getypte velden (float/bytes) + de sectornummers."""
        uit, secs = [], []
        while True:
            b = self.sector(n)
            if not b or b[0] & 0xF0 != 0x80:
                raise ValueError(f"geen record op sector {n}")
            secs.append(n)
            uit += self.velden(n, getypt=True)
            if b[0] == 0x81:
                return uit, secs
            n += 1

    def waarden(self, n):
        """DATA LOAD DA (n): het logisch record vanaf sector n, getallen als float. Geeft (waarden, volgende)."""
        uit = []
        while True:
            b = self.sector(n)
            if not b or b[0] & 0xF0 != 0x80:
                raise ValueError(f"geen record op sector {n}")
            uit += self.velden(n, getypt=True)
            if b[0] == 0x81:
                return uit, n + 1
            n += 1

    def dc(self, naam, aantal=None):
        """DATA LOAD DC OPEN + DATA LOAD DC: opeenvolgende records van een catalogusbestand tot `aantal` waarden."""
        b, e = self.catalogus()[naam]
        uit = []
        while b <= e and (aantal is None or len(uit) < aantal):
            try:
                w, b = self.waarden(b)
            except ValueError:
                break
            uit += w
        return uit if aantal is None else uit[:aantal]

    def catalogus(self):
        if self._cat is None:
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
            self._cat = cat
        return self._cat

    def getallen(self, naam):
        """DATA LOAD DC van een numerieke matrix (bv. TOESLAG, RECUPEL8, NBTWCD) als lijst floats."""
        b, _ = self.catalogus()[naam]
        velden, _ = self.record(b)
        return [wang_getal(v) if len(v) == 8 else v for v in velden]
