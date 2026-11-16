"""Check built release artifacts without launching, installing or opening slides."""
import argparse
import ast
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re

EXE_NAME = 'WSI_Anomaly_Heatmap_Visualizer.exe'
REQUIRED = {'collection_controller','collection_controls','slide_collection','supplied_loading','mask_pixels'}
FORBIDDEN = {'scipy','skimage','tissue_masks','mask_session','wsi_loading'}


def checksum(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda:stream.read(1024*1024),b''):
            digest.update(block)
    return digest.hexdigest()


def check_executable(path):
    path = Path(path)
    with path.open('rb') as stream:
        if stream.read(2) != b'MZ':
            raise ValueError(f'Not a Windows executable: {path}')
    return checksum(path)


def module_names(toc_path):
    path = Path(toc_path)
    if path.stat().st_size > 64*1024*1024:
        raise ValueError('PYZ table of contents is unexpectedly large.')
    value = ast.literal_eval(path.read_text(encoding='utf-8'))
    def entries(node):
        if isinstance(node,(tuple,list)):
            if (len(node)==3 and isinstance(node[0],str) and isinstance(node[2],str)
                    and node[2].startswith('PYMODULE')):
                yield node[0]
            else:
                for child in node:
                    yield from entries(child)
    return set(entries(value))


def verify_bundle(bundle,toc_path,version,installer=None):
    bundle = Path(bundle)
    internal = bundle/'_internal'
    if not internal.is_dir():
        raise ValueError('The complete PyInstaller _internal folder is missing.')
    hashes = {EXE_NAME:check_executable(bundle/EXE_NAME)}
    icon = internal/'assets/app_icon.png'
    if not icon.is_file() or not icon.stat().st_size:
        raise ValueError('The bundled application icon is missing or empty.')
    modules = module_names(toc_path)
    missing = REQUIRED-modules
    unexpected = {name for name in modules if name.partition('.')[0] in FORBIDDEN}
    if missing or unexpected:
        raise ValueError(f'Invalid bundled modules; missing={sorted(missing)}, forbidden={sorted(unexpected)}')
    # Also reject scientific packages accidentally collected as loose data/DLLs.
    for path in internal.iterdir():
        root = path.name.casefold().replace('-','_')
        if root in FORBIDDEN or root.startswith(('scipy_','scikit_image_','skimage_','scipy.','skimage.')):
            raise ValueError(f'Unexpected generation package in bundle: {path.name}')
    dlls = sorted(path for path in internal.rglob('*.dll') if 'openslide' in path.name.casefold())
    if not dlls or any(not path.stat().st_size for path in dlls):
        raise ValueError('OpenSlide native DLL is missing or empty.')
    for path in dlls:
        hashes[path.relative_to(bundle).as_posix()] = checksum(path)
    notices = []
    for package in ('openslide_python','openslide_bin'):
        found = [p for metadata in internal.glob(package+'-*.dist-info')
                 for p in metadata.rglob('COPYING.LESSER') if p.is_file() and p.stat().st_size]
        if not found:
            raise ValueError(f'Bundled licence notice missing for {package}.')
        notices.extend(p.relative_to(bundle).as_posix() for p in found)
    if installer is not None:
        installer = Path(installer)
        expected = f'WSI_Anomaly_Heatmap_Visualizer_Setup_{version}.exe'
        if installer.name != expected:
            raise ValueError('Installer filename does not match the candidate version.')
        hashes[installer.name] = check_executable(installer)
    return dict(version=version,checked_at=datetime.now(timezone.utc).isoformat(),
                bundle=str(bundle.resolve()),installer=str(Path(installer).resolve()) if installer else None,
                module_count=len(modules),licence_files=sorted(notices),sha256=hashes,
                runtime_smoke_tested=False,cancellation_manually_tested=False,
                note='File/manifest checks only; executable startup, cancellation and installation require Windows smoke tests.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle',required=True)
    parser.add_argument('--pyz-toc',required=True)
    parser.add_argument('--version',required=True)
    parser.add_argument('--installer')
    parser.add_argument('--report',help='Write a NEW JSON report; existing reports are never overwritten.')
    args = parser.parse_args()
    try:
        result = verify_bundle(args.bundle,args.pyz_toc,args.version,args.installer)
        text = json.dumps(result,indent=2)
        if args.report:
            path = Path(args.report)
            path.parent.mkdir(parents=True,exist_ok=True)
            with path.open('x',encoding='utf-8') as stream:
                stream.write(text+'\n')
        print(text)
        return 0
    except (OSError,ValueError,SyntaxError) as exc:
        parser.exit(1,f'FAIL: {exc}\n')


if __name__=='__main__':
    raise SystemExit(main())
