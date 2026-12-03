"""Testbericht zum Weitergeben: alles Wichtige eines Laufs (Konto oder Zeitreise) in EINER Markdown-Datei.

Gedacht zum Lesen und zum Weitergeben an eine Auswertung (z. B. an Claude), um den Algorithmus zu verbessern:
Einstellungen, Ergebnis gegen „einfach halten“, größter Rückgang, Kosten, Ergebnis je Wert, Monatsergebnisse, jeder
Kauf und Verkauf mit Grund und realisiertem Gewinn, Auffälligkeiten und der Tagesverlauf als CSV.

Der Bericht enthält keine Schlüssel, keine PIN und keine persönlichen Daten – nur Zahlen des Laufs. Er bleibt
kompakt (höchstens ``max_trades`` Käufe/Verkäufe, Tagesverlauf bei langen Läufen wöchentlich), damit er sich als
Text einfügen lässt.
"""
from __future__ import annotations

import json
from collections import OrderedDict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .money import D, fmt_money, fmt_pct, fmt_price, fmt_qty

ZERO = Decimal(0)


def _ts(value) -> datetime:
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    ts = datetime.fromisoformat(str(value))
    return ts if ts.tzinfo else ts.replace(tzinfo=timezone.utc)


def _day(ts: datetime) -> str:
    return ts.astimezone().strftime("%d.%m.%Y")


def _md(text) -> str:
    """Tabellenzelle: senkrechte Striche und Zeilenumbrüche entschärfen."""
    return str(text or "").replace("|", "/").replace("\n", " ").strip()


def max_drawdown(values: list[float]) -> float:
    peak, dd = None, 0.0
    for v in values:
        peak = v if peak is None else max(peak, v)
        if peak:
            dd = max(dd, 1 - v / peak)
    return dd


def _settings_lines(cfg) -> list[str]:
    if cfg is None:
        return ["- (Einstellungen nicht verfügbar)"]
    from .config import ASSET_CLASSES, RISK_PRESETS, effective_config
    ap = cfg.autopilot
    eff = effective_config(cfg)
    preset = next((p["name"] for p in RISK_PRESETS.values()
                   if sorted(p["assets"]) == sorted(ap.assets) and bool(p["allow_leverage"]) == ap.allow_leverage
                   and bool(p["allow_short"]) == ap.allow_short and int(p.get("profile", 1)) == int(ap.profile)),
                  "eigene Auswahl")
    assets = ", ".join(ASSET_CLASSES[a]["name"] for a in ap.assets if a in ASSET_CLASSES) or "–"
    lines = [
        f"- Autopilot: {'an' if ap.enabled else 'aus'} · Risikostufe: {preset}",
        f"- Darf kaufen: {assets}",
        f"- Strategie: {eff.strategy.name} {json.dumps(eff.strategy.params, ensure_ascii=False) if eff.strategy.params else ''}".rstrip(),
        f"- Hebel: {eff.trading.leverage:g}× (höchstens {eff.risk.max_leverage:g}×) · Short: "
        f"{'erlaubt' if eff.trading.allow_short else 'aus'} · Gewinnsicherung: "
        f"{fmt_pct(eff.trading.protection, digits=0) if eff.trading.protection else 'aus'}",
        f"- Werte: {', '.join(eff.symbols)}",
        f"- Intervall: {eff.interval} · Gebührenmodell: {eff.fee_profile} · Kursquelle: {eff.data_provider} · "
        f"Umschicht-Schwelle: {fmt_pct(eff.trading.rebalance_threshold, digits=0)}",
    ]
    return lines


def build_report(store, run_id: str, *, title: str, cfg=None, snapshot=None, benchmark=None,
                 names: dict | None = None, max_trades: int = 400, extra: list[str] | None = None) -> str:
    """Markdown-Text des Berichts.

    ``benchmark``: [(Zeit, Wert)] für „einfach halten“ (Zeitreise); sonst wird – falls vorhanden – mit den
    Startkursen des Laufs gerechnet (Konto). ``names``: Symbol -> Klarname."""
    from . import __version__
    from .exchanges import venue_of
    run = store.get_run(run_id) or {}
    ccy = run.get("currency") or (snapshot.account.currency if snapshot is not None else "EUR")
    names = dict(names or (snapshot.names if snapshot is not None else {}) or {})
    equity = store.equity_curve(run_id)
    fills = store.fill_rows(run_id)
    ledger = store.ledger(run_id)
    start_cash = D(run.get("starting_cash") or (equity[0][1] if equity else 0))
    deposits = start_cash + sum((D(r["amount"]) for r in ledger
                                 if r["kind"] in ("deposit", "withdrawal") and r["ref"] != "start"), ZERO)
    end_value = (snapshot.account.equity if snapshot is not None else (equity[-1][1] if equity else start_cash))
    pnl = end_value - deposits
    start_ts = _ts(run["created_at"]) if run.get("created_at") else (equity[0][0] if equity else None)
    end_ts = equity[-1][0] if equity else (snapshot.ts if snapshot is not None else start_ts)
    days = max((end_ts - start_ts).days, 1) if start_ts and end_ts else 1
    years = days / 365.25
    cagr = (float(end_value / deposits) ** (1 / years) - 1) if deposits > 0 and end_value > 0 and years >= 0.25 \
        else None
    dd = max_drawdown([float(v) for _, v in equity]) if equity else 0.0

    # „einfach halten“: Zeitreise liefert die Kurve, ein Konto die Startkurse je Wert
    hold_text = "–"
    if benchmark:
        hv = benchmark[-1][1]
        hold_text = f"{fmt_money(hv, ccy)} ({fmt_pct(D(hv) / deposits - 1 if deposits else 0, True, 1)})"
    elif snapshot is not None:
        rets = []
        for sym, (price, _) in snapshot.last_prices.items():
            sp = store.get_checkpoint(run_id, f"start_price:{sym}")
            if sp:
                rets.append(D(price) / D(sp) - 1)
        if rets:
            hold = sum(rets) / len(rets)
            hold_text = f"{fmt_pct(hold, True, 1)} (Startgeld gleich verteilt auf alle Werte, Kurse ohne Kosten)"

    buys = [f for f in fills if f["side"] == "buy"]
    sells = [f for f in fills if f["side"] == "sell"]
    realized = [(f, D(f["realized_pnl"])) for f in fills if f.get("realized_pnl") not in (None, "")]
    closing = [x for x in realized if x[1] != 0]
    wins = sum(1 for _, p in closing if p > 0)
    fees = sum((D(f["fee"]) for f in fills), ZERO)
    financing = -sum((D(r["amount"]) for r in ledger if r["kind"] in ("interest", "borrow") and D(r["amount"]) < 0),
                     ZERO)
    earned = sum((D(r["amount"]) for r in ledger if r["kind"] == "interest" and D(r["amount"]) > 0), ZERO)
    dividends = sum((D(r["amount"]) for r in ledger if r["kind"] == "dividend"), ZERO)

    out: list[str] = [f"# TRAID-Testbericht: {title}", ""]
    out.append(f"Erstellt am {datetime.now().astimezone():%d.%m.%Y %H:%M} mit TRAID {__version__} · Lauf `{run_id}` · "
               f"Art: {run.get('mode', '?')} · Währung {ccy}")
    out.append("")
    out.append("Vergangene Ergebnisse sind keine Vorhersage. Gebühren und Kursabweichungen sind wie in den "
               "Einstellungen angenommen.")
    out += ["", "## Kurzfassung", "", "| | |", "|---|---|"]
    period = f"{_day(start_ts)} – {_day(end_ts)} ({days} Tage)" if start_ts and end_ts else "–"
    rows = [
        ("Zeitraum", period),
        ("Eingezahlt", fmt_money(deposits, ccy)),
        ("Wert am Ende", fmt_money(end_value, ccy)),
        ("Ergebnis", f"{fmt_money(pnl, ccy, True)} ({fmt_pct(pnl / deposits if deposits else 0, True, 1)})"),
        ("pro Jahr", fmt_pct(cagr, True, 1) if cagr is not None else "– (zu kurz)"),
        ("Größter Rückgang", fmt_pct(-dd, digits=1)),
        ("Einfach halten", hold_text),
        ("Käufe / Verkäufe", f"{len(buys)} / {len(sells)}"),
        ("Gewinn-Verkäufe", f"{wins} von {len(closing)}" + (f" ({fmt_pct(wins / len(closing), digits=0)})"
                                                            if closing else "")),
        ("Kosten", f"Gebühren {fmt_money(fees, ccy)} · Zinsen/Leihgebühren {fmt_money(financing, ccy)}"),
        ("Erträge", f"Guthabenzinsen {fmt_money(earned, ccy)} · Dividenden {fmt_money(dividends, ccy)}"),
    ]
    out += [f"| {a} | {b} |" for a, b in rows]

    out += ["", "## Einstellungen", ""] + _settings_lines(cfg)

    # Ergebnis je Wert
    per: dict[str, dict] = OrderedDict()
    for f in fills:
        p = per.setdefault(f["symbol"], {"buys": 0, "sells": 0, "bought": ZERO, "sold": ZERO, "realized": ZERO,
                                         "fees": ZERO})
        amount = D(f["qty"]) * D(f["price"])
        if f["side"] == "buy":
            p["buys"] += 1
            p["bought"] += amount
        else:
            p["sells"] += 1
            p["sold"] += amount
        p["fees"] += D(f["fee"])
        if f.get("realized_pnl") not in (None, ""):
            p["realized"] += D(f["realized_pnl"])
    holdings = snapshot.account.positions if snapshot is not None else {}
    out += ["", "## Ergebnis je Wert", "",
            "| Wert | Börse | Käufe | Verkäufe | gekauft für | verkauft für | Gewinn (verkauft) | Gebühren | "
            "noch im Bestand | davon offen |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for sym, p in sorted(per.items(), key=lambda kv: -float(kv[1]["realized"])):
        pos = holdings.get(sym)
        held = fmt_money(pos.market_value, ccy) if pos is not None and pos.qty else "–"
        open_pnl = fmt_money(pos.unrealized_pnl, ccy, True) if pos is not None and pos.qty else "–"
        out.append(f"| {_md(names.get(sym, sym))} ({sym}) | {venue_of(sym).name} | {p['buys']} | {p['sells']} | "
                   f"{fmt_money(p['bought'], ccy)} | {fmt_money(p['sold'], ccy)} | "
                   f"{fmt_money(p['realized'], ccy, True)} | {fmt_money(p['fees'], ccy)} | {held} | {open_pnl} |")
    if not per:
        out.append("| (noch keine Käufe oder Verkäufe) | | | | | | | | | |")

    # Monatsergebnisse
    months: dict[str, tuple] = OrderedDict()
    for ts, v in equity:
        key = ts.astimezone().strftime("%Y-%m")
        first = months.get(key, (v, v))[0]
        months[key] = (first, v)
    if months:
        out += ["", "## Monatsergebnisse", "", "| Monat | Wert am Monatsende | Veränderung im Monat |",
                "|---|---|---|"]
        prev = None
        for key, (first, last) in months.items():
            base = prev if prev is not None else first
            change = (last / base - 1) if base else ZERO
            out.append(f"| {key[5:]}.{key[:4]} | {fmt_money(last, ccy)} | {fmt_pct(change, True, 1)} |")
            prev = last

    # alle Käufe und Verkäufe
    out += ["", "## Käufe und Verkäufe", ""]
    shown = fills[-max_trades:]
    if len(fills) > len(shown):
        out.append(f"(die letzten {len(shown)} von {len(fills)} – ältere stehen in der Datenbank des Kontos)")
        out.append("")
    out += ["| Zeitpunkt | Art | Wert | Stück | Kurs | Betrag | Gebühr | Gewinn | Grund |",
            "|---|---|---|---|---|---|---|---|---|"]
    try:                                       # Begründung der Strategie steht am Auftrag
        why = {o.id: o.reason for o in store.orders(run_id, limit=10 ** 6) if o.reason}
    except Exception:
        why = {}
    for f in shown:
        ts = _ts(f["ts"]).astimezone()
        amount = D(f["qty"]) * D(f["price"])
        gain = fmt_money(D(f["realized_pnl"]), ccy, True) if f.get("realized_pnl") not in (None, "") and \
            D(f["realized_pnl"]) != 0 else ""
        out.append(f"| {ts:%d.%m.%Y %H:%M} | {'Kauf' if f['side'] == 'buy' else 'Verkauf'} | "
                   f"{_md(names.get(f['symbol'], f['symbol']))} | {fmt_qty(D(f['qty']))} | "
                   f"{fmt_price(D(f['price']))} | {fmt_money(amount, ccy)} | {fmt_money(D(f['fee']), ccy)} | {gain} | "
                   f"{_md(why.get(f['order_id']) or f.get('tag'))} |")
    if not fills:
        out.append("| (keine) | | | | | | | | |")

    # Auffälligkeiten
    events = [e for e in store.events(run_id, limit=3000) if e["level"] in ("warn", "error")]
    out += ["", "## Auffälligkeiten", ""]
    if not events:
        out.append("- keine Warnungen oder Fehler")
    else:
        counts: dict[str, int] = {}
        for e in events:
            counts[e["category"]] = counts.get(e["category"], 0) + 1
        out.append("- Anzahl nach Bereich: " + ", ".join(f"{k}: {v}" for k, v in sorted(counts.items())))
        seen, recent = set(), []
        for e in reversed(events):
            text = e["message"][:200]
            if text not in seen:
                seen.add(text)
                recent.append((e, text))
            if len(recent) >= 15:
                break
        out.append("- Zuletzt (ohne Wiederholungen):")
        for e, text in recent:
            out.append(f"  - {_ts(e['ts']).astimezone():%d.%m.%Y %H:%M} [{e['level']}/{e['category']}] {_md(text)}")
    if extra:
        out += ["", "## Weitere Angaben", ""] + extra

    # Tagesverlauf
    daily: dict[str, Decimal] = OrderedDict()
    for ts, v in equity:
        daily[ts.astimezone().strftime("%Y-%m-%d")] = v
    items = list(daily.items())
    step = 1 if len(items) <= 400 else 7
    sampled = items[::step]
    if items and sampled[-1] != items[-1]:
        sampled.append(items[-1])
    out += ["", "## Tagesverlauf" + (" (wöchentlich)" if step > 1 else ""), "", "```csv", "datum;depotwert"]
    out += [f"{d};{v:.2f}" for d, v in sampled]
    out += ["```", "", "## Hinweise zum Lesen",
            "- „Gewinn“ bei Verkäufen = realisierter Gewinn nach Gebühren gegenüber dem Einstand.",
            "- „Grund“ = Begründung der Strategie zum Zeitpunkt des Auftrags (z. B. Trendwechsel, Umschichten).",
            "- Simulation: Ausführung zum nächsten verfügbaren Kurs mit Spread/Slippage laut Einstellungen; echte "
            "Ausführungen können abweichen."]
    return "\n".join(out) + "\n"


def save_report(text: str, folder: Path, stem: str) -> Path:
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in stem).strip("-") or "bericht"
    path = folder / f"TRAID-Testbericht-{safe}-{datetime.now():%Y%m%d-%H%M}.md"
    path.write_text(text, encoding="utf-8")
    return path
