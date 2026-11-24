"""Session-only collection choices and explicit, atomic background loading."""
import time
from PySide6 import QtCore as C, QtWidgets as W
from file_tasks import Job
from slide_collection import WATCHED, CollectionSnapshot, combine_collection, disk_changes, file_digest, index_input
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
    progress_changed = C.Signal(str,str)  # current input and its live count
    fraction_changed = C.Signal(float)  # completed indexing steps, 0 to 1

    def __init__(self,parent=None):
        super().__init__(parent)
        self.source_mode = 'images'
        self.image_folder = self.list_file = self.mask_folder = self.mapping_folder = ''
        self.applied = dict.fromkeys(INPUTS,'')   # inputs of the last successful load
        self.snapshot = CollectionSnapshot()
        self.loading = False
        self.loading_stage = ''
        self.loading_detail = ''
        self.loading_fraction = 0.
        self.load_errors = {}
        self.last_load_succeeded = False
        self.last_load_changed = False
        self.revision = 0
        # Indexes from the last successful load; unchanged inputs can be reused.
        self.indexes = {}
        self.load_job = None
        self.pool = C.QThreadPool(self)
        self.pool.setMaxThreadCount(1)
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
        for name,value in (('image_folder',image_folder),('list_file',list_file),
                           ('mask_folder',mask_folder),('mapping_folder',mapping_folder)):
            if value is not None:
                setattr(self,name,str(value))
                self.load_errors.pop(name,None)
        self.source_mode = 'both' if self.image_folder and self.list_file else 'wsi' if self.list_file else 'images'
        self.hints_changed.emit()

    def pending_inputs(self):
        """The inputs changed since the collection was loaded, in display order."""
        return tuple(name for name in INPUTS if not same_path(getattr(self,name),self.applied[name]))

    def remove(self,name):
        """Stage removal of one source; the active collection stays intact."""
        setattr(self,name,'')
        self.source_mode = 'both' if self.image_folder and self.list_file else 'wsi' if self.list_file else 'images'
        self.load_errors.pop(name,None)
        self.hints_changed.emit()

    @property
    def has_collection(self):
        return self.snapshot.search_ready

    @property
    def choices_complete(self):
        return bool((self.image_folder or self.list_file) and self.mask_folder and self.mapping_folder)

    def reload(self):
        """Read changed inputs in one worker, then publish only a valid result."""
        if self.loading or not self.choices_complete:
            return
        selected = {name:getattr(self,name) for name in INPUTS}
        pending = set(self.pending_inputs())
        retry = set(self.load_errors)
        previous = self.snapshot
        indexes = dict(self.indexes)
        self.loading = True
        self.loading_stage = 'Preparing slide collection…'
        self.loading_detail = ''
        self.loading_fraction = 0.
        self.load_errors = {}
        self.last_load_succeeded = False
        self.last_load_changed = False
        self.load_job = Job(lambda stage,progress:self._build(
            selected,pending,retry,previous,indexes,stage,progress),progress=True,stages=True)
        self.load_job.signals.stage.connect(self._stage,C.Qt.QueuedConnection)
        self.load_job.signals.progress.connect(self._progress,C.Qt.QueuedConnection)
        self.load_job.signals.done.connect(lambda result:self._finish_load(selected,result),C.Qt.QueuedConnection)
        self.load_job.signals.error.connect(lambda message,details:self._fail_load(message),C.Qt.QueuedConnection)
        self.changed.emit()
        self.pool.start(self.load_job)

    @staticmethod
    def _build(selected,pending,retry,previous,indexes,stage,progress):
        labels = {'image_folder':'Reading base images…','list_file':'Reading WSI path list…',
                  'mask_folder':'Reading mask folder…','mapping_folder':'Reading mapping folder…'}
        if previous.search_ready:
            stage('Checking collection changes…')
            names = pending | set(disk_changes(previous,strict=True)) | retry
            if 'collection' in names:
                names = set(INPUTS)
        else:
            names = {name for name in INPUTS if selected[name]}
        if not names:
            progress(1.)
            return indexes,previous,()
        # Count completed inputs and the final match. Checking the disk can take
        # time, so the bar remains at zero until that check has finished.
        steps = len(names)+1
        completed = 0
        for name in INPUTS:
            if name in names:
                if selected[name]:
                    stage(labels[name])
                elif name in indexes and indexes[name].value:
                    stage('Removing unused slide source…')
                last_update = 0.
                def item_progress(fraction,detail):
                    nonlocal last_update
                    now = time.monotonic()
                    if now-last_update < .06 and fraction != 1.:
                        return
                    last_update = now
                    if fraction is not None:
                        progress((completed+fraction)/steps)
                    stage(f'{labels[name]}\n{detail}')
                indexes[name] = index_input(name,selected[name],item_progress)
                completed += 1
                progress(completed/steps)
        stage('Matching slides, masks and mappings…')
        snapshot = combine_collection(indexes)
        progress(1.)
        return indexes,snapshot,tuple(name for name in INPUTS if name in names)

    def _stage(self,text):
        if self.loading:
            self.loading_stage,_,self.loading_detail = text.partition('\n')
            self.progress_changed.emit(self.loading_stage,self.loading_detail)

    def _progress(self,fraction):
        if self.loading:
            self.loading_fraction = float(fraction)
            self.fraction_changed.emit(self.loading_fraction)

    def _finish_load(self,selected,result):
        indexes,snapshot,changed = result
        errors = {name:index.error for name,index in indexes.items() if index.error}
        if not errors and not snapshot.search_ready:
            source = 'image_folder' if selected['image_folder'] else 'list_file'
            errors = {source:'No slides were found in the selected sources.'}
        if errors:
            self.load_errors = errors
            self.last_load_succeeded = False
        else:
            self.snapshot = snapshot
            self.applied = selected
            self.indexes = indexes
            self.disk_changes = {}
            self.revision += 1
            self.checked_at = time.monotonic()
            self.last_load_succeeded = True
            self.last_load_changed = bool(changed)
        self.load_job = None
        self.loading = False
        self.loading_stage = ''
        self.loading_detail = ''
        self.changed.emit()

    def _fail_load(self,message):
        self.load_errors = {'collection':message}
        self.last_load_succeeded = False
        self.load_job = None
        self.loading = False
        self.loading_stage = ''
        self.loading_detail = ''
        self.changed.emit()

    @property
    def job(self):
        """The current load job, if any; closing waits for it."""
        return self.load_job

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
            return self.loading_stage
        if self.load_errors:
            prefix = ('Collection load failed. Previous collection remains active.' if self.has_collection
                      else 'Collection load failed.')
            return prefix+'\n'+'\n'.join(self.load_errors.values())
        if not self.has_collection:
            return ('Ready to load: click Load Collection.' if self.choices_complete else
                    'Select slide sources, a Mask Folder and a Mapping Folder, then click Load Collection.')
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
