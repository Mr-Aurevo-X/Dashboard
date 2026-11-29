# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Connection monitor: endpoint tables + Npcap flows + GeoLite2 + reverse DNS + IP blacklist."""
from __future__ import annotations

import ipaddress
import shutil
import socket
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

import capture
import conntable
import mmdb
import net
from services import service_for

_ADAPTER_TTL_S = 10.0
_MAX_ROWS = 400
_PROTO_NUM = {"tcp": 6, "udp": 17}
_PROTO_NAME = {6: "tcp", 17: "udp"}
_SKIP_STATES = {"LISTEN", "CLOSED", "DELETE_TCB"}
_CLOSED_STATES = {"TIME_WAIT", "CLOSED", "CLOSING", "LAST_ACK", "FIN_WAIT1", "FIN_WAIT2"}
_CLOSED_TTL_S = 60.0


def _guid_text(g) -> str:
    d4 = bytes(g.d4)
    return f"{{{g.d1:08X}-{g.d2:04X}-{g.d3:04X}-{d4[:2].hex().upper()}-{d4[2:].hex().upper()}}}"


def _packed(ip: str) -> bytes:
    return socket.inet_pton(socket.AF_INET6 if ":" in ip else socket.AF_INET, ip.split("%")[0])


@lru_cache(maxsize=8192)
def _ip_info(packed_ip: bytes) -> tuple[str, bool, bool]:
    """(text, is_local_or_private, is_loopback_or_unspecified)"""
    text = conntable.ip_text(packed_ip)
    addr = ipaddress.ip_address(text)
    return text, bool(addr.is_private or addr.is_link_local or addr.is_multicast), bool(addr.is_loopback or addr.is_unspecified)


class Blacklist:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._exact: set[str] = set()
        self._nets: list = []
        self.load()

    def load(self) -> None:
        exact: set[str] = set()
        nets: list = []
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8", errors="ignore").splitlines():
                item = line.split("#", 1)[0].strip()
                if not item:
                    continue
                try:
                    if "/" in item:
                        nets.append(ipaddress.ip_network(item, strict=False))
                    else:
                        exact.add(str(ipaddress.ip_address(item)))
                except ValueError:
                    continue
        with self._lock:
            self._exact, self._nets = exact, nets
        self.contains.cache_clear()

    @property
    def count(self) -> int:
        return len(self._exact) + len(self._nets)

    @lru_cache(maxsize=16384)
    def contains(self, ip: str) -> bool:
        with self._lock:
            if ip in self._exact:
                return True
            addr = ipaddress.ip_address(ip)
            return any(addr in n for n in self._nets if n.version == addr.version)

    def import_file(self, src: Path) -> int:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, self.path)
        self.load()
        return self.count

    def clear(self) -> None:
        if self.path.is_file():
            self.path.unlink()
        self.load()


class ReverseDns:
    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="rdns")
        self._cache: dict[str, str] = {}
        self._pending: set[str] = set()
        self._lock = threading.Lock()

    def get(self, ip: str) -> str:
        with self._lock:
            if ip in self._cache:
                return self._cache[ip]
            if ip not in self._pending:
                self._pending.add(ip)
                self._pool.submit(self._resolve, ip)
        return ""

    def _resolve(self, ip: str) -> None:
        try:
            name = socket.gethostbyaddr(ip)[0]
        except (OSError, UnicodeError):
            name = ""
        with self._lock:
            self._cache[ip] = name
            self._pending.discard(ip)


class ConnectionMonitor:
    def __init__(self, geo_dir: Path, blacklist_path: Path) -> None:
        self.geo = mmdb.Geo(geo_dir)
        self.blacklist = Blacklist(blacklist_path)
        self.names = conntable.ProcessNames()
        self.capture = capture.CaptureManager()
        self.rdns = ReverseDns()
        self._lock = threading.Lock()
        self._adapters_at = 0.0
        self._prev: dict[tuple, tuple[int, int]] = {}
        self._prev_t = 0.0
        self._pid_by_key: dict[tuple, int] = {}
        self._closed_since: dict[tuple, float] = {}

    def _sync_adapters(self) -> None:
        now = time.monotonic()
        if now - self._adapters_at < _ADAPTER_TTL_S:
            return
        self._adapters_at = now
        ips = net._unicast_by_luid()
        targets: dict[str, set[bytes]] = {}
        for row in net._if_rows():
            if not net._is_physical(row) or row.OperStatus != 1:
                continue
            addr = ips.get(int(row.InterfaceLuid), {})
            packed = set()
            for ip in addr.get("ipv4", []) + addr.get("ipv6", []):
                try:
                    packed.add(_packed(ip))
                except OSError:
                    continue
            if packed:
                targets[_guid_text(row.InterfaceGuid)] = packed
        self.capture.sync(targets)

    def set_capture(self, on: bool) -> None:
        """Packet capture follows the Connections tab. The endpoint table does not need it."""
        with self._lock:
            self.capture.set_enabled(on)
            if not on:
                self._adapters_at = 0.0

    def _rows(self) -> dict[tuple, dict]:
        rows: dict[tuple, dict] = {}
        for r in conntable.tcp_rows():
            if r["state"] in _SKIP_STATES:
                continue
            _, _, loop = _ip_info(r["remote_ip"])
            if loop:
                continue
            key = (6, r["local_port"], r["remote_ip"], r["remote_port"])
            pid = r["pid"] or self._pid_by_key.get(key)
            closable = len(r["remote_ip"]) == 4 and r["state"] in conntable.CLOSABLE_STATES
            rows[key] = {"state": r["state"], "pid": pid, "closable": closable}
            if r["pid"]:
                self._pid_by_key[key] = r["pid"]
        udp = conntable.udp_ports()
        for key in self.capture.flows.snapshot():
            if key in rows:
                continue
            proto, lport, rip, _ = key
            if _ip_info(rip)[2]:
                continue
            pid = udp.get(lport) if proto == 17 else self._pid_by_key.get(key)
            rows[key] = {"state": "" if proto == 17 else "CLOSED", "pid": pid}
        return rows

    def stats(self, resolve: bool = True) -> dict:
        with self._lock:
            if self.capture.enabled:
                self._sync_adapters()
            now = time.monotonic()
            dt = now - self._prev_t if self._prev_t else 0.0
            flows = self.capture.flows.snapshot()
            rows = self._rows()
            prev, cur = self._prev, {}
            conns: list[dict] = []
            for key, meta in rows.items():
                proto, lport, rip, rport = key
                if meta["state"] in _CLOSED_STATES or not meta["pid"]:
                    if now - self._closed_since.setdefault(key, now) > _CLOSED_TTL_S:
                        continue
                else:
                    self._closed_since.pop(key, None)
                rx_total, tx_total, _ = flows.get(key, (0, 0, 0.0))
                cur[key] = (rx_total, tx_total)
                p_rx, p_tx = prev.get(key, (rx_total, tx_total))
                rx_bps = max(0, rx_total - p_rx) / dt if dt else 0.0
                tx_bps = max(0, tx_total - p_tx) / dt if dt else 0.0
                remote, private, _ = _ip_info(rip)
                code, country, org = ("", "", "Réseau local") if private else self.geo.lookup(rip)
                host = self.rdns.get(remote) if resolve else ""
                pid = meta["pid"]
                pname = self.names.name(pid) if pid else "(fermée)"
                proto_name = _PROTO_NAME[proto]
                conns.append({
                    "proto": proto_name, "state": meta["state"], "pid": pid or "",
                    "program": pname, "local_port": lport, "remote": remote, "rport": rport,
                    "host": host, "asn": org, "country": code, "country_name": country,
                    "service": service_for(proto_name, rport) or service_for(proto_name, lport),
                    "rx_bps": rx_bps, "tx_bps": tx_bps, "rx_total": rx_total, "tx_total": tx_total,
                    "flagged": self.blacklist.contains(remote),
                    "closable": meta.get("closable", False),
                })
            self._prev, self._prev_t = cur, now
            self._pid_by_key = {k: v for k, v in self._pid_by_key.items() if k in rows}
            self._closed_since = {k: v for k, v in self._closed_since.items() if k in rows}

        conns.sort(key=lambda c: (not c["flagged"], -(c["rx_bps"] + c["tx_bps"]), c["state"] != "ESTABLISHED", c["program"].lower()))
        return self._summarize(conns)

    def close(self, local_port: int, remote: str, remote_port: int) -> dict:
        try:
            packed = socket.inet_pton(socket.AF_INET, remote)
        except OSError:
            return {"ok": False, "error": "Seules les connexions TCP IPv4 peuvent être coupées."}
        rc = conntable.close_tcp(int(local_port), packed, int(remote_port))
        if rc == 0:
            return {"ok": True}
        reasons = {5: "Droits administrateur requis.", 317: "Droits administrateur requis.", 1168: "Connexion déjà fermée."}
        return {"ok": False, "error": reasons.get(rc, f"Erreur Windows {rc}")}

    def _summarize(self, conns: list[dict]) -> dict:
        programs: dict[str, dict] = {}
        countries: dict[str, dict] = {}
        services: Counter = Counter()
        for c in conns:
            p = programs.setdefault(c["program"], {"name": c["program"], "conns": 0, "rx_bps": 0.0, "tx_bps": 0.0})
            p["conns"] += 1
            p["rx_bps"] += c["rx_bps"]
            p["tx_bps"] += c["tx_bps"]
            if c["country"]:
                k = countries.setdefault(c["country"], {"code": c["country"], "name": c["country_name"], "conns": 0, "bytes": 0})
                k["conns"] += 1
                k["bytes"] += c["rx_total"] + c["tx_total"]
            if c["service"]:
                services[c["service"]] += 1
        prog_list = sorted(programs.values(), key=lambda p: (-(p["rx_bps"] + p["tx_bps"]), -p["conns"]))
        return {
            "ok": True,
            "summary": {
                "tcp": sum(1 for c in conns if c["proto"] == "tcp"),
                "udp": sum(1 for c in conns if c["proto"] == "udp"),
                "programs": len(programs),
                "hosts": len({c["remote"] for c in conns}),
                "countries": len(countries),
                "flagged": sum(1 for c in conns if c["flagged"]),
            },
            "programs": prog_list,
            "countries": sorted(countries.values(), key=lambda k: -k["conns"]),
            "services": [{"name": n, "conns": v} for n, v in services.most_common()],
            "connections": conns[:_MAX_ROWS],
            "capture": self.capture.status(),
            "geo": self.geo.available,
            "blacklist": {"count": self.blacklist.count},
        }
