# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Static hardware info: CPU topology / caches / features, SMBIOS (socket, memory modules, board, BIOS)."""
from __future__ import annotations

import ctypes
import functools
import re
import struct
import sys
import winreg
from collections import Counter
from ctypes import wintypes

_RELATION_ALL = 0xFFFF
_REL_CORE, _REL_NUMA, _REL_CACHE, _REL_PACKAGE = 0, 1, 2, 3
_CACHE_TYPES = {0: "", 1: "i", 2: "d", 3: "t"}
_RSMB = int.from_bytes(b"RSMB", "big")

_CPU_FEATURES = (
    (13, "SSE3"), (36, "SSSE3"), (37, "SSE4.1"), (38, "SSE4.2"), (39, "AVX"), (40, "AVX2"),
    (41, "AVX-512"), (12, "NX"), (21, "Virtualisation"),
)
_PART_VENDORS = (
    ("CM", "Corsair"), ("F3-", "G.Skill"), ("F4-", "G.Skill"), ("F5-", "G.Skill"), ("KF", "Kingston"),
    ("KHX", "Kingston"), ("KVR", "Kingston"), ("BL", "Crucial"), ("CT", "Crucial"), ("HMA", "SK hynix"),
    ("HMC", "SK hynix"), ("M378", "Samsung"), ("M471", "Samsung"), ("M425", "Samsung"), ("TF", "TeamGroup"),
    ("TED", "TeamGroup"), ("PSD", "Patriot"), ("PVS", "Patriot"),
)
_RATED_SPEED = re.compile(r"(?<!\d)(1[6-9]\d{2}|[2-8]\d{3})(?!\d)")
_MEMORY_TYPES = {
    0x12: "DDR", 0x13: "DDR2", 0x18: "DDR3", 0x1A: "DDR4", 0x1B: "LPDDR", 0x1C: "LPDDR2",
    0x1D: "LPDDR3", 0x1E: "LPDDR4", 0x20: "HBM", 0x21: "HBM2", 0x22: "DDR5", 0x23: "LPDDR5",
}
_FORM_FACTORS = {0x09: "DIMM", 0x0D: "SO-DIMM", 0x0F: "FB-DIMM", 0x0B: "Soudée"}
_JUNK = {"", "unknown", "not specified", "to be filled by o.e.m.", "default string", "none", "undefined", "0000"}

_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if sys.platform == "win32" else None
if _k32 is not None:
    _k32.GetLogicalProcessorInformationEx.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD)]
    _k32.GetLogicalProcessorInformationEx.restype = wintypes.BOOL
    _k32.GetSystemFirmwareTable.argtypes = [wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD]
    _k32.GetSystemFirmwareTable.restype = wintypes.UINT
    _k32.IsProcessorFeaturePresent.argtypes = [wintypes.DWORD]
    _k32.IsProcessorFeaturePresent.restype = wintypes.BOOL


def _clean(text: str) -> str:
    text = " ".join(text.split())
    return "" if text.lower() in _JUNK else text


def _mask_bits(mask: int, group: int) -> list[int]:
    return [group * 64 + bit for bit in range(64) if mask >> bit & 1]


def _group_masks(raw: bytes, off: int, count: int) -> list[int]:
    out: list[int] = []
    for i in range(count):
        mask, group = struct.unpack_from("<QH", raw, off + i * 16)
        out.extend(_mask_bits(mask, group))
    return out


def _fmt_kib(size: int) -> str:
    return f"{size // (1024 * 1024)} Mo" if size >= 1024 * 1024 else f"{size // 1024} Ko"


def topology() -> dict:
    """Packages, physical cores (with P/E efficiency class), logical processors, NUMA nodes and caches."""
    empty = {"packages": 0, "cores": 0, "threads": 0, "numa": 0, "hybrid": False, "logical": {}, "caches": []}
    if _k32 is None:
        return empty
    size = wintypes.DWORD(0)
    _k32.GetLogicalProcessorInformationEx(_RELATION_ALL, None, ctypes.byref(size))
    buf = ctypes.create_string_buffer(size.value)
    if not _k32.GetLogicalProcessorInformationEx(_RELATION_ALL, buf, ctypes.byref(size)):
        return empty
    raw = buf.raw[: size.value]
    logical: dict[int, dict] = {}
    caches: Counter = Counter()
    packages = numa = cores = 0
    classes: set[int] = set()
    off = 0
    while off + 8 <= len(raw):
        rel, rec_size = struct.unpack_from("<II", raw, off)
        if rec_size == 0:
            break
        if rel == _REL_CORE:
            flags, eff = raw[off + 8], raw[off + 9]
            group_count = struct.unpack_from("<H", raw, off + 30)[0]
            for cpu in _group_masks(raw, off + 32, group_count):
                logical[cpu] = {"core": cores, "eff": eff, "smt": bool(flags & 1)}
            classes.add(eff)
            cores += 1
        elif rel == _REL_CACHE:
            level, _assoc, _line, cache_size, ctype = struct.unpack_from("<BBHII", raw, off + 8)
            caches[(level, _CACHE_TYPES.get(ctype, ""), cache_size)] += 1
        elif rel == _REL_PACKAGE:
            packages += 1
        elif rel == _REL_NUMA:
            numa += 1
        off += rec_size
    top_class = max(classes) if classes else 0
    for info in logical.values():
        info["kind"] = ("P" if info["eff"] == top_class else "E") if len(classes) > 1 else ""
        del info["eff"]
    cache_list = [
        {"name": f"L{level}{kind}", "size": csize, "count": n, "label": f"{n} × {_fmt_kib(csize)}" if n > 1 else _fmt_kib(csize)}
        for (level, kind, csize), n in sorted(caches.items())
    ]
    return {
        "packages": packages, "cores": cores, "threads": len(logical), "numa": numa,
        "hybrid": len(classes) > 1,
        "p_cores": sum(1 for c in {v["core"]: v for v in logical.values()}.values() if c["kind"] == "P"),
        "e_cores": sum(1 for c in {v["core"]: v for v in logical.values()}.values() if c["kind"] == "E"),
        "logical": logical, "caches": cache_list,
    }


def cpu_features() -> list[dict]:
    if _k32 is None:
        return []
    return [{"name": name, "on": bool(_k32.IsProcessorFeaturePresent(code))} for code, name in _CPU_FEATURES]


def _registry_cpu() -> dict:
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            name = winreg.QueryValueEx(key, "ProcessorNameString")[0]
            vendor = winreg.QueryValueEx(key, "VendorIdentifier")[0]
            ident = winreg.QueryValueEx(key, "Identifier")[0]
            mhz = winreg.QueryValueEx(key, "~MHz")[0]
    except OSError:
        return {"name": "Processeur", "vendor": "", "identifier": "", "base_mhz": 0}
    vendor_name = {"GenuineIntel": "Intel", "AuthenticAMD": "AMD"}.get(vendor, vendor)
    return {"name": " ".join(str(name).split()), "vendor": vendor_name, "identifier": str(ident), "base_mhz": int(mhz)}


# ---------------------------------------------------------------- SMBIOS


def _smbios_raw() -> bytes:
    if _k32 is None:
        return b""
    size = _k32.GetSystemFirmwareTable(_RSMB, 0, None, 0)
    if not size:
        return b""
    buf = ctypes.create_string_buffer(size)
    got = _k32.GetSystemFirmwareTable(_RSMB, 0, buf, size)
    if not got or got < 8:
        return b""
    length = struct.unpack_from("<I", buf.raw, 4)[0]
    return buf.raw[8 : 8 + length]


def _structures(table: bytes) -> list[tuple[int, bytes, list[str]]]:
    out = []
    off = 0
    while off + 4 <= len(table):
        stype, slen = table[off], table[off + 1]
        if slen < 4:
            break
        formatted = table[off : off + slen]
        end = table.find(b"\0\0", off + slen)
        if end == -1:
            break
        strings_raw = table[off + slen : end]
        strings = [s.decode("latin-1", "ignore") for s in strings_raw.split(b"\0")] if strings_raw else []
        out.append((stype, formatted, strings))
        if stype == 127:
            break
        off = end + 2
    return out


def _str(fmt: bytes, strings: list[str], at: int) -> str:
    if at >= len(fmt):
        return ""
    idx = fmt[at]
    return _clean(strings[idx - 1]) if 0 < idx <= len(strings) else ""


def _word(fmt: bytes, at: int) -> int:
    return struct.unpack_from("<H", fmt, at)[0] if at + 2 <= len(fmt) else 0


def _dword(fmt: bytes, at: int) -> int:
    return struct.unpack_from("<I", fmt, at)[0] if at + 4 <= len(fmt) else 0


def _module(fmt: bytes, strings: list[str]) -> dict:
    size_word = _word(fmt, 0x0C)
    if size_word == 0x7FFF:
        size_mb = _dword(fmt, 0x1C) & 0x7FFFFFFF
    elif size_word in (0, 0xFFFF):
        size_mb = 0
    else:
        size_mb = (size_word & 0x7FFF) // 1024 if size_word & 0x8000 else size_word
    speed = _word(fmt, 0x15)
    if speed == 0xFFFF:
        speed = _dword(fmt, 0x54)
    configured = _word(fmt, 0x20)
    if configured == 0xFFFF:
        configured = _dword(fmt, 0x58)
    voltage = _word(fmt, 0x26)
    part = _str(fmt, strings, 0x1A)
    rated = max((int(m) for m in _RATED_SPEED.findall(part)), default=0)
    manufacturer = _str(fmt, strings, 0x17)
    if not manufacturer or manufacturer.isdigit():
        manufacturer = next((name for prefix, name in _PART_VENDORS if part.upper().startswith(prefix)), "")
    return {
        "slot": _str(fmt, strings, 0x10) or _str(fmt, strings, 0x11),
        "bank": _str(fmt, strings, 0x11),
        "size_mb": size_mb,
        "type": _MEMORY_TYPES.get(fmt[0x12] if len(fmt) > 0x12 else 0, ""),
        "form": _FORM_FACTORS.get(fmt[0x0E] if len(fmt) > 0x0E else 0, ""),
        "speed": speed,
        "configured": configured,
        "manufacturer": manufacturer,
        "part": part,
        "rated": rated if rated > max(speed, configured) else 0,
        "rank": (fmt[0x1B] & 0x0F) if len(fmt) > 0x1B else 0,
        "voltage_mv": voltage if 0 < voltage < 5000 else 0,
        "data_width": _word(fmt, 0x0A) if _word(fmt, 0x0A) != 0xFFFF else 0,
    }


@functools.lru_cache(maxsize=1)
def smbios() -> dict:
    out: dict = {"board": {}, "bios": {}, "cpu": {}, "memory": {"slots": 0, "max_bytes": 0, "modules": []}}
    for stype, fmt, strings in _structures(_smbios_raw()):
        if stype == 0:
            out["bios"] = {"vendor": _str(fmt, strings, 0x04), "version": _str(fmt, strings, 0x05), "date": _str(fmt, strings, 0x08)}
        elif stype == 2:
            out["board"] = {"manufacturer": _str(fmt, strings, 0x04), "product": _str(fmt, strings, 0x05)}
        elif stype == 4 and not out["cpu"]:
            out["cpu"] = {
                "socket": _str(fmt, strings, 0x04),
                "bus_mhz": _word(fmt, 0x12),
                "max_mhz": _word(fmt, 0x14),
                "current_mhz": _word(fmt, 0x16),
            }
        elif stype == 16 and len(fmt) > 0x0E and fmt[0x05] == 3:
            cap_kb = _dword(fmt, 0x07)
            cap = struct.unpack_from("<Q", fmt, 0x0F)[0] if cap_kb == 0x80000000 and len(fmt) >= 0x17 else cap_kb * 1024
            out["memory"]["max_bytes"] += cap
            out["memory"]["slots"] += _word(fmt, 0x0D)
        elif stype == 17 and len(fmt) >= 0x15:
            out["memory"]["modules"].append(_module(fmt, strings))
    if not out["memory"]["slots"]:
        out["memory"]["slots"] = len(out["memory"]["modules"])
    return out


@functools.lru_cache(maxsize=1)
def static_info() -> dict:
    topo = topology()
    smb = smbios()
    reg = _registry_cpu()
    return {
        "cpu": {
            **reg,
            "socket": smb["cpu"].get("socket", ""),
            "max_mhz": smb["cpu"].get("max_mhz", 0),
            "bus_mhz": smb["cpu"].get("bus_mhz", 0),
            "packages": topo["packages"], "cores": topo["cores"], "threads": topo["threads"],
            "numa": topo["numa"], "hybrid": topo["hybrid"],
            "p_cores": topo.get("p_cores", 0), "e_cores": topo.get("e_cores", 0),
            "caches": topo["caches"], "features": cpu_features(),
            "logical": {str(k): v for k, v in topo["logical"].items()},
        },
        "board": smb["board"],
        "bios": smb["bios"],
        "memory": smb["memory"],
    }


if __name__ == "__main__":
    import json

    print(json.dumps(static_info(), indent=1, ensure_ascii=False)[:4000])
