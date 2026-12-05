---
tags: [ablaeufe, umgebung, playwright]
---
# Entwicklungsumgebung (Cloud-Container, Linux)

Zurück: [[start]] · Tests: [[ablaeufe/tests]]

## Einrichten (frischer Container)
- Python 3.13 (`.venv/` im Projekt, nicht im Git): `python3 -m venv .venv && .venv/bin/pip install -r
  requirements-dev.txt`. Windows-only-Pakete (pywebview, pystray) werden unter Linux übersprungen.
- `xvfb-run` für alles mit Tk (Tests, Bildschirmfotos). Chromium + Playwright sind vorinstalliert, Node-Module global:
  `NODE_PATH=$(npm root -g) node skript.js`. ImageMagick `import` für Fotos des Tk-Fensters
  (`xvfb-run -s "-screen 0 1280x820x24" …`, dann `import -window root bild.png`).
- Kein Windows: WebView2-Fenster, Infobereich, EXE nur im CI prüfbar.
- Netz: GitHub über `gh api`; Yahoo u. a. je nach Umgebung erreichbar – Tests laufen offline (synthetic,
  `sentiment.OFFLINE`).

## Neue Oberfläche durchklicken (scripts/webui_dev/, siehe dortiges README)
1. `xvfb-run -a .venv/bin/python scripts/webui_dev/devhost.py /tmp/url.txt &` – echter Programmablauf, zwei
   Simulations-Konten, künstliche Kurse, Adresse mit Token in `/tmp/url.txt`.
2. `NODE_PATH=$(npm root -g) node scripts/webui_dev/bilder.js /tmp/shot /tmp/url.txt light` (oder `ablaeufe.js`,
   `stufenwechsel.js`) – Bildschirmfotos + Konsolenfehler in `/tmp/shot-errors.txt` (Ziel 0).
3. `touch /tmp/url.txt.stop` beendet den Host.
Bilder dem Nutzer schicken (SendUserFile) und sagen, dass die Kurse künstlich sind. Unter Linux fehlt im Tk-Fenster
das €-Zeichen (Schrift) – kein Programmfehler.

## Arbeitsordner
Flüchtige Dateien in den Notizordner der Sitzung (Scratchpad), nicht ins Projekt. Was dauerhaft gebraucht wird
(Werkzeuge, Wissen), gehört ins Projekt (`scripts/`, `wissen/`).
