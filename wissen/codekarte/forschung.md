---
tags: [codekarte, generiert]
---
# Codekarte: Forschung und Messungen (research/)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `research/blend_estimate.py` (85 Zeilen)
Vorab-Schätzung für Bausteine: Depotkurven mehrerer Stufen mischen (monatlich auf feste Anteile zurückgesetzt). Nutzung: blend_estimate.py DATADIR – grobe Schätzung, die echte Messung macht turbo.py/replay.py mit „bau…
- Konstanten: `DATA` (Z. 9), `UTC` (Z. 15)
- `curve(preset, start, end, share)` – Z. 17
- `hold(symbol, start, end)` – Z. 44
- `blend(curves, weights)` – Z. 50

## `research/daytrade.py` (143 Zeilen)
Daytrading-Messung: Strategien auf Stundenkursen (Krypto, Kraken-Gebühren) gegen den Tages-Supertrend und einfaches Halten im selben Zeitraum (die letzten ~2 Jahre – länger liefert Yahoo keine Stundenkurse).
- Konstanten: `DATA` (Z. 24), `SYMS` (Z. 25)
- **class `DayOnly`**(Strategy) – Z. 28: Echtes Daytrading: nur zwischen 06 und 22 Uhr UTC investiert, nachts immer flach.
  - `__init__(inner, start_hour, end_hour)` Z. 33
  - `warmup_bars()` Z. 38
  - `on_bar(ctx, bars)` Z. 41
- `run(interval, name, params, fee, lev, dayonly, start, end)` – Z. 49
- `stats(curve, t0, t1)` – Z. 79: Rendite und größter Rückgang im Messfenster [t0, t1].
- `main()` – Z. 93

## `research/eroeffnung.py` (121 Zeilen)
Eröffnungs-Strategien: kurz vor bzw. zur Markteröffnung kaufen – gemessen mit Tageskursen (Eröffnung/Schluss).
- Konstanten: `DATA` (Z. 21), `SYMBOLS` (Z. 22), `COSTS` (Z. 24)
- `load(sym)` – Z. 27
- `cagr(total, days)` – Z. 40
- `run(rows, cost, start)` – Z. 45
- `main()` – Z. 96

## `research/fetch.py` (20 Zeilen)
Lädt Tageskurse (Yahoo) für die Forschung und speichert sie lokal als CSV (nicht im Repo).
- Konstanten: `UNIVERSE` (Z. 8)

## `research/fetch_adj.py` (39 Zeilen)
Lädt Tageskurse MIT Ausschüttungen (Yahoo „adjclose“) für die Forschung – nötig für Anleihen- und Geldmarkt-ETFs, deren Ertrag fast nur aus Zinsen besteht (z. B. BIL, IEF, TLT). Speichert OHLC skaliert mit dem Faktor …

## `research/fetch_extra.py` (71 Zeilen)
Zusatzdaten für die Forschung (nicht im Repo gespeichert):
- Konstanten: `UA` (Z. 18)
- `get_json(url)` – Z. 24

## `research/grid.py` (126 Zeilen)
Grid-Bot (wie bei Pionex, Binance, OctoBot) auf Stundenkursen nachgerechnet – um die Frage „Warum kein Grid-Bot?“ mit Zahlen zu beantworten.
- `load(path, start, end)` – Z. 21
- **class `Grid`** – Z. 32
  - `__init__(price, cash, width, step, fee)` Z. 33
  - `_build(price)` Z. 40
  - `_down(low)` Z. 63
  - `_up(high)` Z. 71
  - `bar(o, h, low, c, trail)` Z. 79
  - `value(price)` Z. 91
- `run(bars, width, step, fee, trail)` – Z. 95

## `research/hebel_woche.py` (140 Zeilen)
Was bringt eine Woche mit hohem Hebel (bis 100x)? Messung an echten Tageskursen.
- Konstanten: `LEVERS` (Z. 23), `ASSETS` (Z. 25), `NAMES` (Z. 26)
- `load(folder, sym)` – Z. 29
- `supertrend(h, low, c, n, mult)` – Z. 36
- `weeks(sym, d, o, h, low, c, start, end, crypto)` – Z. 56
- `result(w, direction, lev)` – Z. 72
- `direction(w, mode)` – Z. 82
- `main()` – Z. 90
- `per_year(folder, sym, mode)` – Z. 128: Jedes Kalenderjahr: jede Woche 10 € neu einsetzen – was kommt nach 52 Wochen heraus?

## `research/intraday_stop.py` (112 Zeilen)
Supertrend mit echtem Stopp im Tagesverlauf gegen Ausstieg erst zum Tagesschluss (Krypto, Tageskerzen).
- `load(path)` – Z. 22
- `supertrend(rows, n, mult)` – Z. 34: Je Tag: (Trend +1/−1, untere Linie, obere Linie) nach Tagesschluss.
- `run(rows, st, mode, start)` – Z. 58
- `main()` – Z. 88

## `research/mc.py` (45 Zeilen)
- `stats(name, curve)` – Z. 10

## `research/replay.py` (206 Zeilen)
Live-Simulation über den echten Live-Ablauf (live_tick) mit historischen Tageskursen.
- Konstanten: `UTC` (Z. 36), `TICKS` (Z. 37)
- `_offline_sentiment(data_dir)` – Z. 43: Stimmungsdaten aus dem Datenordner (research/fetch_extra.py) statt aus dem Netz – reproduzierbar.
- `build(preset, savings, short)` – Z. 50
- `load(eff, data_dir, start, end)` – Z. 66
- `make_engine(eff, data, clock, store)` – Z. 75
- `main()` – Z. 81

## `research/robust.py` (449 Zeilen)
Prüfstand für unbekannte Lagen: Wie schlagen sich die Stufen in Situationen, die beim Einstellen nie vorkamen?
- Konstanten: `UTC` (Z. 47), `DATA` (Z. 48), `SPECS` (Z. 49), `OPTS` (Z. 50), `PARTS` (Z. 51), `SEEDS` (Z. 52), `SAFE_REAL` (Z. 231), `REAL` (Z. 233), `SCENARIOS` (Z. 360)
- `parse(spec)` – Z. 58
- `relative_brake(strat, pct)` – Z. 67: Ausnahme-Bremse: Liegt die Schwankung der letzten 20 Tage über dem ``pct``-Perzentil der eigenen Geschichte (alle 20-Tage-Fenster davor), wird die Position im Verhältnis kleiner (höchstens auf ein Viertel).
- `flip_brake(strat, flips, days, factor)` – Z. 94: Zickzack-Bremse: Hat ein Wert in den letzten ``days`` Tagen mindestens ``flips``-mal die Richtung gewechselt (Kauf↔Verkauf), funktioniert die Trendregel dort gerade nicht – nur noch ``factor`` der Größe.
- `equity_brake(strat, eng_ref, days, factor)` – Z. 119: Selbstkontrolle: Liegt der Depotwert unter seinem Durchschnitt der letzten ``days`` Tage, arbeitet die Regel gerade gegen uns – Positionen nur ``factor`` so groß, bis es wieder aufwärts geht.
- `run_case(preset, bars, market, spec_over, m0, safe_bars)` – Z. 138: Ein Lauf. ``bars`` = riskante Werte; ``safe_bars`` = sichere Werte (nur für Stufen aus Bausteinen: der sichere Baustein bekommt diese, die anderen Bausteine die riskanten Werte).
- `load_real(symbols, market, start, end)` – Z. 245
- `synth(scenario, seed)` – Z. 261: Zwei aktienähnliche Werte (Werktage) und ein kryptoähnlicher (täglich), gemeinsamer Markt-Faktor.
- `synth_safe(scenario, rng, n, start)` – Z. 331: Sichere Werte (Werktage): Geldmarkt, Anleihen, Gold. Anleihen laufen je Lauf mal gegen, mal mit dem Markt; bei „Alles fällt“ fallen Anleihen ein Jahr lang mit (wie 2022).
- `pct(x)` – Z. 365
- `main()` – Z. 369

## `research/suite.py` (100 Zeilen)
Misst Strategie-Varianten auf vielen Märkten. Nutzung: suite.py DATADIR 'spec1;spec2' [nur=name1,name2] spec = strategie:param=wert,...|overlay  (overlay z. B. protect=0.1)
- Konstanten: `DATA` (Z. 14), `SPECS` (Z. 14), `ONLY` (Z. 15), `UTC` (Z. 16), `SETS` (Z. 17)
- `parse(spec)` – Z. 24
- `yearly(curve)` – Z. 35
- `run(setname, symbols, market, start, spec)` – Z. 48

## `research/turbo.py` (314 Zeilen)
Misst Strategien auf das Ziel '+20 % in 1–3 Monaten'. Nutzung: turbo.py DATADIR 'spec;spec' [set1,set2]   spec = name:p=v,...|lev=2,protect=0.2 Ausgabe je Markt: CAGR, max. Einbruch, Anteil 1M/3M-Fenster >= +20 %, Ant…
- Konstanten: `DATA` (Z. 21), `SPECS` (Z. 21), `ONLY` (Z. 25), `UTC` (Z. 26), `SETS` (Z. 27), `HAA_US` (Z. 62), `US_BREIT` (Z. 83), `WELT_TREND` (Z. 89), `HAA_EU` (Z. 98), `HAA_EU_GOLD` (Z. 99), `HAA_AUSG` (Z. 100), `NON_EQUITY` (Z. 114)
- `parse(spec)` – Z. 118
- `windows(curve, days)` – Z. 130
- `run(setname, symbols, market, start, spec)` – Z. 141

## `research/turbo_lib.py` (138 Zeilen)
Misst Strategien auf das Ziel '+20 % in 1–3 Monaten'. Nutzung: turbo.py DATADIR 'spec;spec' [set1,set2]   spec = name:p=v,...|lev=2,protect=0.2 Ausgabe je Markt: CAGR, max. Einbruch, Anteil 1M/3M-Fenster >= +20 %, Ant…
- Konstanten: `DATA` (Z. 15), `SPECS` (Z. 15), `ONLY` (Z. 15), `UTC` (Z. 16), `RETURN_CURVE` (Z. 17), `SETS` (Z. 18)
- `parse(spec)` – Z. 45
- `windows(curve, days)` – Z. 57
- `run(setname, symbols, market, start, spec)` – Z. 68

## `research/zukunft.py` (127 Zeilen)
Version 3.6 – zukunftsfest: Stufen aus drei Bausteinen messen.
- Konstanten: `UTC` (Z. 33), `DATA` (Z. 34), `WORLDS` (Z. 38)
- `template()` – Z. 53: Bausteine-Einstellungen von „Clever“ als Vorlage (Regeln, Hebel, Short, Selbstkontrolle wie im Programm).
- `sleeves_for(world, mix, vt)` – Z. 60
- `run(world_name, mix, vt)` – Z. 77
