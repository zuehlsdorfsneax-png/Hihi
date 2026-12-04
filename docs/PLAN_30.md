# Plan Version 3.0

Stand 04.12.2026 – aus deinem Wunsch „großer Fortschritt: Algorithmus oder Oberfläche, kleinere Spalten“.

Grundregeln bleiben:
- Ein neuer Algorithmus kommt nur ins Programm, wenn er gemessen besser ist:
  - mehrere Zeiträume (2018–2026, ab 2022, 2018–2021)
  - Live-Simulation über den echten Programmablauf
  - Prüfstand für unbekannte Lagen (`research/robust.py`)
- Echtes Geld nur nach Tippen von „ECHTGELD“, mit Budget-Deckel und Höchstbetrag je Auftrag. Gewinn ist nie garantiert.

## A – Algorithmus: Bausteine

**Idee:** „Clever“ ließ bisher 70 % des Geldes als Bargeld liegen. Neu kann eine Stufe aus **Bausteinen** bestehen. Das sind mehrere Regeln mit festen Anteilen in einem Depot:

| Baustein | Anteil | Werte | Regel |
|---|---|---|---|
| Maximal-Regel | 30 % | Nasdaq-100, Bitcoin, Ether | Supertrend, Hebel nur in Gier-Phasen |
| Nur sehr sicher | 70 % | Geldmarkt, Staatsanleihen, Gold | Autopilot „vorsichtig“ |

- **A1 Rechenkern:**
  - Strategie „Bausteine“ (`traid/strategies/sleeves.py`): eigene Werte, eigener Zustand und eigener Hebel je Baustein
  - der sichere Baustein nutzt nie Kredit; Short nur, wo erlaubt
  - die Selbstkontrolle verkleinert den sicheren Baustein nicht
- **A2 Messen:** echte Tageskurse, Live-Simulation, künstliche Krisen (neu: sichere Werte und das Szenario „Alles fällt“ wie 2022), nie benutzte echte Zeiten, Einstellungen ±30 %.
- **A3 Übernahme:** „Clever“ wird zu „Clever 3.0“, nur wenn alles besser oder gleich ist.
- **A4 Bestehende Clever-Simulationen** wechseln beim Öffnen auf die neue Fassung (mit Hinweis). Echtgeld-Konten wechseln nie von selbst.

## B – Oberfläche: kompakter

- **B1 Tabellen:**
  - Spaltenbreite nach Inhalt statt fester Breite
  - kürzere Überschriften
  - Spalten per Rechtsklick ein- und ausblenden (gemerkt)
  - auf schmalen Fenstern unwichtige Spalten automatisch ausblenden
- **B2 Dichte:** Umschalter „Kompakt/Normal“ mit kleineren Zeilen und Abständen, automatisch kompakt bei kleinen Fenstern.
- **B3 Kleine Bildschirme:** alle Seiten bei 1366×768 und 1280×720 (entspricht 1920×1080 bei 150 % Skalierung) prüfen; nichts abgeschnitten, keine waagerechte Rollleiste nötig.
- **B4 Bausteine sichtbar:**
  - Übersicht und Bericht zeigen je Baustein Anteil, Wert und Ergebnis
  - Schnellwahl und Assistent erklären Clever 3.0

## C – Version 3.0.0

Tests, Bildschirmfotos, README „Neu in Version 3.0“, CHANGELOG, Release.

## Stand

| Abschnitt | Stand |
|---|---|
| A1 Rechenkern „Bausteine“ | ✅ Version 3.0.0 |
| A2 Messen | ✅ besser in allen Zeiträumen und auf dem Prüfstand (außer „Alles fällt“, siehe README) |
| A3/A4 Übernahme, Umstellung | ✅ Clever 3.0, alte Clever-Simulationen werden umgestellt |
| B1–B4 Oberfläche | ✅ Tabellen, Dichte, kleine Bildschirme, Bausteine sichtbar |
| C Release | ✅ Version 3.0.0 |
