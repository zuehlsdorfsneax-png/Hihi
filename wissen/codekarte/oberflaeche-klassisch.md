---
tags: [codekarte, generiert]
---
# Codekarte: Klassische Oberfläche (traid/ui, Tkinter)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `traid/ui/__init__.py` (0 Zeilen)

## `traid/ui/app.py` (1367 Zeilen)
TRAID-Hauptfenster (Tkinter/ttk).
- **class `LiveConfirmDialog`**(tk.Toplevel) – Z. 37: Ausdrückliche Bestätigung vor jedem Echtgeld-Start.
  - `__init__(app)` Z. 40
  - `_ok()` Z. 101
- **class `TraidApp`**(tk.Tk) – Z. 121
  - `__init__(controller, account, web)` Z. 134
  - `_build()` Z. 186
  - `_fit_to_screen()` Z. 266 – Startgröße nach Bildschirm (passt auch bei 125–150 % Windows-Skalierung), kleine Mindestgröße – jede Seite rollt, statt abgeschnitten zu werden.
  - `_on_resize(event)` Z. 275
  - `_want_dense()` Z. 285 – Kompakte Darstellung: per Einstellung oder automatisch bei kleinen Fenstern (Laptop 1366×768, 150 %).
  - `_apply_density(force)` Z. 294
  - `_set_compact(compact)` Z. 308 – Schmales Fenster: Seitenleiste nur mit Symbolen (Namen erscheinen beim Darüberfahren).
  - `_build_account_box(padx, gap)` Z. 329
  - `_refresh_account_box()` Z. 346
  - `_account_menu()` Z. 356
  - `switch_to_new_ui()` Z. 370 – Klassische Ansicht → neue Oberfläche (Version 4.0): Einstellung merken und neu anmelden.
  - `export_for_server()` Z. 379 – Konto als Datei für einen Server (docs/SERVER.md): dort läuft es rund um die Uhr, auch wenn der PC aus ist.
  - `open_other_account()` Z. 408
  - `logout()` Z. 415
  - `_remember_account(snap)` Z. 423 – Wert und plus/minus für die Kontenauswahl merken.
  - `_build_nav()` Z. 437
  - `toggle_expert()` Z. 456
  - `open_wizard(start_step)` Z. 468
  - `_when_stopped(then, tries)` Z. 484
  - `_run_wizard(start_step, reload_trade)` Z. 490
  - `open_connect()` Z. 510
  - `show(key)` Z. 522
  - `apply_theme(name)` Z. 537
  - `start_run(auto)` Z. 552
  - `_watch()` Z. 601 – Konto geöffnet: Bestand laden und Kurse verfolgen (pausiert, kein Handel).
  - `_start_account_trading()` Z. 607 – Autopilot starten: Kontolauf laden (falls noch nicht geschehen) und handeln lassen.
  - `stop_run()` Z. 622
  - `flatten_all()` Z. 633
  - `kill_switch()` Z. 639
  - `check_update(manual)` Z. 645
  - `_update_result(info, msg, manual)` Z. 654
  - `_handle_tray()` Z. 665
  - `_tick_clock()` Z. 704 – Uhr im Sekundentakt (unabhängig davon, wann zuletzt Kurse kamen).
  - `restart_web()` Z. 717 – Server passend zu den Einstellungen (neu) starten oder beenden. Gibt (ok, Adresse oder Fehler) zurück.
  - `_start_web_quietly()` Z. 737
  - `_web_command(cmd)` Z. 744 – Aus dem Server-Thread: nur prüfen und einreihen – ausgeführt wird im UI-Takt (_handle_web).
  - `_handle_web()` Z. 759
  - `_poll()` Z. 784
  - `_notify(ev)` Z. 840
  - `_toast(title, text, tone, seconds, replace)` Z. 855
  - `_web_window_alive()` Z. 867
  - `_web_loop()` Z. 871 – Befehle der neuen Oberfläche alle 100 ms ausführen; Fenster geschlossen → wie „Schließen“.
  - `_web_window_closed()` Z. 888
  - `_reopen_web_window()` Z. 895
  - `stop_file_exists()` Z. 908
  - `web_command(name, p)` Z. 911 – Befehl der neuen Oberfläche – läuft im Takt dieses Fensters (wie ein Knopfdruck).
  - `_reload_account(trade, tries)` Z. 1016
  - `switch_level(key, live_confirmed, saved)` Z. 1027 – Stufe wechseln, ohne alles zu verkaufen: speichern und das Depot mit derselben Kasse neu laden.
  - `switch_config(new_cfg, title, leaving, live_confirmed)` Z. 1044 – Neue Handelseinstellungen übernehmen, ohne alles zu verkaufen (Stufe oder eigene Häkchen, Version 4.2). ``new_cfg`` None = schon gespeichert. Läuft das Depot, wird es mit derselben Kasse neu geladen.
  - `set_expert(on)` Z. 1070
  - `_web_trade(p)` Z. 1076 – Handel von Hand aus der neuen Oberfläche. Echtes Geld: klassisches Fenster mit ECHTGELD-Rückfrage.
  - `_open_classic_trade(symbol, action, unit, value)` Z. 1110 – Echtes Geld: Handel-Seite der klassischen Ansicht vorausgefüllt öffnen – senden erst nach Rückfrage dort.
  - `_web_assets(p)` Z. 1123 – Häkchen „was der Autopilot kaufen darf“ übernehmen (wie Stufenwechsel: Bestand bleibt).
  - `_restart_after_level(trading, live_confirmed, tries)` Z. 1148 – Broker-Konto nach dem Stufenwechsel wieder anlaufen lassen – angehalten, wenn es vorher angehalten war.
  - `_settings_changed()` Z. 1157 – Nach geänderten Einstellungen: Ansichten und Kontenauswahl auf den neuen Stand bringen.
  - `open_level_switch(preselect)` Z. 1173 – Klassisches Fenster: Stufe mit Vorschau wählen (auch aus der neuen Oberfläche für Broker-Konten).
  - `web_level(key)` Z. 1206 – Stufe wechseln aus der neuen Oberfläche: Simulation direkt, Broker-Konten im klassischen Fenster (PIN, bei echtem Geld zusätzlich ECHTGELD-Bestätigung) – die neue Oberfläche startet nie selbst echtes Geld.
  - `_web_settings(p)` Z. 1217
  - `_on_close()` Z. 1247
  - `_quit()` Z. 1260
  - `_close_account()` Z. 1269
- `main(account_id, classic)` – Z. 1288: Start: Kontenauswahl (Anmelde-Fenster), dann das Hauptfenster des gewählten Kontos.
- `_info_box(title, text)` – Z. 1359

## `traid/ui/components.py` (563 Zeilen)
Bausteine für die aufgefrischte Oberfläche: Mini-Kurve, Kennzahl-Karte, Status-Pille und eine Werte-Tabelle mit Live-Kursen (Farbblitz bei Kursänderung).
- Konstanten: `COLUMNS` (Z. 223)
- **class `Sparkline`**(tk.Canvas) – Z. 14: Kleine Verlaufskurve ohne Achsen – mit Fläche darunter.
  - `__init__(parent, pal, width, height, bg_key)` Z. 17
  - `set_palette(pal)` Z. 24
  - `set(values)` Z. 29
  - `_draw()` Z. 39
- **class `StatCard`**(tk.Frame) – Z. 57: Kennzahl-Karte: kleine Beschriftung, große Zahl, Unterzeile (Windows-11-Karte: Fläche + feine Linie).
  - `__init__(parent, pal, title, accent_key, tip, value_size, flat)` Z. 60
  - `set(value, sub, tone)` Z. 81
  - `set_palette(pal)` Z. 85
- **class `Pill`**(tk.Label) – Z. 94: Kurzer Zusatz wie „Short“ oder „Hebel 1,5×“ – seit Version 3.6 als ruhiger Text auf der Fläche darunter (keine farbigen Kästchen mehr). Farbe nur, wo sie etwas bedeutet (Verlust, Warnung); sonst gedämpft.
  - `__init__(parent, pal, text, tone)` Z. 98
  - `_surface()` Z. 103
  - `set(text, tone)` Z. 114
  - `set_palette(pal)` Z. 119
- **class `TradeList`**(tk.Frame) – Z. 125: Letzte Käufe und Verkäufe: je Zeile ein schmaler Farbstrich (Kauf grün, Verkauf rot – die Bedeutung steht zusätzlich als Wort davor), Zeitpunkt, Name und rechtsbündig der Betrag. Ist die Liste schmal, wird der Name ge…
  - `__init__(parent, pal, empty_text, width, height)` Z. 131
  - `set_rows(rows)` Z. 141 – rows: (Zeitpunkt, Text, Betrag, Farbton, Details) – siehe texts.trade_rows.
  - `set_palette(pal)` Z. 150
  - `_build()` Z. 155
  - `_elide(label)` Z. 183 – Zu lange Namen mit „…“ kürzen statt mitten im Buchstaben abzuschneiden (der volle Text steht im Tooltip).
  - `_fit()` Z. 206 – Zeilen von oben einblenden, solange sie ganz hineinpassen; danach alle weiteren ausblenden.
- **class `HoldingsTable`**(tk.Frame) – Z. 227: Was TRAID gerade hält und wo die Kurse stehen – mit Farbblitz, wenn sich ein Kurs ändert.
  - `__init__(parent, pal, show_watch)` Z. 230
  - `_on_width(event)` Z. 247
  - `_apply_narrow()` Z. 255
  - `_header()` Z. 262
  - `set_palette(pal)` Z. 271
  - `update_rows(rows, currency)` Z. 280 – rows: symbol, name, qty, avg, price, day_pct, value, pnl, pct, share, chips [(text, tone)].
  - `_make_row(n, r)` Z. 302
  - `_fill(c, r, ccy)` Z. 332
  - `_draw_share(cv)` Z. 374 – Anteil am Depot: Zahl rechts, davor ein schmaler Balken – senkrecht mittig in der (zweizeiligen) Zeile und in der echten Zellbreite, damit die Prozentzahl nie abgeschnitten wird.
  - `_flash(label, tone, bg)` Z. 390
- **class `NavItem`**(tk.Frame) – Z. 401: Eintrag der Navigationsleiste wie unter Windows 11: Symbol + Text; die Auswahl zeigt eine hellere Fläche und einen kurzen Strich in der Akzentfarbe links. Mit Tab erreichbar, Enter/Leertaste öffnet.
  - `__init__(parent, pal, text, icon_name, command)` Z. 405
  - `configure_text(text)` Z. 426
  - `set_compact(compact)` Z. 429 – Schmales Fenster: nur das Symbol zeigen (Text als Tooltip) – wie die kompakte Navigation von Windows 11.
  - `set_dense(dense)` Z. 444 – Kompakte Darstellung: niedrigere Zeilen, damit alle Einträge auch auf 768 Pixel Höhe passen.
  - `set_selected(selected)` Z. 452
  - `set_palette(pal)` Z. 457
  - `_enter(_e)` Z. 461
  - `_leave(e)` Z. 466
  - `_render()` Z. 472
- **class `InfoBar`**(tk.Frame) – Z. 489: Hinweisleiste wie die InfoBar von Windows 11: helle Fläche in der Signalfarbe, Symbol, Text.
  - `__init__(parent, pal)` Z. 498
  - `set(text, tone)` Z. 508
  - `set_palette(pal)` Z. 521
- **class `Segmented`**(tk.Frame) – Z. 527: Umschalter mit zwei bis drei Teilen (wie „SelectorBar“ in Windows 11): die Auswahl hat eine helle Akzentfläche und einen Strich darunter, die anderen Teile sind neutral. Tastatur: Tab + Enter/Leertaste.
  - `__init__(parent, pal, options, value, command)` Z. 531
  - `set(key, notify)` Z. 545
  - `_paint()` Z. 552
  - `set_palette(pal)` Z. 560

## `traid/ui/connect.py` (339 Zeilen)
Dialog 'Echtes Geld / Broker verbinden': Zugang einrichten und gefahrlos testen (ohne Aufträge).
- Konstanten: `PORTS` (Z. 14)
- **class `ConnectDialog`**(tk.Toplevel) – Z. 17
  - `__init__(app)` Z. 18
  - `_field(parent, label, var, width, show, hint)` Z. 105
  - `_render()` Z. 113
  - `_mode_key()` Z. 167
  - `_update_budget_info()` Z. 170
  - `_reset_budget()` Z. 179
  - `_update_port()` Z. 185
  - `_say(text, tone)` Z. 188
  - `_collect()` Z. 195
  - `_test()` Z. 224
  - `_show(r)` Z. 238
  - `_test_order()` Z. 264
  - `_trial()` Z. 279
  - `_order_result(ok, msg)` Z. 312
  - `_apply()` Z. 317

## `traid/ui/icons.py` (183 Zeilen)
Ein einheitlicher Symbolsatz (Linien-Symbole, gleiche Strichstärke) – mit Pillow gezeichnet und geglättet.
- Konstanten: `_SS` (Z. 15), `_CACHE` (Z. 16), `_CACHE_ROOT` (Z. 17), `NAMES` (Z. 19)
- `_rgba(color, alpha)` – Z. 23
- `draw(name, size, color, on)` – Z. 28: Pillow-Bild (RGBA) eines Symbols. ``on`` = Farbe des Zeichens in gefüllten Symbolen (info/success/…).
- `_cache()` – Z. 124: Tk-Bilder gehören zu genau einem Tk-Hauptfenster. Wird es geschlossen und ein neues geöffnet (Selbsttest, Tests), gelten die alten Bilder nicht mehr („image "pyimage1" does not exist“) – dann frisch zeichnen.
- `icon(name, size, color, on)` – Z. 135: Tk-Bild eines Symbols (zwischengespeichert) oder None, wenn Pillow fehlt.
- `indicator(kind, size, pal, checked, disabled)` – Z. 150: Häkchen-Kästchen bzw. Auswahlpunkt im Windows-11-Stil (abgerundet, Akzentfarbe nur wenn gewählt).

## `traid/ui/level_dialog.py` (142 Zeilen)
Stufe wechseln, ohne alles zu verkaufen (Version 4.1): Auswahl mit Vorschau auf den eigenen Bestand.
- Konstanten: `MARK` (Z. 18)
- `_money_short(value)` – Z. 21
- **class `LevelSwitchDialog`**(tk.Toplevel) – Z. 26: Ergebnis: ``result`` = Schlüssel der gewählten Stufe (oder None bei Abbrechen).
  - `__init__(app, preselect)` Z. 29
  - `_asset_name(symbol)` Z. 98
  - `_update()` Z. 105
  - `_ok()` Z. 131

## `traid/ui/login.py` (363 Zeilen)
Anmelde-Fenster: Kontenauswahl beim Start.
- Konstanten: `TONE` (Z. 17)
- `_last_theme()` – Z. 20: Design des zuletzt benutzten Kontos (hell/dunkel) – die Anmeldung soll gleich aussehen.
- `_when(iso)` – Z. 32
- **class `AccountCard`**(tk.Frame) – Z. 47: Eine Konto-Karte. Klick wählt aus, Doppelklick öffnet.
  - `__init__(parent, picker, account)` Z. 50
  - `set_selected(on)` Z. 97
- **class `NewAccountDialog`**(tk.Toplevel) – Z. 103: Neues Konto: Name, Art und (bei Simulation) Startkapital. Risiko & Co. fragt danach der Assistent ab.
  - `__init__(parent, pal)` Z. 112
  - `_kind_changed()` Z. 155
  - `_ok()` Z. 161
- **class `LoginWindow`**(tk.Tk) – Z. 184: Kontenauswahl. ``result`` ist nach dem Schließen die Kennung des gewählten Kontos (oder None).
  - `__init__()` Z. 187
  - `_build()` Z. 208
  - `refresh_cards(select)` Z. 234
  - `select(account_id)` Z. 260
  - `_move(delta)` Z. 265
  - `_account()` Z. 273
  - `open_selected()` Z. 276
  - `new_account()` Z. 293
  - `rename()` Z. 299
  - `reset()` Z. 313
  - `delete()` Z. 334
- `pick_account()` – Z. 353: Zeigt die Kontenauswahl und liefert die Kennung des gewählten Kontos (None = abgebrochen).

## `traid/ui/pin_dialog.py` (111 Zeilen)
PIN-Abfrage und PIN-Verwaltung (Schutz für echtes Geld).
- **class `PinPrompt`**(tk.Toplevel) – Z. 11: Fragt die PIN ab. ``ok`` ist True bei richtiger PIN.
  - `__init__(parent, pal, reason, home, title)` Z. 14
  - `_check()` Z. 40
- `require_pin(parent, pal, reason)` – Z. 52: True, wenn keine PIN gesetzt ist oder die richtige PIN eingegeben wurde.
- **class `PinManager`**(tk.Toplevel) – Z. 59: PIN festlegen, ändern oder entfernen.
  - `__init__(parent, pal)` Z. 62
  - `_save()` Z. 92
  - `_remove()` Z. 104

## `traid/ui/search_dialog.py` (154 Zeilen)
Dialog 'Wert suchen': Name eintippen, Treffer wählen, als eigenen Wert in die Auswahl aufnehmen.
- Konstanten: `MAX_CUSTOM` (Z. 12)
- **class `SearchDialog`**(tk.Toplevel) – Z. 15
  - `__init__(app)` Z. 16
  - `_render_mine()` Z. 61
  - `_search()` Z. 68
  - `_show(hits, err)` Z. 83
  - `_add()` Z. 91
  - `_added(hit, info, err)` Z. 113
  - `_remove()` Z. 141

## `traid/ui/simple_overview.py` (298 Zeilen)
Übersicht (Version 3.6): Depotwert, Aufteilung, Bestand, letzte Aufträge – sachlich, ohne Banner und Kärtchen.
- `_tone(pal, value)` – Z. 18
- `status_sentence(snap, running)` – Z. 24
- **class `SimpleOverview`**(ttk.Frame) – Z. 38
  - `__init__(parent, app)` Z. 39
  - `_section(body, title)` Z. 93
  - `_toggle()` Z. 100
  - `set_palette(pal)` Z. 107
  - `refresh(snap)` Z. 124
  - `_render(alloc, holdings, events, snap)` Z. 162
- `_table(frame, pal, heads, rows, numeric, tones, tone_col)` – Z. 207: Schlichte Tabelle: Spaltenköpfe, feine Linie, Zahlen rechtsbündig.
- `allocation_rows(snap, cfg)` – Z. 226: Aufteilung bei Stufen aus Bausteinen: (Teil, Ziel, jetzt angelegt, Hinweis).
- `_plain_name(name)` – Z. 249: „iShares NASDAQ 100 UCITS ETF“ → „Nasdaq-100“; Krypto-Paare ohne Währung.
- `event_rows(snap, limit)` – Z. 261: Letzte Aufträge als Tabellenzeilen: (Zeit, Kauf/Verkauf, Wert, Betrag).
- `fill_toast(data, snap)` – Z. 273: Hinweis zu einer Ausführung in Alltagssprache: („Verkauft“, „Ether: 4,2718 Stück zu je 458,59 € …“).

## `traid/ui/texts.py` (261 Zeilen)
Erklärungen in Alltagssprache für die einfache Ansicht.
- Konstanten: `STRATEGY_PLAIN` (Z. 14), `MODE_PLAIN` (Z. 27), `FRIENDLY` (Z. 42)
- `name_of(snap, symbol)` – Z. 35
- `short_name(snap, symbol, limit)` – Z. 52
- `status_line(snap, cfg, running)` – Z. 61: (Text, Ton) für das Statusband. Ton: sim | paper | live | warn | neg | muted.
- `next_check_text(snap, cfg)` – Z. 78
- `_explain_rest(snap)` – Z. 96
- `explain(snap, cfg)` – Z. 104: Sätze für 'Was macht TRAID gerade?'.
- `is_real_pending(snap, symbol, target)` – Z. 183: Wartet wirklich ein Auftrag? (Ziel 0 ohne Position heißt nur 'nicht kaufen'.)
- `holding_rows(snap)` – Z. 191
- `display_qty(qty, symbol)` – Z. 220: Stückzahl lesbar: Krypto bis 8 Nachkommastellen (kleine Mengen), sonst höchstens 4 – gleiche Regel überall.
- `trade_lines(snap, limit)` – Z. 228: Letzte Käufe/Verkäufe als ausführlicher Text (Text, Farbton).
- `trade_rows(snap, limit, with_year)` – Z. 241: Letzte Käufe/Verkäufe für eine schmale Liste: (Zeitpunkt, „Kauf Name“, Betrag, Farbton, Details). Der Betrag steht rechtsbündig und bleibt sichtbar; Stückzahl und Kurs stehen in den Details (Tooltip).
- `day_change(snap)` – Z. 257

## `traid/ui/theme.py` (313 Zeilen)
Design-System von TRAID: Farben, Schrift, Abstände und ttk-Stile (hell/dunkel).
- Konstanten: `_COMPARE_LIGHT` (Z. 24), `_COMPARE_DARK` (Z. 25), `PALETTES` (Z. 27), `_FAMILY` (Z. 66), `_SEMIBOLD` (Z. 67), `_DISPLAY` (Z. 68), `_SCALE` (Z. 69), `_TEXT_FAMILIES` (Z. 72), `_SEMIBOLD_FAMILIES` (Z. 73), `_DISPLAY_FAMILIES` (Z. 74), `TYPE` (Z. 78), `_INDICATOR_SERIAL` (Z. 145)
- `contrast_fg(bg)` – Z. 89: Gut lesbare Schriftfarbe (fast schwarz oder weiß) für einen farbigen Hintergrund.
- `ui_font(size, bold)` – Z. 97: Schrift der Rampe: mindestens 9 pt (12 px); „bold“ wird halbfett, wenn die Schrift das anbietet.
- `type_font(role)` – Z. 109: Schrift für eine Rolle der Rampe, z. B. type_font("caption").
- `px(value)` – Z. 115: Pixelmaß an die Bildschirm-Skalierung anpassen (für Bilder und Symbole).
- `_pick(available, options)` – Z. 120
- `_setup_fonts(root)` – Z. 124
- `_install_indicators(style, pal)` – Z. 148: Häkchen und Auswahlpunkte als Bilder im Windows-11-Stil statt der eckigen „X“-Kästchen von clam.
- `apply_theme(root, name)` – Z. 169
- `_style_charts(pal)` – Z. 302: Matplotlib: gleiche Schrift wie die Oberfläche (falls installiert).

## `traid/ui/tray.py` (83 Zeilen)
Symbol im Infobereich (neben der Uhr): TRAID läuft weiter, wenn das Fenster geschlossen wird.
- `_icon_image(color)` – Z. 15
- **class `Tray`** – Z. 25
  - `__init__(commands)` Z. 26
  - `available()` Z. 31
  - `start()` Z. 38
  - `set_status(text)` Z. 63
  - `notify(title, text)` Z. 70
  - `stop()` Z. 77

## `traid/ui/views_compare.py` (196 Zeilen)
Ansicht 'Vergleich': deine Konten nebeneinander (jedes Konto läuft in seinem eigenen Fenster) – und optional die Vergleichsdepots, die im selben Fenster mitlaufen (andere Risikostufen, gleiche Kurse).
- Konstanten: `COLOR` (Z. 17)
- `account_rows(current_id)` – Z. 22: Zeilen der Konten-Tabelle aus den gespeicherten Konto-Angaben (jedes offene Fenster aktualisiert sie).
- **class `NewCompareAccount`**(tk.Toplevel) – Z. 37: Vergleichskonto: Name, Risikostufe, Startkapital – wird angelegt und gleich in einem eigenen Fenster gestartet.
  - `__init__(parent, pal)` Z. 40
  - `_ok()` Z. 68
- **class `CompareView`**(View) – Z. 90
  - `__init__(parent, app)` Z. 93
  - `_new_account()` Z. 136
  - `on_palette(pal)` Z. 145
  - `_refresh_accounts()` Z. 148
  - `refresh(snap)` Z. 161

## `traid/ui/views_main.py` (697 Zeilen)
Ansichten: Dashboard, Handel, Positionen, Transaktionen, Risiko, Aktivität.
- `local(ts, fmt)` – Z. 18
- `tone(value)` – Z. 26
- **class `View`**(ttk.Frame) – Z. 32
  - `__init__(parent, app)` Z. 35
  - `refresh(snap)` Z. 39
  - `on_palette(pal)` Z. 42
  - `on_show()` Z. 45
- **class `DashboardView`**(View) – Z. 50
  - `__init__(parent, app)` Z. 53
  - `_toggle_pause()` Z. 107
  - `on_palette(pal)` Z. 114
  - `refresh(snap)` Z. 118
- **class `TradeView`**(View) – Z. 168
  - `__init__(parent, app)` Z. 173
  - `on_show()` Z. 234
  - `refresh(snap)` Z. 239
  - `_preview(price, ccy)` Z. 283 – „Du kaufst ca. 3,1 Stück zu je 1.058,80 € = 3.282,28 € + ca. 1,00 € Gebühr“.
  - `_send()` Z. 307
- **class `PositionsView`**(View) – Z. 346
  - `__init__(parent, app)` Z. 349
  - `on_palette(pal)` Z. 364
  - `refresh(snap)` Z. 367
  - `_close()` Z. 385
- **class `TransactionsView`**(View) – Z. 407
  - `__init__(parent, app)` Z. 410
  - `on_palette(pal)` Z. 440
  - `refresh(snap)` Z. 444
  - `_export()` Z. 481
- **class `RiskView`**(View) – Z. 508
  - `__init__(parent, app)` Z. 511
  - `_edit()` Z. 542 – Zu den Grenzen in den Einstellungen (Reiter Experte).
  - `_reset()` Z. 547
  - `refresh(snap)` Z. 555
- `important_event(e)` – Z. 606: Für „Wichtiges“: Käufe/Verkäufe, Warnungen, Fehler, Risiko-Sperren, Start/Stopp – keine Daten-/Signalzeilen.
- `event_text(e)` – Z. 616: Ereignis als Satz: Ausführungen ohne Kürzel („Verkauft – Ether: 4,2718 Stück zu je 458,59 € …“).
- **class `ActivityView`**(View) – Z. 628
  - `__init__(parent, app)` Z. 633
  - `on_palette(pal)` Z. 649
  - `add(event)` Z. 652
  - `on_show()` Z. 657
  - `refresh(snap)` Z. 660
  - `_render()` Z. 663
  - `_open_log()` Z. 683

## `traid/ui/views_news.py` (176 Zeilen)
Ansicht 'Nachrichten': Schlagzeilen aus dem Internet mit Schlagwort-Treffern (Nachrichten-Radar) und die aktuelle Internet-Stimmung (Krypto-Angst-und-Gier-Index).
- Konstanten: `MOOD` (Z. 13)
- `fng_word(value)` – Z. 16
- **class `NewsView`**(View) – Z. 28
  - `__init__(parent, app)` Z. 31
  - `_radar()` Z. 76
  - `_my_assets()` Z. 87
  - `_fetch()` Z. 96
  - `_done(count, err, fng)` Z. 118
  - `_usage_text()` Z. 130
  - `refresh(snap)` Z. 146
  - `_open(_event)` Z. 168
  - `on_palette(pal)` Z. 173

## `traid/ui/views_reports.py` (201 Zeilen)
Ansicht 'Berichte': Tagesberichte lesen, neu erstellen, Diagnosepaket für die Fehlersuche.
- `open_path(path)` – Z. 17
- `_plain(line)` – Z. 30: Emoji älterer Berichte entfernen – die Farbe der Zeile und das Kennwort tragen die Bedeutung.
- `copy_text(widget, text)` – Z. 36: Text in die Windows-Zwischenablage (zum Einfügen mit Strg+V).
- **class `ReportsView`**(View) – Z. 46
  - `__init__(parent, app)` Z. 49
  - `on_palette(pal)` Z. 83
  - `on_show()` Z. 95
  - `refresh(snap)` Z. 98
  - `_reload(select)` Z. 101
  - `_show_selected()` Z. 120
  - `_show(path)` Z. 125
  - `_render(markdown)` Z. 136
  - `_open_selected()` Z. 159
  - `_period(kind)` Z. 164
  - `_make()` Z. 173
  - `_analysis()` Z. 181
  - `_diagnose()` Z. 193

## `traid/ui/views_settings.py` (1224 Zeilen)
Ansichten: Strategien & Backtest, Einstellungen.
- Konstanten: `MODE_LABELS` (Z. 24), `BROKER_LABELS` (Z. 29), `DATA_LABELS` (Z. 31), `CHURCH` (Z. 36), `DENSITY_LABELS` (Z. 37), `NOTIFY_LABELS` (Z. 38)
- `_inv(d, label)` – Z. 41
- **class `ParamEditor`**(ttk.Frame) – Z. 45: Dynamische Felder für die Parameter der gewählten Strategie.
  - `__init__(parent)` Z. 48
  - `load(key, params)` Z. 53
  - `values()` Z. 68
- **class `StrategyView`**(View) – Z. 79
  - `__init__(parent, app)` Z. 82
  - `load_from_config()` Z. 163
  - `on_palette(pal)` Z. 180
  - `_strategy_key()` Z. 184
  - `_load_params()` Z. 187
  - `_pick_csv()` Z. 190
  - `_build_cfg()` Z. 196
  - `_run()` Z. 215
  - `_show(results, warnings, error)` Z. 241
  - `_adopt()` Z. 266
- **class `SettingsView`**(View) – Z. 288
  - `__init__(parent, app)` Z. 291
  - `on_palette(pal)` Z. 646
  - `_strategy_choice(key)` Z. 651 – Turbo und Maximal schließen sich aus.
  - `_risk_preset(key)` Z. 658
  - `_share_value()` Z. 672
  - `_update_risk()` Z. 676
  - `on_show()` Z. 697
  - `_tab_list()` Z. 703
  - `_show_tab(key)` Z. 715
  - `_apply_visibility()` Z. 720
  - `_account_fields(c)` Z. 743 – Mit Konten: Art fest (Simulation und Echtgeld getrennt), Startkapital fest, sobald das Depot läuft.
  - `_update_live_status()` Z. 770 – Ampel im Reiter Echtgeld: was steht, was fehlt noch.
  - `_update_key_info()` Z. 804
  - `load_from_config()` Z. 819
  - `_collect()` Z. 929
  - `_open_search()` Z. 1047
  - `_random_topic()` Z. 1054
  - `_save_tg_token()` Z. 1058
  - `_show_channel_fields()` Z. 1067 – Nur die Felder des gewählten Kanals zeigen – ntfy, Telegram und E-Mail nicht alle auf einmal.
  - `_save_email_password()` Z. 1076
  - `_new_web_token()` Z. 1085
  - `_web_address()` Z. 1095
  - `_update_web_url()` Z. 1105
  - `_copy_web_url()` Z. 1116
  - `_find_chat()` Z. 1125
  - `_test_notify()` Z. 1141
  - `_manage_pin()` Z. 1155
  - `_update_pin_info()` Z. 1159
  - `_needs_pin(old, new)` Z. 1164 – Änderungen an Broker-/Echtgeld-Einstellungen brauchen die PIN (zurück zur Simulation nie).
  - `_save()` Z. 1171
  - `_save_keys()` Z. 1214

## `traid/ui/views_simple.py` (392 Zeilen)
Einfache Ansichten: Übersicht in Alltagssprache und Kurs-Charts mit Kauf-/Verkaufsmarkierungen.
- **class `OverviewView`**(View) – Z. 17
  - `__init__(parent, app)` Z. 20
  - `_cash()` Z. 141
  - `_update_report_hint()` Z. 156
  - `_set_mode(key)` Z. 180
  - `_apply_mode()` Z. 189
  - `_toggle_pause()` Z. 198
  - `_explain_scrolled(first, last)` Z. 205
  - `on_palette(pal)` Z. 211
  - `refresh(snap)` Z. 231
  - `_render_tax(snap)` Z. 304
  - `_render_holdings(snap)` Z. 324
  - `_render_trades(snap)` Z. 336
- **class `ChartView`**(View) – Z. 341
  - `__init__(parent, app)` Z. 344
  - `on_palette(pal)` Z. 361
  - `refresh(snap)` Z. 364

## `traid/ui/views_timetravel.py` (456 Zeilen)
Ansicht 'Zeitreise': TRAID ab einem Tag der Vergangenheit im Zeitraffer zuschauen – mit dem echten Programmablauf, ohne Blick in die Zukunft, getrennt vom echten Depot.
- Konstanten: `WEEKDAYS` (Z. 20), `MINE` (Z. 21)
- `parse_day(text)` – Z. 24
- **class `TimeTravelView`**(View) – Z. 34
  - `__init__(parent, app)` Z. 37
  - `_on_mid_width(event)` Z. 181 – Schmales Fenster: Käufe/Verkäufe unter die Kurve statt daneben (sonst werden Namen abgeschnitten).
  - `_start(batch)` Z. 197
  - `_batch_start()` Z. 231 – 5 Durchläufe hintereinander im Tempo „Maximum“, jeweils mit anderem Zufall – zeigt die Spanne.
  - `_batch_check()` Z. 238
  - `_record(tt)` Z. 257 – Beendeten Durchlauf merken (einmal) und die Liste „Deine Durchläufe“ zeigen.
  - `_show_runs()` Z. 266
  - `_pause()` Z. 283
  - `_report()` Z. 292 – Zeitreise als Testbericht (Datei + Zwischenablage) – zum Auswerten und Verbessern des Algorithmus.
  - `_stop()` Z. 317
  - `_speed()` Z. 322
  - `_update_buttons()` Z. 326
  - `_fast_clock()` Z. 344 – Simulierte Uhr flüssig weiterlaufen lassen (unabhängig vom 500-ms-Takt der Oberfläche).
  - `tick()` Z. 354
  - `on_palette(pal)` Z. 358
  - `refresh(_snap)` Z. 373
  - `_draw(tt, heavy)` Z. 395
  - `_show_result(tt)` Z. 432 – Ende der Reise: Ergebnis-Satz zeigen und das Fenster sofort neu zeichnen – nicht erst beim nächsten Fensterwechsel.
  - `_show_clock(ts)` Z. 454

## `traid/ui/widgets.py` (609 Zeilen)
Wiederverwendbare Bausteine: Kennzahlkarte, Tabelle, Kapitalkurve, Formularzeilen.
- Konstanten: `_MONTHS_DE` (Z. 265), `_MONTH_RE` (Z. 266)
- **class `Card`**(ttk.Frame) – Z. 15: Kennzahl-Karte (Dashboard) – gleiche Maße und Schrift wie components.StatCard.
  - `__init__(parent, title, hint, flat)` Z. 18
  - `set(text, sub, tone)` Z. 27
- `_table_prefs_path()` – Z. 34
- `load_table_prefs()` – Z. 39
- `save_table_prefs(prefs)` – Z. 47
- **class `Table`**(ttk.Frame) – Z. 57: Treeview mit Scrollbalken, Sortierung per Klick auf die Spaltenüberschrift.
  - `__init__(parent, columns, height, name)` Z. 63
  - `_xscrolled(first, last)` Z. 90
  - `_visible()` Z. 99
  - `_apply_columns()` Z. 102
  - `autofit()` Z. 106 – Spaltenbreite nach Überschrift und Inhalt (erste 300 Zeilen); die letzte Textspalte füllt den Rest.
  - `_menu(event)` Z. 130
  - `toggle_column(key)` Z. 146
  - `show_all_columns()` Z. 152
  - `_save_columns()` Z. 156
  - `set_rows(rows, tags, iids)` Z. 163
  - `selected_values()` Z. 184
  - `_sort(key)` Z. 190
  - `apply_palette(pal)` Z. 206
- **class `KeyValues`**(ttk.Frame) – Z. 216: Liste „Bezeichnung – Wert“ in der normalen Schrift (statt eines Textblocks in Festbreitenschrift); optional mit einer dritten Spalte „Was das heißt“ in grauer Schrift.
  - `__init__(parent, notes_below)` Z. 220
  - `set(items)` Z. 226
- `_euro(v, _pos)` – Z. 261
- `_de(text)` – Z. 269
- **class `GermanDateFormatter`**(ConciseDateFormatter) – Z. 273: Knappe Datumsachse mit deutschen Monatsnamen und Tag-Monat-Reihenfolge (5. Mär statt Mar-05).
  - `__init__(locator)` Z. 276
  - `format_ticks(values)` Z. 281
  - `get_offset()` Z. 284
  - `__call__(x, pos)` Z. 287
- `date_axis(ax)` – Z. 291
- **class `EquityChart`**(ttk.Frame) – Z. 297
  - `__init__(parent, pal, height, empty_text)` Z. 298
  - `_style_axes()` Z. 310
  - `set_palette(pal)` Z. 321
  - `plot(series, title)` Z. 325
- **class `Form`** – Z. 363: Einfaches Raster-Formular: label | widget | hinweis.
  - `__init__(parent)` Z. 366
  - `add(label, widget, hint)` Z. 371
  - `full(widget, pady)` Z. 381
- **class `ScrollFrame`**(ttk.Frame) – Z. 387: Vertikal scrollbarer Bereich.
  - `__init__(parent, pal, stretch, autohide)` Z. 394
  - `_sync()` Z. 424
  - `_mine(widget)` Z. 444 – Mausrad gilt dieser Fläche: sichtbar, gleiches Fenster und kein eigener Bildlauf des Widgets darunter.
  - `_scroll(event, units)` Z. 459
  - `_wheel(event)` Z. 463
  - `set_palette(pal)` Z. 467
- **class `ToolTip`** – Z. 471: Kurzer Erklärtext beim Überfahren mit der Maus.
  - `__init__(widget, text, pal_getter)` Z. 474
  - `_show(_event)` Z. 480
  - `_hide(_event)` Z. 494
- **class `Toast`** – Z. 500: Kleines Hinweisfenster unten rechts, verschwindet nach einigen Sekunden.
  - `__init__(root, title, text, pal, tone, seconds, replace)` Z. 504
  - `close()` Z. 545
- **class `PriceChart`**(ttk.Frame) – Z. 550: Kursverlauf eines Wertes mit 200-Tage-Linie und Kauf-/Verkaufsmarkierungen.
  - `__init__(parent, pal, height)` Z. 553
  - `set_palette(pal)` Z. 562
  - `plot(title, points, buys, sells, sma, currency)` Z. 566

## `traid/ui/wizard.py` (435 Zeilen)
Einrichtungsassistent: in 4 Schritten zum laufenden Autopiloten.
- Konstanten: `STRATEGY_WORDS` (Z. 15), `MODES` (Z. 20)
- `parse_amount(text)` – Z. 30: '10.000' / '10.000,50' / '10000.5' / '0,10' -> float (deutsche Tausenderpunkte erkannt).
- `stars_text(level, word)` – Z. 40
- **class `SetupWizard`**(tk.Toplevel) – Z. 44
  - `__init__(app, start_step)` Z. 48
  - `_ap()` Z. 100
  - `_fee_warning()` Z. 117
  - `_radio(var, value, title, text)` Z. 133
  - `go(delta)` Z. 140
  - `render()` Z. 158
  - `_step0()` Z. 173
  - `_step1()` Z. 194
  - `_step2()` Z. 234
  - `_toggle_custom()` Z. 279
  - `_show_custom()` Z. 283
  - `_custom_controls()` Z. 291
  - `render_cleanup()` Z. 329
  - `_apply_preset(key)` Z. 337
  - `_matching_preset()` Z. 351
  - `_choice(var, other)` Z. 354 – Turbo und Maximal schließen sich aus.
  - `_update_meter()` Z. 360
  - `_step3()` Z. 376
  - `finish()` Z. 405
