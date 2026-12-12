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
                 mock.patch.object(host.admin_folders, "elevated_profile_dir", return_value=protected) as elev, \
                 mock.patch.object(host.admin_folders, "user_profile_dir") as user:
                self.assertEqual(host.webview_storage_dir(), protected)
                elev.assert_called_once_with()
                user.assert_not_called()
            self.assertFalse((app / "webview").exists())
            self.assertEqual(sorted(x.name for x in Path(tmp).iterdir()), ["Local", "Program Files"])
        src = (ROOT / "host" / "host.py").read_text(encoding="utf-8")
        self.assertIn("webview.start(private_mode=True, storage_path=str(webview_storage_dir()))", src)
        self.assertEqual(src.count("webview.start("), 1)

    def test_refused_profile_folder_stops_startup(self) -> None:
        err = host.admin_folders.FolderError("link refused")
        with mock.patch.object(host, "is_admin", return_value=True), \
             mock.patch.object(host.admin_folders, "elevated_profile_dir", side_effect=err), \
             mock.patch.object(host, "_startup_error") as shown, self.assertRaises(SystemExit):
            host.webview_storage_dir()
        shown.assert_called_once()

    def _elevated(self, tmp: Path):
        protected = tmp / "ProgramData" / "Data"
        protected.mkdir(parents=True)
        return (mock.patch.dict("os.environ", {"LOCALAPPDATA": str(tmp / "Local")}),
                mock.patch.object(host, "is_admin", return_value=True),
                mock.patch.object(host.admin_folders, "is_elevated", return_value=True),
                mock.patch.object(host.admin_folders, "_data_dir", protected)), protected

    @staticmethod
    def _snapshot(folder: Path) -> dict:
        return {str(x.relative_to(folder)): (x.read_bytes() if x.is_file() else None) for x in folder.rglob("*")}

    def test_elevated_never_writes_under_local_appdata(self) -> None:
        import connmon
        import release_notice
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            user = tmp / "Local" / "Mr-Aurevo-X"
            (user / "Dashboard").mkdir(parents=True)
            (user / "user-settings.json").write_text('{"language": "fr", "other": 1}', encoding="utf-8")
            (user / "Dashboard" / "blacklist.txt").write_text("9.9.9.9\n", encoding="utf-8")
            src = tmp / "list.txt"
            src.write_text("1.2.3.4\n5.6.7.0/24\n", encoding="utf-8")
            before = self._snapshot(tmp / "Local")
            patches, protected = self._elevated(tmp)
            with patches[0], patches[1], patches[2], patches[3]:
                host.prepare_admin_data()  # copies the old blocklist once
                self.assertEqual((protected / "blacklist.txt").read_text(encoding="utf-8"), "9.9.9.9\n")
                bl = connmon.Blacklist(host.blacklist_path())
                self.assertEqual(bl.path, protected / "blacklist.txt")
                self.assertEqual(bl.import_file(src), 2)
                bl.clear()
                self.assertFalse((protected / "blacklist.txt").exists())
                self.assertTrue(release_notice.set_suite_language("en")["ok"])
                self.assertTrue(release_notice.set_github_update_check(False)["ok"])
                self.assertEqual(release_notice.suite_language(), "en")
                self.assertFalse(release_notice.is_github_update_check_enabled())
                self.assertEqual(release_notice.read_user_settings()["other"], 1)  # shared file still read
                self.assertEqual(release_notice.settings_write_path(), protected / "user-settings.json")
                host.prepare_admin_data()  # next start: the cleared blocklist does not come back
                self.assertFalse((protected / "blacklist.txt").exists())
            self.assertEqual(self._snapshot(tmp / "Local"), before)

    def test_elevated_refuses_a_junction_to_the_old_blocklist(self) -> None:
        import subprocess
        with tempfile.TemporaryDirectory() as t:
            tmp = Path(t)
            secret = tmp / "admin-only"
            secret.mkdir()
            (secret / "blacklist.txt").write_text("secret", encoding="utf-8")
            (tmp / "Local" / "Mr-Aurevo-X").mkdir(parents=True)
            link = tmp / "Local" / "Mr-Aurevo-X" / "Dashboard"
            if subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(secret)],
                              capture_output=True, check=False).returncode != 0:
                self.skipTest("junction not available")
            try:
                patches, protected = self._elevated(tmp)
                with patches[0], patches[1], patches[2], patches[3], \
                     mock.patch.object(host, "_startup_error") as shown, self.assertRaises(SystemExit):
                    host.prepare_admin_data()
                shown.assert_called_once()
                self.assertFalse((protected / "blacklist.txt").exists())
            finally:
                link.rmdir()

    def test_not_elevated_keeps_local_appdata(self) -> None:
        import release_notice
        with tempfile.TemporaryDirectory() as t, \
             mock.patch.dict("os.environ", {"LOCALAPPDATA": t}), \
             mock.patch.object(host, "is_admin", return_value=False), \
             mock.patch.object(host.admin_folders, "is_elevated", return_value=False):
            host.prepare_admin_data()
            self.assertEqual(host.blacklist_path(), Path(t) / "Mr-Aurevo-X" / "Dashboard" / "blacklist.txt")
            self.assertIsNone(release_notice.admin_settings_path())
            self.assertEqual(release_notice.settings_write_path(), Path(t) / "Mr-Aurevo-X" / "user-settings.json")

    def test_installer_starts_the_app_as_the_original_user(self) -> None:
        # The setup runs as administrator: the "launch" box must not start Dashboard
        # with its token; Dashboard asks for elevation itself (UAC).
        iss = (ROOT / "installer" / "app.iss").read_text(encoding="utf-8")
        run = iss[iss.index("[Run]"):]
        line = next(x for x in run.splitlines() if x.startswith('Filename: "{app}\\{#ExeName}"'))
        self.assertIn("runasoriginaluser", line)
        self.assertIn("postinstall", line)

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
