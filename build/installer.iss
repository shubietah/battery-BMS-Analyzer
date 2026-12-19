; Inno Setup script for battery-BMS-Analyzer (Windows).
; Build battery-BMS-Analyzer.exe first (build_windows.bat), then compile this with Inno Setup (iscc installer.iss).

[Setup]
AppName=battery-BMS-Analyzer
AppVersion=1.1.2
AppPublisher=Shubietah
AppCopyright=Copyright (C) 2026 Shubietah
VersionInfoCopyright=Copyright (C) 2026 Shubietah
DefaultDirName={autopf}\battery-BMS-Analyzer
DefaultGroupName=battery-BMS-Analyzer
DisableProgramGroupPage=yes
OutputBaseFilename=battery-BMS-Analyzer-Setup
Compression=lzma2
SolidCompression=yes
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "..\dist\battery-BMS-Analyzer.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\README.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\battery-BMS-Analyzer"; Filename: "{app}\battery-BMS-Analyzer.exe"
Name: "{autodesktop}\battery-BMS-Analyzer"; Filename: "{app}\battery-BMS-Analyzer.exe"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Run]
Filename: "{app}\battery-BMS-Analyzer.exe"; Description: "Launch battery-BMS-Analyzer"; Flags: nowait postinstall skipifsilent
