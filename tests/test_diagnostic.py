# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic export: no personal string survives, the save path is checked, the report is complete."""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import diagnostic  # noqa: E402

HIDDEN = ["C:\\Users\\Jean.Dupont", "Jean.Dupont", "PC-DE-JEAN"]


def report(**over):
    args = {
        "version": "0.9.3",
        "admin": True,
        "standard": False,
        "lhm_status": {"status": "unavailable", "error": "C:\\Users\\Jean.Dupont\\AppData\\x.dll introuvable"},
        "lhm_hardware": [{"name": "ASUS EC", "kind": "EmbeddedController", "id": "/lpc/ec", "depth": 0, "sensors": 0}],
        "sensors": [{"id": "/gpu-nvidia/0/fan/1", "hw": "NVIDIA GeForce RTX 4060 Laptop GPU", "type": "Fan",
                     "name": "GPU Fan", "value": 0.0, "kind": "GpuNvidia", "group": "gpu", "min": 0.0, "max": 0.0}],
        "gpu_diag": {"nvml": {"dll_found": True, "init_rc": 0, "devices": 1}, "adapters": [{"name": "Intel(R) Arc(TM) Graphics"}]},
        "published_gpus": [{"name": "NVIDIA GeForce RTX 4060 Laptop GPU"}],
        "fans": [],
        "battery": {"state": "ac", "chemistry": "Li-ion", "design_mwh": 90000, "full_mwh": 80000, "health": 89,
                    "cycles": 120, "rate_mw": 0, "voltage_mv": 17000, "capacity_mwh": 50000, "percent": 62},
        "hidden": HIDDEN,
        "now": 0,
    }
    args.update(over)
    with mock.patch.object(diagnostic, "machine", return_value={"SystemProductName": "Laptop PC-DE-JEAN edition"}), \
            mock.patch.object(diagnostic, "windows", return_value={"CurrentBuild": "26300"}), \
            mock.patch.object(diagnostic, "display_drivers", return_value=[{"DriverDesc": "NVIDIA"}]), \
            mock.patch.object(diagnostic, "pawnio", return_value={"installed": False}):
        return diagnostic.build(**args)


class ScrubTest(unittest.TestCase):
    def test_no_personal_string_anywhere(self):
        text = json.dumps(report()).lower()
        for secret in HIDDEN:
            self.assertNotIn(secret.lower(), text)
        self.assertIn("<redacted>", text)

    def test_scrub_is_case_insensitive_and_reaches_keys(self):
        out = diagnostic.scrub({"pc-de-jean": ["x PC-de-Jean y", 3]}, HIDDEN)
        self.assertEqual(out, {"<redacted>": ["x <redacted> y", 3]})

    def test_secrets_ignore_short_and_empty(self):
        with mock.patch.object(diagnostic, "_computer_name", return_value="PC1"):
            found = diagnostic.secrets({"USERNAME": "ab", "COMPUTERNAME": "PC1", "USERPROFILE": "C:\\Users\\ab\\"})
        self.assertEqual(found, ["C:\\Users\\ab", "PC1"])


class ReportTest(unittest.TestCase):
    def test_report_carries_every_source(self):
        out = report()
        self.assertEqual(out["schema"], diagnostic.SCHEMA)
        self.assertEqual(out["lhm"]["sensor_count"], 1)
        self.assertEqual(out["lhm"]["hardware"][0]["kind"], "EmbeddedController")
        self.assertTrue(out["nvml"]["dll_found"])
        self.assertEqual(out["dxgi_adapters"][0]["name"], "Intel(R) Arc(TM) Graphics")
        self.assertEqual(out["created_utc"], "1970-01-01T00:00:00Z")

    def test_battery_keeps_only_hardware_fields(self):
        self.assertEqual(set(report()["battery"]), {"present", "state", "chemistry", "design_mwh", "full_mwh", "health", "cycles"})
        self.assertEqual(report(battery=None)["battery"], {"present": False})

    def test_write_round_trips(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "d.json"
            size = diagnostic.write(path, report())
            self.assertEqual(size, path.stat().st_size)
            self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["version"], "0.9.3")


class SavePathTest(unittest.TestCase):
    def test_adds_json_suffix(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(diagnostic.as_save_path([str(Path(tmp) / "rapport")]).name, "rapport.json")
            self.assertEqual(diagnostic.as_save_path(str(Path(tmp) / "r.JSON")).name, "r.JSON")

    def test_rejects_bad_choices(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "dir.json"
            folder.mkdir()
            for bad in (None, ["a", "b"], "relatif.json", str(folder), str(Path(tmp) / "absent" / "x.json"), "C:\\a\x01.json"):
                with self.subTest(bad=bad), self.assertRaises(ValueError):
                    diagnostic.as_save_path(bad)

    def test_default_name(self):
        self.assertRegex(diagnostic.default_name(), r"^Dashboard-diagnostic-\d{8}-\d{6}\.json$")


class BridgeTest(unittest.TestCase):
    def test_page_can_call_export(self):
        with mock.patch.dict(sys.modules):
            import host  # noqa: PLC0415
        self.assertIn("export_diagnostic", host.PAGE_API)


if __name__ == "__main__":
    unittest.main()
