---
tags: [glossar, begriffe]
---
# Glossar: Begriff (Oberfläche) ↔ Code

Zurück: [[start]]

| Begriff | Code / Ort |
|---|---|
| Stufe (Sicher, Ruhig, Clever, Mutig, Maximal) | `RISK_PRESETS` Schlüssel, `OFFERED_PRESETS`, `matching_preset`, `apply_risk_preset` (config.py) |
| Eigene Auswahl | Häkchen ohne passende Stufe (`matching_preset` = None), `autopilot.assets` |
| Anlageklasse | `ASSET_CLASSES` (config.py) |
| Eigene Werte (aus der Suche) | `cfg.custom_assets`, Klasse `eigene` |
| Autopilot | `autopilot.enabled`, Strategie `autopilot`/`supertrend`/`bausteine` (effective_config) |
| Maximal-Regel | Supertrend + `MAXIMAL_PARAMS` (Hebel nach Stimmung, Schwankungs-Bremse) |
| Baustein | Sleeve (strategies/sleeves.py), `RISK_PRESETS[k]["sleeves"]` |
| Konto | `accounts.Account`, Ordner `accounts/<id>` |
| Depot / Kontolauf / Kassenbuch | Run in `runs`, `cash_ledger`, `account_run_id()` |
| Simulation / Demokonto / echtes Geld | `Mode.PAPER` / `BROKER_PAPER` / `LIVE` |
| Budget-Deckel | `trading.capital_limit`, `_own_only`, `_budget_account` |
| Höchstbetrag je Auftrag | `risk.max_order_value` |
| Not-Aus | `kill()`, `_do_kill`, Datei `STOP` |
| Autopilot anhalten / starten | `controller.pause()` / `resume()` bzw. `start()`; `_want_trading` |
| Alles verkaufen | `stop(flatten=True)`, `_flatten_all` |
| Startaufstellung | `_pending_signals` nach `warmup()` |
| Altbestand / Stufenwechsel | `_leftover`, `_extra`, Tag `umstellung` (engine.py), traid/levelswitch.py |
| Handel von Hand | `ManualOrderRequest`, `_do_manual`, Tag `manuell`, `TradeView` |
| Gewinnsicherung | `protection` (TIPP), `protection_factor` |
| Selbstkontrolle | `self_check`, `SELF_CHECK` |
| Anteil im Risiko | `risk_share` |
| Haltefrist (Steuer) | `tax.hold_for_tax_free`, `_tax_hold` |
| Sparplan | `cfg.savings`, `_maybe_savings` |
| Vergleich(sdepots) | `extras.compare`, `_start_compare` |
| Zeitreise | traid/timetravel.py |
| Kontenauswahl | ui/login.py, neue Oberfläche Seite `login` |
| Expertenansicht | `cfg.ui_expert`, `NAV_EXPERT` (klassisch und neue Oberfläche, 4.2) |
| Handel / Positionen / Signale / Risiko (neue Oberfläche) | `PAGES.trade/positions/signals/risk` (app.js), `GET expert` |
| Zurückkaufen (Short schließen) | Aktion `cover` (klassisch „Eindecken“) |
| „verwaltet von“ (Autopilot / von Hand / wird verkauft) | `data.positions_view` |
| Wichtiges (Verlauf) | `important_event` |
| Alarm | traid/alerts.py, `cfg.alerts` |
| Preisband / Wiederholungsbremse | `PRICE_BAND`, `REPEAT_LIMIT` (risk.py) |
| Tagesbetrieb | `traid tick`, traid/tick.py |
| Neue / klassische Oberfläche | traid/webui/ / traid/ui/ |
