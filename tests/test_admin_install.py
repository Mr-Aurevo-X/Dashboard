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

    def test_webview_profile_follows_real_elevation(self) -> None:
        # Not elevated: %LOCALAPPDATA%. Elevated: the protected %ProgramData% folder.
        # Never the program folder (WebView2 de-elevates and cannot write there), never %TEMP%.
        with tempfile.TemporaryDirectory() as tmp:
            local, app = Path(tmp) / "Local", Path(tmp) / "Program Files" / "Dashboard"
            app.mkdir(parents=True)
            common = (mock.patch.dict("os.environ", {"LOCALAPPDATA": str(local), "TEMP": tmp}),
                      mock.patch.object(sys, "frozen", True, create=True),
                      mock.patch.object(sys, "executable", str(app / "Dashboard.exe")))
            with common[0], common[1], common[2], mock.patch.object(host, "is_admin", return_value=False):
                folder = host.webview_storage_dir()
                self.assertEqual(folder, local / "Mr-Aurevo-X" / "Dashboard" / "WebView2")
                self.assertTrue(folder.is_dir())
            protected = Path(tmp) / "ProgramData" / "x"
            with common[0], common[1], common[2], mock.patch.object(host, "is_admin", return_value=True), \
                 mock.patch.object(host.webview_profile, "elevated_profile_dir", return_value=protected) as elev, \
                 mock.patch.object(host.webview_profile, "user_profile_dir") as user:
                self.assertEqual(host.webview_storage_dir(), protected)
                elev.assert_called_once_with()
                user.assert_not_called()
            self.assertFalse((app / "webview").exists())
            self.assertEqual(sorted(x.name for x in Path(tmp).iterdir()), ["Local", "Program Files"])
        src = (ROOT / "host" / "host.py").read_text(encoding="utf-8")
        self.assertIn("webview.start(private_mode=True, storage_path=str(webview_storage_dir()))", src)
        self.assertEqual(src.count("webview.start("), 1)

    def test_refused_profile_folder_stops_startup(self) -> None:
        err = host.webview_profile.ProfileFolderError("link refused")
        with mock.patch.object(host, "is_admin", return_value=True), \
             mock.patch.object(host.webview_profile, "elevated_profile_dir", side_effect=err), \
             mock.patch.object(host, "_startup_error") as shown, self.assertRaises(SystemExit):
            host.webview_storage_dir()
        shown.assert_called_once()

    def test_webview2_variables_are_dropped(self) -> None:
        env = {"WEBVIEW2_BROWSER_EXECUTABLE_FOLDER": "x", "webview2_additional_browser_arguments": "y",
               "WEBVIEW2_USER_DATA_FOLDER": "z", "PATH": "p"}
        removed = host.drop_webview2_environment(env)
        self.assertEqual(env, {"PATH": "p"})
        self.assertEqual(len(removed), 3)
        src = (ROOT / "host" / "host.py").read_text(encoding="utf-8")
        main_src = src[src.index("def main()"):]
        self.assertLess(main_src.index("drop_webview2_environment()"), main_src.index("webview.start("))


if __name__ == "__main__":
    unittest.main()
