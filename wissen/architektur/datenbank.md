---
tags: [architektur, datenbank, kassenbuch]
---
# Datenbank (traid/storage.py, `Store`)

Zurück: [[start]] · Konten: [[architektur/konten-und-depot]] · Engine: [[architektur/engine]]

SQLite je Konto (`traid.db` im Konto-Ordner), `check_same_thread=False`, Autocommit; Schreibzugriffe unter
`self._lock` (RLock), mehrteilige Buchungen mit `BEGIN IMMEDIATE`. Tests nutzen `Store()` (im Speicher).

## Tabellen
- `meta` – Schema-Version.
- `runs` – Läufe: `id, created_at, mode, broker, data_provider, strategy, config_json, config_hash, data_hash,
  starting_cash, currency, status (running|paused|interrupted|stopped|finished|abandoned), ended_at, result_json`.
- `orders` – Aufträge je Lauf inkl. `tag`, `reason`, `ref_price`, Status, Teilausführung (`upsert_order`).
- `fills` – Ausführungen (`record_fill` schreibt Fill **und** Kassenbuchzeile atomar; doppelte werden ignoriert),
  mit `realized_pnl` und `tag`.
- `cash_ledger` – Kassenbuch: `deposit` (ref `start` = Startkapital, Sparplan/Testbetrag), Käufe/Verkäufe, `fee`,
  `interest`, `borrow`, `dividend`, `split`. `ledger_balance(run)` muss dem Cash entsprechen.
- `equity` – Depotwert-Verlauf (equity, cash, exposure, realized, unrealized).
- `events` – Ereignisse (Protokoll für Oberfläche/Berichte), JSON-Daten.
- `bars` – Kurs-Zwischenspeicher. `checkpoints` – Schlüssel/Wert je Lauf (siehe [[architektur/engine]]).

## Wichtige Methoden
`create_run, get_run, list_runs, set_run_status, finish_run, upsert_order, orders, record_fill, fills, fill_rows,
fills_for_account(mode, broker)` (über alle Läufe – eigene Bestände bei Broker-Konten), `auto_traded_symbols(run_id |
mode+broker)` (seit 4.1: Werte mit Aufträgen außer „manuell“), `ledger, ledger_balance, add_ledger,
equity_curve, add_equity_many, add_event, events, set_checkpoint, get_checkpoint, backup, integrity_ok`.

## Sicherung
`Controller._daily_backup`: täglich Kopie nach `backups/traid-JJJJMMTT.db`, 14 aufbewahrt.
