---
tags: [ablaeufe, ci, windows, release]
---
# Windows-Build (GitHub Actions)

Zurück: [[start]] · Regeln: [[regeln/git-und-release]]

Workflow `.github/workflows/windows-build.yml`, läuft bei Push auf `claude/**`, `main`, `master`, bei
veröffentlichten Releases und von Hand. Job-Limit 45 Min.

## Schritte
1. Python einrichten, `Abhängigkeiten installieren` (requirements-dev).
2. `Tests` (ganze Reihe unter Windows, Limit 30 Min.).
3. `EXE bauen (PyInstaller)` mit `TRAID.spec` (alle `traid`-Module via `collect_submodules`, Daten
   `traid/webui/static`, pywebview/pythonnet/clr_loader).
4. `Selbsttest der fertigen EXE` (`TRAID.exe selftest`, prüft u. a. „Neue Oberfläche“).
5. `Fenster der neuen Oberfläche (WebView2) prüfen`: `TRAID.exe fenstertest` – Exit 0 = WebView2-Fenster,
   2 = Edge-App-Fenster, 3 = keins (Schritt darf scheitern, Log lesen!).
6. `Installer bauen (Inno Setup)` (`installer/TRAID.iss`), `Portable ZIP und Prüfsummen`.
7. `Version und Release-Text bestimmen`: Version aus `traid/__init__.py`; CHANGELOG-Abschnitt → Release-Text.
8. Artefakt hochladen (90 Tage); wenn `vX.Y.Z` noch nicht existiert: Release veröffentlichen (Setup, ZIP, SHA256SUMS).

## Überwachen (ohne `gh run`)
- Lauf finden: `gh api "repos/zuehlsdorfsneax-png/Hihi/actions/runs?head_sha=<sha>"`.
- Schritte: `gh api repos/zuehlsdorfsneax-png/Hihi/actions/runs/<id>/jobs --jq '.jobs[0].steps[]'`.
- Log eines Jobs: `gh api repos/zuehlsdorfsneax-png/Hihi/actions/jobs/<job_id>/logs` (Text).
- Warten mit Monitor/Hintergrund-Schleife (alle ~45 s), nicht im Vordergrund schlafen.
- Abbrechen: `gh api -X POST …/actions/runs/<id>/cancel`.

## Bekannte Probleme
- Tk-Test mit echtem Infobereich-Symbol hielt pytest unter Windows am Leben → Job-Timeout (4.0). Lösung: eigenen
  `Controller()` übergeben, Infobereich mit Attrappe testen.
- Tests, die vom Datum/Wochentag abhängen, können nur an manchen Tagen scheitern → feste Kursquellen.
