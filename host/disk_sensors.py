# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Disk temperature (IOCTL_STORAGE_QUERY_PROPERTY) and live I/O rates (PDH), no admin needed."""
from __future__ import annotations

import ctypes
import functools
import struct
import sys
import threading
import time
from ctypes import wintypes

_IOCTL_STORAGE_GET_DEVICE_NUMBER = 0x2D1080
_IOCTL_STORAGE_QUERY_PROPERTY = 0x2D1400
_SMART_RCV_DRIVE_DATA = 0x7C088
_GENERIC_RW = 0x80000000 | 0x40000000
_SMART_TEMP_IDS = (194, 190)
_STORAGE_DEVICE_PROPERTY = 0
_STORAGE_DEVICE_TEMPERATURE_PROPERTY = 52
_BUS_NAMES = {1: "SCSI", 3: "ATA", 7: "USB", 8: "RAID", 10: "SAS", 11: "SATA", 12: "SD", 13: "MMC", 17: "NVMe"}
_PROPERTY_STANDARD_QUERY = 0
_FILE_SHARE_RW = 0x1 | 0x2
_OPEN_EXISTING = 3
_INVALID_HANDLE = ctypes.c_void_p(-1).value

_PDH_FMT_DOUBLE = 0x200
_PDH_FMT_NOCAP100 = 0x8000
_PDH_MORE_DATA = 0x800007D2

_TEMP_TTL_S = 10.0

_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if sys.platform == "win32" else None
_pdh = ctypes.WinDLL("pdh") if sys.platform == "win32" else None

if _k32 is not None:
    _k32.CreateFileW.argtypes = [
        wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
        wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE,
    ]
    _k32.CreateFileW.restype = wintypes.HANDLE
    _k32.DeviceIoControl.argtypes = [
        wintypes.HANDLE, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD,
        wintypes.LPVOID, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), wintypes.LPVOID,
    ]
    _k32.DeviceIoControl.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]


def _ioctl(path: str, code: int, inbuf: bytes, out_size: int, access: int = 0) -> bytes | None:
    handle = _k32.CreateFileW(path, access, _FILE_SHARE_RW, None, _OPEN_EXISTING, 0, None)
    if not handle or handle == _INVALID_HANDLE:
        return None
    try:
        src = ctypes.create_string_buffer(inbuf, len(inbuf)) if inbuf else None
        out = ctypes.create_string_buffer(out_size)
        got = wintypes.DWORD(0)
        ok = _k32.DeviceIoControl(
            handle, code, src, len(inbuf), out, out_size, ctypes.byref(got), None
        )
        return out.raw[: got.value] if ok else None
    finally:
        _k32.CloseHandle(handle)


def disk_number(letter: str) -> int | None:
    raw = _ioctl(rf"\\.\{letter}:", _IOCTL_STORAGE_GET_DEVICE_NUMBER, b"", 12)
    if not raw or len(raw) < 8:
        return None
    return struct.unpack_from("<II", raw)[1]


def _c_string(raw: bytes, offset: int) -> str:
    if not offset or offset >= len(raw):
        return ""
    end = raw.find(b"\0", offset)
    return raw[offset : end if end != -1 else len(raw)].decode("ascii", "ignore").strip()


def _device_info(disk: int) -> tuple[str, str]:
    query = struct.pack("<II4x", _STORAGE_DEVICE_PROPERTY, _PROPERTY_STANDARD_QUERY)
    raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _IOCTL_STORAGE_QUERY_PROPERTY, query, 1024)
    if not raw or len(raw) < 32:
        return "", ""
    vendor_off, product_off = struct.unpack_from("<II", raw, 12)
    bus = _BUS_NAMES.get(struct.unpack_from("<I", raw, 28)[0], "")
    model = " ".join(p for p in (_c_string(raw, vendor_off), _c_string(raw, product_off)) if p)
    return bus, model


@functools.lru_cache(maxsize=64)
def device_info(letter: str, volume_serial: str = "") -> dict:
    """Cached per (letter, volume serial) so a different volume on the same letter is re-probed."""
    disk = disk_number(letter) if _k32 is not None else None
    if disk is None:
        return {"disk": None, "bus": "", "model": ""}
    bus, model = _device_info(disk)
    return {"disk": disk, "bus": bus, "model": model}


def _smart_temperature(disk: int) -> dict | None:
    """ATA SMART attribute 194/190 — needs an elevated process (GENERIC_READ|WRITE on the disk)."""
    regs = bytes((0xD0, 1, 1, 0x4F, 0xC2, 0xA0 | ((disk & 1) << 4), 0xB0, 0))
    inbuf = struct.pack("<I", 512) + regs + bytes((disk & 0xFF, 0, 0, 0)) + bytes(16) + b"\0"
    raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _SMART_RCV_DRIVE_DATA, inbuf, 16 + 512, _GENERIC_RW)
    if not raw or len(raw) < 16 + 362:
        return None
    table = raw[16 + 2 : 16 + 2 + 30 * 12]
    attrs = {table[i * 12]: table[i * 12 + 5 : i * 12 + 11] for i in range(30) if table[i * 12]}
    for attr_id in _SMART_TEMP_IDS:
        value = attrs.get(attr_id)
        if value and 0 < value[0] < 120:
            return {"celsius": value[0], "warning": None, "critical": None}
    return None


def _query_temperature(disk: int) -> dict | None:
    query = struct.pack("<II4x", _STORAGE_DEVICE_TEMPERATURE_PROPERTY, _PROPERTY_STANDARD_QUERY)
    raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _IOCTL_STORAGE_QUERY_PROPERTY, query, 512)
    if not raw or len(raw) < 40:
        return _smart_temperature(disk)
    critical, warning, count = struct.unpack_from("<hhH", raw, 8)
    temps = [struct.unpack_from("<h", raw, 24 + 16 * i + 2)[0] for i in range(count)]
    temps = [t for t in temps if -40 < t < 150]
    if not temps:
        return None
    return {
        "celsius": temps[0],
        "warning": warning if 0 < warning < 150 else None,
        "critical": critical if 0 < critical < 150 else None,
    }


class _TempCache:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[int, tuple[float, dict | None]] = {}

    def get(self, disk: int) -> dict | None:
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(disk)
            if hit and now - hit[0] < _TEMP_TTL_S:
                return hit[1]
        value = _query_temperature(disk)
        with self._lock:
            self._data[disk] = (now, value)
        return value


_temps = _TempCache()


def temperature(disk: int | None) -> dict | None:
    if _k32 is None or disk is None:
        return None
    return _temps.get(disk)


class _PdhItem(ctypes.Structure):
    _fields_ = [
        ("name", wintypes.LPWSTR),
        ("status", wintypes.DWORD),
        ("value", ctypes.c_double),
    ]


class IoSampler:
    """Per-volume read/write bytes/s, averaged between two consecutive sample() calls."""

    _COUNTERS = {
        "read": r"\LogicalDisk(*)\Disk Read Bytes/sec",
        "write": r"\LogicalDisk(*)\Disk Write Bytes/sec",
    }

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._query = wintypes.HANDLE()
        self._counters: dict[str, wintypes.HANDLE] = {}
        self._ready = False
        if _pdh is None or _pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)) != 0:
            return
        for key, path in self._COUNTERS.items():
            handle = wintypes.HANDLE()
            if _pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(handle)) != 0:
                return
            self._counters[key] = handle
        _pdh.PdhCollectQueryData(self._query)
        self._ready = True

    def _read_array(self, counter: wintypes.HANDLE) -> dict[str, float]:
        size = wintypes.DWORD(0)
        count = wintypes.DWORD(0)
        fmt = _PDH_FMT_DOUBLE | _PDH_FMT_NOCAP100
        status = _pdh.PdhGetFormattedCounterArrayW(
            counter, fmt, ctypes.byref(size), ctypes.byref(count), None
        ) & 0xFFFFFFFF
        if status != _PDH_MORE_DATA or not size.value:
            return {}
        buf = ctypes.create_string_buffer(size.value)
        if _pdh.PdhGetFormattedCounterArrayW(
            counter, fmt, ctypes.byref(size), ctypes.byref(count), buf
        ) != 0:
            return {}
        items = ctypes.cast(buf, ctypes.POINTER(_PdhItem))
        out: dict[str, float] = {}
        for i in range(count.value):
            item = items[i]
            if item.status in (0, 1) and item.name:
                out[item.name.upper()] = max(0.0, float(item.value))
        return out

    def sample(self) -> dict[str, dict[str, float]]:
        if not self._ready:
            return {}
        with self._lock:
            if _pdh.PdhCollectQueryData(self._query) != 0:
                return {}
            reads = self._read_array(self._counters["read"])
            writes = self._read_array(self._counters["write"])
        out: dict[str, dict[str, float]] = {}
        for name in set(reads) | set(writes):
            key = "TOTAL" if name == "_TOTAL" else name.rstrip(":")
            if key != "TOTAL" and (len(key) != 1 or not key.isalpha()):
                continue
            out[key] = {"read": reads.get(name, 0.0), "write": writes.get(name, 0.0)}
        return out


if __name__ == "__main__":
    import string

    for letter in string.ascii_uppercase[2:11]:
        info = device_info(letter)
        print(letter, info, temperature(info["disk"]))
    sampler = IoSampler()
    time.sleep(1)
    print(sampler.sample())
