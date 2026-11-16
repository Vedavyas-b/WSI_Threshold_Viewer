"""Release Slide Collection controls; all configuration is session-only."""
from PySide6 import QtCore as C, QtWidgets as W
from library_controls import LibraryControls
from native_controls import ToolbarMenu
from icons import ring_pixmap
from native_dialogs import MissingMappingsDialog, show_closing_on_outside_click


class CollectionControls(W.QWidget):
    selection_finished = C.Signal()
    input_indicator = staticmethod(LibraryControls.input_indicator)
    set_loaded = staticmethod(LibraryControls.set_loaded)

    def __init__(self,library,parent=None):
        super().__init__(parent)
        self.library = library
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(6)
        self.list_button = W.QPushButton('Select Slide Sources')
        self.source_menu = ToolbarMenu(self.list_button,self)
        self.source_menu.setWindowFlags(self.source_menu.windowFlags() | C.Qt.FramelessWindowHint
                                       | C.Qt.NoDropShadowWindowHint)
        self.source_menu.setAttribute(C.Qt.WA_TranslucentBackground)
        self.source_menu.addAction('Base Images Folder…').triggered.connect(lambda:self.select_source('images'))
        self.source_menu.addAction('WSI Path List (.txt)…').triggered.connect(lambda:self.select_source('wsi'))
        self.list_button.setMenu(self.source_menu)
        self.source_menu.aboutToShow.connect(self.size_source_menu)
        self.source_menu.aboutToHide.connect(self.list_button.clearFocus)
        self.mask_button = W.QPushButton('Select Mask Folder')
        self.mapping_button = W.QPushButton('Select Mapping Folder')
        self.list_indicator = self.input_indicator(self.list_button)
        # Reserve the rightmost space for QPushButton's native menu arrow.
        self.list_button.layout().setContentsMargins(0,0,30,0)
        self.mask_indicator = self.input_indicator(self.mask_button)
        self.mapping_indicator = self.input_indicator(self.mapping_button)
        for button in (self.mask_button,self.mapping_button):
            button.layout().setContentsMargins(0,0,30,0)
        for button in (self.list_button,self.mask_button,self.mapping_button):
            layout.addWidget(button)
        self.status = W.QLabel('Collection setup incomplete')
        self.status.setObjectName('libraryStatus')
        self.status.setMinimumWidth(0)
        self.status.setWordWrap(True)
        self.status.setTextFormat(C.Qt.PlainText)
        layout.addWidget(self.status)
        row = W.QHBoxLayout()
        self.reload_button = W.QPushButton('Reload Collection')
        self.missing_button = W.QPushButton('View Issues')
        row.addWidget(self.reload_button)
        row.addWidget(self.missing_button)
        layout.addLayout(row)
        self.mask_button.clicked.connect(lambda:self.select_folder('mask_folder',self.mask_button))
        self.mapping_button.clicked.connect(lambda:self.select_folder('mapping_folder',self.mapping_button))
        self.reload_button.clicked.connect(library.reload)
        self.missing_button.clicked.connect(self.show_missing)
        library.changed.connect(self.refresh)
        self.refresh()

    def size_source_menu(self):
        # ToolbarMenu reserves six transparent pixels on each side for shadow.
        # Its visible rounded panel should match the source button's width.
        self.source_menu.setFixedWidth(self.list_button.width()+12)

    def select_source(self,kind):
        try:
            if kind == 'images':
                value = W.QFileDialog.getExistingDirectory(self,'Select Base Images Folder')
                if value:
                    self.library.configure(image_folder=value)
            else:
                value,_ = W.QFileDialog.getOpenFileName(self,'Select WSI Path List (.txt)','','Text files (*.txt)')
                if value:
                    self.library.configure(list_file=value)
        finally:
            self.list_button.clearFocus()
            self.selection_finished.emit()

    def select_folder(self,key,button):
        try:
            value = W.QFileDialog.getExistingDirectory(self,'Select Mask Folder' if key=='mask_folder' else 'Select Mapping Folder')
            if value:
                self.library.configure(**{key:value})
        finally:
            button.clearFocus()
            self.selection_finished.emit()

    def refresh(self):
        lib,s = self.library,self.library.snapshot
        values = ((self.list_button,self.list_indicator,lib.image_folder or lib.list_file,s.ready,s.list_error,()),
                  (self.mask_button,self.mask_indicator,lib.mask_folder,s.masks_ready,s.mask_error,
                   tuple(x for x in s.slides if not x.mask_paths or len(x.mask_paths)>1) if s.ready else ()),
                  (self.mapping_button,self.mapping_indicator,lib.mapping_folder,s.mappings_ready,s.mapping_error,
                   tuple(x for x in s.slides if not x.csv_paths or len(x.csv_paths)>1) if s.ready else ()))
        for button,indicator,path,ready,error,issues in values:
            kind = 'info' if lib.loading and path else 'warning' if path and (error or issues) else 'success' if path and ready else None
            self.set_loaded(button,kind=='success')
            indicator.setVisible(kind is not None)
            if kind:
                indicator.setPixmap(ring_pixmap(kind,16,screen=button.screen()))
            explanation = error or lib.status()
            if path and ready and issues:
                explanation = 'Folder loaded successfully. Some slides have missing or ambiguous matches.\n'+lib.status()
            button.setToolTip((path+'\n' if path else '')+explanation)
        if lib.loading:
            summary = 'Checking collection…'
        elif s.search_ready:
            summary = f'{sum(slide.open_ready for slide in s.slides):,}/{len(s.slides):,} slides ready to open'
        else:
            summary = 'Collection setup incomplete'
        self.status.setText(summary)
        self.status.setToolTip(lib.status())
        self.status.setProperty('warning',bool(s.list_error or s.mask_error or s.mapping_error or s.missing or s.ambiguous))
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)
        self.reload_button.setEnabled(bool(lib.image_folder or lib.list_file or lib.mask_folder or lib.mapping_folder) and not lib.loading)
        self.missing_button.setVisible(bool(s.missing or s.ambiguous) and not lib.loading)

    def show_missing(self):
        s = self.library.snapshot
        if s.missing or s.ambiguous:
            dialog = MissingMappingsDialog(self.window(),s.missing,s.ambiguous)
            self.missing_button.clearFocus()
            show_closing_on_outside_click(dialog,self.selection_finished.emit)
