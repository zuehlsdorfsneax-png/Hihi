"""SQLite-Speicher: Läufe, Aufträge, Ausführungen, Kassenbuch, Equity, Ereignisse, Kurse.

* Geld und Stückzahlen werden als TEXT (Decimal) gespeichert – centgenau.
* Eindeutige Schlüssel (run_id, fill_id) bzw. (run_id, kind, ref) verhindern
  Doppelbuchungen, auch wenn ein Ereignis nach einem Absturz erneut kommt.
* Ausführung + Kassenbuch werden in EINER Transaktion geschrieben.
"""
from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .models import Bar, Event, Fill, Order, OrderStatus, OrderType, Side, TimeInForce
from .money import D, cents

SCHEMA_VERSION = 2

#: Schritte von Version n-1 auf n. Vor jeder Migration wird automatisch gesichert.
MIGRATIONS: dict[int, list[str]] = {
    2: ["ALTER TABLE orders ADD COLUMN ref_price TEXT"],
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    mode TEXT NOT NULL,
    broker TEXT NOT NULL,
    data_provider TEXT NOT NULL,
    strategy TEXT NOT NULL,
    config_json TEXT NOT NULL,
    config_hash TEXT NOT NULL,
    data_hash TEXT,
    starting_cash TEXT NOT NULL,
    currency TEXT NOT NULL,
    status TEXT NOT NULL,
    ended_at TEXT,
    result_json TEXT
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT,
    ts TEXT NOT NULL,
    level TEXT NOT NULL,
    category TEXT NOT NULL,
    message TEXT NOT NULL,
    data_json TEXT
);
CREATE INDEX IF NOT EXISTS ix_events_run ON events(run_id, id);
CREATE TABLE IF NOT EXISTS orders (
    run_id TEXT NOT NULL REFERENCES runs(id),
    order_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    qty TEXT NOT NULL,
    type TEXT NOT NULL,
    limit_price TEXT,
    stop_price TEXT,
    tif TEXT NOT NULL,
    status TEXT NOT NULL,
    filled_qty TEXT NOT NULL,
    avg_fill_price TEXT,
    broker_order_id TEXT,
    tag TEXT,
    reason TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT,
    PRIMARY KEY (run_id, order_id)
);
CREATE TABLE IF NOT EXISTS fills (
    run_id TEXT NOT NULL REFERENCES runs(id),
    fill_id TEXT NOT NULL,
    order_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    side TEXT NOT NULL,
    qty TEXT NOT NULL,
    price TEXT NOT NULL,
    fee TEXT NOT NULL,
    realized_pnl TEXT,
    ts TEXT NOT NULL,
    tag TEXT,
    PRIMARY KEY (run_id, fill_id)
);
CREATE TABLE IF NOT EXISTS cash_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL REFERENCES runs(id),
    ts TEXT NOT NULL,
    kind TEXT NOT NULL,
    amount TEXT NOT NULL,
    ref TEXT NOT NULL,
    note TEXT,
    UNIQUE (run_id, kind, ref)
);
CREATE TABLE IF NOT EXISTS equity (
    run_id TEXT NOT NULL REFERENCES runs(id),
    ts TEXT NOT NULL,
    equity TEXT NOT NULL,
    cash TEXT NOT NULL,
    gross_exposure TEXT NOT NULL,
    realized TEXT NOT NULL,
    unrealized TEXT NOT NULL,
    PRIMARY KEY (run_id, ts)
);
CREATE TABLE IF NOT EXISTS bars (
    symbol TEXT NOT NULL,
    interval TEXT NOT NULL,
    ts TEXT NOT NULL,
    open TEXT NOT NULL,
    high TEXT NOT NULL,
    low TEXT NOT NULL,
    close TEXT NOT NULL,
    volume TEXT,
    source TEXT,
    PRIMARY KEY (symbol, interval, ts)
);
CREATE TABLE IF NOT EXISTS checkpoints (
    run_id TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    PRIMARY KEY (run_id, key)
);
"""


def _ts(value: datetime) -> str:
    if value.tzinfo is None:
        value = value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc).isoformat()


def _parse_ts(text: str) -> datetime:
    return datetime.fromisoformat(text)


def _opt(value) -> str | None:
    return None if value is None else str(value)


class Store:
    """Thread-sicherer SQLite-Zugriff (eine Verbindung, ein Lock)."""

    def __init__(self, path: str | Path = ":memory:"):
        self.path = str(path)
        self._lock = threading.RLock()
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path, check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        if self.path != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA synchronous=FULL")
        self._migrate()

    # ------------------------------------------------------------------ Basis
    def _migrate(self) -> None:
        with self._lock:
            self.conn.executescript(SCHEMA)
            row = self.conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            if row is None:
                version = 1          # frisch angelegt im Grundschema
                self.conn.execute("INSERT INTO meta(key, value) VALUES('schema_version', '1')")
            else:
                version = int(row["value"])
            if version > SCHEMA_VERSION:
                raise RuntimeError(
                    f"Datenbank hat Schema {version}, dieses Programm kennt nur {SCHEMA_VERSION}. "
                    "Bitte neuere TRAID-Version verwenden.")
            if version < SCHEMA_VERSION and row is not None and self.path != ":memory:":
                self.backup(f"{self.path}.v{version}.bak")      # Rückweg: alte Version + diese Sicherung
            while version < SCHEMA_VERSION:
                version += 1
                self.conn.execute("BEGIN")
                try:
                    for statement in MIGRATIONS[version]:
                        self.conn.execute(statement)
                    self.conn.execute("UPDATE meta SET value=? WHERE key='schema_version'", (str(version),))
                    self.conn.execute("COMMIT")
                except Exception:
                    self.conn.execute("ROLLBACK")
                    raise

    def schema_version(self) -> int:
        row = self.conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        return int(row["value"])

    def close(self) -> None:
        with self._lock:
            self.conn.close()

    def backup(self, target: str | Path) -> Path:
        """Online-Backup (sicher auch bei offenem WAL)."""
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:  # RLock: auch während der Migration nutzbar
            dest = sqlite3.connect(str(target))
            try:
                self.conn.backup(dest)
            finally:
                dest.close()
        return target

    def integrity_ok(self) -> bool:
        with self._lock:
            return self.conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"

    # ------------------------------------------------------------------ Läufe
    def create_run(self, *, mode: str, broker: str, data_provider: str, strategy: str,
                   config: dict, config_hash: str, starting_cash, currency: str,
                   ts: datetime, data_hash: str | None = None, run_id: str | None = None) -> str:
        run_id = run_id or uuid.uuid4().hex[:12]
        starting_cash = cents(starting_cash)
        with self._lock:
            self.conn.execute("BEGIN")
            try:
                self.conn.execute(
                    "INSERT INTO runs(id, created_at, mode, broker, data_provider, strategy, config_json,"
                    " config_hash, data_hash, starting_cash, currency, status) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (run_id, _ts(ts), mode, broker, data_provider, strategy,
                     json.dumps(config, ensure_ascii=False), config_hash, data_hash,
                     str(starting_cash), currency, "running"))
                self.conn.execute(
                    "INSERT INTO cash_ledger(run_id, ts, kind, amount, ref, note) VALUES (?,?,?,?,?,?)",
                    (run_id, _ts(ts), "deposit", str(starting_cash), "start", "Startkapital"))
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise
        return run_id

    def finish_run(self, run_id: str, status: str, ts: datetime, result: dict | None = None) -> None:
        with self._lock:
            self.conn.execute("UPDATE runs SET status=?, ended_at=?, result_json=? WHERE id=?",
                              (status, _ts(ts), json.dumps(result or {}, default=str), run_id))

    def set_run_status(self, run_id: str, status: str) -> None:
        with self._lock:
            self.conn.execute("UPDATE runs SET status=? WHERE id=?", (status, run_id))

    def list_runs(self, limit: int = 50) -> list[dict]:
        rows = self.conn.execute(
            "SELECT id, created_at, mode, broker, strategy, config_hash, data_hash, starting_cash,"
            " currency, status, ended_at, result_json FROM runs ORDER BY created_at DESC LIMIT ?",
            (limit,)).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["result"] = json.loads(d.pop("result_json") or "{}")
            out.append(d)
        return out

    def get_run(self, run_id: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
        return dict(row) if row else None

    # ------------------------------------------------------------------ Ereignisse
    def add_event(self, run_id: str | None, event: Event) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO events(run_id, ts, level, category, message, data_json) VALUES (?,?,?,?,?,?)",
                (run_id, _ts(event.ts), event.level, event.category, event.message,
                 json.dumps(event.data, default=str, ensure_ascii=False) if event.data else None))

    def events(self, run_id: str | None = None, limit: int = 500, level: str | None = None) -> list[dict]:
        sql = "SELECT * FROM events"
        args: list = []
        cond = []
        if run_id:
            cond.append("run_id=?")
            args.append(run_id)
        if level:
            cond.append("level=?")
            args.append(level)
        if cond:
            sql += " WHERE " + " AND ".join(cond)
        sql += " ORDER BY id DESC LIMIT ?"
        args.append(limit)
        return [dict(r) for r in self.conn.execute(sql, args).fetchall()]

    # ------------------------------------------------------------------ Aufträge
    def upsert_order(self, run_id: str, order: Order) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT INTO orders(run_id, order_id, symbol, side, qty, type, limit_price, stop_price, tif,"
                " status, filled_qty, avg_fill_price, broker_order_id, tag, reason, created_at, updated_at, ref_price)"
                " VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(run_id, order_id) DO UPDATE SET status=excluded.status,"
                " filled_qty=excluded.filled_qty, avg_fill_price=excluded.avg_fill_price,"
                " broker_order_id=excluded.broker_order_id, reason=excluded.reason,"
                " updated_at=excluded.updated_at",
                (run_id, order.id, order.symbol, order.side.value, str(order.qty), order.type.value,
                 _opt(order.limit_price), _opt(order.stop_price), order.tif.value, order.status.value,
                 str(order.filled_qty), _opt(order.avg_fill_price), order.broker_order_id, order.tag,
                 order.reason, _ts(order.created_at), _ts(order.updated_at or order.created_at),
                 _opt(order.ref_price)))

    def orders(self, run_id: str, limit: int = 1000) -> list[Order]:
        rows = self.conn.execute(
            "SELECT * FROM orders WHERE run_id=? ORDER BY created_at DESC, order_id DESC LIMIT ?",
            (run_id, limit)).fetchall()
        return [self._row_to_order(r) for r in rows]

    @staticmethod
    def _row_to_order(r) -> Order:
        return Order(
            id=r["order_id"], symbol=r["symbol"], side=Side(r["side"]), qty=D(r["qty"]),
            type=OrderType(r["type"]),
            limit_price=D(r["limit_price"]) if r["limit_price"] else None,
            stop_price=D(r["stop_price"]) if r["stop_price"] else None,
            tif=TimeInForce(r["tif"]), created_at=_parse_ts(r["created_at"]),
            status=OrderStatus(r["status"]), filled_qty=D(r["filled_qty"]),
            avg_fill_price=D(r["avg_fill_price"]) if r["avg_fill_price"] else None,
            broker_order_id=r["broker_order_id"], tag=r["tag"] or "", reason=r["reason"] or "",
            updated_at=_parse_ts(r["updated_at"]) if r["updated_at"] else None,
            ref_price=D(r["ref_price"]) if r["ref_price"] else None)

    # ------------------------------------------------------------------ Ausführungen
    def record_fill(self, run_id: str, fill: Fill, realized_pnl: Decimal | None = None) -> bool:
        """Schreibt Ausführung + Kassenbuch atomar. False = war schon gebucht."""
        trade_amount = -cents(fill.signed_qty * fill.price)
        with self._lock:
            self.conn.execute("BEGIN IMMEDIATE")
            try:
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO fills(run_id, fill_id, order_id, symbol, side, qty, price, fee,"
                    " realized_pnl, ts, tag) VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (run_id, fill.fill_id, fill.order_id, fill.symbol, fill.side.value, str(fill.qty),
                     str(fill.price), str(fill.fee), _opt(realized_pnl), _ts(fill.ts), fill.tag))
                if cur.rowcount == 0:
                    self.conn.execute("ROLLBACK")
                    return False
                self.conn.execute(
                    "INSERT INTO cash_ledger(run_id, ts, kind, amount, ref, note) VALUES (?,?,?,?,?,?)",
                    (run_id, _ts(fill.ts), "trade", str(trade_amount), fill.fill_id,
                     f"{fill.side.value} {fill.qty} {fill.symbol} @ {fill.price}"))
                if fill.fee:
                    self.conn.execute(
                        "INSERT INTO cash_ledger(run_id, ts, kind, amount, ref, note) VALUES (?,?,?,?,?,?)",
                        (run_id, _ts(fill.ts), "fee", str(-fill.fee), fill.fill_id, "Ordergebühr"))
                self.conn.execute("COMMIT")
                return True
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def has_fill(self, run_id: str, fill_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM fills WHERE run_id=? AND fill_id=?",
                                 (run_id, fill_id)).fetchone() is not None

    def fills(self, run_id: str, limit: int | None = None) -> list[Fill]:
        sql = "SELECT * FROM fills WHERE run_id=? ORDER BY ts, rowid"
        args: tuple = (run_id,)
        if limit:
            sql = "SELECT * FROM (SELECT *, rowid AS r FROM fills WHERE run_id=? ORDER BY ts DESC, rowid DESC LIMIT ?) ORDER BY ts, r"
            args = (run_id, limit)
        rows = self.conn.execute(sql, args).fetchall()
        return [Fill(fill_id=r["fill_id"], order_id=r["order_id"], symbol=r["symbol"], side=Side(r["side"]),
                     qty=D(r["qty"]), price=D(r["price"]), fee=D(r["fee"]), ts=_parse_ts(r["ts"]),
                     tag=r["tag"] or "") for r in rows]

    def auto_traded_symbols(self, run_id: str | None = None, mode: str | None = None,
                            broker: str | None = None) -> set[str]:
        """Werte, die TRAID selbst gehandelt hat (Strategie, Schutz, Umschichtung – nicht „Handel von Hand“), in einem
        Lauf oder über alle Läufe eines Brokers und einer Konto-Art. Grundlage für den Stufenwechsel (Version 4.1):
        nur solche Werte verkauft TRAID, wenn sie nicht mehr zur Stufe gehören."""
        if run_id is not None:
            where, args = "o.run_id=?", (run_id,)
        else:
            where, args = "r.mode=? AND r.broker=?", (mode, broker)
        with self._lock:                   # auch aus dem Server-Thread der Oberfläche (Vorschau)
            rows = self.conn.execute(
                "SELECT DISTINCT o.symbol, o.filled_qty FROM orders o JOIN runs r ON o.run_id = r.id "
                f"WHERE {where} AND COALESCE(o.tag, '') NOT IN ('', 'manuell')", args).fetchall()
        return {r["symbol"] for r in rows if D(r["filled_qty"] or "0") > 0}

    def fills_for_account(self, mode: str, broker: str) -> list[Fill]:
        """Alle eigenen Ausführungen über alle Läufe mit diesem Broker und dieser Konto-Art (für eigene Bestände)."""
        rows = self.conn.execute(
            "SELECT f.* FROM fills f JOIN runs r ON f.run_id = r.id WHERE r.mode=? AND r.broker=? "
            "ORDER BY f.ts, f.rowid", (mode, broker)).fetchall()
        return [Fill(fill_id=r["fill_id"], order_id=r["order_id"], symbol=r["symbol"], side=Side(r["side"]),
                     qty=D(r["qty"]), price=D(r["price"]), fee=D(r["fee"]), ts=_parse_ts(r["ts"]),
                     tag=r["tag"] or "") for r in rows]

    def fill_rows(self, run_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM fills WHERE run_id=? ORDER BY ts, rowid", (run_id,)).fetchall()]

    # ------------------------------------------------------------------ Kassenbuch
    def add_ledger(self, run_id: str, ts: datetime, kind: str, amount, ref: str, note: str = "") -> bool:
        with self._lock:
            cur = self.conn.execute(
                "INSERT OR IGNORE INTO cash_ledger(run_id, ts, kind, amount, ref, note) VALUES (?,?,?,?,?,?)",
                (run_id, _ts(ts), kind, str(cents(amount)), ref, note))
            return cur.rowcount == 1

    def ledger(self, run_id: str) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM cash_ledger WHERE run_id=? ORDER BY id", (run_id,)).fetchall()]

    def ledger_balance(self, run_id: str) -> Decimal:
        total = Decimal("0")
        for r in self.conn.execute("SELECT amount FROM cash_ledger WHERE run_id=?", (run_id,)):
            total += D(r["amount"])
        return total

    # ------------------------------------------------------------------ Equity
    def add_equity(self, run_id: str, ts: datetime, equity, cash, gross, realized, unrealized) -> None:
        with self._lock:
            self.conn.execute(
                "INSERT OR REPLACE INTO equity(run_id, ts, equity, cash, gross_exposure, realized, unrealized)"
                " VALUES (?,?,?,?,?,?,?)",
                (run_id, _ts(ts), str(cents(equity)), str(cents(cash)), str(cents(gross)),
                 str(cents(realized)), str(cents(unrealized))))

    def add_equity_many(self, run_id: str, rows: list[tuple]) -> None:
        with self._lock:
            self.conn.execute("BEGIN")
            try:
                self.conn.executemany(
                    "INSERT OR REPLACE INTO equity(run_id, ts, equity, cash, gross_exposure, realized, unrealized)"
                    " VALUES (?,?,?,?,?,?,?)",
                    [(run_id, _ts(ts), str(cents(e)), str(cents(c)), str(cents(g)), str(cents(r)), str(cents(u)))
                     for ts, e, c, g, r, u in rows])
                self.conn.execute("COMMIT")
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def equity_curve(self, run_id: str) -> list[tuple[datetime, Decimal]]:
        return [(_parse_ts(r["ts"]), D(r["equity"])) for r in self.conn.execute(
            "SELECT ts, equity FROM equity WHERE run_id=? ORDER BY ts", (run_id,))]

    # ------------------------------------------------------------------ Kurse
    def save_bars(self, bars: list[Bar], interval: str, source: str) -> int:
        with self._lock:
            self.conn.execute("BEGIN")
            try:
                before = self.conn.total_changes
                self.conn.executemany(
                    "INSERT OR IGNORE INTO bars(symbol, interval, ts, open, high, low, close, volume, source)"
                    " VALUES (?,?,?,?,?,?,?,?,?)",
                    [(b.symbol, interval, _ts(b.ts), str(b.open), str(b.high), str(b.low), str(b.close),
                      _opt(b.volume), source) for b in bars if b.final])
                self.conn.execute("COMMIT")
                return self.conn.total_changes - before
            except Exception:
                self.conn.execute("ROLLBACK")
                raise

    def load_bars(self, symbol: str, interval: str, start: datetime | None = None,
                  end: datetime | None = None) -> list[Bar]:
        sql = "SELECT * FROM bars WHERE symbol=? AND interval=?"
        args: list = [symbol, interval]
        if start:
            sql += " AND ts>=?"
            args.append(_ts(start))
        if end:
            sql += " AND ts<=?"
            args.append(_ts(end))
        sql += " ORDER BY ts"
        return [Bar(symbol=r["symbol"], ts=_parse_ts(r["ts"]), open=D(r["open"]), high=D(r["high"]),
                    low=D(r["low"]), close=D(r["close"]),
                    volume=D(r["volume"]) if r["volume"] is not None else None)
                for r in self.conn.execute(sql, args)]

    # ------------------------------------------------------------------ Zeiträume (für Berichte)
    def fills_between(self, run_id: str, start: datetime, end: datetime) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM fills WHERE run_id=? AND ts>=? AND ts<? ORDER BY ts, rowid",
            (run_id, _ts(start), _ts(end))).fetchall()]

    def orders_between(self, run_id: str, start: datetime, end: datetime) -> list[Order]:
        return [self._row_to_order(r) for r in self.conn.execute(
            "SELECT * FROM orders WHERE run_id=? AND created_at>=? AND created_at<? ORDER BY created_at",
            (run_id, _ts(start), _ts(end))).fetchall()]

    def events_between(self, run_id: str, start: datetime, end: datetime) -> list[dict]:
        return [dict(r) for r in self.conn.execute(
            "SELECT * FROM events WHERE run_id=? AND ts>=? AND ts<? ORDER BY id",
            (run_id, _ts(start), _ts(end))).fetchall()]

    def equity_between(self, run_id: str, start: datetime, end: datetime) -> list[tuple[datetime, Decimal]]:
        return [(_parse_ts(r["ts"]), D(r["equity"])) for r in self.conn.execute(
            "SELECT ts, equity FROM equity WHERE run_id=? AND ts>=? AND ts<? ORDER BY ts",
            (run_id, _ts(start), _ts(end)))]

    def equity_before(self, run_id: str, ts: datetime) -> Decimal | None:
        row = self.conn.execute("SELECT equity FROM equity WHERE run_id=? AND ts<? ORDER BY ts DESC LIMIT 1",
                                (run_id, _ts(ts))).fetchone()
        return D(row["equity"]) if row else None

    def deposits(self, run_id: str, until: datetime | None = None) -> Decimal:
        sql = "SELECT amount FROM cash_ledger WHERE run_id=? AND kind='deposit'"
        args: list = [run_id]
        if until is not None:
            sql += " AND ts<?"
            args.append(_ts(until))
        return sum((D(r["amount"]) for r in self.conn.execute(sql, args)), Decimal("0"))

    def stats(self) -> dict:
        out = {}
        for table in ("runs", "orders", "fills", "cash_ledger", "equity", "events", "bars"):
            out[table] = self.conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        out["schema_version"] = self.schema_version()
        return out

    # ------------------------------------------------------------------ Checkpoints
    def set_checkpoint(self, run_id: str, key: str, value: str) -> None:
        with self._lock:
            self.conn.execute("INSERT OR REPLACE INTO checkpoints(run_id, key, value) VALUES (?,?,?)",
                              (run_id, key, value))

    def get_checkpoint(self, run_id: str, key: str) -> str | None:
        row = self.conn.execute("SELECT value FROM checkpoints WHERE run_id=? AND key=?",
                                (run_id, key)).fetchone()
        return row["value"] if row else None
