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
                                             (slide_collection.HEATMAP_FOLDERS)
      <list>\\config_knn*.json                 the run's settings (magnification, stride,
                                             thresholds), see analysis_settings
      <list>\\ssim_blur\\<organ>\\Blur_Mask\\<wsi>.png
                                             a deployment run's SSIM blur, when it has one:
                                             grey where blurred (those patches are not in
                                             the mapping CSV)

Only the chosen folder and its own subfolders are looked at, never deeper; except
that a slide list naming none of the run's WSIs (left from another run) gives way to
the list its config_knn.json names (test_wsi_list_txt), when that one names them.
Folders with a threshold-analysis suffix (mapping_470_718) are never used.
"""
from dataclasses import dataclass
import json
import ntpath
import os
from pathlib import Path
import sys

from analysis_settings import configs_in
from share_paths import aliased, linux_path_on_windows
from slide_collection import HEATMAP_FOLDERS
from slide_library import slide_stem

MAPPING_FOLDER = 'mapping'
SSIM_FOLDER = 'ssim_blur'
BLUR_MASK_FOLDER = 'Blur_Mask'


@dataclass(frozen=True)
class RunFolder:
    """What a run folder holds. note: a warning to show (the slide list is not named
    like its folder)."""
    folder: str
    list_file: str
    mapping_folder: str
    heatmap_folder: str
    note: str = ''
    blur_folder: str = ''   # ssim_blur\\<organ>\\Blur_Mask, or '' without SSIM

    @property
    def name(self):
        return ntpath.basename(self.folder.rstrip('\\/')) or self.folder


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
    mapping = child(place,MAPPING_FOLDER)
    heatmap = next(filter(None,(child(place,name) for name in HEATMAP_FOLDERS)),'')
    missing = [name for name,path in ((MAPPING_FOLDER,mapping),(' or '.join(HEATMAP_FOLDERS),heatmap)) if not path]
    if missing:
        raise ValueError(f'No {" or ".join(missing)} folder beside {ntpath.basename(chosen)}.')
    if not matches_folder(chosen):
        chosen,note = run_slide_list(chosen,note,place,mapping)
    return RunFolder(folder,chosen,mapping,heatmap,note,ssim_blur_folder(place))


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


def config_slide_list(place):
    """The slide list a run's config_knn*.json names (test_wsi_list_txt), or ''."""
    for config in configs_in(Path(place)):
        try:
            with open(config,encoding='utf-8-sig') as handle:
                named = json.load(handle).get('test_wsi_list_txt')
        except (OSError,ValueError,AttributeError):
            continue
        path = local_path(named) if isinstance(named,str) and named.strip() else ''
        if path and os.path.isfile(path):
            return path
    return ''


def run_slide_list(chosen,note,place,mapping):
    """(slide list, note) for a run whose slide list is not named like its folder: that
    list while it names any of the run's WSIs (mapping CSVs), else the one its config
    names. Raises ValueError when neither does."""
    wanted = mapping_names(mapping)
    if not wanted or listed_names(chosen) & wanted:
        return chosen,note
    named = config_slide_list(place)
    if named and listed_names(named) & wanted:
        return named,(f'{ntpath.basename(chosen)} lists none of the run\'s WSIs; the slide list '
                      f'from config_knn.json is used: {named}')
    raise ValueError(f'{ntpath.basename(chosen)} lists none of the run\'s {len(wanted):,} WSIs '
                     f'(mapping CSVs), and config_knn.json names no slide list that does.')


def ssim_blur_folder(place):
    """The SSIM blur masks beside a run's slide list (ssim_blur\\<organ>\\Blur_Mask), or ''."""
    ssim = child(place,SSIM_FOLDER)
    if not ssim:
        return ''
    try:
        with os.scandir(ssim) as entries:
            organs = sorted((entry.path for entry in entries if entry.is_dir()),key=lambda p:(p.casefold(),p))
    except OSError:
        return ''
    for organ in organs:
        found = child(organ,BLUR_MASK_FOLDER)
        if found:
            return found
    return ''


def blur_mask_path(run,slide_path):
    """A run's SSIM blur mask for the WSI at slide_path (Blur_Mask\\<wsi>.png), or None
    when the run has none for it. Checks the disk: call it in a worker."""
    folder = run.blur_folder if run is not None else ''
    if not folder:
        return None
    name = ntpath.splitext(ntpath.basename(str(slide_path)))[0]
    if ntpath.splitext(name)[1].casefold() in ('.svs','.ndpi'):
        name = ntpath.splitext(name)[0]
    path = os.path.join(folder,name+'.png')
    return path if os.path.isfile(path) else None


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
