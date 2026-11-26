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
from pathlib import PurePosixPath
from uuid import uuid4

from analysis_settings import DEFAULT, MASK_MAGNIFICATION, PATCH_SIZE, checked, describe, problem
from heatmap_export import ANOMALY_CUTOFF, saved_name
from share_paths import local_mappings, resolve, share_of, shown_path
from wsi_data import INPUT_NAMES

FORMAT = 'wsi-anomaly-heatmap-view'
SCHEMA_VERSION = 2
EXTENSION = '.wsiview'
MAX_BYTES = 1_000_000
MAX_NAME_LENGTH = 100
# Tab input keys and their names in the file.
FILE_KEYS = {'base':'base','mask':'mask','csv':'mapping_csv'}
SIDES = ('left','right')
THRESHOLD_LIMITS = {'lower':1e9,'upper':1e11}


class ViewFileError(ValueError):
    """A view file that cannot be used; the message says why, for the user."""


def analysis_settings(analysis=DEFAULT):
    """The analysis settings of a view, as recorded in view files: the left image's
    magnification and stride (analysis), and the settings fixed in this app."""
    return {'patch_size':PATCH_SIZE,'stride':analysis.stride,'magnification':analysis.magnification,
            'mask_magnification':MASK_MAGNIFICATION,'anomaly_cutoff':ANOMALY_CUTOFF}


# Fixed in this app; a view recording other values cannot be opened.
FIXED_ANALYSIS = {'patch_size':PATCH_SIZE,'mask_magnification':MASK_MAGNIFICATION,'anomaly_cutoff':ANOMALY_CUTOFF}


def pane_analysis(data,index):
    """The magnification and stride of a checked view's image index: its own when the
    view records it, else the view's (older views used one for all images)."""
    own = data['panes'][index].get('analysis')
    source = own if isinstance(own,dict) else data['analysis']
    return checked(source['magnification'],source['stride'])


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


def locate_inputs(data,mappings=None,exists=os.path.isfile,windows=None,view_path=None):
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
            if 'relative' in entry:
                path = None
                if view_path is not None:
                    root = Path(view_path).resolve().parent
                    candidate = (root / entry['relative']).resolve()
                    if candidate.is_relative_to(root) and exists(str(candidate)):
                        path = str(candidate)
            else:
                path = resolve(entry,mappings,exists,windows)
            paths[key] = path
            if path is None:
                missing.append((pane['side'],key,entry))
            elif file_changed(entry,path):
                changed.append(path)
        located.append(paths)
    return located,missing,changed


def locate_ssim_blur(pane,mappings=None,exists=os.path.isfile,windows=None):
    """(path, warning) for a view pane's SSIM blur mask: its path on this computer, or
    None (without one, or not found); a warning when it was not found or has changed
    since the view was exported, else None."""
    entry = pane.get('ssim_blur')
    if entry is None:
        return None,None
    mappings = local_mappings() if mappings is None else mappings
    path = resolve(entry,mappings,exists,windows)
    if path is None:
        return None,f'SSIM blur mask not found, shown without it: {described(entry)}'
    if file_changed(entry,path):
        return path,f'Changed since it was shared: {shown_path(path)}'
    return path,None


def clean_name(name):
    """A user name as stored: trimmed, without control characters, at most 100 characters."""
    name = ''.join(character for character in str(name) if character.isprintable()).strip()
    return name[:MAX_NAME_LENGTH].strip()


def local_time(stamp,with_time=True):
    """A stored UTC time (2026-11-20T08:35:00Z) in this computer's time zone, such as
    '20 Nov 2026, 14:05', or '' when it cannot be read."""
    try:
        when = datetime.fromisoformat(str(stamp).replace('Z','+00:00')).astimezone()
    except ValueError:
        return ''
    return when.strftime('%d %b %Y, %H:%M' if with_time else '%d %b %Y').lstrip('0')


def history_of(data):
    """Who created a view and who edited it since, from a checked view file.

    Files from before 1.5.1 have no created_by: whoever exported them is the creator.
    Malformed history entries are dropped rather than refusing the view."""
    def text(value):
        return value if isinstance(value,str) else ''
    created_by = clean_name(text(data.get('created_by'))) or clean_name(text(data.get('exported_by')))
    created_at = text(data.get('created_at')) if clean_name(text(data.get('created_by'))) else text(data.get('exported_at'))
    edits = []
    for edit in data.get('edits') if isinstance(data.get('edits'),list) else []:
        if not isinstance(edit,dict) or not clean_name(text(edit.get('by'))):
            continue
        changes = edit.get('changes') if isinstance(edit.get('changes'),list) else []
        edits.append({'by':clean_name(edit['by']),'at':text(edit.get('at')),
                      'changes':[change for change in changes if isinstance(change,str) and change]})
    return {'created_by':created_by,'created_at':created_at,'edits':edits}


def next_history(history,user,stamp,changes):
    """The history to write with an export: a first export creates the view; exporting
    an opened (or already exported) view keeps its creator and, when something changed,
    adds an edit by user."""
    if history is None:
        return {'created_by':user,'created_at':stamp,'edits':[]}
    edits = [dict(edit,changes=list(edit['changes'])) for edit in history['edits']]
    if changes:
        edits.append({'by':user,'at':stamp,'changes':list(changes)})
    return {'created_by':history['created_by'],'created_at':history['created_at'],'edits':edits}


def history_lines(history,changes=True):
    """The history in words: 'Created by A on …', then each edit with, when changes is
    True, what it changed."""
    def by(verb,name,stamp):
        when = local_time(stamp)
        return f'{verb} by {name}' + (f' on {when}' if when else '')
    lines = [by('Created',history['created_by'],history['created_at'])]
    for edit in history['edits']:
        lines.append(by('Edited',edit['by'],edit['at']))
        if changes:
            lines.extend(f'  • {change}' for change in edit['changes'])
    return lines


def describe_changes(before,after):
    """What changed between two tab states (WsiTab.editable_state), in plain words, for
    a view's edit history. Zoom and position are not part of those states."""
    def file(path,parts=1):
        return '/'.join(str(path).replace('\\','/').split('/')[-parts:]) if path else '—'
    def files(old,new):
        # Same file name in another folder (mapping/ against mapping_1.7_1.8_blur_1.0/):
        # name the folder too.
        parts = 2 if old and new and file(old) == file(new) else 1
        return f'{file(old,parts)} → {file(new,parts)}'
    def number(value):
        return '—' if value is None else f'{value:g}'
    def phrase(side,text):
        return f'{side} {text[0].lower()}{text[1:]}' if side else text
    changes = []
    compare_changed = before['compare'] != after['compare']
    if compare_changed:
        changes.append('Compare turned on' if after['compare'] else 'Compare turned off')
    compare = before['compare'] or after['compare']
    for index in range(max(len(before['panes']),len(after['panes']))):
        side = ('Left','Right')[index] if compare else ''
        old = before['panes'][index] if index < len(before['panes']) else None
        new = after['panes'][index] if index < len(after['panes']) else None
        if not old or not old['paths']:
            if new and new['paths'].get('base'):
                changes.append(phrase(side,f'Image: {file(new["paths"]["base"])}'))
            continue
        if not new or not new['paths']:
            if not compare_changed:
                changes.append(phrase(side,'Image removed'))
            continue
        for key,label in INPUT_NAMES.items():
            if old['paths'].get(key) != new['paths'].get(key):
                changes.append(phrase(side,f'{label}: {files(old["paths"].get(key),new["paths"].get(key))}'))
        if old['paths'] == new['paths'] and old.get('mask_identity') != new.get('mask_identity'):
            changes.append(phrase(side,'Tissue mask changed'))
        if old.get('analysis') and new.get('analysis') and old['analysis'] != new['analysis']:
            changes.append(phrase(side,f'Magnification and stride: {describe(old["analysis"])} → '
                                       f'{describe(new["analysis"])}'))
        if tuple(old['thresholds']) != tuple(new['thresholds']):
            parts = [f'{name} {number(a)} → {number(b)}'
                     for name,a,b in zip(('LT','UT'),old['thresholds'],new['thresholds']) if a != b]
            changes.append(phrase(side,'Thresholds: ' + ', '.join(parts)))
    for index,(a,b) in enumerate(zip(before['overlay'],after['overlay'])):
        if a != b:
            side = ('Left','Right')[index] if compare else ''
            changes.append(phrase(side,'Overlay shown' if b else 'Overlay hidden'))
    if before['opacity'] != after['opacity']:
        changes.append(f'Opacity: {number(before["opacity"])}% → {number(after["opacity"])}%')
    if after['compare'] and not compare_changed:
        for key,label in (('linked','Link Zoom and Pan'),('same_thresholds','Same Thresholds for Both')):
            if before[key] != after[key]:
                changes.append(f'{label} turned {"on" if after[key] else "off"}')
    return changes


def filename_part(text):
    """text with the characters Windows does not allow in file names replaced."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]','_',text).strip(' .')
    return text or 'view'


def suggested_name(names,settings):
    """Name a view by its slides and thresholds; owner/time stay inside JSON."""
    if not settings:
        raise ValueError('View export requires threshold settings.')
    return filename_part(saved_name(names,settings))+EXTENSION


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
        if data.get('schema_version',1) >= 2:
            raise  # a view with mask assets must never publish a partial view JSON
        path.write_text(text,encoding='utf-8')


def verify_generated_mask(mask, provenance):
    from mask_pixels import pixel_summary
    if tuple(provenance['analysis_size']) != mask.shape[::-1]:
        raise ViewFileError('The mask saved with this view has different dimensions. Locate the original mask.')
    digest, _ = pixel_summary(mask)
    if digest != provenance['pixel_hash']:
        raise ViewFileError('The mask saved with this view has changed. Locate the original mask.')


def export_view(path,state,user,app_version,writer=None):
    """Write exact saved masks beside a view; views with mask files stay schema 1.

    Each export owns a new assets directory; failures clean up only files created
    by this call. Never delete user files or overwrite an earlier asset.
    """
    from PIL import Image
    path = Path(path)
    assets = None
    created = []
    panes = []
    try:
        saved = {}
        for pane in state['panes']:
            info = pane.get('mask_provenance')
            files = {name:file_entry(pane['paths'][key]) for key,name in FILE_KEYS.items()
                     if key != 'mask' or info is None}
            if info is not None:
                mask = pane['_mask_pixels']
                verify_generated_mask(mask, info)
                if assets is None:
                    candidate = path.with_name(path.name + '.assets.' + uuid4().hex[:12])
                    candidate.mkdir(exist_ok=False)
                    assets = candidate  # cleanup owns it only after successful creation
                digest = info['pixel_hash']
                if digest not in saved:
                    target = assets / (digest + '.mask.png')
                    created.append(target)
                    with Image.fromarray(mask) as image:
                        image.save(target, format='PNG')
                    # Read back the written pixels before publishing their reference.
                    from wsi_data import read_image
                    verify_generated_mask(read_image(target,'L'),info)
                    saved[digest] = target
                target = saved[digest]
                files['mask'] = dict(file_entry(target),relative=target.relative_to(path.parent).as_posix())
            exported = {key:pane[key] for key in ('side','thresholds','view','results')}
            if 'show_overlay' in pane:
                exported['show_overlay'] = pane['show_overlay']
            if pane.get('title'):
                exported['title'] = pane['title']   # from 1.5.1; older versions ignore it
            if pane.get('ssim_blur'):
                # The run's SSIM blur mask, read again on opening; older versions ignore it.
                exported['ssim_blur'] = file_entry(pane['ssim_blur'])
            exported['files'] = files
            analysis = pane.get('analysis',DEFAULT)
            exported['analysis'] = {'magnification':analysis.magnification,'stride':analysis.stride}
            if info is not None:
                exported['mask_provenance'] = info
            panes.append(exported)
        stamp = state.get('exported_at') or utc_now()
        # Who created the view and who edited it since (state['history'], from
        # next_history); without one, this export creates the view.
        history = state.get('history') or next_history(None,user,stamp,())
        data = dict(format=FORMAT,schema_version=2 if assets is not None else 1,
                    app_version=app_version,exported_by=user,exported_at=stamp,
                    created_by=history['created_by'],created_at=history['created_at'],
                    edits=history['edits'],analysis=analysis_settings(state['panes'][0].get('analysis',DEFAULT)),
                    panes=panes)
        for key in ('mode','active_pane','display','comparison'):
            if key in state:
                data[key] = state[key]
        check(data)
        (write_view if writer is None else writer)(path,data)
        return [described(entry) for pane in panes
                for entry in [*pane['files'].values(),*([pane['ssim_blur']] if 'ssim_blur' in pane else [])]
                if not entry.get('share') and 'relative' not in entry]
    except BaseException:
        for target in created:
            try:
                target.unlink()
            except OSError:
                pass
        if assets is not None:
            try:
                assets.rmdir()
            except OSError:
                pass
        raise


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
    if not isinstance(analysis,dict) or any(not number(analysis.get(key)) or not math.isclose(analysis[key],value)
                                            for key,value in FIXED_ANALYSIS.items()):
        fail(f'This view uses other analysis settings than this app (patch {PATCH_SIZE}, mask magnification '
             f'{MASK_MAGNIFICATION:g}, cutoff {ANOMALY_CUTOFF:g}), so it cannot be opened here.')
    reason = problem(analysis.get('magnification'),analysis.get('stride'))
    if reason:
        fail(f'This view cannot be opened here: its {reason}.')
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
        if pane.get('mask_provenance') is not None and version < 2:
            fail('Saved mask assets require view format 2.')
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
        if 'relative' in entry:
            value = entry['relative']
            if (key != 'mask' or not isinstance(value,str) or not value
                    or '\\' in value or ':' in value or PurePosixPath(value).is_absolute()
                    or '..' in PurePosixPath(value).parts):
                fail('This view file has an invalid relative mask asset path.')
            if pane.get('mask_provenance') is None:
                fail('Relative mask assets require saved-mask details.')
    if 'ssim_blur' in pane:
        entry = pane['ssim_blur']
        if (not isinstance(entry,dict) or 'relative' in entry
                or not ((isinstance(entry.get('share'),str) and isinstance(entry.get('path'),str) and entry['path'])
                        or (isinstance(entry.get('as_saved'),str) and entry['as_saved']))):
            fail(f'This view file has an invalid SSIM blur mask path for {where}.')
    if 'show_overlay' in pane and not isinstance(pane['show_overlay'],bool):
        fail(f'This view file has invalid overlay visibility for {where}.')
    if 'analysis' in pane:
        analysis = pane['analysis']
        reason = (problem(analysis.get('magnification'),analysis.get('stride')) if isinstance(analysis,dict)
                  else 'magnification and stride are missing')
        if reason:
            fail(f'This view cannot be opened here: for {where}, its {reason}.')
    info = pane.get('mask_provenance')
    if info is not None:
        size = info.get('analysis_size') if isinstance(info,dict) else None
        if (not isinstance(info,dict) or info.get('origin') != 'generated'
                or not isinstance(info.get('profile'),str) or not info['profile']
                or not isinstance(info.get('pixel_hash'),str)
                or re.fullmatch('[0-9a-f]{64}',info['pixel_hash']) is None
                or not isinstance(size,(list,tuple)) or len(size) != 2
                or any(type(n) is not int or n <= 0 for n in size) or size[0]*size[1] > 120_000_000):
            fail('This view file has invalid saved-mask details.')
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
