#!/usr/bin/env bash
# TRAID auf einem Linux-Server einrichten – damit es rund um die Uhr läuft, auch wenn der PC aus ist.
# Getestet für Debian 12 (Google Cloud e2-micro) und Ubuntu 24.04 (Oracle Always Free). Anleitung: docs/SERVER.md
#
#   curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/server_setup.sh -o setup.sh
#   sudo bash setup.sh            # Programm (neueste Version) und Dienst-Vorlage einrichten
#   sudo bash setup.sh update     # später: auf die neueste Version bringen und laufende Konten neu starten
#
# Danach (Beispiele – Kennung konto-1 o. ä.):
#   sudo -u traid /home/traid/traid/.venv/bin/python -m traid konto-neu "Mein Depot" --stufe clever --geld 10000
#   sudo -u traid /home/traid/traid/.venv/bin/python -m traid konto-import /tmp/konto-1.zip
#   sudo systemctl enable --now traid@konto-1
#   sudo -u traid /home/traid/traid/.venv/bin/python -m traid --konto konto-1 handy-adresse
set -euo pipefail

REPO="zuehlsdorfsneax-png/Hihi"
APP=/home/traid/traid
PY="$APP/.venv/bin/python"

if [ "$(id -u)" -ne 0 ]; then
  echo "Bitte mit sudo starten: sudo bash setup.sh"
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
echo "== Pakete"
apt-get update -q
apt-get install -y -q python3 python3-venv git curl ca-certificates

if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
  echo "TRAID braucht Python 3.11 oder neuer (hier: $(python3 --version))."
  echo "Bitte ein neueres System wählen: Debian 12 oder Ubuntu 24.04."
  exit 1
fi

id traid >/dev/null 2>&1 || useradd -m -s /bin/bash traid

echo "== Programm"
TAG=$(curl -fsSL "https://api.github.com/repos/$REPO/releases/latest" \
      | python3 -c 'import json, sys; print(json.load(sys.stdin)["tag_name"])')
echo "Neueste Version: $TAG"
if [ -d "$APP/.git" ]; then
  sudo -u traid git -C "$APP" fetch -q --depth 1 origin "refs/tags/$TAG:refs/tags/$TAG"
  sudo -u traid git -C "$APP" checkout -q "$TAG"
else
  sudo -u traid git clone -q --depth 1 --branch "$TAG" "https://github.com/$REPO.git" "$APP"
fi
[ -x "$PY" ] || sudo -u traid python3 -m venv "$APP/.venv"
sudo -u traid "$APP/.venv/bin/pip" install -q --upgrade pip
sudo -u traid "$APP/.venv/bin/pip" install -q -r "$APP/requirements.txt"
# TRAID aus jedem Ordner startbar machen (sonst findet Python das Programm nur im Programmordner)
SITE=$(sudo -u traid "$PY" -c 'import sysconfig; print(sysconfig.get_paths()["purelib"])')
echo "$APP" > "$SITE/traid-app.pth"
if sudo -u traid "$PY" -m traid selftest >/dev/null 2>&1; then
  echo "Selbsttest: in Ordnung"
else
  echo "Selbsttest meldet Probleme:"
  sudo -u traid "$PY" -m traid selftest || true
fi

# Kleine Server (1 GB Speicher, z. B. e2-micro): Auslagerungsdatei, damit Python beim Laden nie ausgeht
MEM_MB=$(awk '/MemTotal/ {print int($2 / 1024)}' /proc/meminfo)
if [ "$MEM_MB" -lt 1500 ] && [ -z "$(swapon --show --noheadings)" ]; then
  echo "== Auslagerungsdatei (1 GB) für kleinen Speicher"
  fallocate -l 1G /swapfile && chmod 600 /swapfile && mkswap /swapfile >/dev/null && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

# Schlüssel (nur für echtes Geld, E-Mail- oder Telegram-Benachrichtigung) – nur für root lesbar, nie im Programmordner
[ -f /etc/traid.env ] || install -m 600 /dev/null /etc/traid.env

echo "== Dienst-Vorlage traid@<konto>"
cat > /etc/systemd/system/traid@.service <<'UNIT'
[Unit]
Description=TRAID Autopilot (Konto %i)
After=network-online.target
Wants=network-online.target

[Service]
User=traid
WorkingDirectory=/home/traid/traid
EnvironmentFile=-/etc/traid.env
# Simulation. Echtes Geld nur bewusst: sudo systemctl edit traid@<konto> und dort
#   ExecStart=
#   ExecStart=/home/traid/traid/.venv/bin/python -m traid --konto %i autopilot --web --mode live --confirm-live ECHTGELD
ExecStart=/home/traid/traid/.venv/bin/python -m traid --konto %i autopilot --web
Restart=always
RestartSec=60
# Nicht neu starten bei Einstellungsfehler (2), fehlender ECHTGELD-Bestätigung (3) oder nach NOTAUS (4) –
# das behebt sich nicht von selbst; „sudo traid-weiter <konto>“ gibt ein Konto nach NOTAUS wieder frei
RestartPreventExitStatus=2 3 4
KillSignal=SIGTERM
TimeoutStopSec=60

[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload

# Konto nach Pause (Handy) oder NOTAUS am Server wieder freigeben: sudo traid-weiter konto-2
cat > /usr/local/bin/traid-weiter <<'HELPER'
#!/bin/bash
set -e
K="${1:?Konto angeben, z. B.: sudo traid-weiter konto-2}"
D="/home/traid/.local/share/traid/konten/$K"
[ -d "$D" ] || { echo "Konto $K nicht gefunden. Vorhanden: $(ls /home/traid/.local/share/traid/konten)"; exit 1; }
rm -f "$D/angehalten" "$D/STOP"
systemctl restart "traid@$K"
echo "$K arbeitet wieder (Protokoll: journalctl -u traid@$K -f)."
[ -f /home/traid/.local/share/traid/STOP ] && echo "Achtung: Der Not-Aus für ALLE Konten ist noch aktiv: /home/traid/.local/share/traid/STOP" || true
HELPER
chmod 755 /usr/local/bin/traid-weiter

if [ "${1:-}" = "update" ]; then
  echo "== Laufende Konten neu starten"
  for unit in $(systemctl list-units --type=service --state=running --no-legend 'traid@*' | awk '{print $1}'); do
    systemctl restart "$unit" && echo "neu gestartet: $unit"
  done
fi

cat <<TEXT

Fertig – TRAID $TAG ist eingerichtet.

Nächste Schritte:
  1. Konto anlegen ODER vom PC übernehmen (am PC: Konto … → Für den Server exportieren, Datei hochladen):
       sudo -u traid $PY -m traid konto-neu "Mein Depot" --stufe clever --geld 10000
       sudo -u traid $PY -m traid konto-import /pfad/zur/konto-1.zip
       sudo -u traid $PY -m traid konten
  2. Dienst starten (läuft nach jedem Neustart von selbst weiter):
       sudo systemctl enable --now traid@konto-1
       journalctl -u traid@konto-1 -f        # zuschauen, Strg+C beendet nur das Zuschauen
  3. Adresse der Handy-Seite:
       sudo -u traid $PY -m traid --konto konto-1 handy-adresse
     Ohne VPN: Handy-Nachrichten und -Befehle über die App „ntfy“ (status, pause, weiter, stumm, laut, NOTAUS).
     Mit Handy-Seite: Tailscale auf Server und Handy (kostenlos), dann die Tailscale-Adresse öffnen.
  4. Echtes Geld mit Kraken (geführt, mit Prüfung und ECHTGELD-Bestätigung):
       sudo bash $APP/scripts/echtgeld_einrichten.sh
TEXT
