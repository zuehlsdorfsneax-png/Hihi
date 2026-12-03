import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from traid.models import Bar  # noqa: E402

UTC = timezone.utc


def make_bars(symbol: str, closes, start: datetime | None = None, step: timedelta = timedelta(days=1),
              opens=None, spread: float = 0.0) -> list[Bar]:
    start = start or datetime(2025, 1, 6, 8, 0, tzinfo=UTC)  # Montag, 09:00 Berlin
    bars = []
    for i, c in enumerate(closes):
        c = Decimal(str(c))
        o = Decimal(str(opens[i])) if opens is not None else c
        hi = max(o, c) + Decimal(str(spread))
        lo = min(o, c) - Decimal(str(spread))
        bars.append(Bar(symbol, start + step * i, o, hi, lo, c, Decimal("1000")))
    return bars


@pytest.fixture(autouse=True)
def _collect_garbage_in_main_thread():
    """Tk-Fenster aus Oberflächentests im Hauptthread entsorgen – nicht zufällig später in einem Engine-Thread eines
    anderen Tests (Tcl/Tk bricht dann mit „deleted by the wrong thread“ hart ab)."""
    yield
    import gc
    gc.collect()


@pytest.fixture
def tmp_home(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAID_HOME", str(tmp_path / "home"))
    return tmp_path / "home"
