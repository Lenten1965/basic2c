r"""
AF 24 - IN GROEP FACTUREN CONVERTEREN NAAR PDF (FCTPDF, D52).

Zoals global5: toont de laatste PDF-factuur (KLIENTA A1(51)) en de laatste uitgaande factuur (UFAKAmj U(28)),
vraagt een start- en eindfactuur en maakt voor elke factuur met WANGprint (/k=1 /f=5) van UITGFACT\UFCnnnnn.TXT
het bestand UITGFACT\PDF\UFCnnnnn.pdf. Daarna A1(51) = eindfactuur in KLIENTA.
In deze versie: de UITGFACT-map van de SERVER2012-kopie, KLIENTA in de werkkopie (overlay), WANGprint via
afdruk.wangprint_py() met /pdf= (geen omweg via c:\wangprint\info.pdf).
"""
import os
import subprocess
import sys

from .. import afdruk, config
from ..gemeen import wnum
from ..platters import open_platter, schrijf_da
from ..relaties import dc, vergeet_cache


class Fctpdf:
    def __init__(self, t, d):
        self.t, self.d = t, d
        self.d1 = int(d.datum.strftime("%d%m%y"))
        self.uitgfact = config.server_pad("UITGFACT")

    def g(self, prompt, lengte):
        while True:
            v = self.t.getal(prompt, lengte)
            if isinstance(v, (int, float)):
                return int(v)

    def run(self):
        t = self.t
        m, j = self.d1 // 100 % 100, self.d1 % 10
        try:
            u = [None] + list(dc("D23", f"UFAKA{m * 10 + j:03d}")[:28])
        except KeyError:
            u = [None] + [0.0] * 28
        t.cls()
        t.at(0, 5).p("IN GROEP FACTUREN CONVERTEREN NAAR PDF - ALAIN -")
        t.at(2, 30, 49).p("PRINTER : PDF- /A4")
        while True:  # 1080
            t.at(10, 0, 79)
            z = self.g("1=FACTUREN CONVERTEREN (0=EINDE):", 3)
            if z <= 0:
                return
            if z != 1:
                continue
            while True:  # 1130
                a1 = [None] + list(dc("D19", "KLIENTA")[:55])
                t.at(7, 50, 39).p("LAATSTE PDF FACT : ", wnum(a1[51]))
                f0 = int(u[28]) % 10 ** 5 - 1
                t.at(8, 50, 39).p("LAATSTE UITG FACT: ", wnum(f0))
                t.at(12, 0, 79)
                sf0 = self.g("GEEF STARTFACTUUR (0=EINDE):", 6)
                if sf0 == 0:
                    break
                if not 0 < sf0 <= 99999:
                    continue
                while True:
                    t.at(13, 0, 79)
                    sf1 = self.g("GEEF EINDFACTUUR:", 6)
                    if sf1 <= 0 or (sf1 <= 99999 and sf1 >= sf0):
                        break
                if sf1 <= 0:
                    continue
                for f01 in range(sf0, sf1 + 1):
                    self.pdf(f01)
                    t.at(16, 10).p("FACTUUR : ", wnum(f01), " is afgewerkt")
                self.klienta(sf1)

    def pdf(self, f01):
        t = self.t
        bron = os.path.join(self.uitgfact, f"UFC{f01:05d}.TXT")
        pdfmap = os.path.join(self.uitgfact, "PDF")
        os.makedirs(pdfmap, exist_ok=True)
        doel = os.path.join(pdfmap, f"UFC{f01:05d}.pdf")
        try:
            if not os.path.exists(bron):
                raise OSError(bron)
            if os.path.exists(doel):
                os.remove(doel)
            py = sys.executable.replace("pythonw.exe", "python.exe")
            wp = afdruk.wangprint_py()
            subprocess.run([py, wp, bron, "/k=1", "/f=5", f"/pdf={doel}"], cwd=os.path.dirname(wp), timeout=120,
                           check=True, capture_output=True,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if not os.path.exists(doel):
                raise OSError(doel)
        except (OSError, subprocess.SubprocessError):
            t.at(20, 0, 79).p("Fout bij aanmaken pdf bestand ", wnum(f01), " (DRUK RETURN): ")
            t.invoer(None, 4)

    def klienta(self, sf1):
        """BIJWERKEN KLIENTA FILE (1730): A1(51) = SF1 (het bezet zetten wordt niet nagebootst)."""
        p = open_platter("D19")
        begin = p.catalogus()["KLIENTA"][0]
        rec, _ = p.waarden(begin)
        rec = list(rec)
        rec[50] = float(sf1)
        schrijf_da("D19", begin, rec, "FCTPDF KLIENTA A1(51)")
        vergeet_cache()


def start(t, d):
    Fctpdf(t, d).run()
