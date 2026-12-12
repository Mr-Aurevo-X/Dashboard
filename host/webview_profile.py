# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""Where WebView2 keeps its profile (user data folder).

WebView2 drops the admin rights of an elevated host for its own processes
(it "de-elevates" on launch), so the folder must stay writable by the user,
even when Dashboard runs as administrator. In the program folder it cannot
write ("cannot read or write to its data directory").

An elevated Dashboard must never create, write or delete anything in a folder
that programs without admin rights can change: a junction placed there would
turn that into an admin write elsewhere. So:
- not elevated: %LOCALAPPDATA%\\Mr-Aurevo-X\\Dashboard\\WebView2;
- elevated: %ProgramData%\\Mr-Aurevo-X\\Dashboard\\WebView2\\<user SID>. The
  folders on the way are created by Dashboard with rights that only SYSTEM and
  administrators can change, and are refused if one of them is a link or is
  owned by anyone else. Only the last folder lets the user (for WebView2)
  write inside it; the user cannot delete, rename or re-permission it.
  Dashboard itself never writes inside it.
Never %TEMP%.
"""

from __future__ import annotations

import ctypes
import os
import uuid
from ctypes import wintypes
from pathlib import Path

SYSTEM_SID = "S-1-5-18"
ADMINS_SID = "S-1-5-32-544"
TRUSTED_OWNERS = frozenset({SYSTEM_SID, ADMINS_SID})

# SYSTEM and administrators: full control. Users: read and list only.
PARENT_SDDL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)"
# On the folder itself the user may list, add and delete what is inside
# (0x1201ff: no DELETE, WRITE_DAC or WRITE_OWNER); inside it, modify (0x1301bf).
LEAF_SDDL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;;0x1201ff;;;{sid})(A;OICIIO;0x1301bf;;;{sid})"

_FOLDERID_PROGRAM_DATA = uuid.UUID("62AB5D82-FDC1-4DC3-A9DD-070D1D495D97")
_INVALID_ATTRIBUTES = 0xFFFFFFFF
_DIRECTORY = 0x10
_REPARSE_POINT = 0x400
_ERROR_ALREADY_EXISTS = 183
_SE_FILE_OBJECT = 1
_OWNER_SECURITY_INFORMATION = 1
_DACL_SECURITY_INFORMATION = 4
_TOKEN_QUERY = 0x8
_TOKEN_USER = 1


class ProfileFolderError(Exception):
    """The WebView2 profile folder cannot be used safely."""


class _GUID(ctypes.Structure):
    _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class _SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p),
                ("bInheritHandle", wintypes.BOOL)]


def _kernel32():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.LocalFree.argtypes = [ctypes.c_void_p]
    k.LocalFree.restype = ctypes.c_void_p
    k.GetFileAttributesW.argtypes = [wintypes.LPCWSTR]
    k.GetFileAttributesW.restype = wintypes.DWORD
    k.CreateDirectoryW.argtypes = [wintypes.LPCWSTR, ctypes.c_void_p]
    k.CreateDirectoryW.restype = wintypes.BOOL
    k.GetCurrentProcess.restype = wintypes.HANDLE
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    return k


def _advapi32():
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p]
    a.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    a.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
        ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_void_p, ctypes.POINTER(ctypes.c_void_p)]
    a.GetNamedSecurityInfoW.restype = wintypes.DWORD
    a.ConvertSecurityDescriptorToStringSecurityDescriptorW.argtypes = [
        ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(wintypes.LPWSTR), ctypes.c_void_p]
    a.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    a.GetTokenInformation.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD,
                                      ctypes.POINTER(wintypes.DWORD)]
    return a


def program_data() -> Path:
    """%ProgramData% from the Windows API: the environment variable can be set by the user."""
    shell32 = ctypes.WinDLL("shell32", use_last_error=True)
    ole32 = ctypes.WinDLL("ole32")
    shell32.SHGetKnownFolderPath.argtypes = [ctypes.POINTER(_GUID), wintypes.DWORD, wintypes.HANDLE,
                                             ctypes.POINTER(ctypes.c_wchar_p)]
    shell32.SHGetKnownFolderPath.restype = ctypes.c_long
    ole32.CoTaskMemFree.argtypes = [ctypes.c_void_p]
    raw = _FOLDERID_PROGRAM_DATA.bytes_le
    guid = _GUID.from_buffer_copy(raw)
    out = ctypes.c_wchar_p()
    if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(out)) != 0 or not out.value:
        raise ProfileFolderError("ProgramData folder not found")
    try:
        return Path(out.value)
    finally:
        ole32.CoTaskMemFree(ctypes.cast(out, ctypes.c_void_p))


def _sid_string(psid: ctypes.c_void_p) -> str:
    text = wintypes.LPWSTR()
    if not _advapi32().ConvertSidToStringSidW(psid, ctypes.byref(text)):
        raise ProfileFolderError("SID unreadable")
    try:
        return text.value
    finally:
        _kernel32().LocalFree(ctypes.cast(text, ctypes.c_void_p))


def current_user_sid() -> str:
    k, a = _kernel32(), _advapi32()
    token = wintypes.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)):
        raise ProfileFolderError("process token unreadable")
    try:
        size = wintypes.DWORD()
        a.GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not a.GetTokenInformation(token, _TOKEN_USER, buf, size, ctypes.byref(size)):
            raise ProfileFolderError("process user unreadable")
        return _sid_string(ctypes.c_void_p.from_buffer(buf).value)
    finally:
        k.CloseHandle(token)


def owner_sid(path: Path) -> str:
    a, k = _advapi32(), _kernel32()
    owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
    err = a.GetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, _OWNER_SECURITY_INFORMATION,
                                  ctypes.byref(owner), None, None, None, ctypes.byref(sd))
    if err != 0:
        raise ProfileFolderError(f"owner unreadable: {path}")
    try:
        return _sid_string(owner)
    finally:
        k.LocalFree(sd)


def dacl_sddl(path: Path) -> str:
    a, k = _advapi32(), _kernel32()
    sd = ctypes.c_void_p()
    if a.GetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, _DACL_SECURITY_INFORMATION,
                               None, None, None, None, ctypes.byref(sd)) != 0:
        raise ProfileFolderError(f"rights unreadable: {path}")
    text = wintypes.LPWSTR()
    try:
        if not a.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                sd, 1, _DACL_SECURITY_INFORMATION, ctypes.byref(text), None):
            raise ProfileFolderError(f"rights unreadable: {path}")
        return text.value
    finally:
        if text:
            k.LocalFree(ctypes.cast(text, ctypes.c_void_p))
        k.LocalFree(sd)


def _create_dir(path: Path, sddl: str) -> None:
    """Create one folder with its rights already set (no window without them)."""
    a, k = _advapi32(), _kernel32()
    sd = ctypes.c_void_p()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd), None):
        raise ProfileFolderError("bad security descriptor")
    try:
        sa = _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), sd, False)
        if not k.CreateDirectoryW(str(path), ctypes.byref(sa)):
            err = ctypes.get_last_error()
            if err != _ERROR_ALREADY_EXISTS:
                raise ProfileFolderError(f"cannot create {path} (error {err})")
    finally:
        k.LocalFree(sd)


def _protected_dir(path: Path, sddl: str, trusted: frozenset[str]) -> None:
    """Create path if missing, then check it is a plain folder owned by a trusted SID."""
    k = _kernel32()
    if k.GetFileAttributesW(str(path)) == _INVALID_ATTRIBUTES:
        _create_dir(path, sddl)
    attrs = k.GetFileAttributesW(str(path))
    if attrs == _INVALID_ATTRIBUTES or not attrs & _DIRECTORY:
        raise ProfileFolderError(f"not a folder: {path}")
    if attrs & _REPARSE_POINT:
        raise ProfileFolderError(f"link refused: {path}")
    if owner_sid(path) not in trusted:
        raise ProfileFolderError(f"folder not owned by administrators: {path}")


def elevated_profile_dir(base: Path | None = None, user_sid: str | None = None,
                         trusted: frozenset[str] = TRUSTED_OWNERS, parent_sddl: str = PARENT_SDDL) -> Path:
    """Profile folder for an elevated Dashboard (see the module docstring)."""
    base = program_data() if base is None else base
    sid = current_user_sid() if user_sid is None else user_sid
    if not sid.startswith("S-1-") or not all(p.isdigit() for p in sid[4:].split("-")):
        raise ProfileFolderError("unexpected user SID")
    folder = base
    for part in ("Mr-Aurevo-X", "Dashboard", "WebView2"):
        folder = folder / part
        _protected_dir(folder, parent_sddl, trusted)
    leaf = folder / sid
    _protected_dir(leaf, LEAF_SDDL.format(sid=sid), trusted)
    return leaf


def user_profile_dir(local_appdata: Path | None = None) -> Path:
    """Profile folder for a Dashboard running without admin rights."""
    if local_appdata is None:
        local_appdata = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))
    folder = local_appdata / "Mr-Aurevo-X" / "Dashboard" / "WebView2"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise ProfileFolderError(f"cannot create {folder} ({exc.strerror})") from None
    return folder
