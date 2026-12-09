"""
wangdisk.py - leest BASIC-2C diskimages (.bs2) rechtstreeks, ALLEEN LEZEN.

Gebruik in de CL-reeks:
  1. als controle: het bootst de CL-programma's na op (een kopie van) de platters,
     zodat je de uitvoer van CL-UFACT e.d. kan vergelijken;
  2. als reserveroute: wie geen BASIC-2C meer heeft, kan hiermee alles uitlezen.

Recordformaat (DATA SAVE DA/DC, vastgesteld op echte sectoren 8-12-2026):
  81 01                      begin van een logisch record
  08 + 8 bytes               getal in Wang internal format (s, exp 2 BCD, 13 BCD mantisse)
  80+n + n bytes             alfaveld van n bytes (n <= 124)
  FD                         einde record
Een sector is 256 bytes; sector s staat op byte s*256 van het .bs2-bestand.
"""

SECTOR = 256


class Platter:
    def __init__(self, pad):
        self.f = open(pad, "rb")

    def sector(self, n, aantal=1):
        self.f.seek(n * SECTOR)
        return self.f.read(SECTOR * aantal)

    def record(self, n):
        """Geeft de velden van het DA-record op sector n als lijst (float of bytes)."""
        b = self.sector(n, 2)
        if len(b) < 2 or b[0] & 0xF0 != 0x80:
            raise ValueError(f"geen recordbegin op sector {n}: {b[:2].hex()}")
        i, velden = 2, []
        while i < len(b):
            c = b[i]
            if c == 0xFD:
                return velden
            if c == 0x08:
                velden.append(wang_getal(b[i + 1:i + 9]))
                i += 9
            elif c > 0x80:
                n_ = c - 0x80
                velden.append(b[i + 1:i + 1 + n_])
                i += 1 + n_
            else:
                raise ValueError(f"onbekend veldtype {c:02x} op sector {n}, byte {i}")
        raise ValueError(f"geen recordeinde op sector {n}")


def nibbles(b):
    for x in b:
        yield x >> 4
        yield x & 15


def wang_getal(b):
    n = list(nibbles(b))
    # exponent: eerst de eenheden, dan de tientallen (178.123 -> 0201 7812 3...)
    s, exp = n[0], n[2] * 10 + n[1]
    mant = 0
    for d in n[3:]:
        mant = mant * 10 + d
    if mant == 0:
        return 0.0
    if s & 8:
        exp = -exp
    w = mant / 10 ** 12 * 10 ** exp
    w = round(w, 12 - exp) if exp < 12 else w
    return -w if s & 1 else w


def unpack(b, digits, signed=False):
    """UNPACK met een beeld van `digits` cijfers (evt. met teken ervoor), herhaald over b."""
    nib = digits + (1 if signed else 0)
    nbytes = (nib + 1) // 2
    uit = []
    for k in range(0, len(b) - nbytes + 1, nbytes):
        n = list(nibbles(b[k:k + nbytes]))[:nib]
        teken = 1
        if signed:
            teken = -1 if n[0] & 1 else 1
            n = n[1:]
        w = 0
        for d in n:
            w = w * 10 + d
        uit.append(teken * w)
    return uit


def tekst(b):
    return b.decode("latin-1").rstrip(" \x00").replace("\xa0", "_")
