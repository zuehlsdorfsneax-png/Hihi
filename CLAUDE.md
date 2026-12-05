# TRAID – Einstieg für KI-Assistenten

Dieses Projekt hat einen Wissensspeicher im Obsidian-Format: **`wissen/start.md` zuerst lesen.** Dort steht, welche
Notiz du für welche Aufgabe brauchst. Lies nur die passenden Notizen, nicht alles – das spart Kontext.
Für genaue Stellen im Code: `wissen/codekarte/` (erzeugt, mit Zeilennummern) durchsuchen, dann gezielt die Datei öffnen.

## Feste Regeln (Kurzfassung – vollständig in `wissen/regeln/harte-regeln.md`)
- Mit dem Nutzer immer **Deutsch** sprechen, Alltagssprache, kurz. Er ist kein Programmierer und diktiert oft
  (Tippfehler wohlwollend lesen). Er muss den Wissensspeicher nicht verstehen – der ist für KI.
- **Echtes Geld:** nie aus der neuen Oberfläche oder vom Handy starten; Start nur mit Wort `ECHTGELD`, Häkchen,
  Budget-Deckel und Höchstbetrag je Auftrag (PIN optional). Kraken-Schlüssel ohne Auszahlungsrecht. Details:
  `wissen/regeln/echtgeld.md`.
- **Keine Geheimnisse** in Dateien, Commits, Einstellungen oder Datenbank (nur keyring/Umgebung).
- **Ehrlich:** Gewinn ist nie garantiert. Strategien/Parameter nur übernehmen, wenn gemessen besser.
- **Git:** nur auf dem Branch arbeiten, den die Sitzung vorgibt; kein Pull Request ohne Auftrag; Commit-Zeilen der
  Sitzung anhängen. Release = Versionsnummer in 3 Dateien erhöhen und pushen (`wissen/regeln/git-und-release.md`).
- **Nach jeder Änderung:** Tests (`wissen/ablaeufe/tests.md`), Codekarte neu erzeugen
  (`python wissen/werkzeuge/codekarte.py`), betroffene Notizen und `wissen/stand.md` nachführen.
