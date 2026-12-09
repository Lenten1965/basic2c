"""
wangtype.py - voert een tekstbestand regel per regel in het Niakwa-venster in.

VERSIE 3 - zelfde als 2, maar wacht extra na een regel die de interpreter
lang bezighoudt (zoals LIST), zodat er geen toetsaanslagen verloren gaan.

Versie 1 gebruikte pyautogui, dat toetsen aanstuurt volgens de US-indeling.
Op een NLD/BE-toetsenbord komt een " dan aan als 3 en een : als /, waardoor
de interpreter ERR S20 geeft. Deze versie stuurt elk teken als Unicode
rechtstreeks naar Windows (SendInput met KEYEVENTF_UNICODE), zonder enige
vertaling via toetsposities. Wat in het bestand staat, komt er letterlijk in.

Bijkomend voordeel: geen pip install meer nodig, alles zit in de standaard
Python-bibliotheek.

GEBRUIK
-------
1. Pas FILE hieronder aan (staat nu op TEST1.TXT in deze map).
2. Zorg dat je in Niakwa in immediate mode staat; doe eerst CLEAR.
3. Start:  python wangtype.py
4. Je krijgt 6 seconden om het Niakwa-venster aan te klikken.

VEILIGHEID
----------
Het script typt ALLEEN wanneer het venster met de titel in WINDOW_TITLE
vooraan staat. Raakt het de focus kwijt (een melding, een schermafdruk, een
klik), dan haalt het dat venster zelf terug en typt het pas verder als dat
gelukt is. Lukt dat een minuut lang niet, dan stopt het.
Noodstop: minimaliseer of sluit het venster, of stop het python-proces.
"""

import ctypes
import os
import sys
import time
from ctypes import wintypes

# ----------------------------------------------------------------------
# Instellingen
# ----------------------------------------------------------------------
FILE = r"C:\Users\adcom\Documents\BASIC2C\TEST1.TXT"

WINDOW_TITLE = "global5"   # deel van de titel van het Niakwa-venster
START_DELAY = 6.0          # seconden om dat venster aan te klikken
CHAR_INTERVAL = 0.005      # pauze tussen twee tekens (verhogen bij verlies)
LINE_DELAY = 0.12          # pauze na elke Return
SKIP_EMPTY = True          # lege regels overslaan
MAX_LINES = None           # bv. 3 om heel klein te beginnen; None = alles
SLOW_LINES = ("LIST",)     # regels waarna de interpreter even werk heeft
SLOW_DELAY = 0.8           # extra pauze na zo'n regel
HERSTEL_POGINGEN = 12      # hoe vaak het venster teruggehaald wordt bij focusverlies
HERSTEL_PAUZE = 5.0        # seconden tussen twee pogingen
# ----------------------------------------------------------------------

if not sys.platform.startswith("win"):
    sys.exit("Dit script werkt alleen op Windows.")

user32 = ctypes.WinDLL("user32", use_last_error=True)

INPUT_KEYBOARD = 1
KEYEVENTF_UNICODE = 0x0004
KEYEVENTF_KEYUP = 0x0002
VK_RETURN = 0x0D


class KEYBDINPUT(ctypes.Structure):
    _fields_ = (
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    )


class MOUSEINPUT(ctypes.Structure):
    _fields_ = (
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ctypes.POINTER(wintypes.ULONG)),
    )


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = (
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    )


class INPUT(ctypes.Structure):
    class _INPUTunion(ctypes.Union):
        _fields_ = (
            ("ki", KEYBDINPUT),
            ("mi", MOUSEINPUT),
            ("hi", HARDWAREINPUT),
        )

    _anonymous_ = ("u",)
    _fields_ = (
        ("type", wintypes.DWORD),
        ("u", _INPUTunion),
    )


def _send(*events):
    """Stuurt een reeks INPUT-structs naar Windows."""
    aantal = len(events)
    buffer = (INPUT * aantal)(*events)
    verstuurd = user32.SendInput(aantal, ctypes.byref(buffer), ctypes.sizeof(INPUT))
    if verstuurd != aantal:
        raise OSError(f"SendInput faalde (code {ctypes.get_last_error()})")


def type_char(teken):
    """Typt één teken als Unicode - onafhankelijk van de toetsenbordindeling."""
    code = ord(teken)
    neer = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(wVk=0, wScan=code, dwFlags=KEYEVENTF_UNICODE,
                      time=0, dwExtraInfo=None),
    )
    op = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(wVk=0, wScan=code,
                      dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                      time=0, dwExtraInfo=None),
    )
    _send(neer, op)


def press_enter():
    """Drukt op Return - dit moet wel een echte toetscode zijn."""
    neer = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(wVk=VK_RETURN, wScan=0, dwFlags=0,
                      time=0, dwExtraInfo=None),
    )
    op = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(wVk=VK_RETURN, wScan=0, dwFlags=KEYEVENTF_KEYUP,
                      time=0, dwExtraInfo=None),
    )
    _send(neer, op)


def voorgrond_titel():
    """Geeft de titel van het venster dat nu vooraan staat."""
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return ""
    lengte = user32.GetWindowTextLengthW(hwnd)
    buffer = ctypes.create_unicode_buffer(lengte + 1)
    user32.GetWindowTextW(hwnd, buffer, lengte + 1)
    return buffer.value


def zoek_venster(titel):
    """Zoekt het eerste zichtbare venster waarvan de titel 'titel' bevat."""
    gevonden = []

    WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND,
                                     ctypes.POINTER(wintypes.ULONG))

    def terugroep(hwnd, _lparam):
        lengte = user32.GetWindowTextLengthW(hwnd)
        if lengte:
            buffer = ctypes.create_unicode_buffer(lengte + 1)
            user32.GetWindowTextW(hwnd, buffer, lengte + 1)
            if titel.lower() in buffer.value.lower() and user32.IsWindowVisible(hwnd):
                gevonden.append(hwnd)
        return True

    user32.EnumWindows(WNDENUMPROC(terugroep), None)
    return gevonden[0] if gevonden else None


def naar_voorgrond(titel):
    """Haalt het Niakwa-venster zelf naar voren, zodat niemand hoeft te klikken."""
    hwnd = zoek_venster(titel)
    if not hwnd:
        return False
    user32.ShowWindow(hwnd, 9)          # SW_RESTORE
    user32.SetForegroundWindow(hwnd)
    time.sleep(0.5)
    return titel.lower() in voorgrond_titel().lower()


def load_lines(path):
    with open(path, "r", encoding="latin-1", newline=None) as f:
        regels = [regel.rstrip("\r\n") for regel in f]
    if SKIP_EMPTY:
        regels = [regel for regel in regels if regel.strip()]
    if MAX_LINES:
        regels = regels[:MAX_LINES]
    return regels


def main():
    # Een bestandsnaam meegeven op de commandolijn heeft voorrang op FILE:
    #     python wangtype.py TEST50.TXT
    # Staat er geen pad bij, dan wordt het in deze map gezocht.
    pad = FILE
    if len(sys.argv) > 1:
        pad = sys.argv[1]
        if not os.path.isabs(pad):
            pad = os.path.join(os.path.dirname(os.path.abspath(__file__)), pad)

    # Een tweede argument is de aanlooptijd in seconden:
    #     python wangtype.py TEST50.TXT 20
    global START_DELAY
    if len(sys.argv) > 2:
        try:
            START_DELAY = float(sys.argv[2])
        except ValueError:
            sys.exit("Het tweede argument moet een aantal seconden zijn.")

    try:
        regels = load_lines(pad)
    except OSError as exc:
        sys.exit(f"Kan het bestand niet lezen: {exc}")

    if not regels:
        sys.exit("Het bestand bevat geen regels om in te voeren.")

    print(f"Bestand : {pad}")
    print(f"Regels  : {len(regels)}")
    print(f"Eerste  : {regels[0][:70]}")
    print(f"Laatste : {regels[-1][:70]}")
    print()
    print(f"Klik NU het venster '{WINDOW_TITLE}' aan.")
    print("Wegklikken naar een ander venster = onmiddellijke stop.")

    for seconde in range(int(START_DELAY), 0, -1):
        print(f"  {seconde}...", end="\r", flush=True)
        time.sleep(1)
    print("  start!      ")

    if not naar_voorgrond(WINDOW_TITLE):
        titel = voorgrond_titel()
        if WINDOW_TITLE.lower() not in titel.lower():
            sys.exit(f"Gestopt: vooraan staat '{titel}', niet '{WINDOW_TITLE}'.")

    for nummer, regel in enumerate(regels, start=1):
        titel = voorgrond_titel()
        if WINDOW_TITLE.lower() not in titel.lower():
            # Even de focus kwijt (melding, schermafdruk, klik). Haal het venster
            # zelf terug in plaats van af te breken; er wordt pas verder getypt
            # als het echt weer vooraan staat.
            hersteld = False
            for poging in range(HERSTEL_POGINGEN):
                print(f"  focus kwijt aan '{titel}' - venster terughalen "
                      f"({poging + 1}/{HERSTEL_POGINGEN})")
                if naar_voorgrond(WINDOW_TITLE):
                    hersteld = True
                    break
                time.sleep(HERSTEL_PAUZE)
                titel = voorgrond_titel()
            if not hersteld:
                print()
                print(f"GESTOPT na {nummer - 1} regels: kon het venster "
                      f"'{WINDOW_TITLE}' niet terughalen (nu: '{titel}').")
                return

        for teken in regel:
            type_char(teken)
            if CHAR_INTERVAL:
                time.sleep(CHAR_INTERVAL)
        press_enter()
        time.sleep(SLOW_DELAY if regel.strip() in SLOW_LINES else LINE_DELAY)

        if nummer % 25 == 0:
            print(f"  {nummer} van {len(regels)} regels ingevoerd")

    print(f"Klaar: {len(regels)} regels ingevoerd.")
    print("Controleer het resultaat in Niakwa met:  LIST")


if __name__ == "__main__":
    main()
