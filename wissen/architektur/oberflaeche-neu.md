---
tags: [architektur, oberflaeche, webui]
---
# Neue Oberfläche (traid/webui/, seit 4.0)

Zurück: [[start]] · Stil: [[regeln/stil]] · Testen: [[ablaeufe/entwicklungsumgebung]] · Codekarte: [[codekarte/oberflaeche-neu]]

## Aufbau
- `host.py` – Start: Kontenauswahl im Fenster, dann `TraidApp(account, web=bridge)` unsichtbar; Einstellungen
  `oberflaeche.json`: Start (`neu|klassisch`), Farben (`system|light|dark`). `run()` liefert False → klassisch.
- `window.py` – Fenster: eigener Prozess `TRAID.exe fenster --url …` mit pywebview (`gui="edgechromium"`, 1440×920,
  min. 980×640, Profil `cache/webview`); Rückfall Edge/Chrome `--app` mit eigenem Profil; sonst klassisch.
  Bereit = Seite meldet sich über `/api/ping` (Zeitlimit 40 s). Umgebungsvariable `TRAID_FENSTER` erzwingt Art.
- `server.py` – `UiServer`: http.server auf **127.0.0.1**, Zufallsport, Token `secrets.token_urlsafe(24)` im
  URL-Fragment (`#t=…`), Seite sendet `X-Traid-Token`. Host-Kopf-Prüfung (421), feste Liste statischer Dateien,
  strenge CSP, `X-Frame-Options SAMEORIGIN`, POST nur JSON ≤ 64 KB (413/400). `/report?t=` für Berichtsvorschau.
- `bridge.py` – `Bridge`: Server-Thread ↔ Programm. GET-Routen lesen direkt (Snapshots, Store); POST-Befehle, die
  etwas ändern, gehen über eine Queue in den **Tk-Thread** (`_call` → `process` → `TraidApp.web_command`).
- `data.py` – reine Funktionen (testbar) für Seiten-Daten: `overview holdings allocation trades chart analysis
  timetravel account_list levels level_name series num sign epoch`, seit 4.2 `positions_view open_orders
  transactions signals_view risk_view asset_classes quote_view trade_preview`.
- `static/` – `index.html`, `app.css`, `app.js`, `icon.svg`, `vendor/` (TradingView Lightweight Charts 4.2.3,
  Apache 2.0 – Hinweis in „Über TRAID“ und NOTICE).

## Routen (Bridge)
GET: `session accounts levels tt state events chart(?symbol) analysis settings reports level/plan(?key)` und seit 4.2
`expert` (Positionen, Aufträge, Käufe/Verkäufe, Signale, Risiko), `search(?q)` (Yahoo, Treffer mit Währung und
`problem`), `quote(?symbol)` (Kurs, Verlauf, Bestand; Währung bei unbekannten Werten über `check_symbol` geprüft),
`trade/preview(?symbol,action,unit,value,price)`, `assets` (Häkchen), `assets/plan(?assets,allow_short,…)`.
POST: `ping accounts/open accounts/new quit classic preference tt/start|pause|stop|speed autopilot notaus
settings level alerts classic logout quit report reports/open folder` und seit 4.2 `expert {on}`,
`trade {symbol, action buy|sell|short|cover, unit amount|qty, value, limit}`, `assets {assets, allow_short, …}`.
Prüfhelfer in bridge.py: `guess_currency`, `trade_problem` (Währung ≠ Konto, Kraken nur Krypto, IBKR/Alpaca keine
Krypto), `selection_config` (Häkchen → neue Einstellungen).
`TraidApp.web_command(name, payload)` setzt die Befehle um (traid/ui/app.py). Echtgeld/Demokonto-Start und
Stufenwechsel bei Broker-Konten → klassisches Fenster, Antwort 202.

## app.js (ohne Framework)
- `api(path, body)` (GET ohne body, POST mit JSON; Fehler als Exception mit `.status`), `h(tag, attrs, ...kinder)`
  baut DOM (nie `innerHTML`), `PAGES.<name> = (page) => …` je Seite, `showPage`, `toast`, `dialog`, `run(fn, titel)`,
  `makeChart`, `levelDialog(preselect, after)` (Stufenwechsel mit Vorschau, 4.1), `alertsCard`, `seg`.
- Seiten: login, overview, charts, timetravel, analysis, activity, reports, settings. Oben: Status, Autopilot-Knopf,
  Not-Aus (Rückfrage). Unten links: Expertenansicht (Schalter), Klassische Ansicht, Konto wechseln.
- Expertenansicht (4.2): `NAV_EXPERT` = trade (Handel), positions, signals, risk – nur sichtbar bei
  `S.session.expert`; `toggleExpert()` → POST `expert`. Einstellungen zeigen dann `assetsCard()` („Was der Autopilot
  kaufen darf“) → `selectionDialog()` (Vorschau über `planLines(plan)`, wie `levelDialog`).
- Zustand im Objekt `S` (Token, Sitzung, Timer `S.topTimer`); Abfrage `state` regelmäßig, Toasts über `toast`-IDs.

## CSS (app.css)
Tokens auf `:root` (hell) und dunkel über `prefers-color-scheme` bzw. `[data-theme]`; Klassen siehe [[regeln/stil]].
Breiten: Layout bricht unter 1180 px in eine Spalte. Dialog breit: `.dialog.wide` (620 px).

## Prüfen
Playwright-Werkzeuge in `scripts/webui_dev/` (Host ohne Fenster, Bildschirmfotos, Abläufe), Ziel: 0 Konsolenfehler.
Tests: `tests/test_oberflaeche_v40.py`, `tests/test_stufenwechsel_v41.py`.
