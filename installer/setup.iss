#define AppName "DriveNest"
#define AppVersion "0.2.0"

[Setup]
AppId={{2B7C9C4E-71C9-4B11-9C0B-8D2DDF5A02E1}
AppName={#AppName}
AppComments=A home for all your cloud storage and drives
AppVersion={#AppVersion}
AppPublisher=DriveNest Open Source Contributors
AppMutex=DriveNestAppMutex
DefaultDirName={autopf}\DriveNest
DefaultGroupName=DriveNest
OutputDir=..\dist-installer
OutputBaseFilename=DriveNestSetup
SetupIconFile=..\resources\icons\drivenest.ico
UninstallDisplayIcon={app}\DriveNest.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
LicenseFile=..\LICENSE

[Files]
Source: "..\dependencies\stage\winfsp-x64.msi"; Flags: dontcopy
Source: "..\dist\DriveNest\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"
Source: "..\THIRD_PARTY_NOTICES.md"; DestDir: "{app}"
Source: "..\THIRD_PARTY_LICENSES\*"; DestDir: "{app}\THIRD_PARTY_LICENSES"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"

[Icons]
Name: "{group}\DriveNest"; Filename: "{app}\DriveNest.exe"
Name: "{autodesktop}\DriveNest"; Filename: "{app}\DriveNest.exe"; Tasks: desktopicon

[Registry]
; Written by the app; listed here so uninstall removes it for the uninstalling user.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "DriveNest"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\DriveNest.exe"; Description: "Launch DriveNest"; Flags: postinstall nowait skipifsilent

[Code]
var
  RestartNeeded: Boolean;

function WinFspInstalled(): Boolean;
begin
  Result := FileExists(ExpandConstant('{commonpf32}\WinFsp\bin\winfsp-x64.dll'));
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code: Integer;
begin
  Result := '';
  if WinFspInstalled() then
    exit;
  ExtractTemporaryFile('winfsp-x64.msi');
  if not Exec(ExpandConstant('{sys}\msiexec.exe'),
      '/i "' + ExpandConstant('{tmp}\winfsp-x64.msi') + '" /qn /norestart',
      '', SW_HIDE, ewWaitUntilTerminated, Code) then
    Result := 'Could not start the WinFsp installer.'
  else if Code = 3010 then
    RestartNeeded := True
  else if Code <> 0 then
    Result := 'WinFsp installation failed (code ' + IntToStr(Code) + ').';
end;

function NeedRestart(): Boolean;
begin
  Result := RestartNeeded;
end;
