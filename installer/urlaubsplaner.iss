; Inno-Setup-Skript für den Urlaubsplaner
#define AppName "Urlaubsplaner"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{6C0E2D4A-7B1F-4E7C-9A3E-2F5B8D1C4A90}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=HNO-Praxis Solingen
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\dist
OutputBaseFilename=Urlaubsplaner-Setup-{#AppVersion}
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\Urlaubsplaner.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequiredOverridesAllowed=dialog

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "Desktop-Verknüpfung erstellen"; GroupDescription: "Zusätzliche Symbole:"

[Files]
Source: "..\dist\Urlaubsplaner\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Urlaubsplaner.exe"
Name: "{group}\{#AppName} deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Urlaubsplaner.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Urlaubsplaner.exe"; Description: "Urlaubsplaner starten"; Flags: nowait postinstall skipifsilent
