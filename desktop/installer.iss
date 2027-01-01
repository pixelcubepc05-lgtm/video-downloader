; Windows installer for Video Downloader (Inno Setup 6).
;   desktop\build.ps1 makes it when Inno Setup is installed (winget install JRSoftware.InnoSetup),
;   or by hand:  iscc /DSourceDir="dist\Video Downloader" /DOutputDir=dist desktop\installer.iss
; Installs for the current user (no admin prompt) and keeps the user's login settings
; (%APPDATA%\Video Downloader) when uninstalled. Registers the app for the browser extension's
; "Start app" button (native messaging: Chrome, Edge, Brave) and can start it with Windows.

#ifndef SourceDir
  #define SourceDir "..\dist\Video Downloader"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist"
#endif
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6C9E2F41-7B3A-4D5E-9A8C-1F2B3C4D5E6F}
AppName=Video Downloader
AppVersion={#AppVersion}
AppPublisher=Video Downloader
DefaultDirName={localappdata}\Programs\Video Downloader
DefaultGroupName=Video Downloader
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=Video-Downloader-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\Video Downloader.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "startup"; Description: "Start with &Windows (in the tray, so the browser extension always works)"; GroupDescription: "Start-up:"

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{group}\Video Downloader"; Filename: "{app}\Video Downloader.exe"
Name: "{group}\Uninstall Video Downloader"; Filename: "{uninstallexe}"
Name: "{userdesktop}\Video Downloader"; Filename: "{app}\Video Downloader.exe"; Tasks: desktopicon
Name: "{group}\Browser extension folder"; Filename: "{app}\extension"

[Registry]
; The browser extension's "Start app" button
Root: HKCU; Subkey: "Software\Google\Chrome\NativeMessagingHosts\com.videodownloader.launcher"; ValueType: string; ValueData: "{app}\native-host.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\Microsoft\Edge\NativeMessagingHosts\com.videodownloader.launcher"; ValueType: string; ValueData: "{app}\native-host.json"; Flags: uninsdeletekey
Root: HKCU; Subkey: "Software\BraveSoftware\Brave-Browser\NativeMessagingHosts\com.videodownloader.launcher"; ValueType: string; ValueData: "{app}\native-host.json"; Flags: uninsdeletekey
; Start with Windows: the same value the tray menu's toggle sets; the line after removes it on
; uninstall even when it was turned on from the tray
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Video Downloader"; ValueData: """{app}\Video Downloader.exe"" --tray"; Tasks: startup; Flags: uninsdeletevalue
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "Video Downloader"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Video Downloader.exe"; Description: "Open Video Downloader now"; Flags: nowait postinstall skipifsilent
; An update from inside the app (updater.py runs Setup /SILENT /UPDATE): open the new version
Filename: "{app}\Video Downloader.exe"; Flags: nowait; Check: IsUpdate

[UninstallRun]
; Stop the app (it may be in the tray) so its files can be removed
Filename: "{sys}\taskkill.exe"; Parameters: "/F /IM ""Video Downloader.exe"""; Flags: runhidden; RunOnceId: "StopApp"

[Code]
function IsUpdate: Boolean;
var I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/UPDATE') = 0 then Result := True;
end;

// The app hides to the tray instead of closing, so stop it before files are replaced (updates too)
function PrepareToInstall(var NeedsRestart: Boolean): String;
var Code: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM "Video Downloader.exe"', '', SW_HIDE, ewWaitUntilTerminated, Code);
  Sleep(700);
  Result := '';
end;
