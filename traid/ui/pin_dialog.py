"""PIN-Abfrage und PIN-Verwaltung (Schutz für echtes Geld)."""
from __future__ import annotations

import tkinter as tk
from tkinter import messagebox, ttk

from .. import pin as pinlib
from .theme import ui_font


class PinPrompt(tk.Toplevel):
    """Fragt die PIN ab. ``ok`` ist True bei richtiger PIN."""

    def __init__(self, parent, pal: dict, reason: str, home=None, title: str = "PIN erforderlich"):
        super().__init__(parent)
        self.ok = False
        self.home = home                     # Konto-Ordner (Kontenauswahl) – sonst das geöffnete Konto
        self.title("PIN eingeben")
        self.configure(bg=pal["panel"])
        self.transient(parent)
        self.resizable(False, False)
        frame = ttk.Frame(self, style="Inner.TFrame", padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text=title, style="H2.TLabel").pack(anchor="w")
        ttk.Label(frame, text=reason, style="Panel.TLabel", wraplength=360, justify="left").pack(anchor="w", pady=(6, 10))
        self.var = tk.StringVar()
        entry = ttk.Entry(frame, textvariable=self.var, show="•", width=16, font=ui_font(14))
        entry.pack(anchor="w")
        self.msg = ttk.Label(frame, text="", style="Muted.TLabel")
        self.msg.pack(anchor="w", pady=(6, 0))
        btns = ttk.Frame(frame, style="Inner.TFrame")
        btns.pack(anchor="e", pady=(12, 0))
        ttk.Button(btns, text="Abbrechen", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="OK", style="Accent.TButton", command=self._check).pack(side="right", padx=8)
        entry.bind("<Return>", lambda e: self._check())
        entry.focus_set()
        self.grab_set()
        self.wait_window()

    def _check(self):
        try:
            if pinlib.verify(self.var.get().strip(), self.home):
                self.ok = True
                self.destroy()
                return
            self.msg.configure(text="Falsche PIN.")
        except pinlib.PinError as exc:
            self.msg.configure(text=str(exc))
        self.var.set("")


def require_pin(parent, pal: dict, reason: str) -> bool:
    """True, wenn keine PIN gesetzt ist oder die richtige PIN eingegeben wurde."""
    if not pinlib.has_pin():
        return True
    return PinPrompt(parent, pal, reason).ok


class PinManager(tk.Toplevel):
    """PIN festlegen, ändern oder entfernen."""

    def __init__(self, parent, pal: dict):
        super().__init__(parent)
        self.title("PIN für echtes Geld")
        self.configure(bg=pal["panel"])
        self.transient(parent)
        self.resizable(False, False)
        has = pinlib.has_pin()
        frame = ttk.Frame(self, style="Inner.TFrame", padding=20)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="PIN für echtes Geld", style="H2.TLabel").pack(anchor="w")
        ttk.Label(frame, style="Panel.TLabel", wraplength=420, justify="left", text=(
            "Mit PIN fragt TRAID vor dem Echtgeld-Start, beim Verbinden eines Brokers, beim Speichern von "
            "Broker-Einstellungen und beim Aufheben von Sperren nach. Gespeichert wird nur ein verschlüsselter "
            "Prüfwert, nie die PIN. Mindestens 4 Ziffern; nach 5 Fehlversuchen 5 Minuten Pause.")
        ).pack(anchor="w", pady=(6, 10))
        self.old, self.new, self.rep = tk.StringVar(), tk.StringVar(), tk.StringVar()
        grid = ttk.Frame(frame, style="Inner.TFrame")
        grid.pack(anchor="w")
        rows = ([("Bisherige PIN:", self.old)] if has else []) + [("Neue PIN:", self.new), ("Wiederholen:", self.rep)]
        for i, (label, var) in enumerate(rows):
            ttk.Label(grid, text=label, style="Panel.TLabel", width=16).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(grid, textvariable=var, show="•", width=14).grid(row=i, column=1, sticky="w", pady=2)
        btns = ttk.Frame(frame, style="Inner.TFrame")
        btns.pack(anchor="e", pady=(14, 0))
        ttk.Button(btns, text="Schließen", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="PIN speichern", style="Accent.TButton", command=self._save).pack(side="right", padx=8)
        if has:
            ttk.Button(btns, text="PIN entfernen", command=self._remove).pack(side="right")
        self.grab_set()

    def _save(self):
        if self.new.get().strip() != self.rep.get().strip():
            messagebox.showerror("PIN", "Die beiden neuen PINs stimmen nicht überein.", parent=self)
            return
        try:
            pinlib.set_pin(self.new.get().strip(), self.old.get().strip() or None)
        except pinlib.PinError as exc:
            messagebox.showerror("PIN", str(exc), parent=self)
            return
        messagebox.showinfo("PIN", "PIN gespeichert.", parent=self)
        self.destroy()

    def _remove(self):
        try:
            pinlib.clear_pin(self.old.get().strip())
        except pinlib.PinError as exc:
            messagebox.showerror("PIN", str(exc), parent=self)
            return
        messagebox.showinfo("PIN", "PIN entfernt.", parent=self)
        self.destroy()
