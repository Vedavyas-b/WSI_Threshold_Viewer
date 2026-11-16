"""Read-only supplied-mask release import preflight. No GUI or WSI is opened."""
from pathlib import Path
import importlib.abc
import sys

ROOT = Path(__file__).resolve().parents[1]
FORBIDDEN = frozenset(('scipy','skimage','tissue_masks','mask_session','wsi_loading'))


class RejectGenerationImports(importlib.abc.MetaPathFinder):
    def find_spec(self,fullname,path=None,target=None):
        if fullname.partition('.')[0] in FORBIDDEN:
            raise ModuleNotFoundError(f'Supplied-mask release must not import {fullname}')
        return None


def main():
    sys.path[:0] = [str(ROOT),str(ROOT/'src')]
    guard = RejectGenerationImports()
    sys.meta_path.insert(0,guard)
    try:
        import numpy as np
        import cv2
        from PIL import Image
        import PySide6
        import openslide
        import openslide_bin
        import app
        from view_file import verify_generated_mask
        from mask_pixels import pixel_summary
        pixels = np.array([[0,255],[255,0]],dtype=np.uint8)
        digest,_ = pixel_summary(pixels)
        verify_generated_mask(pixels,dict(analysis_size=(2,2),pixel_hash=digest))
        unexpected = sorted({name.partition('.')[0] for name in sys.modules}&FORBIDDEN)
        if unexpected:
            raise RuntimeError('Generation modules loaded: '+', '.join(unexpected))
        print('PASS: supplied-mask release imports and saved-mask verification')
        print('App:',app.APP_VERSION,'OpenSlide native:',openslide.__library_version__)
        print('NumPy:',np.__version__,'OpenCV:',cv2.__version__,'Pillow:',Image.__version__,'PySide6:',PySide6.__version__)
        print('No GUI, WSI reads, mask generation or output files. Installer build not tested.')
        return 0
    except Exception as exc:
        print(f'FAIL: {type(exc).__name__}: {exc}',file=sys.stderr)
        return 1
    finally:
        sys.meta_path.remove(guard)


if __name__=='__main__':
    raise SystemExit(main())
