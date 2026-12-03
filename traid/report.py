"""Tagesberichte und Lernjournal: was ist passiert, was lief schief, was lief gut, was lernt TRAID daraus.

Berichte liegen als Markdown unter %LOCALAPPDATA%\\TRAID\\reports\\<Lauf>\\JJJJ-MM-TT.md.
Zusätzlich wird je Bericht eine Zeile im Lernjournal (journal.jsonl) gespeichert. Daraus erkennt
TRAID wiederkehrende Probleme über mehrere Tage.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

from .config import AppConfig, app_home
from .money import D, fmt_money, fmt_pct, fmt_qty
from .storage import Store

#: Stichwort im Ablehnungsgrund -> (Kategorie, Tipp)
REJECT_TIPS = [
    ("Cash", "Geld reicht nicht", "Budget reicht nach Gebühren nicht. Bei Kleinstbeträgen „Gebührenfrei (Test)“ wählen "
                                  "oder den Testbetrag erhöhen."),
    ("Hebel", "Hebelgrenze", "Hebelgrenze erreicht – bei Kursbewegungen normal. Ggf. Max. Hebel prüfen."),
    ("alt", "Kurse veraltet", "Kurse kamen verspätet an (Internet/Kursquelle). TRAID hat zum Schutz nicht gehandelt."),
    ("geschlossen", "Börse geschlossen", "Auftrag außerhalb der Handelszeit – künftige Signale werden zur Eröffnung "
                                         "ausgeführt."),
    ("Gesperrt", "Schutzgrenze aktiv", "Tagesverlust- oder Drawdown-Grenze aktiv. Unter Risiko prüfen und ggf. freigeben."),
    ("Mindestwert", "Order zu klein", "Order lag unter dem Mindestwert des Brokers."),
    ("Position", "Positionsgrenze", "Ein einzelner Wert hätte zu viel vom Depot ausgemacht – Schutz vor Klumpenrisiko."),
    ("Budget-Deckel", "Budget-Deckel", "Der Budget-Deckel hat einen größeren Kauf verhindert – so gewollt."),
    ("Short", "Short gesperrt", "Leerverkauf ist nicht erlaubt – unter Einstellungen ankreuzbar."),
    ("Bruchstücke", "Bruchstücke", "Broker erlaubt hier keine Bruchteile."),
    ("Broker", "Broker-Ablehnung", "Der Broker hat abgelehnt – Grund im Verlauf prüfen (Konto, Berechtigung, Wertpapier)."),
]

SLIPPAGE_WARN = Decimal("0.005")      # > 0,5 % schlechter als der Entscheidungskurs


@dataclass
class Finding:
    level: str        # ok | info | warn | error
    title: str
    detail: str = ""
    tip: str = ""

    @property
    def icon(self) -> str:
        """Kennwort statt Emoji: „Fehler“, „Achtung“, „Info“, „OK“ – lesbar auch ohne Farbe."""
        return {"ok": "OK", "info": "Info", "warn": "Achtung", "error": "Fehler"}.get(self.level, "Info")


def reports_dir(run_id: str | None = None) -> Path:
    base = app_home() / "reports"
    path = base / run_id if run_id else base
    path.mkdir(parents=True, exist_ok=True)
    return path


def _bounds(day: date, tz: str) -> tuple[datetime, datetime]:
    zone = ZoneInfo(tz)
    start = datetime.combine(day, time(0, 0), zone).astimezone(timezone.utc)
    return start, start + timedelta(days=1)


def _local(ts: str | datetime, tz: str) -> str:
    if isinstance(ts, str):
        ts = datetime.fromisoformat(ts)
    return ts.astimezone(ZoneInfo(tz)).strftime("%H:%M")


def _classify_reject(reason: str) -> tuple[str, str]:
    for key, cat, tip in REJECT_TIPS:
        if key.lower() in reason.lower():
            return cat, tip
    return "Sonstiges", "Grund im Verlauf ansehen."


def analyze_day(store: Store, run_id: str, day: date, cfg: AppConfig, snapshot=None,
                learning: dict | None = None, tz: str = "Europe/Berlin") -> dict:
    """Sammelt alle Fakten eines Tages und leitet Auffälligkeiten mit Tipps ab."""
    start, end = _bounds(day, tz)
    run = store.get_run(run_id) or {}
    ccy = run.get("currency", cfg.currency)
    fills = store.fills_between(run_id, start, end)
    orders = store.orders_between(run_id, start, end)
    events = store.events_between(run_id, start, end)
    equity = store.equity_between(run_id, start, end)
    eq_start = store.equity_before(run_id, start)
    deposits_start = store.deposits(run_id, start)
    deposits_end = store.deposits(run_id, end)
    if eq_start is None:
        # Lauf hat an diesem Tag begonnen: Startkapital ist Anfangswert, keine Einzahlung des Tages
        eq_start = D(run.get("starting_cash", "0"))
        deposits_start = eq_start
    eq_end = equity[-1][1] if equity else eq_start
    if snapshot is not None and snapshot.ts.astimezone(ZoneInfo(tz)).date() == day:
        eq_end = snapshot.account.equity          # aktueller Stand für den laufenden Tag
    flow = deposits_end - deposits_start
    day_pnl = eq_end - eq_start - flow
    total_pnl = eq_end - deposits_end
    findings: list[Finding] = []
    good: list[str] = []

    # 1) Abgelehnte Aufträge
    rejected = [o for o in orders if o.status.value == "rejected"]
    if rejected:
        groups = Counter()
        tips: dict[str, str] = {}
        for o in rejected:
            cat, tip = _classify_reject(o.reason)
            groups[cat] += 1
            tips[cat] = tip
        for cat, n in groups.most_common():
            examples = "; ".join(o.reason for o in rejected if _classify_reject(o.reason)[0] == cat)[:240]
            findings.append(Finding("warn", f"{n}× Auftrag abgelehnt: {cat}", examples, tips[cat]))
    elif orders:
        good.append("Alle Aufträge wurden angenommen.")

    # 2) Ausführungsqualität (Slippage gegenüber Entscheidungskurs)
    by_id = {o.id: o for o in store.orders(run_id, limit=100000)} if fills else {}
    slips = []
    for f in fills:
        o = by_id.get(f["order_id"])
        if not o or not o.ref_price:
            continue
        sign = 1 if f["side"] == "buy" else -1
        slip = (D(f["price"]) - o.ref_price) / o.ref_price * sign
        slips.append((slip, f))
    if slips:
        avg = sum(s for s, _ in slips) / len(slips)
        bad = [(s, f) for s, f in slips if s > SLIPPAGE_WARN]
        if bad:
            detail = "; ".join(f"{f['symbol']} {fmt_pct(s)} schlechter" for s, f in bad[:5])
            findings.append(Finding("warn", f"{len(bad)} Ausführung(en) deutlich schlechter als erwartet", detail,
                                    "Kurslücke oder verzögerte Kurse. Bei Xetra-Kursen über Yahoo (~15 Min. "
                                    "verzögert) normal; für Echtgeld Broker-Kurse nutzen."))
        else:
            good.append(f"Ausführungen im Schnitt {fmt_pct(avg, signed=True)} vom Entscheidungskurs – unauffällig.")

    # 3) Daten, Risiko, Systemfehler aus dem Protokoll
    data_warn = [e for e in events if e["category"] == "data" and e["level"] in ("warn", "error")]
    missed = [e for e in data_warn if "verpasst" in e["message"]]
    if missed:
        findings.append(Finding("warn", "Kursdaten verpasst (PC im Ruhezustand oder offline?)",
                                "; ".join(e["message"] for e in missed[:3]),
                                "Energiesparmodus aus, PC laufen lassen. TRAID handelt verpasste Signale "
                                "bewusst nicht nach, sondern wartet auf die nächste Gelegenheit."))
    other_data = [e for e in data_warn if e not in missed]
    if other_data:
        findings.append(Finding("warn", f"{len(other_data)} Datenproblem(e) mit der Kursquelle",
                                "; ".join(e["message"] for e in other_data[:3]),
                                "Meist kurzzeitig (Internet/Yahoo). TRAID wiederholt automatisch."))
    elif events:
        good.append("Kursdaten kamen ohne Störung an.")
    risk_ev = [e for e in events if e["category"] == "risk" and e["level"] in ("warn", "error")]
    if risk_ev:
        findings.append(Finding("warn", f"{len(risk_ev)} Risiko-Ereignis(se)", "; ".join(e["message"] for e in risk_ev[:3]),
                                "Schutzgrenzen haben gegriffen – das ist ihr Zweck. Bei Häufung Risiko-Häkchen prüfen."))
    errors = [e for e in events if e["level"] == "error" and e["category"] in ("system", "strategy", "order")]
    if errors:
        findings.append(Finding("error", f"{len(errors)} Programmfehler", "; ".join(e["message"] for e in errors[:3]),
                                "Bitte Diagnosepaket erstellen (Berichte → Diagnosepaket) und weitergeben."))

    # 4) Verlust- und Gewinn-Trades
    closed = [(D(f["realized_pnl"]), f) for f in fills if f["realized_pnl"] not in (None, "")]
    losers = sorted([c for c in closed if c[0] < 0], key=lambda c: c[0])
    winners = sorted([c for c in closed if c[0] > 0], key=lambda c: c[0], reverse=True)
    if losers:
        findings.append(Finding("info", f"{len(losers)} Verkauf/Verkäufe mit Verlust",
                                "; ".join(f"{f['symbol']} {fmt_money(p, ccy, True)}" for p, f in losers[:3]),
                                "Einzelne Verluste gehören dazu – entscheidend ist das Ergebnis über Wochen."))
    if winners:
        good.append("Gewinne realisiert: " + ", ".join(f"{f['symbol']} {fmt_money(p, ccy, True)}" for p, f in winners[:3]))

    # 5) Vergleich mit einfachem Halten seit Start
    hold = None
    if snapshot is not None:
        rets = []
        for sym, (price, _) in snapshot.last_prices.items():
            start_price = store.get_checkpoint(run_id, f"start_price:{sym}")
            if start_price:
                rets.append(price / D(start_price) - 1)
        if rets and deposits_end > 0:
            hold = sum(rets) / len(rets)
            mine = total_pnl / deposits_end
            if mine + Decimal("0.01") < hold:
                findings.append(Finding("info", "Einfaches Halten lag seit Start vorn",
                                        f"TRAID {fmt_pct(mine, True)} gegenüber Halten {fmt_pct(hold, True)}",
                                        "Über kurze Zeit normal (Schutzregeln kosten in steigenden Märkten). "
                                        "Aussagekräftig erst nach Monaten."))
            else:
                good.append(f"Seit Start {fmt_pct(mine, True)} gegenüber einfachem Halten {fmt_pct(hold, True)}.")

    if not findings:
        findings.append(Finding("ok", "Keine Probleme erkannt"))
    tax = None
    if getattr(cfg, "tax", None) is not None and cfg.tax.enabled:
        try:
            from .tax import tax_for_run
            prices = {s: p for s, (p, _) in snapshot.last_prices.items()} if snapshot is not None else None
            tax = tax_for_run(store, run_id, cfg, prices, end)
        except Exception:      # Schätzung darf den Bericht nie verhindern
            tax = None
    return {
        "day": day.isoformat(), "run_id": run_id, "currency": ccy, "mode": run.get("mode", cfg.mode),
        "strategy": run.get("strategy", ""), "equity_start": eq_start, "equity_end": eq_end, "flow": flow,
        "day_pnl": day_pnl, "total_pnl": total_pnl, "deposits": deposits_end, "hold_return": hold,
        "fills": fills, "orders": len(orders), "rejected": len(rejected), "events": len(events),
        "findings": findings, "good": good, "learning": learning or {}, "tz": tz,
        "slippage_avg": (sum(s for s, _ in slips) / len(slips)) if slips else None,
        "tax": tax, "tax_year": day.year,
        # nur echte Aufträge: "Ziel 0" ohne Position heißt nur "nicht kaufen"
        "pending": {s: t for s, t in snapshot.pending.items()
                    if t is not None and (t != 0 or s in snapshot.account.positions)} if snapshot is not None else {},
    }


def recurring(journal: list[dict], days: int = 7) -> list[str]:
    """Probleme, die in mehreren der letzten Berichte auftauchen."""
    recent = journal[-days:]
    counter = Counter()
    for entry in recent:
        for title in set(entry.get("problems", [])):
            counter[re.sub(r"^\d+×\s*", "", title).strip()] += 1
    return [f"„{t}“ in {n} der letzten {len(recent)} Berichte" for t, n in counter.most_common() if n >= 2]


def render_markdown(a: dict, journal: list[dict] | None = None) -> str:
    ccy, tz = a["currency"], a["tz"]
    mode = {"paper": "Testbetrieb (virtuelles Geld, echte Kurse)", "broker_paper": "Broker-Demokonto",
            "live": "ECHTES GELD"}.get(a["mode"], a["mode"])
    lines = [f"# TRAID-Tagesbericht {datetime.fromisoformat(a['day']):%d.%m.%Y}",
             f"Lauf `{a['run_id']}` · {mode} · {a['strategy']}", "",
             "## Ergebnis",
             f"- Depotwert: {fmt_money(a['equity_start'], ccy)} → **{fmt_money(a['equity_end'], ccy)}** "
             f"(heute {fmt_money(a['day_pnl'], ccy, True)})"]
    if a["flow"]:
        lines.append(f"- Ein-/Auszahlungen heute: {fmt_money(a['flow'], ccy, True)} (zählen nicht als Gewinn)")
    pct = a["total_pnl"] / a["deposits"] if a["deposits"] > 0 else Decimal(0)
    lines.append(f"- Seit Start: {fmt_money(a['total_pnl'], ccy, True)} ({fmt_pct(pct, True)}) bei "
                 f"{fmt_money(a['deposits'], ccy)} Testbetrag")
    if a["hold_return"] is not None:
        lines.append(f"- Zum Vergleich einfach Halten derselben Werte seit Start: {fmt_pct(a['hold_return'], True)}")
    lines += render_tax_lines(a.get("tax"), a.get("tax_year"), ccy)
    lines += ["", "## Was ist passiert?"]
    if a["fills"]:
        for f in a["fills"][:25]:
            verb = "Gekauft" if f["side"] == "buy" else "Verkauft"
            value = D(f["qty"]) * D(f["price"])
            extra = f", Ergebnis {fmt_money(D(f['realized_pnl']), ccy, True)}" if f["realized_pnl"] else ""
            lines.append(f"- {_local(f['ts'], tz)} {verb} {fmt_qty(D(f['qty']))} × {f['symbol']} zu "
                         f"{fmt_money(D(f['price']), ccy)} (= {fmt_money(value, ccy)}, Gebühr "
                         f"{fmt_money(D(f['fee']), ccy)}{extra}) – {f['tag'] or 'manuell'}")
        if len(a["fills"]) > 25:
            lines.append(f"- … und {len(a['fills']) - 25} weitere")
    else:
        lines.append("- Keine Käufe oder Verkäufe – der Autopilot sah keinen Grund umzuschichten.")
    for symbol, target in (a.get("pending") or {}).items():
        action = "kaufen/aufstocken" if target and target > 0 else ("verkaufen" if target == 0 else "short")
        lines.append(f"- Wartet auf die nächste Börsenöffnung: {symbol} {action}")
    lines.append(f"- {a['orders']} Aufträge, davon {a['rejected']} abgelehnt; {a['events']} Protokolleinträge")
    lines += ["", "## Was lief schief? (Auffälligkeiten mit Tipps)"]
    for f in a["findings"]:
        lines.append(f"- {f.icon}: **{f.title}**" + (f" – {f.detail}" if f.detail else ""))
        if f.tip:
            lines.append(f"  - Tipp: {f.tip}")
    lines += ["", "## Was lief gut?"]
    lines += [f"- {g}" for g in a["good"]] or ["- (nichts Besonderes)"]
    lines += ["", "## Was TRAID daraus lernt"]
    if a["learning"].get("text"):
        lines.append(f"- Autopilot: {a['learning']['text']}")
    rec = recurring(journal or [])
    if rec:
        lines.append("- Wiederkehrend: " + "; ".join(rec) + " – siehe Tipps oben.")
    else:
        lines.append("- Keine wiederkehrenden Probleme in den letzten Berichten.")
    lines += ["", "_Kein Anlageergebnis ist garantiert. Testbetrieb: virtuelles Geld, echte Kurse._", ""]
    return "\n".join(lines)


def render_tax_lines(tax, year: int | None, ccy: str) -> list[str]:
    """Abschnitt 'Steuern (Schätzung)' für Berichte."""
    if tax is None or year is None:
        return []
    y = tax.year(year)
    lines = ["", f"## Steuern {year} (Schätzung, keine Steuerberatung)",
             f"- Realisierte Erträge {year}: {fmt_money(y.ertrag_vor_steuer, ccy, True)} "
             f"(davon Dividenden {fmt_money(y.dividenden, ccy)}, Zinsen {fmt_money(y.zinsen, ccy)}, "
             f"steuerfrei durch Teilfreistellung {fmt_money(y.teilfreistellung, ccy)})",
             f"- Sparerpauschbetrag genutzt: {fmt_money(y.pauschbetrag_genutzt, ccy)} · steuerpflichtig: "
             f"{fmt_money(y.steuerpflichtig, ccy)}",
             f"- Abgeltungsteuer {fmt_money(y.kapest, ccy)} + Soli {fmt_money(y.soli, ccy)}"
             + (f" + Kirchensteuer {fmt_money(y.kirchensteuer, ccy)}" if y.kirchensteuer else "")
             + f" = **{fmt_money(y.steuer, ccy)}**"]
    if tax.latent:
        lines.append(f"- Würden heute alle Werte verkauft: zusätzlich ca. {fmt_money(tax.latent, ccy)} Steuer")
    if y.verlust_aktien_rest or y.verlust_sonst_rest:
        lines.append(f"- Verlusttöpfe fürs nächste Jahr: Aktien {fmt_money(y.verlust_aktien_rest, ccy)}, "
                     f"Sonstige {fmt_money(y.verlust_sonst_rest, ccy)}")
    if y.privat_kurzfristig or y.privat_steuerfrei:
        lines.append(f"- Krypto/Gold: steuerfrei (> 1 Jahr gehalten) {fmt_money(y.privat_steuerfrei, ccy, True)}, "
                     f"kurzfristig {fmt_money(y.privat_kurzfristig, ccy, True)} → persönliche Steuer ca. "
                     f"**{fmt_money(y.privat_steuer, ccy)}**"
                     + (" (unter 1.000 € Freigrenze: steuerfrei)" if 0 < y.privat_kurzfristig < 1000 else ""))
    if y.privat_steuer:
        lines.append(f"- Steuern gesamt {year}: **{fmt_money(y.gesamt, ccy)}**")
    return lines


def load_journal(run_id: str) -> list[dict]:
    path = reports_dir(run_id) / "journal.jsonl"
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return out


def write_report(store: Store, run_id: str, day: date, cfg: AppConfig, snapshot=None,
                 learning: dict | None = None, tz: str = "Europe/Berlin") -> tuple[Path, dict]:
    analysis = analyze_day(store, run_id, day, cfg, snapshot, learning, tz)
    journal = [j for j in load_journal(run_id) if j.get("day") != analysis["day"]]
    text = render_markdown(analysis, journal)
    folder = reports_dir(run_id)
    path = folder / f"{day.isoformat()}.md"
    path.write_text(text, encoding="utf-8")
    entry = {"day": analysis["day"], "equity": str(analysis["equity_end"]), "day_pnl": str(analysis["day_pnl"]),
             "total_pnl": str(analysis["total_pnl"]), "fills": len(analysis["fills"]),
             "rejected": analysis["rejected"],
             "problems": [f.title for f in analysis["findings"] if f.level in ("warn", "error")],
             "written": datetime.now(timezone.utc).isoformat()}
    journal.append(entry)
    (folder / "journal.jsonl").write_text("\n".join(json.dumps(j, ensure_ascii=False) for j in journal) + "\n",
                                          encoding="utf-8")
    return path, analysis


def list_reports() -> list[Path]:
    return sorted(reports_dir().glob("*/*.md"), key=lambda p: (p.stem, p.stat().st_mtime), reverse=True)
