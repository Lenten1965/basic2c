# BASIC2C op een Raspberry Pi, achter nginx, op https://<pi>/global5/

Na deze stappen draait de webterminal als dienst op de Pi. nginx doet https en stuurt `/global5/` door naar
`wang_web.py`, dat alleen op de Pi zelf luistert (127.0.0.1:8080). Elke gebruiker meldt zich aan op
`https://<pi>/global5/` en komt in zijn eigen terminal.

Getest: dezelfde nginx-configuratie, met twee gebruikers tegelijk en PDF-afdrukken zonder scherm (Qt offscreen).
Op een echte Pi is het nog niet getest.

## 0. Wat je nodig hebt

* Een Raspberry Pi 4 of 5 (4 GB of meer) met **Raspberry Pi OS 64-bit op basis van Debian 13 "Trixie"**.
  Dat moet Trixie zijn: WANGprint maakt de PDF's met PySide6, en dat bestaat voor de Pi alleen voor Trixie
  (glibc 2.39 of nieuwer). Controleer met `cat /etc/os-release` (VERSION_CODENAME=trixie) en `uname -m` (aarch64).
* Een vast IP-adres voor de Pi (in je router), bv. `192.168.1.50`, en de naam `raspberrypi.local` of een eigen naam.
* De BASIC2C-gegevens: de mappen `BACKUP`, `EXPORT` en `SERVER2012` van de Windows-PC.

Alle opdrachten hieronder typ je op de Pi (via `ssh` of het toetsenbord). Vervang `192.168.1.50` en
`raspberrypi.local` door die van jouw Pi.

## 1. Pakketten

```bash
sudo apt update && sudo apt full-upgrade -y
sudo apt install -y git nginx python3-venv openssl \
     libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3 fonts-liberation
```
(`libegl1` en de rest zijn nodig voor Qt/WANGprint zonder scherm; `fonts-liberation` vervangt Courier New.)

## 2. Gebruiker en programma

```bash
sudo adduser --system --group --home /opt/basic2c wang
sudo git clone https://github.com/Lenten1965/basic2c.git /opt/basic2c/code-tmp
sudo bash -c 'shopt -s dotglob; mv /opt/basic2c/code-tmp/* /opt/basic2c/ && rmdir /opt/basic2c/code-tmp'
sudo chown -R wang:wang /opt/basic2c
```
(Zolang de webversie nog niet in `main` zit: `sudo -u wang git -C /opt/basic2c checkout web-multiuser`.)

## 3. Python-omgeving

```bash
sudo -u wang python3 -m venv /opt/basic2c/venv
sudo -u wang /opt/basic2c/venv/bin/pip install -r /opt/basic2c/WEB/requirements.txt \
                                               -r /opt/basic2c/WANGPRINT/requirements.txt
```
Het installeren van PySide6 duurt even (ongeveer 200 MB).

## 4. Gegevens op de Pi zetten

Zet de mappen in `/opt/basic2c`, met dezelfde indeling als de map BASIC2C op Windows:

```
/opt/basic2c/BACKUP/       platter-kopieën (*.BS2)
/opt/basic2c/EXPORT/       CL-export
/opt/basic2c/SERVER2012/   kopie van J:
```

De eenvoudigste manier is een gedeelde map (Samba), zodat Windows er gewoon naar kan kopiëren:

```bash
sudo apt install -y samba
sudo smbpasswd -a wang                       # kies een wachtwoord voor de share
sudo tee -a /etc/samba/smb.conf >/dev/null <<'EOF'

[basic2c]
   path = /opt/basic2c
   valid users = wang
   read only = no
   force user = wang
EOF
sudo systemctl restart smbd
```
Op Windows (elke week na "Data-backup naar BASIC2C"):
```
robocopy C:\...\BASIC2C\BACKUP     \\192.168.1.50\basic2c\BACKUP     /MIR
robocopy C:\...\BASIC2C\EXPORT     \\192.168.1.50\basic2c\EXPORT     /MIR
robocopy C:\...\BASIC2C\SERVER2012 \\192.168.1.50\basic2c\SERVER2012 /E
```
**Let op:**
* Gebruik voor SERVER2012 `/E`, **niet** `/MIR`. De Pi bewaart daar zelf de PDF's van de afgedrukte bons
  (LEVBON\PDF, ...), en `/MIR` zou die wissen.
* Kopieer nooit `PYTHON\werkkopie` naar de Pi. De werkkopie van de webgebruikers staat op de Pi
  (`/opt/basic2c/PYTHON/werkkopie`). Een PC die dezelfde werkkopie moet gebruiken, zet in zijn
  `PYTHON\instellingen.json`: `{"data_map": "\\\\192.168.1.50\\basic2c\\PYTHON"}`.

## 5. Gebruikers aanmaken

```bash
cd /opt/basic2c/WEB
sudo -u wang /opt/basic2c/venv/bin/python gebruikers.py toevoegen ALAIN --terminal 2
sudo -u wang /opt/basic2c/venv/bin/python gebruikers.py toevoegen PIET --terminal 1
sudo -u wang /opt/basic2c/venv/bin/python gebruikers.py lijst
```
Het wachtwoord wordt gevraagd (minstens 8 tekens). Een wachtwoord wijzigen gaat met `gebruikers.py wachtwoord PIET`.

## 6. Certificaat voor https

**In het eigen netwerk** maak je een eigen certificaat (de browser waarschuwt de eerste keer; kies dan "toch doorgaan"):
```bash
sudo mkdir -p /etc/ssl/basic2c
sudo openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
     -subj "/CN=raspberrypi.local" \
     -addext "subjectAltName=DNS:raspberrypi.local,IP:192.168.1.50" \
     -keyout /etc/ssl/basic2c/basic2c.key -out /etc/ssl/basic2c/basic2c.crt
sudo chmod 600 /etc/ssl/basic2c/basic2c.key
```
**Bereikbaar van buitenaf** met een eigen domeinnaam (bv. `wang.mijnbedrijf.be` naar je router, poort 80 en 443
doorgestuurd naar de Pi): gebruik dan Let's Encrypt in plaats van het eigen certificaat:
```bash
sudo apt install -y certbot python3-certbot-nginx
sudo certbot --nginx -d wang.mijnbedrijf.be      # na stap 7; past ssl_certificate zelf aan
```

## 7. nginx

```bash
sudo cp /opt/basic2c/WEB/pi/nginx-global5.conf /etc/nginx/sites-available/basic2c
sudo ln -s /etc/nginx/sites-available/basic2c /etc/nginx/sites-enabled/basic2c
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl reload nginx
```
Heb je op de Pi al een nginx-site, voeg dan niet het hele bestand toe. Neem alleen het `map`-blok
(bovenaan, buiten `server`) en de twee `location /global5...`-blokken over in je bestaande `server { listen 443 ... }`.

Een ander pad dan `/global5`? Pas het aan op de drie plaatsen in het bestand (twee keer `location`, en
`X-Forwarded-Prefix`). De webterminal zelf hoeft niets te weten: alle links zijn relatief.

## 8. De dienst starten

```bash
sudo cp /opt/basic2c/WEB/pi/basic2c-web.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now basic2c-web
systemctl status basic2c-web            # moet "active (running)" tonen
```
Surf nu naar **https://192.168.1.50/global5/** (of https://raspberrypi.local/global5/) en meld je aan.

## 9. Bijwerken naar een nieuwe versie

```bash
sudo -u wang git -C /opt/basic2c pull
sudo -u wang /opt/basic2c/venv/bin/pip install -r /opt/basic2c/WEB/requirements.txt -r /opt/basic2c/WANGPRINT/requirements.txt
sudo systemctl restart basic2c-web
```
Bij een herstart sluiten alle terminals; de gebruikers melden zich daarna opnieuw aan.

## 10. Als iets niet werkt

| wat je ziet | wat te doen |
|---|---|
| 502 Bad Gateway | de dienst draait niet: `journalctl -u basic2c-web -n 50` |
| aanmelden lukt, maar het scherm blijft "VERBINDEN..." | de websocket gaat niet door nginx: controleer `map $http_upgrade` en de `Upgrade`/`Connection`-regels |
| "Nog geen gebruikers" in het logboek | stap 5 |
| "FOUT: geen kopie van D91 gevonden" op het scherm | stap 4: `/opt/basic2c/BACKUP/STOCK_D91_*.BS2` ontbreekt of is niet leesbaar voor `wang` |
| PDF komt niet | `journalctl -u basic2c-web` (Qt-bibliotheken uit stap 1? `QT_QPA_PLATFORM=offscreen` in de dienst?) en `PYTHON/uitvoer/WEB-<NAAM>/fouten.log` |
| te veel foute aanmeldingen | 5 minuten wachten (per IP-adres) |

Logboek live volgen: `journalctl -u basic2c-web -f` (aanmeldingen, foute pogingen, gestarte en gestopte terminals).
