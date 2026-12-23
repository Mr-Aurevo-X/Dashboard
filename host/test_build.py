# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""Is this the "(Test)" variant, installed next to the public Dashboard?

``installer/Build-Installer.ps1 -TestBuild`` puts ``test-build.json`` next to the packaged exe, in
Program Files, where only an administrator can write. The program itself is the same as the public
one. With the marker, Dashboard keeps its data in its own folder, says "(Test)" in its title, does not
take over the settings of an older version and offers no update.
"""

from __future__ import annotations

import sys
from pathlib import Path

MARKER = "test-build.json"
SUFFIX = " (Test)"


def is_test_build() -> bool:
    """True only for the packaged exe with the marker in its own folder."""
    if not getattr(sys, "frozen", False):
        return False
    try:
        return (Path(sys.executable).resolve().parent / MARKER).is_file()
    except OSError:
        return False


def label(name: str) -> str:
    """name, followed by " (Test)" in the test variant."""
    return name + SUFFIX if is_test_build() and not name.endswith(SUFFIX) else name
