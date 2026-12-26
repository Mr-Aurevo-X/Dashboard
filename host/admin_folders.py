# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""Folders an elevated Dashboard may write to, and the WebView2 profile folder.

Rule: an elevated Dashboard never creates, writes, replaces or deletes anything
in a folder that programs without admin rights can change (%LOCALAPPDATA%,
%TEMP%...): a junction placed there would turn that into an admin write
elsewhere. Elevated, its own files (imported blocklist, its settings) go to
%ProgramData%\\Mr-Aurevo-X\\Dashboard\\Data\\<user SID>, which only SYSTEM and
administrators can change; the user can read it.

WebView2 profile (user data folder):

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
import secrets
import uuid
from ctypes import wintypes
from pathlib import Path

import test_build

# Name of the data folder; the "(Test)" variant has its own.
APP_NAME = test_build.label("Dashboard")
SYSTEM_SID = "S-1-5-18"
ADMINS_SID = "S-1-5-32-544"
TRUSTED_OWNERS = frozenset({SYSTEM_SID, ADMINS_SID})

# SYSTEM and administrators: full control. Users: read and list only.
PARENT_SDDL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)"
# On the folder itself the user may list, add and delete what is inside
# (0x1201ff: no DELETE, WRITE_DAC or WRITE_OWNER); inside it, modify (0x1301bf).
LEAF_SDDL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;;0x1201ff;;;{sid})(A;OICIIO;0x1301bf;;;{sid})"
# Dashboard's own files when elevated: SYSTEM and administrators full, the user reads.
DATA_LEAF_SDDL = "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;{sid})"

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


class FolderError(OSError):
    """A folder or file cannot be used safely."""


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
        raise FolderError("ProgramData folder not found")
    try:
        return Path(out.value)
    finally:
        ole32.CoTaskMemFree(ctypes.cast(out, ctypes.c_void_p))


def _sid_string(psid: ctypes.c_void_p) -> str:
    text = wintypes.LPWSTR()
    if not _advapi32().ConvertSidToStringSidW(psid, ctypes.byref(text)):
        raise FolderError("SID unreadable")
    try:
        return text.value
    finally:
        _kernel32().LocalFree(ctypes.cast(text, ctypes.c_void_p))


def current_user_sid() -> str:
    k, a = _kernel32(), _advapi32()
    token = wintypes.HANDLE()
    if not a.OpenProcessToken(k.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)):
        raise FolderError("process token unreadable")
    try:
        size = wintypes.DWORD()
        a.GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not a.GetTokenInformation(token, _TOKEN_USER, buf, size, ctypes.byref(size)):
            raise FolderError("process user unreadable")
        return _sid_string(ctypes.c_void_p.from_buffer(buf).value)
    finally:
        k.CloseHandle(token)


def owner_sid(path: Path) -> str:
    a, k = _advapi32(), _kernel32()
    owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
    err = a.GetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, _OWNER_SECURITY_INFORMATION,
                                  ctypes.byref(owner), None, None, None, ctypes.byref(sd))
    if err != 0:
        raise FolderError(f"owner unreadable: {path}")
    try:
        return _sid_string(owner)
    finally:
        k.LocalFree(sd)


def dacl_sddl(path: Path) -> str:
    a, k = _advapi32(), _kernel32()
    sd = ctypes.c_void_p()
    if a.GetNamedSecurityInfoW(str(path), _SE_FILE_OBJECT, _DACL_SECURITY_INFORMATION,
                               None, None, None, None, ctypes.byref(sd)) != 0:
        raise FolderError(f"rights unreadable: {path}")
    text = wintypes.LPWSTR()
    try:
        if not a.ConvertSecurityDescriptorToStringSecurityDescriptorW(
                sd, 1, _DACL_SECURITY_INFORMATION, ctypes.byref(text), None):
            raise FolderError(f"rights unreadable: {path}")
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
        raise FolderError("bad security descriptor")
    try:
        sa = _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), sd, False)
        if not k.CreateDirectoryW(str(path), ctypes.byref(sa)):
            err = ctypes.get_last_error()
            if err != _ERROR_ALREADY_EXISTS:
                raise FolderError(f"cannot create {path} (error {err})")
    finally:
        k.LocalFree(sd)


_READ_CONTROL = 0x20000
_WRITE_DAC = 0x40000
_WRITE_OWNER = 0x80000
_FILE_READ_ATTRIBUTES = 0x80
_PROTECTED_DACL_SECURITY_INFORMATION = 0x80000000


def take_over_dir(path: Path, sddl: str, user_sid: str, new_owner: str) -> None:
    """Make a folder the user created (by hand or by a program) an administrators' folder.

    Only a plain folder owned by user_sid, opened without following a link. The new
    owner and protected rights are set on that handle only (SetKernelObjectSecurity):
    nothing is propagated to what the folder holds, so a link inside is never followed.
    """
    a, k = _advapi32(), _file_api()
    a.GetSecurityInfo.argtypes = [wintypes.HANDLE, ctypes.c_int, wintypes.DWORD, ctypes.POINTER(ctypes.c_void_p),
                                  ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                                  ctypes.POINTER(ctypes.c_void_p)]
    a.GetSecurityInfo.restype = wintypes.DWORD
    a.SetKernelObjectSecurity.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p]
    h = k.CreateFileW(str(path), _READ_CONTROL | _WRITE_DAC | _WRITE_OWNER | _FILE_READ_ATTRIBUTES, _SHARE_ALL,
                      None, _OPEN_EXISTING, _FLAG_BACKUP_SEMANTICS | _FLAG_OPEN_REPARSE_POINT, None)
    if h in (None, _INVALID_HANDLE):
        raise FolderError(f"folder not owned by administrators: {path}")
    try:
        info = _FILE_INFO()
        if not k.GetFileInformationByHandle(h, ctypes.byref(info)) or not info.attrs & _DIRECTORY:
            raise FolderError(f"not a folder: {path}")
        if info.attrs & _REPARSE_POINT:
            raise FolderError(f"link refused: {path}")
        owner, sd = ctypes.c_void_p(), ctypes.c_void_p()
        if a.GetSecurityInfo(h, _SE_FILE_OBJECT, _OWNER_SECURITY_INFORMATION, ctypes.byref(owner),
                             None, None, None, ctypes.byref(sd)) != 0:
            raise FolderError(f"owner unreadable: {path}")
        try:
            current = _sid_string(owner)
        finally:
            k.LocalFree(sd)
        if current != user_sid:
            raise FolderError(f"folder not owned by administrators: {path}")
        new_sd = ctypes.c_void_p()
        if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(
                f"O:{new_owner}{sddl}", 1, ctypes.byref(new_sd), None):
            raise FolderError("bad security descriptor")
        try:
            if not a.SetKernelObjectSecurity(h, _OWNER_SECURITY_INFORMATION | _DACL_SECURITY_INFORMATION
                                             | _PROTECTED_DACL_SECURITY_INFORMATION, new_sd):
                raise FolderError(f"folder not owned by administrators: {path}")
        finally:
            k.LocalFree(new_sd)
    finally:
        k.CloseHandle(h)


def _protected_dir(path: Path, sddl: str, trusted: frozenset[str],
                   user_sid: str | None = None, new_owner: str = "BA") -> None:
    """Create path if missing, then check it is a plain folder owned by a trusted SID.

    Any program of the user can create these folders first under %ProgramData%
    (Dashboard started without admin rights by mistake did that too). Such a folder,
    owned by user_sid, is taken over (take_over_dir); any other owner is refused.
    """
    k = _kernel32()
    if k.GetFileAttributesW(str(path)) == _INVALID_ATTRIBUTES:
        _create_dir(path, sddl)
    attrs = k.GetFileAttributesW(str(path))
    if attrs == _INVALID_ATTRIBUTES or not attrs & _DIRECTORY:
        raise FolderError(f"not a folder: {path}")
    if attrs & _REPARSE_POINT:
        raise FolderError(f"link refused: {path}")
    if owner_sid(path) in trusted:
        return
    if user_sid is None:
        raise FolderError(f"folder not owned by administrators: {path}")
    # Taken over, nobody else can swap it any more. What it holds was chosen by the user's
    # programs: never used, kept next to it under another name, and a new folder is made.
    take_over_dir(path, sddl, user_sid, new_owner)
    aside = path.with_name(f"{path.name}.old-{secrets.token_hex(4)}")
    try:
        os.rename(path, aside)
    except OSError as exc:
        raise FolderError(f"folder not owned by administrators: {path} ({exc.strerror})") from None
    _create_dir(path, f"O:{new_owner}{sddl}")
    attrs = k.GetFileAttributesW(str(path))
    if attrs == _INVALID_ATTRIBUTES or not attrs & _DIRECTORY or attrs & _REPARSE_POINT:
        raise FolderError(f"not a plain folder: {path}")
    if owner_sid(path) not in trusted:
        raise FolderError(f"folder not owned by administrators: {path}")


def _elevated_dir(kind: str, leaf_sddl: str, base: Path | None, user_sid: str | None,
                  trusted: frozenset[str], parent_sddl: str, new_owner: str = "BA") -> Path:
    base = program_data() if base is None else base
    sid = current_user_sid() if user_sid is None else user_sid
    if not sid.startswith("S-1-") or not all(p.isdigit() for p in sid[4:].split("-")):
        raise FolderError("unexpected user SID")
    folder = base
    for part in ("Mr-Aurevo-X", APP_NAME, kind):
        folder = folder / part
        _protected_dir(folder, parent_sddl, trusted, sid, new_owner)
    leaf = folder / sid
    _protected_dir(leaf, leaf_sddl.format(sid=sid), trusted, sid, new_owner)
    return leaf


def elevated_profile_dir(base: Path | None = None, user_sid: str | None = None,
                         trusted: frozenset[str] = TRUSTED_OWNERS, parent_sddl: str = PARENT_SDDL) -> Path:
    """WebView2 profile folder for an elevated Dashboard (see the module docstring)."""
    return _elevated_dir("WebView2", LEAF_SDDL, base, user_sid, trusted, parent_sddl)


def elevated_data_dir(base: Path | None = None, user_sid: str | None = None,
                      trusted: frozenset[str] = TRUSTED_OWNERS, parent_sddl: str = PARENT_SDDL) -> Path:
    """Folder for the files an elevated Dashboard writes: only administrators can change it."""
    return _elevated_dir("Data", DATA_LEAF_SDDL, base, user_sid, trusted, parent_sddl)


def is_elevated() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def local_appdata() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))


_data_dir: Path | None = None


def dashboard_data_dir() -> Path:
    """Where Dashboard writes its own files (blocklist, settings when elevated).

    Not elevated: %LOCALAPPDATA%\\Mr-Aurevo-X\\Dashboard. Elevated: elevated_data_dir().
    The elevated folder is checked once, then kept.
    """
    global _data_dir
    if not is_elevated():
        return local_appdata() / "Mr-Aurevo-X" / APP_NAME
    if _data_dir is None:
        _data_dir = elevated_data_dir()
    return _data_dir


def write_protected_file(path: Path, data: bytes) -> None:
    """Write a file in an elevated_data_dir() folder: new temp file, then replace.

    The temp file is always a new file (exclusive create): a file or link left
    there by someone else is never opened.
    """
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{secrets.token_hex(8)}.tmp")
    with open(tmp, "xb") as fh:  # raises if the name exists: nothing is opened or removed
        try:
            fh.write(data)
        except BaseException:
            fh.close()
            tmp.unlink()
            raise
    try:
        os.replace(tmp, path)
    except BaseException:
        tmp.unlink()
        raise


class _FILETIME(ctypes.Structure):
    _fields_ = [("lo", wintypes.DWORD), ("hi", wintypes.DWORD)]


class _FILE_INFO(ctypes.Structure):
    _fields_ = [("attrs", wintypes.DWORD), ("created", _FILETIME), ("accessed", _FILETIME),
                ("written", _FILETIME), ("volume", wintypes.DWORD), ("size_hi", wintypes.DWORD),
                ("size_lo", wintypes.DWORD), ("links", wintypes.DWORD), ("index_hi", wintypes.DWORD),
                ("index_lo", wintypes.DWORD)]


_GENERIC_READ = 0x80000000
_SHARE_ALL = 0x7
_OPEN_EXISTING = 3
_FLAG_BACKUP_SEMANTICS = 0x02000000
_FLAG_OPEN_REPARSE_POINT = 0x00200000
_INVALID_HANDLE = ctypes.c_void_p(-1).value


def _file_api():
    k = _kernel32()
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                              wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k.CreateFileW.restype = wintypes.HANDLE
    k.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    k.GetFinalPathNameByHandleW.restype = wintypes.DWORD
    k.GetFileInformationByHandle.argtypes = [wintypes.HANDLE, ctypes.POINTER(_FILE_INFO)]
    k.ReadFile.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD),
                           ctypes.c_void_p]
    return k


def _final_path(k, handle) -> str:
    buf = ctypes.create_unicode_buffer(1024)
    n = k.GetFinalPathNameByHandleW(handle, buf, len(buf), 0)
    if not n or n >= len(buf):
        raise FolderError("path unreadable")
    return buf.value


def read_file_no_link(root: Path, parts: tuple[str, ...], max_bytes: int) -> bytes | None:
    """Read root/parts... without following a link below root (elevated reads of user files).

    None when the file does not exist. FolderError when a folder or the file on the
    way is a link or junction, the file has other hard links, or is too big.
    """
    k = _file_api()
    root_h = k.CreateFileW(str(root), 0, _SHARE_ALL, None, _OPEN_EXISTING, _FLAG_BACKUP_SEMANTICS, None)
    if root_h in (None, _INVALID_HANDLE):
        return None
    try:
        expected = _final_path(k, root_h).rstrip("\\") + "\\" + "\\".join(parts)
    finally:
        k.CloseHandle(root_h)
    h = k.CreateFileW(str(root.joinpath(*parts)), _GENERIC_READ, 0x1, None, _OPEN_EXISTING,
                      _FLAG_OPEN_REPARSE_POINT, None)
    if h in (None, _INVALID_HANDLE):
        return None
    try:
        info = _FILE_INFO()
        if not k.GetFileInformationByHandle(h, ctypes.byref(info)):
            raise FolderError("file unreadable")
        if info.attrs & (_DIRECTORY | _REPARSE_POINT) or info.links != 1:
            raise FolderError("link refused")
        size = (info.size_hi << 32) | info.size_lo
        if size > max_bytes:
            raise FolderError("file too big")
        if _final_path(k, h).lower() != expected.lower():
            raise FolderError("link refused")
        buf = ctypes.create_string_buffer(max(size, 1))
        got = wintypes.DWORD()
        if size and not k.ReadFile(h, buf, size, ctypes.byref(got), None):
            raise FolderError("file unreadable")
        return buf.raw[:got.value]
    finally:
        k.CloseHandle(h)


def user_profile_dir(local_appdata: Path | None = None) -> Path:
    """Profile folder for a Dashboard running without admin rights."""
    if local_appdata is None:
        local_appdata = Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))
    folder = local_appdata / "Mr-Aurevo-X" / APP_NAME / "WebView2"
    try:
        folder.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise FolderError(f"cannot create {folder} ({exc.strerror})") from None
    return folder
