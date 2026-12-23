"""Hoofdvenster van de formulier-editor.

Indeling
    links   : lijst van formulieren en onderdelen, eigenschappen van het formulier
    midden  : het blad (WYSIWYG), getekend met wangprint/render.py
    rechts  : elementen van het actieve onderdeel en hun eigenschappen

Ongedaan maken
    Elke wijziging bewaart een momentopname van het hele model vóór en na de
    wijziging (Momentopname). Het model is klein, dus dat is eenvoudig en
    betrouwbaar. Na elke stap wordt het tekenvlak opnieuw opgebouwd.
"""
from __future__ import annotations

import copy
import os
import shutil
import sys
import tempfile

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer, QUrl
from PySide6.QtGui import (QAction, QDesktopServices, QIcon, QKeySequence, QPainter,
                           QUndoCommand, QUndoStack)
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox,
                               QDockWidget, QFileDialog, QFormLayout,
                               QGraphicsScene, QGraphicsView, QGroupBox, QHBoxLayout,
                               QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMainWindow, QMenu, QMessageBox, QPushButton, QSpinBox,
                               QToolBar, QToolButton, QTreeWidget, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from shiboken6 import isValid

from wangprint import cli, render, uitvoer

from . import items, model, tekenen
from .eigenschappen import EigenschappenPaneel

PAPIERKEUZES = [("A4 staand", "A4", ""), ("A4 liggend", "A4", "LS"),
                ("A3 staand", "A3", ""), ("A3 liggend", "A3", "LS")]


# ---------------------------------------------------------------------------
# Ongedaan maken
# ---------------------------------------------------------------------------
class Momentopname(QUndoCommand):
    """Wijziging = model vóór en na. Ongedaan maken zet het oude model terug."""

    def __init__(self, venster, voor: dict, na: dict, tekst: str):
        super().__init__(tekst)
        self.venster, self.voor, self.na = venster, voor, na
        self._eerste = True

    def redo(self):
        if self._eerste:            # bij push: het model is al gewijzigd
            self._eerste = False
            self.venster.herbouw_later()
            return
        self.venster.zet_data(self.na)

    def undo(self):
        self.venster.zet_data(self.voor)


# ---------------------------------------------------------------------------
# Tekenvlak
# ---------------------------------------------------------------------------
class Tekenvlak(QGraphicsScene):
    """Scène die slepen omzet in een wijziging van de elementen."""

    def __init__(self, venster):
        super().__init__()
        self.venster = venster

    def mousePressEvent(self, e):
        self.venster.begin_wijziging()
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        self.venster.verwerk_slepen()
        self.venster.einde_wijziging("Verplaatsen")

    def mouseMoveEvent(self, e):
        super().mouseMoveEvent(e)
        self.venster.toon_positie(e.scenePos())


class Beeld(QGraphicsView):
    """Weergave van het blad: zoomen met Ctrl+muiswiel, pijltjes om te verschuiven."""

    def __init__(self, scene, venster):
        super().__init__(scene)
        self.venster = venster
        self.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing
                            | QPainter.SmoothPixmapTransform)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setBackgroundBrush(Qt.lightGray)
        self.setMouseTracking(True)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.venster.zoom(1.15 if e.angleDelta().y() > 0 else 1 / 1.15)
        else:
            super().wheelEvent(e)

    def keyPressEvent(self, e):
        stappen = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0),
                   Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}
        if e.key() in stappen and self.scene().selectedItems():
            f = 10 if e.modifiers() & Qt.ShiftModifier else 1
            dx, dy = stappen[e.key()]
            self.venster.verschuif_selectie(dx * f, dy * f)
            return
        super().keyPressEvent(e)


# ---------------------------------------------------------------------------
# Hoofdvenster
# ---------------------------------------------------------------------------
class EditorVenster(QMainWindow):
    def __init__(self, pad: str | None = None):
        super().__init__()
        self.setWindowTitle("WANGprint formulier-editor")
        ico = os.path.join(os.path.dirname(render.__file__), "wangprint.ico")
        if os.path.exists(ico):
            self.setWindowIcon(QIcon(ico))
        self.resize(1400, 900)

        self.pad = ""
        self.map_ = ""
        self.config: dict = {}
        self.data: dict = {"stijl": {}, "formulier": {}, "overlay": {}}
        self.taak = tekenen.EditorTaak({}, self.data, "")
        self.meter = tekenen.Meter(self.taak)
        self.weergave = ("formulier", "1")
        self.actief = ""                 # onderdeel waar nieuwe elementen in komen
        self.papier, self.richting = "A4", ""
        self.voorbeeld_pad = os.path.join(os.path.dirname(render.__file__), "test_bon.txt")
        self.klembord: list[dict] = []
        self._voor: dict | None = None    # momentopname bij begin_wijziging
        self._herbouw_gepland = False
        self._bijwerken = False           # panelen worden gevuld: geen signalen verwerken
        self._mtime = 0.0
        self.grepen: list = []
        self.elementitems: list[items.ElementItem] = []

        self.undo = QUndoStack(self)
        self.undo.cleanChanged.connect(self._titel)

        self.scene = Tekenvlak(self)
        self.scene.selectionChanged.connect(self.selectie_gewijzigd)
        self.beeld = Beeld(self.scene, self)
        self.setCentralWidget(self.beeld)
        self.positie = QLabel()
        self.statusBar().addPermanentWidget(self.positie)

        self._maak_acties()
        self._maak_links()
        self._maak_rechts()

        pad = pad or os.path.join(render.programma_map(), "formulieren.toml")
        if os.path.exists(pad):
            self.open(pad)
        QTimer.singleShot(0, self.passend)

    # ==================================================================
    # Opbouw van het venster
    # ==================================================================
    def _actie(self, tekst, functie, sneltoets=None, tip=None, checkbaar=False):
        a = QAction(tekst, self)
        if sneltoets:
            a.setShortcut(QKeySequence(sneltoets))
        if tip:
            a.setToolTip(tip)
            a.setStatusTip(tip)
        a.setCheckable(checkbaar)
        (a.toggled if checkbaar else a.triggered).connect(functie)
        return a

    def _maak_acties(self):
        tb = QToolBar("Werkbalk")
        tb.setObjectName("werkbalk")
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)
        self.tb = tb

        self.a_open = self._actie("Openen…", self.kies_bestand, QKeySequence.Open,
                                  "Ander formulieren.toml openen")
        self.a_opslaan = self._actie("Opslaan", self.opslaan, QKeySequence.Save,
                                     "Opslaan in formulieren.toml (oude versie gaat naar "
                                     "de map reservekopie)")
        self.a_undo = self.undo.createUndoAction(self, "Ongedaan")
        self.a_undo.setShortcut(QKeySequence.Undo)
        self.a_redo = self.undo.createRedoAction(self, "Opnieuw")
        self.a_redo.setShortcuts([QKeySequence("Ctrl+Y"), QKeySequence.Redo])
        for a in (self.a_open, self.a_opslaan):
            tb.addAction(a)
        tb.addSeparator()
        tb.addAction(self.a_undo)
        tb.addAction(self.a_redo)
        tb.addSeparator()

        tb.addWidget(QLabel(" Toevoegen aan "))
        self.cb_actief = QComboBox()
        self.cb_actief.setMinimumWidth(130)
        self.cb_actief.setToolTip("Onderdeel waarin nieuwe elementen komen")
        self.cb_actief.currentTextChanged.connect(self._actief_gekozen)
        tb.addWidget(self.cb_actief)
        for soort, tekst in (("tekst", "+ Tekst"), ("lijn", "+ Lijn"),
                             ("kader", "+ Kader"), ("afbeelding", "+ Afbeelding")):
            tb.addAction(self._actie(tekst, lambda _=False, s=soort: self.voeg_toe(s),
                                     tip=f"Nieuw element: {soort}"))
        tb.addSeparator()

        self.a_kopieer = self._actie("Kopiëren", self.kopieer, QKeySequence.Copy)
        self.a_plak = self._actie("Plakken", self.plak, QKeySequence.Paste,
                                  "Plakken in het actieve onderdeel")
        self.a_dupliceer = self._actie("Dupliceren", self.dupliceer, "Ctrl+D")
        self.a_verwijder = self._actie("Verwijderen", self.verwijder_selectie, QKeySequence.Delete)
        for a in (self.a_kopieer, self.a_plak, self.a_dupliceer, self.a_verwijder):
            tb.addAction(a)
            self.addAction(a)

        schikken = QToolButton()
        schikken.setText("Schikken")
        schikken.setPopupMode(QToolButton.InstantPopup)
        m = QMenu(schikken)
        m.addAction(self._actie("Naar voren", lambda: self.volgorde(+1), "Ctrl+]"))
        m.addAction(self._actie("Naar achteren", lambda: self.volgorde(-1), "Ctrl+["))
        m.addSeparator()
        for tekst, kant in (("Links uitlijnen", "links"), ("Rechts uitlijnen", "rechts"),
                            ("Boven uitlijnen", "boven"), ("Onder uitlijnen", "onder")):
            m.addAction(self._actie(tekst, lambda _=False, k=kant: self.lijn_uit(k)))
        schikken.setMenu(m)
        for a in m.actions():
            self.addAction(a)
        tb.addWidget(schikken)

        # Tweede rij: weergave
        self.addToolBarBreak()
        tb = QToolBar("Weergave")
        tb.setObjectName("weergave")
        tb.setToolButtonStyle(Qt.ToolButtonTextOnly)
        self.addToolBar(tb)

        tb.addAction(self._actie("−", lambda: self.zoom(1 / 1.25), QKeySequence.ZoomOut,
                                 "Uitzoomen (Ctrl+muiswiel)"))
        tb.addAction(self._actie("+", lambda: self.zoom(1.25), QKeySequence.ZoomIn, "Inzoomen"))
        tb.addAction(self._actie("Passend", self.passend, "Ctrl+0", "Hele blad tonen"))
        tb.addSeparator()

        self.cb_papier = QComboBox()
        self.cb_papier.addItems([p[0] for p in PAPIERKEUZES])
        self.cb_papier.setToolTip("Papier voor het voorbeeld (wangprint kiest dit met /A3, /LS, /LC)")
        self.cb_papier.currentIndexChanged.connect(self._papier_gekozen)
        tb.addWidget(self.cb_papier)

        self.a_raster = self._actie("Raster", lambda: self.herbouw_later(), tip="Raster per "
                                    "1/10 inch tonen", checkbaar=True)
        self.a_raster.setChecked(True)
        tb.addAction(self.a_raster)
        self.a_snap = self._actie("Vastklikken", lambda: None, tip="Bij slepen afronden op de "
                                  "stap ernaast (1/100 inch)", checkbaar=True)
        self.a_snap.setChecked(True)
        tb.addAction(self.a_snap)
        self.sp_stap = QSpinBox()
        self.sp_stap.setRange(1, 100)
        self.sp_stap.setValue(5)
        self.sp_stap.setSuffix("/100\"")
        self.sp_stap.setToolTip("Stap bij slepen, in 1/100 inch")
        tb.addWidget(self.sp_stap)
        tb.addSeparator()

        tb.addWidget(QLabel(" Afdruk "))
        self.sp_afdruk = QSpinBox()
        self.sp_afdruk.setRange(1, 9)
        self.sp_afdruk.setToolTip("Welke afdruk (/k=) tonen: van belang bij formulieren "
                                  "met een ander onderdeel per afdruk (verwittigingsbrief)")
        self.sp_afdruk.valueChanged.connect(lambda _: self.herbouw_later())
        tb.addWidget(self.sp_afdruk)
        self.a_kopie = self._actie("KOPIE", lambda: self.herbouw_later(),
                                   tip="KOPIE-stempel tonen en bewerken", checkbaar=True)
        tb.addAction(self.a_kopie)
        self.a_wang = self._actie("WANG-tekst", lambda: self.herbouw_later(),
                                  tip="Voorbeeldtekst uit een WANG-bestand tonen, zoals "
                                  "wangprint ze afdrukt", checkbaar=True)
        tb.addAction(self.a_wang)
        tb.addAction(self._actie("Tekstbestand…", self.kies_voorbeeld,
                                 tip="WANG-bestand kiezen voor de voorbeeldtekst"))
        tb.addSeparator()
        tb.addAction(self._actie("PDF-voorbeeld", self.pdf_voorbeeld, "Ctrl+P",
                                 "Het formulier afdrukken naar PDF met wangprint zelf"))

    def _maak_links(self):
        dock = QDockWidget("Formulieren en onderdelen", self)
        dock.setObjectName("links")
        dock.setFeatures(QDockWidget.DockWidgetMovable)
        w = QWidget()
        lay = QVBoxLayout(w)

        self.boom = QTreeWidget()
        self.boom.setHeaderHidden(True)
        self.boom.itemSelectionChanged.connect(self._boom_gekozen)
        lay.addWidget(self.boom, 2)

        knoppen = QHBoxLayout()
        for tekst, functie in (("Nieuw…", self.nieuw_menu), ("Kopiëren…", self.kopieer_knoop),
                               ("Hernoemen…", self.hernoem_knoop),
                               ("Verwijderen", self.verwijder_knoop)):
            k = QPushButton(tekst)
            k.clicked.connect(functie)
            knoppen.addWidget(k)
        lay.addLayout(knoppen)

        # Eigenschappen van het formulier
        self.gb_form = QGroupBox("Formulier")
        fl = QFormLayout(self.gb_form)
        self.le_naam = QLineEdit()
        self.le_naam.editingFinished.connect(
            lambda: self.wijzig_formulier("naam", self.le_naam.text().strip()))
        fl.addRow("Naam", self.le_naam)
        self.cb_briefhoofd = QComboBox()
        self.cb_briefhoofd.currentTextChanged.connect(
            lambda t: self.wijzig_formulier("briefhoofd", "" if t == "(geen)" else t))
        fl.addRow("Briefhoofd", self.cb_briefhoofd)
        self.cb_pagina1 = QCheckBox("Briefhoofd enkel op pagina 1")
        self.cb_pagina1.setToolTip("Volgende pagina's krijgen enkel de onderdelen "
                                   "(bv. de voetregel), zoals bij een brief")
        self.cb_pagina1.toggled.connect(
            lambda aan: self.wijzig_formulier("briefhoofd_pagina1", True if aan else None))
        fl.addRow("", self.cb_pagina1)
        self.lijst_overlays = QListWidget()
        self.lijst_overlays.setDragDropMode(QAbstractItemView.InternalMove)
        self.lijst_overlays.setToolTip("Aangevinkte onderdelen worden getekend, van boven "
                                       "naar onder. Sleep om de volgorde te wijzigen.")
        self.lijst_overlays.itemChanged.connect(self._overlays_gewijzigd)
        self.lijst_overlays.model().rowsMoved.connect(self._overlays_gewijzigd)
        self.lijst_overlays.setMaximumHeight(130)
        fl.addRow("Onderdelen", self.lijst_overlays)

        self.form_getallen = {}
        for sleutel, label, tip in (
                ("tekst_x", "Tekst X", "Verschuiving van de WANG-tekst naar rechts"),
                ("tekst_x_liggend", "Tekst X liggend", "Idem bij /LS en /LC (leeg = Tekst X)"),
                ("tekst_y", "Tekst Y", "Verschuiving van de WANG-tekst naar onder"),
                ("cr_vanaf", "CR vanaf Y", "Bij een CR met Y vanaf deze waarde ..."),
                ("cr_naar", "… springt Y naar", "... springt Y naar deze waarde (leeg = niet)"),
                ("pagina_einde", "Nieuwe pagina na Y", "Nieuwe pagina bij CR onder deze Y "
                 "(leeg = niet)")):
            le = QLineEdit()
            le.setPlaceholderText("leeg")
            le.setToolTip(tip)
            le.editingFinished.connect(lambda s=sleutel, le=le: self._form_getal(s, le))
            self.form_getallen[sleutel] = le
            fl.addRow(label, le)
        self.cb_paginanr = QCheckBox("Paginanummer rechtsboven")
        self.cb_paginanr.toggled.connect(
            lambda aan: self.wijzig_formulier("paginanummer", True if aan else None))
        fl.addRow("", self.cb_paginanr)
        lay.addWidget(self.gb_form, 3)

        stijl = QHBoxLayout()
        stijl.addWidget(QLabel("Huiskleur"))
        self.le_huiskleur = QLineEdit()
        self.le_huiskleur.setToolTip("Kleur van elementen zonder eigen kleur")
        self.le_huiskleur.editingFinished.connect(self._huiskleur_gewijzigd)
        stijl.addWidget(self.le_huiskleur)
        lay.addLayout(stijl)

        dock.setWidget(w)
        dock.setMinimumWidth(300)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)

    def _maak_rechts(self):
        dock = QDockWidget("Elementen", self)
        dock.setObjectName("rechts")
        dock.setFeatures(QDockWidget.DockWidgetMovable)
        w = QWidget()
        lay = QVBoxLayout(w)
        self.lijst_el = QListWidget()
        self.lijst_el.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.lijst_el.setToolTip("Elementen van het actieve onderdeel, in tekenvolgorde "
                                 "(onderaan = bovenop)")
        self.lijst_el.itemSelectionChanged.connect(self._lijst_gekozen)
        lay.addWidget(self.lijst_el, 1)
        rij = QHBoxLayout()
        for tekst, d in (("▲ naar achteren", -1), ("▼ naar voren", +1)):
            k = QPushButton(tekst)
            k.clicked.connect(lambda _=False, d=d: self.volgorde(d))
            rij.addWidget(k)
        lay.addLayout(rij)
        self.paneel = EigenschappenPaneel(self)
        lay.addWidget(self.paneel, 2)
        dock.setWidget(w)
        dock.setMinimumWidth(330)
        self.addDockWidget(Qt.RightDockWidgetArea, dock)

    # ==================================================================
    # Bestand
    # ==================================================================
    def open(self, pad: str):
        try:
            data = model.lees(pad)
        except (OSError, model.ModelFout) as e:
            QMessageBox.critical(self, "Openen", str(e))
            return
        self.pad = os.path.abspath(pad)
        self.map_ = os.path.dirname(self.pad)
        cfg_pad = os.path.join(self.map_, "config.toml")
        if not os.path.exists(cfg_pad):
            cfg_pad = os.path.join(render.programma_map(), "config.toml")
        try:
            self.config = render.laad_toml(os.path.basename(cfg_pad), os.path.dirname(cfg_pad))
        except Exception:
            self.config = {}
        self._mtime = os.path.getmtime(self.pad)
        self.undo.clear()
        codes = sorted(data["formulier"], key=model._sorteer_code)
        self.weergave = ("formulier", "1" if "1" in codes else (codes[0] if codes else ""))
        self.zet_data(data)
        self._titel()

    def kies_bestand(self):
        if not self.bewaar_vraag():
            return
        pad, _ = QFileDialog.getOpenFileName(self, "formulieren.toml openen", self.map_,
                                             "Formulieren (*.toml)")
        if pad:
            self.open(pad)

    def opslaan(self) -> bool:
        if not self.pad:
            return False
        if os.path.exists(self.pad) and os.path.getmtime(self.pad) != self._mtime:
            r = QMessageBox.question(self, "Opslaan", "formulieren.toml werd intussen door "
                                     "een ander programma gewijzigd.\nToch overschrijven? "
                                     "(De oude versie gaat naar de map reservekopie.)")
            if r != QMessageBox.Yes:
                return False
        try:
            kopie = model.schrijf(self.data, self.pad)
        except (OSError, model.ModelFout) as e:
            QMessageBox.critical(self, "Opslaan mislukt", str(e))
            return False
        self._mtime = os.path.getmtime(self.pad)
        self.undo.setClean()
        melding = "Opgeslagen in " + self.pad
        if kopie:
            melding += " (vorige versie: reservekopie\\" + os.path.basename(kopie) + ")"
        self.statusBar().showMessage(melding, 8000)
        return True

    def bewaar_vraag(self) -> bool:
        """Vraagt om op te slaan als er wijzigingen zijn. False = annuleren."""
        if self.undo.isClean():
            return True
        r = QMessageBox.question(self, "Wijzigingen", "De formulieren zijn gewijzigd. Opslaan?",
                                 QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel)
        if r == QMessageBox.Save:
            return self.opslaan()
        return r == QMessageBox.Discard

    def closeEvent(self, e):
        if self.bewaar_vraag():
            e.accept()
        else:
            e.ignore()

    def _titel(self, *_):
        ster = "" if self.undo.isClean() else " *"
        self.setWindowTitle(f"WANGprint formulier-editor - {self.pad}{ster}")

    def afbeelding_in_map(self, pad: str) -> str | None:
        """Relatief pad voor formulieren.toml. Een afbeelding buiten de map wordt
        (na bevestiging) naar afbeeldingen/ gekopieerd, zodat wangprint ze vindt."""
        pad = os.path.abspath(pad)
        try:
            rel = os.path.relpath(pad, self.map_)
        except ValueError:          # andere schijf
            rel = ".."
        if not rel.startswith(".."):
            return rel.replace("\\", "/")
        doel_map = os.path.join(self.map_, "afbeeldingen")
        doel = os.path.join(doel_map, os.path.basename(pad))
        r = QMessageBox.question(self, "Afbeelding", "De afbeelding staat niet bij de "
                                 f"formulieren.\nKopiëren naar {doel}?")
        if r != QMessageBox.Yes:
            return None
        if os.path.exists(doel) and not os.path.samefile(doel, pad):
            if QMessageBox.question(self, "Afbeelding", f"{doel} bestaat al. "
                                    "Overschrijven?") != QMessageBox.Yes:
                return None
        os.makedirs(doel_map, exist_ok=True)
        shutil.copy2(pad, doel)
        return "afbeeldingen/" + os.path.basename(pad)

    # ==================================================================
    # Model en wijzigingen
    # ==================================================================
    def zet_data(self, data: dict):
        """Vervangt het model (openen, ongedaan maken) en bouwt alles opnieuw op."""
        self.data = copy.deepcopy(data)
        self.taak = tekenen.EditorTaak(self.config, self.data, self.map_)
        self.meter = tekenen.Meter(self.taak)
        self._voor = None
        self.herbouw_later()

    def begin_wijziging(self):
        """Onthoudt het model vóór een wijziging (eenmalig tot einde_wijziging)."""
        if self._voor is None:
            self._voor = copy.deepcopy(self.data)

    def einde_wijziging(self, tekst: str):
        """Zet de wijziging sinds begin_wijziging op de lijst van Ongedaan maken."""
        voor, self._voor = self._voor, None
        if voor is not None and voor != self.data:
            self.undo.push(Momentopname(self, voor, copy.deepcopy(self.data), tekst))

    def wijzig(self, tekst: str, functie):
        """Voert functie() uit op het model als één stap die ongedaan kan worden."""
        self.begin_wijziging()
        functie()
        self.einde_wijziging(tekst)
        self.herbouw_later()

    def wijzig_element(self, item, sleutel, waarde=None):
        """Eigenschap van een element wijzigen (waarde None = sleutel weg).

        sleutel mag ook een dict {sleutel: waarde} zijn voor meerdere tegelijk.
        """
        if item is None or self._bijwerken:
            return
        wijzigingen = sleutel if isinstance(sleutel, dict) else {sleutel: waarde}

        def doe():
            for k, v in wijzigingen.items():
                if v is None:
                    item.el.pop(k, None)
                else:
                    item.el[k] = model.getal(v) if isinstance(v, float) else v
        self.wijzig("Eigenschap wijzigen", doe)

    def wijzig_formulier(self, sleutel, waarde):
        if self._bijwerken or self.weergave[0] != "formulier":
            return
        f = self.data["formulier"].get(self.weergave[1])
        if f is None or f.get(sleutel) == waarde:
            return

        def doe():
            if waarde is None:
                f.pop(sleutel, None)
            else:
                f[sleutel] = waarde
        self.wijzig("Formulier wijzigen", doe)

    def _form_getal(self, sleutel, le: QLineEdit):
        t = le.text().strip().replace(",", ".")
        if not t:
            self.wijzig_formulier(sleutel, None)
            return
        try:
            self.wijzig_formulier(sleutel, model.getal(float(t)))
        except ValueError:
            QMessageBox.warning(self, "Formulier", f"'{le.text()}' is geen getal.")

    def _overlays_gewijzigd(self, *_):
        if self._bijwerken:
            return
        namen = [self.lijst_overlays.item(i).text() for i in range(self.lijst_overlays.count())
                 if self.lijst_overlays.item(i).checkState() == Qt.Checked]
        self.wijzig_formulier("overlays", namen)

    def _huiskleur_gewijzigd(self):
        t = self.le_huiskleur.text().strip() or "limegreen"
        if self.data["stijl"].get("huiskleur") != t:
            self.wijzig("Huiskleur", lambda: self.data["stijl"].__setitem__("huiskleur", t))

    def huiskleur(self) -> str:
        return self.data.get("stijl", {}).get("huiskleur", "limegreen")

    # ==================================================================
    # Tekenvlak opbouwen
    # ==================================================================
    def herbouw_later(self):
        """Bouwt het tekenvlak op na de huidige gebeurtenis (veilig vanuit een item)."""
        if not self._herbouw_gepland:
            self._herbouw_gepland = True
            QTimer.singleShot(0, self.herbouw)

    def zichtbare_onderdelen(self) -> list[str]:
        soort, naam = self.weergave
        if soort == "formulier":
            return model.onderdelen_van(self.data, naam, self.a_kopie.isChecked(),
                                        self.sp_afdruk.value() - 1)
        return [naam] if naam in self.data["overlay"] else []

    def papier_maat(self) -> tuple[float, float]:
        b, h = render.PAPIER[self.papier]
        return (h, b) if self.richting else (b, h)

    def herbouw(self):
        self._herbouw_gepland = False
        geselecteerd = {i.sleutel for i in self.scene.selectedItems()
                        if isinstance(i, items.ElementItem)}
        self.scene.blockSignals(True)
        self.grepen = []
        self.scene.clear()
        self.elementitems = []

        b, h = self.papier_maat()
        blad = items.BladItem(b, h, tekenen.oorsprong(self.config))
        blad.raster = self.a_raster.isChecked()
        self.scene.addItem(blad)
        self.scene.setSceneRect(QRectF(-100, -100, b + 200, h + 200))

        z = 0
        for naam in self.zichtbare_onderdelen():
            for i, el in enumerate(self.data["overlay"][naam]):
                it = items.ElementItem(self, naam, i, el)
                it.setZValue(z)
                z += 1
                self.scene.addItem(it)
                self.elementitems.append(it)
                if it.sleutel in geselecteerd:
                    it.setSelected(True)

        # Voorbeeldtekst uit een WANG-bestand, bovenop
        if self.a_wang.isChecked() and self.weergave[0] == "formulier":
            try:
                paginas = tekenen.voorbeeld_paginas(self.data, self.config, self.weergave[1],
                                                    self.voorbeeld_pad, self.papier,
                                                    self.richting)
                if paginas:
                    self.scene.addItem(items.WangTekstItem(self, paginas[0], b, h))
            except Exception as e:
                self.statusBar().showMessage(f"Voorbeeldtekst: {e}", 8000)
        self.scene.blockSignals(False)
        self._vul_panelen()
        self.selectie_gewijzigd()

    def _vul_panelen(self):
        """Boom, formuliergegevens en keuze van het actieve onderdeel bijwerken."""
        self._bijwerken = True
        try:
            # Boom
            self.boom.clear()
            fr = QTreeWidgetItem(self.boom, ["Formulieren (/f=)"])
            fr.setFlags(Qt.ItemIsEnabled)
            for code in sorted(self.data["formulier"], key=model._sorteer_code):
                naam = self.data["formulier"][code].get("naam", "")
                k = QTreeWidgetItem(fr, [f"{code}  {naam}"])
                k.setData(0, Qt.UserRole, ("formulier", code))
                if self.weergave == ("formulier", code):
                    k.setSelected(True)
            od = QTreeWidgetItem(self.boom, ["Onderdelen"])
            od.setFlags(Qt.ItemIsEnabled)
            for naam in self.data["overlay"]:
                k = QTreeWidgetItem(od, [naam])
                k.setToolTip(0, model.gebruik_tekst(self.data, naam))
                k.setData(0, Qt.UserRole, ("onderdeel", naam))
                if self.weergave == ("onderdeel", naam):
                    k.setSelected(True)
            self.boom.expandAll()

            # Formuliergegevens
            soort, code = self.weergave
            f = self.data["formulier"].get(code) if soort == "formulier" else None
            self.gb_form.setEnabled(f is not None)
            self.gb_form.setTitle(f"Formulier {code} (/f={code})" if f is not None
                                  else "Formulier (kies een formulier)")
            f = f or {}
            self.le_naam.setText(f.get("naam", ""))
            onderdelen = [n for n in self.data["overlay"] if n != model.KOPIE]
            self.cb_briefhoofd.clear()
            self.cb_briefhoofd.addItems(["(geen)"] + onderdelen)
            self.cb_briefhoofd.setCurrentText(f.get("briefhoofd") or "(geen)")
            self.lijst_overlays.clear()
            gekozen = [o for o in f.get("overlays", []) if o in onderdelen]
            for n in gekozen + [o for o in onderdelen if o not in gekozen]:
                it = QListWidgetItem(n)
                it.setFlags(Qt.ItemIsEnabled | Qt.ItemIsUserCheckable | Qt.ItemIsDragEnabled
                            | Qt.ItemIsSelectable)
                it.setCheckState(Qt.Checked if n in gekozen else Qt.Unchecked)
                self.lijst_overlays.addItem(it)
            for s, le in self.form_getallen.items():
                le.setText("" if f.get(s) is None else str(f.get(s)))
            self.cb_paginanr.setChecked(bool(f.get("paginanummer")))
            self.cb_pagina1.setChecked(bool(f.get("briefhoofd_pagina1")))
            self.le_huiskleur.setText(self.huiskleur())

            # Actief onderdeel
            zichtbaar = self.zichtbare_onderdelen()
            if self.actief not in zichtbaar:
                overlays = f.get("overlays", [])
                self.actief = (overlays[-1] if overlays and overlays[-1] in zichtbaar
                               else zichtbaar[-1] if zichtbaar else "")
            self.cb_actief.clear()
            self.cb_actief.addItems(zichtbaar)
            self.cb_actief.setCurrentText(self.actief)
        finally:
            self._bijwerken = False
        self._vul_elementlijst()

    def _vul_elementlijst(self):
        self._bijwerken = True
        try:
            self.lijst_el.clear()
            for i, el in enumerate(self.data["overlay"].get(self.actief, [])):
                it = QListWidgetItem(beschrijf(el))
                it.setData(Qt.UserRole, (self.actief, i))
                self.lijst_el.addItem(it)
            sel = {i.sleutel for i in self.scene.selectedItems()
                   if isinstance(i, items.ElementItem)}
            for r in range(self.lijst_el.count()):
                it = self.lijst_el.item(r)
                it.setSelected(it.data(Qt.UserRole) in sel)
        finally:
            self._bijwerken = False

    # ==================================================================
    # Selectie
    # ==================================================================
    def geselecteerd(self) -> list[items.ElementItem]:
        # isValid: bij het afsluiten ruimt Qt de items op vóór de lijst.
        return [i for i in self.elementitems if isValid(i) and i.isSelected()]

    def selectie_gewijzigd(self):
        if self._bijwerken or not (isValid(self.scene) and isValid(self.paneel)):
            return                      # ook: venster wordt afgesloten
        sel = self.geselecteerd()
        # Actief onderdeel volgt het aangeklikte element.
        if sel and sel[0].onderdeel != self.actief:
            self.actief = sel[0].onderdeel
            self._bijwerken = True
            self.cb_actief.setCurrentText(self.actief)
            self._bijwerken = False
        self._vul_elementlijst()
        if not self.paneel.behoud(sel):
            self.paneel.toon(sel)
        # Grepen bij één element
        for g in self.grepen:
            if g.scene():
                self.scene.removeItem(g)
        self.grepen = []
        if len(sel) == 1:
            for g in items.grepen_voor(self, sel[0]):
                self.scene.addItem(g)
                self.grepen.append(g)

    def _lijst_gekozen(self):
        if self._bijwerken:
            return
        gekozen = {it.data(Qt.UserRole) for it in self.lijst_el.selectedItems()}
        self.scene.blockSignals(True)
        for it in self.elementitems:
            it.setSelected(it.sleutel in gekozen)
        self.scene.blockSignals(False)
        self.selectie_gewijzigd()

    def _boom_gekozen(self):
        if self._bijwerken:
            return
        sel = self.boom.selectedItems()
        if sel and sel[0].data(0, Qt.UserRole):
            self.weergave = tuple(sel[0].data(0, Qt.UserRole))
            self.scene.clearSelection()
            self.herbouw_later()

    def _actief_gekozen(self, naam):
        if not self._bijwerken and naam:
            self.actief = naam
            self.scene.clearSelection()
            self._vul_elementlijst()

    def eigenschappen_live(self):
        self.paneel.ververs()

    # ==================================================================
    # Slepen en verschuiven
    # ==================================================================
    def sleep_stap(self) -> float:
        return float(self.sp_stap.value()) if self.a_snap.isChecked() else 1.0

    def verwerk_slepen(self):
        """Na het loslaten: de verschuiving van de items in de elementen zetten."""
        veranderd = False
        for it in self.elementitems:
            p = it.pos()
            if p.x() or p.y():
                model.verschuif(it.el, p.x(), p.y())
                it.setPos(0, 0)
                veranderd = True
        if veranderd:
            self.herbouw_later()

    def verschuif_selectie(self, dx, dy):
        sel = self.geselecteerd()
        if sel:
            self.wijzig("Verplaatsen", lambda: [model.verschuif(i.el, dx, dy) for i in sel])

    def toon_positie(self, p: QPointF):
        ox, oy = tekenen.oorsprong(self.config)
        self.positie.setText(f"X {p.x() - ox:.0f}  Y {p.y() - oy:.0f}  (1/100 inch vanaf "
                             f"de oorsprong)   |   {p.x() * 0.254:.1f} × {p.y() * 0.254:.1f} mm "
                             "vanaf de rand van het blad")

    def zoom(self, factor: float):
        huidig = self.beeld.transform().m11()
        if 0.05 < huidig * factor < 20:
            self.beeld.scale(factor, factor)

    def passend(self):
        b, h = self.papier_maat()
        self.beeld.fitInView(QRectF(-20, -20, b + 40, h + 40), Qt.KeepAspectRatio)

    def _papier_gekozen(self, i):
        _, self.papier, self.richting = PAPIERKEUZES[i]
        self.herbouw_later()
        QTimer.singleShot(10, self.passend)

    # ==================================================================
    # Elementen toevoegen, kopiëren, verwijderen, schikken
    # ==================================================================
    def _midden(self) -> QPointF:
        """Midden van wat zichtbaar is, in elementcoördinaten."""
        c = self.beeld.mapToScene(self.beeld.viewport().rect().center())
        ox, oy = tekenen.oorsprong(self.config)
        return QPointF(round(c.x() - ox, -1), round(c.y() - oy, -1))

    def _controleer_actief(self) -> bool:
        if not self.actief or self.actief not in self.data["overlay"]:
            QMessageBox.information(self, "Toevoegen", "Kies eerst een onderdeel (bovenaan bij "
                                    "'Toevoegen aan'), of maak er een met 'Nieuw…'.")
            return False
        return True

    def voeg_toe(self, soort: str):
        if not self._controleer_actief():
            return
        m = self._midden()
        el = model.nieuw_element(soort, m.x(), m.y())
        if soort == "afbeelding":
            pad, _ = QFileDialog.getOpenFileName(
                self, "Afbeelding kiezen", os.path.join(self.map_, "afbeeldingen"),
                "Afbeeldingen (*.png *.jpg *.jpeg *.bmp *.gif)")
            if not pad:
                return
            rel = self.afbeelding_in_map(pad)
            if not rel:
                return
            el["bestand"] = rel
            from PySide6.QtGui import QImage
            img = QImage(os.path.join(self.map_, rel))
            if not img.isNull():
                b, h = render.ware_grootte(os.path.join(self.map_, rel), img)
                el["b"], el["h"] = model.getal(b), model.getal(h)
        self._voeg_elementen_toe([el], f"{soort} toevoegen")

    def _voeg_elementen_toe(self, elementen: list[dict], tekst: str):
        lijst = self.data["overlay"][self.actief]
        start = len(lijst)
        self.wijzig(tekst, lambda: lijst.extend(copy.deepcopy(elementen)))
        nieuw = {(self.actief, start + i) for i in range(len(elementen))}
        QTimer.singleShot(0, lambda: self._selecteer(nieuw))

    def _selecteer(self, sleutels: set):
        self.scene.blockSignals(True)
        for it in self.elementitems:
            it.setSelected(it.sleutel in sleutels)
        self.scene.blockSignals(False)
        self.selectie_gewijzigd()

    def kopieer(self):
        sel = self.geselecteerd()
        if sel:
            self.klembord = [copy.deepcopy(i.el) for i in sel]
            self.statusBar().showMessage(f"{len(sel)} element(en) gekopieerd", 4000)

    def plak(self):
        if self.klembord and self._controleer_actief():
            self._voeg_elementen_toe(self.klembord, "Plakken")

    def dupliceer(self):
        sel = self.geselecteerd()
        if not sel or not self._controleer_actief():
            return
        kopie = [copy.deepcopy(i.el) for i in sel]
        for el in kopie:
            model.verschuif(el, 20, 20)
        self._voeg_elementen_toe(kopie, "Dupliceren")

    def verwijder_selectie(self):
        sel = self.geselecteerd()
        if not sel:
            return

        def doe():
            per_onderdeel: dict[str, list[int]] = {}
            for it in sel:
                per_onderdeel.setdefault(it.onderdeel, []).append(it.index)
            for naam, idx in per_onderdeel.items():
                for i in sorted(idx, reverse=True):
                    del self.data["overlay"][naam][i]
        self.scene.clearSelection()
        self.wijzig("Verwijderen", doe)

    def volgorde(self, richting: int):
        """Geselecteerde elementen één plaats naar voren (+1) of naar achteren (-1)."""
        sel = self.geselecteerd()
        if not sel:
            return
        naam = sel[0].onderdeel
        lijst = self.data["overlay"][naam]
        idx = sorted((i.index for i in sel if i.onderdeel == naam), reverse=richting > 0)
        if any(not 0 <= i + richting < len(lijst) for i in idx):
            return

        def doe():
            for i in idx:
                lijst[i], lijst[i + richting] = lijst[i + richting], lijst[i]
        self.wijzig("Volgorde", doe)
        nieuw = {(naam, i + richting) for i in idx}
        QTimer.singleShot(0, lambda: self._selecteer(nieuw))

    def lijn_uit(self, kant: str):
        sel = self.geselecteerd()
        if len(sel) < 2:
            QMessageBox.information(self, "Uitlijnen", "Kies minstens twee elementen "
                                    "(Ctrl+klik of een kader slepen).")
            return
        rects = [i._omtrek.boundingRect() for i in sel]
        if kant == "links":
            doel = min(r.left() for r in rects)
            delta = [(doel - r.left(), 0) for r in rects]
        elif kant == "rechts":
            doel = max(r.right() for r in rects)
            delta = [(doel - r.right(), 0) for r in rects]
        elif kant == "boven":
            doel = min(r.top() for r in rects)
            delta = [(0, doel - r.top()) for r in rects]
        else:
            doel = max(r.bottom() for r in rects)
            delta = [(0, doel - r.bottom()) for r in rects]
        sleutels = {i.sleutel for i in sel}
        self.wijzig("Uitlijnen", lambda: [model.verschuif(i.el, dx, dy)
                                          for i, (dx, dy) in zip(sel, delta)])
        QTimer.singleShot(0, lambda: self._selecteer(sleutels))

    # ==================================================================
    # Formulieren en onderdelen beheren
    # ==================================================================
    def _gekozen_knoop(self):
        sel = self.boom.selectedItems()
        return tuple(sel[0].data(0, Qt.UserRole)) if sel and sel[0].data(0, Qt.UserRole) else None

    def nieuw_menu(self):
        m = QMenu(self)
        m.addAction("Nieuw formulier…", self.nieuw_formulier)
        m.addAction("Nieuw onderdeel…", self.nieuw_onderdeel)
        m.exec(self.cursor().pos())

    def _vraag_code(self, titel: str) -> str | None:
        vrij = [str(n) for n in range(model.MAX_FORMULIER + 1)
                if str(n) not in self.data["formulier"]]
        if not vrij:
            QMessageBox.information(self, titel, "Alle formulieren 0 tot 9 bestaan al.")
            return None
        code, ok = QInputDialog.getItem(self, titel, "Nummer (wangprint /f=):", vrij, 0, False)
        return code if ok else None

    def nieuw_formulier(self):
        code = self._vraag_code("Nieuw formulier")
        if code is None:
            return
        naam, ok = QInputDialog.getText(self, "Nieuw formulier", "Naam:")
        if not ok:
            return
        nieuw = {"naam": naam.strip() or f"Formulier {code}", "briefhoofd": "", "overlays": [],
                 "tekst_x": 0, "tekst_y": 0, "cr_vanaf": 1090, "cr_naar": 920}
        self.weergave = ("formulier", code)
        self.wijzig("Nieuw formulier", lambda: self.data["formulier"].__setitem__(code, nieuw))

    def _vraag_naam(self, titel: str, standaard: str = "") -> str | None:
        while True:
            naam, ok = QInputDialog.getText(self, titel, "Naam (letters, cijfers, _ of -):",
                                            text=standaard)
            if not ok:
                return None
            naam = naam.strip()
            if not model.geldige_naam(naam):
                QMessageBox.warning(self, titel, "Gebruik enkel letters, cijfers, _ en -.")
            elif naam in self.data["overlay"]:
                QMessageBox.warning(self, titel, f"Er bestaat al een onderdeel '{naam}'.")
            else:
                return naam

    def nieuw_onderdeel(self):
        naam = self._vraag_naam("Nieuw onderdeel")
        if not naam:
            return
        soort, code = self.weergave

        def doe():
            self.data["overlay"][naam] = []
            if soort == "formulier" and code in self.data["formulier"]:
                f = self.data["formulier"][code]
                f["overlays"] = f.get("overlays", []) + [naam]
        self.actief = naam
        self.wijzig("Nieuw onderdeel", doe)
        if soort == "formulier":
            self.statusBar().showMessage(f"Onderdeel {naam} toegevoegd aan formulier {code}", 6000)

    def kopieer_knoop(self):
        knoop = self._gekozen_knoop()
        if not knoop:
            return
        soort, naam = knoop
        if soort == "onderdeel":
            nieuw = self._vraag_naam("Onderdeel kopiëren", naam + "_kopie")
            if nieuw:
                self.weergave = ("onderdeel", nieuw)
                self.wijzig("Onderdeel kopiëren", lambda: self.data["overlay"].__setitem__(
                    nieuw, copy.deepcopy(self.data["overlay"][naam])))
            return
        code = self._vraag_code("Formulier kopiëren")
        if code is None:
            return
        r = QMessageBox.question(
            self, "Formulier kopiëren", "Ook de onderdelen kopiëren?\n\nJa: het nieuwe formulier "
            "krijgt eigen kopieën van briefhoofd en onderdelen, die je kunt wijzigen zonder het "
            f"oude formulier te raken (namen eindigen op _{code}).\nNee: beide formulieren "
            "gebruiken dezelfde onderdelen.",
            QMessageBox.Yes | QMessageBox.No | QMessageBox.Cancel)
        if r == QMessageBox.Cancel:
            return

        def doe():
            f = copy.deepcopy(self.data["formulier"][naam])
            f["naam"] = f.get("naam", "") + " (kopie)"
            if r == QMessageBox.Yes:
                def kopie(o):
                    n = f"{o}_{code}"
                    while n in self.data["overlay"]:
                        n += "_"
                    self.data["overlay"][n] = copy.deepcopy(self.data["overlay"].get(o, []))
                    return n
                if f.get("briefhoofd"):
                    f["briefhoofd"] = kopie(f["briefhoofd"])
                f["overlays"] = [kopie(o) for o in f.get("overlays", [])]
                if f.get("per_afdruk"):
                    f["per_afdruk"] = [kopie(o) for o in f["per_afdruk"]]
            self.data["formulier"][code] = f
        self.weergave = ("formulier", code)
        self.wijzig("Formulier kopiëren", doe)

    def hernoem_knoop(self):
        knoop = self._gekozen_knoop()
        if not knoop:
            return
        soort, naam = knoop
        if soort == "formulier":
            nieuw = self._vraag_code(f"Formulier {naam} een ander nummer geven")
            if nieuw is None:
                return
            self.weergave = ("formulier", nieuw)
            self.wijzig("Nummer wijzigen", lambda: self.data["formulier"].__setitem__(
                nieuw, self.data["formulier"].pop(naam)))
            return
        if naam == model.KOPIE:
            QMessageBox.information(self, "Hernoemen", "Het onderdeel 'kopie' is de KOPIE-stempel "
                                    "van wangprint en houdt die naam.")
            return
        nieuw = self._vraag_naam("Onderdeel hernoemen", naam)
        if nieuw:
            self.weergave = ("onderdeel", nieuw)
            if self.actief == naam:
                self.actief = nieuw
            self.wijzig("Hernoemen", lambda: model.hernoem_onderdeel(self.data, naam, nieuw))

    def verwijder_knoop(self):
        knoop = self._gekozen_knoop()
        if not knoop:
            return
        soort, naam = knoop
        if soort == "formulier":
            if QMessageBox.question(self, "Verwijderen", f"Formulier {naam} "
                                    f"({self.data['formulier'][naam].get('naam', '')}) "
                                    "verwijderen?\nDe onderdelen blijven bestaan.") != QMessageBox.Yes:
                return
            rest = [c for c in self.data["formulier"] if c != naam]
            self.weergave = ("formulier", rest[0]) if rest else ("onderdeel", "")
            self.wijzig("Formulier verwijderen", lambda: self.data["formulier"].pop(naam))
            return
        if naam == model.KOPIE:
            QMessageBox.information(self, "Verwijderen", "De KOPIE-stempel kan niet verwijderd "
                                    "worden (maak hem leeg als je geen stempel wilt).")
            return
        gebruik = model.gebruikt_door(self.data, naam)
        vraag = f"Onderdeel '{naam}' verwijderen?"
        if gebruik:
            vraag += f"\nHet wordt gebruikt door formulier {', '.join(gebruik)}; " \
                     "het verdwijnt ook daaruit."
        if QMessageBox.question(self, "Verwijderen", vraag) != QMessageBox.Yes:
            return

        def doe():
            del self.data["overlay"][naam]
            for f in self.data["formulier"].values():
                if f.get("briefhoofd") == naam:
                    f["briefhoofd"] = ""
                for sleutel in ("overlays", "per_afdruk"):
                    if naam in f.get(sleutel, []):
                        f[sleutel] = [o for o in f[sleutel] if o != naam]
        codes = sorted(self.data["formulier"], key=model._sorteer_code)
        self.weergave = ("formulier", codes[0]) if codes else ("onderdeel", "")
        self.wijzig("Onderdeel verwijderen", doe)

    # ==================================================================
    # Voorbeelden
    # ==================================================================
    def kies_voorbeeld(self):
        pad, _ = QFileDialog.getOpenFileName(self, "WANG-bestand voor de voorbeeldtekst",
                                             os.path.dirname(self.voorbeeld_pad),
                                             "Tekstbestanden (*.txt *.TXT);;Alle bestanden (*)")
        if pad:
            self.voorbeeld_pad = pad
            self.a_wang.setChecked(True)
            self.herbouw_later()

    def pdf_voorbeeld(self):
        """Laat wangprint zelf het formulier naar PDF schrijven en opent die PDF.

        Dat is de echte afdrukcode (render.py + uitvoer.py), met de formulieren
        zoals ze nu in de editor staan (ook als ze nog niet opgeslagen zijn).
        """
        soort, code = self.weergave
        if soort != "formulier":
            gebruik = model.gebruikt_door(self.data, code)
            if not gebruik:
                QMessageBox.information(self, "PDF-voorbeeld", "Kies een formulier links.")
                return
            code = gebruik[0]
        uit = os.path.join(tempfile.gettempdir(), f"wangprint_formulier_{code}.pdf")
        f = int(code) + (20 if self.a_kopie.isChecked() else 0)
        bestand = self.voorbeeld_pad if self.a_wang.isChecked() else "GEEN"
        per = self.data["formulier"].get(code, {}).get("per_afdruk") or []
        args = [bestand, f"/f={f}", f"/pdf={uit}", f"/k={max(1, len(per))}"]
        if self.papier == "A3":
            args.append("/A3")
        if self.richting:
            args.append("/" + self.richting)
        try:
            o = cli.parse(args)
            inhoud = None
            if bestand != "GEEN":
                with open(bestand, "rb") as fh:
                    inhoud = fh.read()
            taak = render.maak_taak(o, inhoud, self.config, self.data, f"Formulier {code}",
                                    self.map_)
            uitvoer.naar_pdf(taak, uit)
        except Exception as e:
            QMessageBox.critical(self, "PDF-voorbeeld", f"Mislukt: {e}")
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(uit))
        self.statusBar().showMessage("PDF geschreven: " + uit, 8000)


def beschrijf(el: dict) -> str:
    """Korte omschrijving van een element voor de lijst."""
    s = el.get("soort", "?")
    if s == "tekst":
        t = str(el.get("tekst", "")).strip().split("\n")[0]
        return f"Tekst   {t[:40]}"
    if s == "lijn":
        return f"Lijn    ({el.get('x1')},{el.get('y1')}) → ({el.get('x2')},{el.get('y2')})"
    if s == "kader":
        return f"Kader   {el.get('b')} × {el.get('h')} op ({el.get('x')},{el.get('y')})"
    if s == "afbeelding":
        return f"Afbeelding  {os.path.basename(el.get('bestand', ''))}"
    return s


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("WANGprint formulier-editor")
    render.installeer_font_vervanging()
    v = EditorVenster(argv[0] if argv else None)
    v.show()
    return app.exec()
