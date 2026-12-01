"""Tagesbericht, Lernjournal und Diagnosepaket."""
import zipfile
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from conftest import make_bars
from test_engine import FakeLive, cfg_for, engine

from traid.diagnostics import create_bundle
from traid.engine import ManualOrderRequest
from traid.money import D
from traid.report import load_journal, recurring, write_report
from traid.storage import Store
from traid.strategies import create_strategy

UTC = timezone.utc


def test_daily_report_explains_what_happened_and_what_went_wrong(tmp_home):
    store = Store(tmp_home / "r.db")
    cfg = cfg_for(mode="paper", interval="5m", trading__allow_short=True, fee_profile="trade_republic",
                  starting_cash=20.0)
    start = datetime(2025, 1, 6, 9, 0, tzinfo=UTC)
    bars = make_bars("X", [10] * 20, start=start, step=timedelta(minutes=5))
    now = {"t": start + timedelta(minutes=100)}
    eng = engine(cfg, create_strategy("manual"), store=store, data=FakeLive(bars), clock=lambda: now["t"])
    run = eng.start_run()
    eng.warmup()
    eng.live_tick()
    assert eng._do_manual(ManualOrderRequest("X", "buy", qty=D("1")))[0]
    ok, reason = eng._do_manual(ManualOrderRequest("X", "buy", qty=D("0.85")))  # zu wenig Cash inkl. Gebühren
    assert not ok
    assert eng._do_manual(ManualOrderRequest("X", "sell", qty=D("1")))[0]
    eng._flush_equity()
    path, analysis = write_report(store, run, start.date(), cfg, eng.snapshot() or None, {"text": "lernt"})
    text = path.read_text(encoding="utf-8")
    for heading in ("## Ergebnis", "## Was ist passiert?", "## Was lief schief?", "## Was lief gut?",
                    "## Was TRAID daraus lernt"):
        assert heading in text
    assert "Gekauft 1 × X" in text and "Verkauft 1 × X" in text
    assert "abgelehnt: Geld reicht nicht" in text and "Gebührenfrei" in text     # Problem + Tipp
    assert analysis["day_pnl"] == Decimal("-2.00")                                  # 2 × 1 € Gebühr
    journal = load_journal(run)
    assert journal and journal[-1]["rejected"] == 1
    # erneut schreiben ersetzt den Tageseintrag statt ihn zu verdoppeln
    write_report(store, run, start.date(), cfg)
    assert len(load_journal(run)) == 1
    bundle = create_bundle(store, cfg, tmp_home)
    names = zipfile.ZipFile(bundle).namelist()
    assert "zusammenfassung.json" in names and any(n.startswith("berichte/") for n in names)


def test_recurring_problems_are_detected():
    journal = [{"problems": ["2× Auftrag abgelehnt: Geld reicht nicht"]},
               {"problems": ["1× Auftrag abgelehnt: Geld reicht nicht"]},
               {"problems": []}]
    rec = recurring(journal)
    assert rec and "Geld reicht nicht" in rec[0] and "2 der letzten 3" in rec[0]
