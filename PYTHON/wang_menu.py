"""
wang_menu.py - start het menu "TOONZAAL ALAIN" (vervanger van MENU.TZA) in een Wang-scherm.

    python wang_menu.py            (of dubbelklik op START_MENU.bat)

Leest alleen: een kopie van platter D91 (BACKUP\\STOCK_D91_*.BS2) en de CL-export (EXPORT\\uit).
Schrijvende taken (3, 4, 9) werken op PYTHON\\werkkopie, nooit op de Wang-platters.
"""
import os
import sys
import threading

from PySide6.QtCore import QMetaObject, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication, QMainWindow

from wang.menu import hoofd
from wang.scherm import Afgebroken, Terminal, WangScherm


class Venster(QMainWindow):
    def __init__(self, t):
        super().__init__()
        self.t = t
        from wang import config
        st = config.station()
        self.setWindowTitle(f"{config.startmenu()} - {config.STATION} - TERMINAL {st['terminal']} (Python)")
        self.scherm = WangScherm(t)
        self.setCentralWidget(self.scherm)
        self.resize(1100, 720)
        self.setStyleSheet("background:black;")

    def closeEvent(self, e):
        self.t.stop()
        super().closeEvent(e)


def main():
    if sys.platform == "win32":
        # eigen taakbalkknop (anders toont Windows het Python-icoon)
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Dhollander.BASIC2C.Menu")
    app = QApplication(sys.argv)
    # icoon = dat van de WANG-snelkoppeling (C:\Mapdrive\Wanglogo.ico), mee in PYTHON\wang.ico
    app.setWindowIcon(QIcon(os.path.join(os.path.dirname(os.path.abspath(__file__)), "wang.ico")))
    t = Terminal()
    v = Venster(t)
    v.show()
    v.scherm.setFocus()

    def loop():
        try:
            hoofd(t)
        except Afgebroken:
            return
        # 0 = EINDE: venster sluiten
        QMetaObject.invokeMethod(app, "quit", Qt.QueuedConnection)

    threading.Thread(target=loop, daemon=True).start()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
