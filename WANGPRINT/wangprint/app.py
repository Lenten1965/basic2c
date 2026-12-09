"""Verloop van WANGprint: argumenten lezen, bestand laden, tekenen, afdrukken.

Fouten worden altijd gelogd (wangprint.log) en, als config.toml dat toelaat,
ook in een venster getoond. Het programma eindigt met een exitcode:
0 = goed, 1 = printer niet gevonden (info), 2 = bestand niet gevonden,
3 = fout bij afdrukken, 9 = onverwachte fout.
"""
from __future__ import annotations

import logging
import logging.handlers
import os
import sys
import tempfile

from PySide6.QtWidgets import QApplication, QMessageBox

from . import cli, render, uitvoer

VERSIE = "3.0.0"
log = logging.getLogger("wangprint")


def mijn_documenten() -> str:
    """Map Mijn documenten: standaardmap voor bestandsnamen zonder pad (v2)."""
    if sys.platform == "win32":
        try:
            import ctypes.wintypes
            buf = ctypes.create_unicode_buffer(ctypes.wintypes.MAX_PATH)
            ctypes.windll.shell32.SHGetFolderPathW(None, 5, None, 0, buf)  # CSIDL_PERSONAL
            if buf.value:
                return buf.value
        except Exception:
            pass
    return os.path.join(os.path.expanduser("~"), "Documents")


def stel_log_in(config: dict):
    """Logbestand naast het programma (of in TEMP), max. 3 x 1 MB."""
    if log.handlers:
        return
    pad = config.get("algemeen", {}).get("logbestand") or ""
    kandidaten = [pad] if pad else []
    kandidaten += [os.path.join(render.programma_map(), "wangprint.log"),
                   os.path.join(tempfile.gettempdir(), "wangprint.log")]
    for k in kandidaten:
        try:
            h = logging.handlers.RotatingFileHandler(k, maxBytes=1_000_000, backupCount=3,
                                                     encoding="utf-8")
            break
        except OSError:
            continue
    else:
        h = logging.StreamHandler()
    h.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(h)
    log.setLevel(logging.INFO)


class App:
    """Eén aanroep van wangprint.exe."""

    def __init__(self, argv: list[str]):
        self.argv = argv
        self.qapp = QApplication.instance() or QApplication([sys.argv[0]])
        render.installeer_font_vervanging()
        icoon = os.path.join(render.programma_map(), "wangprint.ico")
        if os.path.isfile(icoon):
            from PySide6.QtGui import QIcon
            self.qapp.setWindowIcon(QIcon(icoon))
        self.config = render.laad_toml("config.toml")
        self.formulieren = render.laad_toml("formulieren.toml")
        stel_log_in(self.config)
        alg = self.config.get("algemeen", {})
        self.meldingen = alg.get("meldingen", True)
        self.standaard_map = alg.get("standaard_map") or mijn_documenten()

    def melding(self, tekst: str, fout: bool = True):
        """Logt een melding en toont ze in een venster (tenzij meldingen = false)."""
        (log.error if fout else log.info)(tekst.replace("\n", " "))
        if self.meldingen:
            (QMessageBox.critical if fout else QMessageBox.information)(None, "WANGprint", tekst)

    def lees_bestand(self, o: cli.Opdracht) -> tuple[bytes | None, str]:
        """Geeft (inhoud, titel). Inhoud None = geen tekst (GEEN)."""
        if o.bestand == "GEEN":
            return None, "GEEN"
        if o.bestand_arg is None:
            with open(os.path.join(render.programma_map(), "test_bon.txt"), "rb") as f:
                return f.read(), "WANGprint"
        pad = cli.zoek_bestand(o.bestand_arg, self.standaard_map)
        if pad is None:
            raise FileNotFoundError(o.bestand_arg)
        o.bestand = pad
        with open(pad, "rb") as f:
            return f.read(), pad

    def info(self, o: cli.Opdracht) -> int:
        """Info-opdrachten printers, lades<n> en papier<n>: lijst tonen en stoppen."""
        soort, n = o.info
        lijst = uitvoer.printerlijst()
        if soort == "printers":
            tekst = "\n".join(f"{i}  {p}" for i, p in enumerate(lijst))
            vast = self.config.get("printers", {})
            if vast:
                tekst += "\n\nVast in config.toml:\n" + "\n".join(f"{k}  {v}" for k, v in vast.items())
            QMessageBox.information(None, "Geïnstalleerde printers", tekst)
            return 0
        try:
            naam = uitvoer.kies_printer(n, None, self.config)
        except uitvoer.PrinterFout as e:
            self.melding(str(e))
            return 1
        if soort == "lades":
            regels = [f"{i} {nm}" for i, (_, nm) in enumerate(uitvoer.lades(naam))]
        else:
            regels = [f"{i} {nm}" for i, nm in enumerate(uitvoer.papierformaten(naam))]
        QMessageBox.information(None, naam, naam + "\n\n" + "\n".join(regels))
        return 0

    def run(self) -> int:
        """Volledig verloop; geeft de exitcode terug."""
        alg = self.config.get("algemeen", {})
        o = cli.parse(self.argv, alg.get("standaard_formulier", 2))
        log.info("WANGprint %s: %s", VERSIE, " ".join(self.argv))
        for w in o.waarschuwingen:
            log.warning(w)
        if o.info:
            return self.info(o)
        try:
            data, titel = self.lees_bestand(o)
        except FileNotFoundError:
            self.melding(f"Bestand {o.bestand_arg} niet gevonden.")
            return 2
        except OSError as e:
            self.melding(f"Fout bij lezen bestand... {o.bestand_arg}\n{e}")
            return 2

        if o.toon_venster:
            from .venster import Venster
            v = Venster(self, o)
            v.show()
            return self.qapp.exec()

        taak = render.maak_taak(o, data, self.config, self.formulieren, titel)
        try:
            if o.pdf:
                uitvoer.naar_pdf(taak, o.pdf)
            elif o.preview:
                uitvoer.preview(taak)
            else:
                uitvoer.afdrukken(taak)
        except uitvoer.PrinterFout as e:
            self.melding(f"{e}\nBestand {titel} is bewaard.")
            return 3
        except Exception as e:
            log.exception("Fout bij afdrukken")
            self.melding(f"Er was een probleempje met het printen.\nBestand {titel} is bewaard.\n{e}")
            return 3
        return 0


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    try:
        return App(argv).run()
    except Exception as e:  # laatste vangnet: nooit een debuggervenster zoals v2
        logging.getLogger("wangprint").exception("Onverwachte fout")
        try:
            QMessageBox.critical(None, "WANGprint", f"Onverwachte fout:\n{e}")
        except Exception:
            print(f"WANGprint: onverwachte fout: {e}", file=sys.stderr)
        return 9
