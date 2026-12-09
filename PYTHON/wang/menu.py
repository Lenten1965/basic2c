"""
menu.py - MENU.TZA ("MENU TOONZAAL - ALAIN", D11 & D52, 17/09/84) in Python.

Zelfde scherm als regel 370-390 van MENU.TZA: kader rond de kopregel, 2 x 20 menu-items uit PROG.TZA,
"GEWENSTE JOB?" op rij 22. 0 = EINDE. Items 1-9 zijn omgezet; de andere tonen een melding.
"""
import datetime as dt
import os
import traceback

from . import config
from .data import Gelijktijdig, data
from .gemeen import bron_balk, druk_return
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
PROGR_MN = [("MENU.BH", "MENU BOEKHOUDING"), ("MENU.HC", "MENU HUUR EN CONTRACTEN"), ("MENU.ST", "MENU STOCKBEHEER")]     + [(".", ".")] * 6 + [("MENU.PS", "MENU PERSONEEL")] + [(".", ".")] * 3     + [("DATUMBH", "INGEVEN DATUM BOEKHOUDING"), ("DATUMIN", "INGEVEN DATUM SUBMENUS"), (".", "."),
       ("FREEPRNT", "INGEVEN PRINTERS"), ("TERMINAL", "INGEVEN TERMINALS"), (".", "."), (".", "."),
       ("MENU.DP", "MENU DEPAGAS"), (".", "."), (".", "."), (".", "."), ("MENU.TZA", "MENU TOONZAAL ALAIN"),
       (".", "."), (".", "."), (".", "."), ("MENU.JO", "MENU JOHAN"), (".", "."), ("MENU.AL", "MENU ALAIN"),
       (".", "."), ("MENU.ATW", "MENU ATELIER WIT"), (".", "."), ("CL-B2C", "Data-backup naar BASIC2C")] \
    + [(".", ".")] * 4 + [("MENUS", "HOOFDMENU")]
TZA_NR = 25  # plaats van MENU.TZA in PROGR.MN


def _taak(nr):
    import importlib
    mod = {1: "prijslijst", 2: "stocklijst", 3: "lijstin", 4: "wijstli",
           6: "zkart", 7: "lijstcd", 8: "klijalf", 9: "splijst", 10: "pakku", 11: "motor", 13: "zoekkl5", 14: "zoeklev", 15: "bnlevc5", 16: "boncopy0", 17: "conlbn6", 22: "lookfac4", 23: "kasverk0", 26: "lijch0", 30: "zoekwon", 31: "zoekkl08", 32: "lookfact", 33: "histost0", 12: "vrijart0", 25: "cheqkas0", 18: "bestelb6", 19: "copbest6", 20: "inbkbst7", 21: "endart0", 27: "inverkgr", 28: "fileart1", 29: "gbflopp1", 38: "offertes", 39: "zkart4"}.get(nr)
    if mod is None:
        return None
    try:
        return importlib.import_module(f".taken.{mod}", __package__).start
    except ModuleNotFoundError:
        return None


def scherm_menu(t, d):
    t.cls()
    datum = d.datum.strftime("%d/%m/%y")
    t.at(0, 0).box(1, 79).p(" M E N U   TOONZAAL     ALAIN   D52  ")
    t.at(0, 50).p(datum)
    t.at(0, 65).p("TERM: ", config.station()["terminal"], "  PY")
    t.at(2, 0).box(20, 79)
    for i in range(1, 21):
        t.at(1 + i, 2).p(i, " = ", PROG_TZA[i - 1][1])
        t.at(1 + i, 40).p(i + 20, " = ", PROG_TZA[i + 19][1])
    _balk(t, d)


def _balk(t, d):
    if d.heeft_werkkopie():
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE AANWEZIG (PYTHON\\werkkopie) - de Wang-platters blijven ongewijzigd ")
        t.omgekeerd(False)
    else:
        bron_balk(t, d)


def hoofd(t):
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
    keuze = "TZA" if config.startmenu() == "MENU.TZA" else "MN"
    while keuze:
        keuze = menu_tza(t, d) if keuze == "TZA" else menu_mn(t, d)


def scherm_mn(t, d):
    t.cls()
    t.at(0, 0).box(1, 79).p(" ALAIN           M E N U 'S    D52  ")
    t.at(0, 50).p(d.datum.strftime("%d/%m/%y"))
    t.at(0, 65).p("TERM: ", config.station()["terminal"], "  PY")
    t.at(2, 0).box(20, 79)
    for i in range(1, 21):
        t.at(1 + i, 2).p(i, " = ", PROGR_MN[i - 1][1])
        t.at(1 + i, 40).p(i + 20, " = ", PROGR_MN[i + 19][1])
    _balk(t, d)


def menu_mn(t, d):
    """MENU.MN: 0 = einde, 25 = MENU.TZA, 25.n = item n uit MENU.TZA, 17 = printers, 18 = terminals;
    andere menu's nog niet omgezet."""
    while True:
        scherm_mn(t, d)
        t.at(22, 0, 79)
        j1 = t.input("GEWENSTE JOB", 6, "").strip()
        if j1 == "ESC":
            continue
        try:
            j = float(j1) if j1 else 0
        except ValueError:
            continue
        if j < 0 or j > 40:
            if j == 99:
                druk_return(t, "AANPASSEN VAN PROGR.MN KAN ALLEEN OP DE WANG", 22, 0)
            continue
        if j == 0:
            return None
        if j == 40:
            continue
        i = int(j)
        naam, oms = PROGR_MN[i - 1]
        if naam == ".":
            t.at(22, 25).p("GEKOZEN NUMMER IS NOG VRIJ (DRUK RETURN)")
            t.invoer(None, 2)
            continue
        if i == TZA_NR:
            sub = j1.partition(".")[2]
            if sub.isdigit() and 1 <= int(sub) <= 39:
                _start_taak(t, d, int(sub))
            return "TZA"
        if naam in ("FREEPRNT", "TERMINAL"):
            from .taken import terminal
            try:
                (terminal.printers if naam == "FREEPRNT" else terminal.terminals)(t, d)
            except Afgebroken:
                raise
            except Exception as e:  # noqa: BLE001
                druk_return(t, f"FOUT IN {naam}: {type(e).__name__}: {e}"[:70], 22, 0)
            continue
        if naam == "CL-B2C":
            druk_return(t, "DATA-BACKUP NAAR BASIC2C WERKT ENKEL IN GLOBAL5", 22, 0)
            continue
        druk_return(t, f"{naam} ({oms}) IS NOG NIET OMGEZET NAAR PYTHON"[:70], 22, 0)


def menu_tza(t, d):
    """MENU.TZA. Geeft "MN" terug bij 40 (hoofdmenu), None bij 0 (einde)."""
    while True:
        scherm_menu(t, d)
        t.at(22, 0, 79)
        j1 = t.input("GEWENSTE JOB", 6, "")
        j1 = j1.strip()
        if j1 in ("ESC",):
            continue
        try:
            j = float(j1) if j1 else 0
        except ValueError:
            continue
        if j < 0 or j > 99:
            continue
        if j == 0:
            return None
        if j == 99:
            druk_return(t, "AANPASSEN VAN PROG.TZA KAN ALLEEN OP DE WANG", 22, 0)
            continue
        if j > 40:
            continue
        if j == 40:
            return "MN"
        if j != int(j):
            # n.m = item m uit het menu op plaats n van PROGR.MN
            hoofd_nr, _, sub = j1.partition(".")
            if int(hoofd_nr) == TZA_NR and sub.isdigit() and 1 <= int(sub) <= 39:
                _start_taak(t, d, int(sub))
            else:
                druk_return(t, "ITEM UIT ANDER MENU: NOG NIET IN DEZE VERSIE", 22, 0)
            continue
        _start_taak(t, d, int(j))


def _start_taak(t, d, j):
    if True:
        naam, oms = PROG_TZA[j - 1]
        if naam == ".":
            t.at(22, 25).p("GEKOZEN NUMMER IS NOG VRIJ (DRUK RETURN)")
            t.invoer(None, 2)
            return
        f = _taak(j)
        if f is None:
            druk_return(t, f"{naam} IS NOG NIET OMGEZET NAAR PYTHON", 22, 0)
            return
        try:
            f(t, d)
        except Afgebroken:
            raise
        except Gelijktijdig as e:
            t.hl(False).omgekeerd(False)
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 22, 0)
        except Exception as e:  # noqa: BLE001
            with open(os.path.join(config.uitvoer_map(), "fouten.log"), "a", encoding="utf-8") as fl:
                fl.write(f"--- {dt.datetime.now():%Y-%m-%d %H:%M:%S} job {j} {naam}\n{traceback.format_exc()}\n")
            t.hl(False).omgekeerd(False)
            druk_return(t, f"FOUT IN {naam}: {type(e).__name__} (zie uitvoer\\fouten.log)", 22, 0)
