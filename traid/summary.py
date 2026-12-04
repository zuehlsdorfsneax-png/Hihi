"""Zahlen und Sätze für Übersicht, Handy-Seite und Server – ohne Oberfläche (kein tkinter), damit TRAID auch auf
einem Server ohne Bildschirm dieselben Angaben liefert wie im Fenster."""
from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from .models import Side
from .money import fmt_factor, fmt_money, fmt_pct
from .ui import texts


def when_text(ts: datetime) -> str:
    """„heute 08:20“, „gestern 08:20“ oder „07.06.2024“."""
    local = ts.astimezone()
    today = datetime.now().astimezone().date()
    if local.date() == today:
        return f"heute {local:%H:%M}"
    if (today - local.date()).days == 1:
        return f"gestern {local:%H:%M}"
    return f"{local:%d.%m.%Y}"


def money_lines(snap, account=None, baseline=(None, None)) -> dict:
    """Die Sätze der Geld-Karte – getrennt von der Oberfläche, damit sie testbar sind."""
    a = snap.account
    ccy = a.currency
    since = f"seit Kontoeröffnung am {account.created_date}" if account is not None else "seit dem Start"
    out = {
        "value": fmt_money(a.equity, ccy),
        "change": f"{fmt_money(a.net_pnl, ccy, True)} ({fmt_pct(a.net_pnl_pct, True, 1)}) {since}",
        "change_value": a.net_pnl,
        "paid": f"Eingezahlt: {fmt_money(a.deposits, ccy)}"
                + (" (virtuelles Geld)" if snap.mode.value == "paper" else ""),
    }
    parts = []
    day = texts.day_change(snap)
    if day is not None:
        parts.append(f"Heute: {fmt_money(day, ccy, True)}")
    last_value, last_seen = baseline
    if last_value is not None and last_seen and getattr(snap, "ticks", 1) > 0:
        delta = a.equity - Decimal(str(last_value))
        try:
            seen = when_text(datetime.fromisoformat(last_seen))
        except ValueError:
            seen = ""
        parts.append(f"seit deinem letzten Besuch ({seen}): {fmt_money(delta, ccy, True)}")
    out["recent"] = "  ·  ".join(parts)
    return out


def holding_lines(snap, rows: list[dict]) -> list[dict]:
    """Je gehaltenem Wert: Name, Börse, gekauft für, jetzt wert, plus/minus – plus Bargeld und Geliehenes."""
    from .exchanges import venue_of
    a = snap.account
    out = []
    for r in rows:
        qty = r["qty"]
        if not qty:
            continue
        cost = abs(Decimal(str(qty))) * Decimal(str(r["avg"])) if r.get("avg") else None
        venue = venue_of(r["symbol"])
        kind = "auf fallende Kurse (Short)" if qty < 0 else ""
        out.append({"name": r["name"], "where": venue.label + (f" · {kind}" if kind else ""),
                    "cost": cost, "value": r["value"], "pnl": r.get("pnl"), "pct": r.get("pct")})
    if a.cash >= 0:
        out.append({"name": "Bargeld", "where": "nicht angelegt – wartet auf eine Gelegenheit", "cost": None,
                    "value": a.cash, "pnl": None, "pct": None})
    else:
        out.append({"name": "Geliehen (Hebel)", "where": "TRAID hat sich Geld geliehen, um mehr zu kaufen. Das "
                                                         "verdoppelt Gewinne und Verluste und kostet Zinsen.",
                    "cost": None, "value": a.cash, "pnl": None, "pct": None})
    return out


def event_sentences(snap, limit: int = 5, absolute: bool = False) -> list[tuple[str, str]]:
    """Letzte Käufe/Verkäufe als ganze Sätze: („heute 08:20“, „Bitcoin für 3.523,37 € verkauft“).
    absolute=True: „04.12. 08:20“ (für Seiten, die später gelesen werden, z. B. die GitHub-Statusseite)."""
    out = []
    ccy = snap.account.currency
    for f in reversed(snap.recent_fills[-limit:]):
        verb = "gekauft" if f.side is Side.BUY else "verkauft"
        name = texts.short_name(snap, f.symbol, 40)
        when = f"{f.ts.astimezone():%d.%m. %H:%M}" if absolute else when_text(f.ts)
        out.append((when, f"{name} für {fmt_money(f.qty * f.price, ccy)} {verb}"))
    return out


def sleeve_line(snap, cfg) -> str:
    """Bausteine (z. B. Clever 3.0): wie viel gerade in welchem Teil eingesetzt ist – „Maximal-Regel 3.120 €
    eingesetzt (Rahmen 30 %) · Nur sehr sicher 6.540 € angelegt (Rahmen 70 %)“. Short-Wetten zählen mit ihrem
    Betrag (nicht als Minus). Leer, wenn die Stufe keine Bausteine hat."""
    from .config import effective_config
    if snap is None or cfg is None:
        return ""
    eff = effective_config(cfg)
    if eff.strategy.name != "bausteine":
        return ""
    ccy = snap.account.currency
    parts = []
    for sl in eff.strategy.params["sleeves"]:
        held = [(s, p) for s, p in snap.account.positions.items() if s in sl["symbols"] and p.qty]
        value = sum((abs(p.qty) * p.last_price for _, p in held), Decimal(0))
        short = any(p.qty < 0 for _, p in held)
        verb = "angelegt" if sl.get("safe") else "eingesetzt"
        parts.append(f"{sl['name']} {fmt_money(value, ccy)} {verb}" + (" (davon Short)" if short else "")
                     + f" – Rahmen {float(sl['share']) * 100:.0f} %")
    return "Bausteine: " + "  ·  ".join(parts) + ". Was gerade keinen Trend hat, wartet als Bargeld."


def holding_rows(snap, quotes: dict | None = None) -> list[dict]:
    """Zeilen für die Werte-Tabelle aus dem Engine-Zustand – mit Anzeige-Kursen, wenn die frischer sind."""
    from .ui import texts
    if snap is None:
        return []
    a = snap.account
    quotes = quotes or {}
    rows = []
    first_buy = {}
    for f in snap.recent_fills:
        first_buy.setdefault(f.symbol, f.ts)
    for sym in list(dict.fromkeys(list(snap.names) + list(a.positions))):
        pos = a.positions.get(sym)
        price, pts = snap.last_prices.get(sym, (None, None))
        q = quotes.get(sym)
        if q is not None and (pts is None or q[1] > pts):
            price = q[0]
        hist = snap.history.get(sym) or []
        prev = None
        if hist:
            last_ts = hist[-1][0]
            today = (pts or last_ts).date() if (pts or last_ts) else None
            prior = [v for t, v in hist if today is None or t.date() < today]
            prev = prior[-1] if prior else None
        day_pct = (Decimal(str(price)) / Decimal(str(prev)) - 1) if price is not None and prev else None
        qty = pos.qty if pos and pos.qty else 0
        chips = []
        if qty:
            value = abs(qty) * Decimal(str(price)) if price is not None else pos.market_value
            sign = 1 if qty > 0 else -1
            pnl = (Decimal(str(price)) - pos.avg_price) * qty if price is not None and pos.avg_price else None
            pct = (Decimal(str(price)) / pos.avg_price - 1) * sign if price is not None and pos.avg_price else None
            chips.append(("Short", "warn") if qty < 0 else ("Gehalten", "accent"))
            share = value / a.equity if a.equity > 0 else 0
            if share > 1.05:
                chips.append((f"Hebel {fmt_factor(share, 1)}", "warn"))
        else:
            value, pnl, pct, share = Decimal(0), None, None, 0
            chips.append(("beobachtet", "muted"))
        if texts.is_real_pending(snap, sym, snap.pending.get(sym)):
            chips.append(("Auftrag offen", "warn"))       # wird zur nächsten Börsen-Eröffnung ausgeführt
        since = None
        if qty and pos is not None and getattr(pos, "opened_at", None):
            since = pos.opened_at.astimezone().strftime("%d.%m.%Y")
        target, reason = (snap.signals.get(sym) or (None, ""))[:2]
        rows.append({"symbol": sym, "name": texts.short_name(snap, sym), "qty": qty,
                     "avg": pos.avg_price if qty else None, "price": price, "day_pct": day_pct, "value": value,
                     "pnl": pnl, "pct": pct, "share": share, "chips": chips, "since": since,
                     "reason": reason or "", "target": target})
    rows.sort(key=lambda r: (0 if r["qty"] else 1, -float(r["value"] or 0)))
    return rows
