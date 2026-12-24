; Plume for Windows: the PyInstaller folder (plume.spec) in an Inno Setup installer.
; Per user (%LOCALAPPDATA%\Programs\Plume), never an administrator prompt: Plume's updater runs this same installer
; silently (/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /CURRENTUSER, plus /RELAUNCH to start Plume again, and /BACKGROUND
; to start it in the tray only).
; Usage: iscc /DVersion=1.0.0 /DBundle=<dist\Plume> /DStage=<stage dir> /O<out dir> plume\windows\plume.iss
; ⚠️ Never change AppId once a version is published: Windows would see another app.

#ifndef Version
  #error Version is required (/DVersion=…)
#endif

[Setup]
AppId={{DD8CA881-5A34-4982-805F-76DCEAF4C0F7}
AppName=Plume
AppVersion={#Version}
AppVerName=Plume {#Version}
AppPublisher=Orneos
AppPublisherURL=https://orneos.eu
AppSupportURL=https://orneos.eu/fr/aide
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\Plume
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputBaseFilename=Plume-{#Version}-x64-setup
SetupIconFile={#Stage}\icons\plume.ico
UninstallDisplayIcon={app}\Plume.exe
UninstallDisplayName=Plume
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
; an update while Plume runs: it is closed first (it quits by itself when it starts the update)
CloseApplications=force
RestartApplications=no
ChangesAssociations=yes

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

; The files of the previous version are set aside, never deleted first (PrepareToInstall below): until 1.33.0 an
; [InstallDelete] emptied _internal before the copy, and one file still held left a Plume that no longer started
; (17/12, « No module named 'ornis_local' »).
[UninstallDelete]
Type: filesandordirs; Name: "{app}\_internal.old"
Type: files; Name: "{app}\Plume.exe.old"

[Files]
Source: "{#Bundle}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\Plume"; Filename: "{app}\Plume.exe"; AppUserModelID: "Orneos.Plume"
Name: "{userdesktop}\Plume"; Filename: "{app}\Plume.exe"; AppUserModelID: "Orneos.Plume"; Tasks: desktopicon

[Registry]
; orneos:// (links between mails, notes and tasks): Plume's own scheme
Root: HKA; Subkey: "Software\Classes\orneos"; ValueType: string; ValueData: "URL:Orneos"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\orneos"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\orneos\DefaultIcon"; ValueType: string; ValueData: "{app}\Plume.exe,0"
Root: HKA; Subkey: "Software\Classes\orneos\shell\open\command"; ValueType: string; ValueData: """{app}\Plume.exe"" ""%1"""
; mailto:, webcal:, otpauth: and .ics: offered in Windows' default apps (the user chooses; Windows forbids taking them)
Root: HKA; Subkey: "Software\Classes\Orneos.Plume.Url"; ValueType: string; ValueData: "Plume"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Orneos.Plume.Url"; ValueType: string; ValueName: "URL Protocol"; ValueData: ""
Root: HKA; Subkey: "Software\Classes\Orneos.Plume.Url\DefaultIcon"; ValueType: string; ValueData: "{app}\Plume.exe,0"
Root: HKA; Subkey: "Software\Classes\Orneos.Plume.Url\shell\open\command"; ValueType: string; ValueData: """{app}\Plume.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\Orneos.Plume.ics"; ValueType: string; ValueData: "iCalendar"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Classes\Orneos.Plume.ics\DefaultIcon"; ValueType: string; ValueData: "{app}\Plume.exe,0"
Root: HKA; Subkey: "Software\Classes\Orneos.Plume.ics\shell\open\command"; ValueType: string; ValueData: """{app}\Plume.exe"" ""%1"""
Root: HKA; Subkey: "Software\Classes\.ics\OpenWithProgids"; ValueType: string; ValueName: "Orneos.Plume.ics"; ValueData: ""; Flags: uninsdeletevalue
Root: HKA; Subkey: "Software\Orneos\Plume\Capabilities"; ValueType: string; ValueName: "ApplicationName"; ValueData: "Plume"; Flags: uninsdeletekey
Root: HKA; Subkey: "Software\Orneos\Plume\Capabilities"; ValueType: string; ValueName: "ApplicationDescription"; ValueData: "Mail, calendar and contacts of your Orneos account"
Root: HKA; Subkey: "Software\Orneos\Plume\Capabilities\URLAssociations"; ValueType: string; ValueName: "mailto"; ValueData: "Orneos.Plume.Url"
Root: HKA; Subkey: "Software\Orneos\Plume\Capabilities\URLAssociations"; ValueType: string; ValueName: "webcal"; ValueData: "Orneos.Plume.Url"
Root: HKA; Subkey: "Software\Orneos\Plume\Capabilities\URLAssociations"; ValueType: string; ValueName: "webcals"; ValueData: "Orneos.Plume.Url"
Root: HKA; Subkey: "Software\Orneos\Plume\Capabilities\URLAssociations"; ValueType: string; ValueName: "otpauth"; ValueData: "Orneos.Plume.Url"
Root: HKA; Subkey: "Software\Orneos\Plume\Capabilities\FileAssociations"; ValueType: string; ValueName: ".ics"; ValueData: "Orneos.Plume.ics"
Root: HKA; Subkey: "Software\RegisteredApplications"; ValueType: string; ValueName: "Plume"; ValueData: "Software\Orneos\Plume\Capabilities"; Flags: uninsdeletevalue
; « Open at startup » (Settings, system.set_autostart): removed with Plume, never written here
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Plume"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\Plume.exe"; Description: "{cm:LaunchProgram,Plume}"; Flags: nowait postinstall skipifsilent
; « Restart to update »: the silent installer starts Plume again
Filename: "{app}\Plume.exe"; Parameters: "{code:Arguments}"; Flags: nowait; Check: Relaunch

[Code]
var
  SetAside, Installed: Boolean;

function Asked(const Switch: String): Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), Switch) = 0 then
      Result := True;
end;

function Relaunch: Boolean;
begin
  Result := Asked('/RELAUNCH');
end;

function Arguments(Param: String): String;
begin
  Result := '';
  if Asked('/BACKGROUND') then
    Result := '--background';
end;

function Running: Boolean;
var
  Code: Integer;
begin
  Result := Exec(ExpandConstant('{cmd}'), '/C tasklist /NH /FI "IMAGENAME eq Plume.exe" | find /I "Plume.exe"', '',
    SW_HIDE, ewWaitUntilTerminated, Code) and (Code = 0);
end;

{ Plume quits by itself when it starts an update; its helpers (Plume.exe --ornis-helper=…) may stay. Never /T: this
  installer is a child of Plume. }
procedure StopPlume;
var
  I, Code: Integer;
begin
  for I := 1 to 20 do
  begin
    if not Running then
      Exit;
    Sleep(500);
  end;
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM Plume.exe', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(1000);
end;

function MoveAside(const Path: String): Boolean;
var
  I: Integer;
begin
  Result := True;
  if not (FileExists(Path) or DirExists(Path)) then
    Exit;
  for I := 1 to 20 do
  begin
    if RenameFile(Path, Path + '.old') then
      Exit;
    Sleep(500);              { an antivirus reading a file, a process on its way out }
  end;
  Result := False;
end;

procedure PutBack;
var
  App: String;
begin
  App := ExpandConstant('{app}');
  if DirExists(App + '\_internal.old') then
  begin
    DelTree(App + '\_internal', True, True, True);
    RenameFile(App + '\_internal.old', App + '\_internal');
  end;
  if FileExists(App + '\Plume.exe.old') then
  begin
    DeleteFile(App + '\Plume.exe');
    RenameFile(App + '\Plume.exe.old', App + '\Plume.exe');
  end;
end;

{ The previous version goes aside whole, or nothing is touched. }
function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  App: String;
begin
  Result := '';
  App := ExpandConstant('{app}');
  if not DirExists(App) then
    Exit;
  StopPlume;
  { Plume.exe.old is removed first once an install is complete: both there, the last one was cut short }
  if FileExists(App + '\Plume.exe.old') and DirExists(App + '\_internal.old') then
    PutBack;
  DeleteFile(App + '\Plume.exe.old');
  DelTree(App + '\_internal.old', True, True, True);
  SetAside := True;
  if not (MoveAside(App + '\_internal') and MoveAside(App + '\Plume.exe')) then
    Result := 'Plume: ' + SetupMessage(msgErrorReplacingExistingFile) + #13#10 + App;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    Installed := True;
    DeleteFile(ExpandConstant('{app}\Plume.exe.old'));
    DelTree(ExpandConstant('{app}\_internal.old'), True, True, True);
  end;
end;

{ Not installed, whatever the reason: Plume as it was, opened again if it had been asked to }
procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if not SetAside or Installed then
    Exit;
  PutBack;
  if Relaunch then
    Exec(ExpandConstant('{app}\Plume.exe'), Arguments(''), '', SW_SHOWNORMAL, ewNoWait, Code);
end;
