# Security policy — Dashboard

## Supported versions

Only the latest release on https://github.com/Mr-Aurevo-X/Dashboard/releases
gets security fixes. Older versions and modified builds are not covered.

## Reporting a vulnerability

Please report privately through GitHub: **Security › Report a vulnerability**
on this repository (private vulnerability reporting). Do not post exploit
details in a public issue. You will get an answer on a best-effort basis:
this is a one-person project, without a bug bounty.

## Scope

Dashboard runs **as administrator** by default (standard mode: `--standard`)
and loads a kernel driver through LibreHardwareMonitor and PawnIO. In scope:

- anything that lets a non-elevated program or a web page run code, read or
  write files, or start programs with Dashboard's admin rights;
- the WebView bridge (`host/guard.py`, `host/webview_guard.py`) and the
  local UI (`ui/`): script injection, navigation outside the bundled UI;
- the parsers of untrusted data: DB-IP `.mmdb` files, the imported
  blocklist, the BlackBox status files, network packets read by Npcap;
- the update check (`host/release_notice.py`) and the installer.

Out of scope: vulnerabilities of the PawnIO driver, Npcap, WebView2 or
LibreHardwareMonitor themselves (report them upstream), a computer that is
already compromised, and SmartScreen warnings on the unsigned binaries.

## Design notes

- No server, no account, no telemetry. The only automatic network request is
  the optional update check to `api.github.com` (see PRIVACY.md).
- Every DLL in `bin\` is pinned by SHA-256 and checked before it is loaded.
  The exe only loads the UI, DLLs and data of its own folder.
- The build is one folder (PyInstaller onedir), never a one-file exe that
  unpacks itself to `%TEMP%`. The installer always puts it in Program Files,
  which only an administrator can change. WebView2 runs its own processes
  without the admin rights, so its profile (private mode, nothing kept) must
  stay writable by the user. Without admin rights it is in
  `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\WebView2`. As administrator, Dashboard
  writes nothing where the user can: the profile is in
  `%ProgramData%\Mr-Aurevo-X\Dashboard\WebView2\<user SID>`; the folders on the
  way are created with rights only administrators can change and are refused
  if one is a link or has another owner, and only the last one lets the user
  (WebView2) write inside it. Never `%TEMP%`, never the program folder.
  `WEBVIEW2_*` environment variables (browser folder, browser arguments, data
  folder), which any program can set for the user, are removed at startup.
- As administrator, Dashboard also keeps its own files out of the user's
  folders: the imported blocklist and the settings changed in that mode go to
  `%ProgramData%\Mr-Aurevo-X\Dashboard\Data\<user SID>` (same checks; only
  administrators can write there, the user can read). The shared
  `%LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json` is only read; a blocklist
  left by an older version is read once, refusing any link, junction or hard
  link on the way. The installer's "launch" box starts Dashboard as the user
  who ran the setup, not with the setup's admin rights.
- Any program can create folders in `%ProgramData%`. If one of these folders
  already exists and belongs to the user (a program, or Dashboard started
  without admin rights, created it first), the elevated Dashboard takes it
  over instead of being blocked: opened without following a link, it gets
  Administrators as owner and the rights above, on that folder only
  (`SetKernelObjectSecurity`, nothing propagated, no link followed). Any other
  owner, or a link, is refused. Temporary files there are always new files
  (exclusive create).
- **Use the installer.** A portable copy built from the source code runs from
  the folder where you put it; that folder is usually writable by any program
  of your session, which could then change what Dashboard runs as administrator.
  Reports that only need write access to a portable folder are known and
  out of scope.
- Links and BlackBox open through the user's shell,
  without the admin token.
- The old WinRing0 driver (CVE-2020-14979) is not shipped and not used.
