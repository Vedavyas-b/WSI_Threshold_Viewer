"""Binary mask asset verification; no generation or optional scientific packages."""
from concurrent.futures import CancelledError
import hashlib
import struct
import numpy as np

MAX_PIXELS = 120_000_000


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
            raise ValueError('Generated mask must contain only 0 and 255.')
        foreground += int(np.count_nonzero(block))
        digest.update(block.tobytes(order='C'))
    return digest.hexdigest(),foreground
