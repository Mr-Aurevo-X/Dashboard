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

from pdh import PdhQuery

_IOCTL_STORAGE_GET_DEVICE_NUMBER = 0x2D1080
_IOCTL_STORAGE_QUERY_PROPERTY = 0x2D1400
_SMART_RCV_DRIVE_DATA = 0x7C088
_GENERIC_RW = 0x80000000 | 0x40000000
_GENERIC_READ = 0x80000000
_SMART_TEMP_IDS = (194, 190)
_STORAGE_DEVICE_PROPERTY = 0
_STORAGE_DEVICE_SEEK_PENALTY_PROPERTY = 7
_STORAGE_DEVICE_TEMPERATURE_PROPERTY = 52
_ATA_IDENTIFY = 0xEC
_IDENTIFY_ROTATION_WORD = 217
_ROTATION_NON_ROTATING = 1
_IOCTL_SCSI_PASS_THROUGH = 0x4D004
_SPT_SIZE = 56
_SENSE_LEN = 32
_SCSI_DATA_IN = 1
_SAT_TIMEOUT_S = 3
# ATA PASS-THROUGH: protocol PIO data-in, T_DIR in, BYT_BLOK, T_LENGTH = sector count; command IDENTIFY DEVICE.
_SAT_CDB12 = bytes((0xA1, 0x08, 0x0E, 0, 1, 0, 0, 0, 0, _ATA_IDENTIFY, 0, 0))
_SAT_CDB16 = bytes((0x85, 0x08, 0x0E, 0, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, _ATA_IDENTIFY, 0))
# SMART READ DATA: features 0xD0, count 1, LBA mid/high = 0x4F/0xC2, command 0xB0.
_SAT_SMART12 = bytes((0xA1, 0x08, 0x0E, 0xD0, 1, 0, 0x4F, 0xC2, 0, 0xB0, 0, 0))
_SAT_SMART16 = bytes((0x85, 0x08, 0x0E, 0, 0xD0, 0, 1, 0, 0, 0, 0x4F, 0, 0xC2, 0, 0xB0, 0))
_SMART_CMD = 0xB0
_SMART_KNOWN = frozenset({1, 3, 4, 5, 7, 9, 12, 177, 190, 194, 197, 198, 199, 202, 231, 233, 241, 246})
_LIFE_ATTRS = (231, 233, 177, 202)
_PROTOCOL_NVME = 3
_NVME_LOG_PAGE = 2
_NVME_SMART_LOG = 2
_BUS_NAMES = {1: "SCSI", 3: "ATA", 7: "USB", 8: "RAID", 10: "SAS", 11: "SATA", 12: "SD", 13: "MMC", 17: "NVMe"}
_PROPERTY_STANDARD_QUERY = 0
_FILE_SHARE_RW = 0x1 | 0x2
_OPEN_EXISTING = 3
_INVALID_HANDLE = ctypes.c_void_p(-1).value

_TEMP_TTL_S = 10.0

_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if sys.platform == "win32" else None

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
    if bus == "NVMe":
        return {"disk": disk, "bus": bus, "model": model, "media": "SSD", "rpm": None}
    media = _media(disk)
    rate = None
    if media != "SSD":
        identify = _sat_identify(disk) if bus == "USB" else _ata_identify(disk)
        rate = _rotation_word(identify)
    if rate == _ROTATION_NON_ROTATING:
        media = "SSD"
    elif rate:
        media = "HDD"
    return {"disk": disk, "bus": bus, "model": model, "media": media, "rpm": rate if media == "HDD" else None}


def _media(disk: int) -> str:
    """Seek penalty = spinning platters. No admin needed; USB bridges may not answer."""
    query = struct.pack("<II4x", _STORAGE_DEVICE_SEEK_PENALTY_PROPERTY, _PROPERTY_STANDARD_QUERY)
    raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _IOCTL_STORAGE_QUERY_PROPERTY, query, 12)
    if not raw or len(raw) < 9:
        return ""
    return "HDD" if raw[8] else "SSD"


def _ata_identify(disk: int) -> bytes | None:
    """ATA IDENTIFY DEVICE through the SMART IOCTL (internal SATA). Elevated only."""
    regs = bytes((0, 1, 1, 0, 0, 0xA0 | ((disk & 1) << 4), _ATA_IDENTIFY, 0))
    inbuf = struct.pack("<I", 512) + regs + bytes((disk & 0xFF, 0, 0, 0)) + bytes(16) + b"\0"
    raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _SMART_RCV_DRIVE_DATA, inbuf, 16 + 512, _GENERIC_RW)
    return raw[16 : 16 + 512] if raw and len(raw) >= 16 + 512 else None


def _sat_identify(disk: int) -> bytes | None:
    """ATA IDENTIFY wrapped in a SCSI ATA PASS-THROUGH CDB (SAT) for USB-SATA bridges. Elevated only."""
    for cdb in (_SAT_CDB12, _SAT_CDB16):
        spt = struct.pack(
            "<HBBBBBBB3xII4xQI16s4x",
            _SPT_SIZE, 0, 0, 0, 0, len(cdb), _SENSE_LEN, _SCSI_DATA_IN,
            512, _SAT_TIMEOUT_S, _SPT_SIZE + _SENSE_LEN, _SPT_SIZE, cdb,
        )
        inbuf = spt + bytes(_SENSE_LEN + 512)
        raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _IOCTL_SCSI_PASS_THROUGH, inbuf, len(inbuf), _GENERIC_RW)
        if raw and len(raw) >= len(inbuf) and raw[2] == 0:
            data = raw[_SPT_SIZE + _SENSE_LEN :]
            if any(data[54:94].strip(b"\0 ")):
                return data
    return None


def _rotation_word(identify: bytes | None) -> int | None:
    """IDENTIFY word 217: 1 = solid state, 0x0401–0xFFFE = nominal RPM (drives never report live spindle speed)."""
    if not identify or len(identify) < 512:
        return None
    rate = struct.unpack_from("<H", identify, _IDENTIFY_ROTATION_WORD * 2)[0]
    if rate == _ROTATION_NON_ROTATING or 0x0401 <= rate < 0xFFFF:
        return rate
    return None


def _smart_attrs(data: bytes) -> dict[int, tuple[int, int]]:
    """SMART attribute table → {id: (normalized current value, raw 48-bit value)}."""
    table = data[2 : 2 + 30 * 12]
    out: dict[int, tuple[int, int]] = {}
    for i in range(30):
        rec = table[i * 12 : (i + 1) * 12]
        if len(rec) < 12 or not rec[0]:
            continue
        out[rec[0]] = (rec[3], int.from_bytes(rec[5:11], "little"))
    return out


def _smart_data_ata(disk: int) -> bytes | None:
    regs = bytes((0xD0, 1, 1, 0x4F, 0xC2, 0xA0 | ((disk & 1) << 4), _SMART_CMD, 0))
    inbuf = struct.pack("<I", 512) + regs + bytes((disk & 0xFF, 0, 0, 0)) + bytes(16) + b"\0"
    raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _SMART_RCV_DRIVE_DATA, inbuf, 16 + 512, _GENERIC_RW)
    return raw[16 : 16 + 512] if raw and len(raw) >= 16 + 512 else None


def _sat_smart(disk: int) -> bytes | None:
    """SMART READ DATA over a USB-SATA bridge (SAT ATA PASS-THROUGH). Elevated only."""
    for cdb in (_SAT_SMART12, _SAT_SMART16):
        spt = struct.pack(
            "<HBBBBBBB3xII4xQI16s4x",
            _SPT_SIZE, 0, 0, 0, 0, len(cdb), _SENSE_LEN, _SCSI_DATA_IN,
            512, _SAT_TIMEOUT_S, _SPT_SIZE + _SENSE_LEN, _SPT_SIZE, cdb,
        )
        inbuf = spt + bytes(_SENSE_LEN + 512)
        raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _IOCTL_SCSI_PASS_THROUGH, inbuf, len(inbuf), _GENERIC_RW)
        if raw and len(raw) >= len(inbuf) and raw[2] == 0:
            data = raw[_SPT_SIZE + _SENSE_LEN : _SPT_SIZE + _SENSE_LEN + 512]
            if len(_smart_attrs(data).keys() & _SMART_KNOWN) >= 3:
                return data
    return None


def _plausible(value: int | None, limit: int) -> int | None:
    return value if value is not None and 0 < value <= limit else None


# SMART 241 is not a standard unit. CrystalDiskInfo's host-writes table is the reference:
# 512-byte LBAs (Samsung, most HDDs), 32 MiB chunks (Intel and several client SSDs),
# 16 MiB (a few WD/SanDisk OEMs), or a GiB counter (WD, Kingston SA400, Seagate SSDs, …).
_LBA512 = 512
_MIB = 1024 * 1024
_GIB = 1024**3
_WRITE_MAX = 200 * 1024**5
_MIN_SSD_LBA_BYTES = 128 * _MIB
_MAX_WRITE_PER_HOUR = 4 * 1024**4


def _has(model: str, *tokens: str) -> bool:
    return any(token in model for token in tokens)


def _write_unit(model: str, media: str) -> int:
    """Bytes represented by one count of SMART attribute 241.

    HDD-capable brands (WD, Seagate, Toshiba) keep the 512-byte reading unless the
    disk is an SSD. A Toshiba or Seagate hard drive must not be scaled as GiB.
    """
    if media == "HDD":
        return _LBA512
    m = " ".join((model or "").upper().split())
    if not m:
        return _LBA512
    ssd = media == "SSD" or "SSD" in m
    if _has(m, "INTEL", "SOLIDIGM", "KIOXIA", "PLEXTOR") or m.startswith("PX-"):
        return 32 * _MIB
    if _has(m, "THNSNC", "THNSNJ", "THNSNK", "KSG60", "TL100", "TR150", "TR200", "KC600", "LITEON IT LMT") or m.startswith("SCY"):
        return 32 * _MIB
    if _has(m, "MX500", "BX500", "MX300", "BX300", "MX200", "BX200", "MX100", "BX100"):
        return 32 * _MIB
    if "SA530" in m or ("SANDISK" in m and "1006" in m):
        return 16 * _MIB
    if "WDS" in m or (ssd and m.startswith(("WDC ", "WD "))):
        return _GIB
    if "KINGSTON" in m and _has(m, "SA400", "SUV400", "SUV500", "SM2280", "SEDC400", "SKC310", "SHSS", "SUV300", "SKC400", "DC500"):
        return _GIB
    if ssd and "TOSHIBA" in m:
        return _GIB
    if m.startswith("ZA") or (ssd and "SEAGATE" in m):
        return _GIB
    if _has(m, "SK HYNIX", "SKHYNIX") or m.startswith(("HFS", "SHG")):
        return _LBA512 if _has(m, "SC311", "SC401") else _GIB
    if _has(m, "SANDISK", "SD ULTRA", "SDLF1"):
        if _has(m, "X600", "X400", "X300", "X110", "SDSSDP", "SDSSDRC", "SSD P4", "ISSD P4", "SSD U100", "SSD U110", "SSD I100", "SSD I110"):
            return _LBA512
        return _GIB
    if m.startswith(("MAXIO", "RECADATA")) or "CVC-" in m or "LITEON S960" in m:
        return _GIB
    return _LBA512


def _scale_written(raw: int, unit: int, hours: int | None, *, ssd: bool) -> int | None:
    """Convert a 241 raw count to bytes, or None when the result cannot be real."""
    if raw <= 0 or unit <= 0 or raw > _WRITE_MAX // unit:
        return None
    total = raw * unit
    if total > _WRITE_MAX:
        return None
    # A lifetime average above ~1 GiB/s is a bad unit, not a workload.
    if hours is not None and hours >= 24 and total / hours > _MAX_WRITE_PER_HOUR:
        return None
    # LBA scaling of a GiB or 32 MiB counter collapses a used SSD to a few megabytes.
    if ssd and unit == _LBA512 and hours is not None and hours >= 500 and total < _MIN_SSD_LBA_BYTES:
        return None
    return total


def _host_written(raw_value: int | None, model: str, media: str, hours: int | None) -> int | None:
    if not raw_value:
        return None
    return _scale_written(int(raw_value), _write_unit(model, media), hours, ssd=(media == "SSD"))


def _health_from_attrs(attrs: dict[int, tuple[int, int]], model: str = "", media: str = "") -> dict | None:
    if len(attrs.keys() & _SMART_KNOWN) < 3:
        return None
    raw = {i: v[1] for i, v in attrs.items()}
    life_vals = [attrs[i][0] for i in _LIFE_ATTRS if i in attrs and 0 < attrs[i][0] <= 100]
    life = min(life_vals) if life_vals else None
    hours = _plausible(raw.get(9), 300_000)
    # 241 only. 246 is a different counter on the vendors that publish 241 (often reads).
    written = _host_written(raw.get(241), model, media, hours)
    reallocated, pending, uncorrectable = raw.get(5), raw.get(197), raw.get(198)
    level = "good"
    if (uncorrectable or 0) > 0 or (life is not None and life <= 10):
        level = "crit"
    elif (reallocated or 0) > 0 or (pending or 0) > 0 or (life is not None and life <= 20):
        level = "warn"
    return {
        "level": level,
        "life": life,
        "hours": hours,
        "written": written,
        "reallocated": reallocated,
        "pending": pending,
        "power_cycles": _plausible(raw.get(12), 1_000_000),
    }


def _nvme_health(disk: int) -> dict | None:
    """NVMe SMART/Health log page (protocol-specific storage query). Works without admin."""
    # ProtocolDataOffset is relative to STORAGE_PROTOCOL_SPECIFIC_DATA, which follows the 8-byte descriptor header.
    specific = struct.pack("<10I", _PROTOCOL_NVME, _NVME_LOG_PAGE, _NVME_SMART_LOG, 0, 40, 512, 0, 0, 0, 0)
    raw = _ioctl(rf"\\.\PhysicalDrive{disk}", _IOCTL_STORAGE_QUERY_PROPERTY, struct.pack("<II", 50, 0) + specific, 8 + 40 + 512, _GENERIC_READ)
    if not raw or len(raw) < 8 + 40 + 144:
        return None
    base = 8 + struct.unpack_from("<I", raw, 24)[0]
    if not 0 < base <= len(raw) - 144:
        return None
    log = raw[base:]
    warning, used = log[0], log[5]
    life = max(0, 100 - min(used, 100))
    level = "crit" if warning or used >= 100 else "warn" if used >= 80 else "good"
    return {
        "level": level,
        "life": life,
        "hours": _plausible(int.from_bytes(log[128:144], "little"), 300_000),
        "written": _plausible(int.from_bytes(log[48:64], "little") * 512_000, 200 * 1024**5),
        "reallocated": None,
        "pending": int.from_bytes(log[160:176], "little") or None,
        "power_cycles": _plausible(int.from_bytes(log[112:128], "little"), 1_000_000),
        "spare": log[3],
    }


def _query_health(disk: int, bus: str, model: str = "", media: str = "") -> dict | None:
    if bus == "NVMe":
        return _nvme_health(disk)
    data = _sat_smart(disk) if bus == "USB" else _smart_data_ata(disk)
    return _health_from_attrs(_smart_attrs(data), model, media) if data else None


class _HealthCache:
    """Drive health changes slowly; one SMART read per minute per disk."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._data: dict[int, tuple[float, dict | None]] = {}

    def get(self, disk: int, bus: str, model: str = "", media: str = "") -> dict | None:
        now = time.monotonic()
        with self._lock:
            hit = self._data.get(disk)
            if hit and now - hit[0] < _HEALTH_TTL_S:
                return hit[1]
        value = _query_health(disk, bus, model, media)
        with self._lock:
            self._data[disk] = (now, value)
        return value


_health = _HealthCache()
_HEALTH_TTL_S = 60.0


def health(disk: int | None, bus: str, model: str = "", media: str = "") -> dict | None:
    if _k32 is None or disk is None or not bus:
        return None
    return _health.get(disk, bus, model, media)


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


class IoSampler:
    """Per-volume read/write bytes/s, averaged between two consecutive sample() calls."""

    def __init__(self) -> None:
        self._pdh = PdhQuery({
            "read": r"\LogicalDisk(*)\Disk Read Bytes/sec",
            "write": r"\LogicalDisk(*)\Disk Write Bytes/sec",
        })

    def sample(self) -> dict[str, dict[str, float]]:
        with self._pdh.lock:
            if not self._pdh.collect():
                return {}
            reads = {k.upper(): max(0.0, v) for k, v in self._pdh.array("read").items()}
            writes = {k.upper(): max(0.0, v) for k, v in self._pdh.array("write").items()}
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
