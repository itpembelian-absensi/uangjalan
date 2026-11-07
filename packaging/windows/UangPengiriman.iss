#define MyAppName "Uang Pengiriman"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Uang Pengiriman"

[Setup]
AppId={{7C2E9A14-5B61-4F08-A3D2-1E6F0C8B4A77}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\Uang Pengiriman
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=no
OutputDir=dist
OutputBaseFilename=UangPengiriman-Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64
ArchitecturesInstallIn64BitMode=x64
UninstallDisplayIcon={app}\python\python.exe
InfoAfterFile=BACA-INI.txt

[Files]
Source: "dist\payload\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\Uang Pengiriman"; Filename: "{app}\python\python.exe"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"
Name: "{autodesktop}\Uang Pengiriman"; Filename: "{app}\python\python.exe"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"
Name: "{group}\Lepas pemasangan"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\python\python.exe"; Parameters: """{app}\launcher.py"""; WorkingDir: "{app}"; Description: "Buka Uang Pengiriman sekarang"; Flags: nowait postinstall skipifsilent

[Messages]
FinishedLabel=Aplikasi terpasang. Database ikut di dalam aplikasi dan tersimpan di komputer ini.
