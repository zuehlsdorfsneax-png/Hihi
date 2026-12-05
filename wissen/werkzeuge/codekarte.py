"""Erzeugt die Codekarte des Wissensspeichers (wissen/codekarte/*.md) aus dem Quellcode.

Aufruf im Projektordner:  python wissen/werkzeuge/codekarte.py
Liest jede .py-Datei mit ``ast`` (ohne sie auszuführen) und schreibt je Bereich eine Markdown-Datei:
Modul-Beschreibung, Klassen, Methoden und Funktionen mit Zeilennummer und erster Doku-Zeile, Konstanten.
Für KI gedacht: erst hier suchen (grep), dann gezielt die Datei an der Zeile öffnen.
Nach größeren Code-Änderungen neu erzeugen und mit committen.
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "wissen" / "codekarte"

#: Datei der Codekarte -> (Titel, Ordner, nur direkt darin?)
BEREICHE = {
    "kern": ("Kern (traid/*.py)", "traid", True),
    "brokers": ("Broker (traid/brokers)", "traid/brokers", False),
    "kursdaten": ("Kursdaten (traid/data)", "traid/data", False),
    "strategien": ("Strategien (traid/strategies)", "traid/strategies", False),
    "oberflaeche-klassisch": ("Klassische Oberfläche (traid/ui, Tkinter)", "traid/ui", False),
    "oberflaeche-neu": ("Neue Oberfläche (traid/webui, Python-Seite)", "traid/webui", False),
    "tests": ("Tests (tests/)", "tests", False),
    "forschung": ("Forschung und Messungen (research/)", "research", False),
}


def first_line(node) -> str:
    doc = ast.get_docstring(node)
    if not doc:
        return ""
    line = doc.strip().split("\n\n")[0].replace("\n", " ").strip().replace("[[", "[ [")   # kein Obsidian-Link
    return line if len(line) <= 220 else line[:217] + "…"


def signature(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> str:
    args = []
    a = fn.args
    for arg in a.posonlyargs + a.args:
        args.append(arg.arg)
    if a.vararg:
        args.append("*" + a.vararg.arg)
    elif a.kwonlyargs:
        args.append("*")
    args += [k.arg for k in a.kwonlyargs]
    if a.kwarg:
        args.append("**" + a.kwarg.arg)
    if args and args[0] in ("self", "cls"):
        args = args[1:]
    text = ", ".join(args)
    return text if len(text) <= 90 else text[:87] + "…"


def constants(tree: ast.Module) -> list[tuple[int, str]]:
    out = []
    for node in tree.body:
        targets = []
        if isinstance(node, ast.Assign):
            targets = [t.id for t in node.targets if isinstance(t, ast.Name)]
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            targets = [node.target.id]
        for name in targets:
            if name.isupper() and len(name) > 1:
                out.append((node.lineno, name))
    return out


def describe(path: Path) -> list[str]:
    rel = path.relative_to(ROOT).as_posix()
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
    except (SyntaxError, UnicodeDecodeError) as exc:
        return [f"## `{rel}`", f"(nicht lesbar: {exc})", ""]
    lines = sum(1 for _ in path.open(encoding="utf-8"))
    out = [f"## `{rel}` ({lines} Zeilen)"]
    doc = first_line(tree)
    if doc:
        out.append(doc)
    consts = constants(tree)
    if consts:
        out.append("- Konstanten: " + ", ".join(f"`{n}` (Z. {ln})" for ln, n in consts[:30])
                   + (" …" if len(consts) > 30 else ""))
    for node in tree.body:
        if isinstance(node, ast.ClassDef):
            bases = ", ".join(ast.unparse(b) for b in node.bases)
            head = f"- **class `{node.name}`**" + (f"({bases})" if bases else "") + f" – Z. {node.lineno}"
            doc = first_line(node)
            out.append(head + (f": {doc}" if doc else ""))
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    doc = first_line(item)
                    out.append(f"  - `{item.name}({signature(item)})` Z. {item.lineno}" + (f" – {doc}" if doc else ""))
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            doc = first_line(node)
            out.append(f"- `{node.name}({signature(node)})` – Z. {node.lineno}" + (f": {doc}" if doc else ""))
    out.append("")
    return out


def files_of(folder: str, flat: bool) -> list[Path]:
    base = ROOT / folder
    if not base.exists():
        return []
    pattern = "*.py" if flat else "**/*.py"
    return sorted(p for p in base.glob(pattern) if "__pycache__" not in p.parts)


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    index = ["---", "tags: [codekarte, generiert]", "---", "# Codekarte – Übersicht", "",
             "Automatisch erzeugt von `wissen/werkzeuge/codekarte.py` – nicht von Hand ändern, sondern neu erzeugen:",
             "`python wissen/werkzeuge/codekarte.py`. Zeilennummern gelten für den Stand beim Erzeugen.", ""]
    for key, (title, folder, flat) in BEREICHE.items():
        files = files_of(folder, flat)
        body = ["---", "tags: [codekarte, generiert]", "---", f"# Codekarte: {title}", "",
                "Erzeugt von `wissen/werkzeuge/codekarte.py`. Zurück: [[codekarte/index]]", ""]
        total = 0
        for path in files:
            body += describe(path)
            total += sum(1 for _ in path.open(encoding="utf-8"))
        (OUT / f"{key}.md").write_text("\n".join(body).rstrip() + "\n", encoding="utf-8")
        index.append(f"- [[codekarte/{key}|{title}]] – {len(files)} Dateien, {total} Zeilen")
    (OUT / "index.md").write_text("\n".join(index) + "\n", encoding="utf-8")
    print(f"Codekarte geschrieben: {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
