# TRAID – automatischer Börsenhandel mit Simulator

TRAID ist ein Windows-Programm, das selbstständig Kurse einliest, nach einer Strategie entscheidet und Aufträge ausführt:

- **Simulation mit echten Live-Kursen** (virtuelles Geld, kein Konto nötig)
- **Backtest** mit historischen Kursen (Yahoo, CSV, Alpaca oder synthetische Demo-Kurse)
- **Broker-Papierkonto** (Alpaca Paper, Interactive Brokers Paper)
- **Echtgeld** über die offizielle Broker-API (Alpaca, Interactive Brokers), nur nach ausdrücklicher Bestätigung

Handelsarten: **Long**, **Short (Leerverkauf)**, **Hebel (Margin)**, **Daytrading** (Glattstellen vor Handelsschluss), **Swing** und **langfristig Halten**. Market-, Limit-, Stop- und Stop-Limit-Orders, automatisch oder manuell.

Grundlage ist der *TRAID-Entwicklungsfahrplan* (Stand 01.12.2026): Geld als `Decimal` centgenau, SQLite-Kassenbuch, ein gemeinsamer Rechenkern für Backtest und Live-Betrieb, Tkinter-Oberfläche, pytest, PyInstaller.

> **Wichtig:** Ein guter Backtest ist keine Gewinngarantie. Im Fahrplan-Versuch (S. 12–13) lag keine aktive Strategie nach Kosten vor „Kaufen und Halten“. Mit Hebel und Short können Verluste das eingesetzte Kapital übersteigen. Erst ausführlich simulieren, dann mit dem Broker-Papierkonto testen, Echtgeld nur mit Beträgen, deren Verlust du verkraften kannst.

---

## 0. Echtzeittest auf deinem PC – Schritt für Schritt

Ziel: TRAID läuft auf deinem Windows-PC dauerhaft im **Testbetrieb**:
- **echte Börsenkurse live**, aber nur gerechnetes Geld (beliebiger Betrag, auch 0,10 €, nichts einzahlen)
- jeden Tag ein **Bericht**: was passiert ist, was schieflief und was TRAID daraus lernt

**1. Programm holen.** Zwei Wege:
- **Fertige EXE (empfohlen):** Auf GitHub im Repository → *Actions* → *Windows-Build* → neuester grüner Lauf → unten das Artefakt **TRAID-Windows** herunterladen. Darin liegen `TRAID-Setup.exe` (Installer), `TRAID-portable.zip` (ohne Installation) und `SHA256SUMS.txt`. Bei einem Versions-Tag `v…` erscheint alles zusätzlich unter *Releases*.
  - Jeder Build wird auf einem echten Windows-Rechner gebaut. Vor dem Hochladen prüft ein Selbsttest die fertige EXE: Bibliotheken, Oberfläche, Rechenkern und eine Live-Simulation mit 0,10 €.
  - Windows-SmartScreen kann beim ersten Start warnen, weil die EXE nicht signiert ist: „Weitere Informationen → Trotzdem ausführen“.
- **Aus dem Quellcode:** siehe Abschnitt 1, dann `main.py` starten.

**2. Einrichtungsassistent** (öffnet sich beim ersten Start):

| Schritt | Auswahl |
|---|---|
| Wie soll TRAID handeln? | **Testbetrieb mit virtuellem Geld** |
| Mit welchem Betrag? | beliebig, z. B. 0,10 €, 10 € oder 1.000 €. Bei Kleinstbeträgen **„Gebührenfrei (Test)“** wählen, sonst frisst 1 € Gebühr alles (der Assistent warnt). |
| Was darf TRAID kaufen? | Häkchen setzen (Tabelle unten). Die Gesamtrisiko-Anzeige und gemessene Werte helfen bei der Wahl. |

Dann „Automatisch weitermachen“ anhaken und **Speichern und Autopilot starten** klicken.

**3. Laufen lassen.**
- TRAID prüft nach jedem Börsenschluss und handelt zur nächsten Eröffnung.
- Der PC muss laufen; Energiesparmodus aus.
- Damit TRAID nach jedem Windows-Start von selbst weitermacht:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\autostart_windows.ps1
```

**4. Auswerten.**
- **Übersicht:** Depotwert, Gewinn/Verlust, was TRAID gerade macht und warum.
- **Charts:** Kurse mit Kauf-▲ und Verkauf-▼ Markierungen.
- **Berichte:** ein Bericht pro Tag mit „Was lief schief?“ samt Tipps. Wiederkehrende Probleme werden über mehrere Tage erkannt.
- **± Testbetrag ändern:** virtuell nachlegen oder abheben. Das zählt nicht als Gewinn oder Verlust.
- **Bei Problemen:** *Berichte → Diagnosepaket erstellen*. Das ergibt eine ZIP mit Protokollen und Berichten, ohne Passwörter oder Schlüssel, zum Weitergeben.

**5. Später mit echtem Geld (optional).**
- *Einstellungen → Echtes Geld / Broker verbinden*: Broker wählen (Interactive Brokers oder Alpaca), **erst das Demokonto**, dann „Verbindung testen“. Der Test liest nur den Kontostand und sendet keine Aufträge.
- **Budget-Deckel** setzen, z. B. 20 €. Mehr setzt TRAID nie ein, egal wie viel auf dem Konto liegt.
- Echtgeld startet nur mit Häkchen und dem eingetippten Wort `ECHTGELD`.
- Voraussetzungen: eigenes Depot mit API-Zugang (ab 18), siehe Abschnitt 7.

### Risiko zum Ankreuzen

| Häkchen | Was TRAID dann kaufen darf | Risiko |
|---|---|---|
| Geldmarkt-ETF | Xtrackers EUR Overnight (XEON) – wie Tagesgeld | sehr sicher |
| Euro-Staatsanleihen | iShares Core € Govt Bond (EUNH) | sicher |
| Gold | Xetra-Gold (4GLD) | mittel |
| Aktien weltweit (ETFs) | iShares Core MSCI World (EUNL) + Schwellenländer (IS3N) | mittel |
| Einzelaktien | SAP, Siemens, Allianz, Telekom, Munich Re | riskant |
| Krypto | Bitcoin, Ether (in EUR, gehandelt zu Xetra-Zeiten) | sehr riskant |
| + Short | auf fallende Kurse setzen | erhöht |
| + Hebel 2x | Kredit, doppelte Schwankung, Zinsen | stark erhöht |
| + kurzfristige Strategien | mehr Handel | im Test schlechter |

Schnellwahl im Assistenten, gemessen mit echten Tageskursen vom 02.01.2018 bis 30.11.2026:
- 10.000 € Start, 1 € je Auftrag, vor Steuern
- Autopilot gegen einfaches Halten derselben Werte
- **keine Vorhersage**

| Schnellwahl | Autopilot | Einfach Halten |
|---|---|---|
| Nur sehr sicher (Geldmarkt, Anleihen, Gold) | 4,9 % p. a., Einbruch max. −6 % | 4,5 %, −12 % |
| **Ausgewogen** (Anleihen, Gold, Aktien-ETFs) – empfohlen | **9,3 %, −14 %** | 8,0 %, −19 % |
| Mehr Wachstum (+ Einzelaktien) | 8,5 %, −28 % | 11,7 %, −35 % |
| Auch mal Risiko (+ Krypto) | 12,5 %, −28 % | 16,2 %, −38 % |

Zusatz-Häkchen, gemessen auf dem riskanten Korb (Basis 12,5 % p. a., Einbruch −28 %):

| Zusatz | Rendite p. a. | Einbruch | Bemerkung |
|---|---|---|---|
| Short | 12,4 % | −28 % | kein Vorteil |
| Hebel 2x | 16,3 % | **−51 %** | 13.125 € Kreditzinsen auf 10.000 € |
| Kurzfristig | 6,1 % | −43 % | deutlich schlechter |

**Alle drei zusammen ergaben −5,1 % pro Jahr und −72 % Einbruch.** Deshalb sind sie standardmäßig aus.

### Version 1.3: Algorithmus verbessert – gemessen auf 12 Märkten

Messung über 12 Märkte und Portfolios mit echten Tageskursen:
- S&P 500, Nasdaq-100 und DAX seit 2000
- MSCI World und S&P 500 in € seit 2009/2010
- drei gemischte Portfolios
- die vier Risiko-Schnellwahlen ab 2018

Jeweils 10.000 € Start, 1 € je Auftrag, vor Steuern. Durchschnitt über alle 12:

| Variante | Rendite p. a. | Größter Einbruch | Jahre mit Gewinn | Schlechtestes Jahr |
|---|---|---|---|---|
| Einfach Halten | 8,9 % | −36,6 % | 77 % | −19,4 % |
| Autopilot 1.2 | 8,5 % | −28,6 % | 74 % | −13,8 % |
| **Autopilot 1.3** (ohne „Bargeld“-Kandidat) | **8,6 %** | **−27,7 %** | 74 % | −13,8 % |
| Autopilot 1.3 + Gewinnsicherung 30 % | 8,1 % | −23,0 % | 74 % | −14,3 % |
| Autopilot 1.3 + Gewinnsicherung 20 % | 7,1 % | −20,8 % | 71 % | −12,9 % |
| Mischung (Halten + Trend gestuft + Rotation) | 7,4 % | −26,7 % | 75 % | −13,8 % |
| Trend gestuft | 5,9 % | −18,9 % | 69 % | −10,0 % |

In **allen 12 Märkten** lag jede Variante über den ganzen Zeitraum im Plus. In einzelnen Jahren gab es aber Verluste. **Kein Algorithmus kann Gewinn garantieren.**

Was geändert wurde:
- **„Bargeld“ ist kein Autopilot-Kandidat mehr.** Er wurde nach Einbrüchen gewählt und verpasste dann die Erholung, z. B. im US-Mix ab 11/2023 für 15 Monate. Ohne ihn:
  - DAX: 6,5 → 7,4 % p. a.
  - US-Mix: 4,5 → 5,5 % p. a.
- **Gewinnsicherung** (Methode TIPP): Untergrenze = Jahreshoch × (1 − max. Verlust).
  - Bis zum halben Weg zur Grenze bleibt TRAID voll investiert; danach schichtet es schrittweise in Cash um und bei Erholung zurück.
  - Gemessen kostet sie Rendite, begrenzt aber den Einbruch.
  - Cash statt Geldmarkt-ETF, weil der Euro-Geldmarkt 2014–2022 negative Zinsen hatte und Umschichtungen Gebühren kosten.
  - Kurslücken können die Grenze überschreiten.
- **Budget-Deckel:** TRAID führt jetzt ein eigenes Unterkonto. Auch **realisierte** Verluste verkleinern den Einsatz; vorher zählten nur offene.
- **Neu:** Guthabenzins im Testbetrieb (Einstellungen → Simulation; viele Broker zahlen 2–4 % auf Cash). Neue Strategien „Trend gestuft“ und „Mischung“ in der Expertenansicht.
- **Geprüft und verworfen** (keine Verbesserung):
  - höhere Wechselschwelle des Autopiloten (7,8 %)
  - Mischung und Trend gestuft als zusätzliche Autopilot-Kandidaten (8,1 %)
  - seltener umschichten (8,6 %, kein Unterschied)

### Dividenden, Splits und Budget (ab 1.3.1)

- **Dividenden** werden im Testbetrieb am Ex-Tag gutgeschrieben (Stückzahl × Dividende je Anteil, Quelle: Yahoo). Short-Positionen zahlen sie. Bei Broker-Konten bucht der Broker selbst; TRAID protokolliert nur.
- **Aktiensplits:** Stückzahl × Verhältnis, Einstandskurs ÷ Verhältnis, der Wert bleibt gleich. Danach lädt TRAID die bereinigte Kurshistorie neu, damit ein Split nicht wie ein Kurssturz aussieht und keinen Panikverkauf auslöst.
- Beides steht im Kassenbuch. Auch das Fortsetzen nach einem Absturz rechnet es korrekt nach.
- **Budget-Deckel bei Broker-Konten:** Das bisherige Ergebnis von TRAID wird dauerhaft gespeichert (je Broker und Konto-Art). Ein Neustart „vergisst“ also keine Verluste. Anzeigen und zurücksetzen: *Einstellungen → Echtes Geld / Broker verbinden*.

### Was TRAID protokolliert und wie es „lernt“

- **Jede Order** speichert, warum sie entstand (Strategie und Signal), den Kurs bei der Entscheidung, den Ausführungskurs und die Gebühr. Der Bericht zeigt daraus die **Ausführungsqualität (Slippage)**.
- **Jede Ablehnung** speichert ihren Grund. Der Bericht gruppiert sie (z. B. „Geld reicht nicht“, „Kurse veraltet“, „Börse geschlossen“) und gibt einen **Tipp**.
- **Datenprobleme**, verpasste Kerzen (PC im Ruhezustand), Risikosperren und Programmfehler erscheinen als Auffälligkeiten.
- Das **Lernjournal** (`journal.jsonl` je Lauf) erkennt Probleme, die an mehreren Tagen wiederkehren.
- **Der Autopilot lernt aus seinen eigenen Wechseln:**
  - Jeder Strategiewechsel wird nach 3 Monaten geprüft: Hat er sich gegenüber der alten Strategie gelohnt?
  - Lagen die letzten Wechsel überwiegend daneben, wechselt er künftig vorsichtiger (höhere Schwelle). Lagen sie richtig, wird er wieder etwas mutiger.
- **Ehrlicher Vergleich:** Der Bericht vergleicht jeden Tag mit „einfach Halten derselben Werte seit Start“.
- Alle Protokolle liegen unter `%LOCALAPPDATA%\TRAID\` (`reports\`, `logs\`, `data\traid.db`).

---

## 1. Installation (Windows 10/11, 64 Bit)

1. **Python 3.13 (64 Bit)** von python.org installieren (Haken bei „Add python.exe to PATH“).
2. Projektordner in PowerShell öffnen und einrichten:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

Optional:

```powershell
.\.venv\Scripts\python.exe -m pip install keyring      # API-Schlüssel in der Windows-Anmeldeinformationsverwaltung
.\.venv\Scripts\python.exe -m pip install ib_async     # Interactive Brokers
```

Ein Doppelklick auf `scripts\start_traid.bat` startet die App danach ohne Konsole.

Die Daten liegen getrennt vom Programm unter `%LOCALAPPDATA%\TRAID`: `data\traid.db` (Datenbank), `logs\` (rotierende Logs), `backups\` (tägliche Sicherung, 14 Tage), `settings.json` (Einstellungen ohne Schlüssel).

## 2. Schnellstart: Autopilot in 2 Minuten (ohne Konto, ohne Risiko)

1. `main.py` starten. Beim ersten Start öffnet sich der **Einrichtungsassistent**:
   1. Betriebsart: *Simulation* (virtuelles Geld, echte Börsenkurse)
   2. Startkapital, z. B. 10.000 €, und das Gebührenprofil deines Brokers
   3. Risikoprofil: *Vorsichtig*, *Ausgewogen* (empfohlen) oder *Offensiv*
   4. Anlagekorb: z. B. *Welt-Portfolio* (MSCI World, Schwellenländer, Euro-Staatsanleihen, Gold)
2. **Speichern und Autopilot starten.** TRAID lädt mehrere Jahre Kursgeschichte, bewertet alle Strategien und richtet das Depot sofort aus. Ist die Börse geschlossen, geschieht das zur nächsten Eröffnung.
3. Danach musst du nichts mehr tun. Die **Übersicht** erklärt in Alltagssprache:
   - was TRAID gerade macht und warum
   - welche Strategie aktiv ist und wann sie gewechselt hat
   - wie sich die Schatten-Depots in den letzten 3 Jahren entwickelt haben
   - was gekauft und verkauft wurde
   - wann die nächste Prüfung ansteht

   Unter **Charts** siehst du jeden Kurs mit 200-Tage-Linie und grünen ▲ (Kauf) bzw. roten ▼ (Verkauf) Markierungen.

Die **einfache Ansicht** zeigt nur Übersicht, Charts, Verlauf und Einstellungen. Über **Expertenansicht** (links unten) kommen Dashboard, manueller Handel, Positionen, Transaktionen, Backtests und Risiko dazu.

**Autostart:** Unter *Einstellungen → Autopilot* „Automatisch starten“ anhaken und einmal ausführen:

```powershell
powershell -ExecutionPolicy Bypass -File scripts\autostart_windows.ps1
```

Dann startet TRAID bei jeder Windows-Anmeldung und setzt den Simulationslauf mit geprüftem Kassenbuch fort. Mit `-Headless` läuft der Autopilot ganz ohne Fenster; das Protokoll liegt in `%LOCALAPPDATA%\TRAID\logs`. Echtgeld startet nie unbeaufsichtigt ohne ausdrückliche Bestätigung.

**Manueller Expertenbetrieb:** Autopilot in den Einstellungen ausschalten, dann Strategie, Symbole (z. B. `SAP.DE, BMW.DE`), Intervall (z. B. `5m`) usw. selbst wählen.

## 2a. Wie der Autopilot entscheidet

- **Schatten-Depots:** Alle Kandidaten laufen bei jedem Kurs im Hintergrund mit, mit virtuellem Ergebnis nach geschätzten Kosten. Kandidaten sind Halten, Trendfilter, Trendfilter mit Risikosteuerung, Momentum-Rotation und Bargeld; im Profil Offensiv zusätzlich kurzfristigere Regeln.
- **Monatliche Bewertung, nur mit Vergangenheit:** Zum Monatswechsel vergleicht er Rendite im Verhältnis zur Schwankung und die Einbrüche der letzten 3 Jahre.
- **Vorsicht beim Wechseln:**
  - Ein Kandidat muss klar besser sein (Hysterese).
  - Er muss in **beiden Hälften** des Fensters vorn liegen.
  - Sonst bleibt es beim gestreuten Halten.
- **Seltene Umschichtungen:** Tageskurse und ein Ausgleich erst ab 10 % Abweichung halten die Gebühren klein.
- **Ehrlich testbar:** Weil der Autopilot nur Vergangenheit nutzt, kann er im Backtest wie im Live-Betrieb geprüft werden. Der Test `test_autopilot_has_no_lookahead` belegt, dass künftige Kurse keine vergangene Entscheidung ändern.

## 2b. Forschung: gemessene Ergebnisse mit echten Kursen

> Die folgende Tabelle wurde mit Autopilot-Version 1.1 gemessen. Die aktuellen Werte (Version 1.3, 12 Märkte) stehen in Abschnitt 0 unter „Version 1.3: Algorithmus verbessert“.

Messung mit echten Tageskursen (Yahoo) über den jeweils verfügbaren Zeitraum bis 30.11.2026:
- 10.000 € Start
- 1 € Gebühr je Auftrag, 0,03 % halber Spread und 0,02 % Slippage je Ausführung
- vor Steuern, Dividenden ausschüttender Fonds nicht enthalten
- Strategien und Autopilot mit festen Regeln, nicht auf diese Daten optimiert

| Wert / Portfolio | Zeitraum | Kaufen & Halten | Trendfilter (200 T.) | Autopilot Ausgewogen |
|---|---|---|---|---|
| S&P 500 (SPY) | 2000–2026 | 6,2 % p. a., Einbruch −56 % | 6,5 %, −34 % | 7,8 %, −34 % |
| Nasdaq-100 (QQQ) | 2000–2026 | 7,9 %, −82 % | 8,2 %, −29 % | 7,5 %, −64 % |
| DAX-Index | 2000–2026 | 5,0 %, −73 % | 6,0 %, −32 % | 6,5 %, −44 % |
| MSCI World (EUNL) | 2009–2026 | **12,4 %**, −34 % | 8,0 %, −23 % | 12,2 %, −34 % |
| S&P 500 in € (SXR8) | 2010–2026 | **13,3 %**, −34 % | 10,4 %, −23 % | 10,9 %, −34 % |
| Welt-Portfolio (EUNL, IS3N, EUNH, 4GLD) | 2014–2026 | 7,7 %, −19 % | 4,6 %, −15 % | **10,2 %, −19 %** |
| Klassisch (EUNL, EUNH, 4GLD) | 2009–2026 | **7,7 %, −15 %** | 5,1 %, −15 % | 6,8 %, −16 % |
| US-Mix (SPY, QQQ, TLT, GLD) | 2004–2026 | **8,7 %**, −27 % | 6,7 %, −16 % | 7,0 %, −26 % |

Was daraus folgt:
- **Breit streuen und wenig handeln** war über alle Zeiträume am stabilsten.
- **Langsame Trendfilter** halbierten die Einbrüche in langen Baissen (2000–2003, 2008). In reinen Hausse-Phasen wie 2009–2026 kosteten sie Rendite.
- **Der Autopilot schlägt einfaches Halten nicht immer.** Seine Stärke ist der Schutz vor großen Einbrüchen bei einzelnen Aktienindizes. Bei gestreuten Portfolios lag er mal vorn, mal hinten.
- **Kurzfristige Regeln** (RSI, Ausbruch, 10/30-Durchschnitte, Rückkehr zum Mittel) lagen mit Tageskursen nach Kosten fast überall deutlich hinter Halten. Für Daytrading gilt das erst recht.
- **Keine Einstellung garantiert Gewinn.** Vergangene Ergebnisse sind keine Vorhersage.

Selbst nachrechnen geht unter *Strategien & Backtest* (Kursquelle Yahoo, Intervall 1d, Zeitraum z. B. 9000 Tage) oder per Kommandozeile:

```powershell
.\.venv\Scripts\python.exe -m traid backtest --source yahoo --symbols EUNL.DE,IS3N.DE,EUNH.DE,4GLD.DE --interval 1d --days 4500 --strategy autopilot --compare
```

## 2c. Live-Kurse: was man wissen muss

- Yahoo liefert **Xetra-Kurse etwa 15 Minuten verzögert**, US-Kurse in Echtzeit. TRAID misst „abgeschlossene Kerze“ deshalb am Datenstand der Quelle, nicht an der Uhr.
- Die laufende Kerze (z. B. 13:39 bei 5-Minuten-Kerzen) dient nur als aktueller Kurs und löst keine Signale aus.
- Eine Tageskerze ist erst nach Börsenschluss fertig. Signale außerhalb der Handelszeit werden **zur nächsten Eröffnung** ausgeführt.
- Fällt die Kursquelle für ein Symbol aus, handelt TRAID die übrigen Symbole weiter. Nach 5 Gesamt-Ausfällen in Folge pausiert der Lauf.
- Für Echtgeld sind Broker-Kurse oder ein lizenzierter Echtzeit-Feed besser als Yahoo.

## 3. Betriebsarten

| Modus | Kurse | Ausführung | Geld |
|---|---|---|---|
| Backtest | historisch | lokaler Simulator, nächster Eröffnungskurs | virtuell |
| Simulation (Live-Kurse) | live (Yahoo/Alpaca) | lokaler Simulator zum aktuellen Kurs ± Spread/Slippage | virtuell |
| Broker-Papierkonto | live | Broker-Demokonto (echte Orderbuch-Logik des Brokers) | virtuell |
| **ECHTGELD** | live | **Broker, rechtswirksam** | **echt** |

Schutz vor Verwechslung: Ein Papier-Modus verweigert den Start, wenn der Broker ein Echtgeld-Konto meldet. Umgekehrt startet der Echtgeld-Modus nicht mit einem Papierkonto. Bei IBKR beginnen Papierkonten mit „DU“.

## 4. Long, Short, Hebel, Daytrading, Halten

Alles unter **Einstellungen → Handel** und **Risiko**:

| Wunsch | Einstellung |
|---|---|
| Nur kaufen und verkaufen (normal) | Hebel `1`, Leerverkauf aus |
| Short / Leerverkauf | „Short-Positionen erlauben“; Strategien gehen dann bei Verkaufssignal Short statt in Cash |
| Hebel | „Hebel (gewünscht)“ z. B. `2` **und** Risiko → „Max. Hebel“ ≥ 2, „Max. Position“ ≥ 2 |
| Daytrading | Handelsstil *Daytrading*, Intervall 1m–15m: keine neuen Positionen X min vor Schluss, Glattstellen Y min vor Schluss |
| Swing | Handelsstil *Swing*: Positionen über Nacht halten |
| Langfristig halten | Handelsstil *Halten*, Strategie *Kaufen und Halten* oder Trend mit Tageskursen (`1d`) |
| Nur manuell | Strategie *Nur manuell (keine Automatik)* |

So rechnet der Simulator:
- **Short:** Der Verkaufserlös wird gutgeschrieben, die Position ist eine Verbindlichkeit. Es fällt täglich eine Leihgebühr an (Standard 3 % p. a.).
- **Hebel:** Das Cash wird negativ (Kredit), dafür fallen Sollzinsen an (Standard 7 % p. a.). Fällt das Eigenkapital unter die Mindestmarge (Standard 25 % des Brutto-Exposures), schließt ein **Margin Call** alle Positionen.
- Jede Ausführung zahlt Gebühr (Profile: Trade Republic, Scalable, comdirect, IBKR, Alpaca), halben Spread und Slippage.
- **Cash-Konto (Hebel 1):** Kaufgebühr und Verkaufsreserve werden vorher eingeplant. Beispiel aus dem Fahrplan: 10 € Start, 1 € Gebühr → Kauf für 8 €.

## 5. Strategien

| Strategie | Idee | gut für |
|---|---|---|
| **AUTOPILOT** | wählt monatlich selbst aus den Kandidaten (siehe 2a) | reiner Auto-Modus |
| Trendfilter mit Risikosteuerung | über 200-Tage-Linie investiert, sonst Cash; monatliche Prüfung; optional Ziel-Schwankung | Halten mit Crash-Schutz |
| Momentum-Rotation | monatlich die Werte mit dem stärksten 3/6/12-Monats-Trend, gewichtet nach Schwankung | Portfolios aus ETFs |
| Trend (SMA) | schneller über langsamem Durchschnitt → Long, sonst Short/Cash | Swing, Halten |
| Rückkehr zum Mittel | z-Wert: starke Abweichung nach unten kaufen, nach oben shorten | Seitwärtsmärkte |
| Ausbruch (Donchian) | Ausbruch über Hoch → Long, unter Tief → Short | Daytrading |
| RSI | unter 30 Long, über 70 Short, Ausstieg bei 50 | Daytrading |
| ML – logistische Regression | Wahrscheinlichkeit eines steigenden Folgebalkens, rollierendes Training ohne Zukunftsdaten | Experimente |
| Kaufen und Halten / Bargeld | Vergleichsmaßstäbe | Benchmark |
| Nur manuell | handelt nicht selbst | Handtrading |

Unter **Strategien & Backtest** rechnest du jede Strategie gegen *Kaufen & Halten* und *Bargeld*, mit denselben Daten und Kosten. „Als Live-Strategie übernehmen“ speichert die getesteten Parameter für den nächsten Lauf. Signale entstehen nach Balkenschluss; ausgeführt wird frühestens zum nächsten Kurs.

## 6. Risikogrenzen und Not-Aus

Vor **jeder** Order prüft TRAID: Hebel, Positionsgröße, Orderwert, Cash inkl. Gebühren und Reserven offener Orders, Short-Erlaubnis, Börsenzeiten, Kursalter, Orders pro Tag und optional die US-PDT-Regel. Risikoreduzierende Orders (schließen, verkleinern) sind immer erlaubt.

- **Tagesverlust-Stopp** (Standard 5 %): keine neuen Positionen bis zum nächsten Handelstag.
- **Drawdown-Stopp** (Standard 25 %): Sperre, bis du sie unter *Risiko* manuell aufhebst.
- **Stop-Loss / Take-Profit** je Position (optional).
- **Pause:** keine neuen Orders, offene Orders werden storniert.
- **Stopp:** beendet den Lauf, Positionen bleiben bestehen. **Alles schließen:** schließt alle Positionen und stoppt.
- **NOT-AUS:** storniert alles, schließt alle Positionen und sperrt den Lauf. Funktioniert auch ohne Oberfläche: Datei `STOP` im Datenordner anlegen (`%LOCALAPPDATA%\TRAID\STOP`).
- Nach einem Absturz bietet TRAID an, den Simulationslauf fortzusetzen. Kassenbuch und Positionen werden aus der Datenbank geprüft, der Lauf startet **pausiert**.

## 7. Echtgeld einrichten

Voraussetzungen: eigenes Depot bei einem Broker mit offizieller Handels-API, in Deutschland ab 18 Jahren. Der Broker muss automatisierte Orders, Margin und Leerverkauf für dein Konto freigeben. Laut Fahrplan (S. 5–6) dokumentieren Trade Republic und Scalable keine private Order-API. comdirect hat eine REST-API mit interaktiver Bestätigung, die für unbeaufsichtigten Handel nicht geeignet ist. Deshalb unterstützt TRAID **Interactive Brokers** und **Alpaca**.

### Interactive Brokers (Deutschland/EU, Xetra und US-Börsen)
1. IBKR-Konto eröffnen und das Papierkonto aktivieren.
2. `pip install ib_async`. **TWS** oder **IB Gateway** starten und einloggen. In TWS unter *Konfiguration → API → Einstellungen* die Option „ActiveX- und Socket-Clients aktivieren“ einschalten und „Nur-Lesen-API“ ausschalten.
3. In TRAID unter *Einstellungen*:
   - Broker *Interactive Brokers*
   - Port **7497** (TWS Paper) bzw. **4002** (Gateway Paper)
   - Börse `IBIS` (Xetra), Währung `EUR`
   - Modus *Broker-Papierkonto*
4. Mehrere Tage im Papierkonto laufen lassen und Buchungen mit der TWS vergleichen.
5. Für Echtgeld: TWS mit dem Live-Konto, Port **7496** (TWS) bzw. **4001** (Gateway), Modus *ECHTGELD*. Max. Orderwert, Tagesverlust- und Drawdown-Grenze setzen.

Hinweis: Der IBKR-Adapter folgt der dokumentierten `ib_async`-API. Er konnte ohne IBKR-Zugang nur mit Testattrappen geprüft werden. **Unbedingt zuerst mit dem Papierkonto testen.** Kurse im Live-Betrieb kommen standardmäßig von Yahoo; für Echtgeld sind Broker-Kurse oder ein lizenzierter Datenfeed zuverlässiger.

### Alpaca (US-Aktien)
1. Konto bei alpaca.markets anlegen. Das Paper-Konto ist sofort verfügbar, mit eigenen API-Schlüsseln.
2. *Einstellungen → API-Schlüssel*: Paper Key-ID und Secret eintragen. Gespeichert wird in der Windows-Anmeldeinformationsverwaltung, falls `keyring` installiert ist, sonst nur für die Sitzung. Alternativ Umgebungsvariablen `ALPACA_PAPER_KEY_ID`, `ALPACA_PAPER_SECRET`, `ALPACA_LIVE_KEY_ID`, `ALPACA_LIVE_SECRET`.
3. Markt *NYSE*, Symbole wie `AAPL`, Broker *Alpaca*, Kursquelle *Alpaca* oder *Yahoo*, Modus *Broker-Papierkonto*.
4. Echtgeld nur, wenn Alpaca dein Land für Live-Konten unterstützt. Dann die Live-Schlüssel eintragen und Modus *ECHTGELD* wählen. Hinweis USA: Margin-Konten unter 25.000 USD unterliegen der Pattern-Day-Trader-Regel; *Risiko → PDT-Schutz* einschalten.

### Checkliste vor dem ersten Echtgeld-Start
- [ ] Strategie im Backtest **nach Kosten** gegen Kaufen & Halten geprüft, mehrere Zeiträume
- [ ] Mindestens 30 Börsensitzungen im Papierbetrieb ohne ungeklärte Abweichung
- [ ] Max. Orderwert, Tagesverlust- und Drawdown-Grenze bewusst gesetzt; Hebel klein
- [ ] Not-Aus ausprobiert (Knopf und `STOP`-Datei)
- [ ] PC läuft stabil, Energiesparmodus aus, Internet stabil
- [ ] Steuern: Gewinne aus Kapitalvermögen (u. a. §§ 20, 32d EStG), bei ausländischen Brokern ggf. selbst in der Steuererklärung angeben
- [ ] Datenrechte: Yahoo ist inoffiziell und nur für private Nutzung gedacht

Beim Start im Echtgeld-Modus musst du die Risiken bestätigen und `ECHTGELD` eintippen. Jede manuelle Echtgeld-Order fragt zusätzlich nach. Aufträge werden bei Netzwerkfehlern **nie** automatisch erneut gesendet. Eine eindeutige Auftrags-ID verhindert Doppelorders.

## 8. Kommandozeile

```powershell
.\.venv\Scripts\python.exe -m traid strategies
.\.venv\Scripts\python.exe -m traid autopilot --mode paper --profile 1 --preset welt --cash 10000
.\.venv\Scripts\python.exe -m traid backtest --source yahoo --symbols SAP.DE --interval 1d --days 1500 --strategy trend_sma --compare
.\.venv\Scripts\python.exe -m traid backtest --source synthetic --symbols DEMO --interval 5m --days 30 --style daytrade --strategy breakout --short --leverage 2
.\.venv\Scripts\python.exe -m traid backtest --csv kurse.csv --strategy mean_reversion --compare
.\.venv\Scripts\python.exe -m traid run --mode paper --symbols SAP.DE,BMW.DE --interval 5m --strategy rsi
.\.venv\Scripts\python.exe -m traid run --config meine.json --mode live
.\.venv\Scripts\python.exe -m traid flatten --mode broker_paper --broker ibkr
.\.venv\Scripts\python.exe -m traid import-csv kurse.csv --symbol SAP.DE --currency EUR
.\.venv\Scripts\python.exe -m traid runs
```

CSV-Format laut Fahrplan: `instrument_id;session_date;open;high;low;close;volume;currency`. Exporte von Yahoo oder Stooq (`Date,Open,High,Low,Close,Volume`) und deutsches Dezimalkomma werden ebenfalls erkannt. Fehlerhafte Zeilen landen in Quarantäne (NaN, 0-Kurs, High < Low, falsche Währung, Duplikate).

## 9. EXE und Installer bauen (Windows)

**Automatisch:** Bei jedem Push baut GitHub Actions (`.github/workflows/windows-build.yml`) auf `windows-latest`:
1. Tests
2. EXE
3. Selbsttest der fertigen EXE (`TRAID.exe selftest`)
4. Installer
5. Prüfsummen

Das Ergebnis liegt als Artefakt **TRAID-Windows** am jeweiligen Lauf. Ein Tag `v1.2.0` erzeugt zusätzlich ein GitHub-Release.

**Lokal:**

```powershell
powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
```

Das Skript führt die Tests aus und erzeugt `requirements-lock.txt` sowie mit PyInstaller `dist\TRAID\TRAID.exe` (Verzeichnis-Build). Ist Inno Setup 6 installiert, entsteht außerdem `release\TRAID-Setup.exe` mit `SHA256SUMS.txt`, sonst eine portable ZIP. Die Installation läuft pro Benutzer ohne Administratorrechte. Eine Deinstallation lässt `%LOCALAPPDATA%\TRAID` (Daten) unangetastet.

## 10. Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

Die Tests decken die Testmatrix des Fahrplans ab:
- **A:** Gebühren in Euro
- **B:** kleine Konten
- **C:** Tarife
- **D:** reproduzierbarer Backtest
- **E:** Split, Dividende, Datenquarantäne
- **H:** Absturz und Wiederanlauf
- **K:** Kapitallimit und Doppelsignal
- **L:** Backup

Außerdem: Short, Hebel, Margin Call, Zinsen, Daytrading-Glattstellung, Stop-Loss, keine Zukunftsdaten, Live-Simulation, Not-Aus, Alpaca- und IBKR-Adapter mit simulierten Antworten.

## 11. Projektstruktur

```
main.py                    Start (ohne Argumente: Oberfläche, sonst Kommandozeile)
traid/
  engine.py                gemeinsamer Rechenkern (Backtest + Live), Zustände, Not-Aus
  controller.py            Worker-Thread zwischen Oberfläche und Engine
  risk.py                  Risikoprüfung vor jeder Order, Tagesverlust/Drawdown/PDT
  portfolio.py             Konto: Long/Short/Hebel, Kassenbuch-Logik
  fees.py                  Gebührenprofile, Spread/Slippage, Zinsen
  storage.py               SQLite (Läufe, Orders, Fills, Kassenbuch, Equity, Ereignisse, Kurse)
  market_calendar.py       Xetra/NYSE-Feiertage und Handelszeiten, 24/7
  brokers/                 simulator.py, alpaca.py, ibkr.py
  data/                    yahoo.py, alpaca_data.py, csv_provider.py, synthetic.py
  strategies/              rules.py (Trend, Mean Reversion, Ausbruch, RSI, …), ml.py
  strategies/auto.py       Autopilot (Schatten-Depots, walk-forward-Auswahl)
  strategies/robust.py     Trendfilter mit Risikosteuerung, Momentum-Rotation
  report.py                Tagesberichte, Auffälligkeiten mit Tipps, Lernjournal
  diagnostics.py           Diagnosepaket (ZIP ohne Schlüssel)
  ui/                      Tkinter-Oberfläche: Übersicht, Charts, Berichte, Assistent, Broker verbinden, Expertenansichten
.github/workflows/         Windows-Build mit Selbsttest der EXE
tests/                     pytest
TRAID.spec, installer/     PyInstaller und Inno Setup
```

## 12. Bekannte Grenzen

- Der Simulator kennt kein Orderbuch: Teilausführungen, Liquidität und Kurslücken sind vereinfacht. Echte Ausführungen weichen ab.
- Yahoo-Kurse sind inoffiziell, teils verzögert, und die Schnittstelle kann sich ändern.
- Corporate Actions (Splits und Dividenden) sind im Kontomodell vorhanden, werden aber nicht automatisch aus den Kursquellen übernommen.
- Hebelprodukte wie CFDs, Optionsscheine oder Knock-outs werden nicht gehandelt. Hebel bedeutet hier Wertpapierkredit (Margin) beim Broker.
- Steuern werden nicht berechnet.
- Der Autopilot bewertet mit vereinfachten Schatten-Depots (Schlusskurs zu Schlusskurs, geschätzte Kosten). Die echte Ausführung erfolgt zum nächsten Kurs und weicht leicht ab.
- Die Forschungszahlen enthalten keine Ausschüttungen ausschüttender Fonds (z. B. EUNH, SPY, TLT). Halten-Ergebnisse dieser Werte sind dadurch eher unterschätzt.
