---
tags: [architektur, ueberblick]
---
# Architektur – Überblick

Zurück: [[start]] · Engine: [[architektur/engine]] · Neue Oberfläche: [[architektur/oberflaeche-neu]]

## Prozesse und Threads (Desktop, Version 4.x)
```
Hauptprozess (TRAID.exe / python -m traid)
 ├─ Tk-Hauptschleife: TraidApp (traid/ui/app.py) – bei neuer Oberfläche unsichtbar (withdrawn)
 │    ├─ _poll alle 500 ms: Ereignisse aus controller.events, Snapshot lesen, Ansichten zeichnen
 │    └─ _web_loop: Befehle der neuen Oberfläche abarbeiten (Bridge.process → TraidApp.web_command)
 ├─ Controller (traid/controller.py): genau EIN Engine-Thread je Lauf („traid-engine“)
 │    ├─ TradingEngine.run_live() (traid/engine.py) – Schleife: Befehle, live_tick, Snapshot, warten (poll_seconds)
 │    ├─ Vergleichsdepots: weitere Engines in Threads „traid-compare-<stufe>“ (gleiche Kurse, SharedProvider)
 │    ├─ Zeitreise: eigener Thread (traid/timetravel.py), getrennt vom Depot
 │    └─ Anzeige-Kurse: Thread „anzeige-kurse“ alle 20 s (Yahoo, nur Anzeige)
 ├─ UiServer (traid/webui/server.py): http.server-Thread auf 127.0.0.1:<zufall>, Token je Start
 ├─ Handy-Seite (traid/webapp.py, optional, Heimnetz, eigener Token) · Infobereich-Symbol (pystray, nur Windows)
Fensterprozess: `TRAID.exe fenster --url …` → pywebview (WebView2) zeigt die Seite; meldet sich per /api/ping
```
- Die Oberfläche rechnet nie selbst; sie liest **unveränderliche Snapshots** (`EngineSnapshot`) und schickt Befehle.
- Engine-Befehle laufen über eine Queue (`_send` → `_process_commands` im Engine-Thread), Antworten optional.
- Python-GIL: rechenintensive Threads (Zeitreise) bremsen Tk – deshalb kooperatives Pausieren ([[architektur/zeitreise]]).

## Start-Ablauf
`traid/__main__.py` → `cli.main` → ohne Befehl `ui.app.main()`:
1. Logging, Übernahme altes Depot (`accounts.migrate_legacy`).
2. Neue Oberfläche (`webui.host.run`, außer `--klassisch`/Einstellung): Kontenauswahl im Fenster → `TraidApp(account,
   web=bridge)` unsichtbar. Klappt das Fenster nicht: klassische Kontenauswahl (`ui/login.py`).
3. Konto offen: `controller.watch()` lädt den Kontolauf **pausiert** (Kurse verfolgen ohne Handel); `auto_start` oder
   „Autopilot starten“ setzt `_want_trading` → `controller.resume()`.

## Datenordner (`config.base_home()`; Test/Server: Umgebungsvariable `TRAID_HOME`)
- Windows `%LOCALAPPDATA%\TRAID`, Linux `~/.local/share/traid`.
- Global: `accounts/<konto-id>/` (je Konto), `STOP` (globaler Not-Aus), `oberflaeche.json` (Start-Oberfläche, Farben),
  `cache/` (Kurs-Cache, WebView-Profil), `tabellen.json` (Spaltenbreiten), `papierkorb/` (gelöschte Konten).
- Je Konto (`config.app_home()`): `settings.json`, `traid.db` (SQLite, [[architektur/datenbank]]), `STOP`,
  `reports/`, `logs/`, `backups/` (14 Tage), `alarme.json`, `selftest.json`, `data/`, PIN-Datei.
- `active_account()` aus `config._ACTIVE_ACCOUNT` oder Umgebung `TRAID_ACCOUNT`.

## Betriebsarten außerhalb des Desktops
- `python -m traid tick` – Tagesbetrieb: einmal aufwachen, handeln, Status schreiben (GitHub Actions, Vorlage in
  `vorlagen/tagesbetrieb/`), nur Simulation. `traid/server.py` – Dauerbetrieb ohne Oberfläche (systemd `traid@<konto>`).
- CLI-Befehle: `backtest run autopilot konten konto-export konto-import konto-neu echtgeld-pruefen handy-adresse tick
  flatten import-csv runs init-config strategies selftest gui fenster fenstertest` (traid/cli.py).

## Ein Rechenkern für alles
Backtest, Live-Simulation, Demokonto, Echtgeld, Zeitreise, Vergleichsdepots, Tagesbetrieb und Server nutzen dieselbe
`TradingEngine` – Unterschiede nur über Broker (Simulator/echt), Kursquelle (live/Wiedergabe) und Uhr.
