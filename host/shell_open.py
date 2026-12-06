# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""Open a web link in the user's browser without passing it the admin token.

os.startfile from the elevated Dashboard would start the browser elevated too.
explorer.exe hands the link to the user's running (non-elevated) shell instead.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
from pathlib import Path


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _explorer() -> str:
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or r"C:\Windows"
    path = Path(windir) / "explorer.exe"
    return str(path) if path.is_file() else "explorer.exe"


def open_url(url: str) -> None:
    """Open an already validated https URL. Raises OSError on failure."""
    if not isinstance(url, str) or not url.lower().startswith("https://"):
        raise ValueError("URL refusée")
    if any(ord(char) < 33 or char in '"' for char in url):
        raise ValueError("URL refusée")
    if not _is_admin():
        os.startfile(url)  # type: ignore[attr-defined]
        return
    # explorer.exe returns 1 even on success: only a failure to start is an error.
    subprocess.Popen([_explorer(), url], close_fds=True)  # noqa: S603
