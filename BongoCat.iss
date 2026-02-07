; ──────────────────────────────────────
;  BongoCat.iss  —  Inno Setup 6 script
; ──────────────────────────────────────
[Setup]
AppName=Bongo Cat Overlay
AppVersion=1.0
DefaultDirName={localappdata}\BongoCat
PrivilegesRequired=lowest
DefaultGroupName=Bongo Cat
OutputBaseFilename=BongoCatSetup
#define IconFile "bongoicon.ico"   ; file must live next to this .iss
SetupIconFile={#IconFile}
Compression=lzma
SolidCompression=yes
UninstallDisplayIcon={app}\bongocat.exe

[Tasks]
Name: "desktopicon"; Description: "Create Desktop shortcut"; \
    GroupDescription: "Additional icons:"; Flags: unchecked
Name: "autostart"; Description: "Start Bongo Cat automatically with Windows"; \
    GroupDescription: "Startup:"; Flags: unchecked

[Files]
; --- main executable (built with PyInstaller) ---
Source: "dist\bongocat.exe"; DestDir: "{app}"; Flags: ignoreversion

; --- assets (needed when running from source or if fallback code path used) ---
Source: "frame_idle.png";   DestDir: "{app}"; Flags: ignoreversion
Source: "frame1.png";       DestDir: "{app}"; Flags: ignoreversion
Source: "frame2.png";       DestDir: "{app}"; Flags: ignoreversion
Source: "frame_meow.png";   DestDir: "{app}"; Flags: ignoreversion
Source: "meow.wav";         DestDir: "{app}"; Flags: ignoreversion
Source: "bongoicon.png";    DestDir: "{app}"; Flags: ignoreversion
Source: "bongoicon.ico";    DestDir: "{app}"; Flags: ignoreversion

[Icons]
; Start‑menu shortcut
Name: "{group}\Bongo Cat"; Filename: "{app}\bongocat.exe"; \
      WorkingDir: "{app}"; IconFilename: "{app}\bongoicon.ico"
; Optional Desktop shortcut (only if user chooses the task)
Name: "{userdesktop}\Bongo Cat"; Filename: "{app}\bongocat.exe"; \
      WorkingDir: "{app}"; IconFilename: "{app}\bongoicon.ico"; \
      Tasks: desktopicon

[Registry]
; Handle autostart task
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; \
    ValueType: string; ValueName: "BongoCat"; ValueData: """{app}\\bongocat.exe"""; \
    Tasks: autostart; Flags: uninsdeletevalue deletevalue

[Run]
; Offer to launch immediately after install
Filename: "{app}\bongocat.exe"; Description: "Launch Bongo Cat now"; \
    Flags: postinstall nowait skipifsilent

; ──────────────────────────────────────
