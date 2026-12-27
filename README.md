# Dashboard

A local system dashboard for Windows: CPU, GPU, RAM, fans, storage, battery, network and live connections, in one window with the Void Glow theme. No account, no telemetry.

[![Latest release](https://img.shields.io/github/v/release/MrAurevo/Dashboard?style=flat-square&label=&color=e53935)](https://github.com/MrAurevo/Dashboard/releases/latest)
[![License: GPL-3.0-or-later](https://img.shields.io/badge/license-GPL--3.0--or--later-blue?style=flat-square)](LICENSE)
![Platform: Windows 10/11](https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-informational?style=flat-square)

![Dashboard](docs/screenshots/ui.png)

## Features

Dashboard reads sensors, it never steers them: no fan speed, clock or voltage is ever written.

- **CPU**: usage, frequency and temperature gauges with a 60 s history; per-core grid (P / E cores on hybrid CPUs); processes, threads, handles, interrupts, package power, core voltage; specifications (socket, caches, instruction sets, motherboard, BIOS); top 12 processes.
- **RAM**: used and committed memory, physical breakdown (in use / modified / standby / free), pools, compression, page faults; modules from SMBIOS (slot, type, speed, part number, ranks) with a warning when XMP / DOCP / EXPO looks disabled; page files; module temperature when the DIMM has a sensor.
- **GPU**: usage, temperature and hotspot, VRAM, power or clock, fan, PCIe throughput, video engines, clock limiters explained, processes using the GPU. NVIDIA through NVML, completed by LibreHardwareMonitor; AMD and Intel through LibreHardwareMonitor. Several GPUs: selector under the title. A missing counter is greyed out, not an error.
- **Fans**: one gauge per fan (RPM and command %), motherboard and graphics card fans, renamable; every temperature sensor and voltage with its history and deviation from nominal.
- **Storage**: one gauge per volume, live read / write rate, bus and model, SMART health (NVMe and SATA; USB when the enclosure passes the command), temperature.
- **Battery** (laptops): charge and health, power, remaining time, voltage, cycles.
- **Network**: per-adapter receive / send gauges, totals, link speed, IPv4 / IPv6 / MAC.
- **Connections**: active TCP / UDP connections per program, per-connection rate through Npcap (headers only, nothing stored), country and operator from the bundled DB-IP Lite databases, alerts (blocklist, new program, threshold), importable blocklist, close a TCP connection (two-click confirm).
- **BlackBox card**: shows the state of the BlackBox flight recorder when it is installed.
- **PRIVATE** mode (`Ctrl+Shift+H`) hides IP, MAC and host names on every tab. FR | EN switch in the sidebar.
- Optional update check: a banner when a newer release exists. Nothing is downloaded.

Dashboard runs as administrator by default, because SATA temperatures, SMART health and motherboard fans need it. `Dashboard.exe --standard` starts it without the UAC prompt (STANDARD badge); the reads that need admin rights are then missing.

## Download

Get the latest version from [Releases](https://github.com/MrAurevo/Dashboard/releases/latest):

- **`Dashboard-Setup-<version>.exe`**: the installer (recommended). It installs to Program Files (UAC prompt), adds a Start menu shortcut and an uninstaller (Windows Settings › Apps). It installs WebView2 if it is missing, offers to install PawnIO with winget, and tells you if Npcap is missing. To update, run the newer installer.

Check the download against the SHA-256 published with the release:

```powershell
Get-FileHash .\Dashboard-Setup-*.exe -Algorithm SHA256
```

```bash
sha256sum Dashboard-Setup-*.exe
```

> [!NOTE]
> **SmartScreen or antivirus warning?** The app is not code-signed, so Windows SmartScreen may warn about an unknown publisher, and an antivirus may flag it by mistake (false positive). Check that the file comes from the [releases](https://github.com/MrAurevo/Dashboard/releases) and that its SHA-256 matches the one published there, then choose "More info" › "Run anyway". If it does not match, do not run it. Never turn off your antivirus for it: when in doubt, build it from source.

Requirements: Windows 10 or 11, 64-bit. Optional, installed separately:

- **WebView2 Runtime** (usually already on Windows 11): `winget install -e --id Microsoft.EdgeWebView2Runtime`
- **PawnIO** driver, for CPU / motherboard temperatures, fans and voltages: `winget install -e --id namazso.PawnIO`. Without it, those sections show "sensors unavailable".
- **Npcap** (https://npcap.com, tick "WinPcap API-compatible Mode"), for the per-connection rates. Without it, the connection list still works.

Releases up to 0.8.5 were first published in [Mr-Aurevo-X/Dashboard-Releases](https://github.com/Mr-Aurevo-X/Dashboard-Releases), now archived. Since 0.9.0 this repository is the only release channel.

## Privacy

Everything runs on your PC. Mr-Aurevo-X runs no server for Dashboard and collects nothing.

- Update check (on by default, can be turned off in the sidebar): one HTTPS request to `api.github.com` at startup. GitHub sees your IP address and the app name and version.
- Connections tab: optional reverse DNS lookups of remote IPs through the resolver Windows uses.
- Local files: `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\` (blocklist, optional paths and key) and `%LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json` (language, update check). Delete them to erase everything.

Full details: [PRIVACY.md](PRIVACY.md).

## Build from source

Requirements: Windows 10 / 11 x64, Python 3.13, and Inno Setup 6.3 or later for the installer.

```bat
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
tools\download_lhm.bat
.venv\Scripts\python -m unittest discover -s tests
Build.cmd
```

`tools\download_lhm.bat` downloads LibreHardwareMonitor 0.9.6 from GitHub and checks the SHA-256 of every DLL against `tools\lhm-hashes.txt`. Dashboard checks them again before loading them: a modified or extra DLL disables the sensors instead of running as administrator.

`Build.cmd` builds `dist\Dashboard\` with PyInstaller in one-folder mode: `Dashboard.exe` and an `_internal` folder with the UI, the `bin\` DLLs and `data\geo`. Nothing is unpacked to `%TEMP%` at startup. `Build.cmd setup` also builds `dist\Dashboard-Setup-<version>.exe`, which installs that folder to Program Files, and the portable `dist\Dashboard.zip` (with `packaging\README.txt`). `Build.cmd` uses `.venv` when it exists; a global Python would bundle unrelated packages. `installer\installer.json` holds the app settings (never change the AppId); `app.iss`, `prereq-webview2.iss` and `Build-Installer.ps1` come from a shared installer kit.

Run from source: `Lancer.bat` (admin) or `Lancer-standard.bat` (standard mode). Step-by-step setup on another PC: [INSTALL.txt](INSTALL.txt).

Country / ASN refresh (optional, overwrites `data\geo`): `tools\download_geo.bat` downloads the latest monthly DB-IP Lite databases; no account or key is needed.

<a href="https://db-ip.com">IP Geolocation by DB-IP</a>: the country and ASN databases are DB-IP Lite, licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Support the project

If Dashboard is useful to you, you can support the author: https://mraurevo.com/#support. Donations are voluntary, not a license fee, and buy no support, update or right; see [TERMS.md](TERMS.md).

## Security

Dashboard runs with administrator rights, so security reports matter. Please report vulnerabilities privately: see [SECURITY.md](SECURITY.md).

## Contributing

Issues are welcome (bugs, ideas); pull requests are not accepted. See [CONTRIBUTING.md](CONTRIBUTING.md).

## Disclaimer

> [!IMPORTANT]
> **Provided as is, without warranty of any kind.** You use it at your own risk. To the extent permitted by law, the author is not liable for any damage or loss of data.
>
> **The only official downloads are the [releases of this repository](https://github.com/MrAurevo/Dashboard/releases).** The author is not responsible for copies, modified versions or downloads offered anywhere else.

## License

Dashboard is free software under the GNU General Public License, version 3 or later: GPL-3.0-or-later, see [LICENSE](LICENSE) and [NOTICE](NOTICE). Third-party components are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md); name and logo in [TRADEMARK.md](TRADEMARK.md).

Versions 0.8.5 and earlier were released under the PolyForm Noncommercial License 1.0.0 and stay under that licence.

Dashboard is provided as is, without warranty of any kind. Hardware readings depend on your hardware, its drivers and the PawnIO driver, and may be missing or wrong.

---

https://mraurevo.com
