"""Binary mask asset verification for older shared views."""
from concurrent.futures import CancelledError
import hashlib
import struct
import numpy as np
from PIL import Image

MAX_PIXELS = 120_000_000


def read_binary_mask(path):
    """Return unchanged binary pixels as uint8, accepting opaque RGB/RGBA storage."""
    with Image.open(path) as image:
        if image.mode not in ('1','L','RGB','RGBA'):
            raise ValueError('Tissue masks must use 1-bit, grayscale, RGB or RGBA storage.')
        pixels = np.array(image.convert('L') if image.mode == '1' else image)
    # Validate original channels before taking one channel. Grayscale conversion
    # could otherwise hide colored pixels or silently discard transparency.
    for top in range(0,pixels.shape[0],128):
        block = pixels[top:top+128]
        if pixels.ndim == 3:
            if pixels.shape[2] == 4 and np.any(block[:,:,3] != 255):
                raise ValueError('RGBA tissue masks must be fully opaque (alpha 255 everywhere).')
            rgb = block[:,:,:3]
            valid = np.all(rgb == 0,axis=2) | np.all(rgb == 255,axis=2)
        else:
            valid = (block == 0) | (block == 255)
        if not np.all(valid):
            raise ValueError('The supplied tissue mask must contain only black (0) and white (255) pixels.')
    return pixels[:,:,0].copy() if pixels.ndim == 3 else pixels


def pixel_summary(pixels,cancel=None):
    """Preserve the canonical hash used by previously exported mask assets."""
    if pixels.dtype != np.uint8 or pixels.ndim != 2 or not pixels.size or pixels.size>MAX_PIXELS:
        raise ValueError('Mask must be a nonempty uint8 analysis image within the pixel limit.')
    digest = hashlib.sha256(b'wsi-mask-u8-v1\0'+struct.pack('>QQ',pixels.shape[1],pixels.shape[0]))
    foreground = 0
    for top in range(0,pixels.shape[0],128):
        if cancel is not None and cancel.is_set():
            raise CancelledError('Mask verification cancelled.')
        block = pixels[top:top+128]
        if np.any((block!=0)&(block!=255)):
            raise ValueError('Saved mask must contain only 0 and 255.')
        foreground += int(np.count_nonzero(block))
        digest.update(block.tobytes(order='C'))
    return digest.hexdigest(),foreground
