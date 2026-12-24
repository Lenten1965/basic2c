"""
test_multiuser.py - test de multi-user-voorzieningen met meerdere "stations" tegelijk op één PC.

    python test_multiuser.py            (maakt een tijdelijke gedeelde datamap, raakt niets anders aan)
    python test_multiuser.py 6 40       (6 stations, 40 bewerkingen per station)

Elk station is een apart Python-proces met een eigen WANG_STATION, allemaal op dezelfde WANG_DATA
(zoals twee PC's op één netwerkmap). Getest wordt:
  1. slot per record: tellers die door alle stations tegelijk opgehoogd worden, gaan niet verloren;
     het hele slot (oude taken) en recordsloten sluiten elkaar uit;
  2. leveringsbons: stations die tegelijk een bon in dezelfde afdeling maken, krijgen elk een eigen
     bonnummer; de tellers A2() kloppen achteraf;
  3. startmenu en printer per terminal (terminals.json + stations\\<PC>.json).
Geen echte gegevens nodig: alles gebeurt in een tijdelijke map die achteraf verwijderd wordt.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time

HIER = os.path.dirname(os.path.abspath(__file__))


# ------------------------------------------------------------------ werk van één station (apart proces)
class _Data:
    """Het minimum van wang.data.Data dat bonwerk nodig heeft (geen platters nodig)."""

    def __init__(self):
        import threading
        from wang import sloten
        self.lock = threading.RLock()
        self._sloten = sloten

    def schrijfslot(self, naam=None, wacht=30.0, oud=60.0):
        return self._sloten.slot(naam, wacht=wacht, oud=oud)

    def log(self, tekst):
        from wang import config
        with open(os.path.join(config.WERK, "wijzigingen.log"), "a", encoding="utf-8") as f:
            f.write(f"{config.STATION} {tekst}\n")


def station_werk(n):
    import random
    from wang import bonwerk, config, sloten
    d = _Data()
    teller = os.path.join(config.WERK, "teller.json")
    for i in range(n):
        # 1. lees-wijzig-schrijf onder een recordslot (afwisselend het hele slot, zoals oude taken)
        naam = None if i % 5 == 0 else "lijst_TEST"
        with sloten.slot(naam, wacht=60):
            with open(teller, encoding="utf-8") as f:
                w = json.load(f)
            time.sleep(random.random() * 0.002)
            w["n"] += 1
            w.setdefault("per", {}).setdefault(config.STATION, 0)
            w["per"][config.STATION] += 1
            config.schrijf_json(teller, w)
        # 2. een bon maken: tellers lezen bij het begin, wat later bewaren (andere stations zitten ertussen)
        begin = bonwerk.stuur("TEST")
        time.sleep(random.random() * 0.01)
        a2 = dict(begin)
        a2[7] += 3          # 3 bonlijnen
        a2[3] += 1          # volgende bonnr
        a2[12] += 1         # 1 betaling in het kasboek
        bon = {"nr": begin[3], "klantnr": 10000 + i, "naam": config.STATION, "lijnen": [{}, {}, {}], "totaal": 1.0}
        bonwerk.bewaar_bon(d, "TEST", bon, a2, begin=begin)


# ------------------------------------------------------------------ controle
def _start_stations(datamap, aantal, n):
    env0 = {**os.environ, "WANG_DATA": datamap}
    procs = []
    for s in range(aantal):
        env = {**env0, "WANG_STATION": f"PC{s + 1}"}
        procs.append(subprocess.Popen([sys.executable, __file__, "--werk", str(n)], env=env, cwd=HIER))
    return [p.wait() for p in procs]


def main(aantal=4, n=25):
    datamap = tempfile.mkdtemp(prefix="wang_multiuser_")
    fouten = []
    try:
        werk = os.path.join(datamap, "werkkopie")
        os.makedirs(os.path.join(werk, "bons"))
        with open(os.path.join(werk, "teller.json"), "w") as f:
            json.dump({"n": 0}, f)
        start = {1: 30000, 2: 39999, 3: 30000, 5: 0, 6: 0, 7: 100, 11: 99999, 12: 50, 34: 0, 35: 0, 47: 0}
        with open(os.path.join(werk, "bons", "TEST.json"), "w") as f:
            json.dump({"A2": {str(k): v for k, v in start.items()}}, f)

        t0 = time.time()
        codes = _start_stations(datamap, aantal, n)
        duur = time.time() - t0
        if any(codes):
            fouten.append(f"station(s) gestopt met fout: {codes}")

        with open(os.path.join(werk, "teller.json")) as f:
            w = json.load(f)
        verwacht = aantal * n
        print(f"1. teller: {w['n']} (verwacht {verwacht}), per station {w.get('per')}")
        if w["n"] != verwacht:
            fouten.append(f"teller {w['n']} != {verwacht}: bewerkingen verloren")

        bons = [x for x in os.listdir(os.path.join(werk, "bons")) if x.startswith("TEST_")]
        nrs = sorted(int(x[5:-5]) for x in bons)
        with open(os.path.join(werk, "bons", "TEST.json")) as f:
            a2 = {int(k): v for k, v in json.load(f)["A2"].items()}
        print(f"2. bons: {len(bons)} (verwacht {verwacht}), nummers {nrs[0]}-{nrs[-1]}, "
              f"A2(3)={a2[3]} A2(7)={a2[7]} A2(12)={a2[12]}")
        if nrs != list(range(start[3], start[3] + verwacht)):
            fouten.append("bonnummers niet aaneensluitend of dubbel")
        if a2[3] != start[3] + verwacht or a2[7] != start[7] + 3 * verwacht or a2[12] != start[12] + verwacht:
            fouten.append(f"tellers A2 kloppen niet: {a2}")
        with open(os.path.join(werk, "bons", "klanten.json")) as f:
            if len(json.load(f)) != n:
                fouten.append("klanten.json mist klanten")
        over = [x for x in os.listdir(werk) if x.endswith(".slot") or x == ".schrijfslot"]
        over += os.listdir(os.path.join(werk, ".sloten")) if os.path.isdir(os.path.join(werk, ".sloten")) else []
        if over:
            fouten.append(f"sloten blijven achter: {over}")

        # 3. startmenu en printer per terminal
        env = {**os.environ, "WANG_DATA": datamap, "WANG_STATION": "KASSA"}
        with open(os.path.join(datamap, "terminals.json"), "w") as f:
            json.dump({"2": {"menu": "MENU.TZA", "printer": 3},
                       "5": {"menu": "MENU.MN", "printer": 1, "pdf_test": False}}, f)
        os.makedirs(os.path.join(datamap, "stations"), exist_ok=True)
        code = ("from wang import config;s=config.station();"
                "print(s['terminal'], config.startmenu(), s['printer'], s['pdf_test'])")

        def vraag(extra=None):
            return subprocess.run([sys.executable, "-c", code], env={**env, **(extra or {})}, cwd=HIER,
                                  capture_output=True, text=True).stdout.split()

        r0 = vraag()  # nieuw station: terminal 1, geen tabelregel -> standaard
        with open(os.path.join(datamap, "stations", "KASSA.json")) as f:
            if "pdf_test" in json.load(f):
                fouten.append("nieuw stationsbestand bevat pdf_test (moet uit de terminaltabel komen)")
        with open(os.path.join(datamap, "stations", "KASSA.json"), "w") as f:
            json.dump({"terminal": 5}, f)
        r1 = vraag()  # terminal 5 -> MENU.MN, printer 1, echt afdrukken (pdf_test false in de tabel)
        r2 = vraag({"WANG_TERMINAL": "2"})  # WANG_TERMINAL wint -> TZA, printer 3, PDF (niet in de tabel)
        with open(os.path.join(datamap, "stations", "KASSA.json"), "w") as f:
            json.dump({"terminal": 5, "printer": 7, "pdf_test": True}, f)
        r3 = vraag()  # eigen printer en eigen PDF winnen van de tabel
        print(f"3. terminal/menu/printer/pdf: nieuw {r0}, T5 {r1}, WANG_TERMINAL=2 {r2}, eigen printer {r3}")
        for kreeg, wil in ((r0, ["1", "MENU.TZA", "6", "True"]), (r1, ["5", "MENU.MN", "1", "False"]),
                           (r2, ["2", "MENU.TZA", "3", "True"]), (r3, ["5", "MENU.MN", "7", "True"])):
            if kreeg != wil:
                fouten.append(f"station-instellingen: {kreeg} != {wil}")

        # 4. afdrukopdracht: terminal 5 drukt echt af op zijn printer, terminal 2 maakt een PDF
        with open(os.path.join(datamap, "printers.json"), "w") as f:
            json.dump([{"nr": i, "omschrijving": f"P{i}", "windowsnaam": "Brother HL" if i == 1 else "", "lade": 5}
                       for i in range(1, 21)], f)
        with open(os.path.join(datamap, "stations", "KASSA.json"), "w") as f:
            json.dump({"terminal": 5, "uitvoer_map": os.path.join(datamap, "uit")}, f)
        code = ("from wang import afdruk, config;nr=config.station()['printer'];"
                "pad,cmd=afdruk.druk_af(['TEST'],nr,'T',uitvoeren=False);print(repr(cmd))")
        c5 = subprocess.run([sys.executable, "-c", code], env=env, cwd=HIER, capture_output=True, text=True)
        c2 = subprocess.run([sys.executable, "-c", code], env={**env, "WANG_TERMINAL": "2"}, cwd=HIER,
                            capture_output=True, text=True)
        print(f"4. afdruk T5: {c5.stdout.strip()[-60:]}\n   afdruk T2: {c2.stdout.strip()[-60:]}")
        if "/pn=Brother HL" not in c5.stdout or "/p=15" not in c5.stdout or "/pdf=" in c5.stdout:
            fouten.append(f"terminal 5 drukt niet echt af: {c5.stdout}{c5.stderr}")
        if "/pdf=" not in c2.stdout or "/pn=" in c2.stdout:
            fouten.append(f"terminal 2 maakt geen PDF: {c2.stdout}{c2.stderr}")
        print(f"   ({aantal} stations x {n} bewerkingen in {duur:.1f} s)")
    finally:
        shutil.rmtree(datamap, ignore_errors=True)
    if fouten:
        print("MISLUKT:\n  " + "\n  ".join(fouten))
        return 1
    print("OK")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 2 and sys.argv[1] == "--werk":
        sys.path.insert(0, HIER)
        station_werk(int(sys.argv[2]))
    else:
        args = [int(a) for a in sys.argv[1:3]]
        sys.exit(main(*args))
