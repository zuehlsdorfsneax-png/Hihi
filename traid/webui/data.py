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


# ---------------------------------------------------------------------------------------- Expertenansicht (4.2)
TAG_LABEL = {"manuell": "von Hand", "umstellung": "Stufenwechsel", "schutz": "Gewinnsicherung", "flatten": "Not-Aus",
             "stop_loss": "Stop-Loss", "liquidation": "Zwangsverkauf"}


def _tag_text(tag: str) -> str:
    tag = tag or ""
    return "Autopilot" if tag.startswith("strategie") else TAG_LABEL.get(tag, tag or "–")


def _name(snap, symbol: str) -> str:
    from ..ui import texts
    from ..ui.simple_overview import _plain_name
    name = texts.short_name(snap, symbol, 34) if snap is not None else texts.FRIENDLY.get(symbol, symbol)
    return _plain_name(name) if name != symbol else name


def _when(ts) -> str:
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    return f"{ts.astimezone():%d.%m.%y %H:%M}" if ts else ""


def positions_view(snap, cfg, quotes=None) -> list[dict]:
    """Bestand mit „verwaltet von“: Autopilot, von Hand oder wird verkauft (Stufenwechsel)."""
    from ..summary import holding_rows
    from ..ui.texts import display_qty
    if snap is None:
        return []
    level = set(effective_config(cfg).symbols)
    leaving = getattr(snap, "leftover", None) or {}
    rows = holding_rows(snap, quotes or {})
    by_symbol = {r["symbol"]: r for r in rows}
    out = []
    for item in holdings(snap, rows):
        symbol = item["symbol"]
        row = by_symbol[symbol]
        item["qtyText"] = display_qty(row["qty"], symbol)
        item["avgText"] = fmt_price(row["avg"]) if row.get("avg") else ""
        item["managed"] = ("wird verkauft (Stufenwechsel)" if symbol in leaving else
                           "Autopilot" if symbol in level else "von Hand")
        out.append(item)
    return out


def open_orders(snap) -> list[dict]:
    from ..ui.texts import display_qty
    out = []
    for o in (snap.open_orders if snap is not None else []):
        kind = o.type.value if hasattr(o.type, "value") else str(o.type)
        price = o.limit_price or o.stop_price
        out.append({"id": o.id, "symbol": o.symbol, "name": _name(snap, o.symbol),
                    "side": "Kauf" if o.side is Side.BUY else "Verkauf", "buy": o.side is Side.BUY,
                    "qtyText": display_qty(o.qty, o.symbol), "type": kind.capitalize() + (
                        f" {fmt_price(price)}" if price else ""),
                    "when": _when(o.created_at), "by": _tag_text(o.tag)})
    return out


def transactions(snap, rows: list[dict], limit: int = 300) -> list[dict]:
    """Alle Käufe und Verkäufe (neueste zuerst) aus ``Store.fill_rows``."""
    from ..ui.texts import display_qty
    ccy = snap.account.currency if snap is not None else "EUR"
    out = []
    for r in list(rows)[-limit:][::-1]:
        qty, price = Decimal(str(r["qty"])), Decimal(str(r["price"]))
        realized = r.get("realized_pnl")
        realized = Decimal(str(realized)) if realized not in (None, "") else None
        out.append({"when": _when(r["ts"]), "symbol": r["symbol"], "name": _name(snap, r["symbol"]),
                    "side": "Kauf" if r["side"] == "buy" else "Verkauf", "buy": r["side"] == "buy",
                    "qtyText": display_qty(qty, r["symbol"]), "priceText": fmt_price(price),
                    "amountText": fmt_money(qty * price, ccy), "feeText": fmt_money(Decimal(str(r["fee"] or 0)), ccy),
                    "pnl": num(realized), "pnlText": fmt_money(realized, ccy, True) if realized else "",
                    "by": _tag_text(r.get("tag") or "")})
    return out


def _target_text(target) -> str:
    if target is None:
        return "unverändert"
    t = float(target)
    if t == 0:
        return "raus (Bargeld)"
    share = f"{abs(t) * 100:.0f} %".replace(".", ",")
    return ("kaufen" if t > 0 else "short") + ("" if abs(t) >= 0.999 else f" ({share})")


def signals_view(snap, cfg) -> dict:
    """Was der Autopilot gerade will (je Wert Ziel und Grund), welche Regel er nutzt, Schatten-Depots."""
    if snap is None:
        return {"rows": [], "strategy": "", "label": "", "shadow": [], "choices": []}
    pending = snap.pending or {}
    rows = []
    for symbol, (target, reason) in sorted(snap.signals.items(), key=lambda kv: _name(snap, kv[0])):
        held = snap.account.positions.get(symbol)
        rows.append({"symbol": symbol, "name": _name(snap, symbol), "target": num(target),
                     "targetText": _target_text(target), "reason": reason or "",
                     "pending": symbol in pending, "held": bool(held and held.qty)})
    shadow = [{"name": n, "cagr": fmt_pct(c, True, 1) if c is not None else "–",
               "dd": fmt_pct(d, False, 0) if d is not None else "–", "active": bool(a)}
              for n, c, d, a in (snap.shadow or [])]
    choices = [{"when": _when(t) if not isinstance(t, str) else t[:16].replace("T", " "), "from": a, "to": b}
               for t, a, b in (snap.choices or [])[-8:]][::-1]
    return {"rows": rows, "strategy": snap.strategy_info or "", "label": snap.strategy_label or "",
            "key": snap.strategy_key or "", "shadow": shadow, "choices": choices}


def risk_view(snap, cfg) -> dict:
    """Kennzahlen und aktive Grenzen wie in der klassischen Risiko-Seite – mit Erklärung je Grenze."""
    from ..config import drawdown_limit
    from ..money import fmt_factor
    r, eff = cfg.risk, effective_config(cfg)
    dd_limit = drawdown_limit(eff)
    risk = (snap.risk if snap is not None else {}) or {}
    a = snap.account if snap is not None else None
    tiles = [
        {"label": "Rückgang vom Höchststand", "value": fmt_pct(risk.get("drawdown") or 0, False, 1),
         "tone": "neg" if (risk.get("drawdown") or 0) > 0 else ""},
        {"label": "Ergebnis heute", "value": fmt_pct(risk.get("daily_pnl_pct") or 0, True, 2),
         "tone": "neg" if (risk.get("daily_pnl_pct") or 0) < 0 else "pos"},
        {"label": "Hebel", "value": fmt_factor(a.leverage) if a is not None and a.equity > 0 else "–", "tone": ""},
        {"label": "Aufträge heute", "value": str(risk.get("orders_today") or 0), "tone": ""},
    ]
    limits = [
        ("Höchster Hebel", f"{fmt_factor(eff.risk.max_leverage, 1)}",
         "Wie viel geliehenes Geld TRAID höchstens nutzen darf. 1,0× = nur dein eigenes Geld."),
        ("Leerverkauf (Short)", "erlaubt" if eff.trading.allow_short else "gesperrt",
         "Auf fallende Kurse setzen. Steigt der Kurs, sind die Verluste nach oben offen."),
        ("Größte Position", f"{fmt_pct(eff.risk.max_position_pct, digits=0)} des Depotwerts",
         "So viel vom Depot darf höchstens in einem einzigen Wert stecken."),
        ("Größter Auftrag", fmt_money(Decimal(str(r.max_order_value)), cfg.currency) if r.max_order_value
         else "keine Grenze", "Kein einzelner Auftrag wird größer (bei echtem Geld Pflicht)."),
        ("Tagesverlust-Stopp", fmt_pct(r.max_daily_loss_pct, digits=1),
         "Fällt das Depot an einem Tag stärker, kauft TRAID bis morgen nichts Neues."),
        ("Rückgang-Stopp", fmt_pct(dd_limit, digits=1),
         "Fällt das Depot so weit unter seinen Höchststand, sperrt TRAID neue Käufe bis zur Freigabe."),
        ("Aufträge pro Tag", str(r.max_orders_per_day), "Schutz vor Fehlern: mehr Aufträge am Tag werden blockiert."),
        ("Preisband für Limits", "±15 %", "Ein Limit weit weg vom Kurs gilt als Tippfehler und wird abgelehnt."),
        ("Wiederholungsbremse", "8 je Wert und Stunde", "Mehr Aufträge für denselben Wert stoppen weitere Käufe."),
    ]
    if eff.trading.capital_limit:
        limits.insert(0, ("Budget-Deckel", fmt_money(Decimal(str(eff.trading.capital_limit)), cfg.currency),
                          "Mehr als diesen Betrag setzt TRAID vom Broker-Konto nie ein."))
    return {"tiles": tiles, "limits": [{"label": l, "value": v, "hint": t} for l, v, t in limits],
            "locked": bool(risk.get("locked")), "lockReason": risk.get("lock_reason") or "",
            "note": "Verkaufen bleibt immer erlaubt. Kurslücken (z. B. über Nacht) können über eine Grenze hinausgehen."}


def asset_classes(cfg) -> dict:
    """Häkchen „was der Autopilot kaufen darf“ (Anlageklassen und Zusätze) für die Expertenansicht."""
    from ..config import ASSET_CLASSES, FLAG_FACTS, RISK_FLAGS, matching_preset, risk_level
    ap = cfg.autopilot
    classes = []
    for key, c in ASSET_CLASSES.items():
        if key == "eigene" and not cfg.custom_assets:
            continue
        symbols = [a["symbol"] for a in cfg.custom_assets] if key == "eigene" else list(c["symbols"])
        classes.append({"key": key, "name": c["name"], "level": c["level"], "stars": c["stars"], "text": c["text"],
                        "symbols": [_name(None, s) for s in symbols], "checked": key in ap.assets})
    flags = [{"key": k, "name": label, "text": text, "fact": FLAG_FACTS.get(k, ""), "checked": bool(getattr(ap, k))}
             for k, (label, text) in RISK_FLAGS.items()]
    level, word = risk_level(ap)
    key = matching_preset(ap) if ap.enabled else None
    return {"classes": classes, "flags": flags, "riskText": f"Risikostufe {level} von 5 · {word}",
            "level": level_name(cfg), "isLevel": key is not None, "broker": cfg.mode != "paper"}


def quote_view(info: dict, snap, cfg) -> dict:
    """Kurs, Börse, Verlauf und Bestand eines Werts für die Seite „Handel“."""
    from ..exchanges import status, venue_of
    from ..ui.texts import display_qty
    ccy = snap.account.currency if snap is not None else cfg.currency
    symbol, bars, price = info["symbol"], info["bars"], info["price"]
    venue = venue_of(symbol)
    is_open, state = status(venue)
    closes = [(b.ts, b.close) for b in bars]
    year = next((c for t, c in closes if (closes[-1][0] - t).days <= 366), None) if closes else None
    held = info["held"] or Decimal(0)
    managed = ("Gehört zur eingestellten Stufe: Der Autopilot passt deinen Kauf beim nächsten Signal wieder an seine "
               "Regel an." if info["in_level"] else
               "Gehört nicht zur Stufe: Der Autopilot fasst diesen Wert nicht an – er bleibt, bis du ihn verkaufst.")
    name = info["name"] if info["name"] != symbol else _name(snap, symbol)
    return {"symbol": symbol, "name": name, "price": num(price), "priceText": fmt_price(price) if price else "–",
            "ccy": ccy, "venue": venue.label, "open": is_open, "state": state,
            "hours": venue.hours_berlin() if hasattr(venue, "hours_berlin") else "",
            "yearPct": num(price / year - 1) if price and year else None,
            "yearText": fmt_pct(price / year - 1, True, 1) if price and year else "",
            "series": series(closes, 400), "held": num(held),
            "heldText": f"{display_qty(held, symbol)} Stück" if held else "nichts",
            "heldValueText": fmt_money(abs(held) * price, ccy) if held and price else "",
            "inLevel": bool(info["in_level"]), "managed": managed,
            "crypto": "-" in symbol and symbol.upper().endswith(("-EUR", "-USD"))}


def trade_preview(action: str, unit: str, value, price, fee_profile: str, symbol: str, ccy: str) -> dict:
    """„Du kaufst ca. 3,1 Stück zu je 1.058,80 € = 3.282,28 € + ca. 1,00 € Gebühr.“"""
    from ..fees import get_fee_profile
    from ..ui.texts import display_qty
    try:
        value = Decimal(str(value).replace(".", "").replace(",", ".")) if isinstance(value, str) else Decimal(str(value))
    except Exception:
        return {"ok": False, "text": "Bitte eine Zahl eingeben (z. B. 500 oder 0,5)."}
    if price is None or value <= 0:
        return {"ok": False, "text": "Bitte einen Betrag größer als 0 eingeben." if value <= 0 else "Kein Kurs."}
    price = Decimal(str(price))
    qty = value if unit == "qty" else value / price
    notional = qty * price
    fee = get_fee_profile(fee_profile).fee(notional)
    verb = {"buy": "kaufst", "sell": "verkaufst", "short": "verkaufst leer", "cover": "kaufst zurück"}.get(action, "")
    cur = {"EUR": "€", "USD": "$"}.get(ccy, ccy)
    return {"ok": True, "qty": num(qty), "notional": num(notional), "fee": num(fee),
            "text": f"Du {verb} ca. {display_qty(qty, symbol)} Stück zu je {fmt_price(price)} {cur} = "
                    f"{fmt_money(notional, ccy)} + ca. {fmt_money(fee, ccy)} Gebühr."}
