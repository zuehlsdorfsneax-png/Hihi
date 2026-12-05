# Änderungen

## 4.2.0 – 05.12.2026 – Expertenansicht in der neuen Oberfläche, Handel von Hand
- **Expertenansicht** (Schalter in der Seitenleiste, `cfg.ui_expert`, gilt für beide Oberflächen):
  - Seite **Handel**: Suche (Yahoo, `GET search`), Kurs mit 12-Monats-Verlauf (`GET quote`, `Controller.asset_info`),
    Vorschau (`GET trade/preview`), Auftrag (`POST trade` → `TraidApp._web_trade` → `controller.manual_order`).
    Währungs- und Broker-Prüfung (`bridge.guess_currency`, `trade_problem`, wie die klassische Suche); bei geschlossener
    Börse gesperrt; echtes Geld → klassische Handel-Seite vorausgefüllt (202).
  - Seiten **Positionen**, **Signale**, **Risiko** (`GET expert`; `webui/data.py`: `positions_view open_orders
    transactions signals_view risk_view`).
  - Einstellungen: **Was der Autopilot kaufen darf** (`GET assets`, `GET assets/plan`, `POST assets`;
    `levelswitch.plan_for`, `TraidApp.switch_config` – Bestand bleibt wie beim Stufenwechsel). Broker-Konten:
    klassisches Fenster mit PIN.
- **Engine:** Handel von Hand auch bei angehaltenem Autopiloten (nicht nach Not-Aus); von Hand gekaufte Werte außerhalb
  der Stufe bekommen sofort Kurse (`_extra`); Krypto von Hand rund um die Uhr auch im Xetra-Depot; Short/Zurückkaufen
  bei Krypto in Bruchteilen.
- **Oberfläche:** Spaltenköpfe über Zahlen rechtsbündig; Klarnamen für DAX-Werte und weitere ETFs.
- **Vorschau Stufenwechsel/Auswahl korrigiert:** „Neu dazu“ nennt nur noch Werte, die bisher nicht in der Auswahl
  waren (vorher auch solche, die nur gerade nicht im Depot lagen, z. B. Gold beim Wechsel Clever → Sicher). Neue
  Zeile „Kauft TRAID ab jetzt nicht mehr: …“ für Werte, die wegfallen und nicht im Depot sind (`SwitchPlan.drop`).
- **Wissensspeicher** `wissen/` (Obsidian-Format) für KI, Codekarte-Generator, `CLAUDE.md`/`AGENTS.md`;
  Testwerkzeuge der neuen Oberfläche in `scripts/webui_dev/` (u. a. `experte.js`).
- **Tests:** `tests/test_experte_v42.py`; `test_engine` an die neue Pause-Regel angepasst.

## 4.1.0 – 05.12.2026 – Stufe wechseln, ohne alles zu verkaufen
- **Stufenwechsel im laufenden Betrieb** (`traid/levelswitch.py`):
  - Knopf *Stufe … wechseln* in beiden Oberflächen (Übersicht, Einstellungen), mit Vorschau: was bleibt, was verkauft
    wird (Wert, Ergebnis), was neu dazukommt, was von Hand gekauft wurde.
  - Konto (Simulation): Einstellungen speichern und das Depot mit demselben Kassenbuch neu laden – kein Stopp, kein
    Ausverkauf.
  - Broker-Konten: Bestätigung im klassischen Fenster mit PIN, bei echtem Geld zusätzlich ECHTGELD; abgebrochen bleibt
    die alte Stufe. Ein angehaltenes Broker-Konto läuft angehalten wieder an (`Controller.start(paused=True)`).
- **Engine: Werte außerhalb der Stufe** (`_find_leftovers`, `_unwind_leftovers`):
  - Gehaltene Werte, die nicht zu den eingestellten Werten gehören, bekommen weiter Kurse (vorher: Bewertung mit dem
    Kaufkurs, nie verkauft).
  - Was TRAID selbst gekauft hat (`Store.auto_traded_symbols`, nicht „Handel von Hand“), verkauft es zum nächsten
    Handelszeitpunkt – Krypto rund um die Uhr, nur bei laufendem Autopiloten, mit Haltefrist-Regel.
  - Käufe der neuen Stufe warten, solange diese Verkäufe offen sind. Budget-Deckel zählt die alten Werte mit.
  - Gespeicherter Strategie-Zustand wird nur bei gleicher Regel übernommen (`strategy_key`).
  - Oberfläche zeigt je Wert „wird verkauft (Stufenwechsel)“ und Käufe, die auf die Börsenöffnung warten.
- **ECHTGELD-Bestätigung:** listet selbst gekaufte Werte, die nicht mehr zu den Einstellungen gehören und beim Start
  verkauft würden (`levelswitch.leftover_candidates`).
- **Nach dem Update:** Simulationen, die 3.5 auf eine Nachfolge-Stufe umgestellt hat, verkaufen die seitdem
  liegengebliebenen Werte der alten Stufe beim nächsten Handelszeitpunkt.
- **Einrichtungsassistent:** Im Konto hält er den Autopiloten kurz an, statt „erst stoppen“ zu verlangen.
- **Experten-Einstellungen:** Geänderte Handelseinstellungen gelten im Konto sofort (Depot wird neu geladen).
- **Behoben:** Konten mit künstlichen Demo-Kursen wurden in der klassischen Übersicht mit echten Yahoo-Kursen bewertet.
- **Tests:** `tests/test_stufenwechsel_v41.py`.

## 4.0.0 – 05.12.2026 – neue Oberfläche, Zeitreise repariert, Alarme und Schutzregeln
- **Recherche:** was ein Trading-Programm können muss, Abgleich mit TRAID, Vergleich der Oberflächen-Techniken.
  Ergebnis in `docs/RECHERCHE_40.md`, mit Quellen.
- **Neue Oberfläche** (`traid/webui/`):
  - HTML/CSS/JavaScript im eigenen Programmfenster: pywebview mit Edge WebView2, Rückfall auf ein Edge-App-Fenster,
    dann auf die klassische Ansicht.
  - Seiten: Kontenauswahl, Übersicht, Charts (Kerzen, 200-Tage-Linie, Marken), Zeitreise, Analyse, Verlauf, Berichte,
    Einstellungen.
  - Diagramme mit TradingView Lightweight Charts 4.2.3 (Apache 2.0, Hinweis in der Oberfläche).
  - Server nur auf 127.0.0.1 mit Zugangscode je Start, Prüfung des Host-Kopfs, strenge Content-Security-Policy.
  - Neue Befehle: `--klassisch`, `fenstertest`.
  - Einstellung „Beim Start“ und eigene Farb-Einstellung („Wie Windows“).
  - Klassische Ansicht: Menüpunkt „Zur neuen Oberfläche wechseln“.
- **Zeitreise:**
  - Ergebnis sofort statt erst nach einem Fensterwechsel (GIL-Blockade bei Tempo „Maximum“ behoben).
  - Ergebnis-Zeile und Hinweis.
  - Kurve ab Reisebeginn.
  - „Größter Rückgang“ und „Käufe und Verkäufe“ über die ganze Reise.
- **Depotkurve:** Lange Kurven werden ausgedünnt statt abgeschnitten. Hochs und Tiefs bleiben erhalten
  (`metrics.thin_curve`).
- **Kennzahlen:** Sortino, Calmar, längste Durststrecke, Ø Ergebnis je Verkauf, bester/schlechtester Verkauf,
  Monatsrenditen.
- **Alarme** (`traid/alerts.py`):
  - Arten: Depotwert unter/über, Tagesverlust, Kurs unter/über.
  - Meldung im Fenster, als Windows-Hinweis und aufs Handy; jeder Alarm nur einmal, auch nach Neustart.
  - Neues Feld `alerts` nicht im Konfigurations-Hash.
- **Schutzregeln:** Preisband für Limits (±15 %) und Wiederholungsbremse (mehr als 8 Aufträge je Wert und Stunde)
  in der Risikoprüfung.
- **Selbsttest:** prüft die neue Oberfläche. Der Windows-Build prüft zusätzlich, ob das WebView2-Fenster aufgeht.
- **Tests:** `tests/test_oberflaeche_v40.py`, `tests/test_zeitreise_v40.py`.

## 3.6.0 – 04.12.2026 – zukunftsfest gemessen, Schwankungs-Bremse, ruhigere Oberfläche
- **Neue Messwelt:** `research/zukunft.py` prüft die Stufen als Bausteine in einer nie benutzten US-Welt 2008–2026
  (Finanzkrise, Euro-Krise, Jahre ohne Krypto) und in der Xetra/Krypto-Welt 2018–2026. Ergebnisse:
  `research/ergebnisse/v36_zukunft.txt`.
- **Gemessen und nicht übernommen:**
  - breite Trendfolge über viele Anlageklassen als eigener Baustein (3,6–3,7 % pro Jahr; jede Mischung schlechter)
  - Zeitreihen-Momentum mit Ziel-Schwankung 10–15 % ohne Hebel (1–4 % pro Jahr)
  - stärkere Bremsen 0,6 und 0,4 (kosten Rendite)
- **Übernommen: Schwankungs-Bremse** in der Maximal-Regel (`MAXIMAL_PARAMS["vol_target"] = 0.8`; wirkt in Ruhig,
  Clever, Mutig, Maximal):
  - Schwankt ein Wert über 60 Tage stärker als 80 % pro Jahr, kauft TRAID entsprechend weniger.
  - Live-Simulation 2018–2026, mehr Ertrag bei kleinerem Rückgang:
    - Clever 91.199 € (−13 %) statt 87.467 € (−15 %)
    - Maximal 3,4 Mio. € (−38 %) statt 3,0 Mio. € (−48 %)
  - 2022–2026 praktisch gleich.
  - Prüfstand: in keiner künstlichen Krise schlechter.
  - Preis: mit sehr wilden Coins (Solana) deutlich weniger Rendite.
  - Konfigurations-Hash unverändert.
- **Oberfläche:**
  - Übersicht wie ein Kontoauszug: Depotwert mit Verlauf, dann Tabellen *Aufteilung*, *Bestand* und
    *Letzte Käufe und Verkäufe*; ohne Infobanner und ohne Umschalter.
  - Kopfzeile: ruhiger Text statt farbiger Etiketten.
  - Hinweise bei Käufen/Verkäufen in Worten mit Name, Stückzahl, Preis in Euro. Neue ersetzen alte.
  - Assistent: Risiko als Auswahl aus fünf Stufen mit gemessenen Zahlen; Häkchen unter „Selbst zusammenstellen“.
  - Verlauf: Filter „Wichtiges“ in ganzen Sätzen als Standard, Spalten Stufe/Kategorie nur in der Expertenansicht.
  - Vergleich ohne leere Tabellen und Kurven.
  - Dashboard: Kennzahlen in einer Leiste.
  - Zeitreise ohne Platzhalter-Uhr.
  - Kürzere Texte.
- **Technik:** Ausführungs-Ereignisse tragen jetzt Symbol, Seite, Menge, Preis, Gebühr und Ergebnis als Daten. Der
  Protokolltext bleibt gleich.
- **Tests:** `tests/test_zukunft_v36.py`.

## 3.5.0 – 04.12.2026 – Stufen aufgeräumt: nur noch, was gemessen etwas bringt
- **Alle Stufen gleich gemessen:**
  - Backtest mit Vorlauf in 3 Zeiträumen
  - Live-Simulation 2018–26 und 2022–26
  - Prüfstand für unbekannte Lagen
  - Ergebnisse: `research/ergebnisse/v35_stufen.txt`
- **Entfernt:**
  - Ausgewogen (≈ Halten) → Ruhig
  - Mehr Wachstum (= Halten) → Ruhig
  - Auch mal Risiko → Clever
  - Turbo → Mutig
  - Jede Nachfolge-Stufe bringt mehr Rendite bei kleineren Einbrüchen.
- **Neu:**
  - **Ruhig** (15 % Maximal-Regel + 85 % sicher)
  - **Mutig** (50 % + 50 %)
  - Beide sind Bausteine wie Clever, mit Selbstkontrolle.
- **Umbenannt und neu geordnet:** Sicher → Ruhig → Clever → Mutig → Maximal („Nur sehr sicher“ heißt jetzt „Sicher“).
- **Neues Feld `autopilot.mix`** (Anteil der Maximal-Regel):
  - mit Standardwert nicht im Konfigurations-Hash, laufende Depots bleiben fortsetzbar
  - bestehende Clever-Depots (ohne Feld) bleiben Clever
- **Bestehende Depots:**
  - Simulationen in eingerichteten Konten wechseln beim Öffnen auf die Nachfolge-Stufe, mit Hinweis (bei neu
    hinzukommender Krypto ausdrücklich).
  - Echtes Geld wechselt nie von selbst; die alte Stufe läuft weiter und heißt „(nicht mehr angeboten)“.
- **Oberfläche:**
  - Assistent, Einstellungen, Vergleich und Zeitreise zeigen nur noch die fünf Stufen.
  - Das Turbo-Häkchen ist entfernt.
  - Die Kommandozeile nennt bei alten Stufen den Nachfolger.
- **Forschung:**
  - `research/turbo.py` hat Sätze mit Vorlauf (`P:<stufe> w …`). Ohne Vorlauf saß der Autopilot das erste Jahr in
    Bargeld.
  - `TRAID_MIX=x` verändert die Clever-Mischung für Messungen (turbo.py, replay.py, robust.py).

## 3.4.0 – 04.12.2026 – Sicherheitsprüfung: Echtgeld-Weg und Datenschutz
Prüfung des Programms aus Sicht von Handel und Sicherheit. Jeder Befund hat einen Test in `tests/test_audit_v34.py`.
- **Risikosperre übersteht Neustarts (Broker-Konten):**
  - Gespeichert werden Drawdown-Sperre („bis zur Freigabe von Hand“), Tagesverlust-Sperre (nur am selben Tag),
    Höchststand und Tagesbeginn.
  - Vorher begann jeder Programmstart einen neuen Lauf ohne Sperre. Nach einem Absturz oder Neustart kaufte TRAID
    sofort wieder.
  - „Sperre aufheben“ hebt sie auch gespeichert auf.
- **Echtgeld startet nie mit einem Auszahl-Schlüssel:**
  - Darf der API-Schlüssel Geld abheben, verweigert TRAID den Start.
  - Vorher gab es nur einen Hinweis im Verbindungstest.
- **Budget-Deckel kürzt statt abzulehnen:**
  - Nach Gewinnen wurde der nächste Kauf ganz abgelehnt, und TRAID blieb unnötig in Bargeld.
  - Jetzt kauft es bis zum freien Rest des Deckels. Bestehende Positionen werden deswegen nicht verkauft.
- **Höchstbetrag je Auftrag:**
  - Größere Käufe werden in Teilaufträge zerlegt, höchstens 4 je Signal.
  - Vorher wurden sie immer abgelehnt; mit nur einem Wert kaufte TRAID nie.
- **Kraken, verspätet angekommener Auftrag:**
  - Nach einem Netzfehler prüft TRAID 15 Minuten lang, ob der Auftrag doch angekommen ist, und zählt ihn dann als
    eigenen.
  - Vorher galt er als „fremd“, und TRAID hätte über das Budget hinaus nachkaufen können.
- **Diagnosepaket ohne Zugangsdaten:**
  - ntfy-Thema, Zugangscode der Handy-Seite, E-Mail und Telegram-Chat werden aus Einstellungen, Protokollen und
    Berichten entfernt.
  - Mit dem ntfy-Thema kann man mitlesen und im Server-Betrieb Befehle schicken.
- **Handy-Seite gehärtet:**
  - Zeitlimit für Verbindungen
  - keine internen Fehlertexte nach außen
  - negative Längenangaben abgefangen
- Geprüft ohne Befund:
  - Backtest ohne Blick in die Zukunft: Ausführung zur nächsten Eröffnung, mit Spread und Gebühren
  - Kraken-Aufträge werden nie blind wiederholt
  - PIN als PBKDF2-Hash
  - Konto-Import gegen Pfad-Tricks geschützt
  - Handy-Seite nur mit zufälligem Zugangscode

## 3.3.0 – 04.12.2026 – Echtes Geld mit Kraken auf dem Server, Handy-Befehle ohne VPN
- **Handy-Befehle über ntfy** (`traid/phone_ntfy.py`): Der Server liest das ntfy-Thema mit.
  - `status`, `pause`, `weiter` (nur Simulation), `stumm`, `laut`, `NOTAUS` (nur in Großbuchstaben)
  - Antworten im selben Thema; Nachrichten von TRAID (mit Titel) werden nie als Befehl gelesen
  - kein VPN, kein offener Port
- **Pause bleibt über Neustarts** (Datei `angehalten` im Kontoordner).
- **NOTAUS bleibt aus:** Datei `STOP` im Kontoordner, Exit-Code 4. Der Dienst startet nicht neu, bis
  `sudo traid-weiter <konto>` ihn freigibt.
- **Echtgeld-Konto direkt am Server:**
  - `konto-neu … --echtgeld kraken --budget … [--max-auftrag …] [--short] [--ntfy]`
  - Bitcoin und Ether, Budget-Deckel Pflicht, keine Schlüssel in den Einstellungen
- **`echtgeld-pruefen [--probehandel]`:**
  - prüft Verbindung, Kontostand und Auszahlrecht des Schlüssels (mit Auszahlrecht → Abbruch, Code 5)
  - vergleicht Mindestmengen mit dem Budget und lässt einen Testauftrag nur prüfen
  - kauft nichts, außer mit `--probehandel`
- **`scripts/echtgeld_einrichten.sh`** (geführt):
  - Schlüssel unsichtbar eingeben; gespeichert nur in `/etc/traid.env` (root, 600)
  - Prüfung ohne Kauf, optionaler Probehandel
  - `ECHTGELD` eintippen; danach systemd-Zusatz mit `--mode live --confirm-live ECHTGELD`
  - bei Abbruch wird nichts gespeichert
- **`scripts/gcloud_echtgeld.sh`:** dasselbe aus der Google Cloud Shell mit einem Befehl. `gcloud_create.sh` bietet
  es am Ende an.
- **Google Cloud ohne VPN:** Tailscale nur noch auf Wunsch (`TRAID_TAILSCALE=1`).
- **Fehler behoben:**
  - Auf dem Server fand Python TRAID nur im Programmordner. Das Startskript bei Google hätte deshalb kein Konto
    angelegt. Jetzt macht `server_setup.sh` TRAID aus jedem Ordner startbar (`traid-app.pth`).
  - Das Startskript startet Echtgeld-Konten nur nach `ECHTGELD`-Bestätigung.
  - Kein Neustart-Kreislauf bei Einstellungsfehlern (`RestartPreventExitStatus=2 3 4`).
- Verständlicher Hinweis bei unvollständigem Kraken-Secret.

## 3.2.0 – 04.12.2026 – Tagesbetrieb: ohne PC, ohne Kreditkarte, ohne VPN
- **`python -m traid --konto … tick`** (`traid/tick.py`): ein Durchgang, dann beenden.
  - Depot laden (Kassenbuch geprüft), Handy-Befehl anwenden, Kurse holen, einen Handelsschritt machen
  - Stand als Markdown (`--status`), Antwort auf den Befehl (`--antwort`)
  - Befehle `pause`, `weiter`, `stumm`, `laut`, `jetzt` (auch über `TRAID_AKTION`)
  - Pause und gesendete Nachrichten in `tagesbetrieb.json`; dieselbe Warnung höchstens einmal in 20 Stunden
  - Tages-, Wochen- und Monatsbericht über die Läufe hinweg; Echtgeld-Konten werden abgelehnt
- **Vorlage `vorlagen/tagesbetrieb`** für ein privates GitHub-Projekt:
  - Zeitplan 3× am Tag (Krypto-Tagesschluss, Xetra-Öffnung, Xetra-Schluss)
  - Depot im Zweig `depot` (immer nur der neueste Stand), Sicherung 5 Tage
  - Stand und Antworten im Thema „TRAID bedienen“; Befehle per Kommentar (nur Besitzer) oder *Run workflow*
  - Erstes Depot neu (Name, Stufe, Startgeld) oder vom PC (`konto.zip`)
- `resume_run(announce=False)`: stilles Laden ohne Warnung (für mehrere Läufe am Tag).
- Statusseite und Handy-Nachrichten zeigen Zeiten absolut (`04.12. 17:53`) und das ntfy-Thema.
- Doku: `docs/TAGESBETRIEB.md`, Hinweis in `docs/SERVER.md`.

## 3.1.1 – 04.12.2026 – Server mit einem Befehl
- `scripts/gcloud_create.sh` in der Google Cloud Shell:
  - legt den kostenlosen e2-micro-Server an (Debian 12, Standard-Festplatte)
  - richtet TRAID, das Konto „Mein Depot“ (Clever), Dauerbetrieb und ntfy ein
  - zeigt Tailscale-Anmeldung und Handy-Adresse
- `scripts/gcloud_startup.sh`: Startskript des Servers, ändert bei jedem Start nur, was fehlt.
- `konto-neu --ntfy` richtet Handy-Nachrichten mit zufälligem Thema ein.
- `handy-adresse` berechnet die Adressen frisch, auch die Tailscale-Adresse nach späterer Anmeldung.
- Konto-Export schließt SQLite-Verbindungen ausdrücklich (Windows).

## 3.1.0 – 04.12.2026 – Server-Betrieb: TRAID läuft weiter, auch wenn der PC aus ist
- **Server-Modus** (`traid/server.py`, `autopilot --web`):
  - Autopilot, Handy-Seite und Benachrichtigungen ohne Oberfläche
  - Befehle von der Handy-Seite im Hauptfaden; sauberes Beenden bei SIGTERM, Depot wird fortgesetzt
  - Konto-Stand alle 60 s gemerkt
- **Handy-Seite:**
  - `status_dict` ohne tkinter (`traid/summary.py`: Wert, Bestand, Bausteine, letzte Käufe)
  - Manifest für „Zum Home-Bildschirm“; zeigt, wo TRAID läuft
- **Konto-Umzug:**
  - `export_account`/`import_account` (nur bekannte Dateien, Kassenbuch per SQLite-Backup, keine Schlüssel)
  - Menü *Konto … → Für den Server exportieren* mit Angebot, den Autopiloten am PC anzuhalten
- **Kommandozeile:** `konten`, `konto-neu`, `konto-export`, `konto-import`, `handy-adresse`; `--web`, `--web-port`,
  `--web-host`.
- **`scripts/server_setup.sh`:**
  - Debian 12/Ubuntu 24.04, neueste Release-Version, Selbsttest
  - Dienst-Vorlage `traid@.service`, Auslagerungsdatei bei 1 GB, `update`
- **`docs/SERVER.md` neu:**
  - Google Cloud e2-micro (kostenlos), Oracle Always Free, Raspberry Pi, Mietserver
  - Tailscale für das Handy, echtes Geld auf dem Server
- **Tests:** `tests/test_server_v31.py`.

## 3.0.0 – 04.12.2026 – Bausteine (Clever 3.0) und kompaktere Oberfläche
- **Bausteine** (`traid/strategies/sleeves.py`, Strategie „bausteine“):
  - mehrere Regeln mit festen Anteilen in einem Depot, je Baustein eigene Werte, eigener Zustand und Hebel
  - sicherer Baustein ohne Kredit und ohne Selbstkontrolle-Kürzung (`Signal.safe`)
- **Clever 3.0** = 30 % Maximal-Regel + 70 % „Nur sehr sicher“:
  - Live-Simulation 2018–2026: 87.467 € (−15,1 %) statt 66.781 €
  - 2022–2026: 28.255 € (−10,7 %) statt 23.071 €
  - Prüfstand: nie benutzte echte Zeiten Ø +10,3 % statt +8,1 % pro Jahr
- **Umstellung:** alte Clever-Simulationen werden beim Laden umgestellt (`migrate_config`) und gemeldet; Echtgeld nie.
- **Tabellen:** Spaltenbreite nach Inhalt, Spalten per Rechtsklick ein/aus (gemerkt in `tabellen.json`);
  Vergleichstabellen nutzen dieselbe Tabelle.
- **Dichte** `ui_density` auto/kompakt/normal:
  - Seitenleiste, Zeilenhöhe, Kopfzeile
  - Werte-Tabelle blendet bei schmaler Breite Nebenspalten aus
  - Zeitreise stapelt bei schmalem Fenster
- **Prüfstand:**
  - sichere Werte (echt und künstlich) für Stufen aus Bausteinen
  - Szenario „Alles fällt“
- **Tests:** `tests/test_bausteine_v30.py`.

## 2.7.0 – 03.12.2026 – Schutz in unbekannten Lagen: Kursprüfung, Selbstkontrolle, Prüfstand
- **Kursprüfung** (`traid/priceguard.py`, `risk.price_check`, immer an):
  - Sprünge ≥ ×2/×0,5 und ≥ 12× übliche Tagesbewegung werden zurückgehalten, bis der nächste Kurs sie bestätigt
  - Ausreißer werden nie gehandelt; unplausible aktuelle Kurse zählen nicht für Bewertung und Aufträge
  - mit echten Kursen ohne Fehlauslösung
- **Selbstkontrolle** (`autopilot.self_check` auto/an/aus → `trading.self_check_*`):
  - Depot > 5 % unter dem 200-Tage-Durchschnitt → halbe Positionsgröße, Nachricht beim Ein- und Ausschalten
  - „Automatisch“ an bei Clever und Auch mal Risiko
  - Clever, künstliche Krisen: schlechteste 5 % −63 % → −47 %
  - Live-Simulation Clever 2018–2026: 66.781 € (−14,8 %) statt 72.302 € (−16,3 %)
- **Prüfstand** `research/robust.py`:
  - echte, nie benutzte Zeiten/Märkte, künstliche Krisen, Parameter ±30 %
  - Overlays brake/flips/eqb/ss/noshort/lm/ens/sc
- **Bericht zum Weitergeben** nennt Anteil im Risiko und Selbstkontrolle.
- **Tests:** `tests/test_robust_v27.py`.

## 2.6.0 – 03.12.2026 – Stufe „Clever“, Anteil im Risiko, Zeitreise wie im echten Leben
- **Stufe „Clever (30 % Maximal, Rest sicher)“:**
  - Maximal-Regel mit 30 % des Geldes, Rest Bargeld
  - Live-Simulation 2018–2026: 72.302 € (−16,3 %) statt 26.216 € (Ausgewogen) bzw. 39.045 € (Auch mal Risiko)
  - 2022–2026: 23.157 € (−12,7 %) statt 18.877 € bzw. 15.692 €
- **„Anteil im Risiko“:**
  - neue Einstellung (`autopilot.risk_share` → `trading.risk_share`): Positionsgröße × Anteil
  - Gesamtrisiko sinkt entsprechend
  - alte Konfigurations-Hashes unverändert (Standardwert zählt nicht)
- **Gemeinsame Hilfen** `apply_risk_preset` / `matching_preset` statt fünf Kopien (Assistent, Einstellungen, Konten,
  Vergleichsdepots, Zeitreise, Bericht, Forschung).
- **Zeitreise „wie im echten Leben“** (`Realism`, `RandomExecution`):
  - Kurs im Tagesverlauf (Brownsche Brücke innerhalb Hoch/Tief), schwankende Spanne und Kursrutsch,
    Abfragezeit ±15 Min.
  - Startzahl im Bericht; „5 Durchläufe vergleichen“ zeigt die Spanne
- **Oberfläche:** Schnellwahl zweispaltig, Assistent skaliert mit, Erklärtexte umbrochen.
- **Forschung:**
  - Overlays `scale=` (auch Shorts) und `noshort=1`, Sätze `P:clever …`
  - Ergebnisse `research/ergebnisse/v26_*.txt`
- **Tests:** `tests/test_clever_v26.py`.

## 2.5.0 – 03.12.2026 – Handy-Webseite, E-Mail, Anlageklassen USA/Europa/Asien, Messungen
- **Handy-Webseite** (`traid/webapp.py`):
  - kleine Seite im Heimnetz: Wert, plus/minus, Bestand mit Börse, letzte Käufe/Verkäufe; Autopilot anhalten
    (Simulation auch fortsetzen), Benachrichtigungen an/aus
  - zufälliger Zugangscode (Vergleich in konstanter Zeit), Port je Konto (8765 + Nummer − 1), Befehle über eine
    Warteschlange im UI-Takt, Echtgeld nie über das Handy startbar, Code nicht im Protokoll
  - Einstellungen: einschalten, Port, Code erzeugen, Adresse kopieren, Hinweise zu WLAN, Firewall, Tailscale, iPhone
- **Benachrichtigungen:**
  - neuer Kanal E-Mail (STARTTLS 587 / SSL 465, Passwort im Schlüsselbund, ohne Empfänger an sich selbst)
  - nur die Felder des gewählten Kanals sichtbar; Stummschalten (auch per Handy)
- **Anlageklassen:** Aktien USA (SXR8), Europa (EXSA), Asien (EUNN, XCS6, QDV5) – UCITS-ETFs an der Xetra.
- **Gemessen, nicht übernommen:**
  - Gewinnmitnahme bei +10/20/30 % (Krypto, alle Stufen, Maximal)
  - zusätzliche Streuung je Stufe
  - Ergebnisse in `research/ergebnisse/v25_*.txt`
- **Speichern** fragt nur noch nach, wenn sich die Handelseinstellungen ändern.
- **Forschung:** `research/turbo.py` kennt Sätze „P:<Stufe>+<Klasse>“ und das Merkmal `take_profit_pct`.
- **Tests:** `tests/test_phone_v25.py`.

## 2.4.0 – 03.12.2026 – Einstellungen getrennt, Echtgeld-Reiter, Berichte zum Weitergeben, Expertenseiten
- **Einstellungen:**
  - Reiter Konto / Autopilot & Risiko / Benachrichtigungen / Echtgeld (nur Echtgeld- und Demokonten) / Mehr /
    Experte
  - Art fest am Konto, Startkapital fest, sobald das Depot läuft
- **Echtgeld-Reiter:**
  - Ampel (Broker, Zugang, Budget-Deckel, Höchstbetrag, PIN)
  - legale Anbieter aus Deutschland inkl. PRIIPs-Hinweis, Checkliste, Verbinden/Testen
- **Testbericht zum Weitergeben** (`traid/analysis_report.py`):
  - Kurzfassung, Einstellungen, je Wert, Monate, alle Käufe/Verkäufe mit Grund und Gewinn, Auffälligkeiten,
    Tagesverlauf als CSV
  - Knopf unter Berichte und nach jeder Zeitreise (Datei + Zwischenablage), automatisch jede Woche
- **Aufträge** speichern den Grund der Strategie (Transaktionen und Bericht zeigen, warum gekauft/verkauft wurde).
- **Risiko:** Erklärung je Grenze, Knopf „Grenzen ändern“.
- **Vergleich:**
  - Konten nebeneinander
  - „Vergleichskonto anlegen“ mit Risikostufe, startet in eigenem Fenster
- **Nachrichten:** klare Angabe der Nutzung, nur noch Expertenansicht.
- **Dashboard/Charts:** Erklärungen und Lesehilfe.
- **Handel:**
  - Betrag in €, deutsche Zahlen, Vorschau mit Gebühr
  - Name/Börse/Handelszeit, Short nur wenn erlaubt
- **Tests:** `tests/test_reports_v24.py`, `tests/test_ui_v24.py`.

## 2.3.0 – 03.12.2026 – Konten mit Anmeldung, dauerhaftes Depot, einfache Übersicht
- **Konten:**
  - Kontenauswahl beim Start (Karten mit Art, Startkapital, Eröffnung, letztem Wert), neues Konto, umbenennen,
    zurücksetzen (mit Sicherung), löschen (Papierkorb-Ordner), optionale PIN zum Anmelden
  - je Konto eigener Ordner: Einstellungen, Kassenbuch, Berichte, Sicherungen, Protokolle, PIN, API-Schlüssel
    (Schlüsselbund „<Konto>:<Name>“); gemeinsamer Kurs-Zwischenspeicher
  - bisheriges Depot wird automatisch „Mein Depot“ (inkl. Schlüssel unter den alten Namen)
  - mehrere Konten gleichzeitig in eigenen Fenstern (eigener Programmlauf, Sperre gegen doppeltes Öffnen),
    Abmelden zurück zur Auswahl
- **Dauerhaftes Depot:**
  - ein Lauf je Simulations-Konto, fortgesetzt nach Stopp, Neustart und geänderten Einstellungen
    (Startgeld aus dem Kassenbuch)
  - beim Öffnen: Bestand + aktuelle Kurse ohne Handel; „Stopp“ = Autopilot anhalten
  - „Seit deinem letzten Besuch“; „Aktuelle Kurse werden geladen …“ statt springender Zahl
- **Übersicht:**
  - Umschalter „Einfach | Genau“; einfache Übersicht mit großer Zahl, Sätzen, „gekauft für – jetzt wert –
    plus/minus“, einem Knopf
  - klare Wörter: seit Kontoeröffnung, Bargeld, geliehen (Hebel), Gebühren + Zinsen, Steuer-Freibetrag;
    Grund je Wert als Tooltip
- **Börsen:** Handelsplatz je Wert, Handelszeiten in deutscher Zeit, offene Börsen in der Kopfzeile
  (`traid/exchanges.py`).
- **Fenster:**
  - Startgröße nach Bildschirm, kleinere Mindestgröße, jede Seite rollt
  - kompakte Seitenleiste im schmalen Fenster, Tabellen rollen seitlich
- **Kommandozeile:**
  - `--konto <Kennung>` für Oberfläche und Befehle; `run`/`autopilot`/`flatten` verlangen bei vorhandenen
    Konten ein Konto
  - Autostart-Skript mit `-Konto`; Not-Aus-Datei je Konto und global
- **Behoben:** möglicher harter Absturz (Tcl/Tk), wenn ein geschlossenes Fenster später in einem Engine-Thread
  aufgeräumt wurde.
- **Tests:** `tests/test_accounts_v23.py` (Konten, Übernahme, Schlüssel, Sperre, dauerhaftes Depot, Anmelde-Fenster,
  Börsen, Sätze der einfachen Übersicht).

## 2.2.0 – 03.12.2026 – Einheitliches Design nach Windows-11-Regeln, weitere Rendite-Ideen gemessen
- **Design-System** (README „Neu in Version 2.2“, mit Quellen):
  - eine Schrift (Segoe UI Variable / Segoe UI), sechs feste Schriftgrößen, 4-Pixel-Raster
  - neutrale Flächen, eine Akzentfarbe; Grün/Rot/Gelb nur mit Bedeutung
  - alle Schrift-/Flächen-Kombinationen mit Kontrast ≥ 4,5 : 1 (WCAG AA), automatisch getestet
  - eigener Symbolsatz (19 Linien-Symbole) statt Emoji; Häkchen und Auswahlpunkte im Windows-11-Stil;
    Berichte mit „OK“/„Achtung“/„Fehler“ statt Emoji
  - Zahlen rechtsbündig im deutschen Format, Kurse unter 1 € mit 4 Nachkommastellen, Krypto-Stückzahlen bis 8,
    sonst bis 4 Nachkommastellen, Hebel als „1,2×“; Gewinn/Verlust immer mit Vorzeichen
  - deutsche Monatsnamen in Diagrammen; leere Diagramme sagen, was zu tun ist
- **Übersicht und Zeitreise:**
  - Seiten rollen statt zu quetschen (125–150 % Windows-Skalierung)
  - neue Liste der Käufe/Verkäufe: nur ganze Zeilen, lange Namen mit „…“, Betrag immer sichtbar
  - Zeitreise mit Kopfkarte (Uhr, Status, Kennzahlen, Fortschritt), Uhr zeigt nach dem Ende das richtige Datum
  - Anteil-Balken senkrecht mittig und in voller Zellbreite
- **Expertenansicht:** Kontext beim Handel und Risikogrenzen als Liste „Begriff – Wert“; Seitentitel wie in der
  Seitenleiste.
- **Korrekturen:**
  - Position schließen verkauft die exakte Stückzahl statt der gerundeten Anzeige
  - Rollseiten passen sich an, wenn Inhalt wächst oder schrumpft
  - Symbol-Bilder gelten je Fenster (kein „image does not exist“ nach einem zweiten Tk-Fenster)
  - Nachrichten: Stimmungszeile erscheint erst mit einem Wert
- **Gemessen und verworfen:**
  - Halloween-Regel („Sell in May“): Ø 10,5 % statt 13,2 % p. a., in jeder Stufe weniger
  - kurzfristiges Krypto-Momentum (3–4 Wochen): 17,4–29,8 % statt 48,0 % p. a.
  - Stopp im Tagesverlauf statt Verkauf zur Eröffnung: 26,9 % / 35,1 % statt 44,6 % p. a.
- **Bestätigt:** Umschicht-Schwelle 10 % (5/20/30 % nicht besser).
- **Forschung:** `research/intraday_stop.py`; in `research/turbo.py` Overlay `season`/`season_scope` (Halloween-Regel).
- **Tests:** `tests/test_design_v22.py` (Kontrast, Symbole, Zahlenformate, Listen, Rollseiten, Themenwechsel).

## 2.1.0 – 03.12.2026 – Ideen aus anderen Programmen und aus der Forschung, nachgebaut und gemessen
- **Ergebnis:** Keine der zehn Ideen war besser als die bisherigen Regeln – die Risikostufen handeln unverändert
  (README „Neu in Version 2.1“, mit Quellen).
- **Gemessen und verworfen:**
  - ADX-Filter (TradingView), Wartezeit nach Verkauf (Freqtrade), 6/12-Monats-Filter
  - Time-Series-Momentum über 1/3/6/12 Monate, Gewichtung nach Schwankung (Composer)
  - Geld der fallenden Werte auf die steigenden verteilen, Hebel nahe am 52-Wochen-Hoch
  - Grid-Bot (Pionex/Binance/OctoBot) auf Stunden- und Tageskursen
  - Signale aus Kursen mit Dividenden (uneinheitlich)
- **Neu für Experten:**
  - Strategie „HAA – Hybrid Asset Allocation“ (Keller/Keuning 2023), gedacht für US-ETFs (z. B. Alpaca):
    US-ETFs 2008–2026 8,5 % p. a. bei −20 % Einbruch; mit Euro-ETFs an der Xetra nur 1–3 %
  - Time-Series Momentum: Option „Mehrere Zeiträume“ und wöchentliches/tägliches Umschichten
- **Einstellungen:** Parameter, die nur für Messungen gedacht sind, erscheinen nicht mehr im Strategie-Fenster.
- **Forschung:**
  - `research/grid.py` (Grid-Bot), `research/fetch_adj.py` (Kurse inkl. Ausschüttungen)
  - in `research/turbo.py`: Messbeginn nach Vorlauf (`A>B`), Overlay `rawsig`, HAA- und Grid-Vergleichskörbe

## 2.0.0 – 03.12.2026 – Zeitreise, neue Oberfläche, Uhr im Sekundentakt
- **Zeitreise:**
  - TRAID ab einem frei gewählten Tag im Zeitraffer (1× bis Maximum), echter Programmablauf mit künstlicher Uhr
  - Wiedergabe-Kursquelle ohne Blick in die Zukunft (`traid/data/replay.py`)
  - eigenes Übungskonto im Speicher; Vergleich mit „einfach halten“
  - Pause, Weiter, Stopp, Tempo während der Fahrt
- **Neue Oberfläche:**
  - Farben hell/dunkel, Seitenleiste mit Symbolen, Kennzahl-Karten mit Farbstreifen, Mini-Kurve, Diagramm mit Fläche
  - lesbare Schrift auf farbigen Flächen
- **Kopfzeile:** Uhr im Sekundentakt, Börse offen/geschlossen, Alter der Kurse.
- **„Deine Werte“ als Tabelle:**
  - Status-Marken, Einstand, Kurs jetzt, heute, Gewinn €/%, Anteil
  - Anzeige-Kurse alle 20 Sekunden mit Farbblitz
- **Gemessen und nicht eingebaut:** Kaufen kurz vor/zur Eröffnung (Overnight, Kurslücken, Monatswechsel) –
  alle unter Halten nach Kosten.
- Forschung: `research/eroeffnung.py`; `research/replay.py` nutzt dieselbe Wiedergabe wie die App.

## 1.9.0 – 03.12.2026 – Stufe „Maximal“: Hebel nach Internet-Stimmung, Short, Nachrichten-Radar
- **Neue Risikostufe „Maximal“:**
  - Nasdaq-100 + Bitcoin/Ether, Supertrend je Wert
  - Hebel 2x nur bei Gier (Krypto-Angst-und-Gier-Index ≥ 60), sonst 1x
  - Krypto-Short in Abwärtsjahren, ohne Gewinnsicherung
  - Live-Simulation 2018–2026: 10.000 € → 2,86 Mio. € (−48 %); 2022–2026: 119.946 € (−37 %)
  - Bei Kraken ohne Hebel (Margin zu teuer).
- **Internet-Stimmung als Daten:**
  - Angst-und-Gier-Index (seit 2018) und Wikipedia-Aufrufe (seit 2015), täglich, mit Cache
  - Strategie-Regeln messbar im Backtest (`traid/data/sentiment.py`)
- **Nachrichten-Radar:**
  - RSS-Schlagzeilen (Google News, Cointelegraph, CoinDesk) nach Alarm- und Hype-Wörtern
  - Warnung aufs Handy, optionale 24-Stunden-Kaufsperre bei Alarm-Häufung
  - neue Ansicht „Nachrichten“ mit aktueller Stimmung
- **Gemessen und verworfen:**
  - Daytrading auf Stundenkursen (−15 % bis −95 %)
  - 3x Hebel, Kraken-Hebel
  - Verkaufen bei Gier, Kaufen bei Angst
  - Wikipedia-Hype-Regeln
- **Forschung:** `research/fetch_extra.py` (Stundenkurse, Stimmung), `research/daytrade.py`, neue Körbe und
  Overlays in `research/turbo.py`.

## 1.8.0 – 03.12.2026 – Günstiger handeln, Probehandel, Abgleich, Dauerbetrieb
- **Kraken „Limit zuerst“:** Strategie-Aufträge als post-only Limit zum besten Kurs (Maker 0,25 % statt 0,40 %),
  Rest nach 5 Minuten als Market; Not-Aus/Glattstellen/Stop sofort Market. Messung: bis 59,3 % statt 57,0 % p. a.
- **Probehandel** mit Mindestmenge (Kauf und sofortiger Verkauf, Ergebnis und Gebühren), nur nach „ECHTGELD“ + PIN.
- **Schlüssel-Check:** Warnung, wenn der Kraken-Schlüssel auszahlen darf (reine Leseabfrage).
- **Echte Kraken-Rollover-Gebühren** aus dem Kontobuch (Recht „Ledger-Einträge abfragen“), sonst Schätzung.
- **Täglicher Abgleich** eigener Positionen mit dem Konto (von Hand oder zwangsweise geschlossen -> Kontostand
  übernehmen, Warnung, Ergebnis verbuchen).
- **Dauerbetrieb:**
  - Windows-Ruhezustand wird verhindert, solange ein Lauf aktiv ist.
  - Nach Netzausfall geht es automatisch weiter.
  - Server-Anleitung `docs/SERVER.md`; Selbsttest ohne Bildschirm.
- **Steuern:**
  - Krypto/Gold unter 1 Jahr mit persönlichem Steuersatz (Freigrenze 1.000 €)
  - „nach Steuern“ in der Gewinnzeile
- **Vorwärtstest im Monatsbericht:** Simulation desselben Monats gegen den echten Lauf, mit Bewertung der Abweichung.
- **Download:** jede neue Version automatisch als Release, fester Link https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe
- Gemessen und verworfen: mehrere Trendlinien kombinieren, Positionsgröße nach Marktunruhe; Zinsen auf Cash nur als
  Testbetrieb-Option (kein automatisches Parken).

## 1.7.0 – 02.12.2026 – Short (auf fallende Kurse), auch über Kraken-Margin
- **Einfacher Download:** Jede neue Version erscheint automatisch als GitHub-Release; fester Link auf die neueste
  Version: https://github.com/zuehlsdorfsneax-png/Hihi/releases/latest/download/TRAID-Setup.exe
- **Short für Krypto verbessert und gemessen:**
  - nur im Abwärtsjahr (Kurs unter dem von vor 12 Monaten)
  - eigene engere Short-Linie (ATR × 2)
  - Aktien/ETFs nie short
  - Leihgebühr 25 % p. a. eingerechnet
  - Live-Simulation Krypto 2022–2026: 42.193 € statt 24.097 €; 2018–2026: 477.093 € statt 379.113 €; 2019–2026: 409.168 € statt 438.636 €
  - Kein sicherer Vorteil, Standard aus.
- **Kraken-Margin:**
  - Short-Aufträge mit `leverage=2` (effektiv 1x, TRAID begrenzt die Größe), Eindecken mit `reduce_only`
  - Margin-Positionen getrennt vom Spot-Bestand (eigene Coins werden nie verkauft)
  - Not-Aus deckt nur TRAIDs Shorts ein; Short-Testauftrag im Verbindungsdialog
  - Leihgebühr wird im TRAID-Budget geschätzt
- **Fehler behoben:**
  - Krypto-Shorts nur in ganzen Stücken (Bitcoin-Short mit kleinem Konto unmöglich)
  - laufender Short wurde nach Kursrutschen aufgestockt
  - eigene Coins im Konto blockierten die Positionsgröße von TRAID
  - Kauf neben offenem Short konnte das erlaubte Gesamtrisiko überschreiten
- Forschung:
  - `research/hebel_woche.py` (Hebel bis 100x für eine Woche)
  - `turbo.py` mit Overlay `borrow=`
  - `replay.py --short`

## 1.6.0 – 02.12.2026 – Echtes Geld ab 10 € und Verbesserungsplan
- **Kraken mit 10 €:**
  - echte Kraken-Schnittstelle geprüft (Kurse, Mindestmengen, Fehlerformate)
  - Gebührenprofil 0,40 %
  - Mindestaufträge je Wert im Verbindungstest
  - „Testauftrag prüfen“ (Kraken validate / IBKR What-If, nichts wird ausgeführt)
  - 10 € als Startbudget vorbelegt, Kraken auch im Assistenten
- **Nur eigene Bestände:** Mit Budget-Deckel verwaltet TRAID ausschließlich, was es selbst gekauft hat. Eigene
  Bestände, eigene Aufträge und fremde Trades bleiben unberührt (auch beim Not-Aus). Anzeige, Berichte und
  Risikogrenzen beziehen sich auf TRAIDs Anteil.
- Mindestmengen des Brokers werden vor dem Senden geprüft; unverkäufliche Reste („Staub“) werden vermieden.
- **Krypto rund um die Uhr**, auch in Xetra-Körben (vorher erst Montag 9 Uhr).
- **Supertrend für alle Körbe mit Krypto** (auch Kraken und „Auch mal Risiko“), gemessen besser als Autopilot.
- **Fehler behoben:** Supertrend startete ohne Vorgeschichte mit „aufwärts“ (kaufte am 02.12.2026 Bitcoin im
  Abwärtstrend); gibt jetzt erst nach genug Verlauf ein Signal.
- IBKR: Krypto über Xetra-ETNs (VBTC.DE, ZETH.DE).
- Option „Haltefrist abwarten“ (Krypto/Gold steuerfrei nach 1 Jahr), Standard aus.
- Gemessen und verworfen: Gewichtung nach Schwankung, Short im Abwärtstrend, Supertrend für Ausgewogen/Wachstum.

## 1.5.1 – 02.12.2026 – Fehlersuche mit Live-Simulation und Code-Review
Neue Live-Simulation (`research/replay.py`): spielt echte Tageskurse 2022–2026 Tag für Tag durch den echten
Live-Ablauf – mit Yahoo-typischer Verzögerung, Wochenenden, Sparplan, Berichten und Neustart in der Mitte.
Gefundene und behobene Fehler:
- **Drawdown-Sperre legte den Autopiloten still:** „Auch mal Risiko“ wurde 2022 bei −25,25 % gesperrt und verkaufte
  danach 4 Jahre lang nur noch (am Ende 84 % Cash). Im Testbetrieb passt sich die Grenze jetzt der Risikostufe an
  (25 % bis 60 %); bei echtem Geld gilt weiter die eigene Grenze.
- **Neustart veränderte das Ergebnis:** gewählte Autopilot-Strategie, gelernte Wechsel-Schwelle, Höchststände für
  Drawdown und Gewinnsicherung sowie eine aktive Risikosperre gingen verloren („Ausgewogen“: 15.184 € statt 18.877 €).
  Werden jetzt gespeichert und wiederhergestellt.
- Wartende **Verkäufe** werden bei verzögerten Kursen nicht mehr zurückgehalten (nur Käufe warten).
- Sparplan: Die Umschicht-Schwelle wird nur noch für die eingezahlte Rate übersprungen (vorher bei jedem Kursrückgang).
- IBKR: Positionen behalten den Namen aus den Einstellungen (z. B. `SAP` statt `SAP.DE`) – sonst Doppelkauf möglich.
- Kraken: unbekannte Guthaben (Gebühren-Gutschriften, andere Währungen) blenden keine Positionen mehr aus;
  Gateway-Fehler (5xx) beim Auftrag werden geprüft statt als „abgelehnt“ gewertet (kein Doppelauftrag).
- Vergleichsdepots: thread-sicher; ein nicht fortsetzbares Vergleichsdepot beginnt neu statt dauerhaft zu fehlen.
- Kommandozeile/Autostart setzt unterbrochene Testläufe fort; Strg+C unterbricht statt zu beenden.
- Steuer-Schätzung berücksichtigt Verlustvorträge auch im Januar; Dividenden werden nicht mehr als „Verkauf“ gemeldet.
- Doku: Turbo-Gegenprobe ohne Boom-Jahr ergänzt (2022–2026: 11,7 % gegenüber 8,1 % beim Halten); falsch beschriftete
  Teilzeiträume der Messung korrigiert („2022–26“ begann tatsächlich 2021).

## 1.5.0 – 02.12.2026
- **Neue Risikostufe „Turbo (max. Rendite)“:** gestreuter Korb (Welt, Schwellenländer, Nasdaq-100, Gold, Anleihen, Bitcoin, Ether), Supertrend je Wert, Hebel 2x nur im Aufwärtstrend, Gewinnsicherung 30 %. Gemessen 2018–2026: 32,8 % pro Jahr bei −30 % größtem Einbruch (Halten desselben Korbs: 16,7 %, −40 %); +20 % innerhalb von 3 Monaten in rund einem Drittel der Zeiträume erreicht. Keine Garantie.
- **Bekannte Strategien:** Dual Momentum, Accelerating Momentum, Turtle, MACD+Trendfilter, Connors RSI(2), Supertrend, Time-Series Momentum, gehebelter Trend.
- Messung über 10–17 Märkte und Zeiträume inkl. Gegenproben in Teilzeiträumen und Monte-Carlo-Simulation (README Abschnitt 2d).
- **Fehler behoben:** Wartende Aufträge zur Xetra-Eröffnung gingen verloren, solange Yahoo noch den Vortageskurs lieferte – sie warten jetzt auf einen aktuellen Kurs.
- IBKR/Alpaca: klare Meldung, wenn Krypto-Werte ausgewählt sind (dort nicht handelbar).

## 1.4.0 – 02.12.2026
Die ausgewählten Zusatzfunktionen (docs/ZUSATZFUNKTIONEN.md):
- **PIN für echtes Geld** (Echtgeld-Start, Broker verbinden/ändern, Sperren und Not-Aus aufheben; auch Kommandozeile).
- **Steuer-Rechner:** Abgeltungsteuer, Soli, Kirchensteuer, Sparerpauschbetrag, FIFO, Verlusttöpfe, Teilfreistellung, Verlustvortrag, Krypto-/Gold-Haltefrist. Anzeige in Übersicht und Berichten.
- **Sparplan:** monatlich virtuell einzahlen bzw. Broker-Budget erhöhen; gebührenbewusstes Nachkaufen.
- **Mehr Anlageklassen:** Dividenden-ETF, ESG, Immobilien/REITs, Rohstoffe, Nasdaq-100.
- **Eigene Werte per Suche** (Name → Symbol, Euro-Börsen bevorzugt).
- **KI-Kandidat Gradient Boosting** (`gbm_trend`, Autopilot-Parameter `ml`). Gemessen schwächer als Halten, daher nicht voreingestellt.
- **Handy-Benachrichtigung** über ntfy oder Telegram.
- **Wochen- und Monatsberichte** als HTML mit Grafik und Monatsrenditen (druckbar als PDF).
- **Symbol im Infobereich** (Windows) mit Pause/Not-Aus.
- **Vergleichsdepots:** mehrere Risikostufen parallel mit echten Kursen, Ansicht „Vergleich“.
- **Xetra-Echtzeitkurse über IBKR** (eigene Kursquelle).
- **Kraken** für Krypto mit echtem Geld (offizielle REST-API).
- **Update-Prüfung** über GitHub-Releases; Release-Workflow hängt Setup/ZIP/Prüfsummen an veröffentlichte Releases.

Außerdem:
- Testläufe werden nach dem Schließen von TRAID fortgesetzt statt neu begonnen (auch Läufe aus 1.3).
- Fehler behoben: IBKR bekam Yahoo-Symbole (`EUNL.DE`) statt IBKR-Symbolen (`EUNL` an `IBIS`/`IBIS2`).
- Selbsttest der EXE prüft die Zusatzfunktionen mit.

## 1.3.1 – 01.12.2026
- Dividenden (Ex-Tag) und Aktiensplits im Testbetrieb.
  - Split: Stückzahl und Einstand anpassen, Kurshistorie neu laden – kein Panikverkauf.
  - Fortsetzen nach Absturz rechnet beides nach.
- Budget-Deckel: Das Ergebnis von TRAID wird je Broker und Konto-Art dauerhaft gespeichert. Anzeige und Zurücksetzen im Broker-Dialog.
- Windows-Build: aktuelle GitHub-Bausteine (checkout v5, setup-python v6).
- Liste möglicher Zusatzfunktionen: docs/ZUSATZFUNKTIONEN.md.

## 1.3.0 – 01.12.2026
- Autopilot: Kandidat „Bargeld“ entfernt. Gemessen auf 12 Märkten 2000–2026: mehr Rendite, kleinere Einbrüche, höhere Sharpe.
- Neu: Gewinnsicherung (TIPP, Verlust max. 30 % oder 20 % vom Jahreshoch) als Auswahl in Assistent und Einstellungen.
- Neu: Strategien „Trend gestuft“ (1/3/6/12 Monate, gestufte Investitionsquote) und „Mischung“ (Halten + Trend + Rotation).
- Neu: Guthabenzins auf Cash im Testbetrieb.
- Fehler behoben: Budget-Deckel berücksichtigt jetzt auch realisierte Verluste (eigenes Unterkonto).
- Messwerkzeug über 12 Märkte; Ergebnisse in der README.

## 1.2.0 – 01.12.2026
- **Echtzeittest:** Testbetrieb mit virtuellem Geld und echten Live-Kursen. Beliebige Beträge ab 0,01 € (Bruchteile bis 1e-8). Virtuell nachlegen oder abheben.
- **Risiko zum Ankreuzen:** Anlageklassen von Geldmarkt bis Krypto, plus Short, Hebel und kurzfristige Strategien. Schnellwahl, Gesamtrisiko-Anzeige und gemessene Werte 2018–2026.
- **Lernprotokolle:**
  - Tagesbericht: Was ist passiert, was lief schief (mit Tipps), was lief gut, was lernt TRAID
  - Lernjournal mit wiederkehrenden Problemen, Ausführungsqualität je Order
  - Diagnosepaket
- **Autopilot lernt aus eigenen Wechseln:** Die Wechsel-Schwelle passt sich an die Trefferquote an.
- **Echtes Geld vorbereitet:**
  - Dialog „Broker verbinden“ mit Verbindungstest ohne Aufträge
  - Budget-Deckel (Pflicht bei Echtgeld)
  - ib_async und keyring im Paket
- **Dauerbetrieb:**
  - nur neue Kerzen abrufen (20-mal schneller)
  - Speicher begrenzt, Langzeittest mit 3.000 Takten
  - Schema-Migration mit automatischer Sicherung
- **EXE:**
  - automatischer Windows-Build bei GitHub (Tests, PyInstaller, Selbsttest der EXE, Installer, Prüfsummen)
  - neuer Befehl `traid selftest`

## 1.1.0 – 01.12.2026
- **Autopilot (reiner Auto-Modus):** wählt Strategie, Aufteilung und Zeitpunkt selbst. Schatten-Depots mit monatlicher walk-forward-Auswahl, Risikoprofile, Anlagekörbe (Welt-Portfolio, klassisch, Aktien, USA, eigene).
- Neue Strategien: Trendfilter mit Risikosteuerung, Momentum-Rotation. Portfolio-Gewichte je Wert.
- Live-Markt mit echten Yahoo-Kursen geprüft:
  - abgeschlossene Kerzen nach Datenstand der Quelle (Xetra ~15 Min. verzögert)
  - Signale außerhalb der Handelszeit werden zur Eröffnung ausgeführt
  - Startaufstellung
  - Ausfall einzelner Symbole stoppt nicht mehr den ganzen Lauf
- Einfache Oberfläche:
  - Übersicht in Alltagssprache mit Schatten-Depot-Vergleich
  - Charts mit Kauf-/Verkaufsmarkern und 200-Tage-Linie
  - Einrichtungsassistent
  - Hinweisfenster
  - einfache und Expertenansicht
- `traid autopilot` (ohne Fenster) und `scripts/autostart_windows.ps1` für den Start bei der Anmeldung.
- Forschung mit echten Tageskursen 2000–2026 (README, Abschnitt 2b).

## 1.0.0 – 01.12.2026
- Erste Version: Backtest, Simulation mit Live-Kursen, Broker-Papier (Alpaca, IBKR) und Echtgeld.
- Long, Short, Hebel (Margin) mit Sollzinsen/Leihgebühr und Margin Call im Simulator.
- Daytrading (Glattstellen vor Handelsschluss), Swing und Halten.
- Strategien: Trend, Rückkehr zum Mittel, Ausbruch, RSI, logistische Regression, Kaufen & Halten, Bargeld, nur manuell.
- Risikogrenzen: Hebel, Positionsgröße, Orderwert, Tagesverlust, Drawdown, Orders/Tag, Kursalter, PDT.
- Not-Aus (Knopf, Datei `STOP`), Wiederaufnahme eines Simulationslaufs nach Absturz.
- SQLite-Kassenbuch mit atomaren, idempotenten Buchungen, tägliches Backup, CSV-Export.
- Windows-Oberfläche (Tkinter) in Hell/Dunkel, Kommandozeile, PyInstaller-/Inno-Setup-Build.
