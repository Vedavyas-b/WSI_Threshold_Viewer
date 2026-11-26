"""Reading tissue masks (supplied binary masks, or a run's heatmap), and binary mask
asset verification for older shared views."""
from concurrent.futures import CancelledError
import hashlib
import struct
import numpy as np
from PIL import Image

MAX_PIXELS = 120_000_000


# A run's heatmap, used as its tissue mask, inside its WSI's folder of the heatmap
# folder (see run_folder): heatmap\<wsi>\Anomaly.png, or in older runs heatmap\heatmap_0.png.
HEATMAP_MASK = 'Anomaly.png'
HEATMAP_IMAGE = 'heatmap_0.png'


def heatmap_wsi_name(path):
    """The WSI folder name of a run's heatmap (<wsi>\\heatmap\\<wsi>\\Anomaly.png or
    <wsi>\\heatmap\\heatmap_0.png), or '' when path is not one."""
    parts = str(path).replace('\\','/').split('/')
    folded = [part.casefold() for part in parts]
    if len(parts) >= 3 and folded[-1] == HEATMAP_MASK.casefold() and folded[-3] == 'heatmap':
        return parts[-2]
    if len(parts) >= 3 and folded[-1] == HEATMAP_IMAGE and folded[-2] == 'heatmap':
        return parts[-3]
    return ''


def heatmap_mask(path):
    """Whether path is a run's heatmap image used as the tissue mask."""
    return bool(heatmap_wsi_name(path))


def read_heatmap_mask(path):
    """The tissue mask in a run's heatmap: every pixel that is not black (in any colour
    channel) is tissue, 255; the rest 0. Grey blur and artefact areas are not black, so
    they count as tissue too."""
    with Image.open(path) as image:
        if image.mode not in ('RGB','RGBA','P','L'):
            raise ValueError('The run\'s heatmap must use RGB or RGBA storage.')
        pixels = np.array(image.convert('RGB'))
    mask = np.zeros(pixels.shape[:2],np.uint8)
    for top in range(0,pixels.shape[0],256):
        mask[top:top+256] = np.any(pixels[top:top+256] != 0,axis=2)
    mask *= 255
    return mask


def read_blur_mask(path,shape):
    """A run's SSIM blur mask (ssim_blur\\<organ>\\Blur_Mask\\<wsi>.png: grey where blurred,
    transparent elsewhere) as a bool array of shape: blurred where a pixel is not black
    and not transparent. Cut or padded at the bottom and right to shape, as the
    pipeline cuts it to the tissue mask."""
    with Image.open(path) as image:
        pixels = np.array(image.convert('RGBA'))
    blurred = np.any(pixels[:,:,:3] != 0,axis=2) & (pixels[:,:,3] != 0)
    result = np.zeros(shape,bool)
    height,width = min(shape[0],blurred.shape[0]),min(shape[1],blurred.shape[1])
    result[:height,:width] = blurred[:height,:width]
    return result


def read_tissue_mask(path):
    """A tissue mask as 0/255 uint8: a run's heatmap by the not-black rule, any other
    file as a supplied binary mask (read_binary_mask)."""
    return read_heatmap_mask(path) if heatmap_mask(path) else read_binary_mask(path)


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
