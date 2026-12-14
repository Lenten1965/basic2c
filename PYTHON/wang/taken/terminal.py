"""
TERMINAL ("INGEVEN TERMINALS", MENU.MN 18) en FREEPRNT ("INGEVEN PRINTERS", MENU.MN 17) - multi user.

Op de Wang krijgt elke terminal een nummer (#TERM), een startmenu en een standaardprinter (PN01).
Hier (zie wang/config.py):
  * <data_map>\\terminals.json   GEDEELD: per terminalnummer {"menu": "MENU.TZA", "printer": 3,
                                 "pdf_test": false}  (false = echt afdrukken, true/ontbreekt = PDF)
  * <data_map>\\stations\\<PC>.json  PER PC: "terminal" en eventueel een eigen "printer"/"menu"/"pdf_test"
    (wint van de terminaltabel).
De Wang-programma's TERMINAL en FREEPRNT zelf zijn niet beschikbaar; deze schermen zijn een vereenvoudigde
versie die enkel de Python-instellingen bijhoudt (de Wang wordt niet aangeraakt).
"""
from .. import afdruk, config, sloten
from ..gemeen import druk_return


def _kop(t, tekst):
    t.cls()
    t.at(0, 0).box(1, 79).p(f" {tekst} ")
    t.at(0, 65).p("TERM: ", config.station()["terminal"], "  PY")


def _menu_kort(m):
    return str(m or "-").upper().replace("MENU.", "")[:4]


def _afdruk_kort(e):
    """ECHT of PDF voor een regel van de terminaltabel (ontbreekt = PDF, de veilige standaard)."""
    return "ECHT" if e and e.get("pdf_test") is False else "PDF"


def _scherm_terminals(t):
    _kop(t, "INGEVEN TERMINALS (PYTHON)")
    st, eigen = config.station(), config.station_bestand()
    t.at(2, 2).p(f"DIT STATION : {config.STATION}")
    t.at(3, 2).p(f"TERMINAL {st['terminal']}   STARTMENU {config.startmenu()}   PRINTER {st['printer']}"
                 f"{' (EIGEN)' if 'printer' in eigen else ''}   "
                 f"{'PDF' if st.get('pdf_test') else 'ECHT AFDRUKKEN'}{' (EIGEN)' if 'pdf_test' in eigen else ''}")
    t.at(4, 2).p(f"GEDEELDE DATAMAP : {config.DATA_MAP}"[:77])
    tab = config.terminals()
    t.at(6, 2).p("TERM MENU PRINTER AFDRUK").at(6, 40).p("TERM MENU PRINTER AFDRUK")
    for i in range(1, 21):
        r, k = (6 + i, 2) if i <= 10 else (i - 4, 40)
        e = tab.get(i)
        t.at(r, k).p(f"{i:>4} {_menu_kort(e.get('menu')) if e else '-':<4} {e.get('printer', '-') if e else '-':>7} "
                     f"{_afdruk_kort(e) if e else '-':<4}")
    t.at(18, 2).p("1 = TERMINALNUMMER VAN DIT STATION   2 = TERMINAL IN DE TABEL WIJZIGEN")
    t.at(19, 2).p("3 = EIGEN PRINTER VAN DIT STATION    4 = EIGEN AFDRUK (PDF/ECHT)  0 = EINDE")


def _vraag_menu(t, rij, huidig):
    keuzes = {1: "MENU.TZA", 2: "MENU.MN", 3: "MENU.BH", 4: "MENU.ST", 5: "MENU.PS", 6: "MENU.AL"}
    t.at(rij, 2, 77)
    m = t.getal(f"STARTMENU 1=TZA 2=MN 3=BH 4=ST 5=PS 6=AL (RETURN={_menu_kort(huidig)}) : ", 2, "", leeg=0)
    return keuzes.get(m, huidig)


def _vraag_printer(t, rij, huidig, nul_tekst="GEEN"):
    t.at(rij, 2, 77)
    nr = t.getal(f"PRINTERNR 1-20 (0={nul_tekst}, RETURN={huidig}) : ", 2, "", leeg=huidig)
    if nr == "ESC" or not isinstance(nr, int) or not 0 <= nr <= 20:
        return huidig
    return nr


def _vraag_afdruk(t, rij, huidig, leeg_tekst=None):
    """1 = PDF (elke afdruk als PDF op het scherm), 2 = ECHT (naar de Windows-printer).
    Geeft True (PDF), False (echt) of None (leeg_tekst, bv. VOLGENS TERMINALTABEL)."""
    t.at(rij, 2, 77)
    nu = {True: 1, False: 2, None: 0}[huidig]
    extra = f" 0={leeg_tekst}" if leeg_tekst else ""
    v = t.getal(f"AFDRUK 1=PDF 2=ECHT OP PAPIER{extra} (RETURN={nu}) : ", 2, "", leeg=nu)
    if v == 1:
        return True
    if v == 2:
        return False
    if v == 0 and leeg_tekst:
        return None
    return huidig


def terminals(t, d=None):
    while True:
        _scherm_terminals(t)
        t.at(21, 2, 77)
        j = t.getal("GEWENSTE JOB : ", 2, "", leeg=0)
        if j in (0, "ESC"):
            return
        try:
            if j == 1:
                t.at(21, 2, 77)
                nr = t.getal(f"TERMINALNUMMER VOOR {config.STATION} (1-20) : ", 2, "", leeg=0)
                if isinstance(nr, int) and 1 <= nr <= 20:
                    with sloten.slot("stations"):
                        st = config.station_bestand()
                        st["terminal"] = nr
                        config.bewaar_station(st)
            elif j == 2:
                t.at(21, 2, 77)
                nr = t.getal("WELKE TERMINAL (1-20) : ", 2, "", leeg=0)
                if not (isinstance(nr, int) and 1 <= nr <= 20):
                    continue
                e = dict(config.terminals().get(nr, {}))
                e["menu"] = _vraag_menu(t, 21, e.get("menu", "MENU.TZA"))
                p = _vraag_printer(t, 21, e.get("printer", afdruk.PREVIEW))
                if p:
                    e["printer"] = p
                else:
                    e.pop("printer", None)
                e["pdf_test"] = _vraag_afdruk(t, 21, e.get("pdf_test", True) is not False)
                with sloten.slot("terminals"):
                    tab = config.terminals()  # opnieuw lezen: een ander station kan intussen gewijzigd hebben
                    tab[nr] = e
                    config.bewaar_terminals(tab)
            elif j == 3:
                st = config.station_bestand()
                p = _vraag_printer(t, 21, st.get("printer", 0), "VOLGENS TERMINALTABEL")
                with sloten.slot("stations"):
                    st = config.station_bestand()
                    if p:
                        st["printer"] = p
                    else:
                        st.pop("printer", None)
                    config.bewaar_station(st)
            elif j == 4:
                pdf = _vraag_afdruk(t, 21, config.station_bestand().get("pdf_test"), "VOLGENS TERMINALTABEL")
                with sloten.slot("stations"):
                    st = config.station_bestand()
                    if pdf is None:
                        st.pop("pdf_test", None)
                    else:
                        st["pdf_test"] = pdf
                    config.bewaar_station(st)
        except sloten.Gelijktijdig as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 21, 2)


def printers(t, d=None):
    """De printertabel (PRINTERS van D11, gedeeld) met per printer of hij op DEZE PC bestaat."""
    _kop(t, "PRINTERS (PYTHON)")
    tabel = afdruk.printers()
    lokaal = afdruk.lokale_printers()
    std = config.station().get("printer", afdruk.PREVIEW)
    t.at(2, 1).p(" NR OMSCHRIJVING        WINDOWS-PRINTER               LADE  OP " + config.STATION[:14])
    for i, pr in enumerate(tabel[:20]):
        nr = i + 1
        if nr == afdruk.PREVIEW:
            ok = "VOORBEELD"
        elif not pr.get("windowsnaam"):
            ok = "-"
        else:
            ok = afdruk.windows_printer(pr["windowsnaam"], lokaal) and "OK" or "NIET GEVONDEN"
        t.at(3 + i, 1).p(f"{'*' if nr == std else ' '}{nr:>2} {pr.get('omschrijving', '')[:18]:<18} "
                         f"{pr.get('windowsnaam', '')[:29]:<29} {pr.get('lade', 0):>4}  {ok}"[:78])
    druk_return(t, "* = STANDAARDPRINTER VAN DIT STATION. AANPASSEN IN printers.json", 23, 1)
