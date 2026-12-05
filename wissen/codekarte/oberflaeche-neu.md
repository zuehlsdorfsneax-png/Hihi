---
tags: [codekarte, generiert]
---
# Codekarte: Neue Oberfläche (traid/webui, Python-Seite)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `traid/webui/__init__.py` (10 Zeilen)
Neue Oberfläche (Version 4.0): HTML/CSS/JavaScript in einem eigenen Programmfenster.

## `traid/webui/bridge.py` (407 Zeilen)
Brücke zwischen der neuen Oberfläche (Webserver-Thread) und dem Programm.
- Konstanten: `SPEEDS` (Z. 21)
- **class `_Reply`** – Z. 24
  - `__init__()` Z. 25
  - `set(code, payload)` Z. 29
- **class `Bridge`** – Z. 34
  - `__init__()` Z. 35
  - `attach(app)` Z. 55
  - `detach()` Z. 59
  - `add_event(ev)` Z. 64
  - `toast(title, text, tone)` Z. 74
  - `page_hidden()` Z. 79 – Seite verdeckt oder seit 10 s ohne Lebenszeichen (Fenster zu/minimiert).
  - `process(app, budget)` Z. 83 – Befehle der Oberfläche im Takt des Programms ausführen (höchstens ``budget`` Sekunden am Stück).
  - `_call(name, payload, timeout)` Z. 99
  - `_ctl()` Z. 108
  - `get(path, q)` Z. 112
  - `_settings(ctl)` Z. 198
  - `_alert_status(cfg)` Z. 210
  - `_reports()` Z. 219
  - `report_path(name)` Z. 230
  - `report_html(name)` Z. 241
  - `post(path, body)` Z. 251
  - `_open_account(account_id, pin)` Z. 282
  - `_new_account(body)` Z. 300
  - `_timetravel(action, body)` Z. 314
- `data_name(snap, symbol)` – Z. 362
- `plain_name(snap, symbol)` – Z. 367: Kurzer Alltagsname („Nasdaq-100“, „Bitcoin“) – wie in der Bestandsliste.
- `markdown_page(text)` – Z. 374: Tagesbericht (Markdown) als schlichte HTML-Seite für die Vorschau.

## `traid/webui/data.py` (365 Zeilen)
Zahlen und Sätze für die neue Oberfläche – reine Funktionen (kein tkinter, kein Server), damit testbar.
- Konstanten: `UTC` (Z. 16), `KIND` (Z. 17), `MONTHS` (Z. 18)
- `num(value)` – Z. 21
- `sign(value)` – Z. 30
- `epoch(ts)` – Z. 35
- `series(points, limit)` – Z. 41: [(Zeit, Wert), …] → [ [Sekunden, Wert], …] für die Diagramme: ausgedünnt, streng aufsteigend, ohne Doppel.
- `level_name(cfg)` – Z. 53
- `levels(cfg)` – Z. 60: Die angebotenen Stufen mit ihren gemessenen Zahlen (Live-Simulation) – von ruhig nach riskant.
- `_short_money(value)` – Z. 74
- `overview(cfg, snap, account, baseline, running, quotes)` – Z. 81
- `holdings(snap, rows)` – Z. 135
- `allocation(snap, cfg)` – Z. 163: Bausteine (Ruhig/Clever/Mutig): Ziel-Anteil und was jetzt angelegt ist.
- `trades(snap, limit)` – Z. 187
- `chart(snap, bars, fills, symbol)` – Z. 203: Kerzen (Tageskurse), 200-Tage-Linie und Kauf-/Verkaufsmarken für einen Wert.
- `_parse(ts)` – Z. 238
- `analysis(curve, fills, starting_cash, fees, financing)` – Z. 246: Kennzahlen wie in Fachprogrammen (QuantStats, Freqtrade) – mit Erklärung in einem Satz.
- `timetravel(tt)` – Z. 303
- `account_list()` – Z. 345
- `today_iso()` – Z. 360
- `mode_of(cfg)` – Z. 364

## `traid/webui/host.py` (129 Zeilen)
Start mit der neuen Oberfläche: Kontenauswahl und Konto im eigenen Fenster, Programm im Hintergrund.
- `_prefs()` – Z. 19
- `_save_prefs(**changes)` – Z. 28
- `preference()` – Z. 36: „neu“ (Standard) oder „klassisch“ – gespeichert für alle Konten dieses PCs.
- `set_preference(value)` – Z. 42
- `colors()` – Z. 48: Farben der neuen Oberfläche: „system“ (wie Windows, Standard), „light“ oder „dark“ – für alle Konten.
- `set_colors(value)` – Z. 54
- `_wait_for_account(bridge, window)` – Z. 60
- `run(account_id, server, bridge)` – Z. 74: True = lief mit der neuen Oberfläche (und ist jetzt beendet); False = Fenster ging nicht auf.

## `traid/webui/server.py` (200 Zeilen)
Webserver der neuen Oberfläche – nur auf diesem PC erreichbar.
- Konstanten: `STATIC` (Z. 28), `MAX_BODY` (Z. 29), `CSP` (Z. 30), `TYPES` (Z. 33)
- **class `_Server`**(ThreadingHTTPServer) – Z. 39
  - `server_bind()` Z. 43
- `static_files(root)` – Z. 49: Feste Liste der auslieferbaren Dateien: URL-Pfad → Datei (keine Pfad-Tricks möglich).
- **class `UiServer`** – Z. 61: ``bridge.get(path, query) -> (status, data)`` und ``bridge.post(path, body) -> (status, data)`` werden aus dem Server-Thread aufgerufen. ``bridge.report_html(name)`` liefert Berichte als HTML (oder None).
  - `__init__(bridge, root, port)` Z. 65
  - `running()` Z. 74
  - `url(page)` Z. 77
  - `start()` Z. 80
  - `stop()` Z. 196

## `traid/webui/window.py` (161 Zeilen)
Fenster für die neue Oberfläche öffnen.
- Konstanten: `READY_TIMEOUT` (Z. 23)
- **class `WindowHandle`** – Z. 26
  - `__init__(kind, proc)` Z. 27
  - `alive()` Z. 30
  - `focus()` Z. 33 – Fenster nach vorn holen geht von außen nicht zuverlässig – der Fensterprozess fragt selbst nach.
  - `close()` Z. 37
- `_self_command()` – Z. 49: Wie dieses Programm erneut aufgerufen wird (EXE oder python -m traid).
- `_wait_ready(proc, bridge, since)` – Z. 56: Wartet, bis sich die Seite meldet. False, wenn der Prozess vorher endet oder die Zeit abläuft.
- `_popen(cmd)` – Z. 68
- `webview_available()` – Z. 76
- `find_app_browser()` – Z. 84: Edge (bei Windows dabei) oder Chrome – für den App-Modus.
- `open_window(url, bridge, prefer)` – Z. 104: Öffnet das Fenster und wartet, bis die Seite da ist. None = ging nicht (klassische Ansicht nehmen).
- `run_child(url)` – Z. 136: Im Fensterprozess: pywebview mit Edge WebView2 (Windows). Rückgabe 0 = Fenster geschlossen.
