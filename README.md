# Dashboard — Mr-Aurevo-X

[![License: PolyForm Noncommercial 1.0.0](https://img.shields.io/badge/license-PolyForm%20Noncommercial%201.0.0-blue)](LICENSE)

Lightweight system dashboard for Windows (CPU, GPU, RAM, fans, storage, battery, network, connections), **Void Glow** theme. 100 % local, no telemetry.

This is the source repository (development). End users install Dashboard from the public release channel: **[Mr-Aurevo-X/Dashboard-Releases](https://github.com/Mr-Aurevo-X/Dashboard-Releases)** (installer `Dashboard-Setup-<version>.exe` or portable `Dashboard.zip`, with the prerequisites explained in its README).

## Features

### CPU tab

- Gauges for usage (kernel share), frequency and temperature (Tctl/Tdie + CCD on AMD, package on Intel), 60 s history (load and temperature), peak / average.
- Grid per physical core → logical threads (load, frequency, per-core temperature when the CPU exposes it — Ryzen only has Tctl/CCD), P / E cores on hybrid CPUs.
- Processes, threads, handles, context switches, interrupts, system calls, package power, core voltage.
- Specifications: model, socket, base / max frequency, L1–L3 caches, instruction sets, motherboard, BIOS.
- Top 12 processes by CPU (memory, threads, handles).

### RAM tab

- Used and committed memory gauges, 60 s history.
- Physical breakdown: in use / modified / standby / free / hardware reserved.
- Available, cache, paged / non-paged pools, memory compression, pages/s, page faults/s.
- Modules (SMBIOS): slot, capacity, DDR type, speed, vendor, part number, ranks, voltage. Warning when the XMP / DOCP / EXPO profile looks disabled.
- Page files (size, usage, peak) and top 12 processes by private memory.
- Module temperature when they have a sensor (SPD TS); otherwise "no sensor" (most consumer DDR4).

### GPU tab

- Gauges for usage, temperature (+ hotspot), VRAM and power (or frequency when the card does not measure its power), 60 s history.
- Memory clock, memory controller, fan (RPM + %), voltage, memory temperature, PCIe throughput ↓ / ↑, video encoder / decoder, energy used since launch (when the driver exposes it).
- Engines (3D, copy, video encode / decode), active clock limiters (power, thermal, idle…) explained.
- Specifications: VRAM, driver, VBIOS, PCIe link, max clocks, power limit, thermal thresholds.
- Processes using the GPU (load + dedicated VRAM).
- NVIDIA via NVML (driver `nvml.dll`), completed by LibreHardwareMonitor when NVML lacks a counter (hotspot, voltage, fan RPM, PCIe throughput). AMD and Intel via LibreHardwareMonitor (temperature, load, power, fan, clocks, memory when the card exposes them). A missing counter is greyed out, not an error.
- Several GPUs (iGPU + discrete card): selector under the title. The discrete card comes first.
- Engines and processes via Windows performance counters, matched to the selected card when DXGI provides its identifier.
- Standard mode (`Lancer-standard.bat`): NVML and the Windows counters stay available. If LibreHardwareMonitor reads nothing without admin rights, the missing gauges are greyed out and a banner points to `Lancer.bat`.

### Fans tab

- One gauge per fan (RPM, auto scale from the PWM command), command in %, session peak, 60 s history.
- Motherboard fans (Super I/O chip) and graphics card fans (0 dB mode shown). Empty headers hidden (option to show them).
- Renamable fans (double-click or ✎, saved locally).
- Every temperature sensor (CPU, GPU, motherboard) with its 60 s history, and voltages (+12 V, +5 V, 3.3 V, CMOS battery…) with the deviation from nominal. Unreliable generic sensors (PCH, VRM MOS, PCIe x1 on NCT6687D) are greyed out.
- **Read-only**: Dashboard never changes fan speeds.

### Storage tab

- One gauge per volume (internal, removable, network, optical) + total gauge.
- Adaptive: a volume plugged in / removed appears or disappears automatically (notification).
- Thresholds: blue < 75 %, amber ≥ 75 %, red ≥ 90 %.
- Runs as administrator (UAC) to read the SMART temperature of SATA disks; NVMe too. USB enclosures usually do not pass it through. If UAC is refused, or with `Lancer-standard.bat` / `Dashboard.exe --standard`, the app starts without elevation: a **STANDARD** badge shows, and the reads that need admin rights (SATA temperature, motherboard fans, closing a connection) are missing or fail cleanly. `Lancer.bat` stays the administrator mode.
- Live read / write rate per volume (PDH counters, refreshed every second); the ring pulses during activity.
- Bus (NVMe / SATA / USB) and disk model.
- Click a card to open the drive in Explorer.
- SMART health: Good / Warning / Critical badge, remaining life and data written (SSD), power-on hours, reallocated and pending sectors (HDD). NVMe through the SMART log, SATA through SMART READ, USB when the enclosure passes the command. Admin read.

### Battery tab

- Shown only when a battery is present (laptops).
- Charge and health gauges (current capacity / design capacity), 60 s charge history.
- Power, remaining time, voltage, cycles, chemistry.

### Network tab

- Per adapter: receive / send gauges (log scale up to the link speed), peak, 60 s curve.
- Totals received / sent (since the adapter started), link speed, IPv4, IPv6, MAC, type (Ethernet / Wi-Fi).
- Sidebar: total rate, session volume, MB/s or Mb/s unit, option to include virtual adapters (VPN, Hyper-V…).
- Adaptive: adapter added, connected or disconnected → notification.

### Connections tab (K-9 mechanics)

- Active TCP/UDP connections per program (Windows TCP/UDP tables) and per-connection rate through **Npcap** capture (headers only, nothing stored). Capture starts when the tab opens and stops when you leave it or hide the window. Without Npcap: the list works, rates are missing.
- Country and operator (ASN) from the bundled **GeoLite2** databases (`data/geo`, included in the exe). Without them, the tab still works with empty country and ASN. Services recognised by port, host names by reverse DNS (can be turned off).
- Top programs / countries / services, filterable table (TCP / UDP, search).
- Alerts: IP on the blacklist, new network program, program above a threshold (MB/s, 0 = off).
- Importable blacklist (`.txt`, one IP per line, `#` = comment), stored in `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\blacklist.txt`.
- "Open K-9" button when `k9.exe` is found. Path: `K9_EXE` environment variable, or one line in `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\k9.path` (`#` = comment). Otherwise the button stays hidden.

### BlackBox card (sidebar)

- When the **BlackBox** flight recorder is present: recording or not, last incident and report count, last recorded temperatures.
- Read-only access to two small files written by BlackBox: `%ProgramData%\BlackBox\etat.json` (its service, every 10 s) and `%LOCALAPPDATA%\Mr-Aurevo-X\blackbox.json` (where the app lives). Its database is never opened and nothing is sent to BlackBox.
- "Open BlackBox" starts `BlackBox.exe` without Dashboard's admin rights. Without BlackBox, the card says so and the button stays disabled.

### General

- No telemetry. The FR | EN selector is in the sidebar (and in About): it switches the whole interface and saves the language shared by the Mr-Aurevo-X apps.
- At startup, if "Check for updates" is ticked, Dashboard reads the latest GitHub release (`Mr-Aurevo-X/Dashboard-Releases`) and shows a banner when a newer version exists. Nothing is downloaded. The checkbox is shared with the other apps (`user-settings.json`).
- Reverse DNS on the Connections tab, when enabled, queries the system resolver.
- **PRIVATE** mode (sidebar, `Ctrl+Shift+H`): hides IP, MAC and host names on every tab.
- Python dependencies: `pywebview` and `pythonnet`; everything else goes through ctypes (kernel32, ntdll, pdh, iphlpapi, wpcap, nvml).
- Hardware sensors (CPU / motherboard temperatures, fans, voltages): **LibreHardwareMonitorLib 0.9.6** (MPL-2.0) loaded through pythonnet from `bin/`; the signed **PawnIO** driver is required. Get the DLLs with `tools\download_lhm.bat` (SHA-256 of every DLL, checked on every run, even when `bin\` exists). Dashboard checks these hashes again before loading the library: a modified or extra DLL in `bin\` disables the sensors instead of running as administrator. Without them, those sections show "sensors unavailable".
- `Dashboard.exe` only uses the UI (`ui\`) and DLLs (`bin\`) it carries: folders placed next to the exe are ignored (since v0.8.3). Web links (release, support) open in the browser without admin rights.

## Windows installer

`Dashboard-Setup-<version>.exe` installs to `Program Files` (UAC), adds a Start menu shortcut and an uninstaller, and closes a running Dashboard before an update. Prerequisites:

- **WebView2**: detected; if missing, the official Microsoft bootstrapper is downloaded and run.
- **PawnIO**: detected; if missing, a ticked checkbox runs `winget install namazso.PawnIO` (official package; nothing is bundled, because PawnIO's signed setup has no redistribution grant). Without winget, a message points to <https://pawnio.eu>. Never installed in silent mode.
- **Npcap**: cannot be redistributed (license). Only detected; if missing, a message explains that only the Connections tab rates depend on it and offers to open <https://npcap.com>.

## Development

```bat
pip install -r requirements.txt
tools\download_lhm.bat
Lancer.bat
```

`Lancer.bat` starts `Dashboard.exe` only when it is at least as new as the `host\` and `ui\` sources. A newer Python, HTML, JS or CSS file starts the interpreter instead. Without Python, the exe is the fallback.

Standard mode (no UAC): `Lancer-standard.bat`, or `Dashboard.exe --standard`. Same exe / Python choice.

Tests:

```bat
python -m unittest discover -s tests
```

GeoLite2 refresh (optional, overwrites `data\geo`): `tools\download_geo.bat`. MaxMind key: `MAXMIND_LICENSE_KEY`, or `tools\maxmind.key` / `%LOCALAPPDATA%\Mr-Aurevo-X\Dashboard\maxmind.key` (never committed). Optional account ID: `MAXMIND_ACCOUNT_ID` (the key then stays out of the URL).

Step-by-step setup on another PC (prerequisites, Python, launchers): `INSTALL.txt`.

## Build

```bat
tools\download_lhm.bat
Build.cmd
```

→ `Dashboard.exe` (PyInstaller, windowed). The `data` folder (GeoLite2 databases included) is bundled. `LICENSE` and `NOTICE` are copied to `dist\`. To bundle a newer copy of the databases, run `tools\download_geo.bat` before `Build.cmd`.

Installer: `Build.cmd setup` also builds `dist\Dashboard-Setup-<version>.exe` (Inno Setup 6.3 or later, shared installer kit). App settings: `installer\installer.json` (the AppId is permanent: never change it) and `installer\dashboard-prereqs.iss` (PawnIO, Npcap). `app.iss`, `prereq-webview2.iss` and `Build-Installer.ps1` are synced from the shared kit: do not edit them here.

Silent test (elevated): `dist\Dashboard-Setup-<version>.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART /DIR="C:\Temp\Dashboard-test" /LOG="C:\Temp\Dashboard-setup.log"`, then `C:\Temp\Dashboard-test\unins000.exe /VERYSILENT`.

This product includes GeoLite Data created by MaxMind, available from <https://www.maxmind.com>.

## License

Dashboard is licensed under the [PolyForm Noncommercial License 1.0.0](LICENSE).
See [LICENSE](LICENSE), [NOTICE](NOTICE) (required notice and third-party credits) and [TRADEMARK.md](https://github.com/Mr-Aurevo-X/Dashboard-Releases/blob/main/TRADEMARK.md).
