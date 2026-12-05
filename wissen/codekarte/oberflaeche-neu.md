---
tags: [codekarte, generiert]
---
# Codekarte: Neue Oberfläche (traid/webui, Python-Seite)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `traid/webui/__init__.py` (10 Zeilen)
Neue Oberfläche (Version 4.0): HTML/CSS/JavaScript in einem eigenen Programmfenster.

## `traid/webui/bridge.py` (529 Zeilen)
Brücke zwischen der neuen Oberfläche (Webserver-Thread) und dem Programm.
- Konstanten: `SPEEDS` (Z. 22), `EUR_EXCHANGES` (Z. 430), `USD_EXCHANGES` (Z. 431)
- **class `_Reply`** – Z. 25
  - `__init__()` Z. 26
  - `set(code, payload)` Z. 30
- **class `Bridge`** – Z. 35
  - `__init__()` Z. 36
  - `attach(app)` Z. 56
  - `detach()` Z. 60
  - `add_event(ev)` Z. 65
  - `toast(title, text, tone)` Z. 75
  - `page_hidden()` Z. 80 – Seite verdeckt oder seit 10 s ohne Lebenszeichen (Fenster zu/minimiert).
  - `process(app, budget)` Z. 84 – Befehle der Oberfläche im Takt des Programms ausführen (höchstens ``budget`` Sekunden am Stück).
  - `_call(name, payload, timeout)` Z. 100
  - `_ctl()` Z. 109
  - `get(path, q)` Z. 113
  - `_settings(ctl)` Z. 265
  - `_alert_status(cfg)` Z. 277
  - `_reports()` Z. 286
  - `report_path(name)` Z. 297
  - `report_html(name)` Z. 308
  - `post(path, body)` Z. 318
  - `_open_account(account_id, pin)` Z. 349
  - `_new_account(body)` Z. 367
  - `_timetravel(action, body)` Z. 381
- `guess_currency(symbol, exchange_code)` – Z. 434: Handelswährung eines Suchtreffers schätzen (Endung bzw. Börse). None = unbekannt.
- `trade_problem(cfg, symbol, currency)` – Z. 448: Warum dieser Wert in diesem Konto nicht von Hand handelbar ist – oder None.
- `selection_config(cfg, q)` – Z. 461: Neue Einstellungen aus den Häkchen der Expertenansicht („was der Autopilot kaufen darf“). Rückgabe (cfg, Fehler). Werte als Liste oder kommagetrennt (GET-Abfrage).
- `data_name(snap, symbol)` – Z. 484
- `plain_name(snap, symbol)` – Z. 489: Kurzer Alltagsname („Nasdaq-100“, „Bitcoin“) – wie in der Bestandsliste.
- `markdown_page(text)` – Z. 496: Tagesbericht (Markdown) als schlichte HTML-Seite für die Vorschau.

## `traid/webui/data.py` (580 Zeilen)
Zahlen und Sätze für die neue Oberfläche – reine Funktionen (kein tkinter, kein Server), damit testbar.
- Konstanten: `UTC` (Z. 16), `KIND` (Z. 17), `MONTHS` (Z. 18), `TAG_LABEL` (Z. 369)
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
- `_tag_text(tag)` – Z. 373
- `_name(snap, symbol)` – Z. 378
- `_when(ts)` – Z. 385
- `positions_view(snap, cfg, quotes)` – Z. 391: Bestand mit „verwaltet von“: Autopilot, von Hand oder wird verkauft (Stufenwechsel).
- `open_orders(snap)` – Z. 413
- `transactions(snap, rows, limit)` – Z. 427: Alle Käufe und Verkäufe (neueste zuerst) aus ``Store.fill_rows``.
- `_target_text(target)` – Z. 445
- `signals_view(snap, cfg)` – Z. 455: Was der Autopilot gerade will (je Wert Ziel und Grund), welche Regel er nutzt, Schatten-Depots.
- `risk_view(snap, cfg)` – Z. 475: Kennzahlen und aktive Grenzen wie in der klassischen Risiko-Seite – mit Erklärung je Grenze.
- `asset_classes(cfg)` – Z. 516: Häkchen „was der Autopilot kaufen darf“ (Anlageklassen und Zusätze) für die Expertenansicht.
- `quote_view(info, snap, cfg)` – Z. 535: Kurs, Börse, Verlauf und Bestand eines Werts für die Seite „Handel“.
- `trade_preview(action, unit, value, price, fee_profile, symbol, ccy)` – Z. 562: „Du kaufst ca. 3,1 Stück zu je 1.058,80 € = 3.282,28 € + ca. 1,00 € Gebühr.“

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
