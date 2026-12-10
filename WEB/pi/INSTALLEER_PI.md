# BASIC2C op de damme-rpi: Trixie, Tailscale, nginx, Samba en filebrowser

Na deze stappen werkt het zo:

| van waar | adres | hoe |
|---|---|---|
| binnen het netwerk | `http://<ip-van-de-pi>:8000/BASIC2C/` | rechtstreeks, http |
| onderweg, met Tailscale | `http://damme-rpi:8000/BASIC2C/` | via Tailscale (versleuteld, niets open in de router) |
| buiten het netwerk | `https://hs-adcom.giradns.com/BASIC2C/` | via de bestaande https-site (`default`) van nginx, stap 8 |
| bestanden beheren (intern) | `http://<ip-van-de-pi>:8000/BESTANDEN/` | filebrowser |
| Windows-share (intern) | `\\<ip-van-de-pi>\basic2c` | Samba |

```
extern: browser ──https :443 (default-site)──┐
intern: browser ──http  :8000────────────────┴─> nginx basic2c-site ──/BASIC2C/──> wang_web.py (127.0.0.1:8080)
                                                                    └─/BESTANDEN/─> filebrowser (127.0.0.1:8081, enkel intern)
```
Alleen nginx (poort 8000) en Samba zijn bereikbaar in het netwerk. De webterminal en filebrowser luisteren
alleen op de Pi zelf.

**Getest:** deze nginx-configuratie, intern via http op poort 8000/BASIC2C en extern via een https-proxy ervoor, telkens
met twee gebruikers tegelijk. PDF's maken zonder scherm werkt ook. Op een echte Pi is het nog niet getest.

Alle opdrachten typ je op de Pi, via `ssh` of via Tailscale SSH.

---

## 1. Raspberry Pi OS Trixie

1. Gebruik een Raspberry Pi 4 of 5 met minstens 4 GB, die opstart vanaf een SSD (damme-rpi: 500 GB SSD, in orde).
2. Zet het systeem erop met **Raspberry Pi Imager**. Kies *Raspberry Pi OS (64-bit)*, op basis van Debian 13 **Trixie**.
   Het moet Trixie zijn: WANGprint maakt de PDF's met PySide6, en dat bestaat voor de Pi alleen voor Trixie of nieuwer.
   Stel in de Imager meteen in: hostnaam `damme-rpi`, je eigen gebruiker en wachtwoord, en SSH aan.
3. Geef de Pi in de router een **vast IP-adres** (DHCP-reservatie), bijvoorbeeld `192.168.1.50`.
4. Controleer en werk bij:
```bash
cat /etc/os-release | grep CODENAME      # trixie
uname -m                                 # aarch64
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y unattended-upgrades  # veiligheidsupdates automatisch
```

## 2. Tailscale

damme-rpi zit al in Tailscale: controleer enkel de twee instellingen hieronder.

Met Tailscale kun je van overal bij de Pi (SSH, de webterminal, Samba), zonder poorten open te zetten in de router.
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --ssh
```
Open de link die verschijnt en meld je aan. Zet daarna in de Tailscale-console:
* **MagicDNS** aan, zodat `damme-rpi` als naam werkt;
* bij de machine damme-rpi **"Disable key expiry"**, zodat de Pi niet na 180 dagen van het netwerk valt.

Installeer de Tailscale-app op de laptops en telefoons die van buitenaf moeten werken.

## 3. Pakketten, gebruiker en programma

```bash
sudo apt install -y git nginx python3-venv samba \
     libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 fonts-liberation
sudo adduser --system --group --home /opt/basic2c wang
sudo git clone https://github.com/Lenten1965/basic2c.git /tmp/basic2c
sudo bash -c 'shopt -s dotglob; mv /tmp/basic2c/* /opt/basic2c/ && rmdir /tmp/basic2c'
sudo chown -R wang:wang /opt/basic2c
# zolang de webversie nog niet in main zit:
sudo -u wang git -C /opt/basic2c checkout web-multiuser

sudo -u wang python3 -m venv /opt/basic2c/venv
sudo -u wang /opt/basic2c/venv/bin/pip install -r /opt/basic2c/WEB/requirements.txt \
                                               -r /opt/basic2c/WANGPRINT/requirements.txt
```
`libegl1` en de pakketten erna heeft Qt nodig om zonder scherm PDF's te maken. `fonts-liberation` vervangt Courier New.
PySide6 installeren duurt even (ongeveer 200 MB).

## 4. Samba: programma's en gegevens vanaf Windows

```bash
sudo smbpasswd -a wang                   # wachtwoord voor de share
sudo tee -a /etc/samba/smb.conf >/dev/null <<'EOF'

[basic2c]
   path = /opt/basic2c
   valid users = wang
   read only = no
   force user = wang
   force group = wang
   create mask = 0660
   directory mask = 0770
   hosts allow = 127.0.0.1 192.168.0.0/16 100.64.0.0/10
EOF
sudo systemctl restart smbd
```
Pas `hosts allow` aan naar jouw netwerk. `100.64.0.0/10` laat Tailscale-toestellen toe.

Zet de gegevens in `/opt/basic2c`, met dezelfde indeling als de map BASIC2C op Windows. Elke week, na
"Data-backup naar BASIC2C" (global5 MENU.MN 35), op Windows:
```
robocopy C:\...\BASIC2C\BACKUP     \\192.168.1.50\basic2c\BACKUP     /MIR
robocopy C:\...\BASIC2C\EXPORT     \\192.168.1.50\basic2c\EXPORT     /MIR
robocopy C:\...\BASIC2C\SERVER2012 \\192.168.1.50\basic2c\SERVER2012 /E
```
Zet die drie regels in een `.bat` en plan ze met **Taakplanner** direct na de wekelijkse backup.

**Let op:**
* Gebruik voor SERVER2012 `/E`, **niet** `/MIR`. De Pi bewaart daar zelf de PDF's van de afgedrukte bons
  (LEVBON\PDF, ...), en `/MIR` zou die wissen.
* Kopieer nooit `PYTHON\werkkopie` naar de Pi. De werkkopie van de webgebruikers staat op de Pi.

## 5. nginx op poort 8000

```bash
sudo cp /opt/basic2c/WEB/pi/nginx-basic2c.conf /etc/nginx/sites-available/basic2c
sudo ln -s /etc/nginx/sites-available/basic2c /etc/nginx/sites-enabled/basic2c
sudo nginx -t && sudo systemctl reload nginx
```
Laat de bestaande site `default` (je https-doorgeefluik) staan. Deze tweede site luistert op poort 8000.
Als poort 8000 op damme-rpi al in gebruik is, kies je een ander nummer in `nginx-basic2c.conf` en in `default-toevoegen.conf`.

## 6. filebrowser: bestanden beheren in de browser

```bash
curl -fsSL https://raw.githubusercontent.com/filebrowser/get/master/get.sh | sudo bash
DB=/opt/basic2c/.filebrowser.db
sudo -u wang filebrowser -d $DB config init
sudo -u wang filebrowser -d $DB config set --address 127.0.0.1 --port 8081 \
     --root /opt/basic2c --baseurl /BESTANDEN
sudo -u wang filebrowser -d $DB users add alain 'EEN-LANG-WACHTWOORD' --perm.admin
sudo cp /opt/basic2c/WEB/pi/filebrowser.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now filebrowser
```
Kies een wachtwoord van minstens 12 tekens. Daarna werkt `http://192.168.1.50:8000/BESTANDEN/`.
filebrowser kan alles in `/opt/basic2c` wijzigen of wissen. Laat het dus **alleen intern en via Tailscale** werken
en stuur het nooit door naar buiten. nginx laat `/BESTANDEN/` alleen toe vanaf het LAN en Tailscale, niet via de externe https-link (stap 8).

## 7. De webterminal

```bash
cd /opt/basic2c/WEB
sudo -u wang /opt/basic2c/venv/bin/python gebruikers.py toevoegen ALAIN --terminal 2
sudo -u wang /opt/basic2c/venv/bin/python gebruikers.py toevoegen PIET --terminal 1
sudo cp /opt/basic2c/WEB/pi/basic2c-web.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now basic2c-web
systemctl status basic2c-web             # "active (running)"
```
Test nu binnen het netwerk: **http://192.168.1.50:8000/BASIC2C/**, en met Tailscale: **http://damme-rpi:8000/BASIC2C/**.

## 8. Extern: https://hs-adcom.giradns.com/BASIC2C/

Op damme-rpi doet nginx al https voor `hs-adcom.giradns.com` (de site `default`). Voeg daar twee blokken aan toe:

1. Open de site: `sudo nano /etc/nginx/sites-available/default`
2. Zoek het `server { ... }`-blok met `listen 443 ssl` en `server_name hs-adcom.giradns.com` (of `_`).
3. Plak daarin, naast je andere `location`-blokken, de inhoud van
   [`default-toevoegen.conf`](default-toevoegen.conf):
```nginx
    location = /BASIC2C {
        return 301 /BASIC2C/;
    }
    location /BASIC2C/ {
        proxy_pass http://127.0.0.1:8000;          # zonder slash: het pad /BASIC2C/... blijft behouden
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;     # websocket
        proxy_set_header Connection $basic2c_connection;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_read_timeout 1h;                      # een terminal mag lang stilstaan
        proxy_buffering off;
    }
```
4. Test en laad opnieuw: `sudo nginx -t && sudo systemctl reload nginx`
5. Surf naar **https://hs-adcom.giradns.com/BASIC2C/**.

Opmerkingen:
* `$basic2c_connection` wordt gedefinieerd in de basic2c-site van stap 5. Die site moet dus aan staan.
  Je eigen `map ... $connection_upgrade` (als je die hebt) botst er niet mee.
* Wordt de redirect na het aanmelden `http://` in plaats van `https://`? Kijk dan na of `X-Forwarded-Proto https` erin staat.
* Alleen `/BASIC2C/` gaat naar buiten. `/BESTANDEN/` (filebrowser) blijft intern: de basic2c-site weigert het voor
  externe adressen.
* Draait BASIC2C ooit op een andere machine in Tailscale, vervang dan `127.0.0.1` door het 100.x.y.z-adres van die machine.

## 9. Programma's bijwerken

Nieuwe versie uit git (de gegevens blijven onaangeroerd):
```bash
sudo /opt/basic2c/WEB/pi/bijwerken.sh
```
Bij het herstarten sluiten alle terminals; de gebruikers melden zich daarna opnieuw aan.
Kopieer programma's niet met Samba of filebrowser: dan weet git niet meer welke versie er draait.

## 10. Reservekopie van de werkkopie

De werkkopie (bons, wijzigingen) en `gebruikers.json` staan **alleen op de Pi**. Een nachtelijke kopie,
7 dagen bewaard:
```bash
sudo tee /etc/cron.d/basic2c-backup >/dev/null <<'EOF'
15 2 * * * wang mkdir -p /opt/basic2c/RESERVE && tar czf /opt/basic2c/RESERVE/pi_$(date +\%a).tgz -C /opt/basic2c/PYTHON werkkopie gebruikers.json stations
EOF
```
Haal de map `RESERVE` geregeld op vanaf Windows (robocopy in dezelfde geplande taak, in de andere richting).

## 11. Als iets niet werkt

| wat je ziet | wat te doen |
|---|---|
| 502 Bad Gateway | de dienst draait niet: `journalctl -u basic2c-web -n 50` |
| aanmelden lukt, maar het scherm blijft "VERBINDEN..." | de websocket komt niet door: controleer in nginx (of in de proxy van stap 8C) `Upgrade` en `Connection` |
| "FOUT: geen kopie van D91 gevonden" op het scherm | stap 4: `/opt/basic2c/BACKUP/STOCK_D91_*.BS2` ontbreekt of is niet leesbaar voor `wang` |
| PDF komt niet | `journalctl -u basic2c-web` (Qt-bibliotheken uit stap 3?) en `PYTHON/uitvoer/WEB-<NAAM>/fouten.log` |
| `damme-rpi` niet gevonden | MagicDNS aan in Tailscale, of gebruik het 100.x.y.z-adres van de Pi |
| te veel foute aanmeldingen | 5 minuten wachten |

Logboek live volgen: `journalctl -u basic2c-web -f`.
