---
tags: [regeln, git, release, ci]
---
# Git, Versionen, Release

Zurück: [[start]] · Build-Details: [[ablaeufe/windows-build]]

## Git
- Repository `zuehlsdorfsneax-png/Hihi`. Arbeiten nur auf dem Branch, den die Sitzung vorgibt (bisher immer
  `claude/loving-cray-dh3bmn`). Kein Pull Request, außer der Nutzer verlangt ihn.
- Push: `git push -u origin <branch>`, bei Netzfehlern bis zu 4× mit Pause wiederholen.
- Commit-Text auf Deutsch, erste Zeile „Version X.Y.Z: Kurzbeschreibung“ oder „Bereich: was“. Am Ende die
  Zuordnungszeilen, die die Sitzung vorgibt (Co-Authored-By / Claude-Session). Keine Modellnamen.
- Nie committen: Schlüssel, `settings.json`, `*.db`, Logs (siehe `.gitignore`).
- GitHub nur über `gh api` (REST). `gh pr`, `gh run` u. ä. sind in der Cloud-Umgebung gesperrt.

## Version und Release (automatisch)
1. Versionsnummer in **drei** Dateien erhöhen: `traid/__init__.py` (`__version__`), `pyproject.toml`,
   `installer/TRAID.iss` (`AppVersion`).
2. `CHANGELOG.md`: neuer Abschnitt ganz oben, Format `## X.Y.Z – TT.MM.JJJJ – Titel`. **Dieser Abschnitt wird der
   Release-Text.** `README.md`: Abschnitt „### Neu in Version X.Y“ vor dem der Vorversion (ab Zeile ~159).
3. Push → Workflow `.github/workflows/windows-build.yml` (Windows): Tests → EXE → EXE-Selbsttest → WebView2-Fenstertest
   → Installer → ZIP/Prüfsummen → wenn es `vX.Y.Z` noch nicht gibt: Release mit Setup, ZIP, SHA256SUMS.
4. **Gleiche Versionsnummer = kein neues Release.** Will man nach dem Push noch etwas ins Release nehmen: den laufenden
   Build abbrechen (`gh api -X POST repos/<o>/<r>/actions/runs/<id>/cancel`), dann neu pushen. Sonst Version erhöhen.
5. Überwachen: `gh api repos/zuehlsdorfsneax-png/Hihi/actions/runs?head_sha=<sha>` → Lauf-ID;
   Schritte: `.../actions/runs/<id>/jobs` → `.jobs[0].steps[]`. Ein Lauf dauert ~25–35 Min. (Tests ~15).
6. Downloads für den Nutzer immer: `https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe`.

## Versionen bisher (Kurz)
Siehe [[entscheidungen]] für das Warum. Aktuell: [[stand]].
