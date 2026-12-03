# TRAID rund um die Uhr betreiben

Krypto wird auch nachts und am Wochenende gehandelt. Schläft der PC, verpasst TRAID Kauf- und Verkaufssignale,
im schlimmsten Fall einen Ausstieg im Crash. Es gibt zwei Wege.

## Weg 1: PC bleibt an (einfach)

- TRAID verhindert den **Ruhezustand** automatisch, solange ein Lauf aktiv ist (*Einstellungen → Extras*, an
  ab Version 1.8). Der Bildschirm darf trotzdem ausgehen.
- Laptop: *Energieoptionen → Zuklappen des Deckels → Nichts unternehmen* und am Netzteil lassen. Ein zugeklappter
  Laptop im Energiesparmodus oder ein leerer Akku gehen vor.
- Fällt das Internet kurz aus, pausiert TRAID nach 5 Fehlern und **macht von selbst weiter**, sobald Kurse und
  Broker wieder antworten (ab 1.8). Eine Pause, die du selbst gedrückt hast, bleibt bestehen.
- Windows-Updates starten den PC manchmal neu. TRAID nach der Anmeldung automatisch starten: *Aufgabenplanung →
  Einfache Aufgabe → Beim Anmelden → Programm* `TRAID.exe` (oder die Oberfläche einfach offen lassen – nach
  einem Neustart setzt TRAID Testläufe fort).

## Weg 2: kleiner Linux-Server (zuverlässiger, ca. 4–6 € im Monat)

Ein virtueller Server in einem EU-Rechenzentrum (z. B. Hetzner, netcup, IONOS) mit Ubuntu 24.04 reicht.
TRAID läuft dort ohne Oberfläche als Dienst.

**Wichtig:** Nie zwei TRAIDs gleichzeitig mit demselben Kraken-Schlüssel (PC und Server). Kraken lehnt dann
Abfragen ab („Invalid nonce“), und beide würden handeln. Entweder PC oder Server.

1. Anmelden und Programm holen:

   ```bash
   sudo apt update && sudo apt install -y python3 python3-venv git
   sudo useradd -m -s /bin/bash traid && sudo -iu traid
   git clone https://github.com/zuehlsdorfsneax-png/Hihi.git traid && cd traid
   python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
   .venv/bin/python -m traid selftest
   ```

2. Einstellungen übernehmen: Auf dem PC liegt die Datei im Ordner deines Kontos,
   `%LOCALAPPDATA%\TRAID\konten\<Kennung>\settings.json` (Kennung, z. B. `konto-1`, steht in der Kontenauswahl).
   Diese Datei auf den Server nach `/home/traid/.local/share/traid/settings.json` kopieren (z. B. mit WinSCP).
   Sie enthält **keine** Schlüssel. Auf dem Server gibt es dann keine Konten-Ordner – die Befehle arbeiten direkt mit
   dieser Datei. Willst du dort mehrere Konten, lege die Ordner `konten/<Kennung>/` an und rufe jeden Befehl mit
   `--konto <Kennung>` auf (z. B. `python -m traid --konto konto-2 autopilot --mode paper`).

3. Schlüssel nur für den Dienst lesbar ablegen (`sudo nano /etc/traid.env`, danach `sudo chmod 600 /etc/traid.env`):

   ```
   KRAKEN_KEY=dein-api-key
   KRAKEN_SECRET=dein-private-key
   TRAID_PIN=deine-pin
   ```

4. Erst im Testbetrieb probieren (Strg+C beendet):

   ```bash
   .venv/bin/python -m traid autopilot --mode paper
   ```

5. Als Dienst mit echtem Geld (`sudo nano /etc/systemd/system/traid.service`):

   ```ini
   [Unit]
   Description=TRAID Autopilot
   After=network-online.target
   Wants=network-online.target

   [Service]
   User=traid
   WorkingDirectory=/home/traid/traid
   EnvironmentFile=/etc/traid.env
   ExecStart=/home/traid/traid/.venv/bin/python -m traid autopilot --mode live --confirm-live ECHTGELD
   Restart=on-failure
   RestartSec=60

   [Install]
   WantedBy=multi-user.target
   ```

   ```bash
   sudo systemctl daemon-reload && sudo systemctl enable --now traid
   ```

6. Im Blick behalten:
   - Protokoll live: `journalctl -u traid -f`
   - Handy-Benachrichtigungen: in den Einstellungen ntfy oder Telegram einrichten (vor dem Kopieren auf dem PC)
   - Berichte: `/home/traid/.local/share/traid/reports/`
   - **Not-Aus:** `touch /home/traid/.local/share/traid/STOP` (TRAID schließt seine Positionen und stoppt) oder
     `.venv/bin/python -m traid flatten`
   - Update: `git pull && .venv/bin/pip install -r requirements.txt && sudo systemctl restart traid`

7. Sicherheit: Der Server hat eine feste IP-Adresse. Bei Kraken den API-Schlüssel auf diese IP beschränken
   (*Einstellungen → API → Schlüssel bearbeiten → IP-Sperre*). Dann ist er auf jedem anderen Rechner wertlos.
   Server mit SSH-Schlüssel statt Passwort anmelden und Updates einschalten
   (`sudo apt install unattended-upgrades`).
