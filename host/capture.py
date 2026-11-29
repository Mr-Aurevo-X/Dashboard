# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Npcap packet capture (wpcap.dll via ctypes) aggregated into per-flow byte counters."""
from __future__ import annotations

import ctypes
import os
import sys
import threading
import time
from ctypes import wintypes
from pathlib import Path

_SNAPLEN = 96
_TIMEOUT_MS = 200
_DLT_EN10MB = 1
_DLT_RAW = (12, 14, 101)
_PROTO_TCP = 6
_PROTO_UDP = 17
_PCAP_ERROR_BREAK = -2
_ETH_IPV4 = 0x0800
_ETH_IPV6 = 0x86DD
_ETH_VLAN = (0x8100, 0x88A8)
# IPv6 extension headers whose payload length is in 8-octet units (RFC 8200 and the mobility/HIP/Shim6 headers).
_IPV6_EXT = frozenset({0, 43, 60, 135, 139, 140})
_IPV6_FRAGMENT = 44
_IPV6_AH = 51
_IPV6_STOP = frozenset({50, 59})  # ESP (encrypted), No Next Header
FLOW_IDLE_S = 60.0


class _PcapPkthdr(ctypes.Structure):
    _fields_ = [("tv_sec", ctypes.c_long), ("tv_usec", ctypes.c_long), ("caplen", ctypes.c_uint32), ("len", ctypes.c_uint32)]


def _load_wpcap():
    if sys.platform != "win32":
        return None
    npcap_dir = Path(os.environ.get("WINDIR", r"C:\Windows")) / "System32" / "Npcap"
    try:
        if npcap_dir.is_dir():
            os.add_dll_directory(str(npcap_dir))
        lib = ctypes.CDLL(str(npcap_dir / "wpcap.dll")) if (npcap_dir / "wpcap.dll").is_file() else ctypes.CDLL("wpcap.dll")
    except OSError:
        return None
    lib.pcap_open_live.argtypes = [ctypes.c_char_p, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_char_p]
    lib.pcap_open_live.restype = ctypes.c_void_p
    lib.pcap_next_ex.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.POINTER(_PcapPkthdr)), ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte))]
    lib.pcap_next_ex.restype = ctypes.c_int
    lib.pcap_datalink.argtypes = [ctypes.c_void_p]
    lib.pcap_datalink.restype = ctypes.c_int
    lib.pcap_close.argtypes = [ctypes.c_void_p]
    lib.pcap_breakloop.argtypes = [ctypes.c_void_p]
    return lib


_wpcap = _load_wpcap()


def npcap_available() -> bool:
    return _wpcap is not None


class _DeviceCapture(threading.Thread):
    def __init__(self, guid: str, local_ips: set[bytes], sink: "FlowTable") -> None:
        super().__init__(name=f"npcap-{guid}", daemon=True)
        self.guid = guid
        self.local_ips = local_ips
        self._sink = sink
        self._stop = threading.Event()
        self._handle_lock = threading.Lock()
        self._handle = None
        self.error = ""
        self.packets = 0

    def stop(self) -> None:
        self._stop.set()
        lib = _wpcap
        with self._handle_lock:
            handle = self._handle
            if handle and lib is not None:
                try:
                    lib.pcap_breakloop(handle)
                except (AttributeError, OSError):
                    pass

    def run(self) -> None:
        if _wpcap is None:
            return
        errbuf = ctypes.create_string_buffer(512)
        dev = f"\\Device\\NPF_{self.guid}".encode()
        handle = _wpcap.pcap_open_live(dev, _SNAPLEN, 0, _TIMEOUT_MS, errbuf)
        if not handle:
            self.error = errbuf.value.decode("utf-8", "replace") or "pcap_open_live failed"
            return
        with self._handle_lock:
            if self._stop.is_set():
                _wpcap.pcap_close(handle)
                return
            self._handle = handle
        try:
            link = _wpcap.pcap_datalink(handle)
            hdr = ctypes.POINTER(_PcapPkthdr)()
            data = ctypes.POINTER(ctypes.c_ubyte)()
            add = self._sink.add
            while not self._stop.is_set():
                rc = _wpcap.pcap_next_ex(handle, ctypes.byref(hdr), ctypes.byref(data))
                if rc == 0:
                    continue
                if rc == _PCAP_ERROR_BREAK:
                    break
                if rc < 0:
                    self.error = f"pcap_next_ex={rc}"
                    break
                h = hdr.contents
                pkt = ctypes.string_at(data, h.caplen)
                self.packets += 1
                flow = _parse(pkt, link, self.local_ips)
                if flow is not None:
                    add(flow[0], flow[1], int(h.len))
        finally:
            with self._handle_lock:
                self._handle = None
            _wpcap.pcap_close(handle)


def _ipv6_transport(pkt: bytes, off: int) -> tuple[int, int] | None:
    """Walk IPv6 extension headers and return (tcp/udp, header offset), or None."""
    if len(pkt) < off + 40:
        return None
    proto = pkt[off + 6]
    pos = off + 40
    # One extra step so a full chain of extension headers can still land on TCP/UDP.
    for _ in range(9):
        if proto in (_PROTO_TCP, _PROTO_UDP):
            return proto, pos
        if proto in _IPV6_STOP or len(pkt) < pos + 2:
            return None
        if proto == _IPV6_FRAGMENT:
            if len(pkt) < pos + 8:
                return None
            # Non-first fragments do not contain the transport header.
            if ((pkt[pos + 2] << 8) | pkt[pos + 3]) >> 3:
                return None
            proto = pkt[pos]
            pos += 8
            continue
        if proto == _IPV6_AH:
            hdr = (pkt[pos + 1] + 2) * 4
        elif proto in _IPV6_EXT:
            hdr = (pkt[pos + 1] + 1) * 8
        else:
            return None
        if hdr < 8 or len(pkt) < pos + hdr:
            return None
        proto = pkt[pos]
        pos += hdr
    return None


def _parse(pkt: bytes, link: int, local_ips: set[bytes]):
    """Return ((proto, local_port, remote_ip, remote_port), outgoing) or None."""
    if link == _DLT_EN10MB:
        if len(pkt) < 14:
            return None
        eth = (pkt[12] << 8) | pkt[13]
        off = 14
        while eth in _ETH_VLAN and len(pkt) >= off + 4:
            eth = (pkt[off + 2] << 8) | pkt[off + 3]
            off += 4
    elif link in _DLT_RAW:
        off = 0
        eth = _ETH_IPV4 if pkt and pkt[0] >> 4 == 4 else _ETH_IPV6
    else:
        return None
    if eth == _ETH_IPV4:
        if len(pkt) < off + 20:
            return None
        ihl = (pkt[off] & 0x0F) * 4
        proto = pkt[off + 9]
        src, dst = pkt[off + 12 : off + 16], pkt[off + 16 : off + 20]
        t = off + ihl
    elif eth == _ETH_IPV6:
        found = _ipv6_transport(pkt, off)
        if found is None:
            return None
        proto, t = found
        src, dst = pkt[off + 8 : off + 24], pkt[off + 24 : off + 40]
    else:
        return None
    if proto not in (_PROTO_TCP, _PROTO_UDP) or len(pkt) < t + 4:
        return None
    sport = (pkt[t] << 8) | pkt[t + 1]
    dport = (pkt[t + 2] << 8) | pkt[t + 3]
    if src in local_ips:
        return (proto, sport, dst, dport), True
    if dst in local_ips:
        return (proto, dport, src, sport), False
    return None


class FlowTable:
    """Cumulative bytes per flow key (proto, local_port, remote_ip, remote_port): [rx, tx, last_seen]."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._flows: dict[tuple, list] = {}

    def add(self, key: tuple, outgoing: bool, size: int) -> None:
        now = time.monotonic()
        with self._lock:
            f = self._flows.get(key)
            if f is None:
                f = self._flows[key] = [0, 0, now]
            f[1 if outgoing else 0] += size
            f[2] = now

    def snapshot(self) -> dict[tuple, tuple[int, int, float]]:
        now = time.monotonic()
        with self._lock:
            for key in [k for k, f in self._flows.items() if now - f[2] > FLOW_IDLE_S]:
                del self._flows[key]
            return {k: (f[0], f[1], f[2]) for k, f in self._flows.items()}


class CaptureManager:
    """One capture thread per connected adapter. Idle until the Connections tab asks for it."""

    def __init__(self) -> None:
        self.flows = FlowTable()
        self._threads: dict[str, _DeviceCapture] = {}
        self._lock = threading.Lock()
        self._enabled = False

    @property
    def enabled(self) -> bool:
        with self._lock:
            return self._enabled

    def set_enabled(self, on: bool) -> None:
        """Start is deferred to sync(); disabling stops every device thread."""
        if on:
            with self._lock:
                self._enabled = True
            return
        with self._lock:
            self._enabled = False
            threads = list(self._threads.values())
            self._threads.clear()
        for thread in threads:
            thread.stop()

    def stop(self) -> None:
        self.set_enabled(False)

    def sync(self, adapters: dict[str, set[bytes]]) -> None:
        """adapters: GUID '{...}' -> local IPs (packed). No-op until set_enabled(True)."""
        if _wpcap is None:
            return
        with self._lock:
            if not self._enabled:
                return
            for guid in list(self._threads):
                t = self._threads[guid]
                if guid not in adapters or not t.is_alive():
                    t.stop()
                    del self._threads[guid]
            for guid, ips in adapters.items():
                t = self._threads.get(guid)
                if t is None:
                    t = _DeviceCapture(guid, set(ips), self.flows)
                    self._threads[guid] = t
                    t.start()
                else:
                    t.local_ips = set(ips)

    def status(self) -> dict:
        with self._lock:
            threads = list(self._threads.values())
        errors = [t.error for t in threads if t.error]
        return {
            "available": _wpcap is not None,
            "devices": len(threads),
            "packets": sum(t.packets for t in threads),
            "error": "; ".join(errors),
        }
