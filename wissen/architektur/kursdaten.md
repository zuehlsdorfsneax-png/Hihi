---
tags: [architektur, kursdaten]
---
# Kursdaten (traid/data/)

Zurück: [[start]] · Codekarte: [[codekarte/kursdaten]]

## Schnittstelle (base.py, `DataProvider`)
`history(symbol, interval, start, end)` (Pflicht), `recent(symbol, interval, count, now)`, `latest_quote(symbol)`,
`feed_time(symbol)`, `corporate_actions(symbol)`, `display_name(symbol)`. Balken `Bar(symbol, ts, o, h, l, c, v,
final)`; nur `final` Balken gehen in die Strategie. `mark_final` setzt das anhand der Uhr.
Erzeugt über `factory.make_data(cfg, calendar, source=None)` nach `cfg.data_provider`.

## Quellen
- `yahoo` (Standard): inoffizielle Chart-Schnittstelle, ohne Schlüssel; Xetra ~15 Min. verzögert; liefert Namen,
  Dividenden/Splits, Feed-Zeit. Kann sich ändern/ausfallen.
- `synthetic`: geometrische Brownsche Bewegung, offline – für Demo und Tests. **Kurse wirken je nach Uhrzeit „alt“**
  (Wochenende!) → in Tests `risk.max_data_age_seconds = 0`. Seit 4.1 keine Yahoo-Anzeigekurse bei `synthetic`.
- `csv` (Import mit Prüfung/Quarantäne), `alpaca` (US, IEX), `ibkr` (Echtzeit Xetra), Kraken-Kurse (öffentlich).
- `replay.py`: Wiedergabe für Zeitreise/Live-Simulation – gibt nur heraus, was zum künstlichen Zeitpunkt bekannt war.
- `shared.py`: geteilte Quelle mit kurzem Zwischenspeicher für Vergleichsdepots.
- `search.py`: Wertpapiersuche (Yahoo-Suche) → Symbol, Börse, Währung; genutzt von „Wert suchen …“ (klassisch,
  ui/search_dialog.py) für „Eigene Werte“ (`custom_assets`) und Handel von Hand.
- `sentiment.py`: Krypto-Angst-und-Gier-Index, Wikipedia-Aufmerksamkeit als Tageswerte; Schalter `OFFLINE` (Tests
  setzen ihn True). Genutzt von „Maximal“ (Hebel nur bei Gier).
- traid/news.py: Nachrichten-Radar (RSS-Schlagzeilen nach Schlagwörtern), kann Neukäufe kurz sperren.

## Anzeige-Kurse
`Controller.quotes_for_display` holt alle 20 s Yahoo-Kurse **nur für die Anzeige** (nicht für Entscheidungen).

## Börsen und Zeiten
traid/market_calendar.py (Xetra, NYSE, 24/7; Feiertage, `session_date`, `minutes_to_close`),
traid/exchanges.py (Handelsplatz je Wert für Anzeige „wo/offen“). Krypto in gemischten Körben rund um die Uhr
(`trades_around_the_clock`).
