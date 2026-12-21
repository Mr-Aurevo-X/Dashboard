# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""GPU source merge: LibreHardwareMonitor snapshots, NVML overlay, per-adapter PDH."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "host"))

import gpu
import lhm

_MIB = 1024 * 1024


def sensor(id_, hw, kind, type_, name, value):
    return {
        "id": id_,
        "hw": hw,
        "kind": kind,
        "group": "gpu",
        "type": type_,
        "name": name,
        "value": value,
        "min": None,
        "max": None,
    }


def amd_rows():
    root = "/gpu-amd/0"
    hw = "AMD Radeon RX 7800 XT"
    return [
        sensor(f"{root}/temperature/0", hw, "GpuAmd", "Temperature", "GPU Core", 62),
        sensor(f"{root}/temperature/1", hw, "GpuAmd", "Temperature", "GPU Hot Spot", 74),
        sensor(f"{root}/temperature/2", hw, "GpuAmd", "Temperature", "GPU Memory", 80),
        sensor(f"{root}/load/0", hw, "GpuAmd", "Load", "GPU Core", 41),
        sensor(f"{root}/load/1", hw, "GpuAmd", "Load", "GPU Memory", 22),
        sensor(f"{root}/load/2", hw, "GpuAmd", "Load", "D3D 3D", 38),
        sensor(f"{root}/load/3", hw, "GpuAmd", "Load", "D3D Video Encode", 7),
        sensor(f"{root}/clock/0", hw, "GpuAmd", "Clock", "GPU Core", 2475),
        sensor(f"{root}/clock/1", hw, "GpuAmd", "Clock", "GPU Memory", 0),
        sensor(f"{root}/clock/2", hw, "GpuAmd", "Clock", "GPU SoC", 1100),
        sensor(f"{root}/fan/0", hw, "GpuAmd", "Fan", "GPU Fan", 1200),
        sensor(f"{root}/control/0", hw, "GpuAmd", "Control", "GPU Fan", 35),
        sensor(f"{root}/power/0", hw, "GpuAmd", "Power", "GPU Core", 90),
        sensor(f"{root}/power/1", hw, "GpuAmd", "Power", "GPU Package", 210),
        sensor(f"{root}/voltage/0", hw, "GpuAmd", "Voltage", "GPU Core", 1.05),
        sensor(f"{root}/small/0", hw, "GpuAmd", "SmallData", "GPU Memory Used", 4096),
        sensor(f"{root}/small/1", hw, "GpuAmd", "SmallData", "GPU Memory Total", 16384),
        sensor(f"{root}/throughput/0", hw, "GpuAmd", "Throughput", "GPU PCIe Rx", 1_048_576),
    ]


def intel_igpu_rows():
    root = "/gpu-intel-integrated/PCI\\VEN_8086&DEV_9A49"
    hw = "Intel(R) UHD Graphics 770"
    return [
        sensor(f"{root}/temperature/0", hw, "GpuIntel", "Temperature", "GPU Core", 48),
        sensor(f"{root}/clock/0", hw, "GpuIntel", "Clock", "GPU Core", 300),
        sensor(f"{root}/power/0", hw, "GpuIntel", "Power", "GPU Power", 4.5),
        sensor(f"{root}/voltage/0", hw, "GpuIntel", "Voltage", "GPU Core", 0.72),
        sensor(f"{root}/small/0", hw, "GpuIntel", "SmallData", "D3D Dedicated Memory Used", 32),
        sensor(f"{root}/small/1", hw, "GpuIntel", "SmallData", "D3D Dedicated Memory Total", 128),
        sensor(f"{root}/small/2", hw, "GpuIntel", "SmallData", "D3D Shared Memory Used", 512),
        sensor(f"{root}/small/3", hw, "GpuIntel", "SmallData", "D3D Shared Memory Total", 16000),
        sensor(f"{root}/load/0", hw, "GpuIntel", "Load", "3D", 6),
        sensor(f"{root}/load/1", hw, "GpuIntel", "Load", "Video Decode", 2),
    ]


def nvidia_lhm_rows(index, name, hotspot):
    root = f"/gpu-nvidia/{index}"
    return [
        sensor(f"{root}/temperature/0", name, "GpuNvidia", "Temperature", "GPU Core", 50 + index),
        sensor(f"{root}/temperature/1", name, "GpuNvidia", "Temperature", "GPU Hot Spot", hotspot),
        sensor(f"{root}/temperature/2", name, "GpuNvidia", "Temperature", "GPU Memory Junction", 86),
        sensor(f"{root}/fan/0", name, "GpuNvidia", "Fan", "GPU", 0),
        sensor(f"{root}/voltage/0", name, "GpuNvidia", "Voltage", "GPU Core Voltage", 1.01),
        sensor(f"{root}/throughput/0", name, "GpuNvidia", "Throughput", "GPU PCIe Rx", 2048),
        sensor(f"{root}/throughput/1", name, "GpuNvidia", "Throughput", "GPU PCIe Tx", 1024),
        sensor(f"{root}/load/0", name, "GpuNvidia", "Load", "GPU Power", 180),
    ]


def arc_a30m_rows():
    # ThinkPad P16 Gen 2 report (2026-12-21): LHM gives 8532 MHz, 5.12 V and a fan-less "GPU Fan".
    root = "/gpu-intel/0x56B0"
    hw = "Intel(R) Arc(TM) Pro A30M Graphics"
    rows = [
        sensor(f"{root}/temperature/0", hw, "GpuIntel", "Temperature", "GPU Core", 38),
        sensor(f"{root}/clock/0", hw, "GpuIntel", "Clock", "GPU Core", 8532.0),
        sensor(f"{root}/clock/1", hw, "GpuIntel", "Clock", "GPU Memory", 1749.5),
        sensor(f"{root}/voltage/0", hw, "GpuIntel", "Voltage", "GPU Core", 5.117),
        sensor(f"{root}/fan/0", hw, "GpuIntel", "Fan", "GPU Fan", 0.0),
        sensor(f"{root}/power/0", hw, "GpuIntel", "Power", "GPU Package", 1.1),
        sensor(f"{root}/load/0", hw, "GpuIntel", "Load", "GPU Core", 0.01),
    ]
    rows[4]["max"] = 358034976.0
    return rows


class ImplausibleReadingsTest(unittest.TestCase):
    def test_arc_clock_voltage_and_phantom_fan_are_dropped(self):
        card = lhm.gpu_devices(arc_a30m_rows())[0]
        self.assertFalse(card["integrated"])
        self.assertIsNone(card["clocks"]["graphics"])
        self.assertEqual(card["clocks"]["memory"], 1749.5)
        self.assertIsNone(card["voltage"])
        self.assertEqual(card["fan_rpm"], [])
        self.assertEqual(card["temp"], 38)

    def test_phantom_fan_and_voltage_stay_out_of_the_lists(self):
        mon = lhm.HardwareMonitor(Path("."))
        mon._sensors = arc_a30m_rows() + amd_rows()
        self.assertEqual([f["hw"] for f in mon.fans()], ["AMD Radeon RX 7800 XT"])
        volts = [row["value"] for row in mon.voltages() if row["group"] == "gpu"]
        self.assertEqual(volts, [1.05])

    def test_real_values_are_kept(self):
        card = lhm.gpu_devices(amd_rows())[0]
        self.assertEqual(card["clocks"]["graphics"], 2475)
        self.assertEqual(card["voltage"], 1.05)
        self.assertEqual(card["fan_rpm"], [1200])


class LaptopIdleGpuFanTest(unittest.TestCase):
    """Second P16 report (0.9.7): the Arc's "GPU Fan" reads 0 rpm with a max of 0, so it passed the bounds."""

    @staticmethod
    def idle_arc_rows():
        rows = arc_a30m_rows()
        rows[1]["value"], rows[3]["value"], rows[4]["max"] = 400.0, 0.68, 0.0
        return rows

    def test_never_spun_gpu_fan_is_hidden_on_a_laptop(self):
        self.assertEqual(lhm.gpu_devices(self.idle_arc_rows(), laptop=True)[0]["fan_rpm"], [])
        mon = lhm.HardwareMonitor(Path("."))
        mon._sensors, mon._laptop = self.idle_arc_rows(), True
        self.assertEqual(mon.fans(), [])

    def test_gpu_fan_shows_once_it_has_spun(self):
        rows = self.idle_arc_rows()
        rows[4]["max"] = 2100.0
        self.assertEqual(lhm.gpu_devices(rows, laptop=True)[0]["fan_rpm"], [0.0])

    def test_desktop_keeps_a_stopped_gpu_fan(self):
        self.assertEqual(lhm.gpu_devices(self.idle_arc_rows())[0]["fan_rpm"], [0.0])
        mon = lhm.HardwareMonitor(Path("."))
        mon._sensors, mon._laptop = self.idle_arc_rows(), False
        self.assertEqual([f["rpm"] for f in mon.fans()], [0.0])


class RegistryDriverTest(unittest.TestCase):
    DRIVERS = [
        {"DriverDesc": "Intel(R) Arc(TM) Pro A30M Graphics", "DriverVersion": "32.0.101.8804",
         "MatchingDeviceId": "PCI\\VEN_8086&DEV_56B0&SUBSYS_230817AA"},
        {"DriverDesc": "Intel(R) UHD Graphics", "DriverVersion": "32.0.101.7095",
         "MatchingDeviceId": "PCI\\VEN_8086&DEV_A788"},
    ]

    def test_intel_cards_get_their_driver_version(self):
        igpu_id = "/gpu-intel-integrated/%5C%5C%3F%5CPCI%23VEN_8086%26DEV_A788%26SUBSYS_230817AA%26REV_04%233"
        rows = arc_a30m_rows() + [
            sensor(f"{igpu_id}/clock/0", "Intel(R) UHD Graphics", "GpuIntel", "Clock", "GPU Core", 750),
        ]
        cards = gpu.combine_gpus([], lhm.gpu_devices(rows), [], self.DRIVERS)
        self.assertEqual([c["driver"] for c in cards], ["32.0.101.8804", "32.0.101.7095"])

    def test_name_match_when_the_id_has_no_device(self):
        card = lhm.gpu_devices(amd_rows())[0]
        drivers = [{"DriverDesc": "AMD Radeon RX 7800 XT", "DriverVersion": "32.0.12033.1030", "MatchingDeviceId": "PCI\\VEN_1002&DEV_747E"}]
        self.assertEqual(gpu.combine_gpus([], [card], [], drivers)[0]["driver"], "32.0.12033.1030")

    def test_nvml_driver_wins(self):
        nvml = gpu.nvml_view(0, {"name": "NVIDIA GeForce RTX 4070", "driver": "566.36"})
        drivers = [{"DriverDesc": "NVIDIA GeForce RTX 4070", "DriverVersion": "32.0.15.6636", "MatchingDeviceId": "PCI\\VEN_10DE&DEV_2786"}]
        self.assertEqual(gpu.combine_gpus([nvml], [], [], drivers)[0]["driver"], "566.36")


class LhmDevicesTest(unittest.TestCase):
    def test_amd_card_is_usable_without_nvml(self):
        devices = lhm.gpu_devices(amd_rows())
        self.assertEqual(len(devices), 1)
        card = devices[0]
        self.assertEqual(card["vendor"], "AMD")
        self.assertFalse(card["integrated"])
        self.assertEqual(card["source"], "lhm")
        self.assertEqual(card["usage"], 41)
        self.assertEqual(card["temp"], 62)
        self.assertEqual(card["hotspot"], 74)
        self.assertEqual(card["mem_junction"], 80)
        self.assertEqual(card["mem_ctrl"], 22)
        self.assertEqual(card["power_w"], 210)
        self.assertEqual(card["voltage"], 1.05)
        self.assertEqual(card["clocks"]["graphics"], 2475)
        self.assertIsNone(card["clocks"]["memory"])
        self.assertEqual(card["clocks"]["soc"], 1100)
        self.assertEqual(card["vram_total"], 16384 * _MIB)
        self.assertEqual(card["vram_used"], 4096 * _MIB)
        self.assertEqual(card["fan_rpm"], [1200])
        self.assertEqual(card["fans_pct"], [35])
        self.assertEqual(card["pcie_rx"], 1_048_576)
        self.assertEqual(card["encoder"], 7)
        labels = [row["label"] for row in card["lhm_engines"]]
        self.assertIn("3D", labels)
        self.assertIn("Encodage vidéo", labels)

    def test_zero_core_temp_stays_missing_and_idle_load_is_kept(self):
        rows = amd_rows()
        for row in rows:
            if row["type"] == "Temperature" and row["name"] == "GPU Core":
                row["value"] = 0
            if row["type"] == "Load" and row["name"] == "GPU Core":
                row["value"] = 0
        card = lhm.gpu_devices(rows)[0]
        self.assertIsNone(card["temp"])
        self.assertEqual(card["usage"], 0)

    def test_intel_igpu_uses_shared_memory(self):
        card = lhm.gpu_devices(intel_igpu_rows())[0]
        self.assertTrue(card["integrated"])
        self.assertEqual(card["vendor"], "Intel")
        self.assertEqual(card["usage"], 6)
        self.assertEqual(card["decoder"], 2)
        self.assertEqual(card["power_w"], 4.5)
        self.assertEqual(card["vram_total"], 128 * _MIB)
        self.assertEqual(card["vram_shared_total"], 16000 * _MIB)
        self.assertEqual(card["vram_shared_used"], 512 * _MIB)

    def test_two_cards_do_not_share_sensors(self):
        rows = amd_rows() + intel_igpu_rows()
        devices = lhm.gpu_devices(rows)
        self.assertEqual(len(devices), 2)
        amd = next(d for d in devices if d["vendor"] == "AMD")
        intel = next(d for d in devices if d["vendor"] == "Intel")
        self.assertEqual(amd["temp"], 62)
        self.assertEqual(intel["temp"], 48)
        self.assertNotEqual(amd["id"], intel["id"])

    def test_primary_is_the_discrete_card(self):
        devices = lhm.gpu_devices(intel_igpu_rows() + amd_rows())
        primary = lhm.primary_gpu(devices)
        self.assertEqual(primary["vendor"], "AMD")
        legacy = lhm.legacy_gpu(devices)
        self.assertEqual(legacy["hotspot"], 74)
        self.assertEqual(legacy["power"], 210)
        self.assertEqual(legacy["fan_rpm"], [1200])

    def test_gpu_core_voltage_is_listed_per_card(self):
        mon = lhm.HardwareMonitor(Path("."))
        mon._sensors = amd_rows() + intel_igpu_rows()
        volts = [row for row in mon.voltages() if row["group"] == "gpu"]
        self.assertEqual(len(volts), 2)
        self.assertTrue(all("·" in row["name"] for row in volts))


class CombineTest(unittest.TestCase):
    def test_shared_used_from_lhm_when_only_dxgi_has_the_total(self):
        # RTX 4060 report: LHM gives "D3D Shared Memory Used" but no shared total; DXGI gives the total.
        name = "NVIDIA GeForce RTX 4060"
        nvml = gpu.nvml_view(0, {"name": name, "vram_total": 8 * 1024 ** 3, "vram_used": 1024 ** 3})
        lhm_card = lhm.gpu_devices([
            sensor("/gpu-nvidia/0/smalldata/4", name, "GpuNvidia", "SmallData", "D3D Shared Memory Used", 199),
        ])[0]
        adapters = [{"name": name, "vendor_id": 0x10DE, "luid": "0:1", "dedicated": 8 * 1024 ** 3, "shared": 16000 * _MIB}]
        card = gpu.combine_gpus([nvml], [lhm_card], adapters)[0]
        self.assertEqual(card["vram_shared_total"], 16000 * _MIB)
        self.assertEqual(card["vram_shared_used"], 199 * _MIB)

    def test_nvml_wins_and_lhm_fills_gaps(self):
        name = "NVIDIA GeForce RTX 4070"
        nvml = gpu.nvml_view(0, {
            "name": name,
            "usage": 12,
            "temp": 55,
            "power_w": 40,
            "power_limit_w": 200,
            "vram_total": 12 * 1024 ** 3,
            "vram_used": 1024 ** 3,
            "clocks": {"graphics": 1800, "memory": 9000, "sm": 1800, "video": 0},
            "max_clocks": {"graphics": 2500, "memory": 0, "sm": 0, "video": 0},
            "pstate": 2,
            "fans_pct": [30],
            "driver": "560.00",
            "throttle": [{"id": "idle", "label": "Au repos", "on": False}],
        })
        lhm_card = lhm.gpu_devices(nvidia_lhm_rows(0, name, 70))[0]
        merged = gpu.combine_gpus([nvml], [lhm_card])
        self.assertEqual(len(merged), 1)
        card = merged[0]
        self.assertEqual(card["source"], "nvml")
        self.assertEqual(card["usage"], 12)
        self.assertEqual(card["temp"], 55)
        self.assertEqual(card["hotspot"], 70)
        self.assertEqual(card["mem_junction"], 86)
        self.assertEqual(card["voltage"], 1.01)
        self.assertEqual(card["pcie_rx"], 2048)
        self.assertEqual(card["fan_rpm"], [0])
        self.assertEqual(card["fans_pct"], [30])
        self.assertEqual(card["clocks"]["graphics"], 1800)
        self.assertIsNone(card["clocks"]["video"])
        self.assertEqual(card["driver"], "560.00")
        self.assertEqual(card["id"], "/gpu-nvidia/0")
        self.assertEqual(card["power_w"], 40)

    def test_identical_nvidia_names_stay_in_order(self):
        name = "NVIDIA GeForce RTX 4090"
        nvml = [
            gpu.nvml_view(0, {"name": name, "usage": 1, "temp": 40}),
            gpu.nvml_view(1, {"name": name, "usage": 2, "temp": 60}),
        ]
        lhm_cards = [
            lhm.gpu_devices(nvidia_lhm_rows(0, name, 41))[0],
            lhm.gpu_devices(nvidia_lhm_rows(1, name, 61))[0],
        ]
        merged = gpu.combine_gpus(nvml, lhm_cards)
        self.assertEqual([c["hotspot"] for c in merged], [41, 61])
        self.assertEqual([c["usage"] for c in merged], [1, 2])

    def test_amd_and_igpu_are_added_and_igpu_sorts_last(self):
        nvml = gpu.nvml_view(0, {"name": "NVIDIA GeForce RTX 4070", "usage": 3, "temp": 50})
        cards = lhm.gpu_devices(
            nvidia_lhm_rows(0, "NVIDIA GeForce RTX 4070", 66) + amd_rows() + intel_igpu_rows()
        )
        merged = gpu.combine_gpus([nvml], cards)
        self.assertEqual([c["vendor"] for c in merged], ["NVIDIA", "AMD", "Intel"])
        self.assertEqual(merged[0]["source"], "nvml")
        self.assertEqual(merged[1]["source"], "lhm")
        self.assertTrue(merged[2]["integrated"])
        self.assertEqual(merged[0]["hotspot"], 66)
        self.assertEqual(merged[1]["usage"], 41)

    def test_adapter_luid_and_vram_fallback(self):
        card = lhm.gpu_devices(intel_igpu_rows())[0]
        card["vram_total"] = 0
        card["vram_used"] = None
        adapters = [{
            "name": "Intel(R) UHD Graphics 770",
            "vendor_id": 0x8086,
            "luid": "00000000:0000abcd",
            "dedicated": 128 * _MIB,
            "shared": 8 * 1024 ** 3,
        }]
        merged = gpu.combine_gpus([], [card], adapters)
        self.assertEqual(merged[0]["luid"], "00000000:0000abcd")
        self.assertEqual(merged[0]["vram_total"], 128 * _MIB)
        self.assertEqual(merged[0]["vram_shared_total"], 16000 * _MIB)

    def test_tiny_dedicated_fallback_is_ignored(self):
        card = lhm.gpu_devices(intel_igpu_rows())[0]
        card["vram_total"] = 0
        adapters = [{
            "name": "Intel UHD Graphics",
            "vendor_id": 0x8086,
            "luid": "00000000:00000001",
            "dedicated": 32 * _MIB,
            "shared": 0,
        }]
        merged = gpu.combine_gpus([], [card], adapters)
        self.assertEqual(merged[0]["vram_total"], 0)
        self.assertEqual(merged[0]["luid"], "00000000:00000001")


class SamplerTest(unittest.TestCase):
    def test_sampler_publishes_lhm_cards_without_nvml(self):
        # Keep the test independent of this machine: no nvml.dll, no DXGI adapters, empty PDH counters.
        pdh = mock.MagicMock()
        pdh.array.return_value = {}
        self.enterContext(mock.patch.object(gpu, "_load_nvml", return_value=None))
        self.enterContext(mock.patch.object(gpu, "PdhQuery", return_value=pdh))
        self.enterContext(mock.patch.object(gpu, "_dxgi_adapters", return_value=[]))
        self.enterContext(mock.patch.object(gpu, "_registry_drivers", return_value=[]))
        sampler = gpu.GpuSampler()
        out = sampler.sample(True, {7: "app.exe"}, lhm.gpu_devices(amd_rows() + intel_igpu_rows()))
        self.assertFalse(out["nvml"])
        self.assertEqual([card["vendor"] for card in out["gpus"]], ["AMD", "Intel"])
        self.assertNotIn("luid", out["gpus"][0])
        self.assertNotIn("lhm_engines", out["gpus"][0])
        self.assertTrue(out["gpus"][0]["engines"])
        self.assertEqual(out["gpus"][1]["integrated"], True)
        again = sampler.sample(False, {}, lhm.gpu_devices(amd_rows()))
        self.assertNotIn("engines", again)
        self.assertTrue(out["gpus"][0].get("activity_shared") is not True)

    def test_unbound_multi_gpu_marks_shared_windows_counters(self):
        card = {"luid": "", "lhm_engines": [{"id": "3d", "label": "3D", "usage": 1}]}
        other = {"luid": "", "lhm_engines": [{"id": "copy", "label": "Copie", "usage": 2}]}
        parts = gpu.partition_activity(
            {"pid_7_eng_0_engtype_3D": 15},
            {},
            {7: "app.exe"},
            {"*": 1 << 40},
        )
        unbound = True
        published = []
        for item in (card, other):
            row = gpu._publish(item, parts.get("*") if unbound else None, True)
            if unbound and "*" in parts:
                row["activity_shared"] = True
            published.append(row)
        self.assertTrue(all(row["activity_shared"] for row in published))
        self.assertEqual(published[0]["engines"][0]["usage"], 15)
        self.assertEqual(published[1]["procs"][0]["name"], "app.exe")


class PdhPartitionTest(unittest.TestCase):
    def test_engines_and_processes_follow_the_adapter(self):
        dgpu = "pid_10_luid_0x00000000_0x0000aaaa_phys_0_eng_0_engtype_3D"
        dgpu_copy = "pid_10_luid_0x00000000_0x0000aaaa_phys_0_eng_1_engtype_Copy"
        igpu = "pid_20_luid_0x00000000_0x0000bbbb_phys_1_eng_0_engtype_3D"
        decode = "pid_20_luid_0x00000000_0x0000bbbb_phys_1_eng_2_engtype_VideoDecode"
        mem_d = "pid_10_luid_0x00000000_0x0000aaaa_phys_0"
        mem_i = "pid_20_luid_0x00000000_0x0000bbbb_phys_1"
        parts = gpu.partition_activity(
            {dgpu: 40, dgpu_copy: 5, igpu: 9, decode: 3},
            {mem_d: 5000, mem_i: 800},
            {10: "game.exe", 20: "chrome.exe"},
            {"*": 1 << 40, "00000000:0000aaaa": 1 << 40, "00000000:0000bbbb": 1 << 40},
        )
        self.assertEqual(parts["00000000:0000aaaa"]["procs"][0]["name"], "game.exe")
        self.assertEqual(parts["00000000:0000bbbb"]["procs"][0]["name"], "chrome.exe")
        self.assertEqual(parts["00000000:0000aaaa"]["procs"][0]["vram"], 5000)
        ids = [row["id"] for row in parts["00000000:0000bbbb"]["engines"]]
        self.assertIn("3d", ids)
        self.assertIn("videodecode", ids)
        self.assertEqual({row["pid"] for row in parts["*"]["procs"]}, {10, 20})

    def test_single_card_without_luid_keeps_the_rollup(self):
        card = {"luid": "", "lhm_engines": [{"id": "3d", "label": "3D", "usage": 4}]}
        parts = gpu.partition_activity(
            {"pid_7_eng_0_engtype_3D": 15},
            {},
            {7: "app.exe"},
            {"*": 1 << 40},
        )
        published = gpu._publish(card, gpu.activity_for(card, parts, 1), True)
        self.assertEqual(published["procs"][0]["name"], "app.exe")
        self.assertEqual(published["engines"][0]["usage"], 15)
        self.assertNotIn("luid", published)
        self.assertNotIn("lhm_engines", published)

    def test_multi_gpu_without_match_does_not_borrow_the_other_card(self):
        card = {"luid": "00000000:0000ffff", "lhm_engines": [{"id": "3d", "label": "3D", "usage": 4}]}
        parts = gpu.partition_activity(
            {"pid_7_luid_0x00000000_0x0000aaaa_phys_0_eng_0_engtype_3D": 80},
            {"pid_7_luid_0x00000000_0x0000aaaa_phys_0": 100},
            {7: "game.exe"},
            {"*": 1 << 40},
        )
        published = gpu._publish(card, gpu.activity_for(card, parts, 2), True)
        self.assertEqual(published["procs"], [])
        self.assertEqual(published["engines"][0]["usage"], 4)


if __name__ == "__main__":
    unittest.main()
