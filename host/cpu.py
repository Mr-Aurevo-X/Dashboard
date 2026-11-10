# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Live CPU metrics via PDH: utilisation (total + per logical CPU), frequency, kernel share, scheduler rates."""
from __future__ import annotations

import ctypes
import sys

from memory import perfinfo
from pdh import PdhQuery

_k32 = ctypes.WinDLL("kernel32") if sys.platform == "win32" else None
if _k32 is not None:
    _k32.GetTickCount64.restype = ctypes.c_ulonglong

_KELVIN = 273.15


def _logical_index(instance: str) -> int | None:
    """PDH 'Processor Information' instance 'group,number' → global logical CPU index."""
    group, _, number = instance.partition(",")
    if not group.isdigit() or not number.isdigit():
        return None
    return int(group) * 64 + int(number)


class CpuSampler:
    def __init__(self) -> None:
        self._pdh = PdhQuery({
            "util": r"\Processor Information(*)\% Processor Utility",
            "time": r"\Processor Information(*)\% Processor Time",
            "perf": r"\Processor Information(*)\% Processor Performance",
            "freq": r"\Processor Information(_Total)\Processor Frequency",
            "priv": r"\Processor Information(_Total)\% Privileged Utility",
            "priv_time": r"\Processor Information(_Total)\% Privileged Time",
            "dpc": r"\Processor Information(_Total)\% DPC Time",
            "intr": r"\Processor Information(_Total)\Interrupts/sec",
            "ctx": r"\System\Context Switches/sec",
            "syscalls": r"\System\System Calls/sec",
            "queue": r"\System\Processor Queue Length",
            "temp_hp": r"\Thermal Zone Information(*)\High Precision Temperature",
            "temp": r"\Thermal Zone Information(*)\Temperature",
        })
        self._usage_key = "util" if self._pdh.has("util") else "time"

    def _temperature(self) -> float | None:
        hp = [t / 10 - _KELVIN for t in self._pdh.array("temp_hp").values() if t > 0]
        plain = [t - _KELVIN for t in self._pdh.array("temp").values() if t > 0]
        temps = [t for t in (hp or plain) if 0 < t < 125]
        return round(max(temps), 1) if temps else None

    def sample(self) -> dict:
        with self._pdh.lock:
            if not self._pdh.collect():
                return {"ok": False, "error": "Compteurs PDH indisponibles"}
            usage = self._pdh.array(self._usage_key)
            perf = self._pdh.array("perf")
            nominal = self._pdh.value("freq") or 0.0
            kernel = self._pdh.value("priv" if self._usage_key == "util" else "priv_time") or 0.0
            out = {
                "dpc": self._pdh.value("dpc") or 0.0,
                "intr": self._pdh.value("intr") or 0.0,
                "ctx": self._pdh.value("ctx") or 0.0,
                "syscalls": self._pdh.value("syscalls") or 0.0,
                "queue": self._pdh.value("queue") or 0.0,
                "temp": self._temperature(),
            }
        cores = []
        for name, value in usage.items():
            idx = _logical_index(name)
            if idx is None:
                continue
            core_perf = perf.get(name, 0.0)
            cores.append({"id": idx, "usage": min(100.0, max(0.0, value)), "mhz": round(nominal * core_perf / 100)})
        cores.sort(key=lambda c: c["id"])
        total_perf = perf.get("_Total", 0.0)
        pi = perfinfo()
        return {
            "ok": True,
            "usage": min(100.0, max(0.0, usage.get("_Total", 0.0))),
            "kernel": min(100.0, max(0.0, kernel)),
            "mhz": round(nominal * total_perf / 100),
            "nominal_mhz": round(nominal),
            "cores": cores,
            "uptime_s": int(_k32.GetTickCount64() / 1000) if _k32 is not None else 0,
            "processes": pi.get("processes", 0), "threads": pi.get("threads", 0), "handles": pi.get("handles", 0),
            **out,
        }
