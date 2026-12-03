"""Anmelde-Fenster: Kontenauswahl beim Start.

Zeigt jedes Konto als Karte: Name, Art (Simulation / Demokonto / Echtgeld), Startkapital, eröffnet am, letzter
bekannter Wert und plus/minus seit Eröffnung. Von hier aus: Öffnen (mit PIN, falls gesetzt), neues Konto anlegen,
umbenennen, zurücksetzen, löschen (in den Papierkorb-Ordner).
"""
from __future__ import annotations

import tkinter as tk
from datetime import datetime
from tkinter import messagebox, simpledialog, ttk

from .. import accounts as acc
from ..money import fmt_money
from .theme import L, M, S, XL, XS, apply_theme, px, type_font

TONE = {"paper": "sim", "broker_paper": "paper", "live": "live"}


def _last_theme() -> str:
    """Design des zuletzt benutzten Kontos (hell/dunkel) – die Anmeldung soll gleich aussehen."""
    try:
        from ..config import load_config
        recent = acc.list_accounts()
        if recent:
            return load_config(recent[0].folder / "settings.json").theme
    except Exception:
        pass
    return "light"


def _when(iso: str | None) -> str:
    if not iso:
        return "noch nie geöffnet"
    try:
        ts = datetime.fromisoformat(iso).astimezone()
    except ValueError:
        return iso[:16]
    today = datetime.now().astimezone().date()
    if ts.date() == today:
        return f"heute {ts:%H:%M}"
    if (today - ts.date()).days == 1:
        return f"gestern {ts:%H:%M}"
    return f"{ts:%d.%m.%Y}"


class AccountCard(tk.Frame):
    """Eine Konto-Karte. Klick wählt aus, Doppelklick öffnet."""

    def __init__(self, parent, picker: "LoginWindow", account: acc.Account):
        pal = picker.pal
        super().__init__(parent, bg=pal["panel"], highlightthickness=1, highlightbackground=pal["stroke"],
                         highlightcolor=pal["stroke"], cursor="hand2")
        self.picker, self.account = picker, account
        from .components import Pill
        tone = TONE.get(account.mode, "sim")
        tk.Frame(self, bg=pal[{"sim": "muted", "paper": "accent", "live": "neg"}[tone]], width=4).pack(side="left",
                                                                                                     fill="y")
        body = tk.Frame(self, bg=pal["panel"], padx=L, pady=M)
        body.pack(side="left", fill="both", expand=True)
        right = tk.Frame(body, bg=pal["panel"])
        right.pack(side="right", anchor="n")
        value = account.last_value
        tk.Label(right, text=fmt_money(value, account.currency) if value is not None else "–", bg=pal["panel"],
                 fg=pal["fg"], font=type_font("kpi"), anchor="e").pack(anchor="e")
        pnl = account.last_pnl
        if pnl is not None:
            tk.Label(right, text=f"{fmt_money(pnl, account.currency, True)} seit Eröffnung", bg=pal["panel"],
                     fg=pal["pos"] if pnl > 0 else pal["neg"] if pnl < 0 else pal["muted"], font=type_font("body"),
                     anchor="e").pack(anchor="e")
        else:
            tk.Label(right, text="Wert nach dem ersten Öffnen", bg=pal["panel"], fg=pal["muted"],
                     font=type_font("caption"), anchor="e").pack(anchor="e")
        tk.Label(body, text=account.name, bg=pal["panel"], fg=pal["fg"], font=type_font("subtitle"),
                 anchor="w").pack(anchor="w")
        pills = tk.Frame(body, bg=pal["panel"])
        pills.pack(anchor="w", pady=(XS, XS))
        Pill(pills, pal, account.kind_label, tone).pack(side="left")
        if account.risk:
            Pill(pills, pal, account.risk, "muted").pack(side="left", padx=(XS, 0))
        if account.has_pin():
            Pill(pills, pal, "PIN", "muted").pack(side="left", padx=(XS, 0))
        self.open_elsewhere = acc.is_open(account.id)
        if self.open_elsewhere:
            Pill(pills, pal, "gerade geöffnet", "warn").pack(side="left", padx=(XS, 0))
        start = (f"Startkapital {fmt_money(account.starting_cash, account.currency)}" if account.mode == "paper"
                 else (f"Budget-Deckel {fmt_money(account.starting_cash, account.currency)}"
                       if account.starting_cash else "Budget-Deckel noch nicht festgelegt"))
        tk.Label(body, text=f"eröffnet am {account.created_date} · {start} · zuletzt {_when(account.last_seen)}"
                            f" · Kennung {account.id}",
                 bg=pal["panel"], fg=pal["muted"], font=type_font("caption"), anchor="w").pack(anchor="w")
        for w in (self, body, right, pills, *body.winfo_children(), *right.winfo_children(),
                  *pills.winfo_children()):
            w.bind("<Button-1>", lambda e: picker.select(self.account.id), add="+")
            w.bind("<Double-Button-1>", lambda e: picker.open_selected(), add="+")

    def set_selected(self, on: bool) -> None:
        pal = self.picker.pal
        color = pal["accent"] if on else pal["stroke"]
        self.configure(highlightthickness=2 if on else 1, highlightbackground=color, highlightcolor=color)


class NewAccountDialog(tk.Toplevel):
    """Neues Konto: Name, Art und (bei Simulation) Startkapital. Risiko & Co. fragt danach der Assistent ab."""

    KINDS = [("paper", "Simulation", "Virtuelles Geld mit echten Börsenkursen. Kein Risiko – zum Ausprobieren."),
             ("broker_paper", "Demokonto beim Broker", "Ein Übungskonto bei Interactive Brokers: echte "
                                                       "Orderabwicklung ohne echtes Geld."),
             ("live", "Echtgeld", "Echte Aufträge über einen Broker (Interactive Brokers, Kraken). Erst nach Wochen "
                                  "in der Simulation!")]

    def __init__(self, parent, pal: dict):
        super().__init__(parent)
        self.pal, self.result = pal, None
        self.title("Neues Konto")
        self.configure(bg=pal["panel"])
        self.transient(parent)
        self.resizable(False, False)
        frame = ttk.Frame(self, style="Inner.TFrame", padding=XL)
        frame.pack(fill="both", expand=True)
        ttk.Label(frame, text="Neues Konto anlegen", style="H2.TLabel").pack(anchor="w")
        ttk.Label(frame, text="Name", style="Panel.TLabel").pack(anchor="w", pady=(M, XS))
        count = len(acc.list_accounts())
        self.v_name = tk.StringVar(value=f"Konto {count + 1}" if count else "Mein Depot")
        name = ttk.Entry(frame, textvariable=self.v_name, width=34)
        name.pack(anchor="w")
        ttk.Label(frame, text="Art", style="Panel.TLabel").pack(anchor="w", pady=(M, XS))
        self.v_kind = tk.StringVar(value="paper")
        for key, title, text in self.KINDS:
            ttk.Radiobutton(frame, text=title, value=key, variable=self.v_kind,
                            command=self._kind_changed).pack(anchor="w")
            ttk.Label(frame, text=text, style="Muted.TLabel", wraplength=px(400), justify="left").pack(
                anchor="w", padx=(px(26), 0), pady=(0, XS))
        self.cash_row = ttk.Frame(frame, style="Inner.TFrame")
        self.cash_row.pack(anchor="w", pady=(M, 0))
        ttk.Label(self.cash_row, text="Startkapital (virtuell)", style="Panel.TLabel").pack(side="left")
        self.v_cash = tk.StringVar(value="10.000")
        ttk.Entry(self.cash_row, textvariable=self.v_cash, width=12, justify="right").pack(side="left", padx=(S, XS))
        ttk.Label(self.cash_row, text="€", style="Panel.TLabel").pack(side="left")
        self.hint = ttk.Label(frame, style="Muted.TLabel", wraplength=px(420), justify="left", text=(
            "Danach fragt der Assistent, was TRAID kaufen darf (Risikostufe). Jedes Konto hat eigene Einstellungen, "
            "ein eigenes Kassenbuch und auf Wunsch eine eigene PIN."))
        self.hint.pack(anchor="w", pady=(M, 0))
        btns = ttk.Frame(frame, style="Inner.TFrame")
        btns.pack(fill="x", pady=(L, 0))
        ttk.Button(btns, text="Abbrechen", command=self.destroy).pack(side="right")
        ttk.Button(btns, text="Konto anlegen", style="Accent.TButton", command=self._ok).pack(side="right", padx=S)
        name.focus_set()
        name.select_range(0, "end")
        self.bind("<Return>", lambda e: self._ok())
        self.bind("<Escape>", lambda e: self.destroy())
        self.grab_set()
        self.wait_window()

    def _kind_changed(self):
        if self.v_kind.get() == "paper":
            self.cash_row.pack(anchor="w", pady=(M, 0), before=self.hint)
        else:
            self.cash_row.pack_forget()

    def _ok(self):
        from .wizard import parse_amount
        kind = self.v_kind.get()
        try:
            cash = parse_amount(self.v_cash.get()) if kind == "paper" else 0.0
        except ValueError:
            messagebox.showwarning("Neues Konto", "Bitte das Startkapital als Zahl eingeben, z. B. 10.000.",
                                   parent=self)
            return
        if kind == "live" and not messagebox.askyesno(
                "Echtgeld-Konto", "Mit diesem Konto handelt TRAID mit echtem Geld, sobald du einen Broker verbindest "
                "und den Start mit „ECHTGELD“ bestätigst. Verluste sind möglich.\n\nTipp: Erst einige Wochen ein "
                "Simulations-Konto mit denselben Einstellungen laufen lassen.\n\nEchtgeld-Konto anlegen?",
                icon="warning", parent=self):
            return
        try:
            self.result = acc.create_account(self.v_name.get(), kind, cash, theme=_last_theme())
        except acc.AccountError as exc:
            messagebox.showwarning("Neues Konto", str(exc), parent=self)
            return
        self.destroy()


class LoginWindow(tk.Tk):
    """Kontenauswahl. ``result`` ist nach dem Schließen die Kennung des gewählten Kontos (oder None)."""

    def __init__(self):
        super().__init__()
        from .. import __version__
        self.result: str | None = None
        self.selected: str | None = None
        self.cards: dict[str, AccountCard] = {}
        self.title(f"TRAID {__version__} – Konto wählen")
        self.pal = apply_theme(self, _last_theme())
        self.configure(bg=self.pal["bg"])
        w, h = px(720), px(600)
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        w, h = min(w, sw - 40), min(h, sh - 80)
        self.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 3)}")
        self.minsize(min(px(520), sw - 40), min(px(420), sh - 80))
        self._build()
        self.bind("<Return>", lambda e: self.open_selected())
        self.bind("<Up>", lambda e: self._move(-1))
        self.bind("<Down>", lambda e: self._move(1))
        self.protocol("WM_DELETE_WINDOW", self.destroy)

    # ------------------------------------------------------------------ Aufbau
    def _build(self):
        from .widgets import ScrollFrame
        pal = self.pal
        head = ttk.Frame(self, padding=(XL, XL, XL, M))
        head.pack(fill="x")
        ttk.Label(head, text="TRAID", style="Title.TLabel").pack(anchor="w")
        ttk.Label(head, text="Wähle dein Konto. Jedes Konto ist ein eigenes Depot mit eigenem Geld, eigenen "
                             "Einstellungen und eigener Geschichte.", style="MutedBg.TLabel", wraplength=px(640),
                  justify="left").pack(anchor="w", pady=(XS, 0))
        bar = ttk.Frame(self, padding=(XL, M, XL, XL))
        bar.pack(side="bottom", fill="x")
        self.open_btn = ttk.Button(bar, text="Öffnen", style="Accent.TButton", command=self.open_selected)
        self.open_btn.pack(side="right")
        ttk.Button(bar, text="Neues Konto …", command=self.new_account).pack(side="left")
        self.more_btn = ttk.Menubutton(bar, text="Konto bearbeiten")
        menu = tk.Menu(self.more_btn, tearoff=False)
        menu.add_command(label="Umbenennen …", command=self.rename)
        menu.add_command(label="Zurücksetzen (neu beginnen) …", command=self.reset)
        menu.add_separator()
        menu.add_command(label="Löschen …", command=self.delete)
        self.more_btn["menu"] = menu
        self.more_btn.pack(side="left", padx=(S, 0))
        self.page = ScrollFrame(self, pal, autohide=True)
        self.page.pack(fill="both", expand=True, padx=(XL, XL - S))
        self.refresh_cards()

    def refresh_cards(self, select: str | None = None):
        for w in self.page.inner.winfo_children():
            w.destroy()
        self.cards.clear()
        accounts = acc.list_accounts()
        if not accounts:
            box = ttk.Frame(self.page.inner, style="Panel.TFrame", padding=XL)
            box.pack(fill="x", pady=(0, M))
            ttk.Label(box, text="Noch kein Konto", style="H2.TLabel").pack(anchor="w")
            ttk.Label(box, text="Lege dein erstes Konto an – zum Beispiel eine Simulation mit 10.000 € virtuellem "
                                "Geld. Später kannst du weitere Konten anlegen und nebeneinander laufen lassen.",
                      style="Panel.TLabel", wraplength=px(560), justify="left").pack(anchor="w", pady=(XS, M))
            ttk.Button(box, text="Erstes Konto anlegen …", style="Accent.TButton",
                       command=self.new_account).pack(anchor="w")
            self.open_btn.state(["disabled"])
            self.more_btn.state(["disabled"])
            self.selected = None
            return
        self.open_btn.state(["!disabled"])
        self.more_btn.state(["!disabled"])
        for account in accounts:
            card = AccountCard(self.page.inner, self, account)
            card.pack(fill="x", pady=(0, S))
            self.cards[account.id] = card
        self.select(select if select in self.cards else accounts[0].id)

    def select(self, account_id: str):
        self.selected = account_id
        for key, card in self.cards.items():
            card.set_selected(key == account_id)

    def _move(self, delta: int):
        keys = list(self.cards)
        if not keys:
            return
        i = keys.index(self.selected) if self.selected in keys else 0
        self.select(keys[max(0, min(len(keys) - 1, i + delta))])

    # ------------------------------------------------------------------ Aktionen
    def _account(self) -> acc.Account | None:
        return acc.get_account(self.selected) if self.selected else None

    def open_selected(self):
        account = self._account()
        if account is None:
            return
        if acc.is_open(account.id):
            messagebox.showinfo("Schon geöffnet", f"„{account.name}“ ist bereits in einem anderen TRAID-Fenster "
                                                  "geöffnet. Ein Konto kann nur in einem Fenster gleichzeitig laufen.",
                                parent=self)
            return
        if account.has_pin():
            from .pin_dialog import PinPrompt
            if not PinPrompt(self, self.pal, f"„{account.name}“ ist mit einer PIN geschützt.", home=account.folder,
                             title="Anmelden").ok:
                return
        self.result = account.id
        self.destroy()

    def new_account(self):
        dlg = NewAccountDialog(self, self.pal)
        if dlg.result is not None:
            self.result = dlg.result.id         # neues Konto gleich öffnen – der Assistent übernimmt
            self.destroy()

    def rename(self):
        account = self._account()
        if account is None:
            return
        name = simpledialog.askstring("Umbenennen", "Neuer Name:", initialvalue=account.name, parent=self)
        if name is None:
            return
        try:
            acc.rename_account(account.id, name)
        except acc.AccountError as exc:
            messagebox.showwarning("Umbenennen", str(exc), parent=self)
            return
        self.refresh_cards(account.id)

    def reset(self):
        account = self._account()
        if account is None:
            return
        if account.is_live:
            messagebox.showinfo("Zurücksetzen", "Ein Echtgeld-Konto lässt sich nicht zurücksetzen – der Bestand "
                                                "liegt beim Broker.", parent=self)
            return
        if not messagebox.askyesno(
                "Zurücksetzen", f"„{account.name}“ neu beginnen?\n\nBestand, Käufe und Berichte werden in eine "
                f"Sicherung im Konto-Ordner verschoben; das Konto startet wieder mit "
                f"{fmt_money(account.starting_cash, account.currency)}. Einstellungen und PIN bleiben.",
                icon="warning", parent=self):
            return
        try:
            acc.reset_account(account.id)
        except acc.AccountError as exc:
            messagebox.showwarning("Zurücksetzen", str(exc), parent=self)
            return
        self.refresh_cards(account.id)

    def delete(self):
        account = self._account()
        if account is None:
            return
        extra = ("\n\nACHTUNG Echtgeld: Dein Bestand beim Broker bleibt unberührt – nur TRAIDs Daten zu diesem Konto "
                 "werden entfernt." if account.is_live else "")
        if not messagebox.askyesno(
                "Löschen", f"Konto „{account.name}“ löschen?\n\nDer Ordner wird in den Papierkorb-Ordner von TRAID "
                f"verschoben (nicht endgültig gelöscht).{extra}", icon="warning", parent=self):
            return
        try:
            target = acc.delete_account(account.id)
        except acc.AccountError as exc:
            messagebox.showwarning("Löschen", str(exc), parent=self)
            return
        messagebox.showinfo("Gelöscht", f"„{account.name}“ liegt jetzt in:\n{target}", parent=self)
        self.refresh_cards()


def pick_account() -> str | None:
    """Zeigt die Kontenauswahl und liefert die Kennung des gewählten Kontos (None = abgebrochen)."""
    import gc
    win = LoginWindow()
    win.mainloop()
    result = win.result
    # Das geschlossene Fenster JETZT im Hauptthread aufräumen: Räumt Pythons Garbage Collector es später in einem
    # Engine-Thread weg, bricht Tcl/Tk hart ab („Tcl_AsyncDelete: … deleted by the wrong thread“).
    del win
    gc.collect()
    return result
