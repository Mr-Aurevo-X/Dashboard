# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Windows volume enumeration via kernel32 (no third-party dependency)."""
from __future__ import annotations

import ctypes
import string
import sys
from ctypes import wintypes

_SEM_FAILCRITICALERRORS = 0x0001
_SEM_NOOPENFILEERRORBOX = 0x8000

_DRIVE_KINDS = {
    2: "removable",
    3: "fixed",
    4: "network",
    5: "optical",
    6: "ram",
}


def _kernel32():
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetLogicalDrives.restype = wintypes.DWORD
    k32.GetDriveTypeW.argtypes = [wintypes.LPCWSTR]
    k32.GetDriveTypeW.restype = wintypes.UINT
    k32.GetDiskFreeSpaceExW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.POINTER(ctypes.c_ulonglong),
        ctypes.POINTER(ctypes.c_ulonglong),
        ctypes.POINTER(ctypes.c_ulonglong),
    ]
    k32.GetDiskFreeSpaceExW.restype = wintypes.BOOL
    k32.GetVolumeInformationW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.LPWSTR,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPWSTR,
        wintypes.DWORD,
    ]
    k32.GetVolumeInformationW.restype = wintypes.BOOL
    k32.SetErrorMode.argtypes = [wintypes.UINT]
    k32.SetErrorMode.restype = wintypes.UINT
    return k32


_K32 = _kernel32() if sys.platform == "win32" else None


def _volume_info(root: str) -> tuple[str, str, str]:
    label = ctypes.create_unicode_buffer(261)
    fs = ctypes.create_unicode_buffer(261)
    serial = wintypes.DWORD(0)
    ok = _K32.GetVolumeInformationW(root, label, 261, ctypes.byref(serial), None, None, fs, 261)
    if not ok:
        return "", "", ""
    return label.value, fs.value, f"{serial.value:08X}"


def _space(root: str) -> tuple[int, int] | None:
    free = ctypes.c_ulonglong(0)
    total = ctypes.c_ulonglong(0)
    if not _K32.GetDiskFreeSpaceExW(root, ctypes.byref(free), ctypes.byref(total), None):
        return None
    return int(total.value), int(free.value)


def list_drives() -> list[dict]:
    """Return mounted volumes with media; drives without media (empty readers) are skipped."""
    if _K32 is None:
        return []
    previous = _K32.SetErrorMode(_SEM_FAILCRITICALERRORS | _SEM_NOOPENFILEERRORBOX)
    try:
        mask = int(_K32.GetLogicalDrives())
        out: list[dict] = []
        for i, letter in enumerate(string.ascii_uppercase):
            if not mask & (1 << i):
                continue
            root = f"{letter}:\\"
            kind = _DRIVE_KINDS.get(int(_K32.GetDriveTypeW(root)))
            if kind is None:
                continue
            space = _space(root)
            if space is None or space[0] <= 0:
                continue
            total, free = space
            label, fs, serial = _volume_info(root)
            used = max(0, total - free)
            out.append(
                {
                    "letter": letter,
                    "root": root,
                    "kind": kind,
                    "label": label,
                    "fs": fs,
                    "serial": serial,
                    "total": total,
                    "free": free,
                    "used": used,
                    "percent": round(used * 100 / total, 1),
                }
            )
        return out
    finally:
        _K32.SetErrorMode(previous)


if __name__ == "__main__":
    for d in list_drives():
        print(d)
