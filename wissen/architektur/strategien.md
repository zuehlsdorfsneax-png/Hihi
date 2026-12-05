---
tags: [architektur, strategien]
---
# Strategien (traid/strategies/)

Zurück: [[start]] · Stufen: [[architektur/stufen]] · Engine: [[architektur/engine]] · Codekarte: [[codekarte/strategien]]

## Schnittstelle (base.py)
`Strategy.on_bar(ctx, bars) -> Signal`; sieht nur abgeschlossene Balken (kein Blick in die Zukunft).
`StrategyContext(symbol, now, position_qty, allow_short, warmup, state, universe, bars_per_year)`; `universe` = alle
Kursverläufe (für Portfolio-Regeln wie Rotation). `warmup_bars`, `export_state/import_state` (über Neustarts),
`signal_for(symbol)` (Startaufstellung nach Neustart), `describe()`, Parameter über `params_spec` (`Param`).
`Signal(target, reason, weight=None, safe=False)`.

## Register (`strategies.available()`, `create_strategy(name, params)`)
Im Autopilot benutzt: `autopilot` (auto.py: wählt laufend zwischen Kandidaten mit Schatten-Depots, Wechsel-Schwelle
`margin_adj`, Profil 0–2), `supertrend` (Maximal/Krypto), `bausteine` (sleeves.py).
Experten/Backtest: `ensemble trend_multi trend_filter momentum_rotation trend_sma mean_reversion breakout rsi
logit_ml gbm_trend dual_momentum accel_momentum haa turtle macd_trend rsi2 tsmom lev_trend buy_hold cash manual`.
`manual` = nur Handel von Hand. Viele sind gemessen und **nicht** übernommen (README Abschnitte 2b, 2d, „Neu in …“).

## Regeln für Änderungen
- Nur übernehmen, wenn mit `research/` gemessen besser (Rendite **und** Rückgang, mehrere Zeiträume, Kosten inkl.).
- Zustand, der nicht aus Kursen neu berechenbar ist, über `export_state` sichern; Schlüssel `key` eindeutig halten
  (seit 4.1 lädt die Engine fremden Zustand nicht, Vergleich über `strategy_key`).
- Neue Strategie im Register eintragen (`traid/strategies/__init__.py`), Parameter mit Grenzen, Tests.
