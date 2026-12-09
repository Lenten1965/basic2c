#!/bin/bash
# BASIC2C starten op Mac of Linux (eerst eenmalig INSTALLEER.command / INSTALLEER.sh)
BASIS="$(cd "$(dirname "$0")/.." && pwd)"
PY="$HOME/.basic2c-python/bin/python3"
if [ ! -x "$PY" ]; then
    echo " BASIC2C is op deze computer nog niet geinstalleerd: start eerst INSTALLEER."
    read -n 1 -s -r -p " Druk een toets ..."; exit 1
fi
cd "$BASIS/PYTHON" || exit 1
nohup "$PY" wang_menu.py >/dev/null 2>&1 &
echo " BASIC2C is gestart. Dit venster mag je sluiten."
exit 0
