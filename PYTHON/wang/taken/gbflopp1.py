r"""
Taak 29 - LEZEN WINDOWSFILES (GBFLOPP1, D52, "LEZEN WINDOWS BESTANDEN").

Op de Wang: een .txt-bestand uit C:\PRIJS\ kiezen en regel per regel kopiëren naar een DC-bestand op een
platter (standaard "LEVFILE"), waarna FILEART1 (taak 28) het verwerkt. De rest van het programma
(bootsector, FAT, directory van diskettes analyseren) gaat over diskettes en is niet overgenomen.

Python: de map komt uit instellingen.json ("prijs_map", standaard C:\PRIJS, anders BASIC2C\PRIJS);
het gekozen bestand wordt gekopieerd naar PYTHON\werkkopie\prijsfiles\<NAAM>.txt, waar taak 28 het vindt.
"""
import os
import shutil

from .. import config
from ..config import WERK
from ..gemeen import druk_return

DOEL = os.path.join(WERK, "prijsfiles")


def prijs_map():
    m = config.INSTELLINGEN.get("prijs_map")
    if m:
        return m
    for m in ("C:\\PRIJS", os.path.join(config.BRON_MAP, "PRIJS")):
        if os.path.isdir(m):
            return m
    return "C:\\PRIJS"


def bestanden():
    m = prijs_map()
    try:
        return sorted(f for f in os.listdir(m) if f.lower().endswith(".txt"))
    except OSError:
        return []


def overgezet():
    try:
        return sorted(f[:-4] for f in os.listdir(DOEL) if f.lower().endswith(".txt"))
    except OSError:
        return []


def start(t, d):
    while True:
        t.cls()
        m = prijs_map()
        t.at(2, 10)
        y = t.invoer(f"BESTAND OPHALEN VAN DIR {m} (0=EINDE/ok=RETURN) : "[:70], 2).strip()
        if y in ("0", "ESC"):
            return
        lijst = bestanden()
        if not lijst:
            druk_return(t, f"GEEN .TXT-BESTANDEN IN {m}"[:60], 10, 10)
            return
        o3 = None
        start_i = 0
        while o3 is None:
            t.cls()
            t.at(0, 1).p(f"INHOUD VAN DIRECTORY {m} is :")
            for i, f in enumerate(lijst[start_i:start_i + 15]):
                p = os.path.join(m, f)
                t.at(2 + i, 1).p(f"{start_i + i + 1:3d} = {f:<40}{os.path.getsize(p):>12,d}")
            t.at(20, 0, 79)
            x = t.getal("WELKE FILE COPIEREN (RETURN=VERVOLG / 0=EINDE) : ", 4, "", leeg=-1)
            if x == 0 or x == "ESC":
                break
            if x == -1:
                start_i = start_i + 15 if start_i + 15 < len(lijst) else 0
                continue
            if isinstance(x, int) and 1 <= x <= len(lijst):
                o3 = x
        if o3 is None:
            continue
        bron = os.path.join(m, lijst[o3 - 1])
        t.cls()
        t.p(f"BESTAND : {lijst[o3 - 1]} WORDT GEKOPIEERD NAAR DE WERKKOPIE")
        t.at(23, 0).omgekeerd(True).p(" WERKKOPIE - het bestand gaat naar PYTHON\\werkkopie\\prijsfiles ").omgekeerd(False)
        t.at(11, 10)
        naam = t.invoer("GEEF FILENAAM : ", 8, "LEVFILE").strip().upper()
        if naam in ("", ".", "0"):
            continue
        with open(bron, "rb") as f:
            inhoud = f.read()
        regels = inhoud.splitlines()
        rl = max((len(r) for r in regels), default=0)
        t.at(13, 20).p(f"RECORDLENGTE MS-DOS FILE : {rl}")
        t.at(14, 20).p(f"LENGTE MS-DOS FILE (BYTE): {len(inhoud)}   REGELS: {len(regels)}")
        t.at(16, 10)
        if t.getal("FILE TRANSFEREN (JA=1 / NEE=RETURN) : ", 1, "", leeg=0) != 1:
            continue
        os.makedirs(DOEL, exist_ok=True)
        with d.lock, d.schrijfslot():
            shutil.copyfile(bron, os.path.join(DOEL, naam + ".txt"))
            d.log(f"PRIJSFILE {naam}: gekopieerd uit {bron} ({len(regels)} regels)")
        druk_return(t, f"{naam} OVERGEZET ({len(regels)} REGELS)", 18, 10)
