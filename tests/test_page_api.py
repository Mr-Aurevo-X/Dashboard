# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The page reaches only the whitelisted API methods.

pywebview lists the public methods of js_api (and of its public attributes, recursively),
and its call resolver follows any dotted name, private and dunder names included. These
tests run pywebview's own code against window_chrome.PageApi.
"""

from __future__ import annotations

import inspect
import re
import sys
import textwrap
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import webview.util as webview_util  # noqa: E402
import window_chrome  # noqa: E402

with mock.patch.dict(sys.modules):
    import host  # noqa: E402


def pywebview_function_list(js_api: object) -> dict[str, list[str]]:
    """The list pywebview sends to the page, computed by its own get_functions()."""
    src = inspect.getsource(webview_util.inject_pywebview)
    body = src[src.index("    def get_functions") : src.index("    def generate_func")]
    ns: dict = {"inspect": inspect, "logger": webview_util.logger, "exposed_objects": []}
    exec("def get_args(func):\n    return list(inspect.getfullargspec(func).args)\n" + textwrap.dedent(body), ns)  # noqa: S102
    return ns["get_functions"](js_api)


class _Target:
    secret = Path("C:/Windows/System32/drivers/etc/hosts")

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self._window = types.SimpleNamespace(load_url=lambda url: self.calls.append(("load_url", url)))

    def hello(self, name: str, times: int = 1) -> dict:
        self.calls.append(("hello", name, times))
        return {"ok": True}

    def other(self) -> None:
        self.calls.append(("other",))

    def _private(self) -> None:
        self.calls.append(("_private",))


def bridge_call(page: window_chrome.PageApi, name: str, params: list, wait: float = 2.0) -> bool:
    """Run pywebview's real js_bridge_call; True when it started a Python call."""
    done = threading.Event()
    window = types.SimpleNamespace(_functions={}, _js_api=page, evaluate_js=lambda _code: done.set())
    with mock.patch.object(webview_util.logger, "error"):
        webview_util.js_bridge_call(window, name, params, "1")
    return done.wait(wait)


class PageApiTests(unittest.TestCase):
    def test_lists_only_the_whitelist(self) -> None:
        page = window_chrome.PageApi(_Target(), ["hello"])
        self.assertEqual(pywebview_function_list(page), {"hello": ["name", "times"]})

    def test_whitelisted_call_goes_through(self) -> None:
        target = _Target()
        self.assertTrue(bridge_call(window_chrome.PageApi(target, ["hello"]), "hello", ["x", 2]))
        self.assertEqual(target.calls, [("hello", "x", 2)])

    def test_every_other_name_is_refused(self) -> None:
        target = _Target()
        page = window_chrome.PageApi(target, ["hello"])
        for name in (
            "other", "_private", "_window.load_url", "secret.write_text", "__setattr__",
            "__init__", "__class__", "__dir__", "_calls", "hello.__self__.other",
            "hello.__func__", "hello.__wrapped__", "hello.__self__",
        ):
            with self.subTest(name=name):
                self.assertFalse(bridge_call(page, name, ["http://example.invalid"], wait=0.2))
        time.sleep(0.1)
        self.assertEqual(target.calls, [])

    def test_wrapper_leads_nowhere(self) -> None:
        page = window_chrome.PageApi(_Target(), ["hello"])
        call = page.hello
        self.assertEqual(call.__globals__, {"__builtins__": {}})
        self.assertEqual(call.__builtins__, {})
        self.assertFalse(hasattr(call, "__self__") or hasattr(call, "__wrapped__"))
        self.assertTrue(bridge_call(page, "hello.__globals__.clear", []))  # clears its own empty dict
        self.assertIn("PageApi", vars(window_chrome))
        self.assertIn("len", vars(__builtins__) if not isinstance(__builtins__, dict) else __builtins__)

    def test_refuses_bad_names_and_cannot_be_changed(self) -> None:
        for name in ("_private", "secret", "missing", "hello.x", "__init__"):
            with self.subTest(name=name), self.assertRaises(ValueError):
                window_chrome.PageApi(_Target(), [name])
        page = window_chrome.PageApi(_Target(), ["hello"])
        with self.assertRaises(AttributeError):
            page.hello = None  # type: ignore[method-assign]


class DashboardApiTests(unittest.TestCase):
    def test_public_methods_are_exactly_the_whitelist(self) -> None:
        public = {n for n, _ in inspect.getmembers(host.Api) if not n.startswith("_")}
        self.assertEqual(public, set(host.PAGE_API))
        self.assertEqual(len(host.PAGE_API), len(set(host.PAGE_API)))

    def test_page_sees_exactly_the_whitelist(self) -> None:
        api = host.Api.__new__(host.Api)  # no samplers needed to list methods
        listed = pywebview_function_list(window_chrome.PageApi(api, host.PAGE_API))
        self.assertEqual(sorted(listed), sorted(host.PAGE_API))

    def test_no_public_attribute_on_a_live_api(self) -> None:
        api = host.Api()
        attrs = [n for n in dir(api) if not n.startswith("_") and not inspect.ismethod(getattr(api, n))]
        self.assertEqual(attrs, [])

    def test_ui_calls_only_whitelisted_methods(self) -> None:
        ui = "\n".join(p.read_text(encoding="utf-8") for p in (ROOT / "ui").glob("*.js"))
        api_methods = {n for n, _ in inspect.getmembers(host.Api) if not n.startswith("_")}
        used = {n for n in re.findall(r"\b([a-z]+(?:_[a-z]+)+)\b", ui) if n in api_methods}
        self.assertEqual(used, set(host.PAGE_API))

    def test_window_is_created_with_the_guard(self) -> None:
        src = (ROOT / "host" / "window_chrome.py").read_text(encoding="utf-8")
        self.assertIn("js_api=PageApi(js_api, page_api)", src)
        self.assertIn("page_api=PAGE_API", (ROOT / "host" / "host.py").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
