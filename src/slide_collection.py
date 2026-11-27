"""Supplied-mask collection indexing. Image headers tell base images from masks;
only RGB/RGBA files in the mask folder are decoded, to tell binary masks from
colour images. A run's heatmap folder (Heatmap_AiraDesk, or AiraDesk_ann) can stand
for the mask folder: each WSI's heatmap (Anomaly.png or heatmap_0.png, see run_folder)
is its tissue mask, found by its folder names without being opened."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass, field
import hashlib
import ntpath
import os
from PIL import Image
from mask_pixels import HEATMAP_IMAGE, HEATMAP_MASK, heatmap_wsi_name
from run_names import HEATMAP_FOLDERS, matches
from slide_library import LibrarySlide, LibrarySnapshot, path_identity, read_slide_list

IMAGE_EXTENSIONS = {'.png','.jpg','.jpeg','.tif','.tiff'}
WSI_EXTENSIONS = {'.svs','.ndpi'}
MAX_FILES = 100_000
# Files checked at once. A network share answers several requests together, and
# Pillow decodes without holding Python's lock, so the checks overlap.
CHECK_WORKERS = 4
# A file that cannot be opened as an image is skipped, not fatal to its folder.
UNREADABLE = (OSError,ValueError,Image.DecompressionBombError)


def slide_id(path):
    """Strip only known file extensions, never arbitrary portions of an ID."""
    name = ntpath.basename(str(path))
    stem,extension = ntpath.splitext(name)
    if extension.casefold() in IMAGE_EXTENSIONS | WSI_EXTENSIONS | {'.csv'}:
        name = stem
    stem,extension = ntpath.splitext(name)
    if extension.casefold() in WSI_EXTENSIONS:
        name = stem
    return name.casefold()


def scan_folder(folder,extensions,progress=None):
    """(sorted paths, {name: (size, modified)}) of the folder's files with these extensions.
    On Windows the sizes and times come with the listing itself, at no extra cost.
    When requested, report (found, None) while listing and (checked, total)
    while collecting file details."""
    paths,state = [],{}
    with os.scandir(folder) as entries:
        if progress is None:
            for entry in entries:
                if ntpath.splitext(entry.name)[1].casefold() in extensions and entry.is_file():
                    paths.append(entry.path)
                    if len(paths) > MAX_FILES:
                        raise ValueError('Folder exceeds the 100,000-file indexing limit.')
                    info = entry.stat()
                    state[entry.name.casefold()] = (info.st_size,info.st_mtime_ns)
        else:
            matches = []
            for entry in entries:
                if ntpath.splitext(entry.name)[1].casefold() in extensions and entry.is_file():
                    matches.append(entry)
                    if len(matches) > MAX_FILES:
                        raise ValueError('Folder exceeds the 100,000-file indexing limit.')
                    progress(len(matches),None)
            for checked,entry in enumerate(matches,1):
                paths.append(entry.path)
                info = entry.stat()
                state[entry.name.casefold()] = (info.st_size,info.st_mtime_ns)
                progress(checked,len(matches))
    return tuple(sorted(paths,key=lambda p:(p.casefold(),p))),state


def heatmap_folder(path):
    """Whether a mask folder is a run's heatmap folder, by its name (run_names:
    Heatmap_AiraDesk, AiraDesk_ann, or a name the user added)."""
    return bool(path) and matches(HEATMAP_FOLDERS,ntpath.basename(str(path).rstrip('\\/')))


def heatmap_wsi(path):
    """The WSI id of a run's heatmap: its WSI folder's name (mask_pixels.heatmap_wsi_name)."""
    return slide_id(heatmap_wsi_name(path))


def file_key(folder,path):
    """How a folder's state names one of its files: the name, or for a heatmap folder
    the path inside it (every WSI's heatmap is named alike)."""
    if heatmap_folder(folder):
        return ntpath.relpath(str(path),str(folder)).replace('\\','/').casefold()
    return ntpath.basename(str(path)).casefold()


def wsi_heatmap(path,name):
    """(path, stat) of the heatmap in a WSI's folder of a heatmap folder:
    heatmap\\<wsi>\\Anomaly.png, else heatmap\\heatmap_0.png; None without one."""
    for mask in (os.path.join(path,'heatmap',name,HEATMAP_MASK),os.path.join(path,'heatmap',HEATMAP_IMAGE)):
        try:
            return mask,os.stat(mask)
        except OSError:
            continue
    return None


def heatmap_wsi_folders(folder):
    """[(path, name)] of a heatmap folder's WSI folders: one listing of the folder,
    before each WSI's heatmap is looked up (scan_heatmaps)."""
    with os.scandir(folder) as entries:
        folders = [(entry.path,entry.name) for entry in entries if entry.is_dir()]
    if len(folders) > MAX_FILES:
        raise ValueError('Folder exceeds the 100,000-file indexing limit.')
    return folders


def scan_heatmaps(folder,progress=None,folders=None,checked=None):
    """(sorted paths, {path inside: (size, modified)}) of each WSI's heatmap in a
    heatmap folder (wsi_heatmap). A WSI folder without one is left out.
    progress(found, None) follows as they are found, and checked(done, total) after
    each WSI folder looked at: on a shared drive each look is a round trip, so most
    of the time goes here. folders: heatmap_wsi_folders already read."""
    folders = heatmap_wsi_folders(folder) if folders is None else folders
    paths,state = [],{}
    for done,(path,name) in enumerate(folders,1):
        found = wsi_heatmap(path,name)
        if found is not None:
            mask,info = found
            paths.append(mask)
            state[file_key(folder,mask)] = (info.st_size,info.st_mtime_ns)
            if progress is not None:
                progress(len(paths),None)
        if checked is not None:
            checked(done,len(folders))
    return tuple(sorted(paths,key=lambda p:(p.casefold(),p))),state


def folder_listing(name,value,progress=None):
    """An input folder's (paths, state), as scan_folder gives them; a run's heatmap
    folder as the mask folder lists its heatmaps (scan_heatmaps)."""
    if name == 'mask_folder' and heatmap_folder(value):
        return scan_heatmaps(value,progress)
    return scan_folder(value,WATCHED[name][1],progress)


def folder_files(folder,extensions):
    return scan_folder(folder,extensions)[0]


def file_state(path):
    info = os.stat(path)
    return info.st_size,info.st_mtime_ns


def file_digest(path):
    with open(path,'rb') as stream:
        return hashlib.sha256(stream.read()).hexdigest()


def list_state(path):
    """(size, modified, contents hash) of the WSI list. The hash lets an edit that
    was undone (same contents, new time) count as unchanged."""
    return (*file_state(path),file_digest(path))


# What the disk check looks at, and how its tooltip names each input.
WATCHED = {'image_folder':('Base images folder',IMAGE_EXTENSIONS),'list_file':('WSI list',None),
           'mask_folder':('Mask folder',IMAGE_EXTENSIONS),'mapping_folder':('Mapping folder',{'.csv'})}


def disk_changes(snapshot,*,strict=False):
    """{input: 'n added, n removed, n updated'} for files changed on disk since the
    snapshot was built. Folder checks read names, sizes and times, not pixels.
    A routine check skips unreachable inputs; an explicit reload marks them so
    the affected input is retried and can report its error. Explicit reloads
    always hash the small WSI list, even if its size and time are unchanged."""
    changes = {}
    for key,before in snapshot.files.items():
        path = getattr(snapshot,key)
        try:
            if key == 'list_file':
                if (strict or file_state(path) != before[:2]) and file_digest(path) != before[2]:
                    changes[key] = 'updated'
                continue
            now = folder_listing(key,path)[1]
        except (OSError,ValueError):
            if strict:
                changes[key] = 'unavailable'
            continue
        counts = ((len(now.keys()-before.keys()),'added'),(len(before.keys()-now.keys()),'removed'),
                  (sum(now[name] != before[name] for name in now.keys() & before.keys()),'updated'))
        text = ', '.join(f'{count:,} {word}' for count,word in counts if count)
        if text:
            changes[key] = text
    return changes


@dataclass(frozen=True)
class Listing:
    """An input as listed before it is indexed, without opening its files: a folder's
    paths and state (as scan_folder gives them), or the WSI list's state and lines."""
    paths: tuple = ()
    state: object = None
    lines: int = 0


def list_input(name,value,found=None,folders=None,checked=None):
    """List one input (see Listing). found(count) follows as a folder's files are
    found. A run's heatmap folder (the masks) takes its WSI folders already read
    and checked(done, total) as in scan_heatmaps. Raises OSError, ValueError or
    UnicodeError, as index_input reports them."""
    if name == 'mask_folder' and heatmap_folder(value) and (folders is not None or checked is not None):
        listed = (lambda count,total:found(count)) if found else None
        return Listing(*scan_heatmaps(value,listed,folders,checked))
    if name == 'list_file':
        info = os.stat(value)
        with open(value,'rb') as stream:
            data = stream.read()
        lines = data.count(b'\n')+(1 if data and not data.endswith(b'\n') else 0)
        return Listing(state=(info.st_size,info.st_mtime_ns,hashlib.sha256(data).hexdigest()),lines=lines)
    listed = (lambda count,total:found(count) if total is None else None) if found else None
    return Listing(*folder_listing(name,value,listed))


def changed_since(name,before,now):
    """Whether an input's state (see CollectionSnapshot.files) differs from before.
    The WSI list counts as changed only if its contents did."""
    if before is None or now is None:
        return True
    return before[2] != now[2] if name == 'list_file' else before != now


def mask_id(path):
    stem = ntpath.splitext(ntpath.basename(str(path)))[0]
    if not stem.casefold().endswith('_mask'):
        return None
    return slide_id(stem[:-5])


def group_paths(paths,key=slide_id):
    groups = {}
    for path in paths:
        identity = key(path)
        if identity:
            groups.setdefault(identity,[]).append(path)
    return {key:tuple(values) for key,values in groups.items()}


@dataclass(frozen=True)
class CollectionSlide(LibrarySlide):
    mask_paths: tuple = ()
    masks_available: bool = False
    source_paths: tuple = ()

    @property
    def source_type(self):
        return 'WSI' if ntpath.splitext(self.path)[1].casefold() in WSI_EXTENSIONS else 'PNG'

    @property
    def mask_path(self):
        return self.mask_paths[0] if len(self.mask_paths) == 1 else None

    @property
    def mask_status(self):
        if not self.masks_available:
            return 'Select mask folder'
        return 'Mask missing' if not self.mask_paths else 'Mask found' if len(self.mask_paths) == 1 else 'Mask ambiguous'

    @property
    def source_ambiguous(self):
        return len(self.source_paths) > 1

    @property
    def collection_status(self):
        prefix = 'Source ambiguous · ' if self.source_ambiguous else ''
        return prefix+self.mask_status+' · '+self.mapping_status

    @property
    def collection_state(self):
        if self.source_ambiguous or len(self.mask_paths)>1 or len(self.csv_paths)>1:
            return 'ambiguous'
        if not self.masks_available or not self.mappings_available:
            return 'unchecked'
        return 'found' if self.open_ready else 'missing'

    @property
    def open_ready(self):
        return not self.source_ambiguous and self.mask_path is not None and self.csv_path is not None


@dataclass(frozen=True)
class CollectionSnapshot(LibrarySnapshot):
    source_mode: str = 'images'
    image_folder: str = ''
    mask_folder: str = ''
    mask_error: str = ''
    image_error: str = ''
    wsi_error: str = ''
    # Each loaded input's files as they were on disk: {input: {name: (size, modified)}},
    # or (size, modified, contents hash) for the WSI list. The disk check compares against it.
    files: dict = field(default_factory=dict,compare=False,repr=False)
    # Image files that could not be read and were skipped: {input: (paths)}.
    unreadable: dict = field(default_factory=dict,compare=False,repr=False)

    def find(self,identity):
        """The slide with this path identity, or None. The lookup is built once."""
        index = self.__dict__.get('_index')
        if index is None:
            index = {slide.identity:slide for slide in self.slides}
            object.__setattr__(self,'_index',index)
        return index.get(identity)

    def stamp(self,slide):
        """Which mask and CSV files the collection names for slide, and their size and
        time when it was indexed: a view opened from it is current while this matches."""
        def one(folder,path):
            return path_identity(path),self.files.get(folder,{}).get(file_key(getattr(self,folder,''),path))
        return slide.identity,one('mask_folder',slide.mask_path),one('mapping_folder',slide.csv_path)

    @property
    def ready(self):
        # A failed optional source does not hide working views from the other.
        return bool(self.slides)

    @property
    def masks_ready(self):
        return bool(self.mask_folder) and not self.mask_error

    @property
    def search_ready(self):
        return self.ready and self.mappings_ready and self.masks_ready

    @property
    def missing_masks(self):
        return tuple(s for s in self.slides if not s.mask_paths) if self.masks_ready else ()

    @property
    def missing_csvs(self):
        return super().missing

    @property
    def missing(self):
        return tuple(s for s in self.slides if
                     (self.masks_ready and not s.mask_paths) or
                     (self.mappings_ready and not s.csv_paths))

    @property
    def ambiguous(self):
        return tuple(s for s in self.slides if s.source_ambiguous or len(s.mask_paths)>1 or len(s.csv_paths)>1)


@dataclass(frozen=True)
class InputIndex:
    """One input of a collection, indexed on its own. found: the base images or WSIs
    (a tuple of paths) for a source, {slide id: paths} for the mask or mapping folder.
    state: the files as they were (see CollectionSnapshot.files), or None on error.
    unreadable: image files skipped because they could not be read."""
    value: str = ''
    found: object = ()
    state: object = None
    error: str = ''
    unreadable: tuple = ()


# How each input's failure is introduced.
INPUT_ERRORS = {'image_folder':'Base images unavailable','list_file':'WSI list unavailable',
                'mask_folder':'Mask folder unavailable','mapping_folder':'Mapping folder unavailable'}
GROUPED = ('mask_folder','mapping_folder')


def image_kind(path):
    """'base' (RGB/RGBA), 'mask' (1-bit or grayscale) or 'unsupported', from the header."""
    with Image.open(path) as image:
        return 'base' if image.mode in ('RGB','RGBA') else 'mask' if image.mode in ('1','L') else 'unsupported'


def base_image(path):
    return image_kind(path) == 'base'


# The colours an RGB or RGBA mask may hold (the rule read_binary_mask applies on opening).
BINARY_COLOURS = {'RGB':{(0,0,0),(255,255,255)},'RGBA':{(0,0,0,255),(255,255,255,255)}}


def mask_candidate(path):
    """Whether path is a mask: 1-bit or grayscale storage (from the header), or RGB/RGBA
    storage holding only opaque black and white. A folder can hold base images and
    masks together, so RGB/RGBA files are decoded to tell the two apart; Pillow counts
    their colours itself, without a copy of the pixels."""
    with Image.open(path) as image:
        if image.mode in ('1','L'):
            return True
        allowed = BINARY_COLOURS.get(image.mode)
        if allowed is None:
            return False
        colours = image.getcolors(len(allowed))   # None: more colours than a mask has
        return colours is not None and all(colour in allowed for _,colour in colours)


def input_check(name,value=''):
    """The per-file check an input's files get (None: its files are not opened; a run's
    heatmaps are known by their place). Looked up when called, so tests can replace
    the check functions."""
    if name == 'mask_folder' and heatmap_folder(value):
        return None
    return {'image_folder':base_image,'mask_folder':mask_candidate}.get(name)


def check_key(check,path,state):
    return (check.__name__,path,state.get(ntpath.basename(path).casefold()))


def files_to_open(name,listing,known,value=''):
    """How many of a listed input's files indexing will open: those whose check is
    not already known (see check_files)."""
    check = input_check(name,value)
    if check is None:
        return 0
    known = known or {}
    return sum(check_key(check,path,listing.state) not in known for path in listing.paths)


def check_files(paths,check,state,known,report):
    """(paths for which check(path) is true, in their order; paths that could not be read).

    CHECK_WORKERS files are checked at once. known caches the answers across loads by
    (check, path, size and time), so an unchanged file is not opened again; files
    that could not be read are left out of it and tried again next time.
    report(checked, passed, opened) follows each file: checked and passed count every
    file, opened is the fraction of the files to open that have been. Raising in it
    (a cancel) stops the files not yet started and waits for those being read."""
    known = {} if known is None else known
    passed,unreadable,todo = {},[],[]
    for path in paths:
        key = check_key(check,path,state)
        if key in known:
            passed[path] = known[key]
        else:
            todo.append((path,key))
    done,count = len(passed),sum(passed.values())
    if todo:
        pool = ThreadPoolExecutor(CHECK_WORKERS,thread_name_prefix='collection-check')
        try:
            futures = {pool.submit(check,path):(path,key) for path,key in todo}
            for opened,future in enumerate(as_completed(futures),1):
                path,key = futures[future]
                try:
                    passed[path] = known[key] = bool(future.result())
                    count += passed[path]
                except UNREADABLE:
                    unreadable.append(path)
                done += 1
                report(done,count,opened/len(todo))
        finally:
            pool.shutdown(wait=True,cancel_futures=True)
    elif paths:
        report(done,count,1.)
    return [path for path in paths if passed.get(path)],tuple(sorted(unreadable,key=lambda p:(p.casefold(),p)))


def failed_input(name,value,exc):
    empty = {} if name in GROUPED else ()
    return InputIndex(str(value),empty,None,f'{INPUT_ERRORS[name]}: {exc}')


def index_input(name,value,progress=None,known=None,listing=None):
    """Index one input (image_folder, list_file, mask_folder or mapping_folder) on its
    own: what it holds and its files' state. Errors are returned, not raised, so one
    input never hides another. known: see check_files. listing: the input as
    list_input gave it, so it is not listed again.

    progress(fraction, detail): fraction is the share of this input's work done
    (the files it opens, or the WSI list's lines), or None while it only lists."""
    empty = {} if name in GROUPED else ()
    if not value:
        return InputIndex(found=empty)
    def report(fraction,detail):
        if progress is not None:
            progress(fraction,detail)
    def listed():
        if listing is None:
            return folder_listing(name,value,(lambda count,total:report(
                None,f'{count:,} files found') if total is None else None) if progress else None)
        return listing.paths,listing.state
    unreadable = ()
    try:
        if name == 'image_folder':
            found,state = listed()
            total = len(found)
            found,unreadable = check_files(found,input_check(name),state,known,lambda checked,count,opened:report(
                opened,f'{count:,} images · {checked:,}/{total:,} checked'))
            found = tuple(found)
            if not found:
                raise ValueError('No supported base images found.')
        elif name == 'list_file':
            state = list_state(value) if listing is None else listing.state
            found = read_slide_list(value,progress=(
                lambda checked,total,slides:report(checked/total,
                    f'{slides:,} paths · {checked:,}/{total:,} lines')) if progress else None)
        elif name == 'mask_folder' and heatmap_folder(value):
            found,state = listed()
            if not found:
                raise ValueError('No WSI heatmaps (Anomaly.png or heatmap_0.png) found.')
            found = group_paths(found,heatmap_wsi)
        elif name == 'mask_folder':
            found,state = listed()
            total = len(found)
            masks,unreadable = check_files(found,input_check(name),state,known,lambda checked,count,opened:report(
                opened,f'{count:,} masks · {checked:,}/{total:,} checked'))
            found = group_paths(masks,lambda path:mask_id(path) or slide_id(path))
        elif name == 'mapping_folder':
            found,state = listed()
            found = group_paths(found)
        else:
            raise ValueError(f'Unknown collection input: {name}')
    except (OSError,ValueError,UnicodeError) as exc:
        return failed_input(name,value,exc)
    report(1.,'Index complete')
    return InputIndex(str(value),found,state,unreadable=unreadable)


def combine_collection(indexes):
    """The collection from its inputs' indexes ({input: InputIndex}): matching only,
    in memory, with no file access."""
    get = lambda name:indexes.get(name) or InputIndex(found={} if name in GROUPED else ())
    images,wsis,masks,mappings = (get(name) for name in ('image_folder','list_file','mask_folder','mapping_folder'))
    paths = (*images.found,*wsis.found)
    source_error = ' · '.join(error for error in (images.error,wsis.error) if error)
    source_mode = 'both' if images.value and wsis.value else 'wsi' if wsis.value else 'images'
    files = {name:index.state for name,index in (('image_folder',images),('list_file',wsis),
             ('mask_folder',masks),('mapping_folder',mappings)) if index.state is not None}
    def representation(path):
        return slide_id(path),('WSI' if ntpath.splitext(path)[1].casefold() in WSI_EXTENSIONS else 'PNG')
    sources = group_paths(paths,representation)
    mask_ready = bool(masks.value) and not masks.error
    mapping_ready = bool(mappings.value) and not mappings.error
    slides = tuple(CollectionSlide(
        identity=path_identity(path),name=slide_id(path),path=path,
        csv_paths=mappings.found.get(slide_id(path),()),mappings_available=mapping_ready,
        mask_paths=masks.found.get(slide_id(path),()),masks_available=mask_ready,
        source_paths=sources[representation(path)],
        folder_hint=ntpath.dirname(path) if len(sources[representation(path)])>1 else '') for path in paths)
    return CollectionSnapshot(list_file=wsis.value,
        mapping_folder=mappings.value,slides=slides,list_error=source_error,
        mapping_error=mappings.error,source_mode=source_mode,
        image_folder=images.value,
        mask_folder=masks.value,mask_error=masks.error,image_error=images.error,wsi_error=wsis.error,
        files=files,unreadable={name:index.unreadable for name,index in
                                (('image_folder',images),('mask_folder',masks)) if index.unreadable})


def build_collection(*,source_mode='images',image_folder='',list_file='',mask_folder='',mapping_folder=''):
    """Index every input and match them, in one go (see index_input and
    combine_collection, which the window uses to index each input on its own)."""
    if source_mode not in ('images','wsi','both'):
        raise ValueError('Source mode must be images, wsi or both.')
    values = dict(image_folder=image_folder,list_file=list_file,mask_folder=mask_folder,mapping_folder=mapping_folder)
    return combine_collection({name:index_input(name,value) for name,value in values.items()})
