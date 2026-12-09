"""Brug naar de tekencode van wangprint (wangprint/render.py).

De editor tekent elk element met exact dezelfde functie als wangprint bij het
afdrukken (render.Tekenaar.element). Zo komt wat je op het scherm ziet overeen
met de afdruk: zelfde lettertypes, zelfde GDI+-marge, zelfde tekstafbreking.

Coördinaten in de editor (de "scène")
    1 eenheid = 1/100 inch, gemeten vanaf de linkerbovenhoek van het blad.
    De elementen in formulieren.toml zijn gemeten vanaf de oorsprong
    (config.toml, standaard 16,6 / 16,6). render.Tekenaar.d() telt die erbij.

Resolutie
    Op het scherm wordt getekend alsof het blad 1200 dpi heeft (zoals de
    PDF-uitvoer van wangprint) en daarna verkleind. Zo worden letters en
    tekstbreedtes berekend zoals bij het afdrukken, en niet afgerond op de
    pixels van het scherm. QFont rekent punten om met de resolutie van het
    echte apparaat (scherm: 96 dpi); de parameter schaal van render.Tekenaar
    vangt dat verschil op.
"""
from __future__ import annotations

import math
import os
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QFontMetricsF, QImage, QPainter, QPolygonF, QTransform

from wangprint import cli, escp, render


@dataclass
class EditorTaak:
    """Het deel van render.Taak dat render.Tekenaar.element nodig heeft."""
    config: dict                    # config.toml (oorsprong, Courier-breedte)
    formulieren: dict               # het model van de editor (stijl, overlays)
    map_: str                       # map van formulieren.toml (voor afbeeldingen)
    afbeeldingen_cache: dict = field(default_factory=dict)


VIRTUELE_DPI = 1200.0


def tekenaar(taak: EditorTaak, painter: QPainter) -> render.Tekenaar:
    """Tekenaar die op painter tekent in scène-eenheden (1/100 inch).

    De painter wordt verkleind met 100/1200: bewaar hem vooraf (save/restore).
    De tekenaar rekent in pixels van 1200 dpi (s = 12); de letters krijgen via
    schaal de grootte die bij 1200 dpi hoort, ook al is het apparaat 96 dpi.
    """
    dpi = painter.device().logicalDpiY() or 96
    painter.scale(100.0 / VIRTUELE_DPI, 100.0 / VIRTUELE_DPI)
    return render.Tekenaar(taak, painter, dpi, schaal=VIRTUELE_DPI / dpi)


def oorsprong(config: dict) -> tuple[float, float]:
    alg = config.get("algemeen", {})
    return float(alg.get("oorsprong_x", 0)), float(alg.get("oorsprong_y", 0))


# ---------------------------------------------------------------------------
# Omtrek van een element (voor selecteren en het kader rond de selectie)
# ---------------------------------------------------------------------------
class Meter:
    """Meet elementen op een onzichtbare afbeelding van 1200 dpi.

    Zelfde resolutie als bij het tekenen; de maten worden gedeeld door 12
    om scène-eenheden (1/100 inch) te krijgen, onafhankelijk van het scherm.
    """

    def __init__(self, taak: EditorTaak):
        self.taak = taak
        self.img = QImage(4, 4, QImage.Format_ARGB32)
        dpm = round(VIRTUELE_DPI / 0.0254)
        self.img.setDotsPerMeterX(dpm)
        self.img.setDotsPerMeterY(dpm)

    def omtrek(self, el: dict) -> QPolygonF:
        """Veelhoek (in scène-eenheden) rond het element."""
        soort = el.get("soort")
        ox, oy = oorsprong(self.taak.config)
        if soort == "lijn":
            return QPolygonF([QPointF(el["x1"] + ox, el["y1"] + oy),
                              QPointF(el["x2"] + ox, el["y2"] + oy)])
        if soort in ("kader", "afbeelding"):
            r = QRectF(el.get("x", 0) + ox, el.get("y", 0) + oy, el.get("b", 0), el.get("h", 0))
            return QPolygonF(r.normalized())
        if soort == "tekst":
            return self._tekst_omtrek(el, ox, oy)
        return QPolygonF()

    def _tekst_omtrek(self, el: dict, ox: float, oy: float) -> QPolygonF:
        """Zelfde berekening als render.Tekenaar.tekst: regels, afbreken, hoogte."""
        p = QPainter(self.img)
        try:
            tk = render.Tekenaar(self.taak, p, VIRTUELE_DPI)
            k = VIRTUELE_DPI / 100.0          # pixels per scène-eenheid
            pt = float(el.get("pt", 9))
            f = tk.font(el.get("font", "Arial"), pt, el.get("vet", False),
                        el.get("cursief", False), el.get("onderlijnd", False))
            fm = QFontMetricsF(f, self.img)
            pad = escp.gdi_padding(pt)
            regels = str(el.get("tekst", "")).replace("\r\n", "\n").split("\n")
            b = el.get("b")
            if b:
                regels = [r for regel in regels for r in tk._wrap(regel, fm, (b - 2 * pad) * k)]
            breedte = b or (max((fm.horizontalAdvance(r) for r in regels), default=0) / k
                            + 2 * pad)
            lh = fm.lineSpacing() / k
            n = len(regels)
            if el.get("h"):
                # Zoals render: regels die niet meer passen vallen weg.
                while n > 1 and ((n - 1) * lh + fm.height() / k) > el["h"] + 0.5:
                    n -= 1
            hoogte = el.get("h") or (n * lh)
        finally:
            p.end()
        x, y = float(el.get("x", 0)), float(el.get("y", 0))
        rect = QRectF(x + ox, y + oy, max(breedte, 4), max(hoogte, 4))
        t = QTransform()
        if el.get("draai_rond_oorsprong"):
            t.translate(ox, oy)
            t.rotate(float(el["draai_rond_oorsprong"]))
            t.translate(-ox, -oy)
        elif el.get("draai"):
            t.translate(x + ox, y + oy)
            t.rotate(float(el["draai"]))
            t.translate(-(x + ox), -(y + oy))
        return t.map(QPolygonF(rect))


# ---------------------------------------------------------------------------
# Voorbeeldtekst uit een WANG-bestand
# ---------------------------------------------------------------------------
def voorbeeld_paginas(data: dict, config: dict, code: str, pad: str | None,
                      papier: str, richting: str) -> list:
    """Interpreteert een WANG-bestand zoals wangprint dat doet voor formulier code.

    Geeft de pagina's (escp.Page) terug; de editor tekent enkel de tekst ervan,
    op dezelfde plaats als bij het afdrukken (tekst_x, tekst_y van het formulier).
    """
    if not pad or not os.path.isfile(pad) or not code.isdigit():
        return []
    args = [pad, f"/f={code}"]
    if papier == "A3":
        args.append("/A3")
    if richting:
        args.append("/" + richting)
    o = cli.parse(args)
    with open(pad, "rb") as f:
        inhoud = f.read()
    taak = render.maak_taak(o, inhoud, config, data, "voorbeeld")
    return taak.paginas


def teken_wang_tekst(tk: render.Tekenaar, page) -> None:
    """Tekent de tekst van één pagina zoals render.Tekenaar.pagina (stap 5)."""
    from PySide6.QtGui import QColor
    kleuren = {"black": QColor("black"), "red": QColor("red"), "gray": QColor("gray")}
    for op in page.ops:
        if isinstance(op, escp.TextOp):
            fo = op.font
            f = tk.font("Courier New", fo.pt, fo.bold, fo.italic, fo.underline)
            tk.tekst(op.x, op.y, op.text, f, fo.pt, kleuren.get(op.color, QColor(op.color)))


def afstand_tot_lijn(p: QPointF, a: QPointF, b: QPointF) -> float:
    """Kortste afstand van punt p tot het lijnstuk ab."""
    dx, dy = b.x() - a.x(), b.y() - a.y()
    l2 = dx * dx + dy * dy
    if l2 == 0:
        return math.hypot(p.x() - a.x(), p.y() - a.y())
    t = max(0.0, min(1.0, ((p.x() - a.x()) * dx + (p.y() - a.y()) * dy) / l2))
    return math.hypot(p.x() - (a.x() + t * dx), p.y() - (a.y() + t * dy))
