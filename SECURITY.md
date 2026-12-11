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
- the parsers of untrusted data: GeoLite2 `.mmdb` files, the imported
  blocklist, the BlackBox status files, network packets read by Npcap;
- the update check (`host/release_notice.py`) and the installer.

Out of scope: vulnerabilities of the PawnIO driver, Npcap, WebView2 or
LibreHardwareMonitor themselves (report them upstream), a computer that is
already compromised, and SmartScreen warnings on the unsigned binaries.

## Design notes

- No server, no account, no telemetry. The only automatic network request is
  the optional update check to `api.github.com` (see PRIVACY.md).
- Every DLL in `bin\` is pinned by SHA-256 and checked before it is loaded.
  The exe only loads the UI and DLLs it carries.
- Links and user programs (K-9, BlackBox) open through the user's shell,
  without the admin token.
- The old WinRing0 driver (CVE-2020-14979) is not shipped and not used.
