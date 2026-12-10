#!/bin/bash
# BASIC2C op de Pi bijwerken naar de nieuwste programmaversie uit git.
# Gebruik:  sudo /opt/basic2c/WEB/pi/bijwerken.sh
# Gegevens (BACKUP, EXPORT, SERVER2012, PYTHON/werkkopie, gebruikers) blijven onaangeroerd: die staan niet in git.
set -euo pipefail
cd /opt/basic2c
sudo -u wang git pull --ff-only
sudo -u wang /opt/basic2c/venv/bin/pip install -q -r WEB/requirements.txt -r WANGPRINT/requirements.txt
systemctl restart basic2c-web
systemctl --no-pager --lines=0 status basic2c-web
echo "Bijgewerkt naar: $(git log -1 --format='%h %s')"
