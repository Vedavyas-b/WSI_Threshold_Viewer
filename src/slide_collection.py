"""Supplied-mask collection indexing. Read image headers, never full pixels."""
from dataclasses import dataclass, field
import hashlib
import ntpath
import os
from PIL import Image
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


def scan_folder(folder,extensions):
    """(sorted paths, {name: (size, modified)}) of the folder's files with these extensions.
    On Windows the sizes and times come with the listing itself, at no extra cost."""
    paths,state = [],{}
    with os.scandir(folder) as entries:
        for entry in entries:
            if ntpath.splitext(entry.name)[1].casefold() in extensions and entry.is_file():
                paths.append(entry.path)
                if len(paths) > MAX_FILES:
                    raise ValueError('Folder exceeds the 100,000-file indexing limit.')
                info = entry.stat()
                state[entry.name.casefold()] = (info.st_size,info.st_mtime_ns)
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


def disk_changes(snapshot):
    """{input: 'n added, n removed, n updated'} for files changed on disk since the
    snapshot was built. Only names, sizes and times are read, never the files. An
    unreachable folder is skipped: the check stays quiet rather than warn."""
    changes = {}
    for key,before in snapshot.files.items():
        path = getattr(snapshot,key)
        try:
            if key == 'list_file':
                # The small list is read again only when its size or time changed.
                if file_state(path) != before[:2] and file_digest(path) != before[2]:
                    changes[key] = 'updated'
                continue
            now = scan_folder(path,WATCHED[key][1])[1]
        except (OSError,ValueError):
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


def build_collection(*,source_mode='images',image_folder='',list_file='',mask_folder='',mapping_folder=''):
    if source_mode not in ('images','wsi','both'):
        raise ValueError('Source mode must be images, wsi or both.')
    paths,masks,mappings = (),{},{}
    source_error = mask_error = mapping_error = ''
    kinds = {}
    def kind(path):
        identity = path_identity(path)
        if identity not in kinds:
            with Image.open(path) as image:
                kinds[identity] = ('base' if image.mode in ('RGB','RGBA') else
                                   'mask' if image.mode in ('1','L') else 'unsupported')
        return kinds[identity]
    image_error = wsi_error = ''
    images,wsis = (),()
    files = {}
    if image_folder:
        try:
            found,state = scan_folder(image_folder,IMAGE_EXTENSIONS)
            images = tuple(p for p in found if kind(p)=='base')
            if not images:
                raise ValueError('No supported base images found.')
            files['image_folder'] = state
        except (OSError,ValueError) as exc:
            image_error = f'Base images unavailable: {exc}'
    if list_file:
        try:
            state = list_state(list_file)
            wsis = read_slide_list(list_file)
            files['list_file'] = state
        except (OSError,ValueError,UnicodeError) as exc:
            wsi_error = f'WSI list unavailable: {exc}'
    paths = (*images,*wsis)
    source_error = ' · '.join(error for error in (image_error,wsi_error) if error)
    source_mode = 'both' if image_folder and list_file else 'wsi' if list_file else 'images'
    if mask_folder:
        try:
            found,state = scan_folder(mask_folder,IMAGE_EXTENSIONS)
            candidates = (p for p in found if kind(p) == 'mask')
            masks = group_paths(candidates,lambda p:mask_id(p) or slide_id(p))
            files['mask_folder'] = state
        except (OSError,ValueError) as exc:
            mask_error = f'Mask folder unavailable: {exc}'
    if mapping_folder:
        try:
            found,state = scan_folder(mapping_folder,{'.csv'})
            mappings = group_paths(found)
            files['mapping_folder'] = state
        except (OSError,ValueError) as exc:
            mapping_error = f'Mapping folder unavailable: {exc}'
    def representation(path):
        return slide_id(path),('WSI' if ntpath.splitext(path)[1].casefold() in WSI_EXTENSIONS else 'PNG')
    sources = group_paths(paths,representation)
    mask_ready = bool(mask_folder) and not mask_error
    mapping_ready = bool(mapping_folder) and not mapping_error
    slides = tuple(CollectionSlide(
        identity=path_identity(path),name=slide_id(path),path=path,
        csv_paths=mappings.get(slide_id(path),()),mappings_available=mapping_ready,
        mask_paths=masks.get(slide_id(path),()),masks_available=mask_ready,
        source_paths=sources[representation(path)],
        folder_hint=ntpath.dirname(path) if len(sources[representation(path)])>1 else '') for path in paths)
    return CollectionSnapshot(list_file=str(list_file),
        mapping_folder=str(mapping_folder),slides=slides,list_error=source_error,
        mapping_error=mapping_error,source_mode=source_mode,
        image_folder=str(image_folder),
        mask_folder=str(mask_folder),mask_error=mask_error,image_error=image_error,wsi_error=wsi_error,
        files=files)
