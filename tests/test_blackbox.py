# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X · https://github.com/Mr-Aurevo-X

"""BlackBox card: status file parsing and exe pointer checks. Runs without Windows or pywebview."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "host"
sys.path.insert(0, str(HOST))

import blackbox  # noqa: E402

NOW = 1_800_000_000_000


def state(**extra) -> dict:
    base = {
        "format": 1,
        "version": "0.4.0",
        "actif": True,
        "demarre": NOW - 3_600_000,
        "derniereMesure": NOW - 5_000,
        "rapports": 2,
        "dernierIncident": {"t": NOW - 86_400_000, "kind": "crash", "titre": "Arrêt inattendu"},
        "temperatures": [{"name": "CPU", "kind": "cpu", "c": 55.5}],
    }
    base.update(extra)
    return base


class StatusTests(unittest.TestCase):
    def test_recording_with_last_incident(self) -> None:
        card = blackbox.parse_status(state(), NOW)
        self.assertEqual(card["recorder"], "recording")
        self.assertEqual(card["reports"], 2)
        self.assertEqual(card["lastIncident"], {"t": NOW - 86_400_000, "kind": "crash", "title": "Arrêt inattendu"})
        self.assertEqual(card["temps"], [{"name": "CPU", "kind": "cpu", "c": 55.5}])

    def test_silent_stopped_absent(self) -> None:
        self.assertEqual(blackbox.parse_status(state(derniereMesure=NOW - 120_000), NOW)["recorder"], "silent")
        self.assertEqual(blackbox.parse_status(state(actif=False), NOW)["recorder"], "stopped")
        self.assertEqual(blackbox.parse_status(None, NOW), {"recorder": "absent"})
        self.assertEqual(blackbox.parse_status(state(format=2), NOW), {"recorder": "absent"})

    def test_malformed_fields_dropped(self) -> None:
        card = blackbox.parse_status(
            state(rapports="9", dernierIncident={"t": 1, "kind": "<script>", "titre": "x"}, temperatures=[{"kind": "cpu", "c": True}, "x"]),
            NOW,
        )
        self.assertEqual(card["reports"], 0)
        self.assertIsNone(card["lastIncident"])
        self.assertEqual(card["temps"], [])


class PointerTests(unittest.TestCase):
    def test_only_an_existing_blackbox_exe(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / "BlackBox.exe"
            exe.write_bytes(b"")
            other = Path(tmp) / "autre.exe"
            other.write_bytes(b"")
            self.assertEqual(blackbox.app_exe({"format": 1, "exe": str(exe)}), exe)
            self.assertIsNone(blackbox.app_exe({"format": 1, "exe": str(other)}))
            self.assertIsNone(blackbox.app_exe({"format": 1, "exe": "BlackBox.exe"}))
            self.assertIsNone(blackbox.app_exe({"format": 1, "exe": str(Path(tmp) / "absent" / "BlackBox.exe")}))
            self.assertIsNone(blackbox.app_exe({"format": 1, "exe": str(exe) + '" --x'}))
            self.assertIsNone(blackbox.app_exe(None))


if __name__ == "__main__":
    unittest.main()
