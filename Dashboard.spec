# -*- mode: python ; coding: utf-8 -*-
# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Dashboard - 100% local

a = Analysis(
    ['host\\host.py'],
    pathex=['host'],
    binaries=[],
    datas=[('ui', 'ui'), ('data', 'data'), ('bin', 'bin'), ('VERSION', '.'), ('LICENSE', '.'), ('NOTICE', '.'), ('host\\crypto_donations.json', 'host'), ('tools\\lhm-hashes.txt', 'tools')],
    hiddenimports=['clr', 'drives', 'disk_sensors', 'net', 'capture', 'conntable', 'connmon', 'mmdb', 'services', 'pdh', 'cpu', 'gpu', 'lhm', 'memory', 'procs', 'sysinfo', 'battery', 'window_chrome', 'release_notice', 'about_info', 'guard', 'webview_guard', 'shell_open'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Dashboard',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=['brand-icon.ico'],
    # Elevation is requested at runtime (host.relaunch_elevated) so the same exe
    # can start in standard mode with --standard. Double-click and Lancer.bat
    # still prompt for admin. uac_admin would force the prompt before Python
    # sees --standard, which makes that mode impossible.
    uac_admin=False,
)
