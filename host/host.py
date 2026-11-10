# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""Dashboard — jauges de stockage live (100 % local, aucune connexion réseau)."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import webview

_HOST_DIR = Path(__file__).resolve().parent
if str(_HOST_DIR) not in sys.path:
    sys.path.insert(0, str(_HOST_DIR))

import drives
from window_chrome import WindowChromeMixin, create_tool_window

MIN_SIZE = (720, 520)


def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return _HOST_DIR.parent


def ui_dir() -> Path:
    external = app_dir() / "ui"
    if (external / "index.html").is_file():
        return external
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", app_dir())) / "ui"
    return external


def read_version() -> str:
    for base in (app_dir(), Path(getattr(sys, "_MEIPASS", app_dir()))):
        path = base / "VERSION"
        if path.is_file():
            return path.read_text(encoding="utf-8").strip()
    return "0.0.0"


class Api(WindowChromeMixin):
    def list_drives(self) -> dict:
        try:
            return {"ok": True, "drives": drives.list_drives()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "drives": []}

    def open_drive(self, letter: str = "") -> dict:
        key = str(letter or "").strip().upper()[:1]
        if not key.isalpha():
            return {"ok": False, "error": "bad drive letter"}
        root = f"{key}:\\"
        if not any(d["letter"] == key for d in drives.list_drives()):
            return {"ok": False, "error": "drive not mounted"}
        try:
            os.startfile(root)  # type: ignore[attr-defined]
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def get_version(self) -> dict:
        return {"ok": True, "version": read_version()}


def main() -> None:
    index = ui_dir() / "index.html"
    if not index.is_file():
        raise SystemExit(f"UI missing: {index}")
    create_tool_window(
        title="Dashboard — Mr-Aurevo-X",
        url=index.as_uri(),
        js_api=Api(),
        width=1080,
        height=720,
        min_size=MIN_SIZE,
        background_color="#030304",
    )
    webview.start()


if __name__ == "__main__":
    main()
