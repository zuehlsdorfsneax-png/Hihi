---
tags: [ablaeufe, checkliste]
---
# Checkliste: neue Funktion bis zum Release

Zurück: [[start]]

1. **Verstehen:** [[stand]], passende Architektur-Notiz, Codekarte. Bei Handelslogik zuerst einen kleinen Versuch
   (Engine direkt mit fester Kursquelle, siehe [[ablaeufe/tests]]) – Problem nachweisen, dann ändern.
2. **Messen statt meinen:** Rendite-Änderungen nur mit `research/` und nur übernehmen, wenn besser
   ([[regeln/harte-regeln]]).
3. **Konfig-Feld?** Hash-Regeln beachten ([[architektur/konfiguration]]).
4. **Beide Oberflächen** bedenken: neue Oberfläche (bridge-Route, `data.py`, `app.js`, `app.css`) und klassische
   (Tk). Echtgeld-Aktionen nie direkt aus der neuen Oberfläche ([[regeln/echtgeld]]).
5. **Texte** Deutsch, einfach, ehrlich ([[regeln/stil]]).
6. **Tests** schreiben (neue Datei `tests/test_<thema>_v<version>.py`), ganze Reihe grün, Selbsttest, pyflakes ohne
   neue Meldungen, Browser-Durchlauf (0 Konsolenfehler) bei Oberflächen-Änderungen.
7. **Doku:** README „Neu in Version X.Y“ (Vorher/Jetzt/Ehrlich), CHANGELOG-Abschnitt (wird Release-Text).
8. **Wissensspeicher:** `python wissen/werkzeuge/codekarte.py`, betroffene Notizen, [[stand]],
   ggf. [[fallstricke]] und [[entscheidungen]].
9. **Version** in 3 Dateien, Commit, Push, CI überwachen, Release prüfen ([[regeln/git-und-release]]).
10. **Antwort an den Nutzer:** kurz, Deutsch, Release-Link, Bildschirmfotos, ehrliche Grenzen ([[nutzer]]).
