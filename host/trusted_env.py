# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Clean the environment of a program that runs as administrator, before it loads anything.

Any program of the session can set variables in HKCU\\Environment, without admin rights, and an
elevated process inherits them. Several make a library load a DLL chosen by the variable: .NET
(COR_PROFILER_PATH), pythonnet, OpenSSL (OPENSSL_CONF), pynvml (WINDIR), WebView2.

Call apply() at the very top of the host, before `import webview` and before anything that
imports hashlib, secrets or ssl: OpenSSL reads OPENSSL_CONF once, when hashlib is loaded.
For the same reason this module imports nothing but ctypes and os.
"""
from __future__ import annotations

import ctypes
import os

# Compared in upper case. Prefixes, because each family has many names.
_DROPPED_PREFIXES = (
    "COR_", "CORECLR_", "COMPLUS_", "DOTNET_", "APPDOMAIN_MANAGER_", "PYTHONNET_",
    "OPENSSL_", "SSL_CERT_", "PYWEBVIEW_", "WEBVIEW2_",
)
_DROPPED_NAMES = frozenset({"SSLKEYLOGFILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE", "DEVPATH"})

# Variable -> known folder, asked from Windows.
_FOLDERS = {
    "ProgramFiles": "{905E63B6-C1BF-494E-B29C-65B732D3D21A}",
    "ProgramW6432": "{6D809377-6AF0-444B-8957-A3773F02200E}",
    "ProgramFiles(x86)": "{7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E}",
    "CommonProgramFiles": "{F7F1ED05-9F6D-47A2-AAAE-29D317C6F066}",
    "CommonProgramW6432": "{6365D5A7-0F0D-45E5-87F6-0DA56B6A4F7D}",
    "CommonProgramFiles(x86)": "{DE974D24-D9C6-4D3E-BF91-F4455120B917}",
    "ProgramData": "{62AB5D82-FDC1-4DC3-A9DD-070D1D495D97}",
    "ALLUSERSPROFILE": "{62AB5D82-FDC1-4DC3-A9DD-070D1D495D97}",
}

_user_path: str | None = None


def _windows_dir() -> str:
    buf = ctypes.create_unicode_buffer(260)
    # The "system" call: GetWindowsDirectoryW can return a per-user folder on a terminal server.
    n = ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf, 260)
    return buf.value if 0 < n < 260 else r"C:\Windows"


def _known_folder(folder_id: str) -> str | None:
    guid = (ctypes.c_byte * 16)()
    if ctypes.windll.ole32.CLSIDFromString(ctypes.c_wchar_p(folder_id), ctypes.byref(guid)) != 0:
        return None
    out = ctypes.c_void_p()
    try:
        # No token given: the folders above are the machine's, not the user's.
        if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0:
            return None
        return ctypes.wstring_at(out.value) if out.value else None
    finally:
        ctypes.windll.ole32.CoTaskMemFree(out)


def _is_under(path: str, roots: list[str]) -> bool:
    if not os.path.isabs(path):
        return False
    full = os.path.normcase(os.path.normpath(path))
    return any(full.startswith(os.path.normcase(os.path.normpath(r)) + os.sep) for r in roots)


def apply(environ=None) -> list[str]:
    """Clean the environment of this process and of its children; return the names removed.

    - variables that make a library load code or trust another certificate: removed;
    - Windows, Program Files and ProgramData folders: asked from Windows again;
    - PSModulePath: the modules of Windows only (PowerShell adds the ones of Program Files);
    - PATH: the Windows folders first, then only what sits in Program Files.
    """
    global _user_path
    env = os.environ if environ is None else environ
    dropped = [n for n in list(env) if n.upper().startswith(_DROPPED_PREFIXES) or n.upper() in _DROPPED_NAMES]
    for name in dropped:
        del env[name]

    windir = _windows_dir()
    sys32 = os.path.join(windir, "System32")
    powershell = os.path.join(sys32, "WindowsPowerShell", "v1.0")
    env["SystemRoot"] = windir
    env["windir"] = windir
    env["SystemDrive"] = os.path.splitdrive(windir)[0]
    env["ComSpec"] = os.path.join(sys32, "cmd.exe")
    env["PSModulePath"] = os.path.join(powershell, "Modules")
    for name, folder_id in _FOLDERS.items():
        folder = _known_folder(folder_id)
        if folder:
            env[name] = folder

    path = env.get("PATH", "")
    if environ is None and _user_path is None:
        _user_path = path
    first = [sys32, windir, os.path.join(sys32, "Wbem"), powershell, os.path.join(sys32, "OpenSSH")]
    roots = [env[n] for n in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)") if env.get(n)]
    seen = {os.path.normcase(p) for p in first}
    rest = []
    for entry in path.split(os.pathsep):
        entry = entry.strip().strip('"').rstrip("\\")
        if entry and os.path.normcase(entry) not in seen and _is_under(entry, roots):
            seen.add(os.path.normcase(entry))
            rest.append(entry)
    env["PATH"] = os.pathsep.join(first + rest)
    return dropped


def user_path() -> str:
    """PATH as the process received it: only to find a program that is started WITHOUT admin rights."""
    return os.environ.get("PATH", "") if _user_path is None else _user_path
