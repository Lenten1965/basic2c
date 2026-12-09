"""Printers kiezen en een taak naar printer, preview of PDF sturen.

Printernummers (/p=, /q=) zijn zoals in v2 de positie in de lijst van
geïnstalleerde printers (vanaf 0). Met pywin32 is die lijst in exact dezelfde
volgorde als in v2 (.NET InstalledPrinters); zonder pywin32 gebruikt Qt zijn
eigen lijst. Vaste nummers in config.toml [printers] gaan altijd voor.

Lades zijn eveneens de positie in de ladelijst van de printer (v2:
PaperSources). Qt kan alleen de standaardlades van Windows kiezen (DMBIN_*);
een lade die enkel de driver kent, wordt gelogd en overgeslagen.
"""
from __future__ import annotations

import logging

from PySide6.QtCore import QMarginsF
from PySide6.QtGui import QPageLayout, QPageSize, QPainter, QPdfWriter
from PySide6.QtPrintSupport import QPrinter, QPrinterInfo, QPrintPreviewWidget
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QMessageBox, QVBoxLayout

from . import render

log = logging.getLogger("wangprint")

try:  # pywin32: printervolgorde zoals .NET en ladekeuze. Niet verplicht.
    import win32print  # type: ignore
except Exception:  # pragma: no cover - enkel op Windows
    win32print = None


class PrinterFout(Exception):
    """Printer niet gevonden of niet bruikbaar; de melding is voor de gebruiker."""


# ---------------------------------------------------------------------------
# Printerlijst
# ---------------------------------------------------------------------------
def printerlijst() -> list[str]:
    """Geïnstalleerde printers in dezelfde volgorde als v2 (.NET InstalledPrinters)."""
    if win32print is not None:
        try:
            flags = win32print.PRINTER_ENUM_LOCAL | win32print.PRINTER_ENUM_CONNECTIONS
            return [p["pPrinterName"] for p in win32print.EnumPrinters(flags, None, 4)]
        except Exception as e:
            log.warning("EnumPrinters mislukt: %s", e)
    return list(QPrinterInfo.availablePrinterNames())


def standaardprinter() -> str:
    """Naam van de Windows-standaardprinter ("" als er geen is)."""
    return QPrinterInfo.defaultPrinterName()


def zoek_op_naam(deel: str, lijst: list[str]) -> str | None:
    """Eerste printer waarvan de naam met deel begint (zoals /pn= in v2), anders
    de eerste die deel bevat. Hoofdletters maken niet uit."""
    d = deel.strip().strip('"').lower()
    for n in lijst:
        if n.lower().startswith(d):
            return n
    for n in lijst:
        if d in n.lower():
            return n
    return None


def kies_printer(nummer: int | None, naam: str | None, config: dict) -> str:
    """Bepaalt de printernaam uit /pn= (naam), /p= (nummer) of de standaardprinter.

    Volgorde: naam > vast nummer uit config.toml > positie in de printerlijst.
    """
    lijst = printerlijst()
    if naam:
        gevonden = zoek_op_naam(naam, lijst)
        if not gevonden:
            raise PrinterFout(f"Printer '{naam}' niet gevonden.")
        return gevonden
    if nummer is not None:
        vast = config.get("printers", {}).get(str(nummer))
        if vast:
            gevonden = zoek_op_naam(vast, lijst)
            if not gevonden:
                raise PrinterFout(f"Printer {nummer} = '{vast}' (config.toml) niet gevonden.")
            return gevonden
        if 0 <= nummer < len(lijst):
            return lijst[nummer]
        raise PrinterFout(f"Printer {nummer} bestaat niet (er zijn {len(lijst)} printers).")
    std = standaardprinter()
    if not std:
        raise PrinterFout("Geen standaardprinter ingesteld.")
    return std


# ---------------------------------------------------------------------------
# Lades en papier (info-opdrachten)
# ---------------------------------------------------------------------------
DC_BINS, DC_BINNAMES = 6, 12          # Windows DeviceCapabilities
# Windows-lade-id (DMBIN_*) -> Qt-papierbron
DMBIN_NAAR_QT = {
    1: QPrinter.PaperSource.OnlyOne, 2: QPrinter.PaperSource.Lower, 3: QPrinter.PaperSource.Middle,
    4: QPrinter.PaperSource.Manual, 5: QPrinter.PaperSource.Envelope,
    6: QPrinter.PaperSource.EnvelopeManual, 7: QPrinter.PaperSource.Auto,
    8: QPrinter.PaperSource.Tractor, 9: QPrinter.PaperSource.SmallFormat,
    10: QPrinter.PaperSource.LargeFormat, 11: QPrinter.PaperSource.LargeCapacity,
    14: QPrinter.PaperSource.Cassette, 15: QPrinter.PaperSource.FormSource,
}


def _poort(naam: str) -> str:
    """Poort van een printer (nodig voor DeviceCapabilities)."""
    h = win32print.OpenPrinter(naam)
    try:
        return win32print.GetPrinter(h, 2)["pPortName"]
    finally:
        win32print.ClosePrinter(h)


def lades(naam: str) -> list[tuple[int, str]]:
    """(DMBIN-id, naam) per lade, in de volgorde van v2 (PaperSources)."""
    if win32print is not None:
        try:
            poort = _poort(naam)
            ids = win32print.DeviceCapabilities(naam, poort, DC_BINS)
            namen = win32print.DeviceCapabilities(naam, poort, DC_BINNAMES)
            return list(zip(ids, namen))
        except Exception as e:
            log.warning("Lades opvragen mislukt: %s", e)
    pr = QPrinter()
    pr.setPrinterName(naam)
    return [(int(s.value) if hasattr(s, "value") else int(s), str(s).split(".")[-1])
            for s in pr.supportedPaperSources()]


def papierformaten(naam: str) -> list[str]:
    """Namen van de papierformaten die de printer kent (info-opdracht papier<n>)."""
    info = QPrinterInfo.printerInfo(naam)
    return [ps.name() for ps in info.supportedPageSizes()]


def stel_lade_in(printer: QPrinter, naam: str, index: int):
    """Kiest lade nummer index (positie in de ladelijst, zoals v2)."""
    try:
        lijst = lades(naam)
        dmbin = lijst[index][0]
    except Exception:
        log.warning("Lade %s van printer %s bestaat niet; standaardlade gebruikt", index, naam)
        return
    bron = DMBIN_NAAR_QT.get(dmbin)
    if bron is None:
        log.warning("Lade %s (%s) van %s is een eigen lade van de driver; Qt kan die niet "
                    "rechtstreeks kiezen. Standaardlade gebruikt.", index, lijst[index][1], naam)
        return
    printer.setPaperSource(bron)


# ---------------------------------------------------------------------------
# Paginaopmaak
# ---------------------------------------------------------------------------
def pagina_opmaak(taak: render.Taak, papier: str | None = None) -> QPageLayout:
    """A4 of A3, staand of liggend, zonder marges (we tekenen vanaf de papierrand)."""
    maat = QPageSize(QPageSize.A3 if (papier or taak.papier) == "A3" else QPageSize.A4)
    richting = QPageLayout.Landscape if taak.liggend else QPageLayout.Portrait
    return QPageLayout(maat, richting, QMarginsF(0, 0, 0, 0))


def kan_a3(naam: str | None) -> bool:
    """Kent de printer A3? Bij twijfel ja (dan wordt niet verkleind)."""
    if not naam:
        return True
    info = QPrinterInfo.printerInfo(naam)
    maten = info.supportedPageSizes()
    if not maten:                 # onbekend: niet verkleinen
        return True
    return any(ps.id() == QPageSize.A3 or "A3" in ps.name().upper() for ps in maten)


def maak_printer(taak: render.Taak, naam: str | None, lade: int | None) -> QPrinter:
    """Printer klaarzetten. Kan de printer geen A3, dan wordt A3 verkleind naar A4
    (zie verkleining)."""
    pr = QPrinter(QPrinter.HighResolution)
    if naam:
        pr.setPrinterName(naam)
        if not pr.isValid():
            raise PrinterFout(f"Printer '{naam}' ongeldig.")
    pr.setDocName(taak.titel)
    pr.setFullPage(True)
    papier = taak.papier
    if taak.papier == "A3" and not kan_a3(naam):
        papier = "A4"
        log.info("Printer %s kan geen A3: verkleind afgedrukt op A4", naam)
    pr.setPageLayout(pagina_opmaak(taak, papier))
    if lade is not None and naam:
        stel_lade_in(pr, naam, lade)
    return pr


def verkleining(taak: render.Taak, device) -> float:
    """A3 gevraagd maar het blad is A4 (printer kan geen A3): alles verkleinen."""
    if taak.papier != "A3":
        return 1.0
    blad = device.pageLayout().pageSize().size(QPageSize.Millimeter)
    langste = max(blad.width(), blad.height())
    return min(1.0, langste / 420.0)


def _teken(taak: render.Taak, device, kopie_nrs: list[int]):
    """Tekent de gevraagde afdrukken op een printer of PDF-schrijver."""
    painter = QPainter()
    if not painter.begin(device):
        raise PrinterFout("Kan niet beginnen met afdrukken.")
    try:
        dpi = device.resolution() if hasattr(device, "resolution") else device.logicalDpiX()
        render.teken_kopies(taak, painter, device, dpi, kopie_nrs, schaal=verkleining(taak, device))
    finally:
        painter.end()


# ---------------------------------------------------------------------------
# Uitvoer
# ---------------------------------------------------------------------------
def naar_pdf(taak: render.Taak, pad: str, kopie_nrs: list[int] | None = None):
    """Schrijft alle afdrukken (origineel + kopies) naar één PDF (/pdf=)."""
    w = QPdfWriter(pad)
    w.setResolution(1200)
    w.setTitle(taak.titel)
    w.setCreator("WANGprint")
    w.setPageLayout(pagina_opmaak(taak))
    _teken(taak, w, kopie_nrs if kopie_nrs is not None else list(range(max(1, taak.opdracht.kopies))))
    log.info("PDF geschreven: %s", pad)


def afdrukken(taak: render.Taak):
    """Drukt af zoals v2: het origineel op printer/lade /p, de kopies op /q.

    Zonder /q gaan de kopies naar dezelfde printer en lade als het origineel
    (instelbaar in config.toml). Gaat alles naar dezelfde printer en lade, dan
    is het één printopdracht; anders één voor het origineel en één voor de kopies.
    """
    o = taak.opdracht
    if o.kopies <= 0:
        log.info("/k=0: niets af te drukken")
        return
    p_naam = kies_printer(o.p_nummer, o.p_naam, taak.config)
    if o.q_gegeven:
        q_naam = kies_printer(o.q_nummer, o.q_naam, taak.config)
        q_lade = o.q_lade
    elif taak.config.get("algemeen", {}).get("kopie_printer_zonder_q", "zelfde") == "standaard":
        q_naam, q_lade = kies_printer(None, None, taak.config), None
    else:
        q_naam, q_lade = p_naam, o.p_lade
    kopies = list(range(1, o.kopies))
    if kopies and q_naam == p_naam and q_lade == o.p_lade:
        groepen = [(p_naam, o.p_lade, [0] + kopies)]
    else:
        groepen = [(p_naam, o.p_lade, [0])]
        if kopies:
            groepen.append((q_naam, q_lade, kopies))
    for naam, lade, nrs in groepen:
        log.info("Afdrukken op %s (lade %s), afdruk(ken) %s", naam, lade, [n + 1 for n in nrs])
        _teken(taak, maak_printer(taak, naam, lade), nrs)


def preview(taak: render.Taak, parent=None) -> bool:
    """Voorbeeldvenster (/p of ?) met alle afdrukken (origineel + kopies).

    De knop Afdrukken drukt af zoals zonder voorbeeld: origineel naar /p,
    kopies naar /q, met de juiste lades. Sluiten drukt niets af.
    Geeft True terug als er afgedrukt werd.
    """
    o = taak.opdracht
    # Het voorbeeld wordt op een PDF-achtig apparaat in het juiste formaat
    # getekend; de echte printers komen pas bij Afdrukken in beeld.
    pr = QPrinter(QPrinter.HighResolution)
    pr.setOutputFormat(QPrinter.PdfFormat)
    pr.setFullPage(True)
    pr.setPageLayout(pagina_opmaak(taak))
    kopies = list(range(max(1, o.kopies)))

    dlg = QDialog(parent)
    dlg.setWindowTitle(f"WANGprint - {taak.titel}")
    voorbeeld = QPrintPreviewWidget(pr, dlg)
    voorbeeld.paintRequested.connect(lambda printer: _teken(taak, printer, kopies))
    voorbeeld.setViewMode(QPrintPreviewWidget.SinglePageView)
    voorbeeld.fitToWidth()
    knoppen = QDialogButtonBox(dlg)
    afdruk_knop = knoppen.addButton("Afdrukken", QDialogButtonBox.AcceptRole)
    knoppen.addButton("Sluiten", QDialogButtonBox.RejectRole)
    afdruk_knop.setDefault(True)
    knoppen.accepted.connect(dlg.accept)
    knoppen.rejected.connect(dlg.reject)
    lay = QVBoxLayout(dlg)
    lay.addWidget(voorbeeld)
    lay.addWidget(knoppen)
    dlg.showMaximized()
    if dlg.exec() != QDialog.Accepted:
        log.info("Voorbeeld gesloten zonder afdrukken")
        return False
    try:
        afdrukken(taak)
    except PrinterFout as e:
        QMessageBox.critical(parent, "WANGprint", f"{e}\nBestand {taak.titel} is bewaard.")
        log.error("%s", e)
        return False
    return True
