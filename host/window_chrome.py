# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Frameless tool chrome helpers for pywebview (EdgeChromium / WinForms).

Drag and edge-resize go through js_api only (ReleaseCapture + WM_NCLBUTTONDOWN,
plus pointer-driven SetWindowPos via get/set_window_bounds).
Do NOT install a Win32 WndProc NCHITTEST subclass — that path blacks out WebView2.
"""
from __future__ import annotations

import ctypes
import inspect
import logging
import os
import sys
import time
from collections.abc import Callable, Iterable
from ctypes import Structure, byref, c_long, wintypes
from types import FunctionType, MappingProxyType
from typing import Any

import webview

_GWL_STYLE = -16
_WS_THICKFRAME = 0x00040000
_WS_MINIMIZEBOX = 0x00020000
_WS_MAXIMIZEBOX = 0x00010000
_SWP_NOZORDER = 0x0004
_SWP_NOACTIVATE = 0x0010
_WM_NCLBUTTONDOWN = 0x00A1
_HTCAPTION = 2
_HT_BY_EDGE = {
    "left": 10,
    "right": 11,
    "top": 12,
    "top-left": 13,
    "top-right": 14,
    "bottom": 15,
    "bottom-left": 16,
    "bottom-right": 17,
}

# Default standalone tool window geometry (sidebar ~240px + main must fit).
TOOL_WIDTH = 1320
TOOL_HEIGHT = 960
TOOL_MIN_SIZE = (1200, 780)

_GW_OWNER = 4
# WINFUNCTYPE exists only on Windows. The lookup itself is skipped elsewhere.
_WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM) if sys.platform == "win32" else None


def _select_hwnd(windows: list[tuple[int, str]], title: str) -> int:
    """Choose one of this process's top-level windows. 0 if missing or ambiguous."""
    if not windows:
        return 0
    title = title.strip()
    if title:
        exact = [hwnd for hwnd, text in windows if text == title]
        return exact[0] if len(exact) == 1 else 0
    if len(windows) == 1:
        return windows[0][0]
    return 0


def _own_process_hwnd(title: str) -> int:
    """Visible top-level window of this process, matched by title. Never the foreground window."""
    if sys.platform != "win32":
        return 0
    user32 = ctypes.windll.user32
    user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
    user32.GetWindowThreadProcessId.restype = wintypes.DWORD
    user32.IsWindowVisible.argtypes = [wintypes.HWND]
    user32.IsWindowVisible.restype = wintypes.BOOL
    user32.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
    user32.GetWindow.restype = wintypes.HWND
    user32.GetWindowTextLengthW.argtypes = [wintypes.HWND]
    user32.GetWindowTextLengthW.restype = ctypes.c_int
    user32.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    user32.GetWindowTextW.restype = ctypes.c_int
    user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    user32.EnumWindows.restype = wintypes.BOOL
    pid = os.getpid()
    found: list[tuple[int, str]] = []

    def _enum(hwnd: int, _lparam: int) -> bool:
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value != pid or not user32.IsWindowVisible(hwnd) or user32.GetWindow(hwnd, _GW_OWNER):
            return True
        length = int(user32.GetWindowTextLengthW(hwnd))
        if length < 0 or length > 1024:
            return True
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        found.append((int(hwnd), buf.value))
        return True

    callback = _WNDENUMPROC(_enum)
    if not user32.EnumWindows(callback, 0):
        return 0
    return _select_hwnd(found, title)


class _RECT(Structure):
    _fields_ = [
        ("left", c_long),
        ("top", c_long),
        ("right", c_long),
        ("bottom", c_long),
    ]


class _POINT(Structure):
    _fields_ = [("x", c_long), ("y", c_long)]


class _WINDOWPLACEMENT(Structure):
    _fields_ = [
        ("length", wintypes.UINT),
        ("flags", wintypes.UINT),
        ("showCmd", wintypes.UINT),
        ("ptMinPosition", _POINT),
        ("ptMaxPosition", _POINT),
        ("rcNormalPosition", _RECT),
    ]


class _MONITORINFO(Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", _RECT), ("rcWork", _RECT), ("dwFlags", wintypes.DWORD)]


def normal_bounds(hwnd: int) -> tuple[int, int, int, int] | None:
    """Screen rect the window has when neither minimised nor maximised (GetWindowPlacement)."""
    if not hwnd or sys.platform != "win32":
        return None
    try:
        user32 = ctypes.windll.user32
        placement = _WINDOWPLACEMENT()
        placement.length = ctypes.sizeof(_WINDOWPLACEMENT)
        if not user32.GetWindowPlacement(hwnd, byref(placement)):
            return None
        rc = placement.rcNormalPosition
        # Placement uses workspace coordinates: shift by the taskbar side of this monitor.
        info = _MONITORINFO()
        info.cbSize = ctypes.sizeof(_MONITORINFO)
        dx = dy = 0
        monitor = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if monitor and user32.GetMonitorInfoW(monitor, byref(info)):
            dx = info.rcWork.left - info.rcMonitor.left
            dy = info.rcWork.top - info.rcMonitor.top
        return (rc.left + dx, rc.top + dy, rc.right - rc.left, rc.bottom - rc.top)
    except Exception:  # noqa: BLE001
        return None


def window_hwnd(window: Any) -> int:
    """Resolve the WinForms HWND for a pywebview window."""
    if window is None:
        return 0
    native = getattr(window, "native", None)
    if native is None:
        return 0
    handle = getattr(native, "Handle", None)
    if handle is None:
        return 0
    try:
        return int(handle.ToInt32())
    except Exception:  # noqa: BLE001
        try:
            return int(handle)
        except Exception:  # noqa: BLE001
            return 0


def ensure_thickframe(hwnd: int) -> None:
    """Re-add WS_THICKFRAME on frameless forms so native sizing messages can work.

    Does NOT touch FormBorderStyle / SWP_FRAMECHANGED (those black out WebView2).
    """
    if not hwnd or sys.platform != "win32":
        return
    try:
        user32 = ctypes.windll.user32
        style = int(user32.GetWindowLongW(hwnd, _GWL_STYLE))
        wanted = style | _WS_THICKFRAME | _WS_MINIMIZEBOX | _WS_MAXIMIZEBOX
        if wanted != style:
            user32.SetWindowLongW(hwnd, _GWL_STYLE, wanted)
    except Exception:  # noqa: BLE001
        pass


def window_bounds(hwnd: int) -> dict:
    if not hwnd:
        return {"ok": False, "error": "no hwnd"}
    try:
        user32 = ctypes.windll.user32
        rect = _RECT()
        if not user32.GetWindowRect(hwnd, byref(rect)):
            return {"ok": False, "error": "GetWindowRect failed"}
        return {
            "ok": True,
            "x": int(rect.left),
            "y": int(rect.top),
            "w": int(rect.right - rect.left),
            "h": int(rect.bottom - rect.top),
        }
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def set_window_bounds(
    hwnd: int,
    x: int,
    y: int,
    w: int,
    h: int,
    min_size: tuple[int, int] = TOOL_MIN_SIZE,
) -> dict:
    if not hwnd:
        return {"ok": False, "error": "no hwnd"}
    try:
        min_w, min_h = int(min_size[0]), int(min_size[1])
        w = max(min_w, int(w))
        h = max(min_h, int(h))
        user32 = ctypes.windll.user32
        ok = user32.SetWindowPos(
            hwnd, 0, int(x), int(y), w, h, _SWP_NOZORDER | _SWP_NOACTIVATE
        )
        return {"ok": bool(ok), "x": int(x), "y": int(y), "w": w, "h": h}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


def nc_drag(hwnd: int, ht: int) -> dict:
    """Synchronous caption/edge drag via ReleaseCapture + WM_NCLBUTTONDOWN."""
    if not hwnd:
        return {"ok": False, "error": "no hwnd"}
    if sys.platform != "win32":
        return {"ok": False, "error": "unsupported"}
    try:
        user32 = ctypes.windll.user32
        ensure_thickframe(hwnd)
        user32.ReleaseCapture()
        user32.SendMessageW(hwnd, _WM_NCLBUTTONDOWN, int(ht), 0)
        return {"ok": True}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}


class WindowChromeMixin:
    """Mixin for tool Api classes — create_tool_window() sets self._window."""

    _window: Any = None
    _maximized: bool = False
    _min_size: tuple[int, int] = TOOL_MIN_SIZE

    def _resolve_hwnd(self) -> int:
        window = getattr(self, "_window", None)
        hwnd = window_hwnd(window)
        if hwnd:
            return hwnd
        title = str(getattr(window, "title", "") or "") if window is not None else ""
        try:
            return _own_process_hwnd(title)
        except (OSError, ValueError):
            return 0

    def _keep_normal_bounds(self) -> None:
        """On minimise / maximise: remember where the window goes back to."""
        bounds = normal_bounds(self._resolve_hwnd())
        if bounds:
            self._restore_bounds = bounds

    def _give_back_normal_bounds(self) -> None:
        """On restore: WinForms gives the window back 14 px smaller, and a restore through
        ShowWindow(SW_RESTORE) can leave WebView2 black; setting the bounds fixes both."""
        time.sleep(0.15)
        hwnd = self._resolve_hwnd()
        saved = getattr(self, "_restore_bounds", None)
        if not hwnd or not saved or sys.platform != "win32":
            return
        user32 = ctypes.windll.user32
        if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
            return
        min_size = tuple(getattr(self, "_min_size", None) or TOOL_MIN_SIZE)
        x, y, w, h = saved
        # Same bounds twice would change nothing: a 1 px step makes WebView2 repaint.
        set_window_bounds(hwnd, x, y, w, h + 1, min_size=min_size)
        set_window_bounds(hwnd, x, y, w, h, min_size=min_size)

    def window_minimize(self) -> dict:
        w = getattr(self, "_window", None)
        if w is None:
            return {"ok": False, "error": "no window"}
        try:
            w.minimize()
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def window_toggle_maximize(self) -> dict:
        w = getattr(self, "_window", None)
        if w is None:
            return {"ok": False, "error": "no window"}
        hwnd = self._resolve_hwnd() if sys.platform == "win32" else 0
        try:
            # The real window state, not a flag: Windows can maximise it too (Win+Up, snap).
            zoomed = bool(ctypes.windll.user32.IsZoomed(hwnd)) if hwnd else getattr(self, "_maximized", False)
            if zoomed:
                w.restore()
                self._maximized = False
            else:
                w.maximize()
                self._maximized = True
            return {"ok": True, "maximized": self._maximized}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def window_close(self) -> dict:
        w = getattr(self, "_window", None)
        if w is None:
            return {"ok": False, "error": "no window"}
        try:
            w.destroy()
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def window_start_drag(self) -> dict:
        if sys.platform != "win32":
            return {"ok": False, "error": "unsupported"}
        return nc_drag(self._resolve_hwnd(), _HTCAPTION)

    def _is_zoomed(self, hwnd: int) -> bool:
        return bool(hwnd) and sys.platform == "win32" and bool(ctypes.windll.user32.IsZoomed(hwnd))

    def window_start_resize(self, edge: str = "right") -> dict:
        """Best-effort native edge resize (needs WS_THICKFRAME). Prefer set_window_bounds."""
        if sys.platform != "win32":
            return {"ok": False, "error": "unsupported"}
        if self._is_zoomed(self._resolve_hwnd()):
            return {"ok": False, "error": "maximized"}
        key = str(edge or "right").strip().lower().replace("_", "-")
        ht = _HT_BY_EDGE.get(key)
        if ht is None:
            return {"ok": False, "error": f"bad edge: {edge}"}
        return nc_drag(self._resolve_hwnd(), ht)

    def get_window_bounds(self) -> dict:
        """Screen rect — used by pointer-driven frameless resize."""
        if sys.platform != "win32":
            return {"ok": False, "error": "unsupported"}
        return window_bounds(self._resolve_hwnd())

    def set_window_bounds(self, x: int = 0, y: int = 0, w: int = 960, h: int = 640) -> dict:
        """Apply screen bounds during pointer-driven frameless resize."""
        if sys.platform != "win32":
            return {"ok": False, "error": "unsupported"}
        hwnd = self._resolve_hwnd()
        # A maximised window is not resized from its edges: restore it first.
        if self._is_zoomed(hwnd):
            return {"ok": False, "error": "maximized"}
        ensure_thickframe(hwnd)
        min_size = getattr(self, "_min_size", None) or TOOL_MIN_SIZE
        return set_window_bounds(hwnd, int(x), int(y), int(w), int(h), tuple(min_size))


# Window methods of WindowChromeMixin that the title bar (hub-chrome.js) calls.
WINDOW_API = (
    "get_window_bounds",
    "set_window_bounds",
    "window_close",
    "window_minimize",
    "window_start_drag",
    "window_start_resize",
    "window_toggle_maximize",
)


def _page_call(method: Callable[..., Any]) -> Callable[..., Any]:
    """A plain function that calls method: nothing in it leads back to the Api object."""

    def call(*args: Any) -> Any:
        return method(*args)

    # The resolver also follows the function's own attributes ("name.__globals__.clear",
    # "name.__builtins__.update"): give it a globals dict and builtins of its own, empty.
    call = FunctionType(call.__code__, {"__builtins__": {}}, method.__name__, None, call.__closure__)
    sig = inspect.signature(method)
    # pywebview drops the first parameter it reads (self) and passes the rest to the page.
    self_param = inspect.Parameter("self", inspect.Parameter.POSITIONAL_OR_KEYWORD)
    call.__signature__ = sig.replace(parameters=[self_param, *sig.parameters.values()])  # type: ignore[attr-defined]
    call.__name__ = call.__qualname__ = method.__name__
    return call


class PageApi:
    """The js_api object pywebview gets: the listed methods of the real Api, and nothing else.

    pywebview 6.2 lists for the page the public methods of js_api and, recursively, of its
    public attributes. Its call resolver (webview.util.js_bridge_call) is wider: it follows
    any dotted name with getattr, private and dunder names included, so a script in the
    page could call "_window.load_url", "__setattr__" or "list_drives.__self__._hw".
    This object answers only the names of its list, with functions that do not lead back
    to the Api; every other name is an AttributeError, which the resolver turns into
    "does not exist".
    """

    __slots__ = ("_calls",)

    def __init__(self, target: Any, names: Iterable[str]) -> None:
        calls: dict[str, Callable[..., Any]] = {}
        for name in names:
            method = getattr(target, name, None) if name.isidentifier() and not name.startswith("_") else None
            if not inspect.ismethod(method):
                raise ValueError(f"not a public method of the API: {name!r}")
            calls[name] = _page_call(method)
        object.__setattr__(self, "_calls", MappingProxyType(calls))

    def __getattribute__(self, name: str) -> Any:
        calls = object.__getattribute__(self, "_calls")
        try:
            return calls[name]
        except KeyError:
            raise AttributeError(name) from None

    def __setattr__(self, name: str, value: Any) -> None:
        raise AttributeError(name)

    def __delattr__(self, name: str) -> None:
        raise AttributeError(name)

    def __dir__(self) -> list[str]:
        return sorted(object.__getattribute__(self, "_calls"))


# Calls pywebview's own scripts make: only the move of a .pywebview-drag-region (index.html).
# State sync, DOM events and async callbacks are not used by the tools and stay refused.
_PYWEBVIEW_INTERNAL = frozenset({"pywebviewMoveWindow"})
_bridge_names: set[str] = set()
_log = logging.getLogger(__name__)


def _move_params_ok(param: Any) -> bool:
    return (
        isinstance(param, list)
        and len(param) == 2
        and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in param)
    )


def bridge_call_allowed(func_name: Any, param: Any) -> bool:
    """True for a simple whitelisted name, or a pywebview internal call with sane params."""
    if not isinstance(func_name, str):
        return False
    if func_name in _PYWEBVIEW_INTERNAL:
        return func_name != "pywebviewMoveWindow" or _move_params_ok(param)
    return func_name in _bridge_names


def _guard(original: Callable[..., Any]) -> Callable[..., Any]:
    if getattr(original, "_whitelist_guard", False):
        return original

    def js_bridge_call(window: Any, func_name: Any, param: Any, value_id: Any) -> Any:
        if not bridge_call_allowed(func_name, param):
            _log.warning("Refused a call from the page: not in the API whitelist")
            return None
        return original(window, func_name, param, value_id)

    js_bridge_call._whitelist_guard = True  # type: ignore[attr-defined]
    return js_bridge_call


def install_bridge_guard(names: Iterable[str]) -> None:
    """Put a whitelist in front of pywebview's js_bridge_call (webview.util and the backends).

    pywebview resolves each call of the page with getattr along the dotted name, private
    and dunder names included (get_nested_attribute). Only simple names (no dot) of the
    whitelist, plus _PYWEBVIEW_INTERNAL, get through. The backends import js_bridge_call
    from webview.util when they load: patching webview.util before webview.start() covers
    them, and a backend already loaded is patched too.
    """
    names = list(names)
    for name in names:
        if not name.isidentifier() or name.startswith("_"):
            raise ValueError(f"not a simple public name: {name!r}")
    _bridge_names.update(names)
    import webview.util as webview_util

    webview_util.js_bridge_call = _guard(webview_util.js_bridge_call)
    for mod_name, module in list(sys.modules.items()):
        if mod_name.startswith("webview.platforms.") and hasattr(module, "js_bridge_call"):
            module.js_bridge_call = _guard(module.js_bridge_call)


def create_tool_window(
    *,
    title: str,
    url: str,
    js_api: Any,
    page_api: Iterable[str],
    width: int = TOOL_WIDTH,
    height: int = TOOL_HEIGHT,
    min_size: tuple[int, int] = TOOL_MIN_SIZE,
    background_color: str = "#030304",
    **extra: Any,
) -> Any:
    """Create a frameless, resizable tool window and bind js_api._window.

    The page reaches only the methods named in page_api (see PageApi and
    install_bridge_guard).
    """
    page_api = tuple(page_api)
    install_bridge_guard(page_api)
    kwargs: dict[str, Any] = dict(
        title=title,
        url=url,
        js_api=PageApi(js_api, page_api),
        width=int(width),
        height=int(height),
        min_size=tuple(min_size),
        frameless=True,
        resizable=True,
        easy_drag=False,
        shadow=True,
        background_color=background_color,
    )
    kwargs.update(extra)
    window = webview.create_window(**kwargs)
    # Bound here, never through a js_api method: the page cannot replace the window.
    js_api._window = window
    js_api._maximized = False
    js_api._min_size = tuple(min_size)

    def _on_loaded() -> None:
        try:
            ensure_thickframe(window_hwnd(window))
        except Exception:  # noqa: BLE001
            pass

    try:
        window.events.loaded += _on_loaded
        if isinstance(js_api, WindowChromeMixin):
            window.events.minimized += js_api._keep_normal_bounds
            window.events.maximized += js_api._keep_normal_bounds
            window.events.restored += js_api._give_back_normal_bounds
    except Exception:  # noqa: BLE001
        pass
    return window
