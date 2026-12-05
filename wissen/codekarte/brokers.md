---
tags: [codekarte, generiert]
---
# Codekarte: Broker (traid/brokers)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `traid/brokers/__init__.py` (5 Zeilen)
Broker: lokaler Simulator, Alpaca (Paper/Live), Interactive Brokers (Paper/Live).

## `traid/brokers/alpaca.py` (235 Zeilen)
Alpaca Trading API v2 – Paper (Demo mit Live-Kursen) und Live (Echtgeld).
- Konstanten: `PAPER_URL` (Z. 23), `LIVE_URL` (Z. 24), `STATUS_MAP` (Z. 26)
- `_parse_time(text)` – Z. 36
- **class `AlpacaBroker`**(Broker) – Z. 48
  - `__init__(key_id, secret, live, http, clock)` Z. 54
  - `_req(method, path, **kw)` Z. 71
  - `connect()` Z. 81
  - `is_paper_account()` Z. 90
  - `market_is_open(now)` Z. 96
  - `account()` Z. 103
  - `submit_order(order)` Z. 129
  - `_apply_remote(order, data)` Z. 154
  - `cancel_order(order_id)` Z. 164
  - `cancel_all()` Z. 179
  - `open_orders()` Z. 182
  - `poll_order_updates()` Z. 197
  - `poll_fills()` Z. 214
  - `close_all_positions()` Z. 234

## `traid/brokers/base.py` (89 Zeilen)
Schnittstelle, die jeder Broker (Simulator, Alpaca, IBKR) erfüllt.
- **class `BrokerError`**(RuntimeError) – Z. 11: Fehler vom Broker (Verbindung, Ablehnung, Authentifizierung).
- **class `Broker`**(ABC) – Z. 15
  - `connect()` Z. 26
  - `close()` Z. 29
  - `account()` Z. 33
  - `submit_order(order)` Z. 36 – Übermittelt einen Auftrag. Gibt den aktualisierten Auftrag zurück (Status/Broker-ID).
  - `cancel_order(order_id)` Z. 40
  - `open_orders()` Z. 43
  - `poll_fills()` Z. 46 – Neue Ausführungen seit dem letzten Aufruf.
  - `poll_order_updates()` Z. 49 – Geänderte Aufträge (Status) seit dem letzten Aufruf.
  - `cancel_all()` Z. 53
  - `close_all_positions()` Z. 58 – Alle Positionen zum Marktpreis schließen (Not-Aus).
  - `market_is_open(now)` Z. 61 – Vom Broker gemeldeter Marktstatus (None = unbekannt).
  - `is_paper_account()` Z. 65 – True/False wenn der Broker es weiß, sonst None.
  - `min_qty(symbol)` Z. 69 – Kleinste handelbare Stückzahl für ``symbol`` (None = keine bekannte Grenze).
  - `financing_costs(since)` Z. 73 – Tatsächlich berechnete Leih-/Margin-Gebühren seit ``since`` in der Kontowährung (None = unbekannt, dann schätzt TRAID).
  - `can_withdraw()` Z. 78 – Darf der API-Schlüssel Geld auszahlen? (None = nicht prüfbar)
  - `short_positions()` Z. 82 – Short-Positionen getrennt von Spot-Beständen (Symbol -> Menge, positiv). None = der Broker meldet nur Netto-Positionen (Short = negative Menge), z. B. IBKR, Alpaca, Simulator.
  - `test_order(symbol, side, qty, margin)` Z. 87 – Auftrag nur PRÜFEN lassen, nicht ausführen (Schlüssel, Rechte, Mindestmenge).

## `traid/brokers/ibkr.py` (326 Zeilen)
Interactive Brokers über TWS bzw. IB Gateway (Bibliothek ``ib_async``).
- Konstanten: `STATUS_MAP` (Z. 27)
- `is_paper_account_id(account_id)` – Z. 34
- `qualify_stock(ib, mod, symbol, exchange, primary_exchange, currency)` – Z. 38: Sucht den passenden IBKR-Kontrakt; probiert bei Xetra auch das ETF-Segment (IBIS2).
- **class `IBKRBroker`**(Broker) – Z. 58
  - `__init__(host, port, client_id, live, exchange, primary_exchange, currency, ib, ib_module, clock…)` Z. 64
  - `_load()` Z. 84
  - `connect()` Z. 94
  - `close()` Z. 122
  - `is_paper_account()` Z. 133
  - `_summary()` Z. 137
  - `account()` Z. 148
  - `_contract(symbol)` Z. 176 – TRAID-Symbol (Yahoo-Schreibweise, z. B. EUNL.DE) -> qualifizierter IBKR-Kontrakt.
  - `_traid_symbol(contract)` Z. 184 – IBKR-Kontrakt -> Symbol, wie es in den Einstellungen steht (z. B. 'SAP' ODER 'SAP.DE').
  - `test_order(symbol, side, qty, margin)` Z. 197 – IBKR „What-If“: berechnet Gebühr und Margin-Wirkung, ohne den Auftrag zu senden.
  - `submit_order(order)` Z. 212
  - `_apply(order, trade)` Z. 240
  - `cancel_order(order_id)` Z. 254
  - `cancel_all()` Z. 259
  - `open_orders()` Z. 262
  - `poll_order_updates()` Z. 277
  - `poll_fills()` Z. 289
  - `close_all_positions()` Z. 312

## `traid/brokers/kraken.py` (650 Zeilen)
Kraken (Krypto, echtes Geld) über die offizielle REST-API – rund um die Uhr.
- Konstanten: `API` (Z. 45), `STATUS_MAP` (Z. 46), `FIAT` (Z. 49), `MARGIN_LEVERAGE` (Z. 52), `NOT_TRADABLE` (Z. 54)
- `sign(path, data, secret_b64)` – Z. 57: API-Sign laut Kraken-Doku: HMAC-SHA512(Pfad + SHA256(nonce + Formulardaten), base64-Secret).
- `userref_for(order_id)` – Z. 65
- `asset_to_symbol(asset, quote)` – Z. 69: Kontosaldo-Kürzel (XXBT, XETH, SOL …) -> TRAID-Symbol (BTC-EUR …). Fiat/Staking -> None.
- **class `KrakenBroker`**(Broker) – Z. 80
  - `__init__(key, secret, quote, managed, http, clock, allow_short, maker_first, maker_wait_s)` Z. 87
  - `_next_nonce()` Z. 116
  - `_private(method, data)` Z. 121 – Private Abfrage. Unklare Antworten (Netz, 5xx) melden sich nur bei AddOrder als HttpError – dort entscheidet die Doppelprüfung; überall sonst als BrokerError (Engine wiederholt später).
  - `_private_raw(method, data)` Z. 131
  - `_public(method, params)` Z. 159
  - `connect()` Z. 169
  - `is_paper_account()` Z. 174
  - `market_is_open(now)` Z. 177
  - `_balances()` Z. 180
  - `_pair_info(symbol)` Z. 183
  - `_prices(symbols)` Z. 192 – Letzter Kurs je Symbol. Kraken lehnt eine Sammelabfrage ab, wenn EIN Paar unbekannt ist – dann einzeln nachfragen und unbekannte Paare überspringen.
  - `_margin_positions()` Z. 213 – Offene Margin-Positionen je Symbol: (Menge mit Vorzeichen, Einstandswert mit Vorzeichen) in der Kontowährung.
  - `financing_costs(since)` Z. 232 – Rollover-Gebühren (Margin) laut Kraken-Kontobuch seit ``since``. Braucht das Schlüsselrecht „Ledger-Einträge abfragen“; fehlt es, gibt es None und TRAID schätzt die Leihgebühr.
  - `can_withdraw()` Z. 267 – Kraken verlangt für „WithdrawMethods“ die Rechte Guthaben abfragen UND Auszahlen – nur lesend, es wird nichts ausgezahlt. Klappt die Abfrage, darf der Schlüssel auszahlen (gefährlich).
  - `short_positions()` Z. 278 – Margin-Shorts getrennt von Spot-Beständen – TRAID zählt sie nicht gegen eigene Bitcoin im Konto auf.
  - `account()` Z. 284
  - `min_qty(symbol)` Z. 322 – Kraken-Mindestmenge (ordermin) – kleinere Aufträge lehnt Kraken ab.
  - `min_value(symbol)` Z. 326 – Mindestauftrag in Euro zum aktuellen Kurs (Mindestmenge × Kurs, mindestens costmin).
  - `test_order(symbol, side, qty, margin)` Z. 334 – Auftrag von Kraken nur PRÜFEN lassen (validate=true): Schlüssel, Handelsrecht, Mindestmenge, Genauigkeit. Mit ``margin`` als Short über Kraken-Margin. Es wird nichts gekauft oder verkauft.
  - `submit_order(order)` Z. 366
  - `_order_data(order, volume, ordertype)` Z. 417
  - `_send(order, data, ref)` Z. 426 – AddOrder senden. Bei unklarer Antwort (Netz, 5xx) per Kennung prüfen, ob er angekommen ist – nie doppelt.
  - `_maker_price(order, info)` Z. 445 – Bester Geldkurs (Kauf) bzw. Briefkurs (Verkauf) – dort liegt ein Limit als Maker im Orderbuch.
  - `_bind(order, txid)` Z. 458
  - `_find_by_userref(ref)` Z. 462
  - `cancel_order(order_id)` Z. 472
  - `cancel_all()` Z. 482
  - `open_orders()` Z. 485
  - `_resolve_unconfirmed()` Z. 498 – Unklare Aufträge nachprüfen: Ist einer verspätet bei Kraken angekommen, wird er TRAIDs Auftrag zugeordnet (seine Ausführungen zählen dann zum eigenen Bestand und zum Budget) – sonst nach 15 Minuten vergessen.
  - `poll_order_updates()` Z. 520
  - `_apply_leg(order, data, leg)` Z. 546 – Stand eines Kraken-Auftrags übernehmen – bei „Limit zuerst“ plus die schon ausgeführten Teile.
  - `_maker_step(order, txid, data, leg, now)` Z. 564 – Limit-Teil prüfen: ganz ausgeführt -> fertig; Frist vorbei oder von Kraken storniert (post-only wäre sofort ausgeführt worden) -> Rest stornieren und als Market schicken.
  - `poll_fills()` Z. 616
  - `close_all_positions()` Z. 634 – Not-Aus: alle offenen Aufträge stornieren, die von TRAID verwalteten Werte verkaufen und Shorts eindecken.

## `traid/brokers/simulator.py` (369 Zeilen)
Lokaler Simulator (Papierhandel) – brokerunabhängig.
- **class `SimBroker`**(Broker) – Z. 27
  - `__init__(starting_cash, currency, fee_profile, execution, financing, max_leverage, allow_short, …)` Z. 32
  - `account()` Z. 56
  - `submit_order(order)` Z. 59
  - `cancel_order(order_id)` Z. 71
  - `open_orders()` Z. 78
  - `poll_fills()` Z. 81
  - `poll_order_updates()` Z. 85
  - `close_all_positions(ts, reason)` Z. 92 – Schließt alle Positionen sofort zum letzten bekannten Kurs.
  - `_validate(order)` Z. 114
  - `_margin_ok(order, fill_price, fee)` Z. 129 – Prüfung zum Ausführungszeitpunkt (Kurs kann sich seit Auftrag bewegt haben).
  - `_fit_qty(order, fill_price)` Z. 154 – Größte Menge <= Restmenge, die zum Ausführungskurs noch Cash/Marge-konform ist.
  - `_fill(order, fill_price, ts, force)` Z. 177
  - `_expire_day_orders(symbol, ts)` Z. 210 – Tagesorders verfallen nach Ende der ersten Sitzung, in der sie handelbar waren.
  - `_mark_session(order, ts)` Z. 225
  - `process_bar(bar)` Z. 229 – Backtest: offene Aufträge gegen diesen Balken prüfen, dann bewerten.
  - `_match_bar(order, bar)` Z. 246
  - `process_price(symbol, last, ts, bid, ask)` Z. 281 – Live-Simulation: offene Aufträge gegen den aktuellen Kurs prüfen.
  - `mark(symbol, last, ts)` Z. 314
  - `accrue_financing(day, ts)` Z. 318 – Bucht Sollzinsen (negatives Cash) und Leihgebühren (Short) je Kalendertag.
  - `check_margin(ts)` Z. 334 – Zwangsliquidation, wenn Eigenkapital < Mindestmarge × Brutto-Exposure.
  - `prune(keep)` Z. 350 – Begrenzt den Arbeitsspeicher im Dauerbetrieb (die Datenbank behält alles).
  - `pop_events()` Z. 360
  - `round_qty(qty)` Z. 364
  - `cash_ledger_check()` Z. 367 – Hilfswert für Tests: Cash muss Startkapital + Summe aller Buchungen sein.

## `traid/brokers/symbols.py` (87 Zeilen)
Übersetzung zwischen TRAID-/Yahoo-Symbolen und Broker-Symbolen.
- Konstanten: `IBKR_SUFFIX` (Z. 12), `US_EXCHANGES` (Z. 22), `IBKR_REVERSE` (Z. 24), `KRAKEN_ASSETS` (Z. 65)
- **class `IBKRSymbol`** – Z. 28
- `to_ibkr(symbol, default_exchange, default_currency)` – Z. 34
- `from_ibkr(symbol, primary_exchange, currency)` – Z. 53: IBKR-Kontrakt -> TRAID-Symbol (Yahoo-Schreibweise).
- `to_kraken(symbol)` – Z. 69: ``BTC-EUR`` -> ``XBTEUR`` (Kraken akzeptiert diese Kurzform für Abfragen und Aufträge).
- `from_kraken(pair, quote)` – Z. 78: ``XBTEUR``/``XXBTZEUR`` -> ``BTC-EUR``.
