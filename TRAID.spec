# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Spezifikation (Fahrplan Aufgabe 18): Verzeichnis-Build (onedir), Fensterbetrieb.
# Bauen unter Windows x64:  .\.venv\Scripts\python.exe -m PyInstaller --clean TRAID.spec
from PyInstaller.utils.hooks import collect_submodules

hidden = ["matplotlib.backends.backend_tkagg", "tzdata"]
hidden += collect_submodules("traid")
try:
    hidden += collect_submodules("sklearn.utils") + ["sklearn.linear_model", "sklearn.preprocessing", "sklearn.pipeline"]
except Exception:
    pass

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=[("README.md", "."), ("config.example.json", ".")],
    hiddenimports=hidden,
    excludes=["pytest", "IPython", "notebook"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="TRAID",
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="TRAID")
