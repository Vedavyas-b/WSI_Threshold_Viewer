"""CSV reconstruction matching airaanom's main inference pipeline."""
import csv
from pathlib import Path
import numpy as np
import cv2


def reconstruct(path, shape, patch=224, stride=112, mag=40., mask_mag=2.5):
    if not (patch >= stride > 0 and mag > 0 and mask_mag > 0):
        raise ValueError('Require patch >= stride > 0 and positive magnifications.')
    scale = mask_mag / mag
    tile = int(patch * scale)
    if tile < 1:
        raise ValueError('Patch is smaller than one mask pixel.')
    h, w = shape
    H, W = ((h + 255)//256)*256, ((w + 255)//256)*256
    total = np.zeros((H+1, W+1), np.float64)
    count = np.zeros((H+1, W+1), np.int32)
    blur = np.zeros((H+1, W+1), np.int32)
    distances, labels = [], []
    skipped = 0
    # Anchor a non-overlapping subgrid at the first non-negative patch origin.
    offset = (patch-stride)//2
    first_index = (offset+stride-1)//stride
    grid_step = (patch+stride-1)//stride
    nonoverlapping = set()
    with open(path, newline='', encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if not {'Imgs', 'distance', 'Labels'} <= set(reader.fieldnames or []):
            raise ValueError('CSV requires Imgs, distance and Labels columns.')
        # Threshold-analysis exports retain original labels but provide revised
        # labels and average all raw distances (threshold_analysis.py).
        revised = 'new_Labels' in reader.fieldnames
        label_column = 'new_Labels' if revised else 'Labels'
        for line, row in enumerate(reader, 2):
            try:
                y, x = map(int, Path(row['Imgs'].replace('\\', '/')).stem.split('_'))
                d, label = float(row['distance']), float(row[label_column])
                if not np.isfinite(d) or not np.isfinite(label) or min(x,y) < 0:
                    raise ValueError('non-finite value or negative coordinate')
            except Exception as exc:
                raise ValueError(f'Invalid CSV row {line}: {exc}') from exc
            distances.append(d)
            labels.append(label)
            grid_y,grid_x = y,x
            y = int((y*stride-int((patch-stride)/2))*scale)
            x = int((x*stride-int((patch-stride)/2))*scale)
            if min(y,x) < 0:
                skipped += 1
                continue
            if y+tile > H or x+tile > W:
                raise ValueError('CSV coordinates exceed the image. Check patch, stride and magnifications.')
            if (grid_y >= first_index and grid_x >= first_index
                    and (grid_y-first_index) % grid_step == 0
                    and (grid_x-first_index) % grid_step == 0):
                nonoverlapping.add((grid_y,grid_x))
            bad = label in (3,4,5)
            for array, value in ((total, 0. if bad and not revised else d), (count, 1), (blur, int(bad))):
                array[y,x] += value
                array[y+tile,x] -= value
                array[y,x+tile] -= value
                array[y+tile,x+tile] += value
    if not distances:
        raise ValueError('CSV contains no patches.')
    for array in (total,count,blur):
        np.cumsum(array, axis=0, out=array)
        np.cumsum(array, axis=1, out=array)
    np.divide(total, np.maximum(count,1), out=total)
    return total[:h,:w].copy(), (blur[:h,:w]>0).copy(), np.array(distances), np.array(labels), skipped, len(nonoverlapping)


def scores(values, lower, upper):
    if upper < lower:
        raise ValueError('Upper threshold must be at least the lower threshold.')
    if upper == lower:
        return (values >= upper).astype(float)
    return np.clip((values-lower)/(upper-lower),0,1)


def render(base, mask, distance, blur, lower, upper, opacity):
    # Render full-size slide thumbnails without NumPy's costly boolean-indexed
    # RGB blending.  Keeping one reusable floating-point work array and using
    # OpenCV for blending/copying substantially reduces both time and peak RAM.
    if upper < lower:
        raise ValueError('Upper threshold must be at least the lower threshold.')
    if upper == lower:
        colour_values = (distance >= upper).astype(np.uint8)
        colour_values *= 255
    else:
        scaled = np.subtract(distance, lower)
        scaled *= 255. / (upper-lower)
        np.clip(scaled, 0, 255, out=scaled)
        colour_values = scaled.astype(np.uint8)
    heat = cv2.applyColorMap(colour_values, cv2.COLORMAP_JET)
    heat[blur] = (127,127,127)
    heat = cv2.cvtColor(heat, cv2.COLOR_BGR2RGB)
    result = base.copy()
    blended = cv2.addWeighted(base, 1-opacity, heat, opacity, 0)
    cv2.copyTo(blended, mask, result)
    return result
