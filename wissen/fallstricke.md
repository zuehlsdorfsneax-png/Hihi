---
tags: [fallstricke, fehler, lernen]
---
# Fallstricke (haben schon Zeit gekostet)

Zurück: [[start]]. Neue Fallen hier ergänzen – kurz: Symptom → Ursache → Lösung.

## Tk / Oberfläche
- **Methode `_name` in einem Tk-Fenster** → „'str' object is not callable“. Tk setzt `self._name` selbst. Keine
  eigenen Namen wie `_name`, `_w`, `children`, `master`, `tk` verwenden. (4.1, `level_dialog`)
- **Zeitreise zeigt Ergebnis erst nach Fensterwechsel** → Rechen-Thread hält das GIL, Tk-Aufrufe warten je bis
  5 ms. Lösung: kooperative Pausen (`hold()`, `_make_room`), schwere Zeichnungen drosseln. ([[architektur/zeitreise]])
- **`after`-Rückrufe nach `destroy`** → „invalid command name …“/TclError. Alle IDs beim Schließen abbrechen;
  `_web_loop` fängt TclError. In Tests sind solche Meldungen nach `destroy` harmlos.
- **Unter Linux fehlt das €-Zeichen** in Tk-Bildschirmfotos (Schrift) – kein Programmfehler.
- **Neue Oberfläche:** nie `innerHTML`; Stil über `element.style` (CSP); Konsolenfehler mit Playwright prüfen.
- **Playwright `text=…` trifft auch Hinweistexte** mit demselben Wort (4.2: „Übernehmen …“ stand auch im Hinweis) →
  Knöpfe mit `button:has-text("…")` anklicken.
- **Abgelehnte Aufträge (HTTP 409)** meldet der Browser als Konsolenfehler „Failed to load resource“ – gewollt;
  Testskripte filtern sie (`experte.js`).
- **CSS-Spezifität:** `table.t th { text-align: left }` überstimmte `th.num` → eigene Regel `table.t th.num`.
- **Zahlen aus `parse_amount`** sind float → `Decimal(str(50.0))` = „50.0“; für die Anzeige `normalize()` + `"f"`.
- Neue Ereignisarten erscheinen in „Wichtiges“ nur, wenn `views_main.important_event` sie kennt (z. B. Daten
  `kind: umstellung`).
- **Neue Zeilen-Art in der Wechsel-Vorschau** (`SwitchPlan.lines()`) braucht Einträge in `MARK`/`colors`
  (ui/level_dialog.py, sonst KeyError) und `PLAN_MARK` (app.js).
- **„Neu dazu“ war bis 4.1 falsch**, wenn ein Wert schon zur alten Stufe gehörte, aber nicht im Depot lag →
  `plan_for` vergleicht seit 4.2 auch mit der alten Auswahl (`new`/`drop`).

## Engine / Daten
- **`self.history` ist ein defaultdict** – schon das Lesen `self.history[sym]` legt einen leeren Eintrag an, und der
  landet im `universe` der Strategien. Für Werte außerhalb der Stufe eigene Strukturen nutzen (`_extra_closes`).
- **Simulator führt Aufträge erst bei `process_price` aus** – soll Geld sofort frei sein (Verkauf vor Kauf), danach
  `_sim_fill_at_prices(now)` + `_collect_fills()` aufrufen.
- **Werte außerhalb der Stufe** bekamen bis 4.0 keine Kurse und wurden nie verkauft (auch nach der automatischen
  Stufen-Umstellung in 3.5). Seit 4.1 `_find_leftovers`/`_unwind_leftovers`.
- **Strategie-Zustand einer anderen Regel** nicht laden (`strategy_key`-Prüfung, 4.1).
- **Abgeschnittene Depotkurve** (nur letzte 5000 Punkte) verfälschte Bild, größten Rückgang und Zählungen →
  `metrics.thin_curve` und laufende Kennzahlen (4.0).
- **Autopilot erzwingt `poll_seconds ≥ 120`** (effective_config) – Tests können das nicht beschleunigen; der erste
  Zyklus läuft aber direkt nach der Aufwärmphase, Befehle wecken die Schleife (`_wake`).
- **Anzeige-Kurse kommen immer von Yahoo** – bei künstlichen Kursen ergab das absurde Werte; seit 4.1 bei
  `synthetic` abgeschaltet.

## Tests / CI
- **Künstliche Kurse „alt“ am Wochenende** → Käufe blockiert, Tests scheitern nur an manchen Tagen. Lösung:
  `risk.max_data_age_seconds = 0` und, wo ein Signal gebraucht wird, feste Kursquelle (`RisingFeed`).
- **Windows-CI hängt bis Timeout**, wenn ein Test ein echtes Infobereich-Symbol erzeugt → eigenen `Controller()`
  an `TraidApp` übergeben.
- **Gleiche Versionsnummer = kein neues Release.** Nachträge vor dem Veröffentlichen: Lauf abbrechen, neu pushen.
- `gh pr`, `gh run` gesperrt – nur `gh api`.
- `Account` hat `risk` (Name der Stufe, Anzeige), kein Feld `preset`; `Account.has_pin()` ist eine Methode.
- Erwartete Kurswerte in Tests: Balken gelten erst nach Ablauf (`ts + 1 Tag ≤ jetzt`) als fertig – bei Tagesbalken
  um 16 Uhr ist der Kurs am Vormittag der Schluss von **vorgestern** (Dienstagsbalken ist erst Mittwoch 16 Uhr fertig).
  Mehrfach falsch erwartet – vorher nachrechnen.
- **Krypto-Kauf von Hand im Xetra-Depot am Wochenende** wurde bis 4.1 von der Risikoprüfung abgelehnt (Börse zu);
  seit 4.2 kommen von Hand gehandelte Krypto-Werte in `always_open_symbols`.
