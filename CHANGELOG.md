# Changelog

All notable changes to Dashboard. Versions before 0.9.0 were released under the
PolyForm Noncommercial License 1.0.0 and keep it.

## 0.9.14

- About shows the project's new address: github.com/MrAurevo/Dashboard.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.13

- Security: Dashboard runs as administrator and is now better protected against interference from other programs on the PC.
- The title bar shows the app name and version.
- The author's name is now shown as Mr-Aurevo.
- Updates: release pages are also accepted from the project's new GitHub home, MrAurevo. Install this version so that the
  button of an update notice keeps opening the release page after the move; earlier versions refuse the new address.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.12

- English: the Fans tab shows "rpm" instead of "tr/min" for the session peak and the scale.
- English: the message after a diagnostic export says "1 GPU", "1 fan", "1 sensor" when there is only one.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.11

- Processor and memory subtitles no longer go back to "Reading counters…" after a language change or when About is
  opened.
- Battery: the text inside the Health dial now fits in it (whole Wh; the Capacity tile keeps the exact values).
- Terms and legal notice: they no longer mention a portable zip, which releases do not include.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.10

- New app icon.
- CPU and GPU names stay after a language change.
- Close button translated.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.9

- **Importing an IP block list works.** The button did nothing: the window to choose the file never opened.
- **English interface: texts that were still in French are translated**: error messages, "Local network" in
  Connections, soldered memory, GPU engines and the reasons why the GPU is limited.
- French interface, GPU page: the "Overlay" engine is now called "Superposition".
- When the "check for updates" choice cannot be saved, the box goes back to its previous state and a message says so.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.8

- Fans: on a laptop, a GPU fan that has never turned since Dashboard started is no longer shown; laptop GPUs have no fan of their own, and some drivers report one at 0 rpm (seen on an Intel Arc Pro A30M). It appears as soon as it spins. Desktops still show stopped fans.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.7

- GPU: readings no GPU can produce are now treated as missing instead of displayed: a core clock above 4000 MHz, a core voltage above 2 V, a fan above 20,000 rpm (seen on an Intel Arc Pro A30M laptop: 8532 MHz, 5.12 V and a fan the card does not have).
- GPU: AMD and Intel cards now show their driver version, read from the Windows display driver list.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.6

- GPU: shared memory (in use / total) gets its own tile next to the encoder and decoder, and the specifications show its total whenever the card reports one.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.5

- GPU: the shared memory in use is now shown when LibreHardwareMonitor reports it but not the shared total (seen on an RTX 4060).
- Diagnostic: the report records NVML's answer to the GPU power and energy queries, to tell a driver that does not expose them (as with driver 621.40, where `nvidia-smi` shows N/A too) from a Dashboard bug.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.4

- New **Export a diagnostic** button (sidebar): saves a JSON report of what Dashboard sees on the PC (LHM sensors and hardware, NVML, DXGI adapters, display drivers, PawnIO, PC model) to send when a GPU, fan or temperature is missing or wrong, notably on laptops. User, PC and profile names are replaced by `<redacted>`; no serial number or IP address.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.3

Security patch release.

- Build: the executable is no longer compressed with UPX, which some antivirus engines wrongly flag as suspicious packing.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.2

Security patch release.

- Security: process, port, network and drive values are escaped before display, and chart colours are checked before they are used.
- Crypto tips: the dialog now works the same way in every app; the Discord and tips buttons no longer open twice per click; XRP and XLM are shown with no destination tag or memo.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.1

- Build: the app now requires pywebview 6.2.1. An installer built with an older pywebview opened a window where no button worked; the build now stops instead.
- Installer: the app starts after setup with your normal user rights.
- English: the legal tabs read "Legal notice" and "Notices", and the update option "Check for new versions on GitHub".
- Legal: the in-app terms now say they are governed by Belgian law, like `TERMS.md`.

Windows builds are not code-signed; SmartScreen may warn. Each asset is listed with its SHA-256 in `SHA256SUMS.txt`.

## 0.9.0 — 2026-12

- License changed to GPL-3.0-or-later. The source code is public in
  Mr-Aurevo-X/Dashboard.
- Updates: the update check now reads the releases of Mr-Aurevo-X/Dashboard,
  which becomes the only release channel (Dashboard-Releases is archived).
- Country and operator data now come from the DB-IP Lite databases (CC BY 4.0),
  replacing GeoLite2. The refresh script needs no account or key.
- Removed the "Open K-9" button and its K9_EXE / k9.path settings.
- Security: BlackBox and Explorer are no longer started with Dashboard's administrator rights, and Windows folders are
  resolved through the Windows API instead of environment variables.
- About: license, "provided as is, without warranty" line and a link to the
  source code. Terms, privacy policy, legal notice and third-party notices
  rewritten for the GPL; the privacy policy lists every network flow.
- Donations: notice that donations are voluntary, not a license fee and
  irreversible; XRP marked "no destination tag".
- Translation: the screen-reader labels, the data credit and the threshold unit in
  Connections follow the FR / EN choice; a test checks that both languages
  have the same keys.
- Security: the program is now a folder (Dashboard.exe and _internal) that the
  installer always puts in Program Files. It no longer unpacks itself to
  %TEMP%, a folder any program of the session can write to. The WebView2
  profile is no longer in the program folder, where WebView2 could not write
  it ("cannot read or write to its data directory"): without admin rights it
  is in %LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\WebView2; as administrator in
  %ProgramData%\Mr-Aurevo-X\Dashboard\WebView2\<user SID>, in folders only
  administrators can change. WEBVIEW2_* variables are removed at startup. As
  administrator, Dashboard writes nothing in %LOCALAPPDATA%: the imported
  blocklist and the settings changed in that mode go to
  %ProgramData%\Mr-Aurevo-X\Dashboard\Data\<user SID>. The "launch" box at
  the end of the setup no longer starts it with the setup's admin rights. A copy installed
  elsewhere by an older setup is reported, settings are kept. The installer
  runs winget and opens npcap.com without its admin rights. The portable zip
  holds the same folder; prefer the installer.
- Dashboard.exe carries version information (publisher, product, version).
- THIRD_PARTY_NOTICES.md is installed next to the app.

## 0.8.5 — 2026-12-11

- Installer built with the shared installer kit 1.1.0; LICENSE and NOTICE
  installed next to the app. Updating closes only the running Dashboard.
- Portable zip carries an English README.txt.

## 0.8.4 — 2026-12-11

- Windows installer `Dashboard-Setup-<version>.exe`: WebView2 installed if
  missing, PawnIO offered through winget, Npcap detected.
- Battery tab fixed on laptops.

## 0.8.3 — 2026-12-06

- Administrator mode hardening: the exe only uses the UI and DLLs it carries,
  LibreHardwareMonitor DLLs are checked (SHA-256) before loading, links open
  without admin rights, shared settings written safely.

## 0.8.2 — 2026-11-29

- Country names of the Connections tab follow the FR | EN language.

## 0.8.1 — 2026-11-29

- FR | EN switch in the sidebar translates the whole interface.

## 0.8.0 — 2026-11-29

- Update banner when a newer release exists (nothing is downloaded).
- About: terms, privacy, legal notice and notices written for Dashboard;
  Discord and crypto tips.

## 0.7.0 — 2026-11-29

- AMD and Intel GPU gauges through LibreHardwareMonitor, multi-GPU selector.
- Standard (non-admin) mode `--standard`; Npcap capture only on the
  Connections tab; review fixes.

## 0.6.0 — 2026-11-11

- SMART disk health, Battery tab, temperature histories.
