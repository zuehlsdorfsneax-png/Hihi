#!/usr/bin/env bash
# TRAID-Server bei Google Cloud mit EINEM Befehl anlegen – in der Google Cloud Shell (Terminal im Browser):
#
#   curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/gcloud_create.sh | bash
#
# Legt einen e2-micro-Server an (kostenlos im Free Tier: us-central1, Debian 12, 30 GB Standard-Festplatte),
# installiert TRAID, legt das Konto „Mein Depot“ (Clever, 10.000 € virtuell) an, startet den Dauerbetrieb und
# richtet Handy-Nachrichten und -Befehle über ntfy ein (ohne VPN). Am Ende auf Wunsch: echtes Geld mit Kraken.
# Handy-Seite über Tailscale (VPN) nur auf Wunsch: TRAID_TAILSCALE=1 vor „bash“ setzen. Anleitung: docs/SERVER.md
set -euo pipefail

# Alles in einer Funktion: bash liest bei „curl … | bash“ erst das ganze Skript, bevor etwas läuft
main() {
  NAME="${TRAID_NAME:-traid}"
  ZONE="${TRAID_ZONE:-us-central1-a}"
  RAW="https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts"

  PROJECT="$(gcloud config get-value project 2>/dev/null || true)"
  if [ -z "$PROJECT" ]; then
    echo "Bitte oben in der Google-Cloud-Seite ein Projekt auswählen (oder anlegen) und den Befehl erneut einfügen."
    exit 1
  fi
  echo "== Projekt: $PROJECT – Server „$NAME“ in $ZONE"

  echo "== Compute Engine einschalten (dauert beim ersten Mal 1–2 Minuten)"
  if ! gcloud services enable compute.googleapis.com; then
    echo "Das ging nicht – meist fehlt die Abrechnung (Kreditkarte zur Bestätigung):"
    echo "  Menü → Abrechnung → Rechnungskonto mit dem Projekt verknüpfen, dann den Befehl erneut einfügen."
    exit 1
  fi

  STARTUP="$(mktemp)"
  curl -fsSL "$RAW/gcloud_startup.sh" -o "$STARTUP"
  if gcloud compute instances describe "$NAME" --zone "$ZONE" >/dev/null 2>&1; then
    echo "== Server „$NAME“ gibt es schon – wird weiterverwendet"
  else
    echo "== Server anlegen (e2-micro, Debian 12, 30 GB Standard-Festplatte = Free Tier)"
    gcloud compute instances create "$NAME" --zone="$ZONE" --machine-type=e2-micro \
      --image-family=debian-12 --image-project=debian-cloud \
      --boot-disk-size=30GB --boot-disk-type=pd-standard \
      --metadata="traid-tailscale=${TRAID_TAILSCALE:-0}" \
      --metadata-from-file=startup-script="$STARTUP"
  fi

  echo "== TRAID wird auf dem Server eingerichtet (5–15 Minuten) …"
  for i in $(seq 1 60); do
    if gcloud compute ssh "$NAME" </dev/null --zone "$ZONE" --quiet --command "test -f /var/lib/traid-setup-done" 2>/dev/null; then
      break
    fi
    sleep 30
    echo "   … noch in Arbeit ($((i / 2)) Minuten)"
  done
  if ! gcloud compute ssh "$NAME" </dev/null --zone "$ZONE" --quiet --command "test -f /var/lib/traid-setup-done" 2>/dev/null; then
    echo "Die Einrichtung dauert ungewöhnlich lange. Protokoll ansehen:"
    echo "  gcloud compute ssh $NAME --zone $ZONE --command 'sudo tail -50 /var/log/traid-setup.log'"
    exit 1
  fi

  THEMA="$(gcloud compute ssh "$NAME" </dev/null --zone "$ZONE" --quiet --command "sudo cat /var/lib/traid-ntfy-thema 2>/dev/null" || true)"
  echo
  echo "== TRAID läuft jetzt rund um die Uhr auf dem Server (Konto „Mein Depot“, Clever, 10.000 € virtuell)."
  if [ -n "$THEMA" ]; then
    echo "   Handy (ohne VPN): App „ntfy“ installieren (kostenlos) → + → Thema abonnieren: $THEMA"
    echo "   Ins selbe Thema schreiben: status · pause · weiter · stumm · laut"
  fi
  if [ "${TRAID_TAILSCALE:-0}" = "1" ]; then
    echo
    echo "== Handy-Seite über Tailscale: gleich erscheint ein Link – im Browser öffnen und anmelden,"
    echo "   dann auf dem Handy die App „Tailscale“ mit demselben Konto anmelden."
    gcloud compute ssh "$NAME" </dev/null --zone "$ZONE" --quiet --command "sudo tailscale up --timeout=10m" || true
    gcloud compute ssh "$NAME" </dev/null --zone "$ZONE" --quiet --command \
      "for k in /home/traid/.local/share/traid/konten/*/; do sudo -u traid /home/traid/traid/.venv/bin/python -m traid --konto \$(basename \$k) handy-adresse; done" || true
  fi
  echo
  if [ -r /dev/tty ]; then
    read -r -p "Jetzt auch ECHTES Geld mit Kraken einrichten (geführt, mit Prüfung)? j/N: " ECHT </dev/tty || ECHT=""
  else
    ECHT=""
  fi
  case "$ECHT" in
    j|J|ja|Ja)
      gcloud compute ssh "$NAME" --zone "$ZONE" -- -t \
        "curl -fsSL $RAW/echtgeld_einrichten.sh -o /tmp/traid-echtgeld.sh && sudo bash /tmp/traid-echtgeld.sh" </dev/tty || true ;;
    *)
      echo "Echtes Geld später einrichten (Cloud Shell): curl -fsSL $RAW/gcloud_echtgeld.sh | bash" ;;
  esac
  echo
  echo "Fertig. Später nachsehen: gcloud compute ssh $NAME --zone $ZONE  (dann: journalctl -u traid@konto-1 -f)"
}

main "$@"
