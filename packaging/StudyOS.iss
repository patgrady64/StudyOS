[Setup]
AppId=PGDevHouse.StudyOS
AppName=StudyOS
AppVersion=1.0.0
DefaultDirName={localappdata}\Programs\StudyOS
DefaultGroupName=StudyOS
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=StudyOS-1.0.0-Windows-x64
SetupIconFile=..\studyos\assets\studyos.ico
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
[Files]
Source: "..\dist\StudyOS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
[Icons]
Name: "{group}\StudyOS"; Filename: "{app}\StudyOS.exe"
[Run]
Filename: "{app}\StudyOS.exe"; Description: "Launch StudyOS"; Flags: nowait postinstall skipifsilent
