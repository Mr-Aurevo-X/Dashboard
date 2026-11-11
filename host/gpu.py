# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""GPU metrics: NVIDIA NVML (ctypes, nvml.dll from the driver) + vendor-neutral PDH engines / per-process usage."""
from __future__ import annotations

import ctypes
import re
import sys
import threading
from collections import defaultdict
from pathlib import Path

from pdh import PdhQuery

_NVML_SUCCESS = 0
_TEMP_GPU = 0
_THRESHOLDS = {"shutdown": 0, "slowdown": 1, "gpu_max": 3}
_CLOCKS = {"graphics": 0, "sm": 1, "memory": 2, "video": 3}
_THROTTLE = (
    (0x1, "idle", "Au repos"),
    (0x4, "power", "Limite de puissance"),
    (0x8, "hw_slowdown", "Ralentissement matériel"),
    (0x20, "sw_thermal", "Limite thermique (logiciel)"),
    (0x40, "hw_thermal", "Limite thermique (matériel)"),
    (0x80, "power_brake", "Frein d'alimentation"),
    (0x10, "sync_boost", "Sync boost"),
    (0x2, "app_clocks", "Fréquences applicatives"),
    (0x100, "display", "Horloge d'affichage"),
)
_ENGINE_RE = re.compile(r"pid_(\d+)_.*?_eng_(\d+)_engtype_(.+)$", re.IGNORECASE)
_PROC_MEM_RE = re.compile(r"pid_(\d+)_", re.IGNORECASE)
_ENGINE_LABELS = {"3d": "3D", "copy": "Copie", "videodecode": "Décodage vidéo", "videoencode": "Encodage vidéo",
                  "compute": "Calcul", "overlay": "Overlay", "videoprocessing": "Traitement vidéo"}


class _Utilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _Memory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


def _load_nvml() -> ctypes.CDLL | None:
    if sys.platform != "win32":
        return None
    candidates = [Path(r"C:\Windows\System32\nvml.dll"), Path(r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll")]
    for path in candidates:
        if path.is_file():
            try:
                return ctypes.CDLL(str(path))
            except OSError:
                continue
    return None


class _Nvml:
    def __init__(self) -> None:
        self.lib = _load_nvml()
        self.ok = bool(self.lib) and self.lib.nvmlInit_v2() == _NVML_SUCCESS
        self.handles: list[ctypes.c_void_p] = []
        if not self.ok:
            return
        count = ctypes.c_uint(0)
        if self.lib.nvmlDeviceGetCount_v2(ctypes.byref(count)) != _NVML_SUCCESS:
            return
        for i in range(count.value):
            handle = ctypes.c_void_p()
            if self.lib.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(handle)) == _NVML_SUCCESS:
                self.handles.append(handle)

    def uint(self, fn: str, handle, *args) -> int | None:
        out = ctypes.c_uint(0)
        func = getattr(self.lib, fn, None)
        if func is None or func(handle, *args, ctypes.byref(out)) != _NVML_SUCCESS:
            return None
        return out.value

    def _energy(self, handle) -> int | None:
        """Total energy consumed since driver load, in millijoules (unsupported on some GeForce cards)."""
        out = ctypes.c_ulonglong(0)
        func = getattr(self.lib, "nvmlDeviceGetTotalEnergyConsumption", None)
        if func is None or func(handle, ctypes.byref(out)) != _NVML_SUCCESS or not out.value:
            return None
        return out.value

    def text(self, fn: str, handle=None, size: int = 96) -> str:
        buf = ctypes.create_string_buffer(size)
        func = getattr(self.lib, fn, None)
        if func is None:
            return ""
        rc = func(buf, size) if handle is None else func(handle, buf, size)
        return buf.value.decode("utf-8", "ignore") if rc == _NVML_SUCCESS else ""

    def static(self, h) -> dict:
        lo, hi = ctypes.c_uint(0), ctypes.c_uint(0)
        constraints = self.lib.nvmlDeviceGetPowerManagementLimitConstraints(h, ctypes.byref(lo), ctypes.byref(hi))
        return {
            "name": self.text("nvmlDeviceGetName", h),
            "vbios": self.text("nvmlDeviceGetVbiosVersion", h),
            "driver": self.text("nvmlSystemGetDriverVersion"),
            "fans": self.uint("nvmlDeviceGetNumFans", h) or 0,
            "max_clocks": {k: self.uint("nvmlDeviceGetMaxClockInfo", h, v) or 0 for k, v in _CLOCKS.items()},
            "thresholds": {k: self.uint("nvmlDeviceGetTemperatureThreshold", h, v) for k, v in _THRESHOLDS.items()},
            "power_default_w": (self.uint("nvmlDeviceGetPowerManagementDefaultLimit", h) or 0) / 1000,
            "power_min_w": lo.value / 1000 if constraints == _NVML_SUCCESS else 0,
            "power_max_w": hi.value / 1000 if constraints == _NVML_SUCCESS else 0,
            "pcie_max_gen": self.uint("nvmlDeviceGetMaxPcieLinkGeneration", h) or 0,
            "pcie_max_width": self.uint("nvmlDeviceGetMaxPcieLinkWidth", h) or 0,
        }

    def live(self, h) -> dict:
        util = _Utilization()
        mem = _Memory()
        has_util = self.lib.nvmlDeviceGetUtilizationRates(h, ctypes.byref(util)) == _NVML_SUCCESS
        has_mem = self.lib.nvmlDeviceGetMemoryInfo(h, ctypes.byref(mem)) == _NVML_SUCCESS
        enc, dec, period = ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_uint(0)
        has_enc = self.lib.nvmlDeviceGetEncoderUtilization(h, ctypes.byref(enc), ctypes.byref(period)) == _NVML_SUCCESS
        has_dec = self.lib.nvmlDeviceGetDecoderUtilization(h, ctypes.byref(dec), ctypes.byref(period)) == _NVML_SUCCESS
        reasons = ctypes.c_ulonglong(0)
        reasons_fn = getattr(self.lib, "nvmlDeviceGetCurrentClocksEventReasons", None) or self.lib.nvmlDeviceGetCurrentClocksThrottleReasons
        has_reasons = reasons_fn(h, ctypes.byref(reasons)) == _NVML_SUCCESS
        pstate = ctypes.c_int(-1)
        self.lib.nvmlDeviceGetPerformanceState(h, ctypes.byref(pstate))
        fans = [self.uint("nvmlDeviceGetFanSpeed_v2", h, i) for i in range(self.uint("nvmlDeviceGetNumFans", h) or 0)]
        power_mw = self.uint("nvmlDeviceGetPowerUsage", h)
        limit_mw = self.uint("nvmlDeviceGetEnforcedPowerLimit", h)
        return {
            "usage": util.gpu if has_util else None,
            "mem_ctrl": util.memory if has_util else None,
            "vram_total": mem.total if has_mem else 0,
            "vram_used": mem.used if has_mem else 0,
            "temp": self.uint("nvmlDeviceGetTemperature", h, _TEMP_GPU),
            "power_w": power_mw / 1000 if power_mw is not None else None,
            "power_limit_w": limit_mw / 1000 if limit_mw is not None else None,
            "clocks": {k: self.uint("nvmlDeviceGetClockInfo", h, v) or 0 for k, v in _CLOCKS.items()},
            "fans_pct": [f for f in fans if f is not None],
            "pstate": pstate.value,
            "pcie_gen": self.uint("nvmlDeviceGetCurrPcieLinkGeneration", h) or 0,
            "pcie_width": self.uint("nvmlDeviceGetCurrPcieLinkWidth", h) or 0,
            "encoder": enc.value if has_enc else None,
            "decoder": dec.value if has_dec else None,
            "energy_mj": self._energy(h),
            "throttle": [
                {"id": key, "label": label, "on": bool(reasons.value & bit)}
                for bit, key, label in _THROTTLE
            ] if has_reasons else [],
        }


class GpuSampler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._nvml = _Nvml()
        self._static = [self._nvml.static(h) for h in self._nvml.handles] if self._nvml.ok else []
        self._energy_base: dict[int, int] = {}
        self._pdh = PdhQuery({
            "engine": r"\GPU Engine(*)\Utilization Percentage",
            "proc_mem": r"\GPU Process Memory(*)\Dedicated Usage",
        })

    @property
    def nvml(self) -> bool:
        return self._nvml.ok and bool(self._nvml.handles)

    def _engines(self, vram_cap: int) -> tuple[list[dict], dict[int, float], dict[int, int]]:
        """Per engine type load (max over engine instances) + per-process GPU % and dedicated VRAM."""
        with self._pdh.lock:
            self._pdh.collect()
            raw = self._pdh.array("engine")
            mem = self._pdh.array("proc_mem")
        per_engine: dict[tuple[str, str], float] = defaultdict(float)
        per_proc: dict[tuple[int, str], float] = defaultdict(float)
        for name, value in raw.items():
            m = _ENGINE_RE.search(name)
            if not m:
                continue
            pid, eng, etype = int(m.group(1)), m.group(2), m.group(3).lower()
            per_engine[(etype, eng)] += value
            per_proc[(pid, etype)] += value
        engines: dict[str, float] = {}
        for (etype, _eng), value in per_engine.items():
            engines[etype] = max(engines.get(etype, 0.0), min(100.0, value))
        proc_usage: dict[int, float] = {}
        for (pid, _etype), value in per_proc.items():
            proc_usage[pid] = max(proc_usage.get(pid, 0.0), min(100.0, value))
        proc_mem: dict[int, int] = defaultdict(int)
        for name, value in mem.items():
            m = _PROC_MEM_RE.search(name)
            if m and 0 < value <= vram_cap:
                proc_mem[int(m.group(1))] += int(value)
        engine_list = [
            {"id": k, "label": _ENGINE_LABELS.get(k, k.title()), "usage": v}
            for k, v in sorted(engines.items(), key=lambda kv: (kv[0] != "3d", kv[0]))
            if k in _ENGINE_LABELS
        ]
        return engine_list, proc_usage, dict(proc_mem)

    def sample(self, detailed: bool, names: dict[int, str]) -> dict:
        with self._lock:
            gpus = []
            if self.nvml:
                for index, (handle, static) in enumerate(zip(self._nvml.handles, self._static)):
                    live = self._nvml.live(handle)
                    energy = live.pop("energy_mj")
                    if energy:
                        self._energy_base.setdefault(index, energy)
                        live["energy_wh"] = (energy - self._energy_base[index]) / 3_600_000
                    gpus.append({**static, **live, "vendor": "NVIDIA"})
        out: dict = {"ok": True, "nvml": self.nvml, "gpus": gpus}
        if detailed:
            vram_cap = max((g["vram_total"] for g in gpus), default=0) or 1 << 40
            engines, usage, vram = self._engines(vram_cap)
            procs = [
                {"pid": pid, "name": names.get(pid, f"pid {pid}"), "usage": usage.get(pid, 0.0), "vram": vram.get(pid, 0)}
                for pid in set(usage) | set(vram)
                if pid and (usage.get(pid, 0.0) >= 0.1 or vram.get(pid, 0) > 0)
            ]
            procs.sort(key=lambda p: (-p["usage"], -p["vram"]))
            out["engines"] = engines
            out["procs"] = procs[:12]
        return out
