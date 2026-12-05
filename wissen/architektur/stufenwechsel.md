---
tags: [architektur, stufen, stufenwechsel]
---
# Stufenwechsel ohne Ausverkauf (seit 4.1)

Zurück: [[start]] · Stufen: [[architektur/stufen]] · Engine: [[architektur/engine]]

## Problem vorher
Im Konto ging ein Wechsel nur über Stopp = „Alles verkaufen“; Werte, die nicht zur neuen Stufe gehörten, blieben
ohne Kurse liegen (nie verkauft, mit Kaufkurs bewertet). Gleiches galt nach der automatischen Umstellung in 3.5.

## Bausteine
- `traid/levelswitch.py`: `plan_switch(cfg, key, snap, auto_symbols, name_of, running) -> SwitchPlan` (keep / sell /
  manual / new / drop, `lines()`, `as_dict()`; `new` = bisher nicht in der Auswahl, `drop` = fällt weg und liegt
  nicht im Depot – seit 4.2), `with_level`, `level_symbols`, `current_level`, `level_title`,
  `leftover_candidates(store, cfg)` (Broker-Konto vor dem Start, für die ECHTGELD-Bestätigung).
- Engine: `_find_leftovers` (bei `resume_run` und Broker-`start_run`): gehaltene Werte außerhalb `self.symbols` →
  `_extra` (bekommen Kurse über `_update_extra_prices`), davon selbst gekaufte (`Store.auto_traded_symbols`, Tag
  ≠ „manuell“) → `_leftover` (Menge). `_unwind_leftovers` (Schritt 1b in `live_tick`): nur bei RUNNING und offenem
  Markt (Krypto immer), Haltefrist beachten, Auftrags-Tag `umstellung`, Simulator sofort ausführen; Rückgabe True,
  solange solche Aufträge offen sind → Käufe warten. Budget-Deckel zählt Altbestand mit (`managed_symbols`).
  Meldungen „Stufenwechsel: …“ und „Stufenwechsel abgeschlossen …“ (Ereignis-Daten `kind: umstellung`).
- `Controller.level_plan(key, name_of)`; `Controller.start(paused=True)` für angehaltene Broker-Konten.
- Seit 4.2 verallgemeinert: `levelswitch.plan_for(cfg, new_cfg, …)` (beliebige Häkchen, `key` = passende Stufe oder
  None), `Controller.selection_plan`, `TraidApp.switch_config(new_cfg, titel)` (von `switch_level` und
  „Was der Autopilot kaufen darf“ genutzt).
- `TraidApp.switch_level(key, live_confirmed, saved)`: speichern → bei Konto `stop` + `_reload_account(trading)`
  (gleiches Kassenbuch), bei Broker `_restart_after_level`. Echtgeld läuft → nur mit `live_confirmed`.
- `TraidApp.open_level_switch(preselect)`: Dialog (PIN bei Broker), Echtgeld: erst speichern, dann
  `LiveConfirmDialog`, bei Abbruch alte Einstellungen zurück. `web_level(key)`: Simulation direkt, sonst 202.
- Neue Oberfläche: Knopf „Stufe X · wechseln“ in der Übersicht, „Wechseln …“ in den Einstellungen →
  `levelDialog` (GET `level/plan`, POST `level`). Bestand zeigt „wird verkauft (Stufenwechsel)“ (`leaving`) und
  „Kauft zum nächsten Handelszeitpunkt: …“ (`pendingText`).
- Klassisch: Knopf unten rechts (einfache Übersicht) bzw. „Stufe wechseln …“ (genaue Übersicht).

## Tests
`tests/test_stufenwechsel_v41.py` (Engine-Abläufe mit fester Kursquelle, Vorschau, Kraken, Oberfläche, Dialog,
ECHTGELD-Liste).
