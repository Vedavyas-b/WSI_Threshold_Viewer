"""WSI inputs: reading images, matching WSI names and checking mapping CSVs. No Qt."""
import csv
from pathlib import Path

import numpy as np
from PIL import Image

# Study-wide settings remain part of reconstruction, scoring and export.
MAPPING_PARAMETERS = {
    'Patch size': 224,
    'Stride': 112,
    'Analysis magnification': 40.,
    'Mask magnification': 2.5,
}
INPUT_NAMES = {'base':'Base image','mask':'Tissue mask','csv':'Mapping CSV'}
IMAGE_EXTENSIONS = {'.png','.jpg','.jpeg','.tif','.tiff'}


def read_image(path,mode):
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
