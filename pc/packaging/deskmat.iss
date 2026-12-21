; Inno Setup 6 script. packaging/build.py copies it next to the app, the icon and the licence, and runs it there.
#define AppName "DeskMat"
[Setup]
AppId={{A3D5E8F1-4C2B-4E6A-9F1D-DE5C0DA7A001}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=DeskMat contributors
DefaultDirName={localappdata}\Programs\DeskMat
DisableProgramGroupPage=yes
; For the current user only, so it needs no administrator rights.
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=out
OutputBaseFilename=DeskMat-{#AppVersion}-Setup
SetupIconFile=deskmat.ico
UninstallDisplayIcon={app}\DeskMat.exe
UninstallDisplayName={#AppName}
LicenseFile=LICENSE.txt
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Tasks]
Name: autostart; Description: "Start DeskMat when I sign in to Windows"; Check: not IsUpdate
Name: desktopicon; Description: "Create a desktop shortcut"; Flags: unchecked
Name: wifi; Description: "Let my phone connect over Wi-Fi (Windows asks once; only devices on my own network)"; Check: not IsUpdate

[InstallDelete]
; An update must not leave files of the old version behind.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "app\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
; AppUserModelID: the same taskbar identity as DeskMat's window (companion/appwindow.py), so a pinned DeskMat
; is DeskMat (not Edge) and starts DeskMat.exe, which opens the window.
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\DeskMat.exe"; AppUserModelID: "DeskMat.DeskMat"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\DeskMat.exe"; AppUserModelID: "DeskMat.DeskMat"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "DeskMat"; ValueData: """{app}\DeskMat.exe"""; Tasks: autostart
; Also removes the entry when autostart was switched on later, inside DeskMat.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "DeskMat"; Flags: uninsdeletevalue dontcreatekey

[Run]
; Firewall rules for Wi-Fi: only the local network, only DeskMat's ports and program. Needs the
; administrator prompt; without it DeskMat shows a button for the same thing on its Phones page.
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=DeskMat-WiFi-8765 & netsh advfirewall firewall add rule name=DeskMat-WiFi-8765 dir=in action=allow remoteip=localsubnet profile=any enable=yes protocol=TCP localport=8765 & netsh advfirewall firewall delete rule name=DeskMat-Find & netsh advfirewall firewall add rule name=DeskMat-Find dir=in action=allow remoteip=localsubnet profile=any enable=yes protocol=UDP localport=8767 & netsh advfirewall firewall delete rule name=all dir=in program=""{app}\DeskMat.exe"" & netsh advfirewall firewall add rule name=DeskMat-App dir=in action=allow remoteip=localsubnet profile=any enable=yes program=""{app}\DeskMat.exe"""; Verb: runas; Flags: shellexec runhidden waituntilterminated; Tasks: wifi; StatusMsg: "Letting your phone connect over Wi-Fi..."
; After a normal setup: a checkbox on the last page. After a silent update: starts DeskMat again.
Filename: "{app}\DeskMat.exe"; Description: "Start DeskMat"; Flags: nowait postinstall skipifsilent
Filename: "{app}\DeskMat.exe"; Flags: nowait; Check: IsRestartAfterUpdate

[UninstallRun]
Filename: "{app}\DeskMat.exe"; Parameters: "--quit"; RunOnceId: "quit"; Flags: waituntilterminated
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=DeskMat-WiFi-8765 & netsh advfirewall firewall delete rule name=DeskMat-Find & netsh advfirewall firewall delete rule name=DeskMat-App"; Verb: runas; Flags: shellexec runhidden waituntilterminated; RunOnceId: "firewall"

[Code]
var
  Updating: Boolean;

function InitializeSetup(): Boolean;
begin
  Updating := RegKeyExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{6F0C1D3E-5E0B-4B57-9C55-DECCADD0A001}_is1');
  Result := True;
end;

{ An update leaves "Start with Windows" the way it is set in DeskMat. }
function IsUpdate(): Boolean;
begin
  Result := Updating;
end;

{ DeskMat passes /RESTARTAPP when it updates itself. }
function IsRestartAfterUpdate(): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/RESTARTAPP') = 0 then
      Result := True;
end;

{ True while a DeskMat.exe process runs (the Setup itself has another name). }
function DeskMatRunning(): Boolean;
var
  Code: Integer;
begin
  Result := Exec(ExpandConstant('{cmd}'), '/c tasklist /FI "IMAGENAME eq DeskMat.exe" /NH | find /I "DeskMat.exe" >nul',
    '', SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

{ Closes a running DeskMat, or its files could not be replaced. Asks it nicely first, then ends it.
  A copy that is not running is never started (a damaged copy would only show an error). }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code, I: Integer;
begin
  Result := '';
  if not DeskMatRunning() then Exit;
  if FileExists(ExpandConstant('{app}\DeskMat.exe')) then
    Exec(ExpandConstant('{app}\DeskMat.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  for I := 1 to 10 do begin
    if not DeskMatRunning() then Exit;
    Sleep(300);
  end;
  Exec(ExpandConstant('{cmd}'), '/c taskkill /IM DeskMat.exe /T /F', '', SW_HIDE, ewWaitUntilTerminated, Code);
  for I := 1 to 10 do begin
    if not DeskMatRunning() then Exit;
    Sleep(300);
  end;
  Result := 'DeskMat is still running. Quit it from its icon next to the clock, then try again.';
end;
