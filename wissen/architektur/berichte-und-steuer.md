---
tags: [architektur, berichte, steuer]
---
# Berichte, Kennzahlen, Steuer

Zurück: [[start]] · Codekarte: [[codekarte/kern]]

- **Tagesbericht + Lernjournal** (traid/report.py): Markdown je Tag in `reports/`, „Auffälligkeiten“; Engine
  `_maybe_daily_report`. **Wochen-/Monatsbericht** (report_period.py): HTML mit Grafik, Monatsrenditen,
  Käufen/Verkäufen, Steuer-Schätzung. **Testbericht zum Weitergeben** (analysis_report.py): Konto oder Zeitreise
  in einer Markdown-Datei. Neue Oberfläche: Seite „Berichte“ mit Vorschau (`/report`, Markdown escaped).
- **Kennzahlen** (traid/metrics.py): `compute_metrics` (Rendite, CAGR, Drawdown, Sharpe, Sortino, Calmar, Treffer,
  Ø je Verkauf, bester/schlechtester), `longest_drawdown_days`, `monthly_returns`, `thin_curve` (Min/Max je Eimer).
- **Steuer** (traid/tax.py): Schätzung nach deutschem Recht (Abgeltungsteuer + Soli + Kirchensteuer-Option,
  Freibetrag, Teilfreistellung für Fonds, Verlusttöpfe, Krypto/Gold privat: steuerfrei nach 1 Jahr). Keine
  Steuerberatung. `Controller.tax_estimate(snap)` (zwischengespeichert). Option Haltefrist: Engine `_tax_hold`.
- **Diagnosepaket** (traid/diagnostics.py): Logs, Einstellungen ohne Geheimnisse, Selbsttest.
- **Selbsttest** `python -m traid selftest` (JSON-Ausgabe, auch in der EXE): Kernfunktionen, neue Oberfläche,
  Kleinstbetrag.
