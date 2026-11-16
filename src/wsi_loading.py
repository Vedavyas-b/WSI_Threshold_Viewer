"""Transactional WSI analysis loading and automatic masks. No Qt."""
from dataclasses import dataclass
import os

from tissue_masks import MASK_STAGES, MaskKey, check_cancel, generate_mask
from wsi_data import is_wsi, read_base_image


@dataclass
class LoadedBase:
    base: object
    lease: object = None
    mask_generated: bool = False

    def close(self):
        if self.lease is not None:
            self.lease.close()
            self.lease = None


def load_base(path, session, mask=None, cancel=None, progress=None, fraction=None):
    """Generate only if no explicit mask exists. Publish nothing until complete.

    progress reports stage names; fraction counts the completed read/mask steps.
    A native read has no intermediate callback, so progress holds during it.
    """
    def stage(text):
        check_cancel(cancel)
        if progress is not None:
            progress(text)
    def report(value):
        check_cancel(cancel)
        if fraction is not None:
            fraction(value)
    report(0.)
    stage('Loading slide image')
    if not is_wsi(path) or mask is not None:
        base = read_base_image(path, None if mask is None else mask.shape)
        check_cancel(cancel)
        report(1.)
        return LoadedBase(base)
    before = os.stat(path)
    key = None
    def source_ready(source):
        nonlocal key
        check_cancel(cancel)
        key = MaskKey.from_source(source)
        if (key.file_size, key.mtime_ns) != (before.st_size, before.st_mtime_ns):
            raise ValueError('WSI changed while opening; reload the slide.')
    base = read_base_image(path, source_ready=source_ready)
    check_cancel(cancel)
    if key is None:
        raise ValueError('The WSI reader did not provide its analysis geometry.')
    # Progress advances only when actual operations finish, never on a timer.
    # The read is one completed step followed by the mask's native operations.
    steps = 1+len(MASK_STAGES)
    report(1/steps)
    stage('Preparing tissue mask')
    def mask_stage(text):
        # The shared factory uses the session's cancellation token. One cancelled
        # consumer must not abort generation needed by another waiting consumer.
        if progress is not None:
            progress(text)
        if fraction is not None:
            fraction((1+MASK_STAGES.index(text))/steps)
    generated = False
    def factory(shared):
        nonlocal generated
        result = generate_mask(base,key,shared,mask_stage)
        generated = True
        return result
    lease = session.acquire(key,factory,cancel)
    try:
        check_cancel(cancel)
        report(1.)
        return LoadedBase(base,lease,mask_generated=generated)
    except BaseException:
        lease.close()
        raise


@dataclass
class LoadedStudy:
    image: LoadedBase
    reconstructed: tuple

    def close(self):
        self.image.close()


def load_library_study(wsi_path, csv_path, session, cancel=None, progress=None, fraction=None):
    """One queued transaction, including CSV reconstruction; no intermediate UI."""
    import cv2
    import numpy as np
    from engine import reconstruct
    from wsi_data import MAPPING_PARAMETERS, validate_mapping_csv, validate_slide_names
    def stage(text):
        if progress is not None:
            progress(text)
    def report(value):
        if fraction is not None:
            fraction(value)
    check_cancel(cancel)
    report(0.)
    stage('Checking slide and mapping')
    validate_slide_names({'base':wsi_path,'csv':csv_path})
    validate_mapping_csv(csv_path)
    before = os.stat(csv_path)
    report(.05)
    image = load_base(wsi_path, session, cancel=cancel, progress=progress,
                      fraction=lambda done:report(min(.6,.05+.55*done)))
    try:
        if image.lease is None:
            raise ValueError('Library slides must provide a generated WSI mask.')
        mask = image.lease.result.pixels
        stage('Reconstructing distance map')
        def reconstruction_progress(done):
            check_cancel(cancel)
            report(.6+.35*done)
        result = reconstruct(csv_path, mask.shape, *MAPPING_PARAMETERS.values(), progress=reconstruction_progress)
        distance, raw_blur, distances, labels, skipped, patches = result
        report(.95)
        stage('Applying tissue mask')
        raw_blur[mask == 0] = False
        blur = cv2.morphologyEx(raw_blur.astype(np.uint8), cv2.MORPH_CLOSE,
                                np.ones((15,15),np.uint8), iterations=2) > 0
        report(.99)
        stage('Finalizing slide')
        after = os.stat(csv_path)
        if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
            raise ValueError('Mapping CSV changed during loading; reload the slide.')
        image.lease.result.key.verify_source()
        check_cancel(cancel)
        report(1.)
        return LoadedStudy(image, (distance,blur,distances,labels,skipped,patches))
    except BaseException:
        image.close()
        raise
