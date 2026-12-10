# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""BlackBox card: read-only status of the BlackBox flight recorder, and a button to open it.

Reads two small JSON files written by BlackBox, never its database:
- %ProgramData%\\BlackBox\\etat.json, written by its collector service every 10 s;
- %LOCALAPPDATA%\\Mr-Aurevo-X\\blackbox.json, written by the app: where its exe lives.
Nothing is sent to BlackBox.
"""
from __future__ import annotations

import ctypes
import json
import os
import subprocess
from pathlib import Path

_MAX_BYTES = 64 * 1024
_STALE_MS = 60_000
_KINDS = frozenset({"crash", "bsod", "materiel", "plantage_appli", "disque", "pilote", "mise_a_jour", "logiciel"})
_TEMP_KINDS = ("cpu", "gpu", "disque", "acpi")


def _program_data() -> Path:
    return Path(os.environ.get("ProgramData") or r"C:\ProgramData")


def _local_app_data() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))


def status_file() -> Path:
    return _program_data() / "BlackBox" / "etat.json"


def pointer_file() -> Path:
    return _local_app_data() / "Mr-Aurevo-X" / "blackbox.json"


def _read_json(path: Path) -> dict | None:
    try:
        if not path.is_file() or path.stat().st_size > _MAX_BYTES:
            return None
        data = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _int(value) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def _text(value, limit: int = 160) -> str:
    return value[:limit] if isinstance(value, str) else ""


def app_exe(pointer: dict | None) -> Path | None:
    """BlackBox exe from the pointer file: absolute, existing, named BlackBox.exe."""
    if not pointer or pointer.get("format") != 1:
        return None
    raw = pointer.get("exe")
    if not isinstance(raw, str) or not raw or any(ord(c) < 32 or c == '"' for c in raw):
        return None
    path = Path(raw)
    if not path.is_absolute() or path.name.lower() != "blackbox.exe":
        return None
    try:
        return path if path.is_file() else None
    except OSError:
        return None


def parse_status(data: dict | None, now_ms: int) -> dict:
    """Normalised card data. Unknown or malformed fields are dropped, never trusted as-is."""
    if not data or data.get("format") != 1:
        return {"recorder": "absent"}
    last = _int(data.get("derniereMesure"))
    active = data.get("actif") is True
    if not active:
        recorder = "stopped"
    elif last is not None and now_ms - last <= _STALE_MS:
        recorder = "recording"
    else:
        recorder = "silent"  # service killed or PC off without a clean stop
    incident = data.get("dernierIncident")
    last_incident = None
    if isinstance(incident, dict) and _int(incident.get("t")) is not None and incident.get("kind") in _KINDS:
        last_incident = {"t": incident["t"], "kind": incident["kind"], "title": _text(incident.get("titre"))}
    temps = []
    for t in data.get("temperatures") or []:
        if isinstance(t, dict) and t.get("kind") in _TEMP_KINDS and isinstance(t.get("c"), (int, float)) and not isinstance(t.get("c"), bool):
            temps.append({"name": _text(t.get("name"), 64), "kind": t["kind"], "c": float(t["c"])})
    return {
        "recorder": recorder,
        "version": _text(data.get("version"), 32),
        "lastSample": last,
        "reports": _int(data.get("rapports")) or 0,
        "lastIncident": last_incident,
        "temps": temps[:12],
    }


def status(now_ms: int) -> dict:
    card = parse_status(_read_json(status_file()), now_ms)
    card["installed"] = app_exe(_read_json(pointer_file())) is not None
    return card


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def open_app() -> None:
    """Start BlackBox without the Dashboard's admin token. Raises on failure."""
    exe = app_exe(_read_json(pointer_file()))
    if exe is None:
        raise FileNotFoundError("BlackBox introuvable : lance-le une fois pour qu'il s'enregistre.")
    if not _is_admin():
        os.startfile(str(exe))  # type: ignore[attr-defined]
        return
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
    explorer = Path(windir) / "explorer.exe"
    # explorer.exe hands the exe to the user's (non-elevated) shell; it returns 1 even on success.
    subprocess.Popen([str(explorer) if explorer.is_file() else "explorer.exe", str(exe)], close_fds=True)  # noqa: S603
