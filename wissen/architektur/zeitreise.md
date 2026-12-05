---
tags: [architektur, zeitreise]
---
# Zeitreise (traid/timetravel.py)

Zurück: [[start]] · Engine: [[architektur/engine]]

- `TimeTravel(cfg, start_day, end_day, cash, seconds_per_day, …)`: echte Engine mit Simulator und Wiedergabe-Kursquelle
  (data/replay.py) in eigenem Thread; Uhr läuft Tag für Tag, Tempo von 1× bis „Maximum“ (0 s/Tag). Ergebnis im
  Speicher (`reports_enabled = False`, keine Alarme, eigenes `Store`), nicht im Kontodepot.
- `apply_preset(cfg, key)`: mit einer anderen Stufe reisen. Neue Oberfläche: `tt/start|pause|stop|speed`.
- **GIL-Fix (4.0):** bei „Maximum“ blockierte der Rechen-Thread die Oberfläche (Aktualisierung 1–1,6 s, Fenster
  zeichnete erst nach Fensterwechsel neu). Jetzt: `hold()` (Kontextmanager, Rechnen pausiert während die
  Oberfläche zeichnet), `_make_room` (bei 0 s/Tag alle 40 ms 4 ms Pause), schwere Zeichnungen höchstens 1×/s,
  Ergebnis-Zeile + Hinweis sofort (`result_text()`).
- Kennzahlen über die ganze Reise: `max_dd` (laufend mitgeführt), `fill_count`; Kurve mit `metrics.thin_curve`
  ausgedünnt statt abgeschnitten (vorher nur letzte 5000 Punkte → Reise ab 2019 begann im Bild 2023).
- Zeitreise-Bericht zum Weitergeben: traid/analysis_report.py.
- Tests: `tests/test_timetravel_v20.py`, `tests/test_zeitreise_v40.py` (Wellen-Kursquelle `WaveData`).
