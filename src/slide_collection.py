"""Supplied-mask collection indexing. Read image headers, never full pixels."""
from dataclasses import dataclass, field
import hashlib
import ntpath
import os
from PIL import Image
from mask_pixels import read_binary_mask
from slide_library import LibrarySlide, LibrarySnapshot, path_identity, read_slide_list

IMAGE_EXTENSIONS = {'.png','.jpg','.jpeg','.tif','.tiff'}
WSI_EXTENSIONS = {'.svs','.ndpi'}
MAX_FILES = 100_000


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
            now = scan_folder(path,WATCHED[key][1])[1]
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
            return path_identity(path),self.files.get(folder,{}).get(ntpath.basename(path).casefold())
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
    state: the files as they were (see CollectionSnapshot.files), or None on error."""
    value: str = ''
    found: object = ()
    state: object = None
    error: str = ''


# How each input's failure is introduced.
INPUT_ERRORS = {'image_folder':'Base images unavailable','list_file':'WSI list unavailable',
                'mask_folder':'Mask folder unavailable','mapping_folder':'Mapping folder unavailable'}
GROUPED = ('mask_folder','mapping_folder')


def image_kind(path):
    """'base' (RGB/RGBA), 'mask' (1-bit or grayscale) or 'unsupported', from the header."""
    with Image.open(path) as image:
        return 'base' if image.mode in ('RGB','RGBA') else 'mask' if image.mode in ('1','L') else 'unsupported'


def mask_candidate(path):
    kind = image_kind(path)
    if kind == 'mask':
        return True
    if kind == 'base':
        # Shared source/mask folders must not match ordinary color images as
        # masks. Decode only these extra RGB/RGBA candidates to distinguish them.
        try:
            read_binary_mask(path)
        except ValueError:
            return False
        return True
    return False


def index_input(name,value,progress=None):
    """Index one input (image_folder, list_file, mask_folder or mapping_folder) on its
    own: what it holds and its files' state. Errors are returned, not raised, so one
    input never hides another."""
    empty = {} if name in GROUPED else ()
    if not value:
        return InputIndex(found=empty)
    def report(fraction,detail):
        if progress is not None:
            progress(fraction,detail)
    def folder_progress(checked,total):
        if total is None:
            report(None,f'{checked:,} files found')
        elif name == 'mapping_folder':
            report(.95*checked/total,f'{checked:,}/{total:,} CSV files checked')
        else:
            report(.5*checked/total,f'{checked:,}/{total:,} file details')
    try:
        if name == 'image_folder':
            found,state = scan_folder(value,IMAGE_EXTENSIONS,folder_progress if progress else None)
            total = len(found)
            bases = []
            for checked,path in enumerate(found,1):
                if image_kind(path) == 'base':
                    bases.append(path)
                report(.5+.5*checked/total,
                       f'{len(bases):,} images · {checked:,}/{total:,} checked')
            found = tuple(bases)
            if not found:
                raise ValueError('No supported base images found.')
        elif name == 'list_file':
            state = list_state(value)
            found = read_slide_list(value,progress=(
                lambda checked,total,slides:report(.95*checked/total,
                    f'{slides:,} paths · {checked:,}/{total:,} lines')) if progress else None)
        elif name == 'mask_folder':
            found,state = scan_folder(value,IMAGE_EXTENSIONS,folder_progress if progress else None)
            total = len(found)
            masks = []
            for checked,path in enumerate(found,1):
                if mask_candidate(path):
                    masks.append(path)
                report(.5+.5*checked/total,
                       f'{len(masks):,} masks · {checked:,}/{total:,} checked')
            found = group_paths(masks,lambda path:mask_id(path) or slide_id(path))
        elif name == 'mapping_folder':
            found,state = scan_folder(value,{'.csv'},folder_progress if progress else None)
            found = group_paths(found)
        else:
            raise ValueError(f'Unknown collection input: {name}')
    except (OSError,ValueError,UnicodeError) as exc:
        return InputIndex(str(value),empty,None,f'{INPUT_ERRORS[name]}: {exc}')
    report(1.,'Index complete')
    return InputIndex(str(value),found,state)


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
        files=files)


def build_collection(*,source_mode='images',image_folder='',list_file='',mask_folder='',mapping_folder=''):
    """Index every input and match them, in one go (see index_input and
    combine_collection, which the window uses to index each input on its own)."""
    if source_mode not in ('images','wsi','both'):
        raise ValueError('Source mode must be images, wsi or both.')
    values = dict(image_folder=image_folder,list_file=list_file,mask_folder=mask_folder,mapping_folder=mapping_folder)
    return combine_collection({name:index_input(name,value) for name,value in values.items()})
