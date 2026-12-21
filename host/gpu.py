# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""GPU metrics.

NVIDIA cards come from NVML (ctypes, nvml.dll). AMD, Intel and any reading NVML
does not expose come from LibreHardwareMonitor snapshots. DXGI luids tie the
Windows PDH engine counters to one adapter when several GPUs are present.
"""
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
_ENGINE_RE = re.compile(
    r"pid_(\d+)_(?:luid_0x([0-9a-f]+)_0x([0-9a-f]+)_phys_(\d+)_)?eng_(\d+)_engtype_(.+)$",
    re.IGNORECASE,
)
_PROC_MEM_RE = re.compile(
    r"pid_(\d+)(?:_luid_0x([0-9a-f]+)_0x([0-9a-f]+)_phys_(\d+))?",
    re.IGNORECASE,
)
_NONE_FIELDS = (
    "usage", "mem_ctrl", "temp", "hotspot", "mem_junction", "power_w", "power_limit_w",
    "encoder", "decoder", "voltage", "pcie_rx", "pcie_tx", "energy_wh",
)
_VENDOR_ID = {"NVIDIA": 0x10DE, "AMD": 0x1002, "Intel": 0x8086}
_MIN_DEDICATED = 64 * 1024 * 1024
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
        self.init_rc: int | None = None if not self.lib else int(self.lib.nvmlInit_v2())
        self.count_rc: int | None = None
        self.ok = self.init_rc == _NVML_SUCCESS
        self.handles: list[ctypes.c_void_p] = []
        if not self.ok:
            return
        count = ctypes.c_uint(0)
        self.count_rc = int(self.lib.nvmlDeviceGetCount_v2(ctypes.byref(count)))
        if self.count_rc != _NVML_SUCCESS:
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

    def rc(self, fn: str, handle) -> int | None:
        """Raw NVML return code of a one-value query (3 = not supported), for the diagnostic export."""
        func = getattr(self.lib, fn, None)
        if func is None:
            return None
        out = ctypes.c_ulonglong(0)
        return int(func(handle, ctypes.byref(out)))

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
            "max_clocks": {k: self.uint("nvmlDeviceGetMaxClockInfo", h, v) for k, v in _CLOCKS.items()},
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
            "vram_used": mem.used if has_mem else None,
            "temp": self.uint("nvmlDeviceGetTemperature", h, _TEMP_GPU),
            "power_w": power_mw / 1000 if power_mw is not None else None,
            "power_limit_w": limit_mw / 1000 if limit_mw is not None else None,
            "clocks": {k: self.uint("nvmlDeviceGetClockInfo", h, v) for k, v in _CLOCKS.items()},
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


def _norm_gpu_name(name: str) -> str:
    text = name.lower().replace("(r)", " ").replace("(tm)", " ")
    for token in ("nvidia", "amd", "intel", "corporation"):
        text = text.replace(token, " ")
    return re.sub(r"[^a-z0-9]+", "", text)


def _names_match(left: str, right: str) -> bool:
    a, b = _norm_gpu_name(left), _norm_gpu_name(right)
    return bool(a and b and (a == b or a in b or b in a))


def _clock(table: dict, *keys: str):
    for key in keys:
        value = table.get(key)
        if value:
            return value
    return None


def nvml_view(index: int, raw: dict) -> dict:
    """Canonical card record from one NVML sample. Missing counters stay None, not zero."""
    clocks = raw.get("clocks") or {}
    max_clocks = raw.get("max_clocks") or {}
    pstate = raw.get("pstate")
    return {
        "id": f"nvml:{index}",
        "name": raw.get("name") or "NVIDIA",
        "vendor": "NVIDIA",
        "integrated": False,
        "source": "nvml",
        "driver": raw.get("driver") or "",
        "vbios": raw.get("vbios") or "",
        "usage": raw.get("usage"),
        "mem_ctrl": raw.get("mem_ctrl"),
        "vram_total": raw.get("vram_total") or 0,
        "vram_used": raw.get("vram_used"),
        "vram_shared_total": 0,
        "vram_shared_used": None,
        "temp": raw.get("temp"),
        "hotspot": None,
        "mem_junction": None,
        "power_w": raw.get("power_w"),
        "power_limit_w": raw.get("power_limit_w"),
        "power_default_w": raw.get("power_default_w") or 0,
        "power_min_w": raw.get("power_min_w") or 0,
        "power_max_w": raw.get("power_max_w") or 0,
        "clocks": {
            "graphics": _clock(clocks, "graphics"),
            "memory": _clock(clocks, "memory"),
            "soc": None,
            "shader": _clock(clocks, "sm", "shader"),
            "sm": _clock(clocks, "sm", "shader"),
            "video": _clock(clocks, "video"),
        },
        "max_clocks": {
            "graphics": _clock(max_clocks, "graphics"),
            "memory": _clock(max_clocks, "memory"),
            "sm": _clock(max_clocks, "sm"),
            "video": _clock(max_clocks, "video"),
        },
        "fans_pct": list(raw.get("fans_pct") or []),
        "fan_rpm": [],
        "pstate": -1 if pstate is None else pstate,
        "pcie_gen": raw.get("pcie_gen") or 0,
        "pcie_width": raw.get("pcie_width") or 0,
        "pcie_max_gen": raw.get("pcie_max_gen") or 0,
        "pcie_max_width": raw.get("pcie_max_width") or 0,
        "encoder": raw.get("encoder"),
        "decoder": raw.get("decoder"),
        "voltage": None,
        "pcie_rx": None,
        "pcie_tx": None,
        "energy_wh": raw.get("energy_wh"),
        "thresholds": dict(raw.get("thresholds") or {}),
        "throttle": list(raw.get("throttle") or []),
        "luid": "",
        "lhm_engines": [],
    }


def _copy_gpu(gpu: dict) -> dict:
    out = dict(gpu)
    out["clocks"] = dict(gpu.get("clocks") or {})
    out["max_clocks"] = dict(gpu.get("max_clocks") or {})
    out["thresholds"] = dict(gpu.get("thresholds") or {})
    out["fans_pct"] = list(gpu.get("fans_pct") or [])
    out["fan_rpm"] = list(gpu.get("fan_rpm") or [])
    out["throttle"] = list(gpu.get("throttle") or [])
    out["lhm_engines"] = list(gpu.get("lhm_engines") or [])
    return out


def _overlay_lhm(nvml: dict, lhm: dict) -> dict:
    """NVML wins. LHM only fills counters NVML left empty."""
    out = _copy_gpu(nvml)
    for key in _NONE_FIELDS:
        if out.get(key) is None and lhm.get(key) is not None:
            out[key] = lhm[key]
    if not out["vram_total"] and lhm.get("vram_total"):
        out["vram_total"] = lhm["vram_total"]
        out["vram_used"] = lhm.get("vram_used")
    elif out.get("vram_used") is None and lhm.get("vram_used") is not None:
        out["vram_used"] = lhm["vram_used"]
    if not out["vram_shared_total"] and lhm.get("vram_shared_total"):
        out["vram_shared_total"] = lhm["vram_shared_total"]
    if out.get("vram_shared_used") is None and lhm.get("vram_shared_used") is not None:
        out["vram_shared_used"] = lhm["vram_shared_used"]
    for key in ("power_default_w", "power_min_w", "power_max_w", "pcie_gen", "pcie_width", "pcie_max_gen", "pcie_max_width"):
        if not out.get(key) and lhm.get(key):
            out[key] = lhm[key]
    if out.get("pstate", -1) < 0 and lhm.get("pstate", -1) >= 0:
        out["pstate"] = lhm["pstate"]
    if not out["driver"]:
        out["driver"] = lhm.get("driver") or ""
    if not out["vbios"]:
        out["vbios"] = lhm.get("vbios") or ""
    if not out["fans_pct"]:
        out["fans_pct"] = list(lhm.get("fans_pct") or [])
    if not out["fan_rpm"]:
        out["fan_rpm"] = list(lhm.get("fan_rpm") or [])
    if not out["throttle"]:
        out["throttle"] = list(lhm.get("throttle") or [])
    if not out["thresholds"]:
        out["thresholds"] = dict(lhm.get("thresholds") or {})
    for table in ("clocks", "max_clocks"):
        dst = out[table]
        for key, value in (lhm.get(table) or {}).items():
            if value and not dst.get(key):
                dst[key] = value
    if not out["lhm_engines"]:
        out["lhm_engines"] = list(lhm.get("lhm_engines") or [])
    if lhm.get("id"):
        out["id"] = lhm["id"]
    out["source"] = "nvml"
    return out


def _attach_adapters(gpus: list[dict], adapters: list[dict]) -> None:
    used: set[int] = set()

    def take(gpu: dict, index: int) -> None:
        adapter = adapters[index]
        used.add(index)
        gpu["luid"] = adapter.get("luid") or ""
        if not gpu["vram_total"] and adapter.get("dedicated", 0) >= _MIN_DEDICATED:
            gpu["vram_total"] = adapter["dedicated"]
        if not gpu["vram_shared_total"] and adapter.get("shared"):
            gpu["vram_shared_total"] = adapter["shared"]

    for gpu in gpus:
        for index, adapter in enumerate(adapters):
            if index not in used and _names_match(gpu.get("name", ""), adapter.get("name", "")):
                take(gpu, index)
                break
    for gpu in gpus:
        if gpu.get("luid"):
            continue
        vendor = _VENDOR_ID.get(gpu.get("vendor") or "")
        hits = [i for i, adapter in enumerate(adapters) if i not in used and adapter.get("vendor_id") == vendor]
        if len(hits) == 1:
            take(gpu, hits[0])


_PCI_DEV_RE = re.compile(r"DEV_([0-9A-F]{4})", re.IGNORECASE)
_LHM_DEV_RE = re.compile(r"^/gpu-[a-z-]+/0x([0-9a-f]{4})$", re.IGNORECASE)


def _gpu_pci_dev(gpu: dict) -> str:
    """PCI device id LHM put in the card id: /gpu-intel/0x56B0, or DEV_A788 inside an iGPU path."""
    gid = gpu.get("id") or ""
    match = _LHM_DEV_RE.match(gid) or _PCI_DEV_RE.search(gid.replace("%26", "&"))
    return match.group(1).upper() if match else ""


def _attach_drivers(gpus: list[dict], drivers: list[dict]) -> None:
    """Driver version from the registry for cards NVML does not cover (AMD, Intel)."""
    used: set[int] = set()
    for gpu in gpus:
        if gpu.get("driver"):
            continue
        dev = _gpu_pci_dev(gpu)
        hit = next((
            i for i, d in enumerate(drivers)
            if i not in used and dev and (m := _PCI_DEV_RE.search(d.get("MatchingDeviceId") or "")) and m.group(1).upper() == dev
        ), None)
        if hit is None:
            hit = next((
                i for i, d in enumerate(drivers)
                if i not in used and _norm_gpu_name(d.get("DriverDesc") or "") == _norm_gpu_name(gpu.get("name") or "")
            ), None)
        if hit is not None and drivers[hit].get("DriverVersion"):
            used.add(hit)
            gpu["driver"] = str(drivers[hit]["DriverVersion"])


def _registry_drivers() -> list[dict]:
    import diagnostic  # noqa: PLC0415 — registry reader lives there

    return diagnostic.display_drivers()


def combine_gpus(
    nvml_gpus: list[dict], lhm_gpus: list[dict], adapters: list[dict] | None = None, drivers: list[dict] | None = None,
) -> list[dict]:
    """NVML cards first, LHM fills the gaps and adds AMD / Intel. Integrated GPUs sort last."""
    used: set[int] = set()
    paired: list[tuple[dict, dict | None]] = []
    for nvml in nvml_gpus:
        match = next((
            i for i, lhm in enumerate(lhm_gpus)
            if i not in used and lhm.get("vendor") == "NVIDIA" and _names_match(nvml.get("name", ""), lhm.get("name", ""))
        ), None)
        if match is not None:
            used.add(match)
        paired.append((nvml, None if match is None else lhm_gpus[match]))
    left_nv = [i for i, (_nvml, lhm) in enumerate(paired) if lhm is None]
    left_lhm = [i for i, lhm in enumerate(lhm_gpus) if i not in used and lhm.get("vendor") == "NVIDIA"]
    if len(left_nv) == 1 and len(left_lhm) == 1:
        paired[left_nv[0]] = (paired[left_nv[0]][0], lhm_gpus[left_lhm[0]])
        used.add(left_lhm[0])
    out = [_overlay_lhm(nvml, lhm) if lhm else _copy_gpu(nvml) for nvml, lhm in paired]
    out.extend(_copy_gpu(lhm) for i, lhm in enumerate(lhm_gpus) if i not in used)
    _attach_adapters(out, adapters or [])
    _attach_drivers(out, drivers or [])
    out.sort(key=lambda gpu: bool(gpu.get("integrated")))
    return out


def _luid_key(high: int, low: int) -> str:
    return f"{high & 0xFFFFFFFF:08x}:{low & 0xFFFFFFFF:08x}"


def _counter_luid(high: str | None, low: str | None) -> str:
    if not high or not low:
        return ""
    return _luid_key(int(high, 16), int(low, 16))


def _engine_rows(per_engine: dict[tuple[str, str], float]) -> list[dict]:
    engines: dict[str, float] = {}
    for (etype, _eng), value in per_engine.items():
        engines[etype] = max(engines.get(etype, 0.0), min(100.0, value))
    return [
        {"id": key, "label": _ENGINE_LABELS[key], "usage": value}
        for key, value in sorted(engines.items(), key=lambda kv: (kv[0] != "3d", kv[0]))
        if key in _ENGINE_LABELS
    ]


def _proc_rows(per_proc: dict[tuple[int, str], float], per_mem: dict[int, int], names: dict[int, str]) -> list[dict]:
    usage: dict[int, float] = {}
    for (pid, _etype), value in per_proc.items():
        usage[pid] = max(usage.get(pid, 0.0), min(100.0, value))
    procs = [
        {"pid": pid, "name": names.get(pid, f"pid {pid}"), "usage": usage.get(pid, 0.0), "vram": per_mem.get(pid, 0)}
        for pid in set(usage) | set(per_mem)
        if pid and (usage.get(pid, 0.0) >= 0.1 or per_mem.get(pid, 0) > 0)
    ]
    procs.sort(key=lambda row: (-row["usage"], -row["vram"]))
    return procs[:12]


def partition_activity(engine_raw: dict[str, float], mem_raw: dict[str, float], names: dict[int, str], caps: dict[str, int]) -> dict[str, dict]:
    """Split PDH GPU counters by adapter LUID. Key ``*`` is the whole machine."""
    engines: dict[str, dict[tuple[str, str], float]] = defaultdict(lambda: defaultdict(float))
    procs: dict[str, dict[tuple[int, str], float]] = defaultdict(lambda: defaultdict(float))
    memory: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    for name, value in engine_raw.items():
        match = _ENGINE_RE.search(name)
        if not match:
            continue
        pid, etype = int(match.group(1)), match.group(6).lower()
        eng = match.group(5)
        luid = _counter_luid(match.group(2), match.group(3))
        for bucket in ("*", luid) if luid else ("*",):
            engines[bucket][(etype, eng)] += value
            procs[bucket][(pid, etype)] += value
    default_cap = caps.get("*", 1 << 40)
    for name, value in mem_raw.items():
        match = _PROC_MEM_RE.search(name)
        if not match:
            continue
        pid = int(match.group(1))
        luid = _counter_luid(match.group(2), match.group(3))
        for bucket in ("*", luid) if luid else ("*",):
            cap = default_cap if bucket == "*" else caps.get(bucket, default_cap)
            if 0 < value <= cap:
                memory[bucket][pid] += int(value)
    return {
        key: {"engines": _engine_rows(engines[key]), "procs": _proc_rows(procs[key], memory[key], names)}
        for key in set(engines) | set(procs) | set(memory)
    }


def activity_for(gpu: dict, parts: dict[str, dict], count: int) -> dict | None:
    luid = gpu.get("luid") or ""
    if luid and luid in parts:
        return parts[luid]
    # One card, or a luid that did not match any counter: keep the machine-wide view.
    if count == 1 and "*" in parts:
        return parts["*"]
    if luid:
        return {"engines": [], "procs": []}
    return None


def _publish(gpu: dict, activity: dict | None, detailed: bool) -> dict:
    out = dict(gpu)
    lhm_engines = list(out.pop("lhm_engines", []) or [])
    out.pop("luid", None)
    if detailed:
        pdh_engines = list((activity or {}).get("engines") or [])
        out["engines"] = pdh_engines or lhm_engines
        out["procs"] = list((activity or {}).get("procs") or [])
    return out


class _Guid(ctypes.Structure):
    _fields_ = [
        ("Data1", ctypes.c_ulong),
        ("Data2", ctypes.c_ushort),
        ("Data3", ctypes.c_ushort),
        ("Data4", ctypes.c_ubyte * 8),
    ]


class _Luid(ctypes.Structure):
    _fields_ = [("LowPart", ctypes.c_ulong), ("HighPart", ctypes.c_long)]


class _AdapterDesc(ctypes.Structure):
    _fields_ = [
        ("Description", ctypes.c_wchar * 128),
        ("VendorId", ctypes.c_uint),
        ("DeviceId", ctypes.c_uint),
        ("SubSysId", ctypes.c_uint),
        ("Revision", ctypes.c_uint),
        ("DedicatedVideoMemory", ctypes.c_size_t),
        ("DedicatedSystemMemory", ctypes.c_size_t),
        ("SharedSystemMemory", ctypes.c_size_t),
        ("AdapterLuid", _Luid),
        ("Flags", ctypes.c_uint),
    ]


def _guid(text: str) -> _Guid:
    compact = text.replace("-", "")
    return _Guid(
        int(compact[0:8], 16),
        int(compact[8:12], 16),
        int(compact[12:16], 16),
        (ctypes.c_ubyte * 8)(*bytes.fromhex(compact[16:])),
    )


def _com_method(vtbl, index: int, restype, *argtypes):
    address = ctypes.cast(vtbl[index], ctypes.c_void_p).value
    if not address:
        raise OSError("pointeur COM nul")
    return ctypes.WINFUNCTYPE(restype, *argtypes)(address)


def _dxgi_adapters() -> list[dict]:
    """Adapter name, PCI vendor and LUID. Empty when DXGI is not there (non-Windows, or a driver error)."""
    if sys.platform != "win32":
        return []
    try:
        ole = ctypes.WinDLL("ole32")
        ole.CoInitializeEx.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
        ole.CoInitializeEx.restype = ctypes.c_long
        ole.CoInitializeEx(None, 2)
        dxgi = ctypes.WinDLL("dxgi")
        dxgi.CreateDXGIFactory1.argtypes = [ctypes.POINTER(_Guid), ctypes.POINTER(ctypes.c_void_p)]
        dxgi.CreateDXGIFactory1.restype = ctypes.c_long
        factory = ctypes.c_void_p()
        iid = _guid("770aae78-f26f-4dba-a829-253c83d1b387")
        if dxgi.CreateDXGIFactory1(ctypes.byref(iid), ctypes.byref(factory)) != 0 or not factory:
            return []
        vtbl = ctypes.cast(ctypes.cast(factory, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
        enum_adapters = _com_method(vtbl, 12, ctypes.c_long, ctypes.c_void_p, ctypes.c_uint, ctypes.POINTER(ctypes.c_void_p))
        release_factory = _com_method(vtbl, 2, ctypes.c_ulong, ctypes.c_void_p)
        found = []
        for index in range(16):
            adapter = ctypes.c_void_p()
            if enum_adapters(factory, index, ctypes.byref(adapter)) != 0 or not adapter:
                break
            avtbl = ctypes.cast(ctypes.cast(adapter, ctypes.POINTER(ctypes.c_void_p))[0], ctypes.POINTER(ctypes.c_void_p))
            get_desc = _com_method(avtbl, 10, ctypes.c_long, ctypes.c_void_p, ctypes.POINTER(_AdapterDesc))
            release = _com_method(avtbl, 2, ctypes.c_ulong, ctypes.c_void_p)
            desc = _AdapterDesc()
            if get_desc(adapter, ctypes.byref(desc)) == 0 and not (int(desc.Flags) & 2):
                name = str(desc.Description).strip()
                if name and "basic render" not in name.lower():
                    found.append({
                        "name": name,
                        "vendor_id": int(desc.VendorId),
                        "luid": _luid_key(int(desc.AdapterLuid.HighPart), int(desc.AdapterLuid.LowPart)),
                        "dedicated": int(desc.DedicatedVideoMemory),
                        "shared": int(desc.SharedSystemMemory),
                    })
            release(adapter)
        release_factory(factory)
        return found
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return []


class GpuSampler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._nvml = _Nvml()
        self._static = [self._nvml.static(h) for h in self._nvml.handles] if self._nvml.ok else []
        self._energy_base: dict[int, int] = {}
        self._adapters: list[dict] = []
        self._adapter_tries = 0
        self._drivers: list[dict] | None = None
        self._pdh = PdhQuery({
            "engine": r"\GPU Engine(*)\Utilization Percentage",
            "proc_mem": r"\GPU Process Memory(*)\Dedicated Usage",
        })

    @property
    def nvml(self) -> bool:
        return self._nvml.ok and bool(self._nvml.handles)

    def diag(self) -> dict:
        """What NVML and DXGI report, for the diagnostic export. DXGI is asked again, not cached."""
        nv = self._nvml
        with self._lock:
            static = [dict(s) for s in self._static]
        return {
            "nvml": {
                "dll_found": bool(nv.lib),
                "init_rc": nv.init_rc,
                "count_rc": nv.count_rc,
                "devices": len(nv.handles),
                "static": static,
                "power_rc": [
                    {fn: nv.rc(fn, h) for fn in ("nvmlDeviceGetPowerUsage", "nvmlDeviceGetTotalEnergyConsumption")}
                    for h in nv.handles
                ],
            },
            "adapters": _dxgi_adapters(),
        }

    def _adapter_list(self) -> list[dict]:
        if self._adapters or self._adapter_tries >= 5:
            return self._adapters
        self._adapter_tries += 1
        self._adapters = _dxgi_adapters()
        return self._adapters

    def _driver_list(self) -> list[dict]:
        if self._drivers is None:
            try:
                self._drivers = _registry_drivers()
            except OSError:
                self._drivers = []
        return self._drivers

    def sample(self, detailed: bool, names: dict[int, str], lhm_gpus: list[dict] | None = None) -> dict:
        with self._lock:
            nvml = []
            if self.nvml:
                for index, (handle, static) in enumerate(zip(self._nvml.handles, self._static)):
                    live = self._nvml.live(handle)
                    energy = live.pop("energy_mj")
                    if energy:
                        self._energy_base.setdefault(index, energy)
                        live["energy_wh"] = (energy - self._energy_base[index]) / 3_600_000
                    else:
                        live["energy_wh"] = None
                    nvml.append(nvml_view(index, {**static, **live, "vendor": "NVIDIA"}))
            gpus = combine_gpus(nvml, list(lhm_gpus or []), self._adapter_list(), self._driver_list())
        parts: dict[str, dict] = {}
        if detailed:
            with self._pdh.lock:
                self._pdh.collect()
                raw = self._pdh.array("engine")
                mem = self._pdh.array("proc_mem")
            caps = {"*": max((g["vram_total"] or g.get("vram_shared_total") or 0 for g in gpus), default=0) or (1 << 40)}
            for gpu in gpus:
                if gpu.get("luid"):
                    caps[gpu["luid"]] = gpu["vram_total"] or gpu.get("vram_shared_total") or caps["*"]
            parts = partition_activity(raw, mem, names, caps)
        # Without a DXGI luid the PDH counters cannot be split, so every card shows the machine total.
        unbound = detailed and len(gpus) > 1 and not any(gpu.get("luid") for gpu in gpus)
        published = []
        for gpu in gpus:
            if not detailed:
                activity = None
            elif unbound:
                activity = parts.get("*")
            else:
                activity = activity_for(gpu, parts, len(gpus))
            item = _publish(gpu, activity, detailed)
            if unbound and "*" in parts:
                item["activity_shared"] = True
            published.append(item)
        out: dict = {"ok": True, "nvml": self.nvml, "gpus": published}
        if detailed:
            rollup = parts.get("*", {"engines": [], "procs": []})
            out["engines"] = rollup["engines"]
            out["procs"] = rollup["procs"]
        return out
