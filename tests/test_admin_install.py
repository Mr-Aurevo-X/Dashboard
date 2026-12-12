# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""Dashboard runs as administrator: nothing it runs may come from a folder that
programs without admin rights can write to (REGLES: apps that run as admin)."""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import host  # noqa: E402


class BuildLayoutTests(unittest.TestCase):
    def test_spec_builds_one_folder(self) -> None:
        spec = (ROOT / "Dashboard.spec").read_text(encoding="utf-8")
        self.assertIn("exclude_binaries=True", spec)
        self.assertIn("COLLECT(", spec)
        self.assertNotIn("runtime_tmpdir", spec)

    def test_installer_ships_the_folder_to_program_files(self) -> None:
        cfg = json.loads((ROOT / "installer" / "installer.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["layout"], "onedir")
        self.assertEqual(cfg["source"], "dist/Dashboard")
        self.assertEqual(cfg["privileges"], "admin")
        self.assertEqual(cfg["appId"], "8C99B442-7578-4BC5-A096-0B672B39C283")
        iss = (ROOT / "installer" / "app.iss").read_text(encoding="utf-8")
        self.assertIn("DefaultDirName={autopf}\\{#AppName}", iss)
        admin = iss[iss.index('#if Privileges == "admin"'):]
        self.assertIn("DisableDirPage=yes", admin)
        self.assertIn("UsePreviousAppDir=no", admin)
        self.assertIn("OldCopyElsewhere", iss)

    def test_installer_runs_nothing_from_user_folders_as_admin(self) -> None:
        iss = (ROOT / "installer" / "dashboard-prereqs.iss").read_text(encoding="utf-8-sig")
        for line in iss.splitlines():
            if line.startswith("Filename:") and "{localappdata}" in line:
                self.assertIn("runasoriginaluser", line)
        self.assertNotIn("ShellExec('open'", iss)


class FrozenPathTests(unittest.TestCase):
    def test_frozen_reads_only_from_its_bundle(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            internal = app / "_internal"
            (app / "data").mkdir()
            (app / "ui").mkdir()
            with mock.patch.object(sys, "frozen", True, create=True), \
                 mock.patch.object(sys, "_MEIPASS", str(internal), create=True), \
                 mock.patch.object(sys, "executable", str(app / "Dashboard.exe")):
                self.assertEqual(host.ui_dir(), internal / "ui")
                self.assertEqual(host.data_dir(), internal / "data")
                self.assertEqual(host.lhm_dir(), internal / "bin")

    def test_webview_profile_stays_in_program_folder_when_elevated(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            app = Path(tmp)
            with mock.patch.object(sys, "frozen", True, create=True), \
                 mock.patch.object(sys, "executable", str(app / "Dashboard.exe")), \
                 mock.patch.object(host, "is_admin", return_value=True):
                self.assertEqual(host.webview_storage_dir(), app.resolve() / "webview")
            with mock.patch.object(sys, "frozen", True, create=True), \
                 mock.patch.object(sys, "executable", str(app / "Dashboard.exe")), \
                 mock.patch.object(host, "is_admin", return_value=False):
                self.assertIsNone(host.webview_storage_dir())
        self.assertIsNone(host.webview_storage_dir())  # from sources: pywebview's default


if __name__ == "__main__":
    unittest.main()
