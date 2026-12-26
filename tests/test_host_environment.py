# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
"""The app runs as administrator: a variable set by the user's programs must not choose what it loads."""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HOST_DIR = Path(__file__).resolve().parents[1] / "host"

CODE = """
import sys
sys.path.insert(0, sys.argv[1])
import host
import ctypes, ssl
def native(name):
    buf = ctypes.create_unicode_buffer(4096)
    return buf.value if ctypes.windll.kernel32.GetEnvironmentVariableW(name, buf, 4096) else None
left = [n for n in sys.argv[3:] if native(n) is not None]
assert not left, left
assert sys.argv[2].lower() not in (native("WINDIR") + native("PATH") + native("PSModulePath")).lower()
ssl.create_default_context()  # fails when OpenSSL took the file of OPENSSL_CONF
print("CLEAN")
"""


@unittest.skipUnless(os.name == "nt", "Windows only")
class HostEnvironment(unittest.TestCase):
    def test_host_cleans_the_environment_before_it_loads_anything(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            conf = Path(tmp) / "o.cnf"
            conf.write_text(
                "openssl_conf = x\n[x]\nproviders = p\n[p]\nzz = z\n[z]\nmodule = D:/absent.dll\nactivate = 1\n",
                encoding="ascii",
            )
            hostile = {
                "OPENSSL_CONF": str(conf),
                "COR_PROFILER_PATH": tmp + r"\evil.dll",
                "PYTHONNET_RUNTIME": "coreclr",
                "DOTNET_ROOT": tmp,
                "WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS": "--remote-debugging-port=9222",
            }
            env = {**os.environ, **hostile, "WINDIR": tmp, "PSModulePath": tmp,
                   "PATH": tmp + os.pathsep + os.environ.get("PATH", "")}
            done = subprocess.run(
                [sys.executable, "-B", "-c", CODE, str(HOST_DIR), tmp, *hostile],
                env=env, capture_output=True, text=True, timeout=60,
            )
        self.assertIn("CLEAN", done.stdout, done.stderr)


if __name__ == "__main__":
    unittest.main()
