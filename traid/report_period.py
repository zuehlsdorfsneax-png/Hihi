"""Wochen- und Monatsberichte als HTML (mit Grafik, Monatsrenditen, Käufen/Verkäufen, Steuer-Schätzung).

Die Datei ist eigenständig (keine Internetverbindung nötig) und lässt sich im Browser über
„Drucken → Als PDF speichern“ als PDF ablegen. Ablage: ``reports/<Lauf>/woche-JJJJ-Www.html`` bzw.
``monat-JJJJ-MM.html``.
"""
from __future__ import annotations

import html
import json
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from .money import ZERO, D, fmt_money, fmt_pct, fmt_qty
from .report import load_journal, reports_dir

MONTHS = ["Jan", "Feb", "Mär", "Apr", "Mai", "Jun", "Jul", "Aug", "Sep", "Okt", "Nov", "Dez"]


# ------------------------------------------------------------------------------------------ Zeiträume
def week_bounds(day: date) -> tuple[date, date]:
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=7)


def month_bounds(day: date) -> tuple[date, date]:
    start = day.replace(day=1)
    nxt = (start + timedelta(days=32)).replace(day=1)
    return start, nxt


def _utc(day: date, tz: str) -> datetime:
    return datetime.combine(day, time(0, 0), ZoneInfo(tz)).astimezone(timezone.utc)


def period_return(e0: Decimal, e1: Decimal, flow: Decimal) -> Decimal | None:
    """Rendite nach Modified Dietz (Ein-/Auszahlungen zur Hälfte gewichtet)."""
    base = e0 + flow / 2
    if base <= 0:
        return None
    return (e1 - e0 - flow) / base


def _flows(ledger: list[dict], start: datetime, end: datetime) -> Decimal:
    total = ZERO
    for row in ledger:
        if row["kind"] == "deposit" and row["ref"] != "start":
            ts = datetime.fromisoformat(row["ts"])
            if start <= ts < end:
                total += D(row["amount"])
    return total


def monthly_returns(curve: list[tuple[datetime, Decimal]], ledger: list[dict], starting: Decimal,
                    tz: str = "Europe/Berlin") -> list[tuple[int, int, Decimal | None]]:
    """[(Jahr, Monat, Rendite)] für alle Monate mit Depotwerten."""
    if not curve:
        return []
    zone = ZoneInfo(tz)
    last_in_month: dict[tuple[int, int], Decimal] = {}
    for ts, eq in curve:
        local = ts.astimezone(zone)
        last_in_month[(local.year, local.month)] = eq
    out = []
    prev = starting
    for (y, m) in sorted(last_in_month):
        start = _utc(date(y, m, 1), tz)
        end = _utc(month_bounds(date(y, m, 1))[1], tz)
        e1 = last_in_month[(y, m)]
        flow = _flows(ledger, start, end)
        out.append((y, m, period_return(prev, e1, flow)))
        prev = e1
    return out


def max_drawdown(values: list[Decimal]) -> Decimal:
    peak, worst = None, ZERO
    for v in values:
        peak = v if peak is None or v > peak else peak
        if peak and peak > 0:
            worst = min(worst, v / peak - 1)
    return worst


# ------------------------------------------------------------------------------------------ Analyse
def analyze_period(store, run_id: str, cfg, kind: str, day: date, snapshot=None,
                   tz: str = "Europe/Berlin") -> dict:
    p0, p1 = week_bounds(day) if kind == "woche" else month_bounds(day)
    start, end = _utc(p0, tz), _utc(p1, tz)
    run = store.get_run(run_id) or {}
    ccy = run.get("currency", cfg.currency)
    starting = D(run.get("starting_cash", "0"))
    curve = store.equity_curve(run_id)
    if snapshot is not None and snapshot.run_id == run_id and start <= snapshot.ts < end:
        curve = curve + [(snapshot.ts, snapshot.account.equity)]
    ledger = store.ledger(run_id)
    in_period = [(ts, eq) for ts, eq in curve if start <= ts < end]
    e0 = store.equity_before(run_id, start)
    if e0 is None:
        e0 = starting
    e1 = in_period[-1][1] if in_period else e0
    flow = _flows(ledger, start, end)
    deposits_total = sum((D(r["amount"]) for r in ledger if r["kind"] == "deposit"), ZERO)
    fills = store.fills_between(run_id, start, end)
    fees = sum((D(f["fee"]) for f in fills), ZERO)
    realized = sum((D(f["realized_pnl"]) for f in fills if f["realized_pnl"] not in (None, "")), ZERO)
    journal = [j for j in load_journal(run_id) if p0.isoformat() <= j.get("day", "") < p1.isoformat()]
    problems: dict[str, int] = {}
    for j in journal:
        for title in j.get("problems", []):
            problems[title] = problems.get(title, 0) + 1
    tax = None
    if getattr(cfg, "tax", None) is not None and cfg.tax.enabled:
        try:
            from .tax import tax_for_run
            prices = {s: p for s, (p, _) in snapshot.last_prices.items()} if snapshot is not None else None
            tax = tax_for_run(store, run_id, cfg, prices, end)
        except Exception:
            tax = None
    if kind == "woche":
        iso = p0.isocalendar()
        title = f"Wochenbericht KW {iso[1]}/{iso[0]}"
        name = f"woche-{iso[0]}-W{iso[1]:02d}"
    else:
        title = f"Monatsbericht {MONTHS[p0.month - 1]} {p0.year}"
        name = f"monat-{p0:%Y-%m}"
    return {
        "kind": kind, "title": title, "name": name, "run_id": run_id, "mode": run.get("mode", cfg.mode),
        "strategy": run.get("strategy", ""), "currency": ccy, "from": p0, "to": p1 - timedelta(days=1),
        "equity_start": e0, "equity_end": e1, "flow": flow, "result": e1 - e0 - flow,
        "return": period_return(e0, e1, flow), "total_pnl": e1 - deposits_total, "deposits": deposits_total,
        "drawdown": max_drawdown([e0] + [eq for _, eq in in_period]), "curve": in_period, "full_curve": curve,
        "fills": fills, "fees": fees, "realized": realized, "problems": problems, "days": len(journal),
        "months": monthly_returns(curve, ledger, starting, tz), "tax": tax, "tax_year": p0.year, "tz": tz,
    }


# ------------------------------------------------------------------------------------------ Darstellung
def _svg_line(points: list[tuple[datetime, Decimal]], ccy: str, tz: str, width=760, height=260) -> str:
    """Einzelne Linie (Depotwert) mit dezentem Raster, Achsenbeschriftung und Daten für den Hover."""
    if len(points) < 2:
        return '<p class="muted">Für eine Grafik braucht es mindestens zwei Depotwerte im Zeitraum.</p>'
    pad_l, pad_r, pad_t, pad_b = 78, 16, 12, 28
    xs = [p[0].timestamp() for p in points]
    ys = [float(p[1]) for p in points]
    lo, hi = min(ys), max(ys)
    if hi - lo < 1e-9:
        lo, hi = lo - 1, hi + 1
    span = hi - lo
    lo, hi = lo - span * 0.08, hi + span * 0.08
    x0, x1 = xs[0], xs[-1]

    def sx(x):
        return pad_l + (x - x0) / (x1 - x0 or 1) * (width - pad_l - pad_r)

    def sy(y):
        return pad_t + (hi - y) / (hi - lo) * (height - pad_t - pad_b)

    grid = []
    for i in range(5):
        v = lo + (hi - lo) * i / 4
        y = sy(v)
        grid.append(f'<line x1="{pad_l}" x2="{width - pad_r}" y1="{y:.1f}" y2="{y:.1f}" class="grid"/>'
                    f'<text x="{pad_l - 8}" y="{y + 4:.1f}" class="axis" text-anchor="end">'
                    f'{html.escape(fmt_money(v, ccy))}</text>')
    zone = ZoneInfo(tz)
    ticks = []
    for i in range(5):
        x = x0 + (x1 - x0) * i / 4
        label = datetime.fromtimestamp(x, zone).strftime("%d.%m." if x1 - x0 > 2 * 86400 else "%d.%m. %H:%M")
        anchor = "start" if i == 0 else ("end" if i == 4 else "middle")
        ticks.append(f'<text x="{sx(x):.1f}" y="{height - 8}" class="axis" text-anchor="{anchor}">{label}</text>')
    path = " ".join(f"{'M' if i == 0 else 'L'}{sx(x):.1f},{sy(y):.1f}" for i, (x, y) in enumerate(zip(xs, ys)))
    data = [[round(sx(x), 1), round(sy(y), 1), datetime.fromtimestamp(x, zone).strftime("%d.%m.%Y %H:%M"),
             fmt_money(y, ccy)] for x, y in zip(xs, ys)]
    return (f'<div class="chart"><svg viewBox="0 0 {width} {height}" role="img" '
            f'aria-label="Depotwert im Zeitraum">{"".join(grid)}{"".join(ticks)}'
            f'<path d="{path}" class="line"/>'
            f'<line class="cross" x1="0" x2="0" y1="{pad_t}" y2="{height - pad_b}" visibility="hidden"/>'
            f'<circle class="dot" r="4" cx="0" cy="0" visibility="hidden"/>'
            f'<rect class="hit" x="{pad_l}" y="{pad_t}" width="{width - pad_l - pad_r}" '
            f'height="{height - pad_t - pad_b}"/></svg><div class="tip" hidden></div>'
            f'<script type="application/json" class="pts">{json.dumps(data)}</script></div>')


def _month_table(months: list[tuple[int, int, Decimal | None]]) -> str:
    if not months:
        return '<p class="muted">Noch keine Monatswerte.</p>'
    years = sorted({y for y, _, _ in months})
    by = {(y, m): r for y, m, r in months}
    rows = []
    for y in years:
        cells = []
        total, have = Decimal(1), False
        for m in range(1, 13):
            r = by.get((y, m))
            if r is None:
                cells.append("<td></td>")
                continue
            have = True
            total *= (1 + r)
            # Färbung: blau = Gewinn, rot = Verlust, Stärke nach Betrag (bis ±5 %)
            level = min(4, int(abs(float(r)) / 0.0125) + 1) if r != 0 else 0
            cls = f"{'up' if r > 0 else 'dn'}{level}" if level else "zero"
            cells.append(f'<td class="{cls}" title="{MONTHS[m - 1]} {y}: {fmt_pct(r, True)}">{fmt_pct(r, True)}</td>')
        year_text = fmt_pct(total - 1, True) if have else ""
        rows.append(f"<tr><th>{y}</th>{''.join(cells)}<td class='year'>{year_text}</td></tr>")
    head = "".join(f"<th>{m}</th>" for m in MONTHS)
    return (f'<table class="months"><thead><tr><th></th>{head}<th>Jahr</th></tr></thead>'
            f'<tbody>{"".join(rows)}</tbody></table>'
            '<p class="muted small">Rendite je Monat nach Modified Dietz – Ein- und Auszahlungen zählen nicht als '
            'Gewinn. Blau = Plus, Rot = Minus, kräftiger = größerer Betrag.</p>')


def render_html(a: dict) -> str:
    ccy, tz = a["currency"], a["tz"]
    mode = {"paper": "Testbetrieb (virtuelles Geld, echte Kurse)", "broker_paper": "Broker-Demokonto",
            "live": "ECHTES GELD"}.get(a["mode"], a["mode"])
    e = html.escape
    ret = fmt_pct(a["return"], True) if a["return"] is not None else "–"
    tiles = [("Depotwert Ende", fmt_money(a["equity_end"], ccy), f"Anfang {fmt_money(a['equity_start'], ccy)}"),
             ("Ergebnis im Zeitraum", fmt_money(a["result"], ccy, True), f"Rendite {ret}"),
             ("Seit Start", fmt_money(a["total_pnl"], ccy, True), f"bei {fmt_money(a['deposits'], ccy)} eingezahlt"),
             ("Größter Rückgang", fmt_pct(a["drawdown"]), "vom Höchststand im Zeitraum"),
             ("Käufe/Verkäufe", str(len(a["fills"])), f"Gebühren {fmt_money(a['fees'], ccy)}")]
    tile_html = "".join(f'<div class="tile"><div class="label">{e(t)}</div><div class="value">{e(v)}</div>'
                        f'<div class="muted small">{e(s)}</div></div>' for t, v, s in tiles)
    trades = []
    for f in a["fills"][:200]:
        local = datetime.fromisoformat(f["ts"]).astimezone(ZoneInfo(tz))
        pnl = fmt_money(D(f["realized_pnl"]), ccy, True) if f["realized_pnl"] not in (None, "") else ""
        trades.append(f"<tr><td>{local:%d.%m. %H:%M}</td><td>{'Kauf' if f['side'] == 'buy' else 'Verkauf'}</td>"
                      f"<td>{e(f['symbol'])}</td><td class='num'>{fmt_qty(D(f['qty']))}</td>"
                      f"<td class='num'>{fmt_money(D(f['price']), ccy)}</td>"
                      f"<td class='num'>{fmt_money(D(f['fee']), ccy)}</td><td class='num'>{pnl}</td></tr>")
    trade_html = ("<table><thead><tr><th>Zeit</th><th>Art</th><th>Wert</th><th class='num'>Stück</th>"
                  "<th class='num'>Kurs</th><th class='num'>Gebühr</th><th class='num'>Ergebnis</th></tr></thead>"
                  f"<tbody>{''.join(trades)}</tbody></table>") if trades else \
        '<p class="muted">Keine Käufe oder Verkäufe – der Autopilot sah keinen Grund umzuschichten.</p>'
    if a["problems"]:
        prob = "".join(f"<li><b>Achtung:</b> {e(t)} <span class='muted'>({n}× in {a['days']} Tagesberichten)</span></li>"
                       for t, n in sorted(a["problems"].items(), key=lambda x: -x[1]))
    else:
        prob = f"<li>Keine Auffälligkeiten in {a['days']} Tagesberichten.</li>" if a["days"] else \
            "<li class='muted'>Keine Tagesberichte im Zeitraum.</li>"
    tax_html = ""
    if a["tax"] is not None:
        y = a["tax"].year(a["tax_year"])
        tax_html = (f"<h2>Steuern {a['tax_year']} (Schätzung)</h2><ul>"
                    f"<li>Realisierte Erträge: {fmt_money(y.ertrag_vor_steuer, ccy, True)} · Pauschbetrag genutzt: "
                    f"{fmt_money(y.pauschbetrag_genutzt, ccy)} · steuerpflichtig: {fmt_money(y.steuerpflichtig, ccy)}"
                    f"</li><li>Abgeltungsteuer + Soli{' + Kirchensteuer' if y.kirchensteuer else ''}: "
                    f"<b>{fmt_money(y.steuer, ccy)}</b></li>"
                    + (f"<li>Krypto/Gold unter 1 Jahr: {fmt_money(y.privat_kurzfristig, ccy, True)} → persönliche Steuer "
                       f"ca. <b>{fmt_money(y.privat_steuer, ccy)}</b> (Freigrenze 1.000 €)</li>"
                       if y.privat_kurzfristig else "")
                    + (f"<li>Bei Verkauf aller Werte zusätzlich ca. {fmt_money(a['tax'].latent, ccy)}</li>"
                       if a["tax"].latent else "")
                    + "</ul><p class='muted small'>Keine Steuerberatung. Maßgeblich ist die Jahressteuerbescheinigung "
                      "des Brokers.</p>")
    tax_html = forward_html(a) + tax_html
    table_rows = "".join(f"<tr><td>{ts.astimezone(ZoneInfo(tz)):%d.%m.%Y %H:%M}</td>"
                         f"<td class='num'>{fmt_money(v, ccy)}</td></tr>" for ts, v in a["curve"][-400:])
    return TEMPLATE.format(
        title=e(a["title"]), sub=e(f"{a['from']:%d.%m.%Y} – {a['to']:%d.%m.%Y} · {mode} · {a['strategy']}"),
        tiles=tile_html, chart=_svg_line(a["curve"], ccy, tz), table_rows=table_rows,
        months=_month_table(a["months"]), trades=trade_html, problems=prob, tax=tax_html,
        written=f"{datetime.now():%d.%m.%Y %H:%M}", run=e(a["run_id"]))


def forward_verdict(live: float, sim: float) -> tuple[float, str]:
    """Abweichung echt gegen Simulation in Prozentpunkten und kurze Bewertung."""
    diff = (live - sim) * 100
    if abs(diff) <= 1.0:
        return diff, "passt gut"
    if abs(diff) <= 3.0:
        return diff, "kleine Abweichung (normal)"
    return diff, "deutliche Abweichung – bitte prüfen"


def forward_html(a: dict) -> str:
    """Abschnitt „Vorwärtstest“ im Monatsbericht: echter Lauf gegen Simulation derselben Strategie im selben Monat."""
    fw = a.get("forward")
    if not fw or a.get("return") is None:
        return ""
    live, sim = float(a["return"]), float(fw["sim_return"])
    diff, verdict = forward_verdict(live, sim)
    icon = "Im Rahmen:" if abs(diff) <= 3 else "Achtung:"
    return ("<h2>Vorwärtstest: echt gegen Simulation</h2><ul>"
            f"<li>Dieser Lauf im Monat: <b>{fmt_pct(live, True)}</b></li>"
            f"<li>Simulation derselben Strategie mit denselben Kursen: <b>{fmt_pct(sim, True)}</b></li>"
            f"<li><b>{icon}</b> Abweichung {diff:+.1f} Prozentpunkte – {html.escape(verdict)}</li></ul>"
            "<p class='muted small'>Kleine Abweichungen sind normal: Ausführungszeitpunkt und -kurs, Gebühren "
            "(Limit/Maker statt Market), Kursverzögerung, Neustarts, Mindestmengen. Weicht es über mehrere Monate "
            "deutlich ab, stimmt etwas nicht (Diagnosepaket senden). Erst wenn es über Monate passt, das "
            "Echtgeld-Budget erhöhen.</p>")


def write_period_report(store, run_id: str, cfg, kind: str, day: date, snapshot=None,
                        tz: str = "Europe/Berlin", forward: dict | None = None) -> tuple[Path, dict]:
    if kind not in ("woche", "monat"):
        raise ValueError("kind muss 'woche' oder 'monat' sein")
    a = analyze_period(store, run_id, cfg, kind, day, snapshot, tz)
    a["forward"] = forward
    path = reports_dir(run_id) / f"{a['name']}.html"
    path.write_text(render_html(a), encoding="utf-8")
    return path, a


def list_period_reports() -> list[Path]:
    return sorted(reports_dir().glob("*/*.html"), key=lambda p: p.stat().st_mtime, reverse=True)


TEMPLATE = """<!doctype html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>TRAID {title}</title>
<style>
:root {{ color-scheme: light; --bg:#f6f7f9; --surface:#ffffff; --text:#191919; --muted:#666666; --grid:#e6e8eb;
  --series:#257de0; --up1:#cce3fd; --up2:#9dc8f7; --up3:#6aabf1; --up4:#2370cd; --dn1:#fbe0e0; --dn2:#f6b5b5;
  --dn3:#ef8586; --dn4:#ec4647; --zero:#efefef; --border:#e1e4e8; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ color-scheme: dark; --bg:#111214;
  --surface:#191919; --text:#efefef; --muted:#9c9c9c; --grid:#2c2d30; --series:#338ced; --up1:#0e3d7e;
  --up2:#1757ac; --up3:#2370cd; --up4:#338ced; --dn1:#4a1f20; --dn2:#7a2a2b; --dn3:#b23a3b; --dn4:#eb6263;
  --zero:#383838; --border:#2c2d30; }} }}
:root[data-theme="dark"] {{ color-scheme: dark; --bg:#111214; --surface:#191919; --text:#efefef; --muted:#9c9c9c;
  --grid:#2c2d30; --series:#338ced; --up1:#0e3d7e; --up2:#1757ac; --up3:#2370cd; --up4:#338ced; --dn1:#4a1f20;
  --dn2:#7a2a2b; --dn3:#b23a3b; --dn4:#eb6263; --zero:#383838; --border:#2c2d30; }}
body {{ margin:0; background:var(--bg); color:var(--text); font:15px/1.5 "Segoe UI",system-ui,sans-serif; }}
main {{ max-width:980px; margin:0 auto; padding:24px 16px 48px; }}
h1 {{ margin:0 0 4px; font-size:26px; }} h2 {{ margin:28px 0 10px; font-size:18px; }}
.muted {{ color:var(--muted); }} .small {{ font-size:13px; }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(170px,1fr)); gap:12px; margin-top:18px; }}
.tile, .card {{ background:var(--surface); border:1px solid var(--border); border-radius:10px; padding:12px 14px; }}
.tile .label {{ color:var(--muted); font-size:13px; }} .tile .value {{ font-size:22px; font-weight:600; }}
.chart {{ position:relative; background:var(--surface); border:1px solid var(--border); border-radius:10px;
  padding:10px; }}
svg {{ width:100%; height:auto; display:block; }}
.grid {{ stroke:var(--grid); stroke-width:1; }} .axis {{ fill:var(--muted); font-size:11px; }}
.line {{ fill:none; stroke:var(--series); stroke-width:2; stroke-linejoin:round; stroke-linecap:round; }}
.cross {{ stroke:var(--muted); stroke-width:1; stroke-dasharray:3 3; }}
.dot {{ fill:var(--series); stroke:var(--surface); stroke-width:2; }} .hit {{ fill:transparent; }}
.tip {{ position:absolute; pointer-events:none; background:var(--surface); border:1px solid var(--border);
  border-radius:6px; padding:4px 8px; font-size:13px; box-shadow:0 2px 8px rgba(0,0,0,.15); white-space:nowrap; }}
table {{ width:100%; border-collapse:collapse; background:var(--surface); border:1px solid var(--border);
  border-radius:10px; overflow:hidden; font-size:13px; }}
th, td {{ padding:6px 8px; border-bottom:1px solid var(--border); text-align:left; }}
.num {{ text-align:right; font-variant-numeric:tabular-nums; }}
.wrap {{ overflow-x:auto; }}
.months td, .months th {{ text-align:center; font-variant-numeric:tabular-nums; min-width:46px; }}
.months td.year {{ font-weight:600; }}
.up1 {{ background:var(--up1); }} .up2 {{ background:var(--up2); }} .up3 {{ background:var(--up3); color:#fff; }}
.up4 {{ background:var(--up4); color:#fff; }} .dn1 {{ background:var(--dn1); }} .dn2 {{ background:var(--dn2); }}
.dn3 {{ background:var(--dn3); color:#fff; }} .dn4 {{ background:var(--dn4); color:#fff; }}
.zero {{ background:var(--zero); }}
details {{ margin-top:8px; }} ul {{ padding-left:20px; }}
@media print {{ body {{ background:#fff; }} .tip, .cross, .dot {{ display:none; }} details {{ display:none; }} }}
</style></head>
<body><main>
<h1>TRAID – {title}</h1>
<div class="muted">{sub}</div>
<div class="tiles">{tiles}</div>
<h2>Depotwert</h2>
{chart}
<details><summary class="muted small">Werte als Tabelle</summary><div class="wrap"><table>
<thead><tr><th>Zeit</th><th class="num">Depotwert</th></tr></thead><tbody>{table_rows}</tbody></table></div></details>
<h2>Rendite je Monat (seit Start)</h2>
<div class="wrap">{months}</div>
<h2>Käufe und Verkäufe</h2>
<div class="wrap">{trades}</div>
<h2>Auffälligkeiten</h2>
<ul>{problems}</ul>
{tax}
<p class="muted small">Lauf {run} · erstellt {written} · Kein Anlageergebnis ist garantiert. Als PDF: Strg+P →
„Als PDF speichern“.</p>
</main>
<script>
document.querySelectorAll(".chart").forEach(function (box) {{
  var pts = JSON.parse(box.querySelector(".pts").textContent), svg = box.querySelector("svg");
  var cross = svg.querySelector(".cross"), dot = svg.querySelector(".dot"), tip = box.querySelector(".tip");
  function hide() {{ cross.setAttribute("visibility", "hidden"); dot.setAttribute("visibility", "hidden");
    tip.hidden = true; }}
  svg.querySelector(".hit").addEventListener("mousemove", function (ev) {{
    var p = svg.createSVGPoint(); p.x = ev.clientX; p.y = ev.clientY;
    var x = p.matrixTransform(svg.getScreenCTM().inverse()).x, best = pts[0];
    pts.forEach(function (q) {{ if (Math.abs(q[0] - x) < Math.abs(best[0] - x)) best = q; }});
    cross.setAttribute("x1", best[0]); cross.setAttribute("x2", best[0]);
    dot.setAttribute("cx", best[0]); dot.setAttribute("cy", best[1]);
    cross.setAttribute("visibility", "visible"); dot.setAttribute("visibility", "visible");
    tip.textContent = best[2] + " · " + best[3]; tip.hidden = false;
    var r = box.getBoundingClientRect(), left = ev.clientX - r.left + 12;
    if (left + tip.offsetWidth > r.width) left = ev.clientX - r.left - tip.offsetWidth - 12;
    tip.style.left = left + "px"; tip.style.top = (ev.clientY - r.top - 34) + "px";
  }});
  svg.querySelector(".hit").addEventListener("mouseleave", hide);
}});
</script>
</body></html>
"""
