# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Download or refresh the DB-IP Lite Country and ASN databases into data/geo.

DB-IP publishes the Lite databases once a month under CC BY 4.0 and needs no
account or key. The script tries the current month, then the previous one,
checks each file, and overwrites data/geo only when it is valid.
"""
from __future__ import annotations

import datetime as _dt
import gzip
import io
import os
import ssl
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

_HOST = "download.db-ip.com"
# (remote name, local file, database_type expected in the metadata)
_EDITIONS = (
    ("dbip-country-lite", "dbip-country-lite.mmdb", b"DBIP-Country-Lite"),
    ("dbip-asn-lite", "dbip-asn-lite.mmdb", b"DBIP-ASN-Lite"),
)
_MARKER = b"\xab\xcd\xefMaxMind.com"
_MAX_ARCHIVE = 64 * 1024 * 1024
_MAX_MMDB = 128 * 1024 * 1024
_USER_AGENT = "Dashboard-geo-download (+https://github.com/Mr-Aurevo-X/Dashboard)"
_ROOT = Path(__file__).resolve().parent.parent
_DEST = _ROOT / "data" / "geo"


class GeoDownloadError(Exception):
    def __init__(self, message: str, code: int = 1) -> None:
        super().__init__(message)
        self.code = code


def months(today: _dt.date | None = None) -> list[str]:
    """Current month then the previous one, as YYYY-MM."""
    day = today or _dt.datetime.now(_dt.timezone.utc).date()
    first = day.replace(day=1)
    previous = (first - _dt.timedelta(days=1)).replace(day=1)
    return [first.strftime("%Y-%m"), previous.strftime("%Y-%m")]


def url_for(remote: str, month: str) -> str:
    if remote not in {edition[0] for edition in _EDITIONS}:
        raise GeoDownloadError("édition inconnue")
    if len(month) != 7 or month[4] != "-" or not (month[:4] + month[5:]).isdigit():
        raise GeoDownloadError("mois invalide")
    return f"https://{_HOST}/free/{remote}-{month}.mmdb.gz"


def _opener() -> urllib.request.OpenerDirector:
    class _SafeRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            parts = urllib.parse.urlparse(newurl)
            if parts.scheme != "https" or (parts.hostname or "").lower() != _HOST:
                raise GeoDownloadError("redirection hors de download.db-ip.com refusée")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    return urllib.request.build_opener(_SafeRedirect, urllib.request.HTTPSHandler(context=ssl.create_default_context()))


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


def fetch(remote: str, month: str) -> bytes | None:
    """The .mmdb.gz bytes, or None when that month is not published (HTTP 404)."""
    req = urllib.request.Request(url_for(remote, month), headers={"User-Agent": _USER_AGENT})
    try:
        with _opener().open(req, timeout=120) as resp:
            return _read_limited(resp, _MAX_ARCHIVE)
    except GeoDownloadError:
        raise
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            return None
        raise GeoDownloadError(f"{remote}: HTTP {exc.code}") from None
    except Exception:
        raise GeoDownloadError(f"{remote}: échec du téléchargement") from None


def unpack(blob: bytes, expected_type: bytes) -> bytes:
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(blob)) as handle:
            data = handle.read(_MAX_MMDB + 1)
    except (OSError, EOFError) as exc:
        raise GeoDownloadError("archive illisible") from exc
    if len(data) > _MAX_MMDB:
        raise GeoDownloadError("base trop volumineuse")
    marker = data.rfind(_MARKER)
    if marker < 0 or expected_type not in data[marker:]:
        raise GeoDownloadError("ce n'est pas la base DB-IP attendue")
    return data


def install(data: bytes, local_name: str, dest: Path) -> Path:
    dest.mkdir(parents=True, exist_ok=True)
    partial = dest / f".{local_name}.partial"
    final = dest / local_name
    try:
        partial.write_bytes(data)
        os.replace(partial, final)
    finally:
        if partial.exists():
            partial.unlink()
    return final


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args:
        print("Arguments ignorés.", file=sys.stderr)
    try:
        for remote, local_name, expected in _EDITIONS:
            for month in months():
                blob = fetch(remote, month)
                if blob is None:
                    continue
                final = install(unpack(blob, expected), local_name, _DEST)
                print(f"{remote}-{month}: mis à jour ({final})")
                break
            else:
                raise GeoDownloadError(f"{remote}: aucune édition publiée ce mois-ci ni le précédent")
    except GeoDownloadError as exc:
        print(exc, file=sys.stderr)
        return exc.code
    except Exception as exc:
        print(f"Échec du téléchargement ({type(exc).__name__}).", file=sys.stderr)
        return 1
    print("IP Geolocation by DB-IP (https://db-ip.com), CC BY 4.0.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
