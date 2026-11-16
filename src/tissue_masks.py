"""Versioned analysis-level tissue masks. No Qt, reference masks or WSI reads.

Pass the complete RGB analysis image produced by wsi_data.read_base_image.
The Case B channel convention and integer-label filtering are deliberate.
"""
from concurrent.futures import CancelledError
from dataclasses import dataclass, field
import hashlib
from importlib.metadata import version
import math
import os
import struct

import numpy as np

MASK_STAGES = (
    'Preparing slide for tissue detection',
    'Finding dark background',
    'Finding tissue threshold',
    'Checking saturation',
    'Expanding tissue boundary',
    'Closing tissue boundary',
    'Filling tissue holes',
    'Opening tissue boundary',
    'Filtering tissue mask',
    'Finalizing mask',
)

PROFILE = 'legacy-case-b-v1'
PARAMETERS = (('reverse_channels', True), ('black_below', 30),
              ('black_diamond_radius', 1), ('saturation_above', 2),
              ('tissue_diamond_radius', 6), ('close_kernel', 8),
              ('open_kernel', 8), ('open_iterations', 2),
              ('integer_label_min_size', 10000))
MAX_PIXELS = 120_000_000


def check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise CancelledError('Mask generation cancelled.')


def processing_versions():
    """Lazy optional dependencies; importing this module never loads OpenSlide."""
    try:
        import openslide
        packages = ('numpy', 'Pillow', 'opencv-python', 'scipy', 'scikit-image',
                    'openslide-python')
        values = {name: version(name) for name in packages}
        values['openslide-native'] = openslide.__library_version__
        return tuple(sorted(values.items()))
    except (ImportError, OSError) as exc:
        raise ValueError('Automatic masks require OpenSlide, SciPy and scikit-image. When running '
                         'from source, install requirements.txt into the viewer environment.') from exc


def source_path(path):
    return os.path.normcase(os.path.realpath(path))


def pixel_summary(pixels, cancel=None):
    """Canonical binary pixel hash and foreground count; independent of PNG bytes."""
    if (pixels.dtype != np.uint8 or pixels.ndim != 2 or not pixels.size
            or pixels.size > MAX_PIXELS):
        raise ValueError('Mask must be a nonempty uint8 analysis image within the pixel limit.')
    digest = hashlib.sha256(b'wsi-mask-u8-v1\0' + struct.pack('>QQ', pixels.shape[1], pixels.shape[0]))
    foreground = 0
    for top in range(0, pixels.shape[0], 128):
        check_cancel(cancel)
        block = pixels[top:top+128]
        if np.any((block != 0) & (block != 255)):
            raise ValueError('Generated mask must contain only 0 and 255.')
        foreground += int(np.count_nonzero(block))
        digest.update(block.tobytes(order='C'))
    return digest.hexdigest(), foreground


@dataclass(frozen=True)
class MaskKey:
    path: str
    file_size: int
    mtime_ns: int
    dimensions: tuple
    level_dimensions: tuple
    downsamples: tuple
    analysis_level: int
    analysis_size: tuple
    versions: tuple
    profile: str = PROFILE
    parameters: tuple = PARAMETERS

    @classmethod
    def from_source(cls, source, versions=None):
        """Stat only: capture BEFORE reading analysis pixels, then verify after.

        WsiSource comes from the strict 40x reader. Its random tile token is not
        a mask identity: reopening unchanged input should reuse the same mask.
        """
        w, h = source.analysis_size
        if w <= 0 or h <= 0 or w*h > MAX_PIXELS:
            raise ValueError('Invalid mask analysis dimensions or 120M-pixel limit exceeded.')
        levels = [i for i, (size, ds) in enumerate(zip(source.level_dimensions, source.downsamples))
                  if i > 0 and tuple(size) == tuple(source.analysis_size)
                  and math.isfinite(ds) and ds > 0
                  and all(abs(value/16.-1) <= .01 for value in
                          (ds, source.dimensions[0]/w, source.dimensions[1]/h))]
        if not levels:
            raise ValueError('Mask generation requires the supported stored analysis grid.')
        path = source_path(source.path)
        stat = os.stat(path)
        return cls(path, stat.st_size, stat.st_mtime_ns, tuple(source.dimensions),
                   tuple(tuple(size) for size in source.level_dimensions),
                   tuple(source.downsamples), levels[0], (w, h),
                   tuple(sorted(processing_versions() if versions is None else versions)))

    def verify_source(self):
        stat = os.stat(self.path)
        if (stat.st_size, stat.st_mtime_ns) != (self.file_size, self.mtime_ns):
            raise ValueError('WSI changed while preparing its mask; reload the slide.')


@dataclass(frozen=True, eq=False)
class MaskResult:
    key: MaskKey
    pixels: np.ndarray = field(repr=False)
    pixel_hash: str
    foreground_pixels: int
    otsu_threshold: int

    @property
    def coverage(self):
        return self.foreground_pixels/self.pixels.size

    @property
    def needs_review(self):
        return self.foreground_pixels in (0, self.pixels.size)

    def provenance(self):
        return dict(origin='generated', profile=self.key.profile,
                    parameters=dict(self.key.parameters), versions=dict(self.key.versions),
                    source=dict(path=self.key.path, size=self.key.file_size,
                                mtime_ns=self.key.mtime_ns),
                    dimensions=self.key.dimensions, analysis_level=self.key.analysis_level,
                    level_dimensions=self.key.level_dimensions,
                    analysis_size=self.key.analysis_size, analysis_origin=(0, 0),
                    downsamples=self.key.downsamples,
                    pixel_hash=self.pixel_hash, coverage=self.coverage,
                    otsu_threshold=self.otsu_threshold, needs_review=self.needs_review)

    @classmethod
    def from_pixels(cls, key, pixels, otsu_threshold, cancel=None):
        if pixels.dtype != np.uint8 or pixels.shape != key.analysis_size[::-1]:
            raise ValueError('Generated mask must be uint8 on the exact analysis grid.')
        digest, foreground = pixel_summary(pixels, cancel)
        # Immutable backing bytes prevent a duplicate tab changing shared pixels,
        # even by re-enabling numpy's WRITEABLE flag. No second retained copy.
        immutable = np.frombuffer(pixels.tobytes(order='C'), dtype=np.uint8).reshape(pixels.shape)
        check_cancel(cancel)
        return cls(key, immutable, digest, foreground, int(otsu_threshold))


def generate_mask(rgb, key, cancel=None, progress=None):
    """Run on a worker; cancellation is checked between native operations.

    The caller captures key before reading RGB. CSV/threshold/opacity settings
    never participate in mask generation or its reuse identity.
    """
    def stage(name):
        check_cancel(cancel)
        if progress is not None:
            progress(name)
        check_cancel(cancel)

    stage(MASK_STAGES[0])
    if key.profile != PROFILE or key.parameters != PARAMETERS:
        raise ValueError('Unsupported mask algorithm profile or parameters.')
    if rgb.dtype != np.uint8 or rgb.shape != (*key.analysis_size[::-1], 3):
        raise ValueError('Mask input must be uint8 RGB on the exact analysis grid.')
    if rgb.shape[0]*rgb.shape[1] > MAX_PIXELS:
        raise ValueError('Mask analysis image exceeds the 120M-pixel limit.')
    key.verify_source()
    try:
        import cv2
        from scipy import ndimage
        from skimage import color, filters, morphology
    except (ImportError, OSError) as exc:
        raise ValueError('Automatic masks require SciPy and scikit-image. When running from '
                         'source, install requirements.txt into the viewer environment.') from exc

    image = rgb[:, :, ::-1]  # validated legacy Case B convention
    stage(MASK_STAGES[1])
    gray = (255*color.rgb2gray(image.copy())).astype(np.uint8)
    black = morphology.binary_dilation(gray < 30, morphology.diamond(1)).astype(np.uint8)
    gray[black == 1] = 255
    del black
    stage(MASK_STAGES[2])
    threshold = filters.threshold_otsu(gray)
    mask = gray < threshold
    del gray
    stage(MASK_STAGES[3])
    hsv = cv2.cvtColor(image, cv2.COLOR_RGB2HSV)
    mask = np.logical_and(mask, hsv[:, :, 1] > 2)
    del hsv
    stage(MASK_STAGES[4])
    mask = morphology.binary_dilation(mask, morphology.diamond(6)).astype(np.uint8)
    stage(MASK_STAGES[5])
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((8, 8)))
    stage(MASK_STAGES[6])
    mask = ndimage.binary_fill_holes(mask).astype(np.uint8)
    stage(MASK_STAGES[7])
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, np.ones((8, 8)), iterations=2)
    stage(MASK_STAGES[8])
    # uint8 is intentional: all foreground is label 1, not separate components.
    mask = morphology.remove_small_objects(mask, min_size=10000).astype(np.uint8)
    mask *= 255
    stage(MASK_STAGES[9])
    result = MaskResult.from_pixels(key, mask, threshold, cancel)
    key.verify_source()
    check_cancel(cancel)
    return result
