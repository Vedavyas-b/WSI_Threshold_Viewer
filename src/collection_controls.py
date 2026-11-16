"""Release Slide Collection controls; all configuration is session-only."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from library_controls import LibraryControls
from icons import ring_pixmap
from native_dialogs import MissingMappingsDialog, show_closing_on_outside_click


class SourceDropdown(W.QFrame):
    """Live child panel: a modal file picker disables it without dismissing it."""
    aboutToShow = C.Signal()
    aboutToHide = C.Signal()

    def __init__(self,anchor,parent):
        super().__init__(parent)
        self.anchor = anchor
        self.picking = False
        self.picker_actions = ()
        self.active_action = None
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.buttons = {}
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(6,6,6,6)
        self.panel = W.QFrame()
        self.panel.setObjectName('sourceDropdownPanel')
        outer.addWidget(self.panel)
        self.items = W.QVBoxLayout(self.panel)
        self.items.setContentsMargins(6,6,6,6)
        self.items.setSpacing(0)
        self.setStyleSheet("""
            SourceDropdown { background: transparent; border: none; }
            QFrame#sourceDropdownPanel { background: #ffffff; border: 1px solid #dce2ea; border-radius: 8px; }
            QPushButton { text-align: left; color: #1d2939; background: transparent;
                          border: none; border-radius: 6px; padding: 8px 12px; }
            QPushButton:hover, QPushButton:focus { background: #eef6f7; color: #0b5f66; }
            QPushButton:disabled { color: #94a3b8; background: transparent; }
            QPushButton[pickerSelected="true"], QPushButton[pickerSelected="true"]:disabled {
                background: #eef6f7; color: #0b5f66;
            }
        """)
        self.effect = W.QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.fade = C.QPropertyAnimation(self.effect,b'opacity',self)
        self.fade.setDuration(140)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.hide()

    def addAction(self,text):
        action = G.QAction(text,self)
        button = W.QPushButton(text,self.panel)
        self.buttons[action] = button
        self.items.addWidget(button)
        button.clicked.connect(lambda:self.activate(action))
        action.changed.connect(lambda:button.setEnabled(action.isEnabled()))
        return action

    def addSeparator(self):
        line = W.QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet('background: #e2e8f0; border: none; margin: 0;')
        self.items.addSpacing(5)
        self.items.addWidget(line)
        self.items.addSpacing(5)

    def set_selected_action(self,action):
        self.active_action = action
        for current,button in self.buttons.items():
            button.setProperty('pickerSelected',current is action)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def activate(self,action):
        if not action.isEnabled() or self.picking:
            return
        action.trigger()
        if action not in self.picker_actions:
            self.hide()

    def actionGeometry(self,action):
        button = self.buttons[action]
        return C.QRect(button.mapTo(self,C.QPoint()),button.size())

    def popup(self,position=None):
        if self.picking:
            return
        host = self.anchor.window()
        if self.parentWidget() is not host:
            self.setParent(host)
        self.aboutToShow.emit()
        self.adjustSize()
        self.layout().activate()
        point = self.anchor.mapTo(host,C.QPoint(-6,self.anchor.height()-2))
        point.setX(max(0,min(point.x(),host.width()-self.width())))
        if point.y()+self.height() > host.height():
            point.setY(max(0,self.anchor.mapTo(host,C.QPoint(0,-self.height()+2)).y()))
        self.move(point)
        self.effect.setOpacity(0.)
        self.show()
        self.raise_()
        W.QApplication.instance().installEventFilter(self)
        self.fade.setStartValue(0.)
        self.fade.setEndValue(1.)
        self.fade.start()
        self.set_selected_action(None)
        self.setFocus(C.Qt.PopupFocusReason)

    def hideEvent(self,event):
        self.set_selected_action(None)
        for button in self.buttons.values():
            button.clearFocus()
        self.fade.stop()
        W.QApplication.instance().removeEventFilter(self)
        self.aboutToHide.emit()
        super().hideEvent(event)

    def eventFilter(self,watched,event):
        if self.isVisible() and not self.picking:
            if event.type() == C.QEvent.KeyPress and event.key() == C.Qt.Key_Escape:
                self.hide()
                return True
            if event.type() == C.QEvent.MouseButtonPress:
                point = event.globalPosition().toPoint()
                if not self.rect().contains(self.mapFromGlobal(point)):
                    self.hide()
                    return self.anchor.rect().contains(self.anchor.mapFromGlobal(point))
        return super().eventFilter(watched,event)


class SourceButton(W.QPushButton):
    def paintEvent(self,event):
        option = W.QStyleOptionButton()
        self.initStyleOption(option)
        option.features |= W.QStyleOptionButton.HasMenu
        painter = W.QStylePainter(self)
        painter.drawControl(W.QStyle.CE_PushButton,option)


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
        self.list_button = SourceButton('Select Slide Sources')
        self.source_menu = SourceDropdown(self.list_button,self)
        self.destroyed.connect(self.source_menu.deleteLater)
        self.images_action = self.source_menu.addAction('PNG / Base Images Folder…')
        self.wsi_action = self.source_menu.addAction('WSI Path List (.txt)…')
        self.images_action.triggered.connect(lambda:self.select_source('images'))
        self.wsi_action.triggered.connect(lambda:self.select_source('wsi'))
        self.source_menu.addSeparator()
        self.clear_images_action = self.source_menu.addAction('Remove PNG Folder')
        self.clear_wsi_action = self.source_menu.addAction('Remove WSI List')
        self.clear_images_action.triggered.connect(lambda:library.configure(image_folder=''))
        self.clear_wsi_action.triggered.connect(lambda:library.configure(list_file=''))
        self.source_menu.picker_actions = (self.images_action,self.wsi_action)
        self.list_button.clicked.connect(self.toggle_source_menu)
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
        # Six outer pixels leave room around the rounded panel.
        # Its visible panel matches the source button's width.
        self.source_menu.setFixedWidth(self.list_button.width()+12)

    def toggle_source_menu(self):
        if self.source_menu.isVisible():
            self.source_menu.hide()
        else:
            self.source_menu.popup()

    def select_source(self,kind):
        self.source_menu.set_selected_action(self.images_action if kind == 'images' else self.wsi_action)
        self.source_menu.picking = True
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
            self.source_menu.picking = False
            self.source_menu.hide()
            self.list_button.clearFocus()
            self.refresh()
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
        self.clear_images_action.setEnabled(bool(lib.image_folder))
        self.clear_wsi_action.setEnabled(bool(lib.list_file))
        source_description = '\n'.join(text for text in
            (('PNG folder: '+lib.image_folder) if lib.image_folder else '',
             ('WSI list: '+lib.list_file) if lib.list_file else '') if text)
        values = ((self.list_button,self.list_indicator,source_description,s.ready,s.list_error,()),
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
            summary = f'{sum(slide.open_ready for slide in s.slides):,}/{len(s.slides):,} views ready to open'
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
