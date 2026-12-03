# Plan: Konten, einfache Übersicht, klares Echtgeld, Berichte, Handy

Stand 03.12.2026 – aus deinen Wünschen nach Version 2.2. Jeder Wunsch hat eine Nummer (W1 …) und steht bei
genau einem Bauabschnitt. Abgehakt wird erst, wenn es gebaut, getestet und veröffentlicht ist.

Grundregeln bleiben:
- Strategien kommen nur ins Programm, wenn sie über mehrere Körbe **und** ab 2022 messbar besser sind.
- Echtes Geld nur nach Tippen von „ECHTGELD“, mit Budget-Deckel und Höchstbetrag je Auftrag. Schlüssel nie in Dateien.
- Gewinn ist nie garantiert.

---

## Deine Wünsche

| Nr. | Wunsch (kurz) | Abschnitt |
|---|---|---|
| W1 | Beim Öffnen zuerst ein Anmelde-Fenster mit **deinen Konten** | A2 |
| W2 | Konto = Startkapital, Startdatum, **Simulation oder Echtgeld** | A1, A2 |
| W3 | Käufe bleiben im Konto, auch nach Schließen – wie im echten Leben. Kurse laufen weiter, nur der Handel ruht | A3 |
| W4 | **Mehrere Konten gleichzeitig** in eigenen Fenstern (verschiedene Einstellungen ausprobieren) | A4 |
| W5 | Genaue Übersicht **plus Knopf für eine viel einfachere Übersicht**: Das hast du, dafür gekauft, so viel ist es jetzt wert, plus/minus | B1 |
| W6 | „+1,3 % seit Start“ ist unklar (seit heute? seit Kontoeröffnung?). Beschriftungen wie investiert, Cash, Kosten, Steuern, „Kredit 36 Cent“ erklären | B2 |
| W7 | Sehen, **an welcher Börse** gehandelt wird (deutsche Börse, US-Börse …) und womit | B3 |
| W8 | Fenster passt nicht: unten abgeschnitten. **Scrollen**, besser an Windows anpassen | B4 |
| W9 | Status „Gehalten, ohne Hebel“ bei Risiko – verstehen, warum | B2 |
| W10 | Einstellungen sind unübersichtlich: **Simulation und Echtgeld klar trennen**, einfache Einstellungen | C1 |
| W11 | Echtgeld klarer: was geht, mit wem, was es kostet – „dass es wirklich echt ist“ | C2 |
| W12 | **Testberichte** aus der Simulation, die du mir geben kannst: was passiert ist, was es gebracht hat | D1 |
| W13 | Zeitreise: **Dokument zum Weitergeben**, damit ich den Algorithmus daraus verbessern kann | D2 |
| W14 | Risiko-Seite: Was kann ich da einstellen? | E1 |
| W15 | Vergleich funktioniert nicht / unklar | E2 |
| W16 | Nachrichten: Werden sie fürs Handeln benutzt? | E3 |
| W17 | Dashboard und Charts verständlicher | E4 |
| W18 | Seite „Handel“ sinnvoller | E5 |
| W19 | Auf allen Börsen handeln (Deutschland, USA, Asien) – **zuerst nur, was aus Deutschland mit Echtgeld legal geht** | F1 |
| W20 | Breiter streuen: Fonds/ETFs, Aktien, Krypto … | F2 |
| W21 | Daytrading-Idee: bei z. B. +20 % verkaufen, später wieder kaufen | G1 |
| W22 | „Maximum“ besser einstellen | G2 |
| W23 | Handy: kleine Webseite mit Mini-Übersicht und einfachen Einstellungen, Benachrichtigungen an/aus, **die wirklich ankommen** | H1, H2 |
| W24 | E-Mail wäre ok, SMS besser, App fürs iPhone? | H2, H3 |

---

## Stand

| Abschnitt | Stand |
|---|---|
| A1–A4 Konten, Anmeldung, dauerhaftes Depot, mehrere Fenster | ✅ Version 2.3.0 |
| B1–B4 Einfache Übersicht, klare Wörter, Börse je Wert, Fenster passt sich an | ✅ Version 2.3.0 |
| C1–C2 Einstellungen mit Reitern, Echtgeld-Reiter | ✅ Version 2.4.0 |
| D1–D2 Testbericht und Zeitreise-Bericht zum Weitergeben | ✅ Version 2.4.0 |
| E1–E5 Risiko, Konten vergleichen, Nachrichten, Dashboard/Charts, Handel | ✅ Version 2.4.0 |
| F1–F2 Anlageklassen USA/Europa/Asien (legal aus DE), Streuung gemessen | ✅ Version 2.5.0 (Klassen zum Ankreuzen, Stufen unverändert – nicht in beiden Zeiträumen besser) |
| G1–G2 Gewinnmitnahme und Maximal nachgemessen | ✅ Version 2.5.0 (gemessen, nicht übernommen – deutlich schlechter) |
| H1–H3 Handy-Webseite, E-Mail, Stummschalten, Test-Knopf | ✅ Version 2.5.0 |

---

## A – Konten (Grundlage für fast alles)

- **A1 Konto-Ordner.** Jedes Konto bekommt einen eigenen Ordner mit eigenen Einstellungen, eigenem Kassenbuch,
  eigenen Berichten und eigener PIN. Gemeinsam bleibt nur der Kurs-Zwischenspeicher. Dein bisheriges Depot wird beim
  ersten Start automatisch zum Konto „Mein Depot“ (nichts geht verloren). API-Schlüssel gelten je Konto.
- **A2 Anmelde-Fenster.** Beim Start erscheint die Kontenauswahl:
  - Karten mit Name, Art („Simulation“ grau, „Echtgeld“ rot), Startkapital, eröffnet am, letzter Wert und plus/minus.
  - Knöpfe: Öffnen, Neues Konto (Name, Art, Startkapital, Risikostufe), Umbenennen, Zurücksetzen, Löschen.
  - Optional eine PIN je Konto; Echtgeld-Konten verlangen sie.
- **A3 Dauerhaftes Depot.** Ein Konto merkt sich alles, wie ein echtes Depot:
  - Stoppen, Schließen oder Ändern der Einstellungen setzt nichts mehr zurück. Zurücksetzen geht nur ausdrücklich.
  - Beim Öffnen siehst du sofort Bestand und aktuelle Kurse, auch wenn der Autopilot aus ist („Beobachten“).
  - Nur das automatische Kaufen und Verkaufen ruht.
  - Neu: „Seit deinem letzten Besuch: +12 €“.
- **A4 Mehrere Fenster.** „Weiteres Konto öffnen“ startet ein zweites Fenster (eigener Programmlauf). Ein Konto kann
  nicht doppelt geöffnet werden. So laufen z. B. „Sicher“ und „Maximal“ gleichzeitig nebeneinander.

## B – Übersicht, die man versteht

- **B1 Einfache Übersicht.** Umschalter **Einfach | Genau**. „Genau“ ist die heutige Übersicht. „Einfach“ zeigt:
  - eine große Zahl („Dein Geld: 10.130 €“) und einen Satz („Du hast 10.000 € eingezahlt, jetzt sind es 10.130 €: +130 €“)
  - je Wert eine Zeile: gekauft für – jetzt wert – plus/minus
  - „Was zuletzt passiert ist“ in ganzen Sätzen
  - nur ein Knopf: Autopilot an/aus
- **B2 Klare Wörter.**
  - „seit Kontoeröffnung am 03.12.2026“ statt „seit Start“, „heute“ und „seit deinem letzten Besuch“ getrennt
  - „Bargeld“, „in Wertpapieren“, „geliehen (Hebel)“ mit kurzer Erklärung beim Darüberfahren
  - Kosten aufgeteilt in Gebühren und Zinsen; Steuer mit Freibetrag erklärt
  - Status je Wert mit Grund, z. B. „Gehalten · Hebel aus, weil die Internet-Stimmung keine Gier zeigt“
- **B3 Börse je Wert.**
  - In der Liste steht der Handelsplatz: Xetra (Deutschland), Tradegate, Nasdaq (USA) oder Kraken (Krypto, rund um die Uhr).
  - Oben steht, welche Börsen gerade offen sind und wann sie schließen bzw. öffnen.
- **B4 Fenster passt sich an.**
  - Kleinere Mindestgröße, damit das Fenster auch auf Laptops mit 125–150 % Windows-Skalierung passt.
  - Jede Seite rollt; die Seitenleiste wird bei schmalem Fenster zu Symbolen.
  - Die Startgröße richtet sich nach dem Bildschirm.

## C – Einstellungen und Echtgeld

- **C1 Einstellungen neu sortiert.** Die Art (Simulation/Echtgeld) gehört jetzt zum Konto. Reiter:
  - **Konto:** Name, Startkapital, PIN
  - **Autopilot & Risiko:** Stufen als Karten, Anlageklassen zum Ankreuzen
  - **Benachrichtigungen:** mit Test-Knopf
  - **Echtgeld:** nur bei Echtgeld-Konten
  - **Experte:** Strategie-Parameter, Datenquelle
  - In der einfachen Ansicht erscheinen nur die ersten drei Reiter.
- **C2 Echtgeld klar.** Eine eigene Seite mit Ampel:
  - welcher Anbieter verbunden ist, Kontostand beim Broker, Budget-Deckel, Höchstbetrag je Auftrag, PIN
  - was mit welchem Anbieter geht (siehe F1) und was es kostet
  - Checkliste bis zum ersten echten Auftrag
  - Echtgeld-Konten sind überall rot gekennzeichnet.

## D – Berichte zum Lernen (für dich und zum Weitergeben an mich)

- **D1 Testbericht.**
  - Der Knopf „Bericht für die Auswertung erstellen“ erzeugt eine Datei mit:
    - Einstellungen, Zeitraum, Ergebnis gegen „einfach halten“, größtem Rückgang und Kosten
    - Ergebnis je Wert und jedem Kauf/Verkauf mit Grund
    - Auffälligkeiten und Fehlern
  - Das Format ist kompakt, damit du die Datei hier hineinkopieren kannst.
  - Der Bericht entsteht zusätzlich jede Woche automatisch.
- **D2 Zeitreise-Bericht.** Derselbe Bericht für jede Zeitreise – ein Knopf nach dem Ende.

## E – Expertenseiten verständlich

- **E1 Risiko:** jede Grenze mit einem Satz Erklärung und Knopf „Ändern“.
- **E2 Vergleich → Konten vergleichen:**
  - alle deine Konten nebeneinander: Wert, plus/minus, größter Rückgang, Risikostufe
  - Knopf „Vergleichskonto anlegen“
- **E3 Nachrichten:**
  - klar anzeigen, wofür sie genutzt werden (nur Warnung und Kaufsperre bei Alarm, nie Kauf auf eine Schlagzeile)
  - nur noch in der Expertenansicht
- **E4 Dashboard und Charts:** Kennzahlen mit Erklärung, Markierungen im Chart beschriftet.
- **E5 Handel:**
  - Wert suchen, Kurs und Mini-Chart sehen, Betrag in € eingeben
  - Vorschau mit Gebühren und Gesamtbetrag, dann Kaufen/Verkaufen
  - Erklärung in einem Satz, was passiert

## F – Börsen und Streuung

- **F1 Börsen, die aus Deutschland mit Echtgeld legal gehen:**

  | Anbieter (mit Schnittstelle) | Was | Börsen |
  |---|---|---|
  | Interactive Brokers (IBKR Ireland) | Aktien, ETFs | Xetra, Tradegate, US-Börsen (Aktien), Tokio, Hongkong u. a. – je Börse Handelsrecht nötig |
  | Kraken | Krypto | rund um die Uhr |

  - **US-ETFs** (z. B. SPY, QQQ) sind für Privatanleger in der EU nicht erlaubt (PRIIPs-Regel ohne
    Basisinformationsblatt). Stattdessen gibt es gleichwertige europäische ETFs (UCITS) an der Xetra.
  - **Schritt 1:** die ganze Welt über Euro-ETFs an der Xetra (USA, Europa, Japan, China, Indien, Schwellenländer),
    US-Aktien über ihre Euro-Notierung, Krypto über Kraken. Alles in Euro, keine Währungsumrechnung nötig.
  - **Schritt 2 (später):** direkter Handel an US- und Asien-Börsen in Dollar/Yen über IBKR. Dafür braucht der Rechenkern
    Fremdwährungskonten.
- **F2 Mehr Streuung:** neue Anlageklassen zum Ankreuzen (Japan, Asien, Indien, Nebenwerte, Immobilien, Rohstoffe …).
  Gemessen wird, ob sie den Stufen helfen; übernommen wird nur, was besser ist.

## G – Strategie

- **G1 Gewinnmitnahme („bei +X % verkaufen, später wieder einsteigen“)** messen: Schwellen 10/20/30 %, Tageskurse,
  echte Kosten. Nur übernehmen, wenn besser (frühere Messung: reines Daytrading verlor nach Kosten).
- **G2 Stufe „Maximal“ nachmessen** (Hebel-Schwelle, Korb). Zeitreise-Tempo „Maximum“ flüssiger.

## H – Handy

- **H1 Mini-Webseite im Heimnetz:**
  - TRAID zeigt eine Adresse wie `http://192.168.1.20:8765` und einen Zugangscode.
  - Auf dem Handy siehst du Wert, heute, Bestand und letzte Käufe.
  - Du kannst Benachrichtigungen an/aus schalten und den Autopiloten pausieren.
  - Echtes Geld kann darüber nie gestartet werden.
  - Mit „Zum Home-Bildschirm“ wirkt die Seite auf dem iPhone wie eine App.
  - Von unterwegs geht es kostenlos mit Tailscale (Anleitung).
- **H2 Benachrichtigungen, die ankommen:**
  - ntfy (iPhone-App kostenlos) und Telegram (kostenlos) wie bisher, neu **E-Mail**
  - überall ein Knopf „Test senden“ mit klarer Erfolgs-/Fehlermeldung
- **H3 Ehrlich:** SMS kostet pro Nachricht bei einem Anbieter (z. B. Twilio). Eine eigene iPhone-App ist nicht nötig,
  weil ntfy und Telegram kostenlos Push-Nachrichten liefern.

---

## Reihenfolge und Versionen

1. **Version 2.3:** A1–A4 (Konten) und B1–B4 (Übersicht, Fenster)
2. **Version 2.4:** C1–C2 (Einstellungen, Echtgeld), D1–D2 (Berichte), E1–E5 (Expertenseiten)
3. **Version 2.5:** F1–F2 (Börsen, Streuung), G1–G2 (Strategie), H1–H3 (Handy)

Nach jedem Abschnitt: Tests, Bildschirmfotos, Doku, Release.

## Quellen

- PRIIPs/US-ETFs: [IBKR: PRIIPs](https://www.interactivebrokers.com/support/faq/content/priips-overview-1117389637),
  [IBKR: Alternativen für EU-Privatkunden](https://www.interactivebrokers.com/support/faq/content/options-eea-uk-retail-clients-691845113),
  [EU-Parlament, Anfrage 2021](https://www.europarl.europa.eu/doceo/document/E-9-2021-004745_EN.html),
  [justETF](https://www.justetf.com/ch-en/news/etf/us-domiciled-etfs.html)
- Börsen bei IBKR: [Börsenliste](https://www.interactivebrokers.co.uk/de/trading/order-type-exchanges.php?ot=cond),
  [Handelsrechte Deutschland](https://www.interactivebrokers.com/support/faq/content/52481001)
- Anbieter mit Schnittstelle: [BrokerChooser: Algo-Trading in Deutschland](https://brokerchooser.com/best-brokers/best-brokers-for-algo-trading-in-germany),
  [Alpaca: Xetra nur für Partnerfirmen](https://alpaca.markets/blog/alpaca-launches-german-equities-trading-via-deutsche-borse-xetra-for-broker-partners/)
- Push aufs iPhone: [ntfy im App Store (kostenlos)](https://apps.apple.com/de/app/ntfy/id1625396347)
