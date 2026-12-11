# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Programs started from the elevated Dashboard never inherit its admin token."""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import shell_open  # noqa: E402


class WindowsDirTests(unittest.TestCase):
    @unittest.skipUnless(sys.platform == "win32", "Windows API")
    def test_ignores_windir_variable(self) -> None:
        with mock.patch.dict(os.environ, {"WINDIR": r"C:\Fake", "SystemRoot": r"C:\Fake"}):
            self.assertNotEqual(shell_open.windows_dir(), Path(r"C:\Fake"))
            self.assertFalse(str(shell_open.system_dir()).lower().startswith(r"c:\fake"))
            self.assertFalse(shell_open._explorer().lower().startswith(r"c:\fake"))

    def test_no_environment_lookup_for_binaries(self) -> None:
        for name in ("shell_open.py", "blackbox.py", "capture.py"):
            text = (ROOT / "host" / name).read_text(encoding="utf-8")
            self.assertNotIn('environ.get("WINDIR"', text, name)
            self.assertNotIn('environ.get("SystemRoot"', text, name)


class OpenProgramTests(unittest.TestCase):
    def test_admin_goes_through_explorer(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "tool.exe"
            exe.write_bytes(b"MZ")
            with mock.patch.object(shell_open, "_is_admin", return_value=True), \
                 mock.patch.object(shell_open.subprocess, "Popen") as popen, \
                 mock.patch.object(shell_open.os, "startfile", create=True) as startfile:
                shell_open.open_program(exe)
            startfile.assert_not_called()
            args = popen.call_args[0][0]
            self.assertTrue(args[0].lower().endswith("explorer.exe"))
            self.assertEqual(args[1], str(exe))

    def test_rejects_bad_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "run.bat"
            script.write_text("@echo off", encoding="utf-8")
            for bad in (script, Path("relative.exe"), Path(tmp) / 'a".exe', "C:\\x.exe"):
                with self.assertRaises((ValueError, FileNotFoundError)):
                    shell_open.open_program(bad)  # type: ignore[arg-type]

    def test_k9_and_blackbox_use_open_program(self) -> None:
        host = (ROOT / "host" / "host.py").read_text(encoding="utf-8")
        fn = host[host.index("def open_k9"):host.index("def open_drive")]
        self.assertIn("shell_open.open_program(exe)", fn)
        self.assertNotIn("startfile", fn)
        blackbox = (ROOT / "host" / "blackbox.py").read_text(encoding="utf-8")
        self.assertIn("shell_open.open_program(exe)", blackbox)
        self.assertNotIn("startfile", blackbox)


if __name__ == "__main__":
    unittest.main()
