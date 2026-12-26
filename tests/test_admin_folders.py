# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The WebView2 profile of an elevated Dashboard: only in folders administrators
control (REGLES: an elevated process never writes where the user can)."""

from __future__ import annotations

import re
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


class TakeOverTests(unittest.TestCase):
    """A folder the user created first under %ProgramData% (any program can) is taken
    over by the elevated Dashboard instead of blocking it, without following links."""

    def setUp(self) -> None:
        self.base = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.base, True)
        self.sid = wp.current_user_sid()
        self.sddl = wp.PARENT_SDDL + f"(A;OICI;FA;;;{self.sid})"

    def junction(self, link: Path, target: Path) -> None:
        if subprocess.run(["cmd", "/c", "mklink", "/J", str(link), str(target)],
                          capture_output=True, check=False).returncode != 0:
            self.skipTest("junction not available")
        self.addCleanup(lambda: link.rmdir() if link.exists() else None)

    @staticmethod
    def rights(path: Path) -> str:
        """The ACEs of a DACL, without the inherited / protected marks."""
        return re.sub(r"ID(?=[;A-Z]*;)", "", wp.dacl_sddl(path)).replace("D:P", "D:")

    def test_takes_over_without_touching_what_it_holds(self) -> None:
        folder = self.base / "Mr-Aurevo-X"
        (folder / "child" / "grand").mkdir(parents=True)
        (folder / "file.txt").write_bytes(b"x")
        outside = self.base / "outside"
        (outside / "inner").mkdir(parents=True)
        self.junction(folder / "link", outside)
        inside = [folder / "child", folder / "file.txt"]
        untouched = [folder / "child" / "grand", outside, outside / "inner"]
        rights = {p: self.rights(p) for p in inside}
        exact = {p: wp.dacl_sddl(p) for p in untouched}
        self.assertFalse(wp.dacl_sddl(folder).startswith("D:P"))
        wp.take_over_dir(folder, self.sddl, self.sid, self.sid)
        self.assertEqual(wp.dacl_sddl(folder), self.sddl)
        self.assertEqual(wp.owner_sid(folder), self.sid)
        # Windows keeps the rights its entries had (made explicit): none added, none of the new ones.
        self.assertEqual({p: self.rights(p) for p in inside}, rights)
        self.assertEqual({p: wp.dacl_sddl(p) for p in untouched}, exact)  # deeper, and through the link: unchanged

    def test_junction_is_refused(self) -> None:
        outside = self.base / "outside"
        outside.mkdir()
        before = wp.dacl_sddl(outside)
        self.junction(self.base / "Mr-Aurevo-X", outside)
        with self.assertRaises(wp.FolderError):
            wp.take_over_dir(self.base / "Mr-Aurevo-X", self.sddl, self.sid, self.sid)
        self.assertEqual(wp.dacl_sddl(outside), before)

    def test_other_owner_is_refused(self) -> None:
        folder = self.base / "Mr-Aurevo-X"
        folder.mkdir()
        before = wp.dacl_sddl(folder)
        with self.assertRaises(wp.FolderError):
            wp.take_over_dir(folder, self.sddl, "S-1-5-21-1-2-3-1001", self.sid)
        self.assertEqual(wp.dacl_sddl(folder), before)

    def test_protected_dir_takes_over_only_for_the_user(self) -> None:
        folder = self.base / "x"
        folder.mkdir()
        (folder / "planted.json").write_bytes(b"x")
        with unittest.mock.patch.object(wp, "take_over_dir") as took, \
             unittest.mock.patch.object(wp, "owner_sid", side_effect=[self.sid, "S-1-5-32-544"]):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS, self.sid, self.sid)
        took.assert_called_once_with(folder, self.sddl, self.sid, self.sid)
        # What a program of the user had put there is never used: kept aside, in a new folder.
        self.assertEqual(list(folder.iterdir()), [])
        self.assertEqual([p.read_bytes() for p in self.base.glob("x.old-*/planted.json")], [b"x"])
        with unittest.mock.patch.object(wp, "take_over_dir"), \
             unittest.mock.patch.object(wp, "owner_sid", return_value=self.sid), \
             self.assertRaises(wp.FolderError):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS, self.sid, self.sid)  # still not admin-owned
        with self.assertRaises(wp.FolderError):
            wp._protected_dir(folder, self.sddl, wp.TRUSTED_OWNERS)  # no user given: refused

    def test_every_folder_of_the_chain_may_be_taken_over_for_this_user_only(self) -> None:
        with unittest.mock.patch.object(wp, "_protected_dir") as made:
            wp.elevated_data_dir(self.base, self.sid)
        self.assertEqual(len(made.call_args_list), 4)
        for call in made.call_args_list:
            self.assertEqual(call.args[2:], (wp.TRUSTED_OWNERS, self.sid, "BA"))


class WriteFileTests(unittest.TestCase):
    def test_writes_and_replaces(self) -> None:
        with tempfile.TemporaryDirectory() as t:
            target = Path(t) / "blacklist.txt"
            wp.write_protected_file(target, b"1")
            wp.write_protected_file(target, b"22")
            self.assertEqual(target.read_bytes(), b"22")
            self.assertEqual([x.name for x in Path(t).iterdir()], ["blacklist.txt"])

    def test_never_opens_an_existing_temp_name(self) -> None:
        import os
        with tempfile.TemporaryDirectory() as t:
            outside = Path(t) / "outside.txt"
            outside.write_bytes(b"keep")
            target = Path(t) / "blacklist.txt"
            planted = target.with_name(f"blacklist.txt.{os.getpid()}.{'ab' * 8}.tmp")
            os.link(outside, planted)
            with unittest.mock.patch.object(wp.secrets, "token_hex", return_value="ab" * 8), \
                 self.assertRaises(FileExistsError):
                wp.write_protected_file(target, b"evil")
            self.assertEqual(outside.read_bytes(), b"keep")
            self.assertTrue(planted.exists())
            self.assertFalse(target.exists())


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
