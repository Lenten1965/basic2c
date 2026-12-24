"""
scherm.py - een Wang-terminal (80 x 24) in PySide6.

Twee delen:
  * Terminal: het scherm als tekenrooster + de BASIC-achtige opdrachten die de programma's gebruiken
    (cls = HEX(03), at = AT(r,k[,n]), p = PRINT, box = BOX(h,b), hl = HEX(0E)/HEX(0F), invoer = INPUT/LINPUT).
    De programma's lopen in een eigen thread en roepen deze functies gewoon na elkaar aan, net als in BASIC.
  * WangScherm: het Qt-venster dat het rooster tekent (zwart scherm, groene/witte letters) en de
    toetsen doorgeeft. Alleen toetsenbord: tekens, Backspace, Return, F1-F12, Esc.
"""
import queue
import threading

try:  # het venster heeft Qt nodig; de webterminal (WEB/) gebruikt alleen Terminal en draait zonder PySide6
    from PySide6.QtCore import Qt, QTimer, QRectF, QPointF
    from PySide6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPen
    from PySide6.QtWidgets import QWidget
except ImportError:  # pragma: no cover
    QWidget = None

    def QColor(*rgb):  # noqa: N802 - alleen zodat de kleurconstanten hieronder bestaan
        return rgb

RIJEN, KOLOMMEN = 24, 80
NORMAAL, HELDER, OMGEKEERD, ONDERLIJND, GROENT, CYAANT, OLIJFT, GEELT, MAGENTAT = 0, 1, 2, 4, 8, 16, 32, 64, 128
GEELA = 512  # gele achtergrond / zwarte letters (COL0$ van ZOEKWON)
ROODA = 256  # rode achtergrond / witte letters (HEX(0200060504070F), alarm-betaalcodes)

# kleuren zoals het Niakwa-venster (global5): lichtgrijze tekst, groene labels, cyaan, olijf-markering
GRIJS = QColor(205, 205, 205)
WIT = QColor(250, 250, 250)
GROEN = QColor(96, 176, 64)
CYAAN = QColor(40, 170, 160)
OLIJF = QColor(128, 128, 0)
GEEL = QColor(190, 190, 40)
MAGENTA = QColor(200, 60, 200)
ROOD = QColor(170, 20, 20)
LIJNKLEUR = QColor(215, 215, 215)
BLAUW = QColor(0, 0, 160)
ZWART = QColor(0, 0, 0)


class Afgebroken(Exception):
    """Het venster werd gesloten terwijl een programma op invoer wachtte."""


def wnum(x):
    """PRINT van een getal zoals BASIC-2C: spatie (of -) ervoor, spatie erna; gehele getallen zonder punt."""
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    if isinstance(x, float):
        s = f"{abs(x):.10f}".rstrip("0").rstrip(".")
        if s.startswith("0."):
            s = s[1:]
    else:
        s = str(abs(x))
    return ("-" if x < 0 else " ") + s + " "


class Terminal:
    def __init__(self):
        self.lock = threading.RLock()
        self.cel = [[(" ", NORMAAL) for _ in range(KOLOMMEN)] for _ in range(RIJEN)]
        self.dozen = []           # (r, k, h, b)
        self.r = self.k = 0
        self.attr = NORMAAL
        self.vuil = True
        self.q = queue.Queue()
        self.invoer_actief = False
        self.inv_r = self.inv_k = self.inv_max = 0
        self.inv_tekst = ""
        self.inv_vers = False  # voorstel nog onaangeroerd: cursor op het eerste teken, typen vervangt het
        self.gestopt = False
        self.titel = ""
        self.werkkopie = False    # rode WERKKOPIE-melding in de titelbalk van het venster

    # ---------------------------------------------------------------- scherm
    def cls(self):
        with self.lock:
            for r in range(RIJEN):
                self.cel[r] = [(" ", NORMAAL) for _ in range(KOLOMMEN)]
            self.dozen = []
            self.r = self.k = 0
            self.attr = NORMAAL
            self.vuil = True

    def at(self, r, k, wis=0):
        """AT(r,k[,n]): cursor plaatsen en eventueel n tekens wissen vanaf daar."""
        with self.lock:
            self.r, self.k = max(0, min(RIJEN - 1, r)), max(0, min(KOLOMMEN - 1, k))
            rr, kk = self.r, self.k
            for _ in range(wis):
                self.cel[rr][kk] = (" ", NORMAAL)
                kk += 1
                if kk >= KOLOMMEN:
                    kk, rr = 0, rr + 1
                    if rr >= RIJEN:
                        break
            if wis:
                self.vuil = True
        return self

    def wis_rijen(self, van, tot):
        with self.lock:
            for r in range(van, tot + 1):
                self.cel[r] = [(" ", NORMAAL) for _ in range(KOLOMMEN)]
            self.dozen = [d for d in self.dozen if not (van <= d[0] <= tot)]
            self.vuil = True

    def hl(self, aan=True):
        """HEX(0E) / HEX(0F): heldere (witte) tekst aan of uit."""
        self.attr = HELDER if aan else NORMAAL
        return self

    def omgekeerd(self, aan=True):
        self.attr = OMGEKEERD if aan else NORMAAL
        return self

    def kleur(self, naam=None):
        """Kleurcodes van de Wang-programma's (COL0$/COL3$...): 'groen', 'cyaan', 'olijf', None = normaal."""
        self.attr = {"groen": GROENT, "cyaan": CYAANT, "olijf": OLIJFT, "wit": HELDER,
                     "geel": GEELT, "magenta": MAGENTAT, "rood": ROODA, "geelblok": GEELA}.get(naam, NORMAAL)
        return self

    def _zet(self, ch):
        if ch == "\n":
            self.r += 1
            self.k = 0
        else:
            if self.r < RIJEN:
                self.cel[self.r][self.k] = (ch, self.attr)
            self.k += 1
            if self.k >= KOLOMMEN:
                self.k = 0
                self.r += 1
        if self.r >= RIJEN:  # scrollen zoals een terminal
            self.cel.pop(0)
            self.cel.append([(" ", NORMAAL) for _ in range(KOLOMMEN)])
            self.dozen = [(d[0] - 1, d[1], d[2], d[3]) for d in self.dozen if d[0] > 0]
            self.r = RIJEN - 1

    def p(self, *delen, eind=""):
        """PRINT: tekst (of getallen in BASIC-opmaak) op de cursorpositie."""
        with self.lock:
            for d in delen:
                s = wnum(d) if isinstance(d, (int, float)) and not isinstance(d, bool) else str(d)
                for ch in s:
                    self._zet(ch)
            for ch in eind:
                self._zet(ch)
            self.vuil = True
        return self

    def pl(self, *delen):
        return self.p(*delen, eind="\n")

    def box(self, h, b, r=None, k=None):
        """BOX(h,b) op de cursor (of op r,k): kader rond h rijen en b kolommen."""
        with self.lock:
            rr = self.r if r is None else r
            kk = self.k if k is None else k
            self.dozen.append((rr, kk, h, b))
            self.vuil = True
        return self

    def bewaar_scherm(self):
        """INPUT SCREEN X9$(): het hele scherm (tekens, attributen, kaders) bewaren."""
        with self.lock:
            return [rij[:] for rij in self.cel], list(self.dozen)

    def herstel_scherm(self, x):
        """PRINT SCREEN X9$(): een bewaard scherm terugzetten (de cursor blijft waar hij is)."""
        with self.lock:
            cel, dozen = x
            self.cel = [rij[:] for rij in cel]
            self.dozen = list(dozen)
            self.vuil = True
        return self

    def tekst_op(self, r):
        with self.lock:
            return "".join(c for c, _ in self.cel[r])

    # ---------------------------------------------------------------- invoer
    def invoer(self, prompt=None, lengte=None, voorstel="", schaduw=""):
        """INPUT / LINPUT: wacht op een regel van het toetsenbord.
        Geeft de tekst terug (zonder afsluitende spaties) of 'F1'..'F12' / 'ESC' voor een functietoets.
        schaduw: tekst die in het veld blijft staan tot de eerste toets (zoals de Wang-ingaveloop, waar de
        huidige waarde zichtbaar blijft); RETURN zonder iets te typen geeft dan "" terug."""
        if prompt is not None:
            self.p(prompt)
        with self.lock:
            if lengte is None:
                lengte = max(1, KOLOMMEN - self.k - 1)
            self.inv_r, self.inv_k = self.r, self.k
            self.inv_max = min(lengte, KOLOMMEN - self.k)
            self.inv_tekst = voorstel
            self.inv_vers = bool(voorstel)
            self.inv_schaduw = schaduw or ""
            self._toon_invoer()
            self.invoer_actief = True
            self.vuil = True
        while True:
            try:
                v = self.q.get(timeout=0.2)
            except queue.Empty:
                if self.gestopt:
                    raise Afgebroken()
                continue
            if v is None:
                raise Afgebroken()
            break
        with self.lock:
            self.invoer_actief = False
            self.r, self.k = self.inv_r, self.inv_k + len(self.inv_tekst)
            if self.k >= KOLOMMEN:
                self.k = KOLOMMEN - 1
            self.vuil = True
        return v

    def input(self, prompt=None, lengte=None, voorstel=""):
        """INPUT "tekst" zoals Wang: zet '? ' achter de vraag."""
        return self.invoer((prompt or "") + "? ", lengte, voorstel)

    def getal(self, prompt=None, lengte=10, voorstel="", leeg=None):
        """INPUT van een getal; foute invoer = opnieuw vragen (ERROR ... GOTO). Leeg -> `leeg`."""
        r, k = self.r, self.k
        while True:
            self.at(r, k)
            s = self.cijfer_invoer(prompt, lengte, voorstel)
            if s.startswith("F") and s[1:].isdigit() or s == "ESC":
                return s
            s = s.strip().replace(",", ".")
            if s == "":
                if leeg is not None:
                    return leeg
                continue
            try:
                v = float(s)
                return int(v) if v.is_integer() else v
            except ValueError:
                self.at(r, k, len(prompt or "") + lengte)

    def cijfer_invoer(self, prompt=None, lengte=None, voorstel=""):
        """invoer waar een getal verwacht wordt: andere tekens dan 0-9 . , - + worden genegeerd
        (Alain 23-12-2026, cijfertoetsen op de iPad). Functietoetsen, ESC en RETURN werken gewoon."""
        self.inv_cijfers = True
        try:
            return self.invoer(prompt, lengte, voorstel)
        finally:
            self.inv_cijfers = False

    @property
    def inv_cursor(self):
        """Cursorpositie (rij, kolom) in het invoerveld: op het eerste teken zolang het voorstel onaangeroerd is
        (Alain 16-12-2026: standaard '3', gewoon '5' + RETURN typen om te wijzigen, zonder BACKSPACE)."""
        return self.inv_r, self.inv_k + (0 if self.inv_vers else len(self.inv_tekst))

    def _toon_invoer(self):
        tekst = self.inv_tekst or getattr(self, "inv_schaduw", "")
        for i in range(self.inv_max):
            ch = tekst[i] if i < len(tekst) else " "
            if self.inv_k + i < KOLOMMEN:
                self.cel[self.inv_r][self.inv_k + i] = (ch, NORMAAL)

    # vanuit de Qt-thread
    def toets(self, tekst=None, naam=None):
        with self.lock:
            if not self.invoer_actief:
                return
            if naam == "ENTER":
                v = self.inv_tekst.rstrip(" ")
                self.invoer_actief = False
                self.q.put(v)
            elif naam == "BACK":
                self.inv_vers = False  # BACKSPACE: het voorstel verder aanpassen vanaf het einde
                self.inv_tekst = self.inv_tekst[:-1]
                self._toon_invoer()
            elif naam == "WIS":
                self.inv_vers = False
                self.inv_tekst = ""
                self._toon_invoer()
            elif naam in ("OP", "NEER") and not getattr(self, "pijltoetsen", False):
                pass  # pijltoetsen enkel in de Wang-ingaveloop (LEVINWI, KLIWIJS1)
            elif naam:
                if naam == "END" and not getattr(self, "pijltoetsen", False):
                    naam = "ESC"  # END = EINDE (Alain 17-12): overal hetzelfde als ESC; de ingaveloop kent END zelf
                self.invoer_actief = False
                self.q.put(naam)
            elif tekst and getattr(self, "inv_cijfers", False) and \
                    not (tekst := "".join(c for c in tekst if c in "0123456789.,-+")):
                pass  # cijferinvoer: letters en andere tekens negeren
            elif tekst and self.inv_vers:
                self.inv_vers = False  # eerste toets vervangt het voorstel
                self.inv_tekst = tekst[:self.inv_max]
                self._toon_invoer()
            elif tekst and len(self.inv_tekst) < self.inv_max:
                self.inv_tekst += tekst
                self._toon_invoer()
            self.vuil = True

    def stop(self):
        self.gestopt = True
        self.q.put(None)


class WangScherm(QWidget or object):
    def __init__(self, terminal, parent=None):
        super().__init__(parent)
        self.t = terminal
        self.setFocusPolicy(Qt.StrongFocus)
        self.setMinimumSize(640, 400)
        self.font_ = QFont("Courier New")
        self.font_.setStyleHint(QFont.Monospace)
        self.knipper = True
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tik)
        self._timer.start(30)
        self._k = 0
        self.setAttribute(Qt.WA_OpaquePaintEvent)

    def _tik(self):
        self._k += 1
        if self._k % 16 == 0:
            self.knipper = not self.knipper
            self.update()
        if self.t.vuil:
            self.t.vuil = False
            self.update()

    def _maten(self):
        w, h = self.width(), self.height()
        # lettergrootte zo kiezen dat 80 x 24 tekens passen
        grootte = 8.0
        for _ in range(40):
            self.font_.setPointSizeF(grootte + 0.5)
            fm = QFontMetricsF(self.font_)
            if fm.horizontalAdvance("M") * KOLOMMEN > w * 0.96 or fm.height() * 1.18 * RIJEN > h * 0.96:
                break
            grootte += 0.5
        self.font_.setPointSizeF(grootte)
        fm = QFontMetricsF(self.font_)
        cw, ch = fm.horizontalAdvance("M"), fm.height() * 1.18
        x0, y0 = (w - cw * KOLOMMEN) / 2, (h - ch * RIJEN) / 2
        return cw, ch, x0, y0, fm

    def resizeEvent(self, e):
        self._cache = None
        super().resizeEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.fillRect(self.rect(), BLAUW)
        rand = 6
        p.fillRect(self.rect().adjusted(rand, rand, 0, 0), ZWART)
        cw, ch, x0, y0, fm = self._maten()
        p.setFont(self.font_)
        asc = fm.ascent() + (ch - fm.height()) / 2
        with self.t.lock:
            cellen = [list(rij) for rij in self.t.cel]
            dozen = list(self.t.dozen)
            inv = self.t.invoer_actief
            cr, ck = self.t.inv_cursor
        for r in range(RIJEN):
            for k in range(KOLOMMEN):
                c, a = cellen[r][k]
                x, y = x0 + k * cw, y0 + r * ch
                if a & OMGEKEERD:
                    p.fillRect(QRectF(x, y, cw + 0.5, ch + 0.5), GRIJS)
                    p.setPen(ZWART)
                elif a & OLIJFT:
                    p.fillRect(QRectF(x, y, cw + 0.5, ch + 0.5), OLIJF)
                    p.setPen(WIT)
                elif a & ROODA:
                    p.fillRect(QRectF(x, y, cw + 0.5, ch + 0.5), ROOD)
                    p.setPen(WIT)
                elif a & GEELA:
                    p.fillRect(QRectF(x, y, cw + 0.5, ch + 0.5), QColor(250, 250, 0))
                    p.setPen(ZWART)
                elif a & HELDER:
                    p.setPen(WIT)
                elif a & GROENT:
                    p.setPen(GROEN)
                elif a & CYAANT:
                    p.setPen(CYAAN)
                elif a & GEELT:
                    p.setPen(GEEL)
                elif a & MAGENTAT:
                    p.setPen(MAGENTA)
                else:
                    p.setPen(GRIJS)
                if c != " ":
                    p.drawText(QPointF(x, y + asc), c)
        pen = QPen(LIJNKLEUR)
        pen.setWidthF(max(1.0, ch / 14))
        p.setPen(pen)
        for (r, k, h, b) in dozen:
            if h <= 0 or b <= 0:
                continue
            p.drawRect(QRectF(x0 + k * cw + cw * 0.35, y0 + r * ch + ch * 0.06,
                              b * cw - cw * 0.2, h * ch - ch * 0.12))
        if inv and self.knipper and ck < KOLOMMEN:
            p.fillRect(QRectF(x0 + ck * cw, y0 + cr * ch + ch * 0.80, cw, ch * 0.12), WIT)
        p.end()

    def keyPressEvent(self, e):
        k = e.key()
        if k in (Qt.Key_Return, Qt.Key_Enter):
            self.t.toets(naam="ENTER")
        elif k == Qt.Key_Backspace:
            self.t.toets(naam="BACK")
        elif k == Qt.Key_Escape:
            self.t.toets(naam="ESC")
        elif k == Qt.Key_Delete:
            self.t.toets(naam="WIS")
        elif Qt.Key_F1 <= k <= Qt.Key_F12:
            self.t.toets(naam=f"F{k - Qt.Key_F1 + 1}")
        elif k == Qt.Key_PageUp:
            self.t.toets(naam="PGUP")
        elif k == Qt.Key_PageDown:
            self.t.toets(naam="PGDN")
        elif k in (Qt.Key_Up, Qt.Key_Down, Qt.Key_End):
            # OP/NEER enkel in de Wang-ingaveloop (LEVINWI ...); END = EINDE overal (Terminal.toets)
            self.t.toets(naam={Qt.Key_Up: "OP", Qt.Key_Down: "NEER", Qt.Key_End: "END"}[k])
        else:
            s = e.text()
            if s and s.isprintable():
                self.t.toets(tekst=s.upper() if self.hoofdletters else s)
            else:
                super().keyPressEvent(e)

    hoofdletters = False
