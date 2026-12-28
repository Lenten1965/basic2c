"""
TERMINAL ("INGEVEN TERMINALS", MENU.MN 18) en FREEPRNT ("INGEVEN PRINTERS", MENU.MN 17) - multi user.

Op de Wang krijgt elke terminal een nummer (#TERM), een startmenu en een standaardprinter (PN01).
Hier (zie wang/config.py):
  * <data_map>\\terminals.json   GEDEELD: per terminalnummer {"menu": "MENU.TZA", "printer": 3}
  * <data_map>\\stations\\<PC>.json  PER PC: "terminal" en eventueel een eigen "printer", "printer_facturen",
    "menu" en "pdf_test" (wint van de terminaltabel).
  * staat er nergens een printer, dan geldt die van global5 voor dat programma en terminalnummer
    (standaardprinters.py); facturen gaan in global5 op elke terminal naar printer 7.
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


def _scherm_terminals(t):
    _kop(t, "INGEVEN TERMINALS (PYTHON)")
    st, eigen = config.station(), config.station_bestand()
    t.at(2, 2).p(f"DIT STATION : {config.STATION}")
    t.at(3, 2).p(f"TERMINAL {st['terminal']}   STARTMENU {config.startmenu()}   "
                 f"{'TESTSTAND: ELKE AFDRUK WORDT EEN PDF' if st.get('pdf_test') else 'ECHT AFDRUKKEN'}")
    for r, oms, prog, sleutel in ((16, "FACTUREN", "KLIFAK5", "printer_facturen"), (17, "BONS", "BNLEVC5", "printer"),
                                  (18, "LIJSTEN", "", "printer")):
        nr = afdruk.standaard_printer(prog)
        t.at(r, 2).p(f"{oms:<9} NAAR PRINTER {nr:>2} {afdruk.printer_naam(nr)[:34]}"
                     f"{'  (EIGEN KEUZE)' if eigen.get(sleutel) or eigen.get('printer') else ''}")
    t.at(4, 2).p(f"GEDEELDE DATAMAP : {config.DATA_MAP}"[:77])
    tab = config.terminals()
    t.at(5, 2).p("TERM MENU PRINTER").at(5, 40).p("TERM MENU PRINTER")
    for i in range(1, 21):
        r, k = (5 + i, 2) if i <= 10 else (i - 5, 40)
        e = tab.get(i)
        t.at(r, k).p(f"{i:>4} {_menu_kort(e.get('menu')) if e else '-':<4} {e.get('printer', '-') if e else '-':>4}")
    t.at(19, 2).p("1 = TERMINALNUMMER DEZE PC  2 = TERMINALTABEL        3 = EIGEN PRINTER")
    t.at(20, 2).p("4 = TESTSTAND PDF AAN/UIT   5 = EIGEN FACTUURPRINTER  0 = EINDE")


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
                p = _vraag_printer(t, 21, e.get("printer", 0), "ZOALS GLOBAL5")
                if p:
                    e["printer"] = p
                else:
                    e.pop("printer", None)
                with sloten.slot("terminals"):
                    tab = config.terminals()  # opnieuw lezen: een ander station kan intussen gewijzigd hebben
                    tab[nr] = e
                    config.bewaar_terminals(tab)
            elif j in (3, 5):
                sleutel = "printer" if j == 3 else "printer_facturen"
                p = _vraag_printer(t, 21, config.station_bestand().get(sleutel, 0), "ZOALS GLOBAL5")
                with sloten.slot("stations"):
                    st = config.station_bestand()
                    if p:
                        st[sleutel] = p
                    else:
                        st.pop(sleutel, None)
                    config.bewaar_station(st)
            elif j == 4:
                with sloten.slot("stations"):
                    st = config.station_bestand()
                    st["pdf_test"] = not config.station().get("pdf_test")
                    config.bewaar_station(st)
        except sloten.Gelijktijdig as e:
            druk_return(t, f"NIET BEWAARD: {e}"[:70], 21, 2)


def _toon_printers(t, tabel, lokaal):
    _kop(t, "PRINTERS (PYTHON)")
    std = {afdruk.standaard_printer(p) for p in ("", "BNLEVC5", "KLIFAK5")}
    t.at(2, 1).p(" NR OMSCHRIJVING        WINDOWS-PRINTER               LADE  OP " + config.STATION[:14])
    for i, pr in enumerate(tabel[:20]):
        nr = i + 1
        if nr == afdruk.PREVIEW:
            ok = "PDF"
        elif nr == afdruk.EMAIL:
            ok = "PDF MAILEN"
        elif not pr.get("windowsnaam"):
            ok = "-"
        else:
            ok = afdruk.windows_printer(pr["windowsnaam"], lokaal) and "OK" or "NIET GEVONDEN"
        t.at(3 + i, 1).p(f"{'*' if nr in std else ' '}{nr:>2} {pr.get('omschrijving', '')[:18]:<18} "
                         f"{pr.get('windowsnaam', '')[:29]:<29} {pr.get('lade', 0):>4}  {ok}"[:78])


def _wijzig_printer(t, nr, lokaal):
    """"INGEVEN & VERBETEREN WINDOWS PRINTNAMEN" voor printer nr: een printer van deze PC kiezen of intikken."""
    pr = dict(afdruk.printers()[nr - 1])
    _kop(t, f"PRINTER {nr}")
    t.at(2, 2).p("PRINTERS VAN DEZE PC :")
    for i, naam in enumerate(lokaal[:14]):
        t.at(3 + i, 2).p(f"{i + 1:>2} = {naam}"[:76])
    t.at(18, 2)
    oms = t.invoer("OMSCHRIJVING : ", 30, pr.get("omschrijving", "")).strip()
    if oms == "ESC":
        return
    t.at(19, 2)
    w = t.invoer("WINDOWS-NAAM (NR UIT DE LIJST OF TIKKEN) : ", 30, pr.get("windowsnaam", "")).strip()
    if w == "ESC":
        return
    if w.isdigit() and 1 <= int(w) <= min(14, len(lokaal)):
        w = lokaal[int(w) - 1]
    t.at(20, 2)
    lade = t.getal("LADE (0-9) : ", 2, str(pr.get("lade", 0)), leeg=pr.get("lade", 0))
    if not isinstance(lade, int) or not 0 <= lade <= 9:
        return
    t.at(21, 2, 77)
    if t.getal(f"PRINTER {nr} = {w[:30]} BEWAREN VOOR ALLE PC'S (JA=1) : ", 2, "", leeg=0) != 1:
        return
    try:
        with sloten.slot("printers"):
            tabel = afdruk.printers()  # opnieuw lezen: een ander station kan intussen gewijzigd hebben
            tabel[nr - 1].update({"omschrijving": oms, "windowsnaam": w, "lade": lade})
            config.schrijf_json(config.PRINTERS, tabel)
    except (sloten.Gelijktijdig, OSError) as e:
        druk_return(t, f"NIET BEWAARD: {e}"[:60], 22, 2)


def printers(t, d=None):
    """De printertabel (PRINTERS van D11, gedeeld) met per printer of hij op DEZE PC bestaat, en verbeteren."""
    lokaal = afdruk.lokale_printers()
    while True:
        _toon_printers(t, afdruk.printers(), lokaal)
        t.at(23, 1, 78)
        nr = t.getal("* = VASTE PRINTER VAN DEZE PC. WIJZIGEN PRINTERNR (0=EINDE) : ", 2, "", leeg=0)
        if not isinstance(nr, int) or not 1 <= nr <= 20:
            return
        if nr in (afdruk.PREVIEW, afdruk.EMAIL):
            continue
        _wijzig_printer(t, nr, lokaal)
