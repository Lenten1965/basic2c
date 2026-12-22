#!/bin/bash
# BASIC2C op de Pi bijwerken naar de nieuwste programmaversie uit git.
# Gebruik:  sudo /opt/basic2c/WEB/pi/bijwerken.sh
#           sudo /opt/basic2c/WEB/pi/bijwerken.sh --auto   (basic2c-bijwerken.timer, elke 5 minuten):
#           niets doen als er geen nieuwe versie is, en wachten zolang iemand een terminal open heeft
#           (een herstart zou een bon of betaling halverwege afbreken).
# Gegevens (BACKUP, EXPORT, SERVER2012, PYTHON/werkkopie, gebruikers, stations, PDF) blijven onaangeroerd:
# die staan niet in git (.gitignore) en worden nooit gewist.
# Werden programmabestanden met de hand gewijzigd of gekopieerd (stick, Samba), dan worden die eerst
# bewaard in RESERVE/bijwerken_<tijd>.tgz en daarna door de versie uit git vervangen.
set -euo pipefail
AUTO=0; [ "${1:-}" = "--auto" ] && AUTO=1
if [ "$(id -u)" -ne 0 ]; then
    echo "Start dit script met sudo:  sudo /opt/basic2c/WEB/pi/bijwerken.sh"
    exit 1
fi
cd /opt/basic2c
# enkel git en de programmabestanden: de gegevens (SERVER2012, BACKUP, ...) niet elke keer overlopen
chown -R wang:wang .git
git -c safe.directory=/opt/basic2c ls-files -z | xargs -0 -r chown wang:wang 2>/dev/null || true
G="sudo -u wang git"
$G fetch --quiet origin
TAK=$($G rev-parse --abbrev-ref HEAD)
if [ $AUTO = 1 ]; then
    [ "$($G rev-parse HEAD)" = "$($G rev-parse "origin/$TAK")" ] && exit 0      # niets nieuws
    if pgrep -f terminal_proces.py >/dev/null; then
        echo "Nieuwe versie klaar, maar er is nog een terminal open: later opnieuw."
        exit 0
    fi
fi

GEWIJZIGD=$($G diff --name-only HEAD)
NIEUW=$($G ls-files --others --exclude-standard)
if [ -n "$GEWIJZIGD$NIEUW" ]; then
    mkdir -p RESERVE
    R="RESERVE/bijwerken_$(date +%Y%m%d_%H%M%S).tgz"
    printf '%s\n' $GEWIJZIGD $NIEUW | tar czf "$R" -T -
    chown wang:wang RESERVE "$R"
    echo "Lokale wijzigingen aan programmabestanden bewaard in /opt/basic2c/$R:"
    printf '   %s\n' $GEWIJZIGD $NIEUW
    $G reset --quiet --hard HEAD
    $G clean --quiet -fd      # zonder -x: genegeerde gegevens (werkkopie, BACKUP, ...) blijven staan
fi

$G merge --quiet --ff-only "origin/$TAK"
sudo -u wang /opt/basic2c/venv/bin/pip install -q -r WEB/requirements.txt -r WANGPRINT/requirements.txt
# USB-backup (usbbackup_activeren.sh): de vaste kopie van root mee bijwerken
if [ -f /usr/local/sbin/basic2c-usbbackup ]; then
    install -m 755 -o root -g root WEB/pi/usbbackup.py /usr/local/sbin/basic2c-usbbackup
fi
# opdracht 'sudo basic2c-gebruikers' (gebruikers beheren in de terminal): een vaste kopie van root,
# zoals basic2c-usbbackup (geen script van wang dat als root draait)
install -m 755 -o root -g root WEB/pi/gebruikers.sh /usr/local/sbin/basic2c-gebruikers
systemctl restart basic2c-web
systemctl --no-pager --lines=0 status basic2c-web
# knop BESTANDEN staat aan: nginx en filebrowser mee op de nieuwe versie zetten
if [ -f /home/alain/.filebrowser-basic2c.db ]; then
    bash WEB/pi/bestanden_activeren.sh || echo "LET OP: de knop BESTANDEN kon niet bijgewerkt worden; BASIC2C zelf wel."
fi
echo "Bijgewerkt naar: $($G log -1 --format='%h %s')"
