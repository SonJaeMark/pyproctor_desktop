#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{B7C3E1A2-5D4F-4E8A-9A61-2F0C8D3B7E15}
AppName=PyProctor
AppVersion={#AppVersion}
AppPublisher=PyProctor
DefaultDirName={autopf}\PyProctor
DefaultGroupName=PyProctor
OutputDir=..\dist-installer
OutputBaseFilename=PyProctor-Setup-{#AppVersion}
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern
UninstallDisplayIcon={app}\PyProctor.exe

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist\PyProctor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\PyProctor"; Filename: "{app}\PyProctor.exe"
Name: "{autodesktop}\PyProctor"; Filename: "{app}\PyProctor.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\PyProctor.exe"; Description: "Launch PyProctor"; Flags: nowait postinstall skipifsilent
