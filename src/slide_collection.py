"""Supplied-mask collection indexing. Read image headers, never full pixels."""
from dataclasses import dataclass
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


def folder_files(folder,extensions):
    paths = []
    with os.scandir(folder) as entries:
        for entry in entries:
            if ntpath.splitext(entry.name)[1].casefold() in extensions and entry.is_file():
                paths.append(entry.path)
                if len(paths) > MAX_FILES:
                    raise ValueError('Folder exceeds the 100,000-file indexing limit.')
    return tuple(sorted(paths,key=lambda p:(p.casefold(),p)))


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
    if image_folder:
        try:
            images = tuple(p for p in folder_files(image_folder,IMAGE_EXTENSIONS) if kind(p)=='base')
            if not images:
                raise ValueError('No supported base images found.')
        except (OSError,ValueError) as exc:
            image_error = f'Base images unavailable: {exc}'
    if list_file:
        try:
            wsis = read_slide_list(list_file)
        except (OSError,ValueError,UnicodeError) as exc:
            wsi_error = f'WSI list unavailable: {exc}'
    paths = (*images,*wsis)
    source_error = ' · '.join(error for error in (image_error,wsi_error) if error)
    source_mode = 'both' if image_folder and list_file else 'wsi' if list_file else 'images'
    if mask_folder:
        try:
            candidates = (p for p in folder_files(mask_folder,IMAGE_EXTENSIONS) if kind(p) == 'mask')
            masks = group_paths(candidates,lambda p:mask_id(p) or slide_id(p))
        except (OSError,ValueError) as exc:
            mask_error = f'Mask folder unavailable: {exc}'
    if mapping_folder:
        try:
            mappings = group_paths(folder_files(mapping_folder,{'.csv'}))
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
        mask_folder=str(mask_folder),mask_error=mask_error,image_error=image_error,wsi_error=wsi_error)
