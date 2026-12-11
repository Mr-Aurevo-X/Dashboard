# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Battery status through the battery class driver (SetupAPI + IOCTL). Returns None on a desktop."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

# GUID_DEVICE_BATTERY {72631E54-78A4-11D0-BCF7-00AA00B7B32A} (batclass.h), little-endian GUID layout.
_GUID = bytes.fromhex("541e6372a478d011bcf700aa00b7b32a")
_DIGCF = 0x2 | 0x10
_GENERIC_READ = 0x80000000
_INVALID = ctypes.c_void_p(-1).value
_IOCTL_TAG = 0x294040
_IOCTL_INFO = 0x294044
_IOCTL_STATUS = 0x29404C
_CHARGING, _DISCHARGING, _ON_AC = 0x4, 0x2, 0x1
_UNKNOWN_TIME = 0xFFFFFFFF
_CHEMISTRY = {"LION": "Li-Ion", "LI-I": "Li-Ion", "LIPO": "Li-Po", "LIP": "Li-Po", "NIMH": "NiMH", "NICD": "NiCd"}

_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if sys.platform == "win32" else None
_setup = ctypes.WinDLL("setupapi", use_last_error=True) if sys.platform == "win32" else None

if _k32 is not None:
    _k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _k32.CreateFileW.restype = wintypes.HANDLE
    _k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID]
    _k32.DeviceIoControl.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _setup.SetupDiGetClassDevsW.restype = ctypes.c_void_p
    _setup.SetupDiGetClassDevsW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR, wintypes.HWND, wintypes.DWORD]
    _setup.SetupDiEnumDeviceInterfaces.argtypes = [ctypes.c_void_p, wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID]
    _setup.SetupDiGetDeviceInterfaceDetailW.argtypes = [ctypes.c_void_p, wintypes.LPVOID, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID, wintypes.LPVOID]
    _setup.SetupDiDestroyDeviceInfoList.argtypes = [ctypes.c_void_p]


class _Guid(ctypes.Structure):
    _fields_ = [("b", ctypes.c_byte * 16)]


class _Iface(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("guid", ctypes.c_byte * 16), ("flags", wintypes.DWORD), ("reserved", ctypes.c_void_p)]


class _PowerStatus(ctypes.Structure):
    _fields_ = [
        ("ac", ctypes.c_byte), ("flag", ctypes.c_byte), ("percent", ctypes.c_byte), ("reserved", ctypes.c_byte),
        ("life_time", wintypes.DWORD), ("full_life_time", wintypes.DWORD),
    ]


def _ioctl(handle, code: int, inbuf: bytes, out_size: int) -> bytes | None:
    src = ctypes.create_string_buffer(inbuf, len(inbuf)) if inbuf else None
    out = ctypes.create_string_buffer(out_size)
    got = wintypes.DWORD(0)
    ok = _k32.DeviceIoControl(handle, code, src, len(inbuf), out, out_size, ctypes.byref(got), None)
    return out.raw[: max(got.value, out_size)] if ok else None


def _paths() -> list[str]:
    guid = _Guid.from_buffer_copy(_GUID)
    devs = _setup.SetupDiGetClassDevsW(ctypes.byref(guid), None, None, _DIGCF)
    if not devs or devs == _INVALID:
        return []
    found: list[str] = []
    try:
        index = 0
        while True:
            iface = _Iface()
            iface.cbSize = ctypes.sizeof(_Iface)
            iface.guid = (ctypes.c_byte * 16).from_buffer_copy(_GUID)
            if not _setup.SetupDiEnumDeviceInterfaces(devs, None, ctypes.byref(guid), index, ctypes.byref(iface)):
                break
            index += 1
            needed = wintypes.DWORD(0)
            _setup.SetupDiGetDeviceInterfaceDetailW(devs, ctypes.byref(iface), None, 0, ctypes.byref(needed), None)
            if not needed.value:
                continue
            buf = ctypes.create_string_buffer(needed.value)
            ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0] = 8
            if _setup.SetupDiGetDeviceInterfaceDetailW(devs, ctypes.byref(iface), buf, needed, None, None):
                found.append(ctypes.wstring_at(ctypes.addressof(buf) + 4))
    finally:
        _setup.SetupDiDestroyDeviceInfoList(devs)
    return found


def _one(path: str) -> dict | None:
    handle = _k32.CreateFileW(path, _GENERIC_READ, 0x3, None, 3, 0, None)
    if not handle or handle == _INVALID:
        return None
    try:
        tag = _ioctl(handle, _IOCTL_TAG, b"\0\0\0\0", 4)
        if not tag:
            return None
        battery_tag = tag[:4]
        info = _ioctl(handle, _IOCTL_INFO, battery_tag + b"\0\0\0\0\0\0\0\0", 36)
        status = _ioctl(handle, _IOCTL_STATUS, battery_tag + bytes(16), 16)
        if not info or not status or len(info) < 36 or len(status) < 16:
            return None
        design, full = int.from_bytes(info[12:16], "little"), int.from_bytes(info[16:20], "little")
        cycles = int.from_bytes(info[32:36], "little")
        power = int.from_bytes(status[0:4], "little")
        capacity = int.from_bytes(status[4:8], "little")
        voltage = int.from_bytes(status[8:12], "little")
        rate = int.from_bytes(status[12:16], "little", signed=True)
        chemistry = info[8:12].decode("ascii", "ignore").strip("\0 ").upper()
        return {
            "state": "charging" if power & _CHARGING else "discharging" if power & _DISCHARGING else "ac" if power & _ON_AC else "idle",
            "percent": round(capacity / full * 100) if full else None,
            "capacity_mwh": capacity,
            "full_mwh": full,
            "design_mwh": design,
            "health": round(full / design * 100) if design else None,
            "rate_mw": rate,
            "voltage_mv": voltage,
            "cycles": cycles or None,
            "chemistry": _CHEMISTRY.get(chemistry, chemistry or ""),
        }
    finally:
        _k32.CloseHandle(handle)


def sample() -> dict | None:
    if _k32 is None:
        return None
    battery = next((b for b in (_one(p) for p in _paths()) if b), None)
    if battery is None:
        return None
    os_status = _PowerStatus()
    if _k32.GetSystemPowerStatus(ctypes.byref(os_status)):
        if battery["percent"] is None and 0 <= os_status.percent <= 100:
            battery["percent"] = os_status.percent
        if os_status.life_time != _UNKNOWN_TIME:
            battery["remaining_s"] = os_status.life_time
    if "remaining_s" not in battery and battery["state"] == "discharging" and battery["rate_mw"]:
        battery["remaining_s"] = round(battery["capacity_mwh"] / abs(battery["rate_mw"]) * 3600)
    return battery
