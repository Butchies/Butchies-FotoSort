[Setup]
AppName=Butchies FotoSort
AppVersion=0.2.0
DefaultDirName={localappdata}\Programs\Butchies FotoSort
PrivilegesRequired=lowest
OutputBaseFilename=Butchies-FotoSort-Setup-0.2.0-x64
WizardStyle=modern
ArchitecturesAllowed=x64compatible
[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
[Tasks]
Name: "desktop"; Description: "Desktopverknüpfung erstellen"
[Files]
Source: "dist\Butchies FotoSort\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{userprograms}\Butchies FotoSort"; Filename: "{app}\Butchies FotoSort.exe"
Name: "{userdesktop}\Butchies FotoSort"; Filename: "{app}\Butchies FotoSort.exe"; Tasks: desktop
[Run]
Filename: "{app}\Butchies FotoSort.exe"; Description: "Butchies FotoSort starten"; Flags: postinstall nowait skipifsilent
