# TRAID – automatischer Börsenhandel mit Simulator

## ⬇ Download (Windows 10/11)

| Datei | Wofür |
|---|---|
| **[TRAID-Setup.exe](https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe)** | Installer – empfohlen. Doppelklick, „Weiter“, fertig. Kein Administrator nötig. |
| [TRAID-portable.zip](https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-portable.zip) | Ohne Installation: entpacken, `TRAID.exe` starten. |
| [SHA256SUMS.txt](https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/SHA256SUMS.txt) | Prüfsummen zum Kontrollieren der Dateien. |

Die Links zeigen immer auf die **neueste Version**. Alle Versionen mit Änderungen: [Releases](https://github.com/zuehlsdorfsneax-png/Hihi/releases).
Windows warnt beim ersten Start eventuell („Der Computer wurde durch Windows geschützt“), weil das Programm nicht signiert ist. Dann auf *Weitere Informationen → Trotzdem ausführen* klicken.
Beim Update einfach die neue `TRAID-Setup.exe` installieren. Einstellungen, Datenbank und gespeicherte Schlüssel bleiben erhalten.

TRAID ist ein Windows-Programm, das selbstständig Kurse einliest, nach einer Strategie entscheidet und Aufträge ausführt:

- **Simulation mit echten Live-Kursen** (virtuelles Geld, kein Konto nötig)
- **Backtest** mit historischen Kursen (Yahoo, CSV, Alpaca oder synthetische Demo-Kurse)
- **Broker-Papierkonto** (Alpaca Paper, Interactive Brokers Paper)
- **Echtgeld** über die offizielle Broker-API (Alpaca, Interactive Brokers, Kraken für Krypto), nur nach ausdrücklicher Bestätigung und optional mit PIN

Handelsarten: **Long**, **Short (Leerverkauf)**, **Hebel (Margin)**, **Daytrading** (Glattstellen vor Handelsschluss), **Swing** und **langfristig Halten**. Market-, Limit-, Stop- und Stop-Limit-Orders, automatisch oder manuell.

Grundlage ist der *TRAID-Entwicklungsfahrplan* (Stand 01.12.2026): Geld als `Decimal` centgenau, SQLite-Kassenbuch, ein gemeinsamer Rechenkern für Backtest und Live-Betrieb, pytest, PyInstaller. Oberfläche seit Version 4.0: HTML/CSS/JavaScript im eigenen Programmfenster (Microsoft Edge WebView2); die klassische Tkinter-Oberfläche bleibt als „Klassische Ansicht“ und als Rückfall.

> **Wichtig:** Ein guter Backtest ist keine Gewinngarantie. Im Fahrplan-Versuch (S. 12–13) lag keine aktive Strategie nach Kosten vor „Kaufen und Halten“. Mit Hebel und Short können Verluste das eingesetzte Kapital übersteigen. Erst ausführlich simulieren, dann mit dem Broker-Papierkonto testen, Echtgeld nur mit Beträgen, deren Verlust du verkraften kannst.

---

## 0. Echtzeittest auf deinem PC – Schritt für Schritt

Ziel: TRAID läuft auf deinem Windows-PC dauerhaft im **Testbetrieb**:
- **echte Börsenkurse live**, aber nur gerechnetes Geld (beliebiger Betrag, auch 0,10 €, nichts einzahlen)
- jeden Tag ein **Bericht**: was passiert ist, was schieflief und was TRAID daraus lernt

**1. Programm holen.** Zwei Wege:
- **Fertige EXE (empfohlen):** [TRAID-Setup.exe herunterladen](https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe) (immer die neueste Version, siehe „Download“ ganz oben). Zwischenstände ohne neue Versionsnummer gibt es nur unter *Actions* → *Windows-Build* → Lauf → Artefakt **TRAID-Windows**.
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
| Krypto | Bitcoin, Ether (in EUR, **rund um die Uhr** gehandelt; bei IBKR als Xetra-ETNs VBTC/ZETH) | sehr riskant |
| + Short | auf fallende Kurse setzen | erhöht |
| + Hebel 2x | Kredit, doppelte Schwankung, Zinsen | stark erhöht |
| + kurzfristige Strategien | mehr Handel | im Test schlechter |

Schnellwahl im Assistenten (ab Version 3.5: nur noch die Stufen, die gemessen etwas bringen, von ruhig nach riskant; Zahlen mit der Schwankungs-Bremse aus Version 3.6):
- Live-Simulation über den echten Programmablauf, 10.000 € Start, Gebühren eingerechnet, vor Steuern
- Einzelheiten und alle drei Messarten: Abschnitte „Neu in Version 3.6“ und „Neu in Version 3.5“
- **keine Vorhersage**

| Schnellwahl | 2018–2026 | 2022–2026 |
|---|---|---|
| **Sicher** (Geldmarkt, Anleihen, Gold – ohne Aktien und Krypto) | 15.051 €, größter Rückgang −9 % | 13.502 €, −8 % |
| **Ruhig** (15 % Maximal-Regel, 85 % sicher) | 37.900 €, −8 % | 19.152 €, −8 % |
| **Clever** (30 % Maximal-Regel, 70 % sicher) – empfohlen | 91.199 €, −13 % | 28.095 €, −11 % |
| **Mutig** (50 % Maximal-Regel, 50 % sicher) | 248.863 €, −19 % | 42.215 €, −18 % |
| **Maximal** (Nasdaq-100 + Krypto, Hebel 2x nur bei Gier, Short) | 3,4 Mio. €, −38 % | 119.118 €, −37 % |

Die „Maximal-Regel“ ist der Supertrend auf Nasdaq-100, Bitcoin und Ether (seit 3.6 mit Schwankungs-Bremse). Der
sichere Teil liegt in Geldmarkt, Staatsanleihen und Gold.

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

### Neu in Version 4.2: Expertenansicht in der neuen Oberfläche, Handel von Hand

**Expertenansicht** (Schalter unten links „Expertenansicht“; gilt auch für die klassische Ansicht) mit vier Seiten:
- **Handel:**
  - Wert suchen (Name oder Kürzel – Aktien, ETFs, Krypto), Kurs und Verlauf der letzten 12 Monate sehen.
  - Kaufen oder verkaufen in Euro-Betrag oder Stück, auf Wunsch mit Limit. Vorher eine Vorschau („Du kaufst ca. 5,07 Stück zu je 98,63 € = 500,00 € + ca. 1,00 € Gebühr“) und eine Rückfrage.
  - Werte in Dollar sind in der Suche markiert und werden nicht angenommen – dein Konto rechnet in Euro (wie bei der klassischen Suche). Über Kraken nur Krypto.
  - Aktien und ETFs nur zu Börsenzeiten (die Seite sagt es vorher), Krypto rund um die Uhr – jetzt auch in einem Xetra-Depot am Wochenende.
  - Geht auch, wenn der Autopilot angehalten ist (vorher nur, solange er arbeitete). Nach einem Not-Aus nicht.
  - Gehört ein Wert zur Stufe, passt der Autopilot deinen Kauf beim nächsten Signal wieder an seine Regel an. Andere Werte bleiben, bis du sie verkaufst. Die Seite sagt das bei jedem Wert dazu.
  - Echtes Geld: Der Auftrag öffnet sich vorausgefüllt im klassischen Fenster und wird erst dort nach Rückfrage gesendet.
- **Positionen:** Bestand mit Stück, Einstand, Kurs, Ergebnis, Anteil und „verwaltet von“ (Autopilot, von Hand, wird verkauft); offene Aufträge; alle Käufe und Verkäufe mit Gebühr und Ergebnis.
- **Signale:** was der Autopilot je Wert gerade will und warum, welche Regel er nutzt, Schatten-Depots im Vergleich.
- **Risiko:** Rückgang, Ergebnis heute, Hebel, Aufträge heute und alle aktiven Grenzen mit Erklärung.
- **Was der Autopilot kaufen darf** (unter Einstellungen): Häkchen je Anlageklasse – Einzelaktien, Krypto, USA, Europa, Asien, Rohstoffe, Immobilien … – und Zusätze (Short, Hebel). Vor dem Übernehmen dieselbe Vorschau wie beim Stufenwechsel: Der Bestand bleibt, gehandelt werden nur die Unterschiede. Für eine eigene Auswahl gibt es keine gemessenen Zahlen.

**Außerdem:**
- Von Hand gekaufte Werte außerhalb der Stufe bekommen sofort laufend Kurse (vorher erst nach einem Neustart).
- Krypto-Shorts von Hand zurückkaufen geht in Bruchteilen.
- Spaltenköpfe über Zahlen stehen rechtsbündig.
- Die Vorschau beim Stufenwechsel nennt unter „Neu dazu“ nur noch Werte, die wirklich neu sind (vorher auch Werte, die schon zur alten Stufe gehörten, aber gerade nicht im Depot lagen). Neu ist die Zeile „Kauft TRAID ab jetzt nicht mehr: …“ für Werte, die wegfallen.
- Für die nächste KI, die an TRAID arbeitet: Wissensspeicher `wissen/` (Obsidian-Format) mit Regeln, Aufbau, Abläufen, Fallstricken und einer automatisch erzeugten Codekarte; Einstieg `CLAUDE.md`.

Gewinn ist nicht garantiert. Handel von Hand läuft durch dieselben Schutzgrenzen wie der Autopilot.

### Neu in Version 4.1: Stufe wechseln, ohne alles zu verkaufen

**Vorher:**
- Im Konto ließ sich die Stufe nur ändern, wenn der Autopilot ganz gestoppt war – und das ging nur über „Alles verkaufen“. Der Einrichtungsassistent meldete sonst „Bitte zuerst den laufenden Autopiloten stoppen“.
- Werte, die nicht zur neuen Stufe gehörten, blieben danach für immer im Depot liegen: ohne neue Kurse (bewertet mit dem Kurs ihres Kaufs) und nie verkauft. Das darin gebundene Geld fehlte der neuen Stufe.

**Jetzt:**
- **Ein Klick:** *Stufe … wechseln* in der Übersicht (neue und klassische Oberfläche) und in den Einstellungen. Kein Stoppen, kein Ausverkauf.
- **Vorschau vorher:** was bleibt, was verkauft wird (mit Wert und Ergebnis), was neu dazukommt und was von Hand gekauft wurde und unberührt bleibt.
- **Gehandelt werden nur die Unterschiede:**
  - Werte, die beide Stufen haben, bleiben im Depot. Die neue Stufe passt nur ihre Größe an.
  - Werte der alten Stufe verkauft TRAID zum nächsten Handelszeitpunkt (Krypto rund um die Uhr, Aktien und ETFs bei offener Börse), solange der Autopilot arbeitet. Short-Positionen werden zurückgekauft.
  - Käufe der neuen Stufe warten, bis diese Verkäufe ausgeführt sind – so scheitern sie nicht am noch gebundenen Geld.
  - Ist die Haltefrist eingeschaltet, wartet Krypto oder Gold mit Gewinn kurz vor der steuerfreien Jahresfrist wie sonst auch.
- **Beispiele:** Von „Maximal“ zu „Clever“ wird nichts komplett verkauft – Nasdaq-100, Bitcoin und Ether bleiben (kleiner), Geldmarkt, Staatsanleihen und Gold kommen dazu. Von „Clever“ zu „Sicher“ werden nur Nasdaq-100, Bitcoin und Ether verkauft.
- **Gleiches Depot:** Kassenbuch, Verlauf, Gewinn und Verlust und Berichte laufen weiter – kein Neuanfang.
- **Was TRAID nicht anfasst:** von Hand gekaufte Werte (*Handel von Hand*) und eigene Bestände beim Broker. Sie bekommen aber weiter aktuelle Kurse.
- **Broker-Konten:** Demokonto mit PIN, echtes Geld zusätzlich mit ECHTGELD-Bestätigung – immer im klassischen Fenster, die neue Oberfläche schickt dich dorthin. Der Budget-Deckel zählt die alten Werte mit, bis sie verkauft sind.
- **Einrichtungsassistent und Experten-Einstellungen:** Im Konto hält TRAID den Autopiloten dafür kurz an, statt alles zu verkaufen. Geänderte Handelseinstellungen gelten sofort – das Konto wird neu geladen, der Bestand bleibt.
- **Kosten:** Gebühren fallen nur für die Unterschiede an. Verkäufe mit Gewinn können Steuer kosten; die Vorschau weist darauf hin.
- **Nach dem Update auf 4.1:** Simulationen, die TRAID 3.5 auf eine Nachfolge-Stufe umgestellt hat (z. B. „Mehr Wachstum“ → „Ruhig“), hatten seitdem Werte der alten Stufe ohne neue Kurse im Depot. Diese verkauft TRAID jetzt beim nächsten Handelszeitpunkt. Bei echtem Geld steht vor dem Start in der ECHTGELD-Bestätigung, welche selbst gekauften Werte verkauft würden.

Gewinn ist nicht garantiert. Der Wechsel ändert nichts an den Regeln der Stufen und an den gemessenen Zahlen.

### Neu in Version 4.0: neue Oberfläche, Zeitreise repariert, Alarme und Schutzregeln

Recherche dazu, was ein Trading-Programm können muss, mit allen Quellen: [docs/RECHERCHE_40.md](docs/RECHERCHE_40.md).

**Neue Oberfläche – nicht mehr nur Python:**
- **Technik:**
  - TRAID öffnet ein eigenes Programmfenster mit HTML/CSS/JavaScript.
  - Es nutzt dieselbe Darstellung wie Microsoft Edge (WebView2, über [pywebview](https://sources.debian.org/src/python-pywebview/6.0%2Bdfsg-1/docs/guide/api.md)).
  - Der Rechenkern ist unverändert. Alles, was handelt, nimmt dieselben Wege wie bisher.
- **Diagramme mit [TradingView Lightweight Charts](https://www.npmjs.com/package/lightweight-charts):**
  - Kerzencharts mit 200-Tage-Linie und Kauf-/Verkaufsmarken
  - Zoom mit Mausrad, Fadenkreuz mit Werten
  - Depotkurve mit Zeitraum-Wahl (1 W bis Alles)
- **Seiten:**
  - Kontenauswahl
  - Übersicht
  - Charts
  - Zeitreise
  - **Analyse:** Sortino, Calmar, Durststrecke, Monatsrenditen als Farbtabelle, Rückgangs-Kurve
  - Verlauf in Sätzen
  - Berichte mit Vorschau
  - Einstellungen mit Stufen-Tabelle und Alarmen
- **Farben:** Hell und Dunkel, automatisch wie Windows.
- **Schutz:** Not-Aus oben rechts, immer erreichbar, mit Rückfrage.
- **Sicherheit:**
  - Der Server ist nur auf diesem PC erreichbar (127.0.0.1) und verlangt einen neuen Zugangscode bei jedem Start.
  - Fremde Webseiten können keine Befehle senden.
  - Texte aus Kursquellen werden nie als HTML gesetzt.
- **Klassische Ansicht** (Menüpunkt unten links) für Broker-Verbindung, echtes Geld, PIN und Experten-Seiten. Echtgeld-Start bleibt dort: mit dem Wort ECHTGELD, Häkchen, Budget-Deckel und PIN.
- **Rückfall:**
  - Ohne WebView2 öffnet TRAID ein Edge-App-Fenster.
  - Geht auch das nicht, startet die klassische Ansicht.
  - `TRAID.exe --klassisch` startet immer die klassische Ansicht. Unter *Einstellungen → Darstellung* lässt sich festlegen, womit TRAID startet.

**Zeitreise: Ergebnis erscheint sofort (vorher erst nach einem Fensterwechsel):**
- **Ursache:** Bei Tempo „Maximum“ blockierte der Rechen-Thread die Oberfläche über das Python-GIL. Eine Aktualisierung dauerte 1–1,6 s statt 0,15 s. Unter Windows wurde das Fenster deshalb erst nach einem Fensterwechsel neu gezeichnet.
- **Jetzt:**
  - Die Reise macht Pausen für die Anzeige.
  - Am Ende erscheinen eine Ergebnis-Zeile und ein Hinweis.
  - Das gilt in beiden Oberflächen.
- **Dabei behoben:**
  - Die Kurve zeigte nur die letzten 5000 Punkte. Eine Reise ab 2019 begann im Bild 2023.
  - Daraus berechnet waren „Größter Rückgang“ (gemessen −22,5 % statt richtig −26,8 %) und „Käufe und Verkäufe“ (72 statt richtig 210) falsch.
  - Auch die Depotkurve langer Konten wird jetzt ab dem Anfang gezeigt.

**Alarme (neu):**
- Arten: Depotwert unter/über, Tagesverlust über x %, Kurs eines Werts unter/über.
- Ein Alarm meldet sich einmal im Fenster, als Windows-Hinweis und, falls eingerichtet, aufs Handy. Tagesverlust gilt jeden Tag neu.
- Alarme handeln nie selbst.
- Sie laufen nicht in Backtest, Zeitreise oder Vergleich.

**Schutzregeln (neu, nach [ESMA RTS 6](https://cms.law/en/deu/legal-updates/esma-supervisory-briefing-on-algorithmic-trading-in-the-eu-key-points-and-practical-implications) und [FIA](https://fia.org/sites/default/files/2024-07/FIA_WP_AUTOMATED%20TRADING%20RISK%20CONTROLS_FINAL_0.pdf)):**
- **Preisband:** Ein Kauf-Limit über 15 % über dem Kurs oder ein Verkaufs-Limit 15 % darunter gilt als Tippfehler und wird abgelehnt.
- **Wiederholungsbremse:** Mehr als 8 Aufträge für denselben Wert in einer Stunde deuten auf einen Fehler. Dann sind keine weiteren Käufe dieses Werts möglich. Verkaufen bleibt immer erlaubt. Normal sind höchstens einige Aufträge am Tag.

**Ehrlich:**
- Die neue Oberfläche ändert nichts an den Handelsregeln oder Zahlen.
- WebView2 ist bei Windows 11 immer dabei, bei Windows 10 fast immer ([Microsoft](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution)). Auf den wenigen PCs ohne WebView2 kommt das Edge-App-Fenster oder die klassische Ansicht.
- Gewinn ist nicht garantiert.

### Neu in Version 3.6: zukunftsfest gemessen und eine ruhigere, klarere Oberfläche

**Frage:** Funktionieren die Stufen nur, weil 2018–2026 Nasdaq und Krypto so stark liefen? Oder auch in Märkten,
die anders verlaufen?

**Gesucht:** Strategien, die in der Forschung über Jahrzehnte und viele Märkte belegt sind, nicht nur in einem
Rückblick. Veröffentlichte Börsenregeln verlieren nach der Veröffentlichung im Schnitt etwa ein Drittel ihrer Wirkung
([McLean/Pontiff 2016](https://doi.org/10.1111/jofi.12365)). Deshalb zählt nur, was TRAID auf Daten bestätigt, die nie
zum Einstellen benutzt wurden.

**Gemessen** mit `research/zukunft.py`; alle Zahlen stehen in `research/ergebnisse/v36_zukunft.txt`.
- **US-Welt 2008–2026:** nie zum Einstellen benutzt. Enthält die Finanzkrise, die Euro-Krise und Jahre ganz ohne
  Krypto. Maximal-Regel auf QQQ + Bitcoin, sicherer Teil BIL/IEF/GLD.
- **Xetra/Krypto 2018–2026:** die Werte, die TRAID wirklich handelt, in drei Teilzeiträumen.
- Dazu der Prüfstand mit echten Kursen aus unbekannten Zeiten und künstlichen Krisen, und die Live-Simulation.

| Idee (Quelle) | Ergebnis | Übernommen? |
|---|---|---|
| Breite Trendfolge über viele Anlageklassen (Aktien weltweit, Schwellenländer, Anleihen, Rohstoffe, Immobilien) als eigener Baustein – [Moskowitz/Ooi/Pedersen 2012](https://doi.org/10.1016/j.jfineco.2011.11.003), [Hurst/Ooi/Pedersen 2017](https://www.aqr.com/insights/research/journal-article/a-century-of-evidence-on-trend-following-investing), [Faber 2007](https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461) | allein nur 3,6 % (US) bzw. 3,7 % (EU) pro Jahr; jede Mischung mit diesem Baustein lag bei gleichem Einbruch **unter** der Mischung ohne | nein |
| Zeitreihen-Momentum mit Ziel-Schwankung 10–15 %, ohne Hebel | 1–4 % pro Jahr – mit wenig Schwankung, aber zu wenig Ertrag | nein |
| **Schwankungs-Bremse:** einen Wert kleiner kaufen, wenn er gerade sehr wild schwankt – [Moreira/Muir 2017](https://www.nber.org/papers/w22208), [Harvey u. a. 2018](https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf) | bei Grenze 80 % pro Jahr: in beiden Welten gleich oder besser, in keiner künstlichen Krise schlechter | **ja** |

**Die aktuellen Stufen in der unbekannten US-Welt (2008–2026)** – Rendite pro Jahr, größter Einbruch. Einfaches
Halten eines breiten Korbs brachte dort 7,6 % bei −36 %:

| Stufe | 2008–2026 | Finanz-/Euro-Krise 2008–2012 | 2022–2026 |
|---|---|---|---|
| Ruhig (mit Bremse) | 8,5 %, −9 % | 7,1 %, −7 % | 11,3 %, −8 % |
| Clever (mit Bremse) | 13,4 %, −13 % | 6,6 %, −6 % | 16,5 %, −11 % |
| Mutig (mit Bremse) | 19,4 %, −20 % | 5,9 %, −6 % | 22,9 %, −15 % |
| Maximal (mit Bremse) | 29,7 %, −37 % | 3,9 %, −10 % | 30,4 %, −30 % |

Alle Stufen blieben auch in der Krisenzeit im Plus und brachen deutlich weniger ein als einfaches Halten. Das ist
ein gutes Zeichen, aber keine Garantie.

**Schwankungs-Bremse – was sich ändert:**
- Die Maximal-Regel (in Ruhig, Clever, Mutig und Maximal) schaut auf die Schwankung der letzten 60 Tage. Liegt sie
  über 80 % pro Jahr, kauft TRAID entsprechend weniger. Beispiel: Bei 120 % Schwankung werden zwei Drittel gekauft.
- Bei Nasdaq-ETF, Bitcoin und Ether greift sie selten, meist in wilden Phasen. Genau dort entstehen die tiefsten
  Einbrüche.
- Live-Simulation (10.000 € Start, bis 30.11.2026):

| Stufe | 2018–2026 vorher → jetzt | 2022–2026 vorher → jetzt |
|---|---|---|
| Ruhig | 37.369 € (−9 %) → **37.900 € (−8 %)** | 19.208 € (−8 %) → 19.152 € (−8 %) |
| Clever | 87.467 € (−15 %) → **91.199 € (−13 %)** | 28.255 € (−11 %) → 28.095 € (−11 %) |
| Mutig | 243.870 € (−21 %) → **248.863 € (−19 %)** | 42.729 € (−18 %) → 42.215 € (−18 %) |
| Maximal | 3,0 Mio. € (−48 %) → **3,4 Mio. € (−38 %)** | 119.946 € (−37 %) → 119.118 € (−37 %) |

- 2018–2026 bei allen vier Stufen mehr Ertrag bei kleinerem Rückgang; 2022–2026 praktisch gleich (0,3 bis
  1,2 % weniger Endwert, gleicher Rückgang). Fehler im Protokoll: 0, Kassenbuch stimmt in allen Läufen.
- Prüfstand, schlechteste 5 % aller künstlichen Krisen: Maximal −94,8 % statt −96,9 %, Mutig −55,0 % statt −58,9 %,
  Clever −42,1 % statt −45,2 %. In der Krise „Plötzlich wild“ verlor Maximal in der Mitte −32 % statt −49 %.
- **Widerspruch zu früher, ehrlich:**
  - In Version 1.8 wurde „Positionsgröße nach Marktunruhe“ verworfen. Die Grenze lag damals bei 60 % und weniger
    und kostete Krypto-Rendite (43–52 % statt 57 % pro Jahr).
  - Eine große Nachprüfung fand bei ganzen Depots außerhalb der Originaldaten keinen sicheren Vorteil
    ([Cederburg u. a. 2020](https://www.lehigh.edu/~xuy219/research/COWY.pdf)).
  - Der Unterschied jetzt: Die Grenze liegt so hoch (80 %), dass sie nur in Ausnahmephasen greift. Genau dort zeigt
    die Forschung den klarsten Nutzen: seltener extreme Verluste ([Harvey u. a. 2018](https://people.duke.edu/~charvey/Research/Published_Papers/P135_The_impact_of.pdf)).
  - Auch hier gemessen: 60 % kostet weiterhin Rendite, 80 % nicht.
- **Preis, ehrlich:** Wer statt Bitcoin/Ether extrem wilde Coins wie Solana handeln lässt, bekommt mit Bremse deutlich
  weniger Rendite (im Prüfstand +176 % statt +271 % pro Jahr). Stärkere Bremsen (60 % oder 40 %) machten Krisen noch
  milder, kosteten aber in beiden Welten Rendite. Deshalb 80 %.

**Oberfläche – weniger Dekoration, mehr Klartext:**
- **Übersicht wie ein Kontoauszug:**
  - oben Depotwert, Veränderung und Verlauf
  - darunter drei Tabellen mit Spaltenköpfen: *Aufteilung* (Ziel und jetzt angelegt je Teil), *Bestand* (Einstand,
    jetzt, Ergebnis; Short mit negativem Betrag, damit Bestand + Bargeld = Depotwert) und *Letzte Käufe und Verkäufe*
  - Kein Infobanner, kein Umschalter „Einfach/Genau“ mehr; alle Kennzahlen stehen im Dashboard der Expertenansicht.
- **Hinweise bei Käufen und Verkäufen in Worten:** „Verkauft – Nasdaq-100: 10 Stück zu je 1.040,50 € = 10.405,00 €,
  Ergebnis +123,40 €“ statt „Verkauf 10 SXRV.DE @ 1040.5“. Ein neuer Hinweis ersetzt den vorigen, statt sich zu stapeln.
- **Assistent:** Die Risiko-Frage ist jetzt eine Auswahl aus fünf Stufen, jede mit ihren gemessenen Zahlen. Die
  14 Häkchen für Fortgeschrittene liegen unter „Selbst zusammenstellen“.
- **Verlauf:** zeigt standardmäßig nur *Wichtiges* in ganzen Sätzen (Käufe, Verkäufe, Warnungen, Start/Stopp).
  Datenzeilen und Kürzel gibt es weiter unter „Alle“ bzw. in der Expertenansicht.
- **Kopfzeile:** ruhiger Text statt farbiger Etiketten; Farbe nur noch, wenn etwas zu beachten ist (Echtgeld,
  Warnung, Verlust).
- **Vergleich:** Leere Tabellen und leere Kurven werden ausgeblendet.
- **Dashboard:** Kennzahlen in einer Leiste.
- **Zeitreise:** ohne Platzhalter-Uhr.
- Kürzere Texte auf mehreren Seiten.

### Neu in Version 3.5: Stufen aufgeräumt – nur noch, was gemessen etwas bringt

Alle Stufen wurden unter gleichen Bedingungen gemessen, und zwar dreifach:
1. **Backtest mit Vorlauf** in drei Zeiträumen: 2018–2026, ab 2022 und 2018–2021
2. **Live-Simulation** über den echten Programmablauf, 2018–2026 und 2022–2026
3. **Prüfstand** mit Zeiten und Krisen, die nie zum Einstellen benutzt wurden

Alle Zahlen stehen in `research/ergebnisse/v35_stufen.txt`.

**Regel:** Eine Stufe bleibt nur, wenn keine andere Stufe gleichzeitig mehr Rendite **und** kleinere Einbrüche
bringt.

**Entfernt** (gemessen unterlegen):

| Stufe | Warum | Ersetzt durch |
|---|---|---|
| Ausgewogen | Rendite wie einfaches Halten; „Ruhig“ brachte mehr bei halb so tiefen Einbrüchen (Live 2018–26: 37.369 € bei −9 % statt 26.216 € bei −20 %) | Ruhig |
| Mehr Wachstum | im Backtest **genau gleich wie einfaches Halten**, also kein Nutzen; Einbruch −35 % | Ruhig |
| Auch mal Risiko | „Clever“ brachte in allen Zeiträumen mehr bei kleineren Einbrüchen; in Krisen auf dem Prüfstand deutlich schwächer | Clever |
| Turbo | „Mutig“ brachte in allen Zeiträumen mehr bei kleineren Einbrüchen (Live 2022–26: 42.729 € bei −18 % statt 21.067 € bei −23 %); auf dem Prüfstand am schwächsten | Mutig |

**Neu geordnet, von ruhig nach riskant:**

| Stufe | Live 2018–2026 | Live 2022–2026 | Prüfstand: Krisen-Mitte | Backtest ab 2022, Rendite/Jahr |
|---|---|---|---|---|
| Sicher | 15.051 €, −9 % | 13.502 €, −8 % | – ¹ | 6,4 %, −6 % |
| Ruhig (neu, 15 %) | 37.369 €, −9 % | 19.208 €, −8 % | +1,2 % | 14,6 %, −7 % |
| Clever (30 %) | 87.467 €, −15 % | 28.255 €, −11 % | −2,4 % | 23,9 %, −10 % |
| Mutig (neu, 50 %) | 243.870 €, −21 % | 42.729 €, −18 % | −6,9 % | 36,2 %, −18 % |
| Maximal (100 %) | 3,0 Mio. €, −48 % | 119.946 €, −37 % | −15,4 % ² | 66,3 %, −37 % |

¹ Der Prüfstand testet die Regel auf riskanten Werten; „Sicher“ hält aber nur Geldmarkt, Anleihen und Gold.
² In den schlechtesten 5 % der künstlichen Krisen verlor Maximal fast alles. Diese Stufe nur mit Geld wählen, dessen
Totalverlust du verkraften kannst.

**Umbenannt:**
- „Nur sehr sicher“ heißt jetzt **„Sicher“**.
- Neu sind **„Ruhig“** und **„Mutig“**. Wie „Clever“ bestehen sie aus Bausteinen: ein Anteil folgt der Maximal-Regel,
  der Rest liegt sicher.

**Bestehende Depots:**
- **Simulationen** auf einer entfernten Stufe wechseln beim Öffnen auf die Nachfolge-Stufe, mit Hinweis. Bei
  „Ausgewogen“ und „Mehr Wachstum“ kommt dadurch ein kleiner Teil Krypto dazu; wer das nicht möchte, wählt „Sicher“.
- **Echtes Geld** wechselt nie von selbst. Die alte Stufe läuft unverändert weiter und heißt in den Einstellungen
  „(nicht mehr angeboten)“.

**Ehrlich:**
- Die Messzeiträume enthalten einen starken Nasdaq und den Krypto-Boom; die Zukunft kann anders verlaufen.
- Gefunden und behoben: Der einfache Backtest startete ohne Vorlauf. Dadurch saß der Autopilot das erste Jahr in
  Bargeld, und Autopilot-Stufen sahen zu schlecht aus („Sicher“ ab 2022: 0,6 % statt richtig 6,4 % pro Jahr). Die
  Messung zur Entscheidung lief deshalb mit Vorlauf und mit der Live-Simulation.

### Neu in Version 3.4: Sicherheitsprüfung

TRAID wurde wie von einem Prüfer für Handel und Sicherheit durchgesehen. Gefunden und behoben:

| Schwachstelle | Folge vorher | Jetzt |
|---|---|---|
| Risikosperre ging beim Neustart verloren (Broker-Konten) | Nach Absturz oder Neustart kaufte TRAID trotz Drawdown-Sperre sofort wieder | Sperre, Höchststand und Tagesverlust bleiben gespeichert, bis du sie aufhebst |
| Schlüssel mit Auszahlrecht nur gemeldet | Echtgeld lief trotzdem | Start wird verweigert |
| Budget-Deckel lehnte nach Gewinnen ab | TRAID blieb unnötig in Bargeld | Kauf wird auf den freien Rest gekürzt |
| Höchstbetrag je Auftrag lehnte große Käufe ab | Mit nur einem Wert kaufte TRAID nie | Kauf in Teilen (höchstens 4 je Signal) |
| Kraken-Auftrag nach Netzfehler verspätet angekommen | Galt als fremd, Budget hätte überschritten werden können | TRAID prüft 15 Minuten nach und zählt ihn als eigenen |
| Diagnosepaket enthielt ntfy-Thema und Zugangscode | Wer es bekam, konnte mitlesen und Befehle schicken | Zugangsdaten werden entfernt |
| Handy-Seite ohne Zeitlimit | Ein Gerät im WLAN konnte sie blockieren | Zeitlimit und sichere Fehlermeldungen |

Simulation und Backtests sind davon nicht betroffen. Die gemessenen Ergebnisse bleiben gleich.

### Neu in Version 3.3: Echtes Geld mit Kraken rund um die Uhr, Handy ohne VPN

TRAID kann jetzt auf dem kostenlosen Google-Server **mit echtem Geld über Kraken** handeln, also Bitcoin und Ether
rund um die Uhr. Die Anleitung steht in [docs/SERVER.md](docs/SERVER.md#echtes-geld-mit-kraken-geführt).

**Einrichten:** ein Befehl in der Google Cloud Shell, danach Schritt für Schritt:
- Schlüssel unsichtbar eingeben
- Budget-Deckel wählen
- Prüfung bei Kraken, ohne Kauf. Ein Schlüssel mit Auszahlrecht wird abgelehnt.
- `ECHTGELD` eintippen

```bash
curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/gcloud_echtgeld.sh | bash
```

**Handy ohne VPN:** In der App **ntfy** kommen Käufe, Verkäufe und Warnungen an. Ins selbe Thema schreibst du
`status`, `pause`, `stumm`, `laut` oder `NOTAUS`. Echtes Geld startet aus Sicherheitsgründen nie vom Handy. Nach
einer Pause oder einem NOTAUS gibt `sudo traid-weiter <konto>` am Server es wieder frei.

**Ehrlich:**
- Krypto schwankt stark, Verluste sind möglich, Gewinn ist nicht garantiert.
- TRAID nutzt höchstens den Budget-Deckel.
- Google verlangt für den kostenlosen Server eine Kreditkarte zur Bestätigung. Im Gratis-Rahmen wird nichts
  abgebucht.

### Neu in Version 3.2: Tagesbetrieb – ohne PC, ohne Kreditkarte, ohne VPN

TRAID kann jetzt in einem **privaten GitHub-Projekt** laufen, kostenlos und ohne Kreditkarte. Die Anleitung steht in
[docs/TAGESBETRIEB.md](docs/TAGESBETRIEB.md).

**So läuft es:**
- TRAID wacht dreimal am Tag kurz auf: nachts nach dem Krypto-Tagesschluss, vormittags nach Börsenstart, abends
  nach Börsenschluss.
- Bei jedem Lauf holt es Kurse, handelt im Simulator und speichert das Depot. Dann schläft es wieder.
- Den Stand siehst du in der **GitHub-App** im Thema „TRAID bedienen“.
- Dort bedienst du TRAID mit einem Kommentar: `pause`, `weiter`, `stumm`, `laut` oder `jetzt`.
- Käufe, Warnungen und den Tagesbericht meldet die App **ntfy**.

**Ehrlich dazu:**
- Zwischen den Läufen sieht TRAID nichts. Ein Kurssturz mittags wird erst beim nächsten Lauf bemerkt.
- Der Tagesbetrieb handelt **nur mit virtuellem Geld**.
- GitHub sieht Actions für das Bauen und Testen von Software vor. Der Tagesbetrieb ist ein Vorwärtstest im
  Simulator mit wenigen kurzen Läufen. Eine ausdrückliche Erlaubnis dafür gibt es aber nicht (Einzelheiten in der
  Anleitung).

**Für Fortgeschrittene:** Der neue Befehl `python -m traid --konto konto-1 tick` macht genau einen Durchgang. Er
eignet sich auch für die Windows-Aufgabenplanung oder einen eigenen Zeitplan.

### Neu in Version 3.1: TRAID läuft weiter, auch wenn dein PC aus ist

TRAID kann jetzt auf einem kleinen Server im Internet rund um die Uhr laufen, **möglichst kostenlos** (Anleitung Schritt für Schritt: [docs/SERVER.md](docs/SERVER.md)).

**Was dann ohne PC funktioniert:**
- Autopilot mit deinem Depot, Clever 3.0 und allem anderen
- die **Handy-Seite** mit Wert, plus/minus, Bausteinen und letzten Käufen; dort kannst du den Autopiloten anhalten und Benachrichtigungen an- und ausschalten
- die **Benachrichtigungen** über ntfy, Telegram und E-Mail
- tägliche Sicherungen und Berichte

**Kostenlose Server:**

| Server | Kosten | Hinweis |
|---|---|---|
| Google Cloud e2-micro (empfohlen) | 0 € im Free Tier | US-Rechenzentrum, 1 GB Speicher; TRAID braucht gemessen ca. 180 MB |
| Oracle Cloud „Always Free“ | 0 € | stärker, aber Oracle kann „untätige“ Server zurückfordern |
| Raspberry Pi / alter Laptop zu Hause | Strom | läuft, solange zu Hause Strom und Internet da sind |

Das Handy erreicht den Server über **Tailscale**. Das ist für Privatleute kostenlos und verschlüsselt, und am Server müssen keine Ports offen sein. Die Seite lässt sich auf dem iPhone mit *Zum Home-Bildschirm* wie eine App ablegen.

**Am schnellsten:**
1. Google-Cloud-Konto anlegen.
2. In der **Cloud Shell** (Symbol **>_** oben rechts) einen einzigen Befehl einfügen:
   `curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/gcloud_create.sh | bash`
3. Der Befehl richtet ein:
   - den kostenlosen Server
   - TRAID mit dem Konto „Mein Depot“ (Clever) und Dauerbetrieb
   - Handy-Nachrichten (ntfy)
4. Am Ende zeigt er den Tailscale-Link und die Handy-Adresse.

**So geht es von Hand (Kurzfassung):**
1. **Server anlegen** (Google: e2-micro, Debian 12, Standard-Festplatte) und dort ausführen:
   - `curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/server_setup.sh -o setup.sh`
   - `sudo bash setup.sh`
2. **Konto auf den Server bringen:**
   - neu anlegen: `… -m traid konto-neu "Mein Depot" --stufe clever`
   - oder vom PC mitnehmen: in TRAID *Konto … → Für den Server exportieren* wählen, dann auf dem Server `… -m traid konto-import konto-1.zip`
3. **Starten:** `sudo systemctl enable --now traid@konto-1`. TRAID läuft dann auch nach jedem Neustart des Servers weiter.
4. **Handy:** Tailscale auf Server und Handy installieren, dann die Adresse aus `… -m traid --konto konto-1 handy-adresse` öffnen.

**Neu im Programm:**
- `autopilot --web` startet die Handy-Seite ohne Oberfläche. Der Zugangscode wird bei Bedarf erzeugt und gemerkt, die Adresse steht in `handy-adresse.txt` (nur für dich lesbar).
- Neue Befehle: `konten`, `konto-neu`, `konto-export`, `konto-import`, `handy-adresse`.
- **Server-Neustart:** TRAID beendet sich sauber (SIGTERM) und setzt das Depot danach fort.
- **Einrichtungs-Skript** `scripts/server_setup.sh`:
  - installiert die neueste Version und prüft sie mit dem Selbsttest
  - legt den Dienst `traid@<konto>` an
  - richtet bei kleinem Speicher eine Auslagerungsdatei ein
  - aktualisiert später mit `update`
- **Konto-Export:** Einstellungen und Kassenbuch als stimmige Kopie, auch während TRAID läuft. Nie Schlüssel; die gehören auf dem Server in `/etc/traid.env`.
- **Sicherheit:**
  - Ein Konto läuft entweder am PC oder auf dem Server; beim Export bietet TRAID an, es am PC anzuhalten.
  - Echtes Geld lässt sich über das Handy nur anhalten, nie starten.

**Ehrlich:**
- Kostenlose Angebote können sich ändern, Google verlangt zur Anmeldung eine Kreditkarte, und ein Budget-Alarm von 1 € ist eine gute Sicherheitsleine.
- Gewinn ist nie garantiert.

**Quellen:** [Google Cloud Free Tier](https://docs.cloud.google.com/free) · [Oracle Always Free](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm) · [Tailscale Funnel](https://tailscale.com/kb/1223/)

### Neu in Version 3.0: Bausteine – „Clever 3.0“ – und eine kompaktere Oberfläche

**Der Algorithmus: Bausteine.** Bisher hatte jedes Depot genau eine Regel. Ab 3.0 kann eine Risikostufe aus **mehreren Regeln mit festen Anteilen** bestehen. Jede Regel hat eigene Werte, einen eigenen Zustand und einen eigenen Hebel, alles in einem Depot.

Die erste Stufe aus Bausteinen ist das neue **„Clever“**. Früher lagen 70 % des Geldes als Bargeld herum. Jetzt arbeiten sie im sicheren Teil:

| Baustein | Anteil | Werte | Regel |
|---|---|---|---|
| Maximal-Regel | 30 % | Nasdaq-100, Bitcoin, Ether | Supertrend je Wert, Hebel nur in Gier-Phasen |
| Nur sehr sicher | 70 % | Geldmarkt, Staatsanleihen, Gold | Autopilot „vorsichtig“; nie Kredit, wird von der Selbstkontrolle nicht verkleinert |

Live-Simulation über den echten Programmablauf, 10.000 € Start, echte Gebühren und Leihkosten:

| Stufe | 2018 bis heute | größter Einbruch | 2022 bis heute | größter Einbruch |
|---|---|---|---|---|
| Ausgewogen | 26.216 € | −19,5 % | 18.877 € | −13,1 % |
| Clever 2.7 | 66.781 € | −14,8 % | 23.071 € | −12,8 % |
| **Clever 3.0** | **87.467 €** | **−15,1 %** | **28.255 €** | **−10,7 %** |

**Auf dem Prüfstand für unbekannte Lagen** (`research/robust.py`, README „Neu in Version 2.7“):

| | Clever 2.7 | Clever 3.0 |
|---|---|---|
| Nie benutzte echte Zeiten (Dotcom, Finanzkrise, US 2000–2017 …), Ø pro Jahr | +8,1 % | **+10,3 %** |
| … schlechtester Fall | −0,3 % | −0,3 % |
| Finanzkrise 2007–2009 | +2,9 % pro Jahr | **+9,9 %** pro Jahr |
| Künstliche Krisen: Mitte / schlechteste 5 % | −5,0 % / −46 % | **−2,4 %** / −45 % |
| Neu: „Alles fällt“ (Aktien, Krypto **und** Anleihen wie 2022): schlechteste 10 % | **−7,6 %** | −15,5 % |
| Einstellungen ±30 %: Spanne ab 2022 pro Jahr | 7,6–16 % | **13,8–21,7 %** |

**Ehrlich:**
- Fallen Anleihen und Gold zusammen mit Aktien und Krypto, hilft der sichere Teil nicht. Dann verliert Clever 3.0 mehr als die alte Fassung, die Bargeld hielt.
- Die hohen Zahlen stammen aus einer Zeit mit starkem Nasdaq und starkem Krypto. Gewinn ist nie garantiert.

**Umstellung:**
- Bestehende Clever-**Simulationen** wechseln beim Öffnen automatisch auf 3.0. Dazu erscheint eine Meldung im Verlauf. Die gekauften Werte bleiben, der sichere Teil wird nach und nach aufgebaut.
- Echtgeld-Konten wechseln nie von selbst.
- In der einfachen Übersicht zeigt eine Zeile, wie viel gerade in welchem Baustein steckt.

**Die Oberfläche: kompakter, besonders auf Laptops**
- **Tabellen:**
  - Die Spaltenbreite richtet sich nach dem Inhalt, ohne breite Leerräume, und nichts wird abgeschnitten. Nur die letzte Textspalte nimmt den freien Platz.
  - **Rechtsklick auf eine Spaltenüberschrift:** Spalten ein- und ausblenden. Das wird je Tabelle gemerkt.
- **Neu: Dichte** (Einstellungen → Konto → Dichte: Automatisch / Kompakt / Normal):
  - kleinere Zeilen und Abstände
  - „Automatisch“ wählt kompakt bei kleinen Fenstern, etwa Laptop 1366×768 oder 1920×1080 mit 150 % Skalierung
- **Seitenleiste:** passt auch auf 768 Pixel Höhe vollständig, auch „Einstellungen“ und „Einfache Ansicht“.
- **Werte-Tabelle:** Bei schmalem Platz fallen Einstand, „Heute“ und Anteil weg. Name, Status, Kurs, Wert und Gewinn bleiben.
- **Zeitreise:**
  - Die Knöpfe stehen in einer eigenen Zeile, nichts ragt mehr über den Rand.
  - Bei schmalem Fenster stehen die Käufe und Verkäufe unter der Kurve statt daneben.
- **Kopfzeile:** Bei kompakter Darstellung entfällt die Uhr; die Windows-Uhr ist ohnehin sichtbar.
- **Einstellungen und Assistent:** Schnellwahl in zwei Spalten, Ankreuzlisten nutzen die volle Breite.

Rohdaten: `research/ergebnisse/v30_*.txt`. Vorab-Schätzung durch Mischen von Depotkurven: `research/blend_estimate.py`.

### Neu in Version 2.7: Schutz in unbekannten Lagen – geprüft auf einem Prüfstand mit Situationen, die TRAID nie gesehen hat

**Ehrlich vorweg:** Kein Algorithmus kann Gewinn in völlig neuen Situationen garantieren. Was sich messen lässt: wie er sich in Lagen schlägt, die beim Einstellen nie vorkamen, und ob eine Schutzregel dort hilft, ohne im Normalfall viel zu kosten. Genau das macht der neue Prüfstand `research/robust.py`:

| Teil | Was geprüft wird |
|---|---|
| **echt** | Echte Kurse aus Zeiten und Märkten, die nie zum Einstellen benutzt wurden: Dotcom-Crash 2000–2003, Finanzkrise 2007–2009, US 2000–2017, Schwellenländer und Immobilien, DAX-Aktien 2000–2017, Gold und Rohstoffe, Solana statt Bitcoin/Ether |
| **kunst** | Künstliche Krisen, je 10 Zufallsläufe: Absturz über Nacht, langer Bärenmarkt, Zickzack ohne Trend, Blase und Platzen, plötzlich viel wildere Kurse, Krypto-Winter, Datenfehler – und eine ruhige, normale Zukunft |
| **wackeln** | Dieselbe Regel mit um ±30 % veränderten Einstellungen: Bricht das Ergebnis ein, war es Glück mit genau diesen Zahlen |

**Was der Prüfstand bei „Clever“ gefunden hat:**
- **Echte, nie benutzte Zeiten:** in keinem der 8 Fälle Verlust (Dotcom-Crash ±0 % bei −8 % größtem Einbruch, Finanzkrise +2,9 % pro Jahr), Ø −9 % größter Einbruch.
- **Schwachstelle 1, Zickzack ohne Trend:** Springt der Markt lange hin und her, verliert jede Trendregel durch ständiges Kaufen und Verkaufen. Clever verlor dort im Mittel 62 %, Maximal 97 %.
- **Schwachstelle 2, Datenfehler:** Ein falscher Kurs (×10 für einen Tag) löste Käufe und Verkäufe aus.
- **Empfindlichkeit:** Mit ±30 % veränderter ATR-Länge bzw. ATR-Vielfachem bleibt Clever im Plus, bringt aber ab 2022 nur 7,6–14 % statt 18,7 % pro Jahr. Die Standardwerte liegen also nahe einem Gipfel. Für eine wirklich neue Zukunft ist eher mit den niedrigeren Zahlen zu rechnen.

**Neu: Kursprüfung (immer an).** Ein Kurs, der sich an einem Tag mehr als verdoppelt oder halbiert und dabei mehr als 12-mal so stark schwankt wie üblich, wird zurückgehalten, bis der nächste Kurs ihn bestätigt:
- Bestätigt der nächste Kurs das neue Niveau, handelt TRAID einen Tag später.
- Kehrt der Kurs zurück, war es ein Datenfehler und wird nie gehandelt. Bei echtem Geld verhindert das zum Beispiel, dass ein Kurs mit ×0,1 einen zehnmal zu großen Kauf auslöst.
- Mit echten Kursen gemessen: keine einzige Fehlauslösung, alle Ergebnisse unverändert.
- Im Datenfehler-Szenario sinkt der größte Einbruch von −48 % auf −6 %.

**Neu: Selbstkontrolle** (Einstellungen → Autopilot & Risiko): Liegt der Depotwert mehr als 5 % unter seinem Durchschnitt der letzten 200 Tage, passt die Regel gerade nicht zum Markt. Dann handelt TRAID mit halber Positionsgröße, bis es wieder aufwärts geht. Du bekommst dazu eine Nachricht.

| | ohne | mit Selbstkontrolle |
|---|---|---|
| Clever, künstliche Krisen: schlechteste 5 % | −63 % | **−47 %** |
| Clever, künstliche Krisen: schlimmster Einbruch | −74 % | **−55 %** |
| Clever, Tageskurse 2018–2026 / ab 2022 | 22,5 % / 15,3 % | 22,4 % / 15,2 % |
| Clever, Live-Simulation 2018–2026 | 72.302 € (−16,3 %) | 66.781 € (**−14,8 %**) |
| Clever, Live-Simulation 2022–2026 | 23.157 € (−12,7 %) | 23.071 € (−12,8 %) |
| Auch mal Risiko, künstliche Krisen: schlechteste 5 % | −81 % | **−66 %** |
| Auch mal Risiko, Tageskurse 2018–2026 / ab 2022 | 16,3 % / 10,7 % | 16,2 % / 10,7 % |

- **„Automatisch“ (Standard):** an bei „Clever“ und „Auch mal Risiko“. Nur dort kostet die Regel mit echten Kursen praktisch nichts.
- **Bei Maximal, Turbo und Ausgewogen** kostet sie gemessen Rendite, zum Beispiel Maximal ab 2022: 42 % statt 52 % pro Jahr. Dort ist sie deshalb aus, lässt sich aber auf „Immer an“ stellen.
- **Strenger ausprobiert:** ohne 5 % Abstand, Zickzack-Bremse oder ohne Short-Wetten. Das schützt in den Krisen noch mehr, kostet aber bei echten Kursen 3–10 Prozentpunkte pro Jahr und wurde deshalb nicht übernommen.

**Grenzen des Prüfstands:** Künstliche Kurse folgen einem Zufallspfad ohne echte Trends. Trendregeln schneiden dort schlechter ab als in echten Märkten, die oft Trends haben. Deshalb zählen die künstlichen Krisen nur als Härtetest für Verluste, nicht als Renditeprognose.

Rohdaten: `research/ergebnisse/v27_*.txt`.

### Neu in Version 2.6: Stufe „Clever“ – wenig Einbruch, viel Rendite – und eine Zeitreise wie im echten Leben

**Neue Risikostufe „Clever (30 % Maximal, Rest sicher)“.** Idee: Die Regel mit der höchsten gemessenen Rendite („Maximal“: Nasdaq-100, Bitcoin, Ether, Supertrend je Wert, Hebel nur in Gier-Phasen) wird nur mit **30 % des Geldes** gefahren. 70 % bleiben Bargeld. So bleibt ein großer Teil der Rendite, aber die Einbrüche sind etwa ein Drittel so tief. Es ist kein Kredit nötig, denn selbst mit Hebel sind höchstens 60 % des Geldes investiert.

Live-Simulation über den echten Programmablauf, Tag für Tag mit 5 Abfragen, 10.000 € Start, echte Gebühren und Leihkosten:

| Stufe | 2018 bis heute | größter Einbruch | 2022 bis heute | größter Einbruch |
|---|---|---|---|---|
| Ausgewogen | 26.216 € | −19,5 % | 18.877 € | −13,1 % |
| Auch mal Risiko | 39.045 € | −16,9 % | 15.692 € | −14,1 % |
| **Clever** | **72.302 €** | **−16,3 %** | **23.157 €** | **−12,7 %** |

Messung mit Tageskursen (`research/turbo.py`), Durchschnitt pro Jahr:

| Messung | Clever | Ausgewogen | Auch mal Risiko |
|---|---|---|---|
| ab 2018 | **22,5 %** (−16 %) | 9,6 % (−14 %) | 16,3 % (−17 %) |
| ab 2022 | **15,3 %** (−13 %) | 12,9 % (−13 %) | 10,7 % (−10 %) |
| 2018–2021 | **27,0 %** (−16 %) | – | – |
| 15 weitere Körbe (Krypto, Nasdaq, Welt, Turbo-Korb …) | alle 15 im Plus, Ø 17,3 % (Ø −13 %) | – | – |

Welcher Anteil? Gemessen wurden 25 %, 30 %, 35 %, 40 % und 50 %. 30 % ist der größte Anteil, bei dem der größte Einbruch in beiden Zeiträumen nicht tiefer ist als bei „Ausgewogen“ (ab 2018 −16 % statt −14 %, ab 2022 gleich). Mit 50 % sind es 39,4 % bzw. 26,6 % pro Jahr bei −26 % bzw. −21 % – dafür gibt es die Einstellung „Anteil im Risiko“.

**Ehrlich:**
- Die hohen Zahlen stammen aus einer Zeit, in der Nasdaq und Krypto außergewöhnlich stark waren. Das kann sich ändern. Gewinn ist nie garantiert.
- Die 70 % Bargeld bekommen in der Messung keine Zinsen. Zahlt dein Broker Zinsen, wird es etwas besser.
- Echtes Geld: Interactive Brokers (Krypto dort über Xetra-ETNs, ohne Short) oder Kraken (nur Krypto).

**Neu in den Einstellungen und im Assistenten:** „Anteil im Risiko“ mit den Stufen Alles, Hälfte oder 30 %. Nur dieser Teil folgt der Strategie, der Rest bleibt Bargeld. Das Gesamtrisiko sinkt entsprechend (Clever: „mittel“ statt „sehr hoch“).

**Zeitreise wie im echten Leben.** Bisher kam bei gleichen Einstellungen immer exakt derselbe Betrag heraus. Das war kein Fehler: Die Zeitreise spielt dieselben Kurse der Vergangenheit mit denselben festen Regeln ab, und dabei gab es keinen Zufall. Im echten Betrieb gibt es aber kleine Unterschiede. Neu ist deshalb das Häkchen **„Wie im echten Leben“** (Standard: an):
- **Kurs im Tagesverlauf:** ein zufälliger, zur Tageskerze passender Weg von Eröffnung zu Schluss, nie über Tageshoch oder unter Tagestief. Bisher galt den ganzen Tag der Eröffnungskurs.
- **Ausführung:** Die Spanne zwischen Kauf- und Verkaufskurs und der Kursrutsch schwanken je Auftrag.
- **Uhrzeit:** Die fünf Abfragen am Tag kommen bis zu 15 Minuten früher oder später.
- **„5 Durchläufe vergleichen“** spielt dieselbe Zeitreise fünfmal mit anderem Zufall und zeigt die Spanne. Die Unterschiede bleiben klein, weil die Kurse der Vergangenheit feststehen. Gerade das zeigt, wie stark das Ergebnis vom Markt abhängt und wie wenig vom Zufall der Ausführung.
- Ohne Häkchen gibt es wie bisher eine exakte Wiederholung. Der Bericht zum Weitergeben nennt die Startzahl des Zufalls.
- **Gemessen mit echten Kursen** (Clever, 2022 bis heute, 10.000 € Start):
  - exakte Wiederholung: 23.157 €
  - fünf Durchläufe „wie im echten Leben“: 22.825 € bis 22.977 €, also etwa 1,5 % des Startgelds Unterschied und im Schnitt etwas weniger, weil die Ausführung im Mittel etwas teurer ist als die feste Annahme
  - Rohdaten: `research/ergebnisse/v26_zeitreise_zufall.txt`

**Kleinere Verbesserungen:** Schnellwahl-Knöpfe in Einstellungen und Assistent in zwei Spalten (nichts mehr abgeschnitten). Der Assistent wächst mit der Windows-Skalierung mit, Erklärungen werden umbrochen statt abgeschnitten.

### Neu in Version 2.5: Handy-Webseite, E-Mail, mehr Börsen zum Ankreuzen – und zwei Ideen ehrlich gemessen

**Handy-Webseite** (*Einstellungen → Benachrichtigungen → Handy-Webseite*):
- **Was sie zeigt:** Depotwert, plus/minus seit Kontoeröffnung, was du hast (mit Börse), die letzten Käufe und Verkäufe. Sie aktualisiert sich alle 20 Sekunden, hell oder dunkel wie dein Handy.
- **Was du dort tun kannst:** Autopilot anhalten (bei Simulationen auch fortsetzen) und Benachrichtigungen stumm- oder wieder einschalten. **Echtes Geld kann über das Handy nie gestartet werden.**
- **So geht es:**
  1. „Einschalten“ ankreuzen und speichern.
  2. „Adresse kopieren“ und an dich selbst schicken (E-Mail, Messenger).
  3. Auf dem Handy im **selben WLAN** öffnen; Windows fragt evtl. einmal nach der Firewall, dann „Private Netzwerke“ erlauben.
  4. iPhone: *Teilen → Zum Home-Bildschirm*, dann wirkt die Seite wie eine App. Eine eigene App ist nicht nötig.
- **Von unterwegs:** Tailscale (für private Nutzung kostenlos) auf PC und Handy installieren und die Tailscale-Adresse des PCs statt der WLAN-Adresse verwenden.
- **Sicherheit:**
  - Die Adresse enthält einen zufälligen Zugangscode; ohne ihn zeigt die Seite nichts. „Neuen Code erzeugen“ sperrt alte Adressen aus.
  - Die Seite zeigt keine Schlüssel, keine PIN und keine Einstellungen.
  - Sie läuft nur, solange TRAID auf dem PC läuft. Jedes Konto hat einen eigenen Port (8765, 8766 …).

**Benachrichtigungen, die ankommen:**
- **Neu: E-Mail.** Postausgangsserver (z. B. smtp.gmail.com, mail.gmx.net), Port 587 oder 465 und Benutzername eintragen. Das Passwort landet im Windows-Tresor, nie in den Einstellungen; bei Gmail ist ein App-Passwort nötig. Ohne Empfänger geht die Mail an dich selbst.
- **Nur die Felder des gewählten Wegs** werden gezeigt (ntfy, Telegram oder E-Mail), nicht mehr alle auf einmal.
- **Stummschalten** in den Einstellungen und auf der Handy-Webseite.
- „Testnachricht senden“ sagt klar, ob es geklappt hat und woran es liegt.
- **Ehrlich:** ntfy (kostenlose App für iPhone und Android), Telegram und E-Mail kosten nichts. SMS bietet TRAID nicht an, weil SMS-Dienste pro Nachricht Geld kosten.

**Mehr Börsen und Streuung, legal aus Deutschland** (*Einstellungen → Autopilot & Risiko → Was TRAID kaufen darf*):
- **Aktien USA:** S&P 500 als europäischer ETF (SXR8) an der Xetra, in Euro.
- **Aktien Europa:** Stoxx Europe 600 (EXSA) an der Xetra.
- **Aktien Asien:** Japan (EUNN), China (XCS6) und Indien (QDV5) als europäische ETFs an der Xetra.
- **Warum nicht direkt SPY oder QQQ?** US-ETFs dürfen Privatanleger in der EU wegen der PRIIPs-Regel nicht kaufen; die europäischen UCITS-Versionen bilden dasselbe ab. Einzelaktien an US- und Asien-Börsen gehen mit echtem Geld über Interactive Brokers (je Börse mit Handelsrecht).

**Gemessen, aber nicht übernommen** (gleiche Regel wie immer: nur, was über mehrere Körbe **und** ab 2022 besser ist):

*Gewinnmitnahme „bei +X % verkaufen, später wieder einsteigen“* – Durchschnitt pro Jahr (CAGR), echte Kosten:

| Messung | ohne | bei +10 % | bei +20 % | bei +30 % |
|---|---|---|---|---|
| Krypto (6 Körbe, Kraken-Gebühren) | **48,0 %** | 6,8 % | 12,4 % | 21,5 % |
| alle Risikostufen (12 Körbe, ab 2018 und ab 2022) | **21,3 %** | 7,1 % | 10,7 % | 15,7 % |
| Stufe „Maximal“ ab 2022 | **52,4 %** | 17,6 % | 29,1 % | 47,6 % |

Grund: Starke Trends laufen oft viel weiter als +20 %. Wer früh verkauft, verpasst den größten Teil und zahlt beim Wiedereinstieg erneut Gebühren und Steuern. Die Stufe „Maximal“ bleibt deshalb unverändert.

*Zusätzliche Streuung* (Stufe plus USA, Europa oder Asien), Durchschnitt pro Jahr:

| Stufe | bisher ab 2018 | + USA | + Europa | + Asien | bisher ab 2022 | + USA | + Europa | + Asien |
|---|---|---|---|---|---|---|---|---|
| Ausgewogen | **9,4 %** | 8,8 % | 4,7 % | 5,7 % | **12,9 %** | 12,0 % | 5,7 % | 8,9 % |
| Wachstum | 8,5 % | **9,1 %** | 8,1 % | 8,1 % | **13,6 %** | 13,5 % | 12,6 % | 11,6 % |
| Riskant | **15,2 %** | 14,5 % | 13,5 % | 11,5 % | **9,5 %** | **9,5 %** | 8,4 % | 6,5 % |
| Turbo | **32,0 %** | 30,5 % | 28,4 % | 23,8 % | 16,7 % | **17,1 %** | 14,8 % | 11,0 % |

Keine Zusatzklasse war in **beiden** Zeiträumen besser. Die Stufen bleiben, wie sie sind; USA, Europa und Asien kannst du trotzdem ankreuzen, wenn dir breitere Streuung wichtiger ist als die gemessene Rendite. Vergangene Ergebnisse sagen nichts Sicheres über die Zukunft, und Gewinn ist nie garantiert. Rohdaten: `research/ergebnisse/v25_*.txt`.

**Kleinere Verbesserungen:** Beim Speichern fragt TRAID nur noch nach, wenn sich wirklich etwas am Handeln ändert. Benachrichtigungen, Handy-Seite und Farben gelten sofort.

**Quellen:**
- PRIIPs: [IBKR: PRIIPs](https://www.interactivebrokers.com/support/faq/content/priips-overview-1117389637), [EU-Parlament](https://www.europarl.europa.eu/doceo/document/E-9-2021-004745_EN.html), [justETF](https://www.justetf.com/ch-en/news/etf/us-domiciled-etfs.html)
- iPhone-Push: [ntfy im App Store](https://apps.apple.com/de/app/ntfy/id1625396347)

### Neu in Version 2.4: Einstellungen getrennt nach Simulation und Echtgeld, Berichte zum Weitergeben, verständliche Expertenseiten

**Einstellungen mit Reitern** statt einer langen Seite:

| Reiter | Inhalt |
|---|---|
| **Konto** | Art (fest am Konto), Startkapital, Darstellung, PIN (schützt jetzt auch das Anmelden) |
| **Autopilot & Risiko** | Risikostufen, was TRAID kaufen darf, Gewinnsicherung, automatisch starten |
| **Benachrichtigungen** | Handy-Nachrichten mit Test-Knopf |
| **Echtgeld** | nur bei Echtgeld- und Demokonten, siehe unten |
| **Mehr** | Sparplan, Steuern, Nachrichten-Radar, Extras |
| **Experte** | Strategie, Markt und Daten, Handel, Schutzgrenzen, Simulation – nur in der Expertenansicht |

Bei Konten ist die Art fest: Eine Simulation wird nie versehentlich zu Echtgeld. Für echtes Geld legst du ein eigenes Konto an. Das Startkapital steht fest, sobald das Depot läuft; Geld nachlegen oder abheben geht mit „Testbetrag ändern“.

**Echtgeld klar und echt** (Reiter *Echtgeld*):
- **Ampel:** Broker, Zugang (Schlüssel bzw. TWS), Budget-Deckel, Höchstbetrag je Auftrag und PIN – grün, wenn erledigt, gelb, wenn es noch fehlt.
- **Was aus Deutschland legal geht:**
  - Interactive Brokers: Xetra, Tradegate, US-Börsen, Tokio, Hongkong u. a., je Börse mit Handelsrecht
  - Kraken: Krypto rund um die Uhr
  - US-ETFs sind für EU-Privatanleger wegen der PRIIPs-Regel nicht erlaubt, europäische UCITS-ETFs schon.
- **Checkliste** bis zum ersten echten Auftrag und ein Knopf zum Verbinden, Testen und Festlegen des Budget-Deckels.
- Echtgeld-Konten sind überall rot gekennzeichnet (Kontenauswahl, Seitenleiste, Kopfzeile).

**Testbericht zum Weitergeben** (*Berichte → Testbericht zum Weitergeben*, nach jeder Zeitreise *Bericht zum Weitergeben*, außerdem automatisch jede Woche):
- **Inhalt:** eine Markdown-Datei mit Einstellungen, Ergebnis gegen „einfach halten“, größtem Rückgang, Kosten, Ergebnis je Wert, Monatsergebnissen, **jedem Kauf und Verkauf mit Grund** (z. B. „Supertrend dreht nach oben“) und realisiertem Gewinn, Auffälligkeiten und dem Tagesverlauf als CSV.
- **Zwischenablage:** Der Text landet zusätzlich dort und lässt sich direkt in einen Chat einfügen (Strg+V), z. B. damit der Algorithmus daraus verbessert werden kann.
- **Datenschutz:** keine Schlüssel, keine PIN, keine persönlichen Daten.

**Expertenseiten verständlich:**
- **Risiko:**
  - Jede Grenze hat einen Satz „Was das heißt“.
  - „Grenzen ändern“ führt direkt zu den Einstellungen.
  - Klar gesagt: Verkaufen ist immer erlaubt.
- **Vergleich:**
  - Zeigt jetzt **deine Konten nebeneinander**: Art, Risikostufe, Startkapital, Wert, Ergebnis, ob gerade offen.
  - **„Vergleichskonto anlegen“** erstellt ein Simulations-Konto mit einer Risikostufe und startet es gleich in einem eigenen Fenster.
  - Die bisherigen Vergleichsdepots im selben Fenster gibt es weiterhin.
- **Nachrichten:**
  - Oben steht klar, ob das Radar an ist und wofür es genutzt wird: nur Warnung und Kaufsperre, gekauft wird **nie** wegen einer Schlagzeile.
  - Die Seite liegt jetzt nur noch in der Expertenansicht.
- **Dashboard:** Jede Kennzahl erklärt sich beim Darüberfahren, „Bargeld“ statt „Cash“.
- **Charts:** Unter dem Chart steht eine Lesehilfe (Linie, Kauf- und Verkaufsdreiecke, Durchschnittslinie).
- **Handel:**
  - Betrag in € als Standard, deutsche Schreibweise (1.000 / 0,5).
  - **Vorschau** „Du kaufst ca. 0,09 Stück zu je 1.058,80 € = 100,00 € + ca. 1,00 € Gebühr“.
  - Name, Börse und Handelszeit des Werts; Short-Aktionen nur, wenn Short erlaubt ist.
  - Ein klarer Hinweis, was zum Handeln nötig ist.

**Kleinere Verbesserungen:** Die Transaktionen zeigen bei ausgeführten Aufträgen jetzt den Grund der Strategie. Geschlossene Fenster beenden ihre Aktualisierungen sauber.

### Neu in Version 2.3: Konten mit Anmeldung, dein Depot bleibt, einfache Übersicht

**Konten wie bei einer Bank.** Beim Öffnen erscheint zuerst die **Kontenauswahl**:
- **Karten:** Jedes Konto ist eine Karte mit Name, Art (*Simulation*, *Demokonto beim Broker* oder *Echtgeld*, rot markiert), Startkapital, Eröffnungsdatum, letztem Wert und plus/minus seit Eröffnung.
- **Neues Konto:** Name, Art und Startkapital eingeben, den Rest (Risikostufe) fragt der Assistent. **Konto bearbeiten:** umbenennen, zurücksetzen (neu beginnen, das Alte wird gesichert) oder löschen (wandert in den Papierkorb-Ordner, nichts geht endgültig verloren).
- **Eigene Daten:** Jedes Konto hat eigene Einstellungen, ein eigenes Kassenbuch, eigene Berichte, eigene API-Schlüssel und auf Wunsch eine eigene **PIN** zum Anmelden. Simulation und Echtgeld sind damit sauber getrennt.
- **Übernahme:** Dein bisheriges Depot wird beim ersten Start automatisch zum Konto **„Mein Depot“**. Bestand, Berichte, PIN und Schlüssel bleiben erhalten.

**Mehrere Konten gleichzeitig:** In der Seitenleiste unter *Konto … → Weiteres Konto in neuem Fenster öffnen*. Jedes Fenster ist ein eigener Programmlauf, z. B. „Sicher“ und „Maximal“ nebeneinander. Ein Konto kann nicht doppelt geöffnet werden. *Konto … → Abmelden* führt zurück zur Kontenauswahl.

**Dein Depot bleibt – wie im echten Leben:**
- **Nichts setzt sich zurück:** Stoppen, Schließen, Ab- und Anmelden oder geänderte Einstellungen lassen Käufe und Bestand im Konto. Zurücksetzen geht nur ausdrücklich in der Kontenauswahl.
- **Beim Öffnen** lädt TRAID sofort deinen Bestand und holt aktuelle Kurse – auch wenn der Autopilot aus ist („Autopilot aus – Kurse werden verfolgt“). Nur das Kaufen und Verkaufen ruht, bis du „Autopilot starten“ drückst.
- **Stopp** heißt jetzt **„Autopilot anhalten“**: kein Handel mehr, Bestand und Kursverfolgung bleiben.
- **Neue Zeile:** „Seit deinem letzten Besuch: +12,40 €“. Solange die Kurse noch laden, steht dort „Aktuelle Kurse werden geladen …“ statt einer springenden Zahl.

**Übersicht: „Einfach“ oder „Genau“** (Umschalter oben, TRAID merkt sich die Wahl):
- **Einfach:**
  - eine große Zahl („Dein Geld“) und ein Satz: „+130,00 € (+1,3 %) seit Kontoeröffnung am 03.12.2026“
  - eingezahlt, heute und seit deinem letzten Besuch
  - **Was du hast:** je Wert „gekauft für – jetzt wert – plus/minus“ und die Börse; dazu Bargeld bzw. Geliehenes (Hebel) mit Erklärung
  - **Was zuletzt passiert ist:** ganze Sätze wie „heute 08:20 – Bitcoin für 3.523,37 € verkauft“
  - ein einziger Knopf: Autopilot starten bzw. anhalten
- **Genau:** die bisherige Übersicht mit allen Kennzahlen, jetzt mit klaren Wörtern:
  - „seit Kontoeröffnung am …“ statt „seit Start“
  - „In Wertpapieren“ mit „Bargeld …“ bzw. „geliehen … (Hebel)“ statt „Investiert / Cash / Kredit“
  - Kosten aufgeteilt in Gebühren und Zinsen; Steuer „unter dem Freibetrag (1.000 €)“
  - Beim Darüberfahren über einen Wert steht, **warum** TRAID ihn so hält (z. B. warum gerade ohne Hebel).

**Welche Börse:**
- Jeder Wert zeigt seinen Handelsplatz: Xetra (Deutschland), NYSE/Nasdaq (USA), Krypto (rund um die Uhr) u. a.
- Beim Darüberfahren stehen die Handelszeiten in deutscher Zeit.
- Die Kopfzeile zeigt, welche Börsen deiner Werte gerade offen sind und bis wann (z. B. „Xetra offen bis 17:30 · Krypto rund um die Uhr“).

**Passt sich an Windows an:**
- Die Startgröße richtet sich nach dem Bildschirm, die Mindestgröße ist kleiner.
- **Jede Seite rollt**, statt unten abgeschnitten zu werden. Auch bei 125–150 % Skalierung muss das Fenster nicht mehr größer gezogen werden.
- Im schmalen Fenster zeigt die Seitenleiste nur Symbole, die Namen erscheinen beim Darüberfahren. Breite Tabellen rollen seitlich.

**Für Autostart und Server:**
- **Fenster:** `TRAID.exe --konto konto-1` öffnet ein Konto direkt.
- **Autostart:** `scripts\autostart_windows.ps1 -Konto konto-1`.
- **Ohne Fenster:** `traid --konto konto-1 autopilot` setzt das Depot des Kontos fort. Ohne `--konto` verweigern die Befehle `run`, `autopilot` und `flatten` den Start, sobald es Konten gibt, damit nie versehentlich mit Standard-Einstellungen gehandelt wird.
- **Not-Aus:** Die Datei `STOP` im Konto-Ordner stoppt dieses Konto, `STOP` im gemeinsamen Ordner alle Konten.

**Unterwegs gefunden und behoben:** Wurde ein geschlossenes Fenster später von Python in einem Engine-Thread aufgeräumt, konnte Tcl/Tk das Programm hart beenden. Mit Anmelde-Fenster und Hauptfenster in einem Programmlauf wäre das möglich gewesen. Geschlossene Fenster werden jetzt sofort im Hauptthread entsorgt.

**Wie es weitergeht** (Plan in [`docs/PLAN_KONTEN.md`](docs/PLAN_KONTEN.md)):
- **Version 2.4:** Einstellungen neu sortiert (Simulation/Echtgeld getrennt), Echtgeld-Seite, Testberichte und Zeitreise-Berichte zum Weitergeben, verständliche Expertenseiten.
- **Version 2.5:** weitere Börsen (legal aus Deutschland), mehr Streuung, Gewinnmitnahme messen, Handy-Webseite und E-Mail.

### Neu in Version 2.2: einheitliches Design nach Windows-11-Regeln – und weitere Rendite-Ideen gemessen

**Design nach festen Regeln statt nach Gefühl.** Die Oberfläche folgt jetzt den Gestaltungsregeln von Microsoft für Windows 11 (Fluent 2), den Kontrast-Vorgaben der Barrierefreiheit (WCAG) und üblichen Regeln für Finanz-Tabellen. Zusätzlich wurden typische Merkmale von Oberflächen entfernt, die „zusammengewürfelt“ oder „KI-generiert“ wirken.

| Regel | So setzt TRAID sie um |
|---|---|
| **Eine Schrift, feste Schriftgrößen** | Segoe UI Variable (Windows 11) bzw. Segoe UI (Windows 10). Nur sechs Größen: Beschriftung 9, Text 10, Untertitel 12, Kennzahl 18, Titel 21, Großanzeige 30 pt. |
| **Ruhige Flächen, eine Akzentfarbe** | Grau-weiße bzw. dunkle Flächen, Windows-Blau als einzige Akzentfarbe. Grün, Rot und Gelb nur mit Bedeutung: Gewinn, Verlust, Warnung. |
| **Lesbarer Kontrast** | Jede Kombination aus Schrift- und Flächenfarbe hat mindestens 4,5 : 1 (WCAG AA), in Hell und Dunkel. Ein Test prüft das bei jedem Build. |
| **Nie nur Farbe** | Gewinn und Verlust immer mit Vorzeichen (+/−). Käufe und Verkäufe stehen als Wort da, der Farbstrich ist nur Zusatz – auch bei Rot-Grün-Schwäche lesbar. |
| **Zahlen wie in Finanz-Programmen** | Rechtsbündig, deutsches Format (1.058,80 €). Kurse unter 1 € mit 4 Nachkommastellen. Stückzahlen bei Krypto bis 8, sonst höchstens 4 Nachkommastellen. Hebel als „1,2×“. |
| **Ein Symbolsatz statt Emoji** | 19 eigene Linien-Symbole auf einem 16er-Raster mit gleicher Strichstärke, wie die Windows-Systemsymbole. Häkchen und Auswahlpunkte im Windows-11-Stil. Berichte schreiben „OK“, „Achtung“, „Fehler“ statt ✅ ⚠️ ❌. |
| **Raster und Ausrichtung** | Abstände im 4-Pixel-Raster. In Tabellen stehen Texte links und Zahlen rechts, die Überschrift wie ihre Spalte. Textspalten wachsen mit dem Fenster, Zahlenspalten behalten ihre Breite. |
| **Nichts halb abgeschnitten** | Übersicht und Zeitreise rollen, statt Inhalte zu quetschen (wichtig bei 125–150 % Windows-Skalierung). Listen zeigen nur ganze Zeilen. Zu lange Namen enden mit „…“, Beträge bleiben immer ganz sichtbar. |
| **Klare Sprache** | Satzanfang groß, der Rest klein („Autopilot starten“). Der Seitentitel heißt wie der Eintrag in der Seitenleiste. Deutsche Monatsnamen in Diagrammen (Mär, Mai, Okt, Dez). |
| **Leere Flächen erklären sich** | Ein leeres Diagramm sagt, was zu tun ist, z. B. „Noch kein Backtest – links einstellen und „Backtest starten“ drücken“. |

**Was sich sichtbar ändert:**
- **Übersicht:** Die Kennzahl-Karten stehen in einer Reihe. Die letzten Käufe und Verkäufe erscheinen als Liste mit Datum, Name und Betrag; Stückzahl und Kurs zeigt ein Tooltip.
- **Zeitreise:** Neue Kopfkarte mit Datum und Uhrzeit, Status, vier Kennzahlen und Fortschrittsbalken. Die Schnellwahl (vor 1 Jahr, 2022 Bärenmarkt …) besteht aus kleinen Knöpfen. Nach dem Ende zeigt die Uhr das richtige Enddatum.
- **Expertenansicht:** Kontext beim Handel und Risikogrenzen stehen als übersichtliche Liste „Begriff – Wert“. Hebel überall als „×“, Kurse und Stückzahlen nach denselben Regeln.
- **Korrekturen:** Beim Schließen einer Position wird die exakte Stückzahl verkauft, nicht die gerundete Anzeige. Die Bildlaufleiste verschwindet wieder, wenn eine Seite kürzer wird.

**Typische Merkmale von „Vibe-Code“-Oberflächen – und was TRAID stattdessen macht:**

| Merkmal | Bei TRAID |
|---|---|
| Emoji und gemischte Sonderzeichen als Symbole | ein eigener, einheitlicher Symbolsatz |
| Viele kräftige Farben, jede Karte bunt | neutrale Flächen, eine Akzentfarbe |
| Zahlen linksbündig, wechselnde Nachkommastellen, „1.1666x“ | rechtsbündig, feste Regeln, „1,17×“ |
| Abgeschnittene Texte, gequetschte Karten | Rollseiten, ganze Zeilen, „…“ |
| Englische Reste und „Title Case“ | deutsche Begriffe, Satzanfang groß |
| Leere weiße Flächen ohne Hinweis | leere Zustände mit nächstem Schritt |

**Weitere Rendite-Ideen gemessen** (Regel wie immer: übernommen wird nur, was über mehrere Körbe **und** ab 2022 besser ist). Rendite pro Jahr, in Klammern größter Einbruch:

| Idee | Bisher | Mit der Idee | Entscheidung |
|---|---|---|---|
| **Halloween-Regel** („Sell in May“): Mai–Oktober ohne Aktien und Aktien-ETFs (12 Stufen-Zeiträume, `research/turbo.py`) | Ø 13,2 % (−19 %) | 10,5 % (−18 %); halbe Aktienquote 11,9 %; mit 2 % Zins auf das freie Geld 11,5 % | verworfen |
| dieselbe Regel je Stufe | Ausgewogen 9,6 %, ab 2022 12,9 % · Wachstum 14,1 %, ab 2022 13,9 % · Turbo 32,5 %, ab 2022 17,0 % | 7,9 %, ab 2022 8,9 % · 8,2 %, ab 2022 8,5 % · 31,1 %, ab 2022 16,0 % | verworfen (überall weniger) |
| dieselbe Regel bei reinem Halten (S&P 500 ab 2000, Welt ab 2014, US-Mix ab 2004, DAX-Aktien ab 2000) | 8,1 % (−42 %) | 5,8 % (−30 %) | verworfen: weniger Einbruch, aber deutlich weniger Rendite |
| **Kurzfristiges Krypto-Momentum** (Rendite der letzten 3–4 Wochen, wöchentlich bzw. täglich; 6 Krypto-Körbe, Kraken-Gebühren) | Supertrend 48,0 % (−43 %) | 21 Tage wöchentlich 17,4 % (−65 %); 28 Tage wöchentlich 26,5 % (−59 %); 28 Tage täglich 29,8 % (−51 %) | verworfen |
| **Stopp im Tagesverlauf** statt Verkauf zur nächsten Eröffnung (Kraken-Stopp-Auftrag, Supertrend-Linie, 6 Krypto-Zeiträume, `research/intraday_stop.py`) | 44,6 % (−60 %) | 26,9 % (−63 %); mit Wiedereinstieg am Folgetag 35,1 % (−64 %) | verworfen: Stopps lösen in kurzen Ausschlägen aus und kaufen teurer zurück |
| **Umschicht-Schwelle** 5 / 20 / 30 % statt 10 % (12 Stufen-Zeiträume) | 21,3 %, nach Steuern 18,3 % | 21,1 / 21,3 / 21,1 %, nach Steuern 18,0 / 18,2 / 18,1 % | bestätigt: 10 % bleibt |

**Nicht nachgebaut, mit Grund:**
- **„Leverage for the Long Run“** (Hebel nur über der 200-Tage-Linie): steckt im Kern schon in Turbo und Maximal – dort gibt es Hebel nur im Aufwärtstrend.
- **Schwankungs-gesteuerte Depots** (weniger investieren, wenn der Markt unruhig ist): Eine große Nachprüfung (Cederburg u. a. 2020) fand außerhalb der Original-Daten keinen Vorteil. In TRAID 1.8 als „Positionsgröße nach Marktunruhe“ gemessen und verworfen.
- **VIX-Laufzeitstruktur** als Warnsignal: Die Studien widersprechen sich, und für Xetra-ETFs und Krypto gibt es kein passendes Gegenstück.
- **Zinsen auf das freie Geld** bringen bei 2 % rund +0,4 Prozentpunkte (13,6 % statt 13,2 %). Die Einstellung gibt es seit Version 1.8.

**Ergebnis:** Keine neue Idee war besser. Deine Risikostufen handeln **unverändert**. Vergangene Ergebnisse sind keine Vorhersage, und Gewinn ist nie garantiert.

**Quellen:**
- Design:
  - [Fluent 2: Typografie](https://fluent2.microsoft.design/typography)
  - [Typografie in Windows 11](https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/typography)
  - [Farbe in Windows 11](https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/color)
  - [Geometrie in Windows 11 (Raster, Ecken)](https://learn.microsoft.com/en-us/windows/apps/design/signature-experiences/geometry)
  - [Segoe Fluent Icons (Systemsymbole)](https://learn.microsoft.com/en-us/windows/apps/design/style/segoe-fluent-icons-font)
  - [Was eine App unter Windows 11 gut macht](https://learn.microsoft.com/windows/apps/get-started/make-apps-great-for-windows)
  - [WCAG 2.1: Mindestkontrast 1.4.3](https://www.w3.org/WAI/WCAG21/Understanding/contrast-minimum.html)
  - [Lesbare Dashboards (Oracle)](https://docs.oracle.com/en/cloud/saas/planning-budgeting-cloud/pfusa/db_design_readability.html)
  - [Tipps für Zahlentabellen (Tableau)](https://www.tableau.com/blog/if-you-must-use-text-table-follow-these-5-design-tips-53766)
- „Vibe-Code“-Merkmale:
  - [7 Signs a UI Has Been Vibe Coded (Fountain Institute)](https://www.thefountaininstitute.com/blog/signs-vibe-coded-ui)
  - [How to avoid that vibe-coded look](https://robotsonpayroll.substack.com/p/how-to-avoid-that-vibe-coded-look)
  - [Why AI-generated UIs look off (DEV)](https://dev.to/kiwibreaksme/why-ai-generated-uis-look-off-and-the-one-principle-that-fixes-it-4j20)
  - [How to detect AI slop in your design](https://github.com/Laith0003/ux-skill/wiki/How-to-detect-AI-slop-in-your-design)
- Halloween-Regel:
  - [Andrade/Chhaochharia/Fuerst 2013: „Sell in May and Go Away“ Just Won't Go Away](https://rpc.cfainstitute.org/research/financial-analysts-journal/2013/sell-in-may-and-go-away-just-wont-go-away)
  - [Bouman/Jacobsen 2002: The Halloween Indicator (SSRN 76248)](https://www.tias.edu/docs/default-source/Kennisartikelen/ssrn-id76248.pdf?sfvrsn=2)
- Krypto-Momentum:
  - [Liu/Tsyvinski: Risks and Returns of Cryptocurrency (NBER w24877)](https://www.nber.org/system/files/working_papers/w24877/w24877.pdf)
  - [Liu/Tsyvinski/Wu: Common Risk Factors in Cryptocurrency](https://cowles.yale.edu/sites/default/files/2022-10/LiuTsyvinskiWu2019%20COMMON%20RISK%20FACTORS.pdf)
- Umschicht-Schwelle:
  - [NBIM: No-trade band rebalancing rules](https://www.nbim.no/contentassets/8cb41f89dce345f5a6a295238f7872fb/no-trade-band-rebalancing-rules-expected-returns-and-transaction-costs.pdf)
  - [Rebalancing mit Kosten (Financial Markets and Portfolio Management 2022)](https://link.springer.com/article/10.1007/s11408-022-00419-6)
- Schwankungs-gesteuerte Depots:
  - [Cederburg/O'Doherty/Wang/Yan 2020: On the performance of volatility-managed portfolios](https://www.lehigh.edu/~xuy219/research/COWY.pdf)
  - [Zusammenfassung bei Alpha Architect](https://alphaarchitect.com/does-portfolio-timing-based-on-volatility-signals-outperform-buy-and-hold/)
- Hebel über der 200-Tage-Linie:
  - [Leverage for the Long Run (Gayed/Bilello)](https://www.hvst.com/posts/leverage-for-the-long-run-XWaT5kmZ)
  - [Nachprüfung bei CXO Advisory](https://www.cxoadvisory.com/volatility-effects/leveraging-the-u-s-stock-market-based-on-sma-rules/)
- VIX-Laufzeitstruktur:
  - [VIX-Laufzeitstruktur als Signal (JRFM 2019)](https://mdpi.com/1911-8074/12/3/113)
  - [Doppeltes VIX-Signal (QuantConnect)](https://www.quantconnect.com/research/21143/harvesting-the-volatility-risk-premium-with-a-dual-vix-signal/)
- Ohne Link: Kaminski/Lo, „When do stop-loss rules stop losses?“ (Journal of Financial Markets 2014).

### Neu in Version 2.1: Ideen aus anderen Trading-Programmen und aus der Forschung – nachgebaut und gemessen

TRAID wurde mit bekannten Trading-Programmen und veröffentlichten Strategien verglichen. Die vielversprechenden Ideen wurden nachgebaut und mit denselben Kursen und Kosten gemessen wie die bisherigen Regeln. Übernommen wird nur, was über mehrere Körbe **und** ab 2022 messbar besser ist.

**Ergebnis:** Keine der zehn Ideen war besser als die bisherigen Regeln. Deine Risikostufen handeln deshalb **unverändert**. Neu sind die Strategie HAA (für US-ETFs), eine Variante von Time-Series-Momentum und die Messwerkzeuge.

**Woher die Ideen kommen:**

| Programm / Quelle | Was es macht | Was davon gemessen wurde |
|---|---|---|
| Freqtrade (Open Source, Krypto) | Python-Strategien, Backtests, „Protections“ wie eine Wartezeit nach dem Verkauf | Wartezeit nach Verkauf |
| TradingView-Skripte | Supertrend mit ADX-Filter gegen Fehlsignale im Seitwärtsmarkt | ADX-Filter |
| Composer (Strategie-Baukasten) | „Symphonies“: Umschichten nach Regeln, Gewichtung nach Schwankung | Gewichtung nach Schwankung, Umschichten auf die Werte im Aufwärtstrend |
| Pionex, Binance, OctoBot | Grid-Bots: Kaufen und Verkaufen auf festen Kursstufen | Grid-Bot auf Stunden- und Tageskursen |
| Hummingbot | Market Making (eigene Kauf- und Verkaufskurse stellen) | nicht gemessen: lohnt nur mit Gebühren nahe 0 und sehr schneller Börsenanbindung |
| Keller/Keuning 2023 | HAA: Frühwarn-Wert und Momentum über 1–12 Monate | HAA mit US- und Euro-ETFs |
| Hurst/Ooi/Pedersen; Krypto-Studien | Time-Series-Momentum über mehrere Zeiträume | TSMOM 1/3/6/12 Monate |
| George/Hwang 2004 | Kurse nahe am 52-Wochen-Hoch laufen oft weiter | Hebel nahe am Jahreshoch |

**Gemessen** (`research/turbo.py`; 10.000 € Start, Kosten wie bisher, Krypto mit Kraken-Gebühren; Rendite pro Jahr, in Klammern Ø größter Einbruch):

| Idee | Bisher | Mit der Idee | Entscheidung |
|---|---|---|---|
| ADX-Filter: Neukauf nur bei Trendstärke ≥ 15 / 20 / 25 (5 Krypto-Körbe) | 47,2 % (−42 %) | 45,7 % / 35,1 % / 33,0 % | verworfen |
| ADX-Filter in den Stufen Turbo, Maximal, Riskant (6 Zeiträume) | 37,1 % (−27 %) | 36,2 % (≥ 15) / 30,1 % (≥ 20) | verworfen |
| Wartezeit nach Verkauf 3 / 7 Tage (Krypto) | 47,2 % | 46,9 % / 45,1 % | verworfen |
| Neukauf nur über dem Kurs von vor 6 / 12 Monaten (Krypto) | 47,2 % | 34,8 % / 21,6 % | verworfen |
| Time-Series-Momentum 1/3/6/12 Monate, wöchentlich / täglich (Krypto) | 47,2 % | 17,2 % / 17,6 % | verworfen |
| Gewichtung nach Schwankung (4 Krypto-Körbe) | 49,8 % (−40 %) | 41,1 % (−39 %) | verworfen |
| Geld der fallenden Werte auf die steigenden verteilen – Turbo | 32,0 % (−28 %), ab 2022 16,7 % | 18,5 % (−50 %), ab 2022 −4,0 % | verworfen |
| dasselbe bei Maximal | 2018–21 96,8 %, ab 2022 52,4 % (−37 %) | 125,6 %, ab 2022 49,8 % (−44 %) | verworfen (ab 2022 schlechter) |
| Hebel nahe am 52-Wochen-Hoch **statt** nach Stimmung (Maximal 2018–26) | 79,3 % | 59,2 % (≤ 10 % unter dem Hoch) / 65,5 % (≤ 20 %) | verworfen |
| Hebel nahe am 52-Wochen-Hoch **zusätzlich** (Maximal) | 2018–21 96,8 %, ab 2022 52,4 % | 104,2 %, ab 2022 46,9 % | verworfen (ab 2022 schlechter) |
| Signale aus Kursen mit Dividenden (Stufe Wachstum) | 2018–26 10,5 % (−28 %), ab 2022 16,1 % | 14,1 % (−35 %), ab 2022 13,9 % | nicht umgestellt (uneinheitlich, andere Stufen gleich) |

**Grid-Bot** (`research/grid.py`: feste Kursstufen um den Startkurs, Gebühr 0,25 % wie ein Kraken-Limit-Auftrag bzw. 0,05 % wie bei Pionex):
- **Abwärtsmarkt 12/2024–12/2026, Stundenkurse:**

  | Coin | Grid-Bot (alle Einstellungen) | einfach halten | Trendregel (Supertrend) |
  |---|---|---|---|
  | BTC | −5 % bis −45 % | −40 % | −30 % |
  | ETH | −23 % bis −62 % | −58 % | **+62 %** |
  | SOL | −30 % bis −70 % | −70 % | −52 % |

  Im Schnitt der drei Coins: beste Grid-Einstellung (im Nachhinein gewählt, Kraken-Gebühr) −25 %, Trendregel rund −7 %, Halten −56 %. Bei BTC und SOL verlor ein Grid mit weitem Bereich weniger als die Trendregel.
- **Lange Sicht 2018–2026, Tageskurse, Kraken-Gebühr:**
  - BTC: Grid +40 % bis +91 %; Halten +542 %; Trendregel rund +1.500 %.
  - ETH: Grid +26 % bis +35 %; Halten +118 %.
  - Im Aufschwung verkauft ein Grid Stück für Stück und sitzt dann im Cash. Wird das Gitter dem Kurs nachgezogen, kauft es teuer zurück und verkauft billig (−20 % bis −99 %).
- **Fazit:** Ein Grid-Bot verliert im fallenden Markt etwas weniger als Halten, verdient im steigenden Markt aber nur einen Bruchteil. Deshalb nicht eingebaut.

**HAA – Hybrid Asset Allocation** (Keller/Keuning 2023):
- **Regel:** Monatlich entscheidet ein Frühwarn-Wert (inflationsgeschützte US-Anleihen, TIP).
  - Steigt er: die 4 stärksten von 8 Anlageklassen zu gleichen Teilen. Ein Wert mit negativem Momentum wird durch Anleihen bzw. Geldmarkt ersetzt.
  - Fällt er: alles in Anleihen oder Geldmarkt.
  - Momentum = Durchschnitt der 1-, 3-, 6- und 12-Monats-Rendite.
- **US-ETFs in US-Dollar** (inkl. Ausschüttungen; gemessen ab 08/2008 / 2018 / 2022):

  | | ab 08/2008 | ab 2018 | ab 2022 |
  |---|---|---|---|
  | HAA | 8,5 % (−20 %) | 8,9 % (−20 %) | 7,4 % (−17 %) |
  | 50/50 S&P 500 und US-Anleihen | 7,8 % (−23 %) | 7,4 % (−21 %) | 4,7 % (−20 %) |
  | S&P 500 | 12,1 % (−47 %) | 13,7 % (−34 %) | 10,7 % (−24 %) |

  Das bestätigt die Studie: weniger Rendite als Aktien pur, aber weniger als halb so tiefe Einbrüche.
- **Euro-ETFs an der Xetra** (S&P 500, Russell 2000, Europa, Schwellenländer, Immobilien, Rohstoffe, US-Staatsanleihen 7–10 und 20+ Jahre; Frühwarnung $-TIPS-ETF, Geldmarkt XEON; gemessen ab 05/2016 / 2018 / 2022):
  - HAA nur 1,7 % / 1,3 % / 0,7 % pro Jahr, mit Gold 2,6 % / 2,3 %.
  - Die Stufe „Ausgewogen“ schaffte im selben Zeitraum 11,1 % (−19 %) / 11,7 % (−19 %) / 14,2 % (−12 %).
- **Deshalb:** HAA ist als Strategie für Experten dabei (*Strategien & Backtest*, z. B. mit einem US-Konto über Alpaca), ersetzt aber keine Stufe.

**Warum diese Ideen hier nicht helfen:**
- Filter halten TRAID öfter aus dem Markt. Bei Krypto und Nasdaq kommen die großen Gewinne aber in wenigen starken Trends. Wer später einsteigt, verpasst genau diese Tage.
- Viele Ideen wurden mit US-Daten in US-Dollar oder für Börsen mit 0,05 % Gebühr entwickelt.

**Neu für Experten** (Expertenansicht → *Strategien & Backtest*):
- Strategie **HAA – Hybrid Asset Allocation**.
- **Time-Series Momentum** mit der Option „Mehrere Zeiträume“ (1/3/6/12 Monate) und wöchentlichem oder täglichem Umschichten.
- Die verworfenen Filter (ADX, Wartezeit, Momentum, Umschichten, 52-Wochen-Hoch) gibt es nur in den Messwerkzeugen, nicht in den Einstellungen.
- Für alle Messungen mit Anleihen- und Geldmarkt-ETFs lädt `research/fetch_adj.py` Kurse **inklusive Ausschüttungen**. Bei solchen ETFs besteht der Ertrag fast nur aus Zinsen; ohne Ausschüttungen sähen sie viel zu schlecht aus.

**Quellen:**
- Programme:
  - [Freqtrade „Protections“ (CooldownPeriod u. a.)](https://codeclimate.com/github/freqtrade/freqtrade/docs/includes/protections.md/source)
  - [Freqtrade vs. Hummingbot vs. CCXT](https://dev.to/trendrider/freqtrade-vs-hummingbot-vs-ccxt-which-should-you-use-1ma7)
  - [Open-Source-Krypto-Bots 2025 im Vergleich](https://dev.to/ctm8/7-best-open-source-crypto-trading-bots-2025-ranked-reviewed-fgi)
  - [Hummingbot vs. OctoBot](https://openalternative.co/compare/hummingbot/vs/octobot)
  - [So funktionieren Composer-Symphonies](https://help.composer.trade/article/214-6-how-composer-symphonies-work)
  - [Supertrend mit ADX-Filter (TradingView)](https://th.tradingview.com/script/TbK1rB5B-TrendShift-Supertrend-ADX-Regime-Adaptive-Strategy/)
- Grid-Bots:
  - [Grid-Trading-Studie (arXiv 2506.11921)](https://arxiv.org/pdf/2506.11921)
  - [Grid-Trading bei Bitcoin (Stevens Institute)](https://fsc.stevens.edu/cryptocurrency-market-making-improving-grid-trading-strategies-in-bitcoin/)
- HAA:
  - [Vorstellung durch Wouter Keller](https://indexswingtrader.blogspot.com/2023/02/introducing-hybrid-asset-allocation-haa.html) (Studie: SSRN 4166845)
  - [Nachbau bei TuringTrader](https://turingtrader-com.web.app/portfolios/keller-hybrid-asset-allocation)
  - [Diskussion auf QuantConnect](https://www.quantconnect.com/forum/discussion/14842/hybrid-asset-allocation/)
  - [Unabhängiger Backtest](https://mikelhsia.github.io/2024/04/09/2024-03-25-hybrid-asset-allocation)
- Robustheit und Momentum:
  - [Robustheit einfacher Allokationsregeln (Alpha Architect)](https://alphaarchitect.com/are-uber-simple-asset-allocation-systems-robust/)
  - [Time-Series- und Cross-Sectional-Momentum bei Krypto](https://acfr.aut.ac.nz/__data/assets/pdf_file/0009/918729/Time_Series_and_Cross_Sectional_Momentum_in_the_Cryptocurrency_Market_with_IA.pdf)
  - [Risiken und Renditen von Kryptowährungen (NBER w25882)](https://www.nber.org/papers/w25882.pdf)
- Bücher und Studien ohne Link:
  - Hurst/Ooi/Pedersen, „A Century of Evidence on Trend-Following Investing“
  - George/Hwang, „The 52-Week High and Momentum Investing“ (Journal of Finance 2004)

### Neu in Version 2.0: Zeitreise, neue Oberfläche, Uhr im Sekundentakt

**Zeitreise** (neu in der Seitenleiste): TRAID ab einem Tag deiner Wahl im Zeitraffer zuschauen.
- **So geht es:** Startdatum wählen oder eine Schnellwahl drücken (vor 1 Jahr, 2022 Bärenmarkt, 2020 Corona-Crash, 2018). Dazu Enddatum, Startgeld und Strategie („Meine Einstellungen“ oder eine Risikostufe), dann „Zeitreise starten“.
- **Tempo:** 1× (1 Tag in 5 Sekunden), 5× (1 Tag pro Sekunde), 25×, 100× oder Maximum. Pause, Weiter und Stopp jederzeit; das Tempo lässt sich während der Fahrt ändern.
- **Echter Ablauf ohne Blick in die Zukunft:** Es läuft derselbe Programmablauf wie im Testbetrieb. Die Kursquelle gibt nur heraus, was damals schon bekannt war: Tageskerzen erst nach Börsenschluss, während der Sitzung nur den Eröffnungskurs, Xetra mit 15 Minuten Verzögerung.
- **Getrennt vom Depot:** eigenes Übungskonto im Speicher; keine Berichte, Handy-Nachrichten oder Nachrichten-Abrufe. Dein Depot bleibt unberührt.
- **Was du siehst:** Datum und Uhrzeit der Zeitreise, Fortschritt, Depotwert gegen „einfach halten“ (Startgeld am ersten Tag gleich verteilt), größter Rückgang, jeder Kauf und Verkauf sowie die Werte, die TRAID gerade hält.
- **Beispiel** „Maximal“ im ersten Halbjahr 2022 (Bärenmarkt): 10.000 € → 15.150 €, einfach halten derselben Werte → 5.113 €.

**Neue Oberfläche:**
- **Design:** ruhigere Farben im hellen und dunklen Design, Seitenleiste mit Symbolen, farbige Kennzahl-Karten, Mini-Kurve im Depot-Feld, Diagramme mit Fläche.
- **Kopfzeile:** Die **Uhr läuft im Sekundentakt**. Daneben steht, ob die Börse offen ist und wie frisch die Kurse sind („Kurse gerade eben / vor 3 Min.“).
- **„Deine Werte“** ist jetzt eine Tabelle: Name, Status (Gehalten / Short / Hebel / Auftrag offen), Stück, Einstand, **Kurs jetzt**, Veränderung heute, Wert, Gewinn in € und %, Anteil am Depot.
- **Live-Kurse:** Während ein Lauf aktiv ist, holt TRAID die Kurse für die Anzeige **alle 20 Sekunden** (handeln tut es weiter nach seiner Regel). Eine Kursänderung blinkt kurz grün oder rot.
- **Lesbarkeit:** Schriftfarbe auf farbigen Flächen passt sich an (dunkle Schrift im dunklen Design).

**Gemessen: Kaufen kurz vor bzw. zur Markteröffnung** (`research/eroeffnung.py`; 8 Märkte, 2010–2026 und 2022–2026, Kosten 0,15 % je Kauf+Verkauf):

| Strategie | pro Jahr | einfach halten |
|---|---|---|
| Overnight (Schlussauktion kaufen, zur Eröffnung verkaufen) | −19 % bis −39 % | +9 % bis +41 % |
| Zur Eröffnung kaufen, zum Schluss verkaufen | −22 % bis −35 % | |
| Kurslücke nach unten zur Eröffnung kaufen | −8 % bis +3 % | |
| Monatswechsel (Kauf kurz vor Monatsende) | +1 % bis +7 % | |

Nichts davon schlägt Halten oder die Trendregel: Tägliches Hin und Her frisst die Kosten. TRAIDs Tagesregeln arbeiten bereits so: Sie entscheiden nach Börsenschluss und schicken den Auftrag **zur Eröffnung** (in „Deine Werte“ als „Auftrag offen“ zu sehen).

### Neu in Version 1.9: Stufe „Maximal“ – Hebel, Short und Internet-Stimmung

**Was „Maximal“ macht:**
- **Werte:** Nasdaq-100 (Technologie) sowie Bitcoin und Ether. Jeder Wert läuft mit der Supertrend-Regel: gehalten wird nur, solange sein Trend steigt.
- **Hebel nach Internet-Stimmung:** normal 1x. **2x** gibt es nur, wenn der Krypto-Angst-und-Gier-Index **Gier** zeigt (≥ 60) und der Trend steigt. Der Index fasst Social Media, Google-Suchen, Schwankung und Momentum zusammen und wird täglich frei abgerufen.
- **Short:** Bitcoin und Ether werden auch geshortet, aber nur in Abwärtsjahren (Kurs unter dem von vor 12 Monaten).
- Keine Gewinnsicherung. Auswahl: Schnellwahl **„Maximal (Hebel nach Stimmung)“** im Assistenten bzw. in den Einstellungen.

**Live-Simulation** (echter Programmablauf mit Vorgeschichte und Neustart; 10.000 € Start, 1 € je Auftrag, 7 % Kreditzins, 25 % Leihgebühr für Krypto-Shorts):

| Zeitraum | Turbo | Maximal ohne Short | **Maximal** |
|---|---|---|---|
| 2018–2026 | 121.121 € (größter Rückgang −28 %) | 1.667.500 € (−39 %) | **2.861.732 €** (−48 %) |
| 2019–2026 | 181.646 € (−25 %) | 2.057.940 € (−37 %) | **2.379.204 €** (−48 %) |
| 2022–2026 | 20.756 € (−23 %) | 49.792 € (−37 %) | **119.946 €** (−37 %) |

**Ehrlich dazu:**
- **Rückschau:** Nasdaq-100, Bitcoin und Ether waren die Gewinner des Jahrzehnts. Diese Zahlen sind ein Rückblick mit genau diesen Werten, keine Vorhersage.
- **Einbrüche:** Zwischendurch fiel das Depot um bis zu **48 %**.
- **Verlustgrenze:** Im Testbetrieb hebt TRAID die Drawdown-Grenze für diese Stufe automatisch auf 60 % an. Mit echtem Geld gilt deine eigene Grenze; liegt sie unter 50 %, stoppt TRAID in einem solchen Einbruch.
- **Hebel gibt es nur im Testbetrieb und bei IBKR.** Bei Kraken läuft „Maximal“ ohne Hebel (nur Krypto, Short über Margin), weil Krakens Margin-Zinsen (ca. 30 % p. a.) den Vorteil auffressen. Gemessen: Krypto 2022–26 mit 2x Hebel bei Kraken 11 % statt 20 % pro Jahr.
- **Bei IBKR:** Krypto läuft dort über Xetra-ETNs. Die lassen sich nicht shorten und meist nicht beleihen; Hebel und Short wirken dort vor allem beim Nasdaq-Teil.

**Gemessen und nicht eingebaut** (Werkzeuge: `research/turbo.py`, `research/daytrade.py`):

| Idee | Ergebnis | Entscheidung |
|---|---|---|
| Daytrading (Stundenkurse, 02/2025–12/2026, Kraken-Gebühren) | jede Variante −15 % bis −95 %; echtes Daytrading ohne Nacht-Positionen −67 % bis −95 %. Zum Vergleich: Tages-Supertrend +19 %, Halten −43 % | **verworfen** – Gebühren und Kursrauschen fressen alles |
| Dauerhaft 2x Hebel (Nasdaq + Krypto) | 91 % p. a., aber Rückgang −53 % (Maximal: 84 %, −38 %) | ersetzt durch Hebel nach Stimmung |
| 3x Hebel | 127 % p. a., Rückgang −69 %; 3x nur Krypto bei Kraken: −1 % p. a. | verworfen (zu nah am Totalverlust) |
| Bei extremer Gier verkaufen | 21–28 % statt 36 % p. a. | verworfen |
| Bei extremer Angst kaufen | 33–34 % statt 36 % p. a., tiefere Einbrüche | verworfen |
| Wikipedia-Aufmerksamkeit (Hype-Spitze verkaufen / Hype mit Hebel reiten) | kein Vorteil bzw. ab 2022 keiner | verworfen |
| **Hebel nur bei Gier (Index ≥ 50/55/60/65)** | 82/81/82/80 % p. a. – stabil über alle Schwellen | **übernommen (60)** |

**Nachrichten-Radar (Internet nach Schlagwörtern durchsuchen):** *Einstellungen → Nachrichten-Radar* einschalten. Neue Ansicht **Nachrichten**.
- TRAID liest alle 15 Minuten öffentliche Feeds (Google News, Cointelegraph, CoinDesk) und ordnet Schlagzeilen Bitcoin, Ether, Solana und Nasdaq zu.
- **Alarm-Wörter** (Hack, Klage, Verbot, Insolvenz, Betrug, Delisting …): Ab 2 Meldungen in 6 Stunden gibt es eine Warnung aufs Handy. Auf Wunsch kauft TRAID den Wert dann 24 Stunden **nicht nach**; Verkaufen bleibt immer erlaubt.
- **Hype-Wörter** (ETF-Zulassung, Rekordhoch, Zuflüsse …) ergeben nur einen Hinweis. Gekauft wird nie wegen einer Schlagzeile: Für Schlagzeilen gibt es keine Vergangenheit zum Testen, und wenn sie im Feed steht, ist der Kurs meist schon gesprungen.
- Messbar ist dagegen die Stimmung (Angst-und-Gier-Index), und genau die steuert den Hebel in „Maximal“.
- Wortlisten sind in den Einstellungen änderbar. Es werden nur öffentliche Seiten abgerufen, keine persönlichen Daten gesendet.

### Neu in Version 1.8: günstiger handeln, Probehandel, Abgleich, Dauerbetrieb

**Download:** [TRAID-Setup.exe](https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe) – der Link zeigt immer auf die neueste Version (Abschnitt „Download“ ganz oben).

**Für echtes Geld (Kraken):**
- **Limit zuerst – geringere Gebühr:** TRAID stellt Strategie-Aufträge erst als Limit zum besten Kurs ins Orderbuch. Das kostet 0,25 % Gebühr („Maker“) statt 0,40 %. Ist nach 5 Minuten nicht alles ausgeführt, geht der Rest als normaler Market-Auftrag. Not-Aus, Glattstellen und Stop gehen immer sofort.
  - Gemessen (Krypto 2014–2026): bestenfalls 59,3 % statt 57,0 % pro Jahr, wenn alles als Maker ausgeführt wird.
  - In der Praxis wird es etwas weniger, weil nicht jedes Limit zum Zug kommt.
  - Abschaltbar unter *Einstellungen → Extras*.
- **Probehandel per Knopf** (*Echtes Geld / Broker verbinden*): TRAID kauft die kleinste erlaubte Menge (ca. 3–4 €), verkauft sie sofort wieder und zeigt Kurse, Gebühren und Ergebnis an. Damit prüfst du die ganze Kette mit deinem Konto für wenige Cent. Vorher musst du „ECHTGELD“ eintippen und deine PIN eingeben.
- **Schlüssel-Check:** „Verbindung testen“ warnt deutlich, wenn dein Kraken-Schlüssel **Geld auszahlen** darf. Das prüft TRAID mit einer reinen Leseabfrage; es wird nichts ausgezahlt.
- **Echte Leihgebühren:** Für Shorts holt TRAID die tatsächlichen Rollover-Gebühren aus dem Kraken-Kontobuch statt sie zu schätzen. Dafür braucht der Schlüssel zusätzlich das Recht „Ledger-Einträge abfragen“; ohne dieses Recht schätzt TRAID weiter.
- **Täglicher Abgleich:** Wurde eine TRAID-Position außerhalb von TRAID geschlossen (von Hand oder durch eine Zwangsschließung bei Kraken), übernimmt TRAID den Kontostand. Du bekommst eine Warnung, und TRAID versucht nicht, einen Short „einzudecken“, den es nicht mehr gibt.

**Dauerbetrieb:**
- TRAID verhindert den Windows-Ruhezustand, solange ein Lauf aktiv ist (abschaltbar).
- Nach einem Internet-Ausfall pausiert TRAID wie bisher nach 5 Fehlern. Jetzt **macht es von selbst weiter**, sobald Kurse und Broker wieder antworten. Eine Pause von Hand bleibt bestehen.
- Neue Anleitung [docs/SERVER.md](docs/SERVER.md): TRAID auf einem kleinen Linux-Server (ca. 4–6 € im Monat) als Dienst betreiben, mit Not-Aus und IP-Sperre für den Kraken-Schlüssel. Der Selbsttest läuft dort ohne Bildschirm.

**Steuern:** Krypto- und Gold-Gewinne mit weniger als 1 Jahr Haltedauer rechnet TRAID jetzt mit deinem **persönlichen Steuersatz** ein (Standard 30 %, einstellbar unter *Einstellungen → Sparplan und Steuern*, Freigrenze 1.000 € im Jahr). Vorher fehlten sie in der Schätzung. „Nach Steuern ≈ …“ steht jetzt direkt in der großen Gewinnzeile der Übersicht.

**Vorwärtstest im Monatsbericht:** Jeder Monatsbericht rechnet dieselbe Strategie mit denselben Kursen als Simulation nach und zeigt die Abweichung. Kleine Abweichungen sind normal. Weicht es über Monate deutlich ab, stimmt etwas nicht. Erst wenn es über Monate passt, lohnt mehr Echtgeld. Gegenprobe in der Live-Simulation, Januar–Juli 2025:
- Krypto: höchstens 0,6 Prozentpunkte Abweichung im Monat.
- Turbo: höchstens 2 Prozentpunkte (Xetra-Kurse kommen verzögert).

**Gemessen und nicht übernommen:**

| Idee | Ergebnis (Ø pro Jahr) | Entscheidung |
|---|---|---|
| Mehrere Trendlinien kombinieren | Krypto 43–50 % statt 57 %, Turbo 25–29 % statt 30,5 %, Riskant 11–12 % statt 14,3 % | verworfen |
| Positionsgröße nach Marktunruhe | weniger Einbruch, aber z. B. Krypto 43–52 % statt 57 % | verworfen |
| Zinsen auf ungenutztes Geld (2 %) | +1,1 bis +1,5 Punkte | kein Automatismus: Kraken zahlt keinen Euro-Zins; IBKR zahlt auf größere Guthaben (ab ca. 10.000 €) automatisch; kleinere Beträge parken kostet mehr Gebühr als es bringt. Im Testbetrieb einstellbar („Guthabenzins“). |

### Neu in Version 1.7: Short (auf fallende Kurse) – auch mit echtem Geld über Kraken

**Einschalten:** *Einstellungen → Risiko* bzw. im Assistenten „Auf fallende Kurse setzen (Short)“ ankreuzen.

**Was TRAID dann tut (gemessen die beste von über 20 getesteten Varianten):**
- Short nur bei **Krypto**. Aktien und ETFs werden nie geshortet: Das war in jedem Test schlechter, z. B. Turbo 25 % statt 31 % pro Jahr.
- Short nur, wenn der Kurs **unter dem von vor 12 Monaten** liegt, also in einem echten Abwärtsjahr wie 2018 oder 2022. Ohne diesen Filter shortete TRAID auch Rücksetzer mitten im Aufwärtstrend und verlor dabei, z. B. 2021 −42 % mit Bitcoin-Shorts.
- Für Shorts eine **engere Stopp-Linie** (ATR × 2 statt × 3): Bei einer Gegenbewegung deckt TRAID schneller ein.
- Ein laufender Short wird **nie aufgestockt**, nur verkleinert, wenn er durch steigende Kurse zu groß wird.
- Die Leihgebühr von Kraken (ca. 0,01–0,02 % alle 4 Stunden) rechnet TRAID mit **25 % pro Jahr** ein: im Testbetrieb als Kosten, bei echtem Geld als Schätzung im TRAID-Budget.

**Echtes Geld über Kraken-Margin:**
1. Dein Kraken-Konto muss für Margin-Handel freigeschaltet sein. Kraken prüft dafür Wohnsitz und Verifizierungsstufe; in der EU gelten eigene Bedingungen. Der API-Schlüssel braucht keine zusätzlichen Rechte.
2. **„Testauftrag prüfen“** lässt mit angekreuztem Short zusätzlich einen Short-Testauftrag prüfen (Kraken „validate“, nichts wird ausgeführt). Ob dein Konto Margin wirklich nutzen darf, meldet Kraken erst beim echten Auftrag. Lehnt Kraken ab, steht der Grund im Protokoll.
3. TRAID eröffnet den Short als Margin-Verkauf mit Krakens kleinster Stufe (Parameter 2). Die Größe begrenzt TRAID selbst auf das Budget, also effektiv **ohne Hebel**. Eingedeckt wird mit einem Auftrag, der nur reduziert (`reduce_only`).
4. **Deine eigenen Coins bleiben unberührt:** Die Short-Position liegt bei Kraken getrennt von deinem Bestand. TRAID verkauft dafür nie deine Bitcoin. Auch nach einem Neustart erkennt es seinen Short richtig, und der Not-Aus deckt nur TRAIDs Short ein.
5. Mit 10 € geht es auch: Kraken verlangt für Margin dieselbe Mindestmenge (Bitcoin ≈ 0,00006 BTC).

**Ehrliches Ergebnis** (Krypto pur BTC+ETH, Kraken-Gebühren und -Leihkosten, 10.000 € Start):

| | ohne Short | mit Short |
|---|---|---|
| Live-Simulation 2018–2026 | 379.113 €, größter Rückgang −48 % | **477.093 €**, −48 % |
| Live-Simulation 2019–2026 | **438.636 €**, −41 % | 409.168 €, −46 % |
| Live-Simulation 2022–2026 | 24.097 €, −37 % | **42.193 €**, −42 % |
| Backtest, Ø über 4 Krypto-Märkte | 57,0 % pro Jahr, Ø −46 % | 64,6 % pro Jahr, Ø −46 % |

Short hilft in langen Abwärtsphasen (2018, 2022) und kostet in Boomjahren. Die größten Rückgänge werden eher etwas tiefer. Mit 9, 10, 11, 13 oder 15 statt 12 Monaten lag das Ergebnis zwischen 54 % und 64 % pro Jahr; der Vorteil hängt also stark vom Zeitfenster ab. **Kein sicherer Vorteil, daher Standard aus.**

**Zwei Fehler gefunden und behoben**, beide hatten Short früher schlechter aussehen lassen:
- Shorts wurden nur in ganzen Stücken eröffnet. Bei Bitcoin für 40.000 € kam mit 10.000 € also nie ein Short zustande. Krypto-Shorts gehen jetzt auch in Bruchteilen.
- Ein laufender Short wurde nach jedem Kursrutsch aufgestockt, also tief nachverkauft. Im Corona-Crash im März 2020 kostete das viel.

Außerdem behoben: Weitere eigene Coins im Konto hätten TRAIDs Positionsgröße bei Short oder Kauf blockiert, weil sie ins Gesamtrisiko eingerechnet wurden. Jetzt zählen nur TRAIDs eigene Positionen.

**Hebel 100x für eine Woche?** Gemessen in `research/hebel_woche.py` an allen Wochen 2018–2026:
- Bitcoin mit 100x: in **9 von 10 Wochen Totalverlust**, weil eine Gegenbewegung von 0,5 % reicht.
- Beste Woche: aus 10 € wurden ca. 290 €.
- Selbst wer die Richtung jeder Woche vorher kennt, verliert mit 100x in 78 % der Wochen alles.
- Gewinne immer wieder voll eingesetzt: Ab 3x war das Geld irgendwann komplett weg.

TRAID nutzt deshalb höchstens 2x (Turbo, mit Trendausstieg) und bei Kraken gar keinen Hebel.

### Neu in Version 1.6: echtes Geld ab 10 € (Kraken) und der Verbesserungsplan umgesetzt

**Echtes Geld mit 10 € – so geht es:**
1. Kraken-Konto (verifiziert), unter *Einstellungen → API* einen Schlüssel anlegen: Guthaben abfragen, Aufträge/Trades abfragen, Aufträge erstellen und stornieren – **ohne** Auszahlungsrecht.
2. TRAID: *Einrichten* oder *Einstellungen → Echtes Geld / Broker verbinden → Kraken*. Budget-Deckel **10 €** und max. Orderwert 10 € sind vorbelegt.
3. **„Verbindung testen“** – zeigt Guthaben und den Mindestauftrag je Wert. Gemessen am 02.12.2026: Bitcoin ≈ 3,30 €, Ether ≈ 3,10 €. 10 € reichen also für beide mit je 5 €.
4. **„Testauftrag prüfen“** – Kraken prüft einen echten Auftrag (Schlüssel, Handelsrecht, Mindestmenge), **führt ihn aber nicht aus**.
5. PIN setzen, dann „Autopilot starten“ und „ECHTGELD“ bestätigen. TRAID handelt Bitcoin und Ether rund um die Uhr nach der Supertrend-Regel, ohne Hebel. Gebühr 0,40 % je Auftrag.

Hinweis: Die Mindestmenge gilt in Stück (z. B. 0,00006 BTC). Steigt Bitcoin stark, steigt auch der Mindestauftrag in Euro. Ab etwa 83.000 € je BTC reichen 5 € je Wert nicht mehr. Mit 15–20 € hast du Puffer; der Verbindungstest zeigt es jederzeit an.

Warum Kraken und nicht IBKR für 10 €: Bei IBKR kostet ein Xetra-Auftrag mindestens ca. 1,25 €, ganze ETF-Anteile kosten 50–150 €. Das lohnt sich erst ab einigen hundert Euro.

**Neue Sicherheit für echtes Geld (wichtig, wenn du im selben Konto schon eigene Werte hast):**
- Mit Budget-Deckel zählt, verkauft und schließt TRAID **nur, was es selbst gekauft hat**. Das berechnet es aus seinen eigenen gespeicherten Ausführungen über alle Läufe. Deine eigenen Bitcoin bleiben unberührt, auch beim Not-Aus.
- Deine eigenen offenen Aufträge storniert TRAID nicht.
- Fremde Trades zählt TRAID nicht mit.
- Übersicht, Berichte und die Tagesverlust-/Drawdown-Grenzen beziehen sich auf **TRAIDs Anteil** (Budget + eigenes Ergebnis), nicht auf dein ganzes Konto.
- Aufträge unter der Mindestmenge des Brokers schickt TRAID gar nicht erst los. Reste, die nicht mehr verkaufbar wären („Staub“), vermeidet es.

**Plan umgesetzt – gemessen, nur Verbesserungen übernommen.** Wichtig: Entschieden wurde mit der **Live-Simulation mit Vorgeschichte** (`research/replay.py`). Im einfachen Backtest startet der Autopilot ohne Vorgeschichte und schneidet dadurch zu schlecht ab. Das hatte die ersten Backtest-Zahlen für „Auch mal Risiko“ zu günstig für Supertrend aussehen lassen; sie sind korrigiert.

| Idee | Ergebnis | Entscheidung |
|---|---|---|
| Krypto rund um die Uhr (auch in Xetra-Körben) | Live-Simulation Turbo 2022–26: 20.756 € statt 20.011 € | **übernommen** |
| Supertrend bei Körben mit Krypto | Faire Live-Simulation mit Vorgeschichte, 10.000 € ab 2022: Turbo-Korb 20.756 € statt 7.667 € (Autopilot); Krypto pur 24.097 € statt 5.192 €; „Auch mal Risiko“ gleiche Rendite (15.101 € statt 15.551 €) bei halb so tiefem Einbruch (−14 % statt −26 %) | **übernommen** |
| Supertrend-Startfehler (ohne Vorgeschichte „aufwärts“) | Turbo ab 2022: 16,7 % statt 11,7 % p. a. | **behoben** |
| Kraken-Gebührenprofil (0,40 %) | realistische Kosten | **übernommen** |
| Krypto-ETNs für IBKR (VBTC.DE, ZETH.DE) | Turbo auch mit IBKR möglich | **übernommen** |
| Steuer-Haltefrist für Krypto/Gold abwarten | wirkt praktisch nie (Supertrend hält selten 300+ Tage) | als Option, Standard aus |
| Gewichtung nach Schwankung | Turbo 10,3 % statt 32,0 % p. a. | verworfen |
| Short im Abwärtstrend | Turbo 15,5 % statt 32,0 % p. a. | verworfen (ab 1.7 als Option nur für Krypto, s. oben) |
| Kreditzins 4 % statt 7 % | Turbo 33,3 % statt 32,0 % p. a. | nur Info (Simulation rechnet vorsichtig) |
| Supertrend auch für „Ausgewogen“/„Mehr Wachstum“ | deutlich schlechter als der Autopilot | verworfen |

### Neu in Version 1.5: Turbo-Stufe und bekannte Handelsstrategien

**Frage:** Kann TRAID 20 % in 1–3 Monaten erreichen? **Ehrliche Antwort aus über 100 Messläufen mit echten Kursen:** 20 % in einem Quartal entspricht hochgerechnet rund 100 % pro Jahr – das schafft keine bekannte Strategie verlässlich. Was die Messung zeigt:

- Mit reinen Aktien (S&P 500, Nasdaq, DAX, Einzelaktien) kam keine Strategie ohne Hebel regelmäßig auf +20 % je Quartal (in 0–3 % aller 3-Monats-Zeiträume). Mit 3-fachem Hebel öfter – aber dann genauso oft −20 %.
- Am besten war die neue Stufe **„Turbo (max. Rendite)“**: ein gestreuter Korb aus Welt-Aktien, Schwellenländern, Nasdaq-100, Gold, Anleihen, Bitcoin und Ether. Jeder Wert wird nur gehalten, solange sein **Supertrend** nach oben zeigt. **Hebel 2x** gilt nur im Aufwärtstrend, mit **Gewinnsicherung 30 %**.
- Turbo, gemessen 2018–2026 (10.000 € Start, 1 € je Auftrag, Kreditzinsen für den Hebel eingerechnet, vor Steuern):

| | Turbo | Halten desselben Korbs |
|---|---|---|
| Rendite pro Jahr | **32,0 %** | 16,7 % |
| größter Einbruch | −28 % | −40 % |
| +20 % irgendwann innerhalb von 3 Monaten erreicht | **30–36 % der Zeiträume** | 17 % |
| nach 3 Monaten ≥ +20 % | 20 % | 11 % |
| nach 3 Monaten ≤ −20 % | 0–0,4 % | 1,3–2,5 % |
| typisches Quartal (Median) | **+5 %** | +4 % |
| +20 % innerhalb von 1 Monat | 8 % | 1 % |
| Quartal mit Verlust | ca. 35 % | ca. 37 % |

(Zahlen nach der Korrektur in Version 1.6: Supertrend gibt erst nach genug Verlauf ein Signal – vorher startete die Regel ohne Vorgeschichte fälschlich mit „aufwärts“.)

**Gegenprobe nur 2022–2026** (mit dem Krypto-Crash 2022, gleiche Bedingungen): Turbo 16,7 % pro Jahr bei −23 % größtem Einbruch, Halten desselben Korbs 8,1 % bei −30 %; +20 % nach 3 Monaten nur noch in 13 % der Zeiträume (Halten 4 %). In der Live-Simulation über den echten Programmablauf (`research/replay.py`, Tag für Tag mit Verzögerung, Gebühren und Zinsen) wurden aus 10.000 € von Januar 2022 bis November 2026 rund 20.800 €. Die hohen Zahlen der ganzen Periode stammen also stark aus dem Boom 2020/21.

Über 2018–2026 erreichte Turbo das 20-%-Ziel in gut **jedem dritten Quartal** zwischendurch und in gut **jedem fünften Quartal** am Ende – in **jedem dritten Quartal steht ein Verlust**. Beide Teilzeiträume waren besser als Halten (2018–2021: 56 % gegenüber 28 % pro Jahr; 2021–2026: 23 % gegenüber 15 %; ganz ohne 2021, also 2022–2026: 16,7 % gegenüber 8,1 %). Die Monte-Carlo-Simulation (10.000 zufällig zusammengesetzte 3-Monats-Verläufe aus echten Tagesrenditen) bestätigt die Größenordnung.

**Wichtige Einschränkungen:**
- Der Zeitraum enthält den Krypto-Boom 2020/21; ohne Krypto wäre Turbo deutlich schwächer.
- Die Strategie wurde ausgewählt, nachdem die Ergebnisse bekannt waren. Ihre Einstellungen (ATR 10 × 3) sind allerdings die Standardwerte und wurden nicht angepasst.
- Mit Hebel können Kurslücken die Gewinnsicherung überspringen.
- Mit echtem Geld geht Turbo nur eingeschränkt: Krypto gibt es nicht über IBKR, Kraken erlaubt in TRAID keinen Hebel. **Turbo ist für den Testbetrieb gedacht.**

Auswahl: Assistent oder *Einstellungen → Schnellwahl „Turbo (max. Rendite)“* bzw. Häkchen „Turbo-Strategie“. Alle Zahlen und Gegenproben stehen in Abschnitt 2d.

**Neu eingebaute bekannte Strategien** (auch einzeln im Backtest wählbar):
- Dual Momentum (Antonacci)
- Accelerating Momentum
- Turtle Trading (Donchian 55/20 mit ATR-Größe)
- MACD mit 200-Tage-Filter
- Connors RSI(2)
- Supertrend
- Time-Series Momentum (Moskowitz)
- Gehebelter Trend („Leverage for the Long Run“)

**Fehler behoben (betraf alle Stufen):** Zur Xetra-Eröffnung lieferte Yahoo noch den Vortageskurs (~15 Min. Verzögerung). Wartende Aufträge scheiterten an der Datenprüfung und gingen bis zum nächsten Tag verloren. Jetzt warten sie, bis ein aktueller Kurs da ist.

### Neu in Version 1.4: deine ausgewählten Zusatzfunktionen

| Funktion | Wo | Kurz erklärt |
|---|---|---|
| **PIN für echtes Geld** | Einstellungen → Sicherheit | Echtgeld-Start, Broker verbinden/ändern und das Aufheben von Sperren bzw. Not-Aus fragen nach der PIN. Gespeichert wird nur ein verschlüsselter Prüfwert (PBKDF2), nach 5 Fehlversuchen 5 Minuten Pause. Kommandozeile: PIN-Abfrage bzw. `TRAID_PIN`. Schützt vor Fremdzugriff am eigenen PC – nicht vor jemandem mit vollem Zugriff auf Windows. |
| **Steuer-Rechner** | Übersicht („Steuer (Schätzung)“), Tages-/Monatsbericht | Abgeltungsteuer 25 % + Soli 5,5 % (+ Kirchensteuer 8/9 %), Sparerpauschbetrag (einstellbar), **FIFO** wie vom Finanzamt verlangt, getrennte Verlusttöpfe (Aktienverluste nur mit Aktiengewinnen), Teilfreistellung 30 % für Aktien-ETFs, Verlustvortrag ins nächste Jahr. Krypto und Xetra-Gold: nach 1 Jahr steuerfrei, sonst persönlicher Steuersatz – getrennt ausgewiesen. Zusätzlich: Steuer, die beim Verkauf aller Werte heute anfiele. *Schätzung, keine Steuerberatung* (nicht berücksichtigt: Vorabpauschale, Quellensteuer, andere Depots). |
| **Sparplan** | Einstellungen → Sparplan und Steuern | Jeden Monat ab dem gewählten Tag einen Betrag nachlegen. Testbetrieb: virtuelle Einzahlung (zählt nie als Gewinn, kein Doppelbuchen nach Neustart). Broker: TRAID darf um die Rate mehr einsetzen und erinnert dich, das Geld selbst zu überweisen. Der Autopilot kauft gezielt nach – aber nur, wenn die Gebühr höchstens 1 % des Auftrags ausmacht (bei 1 € Gebühr also ab 100 €). |
| **Mehr Anlageklassen** | Assistent und Einstellungen | Neu ankreuzbar: Dividenden-ETF (VGWD), Nachhaltig/ESG (XZW0), Immobilien/REITs (IQQ6), Rohstoffe breit (EXXY), Nasdaq-100 (SXRV) – alle auf Xetra in Euro, Kurse bei Yahoo geprüft. |
| **Eigene Aktien per Suche** | Einstellungen → „Wert suchen …“ | Namen eintippen (z. B. „Apple“), TRAID zeigt Treffer mit Börse und bevorzugt Euro-Handelsplätze (Xetra `APC.DE`). Übernommen werden nur Werte mit Euro-Kursen und mindestens 60 Handelstagen Historie; Haken „Eigene Werte“ setzt der Dialog selbst. |
| **KI-Kandidat (Gradient Boosting)** | Strategie `gbm_trend`, Autopilot-Parameter `ml` | Lernendes Modell schätzt, ob der Kurs in einem Monat höher steht (monatlich neu trainiert, nur Vergangenheitsdaten). **Gemessen: Ø 4,2 % pro Jahr gegenüber 8,5 % beim Halten**; der Autopilot wählt es als Kandidat praktisch nie – deshalb nicht voreingestellt (Zahlen in Abschnitt 2b). |
| **Handy-Benachrichtigung** | Einstellungen → Benachrichtigungen | **ntfy** (App, ohne Konto; zufälliger Themenname wie ein Passwort) oder **Telegram-Bot** (Token in der Windows-Anmeldeinformationsverwaltung, „Chat suchen“ findet die Chat-ID). Wählbar: Käufe/Verkäufe, Probleme, Tages-/Wochen-/Monatsbericht. Höchstens 30 Nachrichten pro Stunde, Doppeltes wird unterdrückt; Netzprobleme stören den Handel nie. |
| **Wochen-/Monatsbericht** | Berichte → „Wochenbericht“ / „Monatsbericht“ | HTML mit Depotwert-Kurve (Maus zeigt Werte), Monatsrenditen-Tabelle (bereinigt um Ein-/Auszahlungen), Käufen/Verkäufen, Auffälligkeiten und Steuern. Entsteht automatisch zum Wochen-/Monatswechsel; im Browser per Strg+P als PDF speicherbar. |
| **Symbol neben der Uhr** | Einstellungen → Extras | Schließen des Fensters lässt den Autopiloten im Infobereich weiterlaufen. Menü: Öffnen, Pause/Fortsetzen, NOT-AUS, Beenden. Hinweise erscheinen dann als Windows-Benachrichtigung. |
| **Mehrere Testdepots** | Einstellungen → Extras, Ansicht „Vergleich“ | Weitere Risikostufen („Sicher“ … „Mutig“) laufen virtuell mit gleichem Startbetrag und denselben echten Kursen mit. Kurse werden geteilt abgefragt (schont Yahoo). Vergleichstabelle und gemeinsame Kurve. |
| **Xetra-Echtzeit über IBKR** | Einstellungen → Kursquelle „Interactive Brokers“ | Kurse direkt aus TWS/IB Gateway (eigene, nur lesende API-Verbindung) statt ~15 Min. verzögert – auch im Testbetrieb mit virtuellem Geld. Braucht das IBKR-Marktdaten-Abo für Xetra. |
| **Krypto echt mit Kraken** | Einstellungen → „Echtes Geld / Broker verbinden“ | Offizielle Kraken-API, rund um die Uhr, nur Long, kein Hebel. Kraken hat **kein Demokonto** – üben im Testbetrieb. Schlüssel **ohne** Auszahlungsrecht anlegen. Not-Aus verkauft nur die Werte, die TRAID verwaltet. Ältere Kurse (über 720 Kerzen) ergänzt TRAID aus Yahoo. |
| **Update-Prüfung** | Einstellungen → Extras | Einmal am Tag Blick auf die GitHub-Releases (ohne persönliche Daten). Bei neuer Version öffnet TRAID auf Wunsch die Download-Seite; Datenbank und Einstellungen bleiben beim Installieren erhalten. |
| **Dauerhafter Download** | [Releases](https://github.com/zuehlsdorfsneax-png/Hihi/releases) | Jede neue Version erscheint automatisch als Release (siehe unten). |

**Weitere Verbesserungen in 1.4**
- **Testlauf läuft nach dem Schließen weiter:** Wird TRAID beendet, gilt der Lauf als *unterbrochen* und wird beim nächsten Start fortgesetzt (Kassenbuch geprüft) – statt mit neuem Startkapital von vorn zu beginnen. Auch vor dem Update begonnene Testläufe lassen sich fortsetzen.
- **Fehler behoben (IBKR):** TRAID übergab Yahoo-Symbole wie `EUNL.DE` unverändert an Interactive Brokers, die den Wert als `EUNL` an `IBIS`/`IBIS2` führen – Autopilot-Aufträge über IBKR wären abgelehnt worden. Jetzt übersetzt TRAID in beide Richtungen (auch Positionen und Ausführungen).
- Einstellungen zu Anzeige, Steuern, Benachrichtigungen und Sparplan verändern nicht mehr die „Version“ des Handels – ein laufender Test bleibt fortsetzbar.

**Dauerhafter Download (GitHub-Release):** Läuft automatisch. Sobald eine neue Versionsnummer gepusht ist, veröffentlicht der Windows-Build nach rund 15 Minuten das Release `vX.Y.Z` mit Setup, portabler ZIP und `SHA256SUMS.txt` – ohne Ablaufdatum. Der feste Link [https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe](https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe) zeigt immer auf die neueste Version, und die Update-Prüfung im Programm findet sie.

### Was TRAID protokolliert und wie es „lernt“

- **Jede Order** speichert, warum sie entstand (Strategie und Signal), den Kurs bei der Entscheidung, den Ausführungskurs und die Gebühr. Der Bericht zeigt daraus die **Ausführungsqualität (Slippage)**.
- **Jede Ablehnung** speichert ihren Grund. Der Bericht gruppiert sie (z. B. „Geld reicht nicht“, „Kurse veraltet“, „Börse geschlossen“) und gibt einen **Tipp**.
- **Datenprobleme**, verpasste Kerzen (PC im Ruhezustand), Risikosperren und Programmfehler erscheinen als Auffälligkeiten.
- Das **Lernjournal** (`journal.jsonl` je Lauf) erkennt Probleme, die an mehreren Tagen wiederkehren.
- **Der Autopilot lernt aus seinen eigenen Wechseln:**
  - Jeder Strategiewechsel wird nach 3 Monaten geprüft: Hat er sich gegenüber der alten Strategie gelohnt?
  - Lagen die letzten Wechsel überwiegend daneben, wechselt er künftig vorsichtiger (höhere Schwelle). Lagen sie richtig, wird er wieder etwas mutiger.
- **Ehrlicher Vergleich:** Der Bericht vergleicht jeden Tag mit „einfach Halten derselben Werte seit Start“.
- Alle Protokolle liegen im Ordner des Kontos: `%LOCALAPPDATA%\TRAID\konten\<Kennung>\` (`reports\`, `logs\`, `data\traid.db`). Die Kennung (z. B. `konto-1`) steht in der Kontenauswahl unten auf der Karte.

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

Die Daten liegen getrennt vom Programm unter `%LOCALAPPDATA%\TRAID`, je Konto in einem eigenen Ordner `konten\<Kennung>\`: `data\traid.db` (Datenbank), `logs\` (rotierende Logs), `backups\` (tägliche Sicherung, 14 Tage), `settings.json` (Einstellungen ohne Schlüssel), `pin.json` (nur ein Prüfwert der PIN). Gemeinsam für alle Konten: `cache\` (Kursdaten) und `papierkorb\` (gelöschte Konten).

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

Mit `-Konto konto-1` (Kennung aus der Kontenauswahl) öffnet der Autostart direkt dieses Konto und setzt sein Depot mit geprüftem Kassenbuch fort; ohne `-Konto` erscheint die Kontenauswahl. Mit `-Headless -Konto konto-1` läuft der Autopilot ganz ohne Fenster; das Protokoll liegt in `%LOCALAPPDATA%\TRAID\konten\konto-1\logs`. Echtgeld startet nie unbeaufsichtigt ohne ausdrückliche Bestätigung.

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

**KI-Kandidat Gradient Boosting (Version 1.4, ausgewählte Zusatzfunktion A6)** – gleiche Messmethode (echte Tageskurse, 10.000 € Start, 1 € je Auftrag, vor Steuern):

| Markt | Halten | KI allein (`gbm_trend`) | Autopilot | Autopilot + KI-Kandidat |
|---|---|---|---|---|
| S&P 500 seit 2000 | 6,2 % / −56 % | 2,2 % / −46 % | 7,8 % / −34 % | 7,8 % / −34 % |
| Nasdaq-100 seit 2000 | 7,9 % / −81 % | 6,0 % / −48 % | 7,5 % / −64 % | – |
| DAX seit 2000 | 5,0 % / −73 % | −0,5 % / −65 % | 7,4 % / −33 % | 7,4 % / −33 % |
| MSCI World seit 2009 | 12,4 % / −34 % | 7,3 % / −31 % | 12,2 % / −34 % | 12,2 % / −34 % |
| S&P 500 in € seit 2010 | 13,3 % / −34 % | 10,3 % / −31 % | 10,9 % / −34 % | – |
| US-Mix seit 2004 | 6,7 % / −24 % | 2,2 % / −20 % | 5,5 % / −23 % | – |
| Klassik seit 2009 | 7,7 % / −15 % | 2,0 % / −16 % | 6,8 % / −16 % | 6,8 % / −16 % |
| **Ø dieser 7 Märkte** | **8,5 % / −45 %** | **4,2 % / −37 %** | **8,3 % / −34 %** | |

(Rendite pro Jahr / größter Einbruch. „Autopilot + KI“ wurde aus Zeitgründen auf 5 Märkten gemessen, Stufe „Ausgewogen“ 2018–2026: 9,4 % / −14 %.)

Ergebnis: Das lernende Modell allein verdient auf allen 7 Märkten **deutlich weniger als einfaches Halten** und hat größere Einbrüche als der Autopilot. Als zusätzlicher Kandidat wählt der Autopilot es praktisch nie (keine Verbesserung, nur mehr Rechenzeit). Deshalb ist es **nicht voreingestellt**. Zum Ausprobieren: Strategie „KI – Gradient Boosting“ im Backtest bzw. Autopilot-Parameter `ml = 1` (Expertenansicht).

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

## 2d. Forschung: bekannte Strategien und das Ziel „+20 % in 1–3 Monaten“ (Version 1.5)

Gemessen mit echten Tageskursen bis 30.11.2026, 10.000 € Start, 1 € je Auftrag, Spread/Slippage und Kreditzinsen (7 % p. a.) eingerechnet, vor Steuern. „3M ≥ +20 %“ = Anteil aller 3-Monats-Zeiträume (jeder Starttag), die mit mindestens +20 % endeten. „3M ≤ −20 %“ entsprechend für Verluste.

**Alle Strategien, Durchschnitt über 10 Märkte** (S&P 500, Nasdaq-100, DAX seit 2000; Welt-ETFs 2014; US-Mix 2004; DAX-Aktien 2000; Bitcoin 2014; Krypto+Anleihen 2017; Offensiv-Mix 2014; Stufe „Auch mal Risiko“ 2018):

| Strategie | Rendite p. a. | Ø größter Einbruch | 3M ≥ +20 % | 3M ≤ −20 % |
|---|---|---|---|---|
| Halten | 15,2 % | −56 % | 9,8 % | 4,5 % |
| Autopilot (bisher) | 8,7 % | −43 % | 4,0 % | 1,7 % |
| Dual Momentum | 20,1 % | −50 % | 12,2 % | 4,1 % |
| Accelerating Momentum | 11,6 % | −52 % | 11,1 % | 6,1 % |
| Momentum Top 1 | 16,6 % | −52 % | 12,8 % | 5,3 % |
| Time-Series Momentum | 8,6 % | −27 % | 2,5 % | 0,2 % |
| Turtle (Donchian 55/20) | 6,1 % | −20 % | 2,6 % | 0,0 % |
| MACD + 200-Tage-Filter | 9,7 % | −23 % | 4,0 % | 0,2 % |
| Supertrend | 15,3 % | −34 % | 7,2 % | 0,8 % |
| Connors RSI(2) | 1,0 % | −20 % | 0,3 % | 0,3 % |
| Gehebelter Trend 2x | 19,6 % | −51 % | 12,7 % | 5,1 % |
| Gehebelter Trend 3x | 13,3 % | −66 % | 14,5 % | 7,2 % |
| Halten mit 2x Hebel | 8,9 % | −80 % | 16,2 % | 11,6 % |

Die Durchschnitte sind stark von Bitcoin geprägt. Ohne Krypto lagen alle Strategien bei 0–13 % pro Jahr: Turtle, MACD und RSI(2) auf Aktienindizes nur bei 0–3 %. Hebel ohne Trendfilter endete auf Einzelmärkten mehrfach mit −90 % bis −100 %.

**Auf gestreuten Körben mit Krypto/Tech** (6 Körbe) war **Supertrend mit 2x Hebel** am besten:
- 30,6 % pro Jahr, Ø größter Einbruch −48 %
- 3M ≥ +20 % in 19 % der Zeiträume, 3M ≤ −20 % in 2,5 %

Zum Vergleich auf denselben Körben:

| Strategie | Rendite p. a. | Ø größter Einbruch |
|---|---|---|
| Dual Momentum | 23,1 % | −58 % |
| Halten | 15,6 % | −48 % |
| Supertrend ohne Hebel | 16,5 % | −27 % |

**Gegenprobe in Teilzeiträumen:** Supertrend 2x schlug Halten in **allen** sechs Teilzeiträumen (Turbo-Korb und Stufe „Auch mal Risiko“ jeweils 2018–2021 und 2021–2026, Offensiv-Mix 2014–2019 und 2019–2026; die Teilzeiträume überlappen um ein Jahr, damit die Trendlinie Vorlauf hat). Ohne jede Überlappung, nur 2022–2026, lag Turbo bei 11,7 % gegenüber 8,1 % beim Halten. Mit Gewinnsicherung 30 % sank der Ø größte Einbruch von −34 % auf −29 % bei gleicher Rendite.

**Gegenprobe ohne Streuung:** Auf einzelnen Aktienindizes war Supertrend schlechter als Halten (S&P 500: 2–4 % statt 6 %). Bitcoin allein mit 2x Hebel hatte −86 % Einbruch. Turbo funktioniert also nur als **gestreuter Korb**.

**Der Autopilot mit Strategiewechsel** schnitt in schwankungsreichen Körben schlecht ab (Turbo-Korb: 3–9 % statt 17 % beim Halten): Das Hin und Her zwischen Strategien kostete dort am meisten. Deshalb nutzt Turbo eine **feste Regel**. Die Stufen „Nur sehr sicher“ bis „Auch mal Risiko“ bleiben beim Autopiloten, weil er dort Einbrüche deutlich verkleinert.

Messwerkzeuge im Ordner `research/` (`turbo.py`, `mc.py` – Monte-Carlo mit Monatsblöcken; Anleitung in `research/README.md`).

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
| Short / Leerverkauf | „Short-Positionen erlauben“; Strategien gehen dann bei Verkaufssignal Short statt in Cash. Im Autopilot: „Auf fallende Kurse setzen“ – dort nur Krypto im Abwärtsjahr (Abschnitt „Neu in Version 1.7“) |
| Hebel | „Hebel (gewünscht)“ z. B. `2` **und** Risiko → „Max. Hebel“ ≥ 2, „Max. Position“ ≥ 2 |
| Daytrading | Handelsstil *Daytrading*, Intervall 1m–15m: keine neuen Positionen X min vor Schluss, Glattstellen Y min vor Schluss |
| Swing | Handelsstil *Swing*: Positionen über Nacht halten |
| Langfristig halten | Handelsstil *Halten*, Strategie *Kaufen und Halten* oder Trend mit Tageskursen (`1d`) |
| Nur manuell | Strategie *Nur manuell (keine Automatik)* |

So rechnet der Simulator:
- **Short:** Der Verkaufserlös wird gutgeschrieben, die Position ist eine Verbindlichkeit. Es fällt täglich eine Leihgebühr an (Standard 3 % p. a., bei Krypto-Shorts im Autopilot 25 % p. a. wie Kraken-Margin). Ein laufender Short wird nie aufgestockt, nur verkleinert.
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
| **Supertrend** | ATR-Nachlaufstopp (10 × 3): investiert im Aufwärtstrend, Cash im Abwärtstrend – Kern der Turbo-Stufe | gestreute Körbe, Krypto |
| Dual Momentum (Antonacci) | monatlich der stärkste Wert der letzten 12 Monate, sonst sicherer Hafen | Rotation zwischen Anlageklassen |
| Accelerating Momentum | wie Dual Momentum mit 1/3/6 Monaten | schnellere Rotation |
| HAA – Hybrid Asset Allocation | Frühwarn-Wert (TIP) entscheidet: 4 stärkste Anlageklassen oder Anleihen/Geldmarkt (siehe „Neu in Version 2.1“) | US-ETFs (z. B. Alpaca); mit Euro-ETFs gemessen schwach |
| Turtle Trading | Ausbruch über 55-Tage-Hoch, Ausstieg unter 20-Tage-Tief, Größe nach ATR | Trendmärkte |
| MACD + Trendfilter | MACD über Signallinie und Kurs über 200-Tage-Linie | Swing |
| Connors RSI(2) | Rücksetzer im Aufwärtstrend kaufen, beim Rücklauf verkaufen | kurzfristig (gemessen schwach) |
| Time-Series Momentum | Richtung der 12-Monats-Rendite (optional 1/3/6/12 Monate), Größe nach Ziel-Schwankung | ruhige Trendfolge |
| Gehebelter Trend | Hebel nur über der 200-Tage-Linie, sonst Cash | mit Hebel-Häkchen |
| KI – Gradient Boosting | Wahrscheinlichkeit „in einem Monat höher“, monatlich neu trainiert | Experimente (gemessen schwach) |
| ML – logistische Regression | Wahrscheinlichkeit eines steigenden Folgebalkens, rollierendes Training ohne Zukunftsdaten | Experimente |
| Kaufen und Halten / Bargeld | Vergleichsmaßstäbe | Benchmark |
| Nur manuell | handelt nicht selbst | Handtrading |

Unter **Strategien & Backtest** rechnest du jede Strategie gegen *Kaufen & Halten* und *Bargeld*, mit denselben Daten und Kosten. „Als Live-Strategie übernehmen“ speichert die getesteten Parameter für den nächsten Lauf. Signale entstehen nach Balkenschluss; ausgeführt wird frühestens zum nächsten Kurs.

## 6. Risikogrenzen und Not-Aus

Vor **jeder** Order prüft TRAID: Hebel, Positionsgröße, Orderwert, Cash inkl. Gebühren und Reserven offener Orders, Short-Erlaubnis, Börsenzeiten, Kursalter, Orders pro Tag und optional die US-PDT-Regel. Risikoreduzierende Orders (schließen, verkleinern) sind immer erlaubt.

- **Tagesverlust-Stopp** (Standard 5 %): keine neuen Positionen bis zum nächsten Handelstag.
- **Drawdown-Stopp** (Standard 25 %): Sperre, bis du sie unter *Risiko* manuell aufhebst. Im **Testbetrieb mit Autopilot** passt sich die Grenze der Risikostufe an (25 % sicher/ausgewogen bis 60 % Turbo), damit normale Schwankungen den Autopiloten nicht stilllegen. Bei echtem Geld gilt deine eigene Grenze.
- **Stop-Loss / Take-Profit** je Position (optional).
- **Pause:** keine neuen Orders, offene Orders werden storniert.
- **Stopp / Autopilot anhalten:** Bei Konten hört TRAID auf zu handeln, dein Bestand bleibt und die Kurse werden weiter verfolgt (wie bei einem echten Depot). **Alles schließen:** schließt alle Positionen und stoppt.
- **NOT-AUS:** storniert alles, schließt alle Positionen und sperrt den Lauf. Funktioniert auch ohne Oberfläche: Datei `STOP` im Ordner des Kontos anlegen (`%LOCALAPPDATA%\TRAID\konten\konto-1\STOP`) – oder `%LOCALAPPDATA%\TRAID\STOP` für **alle** Konten zugleich.
- Nach einem Absturz oder dem Schließen von TRAID wird der Testlauf fortgesetzt. Kassenbuch und Positionen werden aus der Datenbank geprüft. Wiederhergestellt werden auch die Strategie-Wahl des Autopiloten, Höchststände (Drawdown, Gewinnsicherung) und eine aktive Risikosperre – ein Neustart verändert das Ergebnis nicht (geprüft mit der Live-Simulation `research/replay.py`).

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

Hinweis: Der IBKR-Adapter folgt der dokumentierten `ib_async`-API. Er konnte ohne IBKR-Zugang nur mit Testattrappen geprüft werden. **Unbedingt zuerst mit dem Papierkonto testen.** Kurse kommen standardmäßig von Yahoo (~15 Min. verzögert). Ab 1.4 kann TRAID die Kurse direkt von IBKR beziehen (*Kursquelle: Interactive Brokers*, Marktdaten-Abo für Xetra nötig). TRAID übersetzt Symbole automatisch: `EUNL.DE` → `EUNL` an Xetra (`IBIS`, bei ETFs auch `IBIS2`).

### Kraken (Krypto, echtes Geld)
1. Kraken-Konto mit verifizierter Identität und 2-Faktor-Anmeldung. Unter *Einstellungen → API* einen Schlüssel erzeugen: Guthaben abfragen, Aufträge und Trades abfragen, Aufträge erstellen/ändern, Aufträge stornieren, optional Ledger-Einträge abfragen (echte Short-Leihgebühren). **Kein** Auszahlungsrecht. Mehr Schutz: eine IP-Sperre (nur deine Adresse, ideal mit Server, `docs/SERVER.md`) und ein Ablaufdatum für den Schlüssel.
2. In TRAID *Echtes Geld / Broker verbinden → Kraken*, Schlüssel eintragen, Budget-Deckel und max. Orderwert setzen, „Verbindung testen“ (liest nur Guthaben und warnt, falls der Schlüssel auszahlen darf), dann „Testauftrag prüfen“ und als ersten echten Test „Probehandel“ (ca. 4 € kaufen und sofort verkaufen).
3. Kraken hat kein Demokonto: vorher im Testbetrieb mit Krypto-Häkchen üben. TRAID handelt dort nur Krypto in Euro (BTC-EUR, ETH-EUR …), ohne Hebel, rund um die Uhr; mit „Auf fallende Kurse setzen“ auch Short über Kraken-Margin (Konto muss dafür freigeschaltet sein, s. „Neu in Version 1.7“). Mindestmengen von Kraken (z. B. 0,00005 BTC) werden vor dem Senden geprüft.
4. Hinweis: Die Kraken-Anbindung folgt der offiziellen REST-Dokumentation (Signatur gegen das Beispiel der Doku geprüft). Ohne Kraken-Konto konnte sie nur mit nachgebildeten Antworten getestet werden – **erst mit einem kleinen Budget-Deckel beginnen.**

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

Das Ergebnis liegt als Artefakt **TRAID-Windows** am jeweiligen Lauf. Ist die Versionsnummer in `traid/__init__.py` neu, veröffentlicht der Lauf außerdem automatisch das GitHub-Release `vX.Y.Z` (Text aus `CHANGELOG.md`). Ein von Hand veröffentlichtes Release bekommt die Dateien ebenfalls angehängt.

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
  brokers/                 simulator.py, alpaca.py, ibkr.py, kraken.py, symbols.py (Symbol-Übersetzung)
  data/                    yahoo.py, ibkr_data.py, kraken_data.py, alpaca_data.py, csv_provider.py, synthetic.py,
                           search.py (Wertsuche), shared.py (geteilte Kurse für Vergleichsdepots)
  strategies/              rules.py (Trend, Mean Reversion, Ausbruch, RSI, …), ml.py, gbm.py (KI-Kandidat)
  strategies/auto.py       Autopilot (Schatten-Depots, walk-forward-Auswahl)
  strategies/robust.py     Trendfilter mit Risikosteuerung, Momentum-Rotation
  report.py                Tagesberichte, Auffälligkeiten mit Tipps, Lernjournal
  report_period.py         Wochen-/Monatsberichte (HTML mit Grafik und Monatsrenditen)
  tax.py                   Steuer-Schätzung (Abgeltungsteuer, FIFO, Verlusttöpfe, Teilfreistellung)
  notify.py                Handy-Benachrichtigung (ntfy, Telegram)
  pin.py, updates.py       PIN-Schutz, Update-Prüfung
  diagnostics.py           Diagnosepaket (ZIP ohne Schlüssel)
  ui/                      Tkinter-Oberfläche: Übersicht, Charts, Vergleich, Berichte, Assistent, Broker verbinden,
                           Wertsuche, PIN, Symbol im Infobereich, Expertenansichten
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
