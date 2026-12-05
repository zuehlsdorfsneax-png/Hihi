---
tags: [architektur, handy, alarme, server]
---
# Alarme, Handy, Server, Tagesbetrieb

Zurück: [[start]] · Echtgeld-Grenzen: [[regeln/echtgeld]]

## Alarme (traid/alerts.py, 4.0)
Arten `KINDS`: `depot_unter depot_ueber tagesverlust kurs_unter kurs_ueber`; max. 20 (`MAX_ALERTS`);
`clean_alerts` prüft Eingaben; `AlertWatch(app_home()/"alarme.json").check(...)` meldet jeden Alarm nur einmal
(gemerkt in der Datei), Tagesverlust jeden Tag neu. Engine `_check_alerts` → Ereignis `warn/alert` „Alarm: …“
(Daten `kind: alert`) → Hinweis im Fenster, Windows-Hinweis, Handy. Feld `cfg.alerts` (nicht im Hash).

## Benachrichtigungen (traid/notify.py)
Kanäle: ntfy.sh (Thema, ohne Konto), Telegram-Bot, E-Mail (Passwort nur keyring). `Notifier.on_event` filtert nach
`notify.trades / problems / daily_report / paused`, `message_for(ev)` baut Titel/Text/Priorität/Tags.
Test-Knopf in den klassischen Einstellungen.

## Handy-Webseite im Heimnetz (traid/webapp.py)
Mini-Übersicht + Autopilot anhalten/fortsetzen + Benachrichtigungen an/aus; eigener Token (12 Zeichen), Adresse
über `python -m traid handy-adresse`. **Kein Echtgeld-Start.**

## Handy-Befehle über ntfy (traid/phone_ntfy.py) und Tagesbetrieb (traid/tick.py)
Befehle per Text: `pause/anhalten`, `weiter/fortsetzen`, `stumm`, `laut`, `jetzt`, `status`
(`tick.parse_action`). Tagesbetrieb `python -m traid tick`: lädt das Kontodepot, handelt einen Zyklus, schreibt
`STATUS.md`/Antwort, schickt Nachrichten ohne Dopplungen; nur Simulation. Vorlage für GitHub Actions:
`vorlagen/tagesbetrieb/` (`docs/TAGESBETRIEB.md`).

## Server-Betrieb (traid/server.py, `docs/SERVER.md`)
Dauerbetrieb ohne Oberfläche (z. B. Google-Cloud-Gratisserver), systemd `traid@<konto>`, Schlüssel in
`/etc/traid.env`; Konto-Umzug per `konto-export`/`konto-import`. Skripte in `scripts/` (`server_setup.sh`,
`gcloud_*.sh`, `echtgeld_einrichten.sh`). Echtgeld dort nur nach `echtgeld-pruefen`.
