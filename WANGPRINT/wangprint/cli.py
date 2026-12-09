"""Commandline van WANGprint, compatibel met v2.0.

    wangprint <bestand> [/k=n] [/f=n] [/p | /p=pl] [/q=pl] [/pn=naam] [/qn=naam]
              [/A3] [/LS | /LC] [/c=xxx,yyy] [pad.jpg] [?]
              [/jf=pad.jpg] [/jp=pad.jpg,x,y[,b,h]] [/jall] [/pdf=pad.pdf]
    wangprint printers | lades<n> | papier<n>

Zoals in v2 telt enkel het begin van elk argument (/k=, /f=, /p= ...).
"""
from __future__ import annotations

import os
import re
from dataclasses import dataclass, field


@dataclass
class Afbeelding:
    """Een JPG-argument: pad.jpg (v2), /jf= (volledige pagina) of /jp= (positie)."""
    pad: str
    modus: str                    # "v2" (ware grootte, /c=), "vol" (/jf), "positie" (/jp)
    x_mm: float = 0
    y_mm: float = 0
    b_mm: float | None = None
    h_mm: float | None = None


@dataclass
class Opdracht:
    """Alles wat op de commandline stond, in leesbare vorm."""
    bestand: str | None = None    # None = ingebouwde testbon; "GEEN" = enkel formulier
    bestand_arg: str | None = None
    kopies: int = 1
    formulier: int | None = None
    preview: bool = False         # "/p" of "?": eerst een voorbeeld, afdrukken met de knop
    toon_venster: bool = False    # geen argumenten: instellingenvenster met testbon
    p_nummer: int | None = None
    p_lade: int | None = None
    q_nummer: int | None = None
    q_lade: int | None = None
    p_naam: str | None = None
    q_naam: str | None = None
    q_gegeven: bool = False
    a3: bool = False
    richting: str = ""            # "", "LS", "LC"
    c_x: float = -20              # /c= in 1/10 inch (v2-standaard -20,-20)
    c_y: float = -20
    afbeeldingen: list[Afbeelding] = field(default_factory=list)
    afbeelding_elke_pagina: bool = False
    pdf: str | None = None
    info: tuple[str, int | None] | None = None   # ("printers"|"lades"|"papier", n)
    waarschuwingen: list[str] = field(default_factory=list)

    @property
    def liggend(self) -> bool:
        return self.richting in ("LS", "LC")


def _int(s: str, default: int | None = None) -> int | None:
    m = re.match(r"\s*([+-]?\d+)", s or "")
    return int(m.group(1)) if m else default


def _getal(s: str) -> float:
    return float(s.strip().replace(",", "."))


def _naam_en_lade(waarde: str) -> tuple[str, int | None]:
    """/pn= en /qn=: begin van de printernaam, optioneel ",lade" erachter.

    "/pn=Brother" -> ("Brother", None); "/pn=Brother,5" -> ("Brother", 5).
    Zonder lade in /pn= geldt de lade uit /p= (bv. /p=25 /pn=Brother).
    """
    w = waarde.strip().strip('"')
    m = re.fullmatch(r"(.*?)\s*[,;]\s*(\d+)", w)
    if m and m.group(1):
        return m.group(1), int(m.group(2))
    return w, None


def _printer_spec(waarde: str) -> tuple[int | None, int | None]:
    """/p= en /q=: v2 = 1e cijfer printer, 2e cijfer lade.

    Uitbreiding voor printers vanaf 10: "/p=12,3" (printer 12, lade 3), "/p=12,"
    (printer 12) of drie cijfers "/p=123" (printer 12, lade 3).
    """
    w = waarde.strip()
    if "," in w or ";" in w:
        a, _, b = re.split(r"([,;])", w, maxsplit=1)
        return _int(a), _int(b)
    digits = re.match(r"\d+", w)
    if not digits:
        return None, None
    d = digits.group(0)
    if len(d) == 1:
        return int(d), None
    return int(d[:-1]), int(d[-1])


def parse(argv: list[str], standaard_formulier: int = 2) -> Opdracht:
    """Zet de argumenten om naar een Opdracht. Onbekende argumenten worden
    genegeerd en als waarschuwing bewaard (ze komen in het logbestand)."""
    o = Opdracht()
    args = list(argv)
    if not args:
        o.toon_venster = True
        return o

    # Info-opdrachten (v2 zocht die in de volledige commandline).
    for idx, a in enumerate(args):
        al = a.lower()
        if al == "printers":
            o.info = ("printers", None)
            return o
        m = re.fullmatch(r"(lades|papier)[ =:]?(\d*)", al)
        if m:
            n = m.group(2)
            if not n and idx + 1 < len(args) and args[idx + 1].isdigit():
                n = args[idx + 1]
            o.info = (m.group(1), int(n) if n else 0)
            return o

    # "?" (meestal op het einde): eerst een voorbeeld tonen, afdrukken pas na
    # een klik op Afdrukken (v2 toonde enkel het venster).
    if any("?" in a for a in args):
        o.preview = True

    # Eerste argument = bestand (v2: enkel als het langer dan 4 tekens is).
    eerste = args[0]
    is_optie = re.match(r"(?i)^/(k|f|p|q|pn|qn|a3|lc|ls|c|jf|jp|jall|pdf)(=|\d|$)", eerste)
    if not is_optie and eerste != "?" and not eerste.lower().endswith((".jpg", ".jpeg")):
        o.bestand_arg = eerste
        if eerste.upper() == "GEEN":
            o.bestand = "GEEN"
        rest = args[1:]
    else:
        rest = args

    for a in rest:
        al = a.lower()
        kop = al[:3]
        waarde = a[3:]
        if al.startswith("/jf="):
            o.afbeeldingen.append(Afbeelding(a[4:].strip('"'), "vol"))
        elif al.startswith("/jp="):
            delen = [d.strip() for d in a[4:].strip('"').split(",")]
            # pad mag zelf geen komma bevatten; maten in mm (decimaal met punt)
            try:
                nums = [float(d) for d in delen[1:]]
                if len(nums) not in (2, 4):
                    raise ValueError
                af = Afbeelding(delen[0], "positie", nums[0], nums[1])
                if len(nums) == 4:
                    af.b_mm, af.h_mm = nums[2], nums[3]
                o.afbeeldingen.append(af)
            except ValueError:
                o.waarschuwingen.append(f"Ongeldige /jp=: {a} (verwacht /jp=pad.jpg,x,y[,b,h] in mm)")
        elif al == "/jall":
            o.afbeelding_elke_pagina = True
        elif al.startswith("/pdf="):
            o.pdf = a[5:].strip('"')
        elif kop == "/k=" or re.fullmatch(r"/k\d+", al):
            o.kopies = max(0, _int(a[3:] if kop == "/k=" else a[2:], 1))
        elif kop == "/f=" or re.fullmatch(r"/f\d+", al):
            o.formulier = _int(a[3:] if kop == "/f=" else a[2:], standaard_formulier)
        elif al == "/p":
            o.preview = True
        elif kop == "/p=":
            o.p_nummer, o.p_lade = _printer_spec(waarde)
        elif kop == "/q=":
            o.q_nummer, o.q_lade = _printer_spec(waarde)
            o.q_gegeven = True
        elif kop == "/pn":
            naam, lade = _naam_en_lade(a[4:] if a[3:4] in ("=", ":") else a[3:])
            o.p_naam = naam
            if lade is not None:
                o.p_lade = lade
        elif kop == "/qn":
            naam, lade = _naam_en_lade(a[4:] if a[3:4] in ("=", ":") else a[3:])
            o.q_naam = naam
            if lade is not None:
                o.q_lade = lade
            o.q_gegeven = True
        elif al == "/a3":
            o.a3 = True
        elif al == "/lc":
            o.richting = "LC"
        elif al == "/ls":
            o.richting = "LS"
        elif kop == "/c=":
            try:
                xs, ys = re.split(r"[,;]", waarde, maxsplit=1)
                o.c_x, o.c_y = _getal(xs), _getal(ys)
            except ValueError:
                o.waarschuwingen.append(f"Ongeldige /c=: {a} (verwacht /c=xxx,yyy)")
        elif al.endswith(".jpg") or al.endswith(".jpeg"):
            o.afbeeldingen.append(Afbeelding(a.strip('"'), "v2"))
        elif a == "?":
            pass
        else:
            o.waarschuwingen.append(f"Onbekend argument genegeerd: {a}")

    if o.formulier is None:
        o.formulier = standaard_formulier
    return o


def zoek_bestand(arg: str, standaard_map: str) -> str | None:
    """Zoek het WANG-bestand zoals v2 (leidende \\ weg, relatief = standaardmap),
    met als extra terugval het pad zoals opgegeven."""
    kandidaten = []
    a = arg.strip('"')
    if a.startswith("\\") and not a.startswith("\\\\"):
        v2 = a[1:]
    else:
        v2 = a
    if os.path.isabs(v2):
        kandidaten.append(v2)
    else:
        kandidaten.append(os.path.join(standaard_map, v2))
    kandidaten.append(a)                       # zoals opgegeven (t.o.v. huidige map)
    kandidaten.append(os.path.abspath(a))
    for k in kandidaten:
        if os.path.isfile(k):
            return k
    return None
