# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""Open a web link or a user program without passing it the admin token.

os.startfile from the elevated Dashboard would start the browser elevated too.
explorer.exe hands the link to the user's running (non-elevated) shell instead.
"""
from __future__ import annotations

import ctypes
import os
import subprocess
import sys
from pathlib import Path

_MAX_PATH = 32768


def _is_admin() -> bool:
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except (AttributeError, OSError):
        return False


def _api_dir(name: str) -> Path | None:
    if sys.platform != "win32":
        return None
    try:
        func = getattr(ctypes.windll.kernel32, name)
    except (AttributeError, OSError):
        return None
    buf = ctypes.create_unicode_buffer(_MAX_PATH)
    size = func(buf, _MAX_PATH)
    if not size or size >= _MAX_PATH:
        return None
    return Path(buf.value)


def windows_dir() -> Path:
    """The Windows folder, asked from the system, never from %WINDIR%.

    A standard process of the same user can set WINDIR in HKCU\\Environment, and the
    elevated Dashboard inherits it: a binary resolved from it would run as admin.
    """
    return _api_dir("GetSystemWindowsDirectoryW") or Path(r"C:\Windows")


def system_dir() -> Path:
    """System32, asked from the system (same reason as windows_dir)."""
    return _api_dir("GetSystemDirectoryW") or windows_dir() / "System32"


def _explorer() -> str:
    return str(windows_dir() / "explorer.exe")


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


def open_program(exe: Path) -> None:
    """Start an existing .exe as the signed-in user, never with Dashboard's admin token.

    The path comes from files the user (or any program running as the user) can
    write, so it must not inherit elevation.
    """
    if not isinstance(exe, Path):
        raise ValueError("programme refusé")
    raw = str(exe)
    if not exe.is_absolute() or exe.suffix.lower() != ".exe" or any(ord(c) < 32 or c == '"' for c in raw):
        raise ValueError("programme refusé")
    if not exe.is_file():
        raise FileNotFoundError(raw)
    if not _is_admin():
        os.startfile(raw)  # type: ignore[attr-defined]
        return
    subprocess.Popen([_explorer(), raw], close_fds=True)  # noqa: S603


def reveal_file(path: Path) -> None:
    """Show an existing file selected in Explorer, as the signed-in user."""
    if not isinstance(path, Path) or not path.is_absolute() or not path.is_file():
        raise ValueError("fichier refusé")
    raw = str(path)
    if any(ord(c) < 32 or c == '"' for c in raw):
        raise ValueError("fichier refusé")
    # explorer.exe returns 1 even on success: only a failure to start is an error.
    subprocess.Popen(f'"{_explorer()}" /select,"{raw}"', close_fds=True)  # noqa: S603
