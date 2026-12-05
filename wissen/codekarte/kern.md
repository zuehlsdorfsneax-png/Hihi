---
tags: [codekarte, generiert]
---
# Codekarte: Kern (traid/*.py)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `traid/__init__.py` (2 Zeilen)
TRAID – automatischer Handel mit Simulator, Backtest, Broker-Paper und Echtgeld.

## `traid/__main__.py` (5 Zeilen)

## `traid/accounts.py` (461 Zeilen)
Konten – wie Depots bei einer Bank.
- Konstanten: `META` (Z. 28), `KIND_LABEL` (Z. 29), `LEGACY_ITEMS` (Z. 32), `EXPORT_FILES` (Z. 401)
- **class `AccountError`**(ValueError) – Z. 35
- **class `Account`** – Z. 40
  - `folder()` Z. 56
  - `kind_label()` Z. 60
  - `is_live()` Z. 64
  - `created_date()` Z. 68
  - `has_pin()` Z. 74
- `accounts_dir()` – Z. 80
- `_read(folder)` – Z. 86
- `save_meta(account)` – Z. 100
- `list_accounts()` – Z. 108: Alle Konten – zuletzt geöffnete zuerst.
- `get_account(account_id)` – Z. 122
- `_next_id()` – Z. 129
- `_check_name(name, ignore_id)` – Z. 134
- `now_iso()` – Z. 146
- `create_account(name, mode, starting_cash, theme, preset)` – Z. 151: Neues Konto mit eigenen Einstellungen: Art (Simulation/Demokonto/Echtgeld) und Startkapital stehen sofort fest, Risikostufe & Co. fragt der Assistent beim ersten Öffnen ab.
- `rename_account(account_id, name)` – Z. 183
- `_require(account_id)` – Z. 190
- `delete_account(account_id)` – Z. 197: Verschiebt das Konto in den Papierkorb-Ordner (nichts wird endgültig gelöscht). Rückgabe: neuer Ort.
- `reset_account(account_id)` – Z. 209: Neu beginnen: Kassenbuch und Berichte wandern in eine Sicherung, Einstellungen und PIN bleiben.
- `update_snapshot(account_id, value, pnl, seen, **extra)` – Z. 232: Letzten Stand für die Kontenauswahl merken (ohne die Datenbank eines offenen Kontos anzufassen).
- `sync_from_config(account_id, cfg)` – Z. 249: Art, Startkapital, Währung und Risikostufe aus den Einstellungen des Kontos übernehmen.
- `migrate_legacy()` – Z. 271: Bis Version 2.2 lag das Depot direkt im Datenordner. Ist noch kein Konto da, wird daraus „Mein Depot“.
- **class `AccountLock`** – Z. 314: Hält eine Sperre auf ``<Konto>/.lock``, solange das Fenster offen ist. Stürzt das Programm ab, gibt das Betriebssystem die Sperre selbst frei – es bleibt keine „hängende“ Sperre zurück.
  - `__init__(account_id)` Z. 318
  - `acquire()` Z. 322
  - `release()` Z. 343
  - `held()` Z. 361
- `is_open(account_id)` – Z. 365: True, wenn das Konto gerade in einem (anderen) Fenster geöffnet ist.
- `window_command(account_id)` – Z. 375: Befehl für ein weiteres TRAID-Fenster (eigener Programmlauf) – mit Konto oder mit der Kontenauswahl.
- `launch_window(account_id)` – Z. 386
- `export_account(account_id, target)` – Z. 404: Konto als ZIP-Datei für den Umzug (z. B. auf einen Server). Das Kassenbuch wird als stimmige Kopie gesichert, auch wenn das Konto gerade offen ist.
- `import_account(zip_path, replace)` – Z. 433: Konto aus einer Export-Datei übernehmen (gleiche Kennung, z. B. konto-1). Nur bekannte Dateien werden entpackt – nichts außerhalb des Konto-Ordners.

## `traid/alerts.py` (146 Zeilen)
Alarme (Version 4.0): TRAID meldet sich, wenn eine selbst gesetzte Grenze erreicht ist.
- Konstanten: `KINDS` (Z. 23), `MAX_ALERTS` (Z. 30)
- `key_of(alert)` – Z. 33
- `label_of(alert, ccy)` – Z. 37
- `clean_alerts(raw)` – Z. 43: Eingaben der Oberfläche prüfen. Fehler → ValueError mit verständlichem Text.
- **class `AlertWatch`** – Z. 74: Prüft die Alarme eines Kontos und merkt sich, was schon gemeldet wurde.
  - `__init__(path)` Z. 77
  - `_save()` Z. 86
  - `check(alerts, equity, day_start, prices, now, ccy, names)` Z. 95 – Neu ausgelöste Alarme als [(Alarm, Meldung)].
  - `status(alerts)` Z. 138 – Für die Anzeige: Alarm + „ausgelöst am …“.

## `traid/analysis_report.py` (272 Zeilen)
Testbericht zum Weitergeben: alles Wichtige eines Laufs (Konto oder Zeitreise) in EINER Markdown-Datei.
- Konstanten: `ZERO` (Z. 21)
- `_ts(value)` – Z. 24
- `_day(ts)` – Z. 31
- `_md(text)` – Z. 35: Tabellenzelle: senkrechte Striche und Zeilenumbrüche entschärfen.
- `max_drawdown(values)` – Z. 40
- `_settings_lines(cfg)` – Z. 49
- `build_report(store, run_id, *, title, cfg, snapshot, benchmark, names, max_trades, extra)` – Z. 74: Markdown-Text des Berichts.
- `save_report(text, folder, stem)` – Z. 266

## `traid/cli.py` (919 Zeilen)
Kommandozeile: Backtest, Live-/Paper-Betrieb, CSV-Import, Läufe, Not-Aus.
- `_apply_overrides(cfg, args)` – Z. 31
- `_print_metrics(title, m, currency)` – Z. 74
- `cmd_backtest(args)` – Z. 89
- `cmd_run(args)` – Z. 120
- `_with_notifier(cfg, printer)` – Z. 172: Konsolenausgabe plus Handy-Benachrichtigung (falls eingerichtet).
- `_pin_ok()` – Z. 187: Echtgeld per Kommandozeile: PIN abfragen, falls gesetzt (unbeaufsichtigt: Umgebungsvariable TRAID_PIN).
- `_account_run(store)` – Z. 203: Der dauerhafte Lauf des aktiven Kontos (wie in der Oberfläche): gespeicherter Kontolauf, sonst der zuletzt benutzte Simulationslauf. Ohne Konto: None (dann gilt die alte Fortsetzen-Regel).
- `cmd_autopilot(args)` – Z. 222: Reiner Auto-Modus ohne Oberfläche (z. B. per Windows-Aufgabenplanung beim Anmelden).
- `cmd_accounts(args)` – Z. 292: Konten anzeigen (Kennung für --konto).
- `cmd_account_export(args)` – Z. 305
- `cmd_account_import(args)` – Z. 321
- `cmd_phone_address(args)` – Z. 332
- `_new_live_account(args)` – Z. 351: Echtgeld-Konto mit Kraken direkt auf dem Server anlegen – ohne Schlüssel (die liegen in /etc/traid.env bzw. im Schlüsselbund, nie in den Einstellungen). Gestartet wird es erst nach ``echtgeld-pruefen`` und bewusster E…
- `cmd_account_new(args)` – Z. 403: Konto direkt auf dem Server anlegen (ohne PC): Name, Risikostufe, Startgeld.
- `cmd_live_check(args)` – Z. 433: Echtgeld-Konto prüfen, OHNE etwas zu kaufen: Verbindung, Kontostand, Auszahlrecht des Schlüssels (darf es nicht haben), Mindestmengen gegen den Budget-Deckel, Testauftrag nur zur Prüfung. Optional Probehandel (wenige …
- `cmd_tick(args)` – Z. 479: Tagesbetrieb (siehe traid/tick.py): ein Durchgang, dann beenden.
- `cmd_flatten(args)` – Z. 485
- `cmd_import(args)` – Z. 503
- `cmd_runs(args)` – Z. 520
- `cmd_init(args)` – Z. 530
- `cmd_strategies(args)` – Z. 536
- `cmd_selftest(args)` – Z. 544: Prüft das installierte Programm (auch die EXE): Bibliotheken, Oberfläche, Rechenkern, Datenbank.
- `cmd_gui(args)` – Z. 718
- `cmd_window(args)` – Z. 724: Fensterprozess der neuen Oberfläche (wird von TRAID selbst gestartet).
- `_say(text)` – Z. 730: Ausgabe, die auch in der Fenster-EXE ohne Konsole nicht abstürzt.
- `cmd_window_test(args)` – Z. 738: Prüft, ob das Programmfenster der neuen Oberfläche aufgeht (für den Windows-Build). 0 = eigenes Fenster (WebView2), 2 = nur Edge-App-Fenster, 3 = gar nicht.
- `build_parser()` – Z. 759
- `main(argv)` – Z. 887

## `traid/config.py` (929 Zeilen)
Einstellungen (JSON) mit Validierung.
- Konstanten: `HARD_MAX_LEVERAGE` (Z. 19), `STYLES` (Z. 21), `INTERVALS` (Z. 27), `ASSET_CLASSES` (Z. 218), `MAXIMAL_PARAMS` (Z. 267), `SHORT_PARAMS` (Z. 271), `CRYPTO_BORROW_PA` (Z. 273), `CRYPTO_ETN` (Z. 276), `RISK_FLAGS` (Z. 278), `_SLEEVE_BASE` (Z. 288), `RISK_PRESETS` (Z. 290), `OFFERED_PRESETS` (Z. 318), `RECOMMENDED_PRESET` (Z. 320), `PRESET_FACTS` (Z. 324), `PRESET_LIVE` (Z. 346), `PRESET_FACTS_NOTE` (Z. 354), `PROTECTION_OPTIONS` (Z. 356), `FLAG_FACTS` (Z. 364), `RISK_SHARE_OPTIONS` (Z. 413), `PRESET_FIELDS` (Z. 420), `SELF_CHECK` (Z. 424), `SELF_CHECK_PRESETS` (Z. 427), `SELF_CHECK_OPTIONS` (Z. 428), `PRESETS` (Z. 561), `TURBO_TEXT` (Z. 589), `MAXIMAL_TEXT` (Z. 593), `PROFILE_TEXT` (Z. 599), `NEW_IN_14` (Z. 610), `NON_TRADING_KEYS` (Z. 612), `NEW_NESTED_DEFAULTS` (Z. 617) …
- **class `StrategyConfig`** – Z. 31
- **class `TradingConfig`** – Z. 37
- **class `ExecutionConfig`** – Z. 68
- **class `FinancingConfig`** – Z. 74
- **class `RiskConfig`** – Z. 82
- **class `BacktestConfig`** – Z. 97
- **class `AlpacaConfig`** – Z. 108
- **class `IBKRConfig`** – Z. 113
- **class `AutopilotConfig`** – Z. 123
- **class `TaxConfig`** – Z. 142: Deutsche Abgeltungsteuer (Schätzung, keine Steuerberatung).
- **class `SavingsConfig`** – Z. 155: Sparplan: jeden Monat automatisch nachlegen.
- **class `NotifyConfig`** – Z. 162: Benachrichtigungen aufs Handy (Token/Topics bleiben außerhalb dieser Datei, wo geheim).
- **class `WebConfig`** – Z. 179: Handy-Webseite im Heimnetz (traid/webapp.py): Mini-Übersicht, Benachrichtigungen an/aus, Autopilot anhalten.
- **class `NewsConfig`** – Z. 187: Nachrichten-Radar: Schlagzeilen aus dem Internet nach Schlagwörtern durchsuchen (traid/news.py).
- `_news_defaults(kind)` – Z. 199
- **class `ExtrasConfig`** – Z. 205
- `risk_level(ap)` – Z. 374: Gesamtrisiko 1–5 aus den Häkchen, mit Beschreibung.
- `drawdown_limit(cfg)` – Z. 397: Drawdown-Grenze, die tatsächlich gilt.
- `is_old_clever(ap)` – Z. 438: Clever bis Version 2.7: Maximal-Regel mit 30 % des Geldes, 70 % Bargeld.
- `migrate_config(cfg, retire)` – Z. 444: Umstellungen beim Laden. Nur Simulationen – echtes Geld wechselt nie von selbst die Strategie. ``retire``: nicht mehr angebotene Stufen auf den Nachfolger umstellen (nur in eingerichteten Konten – dort hat jemand die …
- `preset_sleeves(ap)` – Z. 470: Bausteine der passenden Risikostufe (z. B. Clever: 30 % Maximal-Regel + 70 % Nur sehr sicher) – sonst None.
- `_apply_sleeves(cfg, eff, sleeves)` – Z. 476: Depot aus Bausteinen: jede Teil-Stufe liefert Werte, Regel und Hebel; zusammen eine Strategie „bausteine“.
- `self_check_on(ap)` – Z. 496
- `apply_risk_preset(ap, key)` – Z. 505: Risikostufe ``key`` auf die Autopilot-Einstellungen übertragen (an Ort und Stelle).
- `matching_preset(ap)` – Z. 519: Schlüssel der Risikostufe, die genau zu den Häkchen passt – sonst None („eigene Auswahl“).
- `is_turbo(ap)` – Z. 532
- `is_maximal(ap)` – Z. 536
- `autopilot_profile(ap)` – Z. 540: Kandidatenmenge des Autopiloten aus den Häkchen ableiten.
- `autopilot_symbols(ap, custom)` – Z. 551
- `_hash_dict(data)` – Z. 623
- **class `AppConfig`** – Z. 633
  - `mode_enum()` Z. 671
  - `to_dict()` Z. 674
  - `config_hash()` Z. 677 – Hash der handelsrelevanten Einstellungen (Anzeige, Steuer, Benachrichtigung zählen nicht).
  - `legacy_hash()` Z. 682 – Hash wie bis Version 1.3 – damit vor dem Update begonnene Läufe fortgesetzt werden können.
  - `matches_hash(value)` Z. 687
  - `validate()` Z. 690 – Liefert eine Liste von Fehlern (leer = gültig).
- `effective_config(cfg)` – Z. 753: Konfiguration, mit der tatsächlich gehandelt wird (Autopilot setzt seine Vorgaben ein).
- `_from_dict(data)` – Z. 832
- `config_from_dict(data)` – Z. 848
- `base_home()` – Z. 857: Gemeinsamer Datenordner: %LOCALAPPDATA%\TRAID (Windows) bzw. ~/.local/share/traid.
- `active_account()` – Z. 872: Kennung des Kontos, mit dem dieser Programmlauf arbeitet (None = ohne Konten, wie bis Version 2.2).
- `set_active_account(account_id)` – Z. 877
- `app_home()` – Z. 883: Datenordner des aktiven Kontos: Einstellungen, Kassenbuch, Berichte, PIN, Protokolle.
- `settings_path()` – Z. 896
- `load_config(path)` – Z. 900
- `_account_ready(path)` – Z. 913: Eingerichtetes Konto (Assistent fertig)? Nur dort wurde eine Stufe bewusst gewählt.
- `save_config(cfg, path)` – Z. 922

## `traid/controller.py` (782 Zeilen)
Verbindet Oberfläche und Engine: genau EIN Worker-Thread je Lauf, Ereignisse über eine Queue.
- `connection_hint(error, cfg)` – Z. 25
- **class `Controller`** – Z. 42
  - `__init__(config_path, store)` Z. 43
  - `_make_notifier()` Z. 74
  - `_emit(ev)` Z. 80 – Ereignis an Oberfläche (Queue) und – gefiltert – ans Handy.
  - `_push(level, category, message)` Z. 87
  - `_daily_backup()` Z. 90
  - `is_running()` Z. 104
  - `is_backtesting()` Z. 108
  - `save(cfg)` Z. 111
  - `resumable_run()` Z. 131 – Letzter nicht beendeter Simulationslauf (z. B. nach Absturz), passend zur aktuellen Konfiguration.
  - `account_mode()` Z. 146 – True bei einem Simulations-Konto: ein einziger, dauerhafter Lauf – wie ein echtes Depot.
  - `account_run_id()` Z. 151 – Der Lauf (Kassenbuch) dieses Kontos – egal ob gestoppt, unterbrochen oder mit anderen Einstellungen.
  - `remember_account_run(run_id)` Z. 170
  - `watch()` Z. 179 – Konto öffnen: Bestand laden und Kurse verfolgen, ohne zu handeln (Lauf bleibt pausiert).
  - `_plan_context()` Z. 186 – (Snapshot, selbst gehandelte Werte, arbeitet der Autopilot?) für die Vorschauen in traid/levelswitch.py.
  - `level_plan(key, name_of)` Z. 201 – Vorschau für den Stufenwechsel ohne Ausverkauf (traid/levelswitch.py): was bleibt, was verkauft wird.
  - `selection_plan(new_cfg, name_of)` Z. 207 – Vorschau für eigene Häkchen „was der Autopilot kaufen darf“ (Version 4.2).
  - `asset_info(symbol, days)` Z. 213 – Kurs, Verlauf und Bestand eines Werts für „Handel von Hand“ (Version 4.2): aus dem laufenden Depot, sonst frisch von der Kursquelle des Kontos. Wirft ``DataError``, wenn es keine Kurse gibt.
  - `start(live_confirmed, resume_run_id, paused)` Z. 245 – Startet einen Lauf im Hintergrund. Rückgabe: Fehlermeldung oder None.
  - `pause()` Z. 316
  - `resume()` Z. 320
  - `stop(flatten)` Z. 324
  - `kill()` Z. 329
  - `compare_config(key)` Z. 335 – Virtuelles Depot mit der Risikostufe ``key`` (gleicher Startbetrag, echte Kurse).
  - `_new_compare_engine(cfg, data)` Z. 347
  - `_start_compare(data)` Z. 355
  - `_stop_compare(resumable, timeout)` Z. 403
  - `compare_snapshots()` Z. 415
  - `reset_risk()` Z. 420
  - `manual_order(req)` Z. 424
  - `effective()` Z. 430 – Die Konfiguration, mit der gehandelt wird (inkl. Autopilot-Vorgaben).
  - `test_connection(cfg)` Z. 434 – Verbindet mit dem Broker, liest das Konto und trennt wieder. Sendet KEINE Aufträge.
  - `_budget_check(broker, eff)` Z. 465 – Reicht der Budget-Deckel für die Mindestaufträge des Brokers? (wichtig bei kleinen Beträgen wie 10 €)
  - `trial_trade(cfg, symbol, wait_s, sleep)` Z. 482 – Probehandel mit ECHTEM Geld (Kraken): kleinste erlaubte Menge kaufen und gleich wieder verkaufen. Prüft die ganze Kette – Auftrag, Ausführung, Gebühr, Verkauf – mit wenigen Cent Kosten.
  - `test_order(cfg, symbol, amount)` Z. 557 – Testauftrag beim Broker PRÜFEN lassen (Kraken: validate, IBKR: What-If). Es wird nichts ausgeführt.
  - `budget_result(mode, broker)` Z. 595
  - `reset_budget(mode, broker)` Z. 600
  - `savings_total(mode, broker)` Z. 604
  - `make_report()` Z. 609 – Bericht für heute schreiben – vom laufenden Lauf oder vom zuletzt gespeicherten.
  - `make_period_report(kind)` Z. 621 – Wochen- oder Monatsbericht (HTML) für den laufenden bzw. letzten Lauf.
  - `diagnostics()` Z. 638
  - `cash_transfer(amount)` Z. 642
  - `tax_estimate(snap, max_age)` Z. 647 – Steuer-Schätzung für den laufenden Lauf (zwischengespeichert, höchstens alle 30 s neu).
  - `snapshot()` Z. 667
  - `make_analysis_report()` Z. 670 – Testbericht zum Weitergeben für das Depot dieses Kontos: (ok, Pfad oder Meldung, Text).
  - `quotes_for_display(snap, every)` Z. 693 – Aktuelle Kurse NUR für die Anzeige (alle 20 s, im Hintergrund). Handelsentscheidungen nutzen weiter die Kurse der Engine – das hier zeigt nur schneller, wo die Werte gerade stehen.
  - `test_notification(cfg)` Z. 724
  - `shutdown(timeout)` Z. 728
  - `run_backtest(cfg, strategies, on_progress, on_done)` Z. 740
  - `cancel_backtest()` Z. 781

## `traid/credentials.py` (113 Zeilen)
API-Schlüssel: Umgebungsvariablen oder Windows-Anmeldeinformationsverwaltung (keyring).
- Konstanten: `SERVICE` (Z. 18)
- `_env_name(name)` – Z. 30
- `_scoped(name)` – Z. 34: Name im Schlüsselbund: mit Konto „konto-2:KRAKEN_KEY“, ohne Konto wie bisher.
- `_legacy_allowed()` – Z. 41: Darf das aktive Konto die alten Schlüsselnamen (ohne Konto) lesen? Nur das übernommene Depot.
- `_keyring_get(key)` – Z. 55
- `get_secret(name)` – Z. 64: Reihenfolge: Sitzung (nur im Speicher) -> Umgebungsvariable -> keyring (Konto, beim übernommenen Depot auch der alte Name).
- `set_secret(name, value, persist)` – Z. 79: Speichert einen Schlüssel (für das aktive Konto). Ergebnis beschreibt den Speicherort.
- `delete_secret(name)` – Z. 94
- `alpaca_keys(live)` – Z. 105
- `mask(value)` – Z. 110

## `traid/diagnostics.py` (94 Zeilen)
Diagnosepaket: alles, was man zum Nachvollziehen eines Problems braucht – ohne Schlüssel und Passwörter.
- Konstanten: `SECRET_FIELDS` (Z. 29), `MASK` (Z. 31)
- `_versions()` – Z. 16
- `redacted_config(cfg)` – Z. 34: Einstellungen ohne Zugangsdaten und die entfernten Werte (um sie auch in Protokollen zu ersetzen).
- `_scrub(text, secrets)` – Z. 46
- `create_bundle(store, cfg, out_dir)` – Z. 52

## `traid/engine.py` (2676 Zeilen)
Handels-Engine: EIN Rechenkern für Backtest, Live-Simulation, Broker-Paper und Echtgeld.
- Konstanten: `BERLIN` (Z. 44), `LIVE_CONFIRM_WORD` (Z. 47)
- **class `EngineState`**(str, Enum) – Z. 50
  - `label()` Z. 58
- **class `EngineSnapshot`** – Z. 64
- **class `BacktestResult`** – Z. 96
- **class `ManualOrderRequest`** – Z. 109
- **class `_Command`** – Z. 121
- **class `TradingEngine`** – Z. 127
  - `__init__(cfg, broker, data, strategy, store, clock, calendar, live_confirmed, listener, kill_fil…)` Z. 128
  - `emit(level, category, message, data, ts)` Z. 260
  - `_now()` Z. 278
  - `is_sim()` Z. 282
  - `_account()` Z. 285
  - `_open_orders()` Z. 288
  - `_next_order_id()` Z. 291
  - `_pos(symbol)` Z. 295
  - `start_run(data_hash, ts)` Z. 299
  - `_own_view(snap)` Z. 348 – Mit Budget-Deckel beim Broker: TRAIDs eigener Anteil (Budget + eigenes Ergebnis) statt des ganzen Kontos – für Anzeige, Berichte und die Tagesverlust-/Drawdown-Grenzen. Eigene Bestände bleiben außen vor.
  - `_risk_view()` Z. 360 – Konto, wie es die Risikoprüfung sehen soll: bei eigenen Beständen nur TRAIDs Positionen.
  - `_own_only()` Z. 376 – Broker-Konto mit Budget-Deckel: nur eigene Bestände und eigene Aufträge anfassen.
  - `_own_positions()` Z. 380 – Bestände aus TRAIDs eigenen Ausführungen (alle Läufe mit diesem Broker und dieser Konto-Art).
  - `level_name()` Z. 389 – Name der eingestellten Stufe („Clever“) – None bei eigener Auswahl.
  - `_not_in_level()` Z. 396
  - `_find_leftovers(ts)` Z. 400 – Gehaltene Werte, die nicht (mehr) zu den eingestellten Werten gehören – z. B. nach einem Stufenwechsel.
  - `leftover_status()` Z. 451 – Für die Oberfläche: Symbol -> kurzer Hinweis, was mit dem Wert der alten Stufe passiert.
  - `_update_extra_prices(now, count)` Z. 466 – Kurse für gehaltene Werte außerhalb der Stufe – nur für Bewertung und Umschichtung, nie für die Strategie (sie kommen deshalb nicht in die Kurshistorie, die Portfolio-Regeln wie die Rotation sehen).
  - `_unwind_leftovers(now)` Z. 509 – Werte der alten Stufe verkaufen (Short: eindecken) – nur bei laufendem Autopiloten und offener Börse.
  - `_leftover_done(symbol)` Z. 556
  - `resume_run(run_id, announce)` Z. 561 – Setzt einen gespeicherten Simulationslauf fort (nach Absturz/Neustart).
  - `finish_run(status, result)` Z. 619
  - `_send(name, payload, wait, timeout)` Z. 625
  - `pause()` Z. 636
  - `resume()` Z. 639
  - `stop(flatten, resumable)` Z. 642 – resumable=True (Programm wird geschlossen): Lauf gilt als unterbrochen und wird beim nächsten Start fortgesetzt statt neu begonnen.
  - `kill()` Z. 647 – NOT-AUS: alle Aufträge stornieren, alle Positionen schließen, stoppen.
  - `reset_risk_lock()` Z. 651
  - `submit_manual(req, wait)` Z. 654
  - `request_report(day)` Z. 657 – Tagesbericht schreiben (thread-sicher über den Worker). Rückgabe: (ok, Pfad/Fehler).
  - `cash_transfer(amount, wait)` Z. 663 – Virtuelles Geld ein- (positiv) oder auszahlen (negativ) – nur im Testbetrieb.
  - `_process_commands()` Z. 667
  - `_do_pause()` Z. 702
  - `_auto_resume_after_errors()` Z. 711 – Nach einer Pause wegen Netz-/Broker-Fehlern (z. B. nachts Internet weg) von selbst weitermachen, sobald zwei Abfragen hintereinander klappen. Eine Pause von Hand bleibt bestehen.
  - `_do_resume()` Z. 721
  - `_do_stop(flatten, resumable)` Z. 730
  - `_do_kill(reason)` Z. 747
  - `_flatten_all(reason)` Z. 768
  - `_store_order(order)` Z. 794
  - `_cancel(order, reason)` Z. 805
  - `_submit(order, ref_price, price_ts, now)` Z. 817
  - `_new_order(symbol, delta, tag, now, order_type, limit_price, stop_price, tif)` Z. 872
  - `_collect_fills()` Z. 883
  - `_capital_limit(cfg)` Z. 950
  - `_sizing_equity(snap)` Z. 954 – Basis für Positionsgrößen: Depotwert – mit Budget-Deckel höchstens der Deckel zuzüglich der offenen Gewinne/Verluste der TRAID-Positionen (Verluste verkleinern den Einsatz).
  - `_budget_account()` Z. 965 – TRAIDs eigenes Unterkonto im Brokerkonto: Budget-Deckel + Ergebnis aller eigenen Ausführungen (realisiert UND offen, inkl. Gebühren). Verluste verkleinern den Einsatz, Gewinne arbeiten mit.
  - `_budget_persistent()` Z. 997
  - `_budget_key()` Z. 1001
  - `_risk_persistent()` Z. 1006 – Broker-Konten (Demo/Echtgeld) beginnen bei jedem Start einen neuen Lauf – Höchststand, Tagesbeginn und Sperren müssen deshalb über den Lauf hinaus gespeichert werden (sonst hebt ein Neustart jede Sperre auf).
  - `_risk_key()` Z. 1011
  - `_risk_state()` Z. 1014
  - `_save_risk_state()` Z. 1023
  - `_load_risk_state(now)` Z. 1032 – Nach einem Neustart: Drawdown-Sperre (bis zur Freigabe von Hand), Tagesverlust-Sperre und Tagesbeginn (nur am selben Tag) sowie den Höchststand wiederherstellen.
  - `_budget_saved()` Z. 1064
  - `_persist_budget()` Z. 1068
  - `_target_qty(symbol, target, ref_price, snap, weight)` Z. 1075
  - `_apply_signal(symbol, signal, now, ref_price, price_ts, live)` Z. 1141
  - `protection_factor()` Z. 1167 – Anteil, der riskant investiert sein darf: min(1, m × Polster / Depotwert).
  - `_update_protection_peak(now, equity)` Z. 1185
  - `_protect(symbol, signal, target)` Z. 1198
  - `_rebalance(symbol, target, reason, now, ref_price, price_ts, tag, weight)` Z. 1213
  - `_split_by_order_limit(symbol, diff, current, ref_price, now)` Z. 1276 – Höchstbetrag je Auftrag: Risiko erhöhende Aufträge, die größer wären, in Teile zerlegen – statt sie ganz abzulehnen (sonst kaufte TRAID z. B. mit nur einem Wert und Höchstbetrag = halbes Budget nie).
  - `_min_qty(symbol)` Z. 1302
  - `_note_once(symbol, now, message)` Z. 1312 – Hinweis höchstens einmal pro Tag und Wert (sonst bei jedem Signal).
  - `_minutes_left(now, live)` Z. 1320
  - `_intraday_guard(now, live)` Z. 1330 – Daytrading: Positionen vor Handelsschluss schließen.
  - `_check_stops(now)` Z. 1350
  - `_after_prices(now, live)` Z. 1373 – Gemeinsamer Teil nach jeder Kursaktualisierung.
  - `_charge_own_borrow(days, now)` Z. 1407 – Echtes Konto mit Budget-Deckel: Leihgebühr für TRAIDs Shorts im eigenen Unterkonto verbuchen – die tatsächlichen Gebühren aus dem Kontobuch des Brokers (Kraken: Rollover), sonst geschätzt. Der Broker bucht sie direkt …
  - `_reconcile_own(now)` Z. 1446 – Täglicher Abgleich: Stimmen TRAIDs eigene Positionen noch mit dem Konto? Wurde etwas außerhalb von TRAID geschlossen (von Hand, Zwangsschließung/Liquidation beim Broker), übernimmt TRAID den Kontostand und bucht die D…
  - `_check_alerts(now)` Z. 1485 – Alarme des Kontos (Version 4.0) – nur im echten Betrieb, nie in Backtest, Zeitreise oder Vergleich.
  - `_record_equity(now, force)` Z. 1512
  - `_flush_equity()` Z. 1525
  - `_strategy_group(group, now)` Z. 1531 – Backtest: alle Balken eines Zeitpunkts anhängen, dann Signale berechnen (Portfolio-Strategien sehen so alle Werte zum selben Stichtag) und risikoreduzierende Signale zuerst ausführen.
  - `_apply_decided(decided, now, live)` Z. 1545
  - `_universe()` Z. 1563
  - `self_check_active(ts)` Z. 1567 – Liegt der Depotwert unter seinem Durchschnitt der letzten N Tage? (einmal je Zeitpunkt berechnet)
  - `_self_check(signal, ts)` Z. 1600
  - `_closes(symbol)` Z. 1610
  - `_guard_ok(bar, now)` Z. 1613 – Neue Tageskerze prüfen: unplausible Sprünge zurückhalten, bis der nächste Kurs sie bestätigt.
  - `_price_plausible(symbol, price, now)` Z. 1638 – Aktueller Kurs (laufender Tag): offensichtlich falsche Werte nicht für Bewertung und Aufträge nutzen.
  - `_append_bar(bar)` Z. 1657
  - `bars_per_year()` Z. 1662
  - `_strategy_step(bar, now, live, warmup, ref_price, price_ts, apply, append, universe)` Z. 1672
  - `run_backtest(bars_by_symbol, data_hash, progress, cancel)` Z. 1712
  - `_result_summary()` Z. 1763
  - `_news_tick(now)` Z. 1774 – Schlagzeilen im Hintergrund abrufen (alle paar Minuten) und neue Treffer hier im Handels-Thread auswerten: Alarm -> Warnung (Handy) und auf Wunsch Kaufsperre, Hype -> Hinweis.
  - `_news_evaluate(now, found)` Z. 1799
  - `_news_once(asset, kind, now, hours)` Z. 1826
  - `_news_blocked(symbol, now)` Z. 1833
  - `_refresh_sentiment(now, force, background)` Z. 1841 – Internet-Stimmung (Angst-und-Gier-Index, ggf. Wikipedia-Aufrufe) laden, wenn die Strategie sie nutzt – höchstens alle 6 Stunden, im Hintergrund (blockiert den Handel nie). Ohne Netz bleibt das Trend-Signal.
  - `warmup()` Z. 1871 – Lädt Historie für alle Symbole und spielt sie chronologisch ab (ohne zu handeln).
  - `_position_info(symbol)` Z. 1925
  - `_tax_hold(symbol, signal, target, now, price)` Z. 1932 – Steuer-bewusst (optional): Krypto/Gold mit Gewinn, 300–365 Tage gehalten -> Verkauf bis zum Ablauf der 1-Jahres-Frist aufschieben (danach steuerfrei). Nicht bei mehr als 10 % unter Einstand.
  - `_reduces(symbol, signal, price)` Z. 1953 – True, wenn das Signal eine Position schließt, dreht oder verkleinert (Risiko senkt).
  - `_market_status(now)` Z. 1967
  - `live_tick()` Z. 1984 – Ein Abfragezyklus im Live-/Paper-Betrieb.
  - `_process_corporate_actions(symbol, now)` Z. 2128
  - `_apply_dividend(action)` Z. 2154
  - `_apply_split(action)` Z. 2175
  - `_rewarm()` Z. 2198 – Nach einem Split: bereinigte Kurshistorie neu laden und die Strategie neu aufwärmen.
  - `_sim_fill_at_prices(now)` Z. 2205
  - `run_live()` Z. 2215 – Endlosschleife (im Worker-Thread). Beenden mit stop()/kill().
  - `_do_manual(req)` Z. 2268
  - `_learning()` Z. 2339
  - `_do_report(day)` Z. 2346
  - `_maybe_daily_report(now)` Z. 2371
  - `_forward_check(day)` Z. 2383 – Vorwärtstest: dieselbe Strategie als Simulation über denselben Monat, mit denselben Kursen und derselben Vorgeschichte. Zeigt im Monatsbericht, ob der echte Lauf hält, was die Simulation verspricht.
  - `_do_period_report(kind, day)` Z. 2413 – Wochen-/Monatsbericht (HTML mit Grafiken).
  - `_weekly_share_report()` Z. 2445 – Jede Woche zusätzlich den Testbericht zum Weitergeben (Berichte/zum-weitergeben) – nie störend.
  - `_record_start_prices()` Z. 2461
  - `_persist_state()` Z. 2470 – Sichert, was nicht aus Kursen neu berechenbar ist: Wahl der Strategie, Risikosperre.
  - `_restore_after_resume()` Z. 2486 – Nach dem Fortsetzen: Strategie-Wahl, Höchststände (Drawdown, Gewinnsicherung) und Sperre wie vorher.
  - `_savings_key()` Z. 2536
  - `_maybe_savings(now)` Z. 2539 – Sparplan: einmal pro Monat ab dem eingestellten Tag nachlegen.
  - `_topup_ok(value)` Z. 2587 – Sparplan-Nachkauf: nur mit noch nicht investierten Raten und nur, wenn die Gebühr höchstens 1 % des Auftrags ausmacht. Sonst gilt die normale Umschicht-Schwelle (kein Kauf bei jedem kleinen Kursrückgang).
  - `_do_cash(amount)` Z. 2595
  - `_open_for(symbol)` Z. 2622 – Handelbar? Börsenwerte nach Kalender, Krypto immer.
  - `_market_open_now(now)` Z. 2626
  - `_publish()` Z. 2630
  - `_shadow()` Z. 2652
  - `strategy_info()` Z. 2659
  - `display_name(symbol)` Z. 2666
  - `snapshot()` Z. 2675

## `traid/exchanges.py` (111 Zeilen)
Handelsplätze je Wert – für die Anzeige „wo wird gehandelt“ und „ist die Börse gerade offen“.
- Konstanten: `BERLIN` (Z. 15), `VENUES` (Z. 49), `SUFFIX` (Z. 65)
- **class `Venue`** – Z. 19
  - `label()` Z. 29 – „Xetra (Deutschland)“ bzw. „Krypto (rund um die Uhr)“.
  - `calendar()` Z. 33
  - `hours_berlin(day)` Z. 38 – Handelszeit in deutscher Zeit, z. B. „15:30–22:00 Uhr“ (Sommer-/Winterzeit berücksichtigt).
- `venue_of(symbol)` – Z. 69: Handelsplatz eines Kürzels (Yahoo-Schreibweise).
- `status(venue, now)` – Z. 80: (offen?, Text) – z. B. (True, „offen bis 17:30“) oder (False, „öffnet Mo 09:00“).
- `venues_for(symbols)` – Z. 102: Die Handelsplätze einer Werteliste – in fester Reihenfolge, ohne Doppelte.
- `summary(symbols, now)` – Z. 109: Für die Kopfzeile: [(Name, offen?, „offen bis 17:30“), …].

## `traid/factory.py` (129 Zeilen)
Baut Broker, Datenquelle, Strategie und Engine aus der Konfiguration.
- `make_calendar(cfg)` – Z. 20
- `make_sim_broker(cfg, calendar)` – Z. 24
- `make_broker(cfg, calendar)` – Z. 36
- `make_data(cfg, calendar, source)` – Z. 65
- `open_store(path)` – Z. 95
- `load_backtest_bars(cfg, calendar, data, now)` – Z. 100: Lädt Kurse für den Backtest. Liefert (bars, data_hash, warnungen).

## `traid/fees.py` (134 Zeilen)
Gebührenprofile, Spread/Slippage und Finanzierungskosten.
- Konstanten: `FEE_PROFILES` (Z. 43)
- **class `FeeProfile`** – Z. 16
  - `fee(notional)` Z. 27 – Gebühr für eine Ausführung mit dem Kurswert ``notional``.
- `get_fee_profile(key)` – Z. 70
- **class `ExecutionModel`** – Z. 78: Modellierter Preisnachteil je Ausführung (Fahrplan S. 11: 0,03 % + 0,02 %).
  - `exec_price(is_buy, ref_price, bid, ask)` Z. 83
- **class `FinancingModel`** – Z. 94: Kosten für Hebel (Sollzinsen) und Leerverkauf (Leihgebühr).
  - `daily_cost(cash, short_value, days)` Z. 102
- `affordable_notional(cash, fee_profile, sell_reserve)` – Z. 114: Größter Kurswert, der inkl. Kaufgebühr (und Verkaufsreserve) bezahlbar ist.

## `traid/keepawake.py` (23 Zeilen)
Verhindert den Windows-Ruhezustand, solange TRAID handelt.
- Konstanten: `ES_SYSTEM_REQUIRED` (Z. 12)
- `keep_awake()` – Z. 15: Setzt den Leerlauf-Zeitgeber für den Ruhezustand zurück. True = Windows hat die Anfrage angenommen.

## `traid/levelswitch.py` (200 Zeilen)
Stufe wechseln, ohne alles zu verkaufen (Version 4.1).
- Konstanten: `ZERO` (Z. 18)
- `level_title(key)` – Z. 21: „Clever“ für den Schlüssel ``clever`` – „Eigene Auswahl“ ohne passende Stufe.
- `current_level(cfg)` – Z. 26
- `with_level(cfg, key)` – Z. 30: Kopie der Einstellungen mit der Stufe ``key`` – alles andere (Broker, Benachrichtigungen …) bleibt.
- `level_symbols(cfg, key)` – Z. 37: Werte, mit denen die Stufe ``key`` bei diesem Konto (Broker) handelt.
- **class `Item`** – Z. 43
- **class `SwitchPlan`** – Z. 52
  - `title()` Z. 65
  - `same()` Z. 69
  - `_goal()` Z. 73
  - `sell_value()` Z. 77
  - `sell_pnl()` Z. 81
  - `_names(items, with_value, closing)` Z. 84
  - `lines()` Z. 91 – Die Vorschau als Sätze: (Art, Text). Art: keep | sell | new | drop | manual | info.
  - `as_dict()` Z. 127
- `plan_switch(cfg, key, snap, auto_symbols, name_of, running)` – Z. 139: Was passiert mit dem jetzigen Bestand, wenn das Konto auf die Stufe ``key`` wechselt?
- `plan_for(cfg, new_cfg, snap, auto_symbols, name_of, running)` – Z. 154: Wie :func:`plan_switch`, aber für beliebige neue Einstellungen – z. B. eigene Häkchen „was der Autopilot kaufen darf“ (Version 4.2). Passt die Auswahl genau zu einer Stufe, heißt der Plan wie diese Stufe.
- `leftover_candidates(store, cfg)` – Z. 188: Broker-Konto vor dem Start (ohne Verbindung): Werte, die TRAID selbst gekauft hat und die nicht (mehr) zu den eingestellten Werten gehören – die verkauft der Lauf zum nächsten Handelszeitpunkt. Für die ECHTGELD-Bestät…

## `traid/logsetup.py` (34 Zeilen)
Protokollierung: rotierende Logdatei im Datenordner (begrenzte Größe).
- `setup_logging(level)` – Z. 19: Richtet die Logdatei für den aktuellen Datenordner ein – erneuter Aufruf nach einem Kontowechsel schreibt ab dann in die Datei des neuen Kontos.

## `traid/market_calendar.py` (182 Zeilen)
Handelskalender für Xetra, NYSE/Nasdaq und 24/7-Märkte (Krypto).
- Konstanten: `MARKETS` (Z. 161)
- `easter_sunday(year)` – Z. 15: Gaußsche Osterformel (gregorianisch, anonymer Algorithmus).
- `_nth_weekday(year, month, weekday, n)` – Z. 31
- `_last_weekday(year, month, weekday)` – Z. 37
- `_observed(day)` – Z. 43
- `xetra_holidays(year)` – Z. 52
- `nyse_holidays(year)` – Z. 67
- **class `MarketCalendar`** – Z. 87
  - `zone()` Z. 97
  - `local(ts)` Z. 100
  - `session_date(ts)` Z. 105
  - `is_holiday(day)` Z. 108
  - `is_trading_day(day)` Z. 117
  - `session_bounds(day)` Z. 122
  - `is_open(ts)` Z. 130
  - `minutes_to_close(ts)` Z. 139 – Minuten bis Handelsschluss der laufenden Sitzung (None = geschlossen/24/7).
  - `next_open(ts)` Z. 146
- `get_calendar(key, extra_holidays)` – Z. 168
- `trades_around_the_clock(symbol)` – Z. 179: Krypto (z. B. BTC-EUR, ETH-USD) wird rund um die Uhr gehandelt – unabhängig von Börsenzeiten.

## `traid/metrics.py` (165 Zeilen)
Kennzahlen: Rendite, Drawdown, Sharpe, Trefferquote.
- `max_drawdown(values)` – Z. 12
- `thin_curve(curve, limit, recent)` – Z. 22: Lange Depotkurven für die Anzeige ausdünnen, ohne den Anfang abzuschneiden (Version 4.0).
- `periods_per_year(curve)` – Z. 46
- `round_trips(fills)` – Z. 56: Realisierte Ergebnisse je geschlossener (Teil-)Position inkl. Gebühren (FIFO-frei, Durchschnittspreis).
- `compute_metrics(curve, fills, starting_cash, fees_paid, financing_paid)` – Z. 84
- `longest_drawdown_days(curve)` – Z. 133: Längste Zeit unter einem früheren Höchststand (Tage bis zum neuen Hoch bzw. bis heute).
- `monthly_returns(curve)` – Z. 149: Rendite je Kalendermonat (lokale Zeit) aus der Depotkurve: letzter Wert des Monats / letzter des Vormonats. Ein- und Auszahlungen sind in der Kurve nicht herausgerechnet – bei Sparplänen daher nur grob.

## `traid/models.py` (245 Zeilen)
Gemeinsame Datentypen für Kurse, Aufträge, Ausführungen und Konten.
- `utcnow()` – Z. 12
- **class `Mode`**(str, Enum) – Z. 16
  - `label()` Z. 23
  - `uses_real_money()` Z. 32
- **class `Side`**(str, Enum) – Z. 36
  - `sign()` Z. 41
- **class `OrderType`**(str, Enum) – Z. 45
- **class `TimeInForce`**(str, Enum) – Z. 52
- **class `OrderStatus`**(str, Enum) – Z. 57
  - `is_final()` Z. 67
- **class `Bar`** – Z. 73: Ein Kursbalken. ts = Beginn des Balkens (UTC).
  - `validate()` Z. 84
- **class `Quote`** – Z. 96
- **class `Order`** – Z. 105
  - `remaining()` Z. 127
  - `signed_remaining()` Z. 131
  - `describe()` Z. 134
- **class `Fill`** – Z. 143
  - `signed_qty()` Z. 155
  - `notional()` Z. 159
- **class `Position`** – Z. 164
  - `direction()` Z. 173
  - `market_value()` Z. 181
  - `unrealized_pnl()` Z. 186
- **class `AccountSnapshot`** – Z. 193
  - `gross_exposure()` Z. 210
  - `leverage()` Z. 214
  - `net_pnl()` Z. 220
  - `net_pnl_pct()` Z. 224
- **class `CorporateAction`** – Z. 231: Dividende (value = Betrag je Anteil) oder Split (value = Verhältnis, 2:1 -> 2).
- **class `Event`** – Z. 240

## `traid/money.py` (136 Zeilen)
Geldrechnung mit Decimal – niemals float für Beträge.
- Konstanten: `ZERO` (Z. 13), `ONE` (Z. 14), `CENT` (Z. 15), `PRICE_STEP` (Z. 16), `AVG_STEP` (Z. 17), `FRACTION_STEP` (Z. 18)
- `D(value)` – Z. 21: Wandelt int/str/float/Decimal sicher in Decimal um.
- `cents(value)` – Z. 54: Rundet kaufmännisch auf den Cent.
- `price(value)` – Z. 59
- `round_qty(qty, fractional, step)` – Z. 63: Rundet eine Stückzahl betragsmäßig ab (Richtung null).
- `plain(value)` – Z. 74: Entfernt überflüssige Nachkommanullen ohne Exponentenschreibweise (10 statt 1E+1).
- `sign(value)` – Z. 82
- `fmt_money(value, currency, signed)` – Z. 91: Deutsches Format: 1.234,56 €
- `fmt_pct(value, signed, digits)` – Z. 102
- `fmt_qty(value)` – Z. 111
- `fmt_price(value)` – Z. 118: Kurs im deutschen Format ohne Währung: 2 Nachkommastellen, bei Kleinstkursen (< 1) mehr – 1.058,80 / 0,4712.
- `fmt_factor(value, digits)` – Z. 129: Faktor wie Hebel im deutschen Format: 1,17×

## `traid/net.py` (98 Zeilen)
Kleiner HTTP-Client (urllib) mit Zeitlimit, begrenzten Wiederholungen und Retry-After.
- Konstanten: `USER_AGENT` (Z. 12)
- **class `HttpError`**(RuntimeError) – Z. 15
  - `__init__(status, message, body)` Z. 16
- **class `HttpResponse`** – Z. 23
  - `json()` Z. 28
- `urllib_transport(method, url, headers, body, timeout)` – Z. 37
- **class `HttpClient`** – Z. 46
  - `__init__(transport, timeout, retries, backoff, sleep)` Z. 47
  - `request(method, url, *, params, headers, json_body, retry)` Z. 55
  - `get_json(url, **kw)` Z. 97

## `traid/news.py` (233 Zeilen)
Nachrichten-Radar: Schlagzeilen aus dem Internet nach Schlagwörtern („Buzzwords“) durchsuchen.
- Konstanten: `UA` (Z. 29), `MAX_BYTES` (Z. 30), `ASSET_WORDS` (Z. 33), `DEFAULT_ALARM` (Z. 41), `DEFAULT_HYPE` (Z. 45), `DEFAULT_FEEDS` (Z. 48)
- `news_asset(symbol)` – Z. 56: Handelssymbol -> Kürzel im Radar (BTC-EUR/VBTC.DE -> BTC, Nasdaq-ETFs -> NDX).
- **class `Headline`** – Z. 69
  - `mood()` Z. 79
- `_words_regex(words)` – Z. 87
- `parse_feed(xml_bytes, source)` – Z. 95: RSS 2.0 oder Atom -> (Titel, Link, Zeit).
- **class `NewsRadar`** – Z. 125: Liest die Feeds (im Hintergrund), merkt sich die Schlagzeilen der letzten 3 Tage und bewertet je Wert.
  - `__init__(feeds, alarm_words, hype_words, extra_assets, opener, clock)` Z. 128
  - `_fetch(url)` Z. 145
  - `classify(title, link, source, ts)` Z. 152
  - `poll()` Z. 159 – Alle Feeds einmal abrufen. Liefert die NEUEN Schlagzeilen (bereits bekannte werden übersprungen).
  - `poll_async(callback)` Z. 194 – Im Hintergrund abrufen (blockiert den Handel nie). False = Abruf läuft schon.
  - `recent(hours, asset)` Z. 211
  - `summary(asset, hours)` Z. 217 – Meldungen, Alarm- und Hype-Treffer der letzten ``hours`` Stunden; „Häufung“ = Meldungen pro Stunde im Vergleich zum Schnitt der letzten 3 Tage.

## `traid/notify.py` (277 Zeilen)
Benachrichtigungen aufs Handy: ntfy.sh (ohne Konto), Telegram-Bot oder E-Mail.
- Konstanten: `TELEGRAM_TOKEN` (Z. 29), `EMAIL_PASSWORD` (Z. 30), `MAX_PER_HOUR` (Z. 31), `DEDUP_SECONDS` (Z. 32)
- `random_topic()` – Z. 35
- **class `Message`** – Z. 40
- **class `Channel`** – Z. 47
  - `send(msg)` Z. 50
- **class `NtfyChannel`**(Channel) – Z. 54
  - `__init__(server, topic, http)` Z. 57
  - `send(msg)` Z. 64
- **class `TelegramChannel`**(Channel) – Z. 71
  - `__init__(token, chat_id, http)` Z. 75
  - `send(msg)` Z. 84
  - `find_chats()` Z. 90 – Chats, die dem Bot zuletzt geschrieben haben: [(chat_id, Name)].
- **class `EmailChannel`**(Channel) – Z. 102: E-Mail über den SMTP-Server des eigenen Postfachs (verschlüsselt: STARTTLS auf 587 oder SSL auf 465).
  - `__init__(server, port, user, password, recipient, smtp_factory)` Z. 106
  - `send(msg)` Z. 118
- `make_channel(cfg, http)` – Z. 141
- **class `Notifier`** – Z. 153: Filtert Ereignisse und verschickt sie im Hintergrund.
  - `__init__(cfg, channel, start_thread, clock)` Z. 156
  - `active()` Z. 174
  - `message_for(ev)` Z. 178
  - `on_event(ev)` Z. 221
  - `push(msg)` Z. 232
  - `_worker()` Z. 251
  - `close()` Z. 263
- `send_test(cfg, http)` – Z. 268: Sofort eine Testnachricht senden (blockiert kurz, für den Knopf in den Einstellungen).

## `traid/phone_ntfy.py` (132 Zeilen)
Handy-Befehle über ntfy – ohne VPN, ohne offenen Port am Server.
- Konstanten: `POLL_SECONDS` (Z. 32), `WORDS` (Z. 34), `HELP` (Z. 43)
- `parse_command(text)` – Z. 47: Erstes Wort → Befehl. NOTAUS nur in Großbuchstaben (kein Versehen). None = kein Befehl.
- **class `NtfyCommands`** – Z. 58: Liest neue Nachrichten im ntfy-Thema (alle ``POLL_SECONDS``) und liefert Befehle; antwortet im selben Thema.
  - `__init__(cfg, http, clock)` Z. 61
  - `active()` Z. 71
  - `poll()` Z. 74 – [(Befehl oder None, Text)] aller neuen Nachrichten ohne Titel (= von dir, nicht von TRAID).
  - `reply(title, text, priority)` Z. 108 – Antwort im selben Thema – auch wenn Nachrichten stumm sind (du hast ja gefragt).
- `status_text(info)` – Z. 120: Kurzer Stand für eine Handy-Nachricht (aus ``webapp.status_dict``).

## `traid/pin.py` (107 Zeilen)
PIN-Schutz für alles, was echtes Geld betrifft.
- Konstanten: `ITERATIONS` (Z. 20), `MAX_TRIES` (Z. 21), `LOCK_SECONDS` (Z. 22), `MIN_LEN` (Z. 23)
- **class `PinError`**(ValueError) – Z. 26
- `_path(home)` – Z. 30
- `_load(home)` – Z. 37
- `_save(data, home)` – Z. 44
- `_hash(pin, salt, iterations)` – Z. 51
- `check_format(pin)` – Z. 55
- `has_pin(home)` – Z. 62
- `locked_for(home)` – Z. 66: Restliche Sperrzeit in Sekunden (0 = nicht gesperrt).
- `verify(pin, home)` – Z. 72: Prüft die PIN. Ohne gesetzte PIN ist alles erlaubt.
- `set_pin(new_pin, old_pin, home)` – Z. 92
- `clear_pin(old_pin, home)` – Z. 101

## `traid/portfolio.py` (186 Zeilen)
Konto mit Kassenbuch: Long, Short und Hebel (Margin).
- **class `Account`** – Z. 22
  - `__init__(starting_cash, currency)` Z. 23
  - `apply_fill(fill)` Z. 38 – Bucht eine Ausführung. Gibt den realisierten G/V dieser Ausführung zurück.
  - `charge(amount, kind)` Z. 83 – Belastet Zinsen/Leihgebühren (positiver Betrag = Kosten).
  - `deposit(amount)` Z. 94
  - `apply_split(symbol, ratio)` Z. 99 – Aktiensplit: 2:1 -> ratio=2. Wert bleibt gleich (Fahrplan Testfall E).
  - `credit_dividend(amount)` Z. 112 – Bereits berechnete Dividende buchen (Wiederherstellung aus dem Kassenbuch).
  - `apply_dividend(symbol, per_share)` Z. 118 – Dividende: Long bekommt sie gutgeschrieben, Short muss sie zahlen.
  - `mark(symbol, last_price, ts)` Z. 129
  - `position_qty(symbol)` Z. 136
  - `long_value()` Z. 141
  - `short_value()` Z. 145
  - `market_value()` Z. 149
  - `equity()` Z. 153
  - `gross_exposure()` Z. 157
  - `unrealized_pnl()` Z. 161
  - `buying_power(max_leverage)` Z. 164
  - `snapshot(max_leverage, ts, source)` Z. 170

## `traid/priceguard.py` (66 Zeilen)
Kursprüfung: Schutz vor Datenfehlern der Kursquelle.
- Konstanten: `MIN_FACTOR` (Z. 19), `TYPICAL_MULT` (Z. 21), `WINDOW` (Z. 22)
- `_typical_move(closes)` – Z. 25
- `limit_for(closes)` – Z. 30: Größte noch plausible Bewegung (Logarithmus) gegenüber dem letzten Schlusskurs – None = zu wenig Geschichte.
- `plausible(price, closes)` – Z. 38: Passt ``price`` zur bisherigen Kursgeschichte (``closes``, geprüfte Schlusskurse)?
- **class `PriceGuard`** – Z. 49: Hält verdächtige Tageskerzen je Wert zurück, bis der nächste Kurs sie bestätigt oder widerlegt.
  - `__init__()` Z. 52
  - `check(symbol, close, closes)` Z. 55 – ``ok`` (normal), ``confirm`` (neues Niveau bestätigt – gilt jetzt) oder ``hold`` (zurückhalten).

## `traid/report.py` (346 Zeilen)
Tagesberichte und Lernjournal: was ist passiert, was lief schief, was lief gut, was lernt TRAID daraus.
- Konstanten: `REJECT_TIPS` (Z. 23), `SLIPPAGE_WARN` (Z. 39)
- **class `Finding`** – Z. 43
  - `icon()` Z. 50 – Kennwort statt Emoji: „Fehler“, „Achtung“, „Info“, „OK“ – lesbar auch ohne Farbe.
- `reports_dir(run_id)` – Z. 55
- `_bounds(day, tz)` – Z. 62
- `_local(ts, tz)` – Z. 68
- `_classify_reject(reason)` – Z. 74
- `analyze_day(store, run_id, day, cfg, snapshot, learning, tz)` – Z. 81: Sammelt alle Fakten eines Tages und leitet Auffälligkeiten mit Tipps ab.
- `recurring(journal, days)` – Z. 221: Probleme, die in mehreren der letzten Berichte auftauchen.
- `render_markdown(a, journal)` – Z. 231
- `render_tax_lines(tax, year, ccy)` – Z. 284: Abschnitt 'Steuern (Schätzung)' für Berichte.
- `load_journal(run_id)` – Z. 313
- `write_report(store, run_id, day, cfg, snapshot, learning, tz)` – Z. 326
- `list_reports()` – Z. 345

## `traid/report_period.py` (400 Zeilen)
Wochen- und Monatsberichte als HTML (mit Grafik, Monatsrenditen, Käufen/Verkäufen, Steuer-Schätzung).
- Konstanten: `MONTHS` (Z. 19), `TEMPLATE` (Z. 316)
- `week_bounds(day)` – Z. 23
- `month_bounds(day)` – Z. 28
- `_utc(day, tz)` – Z. 34
- `period_return(e0, e1, flow)` – Z. 38: Rendite nach Modified Dietz (Ein-/Auszahlungen zur Hälfte gewichtet).
- `_flows(ledger, start, end)` – Z. 46
- `monthly_returns(curve, ledger, starting, tz)` – Z. 56: [(Jahr, Monat, Rendite)] für alle Monate mit Depotwerten.
- `max_drawdown(values)` – Z. 78
- `analyze_period(store, run_id, cfg, kind, day, snapshot, tz)` – Z. 88
- `_svg_line(points, ccy, tz, width, height)` – Z. 141: Einzelne Linie (Depotwert) mit dezentem Raster, Achsenbeschriftung und Daten für den Hover.
- `_month_table(months)` – Z. 188
- `render_html(a)` – Z. 217
- `forward_verdict(live, sim)` – Z. 273: Abweichung echt gegen Simulation in Prozentpunkten und kurze Bewertung.
- `forward_html(a)` – Z. 283: Abschnitt „Vorwärtstest“ im Monatsbericht: echter Lauf gegen Simulation derselben Strategie im selben Monat.
- `write_period_report(store, run_id, cfg, kind, day, snapshot, tz, forward)` – Z. 301
- `list_period_reports()` – Z. 312

## `traid/risk.py` (313 Zeilen)
Risikoprüfung VOR jeder Order und laufende Überwachung.
- Konstanten: `REPEAT_LIMIT` (Z. 34), `REPEAT_WINDOW` (Z. 35), `PRICE_BAND` (Z. 38)
- **class `RiskDecision`** – Z. 22
  - `__bool__()` Z. 26
- `is_risk_reducing(pos_before, delta)` – Z. 41
- **class `RiskManager`** – Z. 50
  - `__init__(cfg, fee_profile, calendar, allow_short, allow_fractional, min_order_value, sell_fee_re…)` Z. 51
  - `locked()` Z. 85
  - `lock(kind, reason)` Z. 88
  - `adjust_for_cash_flow(amount)` Z. 92 – Ein-/Auszahlungen sind kein Gewinn/Verlust: Bezugsgrößen mitverschieben.
  - `reset_lock()` Z. 99
  - `status()` Z. 104
  - `update(snap, now)` Z. 118 – Tageswechsel, Tagesverlust und Drawdown prüfen. Liefert neue Ereignisse.
  - `on_fill(symbol, pos_before, pos_after, now)` Z. 154
  - `_day_trades_last_5(today)` Z. 166
  - `reserved_cash(open_orders, prices, default_price)` Z. 176 – Für offene Kaufaufträge reserviertes Cash inkl. Kauf- und Verkaufsgebühr.
  - `check(order, ref_price, snap, open_orders, now, price_ts, count_order, prices)` Z. 190
  - `_recent_count(symbol, now)` Z. 306
- `open_order_list(orders)` – Z. 312

## `traid/server.py` (275 Zeilen)
Server-Betrieb: TRAID rund um die Uhr ohne Oberfläche (z. B. auf einem kostenlosen Cloud-Server).
- Konstanten: `PAUSE_FLAG` (Z. 31), `STOPPED_EXIT` (Z. 32)
- `pause_flag()` – Z. 35
- `set_paused(paused, why)` – Z. 39
- `kill_files(engine)` – Z. 50
- `_account()` – Z. 54
- `_remember(engine)` – Z. 62: Stand für die Kontenauswahl merken (Wert, Gewinn) – wie das Fenster beim Schließen.
- `phone_address(port, token)` – Z. 75: Mögliche Adressen der Handy-Seite: Tailscale-Name/-IP (falls vorhanden) und Netzwerk-IP.
- `start_phone_page(engine, cfg, args, commands)` – Z. 96: Handy-Seite starten (Zugangscode bei Bedarf erzeugen und in den Einstellungen speichern).
- `_resume_hint()` – Z. 147
- `_handle(cmd, engine, cfg, reply, where)` – Z. 154: Befehl von der Handy-Seite oder aus ntfy ausführen. ``reply(titel, text)`` antwortet (nur ntfy).
- `_ntfy_listener(cfg, commands, stop)` – Z. 203: Hintergrund: neue Nachrichten im ntfy-Thema lesen und als Befehle einreihen.
- `serve(engine, cfg, args)` – Z. 228: Rechenkern im Hintergrund, Handy-Befehle und Konto-Stand im Vordergrund – bis SIGTERM/SIGINT. Rückgabe 0, nach einem Not-Aus ``STOPPED_EXIT`` (Dienst nicht neu starten).

## `traid/storage.py` (523 Zeilen)
SQLite-Speicher: Läufe, Aufträge, Ausführungen, Kassenbuch, Equity, Ereignisse, Kurse.
- Konstanten: `SCHEMA_VERSION` (Z. 21), `MIGRATIONS` (Z. 24), `SCHEMA` (Z. 28)
- `_ts(value)` – Z. 131
- `_parse_ts(text)` – Z. 137
- `_opt(value)` – Z. 141
- **class `Store`** – Z. 145: Thread-sicherer SQLite-Zugriff (eine Verbindung, ein Lock).
  - `__init__(path)` Z. 148
  - `_migrate()` Z. 162
  - `schema_version()` Z. 189
  - `close()` Z. 193
  - `backup(target)` Z. 197 – Online-Backup (sicher auch bei offenem WAL).
  - `integrity_ok()` Z. 209
  - `create_run(*, mode, broker, data_provider, strategy, config, config_hash, starting_cash, currency,…)` Z. 214
  - `finish_run(run_id, status, ts, result)` Z. 237
  - `set_run_status(run_id, status)` Z. 242
  - `list_runs(limit)` Z. 246
  - `get_run(run_id)` Z. 258
  - `add_event(run_id, event)` Z. 263
  - `events(run_id, limit, level)` Z. 270
  - `upsert_order(run_id, order)` Z. 287
  - `orders(run_id, limit)` Z. 303
  - `_row_to_order(r)` Z. 310
  - `record_fill(run_id, fill, realized_pnl)` Z. 324 – Schreibt Ausführung + Kassenbuch atomar. False = war schon gebucht.
  - `has_fill(run_id, fill_id)` Z. 352
  - `fills(run_id, limit)` Z. 356
  - `auto_traded_symbols(run_id, mode, broker)` Z. 367 – Werte, die TRAID selbst gehandelt hat (Strategie, Schutz, Umschichtung – nicht „Handel von Hand“), in einem Lauf oder über alle Läufe eines Brokers und einer Konto-Art. Grundlage für den Stufenwechsel (Version 4.1): n…
  - `fills_for_account(mode, broker)` Z. 382 – Alle eigenen Ausführungen über alle Läufe mit diesem Broker und dieser Konto-Art (für eigene Bestände).
  - `fill_rows(run_id)` Z. 391
  - `add_ledger(run_id, ts, kind, amount, ref, note)` Z. 396
  - `ledger(run_id)` Z. 403
  - `ledger_balance(run_id)` Z. 407
  - `add_equity(run_id, ts, equity, cash, gross, realized, unrealized)` Z. 414
  - `add_equity_many(run_id, rows)` Z. 422
  - `equity_curve(run_id)` Z. 436
  - `save_bars(bars, interval, source)` Z. 441
  - `load_bars(symbol, interval, start, end)` Z. 457
  - `fills_between(run_id, start, end)` Z. 474
  - `orders_between(run_id, start, end)` Z. 479
  - `events_between(run_id, start, end)` Z. 484
  - `equity_between(run_id, start, end)` Z. 489
  - `equity_before(run_id, ts)` Z. 494
  - `deposits(run_id, until)` Z. 499
  - `stats()` Z. 507
  - `set_checkpoint(run_id, key, value)` Z. 515
  - `get_checkpoint(run_id, key)` Z. 520

## `traid/summary.py` (161 Zeilen)
Zahlen und Sätze für Übersicht, Handy-Seite und Server – ohne Oberfläche (kein tkinter), damit TRAID auch auf einem Server ohne Bildschirm dieselben Angaben liefert wie im Fenster.
- `when_text(ts)` – Z. 13: „heute 08:20“, „gestern 08:20“ oder „07.06.2024“.
- `money_lines(snap, account, baseline)` – Z. 24: Die Sätze der Geld-Karte – getrennt von der Oberfläche, damit sie testbar sind.
- `holding_lines(snap, rows)` – Z. 52: Je gehaltenem Wert: Name, Börse, gekauft für, jetzt wert, plus/minus – plus Bargeld und Geliehenes.
- `event_sentences(snap, limit, absolute)` – Z. 76: Letzte Käufe/Verkäufe als ganze Sätze: („heute 08:20“, „Bitcoin für 3.523,37 € verkauft“). absolute=True: „04.12. 08:20“ (für Seiten, die später gelesen werden, z. B. die GitHub-Statusseite).
- `sleeve_line(snap, cfg)` – Z. 89: Bausteine (z. B. Clever 3.0): wie viel gerade in welchem Teil eingesetzt ist – „Maximal-Regel 3.120 € eingesetzt (Rahmen 30 %) · Nur sehr sicher 6.540 € angelegt (Rahmen 70 %)“. Short-Wetten zählen mit ihrem Betrag (n…
- `holding_rows(snap, quotes)` – Z. 111: Zeilen für die Werte-Tabelle aus dem Engine-Zustand – mit Anzeige-Kursen, wenn die frischer sind.

## `traid/tax.py` (309 Zeilen)
Steuer-Schätzung nach deutschem Recht (Privatperson, Abgeltungsteuer) – KEINE Steuerberatung.
- Konstanten: `AKTIENFONDS` (Z. 33), `FONDS` (Z. 37), `PRIVAT_23` (Z. 38), `KIND_TEXT` (Z. 40)
- `classify(symbol, custom)` – Z. 44: aktie | aktienfonds | fonds | privat
- **class `Lot`** – Z. 59
- **class `YearTax`** – Z. 66
  - `steuer()` Z. 89 – Abgeltungsteuer + Soli (+ Kirchensteuer).
  - `gesamt()` Z. 94 – Alle geschätzten Steuern des Jahres (Abgeltungsteuer + Krypto/Gold kurzfristig).
  - `ertrag_vor_steuer()` Z. 99 – Realisierte Erträge im Jahr (inkl. steuerfreier Teile, ohne Verlustvorträge).
- **class `TaxResult`** – Z. 106
  - `year(y)` Z. 112
  - `total()` Z. 116
- `_rates(church_rate)` – Z. 120: (KapESt-Satz, Soli auf KapESt, KiSt auf KapESt). Mit Kirchensteuer: KapESt = e / (4 + k).
- **class `TaxCalculator`** – Z. 127
  - `__init__(allowance, church_rate, partial_exemption, custom_kinds, personal_rate)` Z. 131
  - `_exempt(kind)` Z. 140
  - `compute(fills, ledger, last_prices, now)` Z. 143 – fills: Zeilen aus ``Store.fill_rows``; ledger: Zeilen aus ``Store.ledger``.
  - `_book(add, ts, kind, gain, bought, short)` Z. 266
  - `_settle(t)` Z. 281 – Verlustverrechnung, Pauschbetrag und Steuer für ein Jahr.
- `from_config(cfg)` – Z. 301
- `tax_for_run(store, run_id, cfg, last_prices, now)` – Z. 308

## `traid/tick.py` (322 Zeilen)
Tagesbetrieb: TRAID wacht kurz auf, handelt einmal und schläft wieder – ohne eigenen Server.
- Konstanten: `STATE_FILE` (Z. 28), `REPEAT_HOURS` (Z. 29), `MAX_MESSAGES` (Z. 30), `ACTIONS` (Z. 33), `REPLIES` (Z. 40)
- `parse_action(text)` – Z. 49: Erstes Wort eines Kommentars → Befehl („Pause bitte!“ → pause). None = unbekannt.
- `_state_path()` – Z. 55
- `load_state()` – Z. 59
- `save_state(state)` – Z. 67
- **class `Collector`** – Z. 73: Ereignisse eines Laufs sammeln: Konsole, Nachrichten fürs Handy, Hinweise für die Statusseite.
  - `__init__(cfg, printer)` Z. 76
  - `__call__(ev)` Z. 85
  - `send(state, muted, now)` Z. 98 – Nachrichten synchron senden (der Lauf endet gleich), Wiederholungen aus früheren Läufen auslassen.
- `_age_hours(stamp, now)` – Z. 120
- `apply_action(action, state, cfg)` – Z. 127: Befehl dauerhaft merken (Pause im Zustand, Stummschalten in den Einstellungen des Kontos).
- `status_markdown(cfg, snap, account, *, paused, notes, now, github, ok)` – Z. 141: Statusseite für das Handy (Markdown – z. B. Startseite eines privaten GitHub-Projekts).
- `_notify_text(cfg)` – Z. 195
- `_cell(text)` – Z. 204
- `_stage_name(cfg)` – Z. 208
- `run_tick(args)` – Z. 217: Ein Durchgang – Rückgabe 0 auch bei Kursproblemen (Stand und Zustand werden trotzdem gespeichert).

## `traid/timetravel.py` (415 Zeilen)
Zeitreise: TRAID ab einem frei gewählten Tag der Vergangenheit im Zeitraffer laufen lassen – zum Zuschauen.
- Konstanten: `UTC` (Z. 30), `TICKS` (Z. 32), `SPEEDS` (Z. 34), `DEFAULT_SPEED` (Z. 36)
- **class `Realism`** – Z. 39: „Wie im echten Leben“: kleine Zufallsabweichungen, damit jeder Durchlauf etwas anders endet.
  - `__init__(seed)` Z. 52
  - `_rng(*parts)` Z. 56
  - `_path(symbol, bar)` Z. 59
  - `at(symbol, bar, frac)` Z. 84 – (Kurs, bisheriges Hoch, bisheriges Tief) zum Anteil ``frac`` der Handelszeit.
  - `tick_times(day)` Z. 92
- **class `RandomExecution`** – Z. 101: Ausführungspreis mit schwankender Spanne und schwankendem Kursrutsch (gleiche Schnittstelle wie ``ExecutionModel``).
  - `__init__(base, seed)` Z. 105
  - `exec_price(is_buy, ref_price, bid, ask)` Z. 110
- `apply_preset(cfg, key)` – Z. 116: Risikostufe (Schnellwahl) auf eine Kopie der Einstellungen anwenden.
- **class `TimeTravel`** – Z. 123: Ein Zeitreise-Lauf in einem eigenen Thread. Die Oberfläche liest ``snapshot()`` und ``status()``.
  - `__init__(cfg, start, end, cash, seconds_per_day, data, now, realistic, seed)` Z. 126
  - `start()` Z. 168
  - `pause()` Z. 172
  - `resume()` Z. 177
  - `stop()` Z. 182
  - `set_speed(seconds_per_day)` Z. 186
  - `running()` Z. 190
  - `wait(timeout)` Z. 193
  - `hold()` Z. 198 – Für die Anzeige: solange der Block läuft, rechnet die Zeitreise nicht weiter (höchstens ~1 Sekunde).
  - `_make_room(span)` Z. 206 – Zwischen zwei Abfragen: der Oberfläche Luft lassen. Bei Tempo „Maximum“ alle ~40 ms eine kurze Pause, und wenn die Anzeige gerade zeichnet, warten, bis sie fertig ist (höchstens 1 Sekunde).
  - `snapshot()` Z. 219
  - `display_time()` Z. 222 – Simulierte Uhrzeit – zwischen zwei Abfragen gleichmäßig weiterlaufend (für eine ruhig tickende Uhr).
  - `progress()` Z. 229
  - `_prepare()` Z. 235
  - `tick_times(day)` Z. 277 – Die fünf Abfragen des Tages – mit „wie im echten Leben“ leicht verschoben.
  - `_sleep(seconds)` Z. 283
  - `_run()` Z. 291
  - `_track_drawdown(engine)` Z. 353
  - `result_text()` Z. 361 – Ergebnis in einem Satz (für Hinweis und Ergebniszeile).
  - `_on_event(ev)` Z. 375
  - `_update_benchmark(now)` Z. 383 – Vergleich „einfach halten“: Startgeld am ersten Tag gleich verteilt auf alle Werte, dann liegen lassen.
  - `_finish(stopped)` Z. 398

## `traid/updates.py` (82 Zeilen)
Update-Prüfung über die öffentlichen GitHub-Releases (ohne Konto, ohne persönliche Daten).
- Konstanten: `REPO` (Z. 18), `API` (Z. 19), `RELEASES_PAGE` (Z. 20), `CHECK_EVERY` (Z. 21)
- **class `UpdateInfo`** – Z. 25
- `parse_version(text)` – Z. 32
- `is_newer(remote, local)` – Z. 37
- `fetch_latest(http)` – Z. 41: Neueste veröffentlichte Version oder None (noch kein Release).
- `check(home, http, force, now)` – Z. 58: (neuere Version oder None, Meldung). Ohne ``force`` höchstens einmal pro Tag.

## `traid/webapp.py` (269 Zeilen)
Handy-Webseite im Heimnetz: Mini-Übersicht, Benachrichtigungen an/aus, Autopilot anhalten/fortsetzen.
- Konstanten: `BASE_PORT` (Z. 28), `COMMANDS` (Z. 29), `PAGE` (Z. 53)
- `new_token()` – Z. 32
- `local_ip()` – Z. 36: Adresse des PCs im Heimnetz (es wird nichts gesendet – nur die passende Netzwerkkarte bestimmt).
- `default_port(account_id)` – Z. 46
- **class `_Server`**(ThreadingHTTPServer) – Z. 117: Unter Windows exklusiv binden: sonst dürfte ein zweites Programm (oder Konto) denselben Port belegen und Anfragen abfangen (SO_REUSEADDR verhält sich dort anders als unter Linux).
  - `server_bind()` Z. 123
- **class `MobileServer`** – Z. 129: Kleiner Webserver für die Handy-Seite. ``status_fn()`` liefert ein JSON-fähiges dict, ``command_fn(cmd)`` (ok, Meldung) – beide werden aus dem Server-Thread aufgerufen.
  - `__init__(port, token, status_fn, command_fn, host)` Z. 133
  - `running()` Z. 142
  - `url()` Z. 145
  - `start()` Z. 148
  - `stop()` Z. 227
- `status_dict(cfg, snap, account, baseline, quotes, where)` – Z. 234: Daten für die Handy-Seite – aus dem Fenster wie vom Server (ohne Oberfläche, nur lesen).
- `build_status(app)` – Z. 265: Daten für die Handy-Seite aus dem Hauptfenster (nur lesen – thread-sicher über den Snapshot).
