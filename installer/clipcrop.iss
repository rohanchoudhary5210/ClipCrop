; ClipCrop's installer. installer\build.py fills build\ClipCrop and then runs this.
; A new version: raise the number here, nothing else. AppId never changes, Windows knows ClipCrop by it.
#define Version "1.0.0"

[Setup]
AppId={{6C1E3B0E-4C0B-4E57-9B0C-2F2B5D8E7A41}
AppName=ClipCrop
AppVersion={#Version}
AppPublisher=ClipCrop
VersionInfoVersion={#Version}
; for this user only: no administrator needed, and the Downloads page can add packages
PrivilegesRequired=lowest
DefaultDirName={autopf}\ClipCrop
; always its own folder: updating and uninstalling empty it
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
WizardStyle=modern dynamic
SetupIconFile=..\assets\clipcrop.ico
UninstallDisplayName=ClipCrop
UninstallDisplayIcon={app}\assets\clipcrop.ico
OutputDir=..\releases
OutputBaseFilename=ClipCrop_Setup_{#Version}
Compression=lzma2/max
SolidCompression=yes

[Tasks]
Name: desktop; Description: "Put a ClipCrop icon on the desktop"
Name: clcp; Description: "Open .clcp files with a double click"

[InstallDelete]
Type: filesandordirs; Name: "{app}\core"
Type: filesandordirs; Name: "{app}\gui"
Type: filesandordirs; Name: "{app}\assets"
Type: filesandordirs; Name: "{app}\docs"

[Files]
Source: "..\build\ClipCrop\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\ClipCrop"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\clipcrop.ico"; AppUserModelID: "ClipCrop.App"
Name: "{autodesktop}\ClipCrop"; Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; WorkingDir: "{app}"; IconFilename: "{app}\assets\clipcrop.ico"; AppUserModelID: "ClipCrop.App"; Tasks: desktop

[Run]
Filename: "{app}\python\pythonw.exe"; Parameters: "-c ""from core import winopen; winopen.register()"""; Tasks: clcp
Filename: "{app}\python\pythonw.exe"; Parameters: """{app}\app.py"""; Description: "Open ClipCrop"; Flags: nowait postinstall skipifsilent

; the user's reels and settings (C:\Users\<name>\ClipCrop) always stay
[UninstallRun]
Filename: "{app}\python\pythonw.exe"; Parameters: "-c ""from core import winopen; winopen.registered() and winopen.unregister()"""; RunOnceId: "clcp"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\core"
Type: filesandordirs; Name: "{app}\gui"
