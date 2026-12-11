; Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
; SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
; =============================================================================
;  Optional prerequisite: Microsoft Edge WebView2 Runtime (Evergreen)
;  Included by app.iss when installer.json has  "prerequisites": { "webview2": true }
;  SoT: installer-kit/prereq-webview2.iss
;
;  - Detects the runtime through the EdgeUpdate registry keys (per-machine and
;    per-user), as documented by Microsoft for WebView2 distribution.
;  - If missing: uses a bundled bootstrapper when Build-Installer.ps1 staged one
;    ({tmp}\MicrosoftEdgeWebview2Setup.exe, see "webview2Bootstrapper" in
;    installer.json), otherwise downloads the official bootstrapper
;    (https://go.microsoft.com/fwlink/p/?LinkId=2124703) and runs it with
;    /silent /install. Works for interactive and silent installs.
;  Windows 11 ships the runtime, so this is normally a no-op there.
; =============================================================================

#ifdef WebView2Bootstrapper
[Files]
Source: "{#WebView2Bootstrapper}"; DestDir: "{tmp}"; DestName: "MicrosoftEdgeWebview2Setup.exe"; Flags: dontcopy
#endif

[Code]
const
  WV2_CLIENT_KEY = 'Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}';
  WV2_BOOTSTRAPPER_URL = 'https://go.microsoft.com/fwlink/p/?LinkId=2124703';

function WebView2_VersionOk(const RootKey: Integer; const SubKey: String): Boolean;
var
  V: String;
begin
  Result := RegQueryStringValue(RootKey, SubKey, 'pv', V) and (V <> '') and (V <> '0.0.0.0');
end;

function WebView2_IsInstalled(): Boolean;
begin
  Result :=
    WebView2_VersionOk(HKLM, 'SOFTWARE\WOW6432Node\' + WV2_CLIENT_KEY) or
    WebView2_VersionOk(HKLM, 'SOFTWARE\' + WV2_CLIENT_KEY) or
    WebView2_VersionOk(HKCU, 'Software\' + WV2_CLIENT_KEY);
end;

function WebView2_OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  Result := True;
end;

function WebView2_Prepare(): String;
var
  Bootstrapper: String;
  ResultCode: Integer;
begin
  Result := '';
  if WebView2_IsInstalled() then
  begin
    Log('WebView2: runtime already installed.');
    Exit;
  end;

  Bootstrapper := ExpandConstant('{tmp}\MicrosoftEdgeWebview2Setup.exe');
#ifdef WebView2Bootstrapper
  Log('WebView2: runtime missing, using bundled bootstrapper.');
  ExtractTemporaryFile('MicrosoftEdgeWebview2Setup.exe');
#else
  Log('WebView2: runtime missing, downloading bootstrapper from ' + WV2_BOOTSTRAPPER_URL);
  try
    DownloadTemporaryFile(WV2_BOOTSTRAPPER_URL, 'MicrosoftEdgeWebview2Setup.exe', '', @WebView2_OnDownloadProgress);
  except
    Result := 'WebView2 Runtime download failed: ' + GetExceptionMessage + #13#10 +
              'Install it from https://developer.microsoft.com/microsoft-edge/webview2/ then run this setup again.';
    Exit;
  end;
#endif

  if not Exec(Bootstrapper, '/silent /install', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    Result := 'Unable to start the WebView2 Runtime installer: ' + SysErrorMessage(ResultCode);
    Exit;
  end;
  Log(Format('WebView2: bootstrapper exit code %d', [ResultCode]));

  if not WebView2_IsInstalled() then
    Result := Format('WebView2 Runtime installation failed (code %d).', [ResultCode]) + #13#10 +
              'Install it from https://developer.microsoft.com/microsoft-edge/webview2/ then run this setup again.';
end;
