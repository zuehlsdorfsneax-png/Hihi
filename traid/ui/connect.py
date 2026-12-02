"""Dialog 'Echtes Geld / Broker verbinden': Zugang einrichten und gefahrlos testen (ohne Aufträge)."""
from __future__ import annotations

import copy
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from ..credentials import alpaca_keys, get_secret, mask, set_secret
from ..money import fmt_money
from .theme import ui_font
from .wizard import parse_amount

PORTS = {("tws", "paper"): 7497, ("tws", "live"): 7496, ("gateway", "paper"): 4002, ("gateway", "live"): 4001}


class ConnectDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.cfg = copy.deepcopy(app.controller.cfg)
        self.result = False
        self.title("Echtes Geld / Broker verbinden")
        self.configure(bg=app.pal["bg"])
        self.transient(app)
        self.geometry(f"820x{min(720, self.winfo_screenheight() - 80)}")
        c = self.cfg
        self.v_broker = tk.StringVar(value=c.broker if c.broker in ("ibkr", "alpaca", "kraken") else "ibkr")
        self.v_kind = tk.StringVar(value="live" if c.mode == "live" else "paper")
        self.v_app = tk.StringVar(value="gateway" if c.ibkr.port in (4001, 4002) else "tws")
        self.v_host = tk.StringVar(value=c.ibkr.host)
        self.v_port = tk.StringVar(value=str(c.ibkr.port))
        self.v_client = tk.StringVar(value=str(c.ibkr.client_id))
        self.v_exchange = tk.StringVar(value=c.ibkr.primary_exchange)
        self.v_key = tk.StringVar()
        self.v_secret = tk.StringVar()
        self.v_cap = tk.StringVar(value=f"{c.trading.capital_limit or 50:g}".replace(".", ","))
        self.v_maxorder = tk.StringVar(value=f"{c.risk.max_order_value or 25:g}".replace(".", ","))

        ttk.Label(self, text="Echtes Geld / Broker verbinden", style="Title.TLabel").pack(anchor="w", padx=20, pady=(16, 0))
        ttk.Label(self, style="MutedBg.TLabel", wraplength=780, justify="left", text=(
            "Hier verbindest du TRAID mit deinem eigenen Depot. „Verbindung testen“ liest nur Kontostand und "
            "Positionen – es werden KEINE Aufträge gesendet. Gehandelt wird erst, wenn du im Modus „Echtes Geld“ "
            "startest und das ausdrücklich bestätigst. Voraussetzung: eigenes Konto (ab 18), API-Zugang beim Broker."
        )).pack(anchor="w", padx=20)
        nav = ttk.Frame(self)                       # Knöpfe zuerst unten verankern (kleine Bildschirme)
        nav.pack(side="bottom", fill="x", padx=20, pady=(0, 16))
        ttk.Button(nav, text="Übernehmen", style="Accent.TButton", command=self._apply).pack(side="right")
        ttk.Button(nav, text="Abbrechen", command=self.destroy).pack(side="right", padx=8)
        body = ttk.Frame(self, style="Panel.TFrame", padding=16)
        body.pack(fill="both", expand=True, padx=20, pady=10)

        row = ttk.Frame(body, style="Inner.TFrame")
        row.pack(anchor="w")
        ttk.Label(row, text="Broker:", style="Panel.TLabel", width=16).pack(side="left")
        for key, label in (("ibkr", "Interactive Brokers (Xetra + USA)"), ("alpaca", "Alpaca (nur USA)"),
                           ("kraken", "Kraken (Krypto)")):
            ttk.Radiobutton(row, text=label, value=key, variable=self.v_broker, command=self._render).pack(side="left", padx=(0, 14))
        row = ttk.Frame(body, style="Inner.TFrame")
        row.pack(anchor="w", pady=(6, 0))
        ttk.Label(row, text="Konto-Art:", style="Panel.TLabel", width=16).pack(side="left")
        ttk.Radiobutton(row, text="Demokonto (Paper) – empfohlen zuerst", value="paper", variable=self.v_kind,
                        command=self._render).pack(side="left", padx=(0, 14))
        ttk.Radiobutton(row, text="ECHTES GELD", value="live", variable=self.v_kind, command=self._render).pack(side="left")

        self.specific = ttk.Frame(body, style="Inner.TFrame")
        self.specific.pack(fill="x", pady=(12, 0))

        ttk.Separator(body).pack(fill="x", pady=10)
        lim = ttk.Frame(body, style="Inner.TFrame")
        lim.pack(anchor="w")
        ttk.Label(lim, text="Budget-Deckel:", style="Panel.TLabel", width=16).pack(side="left")
        ttk.Entry(lim, textvariable=self.v_cap, width=10).pack(side="left")
        ttk.Label(lim, text="€  – so viel darf TRAID vom Konto höchstens einsetzen (egal wie viel darauf liegt)",
                  style="Muted.TLabel").pack(side="left", padx=8)
        self.budget_info = ttk.Label(body, text="", style="Muted.TLabel")
        self.budget_info.pack(anchor="w", pady=(2, 0))
        lim2 = ttk.Frame(body, style="Inner.TFrame")
        lim2.pack(anchor="w", pady=(4, 0))
        ttk.Label(lim2, text="Max. pro Auftrag:", style="Panel.TLabel", width=16).pack(side="left")
        ttk.Entry(lim2, textvariable=self.v_maxorder, width=10).pack(side="left")
        ttk.Label(lim2, text="€", style="Muted.TLabel").pack(side="left", padx=8)

        btns = ttk.Frame(body, style="Inner.TFrame")
        btns.pack(anchor="w", pady=(14, 6))
        self.test_btn = ttk.Button(btns, text="Verbindung testen (ohne Aufträge)", style="Accent.TButton",
                                   command=self._test)
        self.test_btn.pack(side="left")
        self.order_btn = ttk.Button(btns, text="Testauftrag prüfen (wird NICHT ausgeführt)", command=self._test_order)
        self.order_btn.pack(side="left", padx=(8, 0))
        btns2 = ttk.Frame(body, style="Inner.TFrame")
        btns2.pack(anchor="w", pady=(0, 6))
        self.trial_btn = ttk.Button(btns2, text="Probehandel (echtes Geld, ca. 4 €)", command=self._trial)
        self.trial_btn.pack(side="left")
        ttk.Button(btns2, text="Ergebnis zurücksetzen", command=self._reset_budget).pack(side="left", padx=8)
        self.result_box = tk.Text(body, height=6, wrap="word", borderwidth=0, highlightthickness=0, padx=10, pady=8,
                                  bg=app.pal["bg"], fg=app.pal["fg"], font=ui_font(10))
        self.result_box.pack(fill="both", expand=True)
        self._say("Noch nicht getestet.")

        self._render()
        self.grab_set()

    # ------------------------------------------------------------------ Aufbau
    def _field(self, parent, label, var, width=18, show=None, hint=""):
        row = ttk.Frame(parent, style="Inner.TFrame")
        row.pack(anchor="w", pady=2)
        ttk.Label(row, text=label, style="Panel.TLabel", width=16).pack(side="left")
        ttk.Entry(row, textvariable=var, width=width, show=show).pack(side="left")
        if hint:
            ttk.Label(row, text=hint, style="Muted.TLabel").pack(side="left", padx=8)

    def _render(self):
        self._update_budget_info()
        for w in self.specific.winfo_children():
            w.destroy()
        if self.v_broker.get() == "ibkr":
            row = ttk.Frame(self.specific, style="Inner.TFrame")
            row.pack(anchor="w")
            ttk.Label(row, text="Programm:", style="Panel.TLabel", width=16).pack(side="left")
            for key, label in (("tws", "Trader Workstation (TWS)"), ("gateway", "IB Gateway")):
                ttk.Radiobutton(row, text=label, value=key, variable=self.v_app, command=self._update_port).pack(side="left", padx=(0, 14))
            self._update_port()
            self._field(self.specific, "Rechner:", self.v_host, hint="127.0.0.1 = dieser PC")
            self._field(self.specific, "Port:", self.v_port, width=8, hint="wird aus Programm/Konto-Art vorgeschlagen")
            self._field(self.specific, "Client-ID:", self.v_client, width=8)
            self._field(self.specific, "Börse:", self.v_exchange, width=8, hint="IBIS = Xetra")
            ttk.Label(self.specific, style="Muted.TLabel", wraplength=740, justify="left", text=(
                "Vorher: TWS/IB Gateway starten und einloggen, unter Konfiguration → API → Einstellungen "
                "„ActiveX- und Socket-Clients aktivieren“ anhaken und „Nur-Lesen-API“ ausschalten. TRAID prüft, dass "
                "ein Demokonto (beginnt mit DU) nur im Demo-Modus und ein echtes Konto nur im Echtgeld-Modus genutzt "
                "wird.")).pack(anchor="w", pady=(6, 0))
        elif self.v_broker.get() == "kraken":
            self.v_kind.set("live")                    # Kraken-Spot hat kein Demokonto
            if self.v_cap.get() in ("50", "25", ""):
                self.v_cap.set("10")                   # Einstieg mit kleinem Betrag
                self.v_maxorder.set("10")
            ttk.Label(self.specific, text=f"Gespeicherter Kraken-Schlüssel: {mask(get_secret('KRAKEN_KEY'))} / "
                                          f"{mask(get_secret('KRAKEN_SECRET'))}", style="Panel.TLabel").pack(anchor="w")
            self._field(self.specific, "API-Key:", self.v_key, width=42, show="•")
            self._field(self.specific, "Private Key:", self.v_secret, width=42, show="•")
            ttk.Label(self.specific, style="Muted.TLabel", wraplength=740, justify="left", text=(
                "Kraken hat KEIN Demokonto – zum Üben den Testbetrieb mit virtuellem Geld nutzen. Schlüssel unter "
                "Kraken → Einstellungen → API erzeugen mit: Guthaben abfragen, Aufträge/Trades abfragen, Aufträge "
                "erstellen und stornieren, optional „Ledger-Einträge abfragen“ (echte Short-Leihgebühren). NIEMALS "
                "„Auszahlen“ erlauben – „Verbindung testen“ prüft das. Mehr Schutz: beim Schlüssel eine IP-Sperre "
                "(nur deine Adresse) und ein Ablaufdatum setzen, das Kraken-Konto mit 2-Faktor-Anmeldung sichern. TRAID handelt dort nur Krypto (BTC-EUR, "
                "ETH-EUR …), ohne Hebel, rund um die Uhr, mit der Supertrend-Regel (gemessen deutlich besser als "
                "Halten). Start mit 10 €: Kraken verlangt je Auftrag ca. 3–4 € Mindestmenge – 10 € reichen für "
                "Bitcoin und Ether. Gebühr 0,40 % je Auftrag.\n"
                "Short (auf fallende Kurse): unter Einstellungen „Auf fallende Kurse setzen“ ankreuzen. TRAID nutzt "
                "dann Kraken-Margin – das Konto muss dafür freigeschaltet sein (Kraken → Konto → Margin). Leihgebühr "
                "ca. 0,01–0,02 % alle 4 Stunden. Deine eigenen Coins werden dafür nie verkauft.")).pack(anchor="w",
                                                                                                    pady=(6, 0))
        else:
            live = self.v_kind.get() == "live"
            key, secret = alpaca_keys(live)
            ttk.Label(self.specific, text=f"Gespeicherte {'LIVE' if live else 'Paper'}-Schlüssel: {mask(key)} / "
                                          f"{mask(secret)}", style="Panel.TLabel").pack(anchor="w")
            self._field(self.specific, "Key-ID:", self.v_key, width=42, show="•")
            self._field(self.specific, "Secret:", self.v_secret, width=42, show="•")
            ttk.Label(self.specific, style="Muted.TLabel", wraplength=740, justify="left", text=(
                "Schlüssel im Alpaca-Dashboard erzeugen (Paper und Live haben getrennte Schlüssel). Gespeichert wird "
                "in der Windows-Anmeldeinformationsverwaltung, nie in einer Datei. Alpaca handelt US-Werte – der "
                "Autopilot nutzt dann automatisch den US-ETF-Korb.")).pack(anchor="w", pady=(6, 0))

    def _mode_key(self) -> str:
        return "live" if self.v_kind.get() == "live" else "broker_paper"

    def _update_budget_info(self):
        result = self.app.controller.budget_result(self._mode_key(), self.v_broker.get())
        if result is None:
            text = "Bisher hat TRAID in diesem Konto nicht gehandelt."
        else:
            text = (f"Bisheriges Ergebnis von TRAID in diesem Konto: {fmt_money(result, 'EUR', signed=True)} – "
                    "wird zum Budget-Deckel addiert (Verluste verkleinern den Einsatz, auch nach Neustarts).")
        self.budget_info.configure(text=text)

    def _reset_budget(self):
        if messagebox.askyesno("Budget", "Bisheriges TRAID-Ergebnis für dieses Konto auf 0 setzen? Der Budget-Deckel "
                                         "gilt dann wieder in voller Höhe.", parent=self):
            self.app.controller.reset_budget(self._mode_key(), self.v_broker.get())
            self._update_budget_info()

    def _update_port(self):
        self.v_port.set(str(PORTS[(self.v_app.get(), self.v_kind.get())]))

    def _say(self, text: str, tone: str = "fg"):
        self.result_box.configure(state="normal")
        self.result_box.delete("1.0", "end")
        self.result_box.insert("end", text)
        self.result_box.configure(state="disabled", fg=self.app.pal.get(tone, self.app.pal["fg"]))

    # ------------------------------------------------------------------ Aktionen
    def _collect(self):
        c = copy.deepcopy(self.cfg)
        c.broker = self.v_broker.get()
        c.mode = "live" if self.v_kind.get() == "live" else "broker_paper"
        c.ibkr.host = self.v_host.get().strip() or "127.0.0.1"
        c.ibkr.port = int(self.v_port.get())
        c.ibkr.client_id = int(self.v_client.get())
        c.ibkr.primary_exchange = self.v_exchange.get().strip() or "IBIS"
        c.trading.capital_limit = parse_amount(self.v_cap.get())
        c.risk.max_order_value = parse_amount(self.v_maxorder.get())
        if c.broker == "alpaca":
            c.market, c.currency = "NYSE", "USD"
            c.data_provider = "alpaca"
        if c.broker == "kraken":
            c.mode, c.market, c.currency, c.data_provider = "live", "24/7", "EUR", "kraken"
            if self.v_key.get().strip() and self.v_secret.get().strip():
                set_secret("KRAKEN_KEY", self.v_key.get())
                set_secret("KRAKEN_SECRET", self.v_secret.get())
                self.v_key.set("")
                self.v_secret.set("")
            return c
        if self.v_key.get().strip() and self.v_secret.get().strip():
            prefix = "ALPACA_LIVE" if self.v_kind.get() == "live" else "ALPACA_PAPER"
            set_secret(f"{prefix}_KEY_ID", self.v_key.get())
            set_secret(f"{prefix}_SECRET", self.v_secret.get())
            self.v_key.set("")
            self.v_secret.set("")
        return c

    def _test(self):
        try:
            cfg = self._collect()
        except ValueError as exc:
            self._say(f"Ungültige Eingabe: {exc}", "neg")
            return
        self.test_btn.state(["disabled"])
        self._say("Verbinde … (liest nur Kontostand, sendet keine Aufträge)", "muted")

        def work():
            result = self.app.controller.test_connection(cfg)
            self.after(0, lambda: self._show(result))
        threading.Thread(target=work, daemon=True).start()

    def _show(self, r: dict):
        self.test_btn.state(["!disabled"])
        if not r["ok"]:
            self._say(f"✖ Verbindung fehlgeschlagen\n\n{r['error']}\n\nTipp: {r['hint']}", "neg")
            return
        kind = "Demokonto (Paper)" if r["paper"] else "ECHTES GELD"
        ccy = r["currency"]
        mins = ""
        if r.get("minimums"):
            parts = [f"{s} ≥ {fmt_money(v, ccy)}" for s, v in r["minimums"].items()]
            mins = "\nMindestauftrag je Wert: " + ", ".join(parts)
            if r.get("too_small"):
                mins += (f"\n⚠ Budget zu klein für {', '.join(r['too_small'])} (je Wert {fmt_money(r['per_symbol'], ccy)}) – "
                         "Budget erhöhen oder weniger Werte ankreuzen.")
        if r.get("can_withdraw") is True:
            mins += ("\n\n⚠ ACHTUNG: Dieser API-Schlüssel darf GELD AUSZAHLEN. Bitte bei Kraken unter Einstellungen → API "
                     "das Recht „Auszahlen/Withdraw“ entfernen oder einen neuen Schlüssel ohne dieses Recht anlegen. "
                     "TRAID braucht es nie – gestohlen könnte damit jemand dein Guthaben abziehen.")
        elif r.get("can_withdraw") is False:
            mins += "\n✔ Schlüssel ohne Auszahlungsrecht (gut so)."
        self._say(f"✔ Verbunden mit {r['broker'].upper()} – Konto {r['account']} – {kind}{mins}\n\n"
                  f"Depotwert:  {fmt_money(r['equity'], ccy)}\nCash:       {fmt_money(r['cash'], ccy)}\n"
                  f"Kaufkraft:  {fmt_money(r['buying_power'], ccy)}\nPositionen: {r['positions']}\n\n"
                  f"TRAID nutzt davon höchstens den Budget-Deckel von {self.v_cap.get()} €. "
                  "Es wurde nichts gekauft oder verkauft.", "pos")

    def _test_order(self):
        try:
            cfg = self._collect()
        except ValueError as exc:
            self._say(f"Ungültige Eingabe: {exc}", "neg")
            return
        self.order_btn.state(["disabled"])
        self._say("Lasse einen Testauftrag prüfen … (Kraken: „validate“, IBKR: „What-If“ – es wird nichts gekauft)",
                  "muted")

        def work():
            ok, msg = self.app.controller.test_order(cfg)
            self.after(0, lambda: self._order_result(ok, msg))
        threading.Thread(target=work, daemon=True).start()

    def _trial(self):
        if self.v_broker.get() != "kraken":
            self._say("Probehandel gibt es nur für Kraken (dort ab ca. 3 € möglich). Für IBKR das Demokonto nutzen.",
                      "muted")
            return
        try:
            cfg = self._collect()
        except ValueError as exc:
            self._say(f"Ungültige Eingabe: {exc}", "neg")
            return
        from tkinter import simpledialog
        from ..engine import LIVE_CONFIRM_WORD
        from .pin_dialog import require_pin
        word = simpledialog.askstring(
            "Probehandel mit ECHTEM Geld",
            "TRAID kauft bei Kraken die kleinste erlaubte Menge (ca. 3–4 €) und verkauft sie sofort wieder.\n"
            "Kosten: ca. 0,03 € Gebühren plus die kleine Kursdifferenz.\n\n"
            f"Zum Bestätigen {LIVE_CONFIRM_WORD} eintippen:", parent=self)
        if (word or "").strip() != LIVE_CONFIRM_WORD:
            self._say("Probehandel abgebrochen – nichts gekauft.", "muted")
            return
        if not require_pin(self, self.app.pal, "Probehandel mit echtem Geld"):
            self._say("Probehandel abgebrochen – PIN nicht bestätigt.", "muted")
            return
        self.trial_btn.state(["disabled"])
        self._say("Probehandel läuft … (Kauf, warten auf Ausführung, Verkauf – bis zu 3 Minuten)", "muted")

        def work():
            ok, msg = self.app.controller.trial_trade(cfg)
            self.after(0, lambda: (self.trial_btn.state(["!disabled"]), self._say(("✔ " if ok else "✖ ") + msg,
                                                                                    "pos" if ok else "neg")))
        threading.Thread(target=work, daemon=True).start()

    def _order_result(self, ok: bool, msg: str):
        self.order_btn.state(["!disabled"])
        self._say(("✔ " if ok else "✖ ") + msg + ("\n\nSchlüssel, Handelsrecht und Mindestmenge passen. Es wurde nichts "
                                                 "gekauft." if ok else ""), "pos" if ok else "neg")

    def _apply(self):
        try:
            cfg = self._collect()
        except ValueError as exc:
            messagebox.showerror("Broker", f"Ungültige Eingabe: {exc}", parent=self)
            return
        errors = self.app.controller.save(cfg)
        if errors:
            messagebox.showerror("Broker", "Bitte korrigieren:\n\n- " + "\n- ".join(errors), parent=self)
            return
        from .. import pin as pinlib
        if cfg.mode == "live" and not pinlib.has_pin() and messagebox.askyesno(
                "PIN empfohlen", "Für echtes Geld empfehlen wir eine PIN: Dann kann niemand ohne sie den Echtgeld-"
                                 "Handel starten oder Broker-Einstellungen ändern.\n\nJetzt eine PIN festlegen?",
                parent=self):
            from .pin_dialog import PinManager
            self.wait_window(PinManager(self, self.app.pal))
        self.result = True
        messagebox.showinfo("Broker", ("Gespeichert. Modus: " + ("ECHTES GELD" if cfg.mode == "live" else "Demokonto")
                                       + ". Starten über „Autopilot starten“ – bei echtem Geld mit Bestätigung.\n"
                                       "Zurück zum Testbetrieb: Einrichten → Testbetrieb mit virtuellem Geld."),
                            parent=self)
        self.destroy()
