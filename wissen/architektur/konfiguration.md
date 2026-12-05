---
tags: [architektur, konfiguration]
---
# Konfiguration (traid/config.py)

Zurück: [[start]] · Stufen: [[architektur/stufen]] · Codekarte: [[codekarte/kern]]

## AppConfig (Dataclass, je Konto in `settings.json`)
Oberste Felder: `mode broker data_provider market currency symbols interval starting_cash fee_profile theme
extra_holidays strategy trading execution financing risk backtest alpaca ibkr autopilot ui_expert ui_overview
ui_density tax savings notify extras news web custom_assets alerts`.
Unterabschnitte: `TradingConfig` (Stil, Hebel, Short, Bruchstücke, Budget-Deckel `capital_limit`, Schwellen,
Gewinnsicherung, Selbstkontrolle …), `RiskConfig` (Tagesverlust, Drawdown, Hebel, Positionsgröße, Höchstbetrag je
Auftrag, Aufträge/Tag, Datenalter, PDT, price_check), `AutopilotConfig` (`enabled profile preset auto_start notify
assets allow_short allow_leverage short_term protection risk_share self_check mix`), `ExtrasConfig` (update_check,
tray, compare, kraken_maker_first, keep_awake), `NotifyConfig`, `TaxConfig`, `SavingsConfig`, `WebConfig`, `NewsConfig`.

## Laden/Speichern
`load_config(path=None)` → Kontodatei (`settings_path()`), fehlende Felder mit Standardwert, `migrate_config` stellt
nicht mehr angebotene Stufen auf die Nachfolge-Stufe um (nur Simulation; Hinweise in `cfg._notes`).
`save_config(cfg)`. `Controller.save(cfg)` prüft `effective_config(cfg).validate()`, speichert, gleicht die
Kontenauswahl ab (`accounts.sync_from_config`) und baut ggf. den Benachrichtiger neu.

## effective_config(cfg) – womit wirklich gehandelt wird
Bei `autopilot.enabled`: Werte aus den Häkchen (`autopilot_symbols` aus `ASSET_CLASSES`) bzw. Broker-Sonderfälle
(Alpaca → US-Korb; Kraken → nur Krypto, 24/7, Kraken-Gebühren; IBKR → Krypto als Xetra-ETNs `CRYPTO_ETN`),
Strategie `autopilot` bzw. `supertrend` (Turbo/Maximal/jeder Korb mit Krypto, + `SHORT_PARAMS`, + `MAXIMAL_PARAMS`),
Bausteine `_apply_sleeves` (Strategie `bausteine`), Gewinnsicherung, Selbstkontrolle, Krypto-Leihgebühr,
Hebel 2× (nicht Kraken), `interval 1d`, `style hold`, `poll_seconds ≥ 120`, `rebalance_threshold ≥ 0,10`.

## Hash-Regeln (wichtig beim Hinzufügen von Feldern!)
- `config_hash()` = Hash der handelsrelevanten Felder (ohne `NON_TRADING_KEYS`). Läufe merken sich den Hash;
  Fortsetzen nach Absturz (`resumable_run`) und Vergleichsdepots nur bei passendem Hash (`matches_hash`).
  Kontodepots (`account_run_id`) setzen auch bei geändertem Hash fort.
- `legacy_hash()` = Hash wie bis 1.3 (ohne `NEW_IN_14`). Feste Prüfwerte (Tests): `AppConfig().legacy_hash() ==
  "6d023d8e36e27018"`, `effective_config(AppConfig()).legacy_hash() == "230b56ff1ed8ddf2"`.
- **Neues oberstes Feld ohne Handelswirkung** (Anzeige, Alarme …): in `NEW_IN_14` **und** `NON_TRADING_KEYS`
  eintragen (so 4.0 mit `alerts`). **Neues Feld in einem Unterabschnitt**: Standardwert in `NEW_NESTED_DEFAULTS`
  eintragen, damit es mit Standardwert nicht in den Hash eingeht.
- Danach Testreihe laufen lassen; die Hash-Tests schlagen sonst an.

## Validierung (`AppConfig.validate`)
Werte- und Kombinationsprüfung, u. a.: Echtgeld braucht Budget-Deckel und Höchstbetrag je Auftrag, Tagesverlust
≤ 20 %; Broker/Modus passen (Simulation nur mit simulator); Alpaca nur NYSE; keine Krypto über IBKR/Alpaca;
Kraken nur Krypto, 24/7, ohne Hebel, kein Demokonto.

## Nützliche Helfer
`apply_risk_preset(ap, key)`, `matching_preset(ap)` (welche Stufe passt zu den Häkchen, sonst None = eigene Auswahl),
`risk_level(ap)` (1–5 Sterne), `drawdown_limit(cfg)`, `preset_sleeves(ap)`, `autopilot_symbols(ap, custom)`,
`base_home()`, `app_home()`, `set_active_account()`.
