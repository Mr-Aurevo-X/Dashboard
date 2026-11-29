# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""Keep the elevated WebView on the local UI.

Remote documents would otherwise run in the same process as the privileged JS
bridge. Navigation and subresource requests outside the UI directory are
cancelled. pywebview still injects the bridge only into the page it loaded.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

import guard


def apply_webview_settings(settings: object) -> None:
    """Lock the pywebview options that exist in this version. Missing keys are left alone."""
    if settings is None:
        return
    updates = {
        "OPEN_EXTERNAL_LINKS_IN_BROWSER": True,
        "ALLOW_DOWNLOADS": False,
    }
    for key, value in updates.items():
        try:
            if key in settings:
                settings[key] = value
        except (KeyError, TypeError, AttributeError):
            continue


def install_ui_guard(window: Any, ui_root: Path) -> None:
    """Cancel remote navigations and any request that leaves the UI directory."""
    root = ui_root.resolve()

    def on_request(request: Any) -> bool:
        url = getattr(request, "url", "")
        return guard.is_allowed_ui_url(str(url or ""), root)

    events = getattr(window, "events", None)
    request_sent = getattr(events, "request_sent", None) if events is not None else None
    if request_sent is not None:
        try:
            request_sent.__iadd__(on_request)
        except (AttributeError, TypeError):
            pass

    state = {"hooked": False}

    def hook_native() -> None:
        # before_load runs on the WebView2 UI thread, after the first local page is up.
        if state["hooked"]:
            return
        form = getattr(window, "native", None)
        ctrl = _webview_control(form)
        if ctrl is None:
            return

        def on_navigation(_sender: Any, args: Any) -> None:
            if not guard.is_allowed_ui_url(_event_uri(args), root):
                _cancel(args)

        def on_download(_sender: Any, args: Any) -> None:
            _cancel(args)

        try:
            ctrl.NavigationStarting += on_navigation
        except (AttributeError, TypeError, RuntimeError):
            return
        core = getattr(ctrl, "CoreWebView2", None)
        if core is not None:
            try:
                core.DownloadStarting += on_download
            except (AttributeError, TypeError, RuntimeError):
                pass
        state["hooked"] = True

    before_load = getattr(events, "before_load", None) if events is not None else None
    if before_load is not None:
        try:
            before_load.__iadd__(hook_native)
        except (AttributeError, TypeError):
            pass


def _webview_control(form: Any) -> Any:
    if form is None:
        return None
    controls = getattr(form, "Controls", None)
    if controls is None:
        return None
    try:
        count = int(controls.Count)
    except (AttributeError, TypeError, ValueError):
        return None
    for index in range(count):
        ctrl = controls[index]
        name = type(ctrl).__name__
        if "WebView" in name or hasattr(ctrl, "CoreWebView2"):
            return ctrl
    return None


def _event_uri(args: Any) -> str:
    uri = getattr(args, "Uri", None)
    if uri is None:
        getter = getattr(args, "get_Uri", None)
        if callable(getter):
            try:
                uri = getter()
            except (AttributeError, TypeError, RuntimeError):
                uri = ""
    return str(uri or "")


def _cancel(args: Any) -> None:
    try:
        args.Cancel = True
        return
    except (AttributeError, TypeError, RuntimeError):
        pass
    setter = getattr(args, "set_Cancel", None)
    if callable(setter):
        try:
            setter(True)
        except (AttributeError, TypeError, RuntimeError):
            pass
