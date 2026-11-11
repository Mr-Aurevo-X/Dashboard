# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Hardware sensors via LibreHardwareMonitorLib (pythonnet, PawnIO driver): temps, fans, voltages, power.

Opening the library takes several seconds, so it runs on a background thread and the API only
reads the latest snapshot. Read-only: fan duty cycles are never written.
"""
from __future__ import annotations

import atexit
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
# Generic NCT6687D map (MSI boards): these labels are guesses and read ~40 °C too high on e.g. B450M-A PRO MAX II.
_UNRELIABLE_TEMPS = {"/lpc/nct6687d": frozenset({"vrm mos", "pch", "pcie x1"})}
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


class HardwareMonitor:
    def __init__(self, bin_dir: Path) -> None:
        self._bin = bin_dir
        self._lock = threading.Lock()
        self._sensors: list[dict] = []
        self._status = "idle"
        self._error = ""
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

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

        def walk(hw) -> None:
            hw.Update()
            kind = str(hw.HardwareType)
            group = _group(kind)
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
                walk(sub)

        for hw in computer.Hardware:
            walk(hw)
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

    def gpu(self) -> dict:
        gpu = [s for s in self.sensors() if s["group"] == "gpu"]
        temps = [s for s in gpu if s["type"] == "Temperature" and s["value"]]
        throughput = [s for s in gpu if s["type"] == "Throughput"]
        return {
            "hotspot": _val(_pick(temps, ("gpu hot spot",))),
            "mem_junction": _val(_pick(temps, ("gpu memory junction",))),
            "voltage": _val(_pick([s for s in gpu if s["type"] == "Voltage"], ("gpu core voltage",))),
            "power": _val(_pick([s for s in gpu if s["type"] == "Power"], ("gpu package", "gpu power", "gpu core"))),
            "fan_rpm": [s["value"] for s in gpu if s["type"] == "Fan" and s["value"] is not None],
            "pcie_rx": _val(_pick(throughput, ("gpu pcie rx",))),
            "pcie_tx": _val(_pick(throughput, ("gpu pcie tx",))),
        }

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
            if s["type"] == "Fan"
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
        for s in self.sensors():
            if s["type"] != "Voltage" or s["value"] is None:
                continue
            key = s["name"].lower()
            if s["group"] == "board" and key in _BOARD_VOLTAGES:
                out.append({"id": s["id"], "name": s["name"], "group": "board", "value": s["value"], "nominal": _BOARD_VOLTAGES[key]})
            elif s["group"] == "cpu" and key in _CPU_VCORE_NAMES[:2] + _CPU_SOC_NAMES and _svi(s) is not None:
                out.append({"id": s["id"], "name": "CPU " + s["name"].split(" ")[0], "group": "cpu", "value": s["value"], "nominal": None})
            elif s["group"] == "gpu" and key == "gpu core voltage":
                out.append({"id": s["id"], "name": s["name"], "group": "gpu", "value": s["value"], "nominal": None})
        return out
