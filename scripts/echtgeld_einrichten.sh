#!/usr/bin/env bash
# Echtes Geld mit Kraken auf dem TRAID-Server einrichten – geführt, Schritt für Schritt.
#
#   Auf dem Server:          sudo bash /home/traid/traid/scripts/echtgeld_einrichten.sh
#   Aus der Google Cloud Shell: curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/gcloud_echtgeld.sh | bash
#
# Was passiert:
#   1. Kraken-Schlüssel abfragen (unsichtbar) – gespeichert NUR in /etc/traid.env (nur für root lesbar)
#   2. Budget-Deckel, Höchstbetrag je Auftrag, Short ja/nein
#   3. Prüfung OHNE Kauf: Verbindung, Kontostand, Auszahlrecht (darf NICHT sein), Testauftrag nur zur Prüfung
#   4. Erst nach Eintippen von ECHTGELD: Dauerbetrieb starten (startet nach jedem Server-Neustart von selbst)
# Anleitung: docs/SERVER.md, Abschnitt „Echtes Geld mit Kraken“.
set -euo pipefail

main() {
  APP=/home/traid/traid
  PY="$APP/.venv/bin/python"
  ENVF=/etc/traid.env
  DATA=/home/traid/.local/share/traid
  RAW="https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts"

  if [ "$(id -u)" -ne 0 ]; then echo "Bitte mit sudo starten: sudo bash $0"; exit 1; fi
  if [ ! -x "$PY" ]; then echo "TRAID ist auf diesem Server noch nicht eingerichtet (scripts/server_setup.sh)."; exit 1; fi
  if [ ! -r /dev/tty ]; then echo "Bitte in einem Terminal starten (Eingaben nötig)."; exit 1; fi

  cd "$APP"
  traid() { runuser -u traid -- "$PY" -m traid "$@"; }   # Umgebung (Schlüssel) wird mitgegeben, nicht als Argument
  ask() { local prompt="$1" var="$2"; read -r -p "$prompt" "$var" </dev/tty; }

  if ! traid echtgeld-pruefen --help >/dev/null 2>&1; then
    echo "== TRAID wird zuerst auf die neueste Version gebracht"
    curl -fsSL "$RAW/server_setup.sh" -o /root/setup.sh
    bash /root/setup.sh update
  fi

  IP=$(curl -fsS -m 5 -H "Metadata-Flavor: Google" \
    http://metadata.google.internal/computeMetadata/v1/instance/network-interfaces/0/access-configs/0/external-ip \
    2>/dev/null || true)

  cat <<TEXT

=====================================================================
 Echtes Geld mit Kraken – TRAID handelt Bitcoin und Ether rund um die Uhr
=====================================================================
Wichtig vorab:
 • Es geht um ECHTES Geld. Verluste sind möglich, Gewinn ist nicht garantiert.
 • TRAID nutzt höchstens deinen Budget-Deckel – den Rest deines Kraken-Kontos fasst es nicht an.
 • Vom Handy (ntfy) kannst du TRAID anhalten oder NOTAUS auslösen – starten geht nur hier am Server.

Kraken-Schlüssel anlegen (am Handy oder PC, kraken.com → Einstellungen → API → Schlüssel erstellen):
 Rechte ANHAKEN:  Guthaben abfragen (Query Funds) · Offene Aufträge & Trades abfragen ·
                  Geschlossene Aufträge & Trades abfragen · Aufträge erstellen & ändern ·
                  Aufträge stornieren/schließen
 NIEMALS anhaken: Geld abheben (Withdraw Funds)
TEXT
  if [ -n "$IP" ]; then
    echo " Empfohlen: IP-Sperre auf diesen Server: $IP"
  fi
  echo

  read -r -s -p "Kraken API-Schlüssel (Key, Eingabe unsichtbar): " KRAKEN_KEY </dev/tty; echo
  read -r -s -p "Kraken Private Key (Secret, Eingabe unsichtbar): " KRAKEN_SECRET </dev/tty; echo
  if [ -z "$KRAKEN_KEY" ] || [ -z "$KRAKEN_SECRET" ]; then echo "Abgebrochen – Schlüssel fehlt."; exit 1; fi
  export KRAKEN_KEY KRAKEN_SECRET

  ask "Budget-Deckel in Euro – so viel darf TRAID höchstens nutzen [100]: " BUDGET
  BUDGET="${BUDGET:-100}"; BUDGET="${BUDGET/,/.}"
  DEF_MAX=$(python3 -c "print(round(float('$BUDGET')/2, 2))" 2>/dev/null || echo 50)
  ask "Höchstbetrag je Auftrag in Euro [$DEF_MAX]: " MAXO
  MAXO="${MAXO:-$DEF_MAX}"; MAXO="${MAXO/,/.}"
  ask "Auch auf fallende Kurse setzen (Short über Kraken-Margin, kostet Zinsen)? j/N: " SHORT
  SHORTFLAG=""
  case "$SHORT" in j|J|ja|Ja) SHORTFLAG="--short" ;; esac
  ask "Name des Kontos [Kraken echt]: " NAME
  NAME="${NAME:-Kraken echt}"

  echo
  echo "== Konto anlegen (noch ohne Start)"
  OUT=$(traid konto-neu "$NAME" --echtgeld kraken --budget "$BUDGET" --max-auftrag "$MAXO" $SHORTFLAG --ntfy) || {
    echo "$OUT"; exit 1; }
  echo "$OUT"
  ID=$(printf '%s\n' "$OUT" | grep -o '(konto-[0-9]*)' | head -n 1 | tr -d '()')
  THEMA=$(printf '%s\n' "$OUT" | grep -o 'traid-[0-9a-f]*' | tail -n 1)
  if [ -z "$ID" ]; then echo "Konto-Kennung nicht gefunden – Abbruch."; exit 1; fi

  echo
  echo "== Prüfung bei Kraken (es wird NICHTS gekauft)"
  set +e
  traid --konto "$ID" echtgeld-pruefen
  RC=$?
  set -e
  if [ "$RC" -ne 0 ]; then
    rm -rf "${DATA:?}/konten/$ID"
    if [ "$RC" -eq 5 ]; then
      echo "Abgebrochen: Der Schlüssel darf Geld abheben. Bitte bei Kraken einen Schlüssel OHNE „Withdraw Funds“ anlegen und dieses Skript erneut starten."
    else
      echo "Abgebrochen – nichts gespeichert, nichts gestartet. Schlüssel und Rechte prüfen und erneut versuchen."
    fi
    exit 1
  fi

  ask "Probehandel? Kauft die kleinste erlaubte Menge und verkauft sie gleich wieder (kostet wenige Cent) j/N: " PROBE
  case "$PROBE" in
    j|J|ja|Ja) traid --konto "$ID" echtgeld-pruefen --probehandel || { rm -rf "${DATA:?}/konten/$ID"; echo "Abgebrochen."; exit 1; } ;;
  esac

  echo
  echo "Letzter Schritt: TRAID handelt ab jetzt mit ECHTEM Geld (Budget-Deckel $BUDGET €)."
  ask "Zum Bestätigen ECHTGELD eintippen: " WORD
  if [ "$WORD" != "ECHTGELD" ]; then
    rm -rf "${DATA:?}/konten/$ID"
    echo "Nicht bestätigt – nichts gestartet, Konto wieder entfernt."
    exit 1
  fi

  # Schlüssel speichern: nur root lesbar, nie im Programm- oder Datenordner (vorhandene Kraken-Zeilen ersetzen)
  umask 077
  touch "$ENVF"
  grep -v -E '^KRAKEN_(KEY|SECRET)=' "$ENVF" > "$ENVF.neu" || true
  printf 'KRAKEN_KEY=%s\nKRAKEN_SECRET=%s\n' "$KRAKEN_KEY" "$KRAKEN_SECRET" >> "$ENVF.neu"
  mv "$ENVF.neu" "$ENVF"
  chmod 600 "$ENVF"
  chown root:root "$ENVF"

  mkdir -p "/etc/systemd/system/traid@$ID.service.d"
  cat > "/etc/systemd/system/traid@$ID.service.d/echtgeld.conf" <<UNIT
# Echtes Geld – bestätigt am $(date '+%d.%m.%Y %H:%M') mit ECHTGELD (scripts/echtgeld_einrichten.sh)
[Service]
ExecStart=
ExecStart=$PY -m traid --konto %i autopilot --mode live --confirm-live ECHTGELD
UNIT
  systemctl daemon-reload
  systemctl enable --now "traid@$ID"
  echo "== Gestartet – erste Meldungen:"
  sleep 25
  journalctl -u "traid@$ID" -n 12 --no-pager || true

  cat <<TEXT

=====================================================================
 Fertig: TRAID handelt jetzt mit echtem Geld (Konto $ID, Budget-Deckel $BUDGET €).
=====================================================================
Handy (ohne VPN): App „ntfy“ → + → Thema abonnieren:  $THEMA
  Dort meldet TRAID Käufe, Verkäufe, Warnungen und den Tagesbericht.
  Ins selbe Thema schreiben:  status · pause · stumm · laut · NOTAUS (Großbuchstaben)

Hier am Server (bzw. Cloud Shell: gcloud compute ssh traid --zone us-central1-a -- …):
  Zuschauen:            journalctl -u traid@$ID -f
  Wieder freigeben:     sudo traid-weiter $ID      (nach „pause“ oder NOTAUS vom Handy)
  Ganz beenden:         sudo systemctl disable --now traid@$ID
  Simulation stoppen:   sudo systemctl disable --now traid@konto-1   (falls du nur noch echt handeln willst)
TEXT
}

main "$@"
