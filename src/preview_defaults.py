"""The dev preview's sample WSI: machine-specific paths from local_paths.json. Source runs only."""
import json
import sys
from pathlib import Path

from wsi_data import IMAGE_EXTENSIONS, input_slide_id, slide_name

# local_paths.json sits in the project root, one level above src/.
LOCAL_PATHS_FILE = Path(__file__).resolve().parents[1]/'local_paths.json'


def local_setting(key):
    """A machine-specific value from the gitignored local_paths.json, or ''.

    A "<key>_windows" or "<key>_linux" entry is preferred over the plain key.
    """
    try:
        settings = json.loads(LOCAL_PATHS_FILE.read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return ''
    if not isinstance(settings,dict):
        return ''
    platform = 'windows' if sys.platform.startswith('win') else 'linux'
    for name in (f'{key}_{platform}',key):
        value = settings.get(name,'')
        if isinstance(value,str) and value.strip() and not value.strip().startswith('<'):
            return value.strip()
    return ''


def configured_study():
    """Explicit preview inputs, or None when folder discovery should be used."""
    paths = {kind: local_setting(f'dev_preview_{kind}') for kind in ('base','mask','csv')}
    if not any(paths.values()):
        return None
    if not all(paths.values()):
        raise ValueError('Set all three dev_preview_base, dev_preview_mask and dev_preview_csv paths in local_paths.json.')
    return paths


def find_study(folder):
    """The first base image, tissue mask and mapping CSV in folder that share a WSI name."""
    files = sorted(path for path in Path(folder).iterdir() if path.is_file())
    images = [path for path in files if path.suffix.lower() in IMAGE_EXTENSIONS]
    for csv_path in (path for path in files if path.suffix.lower() == '.csv'):
        study = input_slide_id(csv_path,'csv')
        masks = [path for path in images if slide_name(path).lower().endswith('_mask')
                 and input_slide_id(path,'mask') == study]
        bases = [path for path in images if not slide_name(path).lower().endswith('_mask')
                 and input_slide_id(path,'base') == study]
        if masks and bases:
            return {'base':str(bases[0]),'mask':str(masks[0]),'csv':str(csv_path)}
    return None
