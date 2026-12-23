# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""Update notice, About paths, and Dashboard-specific legal text."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import about_info  # noqa: E402
import release_notice  # noqa: E402

_FORBIDDEN = ("WifiKey", "Trad-X", "Traffic", "NetAdmin", "Launch-Hub", "psutil", "deep_translator")


class ReleaseNoticeTests(unittest.TestCase):
    def test_version_order(self) -> None:
        self.assertTrue(release_notice.is_remote_newer("v0.8.0", "0.7.0"))
        self.assertFalse(release_notice.is_remote_newer("v0.7.0", "0.7.0"))
        self.assertFalse(release_notice.is_remote_newer("0.6.0", "v0.8.0"))

    def test_repo_allowlist(self) -> None:
        with self.assertRaises(ValueError):
            release_notice._api_latest_release("Mr-Aurevo-X/Hub-Systeme")

    def test_release_url_stays_on_dashboard(self) -> None:
        rejected = release_notice.open_release_url(
            "https://github.com/Mr-Aurevo-X/Hub-Systeme/releases/latest"
        )
        self.assertFalse(rejected["ok"])
        old_channel = release_notice.open_release_url(
            "https://github.com/Mr-Aurevo-X/Dashboard-Releases/releases/latest"
        )
        self.assertFalse(old_channel["ok"])
        with mock.patch("release_notice.shell_open.open_url", return_value=None) as start:
            accepted = release_notice.open_release_url(
                "https://github.com/Mr-Aurevo-X/Dashboard/releases/latest"
            )
        self.assertTrue(accepted["ok"])
        start.assert_called_once()

    def test_single_channel_is_the_source_repo(self) -> None:
        self.assertEqual(release_notice.REPO, "Mr-Aurevo-X/Dashboard")
        with self.assertRaises(ValueError):
            release_notice._api_latest_release("Mr-Aurevo-X/Dashboard-Releases")

    def test_user_agent_names_app_version_and_source(self) -> None:
        self.assertEqual(
            release_notice.user_agent("v0.9.0"),
            "Dashboard/0.9.0 (+https://github.com/Mr-Aurevo-X/Dashboard)",
        )
        self.assertEqual(release_notice.user_agent("bad\r\nvalue").split(" ")[0], "Dashboard/0")

    def test_disabled_check_does_not_call_github(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user-settings.json"
            path.write_text('{"accent":"#fff","checkGithubUpdates":false}\n', encoding="utf-8")
            with mock.patch.object(release_notice, "user_settings_path", return_value=path), \
                 mock.patch.object(release_notice, "_api_latest_release", side_effect=AssertionError("network")):
                info = release_notice.check_latest(ROOT)
        self.assertTrue(info["skipped"])
        self.assertFalse(info["updateAvailable"])
        self.assertIsNone(info["message"])

    def test_newer_release_has_no_host_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "VERSION").write_text("0.7.0\n", encoding="utf-8")
            payload = {
                "tag_name": "v0.8.0",
                "html_url": "https://github.com/Mr-Aurevo-X/Dashboard/releases/tag/v0.8.0",
                "assets": [{"name": "Dashboard.zip"}],
            }
            with mock.patch.object(release_notice, "is_github_update_check_enabled", return_value=True), \
                 mock.patch.object(release_notice, "_api_latest_release", return_value=payload):
                info = release_notice.check_latest(root)
        self.assertTrue(info["ok"])
        self.assertTrue(info["updateAvailable"])
        self.assertEqual(info["remote"], "v0.8.0")
        self.assertTrue(info["hasZip"])
        self.assertIsNone(info["message"])

    def test_settings_merge_keeps_other_keys(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user-settings.json"
            path.write_text('{"accent":"#fff","language":"en"}\n', encoding="utf-8")
            with mock.patch.object(release_notice, "user_settings_path", return_value=path):
                release_notice.set_github_update_check(False)
                data = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(data["accent"], "#fff")
        self.assertEqual(data["language"], "en")
        self.assertIs(data["checkGithubUpdates"], False)

    def test_unreadable_settings_are_left_and_empty_ones_are_filled(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "user-settings.json"
            with mock.patch.object(release_notice, "user_settings_path", return_value=path), mock.patch.object(
                release_notice, "admin_settings_path", return_value=None
            ):
                path.write_bytes(b"{broken")
                self.assertFalse(release_notice.set_github_update_check(False)["ok"])
                self.assertEqual(path.read_bytes(), b"{broken")
                path.write_bytes(b"")
                self.assertTrue(release_notice.set_github_update_check(False)["ok"])
                self.assertEqual(json.loads(path.read_text(encoding="utf-8")), {"checkGithubUpdates": False})

    def test_shipped_version(self) -> None:
        version = (ROOT / "VERSION").read_text(encoding="utf-8").strip()
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertIn(f"\n## {version}", changelog, "VERSION has no CHANGELOG entry")


class AboutLegalTests(unittest.TestCase):
    def test_source_checkout_detection(self) -> None:
        self.assertTrue(about_info._looks_like_clone(ROOT))
        self.assertTrue(about_info._looks_like_clone(ROOT / "dist"))
        with tempfile.TemporaryDirectory() as tmp:
            self.assertFalse(about_info._looks_like_clone(Path(tmp)))
            (Path(tmp) / "Dashboard.spec").write_text("", encoding="utf-8")
            self.assertTrue(about_info._looks_like_clone(Path(tmp) / "dist"))

    def test_paths_hide_the_clone(self) -> None:
        info = about_info.about_local_paths(ROOT)
        self.assertEqual(info["repoUrl"], release_notice.REPO_URL)
        blob = json.dumps(info).lower()
        self.assertNotIn(json.dumps(str(ROOT)).strip('"').lower(), blob)
        ids = [row["id"] for row in info["paths"]]
        self.assertIn("data", ids)
        self.assertIn("settings", ids)

    def test_legal_is_dashboard_specific(self) -> None:
        folder = ROOT / "ui" / "legal"
        files = list(folder.glob("*.md"))
        self.assertEqual(len(files), 8)
        for path in files:
            text = path.read_text(encoding="utf-8")
            self.assertIn("Dashboard", text)
            for word in _FORBIDDEN:
                self.assertNotIn(word, text, path.name)
        mentions = about_info.read_legal(ROOT / "ui", "mentions", "fr")
        self.assertTrue(mentions["ok"])
        self.assertIn("github.com/Mr-Aurevo-X/Dashboard", mentions["text"])
        self.assertFalse(about_info.read_legal(ROOT / "ui", "../host", "fr")["ok"])
        self.assertFalse(about_info.read_legal(ROOT / "ui", "terms", "de")["ok"])

    def test_unknown_asset_is_rejected(self) -> None:
        result = about_info.copy_crypto_address("../../secret")
        self.assertFalse(result["ok"])
        listed = about_info.list_crypto_donations()
        self.assertGreaterEqual(listed["count"], 1)
        self.assertIn("btc", {row["id"] for row in listed["assets"]})


if __name__ == "__main__":
    unittest.main()
