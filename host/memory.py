# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Live memory metrics: GlobalMemoryStatusEx, GetPerformanceInfo, PDH memory lists, page files."""
from __future__ import annotations

import ctypes
import sys
from ctypes import wintypes

import procs
from pdh import PdhQuery

_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if sys.platform == "win32" else None


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", wintypes.DWORD), ("dwMemoryLoad", wintypes.DWORD),
        ("ullTotalPhys", ctypes.c_ulonglong), ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _PerformanceInformation(ctypes.Structure):
    _fields_ = [
        ("cb", wintypes.DWORD),
        ("CommitTotal", ctypes.c_size_t), ("CommitLimit", ctypes.c_size_t), ("CommitPeak", ctypes.c_size_t),
        ("PhysicalTotal", ctypes.c_size_t), ("PhysicalAvailable", ctypes.c_size_t), ("SystemCache", ctypes.c_size_t),
        ("KernelTotal", ctypes.c_size_t), ("KernelPaged", ctypes.c_size_t), ("KernelNonpaged", ctypes.c_size_t),
        ("PageSize", ctypes.c_size_t),
        ("HandleCount", wintypes.DWORD), ("ProcessCount", wintypes.DWORD), ("ThreadCount", wintypes.DWORD),
    ]


if _k32 is not None:
    _k32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(_MemoryStatusEx)]
    _k32.K32GetPerformanceInfo.argtypes = [ctypes.POINTER(_PerformanceInformation), wintypes.DWORD]
    _k32.GetPhysicallyInstalledSystemMemory.argtypes = [ctypes.POINTER(ctypes.c_ulonglong)]


def perfinfo() -> dict:
    pi = _PerformanceInformation()
    pi.cb = ctypes.sizeof(pi)
    if _k32 is None or not _k32.K32GetPerformanceInfo(ctypes.byref(pi), pi.cb):
        return {}
    page = pi.PageSize
    return {
        "commit": pi.CommitTotal * page, "commit_limit": pi.CommitLimit * page, "commit_peak": pi.CommitPeak * page,
        "cache": pi.SystemCache * page, "kernel_paged": pi.KernelPaged * page, "kernel_nonpaged": pi.KernelNonpaged * page,
        "page_size": page, "handles": pi.HandleCount, "processes": pi.ProcessCount, "threads": pi.ThreadCount,
    }


def _installed_bytes() -> int:
    kb = ctypes.c_ulonglong(0)
    if _k32 is None or not _k32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kb)):
        return 0
    return kb.value * 1024


class MemSampler:
    def __init__(self) -> None:
        self._pdh = PdhQuery({
            "standby_core": r"\Memory\Standby Cache Core Bytes",
            "standby_normal": r"\Memory\Standby Cache Normal Priority Bytes",
            "standby_reserve": r"\Memory\Standby Cache Reserve Bytes",
            "modified": r"\Memory\Modified Page List Bytes",
            "free": r"\Memory\Free & Zero Page List Bytes",
            "pages": r"\Memory\Pages/sec",
            "faults": r"\Memory\Page Faults/sec",
            "hard_faults": r"\Memory\Page Reads/sec",
            "pool_paged": r"\Memory\Pool Paged Bytes",
            "pool_nonpaged": r"\Memory\Pool Nonpaged Bytes",
        })
        self._installed = _installed_bytes()

    def sample(self, plist: list[dict]) -> dict:
        ms = _MemoryStatusEx()
        ms.dwLength = ctypes.sizeof(ms)
        if _k32 is None or not _k32.GlobalMemoryStatusEx(ctypes.byref(ms)):
            return {"ok": False, "error": "GlobalMemoryStatusEx indisponible"}
        pi = perfinfo()
        with self._pdh.lock:
            self._pdh.collect()
            v = {k: self._pdh.value(k) or 0.0 for k in (
                "standby_core", "standby_normal", "standby_reserve", "modified", "free",
                "pages", "faults", "hard_faults", "pool_paged", "pool_nonpaged",
            )}
        total, avail = ms.ullTotalPhys, ms.ullAvailPhys
        standby = v["standby_core"] + v["standby_normal"] + v["standby_reserve"]
        modified = v["modified"]
        in_use = max(0, total - avail - modified)
        compressed = next((p["working_set"] for p in plist if p["name"] == "Memory Compression"), None)
        return {
            "ok": True,
            "total": total, "installed": max(self._installed, total), "available": avail,
            "used": total - avail, "load": ms.dwMemoryLoad,
            "composition": {
                "reserved": max(0, self._installed - total), "in_use": in_use, "modified": modified,
                "standby": standby, "free": v["free"] or max(0, avail - standby),
            },
            "compressed": compressed,
            "commit": pi.get("commit", 0), "commit_limit": pi.get("commit_limit", 0), "commit_peak": pi.get("commit_peak", 0),
            "cache": pi.get("cache", 0),
            "pool_paged": v["pool_paged"] or pi.get("kernel_paged", 0),
            "pool_nonpaged": v["pool_nonpaged"] or pi.get("kernel_nonpaged", 0),
            "pages_sec": v["pages"], "faults_sec": v["faults"], "hard_faults_sec": v["hard_faults"],
            "pagefiles": procs.pagefiles(pi.get("page_size", 4096)),
        }
