"""
gemeen.py - gedeelde hulpstukken voor de taken: PRINTUSING, "printer"-keuze, schermpager,
lijstnamen vragen en meldingen. Alles in de stijl van de Wang-programma's.
"""
import datetime as dt
import os
import re

from . import afdruk, config

LIJN = "-" * 230


# ------------------------------------------------------------------ PRINTUSING
_VELD = re.compile(r"[-+]?#[#,.]*#?|[-+]?#")


def _getal(v, img):
    """Wang-PRINTUSING van één getalveld: cijfers rechts uitgelijnd in de #-posities, komma's op hun
    vaste plaats (weggelaten zolang er links nog geen cijfer staat), teken vóór het eerste cijfer."""
    if isinstance(v, str):
        return v[:len(img)].ljust(len(img))
    teken = img[0] if img[0] in "+-" else ""
    kern = img[1:] if teken else img
    geh, _, dec_img = kern.partition(".")
    dec = dec_img.count("#")
    s = f"{abs(v):.{dec}f}"
    ig, _, fd = s.partition(".")
    posities = geh.count("#")
    if len(ig) > posities:
        if teken == "-" and v >= 0 and len(ig) == posities + 1 and "," not in geh:
            return (ig + ("." + fd if "." in kern else "")).rjust(len(img))  # zoals vroeger: tekenplaats gebruikt
        return "#" * len(img)
    cijfers = list(ig.rjust(posities))
    uit, j = [], posities - 1
    for ch in reversed(geh):
        if ch == "#":
            uit.append(cijfers[j])
            j -= 1
        else:  # komma
            uit.append(ch if j >= 0 and cijfers[j] != " " else " ")
    geh_s = "".join(reversed(uit))
    neg = v < 0 and round(abs(v), dec) != 0
    if neg or teken == "+":
        sg = "-" if neg else "+"
        stripped = geh_s.lstrip(" ")
        pad = len(geh_s) - len(stripped)
        geh_s = " " * pad + sg + stripped if teken else (" " * (pad - 1) + sg + stripped if pad else "#")
        if not teken and not pad:
            return "#" * len(img)
    elif teken:
        geh_s = " " + geh_s
    if not teken and len(geh_s) > len(geh):
        geh_s = geh_s[-len(geh):]
    res = geh_s + ("." + fd if dec_img or "." in kern else "")
    if len(res) != len(img):
        res = res.rjust(len(img))[-len(img):]
    return res


def pu(image, *waarden):
    """PRINTUSING image, waarden: '#'-velden worden gevuld, de rest is letterlijk."""
    uit, i, w = [], 0, list(waarden)
    for m in _VELD.finditer(image):
        uit.append(image[i:m.start()])
        veld = m.group(0)
        if w:
            uit.append(_getal(w.pop(0), veld))
        else:
            uit.append(" " * len(veld))
        i = m.end()
    uit.append(image[i:])
    return "".join(uit)


def ddmmjj(d):
    return f"{d:%d/%m/%y}"


def wdatum(d):
    """Datum zoals PRINTUSING "##,##,##" van DDMMJJ in de Wang-programma's: 08,12,26"""
    return f"{d:%d,%m,%y}"


def datum_jjjj(iso):
    """'2026-12-08' -> '08/12/26' (of leeg)."""
    if not iso:
        return ""
    try:
        return dt.date.fromisoformat(iso).strftime("%d/%m/%y")
    except ValueError:
        return iso


def ddmmjj_naar_tekst(x):
    """Getal DDMMJJ zoals opgeslagen in S7() -> '08/12/26'."""
    if not x:
        return ""
    s = f"{int(x):06d}"
    return f"{s[0:2]}/{s[2:4]}/{s[4:6]}"


FIN_BETAALVORM = {2: "Fortis", 4: "Priv", 8: "Transf", 9: "Kas"}


def fin_betaalcd(c):
    """Betaalcode van inkomende/uitgaande facturen en onkosten met de naam erachter: '9 Kas', '2 Fortis'
    (Alain 17-12-2026; global5 toont alleen het cijfer)."""
    try:
        c = int(c)
    except (TypeError, ValueError):
        return str(c)
    return f"{c} {FIN_BETAALVORM[c]}" if c in FIN_BETAALVORM else str(c)


def wnum(v):
    """PRINT van een getal zoals BASIC-2C: tekenplaats (spatie of -), cijfers zonder overbodige nullen
    (0.5 -> .5), afsluitende spatie. Bv. wnum(20001) = ' 20001 '."""
    v = float(v)
    if v == 0:
        return " 0 "
    a = abs(v)
    if a >= 1e13 or a < 1e-10:
        man, ex = f"{a:.12E}".split("E")
        s = f"{man.rstrip('0').rstrip('.')}E{int(ex):+03d}"
    else:
        s = f"{a:.13g}" if a >= 1 else f"{a:.13f}"
        if "e" in s:
            s = f"{a:.13f}"
        if "." in s:
            s = s.rstrip("0").rstrip(".")
        if s.startswith("0."):
            s = s[1:]
    return ("-" if v < 0 else " ") + s + " "


def cnv(v, img):
    """CONVERT getal TO alfa,(image): zoals PRINTUSING maar met voorloopnullen (CONVERT 406291923 TO
    (##########) = '0406291923'); komma's en punten blijven op hun plaats."""
    teken = img[0] if img[0] in "+-" else ""
    kern = img[1:] if teken else img
    geh, _, dec_img = kern.partition(".")
    dec = dec_img.count("#")
    s = f"{abs(float(v)):.{dec}f}"
    ig, _, fd = s.partition(".")
    n = geh.count("#")
    if len(ig) > n:
        return "#" * len(img)
    cijfers = iter(ig.rjust(n, "0"))
    uit = "".join(next(cijfers) if ch == "#" else ch for ch in geh)
    if dec_img or "." in kern:
        uit += "." + fd
    if teken:
        uit = ("-" if float(v) < 0 else ("+" if teken == "+" else " ")) + uit
    return uit


def tab(s, kol):
    """TAB(kol): aanvullen met spaties tot kolom kol (niets als de regel al voorbij kol staat)."""
    return s if len(s) >= kol else s.ljust(kol)


# ------------------------------------------------------------------ meldingen
def druk_return(t, tekst, rij=22, kol=0):
    t.at(rij, kol, KOL_REST(kol))
    t.p(tekst + " (DRUK RETURN) : ")
    return t.invoer(None, 4)


def KOL_REST(kol):
    return 80 - kol


def titel(t, tekst, rij=0, kol=10):
    t.cls()
    t.at(rij, kol).p(tekst)


def werkkopie_balk(t, rij=23):
    """Duidelijke melding dat er op de werkkopie gewerkt wordt."""
    t.at(rij, 0, 80)
    t.omgekeerd(True).p(" WERKKOPIE - wijzigingen gaan naar PYTHON\\werkkopie, NIET naar de Wang-platters ".ljust(80)[:79])
    t.omgekeerd(False)


def bron_balk(t, data, rij=23):
    t.at(rij, 0, 80)
    t.p(f" GEGEVENS: {data.bron_tekst()} - alleen lezen"[:79])


# ------------------------------------------------------------------ uitvoer ("printer")
SO = "\x0e"             # EXPANDED PRINT (WANGprint: dubbel groot en vet tot het einde van de regel)
COND_AAN = "\x1b!\x04"  # EPSON CONDENSED ON zoals global5 met WANGprint (ESC ! 4 = 3 pt kleiner)
COND_UIT = "\x1b!\x00"  # EPSON CONDENSED OFF
_STUURCODES = re.compile(r"\x1b[!C].|\x1b[GH@]|[\x0e\x0f]", re.S)


def zonder_stuurcodes(r):
    """Printerstuurcodes (SO, ESC ! n, ...) weg voor het scherm of een tekstbestand."""
    return _STUURCODES.sub("", r)


class Rapport:
    """Vangt de 'printer'-uitvoer op; wordt een tekstbestand in PYTHON\\uitvoer en/of op het scherm getoond."""

    def __init__(self, naam, formulier=0, kopies=1, liggend=None, archief=None, mail_aan=""):
        """formulier/kopies/liggend = de WANGprint-argumenten van het global5-programma (/f=, /k=, /LC).
        liggend None: /LC enkel als een regel breder is dan 80 tekens."""
        self.naam = naam
        self.regels = []
        self.formulier = formulier
        self.kopies = kopies
        self.liggend = liggend
        self.mail_aan = mail_aan  # voorgesteld adres bij 6=MAIL
        self.archief = archief  # (map, naam): PDF ook bewaren in SERVER2012/<map>/PDF/<naam>.pdf

    def p(self, tekst=""):
        for r in str(tekst).split("\n"):
            self.regels.append(r.rstrip(" \t\r"))  # niet rstrip(): die wiste ook de FF van p("\f")

    def blad(self):
        self.regels.append("\f")

    def bewaar(self, ext="txt", inhoud=None):
        pad = os.path.join(config.uitvoer_map(), f"{self.naam}_{dt.datetime.now():%Y%m%d_%H%M%S}.{ext}")
        with open(pad, "w", encoding="utf-8-sig" if ext == "csv" else "utf-8", newline="\r\n") as f:
            if inhoud is not None:
                f.write(inhoud)
            else:
                f.write("\n".join(zonder_stuurcodes(r) for r in self.regels) + "\n")
        return pad


def pus(image, *waarden):
    """PRINTUSING zoals BASIC-2C wanneer er minder waarden dan velden zijn: de uitvoer stopt bij het
    eerste veld zonder waarde (de tekst ervoor wordt nog afgedrukt)."""
    uit, i, w = [], 0, list(waarden)
    for m in _VELD.finditer(image):
        uit.append(image[i:m.start()])
        if not w:
            return "".join(uit)
        uit.append(_getal(w.pop(0), m.group(0)))
        i = m.end()
    uit.append(image[i:])
    return "".join(uit)


class WangUit:
    """Printuitvoer zoals global5 ze naar PRINTER.TXT schrijft: PRINT = regel + CR/LF, HEX(0A) = enkel LF,
    HEX(0C) = nieuw blad. tekst() = het bestand byte voor byte (voor de archieven op J:),
    rapport(...) = een Rapport voor scherm/bestand/WANGprint."""

    def __init__(self):
        self.stukken = []

    def p(self, s=""):
        self.stukken.append(str(s) + "\r\n")

    def lf(self, n=1):
        self.stukken.append("\n" * n)

    def ff(self):
        self.stukken.append("\f")

    def tekst(self):
        return "".join(self.stukken)

    def leeg(self):
        return not self.stukken

    def regels(self):
        """Regels voor Rapport: een LF wordt een lege regel, FF een blad."""
        uit, cur = [], ""
        for ch in self.tekst().replace("\f\r\n", "\f"):  # PRINT HEX(0C) na tekst op dezelfde regel
            if ch == "\r":
                continue
            if ch == "\n":
                uit.append(cur)
                cur = ""
            elif ch == "\f":
                if cur:
                    uit.append(cur)
                    cur = ""
                uit.append("\f")
            else:
                cur += ch
        if cur:
            uit.append(cur)
        return uit

    def rapport(self, naam, **kw):
        rap = Rapport(naam, **kw)
        for r in self.regels():
            if r == "\f":
                rap.blad()
            else:
                rap.p(r)
        return rap

    def bewaar(self, pad):
        os.makedirs(os.path.dirname(pad), exist_ok=True)
        with open(pad, "w", encoding="cp1252", errors="replace", newline="") as f:
            f.write(self.tekst())

UITVOER = "1=SCHERM 2=TXT 3=EXCEL 4=PRINTER 5=PDF 6=MAIL"
UITVOER_KORT = "1=SCHERM 2=TXT 3=XLS 4=PRN 5=PDF 6=MAIL"  # waar maar 40 kolommen vrij zijn


def kies_uitvoer(t, rij=2, kol=30):
    """Vervangt 'KEUZE PRINTER': 1=SCHERM 2=TXT 3=EXCEL 4=PRINTER 5=PDF 6=MAIL, 0 = einde (Alain 28-12-2026).
    Het TXT- of CSV-bestand wordt meteen geopend (webversie: gedownload). Bij 3 maakt lever_af de CSV uit
    rapport.csv (rijen) als het programma die vult, anders uit de afgedrukte regels (csv_uit_regels).
    RETURN = 4 (Alain, 11-12-2026): daarna het printernummer, RETURN = de vaste printer (afdruk.standaard_printer).
    5 en 6 zijn voor de programma's ook "4": het printernummer in t.printer_nr is dan 6 (PDF) of 4 (E-MAIL)."""
    if afdruk.ALLES_PDF:
        t.printer_nr = afdruk.PREVIEW
        return 4
    b = min(50, KOL_REST(kol))
    t.at(rij, kol, b).p(UITVOER if len(UITVOER) < b else UITVOER_KORT)
    while True:
        t.at(rij + 1, kol, b)
        v = t.getal("KEUZE (0=EINDE) : ", 2, "4")
        if v in (4, 5, 6):
            nr = {5: afdruk.PREVIEW, 6: afdruk.EMAIL}.get(v) or kies_printer(t, rij + 1, kol)
            if nr is None:
                continue
            t.printer_nr = nr
            t.at(rij, kol, b).p(f"PRINTER : {afdruk.printer_naam(nr)}- /A4"[:b - 1])
            t.at(rij + 1, kol, b)
            return 4
        if v in (0, 1, 2, 3):
            namen = ["", "SCHERM", "TXT", "EXCEL"]
            t.at(rij, kol, b).p("UITVOER : " + namen[v] if v else "")
            t.at(rij + 1, kol, b)
            return v


def kies_printer(t, rij, kol):
    """Printernummer vragen; RETURN = de vaste printer van dit station voor dit programma. Controleert of de
    Windows-printer op deze PC bestaat (zoals 'wangprint printers'). 4 = E-MAIL, 6 = PDF."""
    if afdruk.ALLES_PDF:
        return afdruk.PREVIEW
    std = afdruk.standaard_printer()
    b = min(50, KOL_REST(kol))
    while True:
        t.at(rij, kol, b)
        nr = t.getal(f"PRINTERNR 1-20 (RETURN={std}, 0=TERUG) : ", 2, str(std))
        if nr in (0, "ESC"):
            return None
        tabel = afdruk.printers()
        if not isinstance(nr, int) or not 1 <= nr <= len(tabel) or not (
                tabel[nr - 1]["omschrijving"] or nr in (afdruk.PREVIEW, afdruk.EMAIL)):
            t.at(22, 0, 80).p(f"PRINTER {nr} NIET IN DE PRINTERTABEL")
            continue
        if not afdruk.beschikbaar(nr):
            t.at(22, 0, 80).p(f"{tabel[nr - 1]['windowsnaam']} NIET GEVONDEN OP {config.STATION}"[:79])
            continue
        t.at(22, 0, 80)
        return nr


def kies_druk(t, rij=22, kol=0):
    """Voor programma's die zonder vraag op de vaste printer afdrukten: 4=PRINTER (RETURN) 5=PDF 6=MAIL.
    Geeft het printernummer of None (0 = niet afdrukken)."""
    std = afdruk.standaard_printer()
    while True:
        t.at(rij, kol, KOL_REST(kol))
        v = t.getal(f"4={afdruk.printer_naam(std)[:36].strip()} 5=PDF 6=MAIL (0=EINDE) : ", 2, "4", leeg=4)
        if v in (0, "ESC"):
            return None
        if v in (4, 5, 6):
            t.at(rij, kol, KOL_REST(kol))
            return {4: std, 5: afdruk.PREVIEW, 6: afdruk.EMAIL}[v]


def kies_ander(t, rij, huidig):
    """-1=ANDERE PRINTER/PDF/MAIL: geeft het nieuwe printernummer, of het huidige bij 0 of ESC."""
    t.at(rij, 0, 80)
    v = t.getal("4=PRINTER 5=PDF 6=MAIL (0=TERUG) : ", 2, "4", leeg=4)
    if v == 5:
        return afdruk.PREVIEW
    if v == 6:
        return afdruk.EMAIL
    return (kies_printer(t, rij, 0) if v == 4 else None) or huidig


def lever_af(t, rapport, keuze, ext="txt", inhoud=None):
    """Rapport afwerken volgens de gekozen uitvoer."""
    if not rapport.regels and inhoud is None:
        druk_return(t, "NIETS AF TE DRUKKEN")
        return
    if keuze == 4:
        regels = rapport.regels if inhoud is None else inhoud.splitlines()
        nr = getattr(t, "printer_nr", None) or afdruk.standaard_printer()
        try:
            pad, _ = afdruk.druk_af(regels, nr, rapport.naam.upper(), formulier=getattr(rapport, "formulier", 0),
                                    kopies=getattr(rapport, "kopies", 1), liggend=getattr(rapport, "liggend", None),
                                    archief=getattr(rapport, "archief", None),
                                    mail_aan=getattr(rapport, "mail_aan", ""))
        except (OSError, ValueError) as e:
            druk_return(t, f"AFDRUKKEN MISLUKT: {e}"[:60])
            return
        if nr == afdruk.EMAIL:
            return  # het mailscherm meldde al of de mail vertrokken is
        naar = "" if nr == afdruk.PREVIEW else f"NAAR {afdruk.printer_naam(nr)}: "
        druk_return(t, (naar or "PDF: ")[:35] + os.path.basename(pad)[:60 - len((naar or "PDF: ")[:35])])
    elif keuze in (2, 3):
        if keuze == 3 and inhoud is None:  # 3=EXCEL: CSV met ; en decimale komma
            rijen = getattr(rapport, "csv", None)
            ext, inhoud = "csv", csv_tekst(rijen if rijen is not None else csv_uit_regels(rapport.regels))
        pad = rapport.bewaar(ext, inhoud)
        afdruk.open_bestand(pad)  # Alain 17-12: meteen openen in Kladblok / Excel (webversie: meteen downloaden)
        druk_return(t, "BEWAARD: " + pad[-52:])
    else:
        toon_tekst(t, rapport.naam.upper(), rapport.regels)


def csv_tekst(rijen):
    """Rijen -> CSV voor Excel (BE): ; als scheiding, getallen met decimale komma."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";", lineterminator="\n")
    for r in rijen:
        w.writerow([f"{x:.2f}".replace(".", ",") if isinstance(x, float) else x for x in r])
    return buf.getvalue()


_GETAL = re.compile(r"^-?[\d,]*\d(\.\d+)?-?$")


def csv_uit_regels(regels):
    """Afgedrukte regels -> rijen voor Excel. De kolommen worden gezocht zoals in een lijst met vaste breedte:
    een positie die (bijna) in alle regels leeg of ! is, scheidt twee kolommen. Bedragen als 1,234.56 worden
    getallen. Lege regels, stuurcodes en streepjeslijnen vallen weg."""
    lijnen = []
    for r in regels:
        r = zonder_stuurcodes(r).replace("\f", "").rstrip()
        if r.strip() and not set(r.strip()) <= set("-=_*! "):
            lijnen.append(r)
    if not lijnen:
        return []
    breed = max(len(r) for r in lijnen)
    vol = [0] * breed
    data = [r for r in lijnen if sum(ch.isdigit() for ch in r) >= 3] or lijnen  # de regels met cijfers
    for r in data:
        for c, ch in enumerate(r):
            if ch not in " !":
                vol[c] += 1
    grens = max(1, len(data) // 20)  # een enkele afwijkende regel mag een scheiding niet breken
    stukken, begin = [], None
    for c in range(breed + 1):
        leeg = c == breed or vol[c] < grens
        if not leeg and begin is None:
            begin = c
        elif leeg and begin is not None:
            stukken.append((begin, c))
            begin = None
    rijen = []
    for r in lijnen:
        rij = []
        for a, b in stukken:
            for v in re.split(r"!|\s{2,}", r[a:b].strip(" !")):
                rij.append(_als_getal(v.strip()))
        while rij and rij[-1] == "":
            rij.pop()
        rijen.append(rij)
    return rijen


def _als_getal(v):
    if _GETAL.match(v) and any(c.isdigit() for c in v):
        neg = v.startswith("-") or v.endswith("-")
        w = v.strip("-").replace(",", "")
        try:
            x = float(w) if "." in w else int(w)
            return -x if neg else x
        except ValueError:
            pass
    return v


def toon_tekst(t, kop, regels, per_blad=20):
    """Schermpager: ^ = vorige pag / RETURN = volgende / > en < = opzij schuiven / 0 = einde."""
    regels = [zonder_stuurcodes(r) for r in regels if r != "\f"]
    blad, opzij = 0, 0
    n = max(1, (len(regels) + per_blad - 1) // per_blad)
    while True:
        t.cls()
        t.at(0, 0).omgekeerd(True).p(f" {kop} "[:60].ljust(60) + f"BLZ {blad + 1}/{n}".rjust(19))
        t.omgekeerd(False)
        for i, r in enumerate(regels[blad * per_blad:(blad + 1) * per_blad]):
            t.at(1 + i, 0).p(r[opzij:opzij + 80])
        t.at(22, 0, 80)
        t.box(1, 2, 22, 0)
        t.at(22, 1).p("^ = VORIGE PAG / RETURN=VOLGENDE / > < = OPZIJ (0=EINDE) : ")
        v = t.invoer(None, 3)
        if v == "0" or v == "ESC":
            return
        if v == "^" or v == "PGUP":
            blad = max(0, blad - 1)
        elif v == ">":
            opzij += 40
        elif v == "<":
            opzij = max(0, opzij - 40)
        elif blad + 1 < n:
            blad += 1
        else:
            return


# ------------------------------------------------------------------ lijstnamen vragen
def controle_lijstnaam(t, data, naam, rij=21):
    """CONTROLE OP LIJSTNAAM: bestaat de lijst in LIJSTEN?"""
    t.at(rij, 10, 69)
    if naam in data.lijstnamen() and naam not in (".", "9999"):
        return True
    t.at(rij, 10).p(f"LIJST {naam} NIET IN GEBRUIK ")
    return False


def vraag_lijsten(t, data, rij=16, kol=5):
    """'LIJSTEN PER GROEP=2 / AFZONDERLIJK(MAX20)=1 / EINDE=0' en de lijstnamen.
    Geeft een lijst namen terug, of None voor EINDE."""
    namen_all = [n for n in data.lijstnamen() if n not in (".", "", "9999")]
    while True:
        t.at(rij, 0, 80 * 6)
        t.at(rij, kol)
        a1 = t.getal("LIJSTEN PER GROEP=2 / AFZONDERLIJK(MAX20)=1 / EINDE=0 : ", 2, "2")
        if a1 == 0 or a1 == "ESC":
            return None
        if a1 == 1:
            t.at(rij + 2, kol, 240).p("NAMEN LIJST(MAX 20) : ")
            namen = []
            i = 0
            while i < 20:
                r, k = rij + 3 + i // 10, (i % 10) * 8 + 1
                t.at(r, k)
                n = t.invoer(None, 4)
                if n in (".", "0", "", "ESC"):
                    break
                n = n.upper().zfill(4) if n.isdigit() else n.upper()
                t.at(r, k, 7).p(n)
                if controle_lijstnaam(t, data, n):
                    namen.append(n)
                    i += 1
            if namen:
                return namen
        elif a1 == 2:
            t.at(rij + 2, kol, 240).p("EERSTE EN LAATSTE LIJST : ")
            while True:
                t.at(rij + 2, kol + 30)
                n1 = t.invoer(None, 4)
                if n1 in (".", "0", "", "ESC"):
                    break
                n1 = n1.upper().zfill(4) if n1.isdigit() else n1.upper()
                if not controle_lijstnaam(t, data, n1):
                    continue
                t.at(rij + 2, kol + 40)
                n2 = t.invoer(None, 4)
                if n2 in (".", "0", "", "ESC"):
                    continue
                n2 = n2.upper().zfill(4) if n2.isdigit() else n2.upper()
                if n2 < n1 or not controle_lijstnaam(t, data, n2):
                    continue
                return [n for n in namen_all if n1 <= n <= n2]


def normaliseer_lijst(n):
    n = n.strip().upper()
    return n.zfill(4) if n.isdigit() else n
