"""The names a run folder's parts are found by: the run settings file, the organ
settings file, the heatmap folder and the mapping folder. No Qt.

The built-in names cover the pipeline's usual layout and cannot be removed. Each
user can add more (Menu > Run Folder Names…), kept on this computer in
%APPDATA%\\WSIAnomalyHeatmapVisualizer\\run_names.json:

    {"settings_files": ["custom_config*.json"],
     "organ_files": ["organ_settings*.json"],
     "heatmap_folders": ["Heatmap_v2"],
     "mapping_folders": []}

(A names file written before organ files were added has no "organ_files": none added.)

Added names only add to the built-in ones, so a wrong name never stops a run that
already opens. Names, not layouts: a heatmap is still <wsi>\\heatmap\\<wsi>\\Anomaly.png
or <wsi>\\heatmap\\heatmap_0.png, and a mapping CSV still needs Imgs and distance.
"""
from fnmatch import fnmatchcase
import json
import logging
import os
from pathlib import Path

LOG = logging.getLogger('app')

SETTINGS_FILES = 'settings_files'
ORGAN_FILES = 'organ_files'
HEATMAP_FOLDERS = 'heatmap_folders'
MAPPING_FOLDERS = 'mapping_folders'
KINDS = (SETTINGS_FILES,ORGAN_FILES,HEATMAP_FOLDERS,MAPPING_FOLDERS)
FILE_KINDS = (SETTINGS_FILES,ORGAN_FILES)   # names ending in .json, which may use * and ?

# Checked in this order; the first found is used. Folders named with a
# threshold-analysis suffix (mapping_470_718, Airadesk_470_718) are not among them.
# Organ settings files (organ_config_ivfpq.json) give, per organ, what a run's
# settings file leaves out (analysis_settings.organ_settings).
BUILT_IN = {SETTINGS_FILES:('config_knn*.json',),
            ORGAN_FILES:('*_ivfpq*.json',),
            HEATMAP_FOLDERS:('Heatmap_AiraDesk','AiraDesk_ann'),
            MAPPING_FOLDERS:('mapping',)}
# How each kind is named to the user.
TITLES = {SETTINGS_FILES:'Run settings files',ORGAN_FILES:'Organ settings files',
          HEATMAP_FOLDERS:'Heatmap folders',MAPPING_FOLDERS:'Mapping folders'}
EXAMPLES = {SETTINGS_FILES:'e.g. custom_config*.json',ORGAN_FILES:'e.g. organ_settings*.json',
            HEATMAP_FOLDERS:'e.g. Heatmap_v2',MAPPING_FOLDERS:'e.g. mapping_csv'}
FOLDER_NAME = 'WSIAnomalyHeatmapVisualizer'   # as the log folder
FILE_NAME = 'run_names.json'
MAX_NAME_LENGTH = 120
MAX_NAMES = 50   # per kind


def names_file():
    """Where this user's added names are kept (the file may not exist yet)."""
    base = os.environ.get('APPDATA')
    root = Path(base) if base else Path.home()/'.config'
    return root/FOLDER_NAME/FILE_NAME


def problem(kind,name,taken=()):
    """Why name cannot be added to kind, or None when it can. taken: the names it
    already has (built-in and added)."""
    name = name.strip()
    if not name:
        return 'Type a name.'
    if len(name) > MAX_NAME_LENGTH:
        return f'Use at most {MAX_NAME_LENGTH} characters.'
    if any(char in name for char in '\\/:"<>|'):
        return 'Use a name only, not a path.'
    if kind in FILE_KINDS:
        if not name.casefold().endswith('.json'):
            return 'A settings file name ends in .json.'
    elif any(char in name for char in '*?'):
        return 'Use the folder\'s exact name (no * or ?).'
    if any(name.casefold() == other.casefold() for other in taken):
        return 'That name is already in the list.'
    return None


def cleaned(data):
    """The added names in data (read from the file), checked: {kind: (name, ...)}.
    Anything else is left out."""
    data = data if isinstance(data,dict) else {}
    result = {}
    for kind in KINDS:
        names = []
        values = data.get(kind,[])
        for value in values if isinstance(values,list) else []:
            if isinstance(value,str) and problem(kind,value,BUILT_IN[kind]+tuple(names)) is None:
                names.append(value.strip())
        result[kind] = tuple(names[:MAX_NAMES])
    return result


_cache = {'key':None,'added':cleaned({})}


def added():
    """This user's added names, {kind: (name, ...)}, read again when the file changes.
    A missing or broken file adds none (a broken one is logged)."""
    path = names_file()
    try:
        info = path.stat()
        key = (str(path),info.st_size,info.st_mtime_ns)
    except OSError:
        key = (str(path),None,None)
    if key == _cache['key']:
        return _cache['added']
    names = cleaned({})
    if key[1] is not None:
        try:
            with open(path,encoding='utf-8-sig') as handle:
                names = cleaned(json.load(handle))
        except (OSError,UnicodeDecodeError,json.JSONDecodeError) as exc:
            LOG.warning('Run folder names not read (built-in names used): %s (%s)',path,exc)
    _cache.update(key=key,added=names)
    return names


def save(names):
    """Keep {kind: [name, ...]} as this user's added names (checked first). Raises
    OSError when the file cannot be written."""
    names = cleaned({kind:list(names.get(kind,())) for kind in KINDS})
    path = names_file()
    path.parent.mkdir(parents=True,exist_ok=True)
    temporary = path.with_name(path.name+'.tmp')
    with open(temporary,'w',encoding='utf-8') as handle:
        json.dump({kind:list(names[kind]) for kind in KINDS},handle,indent=2)
        handle.write('\n')
    os.replace(temporary,path)
    _cache['key'] = None   # read again next time
    LOG.info('Run folder names saved: %s\n%s',path,
             '\n'.join(f'{TITLES[kind]}: {", ".join(names[kind]) or "none added"}' for kind in KINDS))


def names(kind):
    """The names of kind, built-in first, then this user's."""
    return BUILT_IN[kind]+added()[kind]


def matches(kind,name):
    """Whether a file or folder called name is one of kind (any letter case; file
    names may use * and ?)."""
    folded = name.casefold()
    return any(fnmatchcase(folded,pattern.casefold()) for pattern in names(kind))


def rank(kind,name):
    """Where name comes in kind's order (the built-in names first), or None."""
    folded = name.casefold()
    for index,pattern in enumerate(names(kind)):
        if fnmatchcase(folded,pattern.casefold()):
            return index
    return None
