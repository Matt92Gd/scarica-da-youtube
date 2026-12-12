; Installer unico: app, yt-dlp, ffmpeg e Deno. Si installa per il solo utente, senza permessi di amministratore.
#ifndef Versione
  #define Versione "1.0.0"
#endif
#define Nome "Scarica da YouTube"

[Setup]
AppId={{7D0B7C52-3E0C-4B0E-9C56-5E2F1B7A9D41}
AppName={#Nome}
AppVersion={#Versione}
DefaultDirName={localappdata}\Programs\ScaricaDaYouTube
PrivilegesRequired=lowest
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
SetupIconFile=icona.ico
UninstallDisplayIcon={app}\ScaricaDaYouTube.exe
OutputDir=uscita
OutputBaseFilename=ScaricaDaYouTube-Setup-{#Versione}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "it"; MessagesFile: "compiler:Languages\Italian.isl"

[Tasks]
Name: "desktop"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "dist\ScaricaDaYouTube\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\{#Nome}"; Filename: "{app}\ScaricaDaYouTube.exe"; AppUserModelID: "ScaricaDaYouTube.App"
Name: "{autodesktop}\{#Nome}"; Filename: "{app}\ScaricaDaYouTube.exe"; AppUserModelID: "ScaricaDaYouTube.App"; Tasks: desktop

[Run]
Filename: "{app}\ScaricaDaYouTube.exe"; Description: "{cm:LaunchProgram,{#Nome}}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}\strumenti"
