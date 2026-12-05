---
tags: [architektur, konten, depot]
---
# Konten und Depot

Zurück: [[start]] · Datenbank: [[architektur/datenbank]] · Codekarte: [[codekarte/kern]] (accounts.py, controller.py)

## Konten (traid/accounts.py, seit 2.3)
- Jedes Konto = eigener Ordner `base_home()/accounts/<id>` (id `konto-1`, `konto-2` …) mit eigenen Einstellungen,
  Datenbank, PIN, Berichten. Meta in `konto.json`-artiger Datei (`META`): Name, Art (`paper|broker_paper|live`),
  Startkapital bzw. Budget-Deckel, Währung, Risikostufe (Anzeige), letzter Wert/Gewinn, `run_id`, `needs_setup`.
- `create_account(name, mode, cash, preset=…)`, `reset_account` (Kassenbuch in Sicherung, Einstellungen bleiben),
  `delete_account` (Papierkorb), `export_account`/`import_account` (ZIP für Server-Umzug), `AccountLock` (ein Fenster je
  Konto; OS gibt Sperre bei Absturz frei), `launch_window` (weiteres Konto im eigenen Programmlauf).
- `sync_from_config` hält die Kontenauswahl (Art, Startkapital, Stufe) aktuell (`Controller.save`).

## Kontodepot (Simulation) – ein dauerhafter Lauf
- `Controller.account_mode` = aktives Konto + Simulation + keine eigene Konfig-Datei.
- `account_run_id()` = der Lauf des Kontos (unabhängig von geänderten Einstellungen); `start()` setzt ihn immer fort.
- Beobachten: `watch()` lädt den Lauf pausiert → Kurse und Bestand sichtbar, kein Handel. Handeln: `_want_trading` →
  `resume`. „Autopilot anhalten“ = `pause` (Bestand bleibt). „Alles verkaufen“ = `stop(flatten=True)`.
- Startgeld kommt aus dem Kassenbuch (`run.starting_cash`), nicht aus geänderten Einstellungen.
- Testbetrag ändern (einzahlen/abheben) = Kassenbuch-`deposit`, kein Gewinn/Verlust.
- „Seit letztem Besuch“: `visit_baseline` (Wert beim letzten Öffnen) in Übersicht und Kontenauswahl.

## Broker-Konten
- Jeder Start = neuer Lauf; Bestand kommt vom Broker. Mit Budget-Deckel nur eigene Positionen aus allen Läufen
  (`store.fills_for_account(mode, broker)`), Ergebnis über Neustarts gespeichert. Siehe [[regeln/echtgeld]].

## Vergleichsdepots (Extras)
`extras.compare` = Liste von Stufen; laufen beim Start als virtuelle Depots mit gleichen echten Kursen
(`Controller._start_compare`, Checkpoint `__compare__/run:<stufe>`), ohne Berichte. Seite „Vergleich“ (klassisch).
