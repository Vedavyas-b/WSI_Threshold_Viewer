"""Anomaly percentage, saved visualizations with their metadata, and settings CSV rows. No Qt."""
import csv
from datetime import datetime
from pathlib import Path

import numpy as np
from PIL import Image
from PIL.PngImagePlugin import PngInfo

from engine import scores
from wsi_data import MAPPING_PARAMETERS

ANOMALY_CUTOFF = .25


def anomaly_percentage(distances,labels,lower,upper):
    """The percentage of label-0 patches scoring above the cutoff, or None without any."""
    valid = distances[labels==0]
    return 100*np.mean(scores(valid,lower,upper)>ANOMALY_CUTOFF) if len(valid) else None


def visualization_metadata(application,version,paths,lower,upper,anomaly,overlay_visible,opacity,
                           nonoverlapping_patches,total_patches,skipped,setting_b=None):
    """The analysis details saved with a visualization. setting_b is
    (lower, upper, anomaly) when two settings are compared."""
    metadata = dict(
        application=application,
        application_version=version,
        exported_at=datetime.now().astimezone().isoformat(timespec='seconds'),
        base_image=Path(paths['base']).name,
        tissue_mask=Path(paths['mask']).name,
        mapping_csv=Path(paths['csv']).name,
        lower_threshold=lower,
        upper_threshold=upper,
        anomaly_cutoff=ANOMALY_CUTOFF,
        anomaly_percentage='' if anomaly is None else round(anomaly,6),
        overlay_visible=overlay_visible,
        overlay_opacity=opacity,
        number_of_patches=nonoverlapping_patches,
        total_csv_patches=total_patches,
        patch_count_method='non-overlapping CSV subgrid anchored at 1_1; grid step 2',
        skipped_border_patches=skipped,
        **{key.lower().replace(' ','_'):value for key,value in MAPPING_PARAMETERS.items()},
    )
    if setting_b is not None:
        lower_b,upper_b,anomaly_b = setting_b
        metadata.update(comparison_layout='Setting A left; Setting B right',
                        lower_threshold_b=lower_b,upper_threshold_b=upper_b,
                        anomaly_percentage_b='' if anomaly_b is None else round(anomaly_b,6))
    return metadata


def save_visualization(path,image,metadata):
    """Write the PNG with embedded metadata and a readable _metadata.csv beside it.
    Returns the metadata CSV path."""
    png_info = PngInfo()
    for key,value in metadata.items():
        png_info.add_text(key,str(value))
    Image.fromarray(image).save(path,format='PNG',pnginfo=png_info)
    metadata_path = str(Path(path).with_name(Path(path).stem+'_metadata.csv'))
    with open(metadata_path,'w',newline='',encoding='utf-8') as handle:
        writer = csv.DictWriter(handle,fieldnames=metadata.keys())
        writer.writeheader()
        writer.writerow(metadata)
    return metadata_path


def settings_row(paths,setting,lower,upper,opacity):
    """One row of the settings CSV: a WSI's inputs and one threshold setting."""
    return dict(base=paths['base'],mask=paths['mask'],mapping=paths['csv'],setting=setting,
                LT=lower,UT=upper,cutoff=ANOMALY_CUTOFF,opacity=opacity,**MAPPING_PARAMETERS)


def write_settings_csv(path,rows):
    with open(path,'w',newline='',encoding='utf-8') as handle:
        writer = csv.DictWriter(handle,fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
