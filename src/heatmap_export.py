"""Anomaly percentage, saved visualization PNGs and settings CSV rows. No Qt."""
import csv
import re
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from engine import scores
from analysis_settings import DEFAULT, mapping_parameters

ANOMALY_CUTOFF = .25


def anomaly_percentage(distances,labels,lower,upper):
    """The percentage of label-0 patches scoring above the cutoff, or None without any."""
    valid = distances[labels==0]
    return 100*np.mean(scores(valid,lower,upper)>ANOMALY_CUTOFF) if len(valid) else None


def anomaly_score(distances,labels,lower,upper):
    """The mean score (0 to 1) of the label-0 patches, or None without any."""
    valid = distances[labels==0]
    return float(np.mean(scores(valid,lower,upper))) if len(valid) else None


ZOOM_SIDE_LIMIT = 6000   # the longest side of a saved zoomed region, in pixels
# Save (Ctrl+S) and Copy View: the whole picture's longest side, about a large screen.
# Save Full-Resolution PNG (Ctrl+Shift+S) has no such limit.
VIEW_SIDE_LIMIT = 2560


def zoom_factor(height,width,scale,limit=ZOOM_SIDE_LIMIT):
    """How much zoomed_region enlarges a height x width crop at scale: never below
    the image's own pixels, and its longest side within limit."""
    return max(1.,min(float(scale),limit/max(height,width)))


def shrunk(base,layer,limit):
    """base (RGB) and layer (RGBA heatmap, or None) made smaller together so the longest
    side is at most limit; unchanged when already within it. The slide is averaged
    (smooth); the heatmap keeps whole pixels, so its squares and the tissue edge stay
    sharp. Returns (base, layer, factor)."""
    height,width = base.shape[:2]
    if max(height,width) <= limit:
        return base,layer,1.
    factor = limit/max(height,width)
    size = (max(1,round(width*factor)),max(1,round(height*factor)))
    small = cv2.resize(base,size,interpolation=cv2.INTER_AREA)
    if layer is not None:
        layer = cv2.resize(layer,size,interpolation=cv2.INTER_NEAREST)
    return small,layer,factor


def zoomed_region(image,region,scale,limit=ZOOM_SIDE_LIMIT,height=None):
    """The part of image inside region (x0, y0, x1, y1, in image pixels), enlarged by
    scale (the view's zoom; screen pixels per image pixel) so the PNG shows it about as
    large as on screen. Pixels are repeated, never blended, so heatmap squares stay
    sharp; it is never made smaller than the image's own pixels, and its longest side
    stays within limit. With height, it is enlarged to that height instead (see
    matched_height)."""
    x0,y0,x1,y1 = region
    crop = image[y0:y1,x0:x1]
    crop_height,crop_width = crop.shape[:2]
    if not crop_height or not crop_width:
        return crop.copy()
    factor = (max(1.,height/crop_height) if height else
              zoom_factor(crop_height,crop_width,scale,limit))
    if factor <= 1:
        return crop.copy()
    rows = np.minimum((np.arange(round(crop_height*factor))/factor).astype(int),crop_height-1)
    cols = np.minimum((np.arange(round(crop_width*factor))/factor).astype(int),crop_width-1)
    return crop[rows][:,cols]


def matched_height(regions,limit=ZOOM_SIDE_LIMIT):
    """One height for zoomed crops saved side by side, so they line up without white
    below the shorter one: the tallest as zoomed_region would make it, lowered if
    another crop would pass limit (crops are never shrunk, so in that extreme a
    taller crop keeps its own height). regions: [((x0, y0, x1, y1), scale), ...]."""
    sizes = [(y1-y0,x1-x0,scale) for (x0,y0,x1,y1),scale in regions if y1 > y0 and x1 > x0]
    if not sizes:
        return None
    tallest = max(round(height*zoom_factor(height,width,scale,limit)) for height,width,scale in sizes)
    within = min(limit*height/max(height,width) for height,width,_ in sizes)
    return max(1,round(min(tallest,within)))


# A WSI named by a UUID and a number, e.g. 201e0e6b-0f9d-9b85-9db4-f3d8c140137f_173109.
UUID_NAME = re.compile(r'^([0-9a-fA-F]{8})-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(_.+)?$')


def short_name(name):
    """A WSI name as written in saved file names: a UUID name keeps its first block
    and its number (201e0e6b_173109); other names stay as they are. The full name
    is still in the PNG caption and the shared view."""
    found = UUID_NAME.match(name)
    return found.group(1)+(found.group(2) or '') if found else name


def saved_name(names,settings):
    """The name of a saved PNG or view, without its extension: each WSI followed by
    its own thresholds, and settings that are the same on both sides named once.

    names: the distinct WSI names (one when both sides show the same WSI);
    settings: [(lower, upper)] for each shown image. For example:
        201e0e6b_173109_LT500_UT580                                    one image
        201e0e6b_173109_vs_8d7d88e7_141958_LT500_UT580                 two WSIs, same thresholds
        201e0e6b_173109_LT500_UT580_vs_8d7d88e7_141958_LT700_UT780     two WSIs, different thresholds
        201e0e6b_173109_LT500_UT580_vs_LT700_UT780                     one WSI, different thresholds
    """
    names = [short_name(name) for name in names]
    labels = [f'LT{lower:g}_UT{upper:g}' for lower,upper in settings]
    if len(set(labels)) <= 1:
        return '_vs_'.join(names)+(f'_{labels[0]}' if labels else '')
    if len(names) == 1:
        return f'{names[0]}_{labels[0]}_vs_{labels[1]}'
    return f'{names[0]}_{labels[0]}_vs_{names[1]}_{labels[1]}'


def save_visualization(path,image):
    """Write the visualization as a plain PNG, without metadata."""
    Image.fromarray(image).save(path,format='PNG')


def unique_path(path):
    """path, or the first free name_1, name_2, ... beside it, so nothing is overwritten."""
    path = Path(path)
    candidate,number = path,1
    while candidate.exists():
        candidate = path.with_name(f'{path.stem}_{number}{path.suffix}')
        number += 1
    return candidate


def settings_row(paths,setting,lower,upper,opacity,anomaly=None,patches=None,exported_by='',exported_at='',
                 mask_provenance=None,score=None,title='',analysis=DEFAULT,blur=None):
    """One row of the settings CSV: a WSI's inputs, one threshold setting, the image's
    title, its results (anomaly percentage, anomaly score and non-overlapping patches),
    its mapping run's magnification and stride (analysis) and who exported it when."""
    return dict(base=paths['base'],mask=paths.get('mask',''),mapping=paths['csv'],setting=setting,title=title,
                LT=lower,UT=upper,anomaly_percent='' if anomaly is None else round(float(anomaly),4),
                anomaly_score='' if score is None else round(float(score),4),
                blur_percent='' if blur is None else round(float(blur),4),
                nonoverlapping_patches='' if patches is None else patches,
                cutoff=ANOMALY_CUTOFF,opacity=opacity,**mapping_parameters(analysis),
                exported_by=exported_by,exported_at=exported_at,
                mask_origin='generated' if mask_provenance else 'file',
                mask_profile=mask_provenance.get('profile','') if mask_provenance else '',
                mask_pixel_hash=mask_provenance.get('pixel_hash','') if mask_provenance else '')


def write_settings_csv(path,rows):
    with open(path,'w',newline='',encoding='utf-8') as handle:
        writer = csv.DictWriter(handle,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
