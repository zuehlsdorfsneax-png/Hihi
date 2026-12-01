# Richtet den Autopiloten so ein, dass er bei jeder Windows-Anmeldung automatisch startet.
# Ausführen im Projektordner:  powershell -ExecutionPolicy Bypass -File scripts\autostart_windows.ps1
# Entfernen:                   powershell -ExecutionPolicy Bypass -File scripts\autostart_windows.ps1 -Remove
# Variante -Headless startet ohne Fenster (nur Protokoll in %LOCALAPPDATA%\TRAID\logs).
param([switch]$Remove, [switch]$Headless)
$ErrorActionPreference = "Stop"
$name = "TRAID Autopilot"
if ($Remove) {
    Unregister-ScheduledTask -TaskName $name -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "Autostart entfernt."
    exit 0
}
$root = (Resolve-Path "$PSScriptRoot\..").Path
$exe = Join-Path $root "dist\TRAID\TRAID.exe"
if (Test-Path $exe) {
    $action = if ($Headless) { New-ScheduledTaskAction -Execute $exe -Argument "autopilot" -WorkingDirectory $root }
              else { New-ScheduledTaskAction -Execute $exe -WorkingDirectory $root }
} else {
    $py = Join-Path $root ".venv\Scripts\pythonw.exe"
    if (-not (Test-Path $py)) { throw "Weder dist\TRAID\TRAID.exe noch .venv gefunden – bitte zuerst installieren." }
    $args = if ($Headless) { "main.py autopilot" } else { "main.py" }
    $action = New-ScheduledTaskAction -Execute $py -Argument $args -WorkingDirectory $root
}
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
    -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Days 365) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 5)
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings -Force | Out-Null
Write-Host "Autostart eingerichtet: '$name' startet bei jeder Anmeldung."
if (-not $Headless) { Write-Host "Tipp: In TRAID unter Einstellungen > Autopilot 'Automatisch starten' anhaken." }
Write-Host "Hinweis: Echtgeld startet nie unbeaufsichtigt ohne ausdrückliche Bestätigung (--confirm-live)."
