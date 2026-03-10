[Setup]
; Basic setup info
AppName=Retail Store AI
AppVersion=1.0
AppPublisher=Mazhar Ali
DefaultDirName={autopf}\Retail Store AI
DefaultGroupName=Retail Store AI
; This makes the installer run as admin to write to Program Files
PrivilegesRequired=admin
; Where the final Setup_RetailStore.exe will be saved
OutputDir=dist
OutputBaseFilename=RetailStore_Setup
; A nice Windows installer icon. Or you can add an AppIcon
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop icon"; GroupDescription: "Additional icons:"

[Files]
; IMPORTANT: Nuitka standalone output is usually named `server.dist`
; This copies the ENTIRE Nuitka output directory into the installation directory
Source: "dist\server.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
; Creates a Start Menu shortcut
Name: "{group}\Retail Store AI"; Filename: "{app}\server.exe"; WorkingDir: "{app}"
; Creates a Desktop Shortcut
Name: "{autodesktop}\Retail Store AI"; Filename: "{app}\server.exe"; Tasks: desktopicon; WorkingDir: "{app}"

[Run]
; Option to launch the app immediately after installation finishes
Filename: "{app}\server.exe"; Description: "Launch Retail Store AI"; Flags: nowait postinstall skipifsilent
