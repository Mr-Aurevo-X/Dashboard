# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Network adapters + live throughput via iphlpapi (GetIfTable2 / GetUnicastIpAddressTable)."""
from __future__ import annotations

import ctypes
import socket
import sys
import threading
import time
from ctypes import wintypes

_IF_TYPE = {6: "ethernet", 71: "wifi", 243: "mobile", 244: "mobile"}
_IF_TYPE_LOOPBACK = 24
_IF_TYPE_TUNNEL = 131
_OPER_UP = 1
_FLAG_HARDWARE = 0x01
_FLAG_FILTER = 0x02
_FLAG_CONNECTOR = 0x04
_LINK_UNKNOWN = 0xFFFFFFFFFFFFFFFF
_AF_INET = 2
_AF_INET6 = 23
_IP_TTL_S = 10.0


class _GUID(ctypes.Structure):
    _fields_ = [("d1", wintypes.DWORD), ("d2", wintypes.WORD), ("d3", wintypes.WORD), ("d4", ctypes.c_ubyte * 8)]


class _MIB_IF_ROW2(ctypes.Structure):
    _fields_ = [
        ("InterfaceLuid", ctypes.c_uint64),
        ("InterfaceIndex", wintypes.ULONG),
        ("InterfaceGuid", _GUID),
        ("Alias", ctypes.c_wchar * 257),
        ("Description", ctypes.c_wchar * 257),
        ("PhysicalAddressLength", wintypes.ULONG),
        ("PhysicalAddress", ctypes.c_ubyte * 32),
        ("PermanentPhysicalAddress", ctypes.c_ubyte * 32),
        ("Mtu", wintypes.ULONG),
        ("Type", wintypes.ULONG),
        ("TunnelType", ctypes.c_int),
        ("MediaType", ctypes.c_int),
        ("PhysicalMediumType", ctypes.c_int),
        ("AccessType", ctypes.c_int),
        ("DirectionType", ctypes.c_int),
        ("Flags", ctypes.c_ubyte),
        ("OperStatus", ctypes.c_int),
        ("AdminStatus", ctypes.c_int),
        ("MediaConnectState", ctypes.c_int),
        ("NetworkGuid", _GUID),
        ("ConnectionType", ctypes.c_int),
        ("TransmitLinkSpeed", ctypes.c_uint64),
        ("ReceiveLinkSpeed", ctypes.c_uint64),
        ("InOctets", ctypes.c_uint64),
        ("InUcastPkts", ctypes.c_uint64),
        ("InNUcastPkts", ctypes.c_uint64),
        ("InDiscards", ctypes.c_uint64),
        ("InErrors", ctypes.c_uint64),
        ("InUnknownProtos", ctypes.c_uint64),
        ("InUcastOctets", ctypes.c_uint64),
        ("InMulticastOctets", ctypes.c_uint64),
        ("InBroadcastOctets", ctypes.c_uint64),
        ("OutOctets", ctypes.c_uint64),
        ("OutUcastPkts", ctypes.c_uint64),
        ("OutNUcastPkts", ctypes.c_uint64),
        ("OutDiscards", ctypes.c_uint64),
        ("OutErrors", ctypes.c_uint64),
        ("OutUcastOctets", ctypes.c_uint64),
        ("OutMulticastOctets", ctypes.c_uint64),
        ("OutBroadcastOctets", ctypes.c_uint64),
        ("OutQLen", ctypes.c_uint64),
    ]


assert ctypes.sizeof(_MIB_IF_ROW2) == 1352, ctypes.sizeof(_MIB_IF_ROW2)

_ROW_OFFSET = 8
_UNICAST_ROW_SIZE = 80

_iphlp = ctypes.WinDLL("iphlpapi") if sys.platform == "win32" else None
if _iphlp is not None:
    _iphlp.GetIfTable2.argtypes = [ctypes.POINTER(ctypes.c_void_p)]
    _iphlp.GetIfTable2.restype = wintypes.DWORD
    _iphlp.GetUnicastIpAddressTable.argtypes = [ctypes.c_ushort, ctypes.POINTER(ctypes.c_void_p)]
    _iphlp.GetUnicastIpAddressTable.restype = wintypes.DWORD
    _iphlp.FreeMibTable.argtypes = [ctypes.c_void_p]


def _if_rows() -> list[_MIB_IF_ROW2]:
    table = ctypes.c_void_p()
    if _iphlp.GetIfTable2(ctypes.byref(table)) != 0 or not table.value:
        return []
    try:
        count = ctypes.c_ulong.from_address(table.value).value
        array = (_MIB_IF_ROW2 * count).from_address(table.value + _ROW_OFFSET)
        return [_MIB_IF_ROW2.from_buffer_copy(row) for row in array]
    finally:
        _iphlp.FreeMibTable(table)


def _unicast_by_luid() -> dict[int, dict[str, list[str]]]:
    table = ctypes.c_void_p()
    if _iphlp.GetUnicastIpAddressTable(0, ctypes.byref(table)) != 0 or not table.value:
        return {}
    try:
        count = ctypes.c_ulong.from_address(table.value).value
        raw = ctypes.string_at(table.value + _ROW_OFFSET, count * _UNICAST_ROW_SIZE)
    finally:
        _iphlp.FreeMibTable(table)
    out: dict[int, dict[str, list[str]]] = {}
    for i in range(count):
        row = raw[i * _UNICAST_ROW_SIZE : (i + 1) * _UNICAST_ROW_SIZE]
        family = int.from_bytes(row[0:2], "little")
        luid = int.from_bytes(row[32:40], "little")
        slot = out.setdefault(luid, {"ipv4": [], "ipv6": []})
        if family == _AF_INET:
            slot["ipv4"].append(socket.inet_ntop(socket.AF_INET, row[4:8]))
        elif family == _AF_INET6:
            addr = socket.inet_ntop(socket.AF_INET6, row[8:24])
            if not addr.lower().startswith("fe80"):
                slot["ipv6"].append(addr)
    return out


def _mac(row: _MIB_IF_ROW2) -> str:
    n = min(int(row.PhysicalAddressLength), 32)
    return ":".join(f"{b:02X}" for b in row.PhysicalAddress[:n]) if n else ""


def _link_bps(row: _MIB_IF_ROW2) -> int:
    speeds = [s for s in (row.ReceiveLinkSpeed, row.TransmitLinkSpeed) if 0 < s < _LINK_UNKNOWN]
    return int(max(speeds)) if speeds else 0


def _is_physical(row: _MIB_IF_ROW2) -> bool:
    flags = int(row.Flags)
    return bool(flags & _FLAG_HARDWARE and flags & _FLAG_CONNECTOR and not flags & _FLAG_FILTER)


def _is_virtual_candidate(row: _MIB_IF_ROW2) -> bool:
    if int(row.Flags) & _FLAG_FILTER or row.Type in (_IF_TYPE_LOOPBACK, _IF_TYPE_TUNNEL):
        return False
    return row.OperStatus == _OPER_UP and (row.InOctets + row.OutOctets) > 0


class NetSampler:
    """Throughput per adapter = octet delta between two consecutive sample() calls."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._prev: dict[int, tuple[float, int, int]] = {}
        self._ips: tuple[float, dict] = (0.0, {})

    def _ip_map(self) -> dict:
        now = time.monotonic()
        if now - self._ips[0] > _IP_TTL_S:
            self._ips = (now, _unicast_by_luid())
        return self._ips[1]

    def sample(self, include_virtual: bool = False) -> list[dict]:
        if _iphlp is None:
            return []
        with self._lock:
            now = time.monotonic()
            ips = self._ip_map()
            seen: set[str] = set()
            out: list[dict] = []
            for row in _if_rows():
                physical = _is_physical(row)
                if not physical and not (include_virtual and _is_virtual_candidate(row)):
                    continue
                if row.Alias in seen:
                    continue
                seen.add(row.Alias)
                luid = int(row.InterfaceLuid)
                rx_total, tx_total = int(row.InOctets), int(row.OutOctets)
                rx_bps = tx_bps = 0.0
                prev = self._prev.get(luid)
                if prev and now > prev[0]:
                    dt = now - prev[0]
                    rx_bps = max(0, rx_total - prev[1]) / dt
                    tx_bps = max(0, tx_total - prev[2]) / dt
                self._prev[luid] = (now, rx_total, tx_total)
                addr = ips.get(luid, {})
                out.append(
                    {
                        "id": str(luid),
                        "name": row.Alias,
                        "description": row.Description,
                        "type": _IF_TYPE.get(int(row.Type), "other"),
                        "virtual": not physical,
                        "connected": row.OperStatus == _OPER_UP,
                        "link_bps": _link_bps(row),
                        "rx_bps": rx_bps,
                        "tx_bps": tx_bps,
                        "rx_total": rx_total,
                        "tx_total": tx_total,
                        "mac": _mac(row),
                        "ipv4": addr.get("ipv4", []),
                        "ipv6": addr.get("ipv6", [])[:2],
                    }
                )
            out.sort(key=lambda a: (not a["connected"], a["virtual"], a["name"].lower()))
            return out


if __name__ == "__main__":
    s = NetSampler()
    s.sample(True)
    time.sleep(1)
    for a in s.sample(True):
        print(a)
