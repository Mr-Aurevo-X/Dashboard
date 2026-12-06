# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""v0.8.3: pinned DLLs, bundled UI only, browser without admin token, shared settings, monitor lock."""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import lhm  # noqa: E402
import release_notice  # noqa: E402
import shell_open  # noqa: E402


def _pin(folder: Path, files: dict[str, bytes]) -> Path:
    lines = []
    for name, data in files.items():
        (folder / name).write_bytes(data)
        lines.append(f"{name} {hashlib.sha256(data).hexdigest().upper()}")
    hashes = folder / "hashes.txt"
    hashes.write_text("# test\n" + "\n".join(lines) + "\n", encoding="utf-8")
    return hashes


class PinnedDllTests(unittest.TestCase):
    def test_matching_bin_is_accepted(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            hashes = _pin(folder, {"LibreHardwareMonitorLib.dll": b"lhm", "HidSharp.dll": b"hid"})
            lhm.verify_bin(folder, hashes)

    def test_tampered_dll_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            hashes = _pin(folder, {"LibreHardwareMonitorLib.dll": b"lhm"})
            (folder / "LibreHardwareMonitorLib.dll").write_bytes(b"evil")
            with self.assertRaises(PermissionError):
                lhm.verify_bin(folder, hashes)

    def test_extra_dll_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            hashes = _pin(folder, {"LibreHardwareMonitorLib.dll": b"lhm"})
            (folder / "version.dll").write_bytes(b"planted")
            with self.assertRaises(PermissionError):
                lhm.verify_bin(folder, hashes)

    def test_missing_hash_list_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "LibreHardwareMonitorLib.dll").write_bytes(b"lhm")
            with self.assertRaises(FileNotFoundError):
                lhm.verify_bin(folder, folder / "absent.txt")
            with self.assertRaises(FileNotFoundError):
                lhm.verify_bin(folder, None)

    def test_repo_bin_matches_pinned_list(self) -> None:
        bin_dir = ROOT / "bin"
        if not (bin_dir / "LibreHardwareMonitorLib.dll").is_file():
            self.skipTest("bin\\ not downloaded")
        lhm.verify_bin(bin_dir, ROOT / "tools" / "lhm-hashes.txt")

    def test_exe_packs_hash_list_and_ignores_outside_files(self) -> None:
        spec = (ROOT / "Dashboard.spec").read_text(encoding="utf-8")
        self.assertIn("lhm-hashes.txt", spec)
        self.assertIn("'shell_open'", spec)
        host = (ROOT / "host" / "host.py").read_text(encoding="utf-8")
        ui_fn = host[host.index("def ui_dir"):host.index("def data_dir")]
        self.assertNotIn('external / "index.html"', ui_fn)
        self.assertIn("bundle_dir()", ui_fn)
        lhm_fn = host[host.index("def lhm_dir"):host.index("def lhm_hash_file")]
        self.assertNotIn("for base in", lhm_fn)


class ShellOpenTests(unittest.TestCase):
    def test_admin_uses_explorer(self) -> None:
        with mock.patch.object(shell_open, "_is_admin", return_value=True), \
             mock.patch.object(shell_open.subprocess, "Popen") as popen:
            shell_open.open_url("https://github.com/Mr-Aurevo-X/Dashboard-Releases/releases/latest")
        args = popen.call_args[0][0]
        self.assertTrue(args[0].lower().endswith("explorer.exe"))
        self.assertEqual(args[1], "https://github.com/Mr-Aurevo-X/Dashboard-Releases/releases/latest")

    def test_rejects_non_https_and_injection(self) -> None:
        for bad in ("http://x.example", "file:///C:/Windows", 'https://a" /c calc', "https://a b", 3):
            with self.assertRaises(ValueError):
                shell_open.open_url(bad)  # type: ignore[arg-type]

    def test_no_direct_startfile_for_urls(self) -> None:
        for name in ("release_notice.py", "about_info.py"):
            text = (ROOT / "host" / name).read_text(encoding="utf-8")
            self.assertNotIn("os.startfile", text, name)


class SharedSettingsTests(unittest.TestCase):
    def test_merge_keeps_other_apps_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user-settings.json"
            path.write_text('{"accent":"#fff"}', encoding="utf-8")
            with mock.patch.object(release_notice, "user_settings_path", return_value=path):
                res = release_notice.set_suite_language("en")
            self.assertTrue(res["ok"])
            self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"accent": "#fff", "language": "en"})
            self.assertEqual([p.name for p in Path(tmp).iterdir()], ["user-settings.json"])

    def test_corrupt_file_is_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user-settings.json"
            path.write_text('{"accent": "#fff", broken', encoding="utf-8")
            with mock.patch.object(release_notice, "user_settings_path", return_value=path):
                res = release_notice.set_github_update_check(False)
                self.assertEqual(release_notice.suite_language(), "fr")
            self.assertFalse(res["ok"])
            self.assertEqual(path.read_text(encoding="utf-8"), '{"accent": "#fff", broken')


class MonitorLockTests(unittest.TestCase):
    def test_monitor_built_under_lock(self) -> None:
        host = (ROOT / "host" / "host.py").read_text(encoding="utf-8")
        fn = host[host.index("def _monitor"):host.index("def list_drives")]
        self.assertIn("with self._conn_lock:", fn)


if __name__ == "__main__":
    unittest.main()
