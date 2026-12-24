"""
MN 5 - FACTUUR VERSTUREN MET PEPPOL (DOCPEPPOL). Nieuw in Python, bestaat niet in global5 (Alain 23-12-2026).

Een bestaande factuur los via PEPPOL versturen met BASIC2C\\PEPPOL\\OUT\\peppol_txt.py (zoals FCTMAIL1 bij
PEPPOL = KLANT/TEST, maar zonder wachtrij FACMAIL en zonder mail):
  1. eerst een droge run (--droog): het scherm toont factuur, PEPPOL-ontvanger en lijnen, er gaat niets weg;
  2. na bevestiging (1) de echte verzending; mislukt die, dan staat de reden op het scherm.
Teststand ("peppol_test", standaard aan): altijd met --test (playground van recommand.eu, niet naar de klant).
De uitvoer staat in <uitvoer>\\wangprint\\peppol_nnnnn.log. Er wordt niets gewijzigd in de boekhouding.
"""
import os
import subprocess
import sys

from .. import config
from ..gemeen import druk_return


def voer_uit(nr5, opties):
    """peppol_txt.py nr5 + opties. Geeft (ok, regels uitvoer)."""
    script = os.path.join(config.BRON_MAP, "PEPPOL", "OUT", "peppol_txt.py")
    if not os.path.exists(script):
        return False, ["ERROR - PEPPOL-programma niet gevonden (PEPPOL\\OUT\\peppol_txt.py)"]
    env = dict(os.environ, PEPPOL=f'["{config.server_pad("UITGFACT")}", "PDF", "XML"]', PYTHONIOENCODING="utf-8")
    py = sys.executable.replace("pythonw.exe", "python.exe")
    try:
        r = subprocess.run([py, script, nr5] + opties, cwd=os.path.dirname(script), env=env, timeout=300,
                           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.SubprocessError) as e:
        return False, [f"ERROR - {e}"]
    uit = r.stdout + r.stderr
    try:
        m = os.path.join(config.uitvoer_map(), "wangprint")
        os.makedirs(m, exist_ok=True)
        with open(os.path.join(m, f"peppol_{nr5}.log"), "ab") as f:
            f.write(uit)
    except OSError:
        pass
    return r.returncode == 0, [x.rstrip() for x in uit.decode("utf-8", "replace").splitlines() if x.strip()]


def reden(regels):
    fouten = ([x for x in regels if "ERROR" in x or "Error" in x] or [x for x in regels if "mislukt" in x]
              or regels or ["ONBEKENDE FOUT"])
    return fouten[-1].strip()


def samenvatting(regels):
    """De regels van de droge run tussen 'Factuur:' en de payload."""
    uit, bezig = [], False
    for x in regels:
        if x.startswith("Factuur:"):
            bezig = True
        if x.startswith("--- PAYLOAD"):
            break
        if bezig:
            uit.append(x)
    return uit


class DocPeppol:
    def __init__(self, t):
        self.t = t

    def run(self):
        t = self.t
        while True:
            test = config.station().get("peppol_test", True)
            t.cls()
            t.at(0, 5).p("FACTUUR VERSTUREN MET PEPPOL")
            if test:
                t.at(0, 45).p("** TESTSTAND (playground) **")
            t.at(2, 0, 80)
            nr = t.getal("FACTUURNR (0=EINDE) : ", 7, leeg=0)
            if not isinstance(nr, (int, float)) or nr <= 0:
                return
            if nr > 99999:
                continue
            nr5 = f"{int(nr):05d}"
            t.at(3, 0, 80)
            pdf = t.getal("PDF MEESTUREN: NIET=2 / WEL=1 (0=TERUG) : ", 2, leeg=1)
            if not isinstance(pdf, (int, float)) or pdf not in (1, 2):
                continue
            opties = (["--test"] if test else []) + (["--pdf"] if pdf == 1 else [])
            t.at(5, 0, 80).p("FACTUUR WORDT NAGEKEKEN ...")
            ok, regels = voer_uit(nr5, opties + ["--droog"])
            t.at(5, 0, 80)
            if not ok or not samenvatting(regels):
                t.at(19, 0, 80).p(("PEPPOL: " + reden(regels))[:79])
                druk_return(t, "FACTUUR KAN NIET VERSTUURD WORDEN", 22, 0)
                continue
            for i, x in enumerate(samenvatting(regels)[:12]):
                t.at(5 + i, 0, 80).p(x[:79])
            if test:
                t.at(18, 0, 80).p("TESTSTAND: naar de PLAYGROUND van recommand.eu, NIET naar de klant")
            t.at(20, 0, 80)
            if t.getal("VERSTUREN MET PEPPOL (1=JA / 0=NEE) : ", 2, leeg=0) != 1:
                druk_return(t, "NIET VERSTUURD", 22, 0)
                continue
            t.at(20, 0, 80).p("BEZIG MET VERSTUREN ...")
            ok, regels = voer_uit(nr5, opties)
            t.at(20, 0, 80)
            if ok:
                druk_return(t, f"FACTUUR {nr5} VERSTUURD MET PEPPOL" + (" (PLAYGROUND)" if test else ""), 22, 0)
            else:
                t.at(21, 0, 80).p(("PEPPOL: " + reden(regels))[:79])
                druk_return(t, "Fout bij versturen naar PEPPOL", 22, 0)


def start(t, d=None):
    DocPeppol(t).run()
