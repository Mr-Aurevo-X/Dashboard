# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""Updates work before and after the repository moves from Mr-Aurevo-X to MrAurevo (no network)."""
from __future__ import annotations

import email
import io
import json
import sys
import unittest
import urllib.request
import urllib.response
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import release_notice  # noqa: E402

PAGE = "https://github.com/MrAurevo/Dashboard/releases/tag/v99.0.0"
ASKED = "https://api.github.com/repos/Mr-Aurevo-X/Dashboard/releases/latest"
MOVED = "https://api.github.com/repositories/123456/releases/latest"


class MovedRepository(urllib.request.HTTPSHandler):
    """api.github.com after a transfer: 301 to /repositories/<id>, then the release."""

    def __init__(self) -> None:
        super().__init__()
        self.asked: list[str] = []

    def https_open(self, req):
        self.asked.append(req.full_url)
        if req.full_url == MOVED:
            code, headers = 200, ""
            body = {"tag_name": "v99.0.0", "html_url": PAGE, "assets": []}
        else:
            code, headers, body = 301, f"Location: {MOVED}\n\n", {"message": "Moved Permanently"}
        answer = urllib.response.addinfourl(
            io.BytesIO(json.dumps(body).encode()), email.message_from_string(headers), req.full_url, code
        )
        answer.msg = "stub"
        return answer


class ReleaseOwnerTests(unittest.TestCase):
    def opened(self, url: str) -> bool:
        with mock.patch.object(release_notice.shell_open, "open_url") as start:
            result = release_notice.open_release_url(url)
        self.assertEqual(start.called, result["ok"], url)
        return result["ok"]

    def test_both_owners_are_accepted(self) -> None:
        self.assertTrue(self.opened("https://github.com/Mr-Aurevo-X/Dashboard/releases/tag/v99.0.0"))
        self.assertTrue(self.opened(PAGE))
        self.assertTrue(self.opened("https://github.com/mraurevo/Dashboard/releases/latest"))

    def test_everything_else_is_refused(self) -> None:
        for bad in (
            "https://github.com/mraurevo-x/Dashboard/releases/tag/v99.0.0",
            "https://github.com/mr-aurevo/Dashboard/releases/tag/v99.0.0",
            "https://github.com/evil/MrAurevo/Dashboard/releases/tag/v99.0.0",
            "https://github.com.evil.example/MrAurevo/Dashboard/releases/tag/v99.0.0",
            "https://github.com@evil.example/MrAurevo/Dashboard/releases/tag/v99.0.0",
            "http://github.com/MrAurevo/Dashboard/releases/tag/v99.0.0",
            "https://github.com/MrAurevo/Dashboard",
            "https://github.com/MrAurevo/Hub-Systeme/releases/latest",
        ):
            self.assertFalse(self.opened(bad), bad)

    def test_redirect_after_the_move_is_followed(self) -> None:
        github = MovedRepository()
        opener = urllib.request.build_opener(github)
        with mock.patch.object(urllib.request, "urlopen", opener.open):
            release = release_notice._api_latest_release(release_notice.REPO)
        self.assertEqual(github.asked, [ASKED, MOVED])
        self.assertEqual(release["tag_name"], "v99.0.0")
        self.assertTrue(self.opened(release["html_url"]))


if __name__ == "__main__":
    unittest.main()
