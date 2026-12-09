r"""
maak_runtime.py - zet een draagbare Python (met PySide6 en pywin32) in BASIC2C\RUNTIME\python.

Zo werkt BASIC2C op een andere PC zonder dat Python daar geïnstalleerd moet worden
(START_MENU.bat gebruikt RUNTIME\python\pythonw.exe als die er is).

    python maak_runtime.py

Kopieert de Python-installatie van deze PC (zonder zijn extra pakketten) en daarna enkel de
bestanden van de pakketten die BASIC2C nodig heeft, volgens hun RECORD-lijst. Niets wordt gedownload.
"""
import csv
import os
import shutil
import sys
import sysconfig

PAKKETTEN = ["pyside6_essentials", "shiboken6", "pywin32"]
HIER = os.path.dirname(os.path.abspath(__file__))
DOEL = os.path.join(os.path.dirname(HIER), "RUNTIME", "python")
OVERSLAAN = {"Doc", "include", "libs", "tcl", "Tools", "Scripts", "__pycache__", "site-packages", "test",
             "idlelib", "tkinter", "turtledemo", "ensurepip", "lib2to3"}


def kopieer_python():
    bron = sys.base_prefix
    print(f"Python {sys.version.split()[0]} uit {bron}")

    def negeer(map_, namen):
        return [n for n in namen if n in OVERSLAAN or n.endswith(".pyc")]
    shutil.copytree(bron, DOEL, ignore=negeer, dirs_exist_ok=True)
    os.makedirs(os.path.join(DOEL, "Lib", "site-packages"), exist_ok=True)


def zoek_distinfo(naam):
    for sp in {sysconfig.get_paths()["purelib"], *__import__("site").getsitepackages(),
               __import__("site").getusersitepackages()}:
        if not os.path.isdir(sp):
            continue
        for d in os.listdir(sp):
            if d.lower().startswith(naam.lower() + "-") and d.endswith(".dist-info"):
                return sp, d
    raise SystemExit(f"Pakket {naam} niet gevonden: eerst 'python -m pip install -r requirements.txt'")


def kopieer_pakket(naam):
    sp, di = zoek_distinfo(naam)
    doel_sp = os.path.join(DOEL, "Lib", "site-packages")
    n = 0
    with open(os.path.join(sp, di, "RECORD"), encoding="utf-8") as f:
        for rij in csv.reader(f):
            rel = rij[0]
            if rel.startswith("..") or "__pycache__" in rel:
                continue
            src = os.path.join(sp, rel)
            if os.path.isfile(src):
                dst = os.path.join(doel_sp, rel)
                os.makedirs(os.path.dirname(dst), exist_ok=True)
                shutil.copy2(src, dst)
                n += 1
    print(f"  {naam}: {n} bestanden")


if __name__ == "__main__":
    kopieer_python()
    for p in PAKKETTEN:
        kopieer_pakket(p)
    print(f"Klaar: {DOEL}")
