# -*- mode: python ; coding: utf-8 -*-
# PyInstaller-Spezifikation (Fahrplan Aufgabe 18): Verzeichnis-Build (onedir), Fensterbetrieb.
# Bauen unter Windows x64:  .\.venv\Scripts\python.exe -m PyInstaller --clean TRAID.spec
from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

hidden = ["matplotlib.backends.backend_tkagg", "tzdata"]
hidden += collect_submodules("traid")
hidden += collect_submodules("keyring.backends")
hidden += collect_submodules("ib_async")
hidden += ["pystray", "pystray._win32", "PIL.Image", "PIL.ImageDraw"]   # Symbol im Infobereich
try:
    hidden += collect_submodules("sklearn.utils") + ["sklearn.linear_model", "sklearn.preprocessing", "sklearn.pipeline",
                                                     "sklearn.ensemble"]
except Exception:
    pass

datas = [("README.md", "."), ("config.example.json", ".")]
datas += collect_data_files("tzdata")          # Zeitzonen (Windows hat keine IANA-Datenbank)
datas += [("traid/webui/static", "traid/webui/static")]   # neue Oberfläche (HTML/CSS/JS, Diagramm-Bibliothek)
try:                                           # Programmfenster der neuen Oberfläche (Edge WebView2)
    hidden += ["webview", "webview.platforms.winforms", "webview.platforms.edgechromium", "clr", "clr_loader",
               "pythonnet"]
    datas += collect_data_files("webview")
    datas += collect_data_files("pythonnet") + collect_data_files("clr_loader")
except Exception:
    pass
for dist in ("keyring", "ib_async"):
    try:
        datas += copy_metadata(dist)           # keyring findet seine Backends über Paket-Metadaten
    except Exception:
        pass

a = Analysis(
    ["main.py"],
    pathex=[],
    binaries=[],
    datas=datas,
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
