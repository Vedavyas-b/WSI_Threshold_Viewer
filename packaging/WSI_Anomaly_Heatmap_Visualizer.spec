# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

project_root = Path(SPECPATH).parent

a = Analysis(
    [str(project_root/'app.py')],
    # app.py imports its modules from src/ by name.
    pathex=[str(project_root),str(project_root/'src')],
    binaries=[],
    datas=[(str(project_root/'assets'/'app_icon.png'),'assets')],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='WSI_Anomaly_Heatmap_Visualizer',
    icon=str(project_root/'assets'/'app_icon.ico'),
    version=str(project_root/'packaging'/'version_info.txt'),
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
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name='WSI_Anomaly_Heatmap_Visualizer',
)
