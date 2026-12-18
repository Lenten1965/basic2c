#!/bin/bash
# USB-backup eenmalig inschakelen op de Pi:   sudo /opt/basic2c/WEB/pi/usbbackup_activeren.sh
# Zet het backupprogramma op een vaste plaats (van root), installeert de timer (elke 5 minuten nakijken)
# en biedt aan om een ingestoken stick voor te bereiden. Opnieuw uitvoeren kan geen kwaad.
set -euo pipefail
if [ "$(id -u)" -ne 0 ]; then
    echo "Start dit script met sudo:  sudo /opt/basic2c/WEB/pi/usbbackup_activeren.sh"; exit 1
fi
P=/opt/basic2c/WEB/pi
command -v rsync >/dev/null || apt-get install -y rsync
install -m 755 -o root -g root "$P/usbbackup.py" /usr/local/sbin/basic2c-usbbackup
install -m 644 -o root -g root "$P/basic2c-usbbackup.service" "$P/basic2c-usbbackup.timer" /etc/systemd/system/
install -d -m 755 /var/lib/basic2c-usb
systemctl daemon-reload
systemctl enable --now basic2c-usbbackup.timer
echo "USB-backup ingeschakeld: elke 5 minuten wordt nagekeken of het tijd is (standaard woensdag en vrijdag 20:00)."
if basic2c-usbbackup --status | grep -q '"label": "BASIC2C-USB"'; then
    echo "De stick BASIC2C-USB is gevonden."
else
    echo; basic2c-usbbackup --voorbereiden || true
fi
echo; echo "Instellen en de toestand bekijken: webpagina BACKUP (knop BACKUP bovenaan de terminal)."
