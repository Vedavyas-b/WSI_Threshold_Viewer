"""Release Slide Collection controls; all configuration is session-only."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from collection_controller import collection_name
from library_controls import LibraryControls
from icons import dot_pixmap, ring_icon, ring_pixmap
from native_controls import DropdownArrow, SourceDropdown
from native_dialogs import MissingMappingsDialog, show_closing_on_outside_click
from share_paths import shown_path, shown_paths
from workspace_loading import GlidingBar


def open_picker(parent,title,folder,chosen,closed,name_filter=''):
    """A folder (folder=True) or file picker that does not stop the app: it stays in
    front of the window until closed. chosen(path) follows a choice; closed()
    follows either way, after chosen."""
    dialog = W.QFileDialog(parent,title)
    dialog.setAttribute(C.Qt.WA_DeleteOnClose)
    if folder:
        dialog.setFileMode(W.QFileDialog.Directory)
        dialog.setOption(W.QFileDialog.ShowDirsOnly,True)
    else:
        dialog.setFileMode(W.QFileDialog.ExistingFile)
        if name_filter:
            dialog.setNameFilter(name_filter)
    def finished(result):
        files = dialog.selectedFiles() if result == W.QDialog.Accepted else []
        try:
            if files and files[0]:
                chosen(files[0])
        finally:
            closed()
    dialog.finished.connect(finished)
    dialog.open()
    return dialog


class SourceButton(W.QPushButton):
    """Select Slide Sources: its ▾ at the right turns while the source menu is open."""
    ARROW_COLOR = '#64748b'
    ARROW_RIGHT = 16   # the arrow's centre, from the right edge (inside the reserved 30 px)

    def __init__(self,text,parent=None):
        super().__init__(text,parent)
        self.arrow = DropdownArrow(self)

    def paintEvent(self,event):
        super().paintEvent(event)
        painter = G.QPainter(self)
        width = max(8.,self.fontMetrics().capHeight()*.9)
        self.arrow.paint(painter,C.QPointF(self.width()-self.ARROW_RIGHT,self.height()/2),width,self.ARROW_COLOR)
        painter.end()


class HintButton(W.QPushButton):
    """A button that can show a symbol before its text. The symbol matches
    the text height, keeps a fixed gap, sits on the middle of the letters, and the
    symbol and text are centred together in the button."""
    GAP = 6

    def __init__(self,text,parent=None):
        super().__init__(text,parent)
        self.hint = None

    def set_hint(self,kind):
        if kind != self.hint:
            self.hint = kind
            self.update()

    def symbol_side(self):
        # In proportion with the letters: a little taller than a capital.
        return round(self.fontMetrics().capHeight()*1.5)

    def reserve(self,size):
        # Room for the symbol is always kept, so the text is never squeezed or clipped
        # in a narrow row, and the button does not change width when a symbol appears.
        return size+C.QSize(self.symbol_side()+self.GAP,0)

    def sizeHint(self):
        return self.reserve(super().sizeHint())

    def minimumSizeHint(self):
        return self.reserve(super().minimumSizeHint())

    def paintEvent(self,event):
        if not self.hint:
            super().paintEvent(event)
            return
        metrics = self.fontMetrics()
        side = self.symbol_side()
        shift = (side+self.GAP)//2   # the text moves right by half the symbol and gap
        option = W.QStyleOptionButton()
        self.initStyleOption(option)
        painter = W.QStylePainter(self)
        painter.drawControl(W.QStyle.CE_PushButtonBevel,option)
        label = W.QStyleOptionButton(option)
        label.rect = option.rect.translated(shift,0)
        painter.drawControl(W.QStyle.CE_PushButtonLabel,label)
        left = (self.width()-metrics.horizontalAdvance(self.text()))/2+shift-self.GAP-side
        # The label is centred on its line; the letters' middle is half a cap height above the baseline.
        baseline = self.height()/2+(metrics.ascent()-metrics.descent())/2
        middle = baseline-metrics.capHeight()/2
        ring_icon(self.hint).paint(painter,C.QRect(round(left),round(middle-side/2),side,side))
        painter.end()


class CollectionLoadingOverlay(W.QWidget):
    """One continuous background and loading card over the three input buttons."""
    def __init__(self,parent):
        super().__init__(parent)
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.setGeometry(parent.rect())
        parent.installEventFilter(self)
        self.card = W.QFrame(self)
        self.card.setObjectName('collectionLoadingCard')
        layout = W.QVBoxLayout(self.card)
        layout.setContentsMargins(14,10,14,10)
        layout.setSpacing(5)
        self.title = title = W.QLabel('Loading slide collection')
        title.setObjectName('collectionLoadingTitle')
        self.bar = GlidingBar()   # the same bar as the workspace loading card
        self.stage = W.QLabel('Preparing slide collection…')
        self.stage.setObjectName('collectionLoadingText')
        self.detail = W.QLabel()
        self.detail.setObjectName('collectionLoadingText')
        self.detail.setMinimumWidth(0)
        self.detail.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        self.percent = W.QLabel('0%')
        self.percent.setObjectName('collectionLoadingText')
        self.percent.setAlignment(C.Qt.AlignRight|C.Qt.AlignVCenter)
        count_row = W.QHBoxLayout()
        count_row.setContentsMargins(0,0,0,0)
        count_row.setSpacing(5)
        count_row.addWidget(self.detail,1)
        count_row.addWidget(self.percent)
        for label in (title,self.stage,self.detail,self.percent):
            label.ensurePolished()
            label.setMinimumHeight(label.fontMetrics().height()+2)
        layout.addWidget(title)
        layout.addSpacing(4)
        layout.addWidget(self.bar)
        layout.addSpacing(4)
        layout.addWidget(self.stage)
        layout.addLayout(count_row)
        self.bar.valueChanged.connect(self.show_percent)
        self.set_fraction(0.)
        self.show_percent()
        self.opacity = W.QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.opacity.setOpacity(0.)
        self.fade = C.QPropertyAnimation(self.opacity,b'opacity',self)
        self.fade.setDuration(170)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.finished.connect(self._finished)
        self.active = False
        self.hide()

    def eventFilter(self,watched,event):
        if watched is self.parentWidget() and event.type() in (C.QEvent.Resize,C.QEvent.Show):
            self.setGeometry(watched.rect())
            self.place_card()
        return super().eventFilter(watched,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.place_card()

    def place_card(self):
        width = max(1,self.width()-10)
        self.card.setFixedWidth(width)
        self.card.layout().activate()
        height = self.card.layout().sizeHint().height()
        # Keep text rows and bar spacing intact even with scaled Windows fonts.
        self.parentWidget().setMinimumHeight(height+10)
        self.card.setFixedHeight(height)
        self.card.move((self.width()-width)//2,(self.height()-height)//2)

    def paintEvent(self,event):
        painter = G.QPainter(self)
        # Cover the complete button area, including the rounded corners and
        # rightmost pixel, so no underlying button borders show through.
        painter.fillRect(self.rect(),G.QColor('#ffffff'))
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(G.QColor('#f8fafc'))
        painter.drawRoundedRect(C.QRectF(self.rect()),8,8)

    def set_stage(self,text,detail=''):
        self.stage.setText(text)
        self.detail.setText(detail)
        self.detail.setToolTip('Masks may use grayscale, 1-bit, binary RGB or fully opaque binary RGBA storage.'
                               if text == 'Reading mask folder…' else '')

    def set_fraction(self,fraction):
        self.bar.set_fraction(fraction)   # the percentage follows the fill (show_percent)

    def show_percent(self):
        self.percent.setText(self.bar.percent())

    def begin(self,text,fraction=0.,detail=''):
        if not self.active:
            self.bar.reset()   # a new load starts from 0, not from the last one's end
        self.set_stage(text,detail)
        self.set_fraction(fraction)
        if self.active:
            return
        self.active = True
        self.setGeometry(self.parentWidget().rect())
        self.place_card()
        self.show()
        self.raise_()
        self._animate(1.)

    def end(self):
        if not self.active:
            return
        self.active = False
        self._animate(0.)

    def _animate(self,target):
        self.fade.stop()
        self.fade.setStartValue(self.opacity.opacity())
        self.fade.setEndValue(target)
        self.fade.start()

    def _finished(self):
        if not self.active:
            self.hide()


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
        self.list_button.setObjectName('sourceButton')
        self.source_menu = SourceDropdown(self.list_button,self)
        self.destroyed.connect(self.source_menu.deleteLater)
        self.images_action = self.source_menu.addAction('PNG / Base Images Folder…')
        self.wsi_action = self.source_menu.addAction('WSI Path List (.txt)…')
        self.images_action.triggered.connect(lambda:self.select_source('images'))
        self.wsi_action.triggered.connect(lambda:self.select_source('wsi'))
        self.source_menu.addSeparator()
        self.clear_images_action = self.source_menu.addAction('Remove PNG Folder')
        self.clear_wsi_action = self.source_menu.addAction('Remove WSI List')
        self.clear_images_action.triggered.connect(lambda:library.remove('image_folder'))
        self.clear_wsi_action.triggered.connect(lambda:library.remove('list_file'))
        self.source_menu.picker_actions = (self.images_action,self.wsi_action)
        self.list_button.clicked.connect(self.toggle_source_menu)
        self.source_menu.aboutToShow.connect(self.size_source_menu)
        self.source_menu.aboutToHide.connect(self.list_button.clearFocus)
        self.list_button.arrow.follow(self.source_menu)
        self.mask_button = W.QPushButton('Select Mask Folder')
        self.mapping_button = W.QPushButton('Select Mapping Folder')
        self.list_indicator = self.input_indicator(self.list_button)
        # Reserve the rightmost space for QPushButton's native menu arrow.
        self.list_button.layout().setContentsMargins(0,0,30,0)
        self.mask_indicator = self.input_indicator(self.mask_button)
        self.mapping_indicator = self.input_indicator(self.mapping_button)
        for button in (self.mask_button,self.mapping_button):
            button.layout().setContentsMargins(0,0,30,0)
        self.indicators = {self.list_button:self.list_indicator,self.mask_button:self.mask_indicator,
                           self.mapping_button:self.mapping_indicator}
        for button in self.indicators:
            button.installEventFilter(self)   # keeps the pending dot on the text's middle
        self.input_group = W.QWidget()
        input_layout = W.QVBoxLayout(self.input_group)
        input_layout.setContentsMargins(0,0,0,0)
        input_layout.setSpacing(6)
        for button in (self.list_button,self.mask_button,self.mapping_button):
            input_layout.addWidget(button)
        layout.addWidget(self.input_group)
        self.loading_overlay = CollectionLoadingOverlay(self.input_group)
        self.status = W.QLabel('Collection setup incomplete')
        self.status.setObjectName('libraryStatus')
        self.status.setMinimumWidth(0)
        self.status.setWordWrap(True)
        self.status.setTextFormat(C.Qt.PlainText)
        layout.addWidget(self.status)
        row = W.QHBoxLayout()
        self.reload_button = HintButton('Load Collection')
        self.missing_button = W.QPushButton('View Issues')
        # Reload takes the width View Issues leaves. Sized by its text and symbol room,
        # the two were wider than the sidebar, which then widened all its rows and cut
        # off their right edges under the scrollbar.
        policy = self.reload_button.sizePolicy()
        policy.setHorizontalPolicy(W.QSizePolicy.Ignored)
        self.reload_button.setSizePolicy(policy)
        row.addWidget(self.reload_button,1)
        row.addWidget(self.missing_button)
        layout.addLayout(row)
        self.mask_button.clicked.connect(lambda:self.select_folder('mask_folder',self.mask_button))
        self.mapping_button.clicked.connect(lambda:self.select_folder('mapping_folder',self.mapping_button))
        # Only the tab whose Reload was clicked reports the result and updates its view.
        self.reload_requested = False
        # Set by the tab: why its view is older than the collection (or ''), and
        # a function that brings the view up to date, returning a note for the notice.
        self.stale_view = lambda:''
        self.update_view = lambda:''
        self.reload_button.clicked.connect(self.reload_collection)
        self.missing_button.clicked.connect(self.show_missing)
        library.changed.connect(self.refresh)
        library.hints_changed.connect(self.refresh)
        library.progress_changed.connect(self.loading_overlay.set_stage)
        library.fraction_changed.connect(self.loading_overlay.set_fraction)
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
        def chosen(value):
            self.library.configure(**{'image_folder' if kind == 'images' else 'list_file':value})
        def closed():
            self.source_menu.picking = False
            self.source_menu.close_smoothly()
            self.list_button.clearFocus()
            self.refresh()
            self.selection_finished.emit()
        if kind == 'images':
            open_picker(self,'Select Base Images Folder',True,chosen,closed)
        else:
            open_picker(self,'Select WSI Path List (.txt)',False,chosen,closed,'Text files (*.txt)')

    def select_folder(self,key,button):
        def closed():
            button.clearFocus()
            self.selection_finished.emit()
        open_picker(self,'Select Mask Folder' if key == 'mask_folder' else 'Select Mapping Folder',True,
                    lambda value:self.library.configure(**{key:value}),closed)

    def reload_collection(self):
        # One button: Load / Reload Collection, and Cancel Loading while a load runs.
        self.reload_requested = True
        self.reload_button.clearFocus()
        if self.library.loading:
            self.library.cancel()
            return
        self.source_menu.close_smoothly()
        self.library.reload()

    def report_reload(self):
        """A short notice once a requested reload has finished."""
        lib,s = self.library,self.library.snapshot
        if not self.reload_requested or lib.loading:
            return
        self.reload_requested = False
        note = self.update_view() if lib.last_load_succeeded else ''
        notice = getattr(self.window(),'copy_notice',None)
        if notice is None:
            return
        if lib.last_load_cancelled:
            text,duration = ('Loading cancelled. The previous collection is still active.' if lib.has_collection
                             else 'Loading cancelled.'),2600
        elif lib.load_errors:
            text = ('Collection load failed. Previous collection kept.' if lib.has_collection
                    else 'Collection load failed.')
            detail = ('See collection status for details.' if 'collection' in lib.load_errors
                      else 'Hover over the marked input for details.')
            text,duration = text+' '+detail,4500
        elif not lib.last_load_changed:
            text,duration = 'Nothing changed in the slide collection.',2600
        elif s.search_ready:
            ready = sum(slide.open_ready for slide in s.slides)
            text,duration = f'Slide collection loaded: {ready:,}/{len(s.slides):,} views ready',3000
        else:
            text,duration = 'Slide collection loaded successfully',3000
        notice.notify(text+('\n'+note if note else ''),duration+(2500 if note else 0))

    def refresh_reload(self):
        """Show the amber reload arrow when this button has work to apply."""
        lib = self.library
        lines = []
        if lib.loading:
            self.reload_button.set_hint(None)
            self.reload_button.setToolTip('Stopping after the files being read now…' if lib.cancelling else
                                          'Stop loading. The slide collection stays as it was.')
            return
        if not lib.has_collection:
            kind = None
        else:
            disk = lib.disk_text()
            pending = lib.pending_inputs()
            stale = self.stale_view()
            if pending:
                lines.append('Changed inputs are not applied yet.')
            if disk:
                lines.append(disk)
            if stale:
                lines.append(stale)
            kind = 'reload' if disk or lib.load_errors or pending or stale else None
            if lib.load_errors:
                lines.extend(lib.load_errors.values())
        if kind:
            lines.append('Click Reload Collection to retry.' if lib.load_errors else
                         'Click Reload Collection to use them.' if pending or disk else
                         'Click Reload Collection to update this view.')
        self.reload_button.set_hint(kind)
        self.reload_button.setToolTip('\n'.join(lines) if lines else
                                      'Read the folders and the WSI list again to pick up any changes.')

    def refresh(self):
        lib,s = self.library,self.library.snapshot
        self.clear_images_action.setEnabled(bool(lib.image_folder))
        self.clear_wsi_action.setEnabled(bool(lib.list_file))
        def sources(image_folder,list_file):
            return '\n'.join(text for text in
                (('PNG folder: '+image_folder) if image_folder else '',
                 ('WSI list: '+list_file) if list_file else '') if text)
        applied = lib.applied
        pending = lib.pending_inputs()
        values = ((self.list_button,self.list_indicator,sources(lib.image_folder,lib.list_file),
                   sources(applied['image_folder'],applied['list_file']),
                   bool({'image_folder','list_file'} & set(pending)),s.ready,s.list_error,()),
                  (self.mask_button,self.mask_indicator,lib.mask_folder,applied['mask_folder'],
                   'mask_folder' in pending,s.masks_ready,s.mask_error,
                   tuple(x for x in s.slides if not x.mask_paths or len(x.mask_paths)>1) if s.ready else ()),
                  (self.mapping_button,self.mapping_indicator,lib.mapping_folder,applied['mapping_folder'],
                   'mapping_folder' in pending,s.mappings_ready,s.mapping_error,
                   tuple(x for x in s.slides if not x.csv_paths or len(x.csv_paths)>1) if s.ready else ()))
        for button,indicator,path,loaded_path,changed,ready,error,issues in values:
            error_key = ('image_folder','list_file') if button is self.list_button else (
                ('mask_folder',) if button is self.mask_button else ('mapping_folder',))
            load_error = '\n'.join(lib.load_errors[key] for key in error_key if key in lib.load_errors)
            if load_error:
                kind = 'warning'
                button.setToolTip(load_error+'\nPrevious collection is still active. Correct the input and load again.')
            elif changed:
                # Teal dot: chosen but not loaded yet; the collection still uses what it loaded.
                kind = 'pending'
                if lib.has_collection:
                    button.setToolTip('Changed, not applied yet.\nNew: '+(shown_paths(path).replace('\n','\nNew: ') or 'none')
                                      +'\nLoaded: '+(shown_paths(loaded_path).replace('\n','\nLoaded: ') or 'none')
                                      +'\nClick Reload Collection to use it.')
                else:
                    button.setToolTip('Selected, not loaded yet:\n'+shown_paths(path)
                                      +'\nClick Load Collection to use it.')
            else:
                kind = ('warning' if path and (error or issues)
                        else 'success' if path and ready else None)
                explanation = error or lib.status()
                if path and ready and issues:
                    explanation = 'Folder loaded successfully. Some slides have missing or ambiguous matches.\n'+lib.status()
                button.setToolTip((shown_paths(path)+'\n' if path else '')+explanation)
            self.set_loaded(button,kind=='success')
            indicator.setVisible(kind is not None)
            self.draw_indicator(button,kind)
        if lib.loading:
            summary = 'Cancelling…' if lib.cancelling else 'Loading slide collection…'
        elif lib.load_errors:
            summary = 'Load failed; previous collection kept' if lib.has_collection else 'Collection load failed'
        elif not lib.has_collection:
            summary = 'Ready to load' if lib.choices_complete else 'Collection setup incomplete'
        elif pending:
            summary = 'Changes not applied: click Reload Collection'
        elif s.search_ready:
            summary = f'{sum(slide.open_ready for slide in s.slides):,}/{len(s.slides):,} views ready to open'
        else:
            summary = 'Collection setup incomplete'
        self.status.setText(summary)
        self.status.setToolTip(lib.status())
        self.status.setProperty('warning',bool(lib.load_errors or s.list_error or s.mask_error or s.mapping_error
                                               or s.missing or s.ambiguous or s.unreadable))
        self.status.style().unpolish(self.status); self.status.style().polish(self.status)
        if lib.loading:
            self.reload_button.setText('Cancelling…' if lib.cancelling else 'Cancel Loading')
            self.reload_button.setEnabled(not lib.cancelling)
        else:
            self.reload_button.setText('Reload Collection' if lib.has_collection else 'Load Collection')
            self.reload_button.setEnabled(lib.choices_complete)
        self.missing_button.setVisible(bool(s.missing or s.ambiguous))
        for button in (self.list_button,self.mask_button,self.mapping_button):
            button.setEnabled(not lib.loading)
        if lib.loading:
            self.source_menu.close_smoothly()
            self.loading_overlay.begin(lib.loading_stage,lib.loading_fraction,lib.loading_detail)
            self.loading_overlay.title.setText('Cancelling load' if lib.cancelling else 'Loading slide collection')
        else:
            self.loading_overlay.end()
        self.refresh_reload()
        self.report_reload()

    def draw_indicator(self,button,kind):
        indicator = self.indicators[button]
        indicator.kind = kind
        if kind == 'pending':
            indicator.setPixmap(dot_pixmap(16,self.text_middle(button,indicator),button.screen()))
        elif kind:
            indicator.setPixmap(ring_pixmap(kind,16,screen=button.screen()))

    @staticmethod
    def text_middle(button,indicator):
        """How far the middle of the button text's capitals lies below the middle of
        the indicator: the dot is drawn there, so it lines up with the text and, as
        the text is centred, with the box. The indicator is centred by the button's
        layout ((height-16)//2), and the text's line by the style (equal padding)."""
        metrics = button.fontMetrics()
        height = button.height()
        capitals = (height-metrics.height())/2+metrics.ascent()-metrics.capHeight()/2
        middle = (height-indicator.height())//2+indicator.height()/2
        return max(-4.,min(4.,capitals-middle))

    def eventFilter(self,watched,event):
        indicator = self.indicators.get(watched)
        if (indicator is not None and getattr(indicator,'kind',None) == 'pending'
                and event.type() in (C.QEvent.Resize,C.QEvent.FontChange,C.QEvent.StyleChange)):
            self.draw_indicator(watched,'pending')
        return super().eventFilter(watched,event)

    def show_missing(self):
        s = self.library.snapshot
        if s.missing or s.ambiguous:
            dialog = MissingMappingsDialog(self.window(),s.missing,s.ambiguous)
            self.missing_button.clearFocus()
            show_closing_on_outside_click(dialog,self.selection_finished.emit)


class MiddleElidedLabel(W.QLabel):
    """Plain text shortened in the middle when there is not room for all of it:
    run names often share a long start and differ at the end."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.full_text = ''
        self.setTextFormat(C.Qt.PlainText)
        self.setSizePolicy(W.QSizePolicy.Preferred,W.QSizePolicy.Preferred)

    def set_full_text(self,text):
        self.full_text = text
        self.updateGeometry()
        self.elide()

    def elide(self):
        metrics = self.fontMetrics()
        text = self.full_text
        if metrics.horizontalAdvance(text) > self.width():
            text = metrics.elidedText(text,C.Qt.ElideMiddle,self.width())
        if text != self.text():
            self.setText(text)

    def sizeHint(self):
        return C.QSize(self.fontMetrics().horizontalAdvance(self.full_text)+2,super().sizeHint().height())

    def minimumSizeHint(self):
        return C.QSize(min(40,self.sizeHint().width()),super().minimumSizeHint().height())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.elide()

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (C.QEvent.FontChange,C.QEvent.StyleChange):
            self.updateGeometry()
            self.elide()


class CollectionLabel(W.QWidget):
    """The window's slide collection in the toolbar: its run name and a mark
    (✓ loaded, teal ● changes not loaded yet, ! issues, ⚠ files changed on disk). Only shows; clicking does nothing.
    Hovering lists the loaded folders. With several windows it tells them apart."""
    def __init__(self,library,parent=None):
        super().__init__(parent)
        self.library = library
        self.setObjectName('collectionLabel')
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Preferred)
        self.setMinimumWidth(0)
        self.setFocusPolicy(C.Qt.NoFocus)
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(12,0,16,0)
        layout.setSpacing(6)
        layout.addStretch(1)
        self.run = MiddleElidedLabel()
        self.run.setObjectName('collectionRun')
        self.mark = W.QLabel()
        self.mark.setFixedSize(16,16)
        layout.addWidget(self.run,0,C.Qt.AlignVCenter)
        layout.addWidget(self.mark,0,C.Qt.AlignVCenter)
        self.name = None
        library.changed.connect(self.refresh)
        library.hints_changed.connect(self.refresh)
        self.refresh()

    def title(self):
        """The collection's name for the window title, or ''."""
        return self.name or ''

    def kind(self):
        lib,s = self.library,self.library.snapshot
        if not self.name:
            return None
        if lib.disk_changes:
            return 'alert'
        if lib.pending_inputs():
            return 'pending'
        if (lib.load_errors or s.list_error or s.mask_error or s.mapping_error or s.missing or s.ambiguous
                or s.unreadable):
            return 'warning'
        return 'success' if s.search_ready else None

    def refresh(self):
        lib = self.library
        applied = lib.applied
        self.name = collection_name(applied['mapping_folder'],applied['mask_folder'])
        self.run.setProperty('empty',self.name is None)
        self.run.style().unpolish(self.run)
        self.run.style().polish(self.run)
        self.run.set_full_text(self.name or 'No slide collection')
        kind = self.kind()
        self.mark.setVisible(kind is not None)
        if kind:
            self.mark.setPixmap(ring_pixmap(kind,16,screen=self.screen()))
        if lib.loading:
            lines = ['Loading a new slide collection. The current one stays active until it finishes.'
                     if lib.has_collection else 'Loading the slide collection…']
        elif self.name:
            lines = ['Slide collection of this window']
            for key,label in (('image_folder','PNG folder'),('list_file','WSI list'),
                              ('mask_folder','Mask folder'),('mapping_folder','Mapping folder')):
                if applied[key]:
                    lines.append(f'{label}: {shown_path(applied[key])}')
            lines.append(lib.status())
            if lib.pending_inputs():
                lines.append('Changed inputs are not applied yet: click Reload Collection.')
            if lib.disk_changes:
                lines.append(lib.disk_text())
        else:
            lines = ['Select the slide sources, Mask Folder and Mapping Folder, then click Load Collection.']
        self.setToolTip('\n'.join(lines))
