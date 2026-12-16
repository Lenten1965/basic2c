# BASIC2C op dhollander: Trixie, Tailscale, nginx, Samba en filebrowser

BASIC2C draait op de machine **dhollander** (in Tailscale). De Pi **damme-rpi** doet al https voor
`hs-adcom.giradns.com` en stuurt `/BASIC2C/` via Tailscale door naar dhollander (stap 8).

Na deze stappen werkt het zo:

| van waar | adres | hoe |
|---|---|---|
| binnen het netwerk | `http://<ip-van-de-pi>:8000/BASIC2C/` | rechtstreeks, http |
| onderweg, met Tailscale | `http://dhollander:8000/BASIC2C/` | via Tailscale (versleuteld, niets open in de router) |
| buiten het netwerk | `https://hs-adcom.giradns.com/BASIC2C/` | damme-rpi (https, site `default`) → Tailscale → dhollander, stap 8 |
| bestanden beheren (intern) | `http://<ip-van-de-pi>:8000/BESTANDEN/` | filebrowser |
| Windows-share (intern) | `\\<ip-van-de-pi>\basic2c` | Samba |

```
extern: browser ──https :443──> damme-rpi (nginx 'default') ──Tailscale──┐
intern: browser ──http  :8000──────────────────────────────────────────┴─> dhollander: nginx basic2c-site ──/BASIC2C/──> wang_web.py (127.0.0.1:8080)
                                                                    └─/BESTANDEN/─> filebrowser (127.0.0.1:8081, enkel intern)
```
Alleen nginx (poort 8000) en Samba zijn bereikbaar in het netwerk. De webterminal en filebrowser luisteren
alleen op dhollander zelf.

**Getest:** deze nginx-configuratie, intern via http op poort 8000/BASIC2C en extern via een https-proxy ervoor, telkens
met twee gebruikers tegelijk. PDF's maken zonder scherm werkt ook. Op een echte Pi is het nog niet getest.

Alle opdrachten typ je op **dhollander** (Raspberry Pi, Raspberry Pi OS Trixie), via `ssh`, Tailscale SSH of de
remote shell van Raspberry Pi Connect, behalve stap 8 (op damme-rpi).
Het LAN-adres van dhollander is `10.0.1.148`. Verandert dat, vervang het dan overal hieronder.

---

## 1. Besturingssysteem: Trixie

1. dhollander draait al de nieuwste Raspberry Pi OS Trixie: deze stap is dus in orde. Voor de volledigheid: het moet **Debian 13 Trixie** zijn, Raspberry Pi OS 64-bit (Trixie) op een Pi 4/5 met minstens 4 GB en een SSD,
   of gewone Debian 13 op een pc. Het moet Trixie (of nieuwer) zijn: WANGprint maakt de PDF's met PySide6, en dat
   vraagt glibc 2.39 of nieuwer.
2. Hostnaam `dhollander` (bij een Pi meteen instellen in Raspberry Pi Imager, met SSH aan).
3. Geef dhollander in de router een **vast IP-adres** (DHCP-reservatie): het huidige adres `10.0.1.148`, zodat de interne link en de Samba-share niet veranderen.
4. Controleer en werk bij:
```bash
cat /etc/os-release | grep CODENAME      # trixie
uname -m                                 # aarch64
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y unattended-upgrades  # veiligheidsupdates automatisch
```

## 2. Tailscale

dhollander zit al in Tailscale: controleer enkel de twee instellingen hieronder.

Met Tailscale kun je van overal bij dhollander (SSH, de webterminal, Samba), zonder poorten open te zetten in de router.
```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --ssh
```
Open de link die verschijnt en meld je aan. Zet daarna in de Tailscale-console:
* **MagicDNS** aan, zodat `dhollander` als naam werkt;
* bij de machines **dhollander en damme-rpi** **"Disable key expiry"**, zodat ze niet na 180 dagen van het netwerk vallen
  (dan valt ook de externe link weg).

Installeer de Tailscale-app op de laptops en telefoons die van buitenaf moeten werken.

## 3. Pakketten, gebruiker en programma

```bash
sudo apt install -y git nginx python3-venv samba \
     libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 fonts-liberation
sudo adduser --system --group --home /opt/basic2c wang
sudo git clone https://github.com/Lenten1965/basic2c.git /tmp/basic2c
sudo bash -c 'shopt -s dotglob; mv /tmp/basic2c/* /opt/basic2c/ && rmdir /tmp/basic2c'
sudo chown -R wang:wang /opt/basic2c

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
   hosts allow = 127.0.0.1 10.0.0.0/8 100.64.0.0/10
EOF
sudo systemctl restart smbd
```
`10.0.0.0/8` is het eigen netwerk (dhollander = 10.0.1.148), `100.64.0.0/10` laat Tailscale-toestellen toe.

**Op Windows, één keer:** laat Windows onthouden met welke gebruiker het de share opent. Anders probeert Windows je
eigen Windows-gebruiker, en krijg je *ERROR 5 Toegang geweigerd*:
```
cmdkey /add:10.0.1.148 /user:wang /pass:HET-SAMBA-WACHTWOORD
dir \\10.0.1.148\basic2c
```
Doe dit als dezelfde Windows-gebruiker die later de geplande taak uitvoert.

Zet de gegevens in `/opt/basic2c`, met dezelfde indeling als de map BASIC2C op Windows. Elke week, na
"Data-backup naar BASIC2C" (global5 MENU.MN 35), op Windows:
```
robocopy C:\...\BASIC2C\BACKUP     \\10.0.1.148\basic2c\BACKUP     /MIR
robocopy C:\...\BASIC2C\EXPORT     \\10.0.1.148\basic2c\EXPORT     /MIR
robocopy C:\...\BASIC2C\SERVER2012 \\10.0.1.148\basic2c\SERVER2012 /E
```
Dat gebeurt nu automatisch: global5 MENU.MN **35** kopieert na de export ook naar de Pi (B:) en de USB-stick (G:),
als ze bereikbaar zijn. Zonder global5: `BASIC2C\SCRIPTS\ACTUALISEER_KOPIEEN.bat`. De lijst van wat er gekopieerd
werd staat telkens in `BASIC2C\GEKOPIEERD.TXT`. De robocopy-regels hierboven heb je dus enkel nodig voor een eerste kopie met de hand.

**Let op:**
* Gebruik voor SERVER2012 `/E`, **niet** `/MIR`. dhollander bewaart daar zelf de PDF's van de afgedrukte bons
  (LEVBON\PDF, ...), en `/MIR` zou die wissen.
* Kopieer nooit `PYTHON\werkkopie` naar dhollander. De werkkopie van de webgebruikers staat op dhollander.

## 5. nginx op poort 8000

```bash
sudo cp /opt/basic2c/WEB/pi/nginx-basic2c.conf /etc/nginx/sites-available/basic2c
sudo ln -s /etc/nginx/sites-available/basic2c /etc/nginx/sites-enabled/basic2c
sudo nginx -t && sudo systemctl reload nginx
```
Heeft dhollander al een eigen nginx-site `default`, laat die dan staan: deze site luistert apart op poort 8000.
Als poort 8000 op dhollander al in gebruik is, kies je een ander nummer in `nginx-basic2c.conf` en in `default-toevoegen.conf`.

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
Kies een wachtwoord van minstens 12 tekens. Daarna werkt `http://10.0.1.148:8000/BESTANDEN/`.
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
Test nu binnen het netwerk: **http://10.0.1.148:8000/BASIC2C/**, en met Tailscale: **http://dhollander:8000/BASIC2C/**.

## 8. Extern: https://hs-adcom.giradns.com/BASIC2C/ (op damme-rpi)

damme-rpi doet al https voor `hs-adcom.giradns.com` (nginx-site `default`). Daar komen twee stukken bij;
alles staat in [`default-toevoegen.conf`](default-toevoegen.conf).

1. Zoek op damme-rpi het Tailscale-adres van dhollander: `tailscale ip -4 dhollander` (bv. `100.101.102.103`).
2. `sudo nano /etc/nginx/sites-available/default`
3. Plak **helemaal bovenaan, buiten elk `server`-blok**:
```nginx
map $http_upgrade $basic2c_connection {
    default upgrade;
    ''      close;
}
```
4. Plak **binnen** het `server`-blok met `listen 443 ssl` voor hs-adcom.giradns.com, naast je andere `location`-blokken
   (vervang `100.101.102.103` door het adres uit punt 1):
```nginx
    location = /BASIC2C {
        return 301 /BASIC2C/;
    }
    location /BASIC2C/ {
        proxy_pass http://100.101.102.103:8000;    # dhollander via Tailscale; zonder slash: pad blijft /BASIC2C/...
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;     # websocket
        proxy_set_header Connection $basic2c_connection;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-Host $host;
        proxy_set_header X-Forwarded-Proto https;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_connect_timeout 5s;
        proxy_read_timeout 1h;                      # een terminal mag lang stilstaan
        proxy_buffering off;
    }
```
5. `sudo nginx -t && sudo systemctl reload nginx`, en surf naar **https://hs-adcom.giradns.com/BASIC2C/**.

Opmerkingen:
* Gebruik het 100.x-adres en niet de naam `dhollander`. nginx zoekt een naam maar één keer op, bij het starten,
  en als MagicDNS dan nog niet klaar is, start nginx niet.
* Het verkeer van damme-rpi naar dhollander loopt via Tailscale en is dus versleuteld, ook al staat er `http://`.
* Het echte IP-adres van wie inlogt: damme-rpi geeft het door in `X-Real-IP`. De basic2c-site op dhollander
  vertrouwt dat alleen van Tailscale-adressen (`set_real_ip_from 100.64.0.0/10`). Zo werkt de blokkering na
  foute aanmeldingen per echte bezoeker, en blijft `/BESTANDEN/` voor externe bezoekers geweigerd.
* Alleen `/BASIC2C/` gaat naar buiten. filebrowser (`/BESTANDEN/`) blijft intern.
* Als je in `default` al een `map ... $connection_upgrade` hebt, mag die blijven: `$basic2c_connection` botst er niet mee.
* 502 Bad Gateway op de externe link, terwijl het intern wel werkt? Test dan op damme-rpi met
  `curl -I http://100.101.102.103:8000/BASIC2C/login`. Gaat dat niet, dan staat er een firewall op dhollander,
  of blokkeert een Tailscale-ACL poort 8000.

## 9. Programma's bijwerken

Nieuwe versie uit git (de gegevens blijven onaangeroerd):
```bash
sudo /opt/basic2c/WEB/pi/bijwerken.sh
```
Bij het herstarten sluiten alle terminals; de gebruikers melden zich daarna opnieuw aan.
Altijd met `sudo` (zonder sudo stopt het script meteen). Een open browserpagina herlaadt zichzelf na de update.

**Automatisch bijwerken (aanbevolen, eenmalig instellen):** de Pi kijkt elke 5 minuten of er een nieuwe
versie op GitHub staat en werkt zichzelf bij zodra niemand een terminal open heeft.
```bash
sudo cp /opt/basic2c/WEB/pi/basic2c-bijwerken.service /opt/basic2c/WEB/pi/basic2c-bijwerken.timer /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now basic2c-bijwerken.timer
```
Nakijken wat het deed: `journalctl -u basic2c-bijwerken --since today`.
Kopieer programma's niet met Samba of filebrowser: dan weet git niet meer welke versie er draait.

## 10. Reservekopie van de werkkopie

De werkkopie (bons, wijzigingen) en `gebruikers.json` staan **alleen op dhollander**. Een nachtelijke kopie,
7 dagen bewaard:
```bash
sudo tee /etc/cron.d/basic2c-backup >/dev/null <<'EOF'
15 2 * * * wang mkdir -p /opt/basic2c/RESERVE && tar czf /opt/basic2c/RESERVE/pi_$(date +\%a).tgz -C /opt/basic2c/PYTHON werkkopie gebruikers.json stations
EOF
```
Haal de map `RESERVE` geregeld op vanaf Windows (robocopy in dezelfde geplande taak, in de andere richting).

## 11. Volledige kopie op een USB-stick (herstel op een nieuwe Pi)

Een stick in dhollander krijgt (standaard woensdag en vrijdag vanaf 20:00) een volledige kopie: programma's met git,
alle gegevens, gebruikers, stations, de services en timers, nginx, Samba (met wachtwoord), filebrowser, de
Python-pakketten en de Tailscale-identiteit. Met die stick werkt een verse Raspberry Pi meteen: zie
[`usbbackup/HERSTELLEN.txt`](usbbackup/HERSTELLEN.txt), dat ook op de stick staat.

Eenmalig inschakelen (zet het programma als `/usr/local/sbin/basic2c-usbbackup`, de timer, en bereidt de stick voor):
```bash
sudo /opt/basic2c/WEB/pi/usbbackup_activeren.sh
sudo -u wang /opt/basic2c/venv/bin/python /opt/basic2c/WEB/gebruikers.py beheerder ALAIN
```
Instellen (dagen, uur, wachten op open terminals, SERVER2012 mee of niet, aantal oude werkkopieën) en de toestand
bekijken: knop **BACKUP** bovenaan de webterminal (enkel voor beheerders, nu enkel ALAIN), of in de terminal van de Pi:
`sudo basic2c-usbbackup --instellen`.
De timer kijkt elke 5 minuten of het tijd is; staat er nog een terminal open, dan wacht hij tot ze dicht zijn,
maar ten laatste tot het uur bij *uiterlijk* (standaard 23:30). Stond de Pi uit, dan volgt de backup zodra hij weer aan is.

* Stick: wordt herkend aan het label `BASIC2C-USB` (ext4). Een nieuwe stick voorbereiden (wist alles):
  `sudo basic2c-usbbackup --voorbereiden`. Windows kan de stick niet lezen.
* Met de hand: `sudo basic2c-usbbackup --nu`. Toestand: `basic2c-usbbackup --status`.
  Logboek: `/var/lib/basic2c-usb/backup.log` (ook op de webpagina).
* De eerste backup kopieert alles (SERVER2012 is groot, reken op een uur of meer); daarna enkel wat veranderde.
* De stick bevat klantgegevens en sleutels (Tailscale, Samba): bewaar hem veilig.

## 12. Als iets niet werkt

| wat je ziet | wat te doen |
|---|---|
| 502 Bad Gateway | de dienst draait niet: `journalctl -u basic2c-web -n 50` |
| aanmelden lukt, maar het scherm blijft "VERBINDEN..." | de websocket komt niet door: controleer in nginx (of in de proxy van stap 8C) `Upgrade` en `Connection` |
| "FOUT: geen kopie van D91 gevonden" op het scherm | stap 4: `/opt/basic2c/BACKUP/STOCK_D91_*.BS2` ontbreekt of is niet leesbaar voor `wang` |
| PDF komt niet | `journalctl -u basic2c-web` (Qt-bibliotheken uit stap 3?) en `PYTHON/uitvoer/WEB-<NAAM>/fouten.log` |
| `dhollander` niet gevonden | MagicDNS aan in Tailscale, of gebruik het 100.x.y.z-adres |
| te veel foute aanmeldingen | 5 minuten wachten |
| Windows: *systeemfout 86* / *wachtwoord onjuist*, terwijl `smbclient` op de Pi wel werkt | Windows meldt zich aan met het oude NTLMv1 (`reg query HKLM\SYSTEM\CurrentControlSet\Control\Lsa /v LmCompatibilityLevel` geeft 0, 1 of 2). Snel: in `/etc/samba/smb.conf` onder `[global]` de regel `ntlm auth = ntlmv1-permitted` en `sudo systemctl restart smbd`. Beter, later: LmCompatibilityLevel op Windows op 3 zetten, en die regel weer weg |
| robocopy: *ERROR 5 Toegang geweigerd* | Windows meldt zich aan met de verkeerde gebruiker: op Windows `net use * /delete /y`, dan `cmdkey` uit stap 4. Op dhollander: `sudo pdbedit -L` moet `wang` tonen (anders `sudo smbpasswd -a wang`), `ls -ld /opt/basic2c` moet `wang wang` tonen, en `smbclient //localhost/basic2c -U wang -c ls` moet de map tonen |

Logboek live volgen: `journalctl -u basic2c-web -f`.
