"""The magnification and stride of a mapping run, and where the viewer finds them. No Qt.

A mapping CSV names each patch by its place in the patch grid (row_col). Where that
patch lies on the slide depends on the run's analysis magnification and stride, so
the heatmap needs both to be drawn in the right place. The pipeline writes them to
config_knn.json beside the mapping folder (or a settings file the user named, see
run_names); without one they are set by hand.

Some runs keep them, and the thresholds, in an organ settings file instead
(organ_config_ivfpq.json: {"liver": {"thresholds": [500, 650], "magnification": [20, 40],
"stride": 112, ...}, ...}); the run's settings file then names its organ ("organ":
"liver"). That file is looked for beside the settings file and in the mapping folder
only, never at a path a settings file names (organ_settings).
"""
import json
import math
from pathlib import Path
from typing import NamedTuple

from run_names import ORGAN_FILES, SETTINGS_FILES, names, rank

PATCH_SIZE = 224
MASK_MAGNIFICATION = 2.5
MAGNIFICATIONS = (5., 10., 20., 40.)
CONFIG_NAME = 'config_knn.json'


class Analysis(NamedTuple):
    magnification: float
    stride: int


class Organ(NamedTuple):
    """What a run's organ settings file gives: the organ, its values for the keys asked
    for (None when it has no such key), and the files that give them (all agree)."""
    name: str
    values: dict
    paths: tuple

    def describe(self):
        """'organ_config_ivfpq.json (liver)'."""
        return f'{self.paths[0].name} ({self.name})'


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
    config_knn*.json (config_knn_full_bank_kidney.json), then the names this user added
    (run_names), each by name."""
    try:
        found = [(rank(SETTINGS_FILES,path.name),path) for path in Path(folder).iterdir()
                 if path.suffix.casefold() == '.json' and path.is_file()]
    except OSError:
        return []
    return [path for order,path in sorted(
        ((order,path) for order,path in found if order is not None),
        key=lambda item:(item[1].name.casefold() != CONFIG_NAME,item[0],item[1].name.casefold()))]


def settings_candidates(folders):
    """The .json files in folders that hold usable run settings (magnification and
    stride) but are not found by the settings file names: the ones a user might add."""
    found = []
    for folder in folders:
        try:
            paths = sorted(Path(folder).iterdir(),key=lambda path:path.name.casefold())
        except OSError:
            continue
        for path in paths:
            if path.suffix.casefold() != '.json' or rank(SETTINGS_FILES,path.name) is not None:
                continue
            try:
                if path.is_file():
                    read_config(path)
            except (OSError,ValueError):
                continue
            if path.name.casefold() not in {other.name.casefold() for other in found}:
                found.append(path)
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
    """A setting the pipeline writes as a list, one per magnification (model_input_sizes):
    its last entry."""
    if isinstance(value,list) and value:
        return value[-1]
    return value


def highest(value):
    """A magnification the pipeline writes as a list ([20, 40], [5, 10]): the highest,
    by which the patches are named and placed, in whatever order the list is written.
    A list with anything but numbers is returned as it is (problem then says so)."""
    if isinstance(value,list) and value:
        return max(value) if all(number(entry) for entry in value) else value
    return value


def load(path):
    """A settings file's JSON, or ValueError."""
    try:
        with open(path,encoding='utf-8-sig') as handle:
            return json.load(handle)
    except (OSError,UnicodeDecodeError,json.JSONDecodeError) as exc:
        raise ValueError('it could not be read') from exc


def search_folders(config,csv_path):
    """Where a run's organ settings file is looked for: beside its settings file, then
    in the mapping folder (the CSV's), each once."""
    folders = [Path(config).parent]
    if csv_path is not None and Path(csv_path).parent != folders[0]:
        folders.append(Path(csv_path).parent)
    return folders


def organ_files(folders):
    """The organ settings files (*_ivfpq*.json, or a name this user added) in folders,
    in order: by folder, then by name."""
    found = []
    for folder in folders:
        try:
            paths = [path for path in Path(folder).iterdir()
                     if path.suffix.casefold() == '.json' and rank(ORGAN_FILES,path.name) is not None]
        except OSError:
            continue
        found += sorted((path for path in paths if path.is_file()),
                        key=lambda path:(rank(ORGAN_FILES,path.name),path.name.casefold()))
    return found


def organ_section(data,organ):
    """An organ settings file's section for organ (its key in any letter case), or None."""
    if not isinstance(data,dict):
        return None
    if isinstance(data.get(organ),dict):
        return data[organ]
    sections = [value for key,value in data.items()
                if isinstance(key,str) and key.strip().casefold() == organ.casefold()]
    return sections[0] if len(sections) == 1 and isinstance(sections[0],dict) else None


def organ_settings(data,folders,keys):
    """What the run's organ settings file gives for keys, from the top of its organ's
    section only (not, say, rare_normal_suppression's thresholds): (Organ, None);
    (None, reason) when the run's settings file (data, read) names an organ but no
    usable file is found; (None, None) when it names none.

    Files that are not JSON or have no section for the organ are passed over. When two
    files give different values, neither is used: the reason names both."""
    organ = data.get('organ') if isinstance(data,dict) else None
    if not isinstance(organ,str) or not organ.strip():
        return None,None
    organ = organ.strip()
    files = organ_files(folders)
    if not files:
        return None,f'no organ settings file ({", ".join(names(ORGAN_FILES))}) beside it or in mapping'
    usable = []
    for path in files:
        try:
            section = organ_section(load(path),organ)
        except ValueError:
            continue
        if section is not None:
            usable.append((path,{key:section.get(key) for key in keys}))
    if not usable:
        shown = ' and '.join(path.name for path in files)
        return None,f'{shown} {"has" if len(files) == 1 else "have"} no {organ!r}'
    first_path,first = usable[0]
    for path,values in usable[1:]:
        if values != first:
            return None,f'{first_path} and {path} give different {organ} settings, so neither is used'
    return Organ(organ,first,tuple(path for path,_ in usable)),None


def run_config(path,folders=None):
    """(Analysis, Organ or None) from a run's settings file: its magnification and
    stride, or, for one it leaves out, its organ settings file's (looked for in folders;
    None: not looked for). ValueError with the reason when they cannot be used."""
    data = load(path)
    if not isinstance(data,dict):
        raise ValueError('it does not hold the run settings')
    magnification,stride = data.get('magnification'),data.get('stride')
    size = data.get('model_input_sizes',data.get('model_input_size'))
    organ = None
    if (magnification is None or stride is None) and folders is not None:
        organ,why = organ_settings(data,folders,('magnification','stride','model_input_sizes'))
        if organ is not None:
            magnification = organ.values['magnification'] if magnification is None else magnification
            stride = organ.values['stride'] if stride is None else stride
            size = organ.values['model_input_sizes'] if size is None else size
            if magnification is None or stride is None:
                why = f'nor does {organ.describe()}'
                organ = None
        if organ is None and why:
            raise ValueError(f'it does not list the magnification and stride, {why}')
    if magnification is None or stride is None:
        # Runs that keep them in a separate organ settings file list neither here.
        raise ValueError('it does not list the magnification and stride')
    magnification,size = highest(magnification),last(size)
    if size is not None and size != PATCH_SIZE:
        raise ValueError(f'its patch size is {size!r}; the viewer reads {PATCH_SIZE} only')
    mask = data.get('mask_available_at')
    if mask is not None and (not number(mask) or not math.isclose(mask,MASK_MAGNIFICATION)):
        raise ValueError(f'its masks are at {mask!r}x; the viewer reads {MASK_MAGNIFICATION:g}x masks only')
    reason = problem(magnification,stride)
    if reason:
        raise ValueError(reason+(f' (from {organ.describe()})' if organ else ''))
    return checked(magnification,stride),organ


def read_config(path):
    """The magnification and stride in a config_knn.json, or ValueError with the reason."""
    return run_config(path)[0]


def run_settings(csv_path):
    """(analysis, config path, Organ or None, reason) for a mapping CSV's run, as
    for_csv gives them, with the organ settings file the values came from, if any."""
    path = config_path(csv_path)
    if path is None:
        return None,None,None,None
    try:
        analysis,organ = run_config(path,search_folders(path,csv_path))
        return analysis,str(path),organ,None
    except ValueError as exc:
        return None,str(path),None,str(exc)


def for_csv(csv_path):
    """What the run of a mapping CSV says: (analysis, config path, None) from a usable
    config_knn.json (with its organ settings file for what it leaves out); (None, config
    path, reason) when it cannot be used; (None, None, None) when there is none."""
    analysis,path,organ,reason = run_settings(csv_path)
    return analysis,path,reason


def settings_for(csv_path,fallback):
    """(analysis, source, note) for a slide given csv_path: its run's config_knn.json
    when usable (source is its path; note names the organ settings file when the values
    came from it), else fallback with source None; note says why a config_knn.json that
    was found is not used. Reads one small file (two with an organ settings file)."""
    found,path,organ,reason = run_settings(csv_path)
    if found is not None:
        return found,path,(f'From {organ.describe()}: {organ.paths[0]}' if organ else None)
    return fallback,None,(f'{Path(path).name} not used ({reason}): {path}' if reason else None)


def organ_thresholds(organ):
    """(lower, upper) from an Organ's thresholds ([500, 650]), or ValueError."""
    value = organ.values['thresholds']
    if value is None:
        raise ValueError(f'{organ.describe()} lists no thresholds')
    if (not isinstance(value,list) or len(value) != 2 or not all(number(entry) for entry in value)
            or value[0] < 0 or value[1] < value[0]):
        raise ValueError(f'the thresholds in {organ.describe()} are not two thresholds, lower first')
    return float(value[0]),float(value[1])


def run_thresholds(path,folders=None):
    """((lower, upper), Organ or None) from a run's settings file: its th_lower and
    th_upper when it says custom_th: true (threshold_in_percentile false: percentiles
    are not distances); else its organ settings file's thresholds (looked for in folders;
    None: not looked for). ValueError with the reason otherwise."""
    data = load(path)
    if not isinstance(data,dict):
        raise ValueError('custom_th is not true')
    if data.get('custom_th') is True:
        if data.get('threshold_in_percentile') is True:
            raise ValueError('its thresholds are percentiles')
        lower,upper = data.get('th_lower'),data.get('th_upper')
        if not number(lower) or not number(upper) or lower < 0 or upper < lower:
            raise ValueError('th_lower and th_upper are not two thresholds, lower first')
        return (float(lower),float(upper)),None
    organ,why = organ_settings(data,folders,('thresholds',)) if folders is not None else (None,None)
    if organ is not None:
        return organ_thresholds(organ),organ
    raise ValueError('custom_th is not true'+(f', and {why}' if why else ''))


def read_thresholds(path):
    """(lower, upper) from a run's settings file, only when it says custom_th: true
    (threshold_in_percentile false: percentiles are not distances), else ValueError
    with the reason."""
    return run_thresholds(path)[0]


def thresholds_for(csv_path):
    """What the run of a mapping CSV gives as thresholds: ((lower, upper), source,
    None), or (None, config path or None, reason). The source is the config path, or
    the organ settings file's ('…\\organ_config_ivfpq.json (liver)') when they came from it."""
    path = config_path(csv_path)
    if path is None:
        return None,None,f'no {CONFIG_NAME}'
    try:
        thresholds,organ = run_thresholds(path,search_folders(path,csv_path))
    except ValueError as exc:
        return None,str(path),str(exc)
    return thresholds,(f'{organ.paths[0]} ({organ.name})' if organ else str(path)),None
