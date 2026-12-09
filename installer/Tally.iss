; Tally installer (Inno Setup 6). Build it with installer\build.ps1.

#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif
#define AppName "Tally"
#define AppExe "Tally.exe"

[Setup]
AppId={{5E0B7A43-2C9D-4F61-8B3A-7D1E6C2F9A58}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Yurcek
AppPublisherURL=https://github.com/Yurcek/Tally
AppSupportURL=https://github.com/Yurcek/Tally/issues
AppUpdatesURL=https://github.com/Yurcek/Tally/releases
VersionInfoProductName={#AppName}
VersionInfoVersion={#AppVersion}
VersionInfoProductVersion={#AppVersion}
; Per user, no administrator rights.
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\{#AppName}
DisableProgramGroupPage=yes
DisableDirPage=auto
; x64 build; Windows 11 on ARM runs it through emulation.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
; The running widget is closed by the code below (Tally.exe --exit).
CloseApplications=no
UninstallDisplayIcon={app}\{#AppExe}
SetupIconFile=..\src\assets\Tally.ico
UninstallDisplayName={#AppName}
OutputDir=..\publish\installer
OutputBaseFilename=Tally-Setup-{#AppVersion}-x64
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ShowLanguageDialog=auto

[Languages]
; Setup picks the one matching Windows; the app follows Windows too.
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
; No official Simplified Chinese file in Inno Setup: ours is layered on English for anything it lacks.
Name: "zh"; MessagesFile: "compiler:Default.isl,Languages\ChineseSimplified.isl"
Name: "ja"; MessagesFile: "compiler:Languages\Japanese.isl"
Name: "ru"; MessagesFile: "compiler:Languages\Russian.isl"

[CustomMessages]
en.CloseFailed=Could not close Tally. Close it from its right-click menu and try again.
it.CloseFailed=Impossibile chiudere Tally. Chiudilo dal menu del tasto destro e riprova.
fr.CloseFailed=Impossible de fermer Tally. Fermez-le depuis son menu (clic droit) et réessayez.
es.CloseFailed=No se ha podido cerrar Tally. Ciérralo desde su menú (clic derecho) e inténtalo de nuevo.
de.CloseFailed=Tally konnte nicht beendet werden. Schließen Sie es über das Kontextmenü (Rechtsklick) und versuchen Sie es erneut.
zh.CloseFailed=无法关闭 Tally。请通过右键菜单将其关闭，然后重试。
ja.CloseFailed=Tally を終了できませんでした。右クリック メニューから閉じてから、もう一度お試しください。
ru.CloseFailed=Не удалось закрыть Tally. Закройте его через контекстное меню (правый щелчок) и повторите попытку.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\publish\app-x64\Tally\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Files of the previous version that the new one no longer ships.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Run]
; Hook Tally to Claude Code: it opens by itself when a Claude Code session starts.
Filename: "{app}\{#AppExe}"; Parameters: "--setup"; Flags: runhidden waituntilterminated
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; In-app update (Tally runs the setup with /VERYSILENT /UPDATE=1): start the new version again.
Filename: "{app}\{#AppExe}"; Flags: nowait; Check: IsUpdate

[UninstallRun]
Filename: "{app}\{#AppExe}"; Parameters: "--remove-hook"; Flags: runhidden waituntilterminated; RunOnceId: "RemoveHook"

[Code]
const
  AppMutexName = 'Tally.SingleInstance';

function IsUpdate: Boolean;
begin
  Result := ExpandConstant('{param:UPDATE|0}') = '1';
end;

// Close Tally if it is open: first politely (it saves its history), then by ending the process.
function CloseRunningApp(const Dir: String): Boolean;
var
  ResultCode, I: Integer;
begin
  Result := True;
  if not CheckForMutexes(AppMutexName) then Exit;

  if FileExists(Dir + '\{#AppExe}') then
    Exec(Dir + '\{#AppExe}', '--exit', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  for I := 1 to 50 do
  begin
    if not CheckForMutexes(AppMutexName) then Exit;
    Sleep(100);
  end;

  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  for I := 1 to 20 do
  begin
    if not CheckForMutexes(AppMutexName) then Exit;
    Sleep(100);
  end;
  Result := False;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not CloseRunningApp(ExpandConstant('{app}')) then
    Result := CustomMessage('CloseFailed');
end;

function InitializeUninstall(): Boolean;
begin
  Result := CloseRunningApp(ExpandConstant('{app}'));
  if not Result then
    MsgBox(CustomMessage('CloseFailed'), mbError, MB_OK);
end;
