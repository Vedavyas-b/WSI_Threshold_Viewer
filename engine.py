"""CSV reconstruction matching airaanom's main inference pipeline."""
import csv
import io
import math
import os
from pathlib import Path
import numpy as np
import cv2


def grid_position(image_name):
    """Row and column from an Imgs value such as 'tiles/12_34.png'."""
    image_name = image_name.replace('\\', '/')
    name = image_name.rpartition('/')[2]
    if not name or name in ('.', '..') or ':' in name:
        stem = Path(image_name).stem        # unusual paths: let pathlib decide
    else:
        dot = name.rfind('.')               # same rule as Path.stem
        stem = name[:dot] if 0 < dot < len(name)-1 else name
    y, x = map(int, stem.split('_'))
    return y, x


MAPPING_COLUMNS_ERROR = 'CSV requires Imgs and distance columns.'
# How a laplacian_label of 1 is read: as a blurred patch, like Labels 3, 4 and 5.
BLUR_LABEL = 3.


def laplacian_label(text):
    """A laplacian_label value as a Labels value: 0 (clean) stays 0, 1 (blurred) is BLUR_LABEL."""
    value = float(text)
    if value not in (0., 1.):
        raise ValueError(f'laplacian_label {text!r} is neither 0 nor 1')
    return BLUR_LABEL if value else 0.


def mapping_labels(fieldnames):
    """How a mapping CSV with these columns gives each patch's label:
    (column, read, wanted), where read(text) turns a cell into a Labels value and
    wanted describes a valid cell for error messages.

    Labels (or new_Labels, in threshold-analysis exports) is read as it is:
    0 a clean patch, 3, 4 and 5 blur or QC. CSVs from the rare-normal-suppression
    pipeline have laplacian_label instead (0 clean, 1 blurred); it is read as
    label 0 or BLUR_LABEL, so both formats load, score and grey blur alike. A
    CSV with both uses Labels. A CSV with neither (older runs: Imgs, ood, distance)
    has no blur or QC: column and read are None and every patch is clean (0).
    Other columns (ood, distance_raw, ...) are ignored.
    """
    names = set(fieldnames or [])
    if not {'Imgs', 'distance'} <= names:
        raise ValueError(MAPPING_COLUMNS_ERROR)
    if 'Labels' in names:
        column = 'new_Labels' if 'new_Labels' in names else 'Labels'
        return column, float, f'numbers in distance and {column}'
    if 'laplacian_label' in names:
        return 'laplacian_label', laplacian_label, 'a number in distance and a 0 or 1 in laplacian_label'
    return None, None, 'a number in distance'


def reconstruct(path, shape, patch=224, stride=112, mag=40., mask_mag=2.5, progress=None):
    """Average overlapping patch distances into a map the size of shape.

    Patch labels come from Labels, new_Labels or laplacian_label, or are all 0 for a
    CSV without them (see mapping_labels).
    progress, if given, is called with the fraction done (0 to 1), based on
    how much of the CSV has been read.
    """
    report = progress or (lambda fraction: None)
    if not (patch >= stride > 0 and mag > 0 and mask_mag > 0):
        raise ValueError('Require patch >= stride > 0 and positive magnifications.')
    scale = mask_mag / mag
    tile = int(patch * scale)
    if tile < 1:
        raise ValueError('Patch is smaller than one mask pixel.')
    h, w = shape
    H, W = ((h + 255)//256)*256, ((w + 255)//256)*256
    # Anchor a non-overlapping subgrid at the first non-negative patch origin.
    offset = (patch-stride)//2
    first_index = (offset+stride-1)//stride
    grid_step = (patch+stride-1)//stride

    # Parse every row once. A bad row stops parsing; it is reported after any
    # out-of-bounds patch in an earlier row, matching row-by-row processing.
    grid_y, grid_x, distances, labels = [], [], [], []
    parse_error = None
    # Read through a binary file so progress can follow the bytes read; the
    # text decoding is the same as open(path, newline='', encoding='utf-8-sig').
    with open(path, 'rb') as raw, io.TextIOWrapper(raw, encoding='utf-8-sig', newline='') as handle:
        size = max(os.fstat(raw.fileno()).st_size, 1)
        reader = csv.DictReader(handle)
        label_column, read_label, wanted = mapping_labels(reader.fieldnames)
        # Threshold-analysis exports retain original labels but provide revised
        # labels and average all raw distances (threshold_analysis.py).
        revised = label_column == 'new_Labels'
        for line, row in enumerate(reader, 2):
            try:
                y, x = grid_position(row['Imgs'])
                d = float(row['distance'])
                label = read_label(row[label_column]) if label_column else 0.
                if not math.isfinite(d) or not math.isfinite(label) or min(x,y) < 0:
                    raise ValueError('non-finite value or negative coordinate')
            except Exception as exc:
                # The exact cause stays in the log (as __cause__ in the traceback).
                parse_error = ValueError(f'Row {line} of the mapping CSV could not be read. Each row needs a patch '
                                         f'name in Imgs and {wanted}; check that row '
                                         'or export the CSV again.')
                parse_error.__cause__ = exc
                break
            grid_y.append(y)
            grid_x.append(x)
            distances.append(d)
            labels.append(label)
            if line % 5000 == 0:
                report(.85*min(raw.tell()/size, 1))
    report(.85)
    distances = np.array(distances, np.float64)
    labels = np.array(labels, np.float64)
    grid_y = np.array(grid_y, np.int64)
    grid_x = np.array(grid_x, np.int64)

    # Patch origins in mask pixels; truncation matches Python's int().
    shift = int((patch-stride)/2)
    y = np.trunc((grid_y*stride-shift)*scale).astype(np.int64)
    x = np.trunc((grid_x*stride-shift)*scale).astype(np.int64)
    inside = (y >= 0) & (x >= 0)
    skipped = int(np.count_nonzero(~inside))
    y, x, grid_y, grid_x = y[inside], x[inside], grid_y[inside], grid_x[inside]
    if np.any((y+tile > H) | (x+tile > W)):
        raise ValueError('CSV coordinates exceed the image. Check that the mapping CSV belongs to this WSI, '
                         'and that the magnification and stride match its mapping run.')
    if parse_error is not None:
        raise parse_error
    if not len(distances):
        raise ValueError('CSV contains no patches.')

    on_grid = ((grid_y >= first_index) & (grid_x >= first_index)
               & ((grid_y-first_index) % grid_step == 0)
               & ((grid_x-first_index) % grid_step == 0))
    nonoverlapping = np.unique(np.stack((grid_y[on_grid], grid_x[on_grid])), axis=1).shape[1]

    # Add each patch as +value at its top-left and bottom-right corners and
    # -value at the other two. Corners are listed per patch in the same order
    # as row-by-row processing, so every pixel sums identically.
    bad = np.isin(labels[inside], (3,4,5))
    value = distances[inside] if revised else np.where(bad, 0., distances[inside])
    rows = np.stack((y, y+tile, y, y+tile), axis=1).ravel()
    cols = np.stack((x, x, x+tile, x+tile), axis=1).ravel()
    signs = np.array((1, -1, -1, 1))
    total = np.zeros((H+1, W+1), np.float64)
    count = np.zeros((H+1, W+1), np.int32)
    blur = np.zeros((H+1, W+1), np.int32)
    for array, amount in ((total, value), (count, np.ones(len(y), np.int32)), (blur, bad.astype(np.int32))):
        np.add.at(array, (rows, cols), (amount[:, None]*signs).ravel().astype(array.dtype))
    report(.9)
    for array in (total,count,blur):
        np.cumsum(array, axis=0, out=array)
        np.cumsum(array, axis=1, out=array)
    np.divide(total, np.maximum(count,1), out=total)
    report(1.)
    return total[:h,:w].copy(), (blur[:h,:w]>0).copy(), distances, labels, skipped, nonoverlapping


def scores(values, lower, upper):
    if upper < lower:
        raise ValueError('Upper threshold must be at least the lower threshold.')
    if upper == lower:
        return (values >= upper).astype(float)
    return np.clip((values-lower)/(upper-lower),0,1)


def _bands(height):
    """Row slices for working through a slide in horizontal bands, so progress can
    be reported and large slides need less memory at once."""
    step = max(64, math.ceil(height/40))
    return [slice(top, min(top+step, height)) for top in range(0, height, step)]


def render_layer(mask, distance, blur, lower, upper, progress=None):
    """The heatmap colours as an RGBA layer: opaque inside the tissue mask, clear
    outside it. It does not depend on opacity: the view draws it over the base
    image with the overlay opacity, so changing opacity needs no new render.

    Rendered in horizontal bands so progress can be reported (fraction done,
    0 to 1). Every step works pixel by pixel, so the result is identical to
    rendering the whole slide at once.
    """
    if upper < lower:
        raise ValueError('Upper threshold must be at least the lower threshold.')
    layer = np.empty((*mask.shape, 4), np.uint8)
    height = distance.shape[0]
    for rows in _bands(height):
        _layer_rows(layer[rows], mask[rows], distance[rows], blur[rows], lower, upper)
        if progress is not None:
            progress(rows.stop/height)
    return layer


def _layer_rows(layer, mask, distance, blur, lower, upper):
    # Avoid NumPy's costly boolean-indexed RGB work: one floating-point work
    # array, and OpenCV for the colour map, keep both time and peak RAM down.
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
    layer[:,:,:3] = cv2.cvtColor(heat, cv2.COLOR_BGR2RGB)
    layer[:,:,3] = (mask != 0).astype(np.uint8)*255


def coarse_inputs(mask, distance, blur, pixels=1_500_000):
    """Every n-th row and column of the mask, distance map and blur map, so that
    about pixels remain: a quick heatmap while a threshold handle is dragged."""
    step = max(1, math.ceil(math.sqrt(mask.shape[0]*mask.shape[1]/pixels)))
    return tuple(np.ascontiguousarray(array[::step, ::step]) for array in (mask, distance, blur))


def blend(base, layer, opacity):
    """The layer over the base image at opacity, as one RGB image: what the view
    shows, for Save Visualization PNG. Inside the mask each pixel is
    base*(1-opacity) + heat*opacity; outside it the base is unchanged."""
    result = base.copy()
    for rows in _bands(layer.shape[0]):
        band = layer[rows]
        heat = np.ascontiguousarray(band[:,:,:3])
        alpha = np.ascontiguousarray(band[:,:,3])
        blended = cv2.addWeighted(base[rows], 1-opacity, heat, opacity, 0)
        result[rows] = cv2.copyTo(blended, alpha, result[rows])
    return result


def render(base, mask, distance, blur, lower, upper, opacity, progress=None):
    """The heatmap over the base image inside the tissue mask, as one RGB image."""
    return blend(base, render_layer(mask, distance, blur, lower, upper, progress), opacity)
