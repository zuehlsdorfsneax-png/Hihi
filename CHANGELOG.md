# Änderungen

## 1.0.0 – 01.12.2026
- Erste Version: Backtest, Simulation mit Live-Kursen, Broker-Papier (Alpaca, IBKR) und Echtgeld.
- Long, Short, Hebel (Margin) mit Sollzinsen/Leihgebühr und Margin Call im Simulator.
- Daytrading (Glattstellen vor Handelsschluss), Swing und Halten.
- Strategien: Trend, Rückkehr zum Mittel, Ausbruch, RSI, logistische Regression, Kaufen & Halten, Bargeld, nur manuell.
- Risikogrenzen: Hebel, Positionsgröße, Orderwert, Tagesverlust, Drawdown, Orders/Tag, Kursalter, PDT.
- Not-Aus (Knopf, Datei `STOP`), Wiederaufnahme eines Simulationslaufs nach Absturz.
- SQLite-Kassenbuch mit atomaren, idempotenten Buchungen, tägliches Backup, CSV-Export.
- Windows-Oberfläche (Tkinter) in Hell/Dunkel, Kommandozeile, PyInstaller-/Inno-Setup-Build.
