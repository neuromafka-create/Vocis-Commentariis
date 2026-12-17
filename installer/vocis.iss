; Inno Setup 6 script — Vocis installer
; Build: ISCC.exe installer\vocis.iss  (after PyInstaller produced dist\Vocis)

#define MyAppName "Vocis"
#define MyAppVersion "1.1.0"
#define MyAppPublisher "Vocis"
#define MyAppURL "https://github.com/neuromafka-create/Vocis-Commentariis"
#define MyAppExeName "Vocis.exe"
#define MyAppId "Vocis.Commentariis"

[Setup]
AppId={{A7C3E9F1-2B4D-4E8A-9C1F-0D5E6A7B8C9D}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=
OutputDir=..\dist\installer
OutputBaseFilename=Vocis-Setup-{#MyAppVersion}
SetupIconFile=..\resources\icons\vocis.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
ShowLanguageDialog=no
; Allow non-admin install into %LOCALAPPDATA%\Programs when user chooses
UsedUserAreasWarning=no
CloseApplications=yes
RestartApplications=no
MinVersion=10.0

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные значки:"; Flags: checkedonce
Name: "startup"; Description: "Запускать Vocis при включении компьютера (вход в Windows)"; GroupDescription: "Автозагрузка:"; Flags: unchecked

[Files]
; Entire PyInstaller one-dir bundle
Source: "..\dist\Vocis\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Comment: "Офлайн-диктофон с транскрибатором"
Name: "{group}\Удалить {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon; Comment: "Офлайн-диктофон с транскрибатором"
; Autostart: minimized to tray
Name: "{userstartup}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Parameters: "--minimized"; Tasks: startup; Comment: "Vocis (автозагрузка)"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Запустить {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Do not wipe %APPDATA% recordings/models — user data stays
Type: filesandordirs; Name: "{app}"

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
end;
