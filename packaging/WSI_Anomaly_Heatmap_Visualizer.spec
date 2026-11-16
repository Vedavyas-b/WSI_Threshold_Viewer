# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs, copy_metadata

project_root = Path(SPECPATH).parent

# Keep WSI native binaries and dependency metadata/licence files. Supplied-mask
# loading and old shared-mask verification require no generation libraries.
metadata = []
for package in ('numpy','Pillow','opencv-python',
                'openslide-python','openslide-bin'):
    metadata += copy_metadata(package)

a = Analysis(
    [str(project_root/'app.py')],
    # app.py imports its modules from src/ by name.
    pathex=[str(project_root),str(project_root/'src')],
    binaries=collect_dynamic_libs('openslide_bin'),
    datas=[(str(project_root/'assets'/'app_icon.png'),'assets')] + metadata,
    hiddenimports=['openslide','openslide_bin'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['scipy','skimage','tissue_masks','mask_session','wsi_loading'],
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
