# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""Checks for the elevated bridge guards. Runs without Windows or pywebview."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "host"
sys.path.insert(0, str(HOST))

import capture  # noqa: E402
import guard  # noqa: E402
import webview_guard  # noqa: E402


class GuardTests(unittest.TestCase):
    def test_uac_cancel_is_not_success(self) -> None:
        self.assertTrue(guard.elevation_accepted(33))
        self.assertTrue(guard.elevation_accepted(42))
        self.assertFalse(guard.elevation_accepted(1223))
        self.assertFalse(guard.elevation_accepted(5))
        self.assertFalse(guard.elevation_accepted(0))
        self.assertFalse(guard.elevation_accepted(32))

    def test_standard_flag_and_env(self) -> None:
        self.assertTrue(guard.standard_requested(["--standard"], None))
        self.assertTrue(guard.standard_requested([], "1"))
        self.assertTrue(guard.standard_requested([], " YES "))
        self.assertFalse(guard.standard_requested([], None))
        self.assertFalse(guard.standard_requested(["--other"], "0"))

    def test_bool_rejects_truthy_strings(self) -> None:
        self.assertTrue(guard.as_bool(True))
        self.assertFalse(guard.as_bool(False))
        with self.assertRaises(ValueError):
            guard.as_bool("false")
        with self.assertRaises(ValueError):
            guard.as_bool(1)

    def test_pid_and_port_ranges(self) -> None:
        self.assertEqual(guard.as_pid(1234), 1234)
        self.assertEqual(guard.as_port(443), 443)
        for value in (True, False, 0, -1, 2**32, "12", 1.0):
            with self.assertRaises(ValueError):
                guard.as_pid(value)
        for value in (0, 65536, True, "80"):
            with self.assertRaises(ValueError):
                guard.as_port(value)

    def test_process_name(self) -> None:
        self.assertEqual(guard.as_process_name("  chrome.exe "), "chrome.exe")
        for value in ("", "a\\b", "a/b", "C:evil", "bad\nname", "x" * 261, 12, None):
            with self.assertRaises(ValueError):
                guard.as_process_name(value)

    def test_ipv4_and_drive(self) -> None:
        self.assertEqual(guard.as_ipv4(" 8.8.8.8 "), "8.8.8.8")
        with self.assertRaises(ValueError):
            guard.as_ipv4("2001:db8::1")
        with self.assertRaises(ValueError):
            guard.as_ipv4("example.com")
        with self.assertRaises(ValueError):
            guard.as_ipv4("192.168.001.1")
        self.assertEqual(guard.as_drive_letter("c"), "C")
        self.assertEqual(guard.as_drive_letter("D:"), "D")
        for value in ("C:\\Windows", "CC", "", "1", None):
            with self.assertRaises(ValueError):
                guard.as_drive_letter(value)

    def test_view_allowlist(self) -> None:
        self.assertEqual(guard.as_view("CPU"), "cpu")
        self.assertEqual(guard.as_view("gpu"), "gpu")
        self.assertEqual(guard.as_view(None), "")
        with self.assertRaises(ValueError):
            guard.as_view("connections")
        with self.assertRaises(ValueError):
            guard.as_view(1)
        with self.assertRaises(ValueError):
            guard.as_view("../gpu")

    def test_gpu_tab_stays_inside_csp_and_view_guard(self) -> None:
        root = Path(__file__).resolve().parents[1]
        html = (root / "ui" / "index.html").read_text(encoding="utf-8")
        js = (root / "ui" / "gpu.js").read_text(encoding="utf-8")
        bridge = (root / "host" / "host.py").read_text(encoding="utf-8")
        self.assertIn("script-src 'self' file:", html)
        self.assertIn('src="gpu.js"', html)
        self.assertNotIn("<script>", html)
        for banned in ("eval(", "new Function", "fetch(", "XMLHttpRequest", "WebSocket"):
            self.assertNotIn(banned, js)
        # Since v0.8.1 the wording lives in i18n.js; gpu.js only references the key.
        i18n = (root / "ui" / "i18n.js").read_text(encoding="utf-8")
        self.assertIn('D.t("gpuStandard")', js)
        self.assertIn("gpuStandard:", i18n)
        self.assertIn("Mode standard", i18n)
        self.assertLess(bridge.index("guard.as_view(view)"), bridge.index('view == "gpu"'))

    def test_blacklist_import(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            good = folder / "list.txt"
            good.write_text("1.2.3.4\n", encoding="utf-8")
            self.assertEqual(guard.as_blacklist_import([str(good)]), good)
            huge = folder / "big.csv"
            huge.write_bytes(b"a" * (4 * 1024 * 1024 + 1))
            with self.assertRaises(ValueError):
                guard.as_blacklist_import(str(huge))
            other = folder / "notes.md"
            other.write_text("x", encoding="utf-8")
            with self.assertRaises(ValueError):
                guard.as_blacklist_import((str(other),))

    def test_k9_configured_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            k9 = folder / "k9.exe"
            custom = folder / "from-env.exe"
            notes = folder / "notes.txt"
            missing = folder / "missing.exe"
            k9.write_bytes(b"k9")
            custom.write_bytes(b"cfg")
            notes.write_text("no", encoding="utf-8")
            self.assertEqual(guard.as_k9_exe(k9), k9)
            self.assertEqual(guard.as_k9_exe(custom), custom)
            self.assertIsNone(guard.as_k9_exe(notes))
            self.assertIsNone(guard.as_k9_exe(missing))
            self.assertIsNone(guard.as_k9_exe(folder))
            self.assertIsNone(guard.as_k9_exe(None))

    def test_file_url_allows_only_the_ui_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            ui = root / "ui"
            fonts = ui / "fonts"
            fonts.mkdir(parents=True)
            page = ui / "index.html"
            page.write_text("<html></html>", encoding="utf-8")
            font = fonts / "font.woff2"
            font.write_bytes(b"otf")
            secret = root / "secret.html"
            secret.write_text("no", encoding="utf-8")
            self.assertTrue(guard.is_allowed_ui_url(page.as_uri(), ui))
            self.assertTrue(guard.is_allowed_ui_url(font.as_uri(), ui))
            self.assertFalse(guard.is_allowed_ui_url(secret.as_uri(), ui))
            self.assertFalse(guard.is_allowed_ui_url("https://example.com/ui/index.html", ui))
            self.assertFalse(guard.is_allowed_ui_url("file://evil.example/share/index.html", ui))
            escaped = page.as_uri().replace("index.html", "../secret.html")
            self.assertFalse(guard.is_allowed_ui_url(escaped, ui))
            outside = root / "outside.js"
            outside.write_text("x", encoding="utf-8")
            link = ui / "link.js"
            try:
                link.symlink_to(outside)
            except OSError as exc:
                # Windows needs Developer Mode or admin rights to create a symlink.
                self.skipTest(f"cannot create a symlink here: {exc}")
            self.assertFalse(guard.is_allowed_ui_url(link.as_uri(), ui))

    def test_windows_file_url_shape(self) -> None:
        path = guard.file_url_to_path("file:///C:/Dashboard/ui/index.html")
        self.assertIsNotNone(path)
        assert path is not None
        self.assertEqual(path.as_posix(), "C:/Dashboard/ui/index.html")
        local = guard.file_url_to_path("file://localhost/C:/Dashboard/ui/app.js")
        self.assertIsNotNone(local)
        self.assertIsNone(guard.file_url_to_path("https://example.com/"))
        self.assertIsNone(guard.file_url_to_path("file://server/share/ui/index.html"))

    def test_hash_list_covers_every_pinned_dll(self) -> None:
        hash_file = Path(__file__).resolve().parents[1] / "tools" / "lhm-hashes.txt"
        names: list[str] = []
        for line in hash_file.read_text(encoding="utf-8").splitlines():
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            name, digest = text.split()
            self.assertEqual(len(digest), 64)
            int(digest, 16)
            names.append(name)
        self.assertEqual(len(names), len(set(names)))
        self.assertIn("LibreHardwareMonitorLib.dll", names)
        self.assertGreaterEqual(len(names), 20)
        pinned = dict(line.split() for line in hash_file.read_text(encoding="utf-8").splitlines() if line[:1].isalnum())
        self.assertEqual(
            pinned["LibreHardwareMonitorLib.dll"],
            "6EBC194316536BA61AF5BE24508AD9FCBB2ECC685E716C12E787C79530F66BF0",
        )

    def test_capture_does_not_open_devices_until_enabled(self) -> None:
        original = capture._wpcap
        capture._wpcap = object()
        try:
            manager = capture.CaptureManager()
            manager.sync({"{GUID}": {b"\x7f\x00\x00\x01"}})
            self.assertEqual(manager.status()["devices"], 0)
            self.assertFalse(manager.enabled)
            manager.set_enabled(True)
            self.assertTrue(manager.enabled)
            manager.set_enabled(False)
            self.assertFalse(manager.enabled)
            self.assertEqual(manager.status()["devices"], 0)
        finally:
            capture._wpcap = original

    def test_settings_lock_existing_keys_only(self) -> None:
        settings = {"ALLOW_DOWNLOADS": True, "OPEN_EXTERNAL_LINKS_IN_BROWSER": False}
        webview_guard.apply_webview_settings(settings)
        self.assertFalse(settings["ALLOW_DOWNLOADS"])
        self.assertTrue(settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"])
        webview_guard.apply_webview_settings({})
        webview_guard.apply_webview_settings(None)


if __name__ == "__main__":
    unittest.main()
