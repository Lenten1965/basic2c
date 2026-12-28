"""
menu.py - de menu's van global5 in Python: MENU.TZA (startmenu), hoofdmenu MENU.MN en de submenu's
MENU.BH (boekhouding), MENU.AF (hulpmenu boekhouding), MENU.ST (stockbeheer), MENU.PS (personeel),
MENU.AL (Alain), MENU.DP (depagas), MENU.JO (Johan).

Elk menu = zelfde scherm als in de BASIC-bron (D52): kader rond de kopregel, 2 x 20 items uit PROGR.xx,
"GEWENSTE JOB?" op rij 22. n.m = item m uit het menu op plaats n van PROGR.MN (zoals regel 490-570).
Een programma wordt gestart via PROG_MODULE (naam van het Wang-programma -> wang/taken/<module>.py).
"""
import datetime as dt
import os
import re
import traceback

from . import afdruk, config
from .data import Gelijktijdig, data
from .gemeen import bron_balk, druk_return
from .menulijsten import PROGR_AF, PROGR_AL, PROGR_BH, PROGR_DP, PROGR_JO, PROGR_PS, PROGR_ST
from .scherm import Afgebroken

# PROG.TZA op D52 (CAT\MENUINHOUD2.TXT, menunummer 24)
PROG_TZA = [
    ("PRIJSLS2", "PRIJSLIJSTEN"), ("STOCKLS0", "STOCKLIJSTEN"), ("LIJSTIN0", "INBR NIEUWE LIJSTEN"),
    ("WIJSTLI3", "WIJZIGEN PRIJSLIJSTEN"), (".", "."), ("ZKART0", "CONSULTEREN ARTIKELS"),
    ("LIJSTCD0", "LIJSTNAMEN"), ("KLIJALF", "KLANTLIJST"), ("SPLIJST0", "STOCKLIJSTEN SPEC."),
    ("PAKKU", "RAMEN VERMOGENS VERWARM"), ("MOTOR", "MOTOR BEREKENEN"), ("VRIJART0", "VRIJMAKEN ARTIKELS"),
    ("ZOEKKL5", "ZOEKEN VAN KLIENTEN"), ("ZOEKLEV", "OPZOEKEN LEVERANCIERS"), ("BNLEVC5", "MAKEN LEVERINGSBONS"),
    ("BONCOPY0", "DUBBELS VAN BONS"), ("CONLBN6", "CONSULTEREN LEV.BON"), ("BESTELB6", "BESTELBRIEF"),
    ("COPBEST6", "COPY BESTELBRIEF"), ("INBKBST7", "AUTOM. INBK BESTEL"), ("ENDART0", "VERPLAATSEN ARTIKELS"),
    ("LOOKFAC4", "STAT UITG FACT"), ("KASVERK0", "UITPRINTEN KASVERKOPEN"), ("WIJCHEQ0", "INBR & WIJZ CHEQUE'S"),
    ("CHEQKAS0", "KASBOEK"), ("LIJCH0", "LIJST WIJZIGINGEN"), ("INVERKGR", "VOORTVERKOPERS"),
    ("FILEART1", "VERWERKEN PRIJSLIJSTEN"), ("GBFLOPP1", "LEZEN WINDOWSFILES"), ("ZOEKWON", "OPZOEKEN WONINGEN"),
    ("ZOEKKL08", "OPZOEKEN BONS BIJ KLANT"), ("LOOKFACT", "ZOEKEN TYPENR IN FACT HIST"),
    ("HISTOST0", "ZOEKEN TYPENR IN ART HIST"), ("WERKBN05", "WERKBONS ING. & VERBET."),
    ("LSTWRKB2", "UITPRINTEN WERKBONS"), (".", "."), ("CORWRKB0", "ALLES VERBETEREN WERKBONS"),
    ("OFFERTES", "OFFERTE BONS"), ("ZKART4", "CONSULT. ARTIKELS(SPEC.)"), ("MENU.MN", "HOOFDMENU"),
]


# PROGR.MN op D52 (CAT\MENUINHOUD.TXT, menunummer 20): het hoofdmenu MENU.MN ("M E N U 'S")
PROGR_MN = [("MENU.BH", "MENU BOEKHOUDING"), ("MENU.HC", "MENU HUUR EN CONTRACTEN"), ("MENU.ST", "MENU STOCKBEHEER")]     + [("DOCMAIL", "BONS EN FACTUREN MAILEN"), ("DOCPEPPOL", "FACTUUR VERSTUREN PEPPOL")] + [(".", ".")] * 4 + [("MENU.PS", "MENU PERSONEEL")] + [(".", ".")] * 3     + [("DATUMBH", "INGEVEN DATUM BOEKHOUDING"), ("DATUMIN", "INGEVEN DATUM SUBMENUS"), (".", "."),
       ("FREEPRNT", "INGEVEN PRINTERS"), ("TERMINAL", "INGEVEN TERMINALS"), (".", "."), (".", "."),
       ("MENU.DP", "MENU DEPAGAS"), (".", "."), (".", "."), (".", "."), ("MENU.TZA", "MENU TOONZAAL ALAIN"),
       (".", "."), (".", "."), (".", "."), ("MENU.JO", "MENU JOHAN"), (".", "."), ("MENU.AL", "MENU ALAIN"),
       (".", "."), ("MENU.ATW", "MENU ATELIER WIT"), (".", "."), ("CL-B2C", "Data-backup naar BASIC2C")] \
    + [(".", ".")] * 4 + [("MENUS", "HOOFDMENU")]


# Wang-programma -> Python-module in wang/taken
PROG_MODULE = {
    "DOCMAIL": "docmail", "DOCPEPPOL": "docpeppol", "PRIJSLS2": "prijslijst", "DATUMBH": "datumbh", "DATUMIN": "datumin", "UITFCBTY": "uitfcbty", "TOEDEPA": "toedepa", "ARTIDEM0": "artidem0", "STOCKLS0": "stocklijst", "LIJSTIN0": "lijstin", "WIJSTLI3": "wijstli",
    "ZKART0": "zkart", "LIJSTCD0": "lijstcd", "KLIJALF": "klijalf", "SPLIJST0": "splijst", "PAKKU": "pakku",
    "MOTOR": "motor", "ZOEKKL5": "zoekkl5", "ZOEKLEV": "zoeklev", "BNLEVC5": "bnlevc5", "BONCOPY0": "boncopy0",
    "CONLBN6": "conlbn6", "LOOKFAC4": "lookfac4", "KASVERK0": "kasverk0", "LIJCH0": "lijch0",
    "ZOEKWON": "zoekwon", "ZOEKKL08": "zoekkl08", "LOOKFACT": "lookfact", "HISTOST0": "histost0",
    "VRIJART0": "vrijart0", "CHEQKAS0": "cheqkas0", "BESTELB6": "bestelb6", "COPBEST6": "copbest6",
    "INBKBST7": "inbkbst7", "ENDART0": "endart0", "INVERKGR": "inverkgr", "FILEART1": "fileart1",
    "GBFLOPP1": "gbflopp1", "OFFERTES": "offertes", "ZKART4": "zkart4",
    "LEVALFA": "levalfa", "LEVFICH": "levfich", "LEVSTAAT": "levstaat",
    "KLFICHE": "klfiche", "KLISTAAT": "klistaat", "RECLVER": "reclver", "ONKFICH": "onkfich", "INKFAKBK": "inkfakbk", "UFAKBOEK": "ufakboek", "FINDBK": "findbk", "UITREKS5": "uitreks5", "VERFICHE": "verfiche", "SPLGOEDY": "splgoedy", "BTWAAN4": "btwaan4", "LEVINWI": "levinwi", "BETONKY": "betonky", "ONKSTINY": "onkstiny", "INFABETY": "infabety", "UITFCBT0": "uitfcbt0", "BETINKY1": "betinky1", "BETBRFY1": "betbrfy1", "KLIFAK5": "klifak5", "FAKTMND3": "faktmnd3", "FACTBON1": "factbon1", "NEWFLOP5": "newflop5", "FCTMAIL1": "fctmail1", "INKFCT1": "inkfct1", "KLIWIJS1": "kliwijs1", "VERBET": "verbet", "FINVERE": "finvere", "INVEST": "invest", "INVESTLI": "investli", "KASBH0": "kasbh0", "PREAFSL": "preafsl", "SLUITAFN": "sluitafn", "ADRESIN": "adresin", "TEKSTIN": "tekstin", "PUBBRIEF": "pubbrief", "E-FACT2": "efact2", "AANMAIL": "aanmail", "FCTPDF": "fctpdf", "AANPDF": "aanpdf", "BTWIDEM": "btwidem", "LISTKL1": "listkl1", "MISTERC1": "misterc1", "MCFILE1": "mcfile1", "PAYDISK5": "paydisk5", "NSTOCK0": "nstock0", "HAALDEPA": "haaldepa", "ARTHAAL7": "arthaal7", "PRSETIK0": "prsetik0", "CONTROL0": "control0", "BELAST0": "belast0", "JRREST": "jrrest", "INKSTAT": "inkstat", "OMZWINS0": "omzwins0", "STOCKEND": "stockend", "ONVERKB": "onverkb", "INVENT0": "invent0", "BTWLIST1": "btwlist1", "LOOKFAC3": "lookfac3", "FILEWIJ0": "filewij0", "LKFACPST": "lkfacpst", "LOOKFCT": "lookfact", "PERSFORM": "persform", "APERSINB": "apersinb", "PERSBETA": "persbeta", "APERSVER": "apersver", "HAALLEV": "haallev", "HAALKLI1": "haalkli1",
}

# Niet meer in gebruik volgens Alain: niet omgezet (werkbons, verhuur, onderhoud, herstellingen, cheques, contracten)
NIET_GEBRUIKT = {"WERKBN05", "LSTWRKB2", "CORWRKB0", "FACTWRK3", "FAKTHR", "FAKCONT1", "WIJCHEQ0",
                 "WISSELS0", "CONSTUK0", "WRKSTAT0", "WERKST2", "WERKST3", "WERKST4",
                 # Alain 13-12-2026: voorlopig niet gebruikt (facturen wissen/hernummeren, verwarming)
                 "UITINK", "PRIJSOF", "PRINTOFF", "PRVLAKK", "PRIJSAKK", "DEFDEVN7",
                 "PAYDISK3",  # Alain 14-12-2026: betaalopdrachten sociaal bureau (2002), niet gebruikt
                 "TOEDEPA"}  # 22-12-2026: stopt ook in global5 met TE VEEL GEGEVENS (anomalie 120), taken/toedepa.py bestaat

# MENU.JO (Johan): gereedschap van de programmeur, zonder nut in Python (Alain 22-12-2026, "doe maar verder")
NIET_VAN_TOEPASSING = {
    "INDEXNM", "LISTHEX", "LSTPROG", "UNSCRA", "MOVEDADC", "MOVEALL", "MAPPEN",  # Wang-systeem / mappen op J:
    "MAILDISK", "NEWART0", "PRSDISK0", "CHEQDISK", "ARTTEXT2", "UITREKS4",  # diskettes, oude structuren
    "LINKFCTA", "LINKUITA",  # oude facturenstructuur D12/D13
    "STANDAR0", "POSTCDS", "POSTCD",  # sjabloon / onaf
    "LINKBON8", "LOOKBON0", "SERVICE", "HERSTEL2",  # werkbons en herstellingen
    "LOOKBON1", "NOTFOUN0", "ARTNEW1", "ARTHAAL6", "PRNFILE",  # oude bonzone D1C, oude stocklijst D92, '0000', PRINTER.TXT
}


class Menu:
    """Een global5-menu. nul/veertig: wat 0 en 40 doen ("MN", "BH", ... = ander menu, None = einde)."""

    def __init__(self, code, titel, items, nul, veertig, datum_als_getal=False):
        self.code, self.titel, self.items = code, titel, items
        self.nul, self.veertig, self.datum_als_getal = nul, veertig, datum_als_getal


MENUS = {
    "TZA": Menu("TZA", " M E N U   TOONZAAL     ALAIN   D52  ", PROG_TZA, None, "MN"),
    "MN": Menu("MN", " ALAIN           M E N U 'S    D52  ", PROGR_MN, None, None),
    "BH": Menu("BH", "  B O E K H O U D I N G    ALAIN  D52 ", PROGR_BH, "MN", "AF"),
    "AF": Menu("AF", " ALAIN - H U L P M E N U   BOEKHOUDING -D52   ", PROGR_AF, "BH", "BH"),
    "ST": Menu("ST", "  S T O C K B E H E E R     ALAIN  D52  ", PROGR_ST, "MN", "MN"),
    "PS": Menu("PS", " M E N U    ----  P E R S O N E E L   D52", PROGR_PS, "MN", "MN", datum_als_getal=True),
    "AL": Menu("AL", "      M E N U   - ALAIN -   D52  ", PROGR_AL, "MN", "MN"),
    "DP": Menu("DP", " M E N U   D E P A G A S    D52", PROGR_DP, None, "MN"),
    "JO": Menu("JO", " P R O G R A M M A -----  M E N U  D52 ", PROGR_JO, "MN", "MN"),
}
# MENU.xx-programma -> menucode
MENU_CODE = {f"MENU.{c}": c for c in MENUS} | {"MENUS": None}


def _taak(naam):
    import importlib
    mod = PROG_MODULE.get(naam)
    if mod is None:
        return None
    try:
        return importlib.import_module(f".taken.{mod}", __package__).start
    except ModuleNotFoundError:
        return None


def _balk(t, d):
    if d.heeft_werkkopie():
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE AANWEZIG (PYTHON\\werkkopie) - de Wang-platters blijven ongewijzigd ")
        t.omgekeerd(False)
    else:
        bron_balk(t, d)


def scherm(t, d, m):
    t.cls()
    t.at(0, 0).box(1, 79).p(m.titel)
    if m.datum_als_getal:  # MENU.PS: PRINT D1 (getal DDMMJJ)
        t.at(0, 50).p(int(d.datum.strftime("%d%m%y")))
    else:
        t.at(0, 50).p(d.datum.strftime("%d/%m/%y"))
    if m.code == "AF":
        t.at(0, 65).p("TERM: ", config.station()["terminal"])
    else:
        t.at(0, 65).p("TERM: ", config.station()["terminal"], "  PY")
    t.at(2, 0).box(20, 79)
    for i in range(1, 21):
        t.at(1 + i, 2).p(i, " = ", m.items[i - 1][1])
        t.at(1 + i, 40).p(i + 20, " = ", m.items[i + 19][1])
    _balk(t, d)


def hoofd(t):
    afdruk.TERMINAL = t  # PDF mailen vraagt adres en tekst op dit scherm
    t.cls()
    t.at(10, 10).p("EVEN GEDULD - GEGEVENS OPENEN (ALLEEN LEZEN)")
    try:
        d = data()
    except Exception as e:  # noqa: BLE001
        t.at(12, 10).p("FOUT: " + str(e)[:60])
        t.at(14, 10).invoer("DRUK RETURN : ", 2)
        return
    d.datum = dt.date.today()
    from . import artindex
    artindex.op_achtergrond()  # zoekindex voor taak 6 alvast laden/opbouwen
    # startmenu per terminal (global5: elke terminal start in zijn eigen menu, bv. terminal 2 -> MENU.TZA)
    code = MENU_CODE.get(config.startmenu()) or "MN"
    while code is not None:
        code = menu(t, d, MENUS[code])


def _ander_menu(naam):
    """Code van een omgezet menu, of False als `naam` geen omgezet menu is."""
    return MENU_CODE.get(naam, False)


def menu(t, d, m):
    """Een menu tonen en jobs starten. Geeft de code van het volgende menu terug (None = einde)."""
    while True:
        scherm(t, d, m)
        t.at(22, 0, 79)
        j1 = (t.cijfer_invoer("GEWENSTE JOB? ", 6, "") if hasattr(t, "cijfer_invoer")
              else t.input("GEWENSTE JOB", 6, "")).strip()
        if j1 == "ESC":
            continue
        try:
            j = float(j1) if j1 else 0
        except ValueError:
            continue
        if j < 0 or j > 99:
            continue
        if j == 99:
            druk_return(t, f"AANPASSEN VAN {'PROG' if m.code == 'TZA' else 'PROGR'}.{m.code} KAN ALLEEN OP DE WANG", 22, 0)
            continue
        if int(j) > 40:
            continue
        if j == 0:
            return m.nul
        if j == 40 and m.code != "MN":
            return m.veertig
        if j == 40:
            return None
        if j != int(j):
            # n.m = item m uit het menu op plaats n van PROGR.MN
            hoofd_nr, _, sub = j1.partition(".")
            sub_menu = _ander_menu(PROGR_MN[int(hoofd_nr) - 1][0]) if 1 <= int(hoofd_nr) <= 40 else False
            if sub_menu and sub.isdigit() and 1 <= int(sub) <= 40:
                volgend = _start(t, d, MENUS[sub_menu].items[int(sub) - 1])
                if volgend is not False:
                    return volgend
                if m.code == "MN":
                    return sub_menu  # MENU.MN laadt het programma; dat keert terug naar zijn eigen menu
            else:
                druk_return(t, "ITEM UIT ANDER MENU: NOG NIET IN DEZE VERSIE", 22, 0)
            continue
        volgend = _start(t, d, m.items[int(j) - 1])
        if volgend is not False:
            return volgend


_TOETS_RE = re.compile(r"""["']F(1[0-2]|[1-9])["']|\bF(1[0-2]|[1-9])=|["'](PGUP|PGDN)["']""")
_IMPORT_RE = re.compile(r"from \.(\w+) import|from \. import ([\w, ]+)")


def gebruikte_toetsen(f):
    """De functietoetsen (F1..F12, PGUP, PGDN) die het programma van f echt gebruikt: letterlijk in zijn bron of
    in de taken-modules die het importeert. De webversie toont enkel die knoppen (Alain 24-12-2026)."""
    import importlib
    gezien, toetsen = set(), set()
    te_doen = [getattr(f, "__module__", "")]
    while te_doen:
        naam = te_doen.pop()
        if not naam.startswith(__package__ + ".taken") or naam in gezien:
            continue
        gezien.add(naam)
        try:
            bron = open(importlib.import_module(naam).__file__, encoding="utf-8", errors="replace").read()
        except (ImportError, OSError, TypeError):
            continue
        for m in _TOETS_RE.finditer(bron):
            toetsen.add("F" + (m.group(1) or m.group(2)) if not m.group(3) else m.group(3))
        for m in _IMPORT_RE.finditer(bron):
            for x in (m.group(1) or m.group(2)).split(","):
                if x.split():
                    te_doen.append(f"{__package__}.taken.{x.split()[0]}")
    return toetsen


def _start(t, d, item):
    """Start een menu-item. Geeft een menucode (of None = einde) terug als het item een menu is, anders False."""
    naam, oms = item
    if naam == ".":
        t.at(22, 25).p("GEKOZEN NUMMER IS NOG VRIJ (DRUK RETURN)")
        t.invoer(None, 2)
        return False
    if naam.startswith("MENU"):
        code = _ander_menu(naam)
        if code is False:
            druk_return(t, f"{naam} ({oms}) IS NOG NIET OMGEZET NAAR PYTHON"[:70], 22, 0)
            return False
        return code
    if naam == "CL-B2C":
        druk_return(t, "DATA-BACKUP NAAR BASIC2C WERKT ENKEL IN GLOBAL5", 22, 0)
        return False
    if naam in ("FREEPRNT", "TERMINAL"):  # multi user: printers en terminals (startmenu, printer) - taken/terminal.py
        from .taken import terminal
        f = terminal.printers if naam == "FREEPRNT" else terminal.terminals
    else:
        f = None
    if naam in NIET_GEBRUIKT:
        druk_return(t, f"{naam} WORDT NIET MEER GEBRUIKT - NIET OMGEZET", 22, 0)
        return False
    if naam in NIET_VAN_TOEPASSING:
        druk_return(t, f"{naam} IS NIET VAN TOEPASSING IN PYTHON - NIET OMGEZET", 22, 0)
        return False
    f = f or _taak(naam)
    if f is None:
        druk_return(t, f"{naam} IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
        return False
    afdruk.PROGRAMMA = naam  # bepaalt de standaardprinter (standaardprinters.py)
    try:
        t.ftoetsen = gebruikte_toetsen(f)
        t.vuil = True
        f(t, d)
    except Afgebroken:
        raise
    except Gelijktijdig as e:
        t.hl(False).omgekeerd(False)
        druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
    except Exception as e:  # noqa: BLE001
        with open(os.path.join(config.uitvoer_map(), "fouten.log"), "a", encoding="utf-8") as fl:
            fl.write(f"--- {dt.datetime.now():%Y-%m-%d %H:%M:%S} {naam}\n{traceback.format_exc()}\n")
        t.hl(False).omgekeerd(False)
        druk_return(t, f"FOUT IN {naam}: {type(e).__name__} (zie uitvoer\\fouten.log)", 22, 0)
    finally:
        t.ftoetsen = set()  # terug in het menu: geen functietoetsen
        t.vuil = True
    return False
