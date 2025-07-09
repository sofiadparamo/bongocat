[Setup]
AppName=BongoCat Overlay
AppVersion=1.0
DefaultDirName={autopf}\BongoCat
DefaultGroupName=BongoCat
OutputBaseFilename=BongoCatInstaller
SetupIconFile=bongoicon.ico
Compression=lzma
SolidCompression=yes

[Files]
Source: "dist\bongocat.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "frame_idle.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "frame1.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "frame2.png"; DestDir: "{app}"; Flags: ignoreversion
Source: "bongoicon.png"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\BongoCat"; Filename: "{app}\bongocat.exe"; IconFilename: "{app}\bongoicon.ico"
Name: "{userstartup}\BongoCat"; Filename: "{app}\bongocat.exe"; Flags: runminimized; Tasks: autostart

[Run]
Filename: "{app}\bongocat.exe"; Description: "Launch BongoCat"; Flags: nowait postinstall skipifsilent
