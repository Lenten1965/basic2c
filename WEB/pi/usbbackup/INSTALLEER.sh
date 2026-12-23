#!/bin/bash
# BASIC2C herstellen op een VERSE Raspberry Pi (Raspberry Pi OS Trixie, 64-bit) vanaf de USB-backupstick.
#
#   sudo mount LABEL=BASIC2C-USB /mnt          (op een Pi met bureaublad staat de stick al in /media/...)
#   sudo bash /mnt/INSTALLEER.sh
#
# Wat het doet (zie HERSTELLEN.txt): pakketten installeren, gebruiker wang, /opt/basic2c terugzetten
# (programma's + gegevens), Python-omgeving (venv) uit de wielen op de stick, services en timers, nginx,
# Samba (met hetzelfde wachtwoord), filebrowser, eventueel Tailscale met de oude identiteit en de oude
# hostnaam. Daarna draait de webversie meteen.
#
# Opties:  --ja            alle vragen met het standaardantwoord beantwoorden
#          --proef MAP     proefinstallatie zonder root, alles onder MAP (geen apt, systemctl, gebruikers)
set -euo pipefail

STICK="$(cd "$(dirname "$0")" && pwd)"
JA=0; PROEF=""
while [ $# -gt 0 ]; do
    case "$1" in
        --ja) JA=1 ;;
        --proef) PROEF="$2"; shift ;;
        *) echo "Onbekende optie $1"; exit 1 ;;
    esac
    shift
done
R="${PROEF:+$PROEF}"          # wortel: leeg = het echte systeem
DOEL="$R/opt/basic2c"
SYS="$STICK/systeem"

stap() { echo; echo "=== $* ==="; }
vraag() {   # vraag "tekst" J|N  -> 0 = ja
    local a; if [ $JA = 1 ]; then a="$2"; else read -r -p "$1 [$2] " a; a="${a:-$2}"; fi
    case "$a" in [JjYy]*) return 0 ;; *) return 1 ;; esac
}
alsroot() { if [ -n "$PROEF" ]; then echo "   (proef, niet uitgevoerd) $*"; else "$@"; fi; }

if [ -z "$PROEF" ] && [ "$(id -u)" -ne 0 ]; then
    echo "Start dit script met sudo:  sudo bash $STICK/INSTALLEER.sh"; exit 1
fi
if [ ! -d "$STICK/basic2c/WEB" ]; then
    echo "Op $STICK staat geen BASIC2C-backup (map basic2c/WEB ontbreekt)."; exit 1
fi

echo "BASIC2C herstellen van de USB-stick"
cat "$STICK/LAATSTE_BACKUP.txt" 2>/dev/null || true
. /etc/os-release
echo "Deze Pi: $PRETTY_NAME, $(uname -m), hostnaam $(hostname)"
[ "${VERSION_CODENAME:-}" = "trixie" ] || [ "${VERSION_CODENAME:-}" = "forky" ] || \
    { echo "LET OP: dit is geen Trixie. WANGprint (PySide6) vraagt Trixie of nieuwer."; vraag "Toch doorgaan?" N || exit 1; }

OUDNAAM="$(cat "$SYS/hostname" 2>/dev/null || echo DHOLLANDER)"
NAAM=0; TS=0
vraag "Hostnaam van de oude Pi ($OUDNAAM) overnemen?" J && NAAM=1
if [ -f "$SYS/tailscaled.state" ]; then
    echo
    echo "Tailscale: de oude identiteit overnemen houdt hetzelfde 100.x-adres, zodat de externe link"
    echo "(damme-rpi -> https://hs-adcom.giradns.com/BASIC2C/) zonder aanpassing blijft werken."
    echo "Doe dit ENKEL als de oude Pi niet meer draait (anders vechten ze om hetzelfde adres)."
    vraag "Oude Pi is uit of stuk: Tailscale-identiteit overnemen?" J && TS=1
fi

stap "1/9 Pakketten installeren (internet nodig)"
alsroot apt-get update
alsroot apt-get install -y git nginx python3-venv samba rsync curl \
     libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 fonts-liberation

stap "2/9 Gebruiker wang"
if [ -z "$PROEF" ]; then
    id wang >/dev/null 2>&1 || adduser --system --group --home /opt/basic2c wang
    for s in basic2c-web basic2c-bijwerken.timer basic2c-usbbackup.timer filebrowser; do
        systemctl stop "$s" 2>/dev/null || true
    done
fi

stap "3/9 Programma's en gegevens terugzetten naar /opt/basic2c (kan even duren)"
mkdir -p "$DOEL"
VOORTGANG=(); [ -t 1 ] && VOORTGANG=(--info=progress2)
rsync -aH "${VOORTGANG[@]}" --exclude=/venv/ "$STICK/basic2c/" "$DOEL/"
[ -z "$PROEF" ] && chown -R wang:wang /opt/basic2c

stap "4/9 Python-omgeving (venv)"
PY="$DOEL/venv/bin/python"
[ -x "$PY" ] || python3 -m venv "$DOEL/venv"
PIP=("$DOEL/venv/bin/pip" install -q --disable-pip-version-check)
if [ -f "$STICK/wielen/pip-freeze.txt" ] && "${PIP[@]}" --no-index --find-links "$STICK/wielen" \
        -r "$STICK/wielen/pip-freeze.txt"; then
    echo "Pakketten geïnstalleerd van de stick (zelfde versies als op de oude Pi)."
else
    echo "Niet alles op de stick: pakketten van internet halen."
    "${PIP[@]}" -r "$DOEL/WEB/requirements.txt" -r "$DOEL/WANGPRINT/requirements.txt"
fi
[ -z "$PROEF" ] && chown -R wang:wang /opt/basic2c/venv

stap "5/9 Services en timers"
mkdir -p "$R/etc/systemd/system"
for f in "$SYS"/systemd/*; do
    [ -e "$f" ] || continue
    install -m 644 "$f" "$R/etc/systemd/system/"
    echo "   $(basename "$f")"
done
# automatisch bijwerken vanaf GitHub: altijd, ook als de timer op de oude Pi nog niet geinstalleerd was
for f in basic2c-bijwerken.service basic2c-bijwerken.timer; do
    [ -f "$DOEL/WEB/pi/$f" ] || continue
    install -m 644 "$DOEL/WEB/pi/$f" "$R/etc/systemd/system/"
    echo "   $f"
done
if [ -f "$DOEL/WEB/pi/usbbackup.py" ]; then
    mkdir -p "$R/usr/local/sbin" "$R/var/lib/basic2c-usb"
    install -m 755 "$DOEL/WEB/pi/usbbackup.py" "$R/usr/local/sbin/basic2c-usbbackup"
fi
if [ -f "$SYS/filebrowser" ]; then
    mkdir -p "$R/usr/local/bin"; install -m 755 "$SYS/filebrowser" "$R/usr/local/bin/filebrowser"
fi
if [ -d "$SYS/cron.d" ]; then
    mkdir -p "$R/etc/cron.d"; install -m 644 "$SYS"/cron.d/* "$R/etc/cron.d/"
fi

stap "6/9 nginx (poort 8000, /BASIC2C/)"
mkdir -p "$R/etc/nginx/sites-available" "$R/etc/nginx/sites-enabled"
if [ -f "$SYS/nginx-basic2c" ]; then cp "$SYS/nginx-basic2c" "$R/etc/nginx/sites-available/basic2c"
else cp "$DOEL/WEB/pi/nginx-basic2c.conf" "$R/etc/nginx/sites-available/basic2c"; fi
ln -sf /etc/nginx/sites-available/basic2c "$R/etc/nginx/sites-enabled/basic2c"
alsroot nginx -t
alsroot systemctl reload-or-restart nginx

stap "7/9 Samba-share \\\\<pi>\\basic2c"
mkdir -p "$R/etc/samba"; touch "$R/etc/samba/smb.conf"
if ! grep -qi '^\[basic2c\]' "$R/etc/samba/smb.conf" && [ -s "$SYS/samba-basic2c.conf" ]; then
    { echo; cat "$SYS/samba-basic2c.conf"; } >> "$R/etc/samba/smb.conf"
fi
if [ -f "$SYS/samba-wachtwoorden" ]; then
    alsroot pdbedit -i "smbpasswd:$SYS/samba-wachtwoorden" >/dev/null && echo "   Samba-wachtwoord van wang hersteld."
fi
alsroot systemctl restart smbd

stap "8/9 Tailscale en hostnaam"
if [ $NAAM = 1 ]; then
    alsroot hostnamectl set-hostname "$OUDNAAM"
    [ -z "$PROEF" ] && sed -i "s/^127\.0\.1\.1.*/127.0.1.1\t$OUDNAAM/" /etc/hosts
fi
if [ -z "$PROEF" ]; then
    command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh || \
        echo "Tailscale kon niet geïnstalleerd worden (internet?). Later: curl -fsSL https://tailscale.com/install.sh | sh"
    if command -v tailscale >/dev/null; then
        if [ $TS = 1 ]; then
            systemctl stop tailscaled
            install -d -m 700 /var/lib/tailscale
            install -m 600 "$SYS/tailscaled.state" /var/lib/tailscale/tailscaled.state
            systemctl start tailscaled; sleep 5
            echo "   Tailscale-adres: $(tailscale ip -4 2>/dev/null || echo '(nog niet verbonden)')"
        else
            echo "   Tailscale is geïnstalleerd maar nog niet aangemeld: sudo tailscale up --ssh"
        fi
    fi
fi

stap "9/9 Starten"
if [ -z "$PROEF" ]; then
    systemctl daemon-reload
    # knop BESTANDEN (filebrowser met de aanmelding van BASIC2C): stond die aan op de oude Pi, dan hieronder terugzetten.
    # filebrowser niet vooraf starten: zonder databank kiest het zelf poort 8080, die van de webversie.
    BESTANDEN=0
    grep -qs filebrowser-basic2c.db "$SYS/systemd/filebrowser.service" && BESTANDEN=1
    while read -r u; do
        [ $BESTANDEN = 1 ] && [ "$u" = filebrowser.service ] && continue
        [ "$u" = basic2c-bijwerken.timer ] && continue      # hieronder, als laatste
        [ -n "$u" ] && systemctl enable --now "$u" && echo "   $u aan"
    done < <(cat "$SYS/ingeschakeld.txt" 2>/dev/null || echo basic2c-web.service)
    systemctl is-enabled --quiet basic2c-web || systemctl enable --now basic2c-web
    sleep 4
    if curl -fsS -o /dev/null http://127.0.0.1:8000/BASIC2C/login; then
        echo; echo "KLAAR: de webversie draait."
    else
        echo; echo "De webversie antwoordt nog niet: journalctl -u basic2c-web -n 50"
    fi
    if [ $BESTANDEN = 1 ]; then
        echo; echo "De knop BESTANDEN terugzetten:"
        if id alain >/dev/null 2>&1; then
            bash "$DOEL/WEB/pi/bestanden_activeren.sh" || echo "   LET OP: de knop BESTANDEN werkt nog niet; BASIC2C zelf wel."
        else
            echo "   LET OP: gebruiker alain ontbreekt. Maak die aan en typ: sudo $DOEL/WEB/pi/bestanden_activeren.sh"
        fi
    fi
    # als laatste: de timer kan de webversie meteen bijwerken en herstarten
    if [ -f /etc/systemd/system/basic2c-bijwerken.timer ]; then
        systemctl enable --now basic2c-bijwerken.timer && echo "   basic2c-bijwerken.timer aan (automatisch bijwerken)" || \
            echo "   LET OP: automatisch bijwerken kon niet aangezet worden; bijwerken kan altijd met bijwerken.sh"
    fi
    IP="$(hostname -I | awk '{print $1}')"
    echo "   binnen het netwerk:  http://$IP:8000/BASIC2C/"
    [ $TS = 1 ] && echo "   extern:              https://hs-adcom.giradns.com/BASIC2C/"
    echo
    echo "Nog te doen (zie HERSTELLEN.txt):"
    echo " - adres: koppel B: op de PC's naar \\\\$IP\\basic2c, of geef deze Pi in de router het adres van de oude ($(grep -m1 -oE '10\.[0-9.]+' "$SYS/info.txt" 2>/dev/null || echo 10.0.1.148))"
    [ $TS = 1 ] || echo " - sudo tailscale up --ssh, en het nieuwe 100.x-adres in nginx op damme-rpi (INSTALLEER.md stap 8)"
    echo " - op Windows: robocopy/Samba gebruikt het IP-adres van de Pi"
else
    echo "Proefinstallatie klaar in $PROEF"
fi
