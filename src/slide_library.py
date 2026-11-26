"""Session library index: read a TXT and CSV filenames, never decode a WSI."""
from dataclasses import dataclass, field
import heapq
import ntpath
import os
from pathlib import Path, PureWindowsPath
import sys

from share_paths import aliased, linux_path_on_windows, local_mappings


def path_identity(path):
    if PureWindowsPath(str(path)).is_absolute():
        return ntpath.normcase(ntpath.normpath(str(path)))
    return os.path.normcase(os.path.abspath(path))


def slide_stem(path):
    return ntpath.splitext(ntpath.basename(str(path)))[0]


def read_slide_list(path, windows=None, mappings=None, exists=os.path.isdir, progress=None):
    """UTF-8/BOM; quoted/relative paths and # comments; deduplicate by path.

    On Windows, a Linux path on a network share (/mnt/cl006/...) is read as the
    drive mapped to that share, or the share's UNC path (share_paths.
    linux_path_on_windows), so one list works on both systems. A path on a share
    read as another (share_paths.SHARE_ALIASES: cl002) is read from that one."""
    windows = sys.platform.startswith('win') if windows is None else windows
    root = Path(path).absolute().parent
    paths, seen = [], set()
    roots = {}   # each share is looked up once for the whole list
    # The drives and mounts, read once for the whole list (aliased reads them for drive paths).
    mappings = local_mappings() if mappings is None else mappings
    with open(path, encoding='utf-8-sig') as stream:
        if progress is not None:
            total_lines = sum(1 for _ in stream)
            stream.seek(0)
        for line_number, line in enumerate(stream, 1):
            text = line.strip()
            if not text or text.startswith('#'):
                if progress is not None:
                    progress(line_number,total_lines,len(paths))
                continue
            if text[0] in ('"', "'"):
                if len(text) < 2 or text[-1] != text[0]:
                    raise ValueError(f'WSI list line {line_number}: unmatched path quote.')
                text = text[1:-1].strip()
            if ntpath.splitext(text)[1].lower() not in ('.svs', '.ndpi'):
                raise ValueError(f'WSI list line {line_number}: expected an SVS or NDPI path.')
            text = aliased(text, mappings) if (text.startswith('/') or PureWindowsPath(text).is_absolute()) else text
            if windows and text.startswith('/') and not text.startswith('//'):
                local = linux_path_on_windows(text, mappings, exists, roots)
                if local is None:
                    folders = [part for part in text.split('/') if part][:2]
                    share = folders[-1] if folders else text
                    raise ValueError(
                        f'WSI list line {line_number}: {text} is a Linux path, and this computer '
                        f'has no drive mapped to its network share ({share}). Map the share '
                        f'to a drive letter in Windows, then reload the collection.')
                text = local
            if PureWindowsPath(text).is_absolute():
                text = ntpath.normpath(text)
            elif not os.path.isabs(text):
                text = os.path.normpath(str(root / text.replace('\\', os.sep)))
            else:
                text = os.path.normpath(text)
            identity = path_identity(text)
            if identity not in seen:
                seen.add(identity)
                paths.append(text)
            if len(paths) > 100_000:
                raise ValueError('The WSI list exceeds the 100,000-slide indexing limit.')
            if progress is not None:
                progress(line_number,total_lines,len(paths))
    if not paths:
        raise ValueError('The WSI list contains no SVS or NDPI paths.')
    return tuple(paths)


def csv_index(folder):
    """Immediate CSV filenames only; no recursion or reading CSV contents."""
    found = {}
    with os.scandir(folder) as entries:
        for entry in entries:
            if entry.name.lower().endswith('.csv') and entry.is_file():
                found.setdefault(entry.name[:-4].casefold(), []).append(entry.path)
    return {name: tuple(sorted(paths)) for name, paths in found.items()}


@dataclass(frozen=True)
class LibrarySlide:
    identity: str
    name: str
    path: str
    csv_paths: tuple = ()
    folder_hint: str = ''
    mappings_available: bool = False
    search_name: str = field(init=False, repr=False)
    search_filename: str = field(init=False, repr=False)

    def __post_init__(self):
        object.__setattr__(self,'search_name',self.name.casefold())
        object.__setattr__(self,'search_filename',ntpath.basename(self.path).casefold())

    @property
    def csv_path(self):
        return self.csv_paths[0] if len(self.csv_paths) == 1 else None

    @property
    def mapping_status(self):
        if not self.mappings_available:
            return 'Select mapping folder'
        if not self.csv_paths:
            return 'CSV missing'
        return 'CSV found' if len(self.csv_paths) == 1 else 'CSV ambiguous'


@dataclass(frozen=True)
class LibrarySnapshot:
    list_file: str = ''
    mapping_folder: str = ''
    slides: tuple = ()
    list_error: str = ''
    mapping_error: str = ''

    @property
    def ready(self):
        return bool(self.slides) and not self.list_error

    @property
    def mappings_ready(self):
        return bool(self.mapping_folder) and not self.mapping_error

    @property
    def search_ready(self):
        return self.ready and self.mappings_ready

    @property
    def missing(self):
        return tuple(slide for slide in self.slides if not slide.csv_paths) if self.mappings_ready else ()

    @property
    def ambiguous(self):
        return tuple(slide for slide in self.slides if len(slide.csv_paths) > 1)

    def suggestions(self, query, limit=None):
        """The slides matching query, best first: all of them, or the best limit."""
        needle = query.strip().casefold()
        if not needle:
            return ()
        def ranked():
            for slide in self.slides:
                name, filename = slide.search_name, slide.search_filename
                position = name.find(needle)
                if position < 0:
                    position = filename.find(needle)
                if position >= 0:
                    yield ((needle not in (name,filename), position != 0, position, name, slide.identity), slide)
        if limit is None:
            return tuple(slide for _, slide in sorted(ranked(), key=lambda item:item[0]))
        return tuple(slide for _, slide in heapq.nsmallest(limit, ranked(), key=lambda item:item[0]))

    def listing(self):
        """Every slide, by name: what an empty search shows."""
        return tuple(sorted(self.slides, key=lambda slide:(slide.search_name, slide.identity)))

    def resolve(self, query, selected=None):
        """Never infer uniqueness from the rows visible in the popup."""
        if selected is not None:
            return next((s for s in self.slides if s.identity == selected), None)
        needle = query.strip().casefold()
        if not needle:
            return None
        exact = [s for s in self.slides if needle in (s.search_name, s.search_filename)]
        if len(exact) == 1:
            return exact[0]
        if exact:
            return None
        matches = [s for s in self.slides if needle in s.search_filename]
        return matches[0] if len(matches) == 1 else None


def build_library(list_file='', mapping_folder=''):
    """Independent errors: an unavailable mapping folder must not hide the list."""
    paths, mappings = (), {}
    list_error = mapping_error = ''
    if list_file:
        try:
            paths = read_slide_list(list_file)
        except (OSError, ValueError, UnicodeError) as exc:
            list_error = f'WSI list unavailable: {exc}'
    if mapping_folder:
        try:
            mappings = csv_index(mapping_folder)
        except OSError as exc:
            mapping_error = f'Mapping folder unavailable: {exc}'
    counts = {}
    for path in paths:
        name = slide_stem(path).casefold()
        counts[name] = counts.get(name, 0) + 1
    available = bool(mapping_folder) and not mapping_error
    slides = tuple(LibrarySlide(path_identity(path), slide_stem(path), path,
                                mappings.get(slide_stem(path).casefold(), ()),
                                ntpath.dirname(path) if counts[slide_stem(path).casefold()] > 1 else '',
                                available) for path in paths)
    return LibrarySnapshot(list_file, mapping_folder, slides, list_error, mapping_error)
