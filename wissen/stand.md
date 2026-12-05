---
tags: [stand, aktuell]
---
# Stand (laufend aktualisieren)

Zurück: [[start]] · Warum-Fragen: [[entscheidungen]]

## Aktuelle Version: 4.1.0 (05.12.2026)
- **4.1:** Stufe wechseln, ohne alles zu verkaufen – Vorschau, nur Unterschiede handeln, Altbestand-Logik in der
  Engine ([[architektur/stufenwechsel]]). ECHTGELD-Bestätigung listet Verkäufe nach Stufenwechsel.
- **4.0:** neue Oberfläche (HTML/CSS/JS, pywebview + WebView2), Zeitreise-Anzeige repariert (GIL), Alarme,
  Preisband, Wiederholungsbremse, Kennzahlen Sortino/Calmar/Durststrecke/Monatsrenditen.
- **3.6:** Schwankungs-Bremse in „Maximal“ (`vol_target 0.8`), ruhigere Oberfläche. **3.5:** Stufen bereinigt
  (nur noch Sicher, Ruhig, Clever, Mutig, Maximal; alte Stufen „retired“).

## In Arbeit
- **4.2 (geplant):** Expertenansicht in der neuen Oberfläche: Handel von Hand (Suche nach Aktien/ETFs/Krypto, Kauf/
  Verkauf), Positionen/Aufträge/Signale/Risiko, Auswahl „was der Autopilot kaufen darf“.

## Was die neue Oberfläche (noch) nicht kann – dafür öffnet sie das klassische Fenster
- Broker verbinden, API-Schlüssel, PIN festlegen, Echtgeld-Start, Stufenwechsel bei Broker-Konten (Bestätigung),
  Handy-Einstellungen (Kanal einrichten), Sparplan, Steuer-Einstellungen, Konten vergleichen, Nachrichten-Radar,
  Strategien & Backtest, Experten-Seiten (bis 4.2).

## Bekannte Grenzen / offene Ideen
- Unter Windows nur per CI geprüft (EXE-Selbsttest, WebView2-Fenstertest); keine echte Windows-Bedienung durch KI.
- Ereignistexte der Engine nennen teils Symbole (`BTC-EUR`) statt Klarnamen.
- Yahoo-Kurse inoffiziell, Xetra ~15 Min. verzögert; Anzeige-Kurse alle 20 s nur für die Oberfläche.
- Simulator ohne Orderbuch (Teilausführungen/Liquidität vereinfacht).
- README „12. Bekannte Grenzen“ ist teils veraltet (Steuer wird seit 1.4 geschätzt, Splits/Dividenden seit 1.5 gebucht).
