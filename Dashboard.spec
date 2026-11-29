# -*- mode: python ; coding: utf-8 -*-
# (c) 2026 Mr-Aurevo-X - Dashboard - 100% local

a = Analysis(
    ['host\\host.py'],
    pathex=['host'],
    binaries=[],
    datas=[('ui', 'ui'), ('data', 'data'), ('bin', 'bin'), ('VERSION', '.'), ('LICENSE', '.'), ('NOTICE', '.')],
    hiddenimports=['clr', 'drives', 'disk_sensors', 'net', 'capture', 'conntable', 'connmon', 'mmdb', 'services', 'pdh', 'cpu', 'gpu', 'lhm', 'memory', 'procs', 'sysinfo', 'battery', 'window_chrome'],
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
    uac_admin=True,
)
