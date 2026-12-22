[Setup]
AppId={{7B1E6E0A-3C0D-4E55-9C8B-0F5A2D6B9E41}
AppName=Offline Persona
AppVersion=0.1.0
AppPublisher=theStyleWithin
DefaultDirName={autopf}\Offline Persona
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=Offline-Persona-Setup-0.1.0

[Files]
Source: "..\..\build\pyi\offline-persona\*"; DestDir: "{app}"; Flags: recursesubdirs

[Icons]
Name: "{autoprograms}\Offline Persona"; Filename: "{app}\offline-persona.exe"

[Run]
Filename: "{app}\offline-persona.exe"; Description: "Open Offline Persona"; Flags: nowait postinstall skipifsilent
