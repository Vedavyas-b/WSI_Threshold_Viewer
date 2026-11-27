"""Release Slide Collection controls; all configuration is session-only."""
import ntpath
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade
from collection_controller import collection_name
from library_controls import LibraryControls
from icons import dot_pixmap, ring_icon, ring_pixmap
from native_controls import DropdownArrow, SourceDropdown
from native_dialogs import MissingMappingsDialog, ask, show_closing_on_outside_click
from run_folder import MissingRunPart
from run_names_dialog import offer_missing_part, offer_settings_file, settings_offer_due
from share_paths import shown_path, shown_paths
from workspace_loading import GlidingBar


def open_picker(parent,title,folder,chosen,closed,name_filter='',directory=''):
    """A folder (folder=True) or file picker that does not stop the app: it stays in
    front of the window until closed, starting in directory when given. chosen(path)
    follows a choice; closed() follows either way, after chosen."""
    dialog = W.QFileDialog(parent,title,directory)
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


def breakable(text):
    """text with a break opportunity after each _ - . and \\ or /, so a long file or
    folder name wraps inside a narrow label instead of forcing it wider."""
    return ''.join(character+('\u200b' if character in '_-./\\' else '') for character in text)


class RunDropZone(W.QPushButton):
    """Select Run Folder as a drop zone, two buttons tall: a dashed rounded box with a +
    and two lines (what to do, then how). Clicking chooses a folder; a folder dragged
    from Explorer can be dropped on it (dropped(path)). The border turns teal while
    the pointer, a dragged folder or keyboard focus (Tab only) is on it."""
    dropped = C.Signal(str)
    HEIGHT = 88
    RADIUS = 8

    def __init__(self,parent=None,height=None):
        super().__init__(parent)
        self.HEIGHT = height or type(self).HEIGHT   # shorter in a Compare side's card
        # Its own style rule: the general button rule (min-height, padding) would
        # otherwise squeeze it to a plain button's height.
        self.setObjectName('runDropZone')
        # Its width is the sidebar's: a long run name is shortened, never widening it.
        self.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        self.setAcceptDrops(True)
        self.setAttribute(C.Qt.WA_Hover)
        self.setFixedHeight(self.HEIGHT)
        self.title,self.hint = 'Select Run Folder','Click, or drop a folder here'
        self.warning = False   # the second line is a warning (amber)
        self.drag_over = False

    def set_height(self,height):
        """Below 70 px the + and the two lines sit in one row (see paintEvent)."""
        if height != self.HEIGHT:
            self.HEIGHT = height
            self.setFixedHeight(height)
            self.updateGeometry()
            self.update()

    def sizeHint(self):
        return C.QSize(super().sizeHint().width(),self.HEIGHT)

    def minimumSizeHint(self):
        return C.QSize(0,self.HEIGHT)

    def set_lines(self,title,hint,warning=False):
        if (title,hint,warning) != (self.title,self.hint,self.warning):
            self.title,self.hint,self.warning = title,hint,warning
            self.update()

    @staticmethod
    def folder_of(event):
        """The one local folder being dragged, or None."""
        data = event.mimeData()
        urls = data.urls() if data is not None and data.hasUrls() else []
        paths = [url.toLocalFile() for url in urls if url.isLocalFile()]
        return paths[0] if len(paths) == 1 and C.QFileInfo(paths[0]).isDir() else None

    def dragEnterEvent(self,event):
        if self.isEnabled() and self.folder_of(event):
            self.drag_over = True
            self.update()
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self,event):
        if self.drag_over:
            event.acceptProposedAction()

    def dragLeaveEvent(self,event):
        self.drag_over = False
        self.update()

    def dropEvent(self,event):
        folder = self.folder_of(event)
        self.drag_over = False
        self.update()
        if folder:
            event.acceptProposedAction()
            self.dropped.emit(folder)

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        enabled = self.isEnabled()
        active = enabled and (self.drag_over or self.underMouse()
                              or (self.hasFocus() and bool(self.property('keyboardFocus'))))
        teal,grey,ink,soft = G.QColor(shade('#0f7e87')),G.QColor(shade('#94a3b8')),G.QColor(shade('#1d2939')),G.QColor(shade('#64748b'))
        if not enabled:
            ink = soft = grey = G.QColor(shade('#cbd5e1'))
        pen = G.QPen(teal if active else grey,1.2,C.Qt.DashLine)
        pen.setDashPattern([4,3])
        painter.setPen(pen)
        # A soft grey box, a little darker under the pointer, teal-tinted while a folder is dragged over it.
        painter.setBrush(G.QColor(shade('#e6f3f4' if self.drag_over else '#e9eef4' if active
                                        else '#f1f5f9' if enabled else '#f8fafc')))
        painter.drawRoundedRect(C.QRectF(self.rect()).adjusted(.6,.6,-.6,-.6),self.RADIUS,self.RADIUS)
        # The +, then the two lines, stacked and centred (room is kept for the mark on the right).
        title_font = G.QFont(self.font())
        title_font.setWeight(G.QFont.DemiBold)
        hint_font = G.QFont(self.font())
        hint_font.setPointSizeF(max(7.,self.font().pointSizeF()-1))
        title_metrics,hint_metrics = G.QFontMetrics(title_font),G.QFontMetrics(hint_font)
        circle,mark = 24.,34
        room = max(10,self.width()-2*mark)
        title = title_metrics.elidedText(self.title,C.Qt.ElideMiddle,room)
        hint = hint_metrics.elidedText(self.hint,C.Qt.ElideRight,room)
        lines = title_metrics.height()+1+hint_metrics.height()
        row = self.height() < 70   # a short box: the + beside the lines, not above them
        if row:
            text_width = max(title_metrics.horizontalAdvance(title),hint_metrics.horizontalAdvance(hint))
            left = (self.width()-(circle+12+text_width))/2
            centre = C.QPointF(left+circle/2,self.height()/2)
        else:
            top = (self.height()-(circle+6+lines))/2
            centre = C.QPointF(self.width()/2,top+circle/2)
        painter.setPen(G.QPen(teal if active else soft,1.4))
        painter.setBrush(G.QColor(shade('#ffffff')) if enabled else C.Qt.NoBrush)
        painter.drawEllipse(centre,circle/2,circle/2)
        painter.drawLine(centre+C.QPointF(-5.5,0),centre+C.QPointF(5.5,0))
        painter.drawLine(centre+C.QPointF(0,-5.5),centre+C.QPointF(0,5.5))
        if row:
            x,y = left+circle+12,(self.height()-lines)/2
            width,align = self.width()-x,C.Qt.AlignLeft|C.Qt.AlignTop
        else:
            x,y = 0,top+circle+6
            width,align = self.width(),C.Qt.AlignHCenter|C.Qt.AlignTop
        painter.setFont(title_font)
        painter.setPen(ink)
        painter.drawText(C.QRectF(x,y,width,title_metrics.height()),align,title)
        y += title_metrics.height()+1
        painter.setFont(hint_font)
        painter.setPen(G.QColor(shade('#a16207')) if self.warning and enabled else soft)
        painter.drawText(C.QRectF(x,y,width,hint_metrics.height()),align,hint)
        painter.end()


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
    """One continuous background and loading card over the run folder box.

    compact: no title line (the status line under the box says it) and tighter
    spacing, so the card fits inside the box and the sidebar does not move."""
    def __init__(self,parent,compact=False):
        super().__init__(parent)
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.setGeometry(parent.rect())
        parent.installEventFilter(self)
        self.card = W.QFrame(self)
        self.card.setObjectName('collectionLoadingCard')
        layout = W.QVBoxLayout(self.card)
        layout.setContentsMargins(*((12,7,12,7) if compact else (14,10,14,10)))
        layout.setSpacing(3 if compact else 5)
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
        if compact:
            title.hide()   # kept for its text (set by the controls); the status line names it
        else:
            layout.addWidget(title)
            layout.addSpacing(4)
        layout.addWidget(self.bar)
        layout.addSpacing(2 if compact else 4)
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
        # Keep text rows and bar spacing intact even with scaled Windows fonts: the group
        # grows only when the card would not fit in it (while loading; idle it keeps its
        # own height), so the sidebar does not move.
        if self.active and height+10 > self.parentWidget().height():
            self.parentWidget().setMinimumHeight(height+10)
        self.card.setFixedHeight(height)
        self.card.move((self.width()-width)//2,(self.height()-height)//2)

    def paintEvent(self,event):
        painter = G.QPainter(self)
        # Cover the complete button area, including the rounded corners and
        # rightmost pixel, so no underlying button borders show through.
        painter.fillRect(self.rect(),G.QColor(shade('#ffffff')))
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(G.QColor(shade('#f8fafc')))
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
            # The card stretched its group to fit; the group goes back to its own height.
            self.parentWidget().setMinimumHeight(0)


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
        # One run folder: its slide list, mapping folder and heatmaps (see run_folder).
        self.run_button = RunDropZone()
        self.run_button.dropped.connect(self.use_run)
        self.run_indicator = self.input_indicator(self.run_button)
        # The mark (✓, teal dot, !) sits in the box's top-right corner, clear of its text.
        self.run_button.layout().setContentsMargins(0,10,10,0)
        self.run_button.layout().setAlignment(self.run_indicator,C.Qt.AlignTop|C.Qt.AlignRight)
        self.indicators = {self.run_button:self.run_indicator}
        self.run_button.installEventFilter(self)   # keeps the pending dot on the text's middle
        self.input_group = W.QWidget()
        input_layout = W.QVBoxLayout(self.input_group)
        input_layout.setContentsMargins(0,0,0,0)
        input_layout.setSpacing(6)
        for widget in (self.run_button,):
            input_layout.addWidget(widget)
        layout.addWidget(self.input_group)
        self.loading_overlay = CollectionLoadingOverlay(self.input_group,compact=True)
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
        # On a row of its own, so the Load / Reload / Cancel row never gets narrower.
        self.clear_button = W.QPushButton('Clear Collection')
        self.clear_button.setToolTip('Forget the run folder in this window. Open tabs keep their images.')
        self.clear_button.clicked.connect(self.clear_collection)
        self.clear_button.setEnabled(False)   # always shown, like Load Collection
        layout.addWidget(self.clear_button)
        self.run_button.clicked.connect(self.select_run)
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

    def use_run(self,folder):
        """A run folder chosen or dropped: its inputs are used once Load / Reload Collection runs."""
        if self.library.loading:
            return
        if self.library.choose_run(folder):
            run = self.library.run
            if settings_offer_due(run):
                # After the drop or picker has finished: offer the run's settings files.
                C.QTimer.singleShot(0,self,lambda:self.offer_settings(run))
        elif isinstance(self.library.run_problem,MissingRunPart):
            problem = self.library.run_problem
            C.QTimer.singleShot(0,self,lambda:self.offer_names(folder,problem))
        else:
            self.notify(self.library.run_error)
        self.refresh()

    def offer_names(self,folder,problem):
        """A run folder without a heatmap or mapping folder by a known name: Run Folder
        Names opens with its folders to add; once saved, the folder is tried again."""
        if offer_missing_part(self.window(),problem) and not self.library.loading:
            self.use_run(folder)

    def offer_settings(self,run):
        """A run without a known settings file but with one under another name: offer it."""
        if self.library.run is run and offer_settings_file(self.window(),run):
            self.library.names_changed()
            self.refresh()

    def select_run(self):
        """Select Run Folder (a click on the drop zone)."""
        def chosen(value):
            self.use_run(value)
        def closed():
            self.run_button.clearFocus()
            self.refresh()
            self.selection_finished.emit()
        open_picker(self,'Select Run Folder',True,chosen,closed)

    def notify(self,text):
        notice = getattr(self.window(),'copy_notice',None)
        if notice is not None and text:
            notice.notify(text,4500)

    def reload_collection(self):
        # One button: Load / Reload Collection, and Cancel Loading while a load runs.
        self.reload_requested = True
        self.reload_button.clearFocus()
        if self.library.loading:
            self.library.cancel()
            return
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
        run = lib.run
        pending = lib.pending_inputs()
        load_error = '\n'.join(lib.load_errors.values())
        issues = tuple(x for x in s.slides if not x.open_ready) if s.ready else ()
        folder = run.folder if run is not None else ''
        if lib.run_error and run is None:
            kind = 'warning'
            tip = lib.run_error
        elif load_error:
            kind = 'warning'
            tip = load_error+'\nThe previous collection is still in use.'
        elif pending:
            # Teal dot: chosen but not loaded yet; the collection still uses what it loaded.
            kind = 'pending'
            tip = 'Not loaded yet: click ' + ('Reload' if lib.has_collection else 'Load') + ' Collection'
        elif folder and lib.has_collection:
            error = s.list_error or s.mask_error or s.mapping_error
            kind = 'warning' if error or issues else 'success'
            tip = error or ('Loaded · some slides have issues (View Issues)' if issues else 'Loaded')
        else:
            kind = None
            tip = 'Click, or drop the folder a run wrote its results to'
        self.run_button.setAccessibleName('Select Run Folder' + (': '+run.name if run is not None else ''))
        # The box's second line: the slide list in use, or a warning (a list not named
        # like its folder, a folder that is not a run), in amber; the full
        # text and paths on hover. It replaces a line under the box, which made the
        # sidebar change height.
        if lib.run_error:
            hint,warning = lib.run_error,True
        elif run is not None and run.warning:
            hint,warning = run.warning,True
        elif run is not None:
            hint,warning = f'Slide list: {ntpath.basename(run.list_file)}',False
        else:
            hint,warning = 'Click, or drop a folder here',False
        self.run_button.set_lines(run.name if run is not None else 'Select Run Folder',hint,warning)
        # A short tooltip: the run and its list (or the warning), then its state.
        heading = ([run.name,f'Slide list: {ntpath.basename(run.list_file)}'] if run is not None else [])
        if warning and hint != tip:
            heading.append(hint)
        self.run_button.setToolTip('\n'.join(heading+[tip]))
        self.set_loaded(self.run_button,kind == 'success')
        self.run_indicator.setVisible(kind is not None)
        self.draw_indicator(self.run_button,kind)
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
        self.clear_button.setEnabled(not lib.loading and bool(
            lib.has_collection or lib.run is not None or lib.run_error
            or lib.image_folder or lib.list_file or lib.mask_folder or lib.mapping_folder))
        self.run_button.setEnabled(not lib.loading)
        if lib.loading:
            self.loading_overlay.begin(lib.loading_stage,lib.loading_fraction,lib.loading_detail)
            self.loading_overlay.title.setText('Cancelling load' if lib.cancelling else 'Loading slide collection')
        else:
            self.loading_overlay.end()
        self.refresh_reload()
        self.report_reload()

    def clear_collection(self):
        """Clear Collection: asks first when a collection is loaded."""
        lib = self.library
        self.clear_button.clearFocus()
        if lib.loading:
            return
        if lib.has_collection:
            choice = ask(self.window(),'warning','Clear Collection','Clear the Slide Collection?',
                         'Its run folder is forgotten in this window. Open tabs keep their images.',
                         ('Clear Collection','Cancel'))
            if choice != 'Clear Collection':
                return
        loaded = lib.has_collection
        if lib.clear():
            notice = getattr(self.window(),'copy_notice',None)
            if notice is not None:
                notice.notify('Slide collection cleared' if loaded else 'Selection cleared successfully')

    def draw_indicator(self,button,kind):
        indicator = self.indicators[button]
        indicator.kind = kind
        if kind == 'pending':
            # In the drop zone the dot is in its corner, not beside a line of text.
            offset = 0. if isinstance(button,RunDropZone) else self.text_middle(button,indicator)
            indicator.setPixmap(dot_pixmap(16,offset,button.screen()))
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
            lines = ['Select a run folder, then click Load Collection.']
        self.setToolTip('\n'.join(lines))
