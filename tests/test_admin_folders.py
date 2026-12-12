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

import admin_folders as wp  # noqa: E402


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
        with self.assertRaises(wp.FolderError):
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
        with self.assertRaises(wp.FolderError):
            self.make()
        self.assertEqual(list(elsewhere.iterdir()), [])  # nothing created through the link

    def test_bad_sid_is_refused(self) -> None:
        for sid in ("S-1-5-21-1-..\\x", "Everyone", "S-1-5-21-1)(A;;FA;;;WD"):
            with self.subTest(sid=sid), self.assertRaises(wp.FolderError):
                wp.elevated_profile_dir(self.base, sid, self.me, self.parent)

    def test_program_data_comes_from_the_windows_api(self) -> None:
        with unittest.mock.patch.dict("os.environ", {"ProgramData": str(self.base), "PROGRAMDATA": str(self.base)}):
            self.assertNotEqual(wp.program_data(), self.base)


class DataFolderTests(unittest.TestCase):
    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.sid = wp.current_user_sid()

    def test_data_folder_users_cannot_write(self) -> None:
        parent = wp.PARENT_SDDL + f"(A;OICI;FA;;;{self.sid})"
        leaf = wp.elevated_data_dir(self.base, self.sid, frozenset({self.sid}), parent)
        self.assertEqual(leaf, self.base / "Mr-Aurevo-X" / "Dashboard" / "Data" / self.sid)
        self.assertEqual(wp.dacl_sddl(leaf), wp.DATA_LEAF_SDDL.format(sid=self.sid))
        self.assertEqual(wp.DATA_LEAF_SDDL, "D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;BA)(A;OICI;0x1200a9;;;{sid})")

    def test_not_elevated_uses_local_appdata(self) -> None:
        with unittest.mock.patch.object(wp, "is_elevated", return_value=False), \
             unittest.mock.patch.dict("os.environ", {"LOCALAPPDATA": str(self.base)}):
            self.assertEqual(wp.dashboard_data_dir(), self.base / "Mr-Aurevo-X" / "Dashboard")

    def test_elevated_uses_protected_folder(self) -> None:
        with unittest.mock.patch.object(wp, "is_elevated", return_value=True), \
             unittest.mock.patch.object(wp, "_data_dir", None), \
             unittest.mock.patch.object(wp, "elevated_data_dir", return_value=self.base / "p") as made:
            self.assertEqual(wp.dashboard_data_dir(), self.base / "p")
            self.assertEqual(wp.dashboard_data_dir(), self.base / "p")
            made.assert_called_once_with()


class ReadNoLinkTests(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, True)
        (self.root / "Mr-Aurevo-X" / "Dashboard").mkdir(parents=True)
        self.file = self.root / "Mr-Aurevo-X" / "Dashboard" / "blacklist.txt"
        self.parts = ("Mr-Aurevo-X", "Dashboard", "blacklist.txt")

    def test_reads_a_plain_file(self) -> None:
        self.file.write_bytes(b"1.2.3.4\n")
        self.assertEqual(wp.read_file_no_link(self.root, self.parts, 100), b"1.2.3.4\n")
        self.file.write_bytes(b"")
        self.assertEqual(wp.read_file_no_link(self.root, self.parts, 100), b"")

    def test_missing_file_is_none(self) -> None:
        self.assertIsNone(wp.read_file_no_link(self.root, self.parts, 100))
        self.assertIsNone(wp.read_file_no_link(self.root / "nope", self.parts, 100))

    def test_junction_on_the_way_is_refused(self) -> None:
        secret = self.root / "secret"
        secret.mkdir()
        (secret / "blacklist.txt").write_bytes(b"secret")
        link = self.root / "Mr-Aurevo-X" / "Dashboard"
        link.rmdir()
        made = subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(secret)], capture_output=True, check=False)
        if made.returncode != 0:
            self.skipTest("junction not available")
        self.addCleanup(link.rmdir)
        with self.assertRaises(wp.FolderError):
            wp.read_file_no_link(self.root, self.parts, 100)

    def test_hard_link_and_size_are_refused(self) -> None:
        other = self.root / "other.txt"
        other.write_bytes(b"x")
        import os
        os.link(other, self.file)
        with self.assertRaises(wp.FolderError):
            wp.read_file_no_link(self.root, self.parts, 100)
        self.file.unlink()
        self.file.write_bytes(b"y" * 101)
        with self.assertRaises(wp.FolderError):
            wp.read_file_no_link(self.root, self.parts, 100)

    def test_folder_instead_of_file_reads_nothing(self) -> None:
        self.file.mkdir()  # cannot be opened as a file: treated as missing
        self.assertIsNone(wp.read_file_no_link(self.root, self.parts, 100))


class UserProfileTests(unittest.TestCase):
    def test_local_appdata(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = wp.user_profile_dir(Path(tmp))
            self.assertEqual(folder, Path(tmp) / "Mr-Aurevo-X" / "Dashboard" / "WebView2")
            self.assertTrue(folder.is_dir())


if __name__ == "__main__":
    unittest.main()
