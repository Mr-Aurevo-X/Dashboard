# Third-party notices — Dashboard

Dashboard is free software under the GNU General Public License v3.0 or later
(see `LICENSE`). The components below ship with it, or are downloaded by the
scripts of this repository. Each one keeps its own license; this file does not
relicense any of them.

## 1. Hardware sensor libraries (`bin\`, bundled in `Dashboard.exe`)

Downloaded by `tools\download_lhm.bat` from the official LibreHardwareMonitor
v0.9.6 archive. The SHA-256 of every DLL is pinned in `tools\lhm-hashes.txt`
and checked again by Dashboard before it loads them.

| Component | License | Source |
|---|---|---|
| LibreHardwareMonitorLib 0.9.6 | MPL-2.0 | https://github.com/LibreHardwareMonitor/LibreHardwareMonitor/releases/tag/v0.9.6 |
| RAMSPDToolkit-NDD | MPL-2.0 | https://github.com/Blacktempel/RAMSPDToolkit |
| DiskInfoToolkit | MPL-2.0 | https://github.com/Blacktempel/DiskInfoToolkit |
| BlackSharp.Core | MPL-2.0 | https://github.com/Blacktempel/BlackSharp |
| HidSharp | Apache-2.0 | https://github.com/IntergatedCircuits/HidSharp |
| PawnIO modules embedded in LibreHardwareMonitorLib (`PawnIo.*.bin`) | LGPL-2.1 | https://github.com/namazso/PawnIO.Modules |
| System.Buffers, System.CodeDom, System.Collections.Immutable, System.Formats.Nrbf, System.IO.Pipelines, System.Memory, System.Numerics.Vectors, System.Reflection.Metadata, System.Resources.Extensions, System.Runtime.CompilerServices.Unsafe, System.Security.AccessControl, System.Security.Principal.Windows, System.Text.Encodings.Web, System.Text.Json, System.Threading.AccessControl, System.Threading.Tasks.Extensions, Microsoft.Bcl.AsyncInterfaces, Microsoft.Bcl.HashCode | MIT (.NET Foundation and Contributors) | https://github.com/dotnet/runtime, https://github.com/dotnet/maintenance-packages |

These files are distributed unmodified, in executable form. Their source code
is available at the addresses above (MPL-2.0 section 3.2; LGPL-2.1 section 6).
MPL-2.0 text: https://www.mozilla.org/MPL/2.0/ · Apache-2.0 text:
https://www.apache.org/licenses/LICENSE-2.0 · LGPL-2.1 text:
https://www.gnu.org/licenses/old-licenses/lgpl-2.1.html

"NDD" is the RAMSPDToolkit build that ships no kernel driver. Dashboard talks
to hardware only through the **PawnIO** driver, installed separately. The old
WinRing0 driver (CVE-2020-14979) is neither shipped nor loaded.

## 2. Python runtime and packages (bundled in `Dashboard.exe` by PyInstaller)

| Component | License | Copyright / source |
|---|---|---|
| Python 3.13 | PSF-2.0 | Python Software Foundation · https://www.python.org |
| pywebview | BSD-3-Clause | Copyright (c) 2014-2017, Roman Sirokov · https://github.com/r0x0r/pywebview |
| pythonnet | MIT | Copyright (c) 2006-2021 the contributors of the Python.NET project · https://github.com/pythonnet/pythonnet |
| clr_loader | MIT | Copyright (c) 2019-2026 Benedikt Reinartz · https://github.com/pythonnet/clr-loader |
| cffi | MIT-0 | https://github.com/python-cffi/cffi |
| pycparser | BSD-3-Clause | Copyright (c) 2008-2022, Eli Bendersky · https://github.com/eliben/pycparser |
| bottle | MIT | Copyright (c) 2009-2024, Marcel Hellkamp · https://github.com/bottlepy/bottle |
| proxy_tools | MIT | https://github.com/jtushman/proxy_tools |
| typing_extensions | PSF-2.0 | https://github.com/python/typing_extensions |
| packaging | Apache-2.0 OR BSD-2-Clause (used here under BSD-2-Clause) | Copyright (c) Donald Stufft and individual contributors · https://github.com/pypa/packaging |
| setuptools (pkg_resources, pulled in by the build) | MIT | The setuptools contributors · https://github.com/pypa/setuptools |
| PyInstaller bootloader | GPL-2.0-or-later with the bootloader exception | Copyright (c) 2010-2023, PyInstaller Development Team · https://github.com/pyinstaller/pyinstaller |

The PyInstaller exception allows the compiled bootloader to be combined with
other programs and distributed without restriction coming from it. PyInstaller
run-time hooks are under Apache-2.0.

### BSD-3-Clause (pywebview, pycparser)

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

* Redistributions of source code must retain the above copyright notice, this
  list of conditions and the following disclaimer.
* Redistributions in binary form must reproduce the above copyright notice,
  this list of conditions and the following disclaimer in the documentation
  and/or other materials provided with the distribution.
* Neither the name of the copyright holder nor the names of its contributors
  may be used to endorse or promote products derived from this software
  without specific prior written permission.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS"
AND ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE
IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

### BSD-2-Clause (packaging)

Copyright (c) Donald Stufft and individual contributors.
All rights reserved.

Redistribution and use in source and binary forms, with or without
modification, are permitted provided that the following conditions are met:

    1. Redistributions of source code must retain the above copyright notice,
       this list of conditions and the following disclaimer.

    2. Redistributions in binary form must reproduce the above copyright
       notice, this list of conditions and the following disclaimer in the
       documentation and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE
FOR ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL
DAMAGES (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR
SERVICES; LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER
CAUSED AND ON ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY,
OR TORT (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE
OF THIS SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

### MIT (pythonnet, clr_loader, bottle, proxy_tools, setuptools, .NET assemblies)

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## 3. Fonts (`ui\fonts`) — SIL Open Font License 1.1

Full text with the copyright lines: `ui/fonts/OFL.txt` · https://openfontlicense.org

- **Outfit** — Copyright 2021 The Outfit Project Authors (https://github.com/Outfitio/Outfit-Fonts) — `ui/fonts/outfit-latin-*-normal.woff2`
- **JetBrains Mono** — Copyright 2020 The JetBrains Mono Project Authors (https://github.com/JetBrains/JetBrainsMono) — `ui/fonts/jetbrains-mono-latin-*-normal.woff2`

The woff2 files are a Latin subset (a modified version in the OFL sense:
subset and format). The upstream headers declare no Reserved Font Name.

## 4. IP geolocation data (`data\geo`, bundled in `Dashboard.exe`)

[IP Geolocation by DB-IP](https://db-ip.com).

- Files: `data\geo\dbip-country-lite.mmdb` and `data\geo\dbip-asn-lite.mmdb`
  (DB-IP Lite Country and ASN, monthly edition 2026-12, unmodified; renamed
  without the month).
- License: Creative Commons Attribution 4.0 International (CC BY 4.0),
  https://creativecommons.org/licenses/by/4.0/. The data is not covered by
  the GPL.
- Source: https://db-ip.com/db/lite.php. `tools\download_geo.bat` replaces
  them with the latest monthly edition.
- DB-IP states that part of its data comes from GeoNames (https://www.geonames.org,
  CC BY 3.0).
- The data is provided by DB-IP without warranty; country and operator may be wrong.

## 5. Installed separately, not included

- **Microsoft Edge WebView2 Runtime** (Microsoft). The installer may download
  the official bootstrapper from Microsoft when it is missing.
- **PawnIO** driver (https://pawnio.eu, GPL-2.0, signed by its author). The
  installer may run `winget install namazso.PawnIO` if you leave that box
  ticked. Dashboard never bundles it.
- **Npcap** (https://npcap.com), for the per-connection rates of the
  Connections tab. Its license does not allow redistribution: install it
  yourself.

Their licenses are those of their publishers.
