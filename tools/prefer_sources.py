# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Exit 0 when host/ or ui/ sources are newer than dist/Dashboard/Dashboard.exe, else 1.

Lancer.bat uses this so a freshly built exe still runs, while a later edit
of the Python or UI sources is not silently ignored. No third-party imports.
"""
from __future__ import annotations

import sys
from pathlib import Path

_SOURCE_EXT = frozenset({".py", ".js", ".css", ".html"})


def sources_newer_than_exe(root: Path) -> bool:
    """True when Python should run: no exe, or a source file is strictly newer."""
    root = Path(root)
    exe = root / "dist" / "Dashboard" / "Dashboard.exe"
    host = root / "host" / "host.py"
    if not exe.is_file() or not host.is_file():
        return not exe.is_file()
    try:
        exe_mtime = exe.stat().st_mtime
    except OSError:
        return True
    for folder in ("host", "ui"):
        base = root / folder
        if not base.is_dir():
            continue
        for path in base.rglob("*"):
            if path.is_symlink() or not path.is_file():
                continue
            if path.suffix.lower() not in _SOURCE_EXT:
                continue
            try:
                newer = path.stat().st_mtime > exe_mtime
            except OSError:
                continue
            if newer:
                return True
    return False


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    return 0 if sources_newer_than_exe(root) else 1


if __name__ == "__main__":
    sys.exit(main())
