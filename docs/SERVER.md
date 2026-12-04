# TRAID rund um die Uhr – auch wenn dein PC aus ist

Krypto wird auch nachts und am Wochenende gehandelt. Damit TRAID weiterarbeitet, während dein PC aus ist, läuft es
auf einem kleinen Server im Internet. Die **Handy-Seite** (Mini-Übersicht, Autopilot anhalten, Benachrichtigungen
an/aus) und die **Benachrichtigungen** (ntfy, Telegram, E-Mail) kommen dann vom Server. Der PC wird dafür nicht
gebraucht.

| Weg | Kosten | Aufwand | Hinweis |
|---|---|---|---|
| **0: Tagesbetrieb in einem privaten GitHub-Projekt** | 0 €, **ohne Kreditkarte, ohne VPN** | ca. 5 Minuten | kein Dauerbetrieb: TRAID handelt 3× am Tag, nur Simulation – Anleitung [TAGESBETRIEB.md](TAGESBETRIEB.md) |
| **A: Google Cloud e2-micro** (empfohlen) | 0 € im Rahmen des Free Tier | ca. 30 Minuten | Rechenzentrum in den USA, 1 GB Speicher reicht (TRAID braucht ca. 180 MB) |
| B: Oracle Cloud „Always Free“ | 0 € | ca. 45 Minuten | stärker, aber Oracle kann „untätige“ Server zurückfordern und löschen |
| C: Mini-PC / Raspberry Pi zu Hause | einmalig ca. 50–80 € + Strom | ca. 30 Minuten | läuft, solange Strom und Internet zu Hause da sind |
| D: Mietserver in der EU (Hetzner, netcup …) | ca. 4–6 € im Monat | ca. 30 Minuten | am zuverlässigsten |
| PC bleibt an | Strom | keiner | siehe ganz unten |

Alle Wege nutzen dasselbe Einrichtungs-Skript (`scripts/server_setup.sh`, Debian 12 oder Ubuntu 24.04).

**Wichtig:**
- Ein Konto läuft **entweder** am PC **oder** auf dem Server, nie an beiden. Sonst laufen zwei Depots auseinander. Bei echtem Geld würden beide handeln, und Kraken lehnt Abfragen ab („Invalid nonce“).
- Beim Export bietet TRAID an, den Autopiloten am PC anzuhalten.

---

## Am schnellsten: Google Cloud mit einem einzigen Befehl

Du machst nur das, was niemand anderes für dich machen darf: das Konto bei Google anlegen. Den Rest erledigt ein Befehl.

1. **Google-Cloud-Konto anlegen:** Auf **cloud.google.com** oben *Kostenlos starten* wählen und anmelden. Für die Bestätigung braucht Google eine Kreditkarte.
   - Danach *Menü → Abrechnung → Budgets und Benachrichtigungen*: ein Budget von **1 €** mit E-Mail-Warnung anlegen. Das ist eine Sicherheitsleine.
2. **Cloud Shell öffnen:** Oben rechts in der Google-Cloud-Seite auf das Symbol **>_** („Cloud Shell aktivieren“) klicken. Unten öffnet sich ein Terminal im Browser.
3. **Diesen einen Befehl einfügen** und Enter drücken:

   ```bash
   curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/gcloud_create.sh | bash
   ```

   **Der Befehl richtet von selbst ein:**
   - einen kostenlosen e2-micro-Server (us-central1, Debian 12, 30 GB Standard-Festplatte)
   - TRAID in der neuesten Version
   - das Konto „Mein Depot“ (Clever, 10.000 € virtuell) mit Dauerbetrieb, auch nach jedem Neustart des Servers
   - Handy-Nachrichten über ntfy

   **Am Ende zeigt er:**
   - das **ntfy-Thema**: in der kostenlosen App „ntfy“ unter *+* eintragen, dann kommen Käufe, Verkäufe und Warnungen aufs Handy
   - einen **Tailscale-Link**: im Browser öffnen und anmelden, auf dem Handy die App „Tailscale“ mit demselben Konto anmelden
   - die **Adresse der Handy-Seite** (die Zeile mit `100.…`): auf dem Handy öffnen, iPhone: *Teilen → Zum Home-Bildschirm*

   Fragt Google beim ersten Mal nach einer SSH-Passphrase, einfach zweimal Enter drücken.
4. **Eigenes Depot vom PC statt „Mein Depot“** (optional):
   1. Am PC in TRAID *Konto … → Für den Server exportieren* wählen.
   2. In der Cloud Shell *⋮ → Hochladen* wählen und die Datei hochladen.
   3. Diese Befehle einfügen:

      ```bash
      gcloud compute scp konto-1.zip traid:/tmp/ --zone us-central1-a
      ```

      ```bash
      gcloud compute ssh traid --zone us-central1-a --command "sudo chmod 644 /tmp/konto-1.zip && sudo systemctl stop traid@konto-1; sudo -u traid /home/traid/traid/.venv/bin/python -m traid konto-import /tmp/konto-1.zip --ersetzen && sudo systemctl start traid@konto-1"
      ```

**Ohne Cloud Shell, Schritt für Schritt:** siehe Weg A unten.

## Weg A: Google Cloud e2-micro (kostenlos)

Google bietet dauerhaft kostenlos **eine e2-micro-Maschine** in den Regionen `us-west1`, `us-central1` oder `us-east1`, dazu 30 GB Standard-Festplatte (Stand Dezember 2026, Quelle unten). Für die Anmeldung verlangt Google eine Kreditkarte zur Bestätigung. Solange du im Rahmen bleibst, kostet es nichts.

1. **Konto:** Auf cloud.google.com anmelden und ein Projekt anlegen.
   - *Abrechnung → Budgets und Benachrichtigungen*: ein Budget von 1 € mit E-Mail-Warnung anlegen. Das ist eine Sicherheitsleine, falls aus Versehen etwas Kostenpflichtiges läuft.
2. **Server anlegen:** *Compute Engine → VM-Instanzen → Instanz erstellen*
   - Region: `us-central1` (oder `us-west1` / `us-east1`)
   - Maschinentyp: **e2-micro**
   - Bootlaufwerk: **Debian 12**, Typ **„Nichtflüchtiger Standardspeicher“ (Standard persistent disk)**, 30 GB. Der vorgeschlagene Typ „Ausgeglichen (Balanced)“ ist **nicht** kostenlos.
   - Firewall: **keine** Häkchen bei HTTP/HTTPS nötig (die Handy-Seite läuft über Tailscale, siehe Schritt 6).
3. **Anmelden:** in der Liste bei der neuen Instanz auf **SSH** klicken. Es öffnet sich ein Fenster im Browser.
4. **TRAID einrichten** (im SSH-Fenster):

   ```bash
   curl -fsSL https://raw.githubusercontent.com/zuehlsdorfsneax-png/Hihi/HEAD/scripts/server_setup.sh -o setup.sh
   ```

   ```bash
   sudo bash setup.sh
   ```

   Das Skript holt die neueste TRAID-Version und prüft sie mit dem Selbsttest. Außerdem legt es den Dienst
   `traid@<konto>` an, der nach jedem Neustart des Servers von selbst weiterläuft, und bei 1 GB Speicher eine
   Auslagerungsdatei.
5. **Konto auf den Server bringen** – eine der beiden Möglichkeiten:
   - **Neu anlegen** (einfach):

     ```bash
     sudo -u traid /home/traid/traid/.venv/bin/python -m traid konto-neu "Mein Depot" --stufe clever --geld 10000
     ```

   - **Vom PC übernehmen:**
     1. Am PC in TRAID *Konto … → Für den Server exportieren* wählen. Das ergibt z. B. `konto-1.zip` mit Einstellungen und Kassenbuch, ohne Schlüssel.
     2. Im SSH-Fenster oben rechts auf das Zahnrad und dann *Datei hochladen* klicken.
     3. Danach für TRAID lesbar ablegen und importieren:

        ```bash
        sudo install -m 644 ~/konto-1.zip /tmp/konto-1.zip
        ```

        ```bash
        sudo -u traid /home/traid/traid/.venv/bin/python -m traid konto-import /tmp/konto-1.zip
        ```

   Die Kennung (`konto-1` …) zeigt `sudo -u traid /home/traid/traid/.venv/bin/python -m traid konten`.
6. **Starten:**

   ```bash
   sudo systemctl enable --now traid@konto-1
   ```

   Zuschauen mit `journalctl -u traid@konto-1 -f` (Strg+C beendet nur das Zuschauen, nicht TRAID).
7. **Handy-Seite über Tailscale** (kostenlos für Privatleute, keine offenen Ports, verschlüsselt):
   1. Auf dem Server:

      ```bash
      curl -fsSL https://tailscale.com/install.sh | sh
      ```

      ```bash
      sudo tailscale up
      ```

      Den angezeigten Link öffnen und mit deinem Konto (z. B. Google oder Apple) anmelden.
   2. Auf dem Handy die App **Tailscale** installieren und mit **demselben** Konto anmelden.
   3. Adresse anzeigen lassen:

      ```bash
      sudo -u traid /home/traid/traid/.venv/bin/python -m traid --konto konto-1 handy-adresse
      ```

      Die Zeile mit `100.…` ist die Tailscale-Adresse. Auf dem Handy öffnen und auf dem iPhone *Teilen → Zum Home-Bildschirm* wählen: Dann sieht die Seite wie eine App aus.
   - *Ohne Tailscale-App auf dem Handy:* Tailscale „Funnel“ macht die Seite mit festem HTTPS-Namen öffentlich erreichbar (`sudo tailscale funnel --bg 8765`; vorher im Tailscale-Admin unter *Access controls* Funnel erlauben). Dann schützt nur noch der Zugangscode in der Adresse. Diese Adresse also nicht weitergeben.
8. **Benachrichtigungen:**
   - **ntfy** funktioniert sofort, das Thema steht in den Einstellungen des Kontos.
   - **Telegram und E-Mail** brauchen ihr Geheimnis auf dem Server. Datei bearbeiten mit `sudo nano /etc/traid.env`, dann `sudo systemctl restart traid@konto-1`:

     ```
     TELEGRAM_BOT_TOKEN=…
     EMAIL_PASSWORD=…
     ```

## Weg B: Oracle Cloud „Always Free“

- **Leistung:** Oracle gibt dauerhaft bis zu 4 Arm-Kerne und 24 GB Speicher frei (Quelle unten). Das ist viel mehr als nötig.
- **Server anlegen:** *Compute → Instances → Create* wählen, Bild **Ubuntu 24.04**, Form **VM.Standard.A1.Flex** (z. B. 1 Kern, 6 GB). Danach mit SSH anmelden und ab Schritt 4 wie bei Weg A weitermachen.
- **Haken:** Laut Oracle-Dokumentation können kostenlose Server als „untätig“ gelten und zurückgefordert werden, wenn sie über 7 Tage sehr wenig Rechenleistung, Netzwerk und (bei A1) Speicher nutzen. TRAID rechnet meist wenig. Deshalb:
  - regelmäßig eine Sicherung ziehen (`… -m traid --konto konto-1 konto-export --ziel ~/sicherung.zip` und herunterladen)
  - Oracles E-Mails im Blick behalten

## Weg C: Mini-PC oder Raspberry Pi zu Hause

- **Gerät:** Ein Raspberry Pi 4/5 (64 Bit, Raspberry Pi OS auf Debian-12-Basis) oder ein alter Laptop mit Debian 12 reicht.
- **Einrichtung:** genau wie Weg A ab Schritt 4, Handy-Zugriff ebenfalls über Tailscale.
- **Kosten:** Strom ca. 3–6 W, also wenige Euro im Jahr.

## Weg D: Mietserver in der EU

- **Server:** Jeder kleine Server mit Debian 12 oder Ubuntu 24.04 (Hetzner, netcup, IONOS …).
- **Einrichtung:** ab Schritt 4 wie bei Weg A.
- **Vorteil bei echtem Geld:** Der Server hat eine feste IP. Den Kraken-Schlüssel darauf beschränken (*Kraken → API → Schlüssel bearbeiten → IP-Sperre*).

---

## Echtes Geld auf dem Server

1. **Schlüssel hinterlegen:** `sudo nano /etc/traid.env` öffnen und eintragen. Die Datei ist nur für root lesbar und **nie** im Programmordner:

   ```
   KRAKEN_KEY=dein-api-key
   KRAKEN_SECRET=dein-private-key
   TRAID_PIN=deine-pin
   ```

   Den Kraken-Schlüssel **ohne** Auszahlungsrecht anlegen.
2. **Dienst für dieses Konto bewusst auf echtes Geld umstellen:** `sudo systemctl edit traid@konto-3` öffnen und eintragen:

   ```ini
   [Service]
   ExecStart=
   ExecStart=/home/traid/traid/.venv/bin/python -m traid --konto %i autopilot --web --mode live --confirm-live ECHTGELD
   ```

3. **Budget-Deckel und Höchstbetrag je Auftrag** gelten wie am PC. Über die Handy-Seite lässt sich echtes Geld **nur anhalten, nie starten**.

## Im Alltag

| Was | Befehl |
|---|---|
| Läuft TRAID? | `systemctl status traid@konto-1` |
| Protokoll live | `journalctl -u traid@konto-1 -f` |
| Anhalten / starten | `sudo systemctl stop traid@konto-1` / `sudo systemctl start traid@konto-1` |
| Handy-Adresse | `sudo -u traid /home/traid/traid/.venv/bin/python -m traid --konto konto-1 handy-adresse` |
| Neue TRAID-Version | `sudo bash setup.sh update` (startet laufende Konten neu, Depots laufen weiter) |
| Sicherung herunterladen | `sudo -u traid … -m traid --konto konto-1 konto-export --ziel /tmp/konto-1.zip`, dann im SSH-Fenster *Datei herunterladen* |
| Not-Aus | `sudo -u traid touch /home/traid/.local/share/traid/STOP` (alle Konten) |

Datenordner auf dem Server: `/home/traid/.local/share/traid/konten/<Kennung>/` mit Einstellungen, Kassenbuch, Berichten und täglichen Sicherungen. Bei einem Neustart des Servers beendet sich TRAID sauber und macht danach von selbst weiter.

**Ehrlich:**
- Kostenlose Angebote können sich ändern. Vor dem Anlegen deshalb die aktuellen Bedingungen lesen (Links unten).
- Yahoo-Kurse kommen auf Cloud-Servern manchmal verzögert oder zeitweise nicht. TRAID pausiert dann und macht von selbst weiter.
- Gewinn ist nie garantiert.

---

## Wenn der PC doch an bleibt

- **Ruhezustand:** TRAID verhindert ihn automatisch, solange ein Lauf aktiv ist (*Einstellungen → Mehr → Extras*). Der Bildschirm darf ausgehen.
- **Laptop:** *Energieoptionen → Zuklappen des Deckels → Nichts unternehmen* einstellen und am Netzteil lassen.
- **Neustart nach Windows-Updates:** *Aufgabenplanung → Einfache Aufgabe → Beim Anmelden → Programm* `TRAID.exe`.

## Quellen

- Google Cloud Free Tier (e2-micro, Regionen, Festplatte): [Google Cloud – kostenlose Funktionen](https://docs.cloud.google.com/free), [Compute Engine – Einstieg](https://cloud.google.com/free/docs/compute-getting-started)
- Oracle Always Free (Arm-Kontingent, Rückforderung untätiger Server): [Always Free Resources](https://docs.oracle.com/en-us/iaas/Content/FreeTier/resourceref.htm), [Oracle Free Tier](https://docs.oracle.com/iaas/Content/FreeTier/freetier.htm)
- Tailscale (kostenlos für Privatleute, Funnel): [Tailscale Funnel](https://tailscale.com/kb/1223/), [Preise](https://tailscale.com/pricing?plan=business)
