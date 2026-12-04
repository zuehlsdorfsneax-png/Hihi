"""Version 3.5: Stufen bereinigt – nur was gemessen etwas bringt, von ruhig nach riskant.

Messung (research/ergebnisse/v35_stufen.txt): Backtest mit Vorlauf in drei Zeiträumen, Live-Simulation, Prüfstand.
Entfernt: Ausgewogen, Mehr Wachstum (= einfach Halten), Auch mal Risiko, Turbo. Neu: Ruhig (15 %), Mutig (50 %)."""
from __future__ import annotations

import json
from argparse import Namespace

import pytest

from traid import accounts as acc
from traid import config as config_mod
from traid.config import (OFFERED_PRESETS, PRESET_FACTS, RISK_PRESETS, AppConfig, AutopilotConfig, apply_risk_preset,
                          effective_config, load_config, matching_preset, preset_sleeves, save_config,
                          self_check_on, set_active_account)


@pytest.fixture
def home(tmp_home, monkeypatch):
    monkeypatch.setattr(config_mod, "_ACTIVE_ACCOUNT", [None])
    monkeypatch.delenv("TRAID_ACCOUNT", raising=False)
    return tmp_home


def test_only_useful_levels_are_offered_in_risk_order():
    assert OFFERED_PRESETS == ["sicher", "ruhig", "clever", "mutig", "maximal"]
    for key in ("ausgewogen", "wachstum", "riskant", "turbo"):
        assert key not in OFFERED_PRESETS and RISK_PRESETS[key]["retired"] in OFFERED_PRESETS
        assert "nicht mehr angeboten" in RISK_PRESETS[key]["name"]
    names = [RISK_PRESETS[k]["name"].split(" (")[0] for k in OFFERED_PRESETS]
    assert names == ["Sicher", "Ruhig", "Clever", "Mutig", "Maximal"]
    for key in OFFERED_PRESETS:
        assert "Live-Simulation" in PRESET_FACTS[key]


def test_each_level_is_recognized_and_blends_have_their_share():
    shares = {}
    for key in RISK_PRESETS:
        ap = apply_risk_preset(AutopilotConfig(), key)
        assert matching_preset(ap) == key
        sleeves = preset_sleeves(ap)
        if sleeves:
            shares[key] = dict(sleeves)["maximal"]
            assert abs(sum(s for _, s in sleeves) - 1) < 1e-9
    assert shares == {"ruhig": 0.15, "clever": 0.3, "mutig": 0.5}
    # bestehende Clever-Depots (ohne Feld „mix“) bleiben Clever
    legacy = apply_risk_preset(AutopilotConfig(), "clever")
    legacy.mix = 0.0
    assert matching_preset(legacy) == "clever"


def test_blends_trade_as_building_blocks():
    for key, share in (("ruhig", 0.15), ("mutig", 0.5)):
        cfg = AppConfig()
        apply_risk_preset(cfg.autopilot, key)
        eff = effective_config(cfg)
        assert eff.strategy.name == "bausteine" and eff.validate() == []
        parts = {p["preset"]: p["share"] for p in eff.strategy.params["sleeves"]}
        assert parts == {"maximal": share, "sicher": round(1 - share, 4)}
        assert self_check_on(cfg.autopilot)                      # gemessen mit Selbstkontrolle
    assert not self_check_on(apply_risk_preset(AutopilotConfig(), "sicher"))
    assert not self_check_on(apply_risk_preset(AutopilotConfig(), "maximal"))


def _account_with(key, mode="paper"):
    a = acc.create_account(f"Depot {key}", mode, 10000 if mode == "paper" else 0)
    cfg = load_config(a.folder / "settings.json")
    apply_risk_preset(cfg.autopilot, key)
    cfg.mode = mode
    save_config(cfg, a.folder / "settings.json")
    a.needs_setup = False
    acc.save_meta(a)
    return a


@pytest.mark.parametrize("old,new", [("ausgewogen", "ruhig"), ("wachstum", "ruhig"), ("riskant", "clever"),
                                     ("turbo", "mutig")])
def test_simulations_switch_to_the_better_successor(home, old, new):
    a = _account_with(old)
    set_active_account(a.id)
    cfg = load_config()
    assert matching_preset(cfg.autopilot) == new
    note = " ".join(cfg._notes)
    assert "gibt es nicht mehr" in note and RISK_PRESETS[new]["name"].split(" (")[0] in note
    assert ("Krypto" in note) == (old in ("ausgewogen", "wachstum"))     # Hinweis, wenn neu Krypto dabei ist
    saved = json.loads((a.folder / "settings.json").read_text(encoding="utf-8"))
    assert saved["autopilot"]["mix"] == RISK_PRESETS[new].get("mix", 0.0)   # gleich gespeichert


def test_real_money_never_switches_by_itself(home):
    a = _account_with("turbo", mode="live")
    set_active_account(a.id)
    cfg = load_config()
    assert matching_preset(cfg.autopilot) == "turbo" and not getattr(cfg, "_notes", None)


def test_defaults_without_account_and_new_accounts_stay_untouched(home, tmp_path):
    path = save_config(AppConfig(symbols=["SAP.DE"]), tmp_path / "s.json")
    assert load_config(path).config_hash() == AppConfig(symbols=["SAP.DE"]).config_hash()
    fresh = acc.create_account("Neu", "paper", 1000)              # Assistent noch offen: nichts umstellen
    set_active_account(fresh.id)
    assert not getattr(load_config(), "_notes", None)


def test_cli_offers_only_the_new_levels(home, capsys):
    from traid.cli import cmd_account_new
    base = dict(geld=1000.0, ntfy=False, echtgeld=None, budget=None, max_auftrag=None, short=False)
    assert cmd_account_new(Namespace(name="Alt", stufe="turbo", **base)) == 2
    assert "Nachfolger: mutig" in capsys.readouterr().out
    assert cmd_account_new(Namespace(name="Neu", stufe="mutig", **base)) == 0
    assert acc.list_accounts()[0].risk.startswith("Mutig")


def test_hashes_unchanged():
    assert AppConfig().legacy_hash() == "6d023d8e36e27018"
    assert effective_config(AppConfig()).legacy_hash() == "230b56ff1ed8ddf2"
