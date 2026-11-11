# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Whole-system process snapshot (NtQuerySystemInformation / SystemProcessInformation), CPU % by delta."""
from __future__ import annotations

import ctypes
import os
import struct
import sys
import threading
import time

_SYSTEM_PROCESS_INFORMATION = 5
_SYSTEM_PAGEFILE_INFORMATION = 18
_STATUS_INFO_LENGTH_MISMATCH = 0xC0000004
_SUPPORTED = sys.platform == "win32" and struct.calcsize("P") == 8

_PROCESS_TERMINATE = 0x0001
_PROTECTED = frozenset({
    "system", "registry", "memory compression", "secure system", "smss.exe", "csrss.exe", "wininit.exe",
    "winlogon.exe", "services.exe", "lsass.exe", "lsaiso.exe", "svchost.exe", "fontdrvhost.exe", "dwm.exe",
    "processus inactif",
})

_ntdll = ctypes.WinDLL("ntdll") if _SUPPORTED else None
_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if _SUPPORTED else None
if _ntdll is not None:
    _ntdll.NtQuerySystemInformation.argtypes = [ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong, ctypes.POINTER(ctypes.c_ulong)]
    _ntdll.NtQuerySystemInformation.restype = ctypes.c_ulong
    _k32.OpenProcess.argtypes = [ctypes.c_ulong, ctypes.c_int, ctypes.c_ulong]
    _k32.OpenProcess.restype = ctypes.c_void_p
    _k32.TerminateProcess.argtypes = [ctypes.c_void_p, ctypes.c_uint]
    _k32.TerminateProcess.restype = ctypes.c_int
    _k32.CloseHandle.argtypes = [ctypes.c_void_p]


def _query(info_class: int, initial: int) -> ctypes.Array | None:
    """Returns the live ctypes buffer: embedded UNICODE_STRING pointers are addresses inside it."""
    size = initial
    for _ in range(6):
        buf = ctypes.create_string_buffer(size)
        needed = ctypes.c_ulong(0)
        status = _ntdll.NtQuerySystemInformation(info_class, buf, size, ctypes.byref(needed))
        if status == 0:
            return buf
        if status != _STATUS_INFO_LENGTH_MISMATCH:
            return None
        size = max(size * 2, needed.value + 65536)
    return None


def _name_at(raw: bytes, base: int, off: int) -> str:
    """UNICODE_STRING at `off` whose Buffer points inside the same buffer (`base` = its address)."""
    length, _max, ptr = struct.unpack_from("<HH4xQ", raw, off)
    start = ptr - base
    if not length or not ptr or not 0 <= start <= len(raw) - length:
        return ""
    return raw[start : start + length].decode("utf-16-le", "ignore")


def _processes() -> list[dict]:
    buf = _query(_SYSTEM_PROCESS_INFORMATION, 1 << 20) if _ntdll is not None else None
    if buf is None:
        return []
    base = ctypes.addressof(buf)
    raw = buf.raw
    out: list[dict] = []
    off = 0
    while True:
        nxt, threads = struct.unpack_from("<II", raw, off)
        private_ws = struct.unpack_from("<q", raw, off + 8)[0]
        create, user, kernel = struct.unpack_from("<qqq", raw, off + 32)
        pid, ppid = struct.unpack_from("<QQ", raw, off + 80)
        handles = struct.unpack_from("<I", raw, off + 96)[0]
        working_set = struct.unpack_from("<Q", raw, off + 144)[0]
        private = struct.unpack_from("<Q", raw, off + 200)[0]
        name = _name_at(raw, base, off + 56) or ("Processus inactif" if pid == 0 else "")
        out.append({
            "pid": pid, "ppid": ppid, "name": name or f"pid {pid}", "threads": threads, "handles": handles,
            "cpu_time": user + kernel, "create": create,
            "working_set": working_set, "private_ws": max(0, private_ws), "private": private,
        })
        if not nxt:
            break
        off += nxt
    return out


def pagefiles(page_size: int) -> list[dict]:
    buf = _query(_SYSTEM_PAGEFILE_INFORMATION, 4096) if _ntdll is not None else None
    if buf is None:
        return []
    base = ctypes.addressof(buf)
    raw = buf.raw
    out: list[dict] = []
    off = 0
    while off + 32 <= len(raw):
        nxt, total, in_use, peak = struct.unpack_from("<IIII", raw, off)
        out.append({
            "name": _name_at(raw, base, off + 16).removeprefix("\\??\\"),
            "total": total * page_size, "used": in_use * page_size, "peak": peak * page_size,
        })
        if not nxt:
            break
        off += nxt
    return out


class ProcessSampler:
    """CPU % = Δ(user+kernel) / (Δwall × logical CPUs), keyed by (pid, create time) to survive PID reuse."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._prev: dict[tuple[int, int], int] = {}
        self._prev_t = 0.0
        self._ncpu = os.cpu_count() or 1

    def sample(self) -> list[dict]:
        with self._lock:
            now = time.monotonic()
            procs = _processes()
            dt = now - self._prev_t if self._prev_t else 0.0
            cur: dict[tuple[int, int], int] = {}
            for p in procs:
                key = (p["pid"], p["create"])
                cur[key] = p["cpu_time"]
                prev = self._prev.get(key)
                delta = p["cpu_time"] - prev if prev is not None else 0
                p["cpu"] = min(100.0, max(0.0, delta / 1e7 / dt / self._ncpu * 100)) if dt > 0 else 0.0
                del p["create"]
            self._prev, self._prev_t = cur, now
        return procs


def is_protected(pid: int, name: str, ppid: int = 0) -> bool:
    """Critical Windows processes, the Dashboard itself and its direct children (WebView2 host)."""
    own = os.getpid()
    return pid in (0, 4, own) or ppid == own or name.lower() in _PROTECTED


def terminate(pid: int, name: str) -> dict:
    """Kill `pid` only if it still runs under `name` (guards against PID reuse) and is not critical."""
    if _k32 is None:
        return {"ok": False, "error": "Non pris en charge"}
    current = next((p for p in _processes() if p["pid"] == pid), None)
    if current is None:
        return {"ok": False, "error": "Processus déjà terminé."}
    if current["name"].lower() != name.lower():
        return {"ok": False, "error": "Le PID a changé de programme, action annulée."}
    if is_protected(pid, current["name"], current["ppid"]):
        return {"ok": False, "error": f"{current['name']} est protégé (processus système ou Dashboard)."}
    handle = _k32.OpenProcess(_PROCESS_TERMINATE, False, pid)
    if not handle:
        return {"ok": False, "error": f"Accès refusé (erreur {ctypes.get_last_error()})."}
    try:
        if not _k32.TerminateProcess(handle, 1):
            return {"ok": False, "error": f"Échec (erreur {ctypes.get_last_error()})."}
    finally:
        _k32.CloseHandle(handle)
    return {"ok": True}


def top(procs: list[dict], key: str, n: int = 10) -> list[dict]:
    return sorted((p for p in procs if p["pid"] != 0), key=lambda p: -p[key])[:n]
