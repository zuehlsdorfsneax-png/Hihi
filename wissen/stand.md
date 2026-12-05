---
tags: [stand, aktuell]
---
# Stand (laufend aktualisieren)

Zurück: [[start]] · Warum-Fragen: [[entscheidungen]]

## Aktuelle Version: 4.2.0 (05.12.2026)
- **4.2:** Expertenansicht in der neuen Oberfläche (Schalter, gilt für beide Oberflächen): Handel von Hand mit Suche,
  Kurs, Vorschau und Rückfrage (Euro-/Broker-Prüfung, Echtgeld → klassisch), Positionen, Signale, Risiko, „Was der
  Autopilot kaufen darf“ mit Vorschau. Engine: Handel von Hand auch bei Pause, Kurse für neu gekaufte Werte, Krypto von
  Hand rund um die Uhr. Wechsel-Vorschau: „Neu dazu“ nur wirklich neue Werte, dazu „Kauft TRAID ab jetzt nicht
  mehr“ (`SwitchPlan.drop`). Wissensspeicher `wissen/` angelegt.
- **4.1:** Stufe wechseln, ohne alles zu verkaufen – Vorschau, nur Unterschiede handeln, Altbestand-Logik in der
  Engine ([[architektur/stufenwechsel]]). ECHTGELD-Bestätigung listet Verkäufe nach Stufenwechsel.
- **4.0:** neue Oberfläche (HTML/CSS/JS, pywebview + WebView2), Zeitreise-Anzeige repariert (GIL), Alarme,
  Preisband, Wiederholungsbremse, Kennzahlen Sortino/Calmar/Durststrecke/Monatsrenditen.
- **3.6:** Schwankungs-Bremse in „Maximal“ (`vol_target 0.8`), ruhigere Oberfläche. **3.5:** Stufen bereinigt
  (nur noch Sicher, Ruhig, Clever, Mutig, Maximal; alte Stufen „retired“).

## In Arbeit
- Nichts Offenes. Ideen: Aufträge außerhalb der Börsenzeit vormerken (heute abgelehnt), offene Aufträge in der neuen
  Oberfläche stornieren, „Eigene Werte“ (custom_assets) aus der Suche in der neuen Oberfläche aufnehmen,
  Strategien & Backtest / Nachrichten / Vergleich in der neuen Oberfläche.

## Was die neue Oberfläche (noch) nicht kann – dafür öffnet sie das klassische Fenster
- Broker verbinden, API-Schlüssel, PIN festlegen, Echtgeld-Start, Stufenwechsel bei Broker-Konten (Bestätigung),
  Handy-Einstellungen (Kanal einrichten), Sparplan, Steuer-Einstellungen, Konten vergleichen, Nachrichten-Radar,
  Strategien & Backtest, Dashboard, „Eigene Werte“ für den Autopiloten, Risikosperre aufheben, Echtgeld-Aufträge von
  Hand (öffnen vorausgefüllt die klassische Handel-Seite).

## Bekannte Grenzen / offene Ideen
- Unter Windows nur per CI geprüft (EXE-Selbsttest, WebView2-Fenstertest); keine echte Windows-Bedienung durch KI.
- Ereignistexte der Engine nennen teils Symbole (`BTC-EUR`) statt Klarnamen.
- Yahoo-Kurse inoffiziell, Xetra ~15 Min. verzögert; Anzeige-Kurse alle 20 s nur für die Oberfläche.
- Simulator ohne Orderbuch (Teilausführungen/Liquidität vereinfacht).
- README „12. Bekannte Grenzen“ ist teils veraltet (Steuer wird seit 1.4 geschätzt, Splits/Dividenden seit 1.5 gebucht).
