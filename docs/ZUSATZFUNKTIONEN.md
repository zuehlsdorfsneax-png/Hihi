# TRAID – mögliche Zusatzfunktionen zum Aussuchen

Kreuze an, was du haben möchtest: `[ ]` → `[x]`. Auf GitHub geht das über „Edit“; alternativ einfach die Nummern nennen.

**Stand 1.4.0:** Die angekreuzten Punkte (`[x]`) sind umgesetzt – Details in der README unter „Neu in Version 1.4“. Hinweise: A6 ist eingebaut, aber nicht voreingestellt (im 12-Märkte-Test schwächer als Halten). D1 braucht einen Klick von dir auf GitHub (Release veröffentlichen, Anleitung in der README).
Aufwand: ● klein · ●● mittel · ●●● groß. Alles wird – wie bisher – mit Tests und, wo es um Rendite geht, an echten Kursen gemessen.

## A · Gewinn und Algorithmus

- [x] **A1 Steuer-Rechner** ●● – Ergebnis nach deutscher Abgeltungsteuer (25 % + Soli, optional Kirchensteuer), Sparerpauschbetrag 1.000 €, getrennte Verlusttöpfe für Aktien und Sonstiges. In Übersicht und Tagesbericht „Gewinn nach Steuern“.
- [x] **A2 Sparplan** ● – automatisch jeden Monat einen Betrag nachlegen (virtuell oder echt), den der Autopilot verteilt. Zeigt den Durchschnittskosten-Effekt.
- [x] **A3 Mehr Anlageklassen zum Ankreuzen** ● – z. B. Nasdaq/Tech, Dividenden-ETF, Nachhaltig (ESG), Rohstoffe, Immobilien (REITs), Schwellenländer einzeln.
- [x] **A4 Eigene Aktien per Suche** ●● – Namen eintippen (z. B. „Apple“), TRAID findet das Symbol und den Handelsplatz und nimmt den Wert in die Auswahl auf.
- [ ] **A5 Marktphasen-Anzeige** ● – erkennt Aufwärts-, Abwärts- und Seitwärtsphasen je Wert und erklärt, was der Autopilot daraus macht.
- [x] **A6 Weiterer KI-Kandidat** ●●● – lernendes Modell (z. B. Gradient Boosting) als zusätzlicher Autopilot-Kandidat. Kommt nur in den Autopiloten, wenn es den 12-Märkte-Test besteht.
- [ ] **A7 Umschicht-Kalender** ● – nur monatlich oder quartalsweise handeln (noch weniger Gebühren, ruhigeres Depot).
- [ ] **A8 Parameter-Feinabstimmung mit Überanpassungs-Schutz** ●●● – rollierende Optimierung, die nur Einstellungen übernimmt, die auch auf ungesehenen Zeiträumen funktionieren.

## B · Benachrichtigungen und Bedienung

- [x] **B1 Handy-Benachrichtigung** ● – über Telegram-Bot oder ntfy.sh: Käufe, Verkäufe, Probleme und Tagesbericht aufs Handy.
- [ ] **B2 E-Mail-Tagesbericht** ● – der Tagesbericht jeden Morgen per E-Mail.
- [x] **B3 Symbol im Infobereich (Tray)** ●● – TRAID läuft minimiert neben der Uhr weiter, mit Status und Schnellmenü (Pause, Not-Aus).
- [x] **B4 Wochen- und Monatsbericht mit Grafiken** ●● – als HTML/PDF zum Ansehen und Teilen, inklusive Monats-Renditetabelle.
- [x] **B5 Mehrere Testdepots parallel** ●● – z. B. „sicher“ und „riskant“ gleichzeitig mit echten Kursen laufen lassen und vergleichen.
- [ ] **B6 Handy-/Browser-Ansicht im WLAN** ●● – Depot und Berichte auf dem Handy ansehen, nur im eigenen Netz und nur lesend.
- [ ] **B7 Interaktive Charts** ●● – Zoom, Zeitraum wählen, Kerzenchart, Kauf/Verkauf anklicken für Details.
- [ ] **B8 Englische Oberfläche** ●● – Sprache umschaltbar.

## C · Daten und Broker

- [x] **C1 Xetra-Echtzeitkurse über IBKR** ●● – statt 15 Minuten verzögerter Yahoo-Kurse (IBKR-Konto und Marktdaten-Abo nötig).
- [x] **C2 Krypto mit echtem Geld (Kraken)** ●●● – offizielle API, rund um die Uhr. Trade Republic und Scalable haben keine offizielle Handels-API, deshalb ist bei ihnen keine Anbindung möglich.
- [ ] **C3 Kursdaten zwischenspeichern** ● – schnellerer Start, Backtests auch offline, schont die Kursquelle.
- [ ] **C4 Kennzahlen-Filter für Einzelaktien** ●● – z. B. KGV und Dividendenrendite als zusätzliche Auswahlregel.

## D · Sicherheit und Verteilung

- [x] **D1 Dauerhafter Download-Link (GitHub-Release)** ● – Version `v1.3.1` als Release mit Setup und Prüfsummen, ohne Ablaufdatum.
- [x] **D2 Automatische Update-Prüfung** ●● – TRAID meldet, wenn eine neue Version bereitsteht. Datenbank und Einstellungen bleiben erhalten.
- [x] **D3 PIN-Schutz für echtes Geld** ● – Echtgeld-Start, Broker-Einstellungen und Not-Aus-Aufhebung nur mit PIN.
- [ ] **D4 Code-Signatur der EXE** ● (Technik) – weniger Windows-Warnungen. Braucht ein kostenpflichtiges Zertifikat (ca. 100–400 €/Jahr) auf deinen Namen.
- [ ] **D5 Backup in einen Cloud-Ordner** ● – Datenbank, Berichte und Protokolle automatisch z. B. in OneDrive sichern.

---

**Wichtig bei allen Punkten:** Keine Funktion kann Gewinn garantieren. Zusatzfunktionen für Rendite (A1–A8) werden – wie bisher – an echten Kursen über viele Märkte gemessen und nur übernommen, wenn sie dort tatsächlich helfen. Verworfene Ideen stehen mit Zahlen in der README.
