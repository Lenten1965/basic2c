#!/bin/bash
# Knop BESTANDEN in de webversie: filebrowser met de aanmelding van BASIC2C.
# Gebruik:  sudo /opt/basic2c/WEB/pi/bestanden_activeren.sh      (nog eens uitvoeren mag)
#   * archief = /home/alain/Documents; elke gebruiker krijgt er een map met zijn naam en ziet enkel die,
#     beheerders van BASIC2C zien het hele archief;
#   * vervangt de aparte aanmelding van filebrowser. De oude databank /home/alain/.filebrowser.db blijft staan;
#   * lukt er iets niet, dan komen de vorige instellingen terug.
set -euo pipefail
[ "$(id -u)" -eq 0 ] || { echo "Start dit script met sudo:  sudo $0"; exit 1; }

PI=/opt/basic2c/WEB/pi
DB=/home/alain/.filebrowser-basic2c.db
ARCHIEF=/home/alain/Documents
DIENST=/etc/systemd/system/filebrowser.service
SITE=/etc/nginx/sites-available/basic2c
SITE80=/etc/nginx/sites-available/bestanden
RESERVE=/var/backups/basic2c-bestanden_$(date +%Y%m%d_%H%M%S)

[ -x /usr/local/bin/filebrowser ] || { echo "filebrowser ontbreekt: eerst stap 5 van 'Reserve-Pi klaarzetten' in de handleiding."; exit 1; }
[ -f "$SITE" ] || { echo "De webversie van BASIC2C is hier nog niet geinstalleerd."; exit 1; }
grep -q bestanden-wie /opt/basic2c/WEB/wang_web.py || { echo "Eerst bijwerken:  sudo $PI/bijwerken.sh"; exit 1; }

mkdir -p "$RESERVE"
for f in "$DIENST" "$SITE" "$SITE80" "$DB"; do
    if [ -f "$f" ]; then cp -p "$f" "$RESERVE/"; fi
done
terug() {
    trap - ERR
    echo "MISLUKT: de vorige instellingen komen terug."
    systemctl stop filebrowser || true
    for f in "$DIENST" "$SITE" "$SITE80" "$DB"; do
        if [ -f "$RESERVE/$(basename "$f")" ]; then cp -p "$RESERVE/$(basename "$f")" "$f"; else rm -f "$f"; fi
    done
    systemctl daemon-reload || true
    systemctl start filebrowser || true
    if nginx -t -q; then systemctl reload nginx || true; fi
    exit 1
}
trap terug ERR

echo "1/3 filebrowser instellen"
systemctl stop filebrowser 2>/dev/null || true
install -d -o alain -g alain "$ARCHIEF"
rm -f "$DB"
fb() { sudo -u alain /usr/local/bin/filebrowser -d "$DB" "$@" >/dev/null 2>"$RESERVE/fout.log" || { cat "$RESERVE/fout.log"; return 1; }; }
# uploads in stukken van 750 kB: damme-rpi (nginx) laat standaard hoogstens 1 MB per verzoek toe
fb config init --address 127.0.0.1 --port 8081 --root "$ARCHIEF" --baseURL /BASIC2C/BESTANDEN \
    --auth.method proxy --auth.header X-Basic2c-Gebruiker --auth.logoutPage /BASIC2C/ \
    --tus.chunkSize 768000 --createUserDir --locale nl --perm.admin=false --perm.execute=false --perm.share=false
# map van een gebruiker rechtstreeks in het archief (standaard maakt filebrowser users/<NAAM>; daar is geen optie voor)
TMP=$(sudo -u alain mktemp -d)
fb config export "$TMP/fb.json"
sed -i 's|"userHomeBasePath": *"[^"]*"|"userHomeBasePath": "/"|' "$TMP/fb.json"
grep -q '"userHomeBasePath": "/"' "$TMP/fb.json"
fb config import "$TMP/fb.json"
rm -f "$TMP/fb.json"; rmdir "$TMP"
# de gezamenlijke gebruiker van de beheerders ziet het hele archief; het wachtwoord wordt nergens gebruikt
fb users add beheerder "$(head -c 24 /dev/urandom | base64)" --scope / --lockPassword \
    --perm.admin=false --perm.execute=false --perm.share=false --locale nl
chmod 600 "$DB"
install -m 644 "$PI/filebrowser.service" "$DIENST"
systemctl daemon-reload
systemctl enable --quiet filebrowser
systemctl restart filebrowser

echo "2/3 nginx"
install -m 644 "$PI/nginx-basic2c.conf" "$SITE"
if [ -f "$SITE80" ]; then
    # het adres zonder poort stuurt door naar BASIC2C
    cat > "$SITE80" <<'NGINX'
server {
    listen 80 default_server;
    server_name _;
    location / {
        return 302 http://$host:8000/BASIC2C/bestanden;
    }
}
NGINX
fi
nginx -t -q
systemctl reload nginx

echo "3/3 controle"
systemctl restart basic2c-web
code=""
for _ in $(seq 20); do
    code=$(curl -s -o /dev/null -w '%{http_code}' -X POST -H 'X-Basic2c-Gebruiker: beheerder' \
        http://127.0.0.1:8081/BASIC2C/BESTANDEN/api/login || true)
    web=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/bestanden-wie || true)
    [ "$code $web" = "200 401" ] && break
    sleep 1
done
[ "$code $web" = "200 401" ] || { echo "filebrowser: $code, webversie: $web"; false; }
trap - ERR
echo "KLAAR: meld af en opnieuw aan in BASIC2C, dan staat de knop BESTANDEN bovenaan."
