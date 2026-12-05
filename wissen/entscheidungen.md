---
tags: [entscheidungen, geschichte]
---
# Entscheidungen (warum TRAID so ist)

Zurück: [[start]]. Details je Version: CHANGELOG.md und README „Neu in Version …“.

| Version | Entscheidung | Warum |
|---|---|---|
| 1.0–1.3 | Ein Rechenkern für Backtest und Live; Geld als Decimal; SQLite-Kassenbuch | Fahrplan: nachvollziehbar, centgenau, kein Unterschied Test/Echt |
| 1.4–1.5 | Autopilot mit Häkchen statt Strategie-Wahl; Steuer-Schätzung; Splits/Dividenden | Nutzer will einfach; Ergebnisse ehrlich nach Steuern |
| 1.6–1.8 | Echtgeld ab 10 € über Kraken; Maker-first; Budget-Deckel dauerhaft; täglicher Abgleich | Kleiner Einstieg; Gebühren gemessen; Verluste dürfen nicht „vergessen“ werden |
| 1.7 | Short nur Krypto im Abwärtsjahr | Aktien-Short gemessen schlechter |
| 1.9 | Stufe Maximal: Supertrend, Hebel nur bei Gier | Höchste gemessene Rendite; Hebel dauerhaft = zu tiefe Einbrüche |
| 2.0 | Zeitreise mit echtem Programmablauf | Zuschauen statt nur Zahlen |
| 2.2 / 3.6 / 4.0 | Design ohne „KI-Look“ (Fluent-artig, ruhig) | Wunsch des Nutzers |
| 2.3 | Konten mit dauerhaftem Depot, Beobachten-Modus | wie bei einer Bank; Bestand bleibt über Neustarts |
| 2.6–2.7 | Clever (Anteil im Risiko), Kursprüfung, Selbstkontrolle, Prüfstand | Schutz in unbekannten Lagen, gemessen |
| 3.0 | Bausteine (feste Anteile Maximal-Regel + Sicher) | gemessen besser als Strategiewechsel |
| 3.1–3.3 | Server- und Tagesbetrieb, Handy-Befehle über ntfy | läuft ohne PC; kein VPN, keine Kreditkarte |
| 3.4 | Sicherheitsprüfung Echtgeld-Weg/Datenschutz | Kritiker-Review auf Wunsch |
| 3.5 | Nur 5 Stufen; Rest „retired“ mit Nachfolger | alle gleich gemessen; nur was etwas bringt |
| 3.6 | Schwankungs-Bremse (vol_target 0.8) in Maximal; breite Trendfolge verworfen | gemessen in unbekannter Welt (research/zukunft.py) |
| 4.0 | Web-Oberfläche (pywebview/WebView2) statt nur Tk; Tk bleibt Rückfall | „Interface stark anheben“; Rechenkern unverändert |
| 4.0 | Alarme, Preisband, Wiederholungsbremse | Lücken laut Recherche (FIA/ESMA, docs/RECHERCHE_40.md) |
| 4.1 | Stufenwechsel ohne Ausverkauf; Altbestand verkaufen, Gemeinsames behalten | Wunsch des Nutzers; vorher blieben Werte verwaist |
| 4.1 | Nur selbst gekaufte Werte verkaufen (nicht „Handel von Hand“, nicht Broker-Eigenbestand) | Eigentum des Nutzers nie anfassen |
| 4.1 | Wissensspeicher `wissen/` + CLAUDE.md | weniger Kontext je Sitzung, nichts vergessen |
| 4.2 | Expertenansicht auch in der neuen Oberfläche (Handel, Positionen, Signale, Risiko, Anlage-Häkchen) | Wunsch: „wo man mehr sieht“, Aktien/Krypto kaufen |
| 4.2 | Handel von Hand auch bei angehaltenem Autopiloten | Pause soll nur den Autopiloten stoppen; Not-Aus sperrt weiter |
| 4.2 | Werte in fremder Währung nicht handelbar (keine Umrechnung) | Konto rechnet in Euro; wie klassische Suche |
| 4.2 | Echtgeld-Aufträge von Hand nur im klassischen Fenster | Regel: Echtgeld nie direkt aus der neuen Oberfläche |
| 4.2 | Aktien außerhalb der Börsenzeit ablehnen statt vormerken | einfach und ehrlich; Vormerken wäre neuer Auftragsweg |

Gemessen und verworfen (Auswahl): kurzfristige Strategien/Daytrading nach Kosten, Aktien-Short, Dauer-Hebel,
Gewinnmitnahme-Regeln, Eröffnungs-Strategien, ML/Gradient Boosting als Autopilot-Kandidat, breite Trendfolge als
Baustein. Belege in README und `research/ergebnisse/`.
