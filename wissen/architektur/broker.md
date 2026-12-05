---
tags: [architektur, broker]
---
# Broker (traid/brokers/)

Zurück: [[start]] · Echtgeld: [[regeln/echtgeld]] · Codekarte: [[codekarte/brokers]]

## Schnittstelle (base.py, `Broker`)
`connect close account submit_order cancel_order open_orders poll_fills poll_order_updates cancel_all
close_all_positions market_is_open is_paper_account min_qty financing_costs can_withdraw short_positions test_order`,
Attribute `name` (`simulator|kraken|ibkr|alpaca` = `cfg.broker`), `is_live_money`, `qty_step`, `min_notional`.
Erzeugt über `factory.make_broker(cfg, calendar)`; Simulator über `make_sim_broker`.

## Simulator (simulator.py, `SimBroker`)
Konto mit Kassenbuch (traid/portfolio.py `Account`: Long, Short, Hebel), Aufträge offen bis `process_price`/
`process_bar` (Market zum aktuellen Kurs + Spread/Slippage, Limit/Stop), Gebührenprofile (traid/fees.py),
Zinsen/Leihgebühren, Margin Call (Zwangsschließung). `realized_by_fill`. Ausführungen tragen den Auftrags-Tag.

## Kraken (kraken.py) – echtes Geld, Krypto
REST mit Signatur, Paare EUR, Spot + Margin-Shorts (`margin=True` am Auftrag), Maker-first-Limits für Strategie-
Aufträge, Mindestmengen, `can_withdraw()` prüft Schlüssel-Rechte, Probehandel `test_order` (Mindestmenge kaufen und
sofort verkaufen), Kurse ohne Schlüssel über data/kraken_data.py.

## Interactive Brokers (ibkr.py) – `ib_async`, TWS/IB Gateway
Ports: TWS Demo 7497 / echt 7496, Gateway Demo 4002 / echt 4001. Krypto nur als Xetra-ETNs. Echtzeitkurse optional
(data/ibkr_data.py). `is_paper_account` aus Kontokennung.

## Alpaca (alpaca.py) – US-Aktien, Paper/Live
Nur NYSE/US-Korb (effective_config erzwingt `usa`-Preset), Schlüssel Paper ≠ Live.

## Symbole (symbols.py)
Übersetzung Yahoo-Symbol ↔ Broker-Symbol (z. B. `BTC-EUR` ↔ Kraken-Paar).
