---
tags: [architektur, oberflaeche, tkinter]
---
# Klassische Oberfläche (traid/ui/, Tkinter)

Zurück: [[start]] · Stil: [[regeln/stil]] · Codekarte: [[codekarte/oberflaeche-klassisch]]

## Hauptfenster `TraidApp(tk.Tk)` (app.py, ~1300 Zeilen)
- `__init__(controller=None, account=None, web=None)`: Ansichten in `self.views`, Navigation `NAV_SIMPLE` /
  `NAV_EXPERT` (Schalter „Expertenansicht“, `cfg.ui_expert`), Infobereich-Symbol nur ohne übergebenen Controller
  (Windows). Mit `web` (neue Oberfläche) bleibt das Fenster unsichtbar.
- Schleifen: `_poll` (500 ms, Ereignisse/Snapshot/Ansichten), `_tick_clock`, `_web_loop` (Befehle der neuen
  Oberfläche). Beim Schließen alle `after`-IDs abbrechen (sonst „invalid command name“).
- Steuerung: `start_run`, `_start_account_trading`, `stop_run` (Konto: pause), `flatten_all`, `kill_switch`,
  `open_wizard` (Konto: hält an statt Ausverkauf, 4.1), `open_connect` (PIN), `open_level_switch`, `switch_level`,
  `web_command`, `_web_settings`, `_reload_account`, `logout`, `_close_account`.
- `LiveConfirmDialog` (ECHTGELD) steht oben in app.py.

## Ansichten (views_*.py)
Übersicht (`views_simple.OverviewView`: einfach = `simple_overview.SimpleOverview`, genau = Kennzahlen), Charts,
Zeitreise (`views_timetravel`), Vergleich (`views_compare`), Berichte (`views_reports`), Aktivität
(`views_main.ActivityView`, Filter „Wichtiges“ = `important_event`), Einstellungen (`views_settings.SettingsView`,
`_save` mit PIN- und Neu-Laden-Logik), Experten: Dashboard, Handel von Hand (`TradeView`), Positionen,
Transaktionen, Strategien & Backtest (`StrategyView`), Risiko, Nachrichten (`views_news`).

## Dialoge
Einrichtungsassistent `wizard.SetupWizard` (Schritte: Art, Geld, Stufe/Häkchen, Start), Broker verbinden
`connect.ConnectDialog` (Verbindungstest, Probehandel), PIN `pin_dialog` (`require_pin`, `PinManager`),
Wert suchen `search_dialog`, Stufe wechseln `level_dialog.LevelSwitchDialog` (4.1), Kontenauswahl `login.py`.

## Bausteine
`theme.py` (Palette, ttk-Stile, `type_font(rolle)`, Abstände, `px`), `components.py` (NavItem, StatCard, TradeList
…), `widgets.py` (Table, ScrollFrame, ToolTip, EquityChart/PriceChart mit matplotlib, Toast), `icons.py`,
`texts.py` (Sätze für die einfache Ansicht, `FRIENDLY`-Namen, `status_line`, `explain`).

## Achtung
- Tk-Widgets haben interne Attribute (`_name`, `_w`, `children` …) – eigene Methoden/Attribute nie so nennen
  (4.1: `_name` überschrieb eine Methode → „'str' object is not callable“).
- Nur der Tk-Thread darf zeichnen; andere Threads über Queue/`after`.
