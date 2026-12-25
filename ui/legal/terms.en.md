# Terms of use — Dashboard

Publisher: Mr-Aurevo-X
Product: Dashboard
Copyright (C) 2026 Mr-Aurevo-X

## 1. License

Dashboard is free software under the GNU General Public License v3.0 or later (`LICENSE`). You may use, study, change and share it under that license. These terms describe how the official builds work; they add no restriction to the GPL.

Source code and official builds: https://github.com/Mr-Aurevo-X/Dashboard (installer `Dashboard-Setup-<version>.exe`; a portable copy can be built from the source code).

Versions published before 0.9.0 stay under the PolyForm Noncommercial License 1.0.0 they were released with.

## 2. No warranty

THE SOFTWARE IS PROVIDED AS IS, WITHOUT WARRANTY OF ANY KIND (GPL sections 15 and 16).

Dashboard reads hardware sensors through LibreHardwareMonitor and the PawnIO kernel driver, and some readings need administrator rights. Temperatures, fans, voltages and counters depend on your hardware, its drivers and that driver: they can be missing or wrong. A missing sensor is a missing reading, not a promised value. You install the driver and run the program at your own risk. Dashboard never changes fan speeds or clocks.

## 3. No updates guaranteed

The publisher has no obligation to ship future versions, fixes or maintenance. Dashboard never downloads or installs anything by itself. If the option is on, it says at startup that a newer GitHub release exists and links to its page. You install a newer build yourself.

## 4. Local actions

Ending a process or closing a TCP connection takes a second click. Those actions stay on this computer. Administrator mode is used for some readings and for those actions when Windows requires it. Standard mode starts without elevation: readings that need it are absent, never invented.

Official builds are not Authenticode-signed. Windows SmartScreen may warn about them. That is a reputation warning, not an antivirus verdict.

## 5. Optional support

Discord and crypto donations are voluntary. A donation is not a license fee: it buys no support, no update and no right. Crypto transactions cannot be reversed, so there is no refund. Check the address and the network before you send anything.

## 6. Contributions

Issues (bugs, ideas) are welcome on GitHub. Pull requests are not accepted. Security issues: private report, see `SECURITY.md`.

## 7. Governing law

Belgian law, subject to the mandatory rules of your country. Nothing in these terms limits the rights the GPL gives you.
