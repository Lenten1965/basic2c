"""Tekenen van een WANGprint-opdracht met QPainter.

Dezelfde tekencode bedient de printer, de preview en de PDF-uitvoer: alles
wordt op een QPainter getekend, het apparaat erachter maakt niet uit.

Coördinaten
    Alle maten in de formulieren en in het paginamodel zijn in 1/100 inch,
    gemeten vanaf de *oorsprong* (config.toml: oorsprong_x/_y), net zoals in
    WANGprint v2 (GDI+, PageUnit Display). De klasse Tekenaar rekent die om
    naar apparaat-pixels (zie Tekenaar.d).

Volgorde op een pagina (zoals v2)
    1. achtergrondafbeeldingen (JPG-argumenten)
    2. KOPIE-stempel (bij +20 of bij elke kopie na het origineel)
    3. briefhoofd en formulier-overlays (formulieren.toml)
    4. paginanummer (enkel formulier 0)
    5. de tekst uit het WANG-bestand
"""
from __future__ import annotations

import logging
import os
import struct
import sys
import tomllib
from dataclasses import dataclass, field

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QFontMetricsF, QImage, QPainter, QPen

from . import escp
from .cli import Opdracht

log = logging.getLogger("wangprint")

# Papierformaten in 1/100 inch (zoals .NET PaperSize), staand.
PAPIER = {"A4": (827, 1169), "A3": (1169, 1654)}

# Kleurnamen zoals in .NET (Brushes.LimeGreen ...).
KLEUREN = {
    "limegreen": "#32CD32", "red": "#FF0000", "black": "#000000",
    "gray": "#808080", "lightgray": "#D3D3D3",
}

# Formulieren: elk nummer 0-9 dat in formulieren.toml staat (de oude 4, 6, 7
# en 8 zijn weggelaten, maar die nummers mogen opnieuw gebruikt worden, bv. met
# de formulier-editor). 10 en hoger botsen met +10/+20.
VERVANGFORMULIER = 3            # voor een formulier dat niet (meer) bestaat


def formulier_lijst(formulieren: dict) -> list[tuple[int, str]]:
    """(nummer, naam) van alle formulieren 0-9 in formulieren.toml, gesorteerd."""
    uit = []
    for k, cfg in formulieren.get("formulier", {}).items():
        if k.isdigit() and int(k) <= 9:
            uit.append((int(k), cfg.get("naam", f"Formulier {k}")))
    return sorted(uit)

# Courier New: ascent = 1705/2048 em. Vast gebruikt, zodat de basislijn niet
# afhangt van het lettertype dat Windows (of een testmachine) effectief kiest.
COURIER_ASCENT = 1705 / 2048


# ---------------------------------------------------------------------------
# Bestanden naast het programma
# ---------------------------------------------------------------------------
def programma_map() -> str:
    """Map met config.toml, formulieren.toml, test_bon.txt en afbeeldingen/.

    Als EXE (PyInstaller) is dat de map van wangprint.exe, zodat de gebruiker
    de bestanden kan aanpassen; anders de map van dit Python-pakket.
    """
    if getattr(sys, "frozen", False):
        exe_dir = os.path.dirname(sys.executable)
        if os.path.isfile(os.path.join(exe_dir, "formulieren.toml")):
            return exe_dir
        return getattr(sys, "_MEIPASS", exe_dir)
    return os.path.dirname(os.path.abspath(__file__))


def laad_toml(naam: str, map_: str | None = None) -> dict:
    """Leest een TOML-bestand uit de programmamap."""
    pad = os.path.join(map_ or programma_map(), naam)
    with open(pad, "rb") as f:
        return tomllib.load(f)


def kleur(naam: str | None, standaard: str = "limegreen") -> QColor:
    """Kleur uit een naam (limegreen, red ...) of een #RRGGBB-code."""
    n = (naam or standaard).strip()
    return QColor(KLEUREN.get(n.lower(), n))


# ---------------------------------------------------------------------------
# Van opdracht naar taak (formulier + pagina's)
# ---------------------------------------------------------------------------
@dataclass
class Formulier:
    code: int                  # 0, 1, 2, 3 of 5 (na aftrekken van +20/+10)
    kopie_stempel: bool        # +20: KOPIE-stempel op elke afdruk
    cfg: dict                  # [formulier.n] uit formulieren.toml


@dataclass
class Taak:
    """Alles wat nodig is om een opdracht te tekenen, los van het apparaat."""
    opdracht: Opdracht
    config: dict
    formulieren: dict
    formulier: Formulier
    paginas: list[escp.Page]   # één exemplaar; elke kopie tekent dezelfde pagina's
    papier: str                # "A4" of "A3"
    liggend: bool
    titel: str                 # documentnaam in de printerwachtrij
    map_: str                  # map voor relatieve paden in formulieren.toml
    afbeeldingen_cache: dict = field(default_factory=dict)

    @property
    def papier_maat(self) -> tuple[int, int]:
        """(breedte, hoogte) van het blad in 1/100 inch, rekening houdend met de richting."""
        w, h = PAPIER[self.papier]
        return (h, w) if self.liggend else (w, h)


def bepaal_formulier(code: int, formulieren: dict) -> Formulier:
    """Splitst /f= in formulier en opties.

    +20 = KOPIE-stempel. +10 (zonder briefhoofd) wordt niet meer gebruikt en
    genegeerd. Een formulier dat niet in formulieren.toml staat (bv. de oude
    4, 6, 7, 8) wordt formulier 3 (enkel briefhoofd), met een regel in het
    logbestand.
    """
    kopie = False
    c = code
    if c > 19:
        kopie = True
        c -= 20
    if c >= 10:
        log.warning("Formulier %s: +10 (zonder briefhoofd) wordt niet meer ondersteund; "
                    "afgedrukt met briefhoofd", code)
        c -= 10
    if not 0 <= c <= 9 or str(c) not in formulieren["formulier"]:
        log.warning("Formulier %s wordt niet meer ondersteund; formulier %s gebruikt",
                    code, VERVANGFORMULIER)
        c = VERVANGFORMULIER
    return Formulier(c, kopie, formulieren["formulier"][str(c)])


def maak_taak(o: Opdracht, data: bytes | None, config: dict, formulieren: dict,
              titel: str, map_: str | None = None) -> Taak:
    """Interpreteert het WANG-bestand (data) voor het gekozen formulier.

    data = None betekent "GEEN": enkel het formulier, zonder tekst.
    """
    alg = config.get("algemeen", {})
    form = bepaal_formulier(o.formulier if o.formulier is not None else 2, formulieren)
    f = form.cfg

    # Tekstverschuiving en paginaregels van het formulier (formulieren.toml)
    if o.liggend:
        x0 = f.get("tekst_x_liggend", f.get("tekst_x", 0))
    else:
        x0 = f.get("tekst_x", 0)
    layout = escp.Layout(
        x0=x0,
        y0=f.get("tekst_y", 0),
        base_pt=8 if o.richting == "LC" else 11,      # /LC = Courier 8pt
        cr_vanaf=f.get("cr_vanaf", 1090),
        cr_naar=f.get("cr_naar"),
        pagina_einde=f.get("pagina_einde"),
        ht_modus=alg.get("ht_modus", "v2"),
        courier_advance_per_pt=alg.get("courier_breedte_per_pt",
                                       escp.DEFAULT_COURIER_ADVANCE_PER_PT),
    )
    # v2: geen automatische paginabreuk bij A3, behalve A3 liggend (/LS)
    if layout.pagina_einde is not None and o.a3 and o.richting != "LS":
        layout.pagina_einde = None

    paginas = [escp.Page()] if data is None else escp.Interpreter(data, layout).run()
    return Taak(o, config, formulieren, form, paginas, "A3" if o.a3 else "A4",
                o.liggend, titel, map_ or programma_map())


# ---------------------------------------------------------------------------
# Lettertypes
# ---------------------------------------------------------------------------
# Op Windows zijn Courier New, Arial en Brush Script MT aanwezig. Deze lijst
# is enkel voor machines zonder Windows-lettertypes (tests): gelijkwaardige
# vervangers met dezelfde maten.
FONT_VERVANGING = {
    "Courier New": ["Nimbus Mono PS", "Courier", "FreeMono", "Liberation Mono"],
    "Arial": ["Liberation Sans", "Arimo", "DejaVu Sans"],
    "Brush Script MT": ["URW Chancery L", "Z003", "Liberation Serif"],
}


def installeer_font_vervanging():
    for fam, alt in FONT_VERVANGING.items():
        QFont.insertSubstitutions(fam, alt)


# ---------------------------------------------------------------------------
# Tekenaar: tekent pagina's van één taak op één apparaat
# ---------------------------------------------------------------------------
class Tekenaar:
    def __init__(self, taak: Taak, painter: QPainter, dpi: float, schaal: float = 1.0):
        """dpi = resolutie van het apparaat; schaal < 1 als A3 op A4 verkleind wordt."""
        self.t = taak
        self.p = painter
        self.schaal = schaal
        self.s = dpi / 100.0 * schaal     # apparaat-pixels per 1/100 inch
        alg = taak.config.get("algemeen", {})
        self.ox = float(alg.get("oorsprong_x", 0))
        self.oy = float(alg.get("oorsprong_y", 0))
        self.courier_adv = float(alg.get("courier_breedte_per_pt",
                                         escp.DEFAULT_COURIER_ADVANCE_PER_PT))
        self._fonts: dict = {}

    # -- coördinaten --------------------------------------------------------
    def d(self, x: float, y: float) -> QPointF:
        """v2-coördinaat (1/100 inch t.o.v. de oorsprong) naar apparaat-pixels."""
        return QPointF((x + self.ox) * self.s, (y + self.oy) * self.s)

    # -- lettertypes --------------------------------------------------------
    def font(self, familie: str, pt: float, vet=False, cursief=False, onderlijnd=False) -> QFont:
        """QFont voor dit apparaat (in een cache).

        Courier New krijgt extra letterafstand zodat elk teken precies even
        breed is als bij GDI+ in v2 (9,44/100 inch bij 11pt); zo blijven de
        kolommen van WANG uitgelijnd met de formulieren.
        """
        key = (familie, pt, vet, cursief, onderlijnd)
        f = self._fonts.get(key)
        if f is None:
            f = QFont(familie)
            f.setPointSizeF(pt * self.schaal)
            f.setBold(vet)
            f.setItalic(cursief)
            f.setUnderline(onderlijnd)
            f.setKerning(False)
            f.setHintingPreference(QFont.PreferNoHinting)
            if familie == "Courier New":
                fm = QFontMetricsF(f, self.p.device())
                natuurlijk = fm.horizontalAdvance("M")
                doel = pt * self.courier_adv * self.s
                f.setLetterSpacing(QFont.PercentageSpacing, 100.0 * doel / natuurlijk)
            self._fonts[key] = f
        return f

    # -- tekst --------------------------------------------------------------
    def tekst(self, x: float, y: float, s: str, font: QFont, pt: float, kleur_: QColor,
              breedte: float | None = None, hoogte: float | None = None):
        """Tekent tekst zoals GDI+ DrawString in v2.

        (x, y) is de linkerbovenhoek van de eerste regel; GDI+ laat links 1/6 em
        ruimte. Met breedte loopt de tekst door op een volgende regel (woord per
        woord), met hoogte wordt afgebroken wat niet meer past.
        """
        p = self.p
        p.setFont(font)
        p.setPen(kleur_)
        fm = QFontMetricsF(font, p.device())
        pad = escp.gdi_padding(pt)
        regels = s.replace("\r\n", "\n").split("\n")
        if breedte:
            beschikbaar = (breedte - 2 * pad) * self.s
            regels = [r for regel in regels for r in self._wrap(regel, fm, beschikbaar)]
        lh = fm.lineSpacing()
        if font.family() == "Courier New":
            ascent = pt * 100 / 72 * COURIER_ASCENT * self.s
        else:
            ascent = fm.ascent()
        for n, regel in enumerate(regels):
            if hoogte and (n * lh + fm.height()) / self.s > hoogte + 0.5:
                break
            linksboven = self.d(x + pad, y)
            p.drawText(QPointF(linksboven.x(), linksboven.y() + ascent + n * lh), regel)

    @staticmethod
    def _wrap(regel: str, fm: QFontMetricsF, breedte: float) -> list[str]:
        """Breekt een regel af op woordgrenzen zodat elk stuk binnen breedte past."""
        if fm.horizontalAdvance(regel) <= breedte:
            return [regel]
        uit, huidig = [], ""
        for w in regel.split(" "):
            kandidaat = (huidig + " " + w) if huidig else w
            if huidig and fm.horizontalAdvance(kandidaat.rstrip()) > breedte:
                uit.append(huidig)
                huidig = w
            else:
                huidig = kandidaat
        uit.append(huidig)
        return uit

    # -- overlays uit formulieren.toml ---------------------------------------
    def overlay(self, naam: str):
        """Tekent alle elementen van [[overlay.naam]]."""
        for el in self.t.formulieren.get("overlay", {}).get(naam, []):
            try:
                self.element(el)
            except Exception as e:  # een fout in de opmaak mag het printen niet stoppen
                log.error("Fout in overlay %s, element %s: %s", naam, el, e)

    def element(self, el: dict):
        """Tekent één overlay-element: tekst, lijn(en), kader of afbeelding."""
        huis = self.t.formulieren.get("stijl", {}).get("huiskleur", "limegreen")
        soort = el.get("soort")
        k = kleur(el.get("kleur"), huis)
        p = self.p

        if soort == "tekst":
            pt = float(el.get("pt", 9))
            f = self.font(el.get("font", "Arial"), pt, el.get("vet", False),
                          el.get("cursief", False), el.get("onderlijnd", False))
            args = (el["tekst"], f, pt, k, el.get("b"), el.get("h"))
            if "draai_rond_oorsprong" in el:
                # KOPIE-stempel: v2 draaide het hele blad rond de oorsprong
                p.save()
                o = self.d(0, 0)
                p.translate(o)
                p.rotate(float(el["draai_rond_oorsprong"]))
                p.translate(-o)
                self.tekst(el["x"], el["y"], *args)
                p.restore()
            elif el.get("draai"):
                # Gedraaide tekst rond zijn eigen beginpunt (x, y)
                p.save()
                p.translate(self.d(el["x"], el["y"]))
                p.rotate(float(el["draai"]))
                p.translate(-self.d(0, 0))
                self.tekst(0, 0, *args)
                p.restore()
            else:
                self.tekst(el["x"], el["y"], *args)

        elif soort in ("lijn", "lijnen"):
            pen = QPen(k)
            pen.setWidthF(float(el.get("dikte", 1)) * self.s)
            p.setPen(pen)
            lijnen = el.get("lijnen") or [[el["x1"], el["y1"], el["x2"], el["y2"]]]
            for x1, y1, x2, y2 in lijnen:
                p.drawLine(self.d(x1, y1), self.d(x2, y2))

        elif soort == "kader":
            pen = QPen(k)
            pen.setWidthF(float(el.get("dikte", 1)) * self.s)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(self.d(el["x"], el["y"]),
                              self.d(el["x"] + el["b"], el["y"] + el["h"])))

        elif soort == "afbeelding":
            img = self.laad_afbeelding(os.path.join(self.t.map_, el["bestand"]))
            if img is not None:
                p.drawImage(QRectF(self.d(el["x"], el["y"]),
                                   self.d(el["x"] + el["b"], el["y"] + el["h"])), img)
        else:
            log.warning("Onbekend overlay-element: %s", el)

    def laad_afbeelding(self, pad: str) -> QImage | None:
        """Leest een afbeelding één keer per taak (v2 las ze bij elke pagina en
        hield het bestand vergrendeld)."""
        cache = self.t.afbeeldingen_cache
        if pad not in cache:
            img = QImage(pad)
            if img.isNull():
                log.error("Afbeelding niet gevonden of ongeldig: %s", pad)
                cache[pad] = None
            else:
                cache[pad] = img
        return cache[pad]

    # -- afbeeldingen uit de commandline -------------------------------------
    def achtergronden(self, paginanr: int):
        """Tekent de JPG-argumenten, standaard enkel op pagina 1 (/jall: elke pagina).

        pad.jpg       : v2-gedrag, ware grootte, verschoven met /c= (1/10 inch);
                        bij formulier 0 vast op -20,-20 (1/100 inch). Enkel de eerste.
        /jf=pad.jpg   : volledige pagina, verhouding behouden, gecentreerd.
        /jp=pad.jpg,x,y[,b,h] : op x,y mm vanaf de linkerbovenhoek van het blad.
        """
        o = self.t.opdracht
        if paginanr > 0 and not o.afbeelding_elke_pagina:
            return
        pw, ph = self.t.papier_maat
        v2_gedaan = False
        for af in o.afbeeldingen:
            img = self.laad_afbeelding(af.pad)
            if img is None:
                continue
            if af.modus == "v2":
                if v2_gedaan:
                    log.warning("Enkel de eerste JPG zonder /jf of /jp wordt gebruikt (v2): "
                                "%s genegeerd", af.pad)
                    continue
                v2_gedaan = True
                b, h = ware_grootte(af.pad, img)
                if self.t.formulier.code == 0:
                    x, y = -20, -20
                else:
                    x, y = o.c_x * 10, o.c_y * 10
                self.p.drawImage(QRectF(self.d(x, y), self.d(x + b, y + h)), img)
            elif af.modus == "vol":
                factor = min(pw / img.width(), ph / img.height())
                b, h = img.width() * factor, img.height() * factor
                x, y = (pw - b) / 2, (ph - h) / 2
                self.p.drawImage(QRectF(x * self.s, y * self.s, b * self.s, h * self.s), img)
            elif af.modus == "positie":
                if af.b_mm and af.h_mm:
                    b, h = af.b_mm / 25.4 * 100, af.h_mm / 25.4 * 100
                else:
                    b, h = ware_grootte(af.pad, img)
                x, y = af.x_mm / 25.4 * 100, af.y_mm / 25.4 * 100
                self.p.drawImage(QRectF(x * self.s, y * self.s, b * self.s, h * self.s), img)

    # -- één pagina -----------------------------------------------------------
    def pagina(self, kopie_nr: int, paginanr: int, page: escp.Page):
        """Tekent pagina paginanr van afdruk kopie_nr (0 = origineel)."""
        t = self.t
        form = t.formulier
        p = self.p
        p.setRenderHint(QPainter.Antialiasing, True)
        p.setRenderHint(QPainter.TextAntialiasing, True)
        p.setRenderHint(QPainter.SmoothPixmapTransform, True)

        self.achtergronden(paginanr)
        # kopie_stempel_op_kopies = false: geen KOPIE-stempel op de 2de en 3de
        # afdruk (v2 formulier 4: elke afdruk is een ander document). +20 blijft.
        if form.kopie_stempel or (kopie_nr > 0
                                  and form.cfg.get("kopie_stempel_op_kopies", True)):
            self.overlay("kopie")
        # briefhoofd_pagina1 = true: briefhoofd enkel op de eerste pagina (brieven);
        # de overlays (bv. een voetregel) komen wel op elke pagina.
        if form.cfg.get("briefhoofd") and (paginanr == 0
                                           or not form.cfg.get("briefhoofd_pagina1")):
            self.overlay(form.cfg["briefhoofd"])
        for naam in form.cfg.get("overlays", []):
            self.overlay(naam)
        # per_afdruk = ["a", "b", "c"]: afdruk 1 krijgt onderdeel a, afdruk 2 b ...
        # (v2 formulier 4: werkbon, attest, verwittigingsbrief). Meer afdrukken
        # dan onderdelen: het laatste onderdeel.
        per_afdruk = form.cfg.get("per_afdruk") or []
        if per_afdruk:
            self.overlay(per_afdruk[min(kopie_nr, len(per_afdruk) - 1)])

        # Paginanummer rechtsboven in lichtgrijs (formulier 0); telt per afdruk
        # opnieuw vanaf 1 (in v2 liep het door over de kopies).
        base_pt = 8 if t.opdracht.richting == "LC" else 11
        if form.cfg.get("paginanummer"):
            pw, _ = t.papier_maat
            f = self.font("Courier New", base_pt)
            self.tekst(pw - 100, 10, str(paginanr + 1), f, base_pt, kleur("lightgray"))

        # De tekst uit het WANG-bestand
        kleuren = {"black": QColor("black"), "red": QColor("red"), "gray": QColor("gray")}
        # BASIC2C: alles tot de volgende FF hoort op dit blad. Loopt de tekst onder het blad
        # uit (bv. een volle stocklijst liggend /LC), dan wordt de tekst van dit blad verkleind.
        _, ph = t.papier_maat
        onder = max((op.y + escp.font_height(op.font.pt) for op in page.ops
                     if isinstance(op, escp.TextOp)), default=0)
        ruimte = ph - self.oy - 12          # oorsprong boven + kleine marge onder
        verkleind = onder > ruimte
        if verkleind:
            f_ = ruimte / onder
            p.save()
            p.scale(f_, f_)
        for op in page.ops:
            if isinstance(op, escp.TextOp):
                fo = op.font
                f = self.font("Courier New", fo.pt, fo.bold, fo.italic, fo.underline)
                self.tekst(op.x, op.y, op.text, f, fo.pt, kleuren.get(op.color, QColor(op.color)))
            elif isinstance(op, escp.StampOp):
                self.overlay("kopie")
        if verkleind:
            p.restore()


# ---------------------------------------------------------------------------
# Hulpfuncties
# ---------------------------------------------------------------------------
def jpg_dpi(pad: str) -> tuple[float, float]:
    """Resolutie uit de JFIF-header; zonder resolutie gebruikt GDI+ 96 dpi."""
    try:
        with open(pad, "rb") as f:
            kop = f.read(64)
        i = kop.find(b"JFIF\x00")
        if i >= 0:
            eenheid = kop[i + 7]
            xd, yd = struct.unpack(">HH", kop[i + 8:i + 12])
            if eenheid == 1 and xd and yd:          # dots per inch
                return float(xd), float(yd)
            if eenheid == 2 and xd and yd:          # dots per cm
                return xd * 2.54, yd * 2.54
    except OSError:
        pass
    return 96.0, 96.0


def ware_grootte(pad: str, img: QImage) -> tuple[float, float]:
    """Breedte en hoogte van een afbeelding op ware grootte, in 1/100 inch."""
    dx, dy = jpg_dpi(pad)
    return img.width() / dx * 100, img.height() / dy * 100


def teken_kopies(taak: Taak, painter: QPainter, device, dpi: float, kopie_nrs: list[int],
                 eerste: bool = True, schaal: float = 1.0) -> bool:
    """Tekent de gevraagde afdrukken (0 = origineel) achter elkaar op device.

    Geeft terug of er nog geen pagina getekend werd (voor een volgende aanroep
    op hetzelfde apparaat).
    """
    tk = Tekenaar(taak, painter, dpi, schaal)
    for k in kopie_nrs:
        for n, page in enumerate(taak.paginas):
            if not eerste:
                device.newPage()
            eerste = False
            tk.pagina(k, n, page)
    return eerste
