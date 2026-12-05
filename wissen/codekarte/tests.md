---
tags: [codekarte, generiert]
---
# Codekarte: Tests (tests/)

Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]

## `tests/conftest.py` (40 Zeilen)
- Konstanten: `UTC` (Z. 12)
- `make_bars(symbol, closes, start, step, opens, spread)` – Z. 15
- `_collect_garbage_in_main_thread()` – Z. 29: Tk-Fenster aus Oberflächentests im Hauptthread entsorgen – nicht zufällig später in einem Engine-Thread eines anderen Tests (Tcl/Tk bricht dann mit „deleted by the wrong thread“ hart ab).
- `tmp_home(tmp_path, monkeypatch)` – Z. 38

## `tests/test_accounts_v23.py` (278 Zeilen)
Version 2.3: Konten – eigene Ordner, Übernahme des bisherigen Depots, Schlüssel je Konto, Sperre gegen doppeltes Öffnen und das dauerhafte Depot (Bestand bleibt nach Stopp, Neustart und geänderten Einstellungen).
- `no_account(tmp_home, monkeypatch)` – Z. 15
- `wait_for(cond, timeout)` – Z. 21
- `test_create_list_rename_reset_delete(no_account)` – Z. 30
- `test_live_account_cannot_be_reset(no_account)` – Z. 52
- `test_legacy_depot_becomes_first_account(no_account)` – Z. 59
- `test_secrets_are_per_account_with_legacy_fallback(no_account, monkeypatch)` – Z. 83
- `test_account_lock_allows_one_window_per_account(no_account)` – Z. 117
- `test_window_command_opens_account_in_new_process(no_account)` – Z. 130
- `test_cli_rejects_unknown_account(no_account, capsys)` – Z. 136
- `test_account_keeps_holdings_after_stop_restart_and_setting_changes(no_account)` – Z. 142: Wie ein echtes Depot: Stopp, neuer Programmlauf und geänderte Einstellungen setzen nichts zurück.
- `test_login_window_lists_accounts_and_opens_selected(no_account)` – Z. 190
- `test_main_window_shows_account_and_logout(no_account)` – Z. 212
- `test_exchange_of_symbol_and_opening_hours()` – Z. 231
- `test_simple_overview_sentences()` – Z. 248
- `test_headless_commands_need_an_account_once_accounts_exist(no_account, capsys)` – Z. 274

## `tests/test_algorithm_v13.py` (115 Zeilen)
Algorithmus 1.3: gestufter Trend, Mischung, Gewinnsicherung, Unterkonto beim Budget-Deckel, Guthabenzinsen.
- Konstanten: `UTC` (Z. 18)
- `test_autopilot_has_no_cash_candidate_anymore()` – Z. 22
- `test_trend_multi_grades_exposure()` – Z. 28
- `test_ensemble_blends_weights()` – Z. 37
- `test_protection_reduces_risk_after_drawdown_and_reinvests()` – Z. 48
- `test_protection_with_extra_safe_asset_keeps_it_out_of_strategy()` – Z. 61
- `test_capital_limit_budget_shrinks_after_realized_losses()` – Z. 72
- `test_cash_interest_is_credited_in_simulation()` – Z. 84
- `test_effective_config_maps_protection_choice()` – Z. 94
- `test_budget_result_survives_restart(tmp_path)` – Z. 101: Echtgeld/Broker: Verluste vor einem Neustart verkleinern weiterhin den Einsatz.

## `tests/test_audit_v34.py` (276 Zeilen)
Version 3.4: Befunde aus der Prüfung „wie ein Kritiker für Handel und Sicherheit“ – jeder Test hält einen gefundenen Fehler fest, damit er nicht zurückkommt.
- **class `PricedExchange`**(FakeExchange) – Z. 24: Wie FakeExchange, aber mit eigenem Kurs je Wert (sonst würde ETH zum Bitcoin-Kurs abgerechnet).
  - `__init__(**kw)` Z. 27
  - `account()` Z. 31
  - `submit_order(order)` Z. 39
- `_capped(broker, store, cap)` – Z. 53
- `test_budget_cap_shrinks_a_buy_instead_of_rejecting_it_after_gains()` – Z. 62: Befund: Nach Gewinnen lehnte die Risikoprüfung den nächsten Kauf ganz ab („würde 136 € einsetzen“) – TRAID blieb unnötig in Bargeld. Jetzt wird der Kauf auf den freien Rest des Deckels gekürzt.
- `_crash(eng, b)` – Z. 85
- `test_drawdown_lock_survives_a_restart_until_released()` – Z. 97: Befund: Broker-Konten starten bei jedem Programmstart einen neuen Lauf – die Drawdown-Sperre („bis zur Freigabe von Hand“) und der Höchststand gingen verloren, nach einem Neustart kaufte TRAID sofort wieder.
- `test_daily_loss_lock_only_survives_on_the_same_day()` – Z. 117
- **class `LateKraken`**(FakeKraken) – Z. 143: Netzfehler beim Senden; Kraken kennt den Auftrag erst etwas später (Verzögerung im Orderbuch).
  - `__init__()` Z. 146
  - `__call__(method, url, headers, body, timeout)` Z. 150
- `test_kraken_order_that_arrives_late_counts_as_traids_own()` – Z. 163: Befund: Kam ein Auftrag nach einem Netzfehler erst verspätet bei Kraken an, stand er bei TRAID als abgelehnt – seine Ausführung galt als „fremd“ und TRAID hätte über das Budget hinaus nachkaufen können.
- `test_kraken_unconfirmed_orders_are_forgotten_after_15_minutes()` – Z. 180
- **class `WithdrawBroker`**(FakeExchange) – Z. 190
  - `can_withdraw()` Z. 193
- `test_live_trading_refuses_keys_that_can_withdraw()` – Z. 197: Befund: Ein Schlüssel mit Auszahlungsrecht wurde nur im Verbindungstest gemeldet – starten ging trotzdem.
- `test_diagnostics_bundle_contains_no_access_codes(tmp_home, tmp_path, monkeypatch)` – Z. 209: Befund: Das Diagnosepaket (zum Weitergeben gedacht) enthielt ntfy-Thema, Zugangscode der Handy-Seite und E-Mail-Adresse – mit dem ntfy-Thema kann man mitlesen und im Server-Betrieb sogar „pause“/„NOTAUS“ schicken.
- `test_phone_page_is_hardened()` – Z. 232
- `test_order_limit_splits_a_big_buy_instead_of_never_buying()` – Z. 258: Befund: War der Kauf größer als der „Höchstbetrag je Auftrag“, wurde er bei jedem Signal ganz abgelehnt – mit nur einem Wert (z. B. nur Bitcoin) und Höchstbetrag = halbes Budget kaufte TRAID nie.

## `tests/test_bausteine_v30.py` (101 Zeilen)
Version 3.0: Bausteine – mehrere Regeln mit festen Anteilen in einem Depot (Clever 3.0), Umstellung alter Clever-Simulationen.
- Konstanten: `UTC` (Z. 20)
- `test_clever_is_thirty_percent_maximal_plus_seventy_percent_safe()` – Z. 23
- `test_sleeve_signals_get_share_weight_and_own_leverage()` – Z. 37
- `_bars(symbol, n, drift)` – Z. 56
- `test_engine_runs_clever_and_safe_part_never_borrows()` – Z. 66
- `test_old_clever_simulation_is_migrated_but_real_money_is_not(tmp_path)` – Z. 85

## `tests/test_brokers.py` (138 Zeilen)
Broker-Adapter mit simulierten Antworten (kein Netz, kein echtes Konto).
- Konstanten: `UTC` (Z. 16), `NOW` (Z. 17)
- **class `FakeAlpaca`** – Z. 20
  - `__init__()` Z. 21
  - `__call__(method, url, headers, body, timeout)` Z. 25
  - `_ok(data)` Z. 55
- `test_alpaca_paper_vs_live_urls()` – Z. 59
- `test_alpaca_account_positions_orders_and_fills()` – Z. 67
- `test_alpaca_post_is_not_retried_on_error()` – Z. 95
- `test_ibkr_paper_live_guard()` – Z. 106

## `tests/test_bugfixes_v151.py` (211 Zeilen)
Fehlersuche 1.5.1: Live-Simulation und Code-Review – je Befund ein Test, damit er nicht zurückkommt.
- Konstanten: `UTC` (Z. 27)
- `test_drawdown_lock_matches_risk_level_in_test_mode_only()` – Z. 31
- `_paper_engine(store, clock, feed, strategy, params)` – Z. 47
- `test_resume_restores_autopilot_choice_risk_peak_and_lock()` – Z. 56
- `test_pending_exit_is_not_held_back_by_stale_price()` – Z. 80
- `test_savings_budget_is_used_up()` – Z. 106
- `test_ibkr_positions_keep_configured_symbol_names()` – Z. 126
- **class `KrakenWithFee`**(FakeKraken) – Z. 136
  - `__init__(add_status)` Z. 137
  - `__call__(method, url, headers, body, timeout)` Z. 141
- `test_kraken_account_survives_unknown_assets()` – Z. 156
- `test_kraken_gateway_error_is_checked_not_rejected()` – Z. 162
- `test_compare_depot_starts_fresh_when_resume_fails(tmp_path, monkeypatch)` – Z. 170
- `test_latent_tax_uses_last_years_loss_carry_forward()` – Z. 192
- `test_dividend_is_not_announced_as_sale()` – Z. 202

## `tests/test_classic_strategies.py` (141 Zeilen)
Bekannte Strategien (Version 1.5) und das Turbo-Profil.
- Konstanten: `UTC` (Z. 15), `CLASSIC` (Z. 17)
- `ctx(symbol, universe, short)` – Z. 20
- `run_all(strategy, bars, universe)` – Z. 24: Signal je Balken – wie die Engine (nur Vergangenheit sichtbar).
- `wave(n, seed)` – Z. 35
- `test_no_lookahead(key)` – Z. 41: Ein Signal zum Zeitpunkt t darf sich nicht ändern, wenn spätere Kurse bekannt werden.
- `test_dual_momentum_picks_strongest_or_safe_haven()` – Z. 50
- `test_turtle_breakout_and_exit()` – Z. 66
- `test_rsi2_buys_dip_in_uptrend_and_sells_on_recovery()` – Z. 75
- `test_supertrend_flips_on_trend_break()` – Z. 82
- `test_lev_trend_and_tsmom_follow_long_trend()` – Z. 88
- `test_turbo_preset_maps_to_supertrend_with_leverage_and_protection()` – Z. 97
- `test_turbo_backtest_runs_with_leverage()` – Z. 113
- `test_ibkr_rejects_crypto_symbols()` – Z. 127
- `test_supertrend_needs_enough_history_and_converges()` – Z. 133: Mit zu kurzer Vorgeschichte darf Supertrend kein (zufälliges) Signal geben; danach unabhängig vom Start.

## `tests/test_clever_v26.py` (128 Zeilen)
Version 2.6: Stufe „Clever“ (Anteil im Risiko) und Zeitreise „wie im echten Leben“ (Zufallsabweichungen).
- Konstanten: `UTC` (Z. 20)
- `offline()` – Z. 24
- `test_risk_share_still_works_for_own_selection_and_presets_are_recognised()` – Z. 32: Seit 3.0 besteht Clever aus Bausteinen (tests/test_bausteine_v30.py); „Anteil im Risiko“ bleibt als Einstellung für eigene Auswahl.
- `test_old_hashes_unchanged_by_risk_share()` – Z. 49
- `test_risk_share_sizes_positions(tmp_home)` – Z. 58
- `_bars()` – Z. 75
- `test_intraday_path_stays_inside_the_day_and_never_shows_close_early()` – Z. 81
- `test_random_execution_varies_but_stays_close()` – Z. 98
- `test_tick_times_shift_but_keep_order()` – Z. 106
- `_end_value(**kw)` – Z. 112
- `test_exact_replay_is_identical_and_realistic_runs_differ()` – Z. 123

## `tests/test_controller.py` (61 Zeilen)
Controller ohne Oberfläche: Start im Worker-Thread, Snapshot, manuelle Order, Stopp, Doppelstart-Sperre.
- `wait_for(cond, timeout)` – Z. 11
- `test_controller_paper_run_with_synthetic_24_7(tmp_home)` – Z. 20
- `test_controller_rejects_live_without_confirmation(tmp_home)` – Z. 43
- `test_connection_test_without_tws_gives_helpful_hint(tmp_home)` – Z. 55

## `tests/test_corporate_actions.py` (117 Zeilen)
Dividenden und Aktiensplits im Live-Testbetrieb (Fahrplan Testfall E, live).
- Konstanten: `UTC` (Z. 17)
- `day(n)` – Z. 20
- **class `Feed`**(DataProvider) – Z. 29
  - `__init__()` Z. 32
  - `history(symbol, interval, start, end)` Z. 37
  - `split_ts()` Z. 46
  - `corporate_actions(symbol)` Z. 49
- `test_dividend_and_split_live_and_resume(tmp_path)` – Z. 53
- `test_yahoo_parses_dividends_and_splits()` – Z. 106

## `tests/test_design_v22.py` (218 Zeilen)
Version 2.2: Design-System (Windows 11 / Fluent 2) – Symbole, Kontraste, Zahlenformate, Bausteine der Oberfläche.
- `_lum(color)` – Z. 13
- `contrast(a, b)` – Z. 20
- `test_text_contrast_meets_wcag_aa(theme)` – Z. 26: Jede Text-/Flächen-Kombination der Palette mindestens 4,5 : 1 (WCAG 2.x AA für normalen Text).
- `test_icons_draw_on_one_grid()` – Z. 35
- `test_german_number_formats()` – Z. 49
- `test_display_qty_crypto_vs_etf()` – Z. 58
- `test_trade_rows_keep_amount_separate()` – Z. 65
- `test_german_month_names_on_date_axis()` – Z. 78
- `test_reports_use_words_not_emoji()` – Z. 93
- `test_trade_list_shows_only_whole_rows()` – Z. 104
- `test_scroll_page_stretches_or_scrolls_never_squeezes()` – Z. 131
- `test_theme_switch_and_titles(tmp_home)` – Z. 164
- `test_trade_list_elides_long_names_but_keeps_amount()` – Z. 192

## `tests/test_echtgeld_server_v33.py` (247 Zeilen)
Version 3.3: Echtes Geld mit Kraken auf dem Server und Handy-Befehle über ntfy – ohne VPN, ohne offenen Port.
- Konstanten: `ROOT` (Z. 18), `SCRIPTS` (Z. 19)
- `home(tmp_home, monkeypatch)` – Z. 23
- **class `FakeEngine`** – Z. 29
  - `__init__(kill_file)` Z. 30
  - `snapshot()` Z. 35
  - `pause()` Z. 38
  - `resume()` Z. 41
  - `kill()` Z. 44
  - `emit(*a, **k)` Z. 48
  - `stop(flatten, resumable)` Z. 51
  - `run_live()` Z. 54
- `test_words_become_commands_and_notaus_needs_capitals()` – Z. 59
- `_transport(lines, posts)` – Z. 68
- `test_listener_reads_only_your_messages_and_answers_in_the_same_topic(home)` – Z. 79
- `test_pause_from_phone_survives_restart_and_live_never_resumes(home)` – Z. 100
- `test_resume_works_for_simulation(home)` – Z. 114
- `test_status_and_mute_answer_even_when_muted(home)` – Z. 123
- `test_notaus_stops_and_service_stays_off(home)` – Z. 136
- `test_serve_starts_paused_when_flag_exists(home)` – Z. 155
- `_new(name, **kw)` – Z. 171
- `test_live_kraken_account_has_budget_cap_and_no_keys(home, capsys)` – Z. 178
- `test_live_check_refuses_keys_that_can_withdraw(home, monkeypatch, capsys)` – Z. 197
- `test_live_check_only_for_kraken_live_accounts(home)` – Z. 216
- `test_server_scripts_are_safe()` – Z. 224
- `test_new_modules_need_no_window_library()` – Z. 243

## `tests/test_engine.py` (290 Zeilen)
- Konstanten: `UTC` (Z. 17)
- `cfg_for(**kw)` – Z. 20
- `engine(cfg, strategy, store, data, clock, live_confirmed)` – Z. 34
- **class `Scripted`**(Strategy) – Z. 40: Liefert vorgegebene Ziele je Balkennummer – für exakt nachrechenbare Tests.
  - `__init__(targets)` Z. 45
  - `warmup_bars()` Z. 50
  - `on_bar(ctx, bars)` Z. 53
- `weekdays(n, start)` – Z. 58
- `bars_on(days, closes, opens)` – Z. 67
- `test_signal_executes_at_next_open_no_lookahead()` – Z. 72
- `test_roadmap_paper_and_pen_10_euro()` – Z. 84: Fahrplan S. 9: 10 € Start, 1 € Kauf, 1 € Verkaufsreserve -> 8 € investiert, Ende 8 € Cash, 2 € Kosten.
- `test_backtest_is_deterministic_roadmap_case_D()` – Z. 99
- `test_changing_future_price_does_not_change_past_bookings()` – Z. 115
- `test_short_and_leverage_in_backtest()` – Z. 130
- `test_daytrading_flattens_before_close()` – Z. 143
- `test_stop_loss_closes_and_blocks_reentry()` – Z. 157
- `test_live_mode_requires_confirmation()` – Z. 168
- `test_paper_mode_refuses_live_money_broker()` – Z. 174
- **class `FakeLive`**(DataProvider) – Z. 183
  - `__init__(bars)` Z. 186
  - `history(symbol, interval, start, end)` Z. 190
  - `latest_quote(symbol)` Z. 193
- `test_live_paper_tick_trades_only_new_bars_and_fills_at_current_price()` – Z. 197
- `test_manual_orders_pause_and_kill()` – Z. 217
- `test_run_is_persisted_with_ledger_matching_cash(tmp_path)` – Z. 250
- `test_resume_paper_run_after_crash_roadmap_case_H(tmp_path)` – Z. 264: Lauf abbrechen, neu starten: gleiche Positionen, gleiches Cash, Start pausiert, keine Doppelbuchung.

## `tests/test_experte_v42.py` (244 Zeilen)
Version 4.2: Expertenansicht der neuen Oberfläche – Handel von Hand (Suche, Kurs, Vorschau, Auftrag), Positionen, Signale, Risiko und „Was der Autopilot kaufen darf“ mit Vorschau. Dazu Engine: Handel von Hand auch bei…
- Konstanten: `UTC` (Z. 25)
- `_feed()` – Z. 28
- `_engine(clock, store)` – Z. 37
- `test_by_hand_while_autopilot_paused_and_new_values_get_prices()` – Z. 48
- `test_crypto_by_hand_around_the_clock_but_stocks_only_in_trading_hours()` – Z. 64
- `test_currency_and_broker_checks_for_trading_by_hand()` – Z. 79
- `test_trade_preview_in_plain_words()` – Z. 89
- `test_selection_from_checkboxes_and_preview()` – Z. 97
- `test_expert_payloads_for_positions_signals_risk_and_choices()` – Z. 120
- `home(tmp_home, monkeypatch)` – Z. 151
- `test_expert_view_trades_by_hand_and_changes_the_selection(home, monkeypatch)` – Z. 161

## `tests/test_extras_v14.py` (636 Zeilen)
Zusatzfunktionen 1.4: PIN, Steuer, Sparplan, Benachrichtigung, Berichte, Suche, Updates, Vergleichsdepots.
- Konstanten: `UTC` (Z. 161), `SECRET` (Z. 455)
- `test_pin_set_verify_and_lockout(tmp_path, monkeypatch)` – Z. 11
- `test_pin_change_and_clear(tmp_path)` – Z. 34
- `test_legacy_hash_matches_version_131()` – Z. 47: Vor dem Update begonnene Testläufe müssen fortsetzbar bleiben (Hashes aus Version 1.3.1).
- `test_display_settings_do_not_change_trading_hash()` – Z. 59
- `_fill(ts, symbol, side, qty, price, fee)` – Z. 77
- `_t(y, m, d)` – Z. 81
- `test_tax_simple_gain_with_fees_and_soli()` – Z. 85
- `test_tax_church_tax_formula()` – Z. 95
- `test_tax_fifo_not_average_cost()` – Z. 102
- `test_tax_loss_pots_and_partial_exemption()` – Z. 108
- `test_tax_loss_carry_forward_and_split()` – Z. 122
- `test_tax_crypto_holding_period_and_dividends()` – Z. 133
- `test_tax_latent_on_open_positions()` – Z. 146
- `_paper(clock, store, amount, day)` – Z. 164
- `test_savings_plan_paper_monthly_and_idempotent()` – Z. 174
- `test_savings_topup_only_when_fees_are_small()` – Z. 199
- `test_savings_plan_raises_broker_budget_persistently(tmp_path)` – Z. 213
- **class `Collect`** – Z. 238
  - `__init__()` Z. 241
  - `send(msg)` Z. 244
- `_ev(level, category, message, data)` – Z. 248
- `test_notifier_filters_dedups_and_limits()` – Z. 252
- `test_ntfy_and_telegram_requests()` – Z. 277
- `_demo_run(store)` – Z. 307
- `test_period_reports_html(tmp_path, monkeypatch)` – Z. 323
- `test_update_check(tmp_path)` – Z. 346
- `test_symbol_search_prefers_euro_listings()` – Z. 360
- `test_custom_assets_and_new_classes_in_autopilot()` – Z. 379
- **class `CountingProvider`** – Z. 395
  - `__init__()` Z. 399
  - `history(symbol, interval, start, end)` Z. 402
- `test_shared_provider_caches_overlapping_requests()` – Z. 411
- `test_compare_depots_start_and_resume(tmp_path, monkeypatch)` – Z. 424
- `test_kraken_signature_matches_documentation_example()` – Z. 458
- `test_symbol_mappings()` – Z. 465
- **class `FakeKraken`** – Z. 478: Antworten im Format der Kraken-REST-Doku.
  - `__init__()` Z. 481
  - `__call__(method, url, headers, body, timeout)` Z. 486
- `test_kraken_broker_account_orders_fills()` – Z. 526
- `test_kraken_no_duplicate_after_network_error_and_safe_kill()` – Z. 545
- `test_kraken_config_rules()` – Z. 558
- `test_kraken_data_with_yahoo_fallback()` – Z. 573
- **class `FakeIB`** – Z. 596
  - `__init__(known)` Z. 597
  - `isConnected()` Z. 602
  - `connect(host, port, clientId, timeout, readonly)` Z. 605
  - `reqMarketDataType(t)` Z. 609
  - `qualifyContracts(c)` Z. 612
  - `reqHistoricalData(contract, **kw)` Z. 615
- `test_ibkr_data_provider_maps_xetra_etf_and_marks_final()` – Z. 621

## `tests/test_live_and_autopilot.py` (288 Zeilen)
Live-Datenlogik (verzögerte Kurse, laufende Balken), robuste Strategien und Autopilot.
- Konstanten: `UTC` (Z. 21)
- `yahoo_payload(stamps, closes, market_time, start, end)` – Z. 25
- `test_yahoo_delayed_feed_and_partial_bar()` – Z. 34
- `test_yahoo_daily_bar_final_only_after_session()` – Z. 52
- `ctx(symbol, universe, short)` – Z. 64
- `test_trend_filter_checks_monthly_and_scales_by_volatility()` – Z. 68
- `test_momentum_rotation_picks_strongest_with_weights()` – Z. 82
- `run_autopilot(bars, profile)` – Z. 96
- `synthetic_universe(n, seed, future_shock_at)` – Z. 109
- `test_autopilot_has_no_lookahead()` – Z. 120
- `test_autopilot_trades_and_explains()` – Z. 130
- `test_effective_config_for_autopilot()` – Z. 137
- **class `Feed`**(DataProvider) – Z. 148
  - `__init__()` Z. 151
  - `history(symbol, interval, start, end)` Z. 154
  - `latest_quote(symbol)` Z. 157
- `test_signal_after_close_executes_at_next_open()` – Z. 161
- `test_micro_amounts_5_cent_positions()` – Z. 190
- `test_virtual_deposit_and_withdrawal_do_not_count_as_profit()` – Z. 209
- `test_autopilot_learns_from_bad_switches()` – Z. 227
- `test_risk_checkboxes_map_to_symbols_and_permissions()` – Z. 242
- `test_pending_order_waits_for_fresh_price_after_open()` – Z. 265: Yahoo liefert Xetra ~15 Min. verzögert: zur Eröffnung ist der Kurs noch vom Vortag. Der Auftrag muss warten statt abgelehnt zu werden und bis zum nächsten Tag verloren zu gehen.

## `tests/test_longrun.py` (58 Zeilen)
Fahrplan Testfall M (Last und Langzeit), beschleunigt: viele Live-Takte hintereinander.
- Konstanten: `UTC` (Z. 13)
- `test_3000_live_ticks_stable_memory_no_duplicates(tmp_path)` – Z. 16

## `tests/test_maker_v18.py` (368 Zeilen)
Kraken „Limit zuerst“ (Maker 0,25 % statt 0,40 %): Rest nach Wartezeit als Market, Notfälle sofort Market.
- Konstanten: `UTC` (Z. 16), `T0` (Z. 17)
- **class `BookKraken`** – Z. 20: Kraken-Attrappe mit Orderbuch-Zuständen je Auftragsnummer.
  - `__init__()` Z. 23
  - `__call__(method, url, headers, body, timeout)` Z. 29
- `_broker(fake, clock)` – Z. 59
- `test_strategy_order_goes_post_only_at_best_price_then_rest_as_market()` – Z. 64
- `test_fully_filled_as_maker_needs_no_market_order()` – Z. 88
- `test_post_only_rejected_by_kraken_falls_back_to_market_at_once()` – Z. 100
- `test_emergency_and_manual_orders_go_straight_to_market()` – Z. 110
- `test_cancel_during_limit_phase_sends_no_market_rest()` – Z. 118
- `test_short_cover_keeps_margin_flags_in_both_legs()` – Z. 129
- `test_maker_first_off_sends_market()` – Z. 140
- **class `LedgerKraken`**(BookKraken) – Z. 149
  - `__init__(withdraw, ledger_ok)` Z. 150
  - `__call__(method, url, headers, body, timeout)` Z. 154
- `test_withdraw_permission_is_detected()` – Z. 173
- `test_rollover_fees_from_kraken_ledger()` – Z. 178
- `_own_engine(broker)` – Z. 187
- `test_reconcile_takes_over_short_closed_outside_traid()` – Z. 195
- `test_reconcile_long_sold_by_hand()` – Z. 212
- `test_actual_margin_costs_replace_estimate()` – Z. 225
- `broker_now()` – Z. 240
- `test_trial_trade_buys_minimum_and_sells_it_again(monkeypatch, tmp_path)` – Z. 246
- `test_trial_trade_refused_when_budget_too_small(monkeypatch, tmp_path)` – Z. 287
- `test_error_pause_resumes_by_itself_but_manual_pause_stays()` – Z. 302
- `test_keep_awake_is_harmless_off_windows()` – Z. 320
- `_crypto_rows(buy, sell, days)` – Z. 326
- `test_short_term_crypto_gain_taxed_at_personal_rate_with_exemption_limit()` – Z. 333
- `test_forward_check_simulates_the_same_month_and_report_shows_it()` – Z. 345

## `tests/test_maximal_v19.py` (173 Zeilen)
Version 1.9: Stufe „Maximal“ (Hebel nach Internet-Stimmung), Stimmungsdaten, Nachrichten-Radar.
- Konstanten: `UTC` (Z. 17), `RSS` (Z. 117)
- `clean_sentiment()` – Z. 21
- `test_sentiment_store_value_mean_and_asset_mapping()` – Z. 28
- `test_refresh_uses_cache_and_offline_flag(tmp_path, monkeypatch)` – Z. 39
- `_targets(symbol, closes, params, fng)` – Z. 56
- `test_greed_boost_doubles_size_only_in_uptrend_with_greed()` – Z. 71
- `test_sentiment_rules_never_apply_without_params()` – Z. 83
- `test_maximal_preset_uses_leverage_by_mood_and_falls_back_without_leverage()` – Z. 92
- `test_config_hash_unchanged_by_new_sections()` – Z. 108
- `test_feed_parsing_and_buzzword_classification()` – Z. 129
- `test_engine_blocks_new_buys_after_news_alarm_but_allows_selling()` – Z. 145
- `test_news_tick_is_off_by_default_and_in_backtests()` – Z. 168

## `tests/test_money_fees.py` (74 Zeilen)
- `test_decimal_conversion_avoids_float_errors()` – Z. 9
- `test_round_qty_always_down_towards_zero()` – Z. 19
- `test_german_formatting()` – Z. 26
- `test_fee_profiles(profile, notional, expected)` – Z. 46
- `test_fee_zero_notional_is_free()` – Z. 50
- `test_affordable_notional_matches_roadmap_example()` – Z. 55
- `test_execution_model_spread_and_slippage()` – Z. 62
- `test_financing_costs()` – Z. 69

## `tests/test_oberflaeche_v40.py` (421 Zeilen)
Version 4.0: neue Oberfläche (HTML/CSS/JS im eigenen Fenster), Alarme, Schutzregeln, Kennzahlen.
- Konstanten: `UTC` (Z. 28)
- `home(tmp_home, monkeypatch)` – Z. 32
- `server(home)` – Z. 42
- `call(srv, path, token, body, host, raw)` – Z. 50
- `test_server_only_local_with_token_and_strict_headers(server)` – Z. 69
- `test_static_files_complete_and_attributed()` – Z. 94
- `test_login_lists_accounts_checks_pin_and_creates_simulations(server, home)` – Z. 108
- `test_without_window_traid_falls_back_to_classic(home, monkeypatch)` – Z. 134
- `test_levels_payload_from_measured_numbers()` – Z. 152
- `test_timetravel_and_chart_payloads(home)` – Z. 160
- `test_analysis_payload_and_new_metrics()` – Z. 188
- `test_report_preview_escapes_text()` – Z. 204
- `test_alerts_validate_fire_once_and_rearm_daily(tmp_path)` – Z. 210
- `test_engine_reports_alert_once_and_never_in_time_travel(home)` – Z. 231
- `_risk()` – Z. 267
- `_snap(cash)` – Z. 276
- `test_price_band_rejects_typos_in_limits()` – Z. 285
- `test_repeat_throttle_stops_order_loops_but_allows_selling()` – Z. 297
- **class `_Window`** – Z. 317
  - `__init__()` Z. 320
  - `alive()` Z. 323
  - `focus()` Z. 326
  - `close()` Z. 329
- `test_app_runs_hidden_and_takes_commands_from_the_new_interface(home)` – Z. 334

## `tests/test_phone_v25.py` (182 Zeilen)
Version 2.5: Handy-Webseite (Zugangscode, Status, Befehle), E-Mail-Benachrichtigung, Stummschalten.
- `_get(url, data)` – Z. 14
- `server()` – Z. 21
- `test_web_server_needs_access_code(server)` – Z. 36
- `test_web_commands_only_known_ones(server)` – Z. 49
- `test_second_server_on_same_port_is_refused(server)` – Z. 63
- `test_token_and_port_rules()` – Z. 70
- `test_web_settings_do_not_change_trading_hash()` – Z. 77
- **class `FakeSMTP`** – Z. 85
  - `__init__(server, port)` Z. 88
  - `__enter__()` Z. 91
  - `__exit__(*exc)` Z. 94
  - `login(user, password)` Z. 97
  - `send_message(mail)` Z. 100
- `test_email_goes_to_self_when_no_recipient(monkeypatch)` – Z. 104
- `test_muted_notifications_send_nothing()` – Z. 116
- `test_app_web_commands_run_in_ui_thread(tmp_home, monkeypatch)` – Z. 138

## `tests/test_portfolio.py` (93 Zeilen)
- `fill(symbol, side, qty, price, fee, n)` – Z. 11
- `test_long_round_trip_with_fees_roadmap_case_A()` – Z. 16
- `test_short_sale_keeps_equity_and_profits_when_price_falls()` – Z. 29
- `test_leveraged_long_borrows_cash()` – Z. 45
- `test_flip_long_to_short_realizes_and_opens_rest()` – Z. 58
- `test_partial_close_keeps_entry_price()` – Z. 68
- `test_split_and_dividend_roadmap_case_E()` – Z. 78
- `test_short_pays_dividend()` – Z. 90

## `tests/test_real_money_v16.py` (225 Zeilen)
Echtes Geld mit kleinem Budget (10 €): eigene Bestände, Mindestmengen, Testauftrag.
- Konstanten: `UTC` (Z. 21), `NOW` (Z. 22)
- **class `FakeExchange`**(Broker) – Z. 25: Echtgeld-Broker-Attrappe: Konto mit eigenem (fremdem) Bitcoin-Bestand, sofortige Ausführung.
  - `__init__(btc, cash)` Z. 30
  - `is_paper_account()` Z. 38
  - `account()` Z. 41
  - `submit_order(order)` Z. 47
  - `cancel_order(order_id)` Z. 57
  - `cancel_all()` Z. 60
  - `open_orders()` Z. 63
  - `poll_fills()` Z. 66
  - `close_all_positions()` Z. 70
  - `min_qty(symbol)` Z. 73
- `_engine(broker, store)` – Z. 77
- `test_own_holdings_are_never_touched()` – Z. 89
- `test_kill_switch_sells_only_traid_holdings_across_restarts()` – Z. 105
- `test_minimum_quantity_and_dust()` – Z. 122
- `test_foreign_trades_are_not_counted()` – Z. 132
- `test_kraken_test_order_uses_validate()` – Z. 142
- `test_kraken_config_uses_supertrend_and_kraken_fees()` – Z. 152
- `test_display_and_risk_limits_use_traid_share_only()` – Z. 160
- `test_crypto_trades_on_weekend_in_xetra_basket()` – Z. 176
- `test_tax_hold_postpones_profitable_crypto_sale_before_one_year()` – Z. 205

## `tests/test_reports.py` (58 Zeilen)
Tagesbericht, Lernjournal und Diagnosepaket.
- Konstanten: `UTC` (Z. 16)
- `test_daily_report_explains_what_happened_and_what_went_wrong(tmp_home)` – Z. 19
- `test_recurring_problems_are_detected()` – Z. 53

## `tests/test_reports_v24.py` (68 Zeilen)
Version 2.4: Testbericht zum Weitergeben (Konto und Zeitreise) – vollständig, kompakt, ohne Geheimnisse.
- Konstanten: `UTC` (Z. 11)
- `_run()` – Z. 14
- `test_report_contains_everything_needed_to_improve_the_algorithm(tmp_path)` – Z. 28
- `test_report_stays_compact_for_many_trades()` – Z. 44
- `test_report_uses_time_travel_benchmark()` – Z. 51
- `test_controller_saves_report_for_the_account(tmp_home)` – Z. 58

## `tests/test_research_v21.py` (198 Zeilen)
Version 2.1: Ideen aus anderen Programmen und veröffentlichten Strategien – nachgebaut und gemessen.
- Konstanten: `UTC` (Z. 21)
- `_bars(symbol, closes, spread)` – Z. 24
- `_run(strategy, bars, qty)` – Z. 30
- `test_adx_high_in_trend_low_in_sideways_market()` – Z. 40
- `test_entry_filters_are_off_by_default_and_do_not_change_signals()` – Z. 49
- `test_adx_gate_blocks_new_entry_in_weak_trend_but_keeps_running_position()` – Z. 58
- `test_cooldown_waits_after_exit()` – Z. 72
- `test_long_momentum_filter_requires_price_above_past()` – Z. 85
- `_haa_universe(n, tip_up, stocks_up)` – Z. 94
- `_weights(strategy, uni)` – Z. 109
- `test_haa_attack_mode_top4_with_absolute_momentum_replacement()` – Z. 117
- `test_haa_defense_mode_when_canary_falls()` – Z. 127
- `test_haa_replaces_negative_picks_with_safe_asset()` – Z. 134
- `test_haa_waits_for_twelve_months_of_history()` – Z. 142
- `test_momentum_13612_is_average_of_four_horizons()` – Z. 148
- `test_tsmom_multi_horizon_full_size_and_weekly()` – Z. 154
- `test_high_boost_gives_full_size_only_near_year_high()` – Z. 163
- `test_research_params_are_hidden_in_settings_but_usable_in_research()` – Z. 174
- `test_param_editor_shows_only_regular_params()` – Z. 184

## `tests/test_risk.py` (133 Zeilen)
- Konstanten: `UTC` (Z. 11), `NOW` (Z. 12)
- `snap(cash, equity, positions)` – Z. 15
- `rm(**kw)` – Z. 24
- `o(side, qty, symbol, oid)` – Z. 31
- `test_risk_reducing_detection()` – Z. 35
- `test_cash_account_requires_fees_and_sell_reserve()` – Z. 43
- `test_roadmap_case_K_two_signals_together_over_limit()` – Z. 50
- `test_leverage_limit_and_short_permission()` – Z. 62
- `test_daily_loss_lock_blocks_new_risk_but_allows_closing()` – Z. 72
- `test_drawdown_lock_needs_manual_reset()` – Z. 85
- `test_market_hours_and_data_age()` – Z. 97
- `test_max_order_value_and_orders_per_day()` – Z. 106
- `test_pdt_protection()` – Z. 115
- `test_capital_limit_caps_traid_budget_on_big_account()` – Z. 124: Brokerkonto mit 10.000 €, TRAID darf nur 50 € nutzen.

## `tests/test_robust_v27.py` (113 Zeilen)
Version 2.7: Schutz in unbekannten Lagen – Kursprüfung gegen Datenfehler (und weitere Schutzregeln).
- Konstanten: `UTC` (Z. 17)
- `_closes(n, start, daily)` – Z. 20
- `test_plausible_accepts_normal_moves_and_rejects_glitches()` – Z. 24
- `test_guard_drops_glitch_and_confirms_real_new_level()` – Z. 32
- `_bars(symbol, n, glitch_at, factor)` – Z. 41
- `test_backtest_ignores_one_day_glitch(check)` – Z. 53
- `test_price_check_does_not_change_old_hashes()` – Z. 74
- `test_self_check_automatic_only_where_measured_free()` – Z. 79
- `test_self_check_halves_positions_when_depot_lags_and_reports_it()` – Z. 95

## `tests/test_server_v31.py` (182 Zeilen)
Version 3.1: Server-Betrieb ohne PC – Konto umziehen, Handy-Seite und Befehle ohne Oberfläche, Kommandozeile.
- Konstanten: `ROOT` (Z. 24)
- `home(tmp_home, monkeypatch)` – Z. 28
- `test_export_and_import_account_with_ledger(home, tmp_path, monkeypatch)` – Z. 34
- `test_import_rejects_foreign_or_dangerous_files(home, tmp_path)` – Z. 56
- `_empty_zip(tmp_path)` – Z. 74
- `test_server_modules_need_no_window_library()` – Z. 81
- **class `FakeEngine`** – Z. 88
  - `__init__()` Z. 89
  - `snapshot()` Z. 93
  - `pause()` Z. 96
  - `resume()` Z. 99
  - `emit(*a, **k)` Z. 102
  - `stop(flatten, resumable)` Z. 105
  - `run_live()` Z. 108
- `_free_port()` – Z. 112
- `test_serve_runs_phone_page_and_handles_commands(home)` – Z. 118
- `_post_commands(port, cfg, results)` – Z. 148
- `test_cli_new_account_list_and_phone_address(home)` – Z. 166

## `tests/test_short_v17.py` (297 Zeilen)
Short (Version 1.7): Kraken-Margin, eigene Bestände, Strategie-Filter, kein Aufstocken.
- Konstanten: `UTC` (Z. 21)
- **class `MarginKraken`**(FakeKraken) – Z. 25: Wie FakeKraken, dazu eine offene Margin-Short-Position: 0,0002 BTC, eröffnet bei 45.000 €.
  - `__call__(method, url, headers, body, timeout)` Z. 28
- `_orders_sent(fake)` – Z. 39
- `test_kraken_short_uses_margin_and_cover_is_reduce_only()` – Z. 43
- `test_kraken_refuses_margin_when_short_is_off()` – Z. 55
- `test_kraken_account_counts_margin_short_separately_from_spot()` – Z. 64
- `test_kraken_kill_covers_short_and_sells_only_managed_spot()` – Z. 75
- `test_kraken_short_test_order_validates_margin()` – Z. 85
- **class `MarginExchange`**(FakeExchange) – Z. 98: Konto mit 0,1 eigenem BTC (Spot) – Shorts liegen getrennt als Margin-Position (wie Kraken).
  - `__init__()` Z. 101
  - `submit_order(order)` Z. 105
  - `account()` Z. 117
  - `short_positions()` Z. 129
- `_engine(broker, store)` – Z. 133
- `test_short_with_own_bitcoin_in_account_uses_margin_and_survives_restart()` – Z. 146
- `test_own_coins_do_not_block_traid_short_or_buy()` – Z. 168
- `test_short_is_never_increased_after_a_drop_but_reduced_after_a_rise()` – Z. 182
- `test_own_borrow_fee_is_estimated_for_traid_shorts()` – Z. 200
- `test_kraken_with_short_checkbox_is_valid_and_uses_filtered_short()` – Z. 217
- `test_short_without_crypto_keeps_stock_borrow_rate()` – Z. 229
- `test_kraken_leverage_still_refused()` – Z. 237
- `_bars(symbol, closes, start)` – Z. 248
- `_targets(symbol, closes, params, allow_short)` – Z. 253
- `test_short_only_below_the_price_of_a_year_ago()` – Z. 264
- `test_short_crypto_only_never_shorts_etfs()` – Z. 280
- `test_supertrend_without_short_params_behaves_as_before()` – Z. 286

## `tests/test_simulator.py` (165 Zeilen)
- Konstanten: `UTC` (Z. 12), `T0` (Z. 13), `NO_COST` (Z. 14)
- `sim(cash, fees, lev, short, frac, ex, cal)` – Z. 17
- `order(oid, side, qty, typ, limit, stop, at, tif)` – Z. 22
- `test_market_order_fills_at_next_bar_open_not_signal_close()` – Z. 27
- `test_roadmap_case_A_fees_in_euro()` – Z. 36
- `test_roadmap_case_B_no_whole_share_for_10_euro()` – Z. 49
- `test_short_rejected_without_permission_and_allowed_with()` – Z. 60
- `test_limit_buy_fills_only_when_price_reaches_limit()` – Z. 72
- `test_stop_sell_triggers_with_gap_at_open()` – Z. 82
- `test_cash_account_reduces_quantity_on_gap_instead_of_overdraft()` – Z. 92
- `test_leverage_limit_enforced_at_fill()` – Z. 106
- `test_margin_call_liquidates()` – Z. 116
- `test_financing_charged_per_day()` – Z. 129
- `test_day_order_expires_after_first_session()` – Z. 140
- `test_live_price_processing_uses_bid_ask()` – Z. 152
- `test_close_all_positions()` – Z. 159

## `tests/test_storage_data.py` (262 Zeilen)
- Konstanten: `UTC` (Z. 20)
- `new_run(store, run_id)` – Z. 25
- `test_schema_created_once_and_runs_are_separate(tmp_path)` – Z. 31
- `test_record_fill_is_atomic_and_idempotent_roadmap_case_H(tmp_path)` – Z. 45
- `test_backup_restores_same_balance_roadmap_case_L(tmp_path)` – Z. 55
- `test_bars_saved_once(tmp_path)` – Z. 67
- `test_csv_roadmap_format_with_quarantine_roadmap_case_E()` – Z. 76
- `test_csv_generic_yahoo_export_with_symbol_parameter()` – Z. 95
- `test_csv_german_decimal_comma()` – Z. 101
- `test_calendar_holidays_and_sessions()` – Z. 108
- `test_synthetic_is_deterministic_and_valid()` – Z. 129
- `test_yahoo_parsing_with_fake_transport()` – Z. 140
- `test_http_client_retries_get_but_never_post()` – Z. 159
- `test_flat_prices_give_expected_signals()` – Z. 180
- `test_trend_and_breakout_follow_direction()` – Z. 190
- `test_ml_strategy_uses_only_past_data()` – Z. 200
- `test_strategy_param_validation()` – Z. 214
- `test_config_roundtrip_and_validation(tmp_home)` – Z. 224
- `test_schema_migration_keeps_history_and_makes_backup(tmp_path)` – Z. 242: Fahrplan Aufgabe 19: Update bewahrt Salden und Historie; vor dem Schemawechsel wird gesichert.

## `tests/test_stufen_v35.py` (117 Zeilen)
Version 3.5: Stufen bereinigt – nur was gemessen etwas bringt, von ruhig nach riskant.
- `home(tmp_home, monkeypatch)` – Z. 20
- `test_only_useful_levels_are_offered_in_risk_order()` – Z. 26
- `test_each_level_is_recognized_and_blends_have_their_share()` – Z. 37
- `test_blends_trade_as_building_blocks()` – Z. 53
- `_account_with(key, mode)` – Z. 66
- `test_simulations_switch_to_the_better_successor(home, old, new)` – Z. 79
- `test_real_money_never_switches_by_itself(home)` – Z. 91
- `test_defaults_without_account_and_new_accounts_stay_untouched(home, tmp_path)` – Z. 98
- `test_cli_offers_only_the_new_levels(home, capsys)` – Z. 106
- `test_hashes_unchanged()` – Z. 115

## `tests/test_stufenwechsel_v41.py` (498 Zeilen)
Version 4.1: Stufe wechseln, ohne alles zu verkaufen.
- Konstanten: `UTC` (Z. 27)
- **class `Fixed`**(Strategy) – Z. 30: Feste Ziel-Anteile je Wert – für nachrechenbare Umstellungen.
  - `__init__(targets, key)` Z. 35
  - `warmup_bars()` Z. 42
  - `on_bar(ctx, bars)` Z. 45
  - `export_state()` Z. 49
  - `import_state(state)` Z. 52
- **class `Feed`**(DataProvider) – Z. 56
  - `__init__(bars)` Z. 59
  - `history(symbol, interval, start, end)` Z. 62
  - `latest_quote(symbol)` Z. 65
- `_days(n, start)` – Z. 69
- `_feed()` – Z. 78
- `_cfg(symbols)` – Z. 88
- `_engine(store, feed, clock, symbols, targets, key)` – Z. 99
- `_first_level(store, feed, clock, symbols, targets)` – Z. 106: Stufe 1 kauft ein; danach wird das Programm „geschlossen“ (Lauf bleibt, Bestand bleibt).
- `_switched(store, feed, clock, run, symbols, targets, key, running)` – Z. 119
- `test_switch_keeps_shared_values_sells_only_old_ones_and_buys_new()` – Z. 128
- `test_old_values_wait_while_paused_and_crypto_sells_on_weekends()` – Z. 157
- `test_bought_by_hand_stays_untouched_but_gets_current_prices()` – Z. 180
- `test_state_of_another_strategy_is_not_loaded_after_a_switch()` – Z. 204
- `_pos(qty, avg, last)` – Z. 216
- `test_plan_shows_what_stays_what_is_sold_and_what_is_new()` – Z. 220
- `test_plan_calls_only_really_new_values_new()` – Z. 255: Werte, die schon zur alten Stufe gehörten und nur gerade nicht im Depot sind, sind nicht „neu“ (4.2).
- `test_kraken_levels_share_bitcoin_and_ether_so_nothing_is_sold()` – Z. 270
- `test_store_knows_what_traid_traded_itself()` – Z. 280
- `test_real_money_confirmation_lists_what_a_switch_will_sell()` – Z. 295: Broker-Konto: Vor dem Start mit echtem Geld steht in der Bestätigung, welche selbst gekauften Werte nach einem Stufenwechsel verkauft werden – von Hand gekaufte Werte nicht.
- `home(tmp_home, monkeypatch)` – Z. 318
- **class `_Window`** – Z. 327
  - `__init__()` Z. 328
  - `alive()` Z. 331
  - `focus()` Z. 334
  - `close()` Z. 337
- **class `RisingFeed`**(DataProvider) – Z. 341: Gleichmäßig steigende Tageskurse bis gestern – jede Trendregel kauft, egal an welchem Tag der Test läuft.
  - `__init__()` Z. 345
  - `history(symbol, interval, start, end)` Z. 349
  - `latest_quote(symbol)` Z. 359
- `_pump(app, until, seconds)` – Z. 363
- `test_switch_from_the_new_interface_keeps_the_depot(home, monkeypatch)` – Z. 373: Konto mit Bestand: Vorschau, Wechsel mit einem Klick – gleiches Kassenbuch, nur Werte der alten Stufe weg.
- `test_classic_dialog_shows_the_preview(home)` – Z. 455

## `tests/test_tagesbetrieb_v32.py` (194 Zeilen)
Version 3.2: Tagesbetrieb – TRAID wacht kurz auf, handelt einmal, schreibt den Stand und schläft wieder (z. B. per GitHub Actions in einem privaten Projekt: kostenlos, ohne Kreditkarte, ohne VPN).
- Konstanten: `ROOT` (Z. 19), `TEMPLATE` (Z. 20)
- `depot(tmp_home, monkeypatch)` – Z. 24: Clever-Konto mit künstlichen Kursen (kein Netz) und abgefangenen Handy-Nachrichten.
- `_tick(tmp_path, aktion, github)` – Z. 47
- `test_words_from_the_phone_become_commands()` – Z. 53
- `test_tick_trades_once_keeps_depot_and_writes_status(depot, tmp_path)` – Z. 62
- `test_pause_survives_runs_until_resumed(depot, tmp_path)` – Z. 85
- `test_mute_is_saved_and_silences_messages(depot, tmp_path)` – Z. 94
- `test_unknown_word_still_updates_the_status(depot, tmp_path, monkeypatch)` – Z. 103
- `test_real_money_never_runs_in_the_daily_mode(depot, tmp_path)` – Z. 110
- `test_repeated_messages_are_held_back_across_runs(depot)` – Z. 118
- `test_daily_report_comes_on_the_first_run_of_a_new_day(depot, tmp_path)` – Z. 132
- `test_cli_has_tick_command()` – Z. 145
- `test_workflow_template_text_checks()` – Z. 151
- `test_workflow_template_is_safe_and_complete()` – Z. 160
- `test_tick_module_needs_no_window_library()` – Z. 184
- `test_hashes_unchanged()` – Z. 191

## `tests/test_timetravel_v20.py` (125 Zeilen)
Version 2.0: Zeitreise (echter Programmablauf mit künstlicher Uhr), Wiedergabe ohne Blick in die Zukunft, Werte-Tabelle.
- Konstanten: `UTC` (Z. 20)
- **class `WaveData`**(DataProvider) – Z. 23: Tageskerzen für jedes Symbol: erst steigend, dann fallend, dann wieder steigend.
  - `history(symbol, interval, start, end)` Z. 26
- `offline()` – Z. 42
- `test_replay_never_shows_the_future()` – Z. 49
- `_run(tt, timeout)` – Z. 69
- `test_time_travel_runs_real_engine_separately_and_summarises()` – Z. 77
- `test_time_travel_pause_resume_and_stop()` – Z. 96
- `test_time_travel_rejects_wrong_dates()` – Z. 116
- `test_display_quotes_only_while_running()` – Z. 121

## `tests/test_ui_smoke.py` (31 Zeilen)
Startet die Oberfläche einmal unsichtbar (nur wenn Tk und ein Bildschirm vorhanden sind).
- `test_all_views_render(tmp_home)` – Z. 10

## `tests/test_ui_v24.py` (110 Zeilen)
Version 2.4: Einstellungen mit Reitern (Simulation/Echtgeld getrennt), Konten-Vergleich, Vergleichskonto mit Risikostufe, Handel mit Vorschau, Nachrichten-Nutzung, Risiko-Erklärungen.
- `no_account(tmp_home, monkeypatch)` – Z. 13
- `test_compare_account_gets_risk_preset_without_wizard(no_account)` – Z. 19
- `test_account_rows_show_value_and_result(no_account)` – Z. 27
- `_app(account)` – Z. 43
- `test_settings_tabs_separate_simulation_and_real_money(no_account)` – Z. 55
- `test_live_account_has_real_money_tab_with_checklist(no_account)` – Z. 76
- `test_trade_preview_in_euro_and_news_usage_text(no_account)` – Z. 93

## `tests/test_zeitreise_v40.py` (162 Zeilen)
Version 4.0: Zeitreise zeigt ihr Ergebnis sofort (kein Fensterwechsel nötig), ganze Kurve, richtige Kennzahlen.
- Konstanten: `UTC` (Z. 21)
- **class `LongWave`**(WaveData) – Z. 24: Wie WaveData, aber auch Jahre vor 2023 mit positiven Kursen (lange Reisen mit Vorlauf).
  - `history(symbol, interval, start, end)` Z. 27
- `offline()` – Z. 34
- `test_thin_curve_keeps_start_end_and_extremes()` – Z. 41
- `test_long_time_travel_reports_whole_period()` – Z. 53: Vorher: Anzeige nur die letzten 5000 Punkte – eine Reise ab 2019 begann im Bild 2023, Rückgang und Zahl der Käufe/Verkäufe stimmten nicht.
- `test_hold_pauses_the_calculation_while_the_window_draws()` – Z. 70
- `test_maximum_speed_leaves_room_for_the_window()` – Z. 88: Bei Tempo „Maximum“ muss ein zweiter Thread (die Oberfläche) regelmäßig drankommen.
- `test_window_shows_result_without_focus_change(tmp_home, monkeypatch)` – Z. 122

## `tests/test_zukunft_v36.py` (125 Zeilen)
Version 3.6: zukunftsfest (Schwankungs-Bremse in der Maximal-Regel) und Oberfläche in Alltagssprache.
- Konstanten: `UTC` (Z. 20)
- `test_maximal_rule_brakes_wild_assets_in_every_level()` – Z. 23
- `_last_signal(params, bars)` – Z. 40: Regel Tag für Tag füttern (sie baut ihre Linie schrittweise auf) und das letzte Signal liefern.
- `test_brake_only_acts_above_80_percent_volatility()` – Z. 48
- `test_hashes_unchanged()` – Z. 59
- `test_fill_notice_reads_like_a_sentence()` – Z. 65
- `test_engine_hands_fill_details_to_the_window()` – Z. 78
- `test_activity_page_shows_what_matters_in_words()` – Z. 94
- `test_recent_orders_name_first_and_allocation_rows()` – Z. 109
