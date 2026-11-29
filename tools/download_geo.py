# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Download or refresh GeoLite2-Country and GeoLite2-ASN into data/geo.

Overwrites the databases already stored in data/geo. The license key is read
from the environment or a gitignored file. It is never taken from argv and
never printed.
"""
from __future__ import annotations

import base64
import io
import os
import re
import ssl
import sys
import tarfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_EDITIONS = ("GeoLite2-Country", "GeoLite2-ASN")
_MARKER = b"\xab\xcd\xefMaxMind.com"
_MAX_ARCHIVE = 64 * 1024 * 1024
_MAX_MMDB = 80 * 1024 * 1024
_MAX_NOTICE = 1_000_000
_MAX_CONFIG = 4096
_KEY_RE = re.compile(r"^[A-Za-z0-9_-]{6,128}$")
_ACCOUNT_RE = re.compile(r"^[0-9]{1,20}$")
_NOTICES = {"COPYRIGHT.txt", "LICENSE.txt"}
_ROOT = Path(__file__).resolve().parent.parent
_DEST = _ROOT / "data" / "geo"


class GeoDownloadError(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def _read_config(path: Path) -> str:
    try:
        if path.stat().st_size > _MAX_CONFIG:
            raise GeoDownloadError("fichier de clé trop volumineux")
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise GeoDownloadError("fichier de clé illisible") from exc


def _candidates(env: dict[str, str]) -> list[Path]:
    paths: list[Path] = []
    local = env.get("LOCALAPPDATA", "").strip()
    if local:
        paths.append(Path(local) / "Mr-Aurevo-X" / "Dashboard" / "maxmind.key")
    xdg = env.get("XDG_CONFIG_HOME", "").strip() or str(Path.home() / ".config")
    paths.append(Path(xdg) / "mr-aurevo-x" / "dashboard" / "maxmind.key")
    paths.append(_ROOT / "tools" / "maxmind.key")
    return paths


def _fold_name(name: str) -> str:
    return name.strip().lower().replace(" ", "").replace("_", "").replace("-", "")


def _parse_config(text: str) -> tuple[str, str]:
    account = key = ""
    key_names = {"licensekey", "maxmindlicensekey"}
    account_names = {"accountid", "userid", "maxmindaccountid"}
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if "=" in line:
            name, value = line.split("=", 1)
        else:
            parts = line.split(None, 1)
            if len(parts) != 2:
                if not key:
                    key = line
                continue
            name, value = parts
        folded = _fold_name(name)
        value = value.strip().strip('"').strip("'")
        if folded in key_names:
            key = value
        elif folded in account_names:
            account = value
        elif "=" not in line and not key:
            key = line
    return account, key


def _config_text(env: dict[str, str]) -> str:
    explicit = env.get("MAXMIND_CONFIG", "").strip()
    if explicit:
        path = Path(explicit)
        if not path.is_file():
            raise GeoDownloadError("MAXMIND_CONFIG introuvable", code=2)
        return _read_config(path)
    for path in _candidates(env):
        if path.is_file():
            return _read_config(path)
    return ""


def resolve_credentials(env: dict[str, str] | None = None) -> tuple[str, str]:
    """Return (account_id, license_key). account_id may be empty."""
    source = os.environ if env is None else env
    file_account, file_key = _parse_config(_config_text(source))
    account = source.get("MAXMIND_ACCOUNT_ID", "").strip() or file_account
    key = source.get("MAXMIND_LICENSE_KEY", "").strip() or file_key
    if not key or "YOUR_" in key.upper() or key.upper() in {"CHANGEME", "LICENSE_KEY"}:
        raise GeoDownloadError(
            "Clé MaxMind absente. Définir MAXMIND_LICENSE_KEY ou créer tools\\maxmind.key "
            "(voir tools\\maxmind.key.example). Ne pas committer la clé.",
            code=2,
        )
    if not _KEY_RE.fullmatch(key):
        raise GeoDownloadError("Clé MaxMind refusée (format inattendu).", code=2)
    if account and not _ACCOUNT_RE.fullmatch(account):
        raise GeoDownloadError("MAXMIND_ACCOUNT_ID refusé (chiffres uniquement).", code=2)
    return account, key


def _opener(license_key: str) -> urllib.request.OpenerDirector:
    class _SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            parts = urllib.parse.urlparse(newurl)
            if parts.scheme != "https":
                raise GeoDownloadError("redirection non HTTPS refusée")
            echoed = "license_key=" in newurl.lower() or (len(license_key) >= 12 and license_key in newurl)
            if echoed:
                raise GeoDownloadError("redirection contenant la clé refusée")
            new = super().redirect_request(req, fp, code, msg, headers, newurl)
            if new is not None:
                new.remove_header("Authorization")
            return new

    return urllib.request.build_opener(_SafeRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))


def _request(edition: str, account_id: str, license_key: str) -> urllib.request.Request:
    if edition not in _EDITIONS:
        raise GeoDownloadError("édition inconnue")
    if account_id:
        url = f"https://download.maxmind.com/geoip/databases/{edition}/download?suffix=tar.gz"
        token = base64.b64encode(f"{account_id}:{license_key}".encode("ascii")).decode("ascii")
        return urllib.request.Request(url, headers={"Authorization": f"Basic {token}", "User-Agent": "Dashboard-geo-download"})
    query = urllib.parse.urlencode({"edition_id": edition, "license_key": license_key, "suffix": "tar.gz"})
    url = f"https://download.maxmind.com/app/geoip_download?{query}"
    return urllib.request.Request(url, headers={"User-Agent": "Dashboard-geo-download"})


def _read_limited(resp, limit: int) -> bytes:
    chunks: list[bytes] = []
    total = 0
    while True:
        block = resp.read(64 * 1024)
        if not block:
            break
        total += len(block)
        if total > limit:
            raise GeoDownloadError("archive trop volumineuse")
        chunks.append(block)
    return b"".join(chunks)


def fetch_archive(edition: str, account_id: str, license_key: str) -> bytes:
    req = _request(edition, account_id, license_key)
    try:
        with _opener(license_key).open(req, timeout=120) as resp:
            return _read_limited(resp, _MAX_ARCHIVE)
    except GeoDownloadError:
        raise
    except urllib.error.HTTPError as exc:
        raise GeoDownloadError(f"{edition}: HTTP {exc.code}") from None
    except Exception:
        raise GeoDownloadError(f"{edition}: échec du téléchargement") from None


def _members(tf: tarfile.TarFile, edition: str):
    mmdb = None
    notices: list[tuple[str, tarfile.TarInfo]] = []
    for member in tf.getmembers():
        if not member.isfile() or member.issym() or member.islnk():
            continue
        name = member.name.replace("\\", "/")
        parts = Path(name).parts
        if name.startswith("/") or ".." in parts:
            continue
        base = Path(name).name
        if base == f"{edition}.mmdb":
            mmdb = member
        elif base in _NOTICES:
            notices.append((base, member))
    return mmdb, notices


def install_archive(blob: bytes, edition: str, dest: Path) -> None:
    if edition not in _EDITIONS:
        raise GeoDownloadError("édition inconnue")
    dest.mkdir(parents=True, exist_ok=True)
    try:
        tf = tarfile.open(fileobj=io.BytesIO(blob), mode="r:gz")
    except tarfile.TarError as exc:
        raise GeoDownloadError(f"{edition}: archive illisible") from exc
    with tf:
        member, notices = _members(tf, edition)
        if member is None:
            raise GeoDownloadError(f"{edition}: {edition}.mmdb absent de l'archive")
        if member.size <= 0 or member.size > _MAX_MMDB:
            raise GeoDownloadError(f"{edition}: taille de base refusée")
        extracted = tf.extractfile(member)
        if extracted is None:
            raise GeoDownloadError(f"{edition}: lecture impossible")
        data = extracted.read(_MAX_MMDB + 1)
        if len(data) > _MAX_MMDB or _MARKER not in data:
            raise GeoDownloadError(f"{edition}: pas une base MaxMind")
        partial = dest / f".{edition}.mmdb.partial"
        final = dest / f"{edition}.mmdb"
        try:
            partial.write_bytes(data)
            os.replace(partial, final)
        finally:
            if partial.exists():
                partial.unlink()
        for base, note in notices:
            if note.size <= 0 or note.size > _MAX_NOTICE:
                continue
            handle = tf.extractfile(note)
            if handle is None:
                continue
            payload = handle.read(_MAX_NOTICE + 1)
            if len(payload) > _MAX_NOTICE:
                continue
            (dest / f"{edition}.{base}").write_bytes(payload)


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        print("Arguments ignorés : la clé ne se passe pas en ligne de commande.", file=sys.stderr)
    try:
        account, key = resolve_credentials()
        for edition in _EDITIONS:
            blob = fetch_archive(edition, account, key)
            install_archive(blob, edition, _DEST)
            print(f"{edition}: mis à jour ({_DEST / (edition + '.mmdb')})")
    except GeoDownloadError as exc:
        print(exc, file=sys.stderr)
        return exc.code
    except Exception as exc:
        print(f"Échec du téléchargement ({type(exc).__name__}).", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
