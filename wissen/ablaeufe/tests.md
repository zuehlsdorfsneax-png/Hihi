---
tags: [ablaeufe, tests]
---
# Tests

Zurück: [[start]] · Umgebung: [[ablaeufe/entwicklungsumgebung]] · Codekarte: [[codekarte/tests]]

## Befehle (im Projektordner, Linux-Container)
- Ganze Reihe (~10–15 Min., ~380 Tests, 1 Skip normal):
  `timeout 1500 xvfb-run -a .venv/bin/python -X faulthandler -m pytest -q -p no:cacheprovider`
  Lange Läufe im Hintergrund starten und auf das Ende warten (nicht pollen).
- Eine Datei/ein Test: `… -m pytest -q -p no:cacheprovider tests/test_x.py -k name`
- Selbsttest: `env -u DISPLAY .venv/bin/python -m traid selftest` (JSON, `"ok": true`).
- pyflakes: in eigener Umgebung installieren (`python3 -m venv /tmp/pf && /tmp/pf/bin/pip install pyflakes`), dann
  `/tmp/pf/bin/python -m pyflakes traid tests | sed 's/:[0-9]*:[0-9]*:/:/' | sort` mit
  `wissen/ablaeufe/pyflakes-bekannt.txt` vergleichen – nur **neue** Meldungen beheben.
- Windows-Tests laufen im CI ([[ablaeufe/windows-build]]), Schritt „Tests“ mit 30 Min. Limit.

## Muster und Hilfen
- `conftest.py`: `make_bars`, Fixture `tmp_home` (setzt `TRAID_HOME` auf einen Temp-Ordner), Müllsammlung im
  Hauptthread nach Tk-Tests.
- Konto-Tests: Fixture mit `monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])`, `TRAID_ACCOUNT` löschen,
  `sentiment.OFFLINE = True`, `acc.create_account(...)`, `set_active_account(id)`, `cfg.data_provider = "synthetic"`.
- Künstliche Kurse sind je nach Uhrzeit „alt“ → `cfg.risk.max_data_age_seconds = 0`. Wo ein Kaufsignal gebraucht wird,
  feste Kursquelle verwenden (z. B. `RisingFeed` in `tests/test_stufenwechsel_v41.py`, `monkeypatch` auf
  `traid.controller.make_data`), sonst hängt der Test vom Datum ab.
- Engine direkt: `TradingEngine(cfg, make_sim_broker(cfg, cal), feed, strategie, store=Store(), calendar=cal,
  clock=lambda: uhr["t"])`, dann `start_run/warmup/live_tick`, `_do_resume`, `_do_stop`; feste Strategie z. B.
  `Fixed`/`Scripted` in den Tests.
- Tk-App mit neuer Oberfläche: `TraidApp(Controller(), account=…, web=Bridge())` – **eigenen Controller übergeben**,
  sonst entsteht unter Windows ein Infobereich-Symbol und der Testprozess hängt. Bridge-Aufrufe in einem Thread,
  Tk im Hauptthread pumpen (`_pump(app, bedingung)`), am Ende `controller.shutdown(5)` und `app.destroy()`.
- Webserver: `UiServer(bridge).start()` und echte HTTP-Aufrufe (`tests/test_oberflaeche_v40.py`, `call(...)`).
- Hash-Werte (Konfiguration) sind fest geprüft – siehe [[architektur/konfiguration]].

## Testdateien (Version → Thema)
`test_engine, test_risk, test_portfolio, test_simulator, test_storage_data, test_money_fees, test_controller` (Kern),
`test_*_v13 … v41` je Version (z. B. `test_stufen_v35`, `test_zukunft_v36`, `test_oberflaeche_v40`,
`test_zeitreise_v40`, `test_stufenwechsel_v41`, `test_experte_v42`), `test_ui_smoke`, `test_ui_v24`,
`test_design_v22` (Tk). Hilfen wie `RisingFeed`, `Fixed`, `_pump` werden aus `test_stufenwechsel_v41` importiert.
