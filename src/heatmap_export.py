"""Anomaly percentage, saved visualization PNGs and settings CSV rows. No Qt."""
import csv
from pathlib import Path

import numpy as np
from PIL import Image

from engine import scores
from wsi_data import MAPPING_PARAMETERS

ANOMALY_CUTOFF = .25


def anomaly_percentage(distances,labels,lower,upper):
    """The percentage of label-0 patches scoring above the cutoff, or None without any."""
    valid = distances[labels==0]
    return 100*np.mean(scores(valid,lower,upper)>ANOMALY_CUTOFF) if len(valid) else None


def anomaly_score(distances,labels,lower,upper):
    """The mean score (0 to 1) of the label-0 patches, or None without any."""
    valid = distances[labels==0]
    return float(np.mean(scores(valid,lower,upper))) if len(valid) else None


def threshold_label(settings):
    """The thresholds as named in saved files, e.g. LT500_UT580, or
    A_LT500_UT580_B_LT510_UT590 for a comparison. Identical settings are named
    once, so PNGs and views follow the same rule. settings: [(lower, upper), ...]."""
    settings = [tuple(pair) for pair in settings]
    if len(set(settings)) == 1:
        settings = settings[:1]
    parts = [f'LT{lower:g}_UT{upper:g}' for lower,upper in settings]
    if len(parts) == 1:
        return parts[0]
    return '_'.join(f'{name}_{part}' for name,part in zip('AB',parts))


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
                 mask_provenance=None,score=None,title=''):
    """One row of the settings CSV: a WSI's inputs, one threshold setting, the image's
    title, its results (anomaly percentage, anomaly score and non-overlapping patches)
    and who exported it when."""
    return dict(base=paths['base'],mask=paths.get('mask',''),mapping=paths['csv'],setting=setting,title=title,
                LT=lower,UT=upper,anomaly_percent='' if anomaly is None else round(float(anomaly),4),
                anomaly_score='' if score is None else round(float(score),4),
                nonoverlapping_patches='' if patches is None else patches,
                cutoff=ANOMALY_CUTOFF,opacity=opacity,**MAPPING_PARAMETERS,
                exported_by=exported_by,exported_at=exported_at,
                mask_origin='generated' if mask_provenance else 'file',
                mask_profile=mask_provenance.get('profile','') if mask_provenance else '',
                mask_pixel_hash=mask_provenance.get('pixel_hash','') if mask_provenance else '')


def write_settings_csv(path,rows):
    with open(path,'w',newline='',encoding='utf-8') as handle:
        writer = csv.DictWriter(handle,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
