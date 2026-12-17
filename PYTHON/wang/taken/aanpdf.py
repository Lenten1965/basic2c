r"""
AF 25 - AANMANINGEN CONVERTEREN NAAR PDF (AANPDF, D52).

Zoals global5: voor elke lijn 2 .. FE(1,2)-1 van AANMAIL (D18: klant, datum aanmaning) wordt van
KLANT\<jaar>\Annnnn-ddmmjj.txt met WANGprint (/k=1 /f=2) het bestand Annnnn-ddmmjj.pdf gemaakt (zelfde map).
Bestaat het .txt-bestand niet, dan een melding en verder met de volgende lijn. AANMAIL wordt niet gewijzigd.
In deze versie: de KLANT-map van de SERVER2012-kopie, WANGprint via afdruk.wangprint_py() met /pdf=.
"""
import os
import subprocess
import sys

from .. import afdruk, config
from ..gemeen import wnum
from ..relaties import dc


class Aanpdf:
    def __init__(self, t, d):
        self.t, self.d = t, d
        d1 = int(d.datum.strftime("%d%m%y"))
        self.nd = f"{(2000 if d1 % 100 < 80 else 1900) + d1 % 100:04d}"

    def run(self):
        t = self.t
        t.cls()
        t.at(0, 5).p("AANMANINGEN CONVERTEREN NAAR PDF - ALAIN -")
        t.at(2, 30, 49).p("PRINTER : PDF- /A4")
        while True:  # 1050
            t.at(10, 0, 79)
            z = t.getal("1=AANMANINGEN CONVERTEREN (0=EINDE):", 3, leeg=1)
            if not isinstance(z, (int, float)):
                continue
            if z <= 0:
                return
            if z != 1:
                continue
            fe = [float(x) for x in dc("D18", "AANMAIL")[:2000]]
            sf0, sf1 = 2, int(fe[1]) - 1
            if sf1 < sf0:
                t.at(20, 0, 79).p("GEEN AANMANINGEN TE CONVERTEREN (DRUK RETURN): ")
                t.invoer(None, 4)
                return
            for f01 in range(sf0, sf1 + 1):
                k, dat = int(fe[2 * f01 - 2]), int(fe[2 * f01 - 1])
                self.pdf(k, dat)

    def pdf(self, k, dat):
        t = self.t
        basis = os.path.join(config.J_MAP, "KLANT", self.nd, f"A{k:05d}-{dat:06d}")
        if not os.path.exists(basis + ".txt"):
            t.at(20, 0, 79).p("Aanmaningsbestand bestaat niet bij klant:", wnum(k), " (DRUK RETURN): ")
            t.invoer(None, 4)
            return
        doel = basis + ".pdf"
        try:
            if os.path.exists(doel):
                os.remove(doel)
            py = sys.executable.replace("pythonw.exe", "python.exe")
            wp = afdruk.wangprint_py()
            subprocess.run([py, wp, basis + ".txt", "/k=1", "/f=2", f"/pdf={doel}"], cwd=os.path.dirname(wp),
                           timeout=120, check=True, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not os.path.exists(doel):
                raise OSError(doel)
        except (OSError, subprocess.SubprocessError):
            t.at(20, 0, 79).p("Fout bij aanmaken pdf bestand vr  klant:", wnum(k), " (DRUK RETURN): ")
            t.invoer(None, 4)
            return
        afdruk.open_bestand(doel)  # Alain 17-12: elke PDF meteen openen (webversie: openen en downloaden)
        t.at(16, 10).p("AANMANING VR KL. : ", wnum(k), " is afgewerkt")


def start(t, d):
    Aanpdf(t, d).run()
