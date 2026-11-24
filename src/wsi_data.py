"""WSI inputs: reading images, matching WSI names and checking mapping CSVs. No Qt."""
import csv
import logging
from pathlib import Path

import numpy as np
from PIL import Image
from mask_pixels import read_binary_mask

# Study-wide settings remain part of reconstruction, scoring and export.
MAPPING_PARAMETERS = {
    'Patch size': 224,
    'Stride': 112,
    'Analysis magnification': 40.,
    'Mask magnification': 2.5,
}
INPUT_NAMES = {'base':'Base image','mask':'Tissue mask','csv':'Mapping CSV'}
IMAGE_EXTENSIONS = {'.png','.jpg','.jpeg','.tif','.tiff'}
WSI_EXTENSIONS = {'.svs','.ndpi'}
BASE_IMAGE_FILTER = 'Base images (*.png *.jpg *.jpeg *.tif *.tiff)'
# Saved-view recovery must still locate either kind of original source.
BASE_FILTER = 'Images or WSI (*.png *.jpg *.jpeg *.tif *.tiff *.svs *.ndpi)'
MASK_FILTER = 'Images (*.png *.jpg *.jpeg *.tif *.tiff)'


class WsiImage(np.ndarray):
    """Analysis pixels with immutable source geometry for detail viewing."""


def is_wsi(path):
    return Path(path).suffix.lower() in WSI_EXTENSIONS


def read_base_image(path,mask_shape=None,source_ready=None):
    """Read a raster or a complete stored analysis-level WSI image, not sharp tiles.

    Stage 1 supports the existing 40x-to-2.5x analysis geometry only. Never
    resample a mask, guess a crop, or fall back to reading all of level zero.
    """
    if not is_wsi(path):
        return read_image(path,'RGB')
    try:
        import openslide
    except (ImportError,OSError) as exc:
        raise ValueError('Direct WSI reading requires OpenSlide. When running from source, install '
                         'requirements.txt into the Windows environment, then restart the app.') from exc
    with openslide.OpenSlide(str(path)) as slide:
        try:
            objective = float(slide.properties.get(openslide.PROPERTY_NAME_OBJECTIVE_POWER,''))
        except (TypeError,ValueError):
            objective = float('nan')
        if not np.isfinite(objective) or abs(objective-MAPPING_PARAMETERS['Analysis magnification']) > .01:
            raise ValueError('Direct WSI reading requires a WSI reporting a 40x objective for the current analysis settings. '
                             'Use the existing analysis PNG when magnification is missing or different.')
        target = objective/MAPPING_PARAMETERS['Mask magnification']
        candidates = []
        for level,(size,downsample) in enumerate(zip(slide.level_dimensions,slide.level_downsamples)):
            if level == 0 or not np.isfinite(downsample) or downsample <= 0:
                continue
            # Small discrepancies come from integer pyramid dimensions. Do not
            # accept a completely different level just because a mask fits it.
            ratios = (downsample,slide.dimensions[0]/size[0],slide.dimensions[1]/size[1])
            if any(abs(ratio/target-1) > .01 for ratio in ratios):
                continue
            if mask_shape is not None and tuple(size) != (mask_shape[1],mask_shape[0]):
                continue
            candidates.append((abs(downsample-target),level,size))
        if not candidates:
            raise ValueError('No stored approximately 2.5x WSI level matches the existing mask/analysis geometry. '
                             'Use the original analysis PNG and matching mask. Cropped or rotated masks are not supported.')
        _,level,size = min(candidates)
        if size[0]*size[1] > 120_000_000:
            raise ValueError('The WSI analysis level exceeds the 120-million-pixel memory limit. '
                             'Use the existing PNG workflow.')
        from wsi_source import WsiSource
        source = WsiSource(str(path),tuple(slide.dimensions),tuple(slide.level_dimensions),
                           tuple(slide.level_downsamples),tuple(size))
        if source_ready is not None:
            source_ready(source)  # identity/cancellation before pixel allocation
        logging.getLogger('app.load').info('Reading WSI analysis level %d: %d x %d px (downsample %.6g)\n%s',
                                           level,size[0],size[1],slide.level_downsamples[level],path)
        with slide.read_region((0,0),level,size) as rgba:
            with Image.new('RGB',size,'white') as rgb:
                with rgba.getchannel('A') as alpha:
                    rgb.paste(rgba,mask=alpha)
                array = np.array(rgb).view(WsiImage)
                array.wsi_source = source
                return array


def read_study_images(paths):
    mask = read_image(paths['mask'],'L')
    base = read_base_image(paths['base'],mask.shape)
    if base.shape[:2] != mask.shape:
        raise ValueError('Base image and tissue mask dimensions must match. Use the base image at mask magnification.')
    return base,mask


def read_image(path,mode):
    if mode == 'L':
        return read_binary_mask(path)
    with Image.open(path) as image:
        return np.array(image.convert(mode))


def slide_name(path):
    name = Path(path).name
    extensions = {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.svs', '.ndpi',
                  '.mrxs', '.vsi', '.scn', '.bif', '.czi', '.qptiff', '.webp', '.bmp'}
    while Path(name).suffix.lower() in extensions:
        name = Path(name).stem
    return name


def input_slide_id(path,kind):
    # Only remove known format suffixes and the mask's conventional marker.
    name = Path(path).name
    if kind == 'csv' and Path(name).suffix.lower() == '.csv':
        name = Path(name).stem
    name = slide_name(name)
    if kind == 'mask' and name.lower().endswith('_mask'):
        name = slide_name(name[:-5])
    return name.casefold()


def validate_slide_names(paths):
    identities = {kind: input_slide_id(path,kind) for kind,path in paths.items()}
    if any(not value for value in identities.values()) or len(set(identities.values())) > 1:
        files = '\n'.join(f'{kind}: {Path(path).name}' for kind,path in paths.items())
        raise ValueError('WSI names must match. Select a base image, tissue mask and mapping CSV '
                         'from the same WSI.\n\n' + files)


def validate_mapping_csv(path):
    with open(path,newline='',encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if not {'Imgs','distance','Labels'} <= set(reader.fieldnames or []):
            raise ValueError('CSV requires Imgs, distance and Labels columns.')
        if next(reader,None) is None:
            raise ValueError('CSV contains no patches.')
