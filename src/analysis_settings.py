"""The magnification and stride of a mapping run, and where the viewer finds them. No Qt.

A mapping CSV names each patch by its place in the patch grid (row_col). Where that
patch lies on the slide depends on the run's analysis magnification and stride, so
the heatmap needs both to be drawn in the right place. The pipeline writes them to
config_knn.json beside the mapping folder; without one they are set by hand.
"""
import json
import math
from pathlib import Path
from typing import NamedTuple

PATCH_SIZE = 224
MASK_MAGNIFICATION = 2.5
MAGNIFICATIONS = (5., 10., 20., 40.)
CONFIG_NAME = 'config_knn.json'


class Analysis(NamedTuple):
    magnification: float
    stride: int


DEFAULT = Analysis(40., 112)


def magnification_text(magnification):
    return f'{magnification:g}x'


def describe(analysis):
    """'20x, stride 112'."""
    return f'{magnification_text(analysis.magnification)}, stride {analysis.stride}'


def number(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def problem(magnification,stride):
    """Why the viewer cannot draw a run with these settings, or None when it can."""
    if not number(magnification) or float(magnification) not in MAGNIFICATIONS:
        shown = magnification_text(magnification) if number(magnification) else repr(magnification)
        return (f'magnification {shown} is not one the viewer reads '
                f'({", ".join(magnification_text(m) for m in MAGNIFICATIONS)})')
    if not number(stride) or stride != int(stride) or not 1 <= stride <= PATCH_SIZE:
        return f'stride {stride!r} is not a whole number from 1 to {PATCH_SIZE}'
    return None


def checked(magnification,stride):
    """Analysis(magnification, stride), or ValueError saying why it cannot be used."""
    reason = problem(magnification,stride)
    if reason:
        raise ValueError(reason[0].upper()+reason[1:]+'.')
    return Analysis(float(magnification),int(stride))


def parameters(analysis):
    """(patch, stride, magnification, mask magnification), as engine.reconstruct takes them."""
    return PATCH_SIZE,analysis.stride,analysis.magnification,MASK_MAGNIFICATION


def mapping_parameters(analysis):
    """The settings by name, as the exported settings CSV lists them."""
    return {'Patch size':PATCH_SIZE,'Stride':analysis.stride,
            'Analysis magnification':analysis.magnification,'Mask magnification':MASK_MAGNIFICATION}


def configs_in(folder):
    """The run settings files in folder: config_knn.json first, then any other
    config_knn*.json (config_knn_full_bank_kidney.json), by name."""
    try:
        found = sorted((path for path in folder.iterdir()
                        if path.name.casefold().startswith('config_knn') and path.suffix.casefold() == '.json'
                        and path.is_file()),key=lambda path:(path.name.casefold() != CONFIG_NAME,path.name.casefold()))
    except OSError:
        return []
    return found


def config_path(csv_path):
    """The run's settings file (config_knn.json, or another config_knn*.json): beside
    the mapping CSV, or one folder up (beside the mapping folder, where the pipeline
    writes it). None when there is neither."""
    folder = Path(csv_path).parent
    for place in (folder,folder.parent):
        found = configs_in(place)
        if found:
            return found[0]
    return None


def last(value):
    """A setting the pipeline writes as a list, one per magnification: the patches are
    named and placed by the last (highest) one, as the pipeline stitches its maps."""
    if isinstance(value,list) and value:
        return value[-1]
    return value


def read_config(path):
    """The magnification and stride in a config_knn.json, or ValueError with the reason."""
    try:
        with open(path,encoding='utf-8-sig') as handle:
            data = json.load(handle)
    except (OSError,UnicodeDecodeError,json.JSONDecodeError) as exc:
        raise ValueError('it could not be read') from exc
    if not isinstance(data,dict):
        raise ValueError('it does not hold the run settings')
    if data.get('magnification') is None or data.get('stride') is None:
        # Runs that keep them in a separate organ config list neither here.
        raise ValueError('it does not list the magnification and stride')
    magnification = last(data['magnification'])
    size = last(data.get('model_input_sizes',data.get('model_input_size')))
    if size is not None and size != PATCH_SIZE:
        raise ValueError(f'its patch size is {size!r}; the viewer reads {PATCH_SIZE} only')
    mask = data.get('mask_available_at')
    if mask is not None and (not number(mask) or not math.isclose(mask,MASK_MAGNIFICATION)):
        raise ValueError(f'its masks are at {mask!r}x; the viewer reads {MASK_MAGNIFICATION:g}x masks only')
    reason = problem(magnification,data.get('stride'))
    if reason:
        raise ValueError(reason)
    return checked(magnification,data['stride'])


def for_csv(csv_path):
    """What the run of a mapping CSV says: (analysis, config path, None) from a usable
    config_knn.json; (None, config path, reason) when it cannot be used; (None, None,
    None) when there is none."""
    path = config_path(csv_path)
    if path is None:
        return None,None,None
    try:
        return read_config(path),str(path),None
    except ValueError as exc:
        return None,str(path),str(exc)


def settings_for(csv_path,fallback):
    """(analysis, source, note) for a slide given csv_path: its run's config_knn.json
    when usable (source is its path), else fallback with source None; note says why a
    config_knn.json that was found is not used. Reads one small file."""
    found,path,reason = for_csv(csv_path)
    if found is not None:
        return found,path,None
    return fallback,None,(f'{CONFIG_NAME} not used ({reason}): {path}' if reason else None)


def read_thresholds(path):
    """(lower, upper) from a run's settings file, only when it says custom_th: true
    (threshold_in_percentile false: percentiles are not distances), else ValueError
    with the reason."""
    try:
        with open(path,encoding='utf-8-sig') as handle:
            data = json.load(handle)
    except (OSError,UnicodeDecodeError,json.JSONDecodeError) as exc:
        raise ValueError('it could not be read') from exc
    if not isinstance(data,dict) or data.get('custom_th') is not True:
        raise ValueError('custom_th is not true')
    if data.get('threshold_in_percentile') is True:
        raise ValueError('its thresholds are percentiles')
    lower,upper = data.get('th_lower'),data.get('th_upper')
    if not number(lower) or not number(upper) or lower < 0 or upper < lower:
        raise ValueError('th_lower and th_upper are not two thresholds, lower first')
    return float(lower),float(upper)


def thresholds_for(csv_path):
    """What the run of a mapping CSV gives as thresholds: ((lower, upper), config path,
    None), or (None, config path or None, reason)."""
    path = config_path(csv_path)
    if path is None:
        return None,None,f'no {CONFIG_NAME}'
    try:
        return read_thresholds(path),str(path),None
    except ValueError as exc:
        return None,str(path),str(exc)
