"""A run folder: one folder the user chooses, from which the slide collection's inputs
are found. Read only; no Qt.

A run is laid out as the pipeline writes it:

    <run>\\                                   the folder chosen (or the list folder itself)
      <list>\\<list>.txt                       the slide list: named like its own folder
      <list>\\mapping\\<wsi>.csv               the mapping CSVs
      <list>\\Heatmap_AiraDesk\\<wsi>\\heatmap\\<wsi>\\Anomaly.png
                                             each WSI's heatmap: every pixel that is not
                                             black is tissue (its tissue mask). Older runs:
                                             AiraDesk_ann, and heatmap\\heatmap_0.png
      <list>\\config_knn*.json                 the run's settings (magnification, stride,
                                             thresholds), see analysis_settings

The folder and file names are run_names': built in, plus any the user added (Menu >
Run Folder Names…). A folder that lacks one raises MissingRunPart, naming the
subfolders that could be added; a run without a settings file names the .json files
that could be (RunFolder.settings_choices).
      <list>\\ssim_blur\\<organ>\\Blur_Mask\\<wsi>.png
                                             a deployment run's SSIM blur, when it has one:
                                             grey where blurred (those patches are not in
                                             the mapping CSV)

Only the chosen folder and its own subfolders are looked at, never deeper; except
that a slide list naming none of the run's WSIs (left from another run) gives way to
the list its run settings file names (test_wsi_list_txt), when that one names them.
A run with several organs' SSIM blur has each WSI's mask looked up in all of them.
Folders with a threshold-analysis suffix (mapping_470_718) are never used.
"""
from dataclasses import dataclass
import json
import ntpath
import os
from pathlib import Path
import sys

from analysis_settings import configs_in, settings_candidates
from run_names import HEATMAP_FOLDERS, MAPPING_FOLDERS, SETTINGS_FILES, TITLES, names, rank
from share_paths import aliased, linux_path_on_windows
from slide_library import path_identity, slide_stem

SSIM_FOLDER = 'ssim_blur'
BLUR_MASK_FOLDER = 'Blur_Mask'
NO_SETTINGS = 'No run settings file: magnification and stride are set in the window.'


class MissingRunPart(ValueError):
    """A run folder without a heatmap or mapping folder by any known name, or whose
    slide list only a settings file under another name could correct. kind: the
    run_names kind missing; place: where it was looked for; choices: the subfolders
    (or settings files) there that no name finds (one could be added)."""
    def __init__(self,message,kind,place,choices):
        super().__init__(message)
        self.kind,self.place,self.choices = kind,place,tuple(choices)


@dataclass(frozen=True)
class RunFolder:
    """What a run folder holds. note: a warning to show (the slide list is not named
    like its folder). settings_file: the run settings file found ('' without one);
    settings_choices: then, the .json files with run settings that no name finds."""
    folder: str
    list_file: str
    mapping_folder: str
    heatmap_folder: str
    note: str = ''
    blur_folder: str = ''   # ssim_blur\\<organ>\\Blur_Mask (the first organ's), or '' without SSIM
    settings_file: str = ''
    settings_choices: tuple = ()
    blur_folders: tuple = ()   # every organ's Blur_Mask, by organ name

    @property
    def blur_masks(self):
        """The Blur_Mask folders to look in for a WSI's SSIM blur mask."""
        return self.blur_folders or ((self.blur_folder,) if self.blur_folder else ())

    @property
    def name(self):
        return ntpath.basename(self.folder.rstrip('\\/')) or self.folder

    @property
    def warning(self):
        """The box's amber line: the slide list's note, else a missing settings file."""
        return self.note or ('' if self.settings_file else NO_SETTINGS)


def child(folder,name):
    """folder's subfolder called name (any letter case), or ''."""
    try:
        with os.scandir(folder) as entries:
            for entry in entries:
                if entry.name.casefold() == name.casefold() and entry.is_dir():
                    return entry.path
    except OSError:
        pass
    return ''


def subfolders(folder):
    """folder's subfolders' names, by name."""
    try:
        with os.scandir(folder) as entries:
            return sorted((entry.name for entry in entries if entry.is_dir()),key=str.casefold)
    except OSError:
        return []


def named_child(place,kind,folders):
    """The subfolder of place (folders: its names) that kind's names find first, or ''."""
    ranked = sorted((rank(kind,name),name) for name in folders if rank(kind,name) is not None)
    return os.path.join(place,ranked[0][1]) if ranked else ''


def text_files(folder):
    try:
        with os.scandir(folder) as entries:
            return [entry.path for entry in entries
                    if ntpath.splitext(entry.name)[1].casefold() == '.txt' and entry.is_file()]
    except OSError:
        return []


def matches_folder(path):
    """Whether a slide list is named like the folder it is in (1a_1b\\1a_1b.txt)."""
    folder = ntpath.basename(ntpath.dirname(path))
    return ntpath.splitext(ntpath.basename(path))[0].casefold() == folder.casefold()


def resolve_run_folder(folder):
    """The run in folder (RunFolder): its slide list is the .txt named like the folder it
    is in, or the only .txt there is. Raises ValueError saying what is missing."""
    folder = str(folder)
    if not os.path.isdir(folder):
        raise ValueError(f'The run folder cannot be opened: {folder}')
    places = [folder]
    try:
        with os.scandir(folder) as entries:
            places += sorted((entry.path for entry in entries if entry.is_dir()),key=lambda p:(p.casefold(),p))
    except OSError as exc:
        raise ValueError(f'The run folder cannot be read: {exc}') from exc
    lists = [path for place in places for path in sorted(text_files(place),key=lambda p:(p.casefold(),p))]
    if not lists:
        raise ValueError('No slide list (.txt) was found in the run folder or its subfolders.')
    named = [path for path in lists if matches_folder(path)]
    if named:
        chosen = named[0]
    elif len(lists) == 1:
        chosen = lists[0]
    else:
        raise ValueError('No slide list (.txt) named like its folder was found in the run folder.')
    note = '' if matches_folder(chosen) else f'{ntpath.basename(chosen)} is not named like its folder.'
    place = ntpath.dirname(chosen)
    folders = subfolders(place)
    found = {kind:named_child(place,kind,folders) for kind in (MAPPING_FOLDERS,HEATMAP_FOLDERS)}
    for kind in (MAPPING_FOLDERS,HEATMAP_FOLDERS):
        if not found[kind]:
            known = {path.casefold() for path in found.values() if path}
            choices = [name for name in folders
                       if os.path.join(place,name).casefold() not in known and rank(kind,name) is None]
            what = TITLES[kind][0].lower()+TITLES[kind][1:-1]   # 'heatmap folder'
            raise MissingRunPart(f'No {what} ({", ".join(names(kind))}) beside {ntpath.basename(chosen)}.',
                                 kind,place,choices)
    mapping,heatmap = found[MAPPING_FOLDERS],found[HEATMAP_FOLDERS]
    settings = (configs_in(Path(mapping)) or configs_in(Path(place)) or [''])[0]
    choices = () if settings else tuple(path.name for path in settings_candidates((mapping,place)))
    if not matches_folder(chosen):
        chosen,note = run_slide_list(chosen,note,place,mapping,str(settings),choices)
    blur = ssim_blur_folders(place)
    return RunFolder(folder,chosen,mapping,heatmap,note,(blur or ('',))[0],str(settings),choices,blur)


def listed_names(path):
    """The WSI names (any letter case) in a slide list, read loosely; empty when it
    cannot be read."""
    try:
        with open(path,encoding='utf-8-sig',errors='replace') as handle:
            lines = [line.strip().strip('"\'').strip() for line in handle]
    except OSError:
        return set()
    return {slide_stem(line).casefold() for line in lines if line and not line.startswith('#')}


def mapping_names(folder):
    """The WSI names (any letter case) of a mapping folder's CSVs."""
    try:
        with os.scandir(folder) as entries:
            return {ntpath.splitext(entry.name)[0].casefold() for entry in entries
                    if ntpath.splitext(entry.name)[1].casefold() == '.csv'}
    except OSError:
        return set()


def local_path(path):
    """A path from a config file as this computer reaches it: a Linux path on a network
    share as its Windows drive (share_paths), '' when there is none."""
    path = aliased(path)
    if sys.platform.startswith('win') and path.startswith('/') and not path.startswith('//'):
        return linux_path_on_windows(path) or ''
    return path


def config_slide_list(folders):
    """(settings file, slide list) for the first run settings file in folders (in
    order, as the run's settings are found: mapping, then beside the slide list) that
    names a slide list there is (test_wsi_list_txt); ('', '') when none does."""
    folders = (folders,) if isinstance(folders,(str,os.PathLike)) else folders
    for config in (config for folder in folders for config in configs_in(Path(folder))):
        try:
            with open(config,encoding='utf-8-sig') as handle:
                named = json.load(handle).get('test_wsi_list_txt')
        except (OSError,ValueError,AttributeError):
            continue
        path = local_path(named) if isinstance(named,str) and named.strip() else ''
        if path and os.path.isfile(path):
            return str(config),path
    return '',''


def run_slide_list(chosen,note,place,mapping,settings='',choices=()):
    """(slide list, note) for a run whose slide list is not named like its folder: that
    list while it names any of the run's WSIs (mapping CSVs), else the one its run
    settings file names. settings: the run's settings file ('' without one); choices:
    then, the .json files with run settings that no name finds. Raises MissingRunPart
    when only such a file could name the list, else ValueError when none does."""
    wanted = mapping_names(mapping)
    if not wanted or listed_names(chosen) & wanted:
        return chosen,note
    config,named = config_slide_list((mapping,place))
    if named and listed_names(named) & wanted:
        return named,(f'{ntpath.basename(chosen)} lists none of the run\'s WSIs; the slide list '
                      f'from {ntpath.basename(config)} is used: {named}')
    stale = f'{ntpath.basename(chosen)} lists none of the run\'s {len(wanted):,} WSIs (mapping CSVs)'
    if settings:
        raise ValueError(f'{stale}, and {ntpath.basename(settings)} names no slide list that does.')
    if choices:
        raise MissingRunPart(f'{stale}, and it has no run settings file the viewer knows to name the right one.',
                             SETTINGS_FILES,place,choices)
    raise ValueError(f'{stale}, and it has no run settings file to name the right one.')


def ssim_blur_folders(place):
    """Every organ's SSIM blur masks beside a run's slide list
    (ssim_blur\\<organ>\\Blur_Mask), by organ name; empty without SSIM."""
    ssim = child(place,SSIM_FOLDER)
    if not ssim:
        return ()
    try:
        with os.scandir(ssim) as entries:
            organs = sorted((entry.path for entry in entries if entry.is_dir()),key=lambda p:(p.casefold(),p))
    except OSError:
        return ()
    return tuple(found for found in (child(organ,BLUR_MASK_FOLDER) for organ in organs) if found)


def ssim_blur_folder(place):
    """The first organ's SSIM blur masks (ssim_blur\\<organ>\\Blur_Mask), or ''."""
    return (ssim_blur_folders(place) or ('',))[0]


def blur_mask_path(run,slide_path):
    """A run's SSIM blur mask for the WSI at slide_path (<wsi>.png in any organ's
    Blur_Mask, the first organ by name that has one), or None when the run has none
    for it. Checks the disk: call it in a worker."""
    folders = run.blur_masks if run is not None else ()
    if not folders:
        return None
    name = ntpath.splitext(ntpath.basename(str(slide_path)))[0]
    if ntpath.splitext(name)[1].casefold() in ('.svs','.ndpi'):
        name = ntpath.splitext(name)[0]
    for folder in folders:
        path = os.path.join(folder,name+'.png')
        if os.path.isfile(path):
            return path
    return None


@dataclass(frozen=True)
class SideRun:
    """A run folder chosen for one side of a Compare tab, apart from the window's slide
    collection: the run and its slides (a CollectionSnapshot)."""
    run: RunFolder
    snapshot: object

    @property
    def mapping_folder(self):
        return self.run.mapping_folder

    def blur_mask(self,slide):
        return blur_mask_path(self.run,slide.path)

    def find(self,name):
        """The run's slide named name (a WSI name, any letter case), or None."""
        wanted = str(name).casefold()
        found = [slide for slide in self.snapshot.slides if slide.name.casefold() == wanted]
        ready = [slide for slide in found if slide.open_ready]
        return (ready or found or [None])[0]


def same_run(first,second):
    """Whether two mapping folders are the same run's (any letter case or separator).
    A run is known by its mapping folder: the same whether its folder or the folder
    above it was chosen."""
    return bool(first and second) and path_identity(first) == path_identity(second)


# Runs read for a Compare side, newest first: offered again in every tab and window
# until the app closes (never saved). The main collection is never among those offered.
RECENT_LIMIT = 5
_recent_runs = []


def remember_side_run(side):
    """Put side first among the runs opened before (one entry per run: a run read again
    replaces its older entry), keeping RECENT_LIMIT."""
    _recent_runs[:] = [side]+[other for other in _recent_runs
                              if not same_run(other.mapping_folder,side.mapping_folder)]
    del _recent_runs[RECENT_LIMIT:]


def recent_side_runs(*leave_out):
    """The runs opened before, newest first, without those of the mapping folders in
    leave_out (the main collection's, a side's own)."""
    return [side for side in _recent_runs
            if not any(same_run(side.mapping_folder,folder) for folder in leave_out)]


def index_run(run,progress=None):
    """A run's slides as a CollectionSnapshot: its slide list, heatmaps (the masks) and
    mapping CSVs indexed and matched, as the window's collection does. Reads the disk:
    call it in a worker. progress(text) names each step."""
    from slide_collection import combine_collection, index_input
    indexes = {}
    for name,value,text in (('list_file',run.list_file,'Reading the slide list…'),
                            ('mask_folder',run.heatmap_folder,'Reading WSI heatmaps…'),
                            ('mapping_folder',run.mapping_folder,'Reading the mapping folder…')):
        if progress is not None:
            progress(text)
        indexes[name] = index_input(name,value)
    return combine_collection(indexes)
