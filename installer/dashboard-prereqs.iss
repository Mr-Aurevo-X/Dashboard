[CustomMessages]
en.PrereqGroup=Hardware sensors:
fr.PrereqGroup=Capteurs matériels :
en.PawnIOTask=Install the PawnIO driver with winget (CPU / motherboard temperatures, fans, voltages)
fr.PawnIOTask=Installer le pilote PawnIO avec winget (températures CPU / carte mère, ventilateurs, tensions)
en.PawnIOStatus=Installing PawnIO with winget...
fr.PawnIOStatus=Installation de PawnIO avec winget...
en.PawnIOManual=The PawnIO driver is not installed and winget was not found.%n%nWithout PawnIO, Dashboard opens but CPU / motherboard temperatures, fans and voltages show "sensors unavailable".%n%nInstall it from https://pawnio.eu (official download), then restart Dashboard.
fr.PawnIOManual=Le pilote PawnIO n'est pas installé et winget est introuvable.%n%nSans PawnIO, Dashboard s'ouvre mais les températures CPU / carte mère, les ventilateurs et les tensions indiquent « capteurs indisponibles ».%n%nInstalle-le depuis https://pawnio.eu (téléchargement officiel), puis relance Dashboard.
en.NpcapMissing=Npcap is not installed.%n%nWithout Npcap, the Connections tab still lists connections, but per-connection rates (bytes in / out) stay empty. Everything else works.%n%nNpcap cannot be bundled with Dashboard (license). Install it from https://npcap.com and tick "WinPcap API-compatible Mode".%n%nOpen https://npcap.com now?
fr.NpcapMissing=Npcap n'est pas installé.%n%nSans Npcap, l'onglet Connexions affiche toujours la liste des connexions, mais les débits par connexion restent vides. Le reste fonctionne.%n%nNpcap ne peut pas être fourni avec Dashboard (licence). Installe-le depuis https://npcap.com et coche « WinPcap API-compatible Mode ».%n%nOuvrir https://npcap.com maintenant ?

[Tasks]
Name: "pawnio"; Description: "{cm:PawnIOTask}"; GroupDescription: "{cm:PrereqGroup}"; Check: PawnIO_CanOffer

[Run]
Filename: "{cmd}"; Parameters: "/c """"{localappdata}\Microsoft\WindowsApps\winget.exe"" install -e --id namazso.PawnIO --source winget || pause"""; StatusMsg: "{cm:PawnIOStatus}"; Tasks: pawnio; Flags: waituntilterminated runasoriginaluser

[UninstallDelete]
Type: filesandordirs; Name: "{app}\webview"

[Code]
// Copyright (C) 2026 Mr-Aurevo-X
// SPDX-License-Identifier: GPL-3.0-or-later
// The header sits here, not on line 1: this file is included right after another
// [Code] section, where ';' comment lines before the first section header are invalid.
//
// Dashboard prerequisites besides WebView2 (installer/dashboard-prereqs.iss, app-local).
// - PawnIO (GPL-2.0 driver; its signed setup has no redistribution grant): never bundled.
//   Detected through its service / uninstall key. If missing, an interactive install offers
//   a checked task that runs "winget install namazso.PawnIO" (the user sees and answers
//   winget's prompts). winget lives in the user's profile, so it runs without this
//   setup's admin rights (the PawnIO setup asks for them itself). No winget:
//   information message pointing to https://pawnio.eu.
//   Silent installs never install it.
// - Npcap (license forbids redistribution): detection only, message + link to npcap.com.

function PawnIO_IsInstalled(): Boolean;
begin
  Result :=
    RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\PawnIO') or
    RegKeyExists(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\PawnIO');
end;

function Npcap_IsInstalled(): Boolean;
begin
  Result :=
    RegKeyExists(HKLM, 'SYSTEM\CurrentControlSet\Services\npcap') or
    FileExists(ExpandConstant('{sys}\Npcap\wpcap.dll'));
end;

function Winget_Path(): String;
begin
  Result := ExpandConstant('{localappdata}\Microsoft\WindowsApps\winget.exe');
end;

function PawnIO_CanOffer(): Boolean;
begin
  Result := (not WizardSilent()) and (not PawnIO_IsInstalled()) and FileExists(Winget_Path());
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  ErrorCode: Integer;
begin
  if CurStep <> ssPostInstall then Exit;

  if PawnIO_IsInstalled() then
    Log('PawnIO: installed.')
  else if WizardIsTaskSelected('pawnio') then
    Log('PawnIO: still missing after winget (see winget output).')
  else
  begin
    Log('PawnIO: missing, not installed by this setup.');
    if (not WizardSilent()) and (not FileExists(Winget_Path())) then
      SuppressibleMsgBox(CustomMessage('PawnIOManual'), mbInformation, MB_OK, IDOK);
  end;

  if Npcap_IsInstalled() then
    Log('Npcap: installed.')
  else
  begin
    Log('Npcap: missing (not redistributable, see https://npcap.com).');
    if SuppressibleMsgBox(CustomMessage('NpcapMissing'), mbInformation, MB_YESNO, IDNO) = IDYES then
      ShellExecAsOriginalUser('open', 'https://npcap.com/#download', '', '', SW_SHOWNORMAL, ewNoWait, ErrorCode);
  end;
end;
