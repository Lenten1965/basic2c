"""
installatie.py - keuze bij het installeren van BASIC2C (gestart door INSTALLEER.bat / .command / .sh,
nadat Python werkt). Kan ook los gestart worden: python installatie.py [1|2|3]

  1 = SINGLE USER (USB-stick of een losse PC): alle gegevens in deze map, niets gedeeld.
  2 = SERVER INRICHTEN: de gedeelde map (data_map) maken op het netwerk en PYTHON\\instellingen.json
      laten wijzen naar de gedeelde map, de platter-kopieen (bron_map) en de SERVER2012-kopie.
  3 = NIEUWE TERMINAL: deze PC aan de gedeelde map koppelen, met terminalnummer, startmenu,
      standaardprinter en PDF of echt afdrukken (terminals.json + stations\\<PC>.json, zie wang/config.py).

Er worden nooit gegevens verwijderd of overschreven zonder het te vragen: een bestaande instellingen.json
wordt bewaard als instellingen.<tijd>.json, een werkkopie wordt alleen GEKOPIEERD (nooit verplaatst).
"""
import datetime as dt
import json
import os
import shutil
import socket
import sys

PROGMAP = os.path.dirname(os.path.abspath(__file__))      # BASIC2C\PYTHON
BASIS = os.path.dirname(PROGMAP)                          # BASIC2C
INSTELLINGEN = os.path.join(PROGMAP, "instellingen.json")
PADSLEUTELS = ("data_map", "bron_map", "server_map")
MENUS = ["MENU.TZA", "MENU.MN", "MENU.BH", "MENU.AF", "MENU.ST", "MENU.PS", "MENU.AL"]
MENU_UITLEG = {"MENU.TZA": "toonzaal Alain", "MENU.MN": "hoofdmenu", "MENU.BH": "boekhouding",
               "MENU.AF": "hulpmenu boekhouding", "MENU.ST": "stockbeheer", "MENU.PS": "personeel",
               "MENU.AL": "menu Alain"}
PREVIEW = 6


# ------------------------------------------------------------------ hulpjes
def vraag(tekst, standaard=""):
    try:
        v = input(f" {tekst}" + (f" [{standaard}]" if standaard != "" else "") + ": ").strip()
    except EOFError:
        v = ""
    return v or str(standaard)


def ja(tekst, standaard=True):
    v = vraag(tekst + " (J/N)", "J" if standaard else "N").upper()
    return v.startswith("J") or v.startswith("Y")


def getal(tekst, standaard, laag, hoog):
    while True:
        v = vraag(tekst, standaard)
        if v.isdigit() and laag <= int(v) <= hoog:
            return int(v)
        print(f"   Geef een getal van {laag} tot {hoog}.")


def lees_json(p, standaard=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {} if standaard is None else standaard


def schrijf_json(p, inhoud):
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(inhoud, f, ensure_ascii=False, indent=1)
    os.replace(tmp, p)


def absoluut(waarde, basis):
    return waarde if os.path.isabs(waarde) else os.path.normpath(os.path.join(basis, waarde))


def bewaar_oude_instellingen():
    if os.path.exists(INSTELLINGEN):
        oud = os.path.join(PROGMAP, f"instellingen.{dt.datetime.now():%Y%m%d_%H%M%S}.json")
        shutil.copy2(INSTELLINGEN, oud)
        print(f"   Vorige instellingen bewaard als {os.path.basename(oud)}")


def stationnaam():
    """Zelfde regel als wang/config.py."""
    if os.environ.get("WANG_STATION"):
        return os.environ["WANG_STATION"].upper()
    if os.environ.get("SESSIONNAME", "").upper().startswith("RDP") and os.environ.get("CLIENTNAME"):
        return os.environ["CLIENTNAME"].upper()
    return (os.environ.get("COMPUTERNAME") or socket.gethostname()).upper()


def lokale_printers():
    try:
        from PySide6.QtPrintSupport import QPrinterInfo
        return list(QPrinterInfo.availablePrinterNames())
    except Exception:  # noqa: BLE001
        return []


def kop(tekst):
    print("")
    print(" " + "=" * 70)
    print(f"  {tekst}")
    print(" " + "=" * 70)


# ------------------------------------------------------------------ 1 single user
def single_user():
    kop("1 - SINGLE USER (USB-stick of losse PC)")
    ins = lees_json(INSTELLINGEN)
    gedeeld = {k: ins[k] for k in PADSLEUTELS if k in ins}
    if gedeeld:
        print("   Deze kopie wijst nu naar een gedeelde map:")
        for k, v in gedeeld.items():
            print(f"     {k} = {v}")
        if not ja("Terug naar single user (alle gegevens in deze map)?"):
            print("   Niets gewijzigd.")
            return
        bewaar_oude_instellingen()
        rest = {k: v for k, v in ins.items() if k not in PADSLEUTELS}
        if rest:
            schrijf_json(INSTELLINGEN, rest)
        else:
            os.remove(INSTELLINGEN)
    print(f"   Gegevens: {BASIS} (BACKUP, EXPORT, SERVER2012)")
    print(f"   Werkkopie en instellingen: {PROGMAP}")
    st_pad = os.path.join(PROGMAP, "stations", stationnaam() + ".json")
    st = lees_json(st_pad)
    echt = ja("Echt afdrukken op de printer? (N = elke afdruk wordt een PDF in BASIC2C\\PDF)",
              st.get("pdf_test") is False)
    st.setdefault("terminal", 1)
    st["pdf_test"] = not echt
    schrijf_json(st_pad, st)
    print(f"   Afdrukken: {'op de printer' if echt else 'PDF in BASIC2C' + os.sep + 'PDF'}. Klaar.")


# ------------------------------------------------------------------ 2 server
def server():
    kop("2 - SERVER INRICHTEN (gedeelde map voor alle terminals)")
    print("   Zet BASIC2C best op de server (bv. \\\\server\\wang\\BASIC2C) en start deze keuze")
    print("   vanuit die map. Elke terminal start dan dezelfde programma's en instellingen.")
    print("")
    ins = lees_json(INSTELLINGEN)
    data_map = vraag("Gedeelde datamap (werkkopie, terminals, printers)",
                     absoluut(ins.get("data_map", ""), PROGMAP) if ins.get("data_map") else os.path.join(BASIS, "DATA"))
    bron_map = vraag("Map met BACKUP en EXPORT (platter-kopieen)",
                     absoluut(ins["bron_map"], PROGMAP) if ins.get("bron_map") else BASIS)
    server_map = vraag("Kopie van de J:-share (SERVER2012)",
                       absoluut(ins["server_map"], PROGMAP) if ins.get("server_map") else os.path.join(bron_map, "SERVER2012"))
    for naam in ("BACKUP", "EXPORT"):
        if not os.path.isdir(os.path.join(bron_map, naam)):
            print(f"   LET OP: {os.path.join(bron_map, naam)} bestaat (nog) niet.")
    if not os.path.isdir(server_map):
        print(f"   LET OP: {server_map} bestaat (nog) niet.")

    for sub in ("werkkopie", "cache", "stations"):
        os.makedirs(os.path.join(data_map, sub), exist_ok=True)
    terminals = os.path.join(data_map, "terminals.json")
    if not os.path.exists(terminals):
        schrijf_json(terminals, {})
    # printertabel en werkkopie van deze kopie meenemen (KOPIEREN, nooit verplaatsen)
    lokaal_pr = os.path.join(PROGMAP, "printers.json")
    doel_pr = os.path.join(data_map, "printers.json")
    if os.path.exists(lokaal_pr) and not os.path.exists(doel_pr) and os.path.normcase(lokaal_pr) != os.path.normcase(doel_pr):
        shutil.copy2(lokaal_pr, doel_pr)
        print("   printers.json gekopieerd naar de gedeelde map.")
    lokaal_wk = os.path.join(PROGMAP, "werkkopie")
    doel_wk = os.path.join(data_map, "werkkopie")
    if (os.path.isdir(lokaal_wk) and os.listdir(lokaal_wk) and not os.listdir(doel_wk)
            and os.path.normcase(os.path.abspath(lokaal_wk)) != os.path.normcase(os.path.abspath(doel_wk))):
        if ja(f"De werkkopie van deze map ({lokaal_wk}) naar de gedeelde map KOPIEREN?", False):
            shutil.copytree(lokaal_wk, doel_wk, dirs_exist_ok=True)
            print("   Werkkopie gekopieerd (het origineel blijft staan).")

    nieuw = dict(ins)
    nieuw.update({"data_map": data_map, "bron_map": bron_map, "server_map": server_map})
    if nieuw != ins:
        bewaar_oude_instellingen()
        schrijf_json(INSTELLINGEN, nieuw)
    print(f"   {INSTELLINGEN} wijst nu naar de gedeelde map.")
    if ja("Nu al terminals invullen (startmenu en printer per terminalnummer)?", False):
        while True:
            nr = getal("Terminalnummer (0 = klaar)", 0, 0, 20)
            if not nr:
                break
            tab = lees_json(terminals)
            tab[str(nr)] = vraag_terminal(nr, tab.get(str(nr), {}), data_map)
            schrijf_json(terminals, dict(sorted(tab.items(), key=lambda x: int(x[0]))))
    print("")
    print("   Klaar. Op elke terminal-PC: INSTALLEER starten (vanuit deze map op de server)")
    print("   en keuze 3 = NIEUWE TERMINAL.")


# ------------------------------------------------------------------ 3 terminal
def vraag_terminal(nr, huidig, data_map):
    """Startmenu, standaardprinter en PDF/echt voor terminal nr: {"menu": ..., "printer": ..., "pdf_test": ...}."""
    print(f"   Startmenu voor terminal {nr}:")
    for i, m in enumerate(MENUS, 1):
        print(f"     {i} = {m:<9} {MENU_UITLEG[m]}")
    std = MENUS.index(huidig["menu"]) + 1 if huidig.get("menu") in MENUS else 1
    menu = MENUS[getal("Keuze", std, 1, len(MENUS)) - 1]
    toon_printers(data_map)
    printer = getal(f"Standaardprinter (1-20, {PREVIEW} = voorbeeld op het scherm)", huidig.get("printer", PREVIEW), 1, 20)
    echt = ja(f"Terminal {nr} echt laten afdrukken op de printer? (N = elke afdruk wordt een PDF)",
              huidig.get("pdf_test") is False)
    return {"menu": menu, "printer": printer, "pdf_test": not echt}


def afdruk_tekst(e):
    return "echt" if e.get("pdf_test") is False else "PDF"


def toon_printers(data_map):
    tabel = lees_json(os.path.join(data_map, "printers.json"), [])
    if not tabel:
        print("   (printertabel nog niet aangemaakt: die komt bij de eerste start uit PRINTERS van D11)")
        return
    lokaal = [p.upper() for p in lokale_printers()]
    print("   Printers (PRINTERS van D11):")
    for pr in tabel[:20]:
        if not (pr.get("omschrijving") or pr.get("windowsnaam")) and pr.get("nr") != PREVIEW:
            continue
        w = pr.get("windowsnaam", "")
        if pr.get("nr") == PREVIEW:
            ok = "voorbeeld"
        elif not lokaal:
            ok = ""
        else:
            ok = "OK op deze PC" if w and any(x.startswith(w.upper()) or w.upper() in x for x in lokaal) else "niet op deze PC"
        print(f"     {pr.get('nr', '?'):>2} {pr.get('omschrijving', '')[:22]:<22} {w[:26]:<26} {ok}")


def koppel_aan_server():
    """Deze kopie heeft geen gedeelde map: instellingen overnemen van BASIC2C op de server."""
    print("   Deze kopie is nog niet gekoppeld aan een gedeelde map.")
    while True:
        srv = vraag("Map van BASIC2C op de server (bv. \\\\server\\wang\\BASIC2C), leeg = stoppen")
        if not srv:
            return None
        ins_srv = lees_json(os.path.join(srv, "PYTHON", "instellingen.json"))
        if ins_srv.get("data_map"):
            basis_srv = os.path.join(srv, "PYTHON")
            nieuw = dict(lees_json(INSTELLINGEN))
            for k in PADSLEUTELS:
                if ins_srv.get(k):
                    nieuw[k] = absoluut(ins_srv[k], basis_srv)
            if not ins_srv.get("bron_map"):
                nieuw["bron_map"] = srv
            bewaar_oude_instellingen()
            schrijf_json(INSTELLINGEN, nieuw)
            print(f"   Gekoppeld: data_map = {nieuw['data_map']}")
            return nieuw
        print("   Daar staat geen PYTHON\\instellingen.json met een data_map: eerst keuze 2 op de server.")


def terminal():
    kop("3 - NIEUWE TERMINAL")
    ins = lees_json(INSTELLINGEN)
    if not ins.get("data_map"):
        ins = koppel_aan_server()
        if not ins:
            print("   Gestopt: niets gewijzigd.")
            return
    data_map = absoluut(ins["data_map"], PROGMAP)
    if not os.path.isdir(data_map):
        print(f"   De gedeelde map {data_map} is niet bereikbaar. Is de netwerkschijf verbonden?")
        return
    station = stationnaam()
    st_pad = os.path.join(data_map, "stations", station + ".json")
    st = lees_json(st_pad)
    terminals = os.path.join(data_map, "terminals.json")
    tab = lees_json(terminals)
    # wie gebruikt welk terminalnummer?
    bezet = {}
    sdir = os.path.join(data_map, "stations")
    if os.path.isdir(sdir):
        for f in os.listdir(sdir):
            if f.endswith(".json") and f[:-5] != station:
                n = lees_json(os.path.join(sdir, f)).get("terminal")
                if n:
                    bezet.setdefault(int(n), []).append(f[:-5])
    print(f"   Deze PC heet {station}" + (f" en is nu terminal {st['terminal']}." if st.get("terminal") else "."))
    print("   Terminals:")
    for n in range(1, 21):
        e = tab.get(str(n))
        if e or n in bezet:
            e = e or {}
            print(f"     {n:>2} {e.get('menu', '-'):<9} printer {e.get('printer', '-'):<3} {afdruk_tekst(e) if e else '':<4} "
                  f"{('PC: ' + ', '.join(bezet[n])) if n in bezet else ''}")
    vrij = next((n for n in range(1, 21) if n not in bezet and str(n) not in tab), 1)
    nr = getal("Terminalnummer voor deze PC (1-20)", st.get("terminal", vrij), 1, 20)
    if nr in bezet and not ja(f"Terminal {nr} wordt al gebruikt door {', '.join(bezet[nr])}. Toch gebruiken?", False):
        print("   Gestopt: niets gewijzigd.")
        return
    huidig = tab.get(str(nr), {})
    if huidig and not ja(f"Terminal {nr}: {huidig.get('menu')}, printer {huidig.get('printer')}, "
                         f"{afdruk_tekst(huidig)} aanpassen?", False):
        instel = huidig
    else:
        instel = vraag_terminal(nr, huidig, data_map)
    echt = instel.get("pdf_test") is False

    # wegschrijven: terminaltabel (gedeeld) en stationsbestand
    os.environ["WANG_DATA"] = data_map
    sys.path.insert(0, PROGMAP)
    from wang import sloten  # na WANG_DATA: zelfde slotmap als het menu
    with sloten.slot("terminals"):
        tab = lees_json(terminals)  # opnieuw lezen: een andere PC kan intussen gewijzigd hebben
        tab[str(nr)] = instel
        schrijf_json(terminals, dict(sorted(tab.items(), key=lambda x: int(x[0]))))
    with sloten.slot("stations"):
        st = lees_json(st_pad)
        st["terminal"] = nr
        st.pop("menu", None)      # menu, printer en PDF/echt komen uit de terminaltabel
        st.pop("printer", None)
        st.pop("pdf_test", None)
        schrijf_json(st_pad, st)
    print("")
    print(f"   Klaar: {station} = terminal {nr}, start in {instel['menu']}, printer {instel['printer']}, "
          f"{'echt afdrukken' if echt else 'elke afdruk als PDF'}.")
    print("   Later wijzigen: MENU.MN 18 = INGEVEN TERMINALS.")


# ------------------------------------------------------------------ keuze
def main():
    keuze = sys.argv[1] if len(sys.argv) > 1 else ""
    if keuze not in ("1", "2", "3"):
        kop("BASIC2C - SOORT INSTALLATIE")
        print("   1 = Single user vanaf USB-stick (of een losse PC)")
        print("   2 = Server installeren (gedeelde map inrichten)")
        print("   3 = Nieuwe terminal installeren (startmenu, printer, PDF of echt afdrukken)")
        ins = lees_json(INSTELLINGEN)
        keuze = str(getal("Keuze", 3 if ins.get("data_map") else 1, 1, 3))
    {"1": single_user, "2": server, "3": terminal}[keuze]()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n   Afgebroken.")
        sys.exit(1)
