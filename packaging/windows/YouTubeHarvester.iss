#define MyAppName "YouTube Harvester"
#define MyAppPublisher "YouTube Harvester"
#define MyAppExeName "YouTubeHarvester.exe"
#ifndef AppVersion
#define AppVersion "1.2.2"
#endif
#ifndef SourceDir
#define SourceDir "..\..\dist\windows\YouTubeHarvester"
#endif
#ifndef OutputDir
#define OutputDir "..\..\dist\release"
#endif

[Setup]
AppId={{8B46F676-9449-4F69-AE32-BE07A54D4B12}
AppName={#MyAppName}
AppVersion={#AppVersion}
AppVerName={#MyAppName} {#AppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\YouTube Harvester
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir={#OutputDir}
OutputBaseFilename=YouTubeHarvester_{#AppVersion}_windows_setup
SetupIconFile=yt-harvester.ico
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\{#MyAppExeName}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Excludes: "*.ini,*.mpcpl,history.mpc_lst"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent
