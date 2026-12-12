# Privacy policy — Dashboard

Publisher: Mr-Aurevo-X · Product: Dashboard
Copyright (C) 2026 Mr-Aurevo-X

## 1. Collection by the publisher: none
Mr-Aurevo-X runs no server for Dashboard and collects no personal data. No account, no analytics, no crash reports, no usage upload. Rights that assume a file held by the publisher do not apply, because there is none.

## 2. What stays on this PC
Everything runs locally (Python + WebView2). Counters, sensors, the Npcap header capture and the DB-IP lookups (country, ASN) never leave the PC. Capture runs only while the Connections tab is open and nothing from it is stored.

Stored on disk:
- %LOCALAPPDATA%\Mr-Aurevo-X\user-settings.json: language and the update-check box, shared with other Mr-Aurevo-X apps.
- Without administrator rights: %LOCALAPPDATA%\Mr-Aurevo-X\Dashboard holds the imported blocklist (blacklist.txt) and the WebView2 folder (WebView2\).
- As administrator, Dashboard writes nothing in your user folders. It uses %ProgramData%\Mr-Aurevo-X\Dashboard, in folders only administrators can change: Data\<your Windows account ID> holds the imported blocklist and the language and update-check choices made there (they win over user-settings.json, which it still reads); WebView2\<your Windows account ID> is the WebView2 folder. A blocklist imported by an earlier version is copied there once.
The WebView2 folders hold the window engine's working files; it runs in private mode, so no browsing data is kept there.
The window runs WebView2 in private mode: display settings (tab, threshold, fan names, PRIVATE mode) last only until it closes.
To erase everything: uninstall Dashboard, then delete the Dashboard folder in %LOCALAPPDATA%\Mr-Aurevo-X, the Dashboard folder in %ProgramData%\Mr-Aurevo-X (administrator rights needed), and user-settings.json if no other Mr-Aurevo-X app uses it.

## 3. Network connections
- "Check for updates" ticked (default): at startup, one HTTPS request to api.github.com for the latest release of https://github.com/Mr-Aurevo-X/Dashboard. GitHub (Microsoft) receives your IP address and the app name and version. Nothing is downloaded. Unticked: no request.
- Connections tab, host-name option (on by default, can be turned off): reverse DNS lookups of the remote IPs through the DNS server Windows uses.
- Clicks only: the release page (github.com), Discord (discord.com) open in your browser. Crypto donations only copy an address to the clipboard.
- Installer only: if WebView2 is missing, the Microsoft bootstrapper is downloaded from go.microsoft.com; if you leave the PawnIO box ticked, winget downloads PawnIO from its official source; if Npcap is missing and you answer yes, npcap.com opens in your browser.
- Repository scripts, when you run them: tools\download_lhm.bat downloads LibreHardwareMonitor from github.com; tools\download_geo.bat downloads the DB-IP databases from download.db-ip.com. Dashboard itself makes neither call.

## 4. Contact
GitHub: https://github.com/Mr-Aurevo-X/Dashboard (issues)
Discord (optional): https://discord.com/users/406891052516114442
