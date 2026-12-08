; Inno Setup script. build.bat runs this for you; it produces installer_output\KeyboardFlip_Setup.exe
; The installer ALSO creates the uninstaller (unins000.exe) and registers it in Windows Settings > Apps.
#define AppName "Keyboard Flip"
; The version is written in one place only, keyboardflip\__init__.py. build.bat and the release
; workflow read it from there and pass it in: ISCC /DAppVersion=1.2.0 installer.iss
#ifndef AppVersion
  #error AppVersion is not set. Build with build.bat, or run: ISCC /DAppVersion=x.y.z installer.iss
#endif
#define AppExe "KeyboardFlip.exe"

[Setup]
; Same AppId on every version = a new Setup upgrades the old install in place (no duplicates).
AppId={{B6B7C1E2-4D0B-4C58-9A57-3F6E7B1D2A10}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
AppPublisher=Keyboard Flip
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=installer_output
OutputBaseFilename=KeyboardFlip_Setup
SetupIconFile=assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesInstallIn64BitMode=x64
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "german"; MessagesFile: "compiler:Languages\German.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
english.AutoStart=Start %1 with &Windows
german.AutoStart=%1 mit &Windows starten
french.AutoStart=Lancer %1 au démarrage de &Windows
spanish.AutoStart=Iniciar %1 con &Windows
russian.AutoStart=Запускать %1 вместе с &Windows
english.DeleteSettings=Also delete your Keyboard Flip settings?
german.DeleteSettings=Auch deine Keyboard-Flip-Einstellungen löschen?
french.DeleteSettings=Supprimer aussi vos réglages Keyboard Flip ?
spanish.DeleteSettings=¿Borrar también tus ajustes de Keyboard Flip?
russian.DeleteSettings=Удалить также настройки Keyboard Flip?

[Tasks]
Name: "autostart"; Description: "{cm:AutoStart,{#AppName}}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; Flags: unchecked

[Files]
Source: "dist\KeyboardFlip\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autoprograms}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "KeyboardFlip"; ValueData: """{app}\{#AppExe}"" --minimized"; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure StopApp();
var
  R: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, R);
end;

function InitializeSetup(): Boolean;
begin
  StopApp();   // so an upgrade never fails because the old copy is still running
  Result := True;
end;

function InitializeUninstall(): Boolean;
begin
  StopApp();
  Result := True;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
  begin
    // remove the "start with Windows" entry even if it was switched on inside the app
    RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'KeyboardFlip');
    DeleteFile(ExpandConstant('{userappdata}\KeyboardFlip\history.json'));  // left by versions before 1.2
    if MsgBox(CustomMessage('DeleteSettings'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\KeyboardFlip'), True, True, True);
  end;
end;
