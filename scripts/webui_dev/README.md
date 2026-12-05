# Neue Oberfläche testen (Entwicklung)

Werkzeuge, um die neue Oberfläche (traid/webui) unter Linux ohne Windows-Fenster durchzuklicken und Bildschirmfotos
zu machen. Hintergrund und Fallstricke: `wissen/ablaeufe/entwicklungsumgebung.md`.

1. Host starten (im Hintergrund), er schreibt die Adresse in eine Datei:
   `xvfb-run -a .venv/bin/python scripts/webui_dev/devhost.py /tmp/url.txt &`
2. Browser-Skript (Playwright ist vorinstalliert, Module global):
   `NODE_PATH=$(npm root -g) node scripts/webui_dev/bilder.js /tmp/shot /tmp/url.txt light`
   - `bilder.js` – alle Seiten fotografieren (Ausgabe `/tmp/shot-<seite>.png`), Zeitreise bis zum Ergebnis
   - `ablaeufe.js` – Konto anlegen, Autopilot, Stufe, Alarm, Bericht, Abmelden (dunkles Design)
   - `stufenwechsel.js` – Stufe wechseln mit Vorschau, Bestand danach, Ereignisse
   - `experte.js` – Expertenansicht: Schalter, Handel mit Suche (Standard „Bitcoin“, `SUCHE=…`), Positionen,
     Signale, Risiko, „Was der Autopilot kaufen darf“ (`SKALA=2` für scharfe Bilder zum Weitergeben)
3. Host beenden: `touch /tmp/url.txt.stop`

Die Skripte schreiben Konsolenfehler der Seite nach `<ausgabe>-errors.txt` – Ziel ist immer 0 (abgelehnte
Aufträge, HTTP 409, meldet der Browser selbst; `experte.js` filtert sie heraus). Knöpfe über `button:has-text(…)`
anklicken, nicht `text=…` – sonst trifft Playwright womöglich einen Hinweistext mit demselben Wort.
Künstliche Kurse wirken am Wochenende „alt“; deshalb setzt `devhost.py` `risk.max_data_age_seconds = 0`.
