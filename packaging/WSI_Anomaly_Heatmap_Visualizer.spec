# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path
from PyInstaller.utils.hooks import collect_dynamic_libs, copy_metadata

project_root = Path(SPECPATH).parent

# Direct WSI reading and automatic masks are imported lazily inside functions,
# so name them here. openslide_bin loads libopenslide-1.dll from its own package
# folder. Package metadata (including licence files) is kept because mask
# provenance records importlib.metadata versions, and for the licence notices.
metadata = []
for package in ('numpy','Pillow','opencv-python','scipy','scikit-image',
                'openslide-python','openslide-bin'):
    metadata += copy_metadata(package)

a = Analysis(
    [str(project_root/'app.py')],
    # app.py imports its modules from src/ by name.
    pathex=[str(project_root),str(project_root/'src')],
    binaries=collect_dynamic_libs('openslide_bin'),
    datas=[(str(project_root/'assets'/'app_icon.png'),'assets')] + metadata,
    hiddenimports=['openslide','openslide_bin','scipy.ndimage',
                   'skimage.color','skimage.filters','skimage.morphology'],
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
