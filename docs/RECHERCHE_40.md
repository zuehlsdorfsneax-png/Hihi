# Recherche zu Version 4.0: Was ein Trading-Programm können muss, was TRAID fehlte, welche Oberflächen-Technik

Stand: 05.12.2026. Die Quellen stehen bei den Aussagen und gesammelt am Ende.

Vorgehen:
1. Funktionen bekannter Programme gesammelt: Freqtrade, Hummingbot, 3Commas, Cryptohopper, Pionex.
2. Regeln und Empfehlungen für automatischen Handel gelesen: ESMA RTS 6, FIA.
3. Übliche Kennzahlen (QuantStats) und Regeln für gute Bedienung (Nielsen Norman Group) geprüft.
4. Alles mit TRAID abgeglichen.
5. Die Oberflächen-Techniken für Python-Programme verglichen.

## 1. Was ein Trading-Programm können muss

| Bereich | Was gute Programme bieten | Beleg |
|---|---|---|
| Erst üben, dann echtes Geld | Simulation mit echten Kursen ohne echte Aufträge („Dry-Run“, „Paper Trading“), getrennt vom echten Konto | Freqtrade ([PyPI](https://pypi.org/project/freqtrade)), Hummingbot ([Paper Trade](https://hummingbot.org/client/global-configs/paper-trade/)) |
| Prüfen mit Vergangenheit | Backtest, Parameter-Suche, Ergebnisse vergleichbar | Freqtrade (Backtesting, Hyperopt) |
| Fernsteuerung, Meldungen | Start/Stopp und Meldungen übers Handy (Telegram), eigene Bedienoberfläche | Freqtrade (Telegram, FreqUI), Hummingbot (Telegram, Dashboard) |
| Schutz vor dem Auftrag | Höchstwert je Auftrag („fat finger“), Preisband („price collar“), Höchstzahl an Nachrichten, Drossel gegen wiederholte Ausführungen | [ESMA-Fragen und Antworten zu RTS 6](https://www.esma.europa.eu/sites/default/files/library/sma70-872942901-38_qas_markets_structures_issues.pdf), [Zusammenfassung CMS 2026](https://cms.law/en/deu/legal-updates/esma-supervisory-briefing-on-algorithmic-trading-in-the-eu-key-points-and-practical-implications), [FIA 2024](https://fia.org/sites/default/files/2024-07/FIA_WP_AUTOMATED%20TRADING%20RISK%20CONTROLS_FINAL_0.pdf) |
| Not-Aus | ein Knopf, der alle offenen Aufträge sofort zurückzieht und den Handel stoppt | RTS 6 Art. 12 ([FCA-Text](https://handbook.fca.org.uk/technical-standards/s119c1039/s119c1039s371)), [FIA-Leitfaden](https://www.fia.org/sites/default/files/2019-09/FIA-Guide-to-the-Development-and-Operation-of-Automated-Trading-Systems.pdf) |
| Ausstiege | Stop-Loss, nachgezogener Stopp, Gewinnmitnahme | [3Commas/Cryptohopper/Pionex im Vergleich](https://medium.com/coinmonks/3commas-vs-pionex-vs-cryptohopper-best-crypto-bot-6a98d2baa203) |
| Kennzahlen | Rendite pro Jahr, größter Rückgang, Sharpe, Sortino, Calmar, Profit-Faktor, Erholung | [QuantStats](https://pypi.org/project/quantstats) |
| Alarme | Meldung, wenn Kurs oder Depot eine Grenze erreicht | Broker-Apps und Bots, z. B. Hummingbot (Telegram-Meldungen) |
| Bedienung | Bestätigung je nach Tragweite, Rückgängig wo möglich, gefährliche Knöpfe räumlich getrennt | [NN/g: Bestätigungsdialoge](https://www.nngroup.com/articles/confirmation-dialog/), [NN/g: folgenreiche Optionen](https://www.nngroup.com/articles/proximity-consequential-options/), [Smashing: gefährliche Aktionen](https://www.smashingmagazine.com/2024/09/how-manage-dangerous-actions-user-interfaces) |
| Ehrlichkeit | keine Renditeversprechen. Betrügerische „KI-Trading-Bots“ locken genau damit. | [Verbraucherzentrale](https://www.verbraucherzentrale.de/wissen/geld-versicherungen/sparen-und-anlegen/vorsicht-betruegerisches-onlinetrading-54699), [BaFin](https://www.bafin.de/SharedDocs/Veroeffentlichungen/EN/Verbrauchermitteilung/unerlaubte/2024/meldung_2024_12_17_ki_trading_bots_en.html) |

## 2. Abgleich mit TRAID

| Bereich | TRAID bis 3.6 | Neu in 4.0 |
|---|---|---|
| Üben | Simulation, Broker-Demokonto, Zeitreise, Live-Simulation | Zeitreise: Ergebnis sofort, ganze Kurve, richtige Kennzahlen |
| Backtest | Backtest, Prüfstand, Messwerkzeuge | – |
| Fernsteuerung | Handy-Seite, ntfy-Befehle, Telegram/E-Mail-Meldungen | – |
| Schutz vor dem Auftrag | Höchstwert je Auftrag, Budget-Deckel, Hebelgrenze, Orders pro Tag, Kursalter, Kursprüfung (Datenfehler) | **Preisband** (Limit über 15 % neben dem Kurs = Tippfehler) und **Wiederholungsbremse** (mehr als 8 Aufträge für denselben Wert in einer Stunde) |
| Not-Aus | NOT-AUS-Knopf, Not-Aus-Datei, Handy | Not-Aus jederzeit oben in der neuen Oberfläche, mit Rückfrage |
| Ausstiege | Supertrend-Stopp, Stop-Loss, Tagesverlust-Stopp, Rückgang-Stopp; Gewinnmitnahme gemessen und verworfen (Version 2.5) | – |
| Kennzahlen | Rendite, Rückgang, Sharpe, Trefferquote, Profit-Faktor | **Sortino, Calmar, längste Durststrecke, Ø Ergebnis je Verkauf, bester/schlechtester Verkauf, Monatsrenditen, Rückgangs-Kurve** |
| Alarme | – | **Alarme** für Depotwert unter/über, Tagesverlust, Kurs unter/über. Meldung im Fenster, als Windows-Hinweis und aufs Handy. |
| Bedienung | klassische Oberfläche (Tkinter) | **neue Oberfläche** im eigenen Fenster (siehe 3); Not-Aus abgesetzt und mit Rückfrage; Echtgeld-Start weiter mit Wort, Häkchen und PIN |
| Ehrlichkeit | Hinweise „keine Garantie“, gemessene statt versprochene Zahlen | in allen Ergebnis-Karten wiederholt |

**Bewusst nicht übernommen:**
- **Parameter-Suche per Maschinenlernen** (Hyperopt): Sie führt leicht zu Kurven, die nur in der Vergangenheit passen. TRAID misst stattdessen auf unbekannten Zeiträumen (Prüfstand).
- **Signal-Marktplätze und Fremd-Strategien:** Sie bringen nicht prüfbare Versprechen ins Programm.
- **Grid-Bots:** gemessen in Version 2.1, verworfen.

## 3. Oberflächen-Technik

TRAID ist in Python geschrieben. Die klassische Oberfläche nutzt Tkinter mit eigenem Design. Dort enden die
Möglichkeiten:
- kein echtes Kerzen-Diagramm mit Zoom und Fadenkreuz
- grobe Schrift-Darstellung
- Bilder bei jeder Aktualisierung neu gezeichnet

Verglichen:

| Technik | Stärken | Schwächen für TRAID | Quelle |
|---|---|---|---|
| Tkinter / CustomTkinter | in Python enthalten, klein | begrenzte Darstellung, Diagramme nur als Bild (matplotlib) | [Python Wiki](https://wiki.python.org/moin/GuiProgramming), [pythonguis.com](https://www.pythonguis.com/faq/which-python-gui-library/) |
| PySide6 (Qt) | professionell, schnell | komplette Neuschreibung aller Seiten, groß, LGPL-Pflichten | [pythonguis.com](https://www.pythonguis.com/faq/which-python-gui-library/) |
| Flet (Flutter) | modernes Aussehen | eigene Laufzeit, weniger Zugriff auf Windows | ebd. |
| NiceGUI | Python-only, Browser | eher für Dashboards im Browser, viele Abhängigkeiten | ebd. |
| **HTML/CSS/JS im eigenen Fenster (pywebview + Edge WebView2)** | beste Darstellung; dieselbe Engine wie Microsoft Edge; Python-Rechenkern bleibt unverändert; Diagramme mit TradingView Lightweight Charts | braucht die WebView2-Laufzeit (bei Windows 11 dabei, bei Windows 10 fast immer nachgeliefert) | [pywebview](https://sources.debian.org/src/python-pywebview/6.0%2Bdfsg-1/docs/guide/api.md), [Microsoft: WebView2-Verteilung](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution) |

**Entscheidung: HTML/CSS/JavaScript im eigenen Programmfenster.**
- **Fenster:** Es öffnet über Microsoft Edge WebView2 (pywebview).
- **Rückfälle:** Fehlt WebView2, nimmt TRAID ein Edge-App-Fenster. Geht auch das nicht, startet die klassische Ansicht.
- **Rechenkern:** Er bleibt unverändert. Die Seiten sprechen über einen kleinen Webserver, der nur auf diesem PC erreichbar ist (127.0.0.1, Zugangscode je Start), mit demselben Programm wie die klassische Ansicht.
- **Diagramme:** [TradingView Lightweight Charts](https://www.npmjs.com/package/lightweight-charts) 4.2.3, Apache-Lizenz 2.0. Der Hinweis auf TradingView steht in der Oberfläche, wie es die [Lizenz verlangt](https://github.com/TradingView-Host/lightweight-charts).

**Risiken und wie TRAID damit umgeht:**
- **WebView2 fehlt** (wenige Windows-10-PCs): Edge-App-Fenster, sonst klassische Ansicht. Microsoft empfiehlt, die Laufzeit mitzuliefern ([Verteilung](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution)). TRAID setzt bewusst auf die vorhandene Laufzeit und fällt sonst zurück.
- **Fremde Webseiten im selben Browser:** Sie kennen den Zugangscode nicht. Er steht nur hinter „#“ in der Adresse des eigenen Fensters. Befehle brauchen eine Kopfzeile, die fremde Seiten nicht setzen dürfen. Der Host-Name wird geprüft (Schutz vor DNS-Rebinding).
- **Fremde Texte** (Namen aus Kursquellen): werden nur als Text gesetzt, nie als HTML.

## 4. Zeitreise: Ergebnis erschien erst nach einem Fensterwechsel

- **Ursache:** Bei Tempo „Maximum“ rechnete die Zeitreise in einem Python-Thread ohne Pause. Jeder Aufruf der Oberfläche wartete auf das globale Python-Lock (GIL), bis zu 5 ms. Eine Aktualisierung dauerte so 1–1,6 s statt 0,15 s. Unter Windows wurde das Fenster dadurch nicht mehr neu gezeichnet, bis man es durch einen Fensterwechsel anstieß.
- **Lösung:**
  - Die Zeitreise pausiert kurz, solange die Anzeige zeichnet, und macht bei „Maximum“ alle 40 ms eine Atempause.
  - Kurve und Tabellen werden höchstens einmal pro Sekunde neu gezeichnet.
  - Am Ende wird das Fenster sofort gezeichnet, es erscheint eine Ergebnis-Zeile, und es kommt ein Hinweis.
- **Dabei gefunden und behoben:**
  - Die Anzeige zeigte nur die letzten 5000 Depotwerte. Eine Reise ab 2019 begann im Bild erst 2023.
  - „Größter Rückgang“ und „Käufe und Verkäufe“ wurden aus diesen gekürzten Daten berechnet und waren deshalb zu klein.

## Quellen

- Freqtrade: [PyPI](https://pypi.org/project/freqtrade), [GitHub-Spiegel](https://github.com/gcarq/freqtrade)
- Hummingbot: [Paper Trade](https://hummingbot.org/client/global-configs/paper-trade/), [Dokumentation](https://hummingbot.org/docs)
- 3Commas, Cryptohopper, Pionex: [Coinmonks-Vergleich](https://medium.com/coinmonks/3commas-vs-pionex-vs-cryptohopper-best-crypto-bot-6a98d2baa203), [SourceForge-Vergleich](https://sourceforge.net/software/compare/3Commas-vs-Pionex/)
- ESMA RTS 6: [ESMA Q&A](https://www.esma.europa.eu/sites/default/files/library/sma70-872942901-38_qas_markets_structures_issues.pdf), [CMS zur ESMA-Aufsichtsmitteilung 2026](https://cms.law/en/deu/legal-updates/esma-supervisory-briefing-on-algorithmic-trading-in-the-eu-key-points-and-practical-implications), [FCA-Text Art. 12](https://handbook.fca.org.uk/technical-standards/s119c1039/s119c1039s371)
- FIA: [Best Practices 2024](https://fia.org/sites/default/files/2024-07/FIA_WP_AUTOMATED%20TRADING%20RISK%20CONTROLS_FINAL_0.pdf), [Leitfaden](https://www.fia.org/sites/default/files/2019-09/FIA-Guide-to-the-Development-and-Operation-of-Automated-Trading-Systems.pdf)
- Kennzahlen: [QuantStats](https://pypi.org/project/quantstats)
- Bedienung: [NN/g Bestätigungsdialoge](https://www.nngroup.com/articles/confirmation-dialog/), [NN/g folgenreiche Optionen](https://www.nngroup.com/articles/proximity-consequential-options/), [Smashing Magazine](https://www.smashingmagazine.com/2024/09/how-manage-dangerous-actions-user-interfaces)
- Betrugswarnungen: [Verbraucherzentrale](https://www.verbraucherzentrale.de/wissen/geld-versicherungen/sparen-und-anlegen/vorsicht-betruegerisches-onlinetrading-54699), [BaFin](https://www.bafin.de/SharedDocs/Veroeffentlichungen/EN/Verbrauchermitteilung/unerlaubte/2024/meldung_2024_12_17_ki_trading_bots_en.html)
- Oberflächen: [pythonguis.com](https://www.pythonguis.com/faq/which-python-gui-library/), [Python Wiki](https://wiki.python.org/moin/GuiProgramming), [pywebview-API](https://sources.debian.org/src/python-pywebview/6.0%2Bdfsg-1/docs/guide/api.md), [pywebview: Einfrieren mit PyInstaller](https://sources.debian.org/src/python-pywebview/6.1%2Bdfsg-1/docs/guide/freezing.md), [Microsoft WebView2-Verteilung](https://learn.microsoft.com/microsoft-edge/webview2/concepts/distribution), [Lightweight Charts](https://www.npmjs.com/package/lightweight-charts)
