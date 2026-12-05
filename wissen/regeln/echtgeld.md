---
tags: [regeln, echtgeld, sicherheit]
---
# Echtes Geld: der ganze Weg und alle Schutzschichten

Zurück: [[start]] · Regeln: [[regeln/harte-regeln]] · Broker: [[architektur/broker]] · Risiko: [[architektur/risiko]]

## Betriebsarten (`Mode` in traid/models.py, `cfg.mode`)
- `paper` – Simulation mit virtuellem Geld (`SimBroker`), Kontodepot dauerhaft. Standard.
- `broker_paper` – Demokonto beim Broker (Alpaca Paper, IBKR Paper). Kraken hat kein Demokonto (Validierung).
- `live` – echtes Geld. `backtest` – nur historische Studie.

## Schichten (von außen nach innen)
1. **Konfiguration** (`AppConfig.validate`): bei `live` Pflicht `trading.capital_limit > 0`, `risk.max_order_value > 0`,
   `risk.max_daily_loss_pct ≤ 0,2`. Broker ≠ simulator.
2. **PIN** (traid/pin.py, je Konto): optional; schützt Broker-/Echtgeld-Einstellungen (`SettingsView._needs_pin`),
   Broker verbinden, Not-Aus aufheben bei Broker-Konten, Stufenwechsel bei Broker-Konten, Echtgeld-Start.
3. **Start-Bestätigung** `LiveConfirmDialog` (traid/ui/app.py): Wort `ECHTGELD` (`LIVE_CONFIRM_WORD`), Häkchen, PIN.
   Seit 4.1 listet sie selbst gekaufte Werte, die nicht mehr zu den Einstellungen gehören und verkauft würden
   (`levelswitch.leftover_candidates`).
4. **Engine-Konstruktor** (`TradingEngine.__init__`): `Mode.LIVE` ohne `live_confirmed` → `PermissionError`;
   Broker muss `is_live_money` sein; `can_withdraw()` wahr → Abbruch; Nicht-Live mit Live-Broker → Abbruch.
5. **Budget-Deckel** (`capital_limit`, `_own_only`): TRAID rechnet nur mit eigenem Anteil (eigene Ausführungen aus
   `store.fills_for_account`), Käufe werden auf den freien Rest gekürzt, Ergebnis über Neustarts gespeichert
   (Checkpoint `budget:<mode>:<broker>`). Sparplan erhöht den Deckel.
6. **Risikoprüfung vor jedem Auftrag** (traid/risk.py): Höchstbetrag je Auftrag, Positions-/Hebelgrenzen, Cash,
   Tagesverlust, Drawdown-Sperre, Preisband ±15 % für Limits, Wiederholungsbremse (8 Aufträge/Wert/Stunde),
   Börsenzeiten, Datenalter. Verkleinernde Aufträge sind immer erlaubt.
7. **Not-Aus**: Datei `STOP` im Konto-Ordner oder global (`base_home()/STOP`) → `_do_kill` (alles stornieren,
   schließen, sperren). Knopf in beiden Oberflächen, Handy-Befehl, CLI `flatten`.

## Wo Echtgeld NICHT gestartet werden darf
- Neue Oberfläche: `web_command("autopilot", start)` bei Nicht-Simulation → klassisches Fenster, HTTP 202.
- Stufenwechsel aus der neuen Oberfläche bei Broker-Konten → `open_level_switch` im klassischen Fenster (202).
  Läuft Echtgeld, verlangt der Wechsel PIN **und** erneut `LiveConfirmDialog`; bei Abbruch wird die alte Stufe
  zurückgeschrieben (`TraidApp.open_level_switch`).
- Handel von Hand aus der neuen Oberfläche (4.2) bei Echtgeld → `_open_classic_trade`: klassische Handel-Seite
  vorausgefüllt, gesendet wird erst dort nach der Rückfrage „ECHTGELD-Order bestätigen“ (202).
- „Was der Autopilot kaufen darf“ bei Broker-Konten → klassische Einstellungen (PIN), 202.
- Handy (webapp.py, phone_ntfy.py, tick.py): nur anhalten/fortsetzen der Simulation, Not-Aus, stumm/laut.
- Tagesbetrieb (`tick`) läuft nur mit Simulation (Exit-Code 3 sonst).

## Kraken-Besonderheiten
- Nur Krypto, rund um die Uhr, ohne Hebel (Margin-Zinsen zu teuer, gemessen); Short über Margin möglich.
- Strategie-Aufträge zuerst als Limit („Maker“, 0,25 %), nach `kraken_maker_wait_s` Rest als Market.
- Mindestmengen je Paar (`min_qty`), Restbestand unter Mindestmenge ist unverkäuflich („Staub“).
- Täglicher Abgleich `_reconcile_own`: außerhalb von TRAID geschlossene Positionen werden übernommen.
- Server-Betrieb mit Echtgeld: `docs/SERVER.md`, `scripts/gcloud_echtgeld.sh`, Schlüssel in `/etc/traid.env`.
