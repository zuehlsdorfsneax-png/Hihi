---
tags: [codekarte, generiert]
---
# Codekarte: Kursdaten (traid/data)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `traid/data/__init__.py` (4 Zeilen)
Kursquellen: Yahoo (live/historisch), Alpaca, CSV und synthetische Demo-Kurse.

## `traid/data/alpaca_data.py` (74 Zeilen)
Alpaca Market Data API v2 (US-Aktien). Kostenloser IEX-Feed mit API-Schlüssel.
- Konstanten: `DATA_URL` (Z. 11), `TIMEFRAME` (Z. 12)
- `_parse_time(text)` – Z. 16
- `_rfc3339(ts)` – Z. 25
- **class `AlpacaDataProvider`**(DataProvider) – Z. 29
  - `__init__(key_id, secret, feed, http, clock)` Z. 33
  - `history(symbol, interval, start, end)` Z. 42
  - `latest_quote(symbol)` Z. 62

## `traid/data/base.py` (77 Zeilen)
Schnittstelle für Kursquellen.
- Konstanten: `INTERVAL_SECONDS` (Z. 10)
- `interval_delta(interval)` – Z. 15
- **class `DataError`**(RuntimeError) – Z. 22
- **class `DataProvider`**(ABC) – Z. 26
  - `history(symbol, interval, start, end)` Z. 32 – Abgeschlossene Balken im Zeitraum [start, end].
  - `recent(symbol, interval, count, now)` Z. 35 – Die letzten ``count`` Balken bis ``now`` (letzter Balken evtl. nicht final).
  - `latest_quote(symbol)` Z. 46
  - `feed_time(symbol)` Z. 49 – Datenstand der Quelle (None = unbekannt, dann gilt die Uhr).
  - `corporate_actions(symbol)` Z. 53 – Bekannte Dividenden/Splits (CorporateAction), sofern die Quelle sie liefert.
  - `display_name(symbol)` Z. 57 – Klarname des Wertpapiers, falls die Quelle ihn kennt.
- `mark_final(bars, interval, now)` – Z. 62: Markiert Balken, deren Zeitraum noch nicht abgelaufen ist, als nicht final.
- `data_hash(bars_by_symbol)` – Z. 72

## `traid/data/csv_provider.py` (161 Zeilen)
CSV-Import (Fahrplan S. 8) mit Prüfung und Quarantäne fehlerhafter Zeilen.
- Konstanten: `ALIASES` (Z. 38)
- **class `ImportResult`** – Z. 27
  - `count()` Z. 34
- `_find(header, key)` – Z. 50
- `_parse_number(text, decimal_comma)` – Z. 58
- `_parse_ts(text, calendar)` – Z. 70
- `parse_csv(text, symbol, calendar, expected_currency)` – Z. 86
- `load_csv(path, symbol, calendar, expected_currency)` – Z. 143
- **class `CSVProvider`**(DataProvider) – Z. 150
  - `__init__(path, calendar, symbol)` Z. 154
  - `history(symbol, interval, start, end)` Z. 157
  - `symbols()` Z. 160

## `traid/data/ibkr_data.py` (160 Zeilen)
Kurse direkt von Interactive Brokers (TWS / IB Gateway) – Xetra in Echtzeit statt ~15 Min. verzögert.
- Konstanten: `BAR_SIZE` (Z. 21), `NO_DATA_HINT` (Z. 24)
- `duration_for(start, end, interval)` – Z. 28: IBKR-Zeitraumangabe (``durationStr``) für [start, end].
- **class `IBKRDataProvider`**(DataProvider) – Z. 39
  - `__init__(host, port, client_id, calendar, exchange, primary_exchange, currency, ib, ib_module, c…)` Z. 43
  - `_connect()` Z. 56
  - `close()` Z. 83
  - `_contract(symbol)` Z. 90
  - `_bar_ts(raw)` Z. 100
  - `history(symbol, interval, start, end)` Z. 109
  - `feed_time(symbol)` Z. 147
  - `display_name(symbol)` Z. 150

## `traid/data/kraken_data.py` (94 Zeilen)
Krypto-Kurse direkt von Kraken (öffentlich, ohne Schlüssel, Echtzeit, rund um die Uhr).
- Konstanten: `API` (Z. 17), `INTERVAL_MIN` (Z. 18)
- **class `KrakenDataProvider`**(DataProvider) – Z. 21
  - `__init__(quote, http, fallback, clock, use_fallback)` Z. 25
  - `_get(method, params)` Z. 34
  - `_fallback_provider()` Z. 43
  - `history(symbol, interval, start, end)` Z. 51
  - `latest_quote(symbol)` Z. 83
  - `feed_time(symbol)` Z. 93

## `traid/data/replay.py` (86 Zeilen)
Wiedergabe-Kursquelle für die Zeitreise und die Live-Simulation: gibt zu jedem (künstlichen) Zeitpunkt nur das heraus, was damals schon bekannt war.
- **class `ReplayProvider`**(DataProvider) – Z. 21
  - `__init__(bars, calendars, clock, names, intraday)` Z. 25
  - `_session(symbol, bar)` Z. 35
  - `_running(symbol, b, asof)` Z. 41 – Laufende Sitzung: ohne Tagesverlauf nur der Eröffnungskurs, sonst der Kurs zu diesem Moment.
  - `_session_end(symbol, bar)` Z. 50
  - `feed_time(symbol)` Z. 56
  - `history(symbol, interval, start, end)` Z. 60
  - `last_close(symbol)` Z. 79 – Letzter bekannter Schlusskurs (für den Vergleich „einfach halten“).
  - `display_name(symbol)` Z. 85

## `traid/data/search.py` (78 Zeilen)
Wertpapiersuche: Name eintippen (z. B. „Apple“) → Symbol, Börse, Währung (Yahoo-Suche, ohne Schlüssel).
- Konstanten: `SEARCH_URL` (Z. 15), `CHART_URL` (Z. 16), `KINDS` (Z. 17), `EXCHANGE_RANK` (Z. 19)
- **class `SearchHit`** – Z. 24
  - `tax_kind()` Z. 32 – Steuerliche Einordnung für den Steuer-Rechner (ETF: vorsichtig ohne Teilfreistellung).
- `search(query, http, limit)` – Z. 37
- `check_symbol(symbol, http)` – Z. 59: Prüft, ob es Tageskurse gibt. Rückgabe: {symbol, name, currency, last, days}.

## `traid/data/sentiment.py` (200 Zeilen)
Stimmung und Aufmerksamkeit im Internet als Tageswerte – „Buzz“ messbar gemacht.
- Konstanten: `UA` (Z. 25), `FNG` (Z. 26), `WIKI_ARTICLES` (Z. 28), `ETN_BASE` (Z. 30), `SENTIMENT` (Z. 96), `OFFLINE` (Z. 98)
- `base_asset(symbol)` – Z. 33: BTC-EUR -> BTC, VBTC.DE -> BTC; sonst None.
- `wiki_series(symbol)` – Z. 43
- **class `SentimentStore`** – Z. 48: Tageswerte je Reihe (z. B. FNG, WIKI_BTC) im Speicher.
  - `__init__()` Z. 51
  - `set(name, values)` Z. 56
  - `has(name)` Z. 61
  - `last_day(name)` Z. 64
  - `value(name, day, max_age_days)` Z. 68 – Letzter Wert an oder vor ``day`` (höchstens ``max_age_days`` alt).
  - `mean(name, day, days)` Z. 79 – Durchschnitt der letzten ``days`` Tage bis einschließlich ``day`` (None bei zu wenig Daten).
  - `clear()` Z. 89
- `read_csv(path)` – Z. 102
- `write_csv(path, values, column)` – Z. 114
- `load_folder(folder, store)` – Z. 125: FNG.csv und WIKI_<Kürzel>.csv aus einem Ordner laden (Forschung, Cache).
- `_get_json(url, opener, timeout)` – Z. 142
- `fetch_fng(opener)` – Z. 149
- `fetch_wiki(article, start, end, opener)` – Z. 154
- `refresh(cache_dir, symbols, store, opener, today, wiki)` – Z. 165: Cache laden und fehlende Tage nachladen. Liefert (geladene Reihen, Fehlermeldungen).

## `traid/data/shared.py` (64 Zeilen)
Geteilte Kursquelle mit kurzem Zwischenspeicher – für mehrere Depots, die dieselben Werte abfragen.
- **class `SharedProvider`**(DataProvider) – Z. 17
  - `__init__(inner, ttl, clock)` Z. 18
  - `history(symbol, interval, start, end)` Z. 29
  - `latest_quote(symbol)` Z. 54
  - `feed_time(symbol)` Z. 57
  - `corporate_actions(symbol)` Z. 60
  - `display_name(symbol)` Z. 63

## `traid/data/synthetic.py` (115 Zeilen)
Synthetische Kurse (geometrische Brownsche Bewegung) – für Demo, Offline-Betrieb und Tests.
- Konstanten: `ANCHOR` (Z. 20), `HORIZON_DAYS` (Z. 21)
- **class `SyntheticProvider`**(DataProvider) – Z. 24
  - `__init__(calendar, seed, start_price, annual_vol, annual_drift)` Z. 28
  - `_sym_seed(symbol)` Z. 38
  - `_daily_opens(symbol)` Z. 41
  - `_open_for(symbol, day)` Z. 56
  - `_day_bars(symbol, day, interval)` Z. 62
  - `_bar(symbol, ts, o, h, l, c, rng)` Z. 89
  - `history(symbol, interval, start, end)` Z. 96

## `traid/data/yahoo.py` (166 Zeilen)
Yahoo-Finance-Chartdaten (inoffizielle, öffentliche Schnittstelle, kein Schlüssel nötig).
- Konstanten: `BASE` (Z. 18), `YAHOO_INTERVAL` (Z. 19), `MAX_LOOKBACK` (Z. 20), `MAX_SPAN` (Z. 21)
- **class `YahooProvider`**(DataProvider) – Z. 24
  - `__init__(http, clock)` Z. 29
  - `_fetch(symbol, interval, start, end)` Z. 38
  - `history(symbol, interval, start, end)` Z. 110
  - `_finalize(symbol, interval, bars, now)` Z. 127 – Markiert abgeschlossene Balken – gemessen am Datenstand der Quelle, nicht an der Uhr.
  - `display_name(symbol)` Z. 155
  - `corporate_actions(symbol)` Z. 158
  - `feed_time(symbol)` Z. 161 – Zeitpunkt des letzten Kurses laut Quelle (bei Xetra ca. 15 Min. hinter der Uhr).
  - `latest_quote(symbol)` Z. 165
