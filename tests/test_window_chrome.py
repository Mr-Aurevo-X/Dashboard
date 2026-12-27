# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""Title bar: the resize edges leave the window buttons clickable, maximise follows the
real window state, the page cannot replace the window, dialogs are centred."""

from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import window_chrome  # noqa: E402

CSS = (ROOT / "ui" / "hub-chrome.css").read_text(encoding="utf-8")


def _edge(name: str) -> dict[str, int]:
    rule = re.search(r"\.hub-resize-edge\.%s \{([^}]*)\}" % name, CSS)
    assert rule, name
    return {k: int(v) for k, v in re.findall(r"(top|bottom|left|right|width|height): (\d+)(?:px)?;", rule.group(1))}


class EdgeTests(unittest.TestCase):
    # Buttons: 28px high, centred in the 44px bar (top 8px); the bar's right padding is 8px.
    BUTTON_TOP = (44 - 28) // 2
    BAR_RIGHT_PADDING = 8

    def test_top_edges_stop_above_the_buttons(self) -> None:
        self.assertIn("--hub-titlebar-h: 44px", CSS)
        self.assertIn("height: 28px", CSS)
        for name in ("n", "nw", "ne"):
            with self.subTest(edge=name):
                e = _edge(name)
                self.assertEqual(e["top"], 0)
                self.assertLessEqual(e["top"] + e["height"], self.BUTTON_TOP)

    def test_right_edges_stay_out_of_the_close_button(self) -> None:
        e = _edge("e")
        self.assertEqual(e["right"], 0)
        self.assertLessEqual(e["width"], self.BAR_RIGHT_PADDING)
        ne = _edge("ne")
        self.assertLessEqual(ne["width"], self.BAR_RIGHT_PADDING)

    def test_no_edges_when_maximised_and_dialogs_centred(self) -> None:
        self.assertIn("body.win-maximized .hub-resize-edges", CSS)
        self.assertRegex(CSS, r"dialog:modal \{\s*margin: auto;")
        js = (ROOT / "ui" / "hub-chrome.js").read_text(encoding="utf-8")
        self.assertIn('classList.toggle("win-maximized"', js)


class _Window:
    def __init__(self) -> None:
        self.calls: list[str] = []

    def maximize(self) -> None:
        self.calls.append("maximize")

    def restore(self) -> None:
        self.calls.append("restore")


class _Api(window_chrome.WindowChromeMixin):
    pass


class MaximizeTests(unittest.TestCase):
    def test_page_cannot_replace_the_window(self) -> None:
        self.assertFalse(hasattr(window_chrome.WindowChromeMixin, "set_window"))

    def _toggle(self, zoomed: bool) -> list[str]:
        api = _Api()
        api._window = _Window()
        api._maximized = not zoomed  # stale flag: the real state must win
        user32 = mock.Mock()
        user32.IsZoomed.return_value = int(zoomed)
        with mock.patch.object(api, "_resolve_hwnd", return_value=1234), \
             mock.patch.object(window_chrome.sys, "platform", "win32"), \
             mock.patch.object(window_chrome.ctypes, "windll", mock.Mock(user32=user32), create=True):
            api.window_toggle_maximize()
        return api._window.calls

    def test_toggle_reads_the_real_state(self) -> None:
        self.assertEqual(self._toggle(zoomed=True), ["restore"])
        self.assertEqual(self._toggle(zoomed=False), ["maximize"])

    def test_no_edge_resize_while_maximised(self) -> None:
        api = _Api()
        user32 = mock.Mock()
        user32.IsZoomed.return_value = 1
        with mock.patch.object(api, "_resolve_hwnd", return_value=1234), \
             mock.patch.object(window_chrome.sys, "platform", "win32"), \
             mock.patch.object(window_chrome.ctypes, "windll", mock.Mock(user32=user32), create=True):
            self.assertEqual(api.set_window_bounds(0, 0, 800, 600)["error"], "maximized")
            self.assertEqual(api.window_start_resize("top")["error"], "maximized")
        user32.SetWindowPos.assert_not_called()


class TitleBarTests(unittest.TestCase):
    def test_name_and_version_only(self) -> None:
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        bar = html.split('id="hubTitlebar"', 1)[1].split("</header>", 1)[0]
        self.assertNotIn("Mr-Aurevo", bar)
        self.assertNotIn(">MX<", bar)
        self.assertIn('class="hub-tool-version" id="hubVersion"></span>', bar)
        self.assertIn("api.get_version()", (ROOT / "ui" / "hub-chrome.js").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
