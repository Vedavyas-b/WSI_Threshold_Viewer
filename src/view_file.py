"""Shared view files (.wsiview): one tab's inputs, settings, navigation and results. No Qt.

A view file is indented UTF-8 JSON, readable in any text editor. It refers to the
input files on their network share (see share_paths) instead of embedding them;
the heatmaps are rebuilt when the view is opened.

    data = read_view(path)          # checked; raises ViewFileError with a reason
    write_view(path, data)          # never leaves a half-written file behind
"""
import json
import math
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from heatmap_export import ANOMALY_CUTOFF
from share_paths import local_mappings, resolve, share_of
from wsi_data import MAPPING_PARAMETERS

FORMAT = 'wsi-anomaly-heatmap-view'
SCHEMA_VERSION = 1
EXTENSION = '.wsiview'
MAX_BYTES = 1_000_000
MAX_NAME_LENGTH = 100
# Tab input keys and their names in the file.
FILE_KEYS = {'base':'base','mask':'mask','csv':'mapping_csv'}
SIDES = ('left','right')
THRESHOLD_LIMITS = {'lower':1e9,'upper':1e11}


class ViewFileError(ValueError):
    """A view file that cannot be used; the message says why, for the user."""


def analysis_settings():
    """The fixed analysis settings this app uses, as recorded in view files."""
    patch,stride,magnification,mask_magnification = MAPPING_PARAMETERS.values()
    return {'patch_size':patch,'stride':stride,'magnification':magnification,
            'mask_magnification':mask_magnification,'anomaly_cutoff':ANOMALY_CUTOFF}


def utc_now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')


def modified_time(stat):
    return datetime.fromtimestamp(stat.st_mtime,timezone.utc).replace(microsecond=0).isoformat().replace('+00:00','Z')


def file_entry(path,mappings=None):
    """How a view file records one input: its share and the path inside it, the path as
    saved here, and its size and modified time (to notice later changes)."""
    located = share_of(path,mappings)
    entry = {'share':located[0] if located else None,'path':located[1] if located else None,
             'as_saved':str(path)}
    try:
        stat = os.stat(path)
        entry['size'],entry['modified'] = stat.st_size,modified_time(stat)
    except OSError:
        pass
    return entry


def file_changed(entry,path):
    """Whether the file at path differs in size or modified time from its entry."""
    try:
        stat = os.stat(path)
    except OSError:
        return False
    if 'size' in entry and stat.st_size != entry['size']:
        return True
    if 'modified' in entry:
        try:
            recorded = datetime.fromisoformat(entry['modified'].replace('Z','+00:00')).timestamp()
        except ValueError:
            return False
        # File systems store times with different precision.
        return abs(stat.st_mtime-recorded) > 2
    return False


def described(entry):
    """Where a recorded file was, for messages: the share path, or the path as saved."""
    if entry.get('share') and entry.get('path'):
        return entry['share'].rstrip('\\/') + '\\' + entry['path'].replace('/','\\')
    return entry.get('as_saved') or ''


def locate_inputs(data,mappings=None,exists=os.path.isfile,windows=None):
    """Find a view's input files on this computer (see share_paths.candidates).

    Returns (located, missing, changed): for each pane {'base'|'mask'|'csv': path or
    None}; [(side, key, entry)] for files not found; and the paths of files whose size
    or modified time differs from when the view was exported.
    """
    mappings = local_mappings() if mappings is None else mappings
    located,missing,changed = [],[],[]
    for pane in data['panes']:
        paths = {}
        for key,name in FILE_KEYS.items():
            entry = pane['files'][name]
            path = resolve(entry,mappings,exists,windows)
            paths[key] = path
            if path is None:
                missing.append((pane['side'],key,entry))
            elif file_changed(entry,path):
                changed.append(path)
        located.append(paths)
    return located,missing,changed


def clean_name(name):
    """A user name as stored: trimmed, without control characters, at most 100 characters."""
    name = ''.join(character for character in str(name) if character.isprintable()).strip()
    return name[:MAX_NAME_LENGTH].strip()


def filename_part(text):
    """text with the characters Windows does not allow in file names replaced."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',text).strip(' .')
    return text or 'view'


def suggested_name(names,user,day):
    """SlideName_UserName_YYYY-MM-DD.wsiview, or SlideA_vs_SlideB_..., for a new view file."""
    return '_'.join([filename_part('_vs_'.join(names)),filename_part(user),day]) + EXTENSION


def write_view(path,data):
    """Write data as indented UTF-8 JSON. It is written beside the target and then
    renamed, so an interrupted save leaves no half-written view; where the folder
    refuses the rename (some network shares do), the file is written directly."""
    path = Path(path)
    text = json.dumps(data,indent=2,ensure_ascii=False) + '\n'
    partial = path.with_name(path.name + '.partial')
    try:
        partial.write_text(text,encoding='utf-8')
        os.replace(partial,path)
    except OSError:
        try:
            partial.unlink()
        except OSError:
            pass
        path.write_text(text,encoding='utf-8')


def read_view(path):
    """The checked contents of a view file; ViewFileError says why one cannot be used."""
    path = Path(path)
    try:
        if path.stat().st_size > MAX_BYTES:
            raise ViewFileError('This file is too large to be a view file.')
        text = path.read_text(encoding='utf-8-sig')
    except UnicodeDecodeError:
        raise ViewFileError('This is not a view file: it is not UTF-8 text.') from None
    try:
        data = json.loads(text)
    except ValueError as exc:
        raise ViewFileError(f'This view file is damaged: line {getattr(exc,"lineno","?")} is not valid JSON.') from None
    check(data)
    return data


def number(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)


def check(data):
    """Raise ViewFileError unless data is a complete, consistent view (schema 1).
    Unknown extra fields are allowed, so later versions can add to the format."""
    def fail(reason):
        raise ViewFileError(reason)
    if not isinstance(data,dict) or data.get('format') != FORMAT:
        fail('This is not a WSI Anomaly Heatmap view file.')
    version = data.get('schema_version')
    if not isinstance(version,int) or isinstance(version,bool) or version < 1:
        fail('This view file has no valid format version.')
    if version > SCHEMA_VERSION:
        fail(f'This view was saved by a newer version of the app (format {version}). Update the app to open it.')
    mode = data.get('mode')
    if mode not in ('single','compare'):
        fail('This view file does not say whether it shows one image or a comparison.')
    analysis = data.get('analysis')
    expected = analysis_settings()
    if not isinstance(analysis,dict) or any(not number(analysis.get(key)) or not math.isclose(analysis[key],value)
                                            for key,value in expected.items()):
        fail('This view uses other analysis settings than this app (patch 224, stride 112, '
             'magnification 40, mask magnification 2.5, cutoff 0.25), so it cannot be opened here.')
    display = data.get('display')
    if (not isinstance(display,dict) or not number(display.get('opacity')) or not 0 <= display['opacity'] <= 1
            or not isinstance(display.get('show_overlay'),bool)):
        fail('This view file has an invalid overlay opacity or visibility.')
    if mode == 'compare':
        comparison = data.get('comparison')
        if (not isinstance(comparison,dict) or not isinstance(comparison.get('link_zoom_and_pan'),bool)
                or not isinstance(comparison.get('same_thresholds'),bool)):
            fail('This comparison view has invalid link or threshold options.')
    panes = data.get('panes')
    count = 2 if mode == 'compare' else 1
    if not isinstance(panes,list) or len(panes) != count:
        fail(f'This {"comparison" if count == 2 else "single"} view should have {count} image{"s" if count == 2 else ""}.')
    if data.get('active_pane') not in SIDES[:count]:
        fail('This view file names an image side that does not exist.')
    for side,pane in zip(SIDES,panes):
        check_pane(pane,side,fail)
    by = data.get('exported_by')
    if not isinstance(by,str) or not clean_name(by):
        fail('This view file does not say who shared it.')


def check_pane(pane,side,fail):
    where = f'the {side} image'
    if not isinstance(pane,dict) or pane.get('side') != side:
        fail(f'This view file lists {where} in the wrong place.')
    files = pane.get('files')
    if not isinstance(files,dict):
        fail(f'This view file has no input files for {where}.')
    for key in FILE_KEYS.values():
        entry = files.get(key)
        if (not isinstance(entry,dict)
                or not ((isinstance(entry.get('share'),str) and isinstance(entry.get('path'),str) and entry['path'])
                        or (isinstance(entry.get('as_saved'),str) and entry['as_saved']))):
            fail(f'This view file is missing the {key.replace("_"," ")} path for {where}.')
    thresholds = pane.get('thresholds')
    if not isinstance(thresholds,dict):
        fail(f'This view file has no thresholds for {where}.')
    for key,limit in THRESHOLD_LIMITS.items():
        value = thresholds.get(key)
        if not number(value) or not 0 <= value <= limit:
            fail(f'This view file has an invalid {key} threshold for {where}.')
    if thresholds['upper'] < thresholds['lower']:
        fail(f'In this view file the upper threshold of {where} is below its lower threshold.')
    view = pane.get('view')
    center = view.get('center') if isinstance(view,dict) else None
    if (not isinstance(view,dict) or not isinstance(view.get('fit'),bool)
            or not number(view.get('zoom_percent')) or not .1 <= view['zoom_percent'] <= 10000
            or not isinstance(center,list) or len(center) != 2
            or not all(number(value) and 0 <= value <= 1 for value in center)):
        fail(f'This view file has an invalid zoom or position for {where}.')
    results = pane.get('results')
    if results is not None and not isinstance(results,dict):
        fail(f'This view file has invalid results for {where}.')
