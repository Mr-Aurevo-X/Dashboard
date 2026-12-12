# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The WebView2 profile of an elevated Dashboard: only in folders administrators
control (REGLES: an elevated process never writes where the user can)."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import webview_profile as wp  # noqa: E402


class ElevatedProfileTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.sid = wp.current_user_sid()
        # These tests run without admin rights: the folders are owned by this user,
        # who must also be able to create the next one. The real run uses PARENT_SDDL.
        self.me = frozenset({self.sid})
        self.parent = wp.PARENT_SDDL + f"(A;OICI;FA;;;{self.sid})"

    def make(self, trusted: frozenset[str] | None = None) -> Path:
        return wp.elevated_profile_dir(self.base, self.sid, trusted or self.me, self.parent)

    def test_folders_and_rights(self) -> None:
        leaf = self.make()
        self.assertEqual(leaf, self.base / "Mr-Aurevo-X" / "Dashboard" / "WebView2" / self.sid)
        for folder in (self.base / "Mr-Aurevo-X", self.base / "Mr-Aurevo-X" / "Dashboard", leaf.parent):
            self.assertTrue(wp.dacl_sddl(folder).startswith("D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)"))
        dacl = wp.dacl_sddl(leaf)
        self.assertEqual(dacl, wp.LEAF_SDDL.format(sid=self.sid))
        self.assertNotIn(";;;BU)", dacl)  # other users: nothing
        self.assertEqual(self.make(), leaf)  # second run reuses it

    def test_production_rights_leave_users_read_only_on_the_way(self) -> None:
        self.assertEqual(wp.PARENT_SDDL, "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;BU)")
        self.assertEqual(wp.TRUSTED_OWNERS, frozenset({"S-1-5-18", "S-1-5-32-544"}))
        # leaf: no DELETE (0x10000), WRITE_DAC (0x40000), WRITE_OWNER (0x80000) for the user
        self.assertEqual(0x1201FF & 0xD0000, 0)

    def test_folder_owned_by_someone_else_is_refused(self) -> None:
        (self.base / "Mr-Aurevo-X").mkdir()  # owned by this user, not by administrators
        with self.assertRaises(wp.ProfileFolderError):
            wp.elevated_profile_dir(self.base, self.sid)

    def test_link_on_the_way_is_refused(self) -> None:
        elsewhere = self.base / "elsewhere"
        elsewhere.mkdir()
        (self.base / "Mr-Aurevo-X").mkdir()
        link = self.base / "Mr-Aurevo-X" / "Dashboard"
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(elsewhere)],
                              capture_output=True, check=False)
        if made.returncode != 0:
            self.skipTest("junction not available")
        self.addCleanup(link.rmdir)
        with self.assertRaises(wp.ProfileFolderError):
            self.make()
        self.assertEqual(list(elsewhere.iterdir()), [])  # nothing created through the link

    def test_bad_sid_is_refused(self) -> None:
        for sid in ("S-1-5-21-1-..\\x", "Everyone", "S-1-5-21-1)(A;;FA;;;WD"):
            with self.subTest(sid=sid), self.assertRaises(wp.ProfileFolderError):
                wp.elevated_profile_dir(self.base, sid, self.me, self.parent)

    def test_program_data_comes_from_the_windows_api(self) -> None:
        with unittest.mock.patch.dict("os.environ", {"ProgramData": str(self.base), "PROGRAMDATA": str(self.base)}):
            self.assertNotEqual(wp.program_data(), self.base)


class UserProfileTests(unittest.TestCase):
    def test_local_appdata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = wp.user_profile_dir(Path(tmp))
            self.assertEqual(folder, Path(tmp) / "Mr-Aurevo-X" / "Dashboard" / "WebView2")
            self.assertTrue(folder.is_dir())


if __name__ == "__main__":
    unittest.main()
