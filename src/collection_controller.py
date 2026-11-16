"""Session-only supplied-mask collection configuration and background indexing."""
from PySide6 import QtCore as C
from file_tasks import Job
from slide_collection import CollectionSnapshot, build_collection


class CollectionController(C.QObject):
    changed = C.Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.source_mode = 'images'
        self.image_folder = self.list_file = self.mask_folder = self.mapping_folder = ''
        self.snapshot = CollectionSnapshot()
        self.loading = False
        self.revision = 0
        self.job = None
        self.pool = C.QThreadPool(self)
        self.pool.setMaxThreadCount(1)

    def configure(self,*,source_mode=None,image_folder=None,list_file=None,mask_folder=None,mapping_folder=None):
        mode = source_mode or ('images' if image_folder is not None else 'wsi' if list_file is not None else self.source_mode)
        if mode not in ('images','wsi'):
            raise ValueError('Source mode must be images or wsi.')
        if image_folder is not None and list_file is not None:
            raise ValueError('Select an image folder or WSI list, not both.')
        if (image_folder is not None and mode!='images') or (list_file is not None and mode!='wsi'):
            raise ValueError('Source selection does not match the source mode.')
        self.source_mode = mode
        if mode == 'images':
            self.list_file = ''
        else:
            self.image_folder = ''
        for name,value in (('image_folder',image_folder),('list_file',list_file),
                           ('mask_folder',mask_folder),('mapping_folder',mapping_folder)):
            if value is not None:
                setattr(self,name,str(value))
        self.reload()

    def reload(self):
        self.revision += 1
        self.loading = True
        self.changed.emit()
        if self.job is None:
            self._start()

    def _start(self):
        revision = self.revision
        config = {name:getattr(self,name) for name in
                  ('source_mode','image_folder','list_file','mask_folder','mapping_folder')}
        self.job = Job(lambda:build_collection(**config))
        self.job.signals.done.connect(lambda result:self._finish(revision,result),C.Qt.QueuedConnection)
        self.job.signals.error.connect(lambda message,details:self._finish(revision,
            CollectionSnapshot(**config,list_error=message)),C.Qt.QueuedConnection)
        self.pool.start(self.job)

    def _finish(self,revision,snapshot):
        self.job = None
        if revision != self.revision:
            self._start()
            return
        self.snapshot = snapshot
        self.loading = False
        self.changed.emit()

    def status(self):
        if self.loading:
            return 'Indexing slide collection…'
        s = self.snapshot
        errors = [s.list_error,s.mask_error,s.mapping_error]
        if any(errors):
            return ' · '.join(error for error in errors if error)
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
                loaded.append(f'{len(s.slides):,} slides indexed')
            if s.masks_ready:
                matched = sum(slide.mask_path is not None for slide in s.slides)
                loaded.append(f'Mask folder loaded: {matched:,}/{len(s.slides):,} matched'
                              if s.ready else 'Mask folder loaded')
            if s.mappings_ready:
                loaded.append('Mapping folder loaded')
            prompt = 'Select '+', '.join(pending)+' to enable search.'
            return (' · '.join(loaded)+'.\n' if loaded else '')+prompt
        ready = sum(slide.open_ready for slide in s.slides)
        text = f'{ready:,}/{len(s.slides):,} slides ready to open.'
        issues = []
        if s.missing_masks:
            issues.append(f'{len(s.missing_masks):,} masks missing')
        if s.missing_csvs:
            issues.append(f'{len(s.missing_csvs):,} CSVs missing')
        if s.ambiguous:
            issues.append(f'{len(s.ambiguous):,} ambiguous')
        if issues:
            text += '\n'+', '.join(issues)+'. Only affected slides are unavailable.'
            if ready:
                text += ' Ready slides can still be opened.'
        return text
