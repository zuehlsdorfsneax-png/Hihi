---
tags: [start, karte]
---
# TRAID – Wissensspeicher (Start)

Für KI-Assistenten geschrieben, die an TRAID weiterarbeiten. Ziel: mit wenig Kontext alles Wichtige finden, nichts
vergessen, nichts übersehen. Format wie Obsidian (Markdown, `[[Links]]`); der Ordner lässt sich als Obsidian-Vault öffnen.

**TRAID** ist ein Windows-Programm (Python), das selbstständig Kurse liest, nach einer Regel entscheidet und Aufträge
ausführt – in der Simulation mit virtuellem Geld, im Backtest, mit Broker-Demokonto oder mit echtem Geld (Kraken,
Interactive Brokers, Alpaca). Der Nutzer wählt eine **Stufe** (Sicher … Maximal), der **Autopilot** handelt.
Oberfläche: neue Web-Oberfläche im eigenen Fenster (seit 4.0) und die klassische Tkinter-Ansicht.
Aktueller Stand: [[stand]].

## So liest du diesen Speicher
1. [[regeln/harte-regeln]] – immer (kurz, nie brechen).
2. [[stand]] – was gerade gilt, was offen ist.
3. Die Notiz(en) zu deiner Aufgabe (Tabelle unten). Nur die.
4. Genaue Stellen: [[codekarte/index]] (generiert) durchsuchen, dann die Datei an der Zeile öffnen.
5. Vor dem Abschluss: [[ablaeufe/neue-funktion]] (Checkliste) und [[fallstricke]].

## Aufgabe → Notizen
| Aufgabe | Lies |
|---|---|
| Irgendetwas an Handel, Aufträgen, Positionen | [[architektur/engine]], [[architektur/risiko]], [[fallstricke]] |
| Stufen, Strategien, Rendite verbessern | [[architektur/stufen]], [[architektur/strategien]], [[regeln/harte-regeln]] (nur gemessen) |
| Einstellungen, neues Konfig-Feld | [[architektur/konfiguration]] (Hash-Regeln!) |
| Neue Oberfläche (HTML/JS) | [[architektur/oberflaeche-neu]], [[regeln/stil]], [[ablaeufe/entwicklungsumgebung]] |
| Klassische Oberfläche (Tk) | [[architektur/oberflaeche-klassisch]], [[fallstricke]] |
| Echtes Geld, Broker, PIN, Schlüssel | [[regeln/echtgeld]], [[architektur/broker]] |
| Konten, Depot, Kassenbuch | [[architektur/konten-und-depot]], [[architektur/datenbank]] |
| Stufe wechseln / Altbestand | [[architektur/stufenwechsel]] |
| Kursquellen, Suche, Stimmung, Nachrichten | [[architektur/kursdaten]] |
| Zeitreise | [[architektur/zeitreise]] |
| Handy, Alarme, Server, Tagesbetrieb | [[architektur/alarme-und-handy]] |
| Berichte, Steuer | [[architektur/berichte-und-steuer]] |
| Tests, Build, Release | [[ablaeufe/tests]], [[ablaeufe/windows-build]], [[regeln/git-und-release]] |
| Mit dem Nutzer reden | [[nutzer]], [[regeln/stil]] |
| Begriffe Deutsch ↔ Code | [[glossar]] |
| Warum ist etwas so? | [[entscheidungen]] |

## Alle Notizen
- **Regeln:** [[regeln/harte-regeln]] · [[regeln/echtgeld]] · [[regeln/git-und-release]] · [[regeln/stil]]
- **Architektur:** [[architektur/ueberblick]] · [[architektur/engine]] · [[architektur/konfiguration]] ·
  [[architektur/stufen]] · [[architektur/strategien]] · [[architektur/konten-und-depot]] · [[architektur/risiko]] ·
  [[architektur/datenbank]] · [[architektur/broker]] · [[architektur/kursdaten]] · [[architektur/oberflaeche-neu]] ·
  [[architektur/oberflaeche-klassisch]] · [[architektur/stufenwechsel]] · [[architektur/zeitreise]] ·
  [[architektur/alarme-und-handy]] · [[architektur/berichte-und-steuer]]
- **Abläufe:** [[ablaeufe/tests]] · [[ablaeufe/entwicklungsumgebung]] · [[ablaeufe/windows-build]] ·
  [[ablaeufe/neue-funktion]]
- **Querschnitt:** [[stand]] · [[nutzer]] · [[fallstricke]] · [[glossar]] · [[entscheidungen]]
- **Generiert:** [[codekarte/index]] (Werkzeug: `wissen/werkzeuge/codekarte.py`)

## Andere Quellen im Projekt
- `README.md` – Nutzer-Doku; Abschnitte „Neu in Version X“ erklären jede Version (neueste oben, ab Zeile ~159).
- `CHANGELOG.md` – alle Versionen; der Abschnitt der Version wird automatisch zum Release-Text.
- `docs/` – Recherchen und Pläne (`RECHERCHE_40.md`, `PLAN_30.md`, `SERVER.md`, `TAGESBETRIEB.md` …).
- `research/` – Mess-Skripte und Ergebnisse (`research/ergebnisse/`), Grundlage aller Rendite-Zahlen.

## Pflege (wichtig)
- Notizen kurz halten, Fakten mit Version („seit 4.1“). Veraltetes löschen statt anhängen.
- Nach Code-Änderungen: `python wissen/werkzeuge/codekarte.py` und die betroffenen Notizen anpassen, [[stand]] aktualisieren.
- Neue Erkenntnis, die Zeit gekostet hat → [[fallstricke]]. Neue Grundsatz-Entscheidung → [[entscheidungen]].
