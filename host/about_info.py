# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Dashboard About: legal files, support links, labeled local paths. No monorepo paths."""
from __future__ import annotations

import ctypes
import json
import sys
import urllib.parse
from ctypes import wintypes
from pathlib import Path
from typing import Any

import admin_folders
import release_notice
import shell_open

SUPPORT_URLS: dict[str, str] = {
    "discord": "https://discord.com/users/406891052516114442",
}
_ALLOWED_SUPPORT_HOSTS = frozenset({"discord.com"})
_LEGAL_DOCS = frozenset({"terms", "privacy", "mentions", "notices"})
_LEGAL_LANGS = frozenset({"fr", "en"})
_LEGAL_MAX_BYTES = 100_000
# A folder that holds these (or sits below one that does) is a source checkout.
_SOURCE_MARKERS = (".git", "Dashboard.spec")
_CF_UNICODETEXT = 13
_GMEM_MOVEABLE = 0x0002


def _looks_like_clone(path: Path) -> bool:
    try:
        folder = path.resolve()
    except OSError:
        folder = path
    for candidate in (folder, *folder.parents):
        try:
            if any((candidate / marker).exists() for marker in _SOURCE_MARKERS):
                return True
        except OSError:
            continue
    return False


def programs_install_dir() -> Path:
    return release_notice.localappdata_root() / "Programs" / "Dashboard"


def data_dir_path() -> Path:
    """Where Dashboard keeps its files: %LOCALAPPDATA%, or the protected folder when elevated."""
    try:
        return admin_folders.dashboard_data_dir()
    except admin_folders.FolderError:
        return release_notice.localappdata_root() / "Mr-Aurevo-X" / admin_folders.APP_NAME


def _desktop_dirs() -> list[Path]:
    home = Path.home()
    found: list[Path] = []
    for rel in (
        "Desktop",
        "Bureau",
        "OneDrive/Desktop",
        "OneDrive/Bureau",
        "OneDrive - Personal/Desktop",
        "OneDrive - Personal/Bureau",
    ):
        folder = home / Path(rel)
        if folder.is_dir():
            found.append(folder)
    return found


def _downloads_dir() -> Path | None:
    home = Path.home()
    for name in ("Downloads", "Téléchargements", "Telechargements"):
        folder = home / name
        if folder.is_dir():
            return folder
    return None


def _resolve_install_dir() -> Path | None:
    """Folder of a shipped Dashboard.exe. Never a monorepo or clone path."""
    if getattr(sys, "frozen", False):
        try:
            parent = Path(sys.executable).resolve().parent
        except OSError:
            parent = None
        if parent is not None and not _looks_like_clone(parent):
            return parent
        return None

    folders = [programs_install_dir(), *_desktop_dirs()]
    downloads = _downloads_dir()
    if downloads is not None:
        folders.append(downloads)
    for folder in folders:
        try:
            exe = folder / "Dashboard.exe"
            if exe.is_file() and not _looks_like_clone(folder):
                return folder.resolve()
        except OSError:
            continue
    return None


def about_local_paths(app_dir: Path | None = None) -> dict[str, Any]:
    _ = app_dir
    entries: list[dict[str, Any]] = []
    install_dir = _resolve_install_dir()
    if install_dir is not None:
        entries.append(
            {
                "id": "app",
                "label": "Install Dashboard (dossier de l’exe)",
                "path": str(install_dir),
                "hint": "Dossier de Dashboard.exe — à supprimer pour désinstaller.",
            }
        )
    entries.append(
        {
            "id": "data",
            "label": "Données Dashboard",
            "path": str(data_dir_path()),
            "hint": "Liste noire importée — %ProgramData% en administrateur, sinon %LOCALAPPDATA%.",
        }
    )
    entries.append(
        {
            "id": "settings",
            "label": "Préférences (langue, vérif. maj)",
            "path": str(release_notice.settings_write_path()),
            "hint": "Fichier partagé Mr-Aurevo-X — à garder si d’autres apps l’utilisent.",
        }
    )
    return {"ok": True, "paths": entries, "repoUrl": release_notice.REPO_URL}


def read_legal(ui_dir: Path, name: str, lang: str) -> dict[str, Any]:
    doc = (name or "").strip().lower()
    language = (lang or "").strip().lower()
    if doc not in _LEGAL_DOCS or language not in _LEGAL_LANGS:
        return {"ok": False, "error": "document inconnu"}
    root = (Path(ui_dir) / "legal").resolve()
    path = (root / f"{doc}.{language}.md").resolve()
    try:
        path.relative_to(root)
    except ValueError:
        return {"ok": False, "error": "document inconnu"}
    if not path.is_file():
        return {"ok": False, "error": "document introuvable"}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    if len(text.encode("utf-8")) > _LEGAL_MAX_BYTES:
        return {"ok": False, "error": "document trop long"}
    return {"ok": True, "name": doc, "language": language, "text": text}


def open_support_url(kind: str) -> dict[str, Any]:
    key = (kind or "").strip().lower()
    if key == "crypto":
        return {"ok": False, "error": "use list_crypto_donations / copy_crypto_address"}
    url = SUPPORT_URLS.get(key)
    if not url:
        return {"ok": False, "error": f"unknown support kind: {kind!r}"}
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in _ALLOWED_SUPPORT_HOSTS:
        return {"ok": False, "error": "support URL rejected"}
    try:
        shell_open.open_url(url)
        return {"ok": True, "kind": key, "url": url}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "url": url}


def _crypto_candidates() -> list[Path]:
    here = Path(__file__).resolve().parent
    found = [here / "crypto_donations.json"]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        packed = Path(meipass)
        found.append(packed / "host" / "crypto_donations.json")
        found.append(packed / "crypto_donations.json")
    return found


def load_crypto_donations() -> list[dict[str, Any]]:
    for path in _crypto_candidates():
        if not path.is_file():
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, json.JSONDecodeError):
            continue
        assets = data.get("assets") if isinstance(data, dict) else None
        if not isinstance(assets, list):
            continue
        rows: list[dict[str, Any]] = []
        for row in assets:
            if not isinstance(row, dict):
                continue
            asset_id = str(row.get("id") or "").strip().lower()
            address = str(row.get("address") or "").strip()
            if not asset_id or not address:
                continue
            item: dict[str, Any] = {
                "id": asset_id,
                "symbol": str(row.get("symbol") or "").strip(),
                "name": str(row.get("name") or "").strip(),
                "network": str(row.get("network") or "").strip(),
                "address": address,
            }
            note = str(row.get("note") or "").strip()
            if note:
                item["note"] = note
            rows.append(item)
        if rows:
            return rows
    return []


def list_crypto_donations() -> dict[str, Any]:
    assets = load_crypto_donations()
    return {"ok": True, "assets": assets, "count": len(assets)}


def _copy_text_windows(text: str) -> None:
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    user32.OpenClipboard.argtypes = [wintypes.HWND]
    user32.OpenClipboard.restype = wintypes.BOOL
    user32.EmptyClipboard.argtypes = []
    user32.EmptyClipboard.restype = wintypes.BOOL
    user32.CloseClipboard.argtypes = []
    user32.CloseClipboard.restype = wintypes.BOOL
    user32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    user32.SetClipboardData.restype = wintypes.HANDLE
    kernel32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    kernel32.GlobalAlloc.restype = wintypes.HGLOBAL
    kernel32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalUnlock.restype = wintypes.BOOL
    kernel32.GlobalFree.argtypes = [wintypes.HGLOBAL]
    kernel32.GlobalFree.restype = wintypes.HGLOBAL

    if not user32.OpenClipboard(None):
        raise OSError(f"OpenClipboard failed ({ctypes.get_last_error()})")
    try:
        if not user32.EmptyClipboard():
            raise OSError(f"EmptyClipboard failed ({ctypes.get_last_error()})")
        raw = text.encode("utf-16-le") + b"\x00\x00"
        handle = kernel32.GlobalAlloc(_GMEM_MOVEABLE, len(raw))
        if not handle:
            raise OSError(f"GlobalAlloc failed ({ctypes.get_last_error()})")
        locked = kernel32.GlobalLock(handle)
        if not locked:
            kernel32.GlobalFree(handle)
            raise OSError(f"GlobalLock failed ({ctypes.get_last_error()})")
        try:
            ctypes.memmove(locked, raw, len(raw))
        finally:
            kernel32.GlobalUnlock(handle)
        if not user32.SetClipboardData(_CF_UNICODETEXT, handle):
            kernel32.GlobalFree(handle)
            raise OSError(f"SetClipboardData failed ({ctypes.get_last_error()})")
    finally:
        user32.CloseClipboard()


def _copy_text(text: str) -> None:
    if sys.platform.startswith("win"):
        _copy_text_windows(text)
        return
    raise OSError("clipboard is only implemented on Windows")


def copy_crypto_address(asset_id: str) -> dict[str, Any]:
    key = (asset_id or "").strip().lower()
    if not key or any(char not in "abcdefghijklmnopqrstuvwxyz0123456789" for char in key):
        return {"ok": False, "error": "unknown asset"}
    match = next((row for row in load_crypto_donations() if row.get("id") == key), None)
    if not match:
        return {"ok": False, "error": f"unknown asset: {asset_id!r}"}
    address = str(match.get("address") or "")
    if not address:
        return {"ok": False, "error": "empty address"}
    try:
        _copy_text(address)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "asset": key}
    preview = address[:8] + "..." + address[-6:] if len(address) > 16 else address
    return {"ok": True, "asset": key, "symbol": match.get("symbol"), "network": match.get("network"), "preview": preview}


def copy_repo_url() -> dict[str, Any]:
    try:
        _copy_text(release_notice.REPO_URL)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "url": release_notice.REPO_URL}


def copy_about_path(path_id: str) -> dict[str, Any]:
    key = (path_id or "").strip().lower()
    match = next((row for row in about_local_paths().get("paths", []) if row.get("id") == key), None)
    if not match:
        return {"ok": False, "error": "unknown path"}
    path = str(match.get("path") or "")
    if _looks_like_clone(Path(path)):
        return {"ok": False, "error": "path rejected"}
    try:
        _copy_text(path)
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc)}
    return {"ok": True, "id": key, "path": path}
