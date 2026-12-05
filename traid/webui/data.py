"""Zahlen und Sätze für die neue Oberfläche – reine Funktionen (kein tkinter, kein Server), damit testbar.

Alle Beträge kommen zweifach: als Zahl (für Diagramme und Farben) und als fertiger deutscher Text (für die Anzeige),
damit die Seite nie selbst runden oder formatieren muss."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal

from ..config import (OFFERED_PRESETS, PRESET_FACTS, PRESET_LIVE, RECOMMENDED_PRESET, RISK_PRESETS, effective_config,
                      matching_preset)
from ..metrics import compute_metrics, monthly_returns, thin_curve
from ..models import Mode, Side
from ..money import fmt_money, fmt_pct, fmt_price

UTC = timezone.utc
KIND = {"live": "Echtgeld", "broker_paper": "Demokonto", "paper": "Simulation", "backtest": "Backtest"}
MONTHS = ("Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez")


def num(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def sign(value) -> int:
    v = num(value)
    return 0 if not v else (1 if v > 0 else -1)


def epoch(ts: datetime) -> int:
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return int(ts.timestamp())


def series(points, limit: int = 800) -> list[list]:
    """[(Zeit, Wert), …] → [[Sekunden, Wert], …] für die Diagramme: ausgedünnt, streng aufsteigend, ohne Doppel."""
    out: list[list] = []
    for t, v in thin_curve(list(points), limit, max(limit // 4, 1)):
        sec = epoch(t)
        if out and sec <= out[-1][0]:
            out[-1][1] = float(v)                 # gleiche Sekunde: letzter Wert gilt
            continue
        out.append([sec, round(float(v), 2)])
    return out


def level_name(cfg) -> str:
    key = matching_preset(cfg.autopilot) if cfg.autopilot.enabled else None
    if key is None:
        return "Eigene Auswahl" if cfg.autopilot.enabled else "Eigene Strategie"
    return RISK_PRESETS[key]["name"].split(" (")[0]


def levels(cfg=None) -> list[dict]:
    """Die angebotenen Stufen mit ihren gemessenen Zahlen (Live-Simulation) – von ruhig nach riskant."""
    current = matching_preset(cfg.autopilot) if cfg is not None else None
    out = []
    for key in OFFERED_PRESETS:
        title, _, what = RISK_PRESETS[key]["name"].partition(" (")
        (v18, dd18), (v22, dd22) = PRESET_LIVE[key]
        out.append({"key": key, "name": title, "what": what.rstrip(")"), "recommended": key == RECOMMENDED_PRESET,
                    "current": key == current, "fact": PRESET_FACTS.get(key, ""),
                    "from2018": _short_money(v18), "dd2018": f"−{dd18} %",
                    "from2022": _short_money(v22), "dd2022": f"−{dd22} %"})
    return out


def _short_money(value: float) -> str:
    if value >= 1e6:
        return f"{value / 1e6:.1f}".replace(".", ",") + " Mio. €"
    return fmt_money(value, "EUR").replace(",00 €", " €")


# ---------------------------------------------------------------------------------------------------- Übersicht
def overview(cfg, snap, account=None, baseline=(None, None), running: bool = False, quotes=None) -> dict:
    from ..summary import holding_rows, money_lines
    from ..ui.simple_overview import status_sentence
    kind = KIND.get(cfg.mode, "Simulation")
    out = {
        "account": {"id": getattr(account, "id", None), "name": getattr(account, "name", "TRAID"), "kind": kind,
                    "live": cfg.mode == "live", "created": getattr(account, "created_date", "")},
        "level": level_name(cfg), "levelKey": matching_preset(cfg.autopilot),
        "trading": False, "loading": snap is None and running, "status": "", "statusTone": "muted",
        "value": None, "valueText": "–", "change": 0, "changeText": "", "paidText": "", "recentText": "",
        "curve": [], "allocation": [], "holdings": [], "trades": [], "cash": None, "cashText": "",
        "markets": "", "updated": "", "currency": cfg.currency,
    }
    text, tone = status_sentence(snap, running)
    out["status"], out["statusTone"] = text, tone
    from .. import exchanges
    symbols = list(snap.names) if snap is not None else list(cfg.symbols)
    out["markets"] = " · ".join(f"{name} {state}" for name, _, state in exchanges.summary(symbols)[:3])
    if snap is None:
        start = getattr(account, "starting_cash", 0) or (cfg.starting_cash if cfg.mode == "paper" else 0)
        if start:                                  # neues Konto: Startgeld zeigen statt „–“
            out.update(value=float(start), valueText=fmt_money(start, cfg.currency),
                       paidText="Startgeld – angelegt wird, sobald der Autopilot läuft")
        return out
    from ..engine import EngineState
    a = snap.account
    ccy = a.currency
    lines = money_lines(snap, account, baseline)
    out.update(value=num(a.equity), valueText=lines["value"], change=num(lines["change_value"]),
               changeText=lines["change"], paidText=lines["paid"], recentText=lines.get("recent", ""),
               trading=snap.state is EngineState.RUNNING, cash=num(a.cash), cashText=fmt_money(a.cash, ccy))
    out["curve"] = series(snap.equity_curve, 900)
    age = (datetime.now(UTC) - snap.ts).total_seconds() if snap.ts.tzinfo else 0
    out["updated"] = ("gerade eben" if age < 90 else f"vor {int(age // 60)} Min." if age < 3600
                      else f"{snap.ts.astimezone():%d.%m. %H:%M}")
    rows = holding_rows(snap, quotes or {})
    out["holdings"] = holdings(snap, rows)
    # beschlossene Käufe, die auf die Börsenöffnung warten (z. B. direkt nach einem Stufenwechsel)
    from ..ui import texts
    from ..ui.simple_overview import _plain_name
    waiting = [s for s, t in (snap.pending or {}).items() if t and t > 0 and not a.positions.get(s)]
    if waiting and snap.state is EngineState.RUNNING:
        names = ", ".join(_plain_name(texts.short_name(snap, s, 30)) for s in waiting)
        out["pendingText"] = f"Kauft zum nächsten Handelszeitpunkt: {names}."
    out["watch"] = [{"symbol": r["symbol"], "name": r["name"], "price": num(r["price"]),
                     "priceText": fmt_price(r["price"]) if r["price"] is not None else "–",
                     "dayPct": num(r["day_pct"]),
                     "dayText": fmt_pct(r["day_pct"], True, 1) if r["day_pct"] is not None else ""}
                    for r in rows]
    out["allocation"] = allocation(snap, cfg)
    out["trades"] = trades(snap, 8)
    return out


def holdings(snap, rows: list[dict]) -> list[dict]:
    from ..exchanges import venue_of
    from ..ui.simple_overview import _plain_name
    ccy = snap.account.currency
    out = []
    for r in rows:
        qty = r["qty"]
        if not qty:
            continue
        short = qty < 0
        cost = abs(Decimal(str(qty))) * Decimal(str(r["avg"])) if r.get("avg") else None
        value = -abs(r["value"]) if short else r["value"]
        out.append({
            "symbol": r["symbol"], "name": _plain_name(r["name"]) if r["name"] != r["symbol"] else r["name"],
            "fullName": r["name"], "venue": venue_of(r["symbol"]).label, "short": short,
            "qty": num(qty), "price": num(r["price"]), "priceText": fmt_price(r["price"]) if r["price"] else "–",
            "cost": num(cost), "costText": fmt_money(cost, ccy) if cost is not None else "",
            "value": num(value), "valueText": fmt_money(value, ccy),
            "pnl": num(r.get("pnl")), "pnlText": fmt_money(r["pnl"], ccy, True) if r.get("pnl") is not None else "",
            "pct": num(r.get("pct")), "pctText": fmt_pct(r["pct"], True, 1) if r.get("pct") is not None else "",
            "dayPct": num(r.get("day_pct")), "since": r.get("since") or "", "reason": r.get("reason") or "",
            "share": num(r.get("share")),
            # Stufenwechsel (Version 4.1): Wert der alten Stufe, den TRAID gerade verkauft
            "leaving": (getattr(snap, "leftover", None) or {}).get(r["symbol"], ""),
        })
    return out


def allocation(snap, cfg) -> list[dict]:
    """Bausteine (Ruhig/Clever/Mutig): Ziel-Anteil und was jetzt angelegt ist."""
    from ..ui import texts
    from ..ui.simple_overview import _plain_name
    eff = effective_config(cfg)
    if snap is None or eff.strategy.name != "bausteine":
        return []
    ccy = snap.account.currency
    equity = snap.account.equity or Decimal(1)
    out = []
    for sl in eff.strategy.params["sleeves"]:
        held = [p for s, p in snap.account.positions.items() if s in sl["symbols"] and p.qty]
        value = sum((abs(p.qty) * p.last_price for p in held), Decimal(0))
        what = "Geldmarkt, Anleihen, Gold" if sl.get("safe") else ", ".join(
            _plain_name(texts.short_name(snap, s, 24)) for s in sl["symbols"][:3])
        note = ("kein Aufwärtstrend – wartet als Bargeld" if value == 0 else
                "davon Short" if any(p.qty < 0 for p in held) else "")
        out.append({"name": sl["name"], "what": what, "target": float(sl["share"]),
                    "targetText": f"{float(sl['share']) * 100:.0f} %", "now": float(value / equity),
                    "nowText": f"{float(value / equity) * 100:.0f} %", "valueText": fmt_money(value, ccy),
                    "note": note, "safe": bool(sl.get("safe"))})
    return out


def trades(snap, limit: int = 8) -> list[dict]:
    from ..ui import texts
    from ..ui.simple_overview import _plain_name
    ccy = snap.account.currency
    out = []
    for f in reversed(snap.recent_fills[-limit:]):
        name = texts.short_name(snap, f.symbol, 40)
        local = f.ts.astimezone()
        out.append({"time": epoch(f.ts), "when": f"{local:%d.%m.%Y %H:%M}", "buy": f.side is Side.BUY,
                    "side": "Kauf" if f.side is Side.BUY else "Verkauf", "symbol": f.symbol,
                    "name": _plain_name(name) if name != f.symbol else name,
                    "amountText": fmt_money(f.qty * f.price, ccy), "priceText": fmt_price(f.price)})
    return out


# ---------------------------------------------------------------------------------------------------- Charts
def chart(snap, bars: list | None, fills: list[dict], symbol: str) -> dict:
    """Kerzen (Tageskurse), 200-Tage-Linie und Kauf-/Verkaufsmarken für einen Wert."""
    from ..ui import texts
    name = texts.short_name(snap, symbol, 60) if snap is not None else symbol
    out = {"symbol": symbol, "name": name, "candles": [], "line": [], "sma": [], "markers": []}
    if bars:
        last = None
        for b in bars:
            sec = epoch(b.ts)
            if last is not None and sec <= last:
                continue
            last = sec
            out["candles"].append({"time": sec, "open": float(b.open), "high": float(b.high), "low": float(b.low),
                                   "close": float(b.close)})
    elif snap is not None:
        out["line"] = series(snap.history.get(symbol) or [], 1000)
    closes = [c["close"] for c in out["candles"]]
    for i in range(199, len(closes)):
        out["sma"].append({"time": out["candles"][i]["time"], "value": round(sum(closes[i - 199:i + 1]) / 200, 4)})
    times = [c["time"] for c in out["candles"]] or [p[0] for p in out["line"]]
    for f in fills:
        if f.get("symbol") != symbol:
            continue
        sec = epoch(_parse(f["ts"]))
        at = max((t for t in times if t <= sec), default=None)       # Marke auf die Kerze des Tages setzen
        if at is None:
            continue
        buy = str(f.get("side", "")).lower() in ("buy", "kauf")
        out["markers"].append({"time": at, "position": "belowBar" if buy else "aboveBar",
                               "shape": "arrowUp" if buy else "arrowDown", "buy": buy,
                               "text": ("Kauf " if buy else "Verkauf ") + fmt_price(Decimal(str(f["price"])))})
    out["markers"].sort(key=lambda m: m["time"])
    return out


def _parse(ts) -> datetime:
    if isinstance(ts, datetime):
        return ts
    dt = datetime.fromisoformat(str(ts))
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# ---------------------------------------------------------------------------------------------------- Analyse
def analysis(curve: list, fills: list, starting_cash, fees=0, financing=0) -> dict:
    """Kennzahlen wie in Fachprogrammen (QuantStats, Freqtrade) – mit Erklärung in einem Satz."""
    if not curve:
        return {"tiles": [], "months": [], "years": []}
    m = compute_metrics(curve, fills, starting_cash, fees, financing)

    def pct(key, digits=1, signed=True):
        v = m.get(key)
        return fmt_pct(v, signed, digits) if v is not None else "–"

    def ratio(key):
        v = m.get(key)
        return f"{v:.2f}".replace(".", ",") if v is not None else "–"

    def money(key):
        v = m.get(key)
        return fmt_money(v, "EUR", True) if v is not None else "–"
    tiles = [
        ("Rendite pro Jahr", pct("cagr"), "Durchschnittlicher Zuwachs pro Jahr seit Beginn (erst ab 30 Tagen).",
         sign(m.get("cagr"))),
        ("Größter Rückgang", fmt_pct(-m["max_drawdown"], digits=1), "Tiefster Einbruch vom bisherigen Höchststand.",
         -1 if m["max_drawdown"] > 0.2 else 0),
        ("Längste Durststrecke", f"{m.get('longest_drawdown_days', 0):.0f} Tage".replace(".", ","),
         "Längste Zeit unter einem früheren Höchststand.", 0),
        ("Sharpe", ratio("sharpe"), "Rendite je Schwankung. Über 1 gilt als gut, über 2 als sehr gut.", 0),
        ("Sortino", ratio("sortino"), "Wie Sharpe, zählt aber nur Schwankung nach unten als Risiko.", 0),
        ("Calmar", ratio("calmar"), "Rendite pro Jahr geteilt durch den größten Rückgang.", 0),
        ("Schwankung", pct("volatility", 1, False), "Wie stark der Depotwert schwankt (pro Jahr).", 0),
        ("Trefferquote", pct("win_rate", 0, False), "Anteil der Verkäufe mit Gewinn.", 0),
        ("Profit-Faktor", ratio("profit_factor"), "Summe der Gewinne geteilt durch Summe der Verluste. Über 1 = "
                                                  "mehr gewonnen als verloren.", 0),
        ("Ø Ergebnis je Verkauf", money("expectancy"), "Erwartungswert: was ein abgerechneter Verkauf im Schnitt "
                                                       "brachte.", sign(m.get("expectancy"))),
        ("Bester / schlechtester", f"{money('best_trade')} / {money('worst_trade')}",
         "Größter Gewinn und größter Verlust eines einzelnen Verkaufs.", 0),
        ("Kosten", fmt_money(m["fees"] + m["financing"], "EUR"), "Gebühren und Kreditzinsen zusammen.", 0),
    ]
    months = monthly_returns(curve)
    years: dict[int, list] = {}
    for (y, mo), r in months.items():
        years.setdefault(y, [None] * 12)[mo - 1] = r
    table = []
    for y in sorted(years, reverse=True):
        vals = years[y]
        total = 1.0
        for r in vals:
            if r is not None:
                total *= 1 + r
        table.append({"year": y, "months": [None if r is None else round(r, 4) for r in vals],
                      "texts": ["" if r is None else fmt_pct(r, True, 1) for r in vals],
                      "total": round(total - 1, 4), "totalText": fmt_pct(total - 1, True, 1)})
    return {"tiles": [{"label": a, "value": b, "hint": c, "tone": d} for a, b, c, d in tiles],
            "years": table, "monthNames": list(MONTHS), "trades": m.get("trades", 0),
            "start": f"{curve[0][0].astimezone():%d.%m.%Y}"}


# ---------------------------------------------------------------------------------------------------- Zeitreise
def timetravel(tt) -> dict:
    if tt is None:
        return {"state": "neu"}
    out = {"state": tt.state, "message": tt.message or "", "progress": round(tt.progress(), 4),
           "start": tt.start_day.isoformat(), "end": tt.end_day.isoformat(), "cash": tt.cash,
           "seed": tt.seed, "running": tt.running}
    snap = tt.snapshot()
    when = tt.display_time() if tt.state == "läuft" else tt.sim_now
    local = when.astimezone()
    out["clock"] = f"{('Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa', 'So')[local.weekday()]} {local:%d.%m.%Y}"
    total = (tt.end_day - tt.start_day).days + 1
    day = min(max((tt.sim_now.astimezone().date() - tt.start_day).days + 1, 0), total)
    out["dayText"] = f"Tag {day} von {total}"
    if snap is None:
        return out
    a = snap.account
    ret = float(a.equity) / tt.cash - 1 if tt.cash else 0
    bench = float(tt.benchmark[-1][1]) if tt.benchmark else None
    out.update(value=num(a.equity), valueText=fmt_money(a.equity, a.currency), ret=ret,
               retText=fmt_pct(ret, True, 1), bench=bench,
               benchText=fmt_money(bench, a.currency) if bench is not None else "–",
               diffText=(fmt_money(float(a.equity) - bench, a.currency, True) + (" vorn" if float(a.equity) >= bench
                                                                                else " hinten"))
               if bench is not None else "",
               dd=tt.max_dd, ddText=fmt_pct(-tt.max_dd, digits=1), trades=tt.fill_count,
               costsText=fmt_money(a.fees_paid + a.financing_paid, a.currency))
    out["curve"] = series(snap.equity_curve, 1200)
    out["bench"] = series(list(tt.benchmark), 1200)
    out["fills"] = trades(snap, 12)
    if tt.state in ("fertig", "gestoppt") and tt.summary:
        out["result"] = tt.result_text()
        s = tt.summary
        out["summary"] = {"endText": fmt_money(s["end_value"], "EUR"), "retText": fmt_pct(s["return"], True, 1),
                          "cagrText": fmt_pct(s["cagr"], True, 1) if s.get("cagr") is not None else "–",
                          "benchText": fmt_money(s["benchmark"], "EUR") if s.get("benchmark") is not None else "–",
                          "ddText": fmt_pct(-s["max_drawdown"], digits=1), "trades": s["trades"],
                          "costsText": fmt_money(s["costs"], "EUR"), "days": s["days"],
                          "beat": s.get("benchmark") is not None and s["end_value"] >= s["benchmark"]}
    return out


# ---------------------------------------------------------------------------------------------------- Konten
def account_list() -> list[dict]:
    from .. import accounts as acc
    out = []
    for a in acc.list_accounts():
        value, pnl = a.last_value, a.last_pnl
        out.append({"id": a.id, "name": a.name, "kind": KIND.get(a.mode, a.mode), "live": a.mode == "live",
                    "risk": a.risk or "", "created": a.created_date, "pin": a.has_pin(),
                    "value": num(value), "valueText": fmt_money(value, "EUR") if value is not None else (
                        fmt_money(a.starting_cash, "EUR") if a.starting_cash else "–"),
                    "valueNote": "" if value is not None else ("Startgeld" if a.starting_cash else ""),
                    "pnl": num(pnl), "pnlText": fmt_money(pnl, "EUR", True) if pnl is not None else "",
                    "lastSeen": a.last_seen or "", "needsSetup": bool(a.needs_setup)})
    return out


def today_iso() -> str:
    return date.today().isoformat()


def mode_of(cfg) -> Mode:
    return cfg.mode_enum
