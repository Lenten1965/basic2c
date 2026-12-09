"""Paneel met de eigenschappen van het geselecteerde element.

Elke wijziging gaat via het venster (venster.wijzig_element), zodat ze
ongedaan gemaakt kan worden. Tekst typen wordt pas één stap in "Ongedaan
maken" als je het tekstvak verlaat.
"""
from __future__ import annotations

import os

from PySide6.QtCore import Signal
from PySide6.QtGui import QColor, QFontDatabase
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from wangprint import render

HUISKLEUR = "(huiskleur)"
KLEURNAMEN = [HUISKLEUR, "black", "red", "limegreen", "gray", "lightgray"]
SOORT_NAAM = {"tekst": "Tekst", "lijn": "Lijn", "kader": "Kader", "afbeelding": "Afbeelding"}


class TekstVak(QPlainTextEdit):
    """Meerregelig tekstvak dat meldt wanneer de gebruiker het verlaat."""
    verlaten = Signal()
    binnen = Signal()

    def focusInEvent(self, e):
        self.binnen.emit()
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        super().focusOutEvent(e)
        self.verlaten.emit()


class EigenschappenPaneel(QWidget):
    def __init__(self, venster):
        super().__init__()
        self.venster = venster
        self.item = None                 # het ElementItem dat getoond wordt
        self.velden: dict[str, QWidget] = {}
        self._laag = QVBoxLayout(self)
        self._laag.setContentsMargins(6, 6, 6, 6)
        self._inhoud = None
        self.toon([])

    # ------------------------------------------------------------------
    def toon(self, items: list):
        """Bouwt het paneel op voor de selectie (0, 1 of meer elementen)."""
        if self._inhoud is not None:
            self._inhoud.setParent(None)
            self._inhoud.deleteLater()
        self.velden = {}
        self.item = items[0] if len(items) == 1 else None
        w = QWidget()
        form = QFormLayout(w)
        form.setContentsMargins(0, 0, 0, 0)
        if not items:
            uitleg = QLabel("Klik op een element om het te wijzigen, of voeg er een toe "
                            "met de knoppen bovenaan.\n\nSlepen = verplaatsen\n"
                            "Pijltjes = 1/100 inch, Shift+pijltjes = 1/10 inch\n"
                            "Ctrl+muiswiel = zoomen\nSlepen op een lege plek = "
                            "meerdere elementen kiezen")
            uitleg.setWordWrap(True)
            form.addRow(uitleg)
        elif len(items) > 1:
            form.addRow(QLabel(f"{len(items)} elementen geselecteerd.\n\n"
                               "Verplaatsen, uitlijnen, kopiëren en verwijderen werken "
                               "op alle geselecteerde elementen."))
        else:
            self._bouw(form, self.item.el)
        self._inhoud = w
        self._laag.addWidget(w)
        self._laag.addStretch(0)

    def _bouw(self, form: QFormLayout, el: dict):
        soort = el.get("soort")
        titel = QLabel(f"<b>{SOORT_NAAM.get(soort, soort)}</b> in onderdeel "
                       f"<b>{self.item.onderdeel}</b>")
        form.addRow(titel)
        if soort == "tekst":
            vak = TekstVak(el.get("tekst", ""))
            vak.setMinimumHeight(90)
            vak.setLineWrapMode(QPlainTextEdit.NoWrap)
            vak.binnen.connect(self.venster.begin_wijziging)
            vak.textChanged.connect(lambda: self._live("tekst", vak.toPlainText()))
            vak.verlaten.connect(lambda: self.venster.einde_wijziging("Tekst wijzigen"))
            self.velden["tekst"] = vak
            form.addRow("Tekst", vak)
            self._getal(form, el, "x", "X")
            self._getal(form, el, "y", "Y")
            self._font(form, el)
            self._getal(form, el, "pt", "Grootte (pt)", 1, 200, stap=0.5, standaard=9)
            self._kleur(form, el)
            rij = QHBoxLayout()
            for k, label in (("vet", "Vet"), ("cursief", "Cursief"), ("onderlijnd", "Onderlijnd")):
                cb = QCheckBox(label)
                cb.setChecked(bool(el.get(k)))
                cb.toggled.connect(lambda aan, k=k: self.venster.wijzig_element(
                    self.item, k, True if aan else None))
                self.velden[k] = cb
                rij.addWidget(cb)
            form.addRow("Stijl", rij)
            self._getal(form, el, "b", "Breedte vak", 0, 3000, optioneel=True)
            self._getal(form, el, "h", "Hoogte vak", 0, 3000, optioneel=True)
            if "draai_rond_oorsprong" in el:
                self._getal(form, el, "draai_rond_oorsprong", "Draai rond oorsprong", -360, 360)
            else:
                self._getal(form, el, "draai", "Draai (graden)", -360, 360, optioneel=True)
            info = QLabel("Breedte vak: de tekst loopt door op een volgende regel. "
                          "Draai: rond het beginpunt (X, Y).")
            info.setWordWrap(True)
            info.setStyleSheet("color: gray")
            form.addRow(info)
        elif soort == "lijn":
            for k in ("x1", "y1", "x2", "y2"):
                self._getal(form, el, k, k.upper())
            self._getal(form, el, "dikte", "Dikte", 0, 100, stap=0.5, standaard=1)
            self._kleur(form, el)
        elif soort == "kader":
            for k, l in (("x", "X"), ("y", "Y"), ("b", "Breedte"), ("h", "Hoogte")):
                self._getal(form, el, k, l)
            self._getal(form, el, "dikte", "Dikte", 0, 100, stap=0.5, standaard=1)
            self._kleur(form, el)
        elif soort == "afbeelding":
            for k, l in (("x", "X"), ("y", "Y"), ("b", "Breedte"), ("h", "Hoogte")):
                self._getal(form, el, k, l)
            pad = QLineEdit(el.get("bestand", ""))
            pad.setReadOnly(True)
            self.velden["bestand"] = pad
            kies = QPushButton("Kies…")
            kies.clicked.connect(self._kies_afbeelding)
            rij = QHBoxLayout()
            rij.addWidget(pad, 1)
            rij.addWidget(kies)
            form.addRow("Bestand", rij)
            verh = QPushButton("Hoogte volgens verhouding")
            verh.clicked.connect(self._verhouding)
            ware = QPushButton("Ware grootte")
            ware.clicked.connect(self._ware_grootte)
            rij2 = QHBoxLayout()
            rij2.addWidget(verh)
            rij2.addWidget(ware)
            form.addRow("", rij2)
        else:
            form.addRow(QLabel(f"Onbekend element: {el}"))
        uitleg = QLabel("Maten in 1/100 inch vanaf de oorsprong (rood kruisje). "
                        "1/100 inch = 0,254 mm.")
        uitleg.setWordWrap(True)
        uitleg.setStyleSheet("color: gray")
        form.addRow(uitleg)

    # -- veldsoorten ------------------------------------------------------
    def _getal(self, form, el, sleutel, label, minimum=-3000, maximum=5000, stap=1.0,
               optioneel=False, standaard=0):
        """Getalveld. Optioneel: 0 = "geen" (de sleutel verdwijnt uit het bestand)."""
        sp = QDoubleSpinBox()
        sp.setRange(minimum, maximum)
        sp.setDecimals(1)
        sp.setSingleStep(stap)
        sp.setKeyboardTracking(False)      # pas bij Enter, Tab of de pijltjes
        if optioneel:
            sp.setSpecialValueText("geen")
            sp.setMinimum(0)
        sp.setValue(float(el.get(sleutel, standaard) or 0))

        def gewijzigd(v, k=sleutel):
            waarde = None if (optioneel and v == 0) else v
            self.venster.wijzig_element(self.item, k, waarde)
        sp.valueChanged.connect(gewijzigd)
        self.velden[sleutel] = sp
        form.addRow(label, sp)

    def _font(self, form, el):
        cb = QComboBox()
        cb.setEditable(True)
        families = QFontDatabase.families()
        voorkeur = ["Arial", "Courier New", "Brush Script MT", "Times New Roman"]
        cb.addItems(voorkeur + [f for f in families if f not in voorkeur])
        cb.setCurrentText(el.get("font", "Arial"))
        cb.setMaxVisibleItems(20)
        cb.textActivated.connect(lambda t: self.venster.wijzig_element(self.item, "font", t))
        cb.lineEdit().editingFinished.connect(
            lambda: self.venster.wijzig_element(self.item, "font", cb.currentText().strip()
                                                or "Arial"))
        self.velden["font"] = cb
        form.addRow("Lettertype", cb)

    def _kleur(self, form, el):
        cb = QComboBox()
        cb.setEditable(True)
        cb.addItems(KLEURNAMEN)
        cb.setCurrentText(el.get("kleur") or HUISKLEUR)
        kies = QPushButton("…")
        kies.setFixedWidth(28)
        kies.setToolTip("Andere kleur kiezen")

        def zet(t):
            t = t.strip()
            if t and t != HUISKLEUR and not QColor(render.KLEUREN.get(t.lower(), t)).isValid():
                QMessageBox.warning(self, "Kleur", f"'{t}' is geen geldige kleur.\n"
                                    "Gebruik een naam (red, black ...) of #RRGGBB.")
                cb.setCurrentText(el.get("kleur") or HUISKLEUR)
                return
            self.venster.wijzig_element(self.item, "kleur", None if t in ("", HUISKLEUR) else t)

        def dialoog():
            huidig = render.kleur(self.item.el.get("kleur"), self.venster.huiskleur())
            c = QColorDialog.getColor(huidig, self, "Kleur kiezen")
            if c.isValid():
                cb.setCurrentText(c.name().upper())
                zet(c.name().upper())

        cb.textActivated.connect(zet)
        cb.lineEdit().editingFinished.connect(lambda: zet(cb.currentText()))
        kies.clicked.connect(dialoog)
        rij = QHBoxLayout()
        rij.addWidget(cb, 1)
        rij.addWidget(kies)
        self.velden["kleur"] = cb
        form.addRow("Kleur", rij)

    # -- afbeeldingen -----------------------------------------------------
    def _kies_afbeelding(self):
        pad, _ = QFileDialog.getOpenFileName(
            self, "Afbeelding kiezen", os.path.join(self.venster.map_, "afbeeldingen"),
            "Afbeeldingen (*.png *.jpg *.jpeg *.bmp *.gif)")
        if pad:
            rel = self.venster.afbeelding_in_map(pad)
            if rel:
                self.venster.wijzig_element(self.item, "bestand", rel)

    def _afbeelding(self):
        from PySide6.QtGui import QImage
        pad = os.path.join(self.venster.map_, self.item.el.get("bestand", ""))
        img = QImage(pad)
        return (pad, img) if not img.isNull() else (pad, None)

    def _verhouding(self):
        _, img = self._afbeelding()
        if img is not None and img.width():
            el = self.item.el
            self.venster.wijzig_element(self.item, "h",
                                        round(el.get("b", 100) * img.height() / img.width(), 1))

    def _ware_grootte(self):
        pad, img = self._afbeelding()
        if img is not None:
            b, h = render.ware_grootte(pad, img)
            self.venster.wijzig_element(self.item, {"b": round(b, 1), "h": round(h, 1)})

    # -- bijwerken zonder signalen (slepen met een greep, tekst typen) -----
    def _live(self, sleutel, waarde):
        if self.item is None:
            return
        self.venster.begin_wijziging()
        self.item.el[sleutel] = waarde
        self.item.herbereken()

    def behoud(self, items: list) -> bool:
        """Na het heropbouwen van het tekenvlak: is het nog hetzelfde element?

        Dan blijft het paneel staan (de cursor blijft in het veld waarin je
        bezig bent) en worden enkel de waarden ververst.
        """
        if (len(items) == 1 and self.item is not None
                and items[0].sleutel == self.item.sleutel
                and items[0].el.get("soort") == self.item.el.get("soort")
                and ("draai_rond_oorsprong" in items[0].el)
                == ("draai_rond_oorsprong" in self.item.el)):
            self.item = items[0]
            self.ververs()
            return True
        return False

    def ververs(self):
        """Zet de velden opnieuw uit het element (na slepen of ongedaan maken)."""
        if self.item is None:
            return
        el = self.item.el
        for k, w in self.velden.items():
            w.blockSignals(True)
            try:
                if isinstance(w, QDoubleSpinBox):
                    w.setValue(float(el.get(k, 9 if k == "pt" else 1 if k == "dikte" else 0)
                                     or 0))
                elif isinstance(w, QCheckBox):
                    w.setChecked(bool(el.get(k)))
                elif isinstance(w, QComboBox):
                    standaard = HUISKLEUR if k == "kleur" else "Arial"
                    w.setCurrentText(el.get(k) or standaard)
                elif isinstance(w, QLineEdit):
                    w.setText(el.get(k, ""))
                elif isinstance(w, TekstVak) and not w.hasFocus():
                    if w.toPlainText() != el.get("tekst", ""):
                        w.setPlainText(el.get("tekst", ""))
            finally:
                w.blockSignals(False)
