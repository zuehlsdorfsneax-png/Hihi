# Richtet den Autopiloten so ein, dass er bei jeder Windows-Anmeldung automatisch startet.
# Ausführen im Projektordner:  powershell -ExecutionPolicy Bypass -File scripts\autostart_windows.ps1 -Konto konto-1
# Entfernen:                   powershell -ExecutionPolicy Bypass -File scripts\autostart_windows.ps1 -Remove
# -Konto: Kennung aus der Kontenauswahl (steht unten auf jeder Konto-Karte) – das Konto öffnet direkt, ohne Anmelde-
#         Fenster. Ohne -Konto erscheint beim Anmelden die Kontenauswahl.
# Variante -Headless startet ohne Fenster (nur Protokoll in %LOCALAPPDATA%\TRAID\konten\<Konto>\logs); braucht -Konto.
param([switch]$Remove, [switch]$Headless, [string]$Konto = "")
$ErrorActionPreference = "Stop"
$name = if ($Konto) { "TRAID Autopilot ($Konto)" } else { "TRAID Autopilot" }
if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Autostart entfernt."
    exit 0
}
if ($Headless -and -not $Konto) { throw "Ohne Fenster bitte das Konto angeben, z. B. -Konto konto-1." }
$prefix = if ($Konto) { "--konto $Konto " } else { "" }
$root = (Resolve-Path "$PSScriptRoot\..").Path
$exe = Join-Path $root "dist\TRAID\TRAID.exe"
if (Test-Path $exe) {
    $arg = if ($Headless) { "${prefix}autopilot" } else { $prefix.Trim() }
    $action = if ($arg) { New-ScheduledTaskAction -Execute $exe -Argument $arg -WorkingDirectory $root }
              else { New-ScheduledTaskAction -Execute $exe -WorkingDirectory $root }
} else {
    $py = Join-Path $root ".venv\Scripts\pythonw.exe"
    if (-not (Test-Path $py)) { throw "Weder dist\TRAID\TRAID.exe noch .venv gefunden – bitte zuerst installieren." }
    $args = if ($Headless) { "main.py ${prefix}autopilot" } else { "main.py $prefix".Trim() }
    $action = New-ScheduledTaskAction -Execute $py -Argument $args -WorkingDirectory $root
}
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Days 365) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Autostart eingerichtet: '$name' startet bei jeder Anmeldung."
if (-not $Headless) { Write-Host "Tipp: In TRAID unter Einstellungen > Autopilot 'Automatisch starten' anhaken." }
Write-Host "Hinweis: Echtgeld startet nie unbeaufsichtigt ohne ausdrückliche Bestätigung (--confirm-live)."
