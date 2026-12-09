"""
Taak 10 - RAMEN VERMOGENS VERWARM (PAKKU, D12, "RAMING VAN VERMOGEN AKKUMULATIE EN CONVECTIE").

Rekent per lokaal het vermogen voor accumulatie- en convectieverwarming, met dezelfde formule als
PAKKU regel 100. Geen gegevensbestanden.
"""


def _vraag(t, r, k, w, prompt, wis=0):
    """PRINT AT(r,k[,wis]);W;: INPUT "prompt",W  -> leeg = waarde blijft."""
    t.at(r, k, wis).p(w)
    v = t.getal(prompt + "? ", 10, "", leeg=w)
    return w if v == "ESC" or isinstance(v, str) else v


def start(t, d):
    t.cls()
    t.p("RAMING VAN VERMOGEN AKKUMULATIE EN CONVECTIE")
    T, G, H, M, B = 22, 2, 2.6, 2, 0
    while True:
        o1 = o2 = 0.0
        t.at(1, 0, 40)
        lokaal = t.input("NUMMER OF NAAM VAN LOKAAL(0=einde)", 30)
        if lokaal.strip() in ("0", "ESC"):
            return
        T = _vraag(t, 2, 0, T, "GEVRAAGDE TEMPERATUUR")
        t.at(2, 38).box(10, 40)
        for r, s in [(3, "1=1 BUITENMUUR GEISOLEERD"), (4, "2=2 BUITENMUREN GEISOLEERD"),
                     (5, "3=3 BUITENMUREN GEISOLEERD"), (7, "4=1 BUITENMUUR NIET GEISOLEERD"),
                     (8, "5=2 BUITENMUREN NIET GEISOLEERD"), (9, "6=3 BUITENMUREN NIET GEISOLEERD"),
                     (11, "PLAT DAK TELT ALS BUITENMUUR")]:
            t.at(r, 40).p(s)
        M = _vraag(t, 4, 0, M, "AANT BUITENMUREN")
        G = _vraag(t, 5, 0, G, "GLAS ENKEL=1/DUBBEL=2") or 1
        H = _vraag(t, 6, 0, H, "HOOGTE LOKAAL")
        t.at(8, 0).p("BEREKENEN OPPERVLAKTE")
        while True:
            L = _vraag(t, 9, 0, 0, "LENGTE (0=EINDE)", 35)
            if L == 0:
                break
            B = _vraag(t, 10, 0, B, "BREEDTE(- IS AFTREKKEN)", 35)
            o1 += L * B
        t.at(12, 0).p("BEREKENEN GLASOPPERVLAKTE - BUITENDEUR GEREKEND ALS GLAS")
        while True:
            L = _vraag(t, 13, 0, 0, "HOOGTE RAAM (0=EINDE)", 35)
            if L == 0:
                break
            B = _vraag(t, 14, 0, B, "BREEDTE RAAM", 35)
            o2 += L * B
        P = (.1 + .1 * M + (.04 * M / G + .115) * o1 + .7 * o2 / G) * T * H / 22 / 2.6
        P1 = int(P / 1.8 * 100) / 100
        P2 = P - 1.5 * 1.5
        t.at(16, 0, 160).p("VERMOGEN AKKUMULATIE", float(f"{P:.13g}"), "kW  of  VERMOGEN CONVECTIE", P1, "kW")
        t.at(17, 0).p("VERMOGEN AKKUMULATIE", float(f"{P2:.13g}"), "kW met ingebouwd element van 1.5 kW")
