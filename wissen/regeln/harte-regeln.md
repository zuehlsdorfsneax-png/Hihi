---
tags: [regeln, pflicht]
---
# Harte Regeln (nie brechen)

Zurück: [[start]]. Diese Regeln hat der Nutzer festgelegt oder sie schützen sein Geld. Im Zweifel: fragen statt brechen.

## Geld und Sicherheit
1. **Echtes Geld startet nur über die klassische Bestätigung**: Wort `ECHTGELD` eintippen, Häkchen „verstanden“,
   Budget-Deckel (`trading.capital_limit > 0`) und Höchstbetrag je Auftrag (`risk.max_order_value > 0`) gesetzt,
   PIN falls vorhanden. Kette und Schutzschichten: [[regeln/echtgeld]].
2. **Nie vom Handy und nie aus der neuen Oberfläche Echtgeld starten.** Handy darf nur anhalten oder NOT-AUS. Die neue
   Oberfläche öffnet für Echtgeld/Demokonto das klassische Fenster (HTTP 202) – auch beim Stufenwechsel.
3. **Kraken-Schlüssel ohne Auszahlungsrecht.** Die Engine verweigert Echtgeld, wenn `broker.can_withdraw()` wahr ist.
4. **Keine Geheimnisse** in `settings.json`, Datenbank, Logs, Commits, Tests: API-Schlüssel nur über keyring
   (Windows-Anmeldeinformationsverwaltung), Umgebungsvariablen oder Sitzung; auf dem Server `/etc/traid.env`
   (root, 600). Diagnosepakete enthalten keine Schlüssel.
5. **Eigene Bestände des Nutzers beim Broker nie anfassen.** Mit Budget-Deckel verwaltet TRAID nur, was es selbst
   gekauft hat (`_own_only`). Der Stufenwechsel verkauft nur selbst gekaufte Werte (nicht „Handel von Hand“).
6. **Die neue Oberfläche** lauscht nur auf `127.0.0.1`, verlangt den Zugangscode je Start und setzt nie `innerHTML`.

## Ehrlichkeit und Messung
7. **Gewinn ist nie garantiert** – in jeder Antwort, Oberfläche und Doku, wo Rendite erwähnt wird.
8. **Strategien, Stufen, Parameter nur übernehmen, wenn gemessen besser** (Backtest mit Vorlauf, Live-Simulation,
   Prüfstand; siehe [[architektur/stufen]], `research/`). Gemessen-und-verworfen ebenfalls dokumentieren.
9. Zahlen in Oberfläche/Doku nur aus Messungen, mit Zeitraum und „vor Steuern“, „Vergangenheit – keine Vorhersage“.
10. Nichts als getestet ausgeben, was nicht getestet ist (z. B. „unter Windows nicht selbst bedient“ sagen).

## Zusammenarbeit
11. Antworten an den Nutzer **auf Deutsch**, kurz, ohne Fachjargon (siehe [[nutzer]], [[regeln/stil]]).
12. Webrecherche: Quellen als Markdown-Links in der Antwort nennen.
13. **Datenschutz:** keine persönlichen Daten des Nutzers an fremde Dienste (keine E-Mail-Adresse in Anfragen,
    User-Agent ohne persönliche Angaben). Nichts Persönliches in den Wissensspeicher schreiben.
14. **Git:** nur der von der Sitzung vorgegebene Branch (bisher `claude/loving-cray-dh3bmn`); kein Pull Request ohne
    ausdrücklichen Auftrag; keine Kommentare auf GitHub ohne Auftrag; neue Repos nur mit Zustimmung. Details:
    [[regeln/git-und-release]].
15. **Keine Modell-Kennungen** in Commits, Code oder Doku.

## Prüfregeln (fest im Code, Tests wachen darüber)
- `AppConfig().legacy_hash() == "6d023d8e36e27018"` und `effective_config(AppConfig()).legacy_hash() == "230b56ff1ed8ddf2"`.
  Neue Felder dürfen diese Hashes nicht ändern → [[architektur/konfiguration]].
- Geld immer `Decimal` (traid/money.py), nie float für Beträge.
