# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""Argument and URL checks for the elevated WebView bridge.

The UI runs inside an elevated process. These helpers reject values that are the
wrong type, out of range, or outside the local UI directory before they reach
Win32 calls.
"""
from __future__ import annotations

import ipaddress
import os
import urllib.parse
from pathlib import Path

_PID_MAX = 0xFFFFFFFF
_PORT_MIN = 1
_PORT_MAX = 65535
_NAME_MAX = 260
_BLACKLIST_MAX_BYTES = 4 * 1024 * 1024
_BLACKLIST_SUFFIXES = frozenset({".txt", ".list", ".csv"})
_VIEWS = frozenset({"", "cpu", "gpu", "memory", "fans"})
_TRUE_ENV = frozenset({"1", "true", "yes", "on"})
_ERROR_CANCELLED = 1223


def elevation_accepted(rc: int) -> bool:
    """True when ShellExecute runas really started the elevated process.

    Success is a code above 32. Refusing the UAC prompt returns ERROR_CANCELLED
    (1223), which is also above 32 and must not be treated as success.
    """
    return rc > 32 and rc != _ERROR_CANCELLED


def standard_requested(argv: list[str], env: str | None) -> bool:
    """True when the user asked to skip the UAC relaunch."""
    if "--standard" in argv:
        return True
    return (env or "").strip().lower() in _TRUE_ENV


def as_bool(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError("paramètre invalide")


def as_view(value: object) -> str:
    if value is None:
        return ""
    if not isinstance(value, str):
        raise ValueError("vue invalide")
    view = value.strip().lower()
    if view not in _VIEWS:
        raise ValueError("vue invalide")
    return view


def _as_int(value: object) -> int:
    # bool is a subclass of int; a JSON `true` must not become PID 1.
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("entier attendu")
    return value


def as_pid(value: object) -> int:
    try:
        pid = _as_int(value)
    except ValueError:
        raise ValueError("PID invalide") from None
    if not 1 <= pid <= _PID_MAX:
        raise ValueError("PID invalide")
    return pid


def as_port(value: object) -> int:
    try:
        port = _as_int(value)
    except ValueError:
        raise ValueError("port invalide") from None
    if not _PORT_MIN <= port <= _PORT_MAX:
        raise ValueError("port invalide")
    return port


def as_process_name(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("nom de processus invalide")
    name = value.strip()
    if not name or len(name) > _NAME_MAX:
        raise ValueError("nom de processus invalide")
    if any(ord(char) < 32 or char in "\\/:" for char in name):
        raise ValueError("nom de processus invalide")
    return name


def as_ipv4(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("Seules les connexions TCP IPv4 peuvent être coupées.")
    text = value.strip()
    try:
        return str(ipaddress.IPv4Address(text))
    except ipaddress.AddressValueError:
        raise ValueError("Seules les connexions TCP IPv4 peuvent être coupées.") from None


def as_drive_letter(value: object) -> str:
    if not isinstance(value, str):
        raise ValueError("lettre de lecteur invalide")
    text = value.strip().upper()
    if len(text) == 2 and text[1] == ":":
        text = text[0]
    if len(text) != 1 or not text.isalpha():
        raise ValueError("lettre de lecteur invalide")
    return text


def as_k9_exe(path: Path | None) -> Path | None:
    """Accept the executable named by K9_EXE or k9.path.

    The page cannot choose the path. The file must exist and end in .exe.
    Its name does not have to be k9.exe: the settings file is a full path.
    """
    if path is None or not isinstance(path, Path):
        return None
    if path.suffix.lower() != ".exe":
        return None
    try:
        if not path.is_file():
            return None
    except OSError:
        return None
    return path


def as_blacklist_import(picked: object) -> Path:
    """Validate a file chosen by the import dialog."""
    if isinstance(picked, (str, Path)):
        raw: object = picked
    elif isinstance(picked, (list, tuple)) and len(picked) == 1:
        raw = picked[0]
    else:
        raise ValueError("fichier invalide")
    if not isinstance(raw, (str, Path)):
        raise ValueError("fichier invalide")
    path = Path(raw)
    if path.suffix.lower() not in _BLACKLIST_SUFFIXES:
        raise ValueError("format attendu : .txt, .list ou .csv")
    if not path.is_file():
        raise ValueError("fichier introuvable")
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ValueError("fichier introuvable") from exc
    if size > _BLACKLIST_MAX_BYTES:
        raise ValueError("fichier trop volumineux")
    return path


def file_url_to_path(url: str) -> Path | None:
    """Local path of a file URL, or None when the URL is not a local file."""
    if not isinstance(url, str) or not url or "\x00" in url:
        return None
    parts = urllib.parse.urlsplit(url.strip())
    if parts.scheme.lower() != "file":
        return None
    host = parts.netloc.lower()
    if host not in ("", "localhost"):
        return None
    raw = urllib.parse.unquote(parts.path).replace("\\", "/")
    if raw.startswith("/") and len(raw) >= 3 and raw[1].isalpha() and raw[2] == ":":
        raw = raw[1:]
    if not raw or raw.endswith("/"):
        return None
    return Path(raw)


def is_allowed_ui_url(url: str, ui_root: Path) -> bool:
    """True when `url` is a file inside the Dashboard UI directory."""
    path = file_url_to_path(url)
    if path is None:
        return False
    try:
        child = path.resolve()
        root = ui_root.resolve()
    except (OSError, RuntimeError, ValueError):
        return False
    return _is_inside(child, root)


def _is_inside(child: Path, root: Path) -> bool:
    try:
        child.relative_to(root)
        return True
    except ValueError:
        if os.name != "nt":
            return False
        child_key = os.path.normcase(str(child))
        root_key = os.path.normcase(str(root))
        return child_key == root_key or child_key.startswith(root_key + os.sep)
