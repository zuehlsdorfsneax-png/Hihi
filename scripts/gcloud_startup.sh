#!/bin/bash
# Startskript für den Google-Cloud-Server (läuft bei jedem Start als root, ändert nur, was noch fehlt).
# Wird von scripts/gcloud_create.sh mitgegeben. Protokoll: /var/log/traid-setup.log
exec >>/var/log/traid-setup.log 2>&1
set -e
echo "== $(date) Start"
PY=/home/traid/traid/.venv/bin/python
if [ ! -x "$PY" ]; then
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
  systemctl enable --now "traid@$id"
done
command -v tailscale >/dev/null || curl -fsSL https://tailscale.com/install.sh | sh
touch /var/lib/traid-setup-done
echo "== $(date) fertig"
