# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Minimal PDH (Performance Data Helper) query wrapper: English counter paths, scalar + wildcard reads."""
from __future__ import annotations

import ctypes
import sys
import threading
from ctypes import wintypes

_PDH_FMT_DOUBLE = 0x200
_PDH_FMT_NOCAP100 = 0x8000
_PDH_MORE_DATA = 0x800007D2
_FMT = _PDH_FMT_DOUBLE | _PDH_FMT_NOCAP100
_VALID = (0, 1)

_pdh = ctypes.WinDLL("pdh") if sys.platform == "win32" else None


class _Item(ctypes.Structure):
    _fields_ = [("name", wintypes.LPWSTR), ("status", wintypes.DWORD), ("value", ctypes.c_double)]


class _Value(ctypes.Structure):
    _fields_ = [("status", wintypes.DWORD), ("value", ctypes.c_double)]


class PdhQuery:
    """Counters that fail to register (missing on this machine) are silently skipped."""

    def __init__(self, paths: dict[str, str]) -> None:
        self.lock = threading.Lock()
        self._query = wintypes.HANDLE()
        self._counters: dict[str, wintypes.HANDLE] = {}
        if _pdh is None or _pdh.PdhOpenQueryW(None, 0, ctypes.byref(self._query)) != 0:
            return
        for key, path in paths.items():
            handle = wintypes.HANDLE()
            if _pdh.PdhAddEnglishCounterW(self._query, path, 0, ctypes.byref(handle)) == 0:
                self._counters[key] = handle
        if self._counters:
            _pdh.PdhCollectQueryData(self._query)

    @property
    def ready(self) -> bool:
        return bool(self._counters)

    def has(self, key: str) -> bool:
        return key in self._counters

    def collect(self) -> bool:
        return self.ready and _pdh.PdhCollectQueryData(self._query) == 0

    def value(self, key: str) -> float | None:
        counter = self._counters.get(key)
        if counter is None:
            return None
        out = _Value()
        if _pdh.PdhGetFormattedCounterValue(counter, _FMT, None, ctypes.byref(out)) != 0 or out.status not in _VALID:
            return None
        return float(out.value)

    def array(self, key: str) -> dict[str, float]:
        counter = self._counters.get(key)
        if counter is None:
            return {}
        size = wintypes.DWORD(0)
        count = wintypes.DWORD(0)
        status = _pdh.PdhGetFormattedCounterArrayW(counter, _FMT, ctypes.byref(size), ctypes.byref(count), None)
        if (status & 0xFFFFFFFF) != _PDH_MORE_DATA or not size.value:
            return {}
        buf = ctypes.create_string_buffer(size.value)
        if _pdh.PdhGetFormattedCounterArrayW(counter, _FMT, ctypes.byref(size), ctypes.byref(count), buf) != 0:
            return {}
        items = ctypes.cast(buf, ctypes.POINTER(_Item))
        return {
            items[i].name: float(items[i].value)
            for i in range(count.value)
            if items[i].status in _VALID and items[i].name
        }
