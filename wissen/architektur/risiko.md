---
tags: [architektur, risiko, sicherheit]
---
# Risiko (traid/risk.py, `RiskManager`)

Zurück: [[start]] · Echtgeld: [[regeln/echtgeld]] · Engine: [[architektur/engine]]

## Prüfung vor jedem Auftrag `check(order, ref_price, snap, open_orders, now, price_ts, prices)`
Reihenfolge: Menge > 0 · gültiger Kurs · Bruchstücke erlaubt? · Börse offen (`enforce_hours`, Krypto immer) ·
Kursalter (`max_data_age_seconds`, nur für risikoerhöhende Aufträge) · **Preisband** ±15 % für Limits
(`PRICE_BAND`, „Tippfehler?“) · **verkleinernd → immer erlaubt** · **Wiederholungsbremse** (`REPEAT_LIMIT 8` je Wert
in `REPEAT_WINDOW 3600` s) · Sperre aktiv? · Short erlaubt? · Mindestorderwert · Höchstbetrag je Auftrag ·
Depotwert > 0 · Positionsgrenze (`max_position_pct`) · Hebel brutto (`max_leverage`) · **Budget-Deckel**
(`capital_limit × max_leverage`, zählt `managed_symbols`) · Cash inkl. Gebühren/Reserve · Aufträge je Tag ·
PDT-Schutz (US, < 25.000 USD).

## Laufende Überwachung
Tagesverlust-Grenze, Drawdown-Grenze (`drawdown_limit(cfg)` passt sich der Stufe an) → Sperre (`lock(kind, reason)`;
Arten drawdown/manual/kill/margin/daily). Sperre gespeichert (`risk_lock`) und nach Neustart wieder aktiv.
Bei Sperre: Strategie-Signale, die Risiko erhöhen, werden gar nicht erst Aufträge.

## Not-Aus
`kill()` → alle Aufträge stornieren, alle Positionen schließen, Sperre. Auslöser: Knopf (beide Oberflächen, mit
Rückfrage), Datei `STOP` (Konto oder global), Handy, CLI `flatten`. Aufheben bei Broker-Konten nur mit PIN.

## Weitere Schutzregeln in der Engine
Stop-Loss/Take-Profit (Experten), Short nie aufstocken, Nachrichten-Sperre für Neukäufe, Steuer-Haltefrist,
Gewinnsicherung (TIPP), Selbstkontrolle, Kursprüfung gegen Datenfehler (traid/priceguard.py), Margin Call im Simulator.
