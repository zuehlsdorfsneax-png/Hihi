#!/bin/bash
# Startskript für den Google-Cloud-Server (läuft bei jedem Start als root, ändert nur, was noch fehlt).
# Wird von scripts/gcloud_create.sh mitgegeben. Protokoll: /var/log/traid-setup.log
exec >>/var/log/traid-setup.log 2>&1
set -eo pipefail
echo "== $(date) Start"
PY=/home/traid/traid/.venv/bin/python
cd /tmp
if [ ! -x "$PY" ] || ! sudo -u traid "$PY" -c 'import traid' 2>/dev/null; then
  curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/server_setup.sh -o /root/setup.sh
  bash /root/setup.sh
fi
if ! ls /home/traid/.local/share/traid/konten/*/konto.json >/dev/null 2>&1; then
  sudo -u traid "$PY" -m traid konto-neu "Mein Depot" --stufe clever --geld 10000 --ntfy \
    | tee /root/traid-konto.txt
  grep -o 'traid-[0-9a-f]*' /root/traid-konto.txt | tail -1 > /var/lib/traid-ntfy-thema || true
fi
for f in /home/traid/.local/share/traid/konten/*/konto.json; do
  id=$(basename "$(dirname "$f")")
  # Echtgeld-Konten nur, wenn sie bewusst freigegeben wurden (echtgeld_einrichten.sh mit ECHTGELD-Bestätigung)
  if grep -q '"mode": "live"' "$(dirname "$f")/settings.json" 2>/dev/null \
     && [ ! -f "/etc/systemd/system/traid@$id.service.d/echtgeld.conf" ]; then
    continue
  fi
  systemctl enable --now "traid@$id"
done
# Tailscale (für die Handy-Seite) nur auf Wunsch: gcloud_create.sh mit TRAID_TAILSCALE=1
TS=$(curl -fsS -H "Metadata-Flavor: Google" \
  http://metadata.google.internal/computeMetadata/v1/instance/attributes/traid-tailscale 2>/dev/null || true)
if [ "$TS" = "1" ]; then
  command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
fi
touch /var/lib/traid-setup-done
echo "== $(date) fertig"
