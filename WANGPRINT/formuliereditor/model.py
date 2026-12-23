"""Gegevensmodel van de formulier-editor: formulieren.toml lezen en schrijven.

Dit deel gebruikt geen Qt en kan apart getest worden.

Indeling van formulieren.toml (zie ook de uitleg bovenaan dat bestand):

    [stijl]              huiskleur
    [formulier.N]        naam, briefhoofd, overlays, tekst_x, tekst_y, ...
    [[overlay.naam]]     de elementen van een onderdeel (overlay), in tekenvolgorde

In de editor heet een overlay een "onderdeel": een briefhoofd, een factuurkader,
een voetregel of de KOPIE-stempel. Een formulier is een briefhoofd plus een
lijst onderdelen.

In het geheugen worden "lijnen"-elementen (meerdere lijnen in één element)
opgesplitst in losse "lijn"-elementen, zodat elke lijn apart te verslepen is.
Bij het opslaan worden opeenvolgende lijnen met dezelfde dikte en kleur weer
samengevoegd tot één "lijnen"-element, zodat het bestand compact blijft.
"""
from __future__ import annotations

import copy
import datetime as _dt
import math
import os
import re
import shutil
import tomllib

# Onderdeel dat wangprint gebruikt voor de KOPIE-stempel (/f=+20 en kopies).
KOPIE = "kopie"

# Formulieren 0-9 zijn bruikbaar: /f=+10 en /f=+20 zijn opties in wangprint.
MAX_FORMULIER = 9

# Volgorde van de sleutels bij het wegschrijven (leesbaarheid van het bestand).
ELEMENT_SLEUTELS = ["soort", "x", "y", "x1", "y1", "x2", "y2", "b", "h", "draai",
                    "draai_rond_oorsprong", "tekst", "font", "pt", "kleur", "vet",
                    "cursief", "onderlijnd", "dikte", "bestand", "lijnen"]
FORMULIER_SLEUTELS = ["naam", "briefhoofd", "briefhoofd_pagina1", "overlays", "per_afdruk",
                      "kopie_stempel_op_kopies", "tekst_x", "tekst_x_liggend",
                      "tekst_y", "paginanummer", "cr_vanaf", "cr_naar", "pagina_einde"]

KOP = """\
# WANGprint - formulieren en briefhoofden
#
# Dit bestand wordt bijgehouden met de formulier-editor (formuliereditor.py).
# Met de hand aanpassen mag ook; de editor bewaart alle sleutels, maar
# schrijft het commentaar opnieuw.
#
# Alle posities zijn in 1/100 inch, gemeten vanaf de oorsprong (zie
# config.toml: oorsprong), net zoals in WANGprint v2.
#
# Elementen:
#   { soort = "tekst", x, y, tekst, font, pt, kleur, vet, cursief, onderlijnd, b, h, draai }
#       b = breedte van het tekstvak (tekst loopt dan door op een volgende regel)
#       h = hoogte van het tekstvak (wat niet past, valt weg)
#       draai = rotatie in graden rond (x, y)
#       meerdere regels: gebruik \\n in de tekst of een tekst tussen \"\"\"
#   { soort = "lijn", x1, y1, x2, y2, dikte, kleur }
#   { soort = "lijnen", lijnen = [[x1, y1, x2, y2], ...], dikte, kleur }
#   { soort = "kader", x, y, b, h, dikte, kleur }
#   { soort = "afbeelding", x, y, b, h, bestand }   (bestand relatief t.o.v. deze map)
#
# Kleuren: namen zoals limegreen, red, black, gray, lightgray of #RRGGBB.
# Zonder kleur wordt de huiskleur gebruikt ([stijl] huiskleur).
"""

FORMULIER_UITLEG = """\
# --------------------------------------------------------------------------
# Formulieren: /f=N (N = 0 tot 9), +20 = KOPIE-stempel
#   briefhoofd   : onderdeel met logo en firmanaam ("" = geen)
#   briefhoofd_pagina1 : true = briefhoofd enkel op de eerste pagina
#   overlays     : onderdelen die altijd getekend worden, in deze volgorde
#   per_afdruk   : onderdeel per afdruk (/k=): 1ste afdruk het eerste, 2de het
#                  tweede ... (zoals de verwittigingsbrief: werkbon, attest, brief)
#   kopie_stempel_op_kopies : false = geen KOPIE-stempel op de 2de, 3de ... afdruk
#   tekst_x/y    : verschuiving van de WANG-tekst (v2: -25 / 0 / 200 ...)
#   tekst_x_liggend : verschuiving bij /LS en /LC (anders tekst_x)
#   cr_vanaf/cr_naar : bij CR met Y >= cr_vanaf springt Y naar cr_naar (v2-gedrag)
#   pagina_einde : (blanco) nieuwe pagina bij CR als Y groter is
#   paginanummer : paginanummer rechtsboven
# --------------------------------------------------------------------------
"""


class ModelFout(Exception):
    """Fout in formulieren.toml of bij het opslaan; de tekst is voor de gebruiker."""


# ---------------------------------------------------------------------------
# Lezen
# ---------------------------------------------------------------------------
def lees(pad: str) -> dict:
    """Leest formulieren.toml en geeft het model voor de editor terug."""
    try:
        with open(pad, "rb") as f:
            ruw = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ModelFout(f"{os.path.basename(pad)} is geen geldig TOML-bestand:\n{e}") from e
    return naar_model(ruw)


def naar_model(ruw: dict) -> dict:
    """Zet de inhoud van formulieren.toml om naar het model van de editor.

    Enkel "lijnen" wordt opgesplitst; al de rest blijft zoals het is, ook
    sleutels die de editor niet kent.
    """
    data = copy.deepcopy(ruw)
    data.setdefault("stijl", {})
    data.setdefault("formulier", {})
    overlays = data.setdefault("overlay", {})
    for naam, elementen in overlays.items():
        overlays[naam] = splits_lijnen(elementen)
    return data


def splits_lijnen(elementen: list[dict]) -> list[dict]:
    """Elk "lijnen"-element wordt een reeks losse "lijn"-elementen."""
    uit = []
    for el in elementen:
        if el.get("soort") == "lijnen":
            gemeen = {k: v for k, v in el.items() if k not in ("soort", "lijnen")}
            for x1, y1, x2, y2 in el.get("lijnen", []):
                uit.append({"soort": "lijn", "x1": x1, "y1": y1, "x2": x2, "y2": y2, **gemeen})
        else:
            uit.append(el)
    return uit


# ---------------------------------------------------------------------------
# Schrijven
# ---------------------------------------------------------------------------
def voeg_lijnen_samen(elementen: list[dict]) -> list[dict]:
    """Opeenvolgende "lijn"-elementen met dezelfde opmaak worden één "lijnen"-element.

    Een losse lijn blijft een "lijn". De tekenvolgorde verandert niet.
    """
    uit: list[dict] = []
    groep: list[dict] = []

    def opmaak(el):
        return tuple(sorted((k, v) for k, v in el.items()
                            if k not in ("soort", "x1", "y1", "x2", "y2")))

    def sluit_groep():
        if len(groep) == 1:
            uit.append(groep[0])
        elif groep:
            nieuw = {"soort": "lijnen"}
            nieuw.update(dict(opmaak(groep[0])))
            nieuw["lijnen"] = [[g["x1"], g["y1"], g["x2"], g["y2"]] for g in groep]
            uit.append(nieuw)
        groep.clear()

    for el in elementen:
        if el.get("soort") == "lijn" and all(k in el for k in ("x1", "y1", "x2", "y2")):
            if groep and opmaak(groep[0]) != opmaak(el):
                sluit_groep()
            groep.append(el)
        else:
            sluit_groep()
            uit.append(el)
    sluit_groep()
    return uit


def naar_toml(data: dict) -> str:
    """Schrijft het model als tekst in het formaat van formulieren.toml."""
    regels = [KOP]

    # Andere tabellen dan stijl/formulier/overlay (bv. later toegevoegd) blijven bewaard.
    for sleutel, waarde in data.items():
        if sleutel in ("formulier", "overlay"):
            continue
        if isinstance(waarde, dict):
            regels.append(f"[{_sleutel(sleutel)}]")
            regels += _sleutelwaarden(waarde, [])
            regels.append("")
        else:
            # Losse waarde bovenaan: moet vóór de eerste tabel staan.
            regels.insert(1, f"{_sleutel(sleutel)} = {_waarde(waarde)}")

    regels.append(FORMULIER_UITLEG.rstrip("\n"))
    for code in sorted(data.get("formulier", {}), key=_sorteer_code):
        regels.append(f"[formulier.{_sleutel(code)}]")
        regels += _sleutelwaarden(data["formulier"][code], FORMULIER_SLEUTELS)
        regels.append("")

    overlays = data.get("overlay", {})
    leeg = [n for n, els in overlays.items() if not els]
    if leeg:
        regels.append("# Onderdelen zonder elementen")
        regels.append("[overlay]")
        regels += [f"{_sleutel(n)} = []" for n in leeg]
        regels.append("")
    for naam, elementen in overlays.items():
        if not elementen:
            continue
        regels.append("# " + "-" * 74)
        regels.append(f"# Onderdeel {naam}: {gebruik_tekst(data, naam)}")
        regels.append("# " + "-" * 74)
        for el in voeg_lijnen_samen(elementen):
            regels.append(f"[[overlay.{_sleutel(naam)}]]")
            regels += _sleutelwaarden(el, ELEMENT_SLEUTELS)
            regels.append("")
    return "\n".join(regels).rstrip("\n") + "\n"


def gebruik_tekst(data: dict, naam: str) -> str:
    """Leesbare beschrijving van welke formulieren een onderdeel gebruiken."""
    if naam == KOPIE:
        return "KOPIE-stempel (/f=+20 en elke kopie)"
    codes = gebruikt_door(data, naam)
    if not codes:
        return "door geen enkel formulier gebruikt"
    namen = [f"{c} ({data['formulier'][c].get('naam', '')})" for c in codes]
    return "gebruikt door formulier " + ", ".join(namen)


def gebruikt_door(data: dict, naam: str) -> list[str]:
    """Codes van de formulieren die dit onderdeel als briefhoofd of overlay gebruiken."""
    uit = []
    for code in sorted(data.get("formulier", {}), key=_sorteer_code):
        f = data["formulier"][code]
        if (f.get("briefhoofd") == naam or naam in f.get("overlays", [])
                or naam in f.get("per_afdruk", [])):
            uit.append(code)
    return uit


def schrijf(data: dict, pad: str, reservekopie: bool = True) -> str | None:
    """Slaat het model op in pad. Geeft het pad van de reservekopie terug.

    De tekst wordt eerst opnieuw ingelezen en vergeleken met het model: zo kan
    een fout in de editor nooit een onbruikbaar formulieren.toml achterlaten.
    Het oude bestand gaat naar de map "reservekopie" ernaast (de laatste 20).
    """
    tekst = naar_toml(data)
    controle = naar_model(tomllib.loads(tekst))
    if _normaliseer(controle) != _normaliseer(data):
        raise ModelFout("Interne fout: het opgeslagen bestand zou niet gelijk zijn aan "
                        "het formulier in de editor. Er is niets opgeslagen.")

    kopie_pad = None
    if reservekopie and os.path.exists(pad):
        map_ = os.path.join(os.path.dirname(pad), "reservekopie")
        os.makedirs(map_, exist_ok=True)
        stempel = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
        basis = os.path.splitext(os.path.basename(pad))[0]
        kopie_pad = os.path.join(map_, f"{basis}_{stempel}.toml")
        shutil.copy2(pad, kopie_pad)
        oud = sorted(f for f in os.listdir(map_) if f.startswith(basis + "_"))
        for f in oud[:-20]:
            try:
                os.remove(os.path.join(map_, f))
            except OSError:
                pass

    # Eerst naar een tijdelijk bestand, dan vervangen: nooit een half bestand.
    tijdelijk = pad + ".nieuw"
    with open(tijdelijk, "w", encoding="utf-8", newline="\n") as f:
        f.write(tekst)
    os.replace(tijdelijk, pad)
    return kopie_pad


def _normaliseer(data: dict):
    """Vergelijkbare vorm: getallen als float (1 == 1.0)."""
    if isinstance(data, dict):
        return {k: _normaliseer(v) for k, v in data.items()}
    if isinstance(data, list):
        return [_normaliseer(v) for v in data]
    if isinstance(data, (int, float)) and not isinstance(data, bool):
        return float(data)
    return data


# -- TOML-opmaak -------------------------------------------------------------
_KALE_SLEUTEL = re.compile(r"^[A-Za-z0-9_-]+$")


def _sorteer_code(code: str):
    return (0, int(code)) if code.isdigit() else (1, code)


def _sleutel(s: str) -> str:
    return s if _KALE_SLEUTEL.match(s) else _string(s)


def _sleutelwaarden(d: dict, volgorde: list[str]) -> list[str]:
    sleutels = [k for k in volgorde if k in d] + [k for k in d if k not in volgorde]
    return [f"{_sleutel(k)} = {_waarde(d[k], k)}" for k in sleutels]


def _string(s: str) -> str:
    """Basisstring met escapes (één regel)."""
    uit = []
    for c in s:
        if c == "\\":
            uit.append("\\\\")
        elif c == '"':
            uit.append('\\"')
        elif c == "\n":
            uit.append("\\n")
        elif c == "\t":
            uit.append("\\t")
        elif ord(c) < 0x20 or ord(c) == 0x7F:
            uit.append(f"\\u{ord(c):04X}")
        else:
            uit.append(c)
    return '"' + "".join(uit) + '"'


def _meerregelig(s: str) -> str:
    """Tekst over meerdere regels tussen \"\"\" (zoals de adresblokken)."""
    uit = []
    for c in s:
        if c == "\\":
            uit.append("\\\\")
        elif c == '"':
            uit.append('\\"')
        elif c == "\n":
            uit.append("\n")
        elif c == "\t":
            uit.append("\\t")
        elif ord(c) < 0x20 or ord(c) == 0x7F:
            uit.append(f"\\u{ord(c):04X}")
        else:
            uit.append(c)
    return '"""\n' + "".join(uit) + '"""'


def getal(v: float) -> int | float:
    """Rondt af op 0,1 en geeft een int als het een geheel getal is."""
    v = round(float(v), 1)
    return int(v) if v == int(v) else v


def _waarde(v, sleutel: str = "") -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v):
            raise ModelFout(f"Ongeldig getal bij '{sleutel}'")
        return repr(v) if v != int(v) else f"{int(v)}.0"
    if isinstance(v, str):
        return _meerregelig(v) if "\n" in v else _string(v)
    if isinstance(v, list):
        if sleutel == "lijnen":
            # Drie lijnen per regel, zoals in het oorspronkelijke bestand.
            delen = [_waarde(x) for x in v]
            rijen = [", ".join(delen[i:i + 3]) for i in range(0, len(delen), 3)]
            return "[\n  " + ",\n  ".join(rijen) + ",\n]"
        return "[" + ", ".join(_waarde(x) for x in v) + "]"
    if isinstance(v, dict):
        return "{ " + ", ".join(f"{_sleutel(k)} = {_waarde(w, k)}" for k, w in v.items()) + " }"
    raise ModelFout(f"Onbekend type bij '{sleutel}': {type(v).__name__}")


# ---------------------------------------------------------------------------
# Bewerkingen op het model
# ---------------------------------------------------------------------------
def nieuw_element(soort: str, x: float, y: float) -> dict:
    """Nieuw element met redelijke beginwaarden op (x, y)."""
    x, y = getal(x), getal(y)
    if soort == "tekst":
        return {"soort": "tekst", "x": x, "y": y, "tekst": "Nieuwe tekst",
                "font": "Arial", "pt": 11}
    if soort == "lijn":
        return {"soort": "lijn", "x1": x, "y1": y, "x2": getal(x + 200), "y2": y, "dikte": 1}
    if soort == "kader":
        return {"soort": "kader", "x": x, "y": y, "b": 200, "h": 100, "dikte": 1}
    if soort == "afbeelding":
        return {"soort": "afbeelding", "x": x, "y": y, "b": 100, "h": 100, "bestand": ""}
    raise ValueError(soort)


def verschuif(el: dict, dx: float, dy: float):
    """Verschuift een element over (dx, dy) op het blad (1/100 inch).

    Bij de KOPIE-stempel (draai_rond_oorsprong) liggen x en y in het gedraaide
    assenstelsel; de verschuiving wordt dan eerst terug gedraaid.
    """
    if el.get("soort") == "lijn":
        for a, d in (("x1", dx), ("x2", dx), ("y1", dy), ("y2", dy)):
            el[a] = getal(el.get(a, 0) + d)
        return
    hoek = el.get("draai_rond_oorsprong")
    if hoek:
        r = math.radians(float(hoek))
        dx, dy = (dx * math.cos(r) + dy * math.sin(r),
                  -dx * math.sin(r) + dy * math.cos(r))
    el["x"] = getal(el.get("x", 0) + dx)
    el["y"] = getal(el.get("y", 0) + dy)


def onderdelen_van(data: dict, code: str, met_kopie: bool = False,
                   afdruk: int = 0) -> list[str]:
    """Onderdelen van een formulier in tekenvolgorde (zoals render.Tekenaar.pagina).

    afdruk = 0 voor de eerste afdruk, 1 voor de tweede ... (enkel van belang
    voor formulieren met per_afdruk).
    """
    f = data["formulier"].get(code, {})
    uit = [KOPIE] if met_kopie and KOPIE in data["overlay"] else []
    if f.get("briefhoofd"):
        uit.append(f["briefhoofd"])
    uit += [o for o in f.get("overlays", []) if o not in uit]
    per = f.get("per_afdruk") or []
    if per:
        o = per[min(afdruk, len(per) - 1)]
        if o not in uit:
            uit.append(o)
    return [o for o in uit if o in data["overlay"]]


def vrije_code(data: dict) -> str | None:
    """Eerste formulier 0-9 dat nog niet bestaat."""
    for n in range(MAX_FORMULIER + 1):
        if str(n) not in data["formulier"]:
            return str(n)
    return None


def geldige_naam(naam: str) -> bool:
    """Namen van onderdelen: letters, cijfers, _ en - (als TOML-sleutel)."""
    return bool(_KALE_SLEUTEL.match(naam))


def hernoem_onderdeel(data: dict, oud: str, nieuw: str):
    """Hernoemt een onderdeel en past alle formulieren aan die het gebruiken."""
    if nieuw in data["overlay"]:
        raise ModelFout(f"Er bestaat al een onderdeel '{nieuw}'.")
    data["overlay"] = {(nieuw if k == oud else k): v for k, v in data["overlay"].items()}
    for f in data["formulier"].values():
        if f.get("briefhoofd") == oud:
            f["briefhoofd"] = nieuw
        for sleutel in ("overlays", "per_afdruk"):
            if oud in f.get(sleutel, []):
                f[sleutel] = [nieuw if o == oud else o for o in f[sleutel]]
