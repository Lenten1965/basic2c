#!/usr/bin/env python3
"""
usbbackup.py - volledige kopie van BASIC2C (webversie) op een USB-stick in de Pi.

Op de stick komt alles om een VERSE Raspberry Pi meteen te laten werken (zie usbbackup/HERSTELLEN.txt):
    basic2c/      /opt/basic2c zelf: programma's (met .git), gegevens (werkkopie, BACKUP, EXPORT,
                  SERVER2012, PDF), gebruikers, stations, instellingen
    systeem/      services en timers, nginx-site, Samba-share en -wachtwoord, filebrowser,
                  pip-versies, eventueel de Tailscale-identiteit
    wielen/       de Python-pakketten (aiohttp, PySide6, ...) zodat het installeren geen pip-internet vraagt
    historiek/    de laatste N kopieën van de werkkopie (klein, per backup een .tgz)
    INSTALLEER.sh, HERSTELLEN.txt, LAATSTE_BACKUP.txt

Draait als root (basic2c-usbbackup.timer, elke 5 minuten): kijkt in de instellingen (de webpagina
BACKUP schrijft ze in /opt/basic2c/PYTHON/usb_backup.json) of er een backup moet gebeuren.

    basic2c-usbbackup --gepland          (de timer) backup als het tijd is, of als de webpagina "NU" vroeg
    basic2c-usbbackup --nu               meteen een backup
    basic2c-usbbackup --voorbereiden     een stick klaarmaken (ext4, label BASIC2C-USB) - WIST de stick
    basic2c-usbbackup --status           toon de toestand
    basic2c-usbbackup --instellen        dagen, uur en opties instellen in de terminal van de Pi
                                         (hetzelfde als de knop BACKUP in de webversie)
    basic2c-usbbackup --server-instellen aanmelding voor SERVER2012 ingeven (eenmalig): vanaf dan haalt elke
                                         backup eerst de nieuwe documenten van de server op
    basic2c-usbbackup --server-nu        nu nieuwe documenten ophalen, zonder backup

De stick wordt herkend aan zijn label BASIC2C-USB. Na de backup wordt hij afgekoppeld (veilig uittrekken),
behalve als iemand anders hem aankoppelde.
"""
import argparse
import datetime as dt
import json
import os
import re
import shutil
import subprocess
import sys
import time

BASIS = "/opt/basic2c"
INSTELLINGEN = os.path.join(BASIS, "PYTHON", "usb_backup.json")   # schrijfbaar voor wang (webpagina)
STATUSMAP = "/var/lib/basic2c-usb"                                # enkel root schrijft, iedereen leest
STATUS = os.path.join(STATUSMAP, "status.json")
LOGBOEK = os.path.join(STATUSMAP, "backup.log")
LABEL = "BASIC2C-USB"
AANKOPPEL = "/mnt/basic2c-usb"
SLOT = "/run/basic2c-usbbackup.lock"
INSTALLATIE = os.path.join(BASIS, "WEB", "pi", "usbbackup")      # INSTALLEER.sh en HERSTELLEN.txt

# Documenten van de Windows-server (enkel lezen, enkel wat op de Pi nog niet bestaat; nooit iets wissen).
# De aanmelding staat enkel in SERVER_CRED (root, 0600): niet in /opt/basic2c, dus niet in git en niet op de stick.
SERVER_CRED = "/etc/basic2c-server.cred"
SERVER_KOPPEL = "/run/basic2c-server"
SERVER_GEBRUIKER = "wang"
# Afspraak Alain 23-12-2026: enkel nieuwe bestanden, in de (onder)mappen op de Pi waar al bestanden staan.
# Een map die op de Pi niet bestaat of leeg is, wordt niet opgehaald; het logboek noemt nieuwe mappen wel.
# Uitzondering: een nieuwe dag-, maand- of jaarmap (bv. peppol-in/2026-12-23, KLANT/2027) van dit of vorig jaar
# in een map die al op de Pi staat, komt volledig mee.
# (share, map in de share, map in SERVER2012 op de Pi)
SERVER_MAPPEN = [("Boekhouding", "global_data", "Boekhouding/global_data"),
                 ("gebruikers", "Desk/office/scans", "gebruikers/Desk/office/scans")]
SERVER_ALLES = ("peppol-in", "peppol-uit")       # alles hieronder komt mee, ook nieuwe en oude mappen (Alain)
SERVER_GEEN_LOSSE = ("scans",)                    # losse bestanden in de hoofdmap scans blijven weg (Alain)
SERVER_NIET = ("thumbs.db", "desktop.ini")

STANDAARD = {
    "aan": True,
    "dagen": [2, 4],             # 0 = maandag ... 6 = zondag: woensdag en vrijdag
    "uur": "20:00",
    "wachten_op_terminals": True,
    "uiterlijk": "23:30",        # dan toch, ook als er nog een terminal open staat
    "server2012": True,
    "pdf": True,
    "historiek": 8,
    "wielen": True,
    "tailscale": True,
    "nu": 0,                     # tijdstip waarop de webpagina "NU BACKUP MAKEN" vroeg
}
DAGNAMEN = ["maandag", "dinsdag", "woensdag", "donderdag", "vrijdag", "zaterdag", "zondag"]

# niet op de stick: wordt op de nieuwe Pi opnieuw gemaakt, of hoort er niet thuis
UITSLUITEN = ["/venv/", "/.cache/", "/.local/", "/.ssh/", "/.lesshst", "/.bash_history",
              "/PYTHON/cache/", "__pycache__/"]


# ---------------------------------------------------------------- instellingen (ook gebruikt door wang_web.py)

def _uur(tekst, standaard):
    try:
        u, m = str(tekst).strip().split(":")
        u, m = int(u), int(m)
        if 0 <= u <= 23 and 0 <= m <= 59:
            return f"{u:02d}:{m:02d}"
    except ValueError:
        pass
    return standaard


def geldig(ruw):
    """Zuivert instellingen: enkel gekende sleutels met een geldige waarde (dit bestand kan wang wijzigen)."""
    c = dict(STANDAARD)
    if not isinstance(ruw, dict):
        return c
    for k in ("aan", "wachten_op_terminals", "server2012", "pdf", "wielen", "tailscale"):
        if k in ruw:
            c[k] = bool(ruw[k])
    if isinstance(ruw.get("dagen"), list):
        c["dagen"] = sorted({int(d) for d in ruw["dagen"] if isinstance(d, (int, float)) and 0 <= int(d) <= 6})
    c["uur"] = _uur(ruw.get("uur", c["uur"]), STANDAARD["uur"])
    c["uiterlijk"] = _uur(ruw.get("uiterlijk", c["uiterlijk"]), STANDAARD["uiterlijk"])
    try:
        c["historiek"] = max(0, min(60, int(ruw.get("historiek", c["historiek"]))))
    except (TypeError, ValueError):
        pass
    try:
        c["nu"] = float(ruw.get("nu", 0) or 0)
    except (TypeError, ValueError):
        c["nu"] = 0
    return c


def _lees_json(pad, maximum=1 << 20):
    try:
        fd = os.open(pad, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return None
    with os.fdopen(fd, "rb") as f:
        try:
            return json.loads(f.read(maximum).decode("utf-8"))
        except ValueError:
            return None


def lees_instellingen(pad=INSTELLINGEN):
    return geldig(_lees_json(pad))


def lees_status():
    return _lees_json(STATUS) or {}


def laatste_moment(c, nu=None):
    """Het laatste geplande backupmoment dat al voorbij is (binnen 8 dagen), of None."""
    nu = nu or dt.datetime.now()
    u, m = map(int, c["uur"].split(":"))
    for terug in range(8):
        dag = (nu - dt.timedelta(days=terug)).date()
        if dag.weekday() in c["dagen"]:
            moment = dt.datetime.combine(dag, dt.time(u, m))
            if moment <= nu:
                return moment
    return None


def volgend_moment(c, nu=None):
    nu = nu or dt.datetime.now()
    if not c["aan"] or not c["dagen"]:
        return None
    u, m = map(int, c["uur"].split(":"))
    for vooruit in range(8):
        dag = (nu + dt.timedelta(days=vooruit)).date()
        if dag.weekday() in c["dagen"]:
            moment = dt.datetime.combine(dag, dt.time(u, m))
            if moment > nu:
                return moment
    return None


def uiterlijk_voor(c, moment):
    """Tot wanneer we wachten op open terminals: 'uiterlijk' op de dag van het moment (of de dag erna)."""
    u, m = map(int, c["uiterlijk"].split(":"))
    grens = dt.datetime.combine(moment.date(), dt.time(u, m))
    return grens if grens > moment else grens + dt.timedelta(days=1)


def sticks():
    """USB-partities (zonder root): [{pad, label, fstype, grootte, aangekoppeld, model}]."""
    try:
        uit = subprocess.run(["lsblk", "-J", "-b", "-p", "-o", "NAME,LABEL,FSTYPE,SIZE,MOUNTPOINT,TRAN,TYPE,MODEL,RM"],
                             capture_output=True, text=True, timeout=10).stdout
        boom = json.loads(uit)["blockdevices"]
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        return []
    systeem = {"/", "/boot", "/boot/firmware"}
    lijst = []
    for schijf in boom:
        if schijf.get("tran") != "usb" or schijf.get("type") != "disk":
            continue
        kinderen = schijf.get("children") or [schijf]
        if any(k.get("mountpoint") in systeem for k in kinderen):
            continue          # de systeemschijf (de SSD van de Pi hangt ook aan USB)
        for k in kinderen:
            lijst.append({"pad": k["name"], "schijf": schijf["name"], "label": k.get("label") or "",
                          "fstype": k.get("fstype") or "", "grootte": int(k.get("size") or 0),
                          "aangekoppeld": k.get("mountpoint") or "", "model": (schijf.get("model") or "").strip()})
    return lijst


def terminals_open():
    return subprocess.run(["pgrep", "-f", "terminal_proces.py"], capture_output=True).returncode == 0


# ---------------------------------------------------------------- backup (root)

class Fout(Exception):
    pass


def log(tekst):
    regel = f"{dt.datetime.now():%Y-%m-%d %H:%M:%S}  {tekst}"
    print(regel, flush=True)
    os.makedirs(STATUSMAP, mode=0o755, exist_ok=True)
    with open(LOGBOEK, "a", encoding="utf-8") as f:
        f.write(regel + "\n")


def kort_logboek(max_regels=2000):
    try:
        with open(LOGBOEK, encoding="utf-8") as f:
            regels = f.readlines()
        if len(regels) > max_regels:
            with open(LOGBOEK + ".tmp", "w", encoding="utf-8") as f:
                f.writelines(regels[-max_regels:])
            os.replace(LOGBOEK + ".tmp", LOGBOEK)
    except OSError:
        pass


def bewaar_status(**velden):
    s = lees_status()
    s.update(velden)
    os.makedirs(STATUSMAP, mode=0o755, exist_ok=True)
    tmp = STATUS + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(s, f, ensure_ascii=False, indent=1)
    os.chmod(tmp, 0o644)
    os.replace(tmp, STATUS)


def doe(cmd, **kw):
    r = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if r.returncode != 0:
        raise Fout(f"{os.path.basename(cmd[0])} gaf fout {r.returncode}: {(r.stderr or r.stdout).strip()[-400:]}")
    return r.stdout


def mens(b):
    for eenheid in ("B", "KB", "MB", "GB", "TB"):
        if b < 1024 or eenheid == "TB":
            return f"{b:.0f} {eenheid}" if eenheid == "B" else f"{b:.1f} {eenheid}"
        b /= 1024


def koppel_stick():
    """Geeft (map, zelf_aangekoppeld)."""
    gevonden = [s for s in sticks() if s["label"] == LABEL]
    if not gevonden:
        anders = ", ".join(f"{s['pad']} ({s['fstype'] or '?'} {mens(s['grootte'])} {s['label']})" for s in sticks())
        raise Fout("GEEN STICK met label BASIC2C-USB gevonden"
                   + (f" (wel: {anders}; eerst voorbereiden: sudo basic2c-usbbackup --voorbereiden)" if anders else ""))
    s = gevonden[0]
    if s["fstype"] != "ext4":
        raise Fout(f"stick {s['pad']} is {s['fstype']}, geen ext4: eerst voorbereiden")
    if s["aangekoppeld"]:
        return s["aangekoppeld"], False
    os.makedirs(AANKOPPEL, exist_ok=True)
    doe(["mount", "-o", "noatime", s["pad"], AANKOPPEL])
    return AANKOPPEL, True


def ontkoppel(map_):
    subprocess.run(["sync"])
    for _ in range(5):
        if subprocess.run(["umount", map_], capture_output=True).returncode == 0:
            return True
        time.sleep(2)
    log(f"LET OP: {map_} kon niet afgekoppeld worden")
    return False


def bronmaat(uitsluiten):
    arg = ["du", "-sb"] + [f"--exclude={BASIS}{u.rstrip('/')}" if u.startswith("/") else f"--exclude={u.rstrip('/')}"
                           for u in uitsluiten] + [BASIS]
    r = subprocess.run(arg, capture_output=True, text=True)
    try:
        return int(r.stdout.split()[0])
    except (IndexError, ValueError):
        return 0


def kopieer_systeem(doel, c):
    """Wat buiten /opt/basic2c staat: services, nginx, Samba, filebrowser, Tailscale, pip-versies."""
    s = os.path.join(doel, "systeem")
    if os.path.isdir(s):
        shutil.rmtree(s)
    os.makedirs(os.path.join(s, "systemd"))
    units = sorted(f for f in os.listdir("/etc/systemd/system")
                   if (f.startswith("basic2c") or f.startswith("filebrowser")) and f.endswith((".service", ".timer")))
    aan = []
    for f in units:
        shutil.copy2(os.path.join("/etc/systemd/system", f), os.path.join(s, "systemd", f))
        if subprocess.run(["systemctl", "is-enabled", "--quiet", f]).returncode == 0:
            aan.append(f)
    with open(os.path.join(s, "ingeschakeld.txt"), "w") as f:
        f.write("\n".join(aan) + "\n")
    if os.path.exists("/etc/nginx/sites-available/basic2c"):
        shutil.copy2("/etc/nginx/sites-available/basic2c", os.path.join(s, "nginx-basic2c"))
    if os.path.exists("/etc/samba/smb.conf"):
        shutil.copy2("/etc/samba/smb.conf", os.path.join(s, "smb.conf.origineel"))
        sectie, bezig = [], False
        for regel in open("/etc/samba/smb.conf", encoding="utf-8", errors="replace"):
            if regel.strip().startswith("["):
                bezig = regel.strip().lower() == "[basic2c]"
            if bezig:
                sectie.append(regel)
        with open(os.path.join(s, "samba-basic2c.conf"), "w") as f:
            f.writelines(sectie)
        pw = os.path.join(s, "samba-wachtwoorden")
        if subprocess.run(["pdbedit", "-e", f"smbpasswd:{pw}"], capture_output=True).returncode == 0:
            os.chmod(pw, 0o600)
    for bron in ("/usr/local/bin/filebrowser",):
        if os.path.exists(bron):
            shutil.copy2(bron, os.path.join(s, os.path.basename(bron)))
    cron = [f for f in os.listdir("/etc/cron.d") if f.startswith("basic2c")] if os.path.isdir("/etc/cron.d") else []
    if cron:
        os.makedirs(os.path.join(s, "cron.d"))
        for f in cron:
            shutil.copy2(os.path.join("/etc/cron.d", f), os.path.join(s, "cron.d", f))
    if c["tailscale"]:
        try:
            shutil.copy2("/var/lib/tailscale/tailscaled.state", os.path.join(s, "tailscaled.state"))
            os.chmod(os.path.join(s, "tailscaled.state"), 0o600)
        except OSError as e:
            log(f"Tailscale-identiteit niet gekopieerd: {e}")
    with open(os.path.join(s, "hostname"), "w") as f:
        f.write(os.uname().nodename + "\n")
    info = [f"backup van {os.uname().nodename} op {dt.datetime.now():%d-%m-%Y %H:%M}"]
    for cmd in (["cat", "/etc/os-release"], ["uname", "-a"], ["hostname", "-I"],
                ["tailscale", "ip", "-4"], ["apt-mark", "showmanual"]):
        try:
            info.append("$ " + " ".join(cmd) + "\n" + subprocess.run(cmd, capture_output=True, text=True,
                                                                      timeout=20).stdout)
        except (OSError, subprocess.SubprocessError):
            pass
    with open(os.path.join(s, "info.txt"), "w") as f:
        f.write("\n".join(info))
    pip = os.path.join(BASIS, "venv", "bin", "pip")
    if os.path.exists(pip):
        vast = subprocess.run([pip, "freeze", "--exclude-editable"], capture_output=True, text=True).stdout
        with open(os.path.join(s, "pip-freeze.txt"), "w") as f:
            f.write(vast)
        if c["wielen"]:
            wielen(doel, pip, vast)


def wielen(doel, pip, vast):
    w = os.path.join(doel, "wielen")
    vorige = os.path.join(w, "pip-freeze.txt")
    if os.path.exists(vorige) and open(vorige).read() == vast and len(os.listdir(w)) > 1:
        return
    tmp = w + ".nieuw"
    shutil.rmtree(tmp, ignore_errors=True)
    os.makedirs(tmp)
    eisen = os.path.join(tmp, "pip-freeze.txt")
    with open(eisen, "w") as f:
        f.write(vast)
    r = subprocess.run([pip, "download", "-q", "--disable-pip-version-check", "-d", tmp, "-r", eisen],
                       capture_output=True, text=True, timeout=1800)
    if r.returncode != 0:
        shutil.rmtree(tmp, ignore_errors=True)
        log("wielen (Python-pakketten) NIET bijgewerkt, geen internet? Het installeren haalt ze dan online. "
            + r.stderr.strip()[-200:])
        return
    shutil.rmtree(w, ignore_errors=True)
    os.replace(tmp, w)
    log(f"wielen bijgewerkt: {len(os.listdir(w)) - 1} pakketten")


# ---------------------------------------------------------------- documenten van SERVER2012

def _server_naam():
    try:
        with open(SERVER_CRED, encoding="utf-8") as f:
            for regel in f:
                if regel.startswith("# server="):
                    return regel.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def _submap(basis, naam):
    """Naam zoals ze op de server geschreven is (Windows maakt geen verschil tussen hoofd- en kleine letters)."""
    for n in os.listdir(basis):
        if n.lower() == naam.lower() and os.path.isdir(os.path.join(basis, n)):
            return n
    return None


def _server_adres(server):
    """Ip-adres via DNS of, zoals Windows zelf, via NetBIOS (nmblookup van Samba)."""
    if subprocess.run(["getent", "ahostsv4", server], capture_output=True).returncode == 0:
        return server
    try:
        r = subprocess.run(["nmblookup", server], capture_output=True, text=True, timeout=20)
        for regel in r.stdout.splitlines():
            if "<00>" in regel and regel[:1].isdigit():
                return regel.split()[0]
    except (OSError, subprocess.SubprocessError):
        pass
    raise Fout(f"de Pi vindt {server} niet op het netwerk")


def _koppel_server(server, share):
    os.makedirs(SERVER_KOPPEL, mode=0o755, exist_ok=True)
    opties = (f"ro,credentials={SERVER_CRED},uid={SERVER_GEBRUIKER},gid={SERVER_GEBRUIKER},"
              "iocharset=utf8,soft,nosuid,nodev,noexec")
    doe(["mount", "-t", "cifs", f"//{_server_adres(server)}/{share}", SERVER_KOPPEL, "-o", opties], timeout=90)


def _inhoud(map_):
    """({naam in kleine letters: naam} van de bestanden, idem van de submappen)."""
    bestanden, mappen = {}, {}
    with os.scandir(map_) as it:
        for e in it:
            if e.is_dir(follow_symlinks=False):
                mappen[e.name.lower()] = e.name
            elif e.is_file(follow_symlinks=False):
                bestanden[e.name.lower()] = e.name
    return bestanden, mappen


def _periodemap(naam):
    """Mapnaam die een datum of jaartal is (2026, BJ2026, 2026-12, 20261223), van dit of vorig jaar."""
    m = re.fullmatch(r"(?:BJ)?(20\d\d)(?:([-_.]?)(0[1-9]|1[0-2])(?:\2(0[1-9]|[12]\d|3[01]))?)?", naam)
    return bool(m) and int(m.group(1)) >= dt.date.today().year - 1


def _heeft_bestanden(map_):
    return any(bestanden for _, _, bestanden in os.walk(map_))


def _vul_aan(bron, doel, pad, nieuwe_mappen, alles=False):
    """Nieuwe bestanden van bron naar doel, enkel waar op de Pi al bestanden staan; geeft (aantal, volledig)."""
    aantal, volledig = 0, True
    try:
        b_hier, m_hier = _inhoud(doel)
        b_srv, m_srv = _inhoud(bron)
    except PermissionError:         # bv. CODA-OUT: afgeschermd op de server, geen storing
        log(f"  server: {pad} overgeslagen: geen toegang")
        return 0, True
    except OSError as e:
        log(f"  server: {pad} niet opgehaald: {e.strerror}")
        return 0, False
    if pad in SERVER_GEEN_LOSSE:
        b_srv = {}
    if b_srv and not b_hier and not alles:
        log(f"  server: {pad}: {len(b_srv)} losse bestanden overgeslagen (op de Pi staan daar geen bestanden)")
    if b_hier or alles:
        nieuw = [n for k, n in sorted(b_srv.items())
                 if k not in b_hier and k not in SERVER_NIET and not k.startswith("~$")]
        if nieuw:
            r = subprocess.run(["runuser", "-u", SERVER_GEBRUIKER, "--", "rsync", "-t", "--ignore-existing",
                                "--chmod=F664", "--from0", "--files-from=-", "--stats", bron + "/", doel + "/"],
                               input="\0".join(nieuw), capture_output=True, text=True,
                               errors="surrogateescape", timeout=3 * 3600, env={**os.environ, "LC_ALL": "C.UTF-8"})
            for regel in r.stdout.splitlines():
                if regel.startswith("Number of regular files transferred:"):
                    aantal = int("".join(ch for ch in regel.split(":")[1] if ch.isdigit()) or 0)
            if r.returncode not in (0, 24):
                volledig = False
                log(f"  server: {pad} niet volledig opgehaald: {(r.stderr.strip().splitlines() or ['?'])[0][:200]}")
    for k, naam in sorted(m_srv.items()):
        van, hele_map = os.path.join(bron, naam), alles or k in SERVER_ALLES or _periodemap(naam)
        naar = os.path.join(doel, m_hier.get(k, naam))
        if k not in m_hier:
            if not hele_map:
                nieuwe_mappen.append(f"{pad}/{naam}")
                continue
            if not _heeft_bestanden(van):
                continue
            doe(["runuser", "-u", SERVER_GEBRUIKER, "--", "mkdir", "-m", "775", naar])
        n, goed = _vul_aan(van, naar, f"{pad}/{naam}", nieuwe_mappen, hele_map)
        aantal, volledig = aantal + n, volledig and goed
    return aantal, volledig


def haal_server():
    """Vult de mappen in SERVER2012 op de Pi aan met nieuwe documenten van de server.
    Een probleem (server uit, wachtwoord gewijzigd) komt in het logboek maar houdt de backup nooit tegen.
    Geeft een korte melding, of "" als er geen aanmelding ingesteld is."""
    server = _server_naam()
    if not server:
        return ""
    totaal, volledig = 0, True
    for share, map_, lokaal in SERVER_MAPPEN:
        doel = os.path.join(BASIS, "SERVER2012", lokaal)
        if not os.path.isdir(doel):
            continue
        gekoppeld = False
        try:
            _koppel_server(server, share)
            gekoppeld = True
            bron = SERVER_KOPPEL
            for deel in map_.split("/"):
                echt = _submap(bron, deel)
                if not echt:
                    raise Fout(f"map {map_} niet gevonden op de server")
                bron = os.path.join(bron, echt)
            nieuwe_mappen = []
            n, goed = _vul_aan(bron, doel, os.path.basename(lokaal), nieuwe_mappen)
            totaal, volledig = totaal + n, volledig and goed
            log(f"  server {lokaal}: {n} nieuw")
            if nieuwe_mappen:
                log(f"  server: {len(nieuwe_mappen)} mappen staan niet op de Pi en zijn overgeslagen: "
                    + ", ".join(nieuwe_mappen[:40]) + (" ..." if len(nieuwe_mappen) > 40 else ""))
        except (Fout, OSError, subprocess.SubprocessError) as e:
            volledig = False
            log(f"  server {share}: NIET opgehaald: {e}")
        finally:
            if gekoppeld:
                ontkoppel(SERVER_KOPPEL)
    melding = f"SERVER2012: {totaal} nieuwe documenten" + ("" if volledig else ", NIET volledig (zie logboek)")
    log(melding)
    return melding


def server_instellen():
    import getpass
    if not shutil.which("mount.cifs"):
        print("cifs-utils installeren ...")
        subprocess.run(["apt-get", "install", "-y", "-q", "cifs-utils"], check=True)
    print("Aanmelding voor SERVER2012. De Pi leest enkel op de server, hij schrijft er nooit.\n")
    server = input("Naam of ip-adres van de server [SERVER2012]: ").strip() or "SERVER2012"
    domein = input("Domein [dhollandera]: ").strip() or "dhollandera"
    gebruiker = input("Gebruiker [adcom]: ").strip() or "adcom"
    wachtwoord = getpass.getpass("Wachtwoord (je ziet niets terwijl je typt): ")
    nieuw = SERVER_CRED + ".nieuw"
    oud = SERVER_CRED + ".oud"
    if os.path.exists(nieuw):
        os.remove(nieuw)
    with os.fdopen(os.open(nieuw, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w", encoding="utf-8") as f:
        f.write(f"# server={server}\nusername={gebruiker}\npassword={wachtwoord}\ndomain={domein}\n")
    if os.path.exists(SERVER_CRED):
        os.replace(SERVER_CRED, oud)
    os.replace(nieuw, SERVER_CRED)
    try:
        for share in dict.fromkeys(m[0] for m in SERVER_MAPPEN):
            _koppel_server(server, share)
            ontkoppel(SERVER_KOPPEL)
    except (Fout, OSError, subprocess.SubprocessError) as e:
        os.remove(SERVER_CRED)
        if os.path.exists(oud):
            os.replace(oud, SERVER_CRED)
        print(f"\nNIET GELUKT, niets gewijzigd: {e}")
        print("Klopt het wachtwoord? Vindt de Pi de server niet, probeer dan opnieuw met zijn ip-adres.")
        return 1
    if os.path.exists(oud):
        os.remove(oud)
    print("\nGELUKT. Vanaf nu haalt elke backup eerst de nieuwe documenten op.")
    print("Nu meteen ophalen:  sudo basic2c-usbbackup --server-nu")
    return 0


def historiek(doel, c, stempel):
    h = os.path.join(doel, "historiek")
    os.makedirs(h, exist_ok=True)
    if c["historiek"] > 0:
        py = os.path.join(BASIS, "PYTHON")
        delen = [d for d in ("werkkopie", "gebruikers.json", "stations", "terminals.json", "printers.json",
                             "usb_backup.json") if os.path.exists(os.path.join(py, d))]
        doe(["tar", "czf", os.path.join(h, f"werkkopie_{stempel}.tgz"), "-C", py] + delen)
    oud = sorted(f for f in os.listdir(h) if f.startswith("werkkopie_") and f.endswith(".tgz"))
    for f in oud[:max(0, len(oud) - c["historiek"])]:
        os.remove(os.path.join(h, f))


def backup(c, reden):
    begin = time.time()
    stempel = dt.datetime.now().strftime("%Y%m%d_%H%M")
    log(f"=== backup gestart ({reden}) ===")
    bewaar_status(bezig=True, start=dt.datetime.now().isoformat(timespec="seconds"), reden=reden)
    map_, zelf = None, False
    try:
        map_, zelf = koppel_stick()
        server = haal_server() if c["server2012"] else ""
        uitsluiten = list(UITSLUITEN)
        if not c["server2012"]:
            uitsluiten.append("/SERVER2012/")
        if not c["pdf"]:
            uitsluiten.append("/PDF/")
        nodig = bronmaat(uitsluiten)
        st = os.statvfs(map_)
        totaal, vrij = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
        if nodig > totaal * 0.92 - 2 * 1024 ** 3:       # plaats voor wielen, historiek en systeem
            raise Fout(f"STICK TE KLEIN: {mens(nodig)} nodig, stick {mens(totaal)} ({mens(vrij)} vrij)"
                       + ("" if not c["server2012"] else "; zet eventueel SERVER2012 uit"))
        log(f"stick {map_}: {mens(totaal)}, {mens(vrij)} vrij; te kopiëren {mens(nodig)}")
        doel = os.path.join(map_, "basic2c")
        os.makedirs(doel, exist_ok=True)
        cmd = ["rsync", "-aH", "--delete", "--delete-excluded", "--numeric-ids", "--stats"]
        cmd += [f"--exclude={u}" for u in uitsluiten] + [BASIS + "/", doel + "/"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode not in (0, 24):       # 24 = bestanden verdwenen tijdens het kopiëren: geen probleem
            raise Fout(f"rsync gaf fout {r.returncode}: {r.stderr.strip()[-400:]}")
        for regel in r.stdout.splitlines():
            if regel.startswith(("Number of regular files transferred", "Total transferred file size")):
                log("  " + regel.strip())
        historiek(map_, c, stempel)
        kopieer_systeem(map_, c)
        hier = INSTALLATIE
        shutil.copy2(os.path.join(hier, "INSTALLEER.sh"), os.path.join(map_, "INSTALLEER.sh"))
        os.chmod(os.path.join(map_, "INSTALLEER.sh"), 0o755)
        shutil.copy2(os.path.join(hier, "HERSTELLEN.txt"), os.path.join(map_, "HERSTELLEN.txt"))
        duur = time.time() - begin
        st = os.statvfs(map_)
        vrij = st.f_bavail * st.f_frsize
        with open(os.path.join(map_, "LAATSTE_BACKUP.txt"), "w") as f:
            f.write(f"Laatste backup: {dt.datetime.now():%d-%m-%Y %H:%M} van {os.uname().nodename}\n"
                    f"Duur: {duur / 60:.1f} minuten. Vrij op de stick: {mens(vrij)}.\n"
                    f"Herstellen: zie HERSTELLEN.txt\n")
        subprocess.run(["sync"])
        melding = f"GELUKT in {duur / 60:.1f} min, {mens(vrij)} vrij op de stick" + (f"; {server}" if server else "")
        log(melding)
        bewaar_status(bezig=False, einde=dt.datetime.now().isoformat(timespec="seconds"), resultaat="gelukt",
                      melding=melding, laatste_gelukt=dt.datetime.now().isoformat(timespec="seconds"),
                      stick_vrij=vrij, stick_grootte=totaal)
        return True
    except (Fout, OSError, subprocess.SubprocessError) as e:
        log(f"MISLUKT: {e}")
        bewaar_status(bezig=False, einde=dt.datetime.now().isoformat(timespec="seconds"), resultaat="mislukt",
                      melding=str(e)[:500])
        return False
    finally:
        if map_ and zelf:
            ontkoppel(map_)
        kort_logboek()


def gepland():
    c = lees_instellingen()
    s = lees_status()
    nu = dt.datetime.now()
    if c["nu"] and c["nu"] > float(s.get("nu_behandeld", 0)):
        bewaar_status(nu_behandeld=c["nu"])
        return backup(c, "gevraagd op de webpagina")
    if not c["aan"] or not c["dagen"]:
        return True
    moment = laatste_moment(c, nu)
    if not moment or s.get("gedaan_voor", "") >= moment.isoformat(timespec="seconds"):
        return True
    grens = uiterlijk_voor(c, moment)
    if c["wachten_op_terminals"] and nu < grens and terminals_open():
        if s.get("wacht_voor") != moment.isoformat(timespec="seconds"):
            log(f"backup van {moment:%d-%m %H:%M} wacht: er staat nog een terminal open (uiterlijk {grens:%H:%M})")
            bewaar_status(wacht_voor=moment.isoformat(timespec="seconds"))
        return True
    if not any(st["label"] == LABEL for st in sticks()) and nu < grens:
        if s.get("geen_stick_voor") != moment.isoformat(timespec="seconds"):
            log(f"backup van {moment:%d-%m %H:%M} wacht: GEEN STICK met label {LABEL} (opnieuw tot {grens:%H:%M})")
            bewaar_status(geen_stick_voor=moment.isoformat(timespec="seconds"), resultaat="mislukt",
                          einde=nu.isoformat(timespec="seconds"), melding=f"GEEN STICK met label {LABEL}")
        return True
    gelukt = backup(c, f"gepland {DAGNAMEN[moment.weekday()]} {moment:%H:%M}")
    if gelukt or nu >= grens or moment.date() < nu.date() - dt.timedelta(days=1):
        bewaar_status(gedaan_voor=moment.isoformat(timespec="seconds"))
    return gelukt


# ---------------------------------------------------------------- stick voorbereiden

def voorbereiden(schijf=None):
    lijst = sticks()
    schijven = {}
    for s in lijst:
        schijven.setdefault(s["schijf"], []).append(s)
    if not schijven:
        print("Geen USB-stick gevonden. Steek de stick in de Pi en probeer opnieuw.")
        return 1
    if schijf is None:
        print("Gevonden USB-sticks:")
        for nr, (d, delen) in enumerate(schijven.items(), 1):
            print(f"  {nr}. {d}  {delen[0]['model']}  "
                  + ", ".join(f"{p['pad']} {p['fstype'] or '-'} {mens(p['grootte'])} {p['label']}" for p in delen))
        keuze = input("Welke stick voorbereiden (nummer, leeg = stoppen)? ").strip()
        if not keuze.isdigit() or not 1 <= int(keuze) <= len(schijven):
            print("Gestopt, niets gewijzigd.")
            return 1
        schijf = list(schijven)[int(keuze) - 1]
    if schijf not in schijven:
        print(f"{schijf} is geen USB-stick (of het is de systeemschijf). Niets gewijzigd.")
        return 1
    if any(p["label"] == LABEL and p["fstype"] == "ext4" for p in schijven[schijf]):
        print(f"{schijf} is al voorbereid (label {LABEL}). Niets gewijzigd.")
        return 0
    print(f"\nALLES OP {schijf} WORDT GEWIST. Daarna kan Windows de stick niet meer lezen (ext4, voor Linux).")
    if input("Typ WISSEN om door te gaan: ").strip() != "WISSEN":
        print("Gestopt, niets gewijzigd.")
        return 1
    for p in schijven[schijf]:
        if p["aangekoppeld"]:
            subprocess.run(["umount", p["aangekoppeld"]])
    doe(["wipefs", "-a", schijf])
    doe(["sfdisk", "--quiet", schijf], input="label: gpt\ntype=linux\n")
    subprocess.run(["udevadm", "settle"])
    deel = schijf + ("p1" if schijf[-1].isdigit() else "1")
    doe(["mkfs.ext4", "-q", "-F", "-L", LABEL, "-m", "0", deel])
    subprocess.run(["udevadm", "settle"])
    print(f"Klaar: {deel} heeft nu label {LABEL}. De eerste backup kan starten (sudo basic2c-usbbackup --nu,"
          f" of de knop NU BACKUP MAKEN op de webpagina BACKUP).")
    log(f"stick {schijf} voorbereid ({deel}, label {LABEL})")
    return 0


# ---------------------------------------------------------------- instellen in de terminal

def instellen():
    c = lees_instellingen()
    print("USB-backup instellen. Enter = huidige waarde behouden.\n")

    def ja_nee(tekst, waarde):
        a = input(f"{tekst} (J/N) [{'J' if waarde else 'N'}]: ").strip().upper()
        return waarde if not a else a.startswith(("J", "Y"))

    c["aan"] = ja_nee("Automatische backup aan", c["aan"])
    print("Dagen: 1=ma 2=di 3=wo 4=do 5=vr 6=za 7=zo")
    while True:
        a = input(f"Op welke dagen [{''.join(str(d + 1) for d in c['dagen'])}]: ").strip()
        if not a:
            break
        dagen = sorted({int(x) - 1 for x in a if x in "1234567"})
        if dagen:
            c["dagen"] = dagen
            break
    for sleutel, tekst in (("uur", "Vanaf welk uur (UU:MM)"), ("uiterlijk", "Wachten op open terminals tot uiterlijk")):
        a = input(f"{tekst} [{c[sleutel]}]: ").strip()
        if a:
            c[sleutel] = _uur(a, c[sleutel])
    c["wachten_op_terminals"] = ja_nee("Wachten tot alle terminals gesloten zijn", c["wachten_op_terminals"])
    c["server2012"] = ja_nee("SERVER2012 mee (groot)", c["server2012"])
    c["pdf"] = ja_nee("PDF's mee", c["pdf"])
    c["wielen"] = ja_nee("Python-pakketten mee", c["wielen"])
    c["tailscale"] = ja_nee("Tailscale-identiteit mee", c["tailscale"])
    a = input(f"Aantal oude kopieën van de werkkopie [{c['historiek']}]: ").strip()
    if a.isdigit():
        c["historiek"] = min(60, int(a))
    if ja_nee("Nu meteen een backup (start binnen 5 minuten)", False):
        c["nu"] = time.time()
    c = geldig(c)
    tmp = INSTELLINGEN + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(c, f, ensure_ascii=False, indent=1)
    if os.geteuid() == 0:
        st = os.stat(os.path.dirname(INSTELLINGEN))
        os.chown(tmp, st.st_uid, st.st_gid)      # blijft van wang, zodat de webpagina hem kan wijzigen
    os.replace(tmp, INSTELLINGEN)
    v = volgend_moment(c)
    print(f"\nBewaard. Volgende backup: {DAGNAMEN[v.weekday()]} {v:%d-%m %H:%M}" if v else "\nBewaard. Automatische backup staat uit.")
    return 0


# ---------------------------------------------------------------- main

def main(argv=None):
    ap = argparse.ArgumentParser(description="BASIC2C volledige kopie op een USB-stick")
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--gepland", action="store_true", help="door de timer: backup als het tijd is")
    g.add_argument("--nu", action="store_true", help="meteen een backup")
    g.add_argument("--voorbereiden", nargs="?", const="", metavar="SCHIJF", help="stick klaarmaken (wist alles)")
    g.add_argument("--status", action="store_true")
    g.add_argument("--server-instellen", action="store_true", help="aanmelding voor SERVER2012 ingeven")
    g.add_argument("--server-nu", action="store_true", help="nu nieuwe documenten van SERVER2012 ophalen")
    g.add_argument("--instellen", action="store_true", help="dagen, uur en opties instellen")
    a = ap.parse_args(argv)
    if a.status:
        print(json.dumps({"instellingen": lees_instellingen(), "status": lees_status(), "sticks": sticks()},
                         indent=1, ensure_ascii=False))
        return 0
    if a.instellen:
        return instellen()
    if os.geteuid() != 0:
        print("Start dit met sudo, bv.:  sudo basic2c-usbbackup --nu")
        return 1
    if a.voorbereiden is not None:
        return voorbereiden(a.voorbereiden or None)
    import fcntl
    slot = open(SLOT, "w")
    try:
        fcntl.flock(slot, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        print("Er loopt al een backup.")
        return 0
    if a.server_instellen:
        return server_instellen()
    if a.server_nu:
        melding = haal_server()
        if not melding:
            print("Nog geen aanmelding: eerst  sudo basic2c-usbbackup --server-instellen")
        return 0 if melding and "NIET" not in melding else 1
    if a.nu:
        return 0 if backup(lees_instellingen(), "met de hand gestart") else 1
    return 0 if gepland() else 1


if __name__ == "__main__":
    sys.exit(main())
