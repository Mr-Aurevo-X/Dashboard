# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Hardware diagnostic a user can send when a sensor is missing or wrong.

It records what each source found on this PC: LibreHardwareMonitor (raw sensor list and
hardware tree), NVML, DXGI adapters, installed display drivers, the PawnIO driver, and
what Dashboard finally published. Nothing personal goes in: no user or computer name,
serial number, MAC or IP address. Free text that could carry them (error messages,
paths) is scrubbed.
"""
from __future__ import annotations

import ctypes
import json
import os
import re
import sys
import time
from pathlib import Path

SCHEMA = 1
_DISPLAY_CLASS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_BIOS_KEY = r"HARDWARE\DESCRIPTION\System\BIOS"
_WINDOWS_KEY = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion"
_PAWNIO_KEY = r"SYSTEM\CurrentControlSet\Services\PawnIO"
_BIOS_VALUES = (
    "SystemManufacturer", "SystemProductName", "SystemFamily", "SystemVersion",
    "BaseBoardManufacturer", "BaseBoardProduct", "BIOSVendor", "BIOSVersion", "BIOSReleaseDate",
)
_WINDOWS_VALUES = ("ProductName", "DisplayVersion", "EditionID", "CurrentBuild", "UBR")
_DRIVER_VALUES = ("DriverDesc", "ProviderName", "DriverVersion", "DriverDate", "MatchingDeviceId")
_MAX_DRIVERS = 16
_MIN_SECRET = 3
_REDACTED = "<redacted>"
_SUFFIX = ".json"
_MAX_BYTES = 8 * 1024 * 1024


def _winreg():
    if sys.platform != "win32":
        return None
    import winreg  # noqa: PLC0415 — Windows only

    return winreg


def _read_values(path: str, names: tuple[str, ...]) -> dict:
    reg = _winreg()
    if reg is None:
        return {}
    out: dict = {}
    try:
        with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, path) as key:
            for name in names:
                try:
                    value, _kind = reg.QueryValueEx(key, name)
                except OSError:
                    continue
                out[name] = value if isinstance(value, (int, str)) else str(value)
    except OSError:
        return {}
    return out


def machine() -> dict:
    """Maker, model and firmware: what tells a laptop's embedded controller apart. No serial."""
    return _read_values(_BIOS_KEY, _BIOS_VALUES)


def windows() -> dict:
    out = _read_values(_WINDOWS_KEY, _WINDOWS_VALUES)
    # ProductName still says "Windows 10" on Windows 11: the build number tells them apart.
    build = str(out.get("CurrentBuild", ""))
    if build.isdigit():
        out["family"] = "Windows 11" if int(build) >= 22000 else "Windows 10"
    out["python"] = sys.version.split()[0]
    return out


def display_drivers() -> list[dict]:
    """Display drivers Windows has installed, including a GPU that is asleep or disabled."""
    reg = _winreg()
    if reg is None:
        return []
    out: list[dict] = []
    try:
        with reg.OpenKey(reg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS) as root:
            for index in range(256):
                try:
                    sub = reg.EnumKey(root, index)
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                values = _read_values(f"{_DISPLAY_CLASS}\\{sub}", _DRIVER_VALUES)
                if values.get("DriverDesc"):
                    out.append(values)
                if len(out) >= _MAX_DRIVERS:
                    break
    except OSError:
        return []
    return out


def pawnio() -> dict:
    """The kernel driver LibreHardwareMonitor needs for CPU, board and EC sensors."""
    values = _read_values(_PAWNIO_KEY, ("Start", "Type"))
    return {"installed": bool(values), **({"start": values["Start"]} if "Start" in values else {})}


def _computer_name() -> str:
    if sys.platform != "win32":
        return ""
    try:
        buf = ctypes.create_unicode_buffer(256)
        size = ctypes.c_ulong(len(buf))
        if ctypes.windll.kernel32.GetComputerNameExW(0, buf, ctypes.byref(size)):
            return buf.value
    except (AttributeError, OSError):
        pass
    return ""


def secrets(environ: dict | None = None) -> list[str]:
    """Strings that identify the user or the PC, longest first so a path goes before the name inside it."""
    env = os.environ if environ is None else environ
    found = {_computer_name()}
    for name in ("USERNAME", "COMPUTERNAME", "USERDOMAIN", "USERPROFILE", "LOGONSERVER", "ONEDRIVE"):
        found.add((env.get(name) or "").strip("\\ "))
    return sorted((s for s in found if len(s) >= _MIN_SECRET), key=len, reverse=True)


def scrub(value, hidden: list[str]):
    """Copy of ``value`` with every hidden string replaced, case-insensitively, in keys and values."""
    if isinstance(value, str):
        for secret in hidden:
            value = re.sub(re.escape(secret), _REDACTED, value, flags=re.IGNORECASE)
        return value
    if isinstance(value, dict):
        return {scrub(k, hidden) if isinstance(k, str) else k: scrub(v, hidden) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v, hidden) for v in value]
    return value


def _battery(sample: dict | None) -> dict:
    if not sample:
        return {"present": False}
    keep = ("state", "chemistry", "design_mwh", "full_mwh", "health", "cycles")
    return {"present": True, **{k: sample.get(k) for k in keep}}


def build(
    *,
    version: str,
    admin: bool,
    standard: bool,
    lhm_status: dict,
    lhm_hardware: list[dict],
    sensors: list[dict],
    gpu_diag: dict,
    published_gpus: list[dict],
    fans: list[dict],
    battery: dict | None,
    hidden: list[str],
    now: float | None = None,
) -> dict:
    """The whole report, scrubbed. Every argument is plain data so tests can feed their own."""
    stamp = time.gmtime(time.time() if now is None else now)
    report = {
        "schema": SCHEMA,
        "app": "Dashboard",
        "version": version,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", stamp),
        "notice": "No user name, computer name, serial number, MAC or IP address. Sensor values only.",
        "process": {"admin": bool(admin), "standard_mode": bool(standard)},
        "windows": windows(),
        "machine": machine(),
        "pawnio": pawnio(),
        "battery": _battery(battery),
        "display_drivers": display_drivers(),
        "lhm": {
            **lhm_status,
            "hardware": lhm_hardware,
            "sensor_count": len(sensors),
            "sensors": sensors,
        },
        "nvml": gpu_diag.get("nvml", {}),
        "dxgi_adapters": gpu_diag.get("adapters", []),
        "published": {"gpus": published_gpus, "fans": fans},
    }
    return scrub(report, hidden)


def default_name(now: float | None = None) -> str:
    stamp = time.localtime(time.time() if now is None else now)
    return time.strftime("Dashboard-diagnostic-%Y%m%d-%H%M%S.json", stamp)


def as_save_path(picked: object) -> Path:
    """Validate the file chosen by the save dialog: one absolute .json path, not a folder or a link."""
    raw = picked[0] if isinstance(picked, (list, tuple)) and len(picked) == 1 else picked
    if not isinstance(raw, (str, Path)):
        raise ValueError("fichier invalide")
    text = str(raw)
    if not text or any(ord(c) < 32 for c in text):
        raise ValueError("fichier invalide")
    path = Path(text)
    if not path.is_absolute():
        raise ValueError("chemin absolu attendu")
    if path.suffix.lower() != _SUFFIX:
        path = path.with_name(path.name + _SUFFIX)
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("fichier refusé")
    if not path.parent.is_dir():
        raise ValueError("dossier introuvable")
    return path


def write(path: Path, report: dict) -> int:
    """Write the report as UTF-8 JSON. Returns the size in bytes."""
    data = json.dumps(report, ensure_ascii=False, indent=2, default=str).encode("utf-8")
    if len(data) > _MAX_BYTES:
        raise ValueError("rapport trop volumineux")
    path.write_bytes(data)
    return len(data)
