"""Release Slide Collection controls; all configuration is session-only."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from library_controls import LibraryControls
from icons import ring_pixmap
from native_controls import paint_panel_shadow
from native_dialogs import MissingMappingsDialog, show_closing_on_outside_click


class SourceDropdown(W.QFrame):
    """Live child panel: a modal file picker disables it without dismissing it.
    It fades and slides in below its button, and fades out the same way. Like
    Menu ▾ it has a soft shadow, arrow keys and Enter, and it closes when its
    button moves or disappears (sidebar scrolled or closed, another tab shown)."""
    aboutToShow = C.Signal()
    aboutToHide = C.Signal()
    OPEN_MS,CLOSE_MS = 160,120
    SLIDE = 6   # pixels travelled while opening; closing lifts by part of it

    def __init__(self,anchor,parent):
        super().__init__(parent)
        self.anchor = anchor
        self.picking = False
        self.picker_actions = ()
        self.active_action = None
        self.opened_at = None   # the button's place when opened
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
                          border: none; border-radius: 6px; padding: 8px 24px 8px 14px; margin: 1px 0; }
            QPushButton:hover, QPushButton:focus { background: #eef6f7; color: #0b5f66; }
            QPushButton:disabled { color: #94a3b8; background: transparent; }
            QPushButton[pickerSelected="true"], QPushButton[pickerSelected="true"]:disabled {
                background: #eef6f7; color: #0b5f66;
            }
        """)
        self.effect = W.QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.closing = False
        self.fade = C.QPropertyAnimation(self.effect,b'opacity',self)
        self.slide = C.QPropertyAnimation(self,b'pos',self)
        self.motion = C.QParallelAnimationGroup(self)
        self.motion.addAnimation(self.fade)
        self.motion.addAnimation(self.slide)
        self.motion.finished.connect(self.motion_finished)
        self.hide()

    def animate(self,opacity,position,duration,curve):
        self.motion.stop()
        for animation,start,end in ((self.fade,self.effect.opacity(),opacity),(self.slide,self.pos(),position)):
            animation.setDuration(duration)
            animation.setEasingCurve(curve)
            animation.setStartValue(start)
            animation.setEndValue(end)
        self.motion.start()

    def motion_finished(self):
        if self.closing:
            self.closing = False
            self.hide()

    def close_smoothly(self):
        """Fade out with a slight lift, then hide. Input is released at once."""
        if not self.isVisible() or self.closing:
            return
        self.closing = True
        W.QApplication.instance().removeEventFilter(self)
        self.animate(0.,self.pos()-C.QPoint(0,self.SLIDE//2),self.CLOSE_MS,C.QEasingCurve.InCubic)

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
            self.close_smoothly()

    def paintEvent(self,event):
        paint_panel_shadow(self)
        super().paintEvent(event)

    def anchor_place(self):
        """Where the button sits in the window, or None while it is not shown."""
        if not self.anchor.isVisible():
            return None
        return self.anchor.mapTo(self.anchor.window(),C.QPoint())

    def popup(self):
        if self.picking:
            return
        self.motion.stop()
        self.closing = False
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
        self.move(point-C.QPoint(0,self.SLIDE))
        self.effect.setOpacity(0.)
        self.show()
        self.raise_()
        self.opened_at = self.anchor_place()
        W.QApplication.instance().installEventFilter(self)
        self.animate(1.,point,self.OPEN_MS,C.QEasingCurve.OutCubic)
        self.set_selected_action(None)
        self.setFocus(C.Qt.PopupFocusReason)

    def hideEvent(self,event):
        self.set_selected_action(None)
        for button in self.buttons.values():
            button.clearFocus()
        self.motion.stop()
        self.closing = False
        W.QApplication.instance().removeEventFilter(self)
        self.aboutToHide.emit()
        super().hideEvent(event)

    def move_focus(self,step):
        """Arrow keys move through the enabled options, wrapping at either end."""
        options = [button for button in self.buttons.values() if button.isEnabled()]
        if not options:
            return
        current = W.QApplication.focusWidget()
        index = options.index(current)+step if current in options else (0 if step > 0 else -1)
        options[index%len(options)].setFocus(C.Qt.TabFocusReason)

    def eventFilter(self,watched,event):
        if self.isVisible() and not self.picking and not self.closing:
            kind = event.type()
            if kind == C.QEvent.KeyPress:
                key = event.key()
                if key == C.Qt.Key_Escape:
                    self.close_smoothly()
                    return True
                focus = W.QApplication.focusWidget()
                if focus is self or self.isAncestorOf(focus):
                    if key in (C.Qt.Key_Down,C.Qt.Key_Up):
                        self.move_focus(1 if key == C.Qt.Key_Down else -1)
                        return True
                    if key in (C.Qt.Key_Return,C.Qt.Key_Enter) and focus in self.buttons.values():
                        # Queued: a picker opens a modal dialog, which must not run inside this filter.
                        C.QTimer.singleShot(0,focus,focus.click)
                        return True
            # Follow the button: close once it moves or disappears.
            if (kind in (C.QEvent.Move,C.QEvent.Resize,C.QEvent.Hide)
                    and isinstance(watched,W.QWidget)
                    and (watched is self.anchor or watched.isAncestorOf(self.anchor))
                    and self.anchor_place() != self.opened_at):
                self.close_smoothly()
            if kind == C.QEvent.MouseButtonPress:
                point = event.globalPosition().toPoint()
                if not self.rect().contains(self.mapFromGlobal(point)):
                    self.close_smoothly()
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
        # Only the tab whose Reload was clicked reports the result.
        self.reload_requested = False
        self.reload_button.clicked.connect(self.reload_collection)
        self.missing_button.clicked.connect(self.show_missing)
        library.changed.connect(self.refresh)
        self.refresh()

    def size_source_menu(self):
        # Six outer pixels leave room around the rounded panel.
        # Its visible panel matches the source button's width.
        self.source_menu.setFixedWidth(self.list_button.width()+12)

    def toggle_source_menu(self):
        if self.source_menu.isVisible() and not self.source_menu.closing:
            self.source_menu.close_smoothly()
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
            self.source_menu.close_smoothly()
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

    def reload_collection(self):
        self.reload_requested = True
        self.reload_button.clearFocus()
        self.library.reload()

    def report_reload(self):
        """A short notice once a requested reload has finished."""
        lib,s = self.library,self.library.snapshot
        if not self.reload_requested or lib.loading:
            return
        self.reload_requested = False
        notice = getattr(self.window(),'copy_notice',None)
        if notice is None:
            return
        if s.list_error or s.mask_error or s.mapping_error:
            notice.notify('Reload finished with errors. Hover over the buttons for details.',4000)
        elif s.search_ready:
            ready = sum(slide.open_ready for slide in s.slides)
            notice.notify(f'Collection reloaded successfully: {ready:,}/{len(s.slides):,} views ready',3000)
        else:
            notice.notify('Collection reloaded successfully',3000)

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
        self.report_reload()

    def show_missing(self):
        s = self.library.snapshot
        if s.missing or s.ambiguous:
            dialog = MissingMappingsDialog(self.window(),s.missing,s.ambiguous)
            self.missing_button.clearFocus()
            show_closing_on_outside_click(dialog,self.selection_finished.emit)
