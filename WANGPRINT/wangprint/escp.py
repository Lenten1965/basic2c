"""Interpreter voor het WANGprint-stuurcodedialect (v2.0-compatibel).

Zet de bytes van een WANG-printbestand om naar een paginamodel: per pagina een
lijst tekenopdrachten (tekst op een positie, KOPIE-stempel). Deze module kent
geen Qt; alle maten zijn in 1/100 inch, zoals in v2 (GDI+ PageUnit Display).

Let op: dit is het eigen dialect van WANGprint v2, géén echte EPSON ESC/P.
Zie LEESMIJ.md voor de tabel met stuurcodes.
"""
from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

log = logging.getLogger("wangprint")

ESC, HT, LF, VT, FF, CR, SO = 27, 9, 10, 11, 12, 13, 14

# Courier New: regelhoogte (ascent + descent) en tekenbreedte zoals GDI+ ze
# gebruikte. Gemeten in de productie-PDF's: 11pt -> 17 per regel en 9,443 per
# teken; 8pt -> 13 en 6,867; 22pt vet -> 18,883 per teken.
COURIER_LINE_FACTOR = 2320 / 2048          # (ascent 1705 + descent 615) / em
DEFAULT_COURIER_ADVANCE_PER_PT = 0.8585    # 1/100 inch per punt lettergrootte


def font_height(pt: float) -> int:
    """Font.Height van .NET: regelhoogte in pixels op 96 dpi, naar boven afgerond.

    Op de printer is 1 eenheid = 1/100 inch, dus dit is ook de regelafstand.
    """
    return int(math.ceil(round(pt * 96 / 72 * COURIER_LINE_FACTOR, 6)))


def gdi_padding(pt: float) -> float:
    """GDI+ DrawString/MeasureString zet 1/6 em extra links en rechts."""
    return pt * 100 / 72 / 6


@dataclass(frozen=True)
class Font:
    pt: float
    bold: bool = False
    italic: bool = False
    underline: bool = False


@dataclass
class TextOp:
    x: float
    y: float
    text: str
    font: Font
    color: str


@dataclass
class StampOp:
    """KOPIE-stempel omdat 'COPY ' of 'KOPIE ' in de tekst stond."""


@dataclass
class Page:
    ops: list = field(default_factory=list)


@dataclass
class Layout:
    """Wat de interpreter per formulier moet weten."""
    x0: float = 0            # tekstverschuiving X (v2: num4)
    y0: float = 0            # tekstverschuiving Y (v2: num5)
    base_pt: int = 11        # 11 normaal, 8 bij /LC
    # Bij CR met Y >= cr_vanaf: ofwel nieuwe pagina (blanco), ofwel Y = cr_naar.
    cr_vanaf: float = 1090
    cr_naar: float | None = 920
    pagina_einde: float | None = None   # blanco: nieuwe pagina als Y > dit
    ht_modus: str = "v2"     # "v2" (teller zoals v2) of "epson" (volgende tab rechts)
    courier_advance_per_pt: float = DEFAULT_COURIER_ADVANCE_PER_PT


class Interpreter:
    """Leest een WANG-bestand teken per teken, zoals pdoc_PrintPage in v2.

    Gewone tekens worden verzameld in een stuk tekst (chunk). Bij elk
    stuurteken wordt dat stuk op de huidige positie geplaatst en schuift X op
    met de breedte ervan; daarna voert het stuurteken zijn werking uit.
    """

    def __init__(self, data: bytes, layout: Layout):
        # Tekst als Windows-1252 (euroteken = 0x80). cp1252 geeft precies één
        # teken per byte, zodat self.raw en self.text dezelfde indexen hebben.
        # Parameters van ESC-codes worden uit de ruwe bytes gelezen: ESC ! 128
        # mag niet als euroteken (8364) gelezen worden.
        self.raw = data
        self.text = data.decode("cp1252", errors="replace")
        self.L = layout
        # Statische tabellen zoals in v2: blijven bewaard over pagina's heen.
        self.vt = [0] * 26
        self.ht = [0] * 11
        self.h = 0
        self.warned: set[str] = set()

    # -- maten -------------------------------------------------------------
    def advance(self, pt: float) -> float:
        """Breedte van één Courier-teken in 1/100 inch."""
        return pt * self.L.courier_advance_per_pt

    def measure(self, s: str, font: Font) -> float:
        """Breedte zoals GDI+ MeasureString (zonder spaties achteraan)."""
        core = s.rstrip(" ")
        return len(core) * self.advance(font.pt) + 2 * gdi_padding(font.pt)

    def _warn(self, msg: str):
        """Logt een waarschuwing één keer per bestand (geen crash zoals v2)."""
        if msg not in self.warned:
            self.warned.add(msg)
            log.warning(msg)

    # -- hoofdlus ----------------------------------------------------------
    def run(self) -> list[Page]:
        """Geeft de pagina's terug. Een nieuwe pagina begint bij FF of, bij
        blanco (formulier 0), als de tekst onderaan het blad komt."""
        t = self.text
        raw = self.raw
        n = len(t)
        L = self.L
        base = Font(L.base_pt)
        pages: list[Page] = []
        i = 0
        while True:
            # Elke pagina begint zoals in v2 met het basisfont, zwart, bovenaan.
            # De tabtabellen (vt, ht) blijven wel bewaard.
            page = Page()
            pages.append(page)
            font, color = base, "black"
            x, y = L.x0, L.y0
            chunk = ""
            new_page = False

            def flush():
                """Plaatst de verzamelde tekst en schuift X op."""
                nonlocal x, chunk
                if chunk:
                    page.ops.append(TextOp(x, y, chunk, font, color))
                    x += self.measure(chunk, font)
                    if "COPY " in chunk or "KOPIE " in chunk:
                        page.ops.append(StampOp())
                chunk = ""

            while i < n:
                c = t[i]
                o = ord(c)
                if o > 31:
                    chunk += c
                    i += 1
                    continue
                if o < 31:          # v2: elk stuurteken (behalve 31) plaatst eerst de tekst
                    flush()
                if o == ESC:
                    i += 1
                    cmd = raw[i] if i < n else -1
                    if cmd == 33:  # ESC ! n
                        i += 1
                        v = raw[i] if i < n else -1
                        p = L.base_pt
                        if v == 0:
                            font, color = Font(p), "black"
                        elif v == 1:
                            font = Font(p - 1)
                        elif v == 2:
                            color = "red"
                        elif v == 3:
                            color = "gray"
                        elif v == 4:
                            font = Font(p - 3)
                        elif v == 6:
                            font = Font(p - 4)
                        elif v == 8:
                            font = Font(p, bold=True)
                        elif v == 24:
                            font = Font(p, bold=True, underline=True)
                        elif v == 64:
                            font = Font(p, italic=True)
                        elif v == 80:
                            font = Font(p, bold=True, italic=True)
                        elif v == 128:
                            font = Font(p, underline=True)
                        else:
                            self._warn(f"ESC ! {v} niet ondersteund (genegeerd)")
                    elif cmd == 64:  # ESC @
                        x, y = L.x0, L.y0
                        font = Font(L.base_pt)
                    elif cmd == 66:  # ESC B n1..nk NUL: verticale tabs (in regels)
                        j = 1
                        while i + j < n and raw[i + j] > 0:
                            if j < len(self.vt):
                                self.vt[j] = raw[i + j]
                            j += 1
                        i += j
                    elif cmd == 67:  # ESC C n: paginalengte, genegeerd
                        i += 1
                        if i < n and raw[i] == 0:   # ESC C NUL n (in inch)
                            i += 1
                    elif cmd == 68:  # ESC D n1..nk NUL: horizontale tabs (kolommen)
                        if i + 1 < n and raw[i + 1] == 0:
                            i += 1
                            self.h = 1
                        else:
                            j = 1
                            while i + j < n and raw[i + j] > 0:
                                if j < len(self.ht):
                                    self.ht[j] = raw[i + j]
                                    if j + 1 < len(self.ht):
                                        self.ht[j + 1] = 0
                                j += 1
                            i += j
                            if L.ht_modus == "epson":
                                self.h = 1
                    elif cmd == 71:  # ESC G
                        font = Font(L.base_pt, bold=True)
                    elif cmd == 72:  # ESC H
                        font = Font(L.base_pt)
                    else:
                        self._warn(f"onbekende code ESC {cmd} (genegeerd)")
                elif o == HT:
                    if L.ht_modus == "epson":
                        stops = [v * 10 + L.x0 for v in self.ht[1:] if v]
                        nxt = [s for s in stops if s > x + 0.01]
                        if nxt:
                            x = nxt[0]
                    else:
                        if self.h < len(self.ht):
                            x = self.ht[self.h] * 10 + L.x0
                        self.h += 1
                elif o == LF:
                    y += font_height(font.pt)
                    if font.pt == 2 * L.base_pt:
                        font = Font(L.base_pt)
                elif o == VT:
                    fh = font_height(font.pt)
                    j = 1
                    while j < len(self.vt) - 1 and self.vt[j] != 0 and self.vt[j] < (y - L.y0) / fh:
                        j += 1
                    y = self.vt[j] * fh
                elif o == FF:
                    rest = t[i + 1:]
                    if rest and any(ord(ch) > 32 for ch in rest):
                        i += 1
                        new_page = True
                        break
                    # FF op het einde (eventueel met enkel CR/LF erna): geen lege pagina
                elif o == CR:
                    x = L.x0
                    if y >= L.cr_vanaf:
                        if L.pagina_einde is not None:
                            if y > L.pagina_einde:
                                i += 1
                                new_page = True
                                break
                        elif L.cr_naar is not None:
                            y = L.cr_naar
                elif o == SO:
                    font = Font(2 * L.base_pt, bold=True)
                elif o == 0:
                    pass
                else:
                    self._warn(f"stuurteken {o} niet ondersteund (genegeerd)")
                i += 1

            if not new_page:
                flush()  # v2-bug: laatste regel zonder CR/LF ging verloren
                break
        return pages
