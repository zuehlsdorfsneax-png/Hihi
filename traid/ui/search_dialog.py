"""Dialog 'Wert suchen': Name eintippen, Treffer wählen, als eigenen Wert in die Auswahl aufnehmen."""
from __future__ import annotations

import copy
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from ..data.base import DataError
from ..data.search import check_symbol, search

MAX_CUSTOM = 10


class SearchDialog(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.changed = False
        self.title("Wert suchen")
        self.configure(bg=app.pal["bg"])
        self.transient(app)
        self.geometry(f"760x{min(600, self.winfo_screenheight() - 80)}")
        ttk.Label(self, text="Aktie oder ETF suchen", style="Title.TLabel").pack(anchor="w", padx=20, pady=(16, 0))
        ttk.Label(self, style="MutedBg.TLabel", wraplength=720, justify="left", text=(
            "Namen oder Kürzel eintippen (z. B. „Apple“, „Rheinmetall“, „MSCI World“). Übernommen werden nur Werte, "
            "die in Euro gehandelt werden (z. B. Xetra) – TRAID rechnet in Euro. Eigene Werte nutzt der Autopilot, "
            "wenn „Eigene Werte“ angehakt ist. Einzelaktien sind riskanter als breite ETFs.")).pack(anchor="w", padx=20)
        nav = ttk.Frame(self)
        nav.pack(side="bottom", fill="x", padx=20, pady=(0, 16))
        ttk.Button(nav, text="Schließen", command=self.destroy).pack(side="right")
        row = ttk.Frame(self)
        row.pack(fill="x", padx=20, pady=(12, 6))
        self.query = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.query, width=40)
        entry.pack(side="left")
        entry.bind("<Return>", lambda e: self._search())
        self.btn = ttk.Button(row, text="Suchen", style="Accent.TButton", command=self._search)
        self.btn.pack(side="left", padx=8)
        self.status = ttk.Label(row, text="", style="MutedBg.TLabel")
        self.status.pack(side="left", padx=8)
        cols = ("name", "symbol", "exchange", "kind")
        self.tree = ttk.Treeview(self, columns=cols, show="headings", height=8, selectmode="browse")
        for col, text, width in (("name", "Name", 320), ("symbol", "Symbol", 100), ("exchange", "Börse", 120),
                                 ("kind", "Art", 80)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=width, anchor="w")
        self.tree.pack(fill="x", padx=20)
        self.tree.bind("<Double-Button-1>", lambda e: self._add())
        ttk.Button(self, text="＋ Ausgewählten Wert übernehmen", command=self._add).pack(anchor="w", padx=20, pady=6)
        ttk.Label(self, text="Deine eigenen Werte", style="H2.TLabel").pack(anchor="w", padx=20, pady=(10, 4))
        self.mine = tk.Listbox(self, height=6, borderwidth=0, highlightthickness=0, bg=app.pal["panel"],
                               fg=app.pal["fg"], selectbackground=app.pal["select"], selectforeground=app.pal["fg"])
        self.mine.pack(fill="both", expand=True, padx=20)
        ttk.Button(self, text="Entfernen", command=self._remove).pack(anchor="w", padx=20, pady=6)
        self._hits = []
        self._render_mine()
        entry.focus_set()
        self.grab_set()

    def _render_mine(self):
        self.mine.delete(0, "end")
        for a in self.app.controller.cfg.custom_assets:
            self.mine.insert("end", f"{a.get('name', a['symbol'])}  ·  {a['symbol']}  ·  {a.get('exchange', '')}")
        if not self.app.controller.cfg.custom_assets:
            self.mine.insert("end", "(noch keine)")

    def _search(self):
        q = self.query.get().strip()
        if len(q) < 2:
            return
        self.btn.state(["disabled"])
        self.status.configure(text="Suche …")

        def work():
            try:
                hits, err = search(q), None
            except DataError as exc:
                hits, err = [], str(exc)
            self.after(0, lambda: self._show(hits, err))
        threading.Thread(target=work, daemon=True).start()

    def _show(self, hits, err):
        self.btn.state(["!disabled"])
        self._hits = hits
        self.tree.delete(*self.tree.get_children())
        for i, h in enumerate(hits):
            self.tree.insert("", "end", iid=str(i), values=(h.name, h.symbol, h.exchange, h.kind))
        self.status.configure(text=err or (f"{len(hits)} Treffer" if hits else "Nichts gefunden"))

    def _add(self):
        sel = self.tree.selection()
        if not sel:
            return
        hit = self._hits[int(sel[0])]
        cfg = self.app.controller.cfg
        if any(a["symbol"] == hit.symbol for a in cfg.custom_assets):
            messagebox.showinfo("Wert suchen", f"{hit.symbol} ist schon in deiner Auswahl.", parent=self)
            return
        if len(cfg.custom_assets) >= MAX_CUSTOM:
            messagebox.showwarning("Wert suchen", f"Höchstens {MAX_CUSTOM} eigene Werte.", parent=self)
            return
        self.status.configure(text=f"Prüfe {hit.symbol} …")

        def work():
            try:
                info, err = check_symbol(hit.symbol), None
            except DataError as exc:
                info, err = None, str(exc)
            self.after(0, lambda: self._added(hit, info, err))
        threading.Thread(target=work, daemon=True).start()

    def _added(self, hit, info, err):
        if err:
            self.status.configure(text=err)
            return
        cfg = copy.deepcopy(self.app.controller.cfg)
        if info["currency"] != cfg.currency:
            messagebox.showwarning("Wert suchen", f"{hit.symbol} wird in {info['currency']} gehandelt. Bitte einen "
                                                  f"Handelsplatz in {cfg.currency} wählen (z. B. Xetra, Endung .DE).",
                                   parent=self)
            self.status.configure(text="")
            return
        if info["days"] < 60:
            messagebox.showwarning("Wert suchen", f"{hit.symbol}: nur {info['days']} Handelstage Kursgeschichte – "
                                                  "zu wenig für den Autopiloten (mind. 60).", parent=self)
            self.status.configure(text="")
            return
        cfg.custom_assets.append({"symbol": hit.symbol, "name": info["name"] or hit.name,
                                  "exchange": hit.exchange, "tax_kind": hit.tax_kind})
        if "eigene" not in cfg.autopilot.assets:
            cfg.autopilot.assets.append("eigene")
        errors = self.app.controller.save(cfg)
        if errors:
            messagebox.showerror("Wert suchen", "\n".join(errors), parent=self)
            return
        self.changed = True
        self.status.configure(text=f"{hit.symbol} übernommen (Kurs {info['last']:.2f} {info['currency']})")
        self._render_mine()

    def _remove(self):
        sel = self.mine.curselection()
        cfg = copy.deepcopy(self.app.controller.cfg)
        if not sel or not cfg.custom_assets:
            return
        cfg.custom_assets.pop(sel[0])
        if not cfg.custom_assets and "eigene" in cfg.autopilot.assets:
            cfg.autopilot.assets.remove("eigene")
        errors = self.app.controller.save(cfg)
        if errors:
            messagebox.showerror("Wert suchen", "\n".join(errors), parent=self)
            return
        self.changed = True
        self._render_mine()
