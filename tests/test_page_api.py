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

PYWEBVIEW_BRIDGE_CALL = webview_util.js_bridge_call  # unguarded, saved before any test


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
        PYWEBVIEW_BRIDGE_CALL(window, name, params, "1")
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


class BridgeGuardTests(unittest.TestCase):
    """The guard in front of pywebview's js_bridge_call (REGLES-COMMUNES, apps pywebview)."""

    def setUp(self) -> None:
        patches = [
            mock.patch.object(webview_util, "js_bridge_call", PYWEBVIEW_BRIDGE_CALL),
            mock.patch.object(window_chrome, "_bridge_names", set()),
            mock.patch.object(window_chrome._log, "warning"),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.target = _Target()
        self.page = window_chrome.PageApi(self.target, ["hello"])
        window_chrome.install_bridge_guard(["hello"])

    def call(self, name: object, params: object, wait: float = 0.2) -> bool:
        done = threading.Event()
        window = types.SimpleNamespace(
            _functions={}, _js_api=self.page, evaluate_js=lambda _code: done.set(),
            move=lambda *xy: done.set(),
        )
        with mock.patch.object(webview_util.logger, "error"):
            webview_util.js_bridge_call(window, name, params, "1")
        return done.wait(wait)

    def test_refused(self) -> None:
        for name in ("_x.y", "_window.load_url", "__class__", "__setattr__", "unknown", "other",
                     "hello.__globals__.clear", "hello.x", "pywebviewStateUpdate",
                     "pywebviewStateDelete", "pywebviewEventHandler", "pywebviewAsyncCallback", None, 3):
            with self.subTest(name=name):
                self.assertFalse(self.call(name, ["x"]))
        self.assertFalse(self.call("pywebviewMoveWindow", ["1", 2]))
        self.assertFalse(self.call("pywebviewMoveWindow", [1, 2, 3]))
        self.assertEqual(self.target.calls, [])
        self.assertTrue(window_chrome._log.warning.called)

    def test_whitelist_and_window_move_still_work(self) -> None:
        self.assertTrue(self.call("hello", ["a", 3], wait=2))
        self.assertEqual(self.target.calls, [("hello", "a", 3)])
        self.assertTrue(self.call("pywebviewMoveWindow", [10, 20], wait=2))

    def test_guard_is_installed_once_and_covers_loaded_backends(self) -> None:
        guarded = webview_util.js_bridge_call
        window_chrome.install_bridge_guard(["hello"])
        self.assertIs(webview_util.js_bridge_call, guarded)
        backend = types.ModuleType("webview.platforms.fake")
        backend.js_bridge_call = PYWEBVIEW_BRIDGE_CALL
        with mock.patch.dict(sys.modules, {"webview.platforms.fake": backend}):
            window_chrome.install_bridge_guard(["hello"])
        self.assertTrue(getattr(backend.js_bridge_call, "_whitelist_guard", False))
        for bad in ("a.b", "_x", "__class__", ""):
            with self.subTest(name=bad), self.assertRaises(ValueError):
                window_chrome.install_bridge_guard([bad])

    def test_every_dashboard_method_passes_the_guard(self) -> None:
        with mock.patch.object(window_chrome, "_bridge_names", set()):
            window_chrome.install_bridge_guard(host.PAGE_API)
            for name in host.PAGE_API:
                with self.subTest(name=name):
                    self.assertTrue(window_chrome.bridge_call_allowed(name, []))
            self.assertFalse(window_chrome.bridge_call_allowed("get_suite_language", []))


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
        self.assertIn("install_bridge_guard(page_api)", src)
        self.assertIn("page_api=PAGE_API", (ROOT / "host" / "host.py").read_text(encoding="utf-8"))


class FileDialogTests(unittest.TestCase):
    def test_block_list_import_opens_the_window_in_both_languages(self) -> None:
        """pywebview refuses a file type whose name has punctuation, and the window never opens."""
        for lang in ("fr", "en"):
            opened: list[tuple] = []

            def dialog(_kind: object, file_types: tuple = (), opened: list = opened) -> None:
                for file_type in file_types:
                    webview_util.parse_file_type(file_type)  # what Window.create_file_dialog does first
                opened.append(file_types)

            page = types.SimpleNamespace(_window=types.SimpleNamespace(create_file_dialog=dialog))
            with mock.patch.object(host.release_notice, "suite_language", return_value=lang):
                self.assertEqual(host.Api.import_blacklist(page), {"ok": False, "cancelled": True})
            self.assertEqual(len(opened), 1)


if __name__ == "__main__":
    unittest.main()
