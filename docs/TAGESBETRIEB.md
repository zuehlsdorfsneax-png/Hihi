# Tagesbetrieb – TRAID ohne PC, ohne Kreditkarte, ohne VPN

Stand 04.12.2026, Version 3.2.0.

Der Tagesbetrieb ist für alle, die **nichts bezahlen**, **keine Kreditkarte hinterlegen** und **keine VPN-App**
installieren wollen. TRAID läuft dabei in einem **privaten GitHub-Projekt**. Es wacht mehrmals am Tag kurz auf,
handelt im Simulator und schläft wieder. Den Stand siehst du in der GitHub-App auf dem Handy, Nachrichten kommen
über die App ntfy.

| | Tagesbetrieb (GitHub) | Server (z. B. Google Cloud) | PC bleibt an |
|---|---|---|---|
| Kosten | 0 € | 0 € im Free Tier | Strom |
| Kreditkarte | **nein** | ja (zur Bestätigung) | nein |
| VPN-App (Tailscale) | **nein** | für die Handy-Seite | nein |
| Wie oft handelt TRAID? | 3× am Tag (werktags), 1× am Wochenende | laufend | laufend |
| Handy | GitHub-App + ntfy | Handy-Seite + ntfy | Handy-Seite + ntfy |
| Echtes Geld | **nie** | ja, mit ECHTGELD-Bestätigung | ja |

## Was passiert genau?

**Läufe:** Ein Zeitplan im privaten Projekt (`.github/workflows/traid.yml`) startet TRAID dreimal:
- nachts nach dem Krypto-Tagesschluss
- werktags vormittags nach Börsenstart (Xetra)
- werktags abends nach Börsenschluss

**Ein Lauf** (etwa 1–3 Minuten):
1. TRAID-Version holen (die neueste, oder fest eingestellt).
2. Depot aus dem Zweig `depot` laden. Das Kassenbuch wird dabei geprüft, wie beim Neustart am PC.
3. Einen Befehl vom Handy anwenden, falls einer da ist.
4. Kurse holen und einen Handelsschritt machen (`python -m traid --konto … tick`).
5. Depot speichern. Der Zweig `depot` enthält immer nur den neuesten Stand. Dazu kommt eine Sicherung für 5 Tage
   unter *Artifacts*.
6. Den Stand in das Thema **„TRAID bedienen“** schreiben (Reiter *Issues*), auf den Befehl antworten und
   Handy-Nachrichten schicken. Dieselbe Warnung kommt höchstens einmal in 20 Stunden.

**Handeln:** Die Tagesstrategien von TRAID, also auch Clever 3.0, entscheiden ohnehin nur einmal am Tag, an der
neuen Tageskerze. Der Ablauf ist derselbe wie beim Neustart am PC:
- Aufträge vom Abend führt TRAID am nächsten Vormittag zur Börsenöffnung aus.
- Krypto handelt es sofort.

**Der Unterschied zum Dauerbetrieb:**
- Zwischen den Läufen sieht TRAID nichts. Ein Kurssturz mittags wird erst beim nächsten Lauf bemerkt, Stopps
  greifen also später.
- GitHub startet geplante Läufe bei hoher Last manchmal verspätet.

## Einrichten

**Am einfachsten:** Claude im TRAID-Projekt bitten, das private Projekt „traid-depot“ anzulegen. Dafür braucht es
deine ausdrückliche Zustimmung, weil es in deinem GitHub-Konto entsteht.

**Von Hand, im Browser (ca. 5 Minuten):**

1. **Projekt anlegen:** Auf github.com oben rechts **+** → *New repository* tippen.
   - Name: `traid-depot`
   - **Private** auswählen (wichtig, dein Depot liegt darin)
   - *Create repository* tippen
2. **Zeitplan einfügen:** *Add file* → *Create new file* tippen.
   - Name: `.github/workflows/traid.yml`
   - Inhalt: alles aus [vorlagen/tagesbetrieb/.github/workflows/traid.yml](../vorlagen/tagesbetrieb/.github/workflows/traid.yml)
     hineinkopieren
   - Oben im Abschnitt `env:` kannst du Name, Stufe (Standard `clever`) und Startgeld (Standard 10.000 €) ändern.
   - Mit *Commit changes* speichern.
3. **Optional, Anleitung im Projekt:** [vorlagen/tagesbetrieb/README.md](../vorlagen/tagesbetrieb/README.md) als
   `README.md` anlegen.
4. **Optional, Depot vom PC übernehmen:**
   - Am PC in TRAID *Konto … → Für den Server exportieren* wählen.
   - Die Datei im Projekt mit *Add file → Upload files* als **`konto.zip`** hochladen.
   - Das muss vor dem ersten Lauf passieren. Ohne `konto.zip` legt TRAID ein neues Depot an.
5. **Erster Lauf:** Reiter *Actions* → links *TRAID* → *Run workflow* → *Run workflow* tippen. Nach 2–3 Minuten
   steht unter *Issues* das Thema **„TRAID bedienen“** mit dem Stand.
6. **Handy:**
   - **GitHub-App:** installieren und anmelden. Im Projekt *traid-depot* → *Issues* → *TRAID bedienen* das Thema
     abonnieren.
   - **ntfy-App:** installieren und das Thema abonnieren, das im Stand unter „Handy-Nachrichten“ steht.

## Bedienen vom Handy

Im Thema **„TRAID bedienen“** einen Kommentar mit einem Wort schreiben:

| Wort | Wirkung |
|---|---|
| `pause` | Autopilot anhalten. Bestand bleibt, Kurse werden weiter verfolgt. |
| `weiter` | Autopilot fortsetzen |
| `stumm` / `laut` | Handy-Nachrichten aus / an |
| `jetzt` | sofort einen Lauf machen |

So funktioniert es:
- TRAID setzt sofort 👀 unter deinen Kommentar.
- Nach etwa 1–2 Minuten antwortet es mit dem neuen Stand.
- Nur Kommentare des Projekt-Besitzers zählen.
- Das Wort kommt als Text an und wird nie als Befehl auf dem Rechner ausgeführt.

## Ehrlich: Grenzen und Regeln

- **GitHub-Regeln:** GitHub erlaubt Actions für das Bauen, Testen, Ausliefern und Veröffentlichen von Software. Andere
  Nutzung auf GitHubs Rechnern ist laut den Bedingungen nicht vorgesehen
  ([GitHub-Bedingungen für Zusatzprodukte, Abschnitt Actions](https://docs.github.com/en/site-policy/github-terms/github-terms-for-additional-products-and-features)).
  - Der Tagesbetrieb ist ein **Vorwärtstest von TRAID im Simulator**: wenige kurze Läufe am Tag, kein Dauerserver,
    kein Echtgeld. Das passt zu „Software testen“ deutlich besser als ein Dauerserver. Eine ausdrückliche
    Erlaubnis von GitHub gibt es dafür aber nicht.
  - Im schlimmsten Fall schränkt GitHub Actions in diesem Projekt ein. Dein Depot geht dabei nicht verloren, es
    liegt im Zweig `depot` und lässt sich als `konto.zip` (Sicherung) am PC weiterführen.
- **Freie Minuten:** Bei GitHub Free hat ein privates Projekt 2.000 Actions-Minuten pro Monat
  ([GitHub-Abrechnung für Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions)).
  - TRAID braucht etwa 75 Läufe zu je 2–3 Minuten, also rund 150–250 Minuten.
  - Das Ausgabenlimit steht bei GitHub standardmäßig auf 0 $. Ist das Kontingent aufgebraucht, laufen die Pläne
    erst im nächsten Monat weiter; es entstehen keine Kosten.
- **Nur Simulation:** Für echtes Geld gibt es TRAID am PC oder auf einem eigenen Server ([SERVER.md](SERVER.md)),
  mit ECHTGELD-Bestätigung, PIN und Budget-Deckel. `tick` lehnt Echtgeld-Konten ab.
- **Gewinn ist nicht garantiert.** Alle Zahlen zu den Stufen stammen aus der Vergangenheit.

## Für Fortgeschrittene

- **Kommandozeile:** `python -m traid --konto konto-1 tick [--aktion pause|weiter|stumm|laut|jetzt]
  [--status STATUS.md] [--antwort antwort.md] [--github]`
  - Ohne `--aktion` gilt die Umgebungsvariable `TRAID_AKTION`.
  - Zustand des Tagesbetriebs (Pause, gesendete Nachrichten): `tagesbetrieb.json` im Kontoordner.
- **Eigener Zeitplan:** die `cron`-Zeilen ändern (Zeiten in UTC). Mehr Läufe kosten mehr Minuten.
- **Feste Version:** `TRAID_VERSION: v3.2.0` statt `latest`.
- **Neues Depot:** den Zweig `depot` löschen.
