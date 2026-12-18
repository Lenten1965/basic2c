r"""
vernieuwdata.py - actualiseert de gegevens in BASIC2C vanaf het live Wang-systeem.

Wordt stap per stap gestart door het Wang-programma CL-B2C (menu MENU.MN, nr 35
"Data-backup naar BASIC2C"), via $SHELL. Kan ook met de hand:

    python vernieuwdata.py P D19      kopie van platter D19 naar BACKUP (oudere kopieën van D19 weg)
    python vernieuwdata.py E KLANT    export klanten/leveranciers  (Python-nabootsing van CL-KLANT/CL-LEV)
    python vernieuwdata.py E FACT     export facturen (CL-UFACT/CL-IFACT)
    python vernieuwdata.py E STOCK    export stocklijsten en "0000" (CL-STOCK/CL-ART0)
    python vernieuwdata.py E CSV      TSV -> EXPORT\uit (cl_lees + cl_lees_stock)
    python vernieuwdata.py S 3 8      serverbestanden, deel 3 van 8 (robocopy /E per map: enkel nieuwe/gewijzigde)
    python vernieuwdata.py A PI       kopie naar de Pi (B: of \\10.0.1.148\basic2c): SERVER2012 vanaf \\Server2012,
                                      daarna BACKUP en EXPORT van deze PC; werkkopie en cache van de Pi naar OUD\.
                                      Niet bereikbaar = overgeslagen.
    python vernieuwdata.py A STICK    idem naar de USB-stick G:\BASIC2C (als die ingeplugd is)
    python vernieuwdata.py W          werkkopie (wijzigingen op de kopie) naar OUD\, cache weg
    python vernieuwdata.py K          klaar: datum in BACKUP\LAATSTE_ACTUALISATIE.TXT

ALLEEN LEZEN op de live platters en de server: er wordt enkel gekopieerd naar BASIC2C.
Elke stap schrijft in BASIC2C\ACTUALISEREN.LOG. Afsluitcode 0 = gelukt, anders fout.
De lijst van de gekopieerde bestanden van de laatste actualisatie staat in BASIC2C\GEKOPIEERD.TXT
(wordt bij stap S 1 opnieuw begonnen: enkel de laatste lijst blijft bewaard).
"""
import datetime as dt
import glob
import os
import shutil
import subprocess
import sys
import time
import traceback

HIER = os.path.dirname(os.path.abspath(__file__))
BASIS = os.path.dirname(HIER)
sys.path.insert(0, HIER)
sys.path.insert(0, os.path.join(BASIS, "CL"))

from wang import platters  # noqa: E402

LOG = os.environ.get("B2C_LOG") or os.path.join(BASIS, "ACTUALISEREN.LOG")
EXPORT = os.environ.get("B2C_EXPORT") or os.path.join(BASIS, "EXPORT")
SERVER_LIVE = r"\\Server2012\Boekhouding\global_data"
SERVER_KOPIE = os.path.join(BASIS, "SERVER2012", "Boekhouding", "global_data")
LIJST = os.path.join(BASIS, "GEKOPIEERD.TXT")  # gekopieerde bestanden, enkel de laatste actualisatie
# Extra kopieën (Alain, 10-12-2026). Aan te passen in PYTHON\instellingen.json: "kopie_pi", "kopie_stick".
DOELEN = {"PI": ["B:\\", r"\\10.0.1.148\basic2c"], "STICK": [r"G:\BASIC2C"]}
# Alleen nieuwe of gewijzigde bestanden; niets wissen in het doel (de PDF's van BASIC2C in LEVBON\PDF, ...
# blijven staan). /FFT: tijden op 2 s nauwkeurig (USB-stick FAT/exFAT en Samba).
ROBO = ["/R:1", "/W:1", "/MT:16", "/NP", "/NDL", "/NJH", "/NJS", "/FP", "/XJ", "/FFT"]


def log(tekst):
    regel = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {tekst}"
    print(regel, flush=True)
    with open(LOG, "a", encoding="utf-8") as f:
        f.write(regel + "\n")


# Platters die met een stap van CL-B2C mee gekopieerd worden (zonder het Wang-programma te wijzigen):
# D27 = extra info huidige bewoners (gsm), nodig voor BH 16 sorteren klanten (HAALKLI1).
MEE = {"D29": ["D27"]}


def platter(dev):
    dev = dev.upper()
    for extra in MEE.get(dev, []):
        platter(extra)
    oud = [p for p in glob.glob(os.path.join(platters.BACKUP, f"*_{dev}_*.BS2"))
           if "voor" not in os.path.basename(p).lower()]
    nieuw = platters.kopie_nemen([dev], melding=log)
    if not nieuw:
        raise RuntimeError(f"kopie van {dev} mislukt")
    for p in oud:
        if os.path.abspath(p) != os.path.abspath(nieuw[0]):
            os.chmod(p, 0o666)
            os.remove(p)
            log(f"  oude kopie weg: {os.path.basename(p)}")


def _bs2(naam):
    """Live bestandsnaam (plat9.bs2) -> nieuwste kopie in BACKUP."""
    for dev, n in platters.KAART.items():
        if n.lower() == naam.lower():
            return platters.kopie_pad(dev)
    raise FileNotFoundError(naam)


def export(wat):
    wat = wat.upper()
    if wat in ("KLANT", "FACT"):
        import cl_sim
        from wangdisk import Platter
        cl_sim.Platter = lambda pad: Platter(_bs2(os.path.basename(pad)))
        cl_sim.UIT = EXPORT
        if wat == "KLANT":
            _klant(cl_sim)
        else:
            _fact(cl_sim)
    elif wat == "STOCK":
        import cl_sim_stock
        cl_sim_stock.stocklijsten(cl_sim_stock.Image(platters.kopie_pad("D91")), EXPORT)
        cl_sim_stock.art0000(cl_sim_stock.Image(platters.kopie_pad("D95")), EXPORT)
    elif wat == "CSV":
        for prog in ("cl_lees.py", "cl_lees_stock.py"):
            r = subprocess.run([sys.executable, "-s", os.path.join(BASIS, "CL", prog), EXPORT,
                                os.path.join(EXPORT, "uit")], cwd=os.path.join(BASIS, "CL"))
            if r.returncode:
                raise RuntimeError(f"{prog} afsluitcode {r.returncode}")
    else:
        raise ValueError(wat)
    log(f"export {wat} klaar")


def _klant(c):
    """Eerste helft van cl_sim.main(): klanten en leveranciers."""
    p = c.Platter
    d19, d29 = p("plat9.bs2"), p("plat29.bs2")
    kop_rel = ["NR", "K", "NAAM", "STRAAT", "STAD", "STAT30HEX"]
    kop_cijf = (["NR"] + [f"S{i}" for i in range(1, 7)] + [f"P{i}" for i in range(1, 11)]
                + [f"C{i}" for i in range(1, 9)] + ["T1_1", "T1_2", "T2_1", "T2_2", "T2_3", "T33HEX"])
    rel, cijf, extra = c.relaties(d19, d29, 1, 19999, lev=False)
    c.schrijf("KLANTEN.TSV", kop_rel + ["ADRES2"], rel)
    c.schrijf("KLANTCIJ.TSV", kop_cijf, cijf)
    c.schrijf("KLANTEXT.TSV", ["NR", "K0", "EMAIL", "S01_1", "S01_2"], extra)
    rel, cijf, extra = c.relaties(d19, d29, 20000, 21499, lev=True)
    c.schrijf("LEVERANC.TSV", kop_rel + ["FILIAAL", "IBAN1", "IBAN2"], rel)
    c.schrijf("LEVCIJF.TSV", kop_cijf, cijf)
    c.schrijf("LEVCONT.TSV", ["NR", "K0", "CONTACT", "NAAM", "EMAIL", "TEL", "FAX", "GSM"], extra)


def _fact(c):
    """Tweede helft van cl_sim.main(): uitgaande en inkomende facturen (btw-codes blijven die van de CL-export)."""
    p = c.Platter
    kop, lijn = c.ufact(p("platbh1.bs2"), p("platbh3.bs2"), p("platbh4.bs2"))
    c.schrijf("UFACT.TSV", ["SLOT", "FACTNR", "DATUM", "FU1_3", "BETAALDATUM", "KLANTNR", "VOLGENDE", "VORIGE",
                            "CODES", "MUNT", "LIJNADRES", "BASIS1", "BASIS2", "BASIS3", "KORTING", "FU2_5", "SALDO"], kop)
    c.schrijf("UFLIJN.TSV", ["SLOT", "LIJN", "DEEL", "CIJFADRES", "P2_1", "P2_2", "P2_3", "P2_4", "TEKSTADRES",
                             "P4_1", "P4_2", "P4_3", "TEKST"], lijn)
    kop, bed = c.ifact(p("platbh2.bs2"))
    c.schrijf("IFACT.TSV", ["SLOT", "FACTNR", "DATUM", "VERVALDATUM", "BETAALDATUM", "LEVNR", "VOLGENDE", "VORIGE",
                            "CODES", "GOEDCD12", "GOEDCD3", "FI1_11", "FI1_12", "FI1_13", "BOEKDATUM"], kop)
    c.schrijf("IFACTBED.TSV", ["SLOT", "BTWBEDR1", "BTWBEDR2", "BTWBEDR3", "FI2_4", "FI2_5", "FI2_6", "BTW_AFTREK",
                               "BTW_NIETAFTREK", "BTW_VERWORPEN", "SALDO", "FI2_11", "FI2_12", "LEVFACTNR", "FI2_14"], bed)


def robocopy(bron, doel, *extra):
    """robocopy met de lijst van gekopieerde bestanden achteraan in GEKOPIEERD.TXT. Geeft True als gelukt."""
    with open(LIJST, "a", encoding="cp1252", errors="replace") as f:
        f.write(f"\n=== {bron} -> {doel}  ({dt.datetime.now():%d-%m-%Y %H:%M})\n")
    r = subprocess.run(["robocopy", bron, doel, *extra, *ROBO, "/LOG+:" + LIJST, "/TEE"])
    if r.returncode >= 8:
        log(f"  robocopy {bron} -> {doel}: afsluitcode {r.returncode}")
        return False
    return True


def server_mappen():
    """De mappen van global_data die in de SERVER2012-kopie van deze PC staan (dezelfde keuze voor alle doelen)."""
    return sorted(d for d in os.listdir(SERVER_KOPIE) if os.path.isdir(os.path.join(SERVER_KOPIE, d)))


def server_naar(mappen, doel_basis):
    """Kopieert de gekozen mappen van \\Server2012 naar <doel_basis>, enkel nieuwe of gewijzigde bestanden."""
    fouten = []
    for m in mappen:
        bron = os.path.join(SERVER_LIVE, m)
        if not os.path.isdir(bron):
            continue  # map bestaat enkel in BASIC2C (bv. AFDRUKKEN met PDF's)
        try:
            os.listdir(bron)
        except PermissionError:
            log(f"server {m}: GEEN TOEGANG tot de servermap, de vorige kopie blijft staan")
            continue
        log(f"server {m} -> {doel_basis} ...")
        if not robocopy(bron, os.path.join(doel_basis, m), "/E"):
            fouten.append(m)
    return fouten


def server(deel, delen):
    deel, delen = int(deel), int(delen)
    if deel == 1:  # begin van een nieuwe actualisatie: enkel de laatste lijst bewaren
        with open(LIJST, "w", encoding="cp1252", errors="replace") as f:  # zelfde codering als robocopy /LOG
            f.write(f"GEKOPIEERDE BESTANDEN - actualisatie van {dt.datetime.now():%d-%m-%Y %H:%M}\n")
    fouten = server_naar(server_mappen()[deel - 1::delen], SERVER_KOPIE)
    if fouten:
        raise RuntimeError("robocopy mislukt voor " + ", ".join(fouten))


def doel_van(naam):
    """Eerste bereikbare map voor PI of STICK, of None."""
    from wang import config
    kand = config.INSTELLINGEN.get(f"kopie_{naam.lower()}") or DOELEN[naam]
    for d in [kand] if isinstance(kand, str) else kand:
        try:
            if os.path.isdir(d):
                return d
        except OSError:
            pass
    return None


def kopie(naam):
    """Stap A PI / A STICK: SERVER2012 vanaf \\Server2012, dan de databestanden van deze PC."""
    naam = naam.upper()
    doel = doel_van(naam)
    if not doel:
        log(f"kopie {naam}: niet bereikbaar ({', '.join(DOELEN[naam])}) - overgeslagen")
        return
    log(f"kopie {naam} naar {doel}")
    fouten = server_naar(server_mappen(), os.path.join(doel, "SERVER2012", "Boekhouding", "global_data"))
    # BACKUP en EXPORT zijn zuivere kopieën: spiegelen, zodat oude platter-kopieën ook daar verdwijnen
    for m in ("BACKUP", "EXPORT"):
        log(f"{m} -> {doel} ...")
        if not robocopy(os.path.join(BASIS, m), os.path.join(doel, m), "/MIR"):
            fouten.append(m)
    if naam == "PI":
        werkkopie_pi(doel)
    if fouten:
        raise RuntimeError(f"kopie {naam}: robocopy mislukt voor " + ", ".join(fouten))


def werkkopie_pi(doel):
    """Alain 17-12-2026: na een data-backup werkt ook de webversie (Pi) op de verse global5-gegevens.
    De werkkopie en de cache van de Pi gaan naar de map OUD op de Pi (niets gewist); gebruikers, toestellen,
    printers en terminals (rechtstreeks in de map PYTHON) blijven."""
    tijd = f"{dt.datetime.now():%Y%m%d_%H%M}"
    for m in ("werkkopie", "cache"):
        bron = os.path.join(doel, "PYTHON", m)
        if os.path.isdir(bron) and os.listdir(bron):
            naar = os.path.join(doel, "OUD", f"{m}_{tijd}")
            os.makedirs(os.path.dirname(naar), exist_ok=True)
            shutil.move(bron, naar)
            os.makedirs(bron, exist_ok=True)
            log(f"Pi: {m} verplaatst naar {naar}")


def werkkopie():
    wk = os.path.join(HIER, "werkkopie")
    if os.path.isdir(wk) and os.listdir(wk):
        doel = os.path.join(BASIS, "OUD", f"werkkopie_{dt.datetime.now():%Y%m%d_%H%M}")
        os.makedirs(os.path.dirname(doel), exist_ok=True)
        shutil.move(wk, doel)
        log(f"werkkopie verplaatst naar {doel}")
    else:
        log("werkkopie was leeg")
    cache = os.path.join(HIER, "cache")
    if os.path.isdir(cache):
        shutil.rmtree(cache, ignore_errors=True)
        log("cache gewist (wordt opnieuw opgebouwd)")


def klaar():
    with open(os.path.join(platters.BACKUP, "LAATSTE_ACTUALISATIE.TXT"), "w", encoding="utf-8") as f:
        f.write(f"Gegevens geactualiseerd op {dt.datetime.now():%d-%m-%Y %H:%M}\n")
    log("ACTUALISATIE KLAAR")


def main(args):
    if not args:
        print(__doc__)
        return 2
    stap = args[0].upper()
    t0 = time.time()
    log(f"START {' '.join(args)}")
    try:
        if stap == "P":
            platter(args[1])
        elif stap == "E":
            export(args[1])
        elif stap == "S":
            server(args[1], args[2])
        elif stap == "A":
            kopie(args[1])
        elif stap == "W":
            werkkopie()
        elif stap == "K":
            klaar()
        else:
            raise ValueError(f"onbekende stap {stap}")
    except Exception as e:
        log(f"FOUT {' '.join(args)}: {type(e).__name__}: {e}")
        with open(LOG, "a", encoding="utf-8") as f:
            traceback.print_exc(file=f)
        return 1
    log(f"OK {' '.join(args)} ({time.time() - t0:.0f} s)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
