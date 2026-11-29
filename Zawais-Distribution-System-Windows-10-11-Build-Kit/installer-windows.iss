#define AppName "Awais and Zain Distribution System"
#define AppVersion "1.1.0"
#define AppExeName "AwaisZainDistributionSystem.exe"

[Setup]
AppId={{A7C7BCA1-8E0E-4FB5-86F3-2A9C4ED90567}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher="Awais and Zain"
DefaultDirName={autopf32}\Awais Zain\Distribution System
DefaultGroupName={#AppName}
OutputDir=Output
OutputBaseFilename=Awais-Zain-Distribution-System-Setup
SetupIconFile=distsystem\assets\app_icon.ico
UninstallDisplayIcon={app}\{#AppExeName}
PrivilegesRequired=admin
ArchitecturesAllowed=x86 x64
DisableProgramGroupPage=yes
WizardStyle=modern
CloseApplications=yes
RestartIfNeededByRun=no
Uninstallable=yes

[Files]
Source: "dist\AwaisZainDistributionSystem\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: postinstall nowait skipifsilent

; User data is stored under the signed-in user's local data directory and is
; deliberately not removed by the uninstaller.
