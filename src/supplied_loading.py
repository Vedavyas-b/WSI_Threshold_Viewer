"""Transactional release loading using supplied masks."""
from concurrent.futures import CancelledError
from dataclasses import dataclass
import os

import cv2
import numpy as np
from analysis_settings import DEFAULT, parameters
from engine import reconstruct
from mask_pixels import read_blur_mask
from wsi_data import read_base_image, read_image, validate_mapping_csv, validate_slide_names


def qc_blur(raw_blur,mask,ssim=None):
    """The grey area of a heatmap: the CSV's blurred and QC patches inside the tissue,
    closed (15x15, twice) as the viewer always has, plus a run's SSIM blur (ssim, a
    bool array, already cleaned by the pipeline) inside the tissue."""
    raw_blur = raw_blur.copy()
    raw_blur[mask == 0] = False
    blur = cv2.morphologyEx(raw_blur.astype(np.uint8),cv2.MORPH_CLOSE,
                            np.ones((15,15),np.uint8),iterations=2)>0
    if ssim is not None:
        blur |= ssim & (mask != 0)
    return blur


@dataclass
class SuppliedStudy:
    base: object
    mask: object
    reconstructed: tuple
    paths: dict
    ssim: object = None   # the run's SSIM blur (bool array), or None without one
    ssim_path: str = None   # the file it was read from

    def close(self):
        """Discard unpublished arrays only. Never remove or modify input files."""
        self.base = self.mask = self.reconstructed = self.ssim = None


def load_supplied_study(base_path,mask_path,csv_path,cancel=None,progress=None,fraction=None,analysis=DEFAULT,
                        blur_path=None):
    """Read/validate all inputs before publication. Masks are never resized.
    analysis: the magnification and stride of the CSV's mapping run. blur_path: the
    run's SSIM blur mask for this WSI, or None.

    Native reads finish before cancellation is observed. Fractions count actual
    completed work; a native read has no artificial intermediate progress.
    """
    paths = {'base':str(base_path),'mask':str(mask_path),'csv':str(csv_path)}
    def check_cancel():
        if cancel is not None and cancel.is_set():
            raise CancelledError('Slide loading cancelled.')
    def stage(text):
        check_cancel()
        if progress is not None:
            progress(text)
    def report(value):
        check_cancel()
        if fraction is not None:
            fraction(value)
    def fingerprint(path):
        stat = os.stat(path)
        return stat.st_size,stat.st_mtime_ns
    report(0.)
    stage('Checking slide inputs')
    if any(not path for path in paths.values()):
        raise ValueError('A slide source, supplied tissue mask and mapping CSV are required.')
    validate_slide_names(paths)
    before = {key:fingerprint(path) for key,path in paths.items()}
    validate_mapping_csv(paths['csv'])
    report(.05)
    stage('Reading tissue mask')
    mask = read_image(paths['mask'],'L')
    if mask.ndim != 2 or mask.size == 0:
        raise ValueError('The supplied tissue mask must be a nonempty grayscale image.')
    if np.any((mask != 0) & (mask != 255)):
        raise ValueError('The supplied tissue mask must contain only black (0) and white (255) pixels.')
    report(.15)
    stage('Loading slide image')
    base = read_base_image(paths['base'],mask.shape)
    if base.shape[:2] != mask.shape:
        raise ValueError('Base image and tissue mask dimensions must match. The mask will not be resized.')
    report(.5)
    stage('Reconstructing distance map')
    reconstructed = reconstruct(paths['csv'],mask.shape,*parameters(analysis),
                                progress=lambda done:report(min(.95,.5+.45*done)))
    distance,raw_blur,distances,labels,skipped,patches = reconstructed
    report(.95)
    stage('Applying supplied tissue mask')
    # Preserve the viewer's existing QC operations, and the supplied mask pixels.
    ssim = read_blur_mask(blur_path,mask.shape) if blur_path else None
    blur = qc_blur(raw_blur,mask,ssim)
    report(.99)
    stage('Finalizing slide')
    for key,path in paths.items():
        if fingerprint(path) != before[key]:
            raise ValueError(f'{key.capitalize()} input changed during loading; reload the slide.')
    check_cancel()
    result = SuppliedStudy(base,mask,(distance,blur,distances,labels,skipped,patches),paths,ssim,
                           str(blur_path) if ssim is not None else None)
    report(1.)
    return result


@dataclass
class SuppliedBase:
    base: object

    def close(self):
        self.base = None


def load_manual_base(path,unused_session=None,mask=None,cancel=None,progress=None,fraction=None):
    """Manual source-first selection is allowed, but never invents a mask."""
    def check():
        if cancel is not None and cancel.is_set():
            raise CancelledError('Slide loading cancelled.')
    check()
    if progress:
        progress('Loading slide image')
    if fraction:
        fraction(0.)
    before = os.stat(path)
    base = read_base_image(path,None if mask is None else mask.shape)
    check()
    if mask is not None and base.shape[:2] != mask.shape:
        raise ValueError('Base image and tissue mask dimensions must match.')
    after = os.stat(path)
    if (before.st_size,before.st_mtime_ns) != (after.st_size,after.st_mtime_ns):
        raise ValueError('Slide source changed during loading; reload the slide.')
    if fraction:
        fraction(1.)
    return SuppliedBase(base)
