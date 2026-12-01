# Baut TRAID unter Windows x64: Tests -> PyInstaller (onedir) -> optional Inno Setup -> SHA256-Prüfsumme.
# Ausführen im Projektordner:  powershell -ExecutionPolicy Bypass -File scripts\build_windows.ps1
$ErrorActionPreference = "Stop"
if (-not (Test-Path .venv)) { py -3.13 -m venv .venv }
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "Tests fehlgeschlagen – kein Build." }
.\.venv\Scripts\python.exe -m pip freeze | Out-File -Encoding utf8 requirements-lock.txt
.\.venv\Scripts\python.exe -m PyInstaller --clean --noconfirm TRAID.spec
New-Item -ItemType Directory -Force release | Out-Null
$iscc = "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe"
if (Test-Path $iscc) {
    & $iscc installer\TRAID.iss
    Get-FileHash .\release\TRAID-Setup.exe -Algorithm SHA256 | ForEach-Object { "$($_.Hash)  TRAID-Setup.exe" } |
        Out-File -Encoding ascii release\SHA256SUMS.txt
    Write-Host "Fertig: release\TRAID-Setup.exe (Prüfsumme in release\SHA256SUMS.txt)"
} else {
    Compress-Archive -Force -Path dist\TRAID\* -DestinationPath release\TRAID-portable.zip
    Write-Host "Inno Setup nicht gefunden – portable ZIP erstellt: release\TRAID-portable.zip"
}
