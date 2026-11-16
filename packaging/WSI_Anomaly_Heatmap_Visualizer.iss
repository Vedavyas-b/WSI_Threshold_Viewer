#define AppName "WSI Anomaly Heatmap Visualizer"
#define AppVersion "1.4.1-rc.2"
#define AppNumericVersion "1.4.1.0"
#define AppPublisher "Vedavyas"
#define AppExeName "WSI_Anomaly_Heatmap_Visualizer.exe"
#define AppFolderName "WSI_Anomaly_Heatmap_Visualizer"
#define ViewFileType "WSIAnomalyHeatmapVisualizer.View"

[Setup]
AppId={{76BCF13A-8971-4D94-919E-2E2633E26C59}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={localappdata}\Programs\{#AppFolderName}
DefaultGroupName={#AppName}
AllowNoIcons=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\Release
OutputBaseFilename=WSI_Anomaly_Heatmap_Visualizer_Setup_{#AppVersion}
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
; Tell Windows that .wsiview files now open with this app.
ChangesAssociations=yes
RestartApplications=no
VersionInfoVersion={#AppNumericVersion}
VersionInfoCompany={#AppPublisher}
VersionInfoProductName={#AppName}
VersionInfoProductVersion={#AppNumericVersion}
VersionInfoDescription={#AppName} installer

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: checkedonce

[Files]
Source: "..\build\dist\WSI_Anomaly_Heatmap_Visualizer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Registry]
; Shared views (.wsiview) open in the app on double-click. Registered for the current
; user only (no administrator rights); uninstalling removes the registration.
Root: HKCU; Subkey: "Software\Classes\.wsiview"; ValueType: string; ValueName: ""; ValueData: "{#ViewFileType}"; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\.wsiview\OpenWithProgids"; ValueType: string; ValueName: "{#ViewFileType}"; ValueData: ""; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Classes\{#ViewFileType}"; ValueType: string; ValueName: ""; ValueData: "WSI Anomaly Heatmap View"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Classes\{#ViewFileType}\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\{#AppExeName},0"
Root: HKCU; Subkey: "Software\Classes\{#ViewFileType}\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent
