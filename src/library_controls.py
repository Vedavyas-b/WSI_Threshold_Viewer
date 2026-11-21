"""Right-card controls mirrored across tabs; paths live only in the window."""
from PySide6 import QtCore as C, QtWidgets as W
from icons import ring_pixmap
from native_dialogs import MissingMappingsDialog, show_closing_on_outside_click
from share_paths import shown_path


class LibraryControls(W.QWidget):
    selection_finished = C.Signal()

    def __init__(self, library, parent=None):
        super().__init__(parent)
        self.library = library
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.list_button = W.QPushButton('Select WSI Path List (.txt)')
        self.mapping_button = W.QPushButton('Select Mapping Folder')
        self.list_indicator = self.input_indicator(self.list_button)
        self.mapping_indicator = self.input_indicator(self.mapping_button)
        self.status = W.QLabel()
        self.status.setObjectName('libraryStatus')
        for label in (self.status,):
            label.setTextFormat(C.Qt.PlainText)
            label.setWordWrap(True)
            label.setMinimumWidth(0)
            label.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        for widget in (self.list_button, self.mapping_button, self.status):
            layout.addWidget(widget)
        row = W.QHBoxLayout()
        self.reload_button = W.QPushButton('Reload Library')
        self.missing_button = W.QPushButton('View Missing')
        row.addWidget(self.reload_button)
        row.addWidget(self.missing_button)
        layout.addLayout(row)
        self.list_button.clicked.connect(self.select_list)
        self.mapping_button.clicked.connect(self.select_folder)
        self.reload_button.clicked.connect(library.reload)
        self.missing_button.clicked.connect(self.show_missing)
        library.changed.connect(self.refresh)
        self.refresh()

    @staticmethod
    def input_indicator(button):
        indicator = W.QLabel(button)
        indicator.setObjectName('inputTick')
        indicator.setFixedSize(16,16)
        indicator.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        row = W.QHBoxLayout(button)
        row.setContentsMargins(0,0,10,0)
        row.addStretch()
        row.addWidget(indicator,0,C.Qt.AlignVCenter)
        indicator.hide()
        return indicator

    @staticmethod
    def set_loaded(button,loaded):
        if button.property('loaded') != loaded:
            button.setProperty('loaded',loaded)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def select_list(self):
        try:
            path, _ = W.QFileDialog.getOpenFileName(self, 'Select WSI Path List (.txt)', '', 'Text files (*.txt)')
            if path:
                self.library.configure(list_file=path)
        finally:
            self.list_button.clearFocus()
            self.selection_finished.emit()

    def select_folder(self):
        try:
            folder = W.QFileDialog.getExistingDirectory(self, 'Select Mapping CSV Folder')
            if folder:
                self.library.configure(mapping_folder=folder)
        finally:
            self.mapping_button.clearFocus()
            self.selection_finished.emit()

    def refresh(self):
        lib, snapshot = self.library, self.library.snapshot
        self.list_button.setToolTip(shown_path(lib.list_file) or 'Select a TXT containing WSI paths.')
        list_ready = snapshot.ready and not lib.loading
        self.set_loaded(self.list_button,list_ready)
        self.list_indicator.setVisible(list_ready)
        if list_ready:
            self.list_indicator.setPixmap(ring_pixmap('success',16,screen=self.list_button.screen()))
        self.list_button.setAccessibleName('Select WSI Path List (.txt): ' + ('loaded' if list_ready else 'not loaded'))
        self.mapping_button.setToolTip(lib.mapping_folder or 'Select the mapping CSV folder.')
        kind, explanation = None, ''
        # A TXT selection is not an action on the mapping folder. Keep its
        # button neutral until a folder is actually selected.
        if lib.mapping_folder:
            if lib.loading:
                kind, explanation = 'info','Checking mappings…'
            elif snapshot.mapping_error:
                kind, explanation = 'warning',snapshot.mapping_error
            elif snapshot.ready and snapshot.mappings_ready:
                kind = 'warning' if snapshot.missing or snapshot.ambiguous else 'success'
                explanation = lib.status()
                if kind == 'warning':
                    explanation += '\nUse View Missing to see the affected slides.'
            elif snapshot.mappings_ready:
                kind = 'success'
                explanation = 'Mapping folder loaded. Select a WSI Path List (.txt) to check matching CSVs.'
            else:
                explanation = 'Select a valid WSI path list to check CSV coverage.'
        self.mapping_indicator.setVisible(kind is not None)
        self.mapping_indicator.setAccessibleName(explanation)
        self.set_loaded(self.mapping_button,kind == 'success')
        if kind is not None:
            self.mapping_indicator.setPixmap(ring_pixmap(kind,16,screen=self.mapping_button.screen()))
        if explanation:
            self.mapping_button.setToolTip((lib.mapping_folder+'\n\n' if lib.mapping_folder else '')+explanation)
        self.mapping_button.setAccessibleName('Select Mapping Folder' + (': '+explanation if explanation else ''))
        self.status.setText(lib.status())
        self.status.setVisible(bool(lib.loading or snapshot.ready or snapshot.list_error or snapshot.mapping_error))
        self.status.setToolTip(snapshot.list_error or snapshot.mapping_error)
        warning = bool(snapshot.list_error or snapshot.mapping_error or snapshot.missing or snapshot.ambiguous)
        self.status.setProperty('warning', warning and not lib.loading)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.reload_button.setEnabled(bool(lib.list_file or lib.mapping_folder) and not lib.loading)
        self.missing_button.setVisible(bool(snapshot.missing or snapshot.ambiguous) and not lib.loading)

    def show_missing(self):
        snapshot = self.library.snapshot
        slides = snapshot.missing + snapshot.ambiguous
        if not slides:
            return
        dialog = MissingMappingsDialog(self.window(),snapshot.missing,snapshot.ambiguous)
        def closed():
            self.missing_button.clearFocus()
            self.selection_finished.emit()
        self.missing_button.clearFocus()
        show_closing_on_outside_click(dialog,closed)
