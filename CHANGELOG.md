# Änderungen

## 1.1.0 – 01.12.2026
- **Autopilot (reiner Auto-Modus):** wählt Strategie, Aufteilung und Zeitpunkt selbst. Schatten-Depots mit monatlicher walk-forward-Auswahl, Risikoprofile, Anlagekörbe (Welt-Portfolio, klassisch, Aktien, USA, eigene).
- Neue Strategien: Trendfilter mit Risikosteuerung, Momentum-Rotation. Portfolio-Gewichte je Wert.
- Live-Markt mit echten Yahoo-Kursen geprüft:
  - abgeschlossene Kerzen nach Datenstand der Quelle (Xetra ~15 Min. verzögert)
  - Signale außerhalb der Handelszeit werden zur Eröffnung ausgeführt
  - Startaufstellung
  - Ausfall einzelner Symbole stoppt nicht mehr den ganzen Lauf
- Einfache Oberfläche:
  - Übersicht in Alltagssprache mit Schatten-Depot-Vergleich
  - Charts mit Kauf-/Verkaufsmarkern und 200-Tage-Linie
  - Einrichtungsassistent
  - Hinweisfenster
  - einfache und Expertenansicht
- `traid autopilot` (ohne Fenster) und `scripts/autostart_windows.ps1` für den Start bei der Anmeldung.
- Forschung mit echten Tageskursen 2000–2026 (README, Abschnitt 2b).

## 1.0.0 – 01.12.2026
- Erste Version: Backtest, Simulation mit Live-Kursen, Broker-Papier (Alpaca, IBKR) und Echtgeld.
- Long, Short, Hebel (Margin) mit Sollzinsen/Leihgebühr und Margin Call im Simulator.
- Daytrading (Glattstellen vor Handelsschluss), Swing und Halten.
- Strategien: Trend, Rückkehr zum Mittel, Ausbruch, RSI, logistische Regression, Kaufen & Halten, Bargeld, nur manuell.
- Risikogrenzen: Hebel, Positionsgröße, Orderwert, Tagesverlust, Drawdown, Orders/Tag, Kursalter, PDT.
- Not-Aus (Knopf, Datei `STOP`), Wiederaufnahme eines Simulationslaufs nach Absturz.
- SQLite-Kassenbuch mit atomaren, idempotenten Buchungen, tägliches Backup, CSV-Export.
- Windows-Oberfläche (Tkinter) in Hell/Dunkel, Kommandozeile, PyInstaller-/Inno-Setup-Build.
