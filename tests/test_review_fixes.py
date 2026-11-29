# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0

"""Checks for the review fixes that can run without Windows or pywebview."""
from __future__ import annotations

import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "host"))
sys.path.insert(0, str(ROOT / "tools"))

sys.modules.setdefault("webview", types.ModuleType("webview"))

import capture  # noqa: E402
import disk_sensors  # noqa: E402
import prefer_sources  # noqa: E402
import window_chrome  # noqa: E402

for _name in ("battery", "connmon", "cpu", "drives", "gpu", "lhm", "memory", "net", "procs", "sysinfo"):
    sys.modules.setdefault(_name, types.ModuleType(_name))

import host  # noqa: E402

_LOCAL = bytes(range(16))
_REMOTE = bytes(reversed(range(16)))


def _ipv6(next_header: int, src: bytes, dst: bytes, payload: bytes) -> bytes:
    hdr = bytearray(40)
    hdr[0] = 0x60
    hdr[4] = (len(payload) >> 8) & 0xFF
    hdr[5] = len(payload) & 0xFF
    hdr[6] = next_header
    hdr[7] = 64
    hdr[8:24] = src
    hdr[24:40] = dst
    return bytes(hdr) + payload


def _ext(next_header: int, hdr_len: int) -> bytes:
    total = (hdr_len + 1) * 8
    return bytes([next_header, hdr_len]) + bytes(total - 2)


def _ports(sport: int, dport: int) -> bytes:
    return sport.to_bytes(2, "big") + dport.to_bytes(2, "big")


def _frame(ipv6: bytes, vlan: bool = False) -> bytes:
    eth = b"\x00" * 12 + (b"\x81\x00\x00\x00" if vlan else b"") + b"\x86\xdd"
    return eth + ipv6


class Ipv6ExtensionTests(unittest.TestCase):
    def _flow(self, pkt: bytes, local: set[bytes] | None = None):
        return capture._parse(pkt, capture._DLT_EN10MB, local if local is not None else {_LOCAL})

    def test_plain_tcp_still_parsed(self) -> None:
        pkt = _frame(_ipv6(6, _LOCAL, _REMOTE, _ports(4430, 443)))
        self.assertEqual(self._flow(pkt), ((6, 4430, _REMOTE, 443), True))

    def test_hop_by_hop_then_udp(self) -> None:
        payload = _ext(17, 0) + _ports(5000, 53)
        pkt = _frame(_ipv6(0, _REMOTE, _LOCAL, payload))
        self.assertEqual(self._flow(pkt), ((17, 53, _REMOTE, 5000), False))

    def test_two_extensions_and_vlan(self) -> None:
        payload = _ext(60, 0) + _ext(6, 1) + _ports(9, 80)
        pkt = _frame(_ipv6(0, _LOCAL, _REMOTE, payload), vlan=True)
        self.assertEqual(self._flow(pkt), ((6, 9, _REMOTE, 80), True))

    def test_first_fragment_reaches_tcp(self) -> None:
        frag = bytes([6, 0, 0, 1, 0, 0, 0, 7])  # offset 0, more-fragments set
        pkt = _frame(_ipv6(44, _LOCAL, _REMOTE, frag + _ports(111, 222)))
        self.assertEqual(self._flow(pkt), ((6, 111, _REMOTE, 222), True))

    def test_non_first_fragment_is_ignored(self) -> None:
        frag = bytes([6, 0, 0, 8, 0, 0, 0, 7])  # offset 1
        pkt = _frame(_ipv6(44, _LOCAL, _REMOTE, frag + _ports(111, 222)))
        self.assertIsNone(self._flow(pkt))

    def test_esp_and_truncated_header_are_ignored(self) -> None:
        self.assertIsNone(self._flow(_frame(_ipv6(50, _LOCAL, _REMOTE, b"\x00" * 16))))
        self.assertIsNone(self._flow(_frame(_ipv6(0, _LOCAL, _REMOTE, bytes([6, 0, 0])))))

    def test_authentication_header(self) -> None:
        ah = bytes([6, 4]) + bytes(22)  # (4 + 2) * 4 = 24
        pkt = _frame(_ipv6(51, _LOCAL, _REMOTE, ah + _ports(40, 41)))
        self.assertEqual(self._flow(pkt), ((6, 40, _REMOTE, 41), True))

    def test_extension_chain_limit(self) -> None:
        def chain(count: int) -> bytes:
            payload = b"".join(_ext(0, 0) for _ in range(count - 1)) + _ext(6, 0) + _ports(1, 2)
            return _frame(_ipv6(0, _LOCAL, _REMOTE, payload))

        self.assertIsNotNone(self._flow(chain(8)))
        self.assertIsNone(self._flow(chain(9)))

    def test_ipv4_options_still_parsed(self) -> None:
        ihl = 6
        hdr = bytearray(ihl * 4)
        hdr[0] = 0x40 | ihl
        hdr[9] = 6
        hdr[12:16] = b"\x0a\x00\x00\x02"
        hdr[16:20] = b"\x01\x01\x01\x01"
        pkt = b"\x00" * 12 + b"\x08\x00" + bytes(hdr) + _ports(80, 40000)
        flow = capture._parse(pkt, capture._DLT_EN10MB, {b"\x0a\x00\x00\x02"})
        self.assertEqual(flow, ((6, 80, b"\x01\x01\x01\x01", 40000), True))


class SmartWrittenTests(unittest.TestCase):
    def written(self, raw: int, model: str, media: str = "SSD", hours: int | None = 2000) -> int | None:
        return disk_sensors._host_written(raw, model, media, hours)

    def test_vendor_units(self) -> None:
        lba = 2 * 1024**4 // 512
        self.assertEqual(self.written(lba, "Samsung SSD 870 EVO 2TB"), 2 * 1024**4)
        self.assertEqual(self.written(1024, "INTEL SSDSC2KB240G8"), 1024 * 32 * disk_sensors._MIB)
        self.assertEqual(self.written(100, "WDC WDS100T2B0A-00SM50"), 100 * disk_sensors._GIB)
        self.assertEqual(self.written(20, "KINGSTON SA400S37240G"), 20 * disk_sensors._GIB)
        self.assertEqual(self.written(2, "KINGSTON SKC600256G"), 2 * 32 * disk_sensors._MIB)
        self.assertEqual(self.written(64, "CT1000MX500SSD1"), 64 * 32 * disk_sensors._MIB)
        self.assertEqual(self.written(2_000_000, "Micron_1100_MTFD"), 2_000_000 * 512)
        self.assertEqual(self.written(15, "SanDisk SDSSDH3-1T00"), 15 * disk_sensors._GIB)
        self.assertEqual(self.written(lba, "SanDisk SDSSDP064G"), 2 * 1024**4)
        self.assertEqual(self.written(4, "TOSHIBA THNSNJ256GCSU"), 4 * 32 * disk_sensors._MIB)
        self.assertEqual(self.written(8, "TOSHIBA SSD", "SSD"), 8 * disk_sensors._GIB)
        self.assertEqual(self.written(3, "ZA480CM10001", ""), 3 * disk_sensors._GIB)

    def test_hard_drives_stay_on_lba(self) -> None:
        self.assertEqual(self.written(1000, "WDC WD10EZEX-00WN4A0", "HDD", 5000), 1000 * 512)
        self.assertEqual(self.written(1000, "WDC WD10EZEX-00WN4A0", "", 5000), 1000 * 512)
        self.assertEqual(self.written(1000, "Seagate BarraCuda", "", 5000), 1000 * 512)
        self.assertEqual(self.written(1000, "TOSHIBA DT01ACA100", "", 5000), 1000 * 512)
        self.assertEqual(self.written(10, "Seagate BarraCuda SSD", "SSD"), 10 * disk_sensors._GIB)

    def test_implausible_values_are_hidden(self) -> None:
        self.assertIsNone(self.written(100, "Samsung SSD 870 EVO", "SSD", 5000))
        self.assertEqual(self.written(100, "Samsung SSD 870 EVO", "SSD", 100), 100 * 512)
        self.assertEqual(self.written(100, "WDC WD10EZEX", "HDD", 5000), 100 * 512)
        self.assertIsNone(self.written(50_000_000, "WDC WDS100T2B0A", "SSD", 24))
        self.assertIsNone(self.written(0, "Samsung SSD 870 EVO"))
        self.assertIsNone(disk_sensors._host_written(None, "Samsung SSD 870 EVO", "SSD", 100))

    def test_attribute_246_is_not_shown_as_written(self) -> None:
        attrs = {
            1: (100, 10),
            5: (100, 0),
            9: (100, 1000),
            12: (100, 10),
            246: (100, 50_000_000),
        }
        health = disk_sensors._health_from_attrs(attrs, "Samsung SSD 870 EVO", "SSD")
        self.assertIsNotNone(health)
        assert health is not None
        self.assertIsNone(health["written"])
        attrs[241] = (100, 2 * 1024**4 // 512)
        health = disk_sensors._health_from_attrs(attrs, "Samsung SSD 870 EVO", "SSD")
        assert health is not None
        self.assertEqual(health["written"], 2 * 1024**4)


class WindowResolveTests(unittest.TestCase):
    def test_select_hwnd_fails_closed(self) -> None:
        pick = window_chrome._select_hwnd
        self.assertEqual(pick([], "Dashboard"), 0)
        self.assertEqual(pick([(7, "Dashboard")], ""), 7)
        self.assertEqual(pick([(7, "Other"), (8, "Dashboard")], "Dashboard"), 8)
        self.assertEqual(pick([(7, "Dashboard"), (8, "Dashboard")], "Dashboard"), 0)
        self.assertEqual(pick([(7, "Other")], "Dashboard"), 0)
        self.assertEqual(pick([(7, "A"), (8, "B")], ""), 0)
        self.assertEqual(pick([(4, "Dashboard")], "  Dashboard  "), 4)

    def test_no_foreground_fallback(self) -> None:
        text = (ROOT / "host" / "window_chrome.py").read_text(encoding="utf-8")
        self.assertNotIn("GetForegroundWindow", text)
        raw = (ROOT / "host" / "window_chrome.py").read_bytes()
        self.assertFalse(raw.startswith(b"\xef\xbb\xbf"))
        self.assertNotIn("\u00e2\u20ac\u201d".encode(), raw)
        self.assertIn("—".encode(), raw)
        self.assertEqual(window_chrome._own_process_hwnd("Dashboard"), 0)


class K9PathTests(unittest.TestCase):
    def setUp(self) -> None:
        self._env = os.environ.get("K9_EXE")
        os.environ.pop("K9_EXE", None)
        self._user_dir = host.user_dir
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        host.user_dir = lambda: Path(self.tmp.name)

    def tearDown(self) -> None:
        host.user_dir = self._user_dir
        if self._env is None:
            os.environ.pop("K9_EXE", None)
        else:
            os.environ["K9_EXE"] = self._env

    def test_env_then_settings_file(self) -> None:
        folder = Path(self.tmp.name)
        via_env = folder / "from-env.exe"
        via_cfg = folder / "from-cfg.exe"
        via_env.write_bytes(b"env")
        via_cfg.write_bytes(b"cfg")
        (folder / "k9.path").write_text(f'# comment\n\n"{via_cfg}"\n', encoding="utf-8")
        os.environ["K9_EXE"] = str(folder / "missing.exe")
        self.assertEqual(host.k9_exe(), via_cfg)
        os.environ["K9_EXE"] = f'"{via_env}"'
        self.assertEqual(host.k9_exe(), via_env)

    def test_absent_is_none_and_private_path_is_gone(self) -> None:
        self.assertIsNone(host.k9_exe())
        source = (ROOT / "host" / "host.py").read_text(encoding="utf-8")
        self.assertNotIn("<workspace>", source)
        (Path(self.tmp.name) / "k9.path").write_bytes(b"\xff\xfe not utf-8")
        self.assertIsNone(host.k9_exe())
        os.environ["K9_EXE"] = "   "
        self.assertIsNone(host.k9_exe())


class LauncherTests(unittest.TestCase):
    def test_source_mtime_decides(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "host").mkdir()
            (root / "ui").mkdir()
            exe = root / "Dashboard.exe"
            host_py = root / "host" / "host.py"
            script = root / "ui" / "app.js"
            font = root / "ui" / "font.woff2"
            exe.write_bytes(b"exe")
            host_py.write_bytes(b"py")
            script.write_bytes(b"js")
            font.write_bytes(b"font")
            os.utime(exe, (5000, 5000))
            os.utime(host_py, (4000, 4000))
            os.utime(script, (4000, 4000))
            os.utime(font, (9000, 9000))
            self.assertFalse(prefer_sources.sources_newer_than_exe(root))
            os.utime(script, (6000, 6000))
            self.assertTrue(prefer_sources.sources_newer_than_exe(root))
            os.utime(script, (4000, 4000))
            os.utime(host_py, (6000, 6000))
            self.assertTrue(prefer_sources.sources_newer_than_exe(root))
            exe.unlink()
            self.assertTrue(prefer_sources.sources_newer_than_exe(root))

    def test_lancer_uses_the_compare_script(self) -> None:
        text = (ROOT / "Lancer.bat").read_text(encoding="utf-8")
        self.assertIn("prefer_sources.py", text)
        self.assertNotIn('if exist "%~dp0Dashboard.exe"', text)
        self.assertIn(":run_python", text)
        self.assertIn(":run_exe", text)
        self.assertIn("set DASHBOARD_STANDARD=", text)
        self.assertNotIn("--standard", text)
        standard = (ROOT / "Lancer-standard.bat").read_text(encoding="utf-8")
        self.assertIn("prefer_sources.py", standard)
        self.assertIn("--standard", standard)
        self.assertIn("set DASHBOARD_STANDARD=1", standard)
        self.assertIn(":run_python", standard)
        self.assertIn(":run_exe", standard)


if __name__ == "__main__":
    unittest.main()
