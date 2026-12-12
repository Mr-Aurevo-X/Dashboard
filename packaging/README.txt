Dashboard - Mr-Aurevo-X
=======================

Windows 10 or 11, 64-bit. Easiest: Dashboard-Setup-<version>.exe (installer,
handles WebView2 and PawnIO, installs to Program Files). Zip version: extract
the whole Dashboard folder, install the prerequisites below, run Dashboard.exe
and accept the admin prompt (UAC). Keep the _internal folder next to
Dashboard.exe.

Security: prefer the installer. Dashboard runs as administrator, and the
folder where you extract this zip can usually be changed by any program of
your session, which could then act with those rights. Program Files cannot.

Prerequisites (PowerShell)
--------------------------

WebView2 (usually already on Windows 11):

    winget install -e --id Microsoft.EdgeWebView2Runtime

PawnIO (temperatures, fans, voltages):

    winget install -e --id namazso.PawnIO

Npcap (per-connection rates on the Connections tab). Not on winget.
Download, run, tick "WinPcap API-compatible Mode":

    curl.exe -L -o "$env:TEMP\npcap-1.90.exe" https://npcap.com/dist/npcap-1.90.exe
    Start-Process "$env:TEMP\npcap-1.90.exe"

Without PawnIO: "sensors unavailable" (fans, CPU / motherboard temperatures).
Without Npcap: the connection list works, the rates stay empty.
Without UAC: no SATA temperatures, no SMART health, no motherboard fans.
To start without the prompt: Dashboard.exe --standard (STANDARD badge).
NVIDIA: NVML gauges. AMD / Intel: LibreHardwareMonitor (PawnIO). A missing
counter is greyed out. Several GPUs: selector under the title.
The Battery tab appears only on laptops.

Not needed: HWiNFO, Afterburner.

Source code, help and releases: https://github.com/Mr-Aurevo-X/Dashboard

License: GNU GPL v3.0 or later (LICENSE). Provided as is, without warranty:
readings depend on your hardware and the PawnIO driver.
Third-party licenses: THIRD_PARTY_NOTICES.md. Notice: NOTICE.

IP Geolocation by DB-IP (https://db-ip.com): country and ASN data, CC BY 4.0.
