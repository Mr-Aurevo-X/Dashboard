# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""TCP/UDP endpoint tables with owning PID (GetExtendedTcpTable / GetExtendedUdpTable) + process names."""
from __future__ import annotations

import ctypes
import os
import socket
import struct
import sys
import threading
import time
from ctypes import wintypes

_AF_INET = 2
_AF_INET6 = 23
_TCP_TABLE_OWNER_PID_ALL = 5
_UDP_TABLE_OWNER_PID = 1
_ERROR_INSUFFICIENT_BUFFER = 122
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_PROC_TTL_S = 30.0

TCP_STATES = {
    1: "CLOSED", 2: "LISTEN", 3: "SYN_SENT", 4: "SYN_RCVD", 5: "ESTABLISHED", 6: "FIN_WAIT1",
    7: "FIN_WAIT2", 8: "CLOSE_WAIT", 9: "CLOSING", 10: "LAST_ACK", 11: "TIME_WAIT", 12: "DELETE_TCB",
}

_iphlp = ctypes.WinDLL("iphlpapi") if sys.platform == "win32" else None
_k32 = ctypes.WinDLL("kernel32", use_last_error=True) if sys.platform == "win32" else None
if _iphlp is not None:
    for fn in (_iphlp.GetExtendedTcpTable, _iphlp.GetExtendedUdpTable):
        fn.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.DWORD), wintypes.BOOL, wintypes.ULONG, ctypes.c_int, wintypes.ULONG]
        fn.restype = wintypes.DWORD
    _k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    _k32.OpenProcess.restype = wintypes.HANDLE
    _k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    _k32.QueryFullProcessImageNameW.restype = wintypes.BOOL
    _k32.CloseHandle.argtypes = [wintypes.HANDLE]
    _iphlp.SetTcpEntry.argtypes = [ctypes.c_void_p]
    _iphlp.SetTcpEntry.restype = wintypes.DWORD

_MIB_TCP_STATE_DELETE_TCB = 12
CLOSABLE_STATES = frozenset({"ESTABLISHED", "SYN_SENT", "SYN_RCVD", "CLOSE_WAIT", "FIN_WAIT1", "FIN_WAIT2"})


def _fetch(fn, family: int, table_class: int) -> bytes:
    size = wintypes.DWORD(0)
    fn(None, ctypes.byref(size), False, family, table_class, 0)
    for _ in range(4):
        buf = ctypes.create_string_buffer(size.value + 4096)
        size = wintypes.DWORD(len(buf))
        rc = fn(buf, ctypes.byref(size), False, family, table_class, 0)
        if rc == 0:
            return buf.raw[: size.value]
        if rc != _ERROR_INSUFFICIENT_BUFFER:
            return b""
    return b""


def _port(dword_bytes: bytes) -> int:
    return struct.unpack_from(">H", dword_bytes, 0)[0]


def tcp_rows() -> list[dict]:
    """Rows: proto, local_ip, local_port, remote_ip, remote_port, state, pid (IPs as packed bytes)."""
    if _iphlp is None:
        return []
    out: list[dict] = []
    raw = _fetch(_iphlp.GetExtendedTcpTable, _AF_INET, _TCP_TABLE_OWNER_PID_ALL)
    if raw:
        count = struct.unpack_from("<I", raw, 0)[0]
        for i in range(count):
            off = 4 + i * 24
            state, = struct.unpack_from("<I", raw, off)
            out.append({
                "proto": "tcp", "state": TCP_STATES.get(state, str(state)),
                "local_ip": raw[off + 4 : off + 8], "local_port": _port(raw[off + 8 : off + 12]),
                "remote_ip": raw[off + 12 : off + 16], "remote_port": _port(raw[off + 16 : off + 20]),
                "pid": struct.unpack_from("<I", raw, off + 20)[0],
            })
    raw = _fetch(_iphlp.GetExtendedTcpTable, _AF_INET6, _TCP_TABLE_OWNER_PID_ALL)
    if raw:
        count = struct.unpack_from("<I", raw, 0)[0]
        for i in range(count):
            off = 4 + i * 56
            state, pid = struct.unpack_from("<II", raw, off + 48)
            out.append({
                "proto": "tcp", "state": TCP_STATES.get(state, str(state)),
                "local_ip": raw[off : off + 16], "local_port": _port(raw[off + 20 : off + 24]),
                "remote_ip": raw[off + 24 : off + 40], "remote_port": _port(raw[off + 44 : off + 48]),
                "pid": pid,
            })
    return out


def close_tcp(local_port: int, remote_ip: bytes, remote_port: int) -> int:
    """Reset a live IPv4 TCP connection (admin). Returns 0 on success, a Win32 error code otherwise."""
    if _iphlp is None:
        return 50
    match = next(
        (r for r in tcp_rows()
         if len(r["remote_ip"]) == 4 and r["local_port"] == local_port
         and r["remote_ip"] == remote_ip and r["remote_port"] == remote_port and r["state"] in CLOSABLE_STATES),
        None,
    )
    if match is None:
        return 1168
    row = (
        struct.pack("<I", _MIB_TCP_STATE_DELETE_TCB)
        + match["local_ip"] + struct.pack(">H2x", local_port)
        + remote_ip + struct.pack(">H2x", remote_port)
    )
    buf = ctypes.create_string_buffer(row, len(row))
    return int(_iphlp.SetTcpEntry(buf))


def udp_ports() -> dict[int, int]:
    """Local UDP port -> owning PID (IPv4 + IPv6)."""
    if _iphlp is None:
        return {}
    out: dict[int, int] = {}
    raw = _fetch(_iphlp.GetExtendedUdpTable, _AF_INET, _UDP_TABLE_OWNER_PID)
    if raw:
        for i in range(struct.unpack_from("<I", raw, 0)[0]):
            off = 4 + i * 12
            out[_port(raw[off + 4 : off + 8])] = struct.unpack_from("<I", raw, off + 8)[0]
    raw = _fetch(_iphlp.GetExtendedUdpTable, _AF_INET6, _UDP_TABLE_OWNER_PID)
    if raw:
        for i in range(struct.unpack_from("<I", raw, 0)[0]):
            off = 4 + i * 28
            out.setdefault(_port(raw[off + 20 : off + 24]), struct.unpack_from("<I", raw, off + 24)[0])
    return out


class ProcessNames:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: dict[int, tuple[float, str]] = {}

    def name(self, pid: int) -> str:
        if pid == 0:
            return "Idle"
        if pid == 4:
            return "System"
        now = time.monotonic()
        with self._lock:
            hit = self._cache.get(pid)
            if hit and now - hit[0] < _PROC_TTL_S:
                return hit[1]
        value = self._query(pid)
        with self._lock:
            self._cache[pid] = (now, value)
        return value

    @staticmethod
    def _query(pid: int) -> str:
        if _k32 is None:
            return f"pid {pid}"
        handle = _k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return f"pid {pid}"
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = wintypes.DWORD(len(buf))
            if _k32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.basename(buf.value) or f"pid {pid}"
            return f"pid {pid}"
        finally:
            _k32.CloseHandle(handle)


def ip_text(packed: bytes) -> str:
    if len(packed) == 4:
        return socket.inet_ntop(socket.AF_INET, packed)
    if packed[:12] == b"\0" * 10 + b"\xff\xff":
        return socket.inet_ntop(socket.AF_INET, packed[12:])
    return socket.inet_ntop(socket.AF_INET6, packed)


if __name__ == "__main__":
    names = ProcessNames()
    rows = [r for r in tcp_rows() if r["state"] == "ESTABLISHED"]
    print(len(rows), "established;", len(udp_ports()), "udp ports")
    for r in rows[:8]:
        print(names.name(r["pid"]), ip_text(r["remote_ip"]), r["remote_port"])
