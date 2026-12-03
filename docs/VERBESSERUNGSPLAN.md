# TRAID – Plan: mehr Gewinn, sicher zu echtem Geld

Ziel: **so viel Gewinn wie möglich bei einem Risiko, das du bewusst wählst** – nicht eine feste Prozentzahl.
Grundregel für jeden Schritt: Eine Änderung kommt nur ins Programm, wenn sie
1. im Backtest über viele Märkte besser ist,
2. auch im Zeitraum **ab 2022** (ohne Boom-Jahre) besser ist und
3. in der Live-Simulation (`research/replay.py`) über den echten Programmablauf genauso funktioniert.

Kein Schritt kann Gewinn garantieren. Vergangene Ergebnisse sind keine Vorhersage.

---

## Phase 0 – Jetzt (2–4 Wochen): Testbetrieb auf deinem PC

- [x] **Download:** [TRAID-Setup.exe](https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe) – jede neue Version wird automatisch als Release veröffentlicht.
- [ ] **TRAID im Testbetrieb laufen lassen** mit der Stufe deiner Wahl. Dazu unter *Einstellungen → Extras* Vergleichsdepots „Ausgewogen“, „Auch mal Risiko“ und „Turbo“ ankreuzen. So siehst du alle Stufen nebeneinander mit echten Kursen.
- [ ] PC: Energiesparmodus aus, „Symbol neben der Uhr“ an, Handy-Benachrichtigung (ntfy) einrichten.
- [ ] Wöchentlich den Wochenbericht ansehen (*Berichte → Wochenbericht*). Auffälligkeiten mit dem Diagnosepaket melden.

**Ergebnis:** Gewissheit, dass Programm, PC und Internet stabil laufen, plus erste echte Vergleichswerte.

## Phase 1 – Echtgeld-Technik prüfen (4–8 Wochen, parallel)

- [ ] **IBKR-Papierkonto** verbinden (*Echtes Geld / Broker verbinden → Demokonto*), mindestens 30 Börsentage laufen lassen. Jede Ausführung mit der TWS vergleichen: Stückzahl, Kurs, Gebühr, Positionen nach einem Neustart.
- [ ] Optional **IBKR-Echtzeitkurse** (Marktdaten-Abo Xetra) testen.
- [ ] **Kraken mit 10 €** (README „Neu in Version 1.6“): Verbindung testen, Testauftrag prüfen, dann echt starten. Ein Kauf, ein Verkauf, einmal Not-Aus ausprobieren.
- [ ] Erst danach: **echtes Geld mit kleinem Budget-Deckel** (z. B. 100–500 €), PIN setzen, max. Orderwert setzen.

**Ergebnis:** Die Echtgeld-Anbindungen sind mit echten Konten geprüft. Bisher sind sie nur mit nachgebildeten Antworten getestet.

## Phase 2 – Mehr Rendite: Ideen, die gemessen werden (je 1–2 Tage Arbeit)

Sortiert nach erwartetem Nutzen. Jede Idee wird gemessen und nur übernommen, wenn die Grundregel oben erfüllt ist.

| # | Idee | Warum sie helfen kann | Risiko |
|---|---|---|---|
| 1 | **Krypto rund um die Uhr handeln** (je Wert eigene Handelszeiten statt Xetra-Zeiten) | Heute reagiert TRAID auf einen Krypto-Absturz am Wochenende erst Montag 9 Uhr | gering |
| 2 | **Steuer-bewusst handeln**: Krypto/Gold möglichst > 1 Jahr halten (dann steuerfrei), Verluste gezielt verrechnen, Pauschbetrag nutzen | Nach Steuern oft mehr Gewinn als jede Strategie-Verbesserung | gering |
| 3 | **Risiko-Gewichtung** statt gleicher Anteile (ruhige Werte größer, Krypto kleiner) | Gleichmäßigeres Risiko, Hebel wird sinnvoller | mittel |
| 4 | **„Auch mal Risiko“ überarbeiten**: lag ab 2022 hinter einfachem Halten (5,5 % statt 12,4 % pro Jahr). Supertrend-Regel wie bei Turbo, aber ohne Hebel testen | Klarer Schwachpunkt | gering |
| 5 | **Short nur im gestreuten Korb und nur im klaren Abwärtstrend** (Supertrend abwärts) | Bisher kein Vorteil gemessen; im Bärenmarkt 2022 könnte es helfen | hoch |
| 6 | **Hebel an echte Kreditzinsen anpassen**: Die Simulation rechnet vorsichtig mit 7 % p. a. | Beim Broker meist günstiger, dann lohnt Hebel eher | mittel |
| 7 | **Kosten senken**: Gebührenprofil des echten Brokers, weniger Kleinstaufträge, Sparplan bündeln | Jeder gesparte Euro ist sicherer Gewinn | gering |
| 8 | **Weitere Körbe für Turbo** (z. B. ohne Krypto für IBKR-Echtgeld, mit Krypto-ETNs auf Xetra) | Turbo ist heute mit echtem Geld nur eingeschränkt möglich | mittel |

**Stand Version 1.6.0 (02.12.2026):**

| # | Ergebnis |
|---|---|
| 1 | ✅ umgesetzt – Krypto handelt rund um die Uhr (Live-Simulation Turbo 2022–26: 20.756 € statt 20.011 €) |
| 2 | ✅ als Option (Einstellungen → Steuern „Haltefrist abwarten“), Standard aus – wirkt bei Supertrend praktisch nie |
| 3 | ❌ verworfen – Turbo 10,3 % statt 32,0 % pro Jahr |
| 4 | ✅ umgesetzt – „Auch mal Risiko“ mit Supertrend: in der fairen Live-Simulation gleiche Rendite wie der Autopilot (2019–26: 38.660 € statt 38.404 €), aber nur −16 % statt −39 % größter Rückgang |
| 5 | ❌ für Turbo verworfen (15,5 % statt 32,0 % pro Jahr). ✅ Ab 1.7 als Option nur für Krypto im Abwärtsjahr, auch mit Kraken-Margin: Live-Simulation 2022–26 42.193 € statt 24.097 €, 2019–26 aber 409.168 € statt 438.636 € – kein sicherer Vorteil, Standard aus |
| 6 | ℹ️ gemessen – 4 % statt 7 % Kreditzins: 33,3 % statt 32,0 %; Simulation rechnet weiter vorsichtig |
| 7 | ✅ Kraken-Gebührenprofil, Mindestmengen vor dem Senden, kein „Staub“ |
| 8 | ✅ IBKR: Krypto über Xetra-ETNs (VBTC.DE, ZETH.DE) |
| + | ✅ Echtgeld ab 10 € über Kraken, nur eigene Bestände, Testauftrag ohne Ausführung |

**Stand Version 2.2.0 (03.12.2026)** – weitere Ideen aus der Forschung (README „Neu in Version 2.2“):

| Punkt | Ergebnis |
|---|---|
| Halloween-Regel („Sell in May“) | ❌ verworfen – Ø 10,5 % statt 13,2 % p. a.; bei reinem Halten weniger Einbruch, aber 5,8 % statt 8,1 % |
| Kurzfristiges Krypto-Momentum (3–4 Wochen) | ❌ verworfen – 17,4–29,8 % statt 48,0 % p. a. (Supertrend) |
| Stopp im Tagesverlauf (Kraken-Stopp-Auftrag) | ❌ verworfen – 26,9 % bzw. 35,1 % statt 44,6 % p. a. |
| Umschicht-Schwelle 5/20/30 % | ℹ️ nicht besser – 10 % bleibt |
| Hebel über der 200-Tage-Linie, Schwankungs-Steuerung, VIX-Signal | ℹ️ nicht nachgebaut – schon in Turbo enthalten bzw. in Studien außerhalb der Stichprobe ohne Vorteil |
| Oberfläche | ✅ einheitliches Design nach Windows-11-Regeln, Kontrast WCAG AA, Symbolsatz statt Emoji |

**Stand Version 2.1.0 (03.12.2026)** – Ideen aus anderen Programmen (Freqtrade, TradingView, Composer, Grid-Bots) und veröffentlichte Strategien (README „Neu in Version 2.1“):

| Punkt | Ergebnis |
|---|---|
| ADX-Filter, Wartezeit nach Verkauf, 6/12-Monats-Filter | ❌ verworfen – Krypto 21,6–46,9 % statt 47,2 % p. a., Stufen 30,1–36,7 % statt 37,1 % |
| Time-Series-Momentum 1/3/6/12 Monate | ❌ verworfen – Krypto 17 % statt 47 % p. a.; als Option in „Time-Series Momentum“ |
| Gewichtung nach Schwankung, Umschichten auf Trend-Werte | ❌ verworfen – Turbo 18,5 % statt 32,0 %, ab 2022 −4,0 % statt +16,7 % |
| Hebel nahe am 52-Wochen-Hoch | ❌ verworfen – ab 2022 schlechter als der Stimmungs-Hebel |
| Grid-Bot | ❌ nicht eingebaut – im Abwärtsmarkt weniger Verlust als Halten, im Aufschwung nur ein Bruchteil |
| HAA (Keller/Keuning) | ℹ️ US-ETFs 8,5 % p. a. (−20 %), Euro-ETFs nur 1–3 % – Expertenstrategie, keine Stufe |
| Signale mit Dividenden | ℹ️ uneinheitlich – nicht umgestellt |

**Stand Version 1.9.0 (03.12.2026)** – „mehr Rendite, riskant, Hebel, Short, Daytrading, Internet-Buzz“:

| Punkt | Ergebnis |
|---|---|
| Hebel | ✅ 2x nur in Gier-Phasen (Stufe „Maximal“); 3x und Kraken-Hebel verworfen |
| Short | ✅ in „Maximal“ enthalten (Krypto im Abwärtsjahr) – Live-Simulation in allen Zeiträumen besser, Rückgang bis −48 % |
| Daytrading | ❌ gemessen: −15 % bis −95 % nach Kosten |
| Internet-Buzz | ✅ Angst-und-Gier-Index steuert den Hebel; ✅ Nachrichten-Radar mit Alarm/Kaufsperre; ❌ Kaufen auf Schlagzeilen (nicht testbar) |

**Stand Version 1.8.0 (03.12.2026)** – Liste „Was kann man noch verbessern“ abgearbeitet:

| Punkt | Ergebnis |
|---|---|
| A Kraken Limit zuerst (Maker 0,25 %) | ✅ eingebaut – bis +2,3 Punkte p. a. bei Krypto |
| B Mehrere Trendlinien kombinieren | ❌ verworfen – überall schlechter |
| C Positionsgröße nach Marktunruhe | ❌ verworfen – weniger Einbruch, deutlich weniger Rendite |
| D Zinsen auf ungenutztes Geld | ℹ️ +1,1–1,5 Punkte bei 2 % Zins; kein Automatismus (Kraken ohne Euro-Zins, IBKR zahlt ab ca. 10.000 € selbst) |
| E Probehandel per Knopf | ✅ eingebaut – **dein erster Echtgeld-Test (Phase 1)** |
| F Echte Kraken-Kosten, täglicher Abgleich | ✅ eingebaut |
| G Dauerbetrieb (Ruhezustand, automatisch weiter, Server) | ✅ eingebaut, `docs/SERVER.md` |
| H Schlüssel-Sicherheit | ✅ Auszahlrecht-Warnung, Hinweise IP-Sperre/Ablaufdatum/2FA |
| I Vorwärtstest-Bericht | ✅ jeder Monatsbericht – **Phase 3 läuft damit automatisch** |
| J Ergebnis nach Steuern | ✅ inkl. Krypto/Gold unter 1 Jahr zum persönlichen Satz |

Hebel 100x für eine Woche (`research/hebel_woche.py`): Bitcoin in 9 von 10 Wochen Totalverlust, auch mit perfekter Richtungsvorhersage in 78 %. Nicht eingebaut.

Bewusst **nicht** weiterverfolgt (gemessen schlechter): Daytrading und kurzfristige Regeln nach Kosten, KI-Modelle (logistische Regression, Gradient Boosting), Hebel ohne Trendfilter, Halten mit 2-fachem Hebel.

## Phase 3 – Vorwärtstest: der einzige ehrliche Beweis (ab sofort, mindestens 6–12 Monate)

- [ ] Alle Einstellungen einfrieren und **neue, ungesehene Monate** im Testbetrieb und Vergleich laufen lassen.
- [ ] Monatlich festhalten: Rendite je Stufe gegen Halten, größter Rückgang, Anzahl Aufträge und Kosten.
- [ ] Erst wenn die Vorwärtsergebnisse ungefähr zur Simulation passen: Echtgeld-Budget schrittweise erhöhen.

## Phase 4 – Echtgeld ausbauen (frühestens nach 3–6 Monaten Phase 1 + 3)

- [ ] Budget-Deckel stufenweise erhöhen, nie mehr als du verlieren kannst.
- [ ] Hebel nur mit Gewinnsicherung und nur, wenn er im Vorwärtstest gehalten hat, was er verspricht.
- [ ] Jährlich: Steuerunterlagen (Jahressteuerbescheinigung bzw. Anlage KAP bei ausländischen Brokern) mit der Steuer-Schätzung vergleichen.

---

### Realistische Erwartungen (aus den Messungen, vor Steuern)

| Stufe | 2018–2026 | 2022–2026 | größter Einbruch |
|---|---|---|---|
| Nur sehr sicher | 4,9 % p. a. | – | ca. −6 % |
| Ausgewogen | 9,3 % p. a. | 12,9 % p. a. | ca. −13 bis −14 % |
| Auch mal Risiko (ab 1.6 Supertrend) | ×3,9 (2019–26, live) | ×1,5 (live) | ca. −14 bis −16 % |
| Turbo (Hebel 2x, Krypto) | 32,0 % p. a. | 16,7 % p. a. | ca. −23 bis −28 % |
| Krypto pur über Kraken (BTC+ETH, Supertrend) | 47 % p. a. (2017–26) | ×2,4 (live, 2022–26) | ca. −37 bis −48 % |

+20 % in 3 Monaten: Turbo erreichte das 2018–2026 in rund jedem fünften Quartal (am Ende), 2022–2026 in rund jedem achten. Etwa jedes dritte Quartal endete mit Verlust.
