"""Session-only collection choices and explicit, atomic background loading."""
from concurrent.futures import CancelledError
import ntpath
import os
import threading
import time
from PySide6 import QtCore as C, QtWidgets as W
from file_tasks import Job
from run_folder import blur_mask_path, resolve_run_folder
from slide_collection import (WATCHED, CollectionSnapshot, changed_since, combine_collection, disk_changes,
                              failed_input, file_digest, files_to_open, heatmap_folder, heatmap_wsi_folders,
                              index_input, list_input)
from slide_library import path_identity

INPUTS = ('image_folder','list_file','mask_folder','mapping_folder')
LISTING = {'image_folder':'Listing base images…','list_file':'Checking WSI path list…',
           'mask_folder':'Listing mask folder…','mapping_folder':'Listing mapping folder…'}
READING = {'image_folder':'Reading base images…','list_file':'Reading WSI path list…',
           'mask_folder':'Reading mask folder…','mapping_folder':'Reading mapping folder…'}
# The loading bar's weights: one image file opened counts 1; a WSI list line is
# read far faster. Matching in memory takes the bar's last part.
LINE_WORK = .02
# Looking up a run's heatmap in its WSI folder: one or two file lookups on the share,
# about half the time of opening an image file.
HEATMAP_WORK = .5
MATCH_SHARE = .02
CHECK_EVERY_MS = 5*60_000   # light on the shared drive; returning to the app also checks
CHECK_AT_MOST_EVERY = 5   # seconds: switching windows back and forth checks once


def stage_text(table,name,value):
    """A loading step's text; a run's heatmaps (the masks) are named as such."""
    if name == 'mask_folder' and heatmap_folder(value):
        return 'Listing WSI heatmaps…' if table is LISTING else 'Reading WSI heatmaps…'
    return table[name]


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
        # The run folder they were found in (run_folder.RunFolder), or None; and why the
        # last chosen one could not be used ('' when it could).
        self.run = None
        self.run_error = ''
        self.run_problem = None   # the error itself (run_folder.MissingRunPart can be fixed by a name)
        self.run_folder_tried = ''   # the last folder chosen, used or not
        self.applied = dict.fromkeys(INPUTS,'')   # inputs of the last successful load
        self.applied_run = None   # the run folder of the last successful load (its SSIM blur)
        self.snapshot = CollectionSnapshot()
        self.loading = False
        self.cancelling = False   # Cancel Loading was clicked; the job is stopping
        self.loading_stage = ''
        self.loading_detail = ''
        self.loading_fraction = 0.
        self.load_errors = {}
        self.errors_before = {}   # restored when a load is cancelled
        self.last_load_succeeded = False
        self.last_load_changed = False
        self.last_load_cancelled = False
        self.revision = 0
        # Indexes from the last successful load; unchanged inputs can be reused.
        self.indexes = {}
        # Per-file answers of the image checks, kept across loads (even failed or
        # cancelled ones): only the load job reads and writes it. See check_files.
        self.file_checks = {}
        self.load_job = None
        self.cancel_event = None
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

    def choose_run(self,folder):
        """Use the run in folder: its slide list (named like its folder), mapping folder
        and heatmaps become the collection's inputs, loaded by Load / Reload Collection.
        Returns whether it could be used; run_error says why not, and the inputs stay
        as they were."""
        self.run_folder_tried = str(folder)
        try:
            run = resolve_run_folder(folder)
        except ValueError as exc:
            self.run_error,self.run_problem = str(exc),exc
            self.hints_changed.emit()
            return False
        self.run,self.run_error,self.run_problem = run,'',None
        self.configure(image_folder='',list_file=run.list_file,mask_folder=run.heatmap_folder,
                       mapping_folder=run.mapping_folder)
        return True

    def names_changed(self):
        """Run Folder Names were saved: the last folder chosen is read again, so a folder
        that could not be used may be now, and a settings file added is found. Not
        while loading. Returns whether the folder could be used."""
        if self.loading or not self.run_folder_tried:
            return False
        return self.choose_run(self.run_folder_tried)

    def blur_mask(self,slide):
        """The loaded run's SSIM blur mask for a collection slide (Blur_Mask\\<wsi>.png), or
        None without one. Checks the disk: call it in a worker."""
        return blur_mask_path(self.applied_run,slide.path)

    def pending_inputs(self):
        """The inputs changed since the collection was loaded, in display order."""
        return tuple(name for name in INPUTS if not same_path(getattr(self,name),self.applied[name]))

    def remove(self,name):
        """Stage removal of one source; the active collection stays intact."""
        setattr(self,name,'')
        self.source_mode = 'both' if self.image_folder and self.list_file else 'wsi' if self.list_file else 'images'
        self.load_errors.pop(name,None)
        self.hints_changed.emit()

    def clear(self):
        """Forget the chosen inputs and the loaded collection (Clear Collection). Open
        tabs keep their images. Not while loading; returns whether it was cleared."""
        if self.loading:
            return False
        self.image_folder = self.list_file = self.mask_folder = self.mapping_folder = ''
        self.run,self.run_error,self.applied_run = None,'',None
        self.run_problem,self.run_folder_tried = None,''
        self.source_mode = 'images'
        self.applied = dict.fromkeys(INPUTS,'')
        self.snapshot = CollectionSnapshot()
        self.indexes = {}
        self.load_errors = {}
        self.errors_before = {}
        self.disk_changes = {}
        self.last_load_succeeded = self.last_load_changed = self.last_load_cancelled = False
        self.revision += 1
        self.changed.emit()
        self.hints_changed.emit()
        return True

    @property
    def has_collection(self):
        return self.snapshot.search_ready

    @property
    def choices_complete(self):
        return bool((self.image_folder or self.list_file) and self.mask_folder and self.mapping_folder)

    def reload(self):
        """Read changed inputs in one background job (image files are checked
        CHECK_WORKERS at a time), then publish only a valid result."""
        if self.loading or not self.choices_complete:
            return
        selected = {name:getattr(self,name) for name in INPUTS}
        pending = set(self.pending_inputs())
        retry = set(self.load_errors)
        previous = self.snapshot
        indexes = dict(self.indexes)
        cancel = self.cancel_event = threading.Event()
        known = self.file_checks
        self.loading = True
        self.cancelling = False
        self.loading_stage = 'Preparing slide collection…'
        self.loading_detail = ''
        self.loading_fraction = 0.
        self.errors_before = self.load_errors
        self.load_errors = {}
        self.last_load_succeeded = False
        self.last_load_changed = False
        self.last_load_cancelled = False
        self.load_job = Job(lambda stage,progress:self._build(
            selected,pending,retry,previous,indexes,stage,progress,cancel=cancel,known=known),
            progress=True,stages=True)
        self.load_job.signals.stage.connect(self._stage,C.Qt.QueuedConnection)
        self.load_job.signals.progress.connect(self._progress,C.Qt.QueuedConnection)
        self.load_job.signals.done.connect(lambda result:self._finish_load(selected,result),C.Qt.QueuedConnection)
        self.load_job.signals.error.connect(lambda message,details:self._fail_load(message),C.Qt.QueuedConnection)
        self.load_job.signals.cancelled.connect(self._cancelled,C.Qt.QueuedConnection)
        self.changed.emit()
        self.pool.start(self.load_job)

    def cancel(self):
        """Stop the load once the files being read now are done. Nothing it read
        is used: the collection, its inputs and their marks stay as they were."""
        if not self.loading or self.cancelling:
            return
        self.cancelling = True
        self.cancel_event.set()
        self.loading_stage = 'Cancelling after the files being read now…'
        self.loading_detail = ''
        self.progress_changed.emit(self.loading_stage,self.loading_detail)
        self.changed.emit()

    @staticmethod
    def _build(selected,pending,retry,previous,indexes,stage,progress,*,cancel=None,known=None):
        """The load itself, in the load job. Three phases:

        1. List: every input to index, and on a reload every loaded input, to see
           which changed. Names, sizes and times only; the bar stays at 0 while
           the card counts the files found (their number is not known before).
        2. Index the changed inputs. The bar follows the real work: each file
           opened counts 1 (files already checked count 0), each WSI list line
           LINE_WORK, so it moves at an even pace instead of in equal slices.
        3. Match in memory, the last MATCH_SHARE of the bar.

        Every listed file, checked file and list line checks for a cancel."""
        def check():
            if cancel is not None and cancel.is_set():
                raise CancelledError
        last_update = 0.
        def tell(text,fraction=None,now=False):
            # Throttled: a share answers thousands of files a second.
            nonlocal last_update
            check()
            moment = time.monotonic()
            if not now and moment-last_update < .06:
                return
            last_update = moment
            if fraction is not None:
                progress(fraction)
            stage(text)
        reloading = previous.search_ready
        if reloading:
            names = pending | retry
            if 'collection' in names:
                names = set(INPUTS)
        else:
            names = {name for name in INPUTS if selected[name]}
        listings,failed = {},set()
        listed = [name for name in INPUTS if selected[name] and (reloading or name in names)]
        # A run's heatmaps (the masks) are listed last: their WSI folders are counted
        # first, and looking up each WSI's heatmap is weighed work, like a file opened.
        heatmaps = [name for name in listed if name == 'mask_folder' and heatmap_folder(selected[name])]
        def list_one(name,**heatmap):
            value = selected[name]
            try:
                listings[name] = list_input(name,value,lambda count:tell(
                    f'{stage_text(LISTING,name,value)}\n{count:,} files found'),**heatmap)
            except (OSError,ValueError,UnicodeError) as exc:
                indexes[name] = failed_input(name,value,exc)
                failed.add(name)
                names.add(name)
                return
            if changed_since(name,previous.files.get(name),listings[name].state):
                names.add(name)
        for name in listed:
            if name not in heatmaps:
                tell(stage_text(LISTING,name,selected[name]),now=True)
                list_one(name)
        folders = {}
        for name in heatmaps:
            tell(stage_text(LISTING,name,selected[name]),now=True)
            try:
                folders[name] = heatmap_wsi_folders(selected[name])
            except (OSError,ValueError) as exc:
                indexes[name] = failed_input(name,selected[name],exc)
                failed.add(name)
                names.add(name)
        # The bar's work: each heatmap looked up, then (below) the changed inputs'
        # files opened and list lines read. Only the heatmaps can change names now,
        # and indexing them opens nothing, so the indexing work is already known.
        work = {name:(listings[name].lines*LINE_WORK if name == 'list_file' else
                      files_to_open(name,listings[name],known,selected[name])) for name in names if name in listings}
        lookups = HEATMAP_WORK*sum(len(found) for found in folders.values())
        total = lookups+sum(work.values())
        done = 0.
        def share(amount):
            return (1.-MATCH_SHARE)*(amount/total if total else 1.)
        for name,found in folders.items():
            label = stage_text(LISTING,name,selected[name])
            def looked(count,of,label=label,start=done):
                tell(f'{label}\n{count:,}/{of:,} WSI folders checked',share(start+HEATMAP_WORK*count),
                     now=count == of)
            list_one(name,folders=found,checked=looked)
            done += HEATMAP_WORK*len(found)
        if not names:
            progress(1.)
            return indexes,previous,()
        for name in INPUTS:
            if name not in names or name in failed:
                continue
            label = stage_text(READING,name,selected[name]) if selected[name] else 'Removing unused slide source…'
            tell(label,now=True)
            def item_progress(fraction,detail,name=name,label=label):
                tell(f'{label}\n{detail}',None if fraction is None or not total else
                     share(done+fraction*work.get(name,0.)),now=fraction == 1.)
            indexes[name] = index_input(name,selected[name],item_progress,known,listings.get(name))
            done += work.get(name,0.)
        tell('Matching slides, masks and mappings…',share(total),now=True)
        snapshot = combine_collection(indexes)
        progress(1.)
        return indexes,snapshot,tuple(name for name in INPUTS if name in names)

    def _stage(self,text):
        if self.loading and not self.cancelling:
            self.loading_stage,_,self.loading_detail = text.partition('\n')
            self.progress_changed.emit(self.loading_stage,self.loading_detail)

    def _progress(self,fraction):
        if self.loading and not self.cancelling:
            self.loading_fraction = float(fraction)
            self.fraction_changed.emit(self.loading_fraction)

    def _finish_load(self,selected,result):
        if self.cancelling:
            # It finished before it saw the cancel; it is still not used.
            self._cancelled()
            return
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
            self.applied_run = self.run
            self.indexes = indexes
            self.disk_changes = {}
            self.revision += 1
            self.checked_at = time.monotonic()
            self.last_load_succeeded = True
            self.last_load_changed = bool(changed)
        self._end_load()

    def _fail_load(self,message):
        if self.cancelling:
            self._cancelled()
            return
        self.load_errors = {'collection':message}
        self.last_load_succeeded = False
        self._end_load()

    def _cancelled(self):
        self.load_errors = self.errors_before
        self.last_load_succeeded = False
        self.last_load_changed = False
        self.last_load_cancelled = True
        self._end_load()

    def _end_load(self):
        self.load_job = None
        self.cancel_event = None
        self.loading = False
        self.cancelling = False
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

    def unreadable_text(self):
        """A line for each folder with image files that could not be read, or ''."""
        lines = []
        for name,paths in self.snapshot.unreadable.items():
            first = ntpath.basename(paths[0])
            more = f' and {len(paths)-1:,} more' if len(paths) > 1 else ''
            lines.append(f'{WATCHED[name][0]}: {len(paths):,} unreadable image '
                         f'{"file" if len(paths) == 1 else "files"} skipped ({first}{more}).')
        return '\n'.join(lines)

    def status(self):
        if self.loading:
            return self.loading_stage
        if self.load_errors:
            prefix = ('Collection load failed. Previous collection remains active.' if self.has_collection
                      else 'Collection load failed.')
            return prefix+'\n'+'\n'.join(self.load_errors.values())
        if not self.has_collection:
            return ('Ready to load: click Load Collection.' if self.choices_complete else
                    'Select a run folder, then click Load Collection.')
        s = self.snapshot
        errors = [s.list_error,s.mask_error,s.mapping_error]
        error_text = '\n'.join(filter(None,(' · '.join(error for error in errors if error),
                                            self.unreadable_text())))
        pending = []
        if not s.ready:
            pending.append('Slide list')
        if not s.masks_ready:
            heatmaps = ntpath.basename(self.mask_folder.rstrip('\\/'))   # Heatmap_AiraDesk, AiraDesk_ann
            pending.append(heatmaps+' folder' if heatmap_folder(self.mask_folder) else 'Mask Folder')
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
            prompt = 'The run folder needs a working '+', '.join(pending)+' to enable search.'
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
