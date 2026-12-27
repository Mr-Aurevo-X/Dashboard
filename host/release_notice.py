# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Read-only GitHub Latest check for Dashboard. Opens a browser link. Never downloads."""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import admin_folders
import shell_open
import test_build

# Since 0.9.0 the source repository is the only release channel. Dashboard-Releases
# carries 0.9.0 once more so that older installs find this build, then is archived.
REPO = "Mr-Aurevo-X/Dashboard"
REPO_URL = "https://github.com/Mr-Aurevo-X/Dashboard"
ZIP_NAME = "Dashboard.zip"

_ALLOWED_API_HOSTS = frozenset({"api.github.com"})
_ALLOWED_RELEASE_HOSTS = frozenset({"github.com", "www.github.com"})
# The repositories are moving from Mr-Aurevo-X to MrAurevo. GitHub redirects the old address, and
# html_url then names the new owner. Exact names only, compared in lower case.
_ALLOWED_RELEASE_ORGS = frozenset({"mr-aurevo-x", "mraurevo"})
_ALLOWED_REPOS = frozenset({REPO})


def normalize_version(raw: str | None) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if text.lower().startswith("v") and len(text) > 1 and text[1].isdigit():
        return text
    if text[0].isdigit():
        return f"v{text}"
    return text


def _version_tuple(raw: str | None) -> tuple[int, ...]:
    text = normalize_version(raw)
    if text.lower().startswith("v"):
        text = text[1:]
    parts: list[int] = []
    for piece in text.replace("-", ".").split("."):
        if not piece:
            continue
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts) if parts else (0,)


def is_remote_newer(remote: str | None, local: str | None) -> bool:
    return _version_tuple(remote) > _version_tuple(local)


def localappdata_root() -> Path:
    return Path(os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local"))


def user_settings_path() -> Path:
    return localappdata_root() / "Mr-Aurevo-X" / "user-settings.json"


class SettingsUnreadable(Exception):
    """user-settings.json exists but could not be parsed. Writing would erase it."""


def admin_settings_path() -> Path | None:
    """Elevated: Dashboard's own settings file in its protected folder, else None.

    An elevated Dashboard never writes in %LOCALAPPDATA% (admin_folders). It still
    reads the shared user-settings.json, and keeps its own changes in this file,
    which wins over the shared one.
    """
    if not admin_folders.is_elevated():
        return None
    return admin_folders.dashboard_data_dir() / "user-settings.json"


def _parse_settings(path: Path) -> dict[str, Any]:
    if not path.is_file():
        return {}
    try:
        text = path.read_text(encoding="utf-8-sig")
        data = json.loads(text) if text.strip() else {}  # an empty file holds nothing to lose
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise SettingsUnreadable(str(exc)) from exc
    if not isinstance(data, dict):
        raise SettingsUnreadable("user-settings.json is not an object")
    return data


def _load_user_settings() -> dict[str, Any]:
    data = _parse_settings(user_settings_path())
    admin = admin_settings_path()
    if admin is not None:
        data.update(_parse_settings(admin))
    return data


def settings_write_path() -> Path:
    """The file this process writes its settings to."""
    return admin_settings_path() or user_settings_path()


def read_user_settings() -> dict[str, Any]:
    try:
        return _load_user_settings()
    except (SettingsUnreadable, OSError):
        return {}


def write_user_settings_merge(patch: dict[str, Any]) -> dict[str, Any]:
    """Merge `patch` into the shared settings file.

    The file is shared by every Mr-Aurevo-X app. A file that cannot be parsed is left
    untouched (SettingsUnreadable) rather than replaced by `patch` alone, and the new
    content goes through a temp file + os.replace so a crash never leaves half a file.
    """
    admin = admin_settings_path()
    if admin is not None:
        own = _parse_settings(admin)
        own.update(patch or {})
        admin_folders.write_protected_file(
            admin, (json.dumps(own, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))
        return _load_user_settings()
    current = _load_user_settings()
    current.update(patch or {})
    path = user_settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        os.replace(tmp, path)
    finally:
        try:
            tmp.unlink()
        except OSError:
            pass
    return current


def _settings_error(exc: Exception) -> dict[str, Any]:
    return {"ok": False, "error": f"user-settings.json illisible, non modifié ({exc})", "path": str(settings_write_path())}


def is_github_update_check_enabled() -> bool:
    if test_build.is_test_build():
        return False  # no update offered to a "(Test)" variant
    value = read_user_settings().get("checkGithubUpdates")
    if value is None:
        return True
    return bool(value)


def set_github_update_check(enabled: bool) -> dict[str, Any]:
    try:
        write_user_settings_merge({"checkGithubUpdates": bool(enabled)})
    except (SettingsUnreadable, OSError) as exc:
        return _settings_error(exc)
    return {
        "ok": True,
        "checkGithubUpdates": bool(enabled),
        "path": str(settings_write_path()),
        "repoUrl": REPO_URL,
    }


def suite_language() -> str:
    lang = str(read_user_settings().get("language") or "").strip().lower()
    return lang if lang in ("fr", "en") else "fr"


def set_suite_language(language: str) -> dict[str, Any]:
    lang = str(language or "").strip().lower()
    if lang not in ("fr", "en"):
        return {"ok": False, "error": "language must be fr or en"}
    try:
        write_user_settings_merge({"language": lang})
    except (SettingsUnreadable, OSError) as exc:
        return _settings_error(exc)
    return {"ok": True, "language": lang, "path": str(settings_write_path())}


def read_local_version(app_dir: Path) -> str:
    roots = [Path(app_dir)]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        packed = Path(meipass)
        if packed not in roots:
            roots.append(packed)
    for root in roots:
        path = root / "VERSION"
        if not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if text:
            return text
    return "0.0.0"


def _assert_api_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"non-HTTPS URL rejected: {url!r}")
    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_API_HOSTS:
        raise ValueError(f"host not allowlisted: {host!r}")


def user_agent(version: str) -> str:
    numbers = ".".join(str(part) for part in _version_tuple(version))
    return f"Dashboard/{numbers} (+{REPO_URL})"


def _api_latest_release(repo: str, version: str = "0.0.0") -> dict[str, Any]:
    if repo not in _ALLOWED_REPOS:
        raise ValueError(f"release repo not allowlisted: {repo!r}")
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    _assert_api_url(url)
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": user_agent(version),
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=8) as resp:  # nosec B310
        payload = json.loads(resp.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("release payload is not an object")
    return payload


def check_latest(app_dir: Path) -> dict[str, Any]:
    """Compare VERSION to GitHub Latest. Never downloads the zip."""
    local = normalize_version(read_local_version(app_dir)) or read_local_version(app_dir)
    if not is_github_update_check_enabled():
        return {
            "ok": True,
            "updateAvailable": False,
            "skipped": True,
            "reason": "checkGithubUpdates disabled",
            "local": local,
            "repo": REPO,
            "checkGithubUpdates": False,
            "message": None,
            "error": None,
        }

    last_err = None
    chosen: dict[str, Any] | None = None
    try:
        raw = _api_latest_release(REPO, local)
        tag = str(raw.get("tag_name") or "").strip()
        html = str(raw.get("html_url") or "").strip() or f"{REPO_URL}/releases/latest"
        names = [str(item.get("name") or "") for item in (raw.get("assets") or []) if isinstance(item, dict)]
        remote = normalize_version(tag) or tag
        if remote:
            chosen = {
                "repo": REPO,
                "tag": tag,
                "remote": remote,
                "releaseUrl": html,
                "hasZip": ZIP_NAME in names,
                "asset": ZIP_NAME,
            }
    except urllib.error.HTTPError as exc:
        last_err = f"HTTP {exc.code}"
    except Exception as exc:  # noqa: BLE001
        last_err = str(exc)

    if not chosen:
        return {
            "ok": False,
            "updateAvailable": False,
            "error": last_err or "no release",
            "local": local,
            "repo": REPO,
            "checkGithubUpdates": True,
        }

    remote = str(chosen["remote"])
    available = bool(remote) and is_remote_newer(remote, local)
    return {
        "ok": True,
        "error": None,
        "updateAvailable": available,
        "local": local,
        "remote": remote,
        "repo": REPO,
        "asset": ZIP_NAME,
        "hasZip": chosen["hasZip"],
        "releaseUrl": chosen["releaseUrl"],
        "checkGithubUpdates": True,
        "message": None,
    }


def open_release_url(url: str) -> dict[str, Any]:
    raw = (url or "").strip() or f"{REPO_URL}/releases/latest"
    parsed = urllib.parse.urlparse(raw)
    host = (parsed.hostname or "").lower()
    parts = [part for part in (parsed.path or "").split("/") if part]
    org = parts[0].lower() if parts else ""
    repo = parts[1] if len(parts) > 1 else ""
    if (
        parsed.scheme != "https"
        or host not in _ALLOWED_RELEASE_HOSTS
        or org not in _ALLOWED_RELEASE_ORGS
        or repo != "Dashboard"
        or "/releases" not in (parsed.path or "").lower()
    ):
        return {"ok": False, "error": "release URL rejected"}
    try:
        shell_open.open_url(raw)
        return {"ok": True, "url": raw}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "error": str(exc), "url": raw}
