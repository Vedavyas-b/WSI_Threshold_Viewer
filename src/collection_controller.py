"""Session-only supplied-mask collection configuration and background indexing.

The loaded collection changes only when it is reloaded. Until the collection is
complete (search ready), each chosen input loads at once; after that a changed
input waits for Reload Collection and is only marked as changed. A light check
in the background notices files added, removed or updated in the loaded inputs.

Each input is indexed on its own worker, so choosing the mask folder while the
WSI list is still being read neither waits for it nor reads it again. When an
input finishes, the inputs are matched again in memory (combine_collection).
"""
import time
from PySide6 import QtCore as C, QtWidgets as W
from file_tasks import Job
from slide_collection import WATCHED, CollectionSnapshot, InputIndex, combine_collection, disk_changes, file_digest, index_input
from slide_library import path_identity

INPUTS = ('image_folder','list_file','mask_folder','mapping_folder')
CHECK_EVERY_MS = 5*60_000   # light on the shared drive; returning to the app also checks
CHECK_AT_MOST_EVERY = 5   # seconds: switching windows back and forth checks once


def same_path(first,second):
    return first == second or bool(first and second) and path_identity(first) == path_identity(second)


def collection_name(mapping_folder,mask_folder=''):
    """The run that a collection's results belong to, or None.

    Results are laid out as <run>\\<subset>\\mapping (for example
    Merck_Coreset_Run_20x_224_40x_224\\Augmentation_WSIs\\mapping): the mapping
    folder's parent's parent is the run. The subset and the mapping folder's own
    name (mapping, mapping_500_580_blur_1.0, ...) are left out: the run tells
    collections apart, and the viewer sets its own thresholds. Without a mapping
    folder the mask folder is used the same way. Near a drive or share root, the
    nearest name there is is used.
    """
    folder = mapping_folder or mask_folder
    if not folder:
        return None
    text = str(folder).replace('\\','/')
    names = [part for part in text.split('/') if part]
    # A drive (Y:) or a server share (\\server\\share) is not a name.
    if text.startswith('//'):
        names = names[2:]
    elif names and names[0].endswith(':'):
        names = names[1:]
    if not names:
        return str(folder)
    return names[-3] if len(names) >= 3 else names[0]


class CollectionController(C.QObject):
    changed = C.Signal()         # the loaded collection, or its loading state, changed
    hints_changed = C.Signal()   # only the changed-input or changed-on-disk marks changed

    def __init__(self,parent=None):
        super().__init__(parent)
        self.source_mode = 'images'
        # True while no tab is open: with no views to keep as they are, every
        # change applies at once and there is nothing to reload.
        self.apply_at_once = False
        self.image_folder = self.list_file = self.mask_folder = self.mapping_folder = ''
        self.applied = dict.fromkeys(INPUTS,'')   # the inputs of the loaded (or loading) collection
        self.snapshot = CollectionSnapshot()
        self.loading = False
        self.revision = 0
        # Each applied input's index, and its job while one runs: {input: (token, Job)}.
        # A token newer than the running job's means it restarts when it ends.
        self.indexes = {name:InputIndex(found={} if name in ('mask_folder','mapping_folder') else ())
                        for name in INPUTS}
        self.jobs = {}
        self.tokens = dict.fromkeys(INPUTS,0)
        # One worker per input: they mostly wait on the shared drive, so together they
        # take about as long as the slowest one.
        self.pool = C.QThreadPool(self)
        self.pool.setMaxThreadCount(len(INPUTS))
        # Files changed on disk since the collection was loaded: {input: description}.
        self.disk_changes = {}
        self.check_job = None
        self.checked_at = 0.
        self.check_pool = C.QThreadPool(self)
        self.check_pool.setMaxThreadCount(1)
        # Contents hashes of the masks and CSVs that views use: {(identity, (size, time)): hash}.
        # A file whose time changed but whose contents did not (an undone edit) is unchanged.
        self.digests = {}
        self.digest_jobs = {}
        self.check_timer = C.QTimer(self)
        self.check_timer.setInterval(CHECK_EVERY_MS)
        self.check_timer.timeout.connect(self.check_disk)
        self.check_timer.start()
        app = W.QApplication.instance()
        if app is not None:
            # A bound method, so the connection ends with this object.
            app.applicationStateChanged.connect(self.application_state)

    def application_state(self,state):
        """Coming back to the app (after copying files in Explorer, say) checks the disk."""
        if state == C.Qt.ApplicationActive:
            self.check_disk()

    def configure(self,*,source_mode=None,image_folder=None,list_file=None,mask_folder=None,mapping_folder=None):
        if source_mode is not None and source_mode not in ('images','wsi','both'):
            raise ValueError('Source mode must be images, wsi or both.')
        chosen = []
        for name,value in (('image_folder',image_folder),('list_file',list_file),
                           ('mask_folder',mask_folder),('mapping_folder',mapping_folder)):
            if value is not None:
                setattr(self,name,str(value))
                chosen.append(name)
        self.source_mode = 'both' if self.image_folder and self.list_file else 'wsi' if self.list_file else 'images'
        if self.snapshot.search_ready and not self.apply_at_once:
            # A complete collection stays as loaded until Reload Collection.
            self.hints_changed.emit()
        else:
            # Only what was chosen (read again even if it is the same folder) and any
            # other change waiting: inputs already indexed keep their index.
            self.apply_changed(chosen)

    def set_apply_at_once(self,value):
        """Called when the last tab closes (True) or a tab opens (False). Closing the
        last tab applies changed inputs and files changed on disk."""
        value = bool(value)
        if value == self.apply_at_once:
            return
        self.apply_at_once = value
        if value and (self.pending_inputs() or self.disk_changes):
            self.apply_changed(self.disk_changes)

    def pending_inputs(self):
        """The inputs changed since the collection was loaded, in display order."""
        return tuple(name for name in INPUTS if not same_path(getattr(self,name),self.applied[name]))

    def remove(self,name):
        """Remove the PNG folder or WSI list at once: an explicit removal needs no
        Reload. Other changed inputs stay pending."""
        setattr(self,name,'')
        self.source_mode = 'both' if self.image_folder and self.list_file else 'wsi' if self.list_file else 'images'
        if not self.applied[name]:
            self.hints_changed.emit()   # it was never loaded: only its ⓘ goes away
            return
        self.applied[name] = ''
        self._index((name,))

    def reload(self):
        """Reload Collection: every input is read again, changed or not."""
        self.applied = {name:getattr(self,name) for name in INPUTS}
        self._index(INPUTS)

    def apply_changed(self,also=()):
        """Load the inputs chosen since the collection was loaded, and those in also
        (inputs whose files changed on disk). The others keep their index."""
        names = set(self.pending_inputs())|set(also)
        for name in names:
            self.applied[name] = getattr(self,name)
        self._index(tuple(name for name in INPUTS if name in names))

    @property
    def job(self):
        """A running index job, or None once every input is indexed (closing waits for it)."""
        return next((job for _,job in self.jobs.values()),None)

    def input_loading(self,*names):
        """Whether any of these inputs is being indexed."""
        return any(name in self.jobs for name in names)

    def _index(self,names):
        """Index these inputs in the background, each on its own; the others keep theirs."""
        self.disk_changes = {}
        self.revision += 1
        for name in names:
            self.tokens[name] += 1
            if name not in self.jobs:
                self._start(name)
        self.loading = bool(self.jobs)
        if not self.loading:
            self._publish()   # only emptied inputs: nothing to read
        self.changed.emit()

    def _start(self,name):
        token,value = self.tokens[name],self.applied[name]
        if not value:
            # Nothing to read: an emptied input is empty at once.
            self.indexes[name] = index_input(name,'')
            return
        job = Job(lambda:index_input(name,value))
        job.signals.done.connect(lambda result:self._finish(name,token,result),C.Qt.QueuedConnection)
        job.signals.error.connect(lambda message,details:self._finish(
            name,token,InputIndex(value,{} if name in ('mask_folder','mapping_folder') else (),None,message)),
            C.Qt.QueuedConnection)
        self.jobs[name] = (token,job)
        self.pool.start(job)

    def _finish(self,name,token,index):
        self.jobs.pop(name,None)
        if token != self.tokens[name]:
            self._start(name)   # chosen again meanwhile: read the newest choice
        else:
            self.indexes[name] = index
        self.loading = bool(self.jobs)
        self._publish()
        self.changed.emit()

    def _publish(self):
        """Match the inputs indexed so far; once none is loading, the collection is loaded."""
        self.snapshot = combine_collection(self.indexes)
        if not self.loading:
            self.checked_at = time.monotonic()

    # ----- files changed on disk

    def check_disk(self):
        """Compare the loaded inputs with the disk, in the background."""
        if (self.loading or self.check_job is not None or not self.snapshot.files
                or time.monotonic()-self.checked_at < CHECK_AT_MOST_EVERY):
            return
        self.checked_at = time.monotonic()
        snapshot,revision = self.snapshot,self.revision
        self.check_job = Job(lambda:disk_changes(snapshot))
        self.check_job.signals.done.connect(lambda result:self._checked(revision,result),C.Qt.QueuedConnection)
        self.check_job.signals.error.connect(lambda message,details:self._checked(revision,None),
                                             C.Qt.QueuedConnection)
        self.check_pool.start(self.check_job)

    def _checked(self,revision,changes):
        self.check_job = None
        if changes is None or revision != self.revision or self.loading or changes == self.disk_changes:
            return
        self.disk_changes = changes
        if self.apply_at_once and changes:
            self.apply_changed(changes)   # no tab open: pick up the changed files at once
            return
        self.hints_changed.emit()

    def remember_digest(self,path,state,digest):
        self.digests[(path_identity(path),state)] = digest

    def digest(self,path,state):
        """The contents hash of path as it is with this (size, time), or None while it
        is being worked out in the background (hints_changed follows)."""
        key = (path_identity(path),state)
        if key in self.digests:
            return self.digests[key]
        if key not in self.digest_jobs:
            job = Job(lambda:file_digest(path))
            job.signals.done.connect(lambda digest:self._digested(key,digest),C.Qt.QueuedConnection)
            # Unreadable: counts as changed, so Reload is still offered.
            job.signals.error.connect(lambda message,details:self._digested(key,''),C.Qt.QueuedConnection)
            self.digest_jobs[key] = job
            self.check_pool.start(job)
        return None

    def _digested(self,key,digest):
        self.digest_jobs.pop(key,None)
        self.digests[key] = digest
        self.hints_changed.emit()

    def disk_text(self):
        """The tooltip lines for files changed on disk, or ''."""
        if not self.disk_changes:
            return ''
        lines = [f'{WATCHED[name][0]}: {text}' for name,text in self.disk_changes.items()]
        return 'Files changed on disk since the collection was loaded:\n'+'\n'.join(lines)

    # ----- text

    def status(self):
        if self.loading:
            return 'Indexing slide collection…'
        s = self.snapshot
        errors = [s.list_error,s.mask_error,s.mapping_error]
        error_text = ' · '.join(error for error in errors if error)
        pending = []
        if not s.ready:
            pending.append('Slide Sources')
        if not s.masks_ready:
            pending.append('Mask Folder')
        if not s.mappings_ready:
            pending.append('Mapping Folder')
        if pending:
            loaded = []
            if s.ready:
                loaded.append(f'{len(s.slides):,} views indexed')
            if s.masks_ready:
                matched = sum(slide.mask_path is not None for slide in s.slides)
                loaded.append(f'Mask folder loaded: {matched:,}/{len(s.slides):,} matched'
                              if s.ready else 'Mask folder loaded')
            if s.mappings_ready:
                loaded.append('Mapping folder loaded')
            prompt = 'Select '+', '.join(pending)+' to enable search.'
            return (' · '.join(loaded)+'.\n' if loaded else '')+prompt+('\n'+error_text if error_text else '')
        ready = sum(slide.open_ready for slide in s.slides)
        text = f'{ready:,}/{len(s.slides):,} views ready to open.'
        issues = []
        if s.missing_masks:
            issues.append(f'{len(s.missing_masks):,} masks missing')
        if s.missing_csvs:
            issues.append(f'{len(s.missing_csvs):,} CSVs missing')
        if s.ambiguous:
            issues.append(f'{len(s.ambiguous):,} ambiguous')
        if issues:
            text += '\n'+', '.join(issues)+'. Only affected views are unavailable.'
            if ready:
                text += ' Ready views can still be opened.'
        return text+('\n'+error_text if error_text else '')
