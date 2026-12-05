---
tags: [codekarte, generiert]
---
# Codekarte: Strategien (traid/strategies)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `traid/strategies/__init__.py` (36 Zeilen)
Strategie-Register.
- Konstanten: `REGISTRY` (Z. 14)
- `available()` – Z. 23
- `create_strategy(name, params)` – Z. 28

## `traid/strategies/auto.py` (331 Zeilen)
Autopilot: wählt laufend selbst die passende Strategie – ohne Blick in die Zukunft.
- Konstanten: `PROFILES` (Z. 23)
- `_candidates(profile, n_symbols, ml)` – Z. 26: (Kurzname, Strategie-Schlüssel, Parameter) je Risikoprofil.
- **class `AutoPilot`**(Strategy) – Z. 57
  - `__init__(**params)` Z. 73
  - `_ensure(n_symbols)` Z. 82
  - `warmup_bars()` Z. 105
  - `candidate_names()` Z. 110
  - `reset()` Z. 113
  - `_score(idx, bars_per_year, part)` Z. 118 – Bewertung im Fenster; part 1/2 = erste/zweite Hälfte (für die Konsistenzprüfung).
  - `_maybe_switch(ts, bars_per_year)` Z. 149
  - `effective_margin()` Z. 169
  - `_track_switches(key)` Z. 172 – Nach jedem abgeschlossenen Stichtag: hat sich der letzte Wechsel gelohnt?
  - `_learn()` Z. 187 – Wechselt der Autopilot oft daneben, wird er vorsichtiger – und umgekehrt.
  - `learning_summary()` Z. 198
  - `on_bar(ctx, bars)` Z. 211
  - `export_state()` Z. 261
  - `import_state(state)` Z. 269 – Nach einem Neustart: die zuletzt gewählte Strategie und die gelernte Wechsel-Schwelle übernehmen, statt sie aus einem anderen Startpunkt neu herzuleiten.
  - `signal_for(symbol)` Z. 294
  - `shadow_summary(bars_per_year)` Z. 303 – Je Kandidat: (Name, Rendite p. a., max. Einbruch, aktiv) im Bewertungsfenster.
  - `current_label()` Z. 320
  - `explain()` Z. 323

## `traid/strategies/base.py` (148 Zeilen)
Strategie-Schnittstelle.
- **class `StrategyContext`** – Z. 26
- **class `Signal`** – Z. 40
- **class `Param`** – Z. 50
- **class `Strategy`**(ABC) – Z. 60
  - `__init__(**params)` Z. 66
  - `warmup_bars()` Z. 81
  - `symbol_state(symbol)` Z. 84
  - `reset()` Z. 87
  - `on_bar(ctx, bars)` Z. 91 – Wird nach jedem abgeschlossenen Balken aufgerufen.
  - `export_state()` Z. 95 – Entscheidungen, die nicht aus der Kurshistorie neu berechnet werden können (z. B. die aktuelle Wahl des Autopiloten). None = nichts zu sichern.
  - `import_state(state)` Z. 100
  - `signal_for(symbol)` Z. 103 – Aktuelles Signal nach import_state (für die Startaufstellung nach einem Neustart).
  - `describe()` Z. 107
- `closes(bars, n)` – Z. 112
- `highs(bars, n)` – Z. 117
- `lows(bars, n)` – Z. 121
- `clamp_short(target, allow_short)` – Z. 125
- `realized_vol(bars, lookback, bars_per_year)` – Z. 129: Annualisierte Schwankung der letzten ``lookback`` Renditen.
- `period_key(ts, period)` – Z. 141: Schlüssel für Umschicht-Termine: 'month', 'week' oder 'day'.

## `traid/strategies/classic.py` (688 Zeilen)
Bekannte Handelsstrategien aus Praxis und Forschung – nachgebaut und an echten Kursen gemessen.
- Konstanten: `SAFE_HINTS` (Z. 29), `HAA_CANARY` (Z. 181), `HAA_BONDS` (Z. 182), `HAA_CASH` (Z. 183), `ENSEMBLES` (Z. 381)
- `_ema(x, span)` – Z. 32
- `_atr(bars, n)` – Z. 41
- `_adx(bars, n)` – Z. 49: Trendstärke ADX nach Wilder (0–100; unter ~20 = Seitwärtsmarkt). Gerechnet über die letzten 6·n Balken, damit der Wert nur von diesem Fenster abhängt (gleich im Test, in der Zeitreise und live).
- `_rsi(c, n)` – Z. 81
- `_is_safe(symbol)` – Z. 95
- **class `_MonthlyPortfolio`**(Strategy) – Z. 99: Gemeinsamer Rahmen: einmal im Monat Gewichte für alle Werte festlegen.
  - `weights(ctx, universe)` Z. 102
  - `on_bar(ctx, bars)` Z. 105
- **class `DualMomentum`**(_MonthlyPortfolio) – Z. 121
  - `warmup_bars()` Z. 132
  - `_score(bars)` Z. 135
  - `weights(ctx, universe)` Z. 142
- **class `AcceleratingMomentum`**(DualMomentum) – Z. 160
  - `warmup_bars()` Z. 168
  - `_score(bars)` Z. 171
- `_base_symbol(symbol)` – Z. 186
- `momentum_13612(bars)` – Z. 190: Keller-Momentum „13612U“: Durchschnitt der 1-, 3-, 6- und 12-Monats-Rendite (Kalendertage).
- **class `HybridAssetAllocation`**(_MonthlyPortfolio) – Z. 202
  - `warmup_bars()` Z. 215
  - `weights(ctx, universe)` Z. 218
- **class `Turtle`**(Strategy) – Z. 247
  - `warmup_bars()` Z. 259
  - `on_bar(ctx, bars)` Z. 262
- **class `MACDTrend`**(Strategy) – Z. 288
  - `warmup_bars()` Z. 300
  - `on_bar(ctx, bars)` Z. 303
- **class `ConnorsRSI2`**(Strategy) – Z. 316
  - `warmup_bars()` Z. 328
  - `on_bar(ctx, bars)` Z. 331
- `_st_step(st, prefix, b, atr, mult)` – Z. 347: Ein Schritt der Supertrend-Linie; Zustand unter ``prefix`` in ``st``. Liefert (Trend, oben, unten).
- `_close_days_ago(bars, days)` – Z. 365: Schlusskurs des letzten Balkens, der mindestens ``days`` Kalendertage zurückliegt (None = zu wenig Verlauf).
- **class `Supertrend`**(Strategy) – Z. 385
  - `needs_sentiment()` Z. 426
  - `needs_wiki()` Z. 431
  - `_two_lines()` Z. 434
  - `warmup_bars()` Z. 438
  - `_has_entry_filter()` Z. 447
  - `_entry_filter(ctx, bars, target, why)` Z. 450 – Filter für den Einstieg in einen Aufwärtstrend. Gilt nur für den Neukauf: Wer schon long ist, bleibt es bis zum Bruch der Linie (auch nach einem Neustart – dann zählt die gehaltene Position).
  - `on_bar(ctx, bars)` Z. 475
  - `_sentiment(ctx, bars, trend, target, why)` Z. 542 – Internet-Stimmung (Angst-und-Gier-Index) und Aufmerksamkeit (Wikipedia-Aufrufe) – nur für Krypto. Fehlen Werte (kein Netz), bleibt das Trend-Signal unverändert.
  - `_scaled(ctx, bars, target, why)` Z. 584
- **class `TimeSeriesMomentum`**(Strategy) – Z. 613
  - `warmup_bars()` Z. 628
  - `on_bar(ctx, bars)` Z. 631
- **class `LeveragedTrend`**(Strategy) – Z. 659
  - `warmup_bars()` Z. 672
  - `on_bar(ctx, bars)` Z. 675

## `traid/strategies/gbm.py` (112 Zeilen)
KI-Kandidat: Gradient Boosting (Entscheidungsbaum-Ensemble) mit rollierendem Training.
- Konstanten: `LOOKBACK` (Z. 22)
- `_rolling(x, k, fn)` – Z. 25
- `gbm_features(c)` – Z. 33: Merkmale je Zeitpunkt t (nur Daten bis t). Die ersten 252 Zeilen sind unvollständig (NaN).
- **class `GradientBoostingTrend`**(Strategy) – Z. 53
  - `__init__(**params)` Z. 66
  - `warmup_bars()` Z. 72
  - `on_bar(ctx, bars)` Z. 75

## `traid/strategies/ml.py` (89 Zeilen)
Maschinelles Lernen: logistische Regression mit rollierendem Training (walk-forward).
- `features(c)` – Z. 22: Merkmale je Zeitpunkt t (nur Daten bis t). Erste 20 Zeilen sind NaN.
- **class `LogisticML`**(Strategy) – Z. 37
  - `__init__(**params)` Z. 50
  - `warmup_bars()` Z. 56
  - `on_bar(ctx, bars)` Z. 59

## `traid/strategies/robust.py` (240 Zeilen)
Robuste Langfrist-Strategien (an echten Kursen 2000–2026 geprüft, siehe README "Forschung").
- Konstanten: `PERIODS` (Z. 15)
- **class `TrendFilter`**(Strategy) – Z. 18
  - `warmup_bars()` Z. 33
  - `on_bar(ctx, bars)` Z. 36
- **class `MomentumRotation`**(Strategy) – Z. 71
  - `warmup_bars()` Z. 86
  - `_score(bars)` Z. 89
  - `on_bar(ctx, bars)` Z. 95
- **class `TrendMulti`**(Strategy) – Z. 136
  - `warmup_bars()` Z. 150
  - `on_bar(ctx, bars)` Z. 153
- **class `Ensemble`**(Strategy) – Z. 177
  - `__init__(**params)` Z. 189
  - `_ensure(n)` Z. 194
  - `warmup_bars()` Z. 208
  - `reset()` Z. 211
  - `on_bar(ctx, bars)` Z. 215

## `traid/strategies/rules.py` (195 Zeilen)
Regelbasierte Strategien: Trend, Rückkehr zum Mittel, Ausbruch, RSI, Kaufen & Halten.
- **class `BuyAndHold`**(Strategy) – Z. 9
  - `warmup_bars()` Z. 15
  - `on_bar(ctx, bars)` Z. 18
- **class `Cash`**(Strategy) – Z. 22
  - `warmup_bars()` Z. 28
  - `on_bar(ctx, bars)` Z. 31
- **class `ManualOnly`**(Strategy) – Z. 35
  - `warmup_bars()` Z. 41
  - `on_bar(ctx, bars)` Z. 44
- **class `TrendSMA`**(Strategy) – Z. 48
  - `warmup_bars()` Z. 59
  - `on_bar(ctx, bars)` Z. 62
- **class `MeanReversion`**(Strategy) – Z. 75
  - `warmup_bars()` Z. 86
  - `on_bar(ctx, bars)` Z. 89
- **class `Breakout`**(Strategy) – Z. 111
  - `warmup_bars()` Z. 122
  - `on_bar(ctx, bars)` Z. 125
- **class `RSIReversal`**(Strategy) – Z. 152
  - `warmup_bars()` Z. 163
  - `rsi(values, period)` Z. 167
  - `on_bar(ctx, bars)` Z. 181

## `traid/strategies/sleeves.py` (138 Zeilen)
Bausteine: mehrere Regeln mit festen Anteilen in EINEM Depot (Version 3.0).
- **class `Sleeve`** – Z. 16
  - `__init__(spec)` Z. 17
- **class `Sleeves`**(Strategy) – Z. 29
  - `__init__(sleeves, leverage)` Z. 35
  - `warmup_bars()` Z. 54
  - `needs_sentiment()` Z. 58
  - `needs_wiki()` Z. 62
  - `symbol_state(symbol)` Z. 65
  - `reset()` Z. 69
  - `describe()` Z. 73
  - `current_label()` Z. 78
  - `history_of_choices()` Z. 86
  - `explain()` Z. 92
  - `_convert(sl, sig, symbol)` Z. 101
  - `on_bar(ctx, bars)` Z. 112
  - `export_state()` Z. 123
  - `import_state(state)` Z. 128
  - `signal_for(symbol)` Z. 134
