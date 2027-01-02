[Setup]
AppName=Butchies FotoSort
AppVersion=0.13.18
DefaultDirName={localappdata}\Programs\Butchies FotoSort
PrivilegesRequired=lowest
OutputBaseFilename=Butchies-FotoSort-Setup-0.13.18-x64
WizardStyle=modern
ArchitecturesAllowed=x64compatible
[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
[Tasks]
Name: "desktop"; Description: "Desktopverknüpfung erstellen"
[Files]
Source: "MicrosoftEdgeWebview2Setup.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall; Check: NeedsWebView
Source: "dist\Butchies FotoSort\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "CameraTransfer\*"; DestDir: "{app}\CameraTransfer"; Flags: recursesubdirs createallsubdirs ignoreversion
[Icons]
Name: "{userprograms}\Butchies FotoSort"; Filename: "{app}\Butchies FotoSort.exe"
Name: "{userdesktop}\Butchies FotoSort"; Filename: "{app}\Butchies FotoSort.exe"; Tasks: desktop
[Run]
Filename: "{tmp}\MicrosoftEdgeWebview2Setup.exe"; Parameters: "/silent /install"; StatusMsg: "Microsoft WebView2 installieren …"; Flags: waituntilterminated; Check: NeedsWebView
Filename: "{app}\Butchies FotoSort.exe"; Description: "Butchies FotoSort starten"; Flags: postinstall nowait skipifsilent
Filename: "{app}\Butchies FotoSort.exe"; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent
[Code]
function FSOpenProcess(Access: Cardinal; Inherit: Integer; PID: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function FSWaitForSingleObject(Process: THandle; Timeout: Cardinal): Cardinal;
  external 'WaitForSingleObject@kernel32.dll stdcall';
function FSCloseHandle(Handle: THandle): Integer;
  external 'CloseHandle@kernel32.dll stdcall';

function InitializeSetup(): Boolean;
var
  PID: Integer;
  Process: THandle;
begin
  Result := True;
  PID := StrToIntDef(ExpandConstant('{param:FOTOSORTPID|0}'), 0);
  if PID > 0 then begin
    Process := FSOpenProcess($00100000, 0, PID);
    if Process <> 0 then begin
      Result := FSWaitForSingleObject(Process, 60000) = 0;
      FSCloseHandle(Process);
    end;
  end;
end;

function NeedsWebView: Boolean;
var
  Key, Version: String;
begin
  Key := 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  Result := not ((RegQueryStringValue(HKLM32, Key, 'pv', Version) or RegQueryStringValue(HKCU, Key, 'pv', Version)) and (Version <> '') and (Version <> '0.0.0.0'));
end;
