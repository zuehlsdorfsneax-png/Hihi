---
tags: [architektur, engine, handel]
---
# Engine (traid/engine.py, `TradingEngine`)

Zurück: [[start]] · Risiko: [[architektur/risiko]] · Speicher: [[architektur/datenbank]] · Codekarte: [[codekarte/kern]]

Ein Rechenkern für Backtest, Live-Simulation, Demokonto, Echtgeld, Zeitreise, Vergleich, Tagesbetrieb, Server.
Größte Datei (~2700 Zeilen). Vor Änderungen die betroffene Methode in der Codekarte suchen.

## Lauf (Run) und Zustand
- `start_run()` legt einen Lauf in der DB an (Kassenbuch mit Startkapital), `resume_run(run_id)` baut Positionen und
  Cash aus Ausführungen + Kassenbuch neu auf und prüft den Saldo (sonst Abbruch). Fortgesetzte Läufe starten PAUSIERT.
- Zustände `EngineState`: IDLE → RUNNING ⇄ PAUSED → STOPPED. Befehle thread-sicher über `_send`:
  `pause/resume/stop(flatten, resumable)/kill/manual`.
- `warmup()`: Historie je Symbol laden, Strategie ohne Handel durchspielen, `_restore_after_resume` (Strategie-Zustand
  nur bei gleichem `strategy_key`, Risikosperre, Höchststände), danach **Startaufstellung**: aktuelle Ziele als
  `_pending_signals` (zum nächsten handelbaren Kurs).
- Checkpoints in der DB: `strategy_state`, `strategy_key`, `savings_budget`, `risk_lock`, `start_price:<sym>`,
  `ca:<sym>` (Dividenden/Splits), `tick_report_day`, Budget-Deckel-Ergebnis `budget:<mode>:<broker>`.

## Ein Abfragezyklus `live_tick()` (Reihenfolge wichtig)
1. Kurse je Symbol (`data.history/recent`, `latest_quote`), Plausibilität (`_price_plausible`, PriceGuard),
   `last_prices`; neue fertige Balken sammeln. Alle Symbole ohne Kurs → `DataError`.
2. Kurse für Werte außerhalb der Stufe (`_update_extra_prices`, seit 4.1, nie in die Strategie-Historie).
3. Dividenden/Splits (`_process_corporate_actions`; Split → Historie neu laden `_rewarm`).
4. Simulator: offene Aufträge gegen aktuelle Kurse (`_sim_fill_at_prices`), `_after_prices` (Fills einsammeln,
   Zinsen/Leihgebühren, Risiko-Überwachung, Stop-Loss, Gewinnsicherung, Abgleich).
5. **1b Stufenwechsel:** `_unwind_leftovers` verkauft Altbestand zuerst; solange solche Aufträge offen sind, warten
   Käufe ([[architektur/stufenwechsel]]).
6. Wartende Signale (`_pending_signals`) zur Börsenöffnung ausführen (Käufe warten bei altem Kurs).
7. Neue Balken → Strategie (`_strategy_step`) → `_apply_decided` (verkleinernde Signale zuerst).
8. Daytrading-Schutz, sofortige Simulator-Ausführung, `_record_equity`, `_persist_state`, `_check_alerts`,
   Warnungen zu alten Kursen.

## Vom Signal zum Auftrag
`Signal(target, reason, weight, safe)` (traid/strategies/base.py): target +1 voll long, −1 voll short, 0 raus,
None unverändert; weight = Anteil am Depot.
`_apply_signal` (Short erlaubt?, Gewinnsicherung `_protect`, Steuer-Haltefrist `_tax_hold`, Stop-Loss-Sperre,
Daytrading) → `_rebalance` (Umschicht-Schwelle `rebalance_threshold`, Nachrichten-Sperre, Mindestmenge, Short nie
aufstocken, Drehung in zwei Schritten) → `_target_qty` (Depotwert × weight × risk_share × Hebel × |target|, Cash-
und Gebührenreserve, Budget-Deckel) → `_split_by_order_limit` (Höchstbetrag je Auftrag, max. 4 Teile) → `_submit`
(Zustand, Sperre, `risk.check`, `broker.submit_order`, Ereignis „Auftrag …“).
Auftrags-Tags: `strategie:<key>`, `schutz`, `umstellung` (Stufenwechsel), `flatten`, `stop_loss`, `liquidation`,
`manuell` (Handel von Hand). Tags entscheiden u. a., was als „von TRAID gekauft“ gilt.

## Handel von Hand `_do_manual` (über `submit_manual` / `Controller.manual_order`)
Erlaubt bei RUNNING **und PAUSED** (seit 4.2; Pause = der Autopilot handelt nicht), nicht nach Not-Aus (STOPPED).
`_submit` lässt Tag `manuell` bei PAUSED durch. Krypto-Symbol → `_always_open`/`risk.always_open_symbols` (rund um die
Uhr, auch im Xetra-Depot). Neuer Wert außerhalb `self.symbols` → `_extra` (bekommt Kurse). Bruchstücke bei
Kauf/Verkauf und bei Krypto-Short/Zurückkaufen. Aktien außerhalb der Börsenzeit lehnt die Risikoprüfung ab.

## Ausführungen
`_collect_fills`: Broker-Updates speichern; mit Budget-Deckel fremde Ausführungen ignorieren; je Fill `_seen_pos`
aktualisieren, Altbestand verringern, `store.record_fill` (Kassenbuch atomar), `risk.on_fill`, Budget-Konto,
Ereignis „Ausgeführt: …“ mit Daten (`symbol, side, kind, qty, price, fee, realized, ccy`) für Hinweise/Handy.

## Positionen
- `_seen_pos`: TRAIDs Sicht. Simulator = alle Positionen. Broker mit Budget-Deckel (`_own_only`) = nur eigene.
- `_own_view(snap)`: mit Budget-Deckel nur TRAIDs Anteil (für Anzeige, Berichte, Grenzen).
- `_extra`: gehaltene Werte außerhalb `self.symbols` (bekommen Kurse); `_leftover`: davon zu verkaufen (seit 4.1).

## Snapshot für Oberflächen `_publish()` → `EngineSnapshot`
Felder: `ts state mode run_id account(AccountSnapshot) open_orders recent_fills equity_curve(ausgedünnt 5000)
last_prices signals risk market_open max_leverage strategy_info history names pending interval strategy_key
strategy_label choices shadow protection protection_limit ticks leftover`.

## Weitere Bausteine in der Engine
Gewinnsicherung TIPP (`protection_factor`), Selbstkontrolle (`self_check_active`, halbe Größe unter 200-Tage-Schnitt),
Sparplan (`_maybe_savings`), Tagesbericht (`_maybe_daily_report`), Stimmung (`_refresh_sentiment`), Nachrichten-Radar
(`_news_tick`), Alarme (`_check_alerts`, nicht in Backtest/Zeitreise/Vergleich: `reports_enabled`), Not-Aus-Datei,
Fehlerpause nach 5 Fehlern mit Selbst-Fortsetzung, Ruhezustand verhindern (`keep_awake`), Backtest `run_backtest`
(Endverkauf zur Bewertung, deterministisch).
