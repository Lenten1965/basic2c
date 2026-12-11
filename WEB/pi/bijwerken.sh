#!/bin/bash
# BASIC2C op de Pi bijwerken naar de nieuwste programmaversie uit git.
# Gebruik:  sudo /opt/basic2c/WEB/pi/bijwerken.sh
# Gegevens (BACKUP, EXPORT, SERVER2012, PYTHON/werkkopie, gebruikers, stations, PDF) blijven onaangeroerd:
# die staan niet in git (.gitignore) en worden nooit gewist.
# Werden programmabestanden met de hand gewijzigd of gekopieerd (stick, Samba), dan worden die eerst
# bewaard in RESERVE/bijwerken_<tijd>.tgz en daarna door de versie uit git vervangen.
set -euo pipefail
cd /opt/basic2c
chown -R wang:wang /opt/basic2c
G="sudo -u wang git"
$G fetch --quiet origin
TAK=$($G rev-parse --abbrev-ref HEAD)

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
systemctl restart basic2c-web
systemctl --no-pager --lines=0 status basic2c-web
echo "Bijgewerkt naar: $($G log -1 --format='%h %s')"
