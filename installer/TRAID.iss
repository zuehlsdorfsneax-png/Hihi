; Inno-Setup-Skript (Fahrplan Aufgabe 19): Installation pro Benutzer, ohne Administratorrechte.
; Programmdateien:  %LOCALAPPDATA%\Programs\TRAID
; Daten (bleiben bei Deinstallation erhalten): %LOCALAPPDATA%\TRAID
#define AppVersion "2.1.0"

[Setup]
AppId={{5E0C1A3B-7C59-4B7E-9D7A-2F3B5C1E8A10}
AppName=TRAID
AppVersion={#AppVersion}
AppPublisher=TRAID (privat)
DefaultDirName={localappdata}\Programs\TRAID
DefaultGroupName=TRAID
PrivilegesRequired=lowest
OutputDir=..\release
OutputBaseFilename=TRAID-Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
UninstallDisplayIcon={app}\TRAID.exe

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknüpfung erstellen"; Flags: unchecked

[Files]
Source: "..\dist\TRAID\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\TRAID"; Filename: "{app}\TRAID.exe"
Name: "{group}\TRAID deinstallieren"; Filename: "{uninstallexe}"
Name: "{userdesktop}\TRAID"; Filename: "{app}\TRAID.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\TRAID.exe"; Description: "TRAID starten"; Flags: nowait postinstall skipifsilent
