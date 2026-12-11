# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""The bundled DB-IP Lite databases load and the refresh script builds safe URLs."""
from __future__ import annotations

import datetime as dt
import socket
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
sys.path.insert(0, str(ROOT / "tools"))

import download_geo  # noqa: E402
import mmdb  # noqa: E402


class BundledGeoTests(unittest.TestCase):
    def test_bundled_databases_answer(self) -> None:
        geo = mmdb.Geo(ROOT / "data" / "geo")
        self.assertTrue(geo.available)
        code, name, org = geo.lookup(socket.inet_pton(socket.AF_INET, "8.8.8.8"))
        self.assertEqual(code, "US")
        self.assertTrue(name)
        self.assertIn("(AS15169)", org)
        code6, _, org6 = geo.lookup(socket.inet_pton(socket.AF_INET6, "2001:4860:4860::8888"))
        self.assertEqual(len(code6), 2)
        self.assertIn("(AS15169)", org6)

    def test_no_geolite_left(self) -> None:
        self.assertFalse(list((ROOT / "data" / "geo").glob("GeoLite2-*")))


class DownloadGeoTests(unittest.TestCase):
    def test_months_and_urls(self) -> None:
        self.assertEqual(download_geo.months(dt.date(2027, 1, 15)), ["2027-01", "2026-12"])
        self.assertEqual(
            download_geo.url_for("dbip-asn-lite", "2026-12"),
            "https://download.db-ip.com/free/dbip-asn-lite-2026-12.mmdb.gz",
        )
        with self.assertRaises(download_geo.GeoDownloadError):
            download_geo.url_for("../x", "2026-12")
        with self.assertRaises(download_geo.GeoDownloadError):
            download_geo.url_for("dbip-asn-lite", "2026-12/../x")

    def test_unpack_rejects_other_files(self) -> None:
        import gzip

        with self.assertRaises(download_geo.GeoDownloadError):
            download_geo.unpack(gzip.compress(b"not a database"), b"DBIP-ASN-Lite")
        with self.assertRaises(download_geo.GeoDownloadError):
            download_geo.unpack(b"not gzip", b"DBIP-ASN-Lite")
        real = (ROOT / "data" / "geo" / "dbip-asn-lite.mmdb").read_bytes()
        self.assertEqual(download_geo.unpack(gzip.compress(real), b"DBIP-ASN-Lite"), real)
        with self.assertRaises(download_geo.GeoDownloadError):
            download_geo.unpack(gzip.compress(real), b"DBIP-Country-Lite")


if __name__ == "__main__":
    unittest.main()
