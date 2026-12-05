---
tags: [architektur, stufen, rendite, messung]
---
# Stufen (Risiko-Stufen des Autopiloten)

Zurück: [[start]] · Konfiguration: [[architektur/konfiguration]] · Strategien: [[architektur/strategien]] ·
Wechsel: [[architektur/stufenwechsel]]

Definiert in `RISK_PRESETS` (traid/config.py). Angeboten (`OFFERED_PRESETS`, von ruhig nach riskant):

| Schlüssel | Name | Inhalt | Strategie | Live-Sim. 10.000 € 2018–26 (Rückgang) | 2022–26 |
|---|---|---|---|---|---|
| `sicher` | Sicher | Geldmarkt XEON, Euro-Anleihen EUNH, Gold 4GLD | `autopilot` (Profil 0) | 15.051 € (−9 %) | 13.502 € (−8 %) |
| `ruhig` | Ruhig | 15 % Maximal-Regel + 85 % Sicher | `bausteine` | 37.900 € (−8 %) | 19.152 € (−8 %) |
| `clever` | Clever (empfohlen) | 30 % Maximal-Regel + 70 % Sicher | `bausteine` | 91.199 € (−13 %) | 28.095 € (−11 %) |
| `mutig` | Mutig | 50 % Maximal-Regel + 50 % Sicher | `bausteine` | 248.863 € (−19 %) | 42.215 € (−18 %) |
| `maximal` | Maximal | Nasdaq-100 SXRV, BTC-EUR, ETH-EUR | `supertrend` + `MAXIMAL_PARAMS` | 3,4 Mio. € (−38 %) | 119.118 € (−37 %) |

Zahlen: `PRESET_LIVE`/`PRESET_FACTS` (README 2b/3.5/3.6). Vergangenheit mit starkem Nasdaq und Krypto-Boom –
keine Vorhersage (`PRESET_FACTS_NOTE`). Neue Zahlen nur nach Messung mit `research/` übernehmen.

## Maximal-Regel
Supertrend je Wert; Hebel 2× nur, wenn der Krypto-Angst-und-Gier-Index ≥ 60 (`fng_boost`) und der Trend steigt, sonst
halbe Größe (`base_size 0.5`); Schwankungs-Bremse `vol_target 0.8` (3.6); Krypto auch short, wenn Kurs unter dem von
vor 12 Monaten (`SHORT_PARAMS`: `short_mom 365`, `short_mult 2.0`, Leihgebühr `CRYPTO_BORROW_PA 0.25`). Kraken: ohne
Hebel. IBKR: Krypto als ETNs VBTC.DE/ZETH.DE.

## Bausteine (Ruhig/Clever/Mutig)
`sleeves` je Stufe, z. B. Clever `[("maximal", 0.3), ("sicher", 0.7)]`; Kennzeichen im Autopilot: `mix` (Clever 0 =
Standard, damit alte Clever-Depots erkannt bleiben; Ruhig 0.15, Mutig 0.5). Strategie `bausteine`
(traid/strategies/sleeves.py) rechnet je Baustein Ziele und skaliert mit dem Anteil. Selbstkontrolle automatisch an
(`SELF_CHECK_PRESETS`).

## Nicht mehr angeboten (`retired`, seit 3.5)
`ausgewogen → ruhig`, `wachstum → ruhig`, `riskant → clever`, `turbo → mutig`. Simulationen werden beim Öffnen
umgestellt (Hinweis); echtes Geld läuft unverändert weiter. Seit 4.1 verkauft die Engine dabei liegengebliebene
Werte der alten Stufe ([[architektur/stufenwechsel]]).

## Eigene Auswahl (Experten)
Häkchen je Anlageklasse (`ASSET_CLASSES`: geldmarkt, anleihen, gold, aktien_etf, usa, europa, dividenden, esg,
immobilien, asien, rohstoffe, tech, einzelaktien, krypto, eigene) + Flags short/leverage/short_term, Gewinnsicherung,
Anteil im Risiko. Passt nichts zu einer Stufe → „Eigene Auswahl“ (`matching_preset` = None); dafür gibt es keine
gemessenen Zahlen (so in der Oberfläche sagen).

## Wie gemessen wird
`research/suite.py` (alle Stufen gleich: Backtest mit Vorlauf, 3 Zeiträume), `research/replay.py` (Live-Simulation über
den echten Programmablauf), `research/robust.py` (Prüfstand: Stress, Parameter-Wackeln, Monte Carlo),
`research/zukunft.py` (unbekannte Welt US 2008–2026). Ergebnisse in `research/ergebnisse/`. Kursdaten werden lokal
geholt (`research/fetch*.py`, Ordner `research/data/` nicht im Git).
