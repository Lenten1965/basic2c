"""Instellingenvenster bij 'wangprint' zonder argumenten (zoals het v2-venster)."""
from __future__ import annotations

import os

from PySide6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QLabel, QLineEdit, QMessageBox, QPushButton, QSpinBox,
                               QVBoxLayout, QWidget)

from . import cli, render, uitvoer


class Venster(QWidget):
    """Instellingen invullen en dan Preview, Print of PDF opslaan."""

    def __init__(self, app, o: cli.Opdracht):
        super().__init__()
        self.app = app
        self.setWindowTitle("WANGprint")
        self.printers = uitvoer.printerlijst()

        self.bestand = QLineEdit(o.bestand or o.bestand_arg or "")
        self.bestand.setPlaceholderText("leeg = ingebouwde testbon, GEEN = formulier zonder tekst")
        kies = QPushButton("Bestand…")
        kies.clicked.connect(self.kies_bestand)
        rij_bestand = QHBoxLayout()
        rij_bestand.addWidget(self.bestand)
        rij_bestand.addWidget(kies)

        self.kopies = QSpinBox()
        self.kopies.setRange(1, 99)
        self.kopies.setValue(max(1, o.kopies))

        code = o.formulier or 0
        self.formulier = QComboBox()
        # Lijst uit formulieren.toml, zodat nieuwe formulieren meteen verschijnen
        for n, naam in render.formulier_lijst(app.formulieren):
            self.formulier.addItem(f"{n}  {naam}", n)
        basis = code % 10
        idx = self.formulier.findData(basis)
        self.formulier.setCurrentIndex(max(0, idx))
        self.kopie = QCheckBox("+20 KOPIE")
        self.kopie.setChecked(code >= 20)

        self.p = self._printer_combo(o.p_nummer, o.p_naam)
        self.q = self._printer_combo(o.q_nummer, o.q_naam, zelfde=not o.q_gegeven)

        self.papier = QComboBox()
        self.papier.addItems(["A4", "A3"])
        self.papier.setCurrentText("A3" if o.a3 else "A4")
        self.richting = QComboBox()
        self.richting.addItem("Staand", "")
        self.richting.addItem("Liggend (/LS)", "LS")
        self.richting.addItem("Liggend compact (/LC)", "LC")
        self.richting.setCurrentIndex(max(0, self.richting.findData(o.richting)))

        self.opdracht = o
        form = QFormLayout()
        form.addRow("Bestand", rij_bestand)
        form.addRow("Aantal afdrukken (/k)", self.kopies)
        form.addRow("Formulier (/f)", self.formulier)
        form.addRow("", self.kopie)
        form.addRow("Printer origineel (/p)", self.p)
        form.addRow("Printer kopies (/q)", self.q)
        form.addRow("Papier", self.papier)
        form.addRow("Richting", self.richting)
        if o.afbeeldingen:
            form.addRow("Afbeeldingen", QLabel("\n".join(a.pad for a in o.afbeeldingen)))

        knoppen = QHBoxLayout()
        for tekst, actie in (("Preview", self.preview), ("Print", self.print_),
                             ("PDF opslaan…", self.pdf)):
            b = QPushButton(tekst)
            b.clicked.connect(actie)
            knoppen.addWidget(b)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addLayout(knoppen)
        self.resize(560, 0)

    def _printer_combo(self, nummer, naam, zelfde=False) -> QComboBox:
        """Keuzelijst met de printers; zelfde=True voegt "zelfde als origineel" toe."""
        c = QComboBox()
        if zelfde:
            c.addItem("(zelfde als origineel)", None)
        for i, p in enumerate(self.printers):
            c.addItem(f"{i}  {p}", p)
        try:
            gekozen = uitvoer.kies_printer(nummer, naam, self.app.config) if (nummer is not None or naam) else None
        except uitvoer.PrinterFout:
            gekozen = None
        if gekozen is None and not zelfde:
            gekozen = uitvoer.standaardprinter()
        if gekozen:
            i = c.findData(gekozen)
            if i >= 0:
                c.setCurrentIndex(i)
        return c

    def kies_bestand(self):
        pad, _ = QFileDialog.getOpenFileName(self, "Af te drukken bestand", self.app.standaard_map)
        if pad:
            self.bestand.setText(pad)

    def _taak(self) -> render.Taak | None:
        """Maakt een taak uit de velden in het venster (None als het bestand ontbreekt)."""
        o = cli.Opdracht()
        tekst = self.bestand.text().strip()
        o.bestand_arg = tekst or None
        if tekst.upper() == "GEEN":
            o.bestand = "GEEN"
        o.kopies = self.kopies.value()
        o.formulier = self.formulier.currentData() + (20 if self.kopie.isChecked() else 0)
        o.p_naam = self.p.currentData()
        if self.q.currentData():
            o.q_naam = self.q.currentData()
            o.q_gegeven = True
        o.a3 = self.papier.currentText() == "A3"
        o.richting = self.richting.currentData()
        o.afbeeldingen = self.opdracht.afbeeldingen
        o.afbeelding_elke_pagina = self.opdracht.afbeelding_elke_pagina
        o.c_x, o.c_y = self.opdracht.c_x, self.opdracht.c_y
        try:
            data, titel = self.app.lees_bestand(o)
        except OSError:
            QMessageBox.warning(self, "WANGprint", f"Bestand {tekst} niet gevonden.")
            return None
        return render.maak_taak(o, data, self.app.config, self.app.formulieren, titel)

    def preview(self):
        t = self._taak()
        if t:
            uitvoer.preview(t, self)

    def print_(self):
        t = self._taak()
        if t:
            try:
                uitvoer.afdrukken(t)
            except Exception as e:
                QMessageBox.critical(self, "WANGprint", f"Er was een probleempje met het printen.\n{e}")

    def pdf(self):
        t = self._taak()
        if not t:
            return
        voorstel = os.path.splitext(t.titel)[0] + ".pdf" if os.path.sep in t.titel else "wangprint.pdf"
        pad, _ = QFileDialog.getSaveFileName(self, "PDF opslaan", voorstel, "PDF (*.pdf)")
        if pad:
            uitvoer.naar_pdf(t, pad)
