#!/usr/bin/env bash
# Echtes Geld mit Kraken auf dem Google-Cloud-Server von TRAID einrichten – in der Google Cloud Shell:
#
#   curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/gcloud_echtgeld.sh | bash
#
# Voraussetzung: Der Server wurde mit scripts/gcloud_create.sh angelegt. Startet auf dem Server das geführte
# scripts/echtgeld_einrichten.sh (Schlüssel unsichtbar eingeben, Prüfung ohne Kauf, ECHTGELD-Bestätigung).
set -euo pipefail

main() {
  NAME="${TRAID_NAME:-traid}"
  ZONE="${TRAID_ZONE:-us-central1-a}"
  RAW="https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts"
  if ! gcloud compute instances describe "$NAME" --zone "$ZONE" >/dev/null 2>&1; then
    echo "Server „$NAME“ nicht gefunden. Zuerst anlegen:"
    echo "  curl -fsSL $RAW/gcloud_create.sh | bash"
    exit 1
  fi
  echo "== Verbinde mit dem Server „$NAME“ – dort geht es Schritt für Schritt weiter"
  gcloud compute ssh "$NAME" --zone "$ZONE" -- -t \
    "curl -fsSL $RAW/echtgeld_einrichten.sh -o /tmp/traid-echtgeld.sh && sudo bash /tmp/traid-echtgeld.sh" </dev/tty
}

main "$@"
