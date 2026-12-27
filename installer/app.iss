; Copyright (C) 2026 Mr-Aurevo-X
; SPDX-License-Identifier: GPL-3.0-or-later
; =============================================================================
;  Mr-Aurevo-X - shared Inno Setup script for Python/PyInstaller apps
;  Shared installer kit: edit the kit, not an app's copy (the next sync replaces it).
;  App-specific parts go in the CustomIss file and installer/installer.json.
;
;  Not meant to be compiled by hand: installer/Build-Installer.ps1 stages the
;  PyInstaller output, writes a generated params file and calls
;      ISCC.exe /DParamsFile=<build\installer\params.iss> app.iss
;  Requires Inno Setup >= 6.3 (x64compatible, French.isl shipped).
; =============================================================================

#ifndef ParamsFile
  #error ParamsFile is not defined - run installer\Build-Installer.ps1 instead of compiling app.iss directly.
#endif
#include ParamsFile

; ---- defaults for optional params -------------------------------------------
#ifndef Publisher
  #define Publisher "Mr-Aurevo"
#endif
; Data folder of the apps under %ProgramData%. Not the displayed publisher: never rename it.
#define DataVendor "Mr-Aurevo-X"
#ifndef Privileges
  #define Privileges "lowest"
#endif
#ifndef PrereqWebView2
  #define PrereqWebView2 0
#endif
#ifndef DesktopIconChecked
  #define DesktopIconChecked 0
#endif
#ifndef RunAfterInstall
  #define RunAfterInstall 1
#endif
#ifndef CloseRunningApp
  #define CloseRunningApp 0
#endif

; AppId must be "{{GUID}" in [Setup] ("{{" = literal "{").
#define AppIdEsc "{{" + AppGuid + "}"

[Setup]
AppId={#AppIdEsc}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#Publisher}
#ifdef AppUrl
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}
AppUpdatesURL={#AppUrl}
#endif
VersionInfoVersion={#AppVersionNumeric}
VersionInfoProductName={#AppName}
VersionInfoCompany={#Publisher}
VersionInfoDescription={#AppName} Setup
VersionInfoCopyright=(c) {#Publisher}

DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
#if Privileges == "admin"
; An app that runs as administrator always goes to Program Files, a folder only an
; admin can write to: no folder choice, and an older copy elsewhere is not reused.
DisableDirPage=yes
UsePreviousAppDir=no
#else
DisableDirPage=auto
UsePreviousAppDir=yes
#endif
UsePreviousLanguage=yes
ShowLanguageDialog=auto

PrivilegesRequired={#Privileges}
#if Privileges == "lowest"
; per-user by default (%LOCALAPPDATA%\Programs), /ALLUSERS still possible on the command line
PrivilegesRequiredOverridesAllowed=commandline
#endif

ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0

SetupIconFile={#IconFile}
UninstallDisplayIcon={app}\{#ExeName}
UninstallDisplayName={#AppName}
#ifdef LicenseFile
LicenseFile={#LicenseFile}
#endif

OutputDir={#OutputDir}
OutputBaseFilename={#OutputBaseName}
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
SetupLogging=yes

[Languages]
Name: "en"; MessagesFile: "compiler:Default.isl"
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
#if DesktopIconChecked
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
#else
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
#endif

[Files]
; StageDir = PyInstaller output (onefile exe or onedir folder) + extra files, prepared by Build-Installer.ps1
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

; InstallDeleteIss = generated [InstallDelete] / [UninstallDelete] lists from installer.json
; "installDelete" (old files removed from {app} before the new ones are copied) and
; "uninstallDelete" (data the app writes in {app}, removed on uninstall).
#ifdef InstallDeleteIss
  #include InstallDeleteIss
#endif

#ifdef TestBuild
; "<App> (Test)" variant only: its settings go away with it (links are not followed).
; The public setup never removes settings.
[UninstallDelete]
Type: filesandordirs; Name: "{commonappdata}\{#DataVendor}\{#AppName}"

#endif
#if Privileges == "admin"
[InstallDelete]
; Desktop shortcut of an older copy installed elsewhere: removed, then created again
; for the new folder if the desktop icon task is ticked.
Type: files; Name: "{autodesktop}\{#AppName}.lnk"; Check: OldCopyElsewhere

#endif
[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#ExeName}"; WorkingDir: "{app}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; WorkingDir: "{app}"; Tasks: desktopicon

#if RunAfterInstall
; shellexec: an exe with a requireAdministrator manifest started from a per-user
; (non-elevated) setup needs ShellExecute to get its UAC prompt; harmless otherwise.
; runasoriginaluser: the setup runs as administrator; the app must start as the user
; who ran it (not with the setup's admin token and environment) and ask for UAC itself.
[Run]
Filename: "{app}\{#ExeName}"; WorkingDir: "{app}"; Description: "{cm:LaunchProgram,{#StringChange(AppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent shellexec runasoriginaluser
#endif

; ---- optional includes -------------------------------------------------------
; Prerequisite hooks each define a <Name>_Prepare(): String function.
; CustomIss = app-specific script (extra [Files]/[Run]/[Code]...); it may
; #define CustomPrepare and implement  function Custom_Prepare(): String;
; An include may end inside a [Code] section, where ';' is NOT a comment:
; never put ';' comment lines between or after these includes, and start a
; custom .iss with a section header.
#if PrereqWebView2
  #include "prereq-webview2.iss"
#endif
#ifdef CustomIss
  #include CustomIss
#endif

[Code]
#if CloseRunningApp
// closeRunningApp: the app may run elevated with a window Restart Manager cannot
// close (pywebview). Stop ONLY the processes whose image is {app}\<ExeName>
// (same-named exes elsewhere are left alone), before install/upgrade and on uninstall.
procedure CloseInstalledApp();
var
  ExePath, Cmd: String;
  RC: Integer;
begin
  ExePath := ExpandConstant('{app}\{#ExeName}');
  if not FileExists(ExePath) then Exit;
  StringChangeEx(ExePath, '''', '''''', True);
  Cmd := '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "' +
         'Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq ''' + ExePath + ''' } | ' +
         'Stop-Process -Force -ErrorAction SilentlyContinue"';
  Log('closeRunningApp: ' + Cmd);
  if Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Cmd, '', SW_HIDE, ewWaitUntilTerminated, RC) then
    Log(Format('closeRunningApp: exit code %d', [RC]))
  else
    Log('closeRunningApp: unable to start powershell.exe: ' + SysErrorMessage(RC));
  Sleep(500);
end;

// True while {app}\<ExeName> is still in use (a running exe cannot be opened
// for exclusive write). Works even when the app runs elevated and this setup
// does not, where Stop-Process above is denied.
function InstalledAppIsRunning(): Boolean;
var
  ExePath, Cmd: String;
  RC: Integer;
begin
  Result := False;
  ExePath := ExpandConstant('{app}\{#ExeName}');
  if not FileExists(ExePath) then Exit;
  StringChangeEx(ExePath, '''', '''''', True);
  Cmd := '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "' +
         'try { $f = [IO.File]::Open(''' + ExePath + ''', ''Open'', ''ReadWrite'', ''None''); $f.Close(); exit 0 } catch { exit 3 }"';
  if Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'), Cmd, '', SW_HIDE, ewWaitUntilTerminated, RC) then
    Result := (RC = 3);
  Log(Format('closeRunningApp: still running = %d', [Ord(Result)]));
end;

function StillRunningMessage(): String;
begin
  if ActiveLanguage() = 'fr' then
    Result := '{#AppName} est encore ouvert et n''a pas pu ' + #$00EA + 'tre ferm' + #$00E9 +
              ' (il tourne peut-' + #$00EA + 'tre en administrateur).' + #13#10 +
              'Fermez {#AppName}, puis relancez.'
  else
    Result := '{#AppName} is still running and could not be closed (it may run as administrator).' + #13#10 +
              'Close {#AppName}, then run this again.';
end;

// Uninstall: close the app, and stop cleanly (nothing removed) if its exe is
// still locked, instead of leaving an orphan exe behind.
function InitializeUninstall(): Boolean;
begin
  Result := True;
  CloseInstalledApp();
  if InstalledAppIsRunning() then
  begin
    SuppressibleMsgBox(StillRunningMessage(), mbError, MB_OK, IDOK);
    Result := False;
  end;
end;
#endif

#if Privileges == "admin"
// Folder of an earlier install with the same AppId, '' if none.
function PreviousAppDir(): String;
var
  Key: String;
begin
  Result := '';
  Key := 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#AppGuid}' + '}_is1';
  if not RegQueryStringValue(HKLM64, Key, 'Inno Setup: App Path', Result) then
    if not RegQueryStringValue(HKLM32, Key, 'Inno Setup: App Path', Result) then
      if not RegQueryStringValue(HKCU, Key, 'Inno Setup: App Path', Result) then
        Result := '';
end;

// True when the earlier copy was installed for the current user only.
function OldCopyPerUser(): Boolean;
var
  Key, Dummy: String;
begin
  Key := 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\{' + '{#AppGuid}' + '}_is1';
  Result := RegQueryStringValue(HKCU, Key, 'Inno Setup: App Path', Dummy) and
            not RegQueryStringValue(HKLM64, Key, 'Inno Setup: App Path', Dummy) and
            not RegQueryStringValue(HKLM32, Key, 'Inno Setup: App Path', Dummy);
end;

// True when an earlier copy is installed in another folder than this one.
function OldCopyElsewhere(): Boolean;
var
  Old: String;
begin
  Old := PreviousAppDir();
  Result := (Old <> '') and
            (CompareText(RemoveBackslashUnlessRoot(Old), RemoveBackslashUnlessRoot(ExpandConstant('{app}'))) <> 0);
end;

// The older copy is not uninstalled from here: its uninstaller sits in a folder
// that may be writable without admin rights, and this setup runs as admin.
function OldCopyMessage(): String;
begin
  if ActiveLanguage() = 'fr' then
    Result := 'Une ancienne copie de {#AppName} est install' + #$00E9 + 'e dans :' + #13#10 + PreviousAppDir() + #13#10#13#10 +
              '{#AppName} s''installe maintenant dans :' + #13#10 + ExpandConstant('{app}') + #13#10 +
              '(un dossier que seul un administrateur peut modifier).' + #13#10#13#10 +
              'Vos r' + #$00E9 + 'glages sont conserv' + #$00E9 + 's. L''ancien dossier n''est plus utilis' + #$00E9 +
              ' : vous pourrez le supprimer apr' + #$00E8 + 's l''installation.'
  else
    Result := 'An older copy of {#AppName} is installed in:' + #13#10 + PreviousAppDir() + #13#10#13#10 +
              '{#AppName} now installs to:' + #13#10 + ExpandConstant('{app}') + #13#10 +
              '(a folder only an administrator can change).' + #13#10#13#10 +
              'Your settings are kept. The old folder is no longer used: you can delete it after the installation.';
  if OldCopyPerUser() then
  begin
    if ActiveLanguage() = 'fr' then
      Result := Result + #13#10#13#10 +
                'Cette ancienne copie a ' + #$00E9 + 't' + #$00E9 + ' install' + #$00E9 + 'e pour votre compte seulement. ' +
                'D' + #$00E9 + 'sinstallez-la ensuite dans Param' + #$00E8 + 'tres > Applications > Applications install' + #$00E9 + 'es ' +
                '(l''entr' + #$00E9 + 'e {#AppName} la plus ancienne) : vos r' + #$00E9 + 'glages et vos donn' + #$00E9 + 'es restent en place.'
    else
      Result := Result + #13#10#13#10 +
                'This older copy was installed for your account only. ' +
                'Uninstall it afterwards in Settings > Apps > Installed apps (the older {#AppName} entry): ' +
                'your settings and data stay in place.';
  end;
end;
#endif

// Runs in interactive AND silent mode, before any file is copied.
// Returning a non-empty string aborts the install with that message.
function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
#if Privileges == "admin"
  if OldCopyElsewhere() then
  begin
    Log('Older copy in another folder: ' + PreviousAppDir());
    SuppressibleMsgBox(OldCopyMessage(), mbInformation, MB_OK, IDOK);
  end;
#endif
#if CloseRunningApp
  CloseInstalledApp();
  if InstalledAppIsRunning() then Result := StillRunningMessage();
#endif
#if PrereqWebView2
  if Result = '' then Result := WebView2_Prepare();
#endif
#ifdef CustomPrepare
  if Result = '' then Result := Custom_Prepare();
#endif
end;
