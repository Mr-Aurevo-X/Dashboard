# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""The "(Test)" variant installed next to the public Dashboard (host/test_build.py).

Each case runs in its own Python, seen as not elevated, with throwaway user folders:
the names are chosen once, when the modules load.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PROBE = r"""
import json, sys
from pathlib import Path
root, exe, frozen = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] == "1"
sys.path.insert(0, str(root / "host"))
if frozen:
    sys.frozen, sys.executable = True, str(exe)
import about_info, admin_folders, host, release_notice, test_build
admin_folders.is_elevated = lambda: False
default = admin_folders.dashboard_data_dir()

copied, written, titles = [], [], []
data = exe.parent / "data"
data.mkdir()
host.is_admin = lambda: True
admin_folders.dashboard_data_dir = lambda: data
admin_folders.read_file_no_link = lambda base, parts, limit: copied.append(parts)
admin_folders.write_protected_file = lambda path, content: written.append(path.name)
release_notice.read_user_settings = lambda: {}

class Stop(Exception): pass
def window(**kwargs):
    titles.append(kwargs["title"])
    raise Stop
host.create_tool_window = window
host.drop_webview2_environment = lambda: []
host.ui_dir = lambda: root / "ui"
try:
    host.main()
except Stop:
    pass
version = host.Api.get_version(None)
print(json.dumps({
    "test": test_build.is_test_build(), "folder": admin_folders.APP_NAME, "default": default.name, "title": titles[0],
    "copied": len(copied), "written": written, "updates": release_notice.is_github_update_check_enabled(),
    "pageTest": version["test"], "version": version["version"],
}))
"""


class TestBuildVariant(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp(prefix="dashboard-variant-")).resolve()
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.exe = self.dir / "Dashboard.exe"
        self.exe.write_bytes(b"")

    def probe(self, *, frozen: bool, marker: bool) -> dict:
        if marker:
            (self.dir / "test-build.json").write_text('{"app":"Dashboard","version":"9"}', encoding="utf-8")
        env = dict(os.environ)
        for name in ("LOCALAPPDATA", "APPDATA", "TEMP", "TMP", "USERPROFILE", "ProgramData"):
            (self.dir / name).mkdir()
            env[name] = str(self.dir / name)
        r = subprocess.run([sys.executable, "-c", PROBE, str(ROOT), str(self.exe), "1" if frozen else "0"],
                           capture_output=True, text=True, check=False, cwd=self.dir, env=env,
                           stdin=subprocess.DEVNULL)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout.strip().splitlines()[-1])

    def assert_public(self, got: dict) -> None:
        self.assertFalse(got["test"] or got["pageTest"])
        self.assertEqual((got["folder"], got["default"]), ("Dashboard", "Dashboard"))
        self.assertEqual(got["title"], "Dashboard — Mr-Aurevo-X")
        self.assertEqual((got["copied"], got["written"]), (1, ["blacklist-copied"]))
        self.assertTrue(got["updates"])

    def test_public_app_is_unchanged(self) -> None:
        self.assert_public(self.probe(frozen=True, marker=False))

    def test_marker_only_counts_next_to_the_packaged_exe(self) -> None:
        self.assert_public(self.probe(frozen=False, marker=True))

    def test_variant_keeps_apart(self) -> None:
        got = self.probe(frozen=True, marker=True)
        self.assertTrue(got["test"] and got["pageTest"])
        self.assertEqual((got["folder"], got["default"]), ("Dashboard (Test)", "Dashboard (Test)"))
        self.assertEqual(got["title"], "Dashboard — Mr-Aurevo-X (Test)")
        self.assertEqual((got["copied"], got["written"]), (0, []), "the public blocklist is not taken over")
        self.assertFalse(got["updates"], "no update offered to a test version")

    def test_ids_differ_and_public_id_is_the_permanent_one(self) -> None:
        cfg = json.loads((ROOT / "installer" / "installer.json").read_text(encoding="utf-8-sig"))
        self.assertEqual(cfg["appId"], "8C99B442-7578-4BC5-A096-0B672B39C283")
        self.assertEqual(cfg["testAppId"], "060386EF-3350-4805-B5B3-9584555392DF")


if __name__ == "__main__":
    unittest.main()
