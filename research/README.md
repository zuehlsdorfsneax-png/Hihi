# Messwerkzeuge (Forschung)

Mit diesen Skripten entstehen alle Zahlen in der Haupt-README (Abschnitte 2b und 2d). Kursdaten liegen nicht im Repository – erst laden:

```powershell
.\.venv\Scripts\python.exe research\fetch.py research\data
.\.venv\Scripts\python.exe research\fetch.py research\data "SXRV.DE,VGWD.DE,XZW0.DE,IQQ6.DE,EXXY.DE,BTC-EUR,ETH-EUR,EUNL.DE,IS3N.DE,EUNH.DE,4GLD.DE,XEON.DE,DTE.DE,MUV2.DE"
```

| Skript | Zweck | Beispiel |
|---|---|---|
| `suite.py` | 12 Märkte: Rendite, Einbruch, Gewinnjahre | `python research\suite.py research\data "buy_hold;autopilot"` |
| `turbo.py` | Ziel „+20 % in 1–3 Monaten“: Anteil der 1-/3-Monats-Zeiträume ≥ +20 % bzw. ≤ −20 % | `python research\turbo.py research\data "preset;buy_hold" "P:turbo"` |
| `mc.py` | Turbo vs. Halten: +20 % irgendwann erreicht, Monte-Carlo mit Monatsblöcken | `python research\mc.py research\data` |
| `replay.py` | **Live-Simulation** über den echten Live-Ablauf: Tag für Tag mit Yahoo-Verzögerung, Wochenenden, Sparplan, Berichten, optional Neustart; prüft Kassenbuch, Fehler, hängende Aufträge | `python research\replay.py research\data turbo 2022-01-03 2026-11-30 --neustart --sparplan 100` |
| `eroeffnung.py` | **Eröffnungs-Strategien**: Overnight, Eröffnung→Schluss, Kurslücken, Nach-Minus-Tag, Monatswechsel – mit Kosten gegen Halten | `python research\eroeffnung.py research\data` |
| `fetch_extra.py` | Zusatzdaten: Stundenkurse (2 Jahre), Krypto-Angst-und-Gier-Index, Wikipedia-Aufrufe | `python research\fetch_extra.py research\data` |
| `daytrade.py` | **Daytrading** auf Stundenkursen (Supertrend, Ausbruch, RSI, Schnitte; mit/ohne Nacht-Positionen) gegen Tages-Supertrend und Halten | `python research\daytrade.py research\data BTC-EUR,ETH-EUR` |
| `grid.py` | **Grid-Bot** (wie Pionex/Binance/OctoBot): feste Kursstufen, Stunden- oder Tageskurse (`--tag`), Gebühr Pionex 0,05 % und Kraken 0,25 %, fest oder nachgezogen | `python research\grid.py research\data BTC-EUR` |
| `fetch_adj.py` | Kurse **inklusive Ausschüttungen** (Yahoo „adjclose“) – nötig für Anleihen-/Geldmarkt-ETFs und Dividendenwerte; eigener Ordner | `python research\fetch_adj.py research\data_tr "SPY,IEF,TIP,BIL"` |
| `intraday_stop.py` | **Stopp im Tagesverlauf** gegen Ausstieg zum Tagesschluss (Supertrend auf Krypto-Tageskerzen, Kraken-Gebühr, Rutsch, Kurslücken) | `python research\intraday_stop.py research\data` |
| `hebel_woche.py` | **Hebel bis 100x für eine Woche**: Totalverlust-Anteil, Median, Gewinnchance, beste Woche; immer long, Supertrend-Richtung oder „Hellseher“ (kennt die Richtung, obere Schranke); dazu Jahr für Jahr „jede Woche 10 € setzen“ | `python research\hebel_woche.py research\data 2018-01-01` |

Schreibweise: `strategie:param=wert|lev=2,protection=0.3` (Hebel/Gewinnsicherung), `preset` = genau die Einstellung einer Risikostufe (`P:turbo`, `P:riskant` …).
Internet-Stimmung (Supertrend-Parameter, Daten aus `fetch_extra.py`): `fng_boost=60` mit `base_size=0.5` und `|lev=2` (Hebel nur bei Gier – Stufe „Maximal“), `fng_exit`, `fng_entry`, `fng_fear`, `buzz_exit`, `buzz_boost`, `sent_all=1` (auch für Aktien/ETFs). Körbe `Max2 …` (Nasdaq + BTC + ETH), `Max-Korb …` (+ SOL), `P:maximal …`.
Weitere Overlays: `|maker=1` (Kraken-Maker-Gebühr 0,25 %), `|cash=0.02` (Guthabenzins); Supertrend-Parameter `ens=1..3` (mehrere Linien kombiniert), `vol_target=0.6` (Positionsgröße nach Schwankung) – beide gemessen und verworfen (README „Neu in Version 1.8“).
Short: `|short=1,borrow=0.25` (Leihgebühr p. a.), Supertrend-Parameter `short_mom=365` (nur unter dem Kurs von vor N Tagen), `short_mult=2.0` (engere Short-Linie), `short_regime=200` (nur unter der N-Tage-Linie), `short_size=0.5`, `short_crypto=1` (Aktien/ETFs nie short). Live-Simulation mit Short: `python research\replay.py research\data krypto 2022-01-03 2026-11-30 --short --neustart`.
Version 2.1 (README „Neu in Version 2.1“): Supertrend-Parameter nur für Messungen `adx_min=20` (ADX-Filter), `cooldown=7` (Wartezeit nach Verkauf), `long_mom=365` (Neukauf nur über dem Kurs von vor N Tagen), `concentrate=0.5` (Geld auf die Werte im Aufwärtstrend), `high_boost=0.1` (Hebel nahe am 52-Wochen-Hoch); Strategien `haa` und `tsmom:multi=1,rebalance=1,vol_target=0.0`. Overlay `|rawsig=1`: Signale aus Kursen ohne Ausschüttungen (Ordner `data`), Abrechnung mit Ausschüttungen (`data_tr`). Startfeld `A>B` in `SETS`: Kurse ab A als Vorlauf, gewertet ab B (z. B. `HAA-US 2008`, `HAA-EU 16-26`, `P:ausgewogen m18-26`, `BTC Grid-Zeit`). Beispiel: `python research\turbo.py research\data_tr "haa;buy_hold" "HAA-US 2008,HAA-EU 16-26"`.
Version 2.2 (README „Neu in Version 2.2“): Overlay `|season=0` (Halloween-Regel: Mai–Oktober Aktien und Aktien-ETFs × 0, `season=0.5` = halbe Quote; Anleihen, Geldmarkt, Gold bleiben), `season_scope=2` (auch Krypto); Umschicht-Schwelle als Overlay `|rebalance_threshold=0.05`. Beispiel: `python research\turbo.py research\data_tr "preset;preset|season=0" "P:ausgewogen,P:ausgewogen ab 2022"`.
Version 2.5 (README „Neu in Version 2.5“): Overlay `|take_profit_pct=0.2` (bei +20 % seit Kauf verkaufen, Wiedereinstieg beim nächsten Kaufsignal). Sätze `P:<stufe>+<klasse>` (z. B. `P:turbo+usa`, `P:ausgewogen+asien ab 2022`) nehmen eine Anlageklasse aus `ASSET_CLASSES` zur Stufe dazu. Beispiele: `python research\turbo.py research\data_tr "preset;preset|take_profit_pct=0.2" "P:turbo,P:maximal ab 2022"` und `python research\turbo.py research\data_tr "preset" "P:turbo,P:turbo+usa,P:turbo+asien"`. Ergebnisse: `research/ergebnisse/v25_*.txt`.
Version 2.6 (README „Neu in Version 2.6“): Overlay `|scale=0.3` (jedes Ziel – Kauf und Short – × 0,3, Rest bleibt Cash ohne Zinsen), `|noshort=1` (Short der Stufe aus). Sätze `P:clever`, `P:clever ab 2022`, `P:clever 18-21`; die Stufe setzt `trading.risk_share` selbst. Beispiele: `python research\turbo.py research\data_tr "preset;preset|scale=0.3;preset|scale=0.5" "P:maximal,P:maximal ab 2022"` und `python research\replay.py research\data_tr clever 2018-01-02 2026-11-30`. Ergebnisse: `research/ergebnisse/v26_*.txt`.
`turbo_lib.py` ist `turbo.py` ohne Hauptprogramm (für `mc.py`). Alle Ergebnisse sind Vergangenheit – keine Vorhersage.
