"""
gebruikers_gui.py - gebruikers van de webterminal beheren in een venster (PC multi user, Pi-bureaublad).

    GEBRUIKERS.bat (Windows)   of   python WEB/gebruikers_gui.py

Werkt op <data_map>/gebruikers.json van DEZE installatie (zie PYTHON/wang/config.py): op een PC in de
multi-user-opstelling is dat de gedeelde datamap. Dezelfde regels als de pagina GEBRUIKERS in de browser
en `gebruikers.py menu` in de terminal (gebruikers.toevoegen / wijzigen / verwijderen).
Een aangemelde browser van een nonactieve of verwijderde gebruiker wordt bij de volgende klik afgemeld.
"""
import os
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HIER)

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QIcon  # noqa: E402
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QDialogButtonBox,  # noqa: E402
                               QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QSpinBox, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)

import gebruikers  # noqa: E402
from gebruikers import config  # noqa: E402

STIJL = """
QWidget { background: #000; color: #cdcdcd; font-family: 'Courier New'; font-size: 11pt; }
QTableWidget { gridline-color: #333; selection-background-color: #0000a0; selection-color: #fafafa; }
QHeaderView::section { background: #0000a0; color: #fafafa; border: 0; padding: 4px; }
QPushButton { background: #1a1a1a; border: 1px solid #555; padding: 5px 12px; }
QPushButton:hover, QPushButton:focus { border-color: #60b040; color: #fafafa; }
QPushButton#hoofd { background: #60b040; color: #000; font-weight: bold; }
QLineEdit, QSpinBox, QComboBox { background: #000; color: #fafafa; border: 1px solid #555; padding: 3px; }
QLabel#titel { color: #fafafa; font-size: 14pt; font-weight: bold; }
QLabel#uitleg { color: #9a9a9a; }
"""
KOLOMMEN = ["NAAM", "STATION", "TERM.", "PRINTER", "BEHEERDER", "TOESTAND"]


class Formulier(QDialog):
    """Toevoegen (g=None) of wijzigen van een gebruiker."""

    def __init__(self, ouder, g, keuzes):
        super().__init__(ouder)
        self.g = g
        self.setWindowTitle(f"GEBRUIKER {g['naam']} WIJZIGEN" if g else "GEBRUIKER TOEVOEGEN")
        f = QFormLayout(self)
        self.naam = QLineEdit(g["naam"] if g else "")
        self.naam.setMaxLength(30)
        self.naam.setEnabled(not g)
        f.addRow("Naam", self.naam)
        self.w1, self.w2 = QLineEdit(), QLineEdit()
        for w in (self.w1, self.w2):
            w.setEchoMode(QLineEdit.Password)
        if g:
            self.w1.setPlaceholderText("leeg = ongewijzigd")
        f.addRow(f"Wachtwoord (min. {gebruikers.MIN_WACHTWOORD})", self.w1)
        f.addRow("Nog eens", self.w2)
        self.terminal = QSpinBox()
        self.terminal.setRange(0, 99)
        self.terminal.setValue(g["terminal"] if g and g["terminal"] is not None else 1)
        f.addRow("Terminal", self.terminal)
        self.printer = QComboBox()
        self.printer.addItem("(volgens terminal)", None)
        for p in keuzes["printers"]:
            self.printer.addItem(f"{p['nr']} {p['omschrijving']}", p["nr"])
        nr = g["printer"] if g else config.STATION_STANDAARD["printer"]   # nieuw: 6 = WINDOWS (Preview)
        if nr is not None:
            i = self.printer.findData(nr)
            if i < 0:
                self.printer.addItem(str(nr), nr)
                i = self.printer.count() - 1
            self.printer.setCurrentIndex(i)
        f.addRow("Printer", self.printer)
        self.mail = QLineEdit(g.get("mail", "") if g else "")
        self.mail.setPlaceholderText("Office 365-adres (leeg = geen)")
        f.addRow("Office 365", self.mail)
        self.beheerder = QCheckBox("mag BACKUP en GEBRUIKERS openen")
        self.beheerder.setChecked(bool(g and g["beheerder"]))
        f.addRow("Beheerder", self.beheerder)
        self.actief = QCheckBox("kan aanmelden")
        self.actief.setChecked(not g or g["actief"])
        self.actief.setEnabled(bool(g))
        f.addRow("Actief", self.actief)
        k = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel)
        k.button(QDialogButtonBox.Save).setText("BEWAREN")
        k.button(QDialogButtonBox.Cancel).setText("ANNULEREN")
        k.accepted.connect(self.bewaar)
        k.rejected.connect(self.reject)
        f.addRow(k)

    def bewaar(self):
        w = self.w1.text()
        if w != self.w2.text():
            QMessageBox.warning(self, "NIET BEWAARD", "De twee wachtwoorden zijn niet gelijk.")
            return
        try:
            if self.g:
                gebruikers.wijzigen(self.g["naam"], w or None, self.terminal.value(), self.printer.currentData(),
                                    self.actief.isChecked(), self.beheerder.isChecked(), mail=self.mail.text())
                # "(volgens terminal)" gekozen terwijl er een eigen printer was: die weghalen
                if self.printer.currentData() is None and self.g["printer"] is not None:
                    gebruikers.printer_wissen(self.g["naam"])
            else:
                gebruikers.toevoegen(self.naam.text(), w, self.terminal.value(), self.printer.currentData(),
                                     beheerder=self.beheerder.isChecked(), mail=self.mail.text())
                if self.printer.currentData() is None:
                    gebruikers.printer_wissen(self.naam.text())
        except gebruikers.Fout as e:
            QMessageBox.warning(self, "NIET BEWAARD", str(e))
            return
        self.accept()


class Venster(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("BASIC2C - GEBRUIKERS")
        v = QVBoxLayout(self)
        t = QLabel("GEBRUIKERS VAN DE WEBTERMINAL")
        t.setObjectName("titel")
        v.addWidget(t)
        u = QLabel(f"Bestand: {gebruikers.BESTAND}\nNonactief = kan niet meer aanmelden, maar blijft bewaard. "
                   "Een gewijzigde terminal of printer geldt vanaf de volgende terminal.")
        u.setObjectName("uitleg")
        u.setWordWrap(True)
        v.addWidget(u)
        self.tabel = QTableWidget(0, len(KOLOMMEN))
        self.tabel.setHorizontalHeaderLabels(KOLOMMEN)
        self.tabel.verticalHeader().hide()
        self.tabel.setSelectionBehavior(QTableWidget.SelectRows)
        self.tabel.setSelectionMode(QTableWidget.SingleSelection)
        self.tabel.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tabel.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tabel.horizontalHeader().setStretchLastSection(True)
        self.tabel.doubleClicked.connect(self.wijzig)
        v.addWidget(self.tabel)
        k = QHBoxLayout()
        for tekst, f in (("TOEVOEGEN", self.voeg_toe), ("WIJZIGEN", self.wijzig),
                         ("ACTIEF / NONACTIEF", self.wissel), ("VERWIJDEREN", self.verwijder),
                         ("VERNIEUWEN", self.laad), ("SLUITEN", self.close)):
            b = QPushButton(tekst)
            if tekst == "TOEVOEGEN":
                b.setObjectName("hoofd")
            b.clicked.connect(f)
            k.addWidget(b)
        v.addLayout(k)
        self.resize(900, 480)
        self.laad()

    def laad(self):
        self.keuzes = gebruikers.keuzes()
        prn = {p["nr"]: p["omschrijving"] for p in self.keuzes["printers"]}
        self.lijst = gebruikers.overzicht()
        self.tabel.setRowCount(len(self.lijst))
        for r, g in enumerate(self.lijst):
            menu = self.keuzes["terminals"].get(str(g["terminal"]), "")
            waarden = [g["naam"], g["station"],
                       "-" if g["terminal"] is None else f"{g['terminal']} {menu}".strip(),
                       "-" if g["printer"] is None else f"{g['printer']} {prn.get(g['printer'], '')}".strip(),
                       "JA" if g["beheerder"] else "", "ACTIEF" if g["actief"] else "NONACTIEF"]
            for c, w in enumerate(waarden):
                it = QTableWidgetItem(w)
                if not g["actief"]:
                    it.setForeground(QColor("#777"))
                elif c == 5:
                    it.setForeground(QColor("#60b040"))
                self.tabel.setItem(r, c, it)

    def gekozen(self):
        r = self.tabel.currentRow()
        if r < 0 or r >= len(self.lijst):
            QMessageBox.information(self, "GEBRUIKERS", "Kies eerst een gebruiker in de lijst.")
            return None
        return self.lijst[r]

    def voeg_toe(self):
        if Formulier(self, None, self.keuzes).exec():
            self.laad()

    def wijzig(self):
        g = self.gekozen()
        if g and Formulier(self, g, self.keuzes).exec():
            self.laad()

    def wissel(self):
        g = self.gekozen()
        if not g:
            return
        try:
            gebruikers.wijzigen(g["naam"], actief=not g["actief"])
        except gebruikers.Fout as e:
            QMessageBox.warning(self, "NIET BEWAARD", str(e))
        self.laad()

    def verwijder(self):
        g = self.gekozen()
        if not g:
            return
        if QMessageBox.question(self, "VERWIJDEREN", f"{g['naam']} echt verwijderen?\n"
                                "(Nonactief zetten bewaart de gebruiker.)") != QMessageBox.Yes:
            return
        try:
            gebruikers.verwijderen(g["naam"])
        except gebruikers.Fout as e:
            QMessageBox.warning(self, "NIET BEWAARD", str(e))
        self.laad()


def main():
    app = QApplication(sys.argv)
    app.setStyleSheet(STIJL)
    ico = os.path.join(os.path.dirname(HIER), "PYTHON", "wang.ico")
    if os.path.exists(ico):
        app.setWindowIcon(QIcon(ico))
    w = Venster()
    w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
