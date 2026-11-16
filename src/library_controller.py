"""Window-owned library setup/indexing. Deliberately no persistent settings."""
from PySide6 import QtCore as C
from file_tasks import Job
from slide_library import LibrarySnapshot, build_library


class LibraryController(C.QObject):
    changed = C.Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.list_file = self.mapping_folder = ''
        self.snapshot = LibrarySnapshot()
        self.loading = False
        self.revision = 0
        self.job = None
        self.pool = C.QThreadPool(self)
        self.pool.setMaxThreadCount(1)

    def configure(self, list_file=None, mapping_folder=None):
        if list_file is not None:
            self.list_file = str(list_file)
        if mapping_folder is not None:
            self.mapping_folder = str(mapping_folder)
        self.reload()

    def reload(self):
        self.revision += 1
        self.loading = True
        self.changed.emit()
        if self.job is None:
            self._start()

    def _start(self):
        revision = self.revision
        list_file, folder = self.list_file, self.mapping_folder
        self.job = Job(lambda:build_library(list_file, folder))
        self.job.signals.done.connect(lambda result:self._finish(revision, result), C.Qt.QueuedConnection)
        self.job.signals.error.connect(lambda message,details:self._finish(
            revision, LibrarySnapshot(list_file, folder, list_error=message)), C.Qt.QueuedConnection)
        self.pool.start(self.job)

    def _finish(self, revision, snapshot):
        self.job = None
        if revision != self.revision:
            self._start()  # coalesce edits/reloads to the newest request only
            return
        self.snapshot = snapshot
        self.loading = False
        self.changed.emit()

    def status(self):
        if self.loading:
            return 'Indexing slide library…'
        snapshot = self.snapshot
        if snapshot.list_error:
            return snapshot.list_error
        if snapshot.mapping_error:
            return (f'{len(snapshot.slides):,} slides · {snapshot.mapping_error}' if snapshot.ready
                    else snapshot.mapping_error)
        if not snapshot.ready:
            return 'Select a WSI Path List (.txt) and Mapping Folder to enable search.'
        if not snapshot.mappings_ready:
            return f'{len(snapshot.slides):,} slides'
        ready = sum(slide.csv_path is not None for slide in snapshot.slides)
        text = f'{ready:,}/{len(snapshot.slides):,} WSIs matched'
        if snapshot.missing:
            text += f' · {len(snapshot.missing):,} missing'
        if snapshot.ambiguous:
            text += f' · {len(snapshot.ambiguous):,} ambiguous'
        return text
