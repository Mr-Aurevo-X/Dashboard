# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Hardware sensors via LibreHardwareMonitorLib (pythonnet, PawnIO driver): temps, fans, voltages, power.

Opening the library takes several seconds, so it runs on a background thread and the API only
reads the latest snapshot. Read-only: fan duty cycles are never written.
"""
from __future__ import annotations

import atexit
import hashlib
import os
import re
import sys
import threading
from pathlib import Path

_INTERVAL_S = 1.0
_CCD_RE = re.compile(r"^CCD\s*\d+", re.IGNORECASE)
_CORE_RE = re.compile(r"core #(\d+)", re.IGNORECASE)
_CPU_TEMP_NAMES = ("core (tctl/tdie)", "cpu package", "core (tctl)", "tdie", "core max", "core average")
_CPU_POWER_NAMES = ("package", "cpu package")
_CPU_VCORE_NAMES = ("core (svi2 tfn)", "core (svi3 tfn)", "cpu core")
_CPU_SOC_NAMES = ("soc (svi2 tfn)", "soc (svi3 tfn)")
_SVI_INVALID_V = 1.549
_BOARD_VOLTAGES = {
    "+12v": 12.0, "+5v": 5.0, "+3.3v": 3.3, "3vcc": 3.3, "avcc3": 3.3, "avcc": 3.3,
    "vsb": 3.3, "3vsb": 3.3, "cmos battery": 3.0, "vbat": 3.0, "vcore": None,
}
_GPU_KINDS = ("GpuNvidia", "GpuAmd", "GpuIntel")
_GPU_VENDOR = {"GpuNvidia": "NVIDIA", "GpuAmd": "AMD", "GpuIntel": "Intel"}
# Discrete names that must not be tagged as an iGPU. "Radeon Graphics" (no RX / HD) is the APU.
_DISCRETE_GPU = re.compile(
    r"\b(RX|Radeon\s+Pro|Radeon\s+HD|Radeon\s+R[579]|Radeon\s+VII|Arc|GeForce|Quadro|RTX|GTX|Tesla|Titan|FirePro|Instinct)\b",
    re.IGNORECASE,
)
_POWER_AS_LOAD = frozenset({"gpu power", "gpu board power"})
_ENGINE_LOADS = (
    ("3d", "3D", frozenset({"3d"})),
    ("copy", "Copie", frozenset({"copy"})),
    ("videodecode", "Décodage vidéo", frozenset({"video decode"})),
    ("videoencode", "Encodage vidéo", frozenset({"video encode"})),
    ("compute", "Calcul", frozenset({"compute", "render/compute"})),
    ("overlay", "Overlay", frozenset({"overlay"})),
    ("videoprocessing", "Traitement vidéo", frozenset({"video processing", "media"})),
)
_MIB = 1024 * 1024
# Generic NCT6687D map (MSI boards): these labels are guesses and read ~40 °C too high on e.g. B450M-A PRO MAX II.
_UNRELIABLE_TEMPS = {"/lpc/nct6687d": frozenset({"vrm mos", "pch", "pcie x1"})}
# Above these a reading is a driver glitch, not a value: Intel Arc Pro A30M (IGCL) reports 8532 MHz,
# 5.12 V and a fan-less "GPU Fan" whose max is 358 million rpm. Fastest GPUs boost to ~3.2 GHz.
_MAX_GPU_CLOCK_MHZ = 4000.0
_MAX_GPU_VOLT = 2.0
_MAX_FAN_RPM = 20000.0
_GROUPS = {"Cpu": "cpu", "Memory": "memory", "Motherboard": "board", "SuperIO": "board", "EmbeddedController": "board"}


def _group(kind: str) -> str:
    if kind in _GPU_KINDS:
        return "gpu"
    return _GROUPS.get(kind, "other")


def _pick(sensors: list[dict], names: tuple[str, ...]) -> dict | None:
    by_name = {s["name"].lower(): s for s in sensors}
    return next((by_name[n] for n in names if n in by_name and by_name[n]["value"] is not None), None)


def _val(sensor: dict | None) -> float | None:
    return None if sensor is None else sensor["value"]


def _unreliable(sensor: dict) -> bool:
    name = sensor["name"].lower()
    return any(sensor["id"].startswith(prefix) and name in names for prefix, names in _UNRELIABLE_TEMPS.items())


def _svi(sensor: dict | None) -> float | None:
    """AMD SVI2/SVI3 reports VID code 0 (= 1.55 V) on a torn read: treat it as missing."""
    value = _val(sensor)
    return None if not value or value >= _SVI_INVALID_V else value


def _pos(sensor: dict | None) -> float | None:
    """Drop 0: without its driver LHM still lists the sensor and reports 0."""
    value = _val(sensor)
    return None if value is None or value <= 0 else value


def _gpu_clock(sensor: dict | None) -> float | None:
    value = _pos(sensor)
    return None if value is None or value > _MAX_GPU_CLOCK_MHZ else value


def _gpu_volt(sensor: dict | None) -> float | None:
    value = _pos(sensor)
    return None if value is None or value > _MAX_GPU_VOLT else value


def _real_fan(sensor: dict) -> bool:
    """A reading (or LHM's running max) no fan can reach means the sensor is not a fan."""
    return all(v is None or v <= _MAX_FAN_RPM for v in (sensor.get("value"), sensor.get("max")))


def _shown_fan(sensor: dict, laptop: bool) -> bool:
    """On a laptop a GPU has no fan of its own: a GPU "fan" that never turned since start (LHM max 0)
    is a driver placeholder (Intel Arc Pro A30M). On a desktop a stopped fan is a real zero-rpm fan."""
    if not _real_fan(sensor):
        return False
    if laptop and (sensor.get("group") == "gpu" or sensor.get("kind") in _GPU_KINDS):
        return any(v for v in (sensor.get("value"), sensor.get("max")))
    return True


def _device_key(sensor_id: str) -> str:
    parts = [p for p in sensor_id.split("/") if p]
    if len(parts) >= 2:
        return f"/{parts[0]}/{parts[1]}"
    return sensor_id


def _load_key(name: str) -> str:
    return re.sub(r"\s+", " ", name.lower().replace("d3d", " ").replace("gpu", " ")).strip()


def _mb(sensor: dict | None) -> int:
    value = _val(sensor)
    if value is None or value <= 0:
        return 0
    return int(value * _MIB)


def _integrated_gpu(vendor: str, name: str, device_id: str) -> bool:
    if "integrated" in device_id.lower():
        return True
    if vendor == "NVIDIA" or _DISCRETE_GPU.search(name):
        return False
    return vendor in ("AMD", "Intel")


def _engine_loads(loads: list[dict]) -> list[dict]:
    by_key: dict[str, float] = {}
    for sensor in loads:
        if sensor["value"] is None:
            continue
        key = _load_key(sensor["name"])
        by_key[key] = max(by_key.get(key, 0.0), min(100.0, sensor["value"]))
    rows = []
    for eng_id, label, keys in _ENGINE_LOADS:
        hits = [by_key[k] for k in keys if k in by_key]
        if hits:
            rows.append({"id": eng_id, "label": label, "usage": max(hits)})
    return rows


def gpu_devices(sensors: list[dict], laptop: bool = False) -> list[dict]:
    """One snapshot per GPU LibreHardwareMonitor enumerated (NVIDIA, AMD or Intel)."""
    groups: dict[str, list[dict]] = {}
    for sensor in sensors:
        if sensor.get("group") != "gpu" and sensor.get("kind") not in _GPU_KINDS:
            continue
        groups.setdefault(_device_key(sensor.get("id", "")), []).append(sensor)
    devices = []
    for key, rows in groups.items():
        kind = rows[0].get("kind", "")
        vendor = _GPU_VENDOR.get(kind, "")
        name = rows[0].get("hw") or vendor or "GPU"
        loads = [s for s in rows if s["type"] == "Load" and s["name"].lower() not in _POWER_AS_LOAD]
        temps = [s for s in rows if s["type"] == "Temperature"]
        clocks = [s for s in rows if s["type"] == "Clock"]
        powers = [s for s in rows if s["type"] == "Power"]
        volts = [s for s in rows if s["type"] == "Voltage"]
        small = [s for s in rows if s["type"] == "SmallData"]
        throughput = [s for s in rows if s["type"] == "Throughput"]
        core = _pick(temps, ("gpu core",))
        if core is not None:
            temp = _pos(core)
        else:
            temp = next((
                _pos(s) for s in temps
                if _pos(s) is not None and not s["name"].lower().startswith(("gpu vr", "gpu plx", "gpu hot spot"))
            ), None) or _pos(_pick(temps, ("gpu hot spot",)))
        mem_total = _pick(small, ("gpu memory total",)) or _pick(small, ("d3d dedicated memory total",))
        mem_used = _pick(small, ("gpu memory used",)) or _pick(small, ("d3d dedicated memory used",))
        shared_total = _pick(small, ("d3d shared memory total",))
        shared_used = _pick(small, ("d3d shared memory used",))
        usage = _val(_pick(loads, ("gpu core",)))
        if usage is None:
            usage = next((s["value"] for s in loads if s["value"] is not None and _load_key(s["name"]) == "3d"), None)
        if usage is None:
            usage = next((s["value"] for s in loads if s["value"] is not None and _load_key(s["name"]) == "render/compute"), None)
        mem_ctrl = _val(_pick(loads, ("gpu memory controller",)))
        if mem_ctrl is None and vendor != "NVIDIA":
            mem_ctrl = _val(_pick(loads, ("gpu memory",)))
        encoder = next((s["value"] for s in loads if s["value"] is not None and "video encode" in _load_key(s["name"])), None)
        decoder = next((s["value"] for s in loads if s["value"] is not None and "video decode" in _load_key(s["name"])), None)
        devices.append({
            "id": key,
            "name": name,
            "vendor": vendor,
            "integrated": _integrated_gpu(vendor, name, key),
            "source": "lhm",
            "driver": "",
            "vbios": "",
            "usage": None if usage is None else min(100.0, max(0.0, usage)),
            "mem_ctrl": None if mem_ctrl is None else min(100.0, max(0.0, mem_ctrl)),
            "vram_total": _mb(mem_total),
            "vram_used": None if mem_used is None else _mb(mem_used),
            "vram_shared_total": _mb(shared_total),
            "vram_shared_used": None if shared_used is None else _mb(shared_used),
            "temp": temp,
            "hotspot": _pos(_pick(temps, ("gpu hot spot",))),
            "mem_junction": _pos(_pick(temps, ("gpu memory junction",))) or _pos(_pick(temps, ("gpu memory",))),
            "power_w": _pos(_pick(powers, ("gpu package", "gpu ppt", "gpu power", "gpu total", "gpu core"))),
            "power_limit_w": None,
            "power_default_w": 0,
            "power_min_w": 0,
            "power_max_w": 0,
            "clocks": {
                "graphics": _gpu_clock(_pick(clocks, ("gpu core",))) or _gpu_clock(_pick(clocks, ("gpu shader",))),
                "memory": _pos(_pick(clocks, ("gpu memory",))),
                "soc": _gpu_clock(_pick(clocks, ("gpu soc",))),
                "shader": _gpu_clock(_pick(clocks, ("gpu shader",))),
                "sm": _gpu_clock(_pick(clocks, ("gpu shader",))),
                "video": _gpu_clock(_pick(clocks, ("gpu video",))),
            },
            "max_clocks": {},
            "fans_pct": [
                s["value"] for s in rows
                if s["type"] == "Control" and s["value"] is not None and (
                    s["name"].lower().startswith("gpu fan") or s["name"].lower() == "gpu"
                )
            ],
            "fan_rpm": [s["value"] for s in rows if s["type"] == "Fan" and s["value"] is not None and _shown_fan(s, laptop)],
            "pstate": -1,
            "pcie_gen": 0,
            "pcie_width": 0,
            "pcie_max_gen": 0,
            "pcie_max_width": 0,
            "encoder": None if encoder is None else min(100.0, max(0.0, encoder)),
            "decoder": None if decoder is None else min(100.0, max(0.0, decoder)),
            "voltage": _gpu_volt(_pick(volts, ("gpu core voltage", "gpu core"))),
            "pcie_rx": _val(_pick(throughput, ("gpu pcie rx",))),
            "pcie_tx": _val(_pick(throughput, ("gpu pcie tx",))),
            "energy_wh": None,
            "thresholds": {},
            "throttle": [],
            "luid": "",
            "lhm_engines": _engine_loads(loads),
        })
    return devices


def primary_gpu(devices: list[dict]) -> dict | None:
    """Discrete card when one is present, otherwise the only (integrated) GPU."""
    return next((d for d in devices if not d.get("integrated")), devices[0] if devices else None)


def legacy_gpu(devices: list[dict]) -> dict:
    """Shape historically published as sensors.gpu (one card, supplemental fields)."""
    primary = primary_gpu(devices)
    if primary is None:
        return {"hotspot": None, "mem_junction": None, "voltage": None, "power": None, "fan_rpm": [], "pcie_rx": None, "pcie_tx": None}
    return {
        "hotspot": primary["hotspot"],
        "mem_junction": primary["mem_junction"],
        "voltage": primary["voltage"],
        "power": primary["power_w"],
        "fan_rpm": primary["fan_rpm"],
        "pcie_rx": primary["pcie_rx"],
        "pcie_tx": primary["pcie_tx"],
    }


def read_pinned_hashes(path: Path) -> dict[str, str]:
    """``name -> SHA-256`` from lhm-hashes.txt. Raises when the list is missing or malformed."""
    pinned: dict[str, str] = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        text = line.strip()
        if not text or text.startswith("#"):
            continue
        parts = text.split(None, 1)
        if len(parts) != 2 or not re.fullmatch(r"[0-9A-Fa-f]{64}", parts[1].strip()):
            raise ValueError(f"liste de hash invalide : {text!r}")
        pinned[parts[0].lower()] = parts[1].strip().upper()
    if not pinned:
        raise ValueError("liste de hash vide")
    return pinned


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest().upper()


def verify_bin(bin_dir: Path, hash_file: Path | None) -> None:
    """Refuse to load unless every DLL in ``bin_dir`` is pinned and matches its SHA-256.

    The library runs inside the elevated process: a replaced or extra DLL in bin\
    would run with admin rights.
    """
    if hash_file is None or not hash_file.is_file():
        raise FileNotFoundError("lhm-hashes.txt absent : DLL non vérifiables")
    pinned = read_pinned_hashes(hash_file)
    dlls = sorted(p for p in bin_dir.iterdir() if p.is_file() and p.suffix.lower() == ".dll")
    if not any(p.name.lower() == "librehardwaremonitorlib.dll" for p in dlls):
        raise FileNotFoundError("LibreHardwareMonitorLib.dll absent (dossier bin)")
    for dll in dlls:
        expected = pinned.get(dll.name.lower())
        if expected is None:
            raise PermissionError(f"DLL non attendue dans bin : {dll.name}")
        if _sha256(dll) != expected:
            raise PermissionError(f"empreinte SHA-256 incorrecte : {dll.name}")


class HardwareMonitor:
    def __init__(self, bin_dir: Path, hash_file: Path | None = None) -> None:
        self._bin = bin_dir
        self._hash_file = hash_file
        self._lock = threading.Lock()
        self._sensors: list[dict] = []
        self._hardware: list[dict] = []
        self._status = "idle"
        self._error = ""
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._laptop: bool | None = None

    @property
    def laptop(self) -> bool:
        """A battery means a laptop (checked once)."""
        if self._laptop is None:
            try:
                import battery  # noqa: PLC0415

                self._laptop = battery.sample() is not None
            except Exception:  # noqa: BLE001 — a failed probe must not take the fans down
                self._laptop = False
        return self._laptop

    def start(self) -> None:
        if self._thread is not None:
            return
        self._status = "loading"
        self._thread = threading.Thread(target=self._run, name="lhm", daemon=True)
        self._thread.start()

    def _open(self):
        dll = self._bin / "LibreHardwareMonitorLib.dll"
        if sys.platform != "win32" or not dll.is_file():
            raise FileNotFoundError("LibreHardwareMonitorLib.dll absent (dossier bin)")
        verify_bin(self._bin, self._hash_file)
        import clr  # noqa: PLC0415 — pythonnet must load lazily, on this thread, after the DLL dir is registered

        os.add_dll_directory(str(self._bin))
        if str(self._bin) not in sys.path:
            sys.path.insert(0, str(self._bin))
        clr.AddReference(str(dll))
        from LibreHardwareMonitor.Hardware import Computer  # noqa: PLC0415 — .NET namespace exists only after AddReference

        computer = Computer()
        computer.IsCpuEnabled = True
        computer.IsGpuEnabled = True
        computer.IsMemoryEnabled = True
        computer.IsMotherboardEnabled = True
        computer.IsControllerEnabled = True
        computer.Open()
        return computer

    def _read(self, computer) -> list[dict]:
        out: list[dict] = []
        tree: list[dict] = []

        def walk(hw, depth: int = 0) -> None:
            hw.Update()
            kind = str(hw.HardwareType)
            group = _group(kind)
            tree.append({"name": str(hw.Name), "kind": kind, "id": str(hw.Identifier), "depth": depth,
                         "sensors": len(list(hw.Sensors))})
            for s in hw.Sensors:
                value = s.Value
                out.append({
                    "id": str(s.Identifier),
                    "hw": str(hw.Name),
                    "kind": kind,
                    "group": group,
                    "type": str(s.SensorType),
                    "name": str(s.Name),
                    "value": None if value is None else float(value),
                    "min": None if s.Min is None else float(s.Min),
                    "max": None if s.Max is None else float(s.Max),
                })
            for sub in hw.SubHardware:
                walk(sub, depth + 1)

        for hw in computer.Hardware:
            walk(hw)
        with self._lock:
            self._hardware = tree
        return out

    def _run(self) -> None:
        try:
            computer = self._open()
        except Exception as exc:  # noqa: BLE001 — any .NET / driver failure just disables sensors
            self._status, self._error = "unavailable", str(exc)
            return
        atexit.register(self._close, computer)
        self._status = "ready"
        while not self._stop.is_set():
            try:
                sensors = self._read(computer)
                with self._lock:
                    self._sensors = sensors
            except Exception as exc:  # noqa: BLE001
                self._error = str(exc)
            self._stop.wait(_INTERVAL_S)

    def _close(self, computer) -> None:
        self._stop.set()
        try:
            computer.Close()
        except Exception:  # noqa: BLE001 — best effort on interpreter exit
            pass

    def sensors(self) -> list[dict]:
        with self._lock:
            return list(self._sensors)

    def hardware(self) -> list[dict]:
        """Every device LHM enumerated, sensors or not (an embedded controller with none still shows)."""
        with self._lock:
            return list(self._hardware)

    def status(self) -> dict:
        return {"status": self._status, "error": self._error}

    # ---- derived views -------------------------------------------------

    def cpu(self) -> dict:
        # Without the PawnIO driver (not elevated) LHM still lists the sensors but reports 0.
        cpu = [s for s in self.sensors() if s["group"] == "cpu" and s["value"]]
        temps = [s for s in cpu if s["type"] == "Temperature"]
        volts = [s for s in cpu if s["type"] == "Voltage"]
        main = _pick(temps, _CPU_TEMP_NAMES)
        return {
            "temp": _val(main),
            "temp_max": None if main is None else main["max"],
            "ccds": [{"name": s["name"].split(" ")[0], "temp": s["value"]} for s in temps if _CCD_RE.match(s["name"]) and s["value"]],
            "cores": [{"n": int(m.group(1)), "temp": s["value"]} for s in temps if (m := _CORE_RE.search(s["name"]))],
            "power": _val(_pick([s for s in cpu if s["type"] == "Power"], _CPU_POWER_NAMES)),
            "vcore": _svi(_pick(volts, _CPU_VCORE_NAMES)),
            "soc": _svi(_pick(volts, _CPU_SOC_NAMES)),
        }

    def memory(self) -> dict:
        mem = [s for s in self.sensors() if s["group"] == "memory"]
        dimms = sorted({s["hw"] for s in mem if s["id"].startswith("/memory/dimm")})
        temps = [{"hw": s["hw"], "temp": s["value"]} for s in mem if s["type"] == "Temperature" and s["value"]]
        return {"dimms": len(dimms), "temps": temps}

    def gpus(self) -> list[dict]:
        return gpu_devices(self.sensors(), self.laptop)

    def gpu(self) -> dict:
        return legacy_gpu(self.gpus())

    def fans(self) -> list[dict]:
        sensors = self.sensors()
        controls = {(s["hw"], s["name"]): s["value"] for s in sensors if s["type"] == "Control"}
        return [
            {
                "id": s["id"],
                "name": s["name"],
                "hw": s["hw"],
                "group": s["group"],
                "rpm": s["value"],
                "max_rpm": s["max"],
                "pct": controls.get((s["hw"], s["name"])),
            }
            for s in sensors
            if s["type"] == "Fan" and _shown_fan(s, self.laptop)
        ]

    def temperatures(self) -> list[dict]:
        return [
            {"id": s["id"], "name": s["name"], "hw": s["hw"], "group": s["group"],
             "value": s["value"], "min": s["min"], "max": s["max"], "unreliable": _unreliable(s)}
            for s in self.sensors()
            if s["type"] == "Temperature" and s["value"] and s["value"] > 0
        ]

    def voltages(self) -> list[dict]:
        out = []
        gpu_cores = []
        for s in self.sensors():
            if s["type"] != "Voltage" or s["value"] is None:
                continue
            key = s["name"].lower()
            if s["group"] == "board" and key in _BOARD_VOLTAGES:
                out.append({"id": s["id"], "name": s["name"], "group": "board", "value": s["value"], "nominal": _BOARD_VOLTAGES[key]})
            elif s["group"] == "cpu" and key in _CPU_VCORE_NAMES[:2] + _CPU_SOC_NAMES and _svi(s) is not None:
                out.append({"id": s["id"], "name": "CPU " + s["name"].split(" ")[0], "group": "cpu", "value": s["value"], "nominal": None})
            elif s["group"] == "gpu" and key in ("gpu core voltage", "gpu core") and _gpu_volt(s) is not None:
                gpu_cores.append(s)
        multi = len(gpu_cores) > 1
        for s in gpu_cores:
            label = f"{s['hw']} · {s['name']}" if multi else s["name"]
            out.append({"id": s["id"], "name": label, "group": "gpu", "value": s["value"], "nominal": None})
        return out
