#!/bin/bash
# ===========================================================================
#  BASIC2C - installatie op Mac of Linux (gestart via INSTALLEER.command of
#  INSTALLEER.sh). Past zich aan het systeem aan:
#   - Mac:   Python van python.org (indien nodig), vraagt je wachtwoord
#   - Linux: Python 3 + venv + Qt-bibliotheken via apt / dnf / zypper / pacman
#  Daarna: eigen Python-omgeving ~/.basic2c-python met PySide6 (Qt6) en een
#  startknop "BASIC2C". Afdrukken: voorlopig PDF's in BASIC2C/PDF.
#  Tussendoor: soort installatie (PYTHON/installatie.py): 1 single user vanaf
#  USB-stick, 2 server inrichten, 3 nieuwe terminal (startmenu, printer).
# ===========================================================================
BASIS="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$HOME/.basic2c-python"
OS="$(uname -s)"
PY_VERSIE="3.13.7"

wacht() { read -n 1 -s -r -p " Druk een toets om dit venster te sluiten ..."; echo ""; }
stop() { echo " $1"; wacht; exit 1; }

echo ""
echo " BASIC2C installatie ($OS) - map: $BASIS"
echo ""

zoek_python() {
    for p in /Library/Frameworks/Python.framework/Versions/3.1[0-9]/bin/python3 \
             /opt/homebrew/bin/python3 /usr/local/bin/python3 /usr/bin/python3 \
             "$(command -v python3 2>/dev/null)"; do
        [ -x "$p" ] || continue
        if "$p" -c 'import sys, venv, ensurepip; sys.exit(0 if sys.version_info >= (3, 10) else 1)' 2>/dev/null; then
            echo "$p"; return 0
        fi
    done
    return 1
}

installeer_mac() {
    xattr -dr com.apple.quarantine "$BASIS" 2>/dev/null
    if [ -z "$(zoek_python)" ]; then
        local pkg="python-${PY_VERSIE}-macos11.pkg"
        echo " Python 3 wordt geinstalleerd (internet nodig) ..."
        curl -L -o "/tmp/$pkg" "https://www.python.org/ftp/python/${PY_VERSIE}/${pkg}" \
            || stop "Ophalen mislukt. Installeer Python zelf via https://www.python.org/downloads/"
        echo " Geef je Mac-wachtwoord als daarom gevraagd wordt (de tekens verschijnen niet)."
        sudo installer -pkg "/tmp/$pkg" -target / || stop "Installatie van Python mislukt."
    fi
}

installeer_linux() {
    # Python, venv en de bibliotheken die Qt6 (PySide6) op Linux nodig heeft
    local sudo=""; [ "$(id -u)" != "0" ] && sudo="sudo"
    echo " Systeempakketten controleren (je wachtwoord kan gevraagd worden) ..."
    if command -v apt-get >/dev/null; then
        $sudo apt-get update
        $sudo apt-get install -y python3 python3-venv python3-pip libgl1 libegl1 libxkbcommon-x11-0 \
            libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-shape0 libxcb-xinerama0 libxcb-randr0 \
            libxcb-render-util0 libxcb-image0 libfontconfig1 libdbus-1-3 fonts-liberation
    elif command -v dnf >/dev/null; then
        $sudo dnf install -y python3 python3-pip mesa-libGL mesa-libEGL libxkbcommon-x11 xcb-util-cursor \
            xcb-util-wm xcb-util-keysyms xcb-util-image xcb-util-renderutil fontconfig dbus-libs liberation-mono-fonts
    elif command -v zypper >/dev/null; then
        $sudo zypper --non-interactive install python3 python3-pip Mesa-libGL1 Mesa-libEGL1 libxkbcommon-x11-0 \
            libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-image0 libxcb-render-util0 fontconfig liberation-fonts
    elif command -v pacman >/dev/null; then
        $sudo pacman -Sy --needed --noconfirm python python-pip mesa libxkbcommon-x11 xcb-util-cursor \
            xcb-util-wm xcb-util-keysyms xcb-util-image xcb-util-renderutil fontconfig ttf-liberation
    else
        echo " Onbekende pakketbeheerder: zorg zelf voor Python 3.10+ met venv."
    fi
}

case "$OS" in
    Darwin) installeer_mac ;;
    Linux)  installeer_linux ;;
    *)      echo " Onbekend systeem $OS: ik probeer het met de Python die er is." ;;
esac

PY="$(zoek_python | tail -1)"
[ -n "$PY" ] || stop "Python 3.10 of nieuwer (met venv) werd niet gevonden."
echo " Python: $PY ($("$PY" --version 2>&1))"

if [ ! -x "$VENV/bin/python3" ]; then
    echo " Python-omgeving maken in $VENV ..."
    "$PY" -m venv "$VENV" || stop "Python-omgeving maken mislukt."
fi
echo " PySide6 (Qt6) installeren of bijwerken (internet nodig) ..."
"$VENV/bin/python3" -m pip install --upgrade pip >/dev/null
"$VENV/bin/python3" -m pip install -r "$BASIS/PYTHON/requirements.txt" || stop "Installeren van PySide6 mislukt."
"$VENV/bin/python3" -c "import PySide6.QtWidgets, PySide6.QtPrintSupport" 2>/dev/null \
    || stop "PySide6 werkt nog niet. Kijk de meldingen hierboven na."
echo " OK: Python en PySide6 werken."

# Soort installatie: single user (USB), server, nieuwe terminal
"$VENV/bin/python3" "$BASIS/PYTHON/installatie.py"

chmod +x "$BASIS"/*.command "$BASIS"/*.sh "$BASIS"/SCRIPTS/*.sh 2>/dev/null

# Startknop
if [ "$OS" = "Darwin" ]; then
    KNOP="$HOME/Desktop/BASIC2C.command"
    printf '#!/bin/bash\nexec "%s/START_BASIC2C.command"\n' "$BASIS" > "$KNOP"
    chmod +x "$KNOP"
    echo " Startknop 'BASIC2C' op het bureaublad gezet."
else
    APPS="$HOME/.local/share/applications"; mkdir -p "$APPS"
    cat > "$APPS/basic2c.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=BASIC2C
Comment=Menu's van de Wang (global5) in Python
Exec=bash "$BASIS/SCRIPTS/start.sh"
Path=$BASIS/PYTHON
Icon=$BASIS/PYTHON/wang.ico
Terminal=false
Categories=Office;
DESKTOP
    chmod +x "$APPS/basic2c.desktop"
    BUREAU="$(xdg-user-dir DESKTOP 2>/dev/null || echo "$HOME/Desktop")"
    if [ -d "$BUREAU" ]; then
        cp "$APPS/basic2c.desktop" "$BUREAU/BASIC2C.desktop"
        chmod +x "$BUREAU/BASIC2C.desktop"
        gio set "$BUREAU/BASIC2C.desktop" metadata::trusted true 2>/dev/null
    fi
    echo " Startknop 'BASIC2C' in het programmamenu en op het bureaublad gezet."
fi
echo ""
echo " Klaar. Start BASIC2C met de startknop of met START_BASIC2C."
wacht
