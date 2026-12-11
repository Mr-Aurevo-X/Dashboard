# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Battery tab: device interface GUID, laptop (simulated battery) and desktop (no battery)."""
from __future__ import annotations

import struct
import sys
import unittest
import uuid
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))

import battery  # noqa: E402

# batclass.h (Windows SDK): GUID_DEVCLASS_BATTERY / GUID_DEVICE_BATTERY
_OFFICIAL = uuid.UUID("72631E54-78A4-11D0-BCF7-00AA00B7B32A")


def _info(design: int, full: int, cycles: int, chem: bytes = b"LION") -> bytes:
    # BATTERY_INFORMATION: Capabilities, Technology, Reserved[3], Chemistry[4], Designed, Full, Alert1, Alert2, Bias, Cycles
    return struct.pack("<IB3s4sIIIIII", 0x80000000, 1, b"\0\0\0", chem, design, full, 0, 0, 0, cycles)


def _status(power: int, capacity: int, voltage: int, rate: int) -> bytes:
    return struct.pack("<IIIi", power, capacity, voltage, rate)


class _FakeLaptop:
    """Battery class driver seen through CreateFileW + DeviceIoControl."""

    def __init__(self) -> None:
        self.closed = 0

    def create(self, *args):
        return 0x1234

    def close(self, handle):
        self.closed += 1

    def ioctl(self, handle, code, inbuf, out_size):
        if code == battery._IOCTL_TAG:
            return struct.pack("<I", 7)
        if code == battery._IOCTL_INFO:
            assert inbuf[:4] == struct.pack("<I", 7)
            return _info(design=50000, full=45000, cycles=123)
        if code == battery._IOCTL_STATUS:
            return _status(power=battery._DISCHARGING, capacity=22500, voltage=11800, rate=-9000)
        return None


class BatteryGuidTests(unittest.TestCase):
    def test_interface_guid_matches_windows_sdk(self):
        self.assertEqual(battery._GUID, _OFFICIAL.bytes_le)

    @unittest.skipUnless(sys.platform == "win32", "SetupAPI")
    def test_setupapi_is_queried_with_the_battery_guid(self):
        seen = {}

        def get_class_devs(guid_ref, *rest):
            seen["guid"] = bytes(ctypes_bytes(guid_ref))
            return 0  # empty set: desktop

        with mock.patch.object(battery._setup, "SetupDiGetClassDevsW", side_effect=get_class_devs):
            self.assertEqual(battery._paths(), [])
        self.assertEqual(seen["guid"], _OFFICIAL.bytes_le)


def ctypes_bytes(ref) -> bytes:
    import ctypes

    return ctypes.string_at(ctypes.addressof(ref._obj), 16)


@unittest.skipUnless(sys.platform == "win32", "kernel32")
class BatterySampleTests(unittest.TestCase):
    def test_laptop_reports_a_battery(self):
        fake = _FakeLaptop()
        with mock.patch.object(battery, "_paths", return_value=[r"\\?\acpi#pnp0c0a#1#{fake}"]), \
             mock.patch.object(battery._k32, "CreateFileW", side_effect=fake.create), \
             mock.patch.object(battery._k32, "CloseHandle", side_effect=fake.close), \
             mock.patch.object(battery, "_ioctl", side_effect=fake.ioctl):
            b = battery.sample()
        self.assertIsNotNone(b)
        self.assertEqual(b["state"], "discharging")
        self.assertEqual(b["percent"], 50)
        self.assertEqual(b["health"], 90)
        self.assertEqual(b["cycles"], 123)
        self.assertEqual(b["chemistry"], "Li-Ion")
        self.assertEqual(b["voltage_mv"], 11800)
        self.assertGreater(b["remaining_s"], 0)
        self.assertEqual(fake.closed, 1)

    def test_desktop_has_no_battery(self):
        with mock.patch.object(battery, "_paths", return_value=[]):
            self.assertIsNone(battery.sample())

    def test_unreadable_battery_is_skipped(self):
        with mock.patch.object(battery, "_paths", return_value=[r"\\?\a", r"\\?\b"]), \
             mock.patch.object(battery, "_one", return_value=None):
            self.assertIsNone(battery.sample())


if __name__ == "__main__":
    unittest.main()
