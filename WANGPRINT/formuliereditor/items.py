"""Grafische onderdelen van het tekenvlak (QGraphicsScene).

    BladItem       het witte blad (A4/A3, staand/liggend), raster en oorsprong
    ElementItem    één element uit formulieren.toml, getekend met render.py
    Greep          sleepbaar blokje om de grootte of een lijneinde te wijzigen
    WangTekstItem  voorbeeldtekst uit een WANG-bestand (niet bewerkbaar)

Alle coördinaten zijn scène-eenheden: 1/100 inch vanaf de rand van het blad.
"""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPainterPathStroker, QPen
from PySide6.QtWidgets import QGraphicsItem, QGraphicsRectItem

from . import model, tekenen

SELECTIEKLEUR = QColor(0, 120, 215)


# ---------------------------------------------------------------------------
# Het blad
# ---------------------------------------------------------------------------
class BladItem(QGraphicsItem):
    """Wit blad met schaduw, optioneel raster en een kruisje op de oorsprong."""

    def __init__(self, breedte: float, hoogte: float, oorsprong: tuple[float, float]):
        super().__init__()
        self.b, self.h = breedte, hoogte
        self.ox, self.oy = oorsprong
        self.raster = True
        self.setZValue(-1000)

    def boundingRect(self) -> QRectF:
        return QRectF(-20, -20, self.b + 60, self.h + 60)

    def paint(self, p: QPainter, option, widget=None):
        p.fillRect(QRectF(12, 12, self.b, self.h), QColor(0, 0, 0, 60))   # schaduw
        p.fillRect(QRectF(0, 0, self.b, self.h), Qt.white)
        if self.raster:
            # Raster per 1/10 inch, sterker per inch, vanaf de oorsprong.
            dun = QPen(QColor(225, 232, 240), 0)
            dik = QPen(QColor(190, 205, 225), 0)
            x, n = self.ox, 0
            while x <= self.b:
                p.setPen(dik if n % 10 == 0 else dun)
                p.drawLine(QPointF(x, 0), QPointF(x, self.h))
                x += 10
                n += 1
            y, n = self.oy, 0
            while y <= self.h:
                p.setPen(dik if n % 10 == 0 else dun)
                p.drawLine(QPointF(0, y), QPointF(self.b, y))
                y += 10
                n += 1
        # Oorsprong (0,0 in formulieren.toml)
        p.setPen(QPen(QColor(220, 60, 60), 0))
        p.drawLine(QPointF(self.ox - 8, self.oy), QPointF(self.ox + 8, self.oy))
        p.drawLine(QPointF(self.ox, self.oy - 8), QPointF(self.ox, self.oy + 8))
        p.setPen(QPen(QColor(150, 150, 150), 0))
        p.setBrush(Qt.NoBrush)
        p.drawRect(QRectF(0, 0, self.b, self.h))


# ---------------------------------------------------------------------------
# Een element
# ---------------------------------------------------------------------------
class ElementItem(QGraphicsItem):
    """Eén element van een onderdeel.

    Het item staat op positie (0,0) en tekent het element op zijn eigen
    coördinaten. Tijdens het slepen verandert enkel pos(); bij het loslaten
    telt het tekenvlak pos() bij de coördinaten van het element op en zet
    pos() terug op (0,0) (zie Tekenvlak.mouseReleaseEvent in venster.py).
    """

    def __init__(self, venster, onderdeel: str, index: int, el: dict, bewerkbaar: bool = True):
        super().__init__()
        self.venster = venster
        self.onderdeel = onderdeel
        self.index = index
        self.el = el
        self.bewerkbaar = bewerkbaar
        self._omtrek = None
        self.herbereken()
        if bewerkbaar:
            self.setFlags(QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemIsMovable
                          | QGraphicsItem.ItemSendsGeometryChanges)
            self.setCursor(Qt.SizeAllCursor)

    @property
    def sleutel(self) -> tuple[str, int]:
        return self.onderdeel, self.index

    def herbereken(self):
        """Na een wijziging van el: omtrek opnieuw meten en hertekenen."""
        self.prepareGeometryChange()
        self._omtrek = self.venster.meter.omtrek(self.el)
        self.update()

    def boundingRect(self) -> QRectF:
        r = self._omtrek.boundingRect()
        marge = max(6.0, float(self.el.get("dikte", 1)) + 4)
        if self.el.get("soort") == "afbeelding" or self.el.get("soort") == "tekst":
            # Tekst kan buiten zijn vak lopen (cursief, onderlijnd): ruime marge.
            marge = 12.0
        return r.adjusted(-marge, -marge, marge, marge)

    def shape(self) -> QPainterPath:
        """Klikgebied: bij lijnen en kaders enkel de lijn zelf (+ 4 eenheden),
        zodat je door een groot kader heen de tekst erin kunt aanklikken."""
        pad = QPainterPath()
        soort = self.el.get("soort")
        if soort in ("lijn", "kader"):
            pad.addPolygon(self._omtrek)
            if soort == "kader":
                pad.closeSubpath()
            s = QPainterPathStroker()
            s.setWidth(max(8.0, float(self.el.get("dikte", 1)) + 6))
            return s.createStroke(pad)
        pad.addPolygon(self._omtrek)
        pad.closeSubpath()
        return pad

    def itemChange(self, change, value):
        # Slepen: verschuiving afronden op de stap van het raster.
        if change == QGraphicsItem.ItemPositionChange and self.scene():
            stap = self.venster.sleep_stap()
            return QPointF(round(value.x() / stap) * stap, round(value.y() / stap) * stap)
        return super().itemChange(change, value)

    def paint(self, p: QPainter, option, widget=None):
        p.save()
        tk = tekenen.tekenaar(self.venster.taak, p)
        try:
            tk.element(self.el)
        except Exception as e:  # een fout element mag de editor niet stoppen
            p.restore()
            p.save()
            p.setPen(QPen(Qt.red, 0))
            p.drawText(self._omtrek.boundingRect().topLeft(), f"Fout: {e}")
        p.restore()
        if self.el.get("soort") == "afbeelding" and not self.el.get("bestand"):
            p.setPen(QPen(QColor(150, 150, 150), 0, Qt.DashLine))
            p.drawPolygon(self._omtrek)
            p.drawText(self._omtrek.boundingRect(), Qt.AlignCenter, "(geen afbeelding)")
        if self.isSelected():
            pen = QPen(SELECTIEKLEUR, 0, Qt.DashLine)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            if self.el.get("soort") == "lijn":
                p.drawPolyline(self._omtrek)
            else:
                p.drawPolygon(self._omtrek)


# ---------------------------------------------------------------------------
# Grepen
# ---------------------------------------------------------------------------
class Greep(QGraphicsRectItem):
    """Sleepbaar blokje (vaste grootte op het scherm).

    rol: "einde1"/"einde2" (lijn), "hoek" (kader/afbeelding: b en h),
         "rechts" (breedte b van een tekstvak).
    """

    GROOTTE = 9  # schermpixels

    def __init__(self, venster, item: ElementItem, rol: str, punt: QPointF):
        g = self.GROOTTE
        super().__init__(-g / 2, -g / 2, g, g)
        self.venster = venster
        self.item = item
        self.rol = rol
        self.setBrush(QBrush(Qt.white))
        self.setPen(QPen(SELECTIEKLEUR, 1.5))
        self.setZValue(10000)
        # Niet ItemIsMovable: dan zou Qt ook de geselecteerde elementen mee
        # verschuiven. De greep volgt de muis zelf (mouseMoveEvent).
        self.setFlags(QGraphicsItem.ItemIgnoresTransformations
                      | QGraphicsItem.ItemSendsGeometryChanges)
        self.setCursor(Qt.SizeFDiagCursor if rol == "hoek" else
                       Qt.SizeHorCursor if rol == "rechts" else Qt.CrossCursor)
        self.setPos(punt)

    def itemChange(self, change, value):
        if change == QGraphicsItem.ItemPositionChange and self.scene():
            stap = self.venster.sleep_stap()
            ox, oy = tekenen.oorsprong(self.venster.config)
            # Afronden in elementcoördinaten (vanaf de oorsprong).
            x = round((value.x() - ox) / stap) * stap
            y = round((value.y() - oy) / stap) * stap
            el = self.item.el
            if self.rol in ("einde1", "einde2"):
                n = self.rol[-1]
                el["x" + n], el["y" + n] = model.getal(x), model.getal(y)
            elif self.rol == "hoek":
                el["b"] = model.getal(max(stap, x - el.get("x", 0)))
                el["h"] = model.getal(max(stap, y - el.get("y", 0)))
                x, y = el["x"] + el["b"], el["y"] + el["h"]
            elif self.rol == "rechts":
                el["b"] = model.getal(max(10, x - el.get("x", 0)))
                x = el["x"] + el["b"]
                y = self.pos().y() - oy          # enkel horizontaal
            self.item.herbereken()
            self.venster.eigenschappen_live()
            return QPointF(x + ox, y + oy)
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        event.accept()

    def mouseMoveEvent(self, event):
        self.setPos(event.scenePos())        # via itemChange: afronden en toepassen

    def mouseReleaseEvent(self, event):
        event.accept()
        self.venster.einde_wijziging("Grootte wijzigen")


def grepen_voor(venster, item: ElementItem) -> list[Greep]:
    """Grepen voor één geselecteerd element (niet voor gedraaide teksten)."""
    el = item.el
    ox, oy = tekenen.oorsprong(venster.config)
    soort = el.get("soort")
    if soort == "lijn":
        return [Greep(venster, item, "einde1", QPointF(el["x1"] + ox, el["y1"] + oy)),
                Greep(venster, item, "einde2", QPointF(el["x2"] + ox, el["y2"] + oy))]
    if soort in ("kader", "afbeelding"):
        return [Greep(venster, item, "hoek",
                      QPointF(el.get("x", 0) + el.get("b", 0) + ox,
                              el.get("y", 0) + el.get("h", 0) + oy))]
    if soort == "tekst" and el.get("b") and not el.get("draai") \
            and not el.get("draai_rond_oorsprong"):
        r = item._omtrek.boundingRect()
        return [Greep(venster, item, "rechts", QPointF(r.right(), r.center().y()))]
    return []


# ---------------------------------------------------------------------------
# Voorbeeldtekst uit een WANG-bestand
# ---------------------------------------------------------------------------
class WangTekstItem(QGraphicsItem):
    """Tekst van één pagina van een WANG-bestand, bovenop het formulier.

    Wordt getekend zoals wangprint dat doet (Courier New, tekst_x/tekst_y van
    het formulier), zodat je kaders en kolommen op de echte tekst kunt
    afstemmen. Muisklikken gaan erdoor (niet selecteerbaar).
    """

    def __init__(self, venster, page, breedte: float, hoogte: float):
        super().__init__()
        self.venster = venster
        self.page = page
        self.b, self.h = breedte, hoogte
        self.setZValue(5000)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self.setOpacity(0.75)

    def boundingRect(self) -> QRectF:
        return QRectF(-200, -200, self.b + 400, self.h + 400)

    def paint(self, p: QPainter, option, widget=None):
        p.save()
        tk = tekenen.tekenaar(self.venster.taak, p)
        tekenen.teken_wang_tekst(tk, self.page)
        p.restore()
