#!/bin/bash
# Gebruikers van de webterminal beheren in de terminal van de Pi (keuzemenu).
#   sudo basic2c-gebruikers            (bijwerken.sh zet deze opdracht klaar)
#   sudo /opt/basic2c/WEB/pi/gebruikers.sh
# Draait als gebruiker wang, zodat gebruikers.json de juiste eigenaar en rechten (600) houdt.
# Extra argumenten gaan naar gebruikers.py, bv.  sudo basic2c-gebruikers lijst
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
    echo "Start dit met sudo:  sudo basic2c-gebruikers"
    exit 1
fi
cd /opt/basic2c/WEB
[ $# -eq 0 ] && set -- menu
exec sudo -u wang /opt/basic2c/venv/bin/python gebruikers.py "$@"
