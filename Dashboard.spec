# -*- mode: python ; coding: utf-8 -*-
# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Dashboard - 100% local

from importlib.metadata import version as _dist_version
from pathlib import Path

from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo,
)

# window_chrome.PageApi hands the page plain functions: pywebview lists those since 6.2 only.
# With an older one the window opens and none of its buttons reach Python.
_pywebview = tuple(int(part) for part in _dist_version('pywebview').split('.')[:2])
if _pywebview < (6, 2):
    raise SystemExit(f"pywebview {_dist_version('pywebview')} is too old: install requirements.txt (6.2 or later)")

_version = (Path(SPECPATH) / 'VERSION').read_text(encoding='utf-8').strip()
_numbers = tuple(int(part) for part in (_version.split('.') + ['0', '0', '0'])[:3]) + (0,)
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_numbers, prodvers=_numbers),
    kids=[
        StringFileInfo([StringTable('040904B0', [
            StringStruct('CompanyName', 'Mr-Aurevo-X'),
            StringStruct('FileDescription', 'Dashboard - local system monitor for Windows'),
            StringStruct('FileVersion', _version),
            StringStruct('InternalName', 'Dashboard'),
            StringStruct('LegalCopyright', 'Copyright (C) 2026 Mr-Aurevo-X. GPL-3.0-or-later.'),
            StringStruct('OriginalFilename', 'Dashboard.exe'),
            StringStruct('ProductName', 'Dashboard'),
            StringStruct('ProductVersion', _version),
            StringStruct('Comments', 'Reads sensors, never steers them. https://github.com/Mr-Aurevo-X/Dashboard'),
        ])]),
        VarFileInfo([VarStruct('Translation', [0x0409, 1200])]),
    ],
)


a = Analysis(
    ['host\\host.py'],
    pathex=['host'],
    binaries=[],
    datas=[('ui', 'ui'), ('data', 'data'), ('bin', 'bin'), ('VERSION', '.'), ('LICENSE', '.'), ('NOTICE', '.'), ('THIRD_PARTY_NOTICES.md', '.'), ('host\\crypto_donations.json', 'host'), ('tools\\lhm-hashes.txt', 'tools')],
    hiddenimports=['clr', 'drives', 'disk_sensors', 'net', 'capture', 'conntable', 'connmon', 'mmdb', 'services', 'pdh', 'cpu', 'gpu', 'lhm', 'memory', 'procs', 'sysinfo', 'battery', 'window_chrome', 'release_notice', 'about_info', 'guard', 'webview_guard', 'admin_folders', 'shell_open', 'diagnostic', 'test_build'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=['host/pyi_rth_trusted_env.py'],
    excludes=['tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
# onedir, not onefile: Dashboard runs as administrator, and a onefile exe unpacks
# itself to %TEMP%\_MEI..., a folder any program of the session can write to.
# The installer puts this folder in Program Files, where only an admin can write.
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='Dashboard',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['brand-icon.ico'],
    version=version_info,
    # Elevation is requested at runtime (host.relaunch_elevated) so the same exe
    # can start in standard mode with --standard. Double-click and Lancer.bat
    # still prompt for admin. uac_admin would force the prompt before Python
    # sees --standard, which makes that mode impossible.
    uac_admin=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='Dashboard',
)
