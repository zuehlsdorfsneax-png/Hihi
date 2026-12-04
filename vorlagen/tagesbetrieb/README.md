# TRAID-Depot (Tagesbetrieb)

Hier läuft TRAID ohne eingeschalteten PC, kostenlos und ohne VPN. Es handelt nur mit **virtuellem Geld**
(Simulation).

## Wo sehe ich den Stand?

Oben im Reiter **Issues** liegt das Thema **„TRAID bedienen“**. Der erste Beitrag darin ist immer der aktuelle
Stand:
- Depotwert
- Bestand
- letzte Käufe und Verkäufe

Auf dem Handy geht das mit der kostenlosen **GitHub-App**: Projekt öffnen → *Issues* → *TRAID bedienen*.
Tipp: Oben rechts auf *Abonnieren* tippen, dann meldet die App jede Antwort.

## Wie bediene ich TRAID vom Handy?

Im Thema **„TRAID bedienen“** einen Kommentar mit einem Wort schreiben. Nach etwa 1–2 Minuten kommt die Antwort.

| Wort | Wirkung |
|---|---|
| `pause` | Autopilot anhalten. Der Bestand bleibt. |
| `weiter` | Autopilot fortsetzen |
| `stumm` / `laut` | Handy-Nachrichten aus / an |
| `jetzt` | sofort einen Lauf machen und den Stand aktualisieren |

Das geht auch ohne Kommentar: Reiter *Actions* → *TRAID* → *Run workflow*, Befehl auswählen.

## Nachrichten aufs Handy

1. Die kostenlose App **ntfy** installieren.
2. Das Thema abonnieren, das im Stand unter „Handy-Nachrichten“ steht, z. B. `traid-1a2b3c…`.

Danach meldet TRAID Käufe, Verkäufe, Warnungen und den Tagesbericht.

## Wann arbeitet TRAID?

TRAID wacht mehrmals am Tag kurz auf:
- nachts nach dem Krypto-Tagesschluss
- vormittags nach Börsenstart (Xetra)
- abends nach Börsenschluss

Bei jedem Lauf holt TRAID Kurse, handelt im Simulator und speichert das Depot. Zwischen den Läufen schläft es.

Wichtig dazu:
- TRAID reagiert also nur zu diesen Zeiten. Ein starker Kurssturz mitten am Tag wird erst beim nächsten Lauf
  bemerkt.
- GitHub startet geplante Läufe manchmal etwas später.
- Gewinn ist nicht garantiert.

## Wo liegt mein Depot?

Im Zweig **`depot`** dieses Projekts, mit Kassenbuch, Einstellungen und Tagesberichten unter `konten/…/reports`.
Jeder Lauf ersetzt ihn durch den neuen Stand. Zusätzlich gibt es 5 Tage lang Sicherungen unter
*Actions* → Lauf → *Artifacts*.

- **Vom PC übernehmen:** Bevor der erste Lauf startet, die Datei aus TRAID am PC (*Konto … → Für den Server
  exportieren*) als `konto.zip` in dieses Projekt hochladen.
- **Neu anfangen:** den Zweig `depot` löschen. Der nächste Lauf legt ein neues Depot an, mit Name, Stufe und
  Startgeld wie in `.github/workflows/traid.yml`.

## Gut zu wissen

- **Privat halten:** Das Projekt muss privat bleiben, denn dein Depot liegt darin.
- **Kosten:** GitHub Free enthält für private Projekte 2.000 Actions-Minuten pro Monat. TRAID braucht etwa
  150–250 davon.
- **Nur Simulation:** Echtes Geld läuft hier nie. Dafür gibt es TRAID am PC oder auf einem eigenen Server, mit
  ECHTGELD-Bestätigung, PIN und Budget-Deckel.
- **Anleitung:** https://github.com/zuehlsdorfsneax-png/Hihi/blob/HEAD/docs/TAGESBETRIEB.md
