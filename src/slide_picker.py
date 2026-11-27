"""Library search for an empty Compare pane's inline card. Index lookups only.

Every match is listed, not only the six rows the main search shows: the list
scrolls once it reaches MAX_VISIBLE_ROWS or the bottom of the pane. Rows are
painted by a delegate directly in the card, so a large library does not create a
widget per match and the results are not a second card nested inside it.
"""
import re
import weakref
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade
from library_search import SuggestionPopup, search_icon, paint_soft_shadow, SHADOW_MARGINS, SOURCE_BADGES
from collection_controls import RunDropZone, open_picker
from native_controls import AdvancedInputs, ToolbarMenu
from run_folder import recent_side_runs
from slide_library import LibrarySnapshot
from share_paths import shown_path

ROW_HEIGHT, HINT_ROW_HEIGHT = 36, 46   # one line; name plus parent-folder hint
MAX_VISIBLE_ROWS = 7
TEXT_INSET = 12                         # the menu items' horizontal padding, so text lines up
STATUS_GAP = 16
STATUS_TEXTS = ('CSV found','CSV missing','CSV ambiguous','CSV unchecked')
STATUS_COLORS = {'found':'#15803d','missing':'#b45309','ambiguous':'#b45309','unchecked':'#94a3b8'}


def run_menu_actions(menu,sides,chosen,width,title='Opened Before'):
    """Actions for runs (SideRun; the runs opened before, newest first) in menu: a
    title, then each run's name, shortened in the middle to width pixels, with its
    full name (never its path) as the tooltip; chosen(side) runs when one is clicked.
    The caller adds them where they belong."""
    menu.setToolTipsVisible(False)   # Qt would show each item's text; see show_name_tip
    if not menu.property('nameTips'):
        menu.setProperty('nameTips',True)
        menu.hovered.connect(lambda action,menu=menu:show_name_tip(menu,action))
    metrics = menu.fontMetrics()
    heading = G.QAction(title,menu)
    heading.setEnabled(False)
    actions = [heading]
    for side in sides:
        name = side.run.name
        shown = metrics.elidedText(name,C.Qt.ElideMiddle,max(40,width))
        action = G.QAction(shown.replace('&','&&'),menu)
        action.setData(name if shown != name else None)   # the whole name, only when shortened
        action.triggered.connect(lambda checked=False,side=side:chosen(side))
        actions.append(action)
    return actions


def show_name_tip(menu,action):
    """A menu item hovered: the whole run name beside it when its name was shortened
    (run_menu_actions keeps it as the item's data); no tip for any other item."""
    name = action.data() if action is not None else None
    if isinstance(name,str) and name:
        rect = menu.actionGeometry(action)
        W.QToolTip.showText(menu.mapToGlobal(rect.bottomLeft()),name,menu)
    else:
        W.QToolTip.hideText()


def mapping_state(slide):
    if hasattr(slide,'collection_state'):
        return slide.collection_state
    return ('found' if slide.csv_path is not None else
            'ambiguous' if len(slide.csv_paths) > 1 else
            'missing' if slide.mappings_available else 'unchecked')


def status_text(slide):
    return getattr(slide,'collection_status',slide.mapping_status if slide.mappings_available else 'CSV unchecked')


def row_height(slide):
    return HINT_ROW_HEIGHT if slide.folder_hint else ROW_HEIGHT


class SlideMatches(C.QAbstractListModel):
    def __init__(self,parent=None):
        super().__init__(parent)
        self.slides,self.query = (),''

    def set_matches(self,slides,query):
        self.beginResetModel()
        self.slides,self.query = tuple(slides),query
        self.endResetModel()

    def rowCount(self,parent=C.QModelIndex()):
        return 0 if parent.isValid() else len(self.slides)

    def data(self,index,role=C.Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self.slides):
            return None
        slide = self.slides[index.row()]
        if role == C.Qt.DisplayRole:
            return slide.name
        if role == C.Qt.UserRole:
            return slide.identity
        if role == C.Qt.ToolTipRole:
            return slide.name+'\n'+shown_path(slide.path)+'\n'+((slide.source_type+' · ') if hasattr(slide,'source_type') else '')+status_text(slide)
        return None


class SlideMatchDelegate(W.QStyledItemDelegate):
    """Name with the query highlighted, optional folder hint below, CSV status on the right."""
    def sizeHint(self,option,index):
        return C.QSize(0,row_height(index.model().slides[index.row()]))

    def paint(self,painter,option,index):
        slide = index.model().slides[index.row()]
        query = index.model().query
        painter.save()
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setRenderHint(G.QPainter.TextAntialiasing)
        rect = C.QRectF(option.rect)
        if option.state & W.QStyle.State_Selected:
            painter.setPen(C.Qt.NoPen)
            painter.setBrush(G.QColor(shade('#eef8f8')))
            painter.drawRoundedRect(rect,6,6)
        name_font = G.QFont(option.font)
        bold = G.QFont(name_font)
        bold.setBold(True)
        small = G.QFont(option.font)
        small.setPixelSize(11)
        name_metrics,small_metrics = G.QFontMetricsF(name_font),G.QFontMetricsF(small)
        # A fixed status column keeps every name the same width, whatever its status.
        status_width = small_metrics.horizontalAdvance(status_text(slide))
        right = rect.right()-TEXT_INSET
        painter.setFont(small)
        painter.setPen(G.QColor(shade(STATUS_COLORS[mapping_state(slide)])))
        painter.drawText(C.QRectF(right-status_width,rect.top(),status_width,rect.height()),
                         C.Qt.AlignRight|C.Qt.AlignVCenter,status_text(slide))
        left = rect.left()+TEXT_INSET
        name_right = right-status_width-STATUS_GAP
        kind = getattr(slide,'source_type',None)
        if kind is not None:
            badge_width = max(small_metrics.horizontalAdvance(value) for value in SOURCE_BADGES)+14
            badge_height = max(20,small_metrics.height()+4)
            badge = C.QRectF(right-status_width-8-badge_width,rect.center().y()-badge_height/2,badge_width,badge_height)
            background,foreground = SOURCE_BADGES[kind]
            painter.setPen(C.Qt.NoPen)
            painter.setBrush(G.QColor(background))
            painter.drawRoundedRect(badge,4,4)
            painter.setPen(G.QColor(foreground))
            painter.setFont(small)
            painter.drawText(badge,C.Qt.AlignCenter,kind)
            name_right = badge.left()-12
        width = max(0,int(name_right-left))
        # Elide with bold metrics so highlighted matches still fit.
        name = G.QFontMetrics(bold).elidedText(slide.name,C.Qt.ElideMiddle,width)
        if slide.folder_hint:
            gap = 2
            block = name_metrics.height()+gap+small_metrics.height()
            top = rect.top()+(rect.height()-block)/2
            baseline = top+name_metrics.ascent()
            hint = G.QFontMetrics(small).elidedText(slide.folder_hint,C.Qt.ElideMiddle,width)
            painter.setFont(small)
            painter.setPen(G.QColor(shade('#94a3b8')))
            painter.drawText(C.QPointF(left,top+name_metrics.height()+gap+small_metrics.ascent()),hint)
        else:
            baseline = rect.center().y()+(name_metrics.ascent()-name_metrics.descent())/2
        self.draw_highlighted(painter,name,query,left,baseline,name_font,bold)
        painter.restore()

    @staticmethod
    def draw_highlighted(painter,text,query,x,baseline,plain,bold):
        parts,start = [],0
        if query:
            for match in re.finditer(re.escape(query),text,re.IGNORECASE):
                parts.append((text[start:match.start()],False))
                parts.append((match.group(),True))
                start = match.end()
        parts.append((text[start:],False))
        for part,highlighted in parts:
            if not part:
                continue
            font = bold if highlighted else plain
            painter.setFont(font)
            painter.setPen(G.QColor(shade('#0f7e87' if highlighted else '#334155')))
            painter.drawText(C.QPointF(x,baseline),part)
            x += G.QFontMetricsF(font).horizontalAdvance(part)


class PaneResultList(W.QListView):
    chosen = C.Signal(str)

    def __init__(self):
        super().__init__()
        self.setModel(SlideMatches(self))
        self.setItemDelegate(SlideMatchDelegate(self))
        self.setSelectionMode(W.QAbstractItemView.SingleSelection)
        self.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.setFrameShape(W.QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(C.Qt.ScrollBarAsNeeded)
        self.setVerticalScrollMode(W.QAbstractItemView.ScrollPerPixel)
        self.verticalScrollBar().setSingleStep(ROW_HEIGHT//2)
        self.setMouseTracking(True)
        self.viewport().setAutoFillBackground(False)
        self.entered.connect(self.setCurrentIndex)   # hover highlights, as in the main search
        self.pressed.connect(self.press)

    def press(self,index):
        if W.QApplication.mouseButtons() & C.Qt.LeftButton and index.isValid():
            self.chosen.emit(index.data(C.Qt.UserRole))

    def count(self):
        return self.model().rowCount()

    def currentRow(self):
        index = self.currentIndex()
        return index.row() if index.isValid() else -1

    def setCurrentRow(self,row):
        if 0 <= row < self.count():
            index = self.model().index(row)
            self.setCurrentIndex(index)
            self.scrollTo(index)
        else:
            self.clearSelection()
            self.setCurrentIndex(C.QModelIndex())

    def current_identity(self):
        index = self.currentIndex()
        return index.data(C.Qt.UserRole) if index.isValid() else None

    def rows_height(self,rows):
        return sum(row_height(slide) for slide in self.model().slides[:rows])


class FloatingLibraryResults(W.QWidget):
    def __init__(self,results,parent):
        super().__init__(parent)
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(*SHADOW_MARGINS)
        self.panel = W.QFrame()
        self.panel.setObjectName('suggestions')
        outer.addWidget(self.panel)
        layout = W.QVBoxLayout(self.panel)
        layout.setContentsMargins(5,5,5,5)
        layout.addWidget(results)
        self.hide()

    def paintEvent(self,event):
        painter = G.QPainter(self)
        paint_soft_shadow(painter,self.panel.geometry())
        painter.end()


class PaneLibrarySearch(W.QWidget):
    chosen = C.Signal(object)
    layout_changed = C.Signal()

    def __init__(self,library,parent=None):
        super().__init__(parent)
        self.library = library
        self.snapshot = LibrarySnapshot()
        # A run folder chosen for this side (its CollectionSnapshot), searched instead of
        # the window's collection; None: the window's.
        self.override = None
        self.matches = ()
        # The full list shows only after a click in the field or Tab into it, never when
        # focus lands there by itself (a window opening, such as the second one in Dual).
        self.listing_wanted = False
        self.target_height = 0
        self.max_list_height = MAX_VISIBLE_ROWS*HINT_ROW_HEIGHT
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,4)
        layout.setSpacing(6)
        self.search = W.QLineEdit()
        self.search.setObjectName('paneLibrarySearch')
        self.search.setAccessibleName('Search slide collection for this pane')
        self.search.setClearButtonEnabled(True)
        self.search.addAction(search_icon(),W.QLineEdit.LeadingPosition)
        self.search.setFixedHeight(40)
        layout.addWidget(self.search)
        self.results = PaneResultList()
        self.results.setObjectName('paneLibraryResults')
        self.results.setFixedHeight(0)
        self.results.hide()
        self.popup = FloatingLibraryResults(self.results,self)
        self.hint = W.QLabel()
        self.hint.setObjectName('paneLibraryHint')
        self.hint.setContentsMargins(TEXT_INSET,0,TEXT_INSET,0)
        self.hint.setWordWrap(True)
        self.hint.setTextFormat(C.Qt.PlainText)
        self.hint.setMinimumWidth(0)
        self.hint.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        layout.addWidget(self.hint)
        self.animation = C.QVariantAnimation(self)
        self.animation.setDuration(SuggestionPopup.ANIMATION_MS)
        self.animation.setEasingCurve(C.QEasingCurve.OutCubic)
        self.animation.valueChanged.connect(self.set_list_height)
        self.animation.finished.connect(self.finish_animation)
        self.search.textChanged.connect(self.update_results)
        self.search.returnPressed.connect(self.submit)
        self.results.chosen.connect(lambda identity:self.submit(selected=identity))
        self.search.installEventFilter(self)
        self.results.installEventFilter(self)
        library.changed.connect(self.refresh)
        W.QApplication.instance().installEventFilter(self)
        self.refresh()

    def use_snapshot(self,snapshot):
        """Search snapshot (a side's own run) instead of the window's collection."""
        self.override = snapshot
        self.refresh()

    def refresh(self):
        self.snapshot = self.override if self.override is not None else self.library.snapshot
        ready = self.snapshot.search_ready
        self.search.setEnabled(ready)
        self.search.setPlaceholderText('Search WSI by name or ID' if ready else 'Collection setup required')
        self.search.setToolTip('Search the uploaded WSI list.' if ready else
                               'Select a run folder, then click Load Collection.')
        self.update_results()

    def update_results(self,*args):
        ready = self.search.isEnabled()
        query = self.search.text().strip()
        # All matches, ranked; the list scrolls rather than truncating. With nothing typed,
        # a click in the field lists every slide by name, as the main search does.
        if ready and query:
            self.matches = self.snapshot.suggestions(query,limit=max(1,len(self.snapshot.slides)))
        elif ready and self.listing_wanted and self.search.hasFocus():
            self.matches = self.snapshot.listing()
        else:
            self.matches = ()
        self.results.setUniformItemSizes(not any(slide.folder_hint for slide in self.matches))
        self.results.model().set_matches(self.matches,query)
        self.results.setCurrentRow(-1)   # typing must not implicitly select the first result
        self.results.scrollToTop()
        self.animate_list(self.wanted_list_height())
        count = len(self.matches)
        if self.library.loading and not ready and self.override is None:
            text = 'Loading slide collection…'
        elif not ready:
            text = 'Select a run folder, then click Load Collection to search here.'
        elif not query:
            text = ('Search this run to load a slide into this pane.' if self.override is not None else
                    'Search the uploaded WSI list to load a slide into this pane.')
        else:
            text = (f'{count} matching slide' + ('' if count == 1 else 's')) if count else 'No matching WSI'
        self.set_hint(text)

    def set_hint(self,text):
        self.hint.setText(text)
        self.hint.setVisible(bool(text))
        self.sync_content_height()
        self.layout_changed.emit()

    def sync_content_height(self):
        """Reserve the wrapped hint's real height before the card lays out.

        A nested QWidget's unconstrained sizeHint can assume a wider label than
        the pane actually provides. Explicit heights prevent the parent from
        compressing the search and hint into the same space.
        """
        self.hint.ensurePolished()
        margins = self.layout().contentsMargins()
        width = max(1,self.width()-margins.left()-margins.right())
        height = max(self.hint.fontMetrics().height(),self.hint.heightForWidth(width))
        if self.hint.height() != height or self.hint.minimumHeight() != height:
            self.hint.setFixedHeight(height)
        self.layout().invalidate()
        height = self.layout().sizeHint().height()
        if self.minimumHeight() != height or self.maximumHeight() != height:
            self.setFixedHeight(height)
            self.updateGeometry()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'hint'):
            self.sync_content_height()
            self.layout_changed.emit()

    def wanted_list_height(self):
        if not self.matches:
            return 0
        rows = min(len(self.matches),MAX_VISIBLE_ROWS)
        return min(self.results.rows_height(rows),max(ROW_HEIGHT,self.max_list_height))

    def set_max_list_height(self,height):
        """The room the menu has for the list; set by the picker from the window/screen bounds."""
        height = max(ROW_HEIGHT,int(height))
        if height != self.max_list_height:
            self.max_list_height = height
            self.animate_list(self.wanted_list_height())

    def animate_list(self,height):
        if height == self.target_height:
            return
        self.target_height = height
        self.animation.stop()
        # While it grows or shrinks the list is shorter than its rows: no scroll bar
        # flashing in and out; it comes back (when needed) once the list has its height.
        self.results.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        if height:
            self.results.show()
            self.popup.setParent(self.window())
            self.popup.show()
            self.popup.raise_()
        self.animation.setStartValue(float(self.results.height()))
        self.animation.setEndValue(float(height))
        self.animation.start()

    def set_list_height(self,height):
        self.results.setFixedHeight(round(height))
        self.position_popup()

    def position_popup(self):
        if not self.popup.isVisible():
            return
        host = self.window()
        left,top,right,bottom = SHADOW_MARGINS
        self.popup.setFixedWidth(min(host.width(),self.search.width()+left+right))
        self.popup.setFixedHeight(self.results.height()+10+top+bottom)
        position = self.search.mapTo(host,C.QPoint(-left,self.search.height()+4-top))
        position.setX(max(0,min(position.x(),host.width()-self.popup.width())))
        if position.y()+self.popup.height() > host.height():
            position.setY(max(0,self.search.mapTo(host,C.QPoint()).y()-self.popup.height()))
        self.popup.move(position)
        self.popup.raise_()

    def finish_animation(self):
        if not self.target_height:
            self.results.hide()
            self.popup.hide()
            return
        self.results.setVerticalScrollBarPolicy(C.Qt.ScrollBarAsNeeded)   # only with more rows than fit

    def submit(self,item=None,selected=None):
        if not self.search.isEnabled():
            return
        if selected is None and self.results.hasFocus():
            selected = self.results.current_identity()
        # Resolve against the whole current index, never just the visible rows.
        slide = self.snapshot.resolve(self.search.text(),selected)
        if slide is None:
            self.set_hint('Select a matching slide from the list.' if self.matches else 'No matching WSI')
            return
        if not getattr(slide,'open_ready',slide.csv_path is not None):
            self.set_hint(slide.name+': '+status_text(slide)+'. Check the collection folders and reload.')
            return
        self.dismiss_results()
        if self.search.hasFocus() or self.results.hasFocus():
            self.search.clearFocus()   # done searching: the full list must not come back
            self.results.clearFocus()
        self.chosen.emit(slide)

    def dismiss_results(self):
        self.animation.stop()
        self.target_height = 0
        self.popup.hide()
        self.results.hide()
        self.results.setFixedHeight(0)

    def hideEvent(self,event):
        self.listing_wanted = False   # shown again (another tab, the second window): asked again
        self.dismiss_results()
        super().hideEvent(event)

    def clear_abandoned_search(self):
        focused = W.QApplication.focusWidget()
        if focused is not None and (focused is self.search or self.search.isAncestorOf(focused)
                                   or focused is self.results or self.results.isAncestorOf(focused)):
            return
        self.listing_wanted = False   # left the search: the next focus must be a click or Tab
        self.search.clear()
        self.dismiss_results()

    def eventFilter(self,watched,event):
        if event.type() == C.QEvent.MouseButtonPress and (self.search.hasFocus() or self.popup.isVisible()):
            position = event.globalPosition().toPoint()
            # The list counts only while it is shown: a closed list's old place (the card
            # under the field) is outside, so a click there leaves the search.
            in_list = self.popup.isVisible() and self.popup.rect().contains(self.popup.mapFromGlobal(position))
            if not in_list and not self.search.rect().contains(self.search.mapFromGlobal(position)):
                self.search.clear()
                self.dismiss_results()
                self.search.clearFocus()
                self.results.clearFocus()
        if watched is self.search and event.type() == C.QEvent.FocusIn:
            # Only a click or Tab asks for the full list; any other focus (a window opening
            # or activated, a tab shown, the card moving to the second window) does not,
            # except coming back from the open list itself (Up from its first row).
            asked = event.reason() in (C.Qt.MouseFocusReason,C.Qt.TabFocusReason,C.Qt.BacktabFocusReason)
            self.listing_wanted = asked or (self.listing_wanted and bool(self.target_height)
                                            and event.reason() == C.Qt.OtherFocusReason)
            C.QTimer.singleShot(0,self,self.update_results)
        if (watched is self.search and event.type() == C.QEvent.MouseButtonPress and self.search.hasFocus()
                and not self.target_height):
            self.listing_wanted = True
            C.QTimer.singleShot(0,self,self.update_results)   # clicked again: the list comes back
        if (watched is self.window() and self.target_height
                and event.type() in (C.QEvent.Resize,C.QEvent.Move,C.QEvent.WindowDeactivate)):
            self.dismiss_results()   # as the main search: the window moved or another one is in use
        if watched in (self.search,self.results) and event.type() == C.QEvent.FocusOut:
            # Down/Up navigation can move focus between the field and results.
            # Wait until the new focus is known before deciding it was abandoned.
            C.QTimer.singleShot(0,self,self.clear_abandoned_search)
        if event.type() == C.QEvent.KeyPress:
            if watched in (self.search,self.results) and event.key() == C.Qt.Key_Escape:
                self.dismiss_results()
                self.results.clearFocus()
                self.search.clearFocus()
                self.search.clear()
                return True
            if watched is self.search and event.key() == C.Qt.Key_Down and self.matches:
                self.results.setFocus(C.Qt.OtherFocusReason)
                self.results.setCurrentRow(0)
                return True
            if watched is self.results:
                if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter):
                    self.submit()
                    return True
                if event.key() == C.Qt.Key_Up and self.results.currentRow() == 0:
                    self.results.setCurrentRow(-1)
                    self.search.setFocus(C.Qt.OtherFocusReason)
                    return True
        return super().eventFilter(watched,event)


class OpenTabsPicker(W.QPushButton):
    """A bounded, floating tab list; opening it never changes the card layout."""
    chosen = C.Signal(object)
    ROW_HEIGHT = 36

    def __init__(self,parent=None):
        super().__init__('Use Slide from Tab',parent)
        self.setObjectName('openTabsPicker')
        self.setFixedHeight(40)
        self.popup = ToolbarMenu(self,self)
        # Match the main toolbar menus: the rounded panel paints its own shadow.
        # A native Windows menu frame otherwise adds an opaque square surround
        # and a second shadow behind it.
        self.popup.setWindowFlags(self.popup.windowFlags() | C.Qt.FramelessWindowHint
                                  | C.Qt.NoDropShadowWindowHint)
        self.popup.setAttribute(C.Qt.WA_TranslucentBackground)
        self.popup.setAttribute(C.Qt.WA_NoMouseReplay)
        self.rows = W.QListWidget()
        self.rows.setObjectName('openTabsResults')
        self.rows.setFrameShape(W.QFrame.NoFrame)
        self.rows.viewport().setAutoFillBackground(False)
        self.rows.setTextElideMode(C.Qt.ElideMiddle)
        self.rows.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.rows.setVerticalScrollBarPolicy(C.Qt.ScrollBarAsNeeded)
        self.rows.setVerticalScrollMode(W.QAbstractItemView.ScrollPerPixel)
        self.rows.setMouseTracking(True)
        self.rows.itemEntered.connect(self.rows.setCurrentItem)
        action = W.QWidgetAction(self.popup)
        action.setDefaultWidget(self.rows)
        self.popup.addAction(action)
        self.clicked.connect(self.toggle_popup)
        self.popup.aboutToHide.connect(self.closed)
        self.rows.itemClicked.connect(self.select)
        self.rows.installEventFilter(self)
        self.rows.viewport().installEventFilter(self)   # the pointer leaving the rows

    def set_records(self,records):
        self.popup.hide()
        self.rows.clear()
        for record in records:
            item = W.QListWidgetItem(record[3],self.rows)
            item.setData(C.Qt.UserRole,record)
            item.setSizeHint(C.QSize(0,self.ROW_HEIGHT))
            slide = record[2]()
            item.setToolTip(record[3]+'\n'+(shown_path(slide.paths.get('base','')) if slide is not None else ''))
        self.setEnabled(bool(records))
        self.setText('Use Slide from Tab' if records else 'No Open Tabs Available')

    def toggle_popup(self):
        if self.popup.isVisible():
            self.popup.hide()
            return
        if not self.rows.count():
            return
        # ToolbarMenu includes twelve pixels of shadow and fourteen of panel
        # border/padding. Its panel edges align with the anchor's edges.
        self.popup.setFixedWidth(self.width()+12)
        self.rows.setFixedWidth(max(1,self.width()-14))
        screen = self.screen().availableGeometry()
        host = self.window()
        bounds = screen.intersected(C.QRect(host.mapToGlobal(C.QPoint()),host.size()))
        below = bounds.bottom()-self.mapToGlobal(C.QPoint(0,self.height())).y()-24
        above = self.mapToGlobal(C.QPoint()).y()-bounds.top()-24
        height = min(self.rows.count()*self.ROW_HEIGHT,7*self.ROW_HEIGHT,
                     max(self.ROW_HEIGHT,max(above,below)))
        self.rows.setFixedHeight(height)
        self.rows.setCurrentRow(-1)
        self.rows.scrollToTop()
        self.setProperty('popupOpen',True)
        self.style().unpolish(self)
        self.style().polish(self)
        W.QApplication.instance().installEventFilter(self)
        self.popup.popup(self.mapToGlobal(C.QPoint(0,self.height())))
        self.rows.setFocus(C.Qt.PopupFocusReason)

    def closed(self):
        W.QApplication.instance().removeEventFilter(self)
        self.setProperty('popupOpen',False)
        self.setDown(False)
        self.clearFocus()
        self.style().unpolish(self)
        self.style().polish(self)
        C.QTimer.singleShot(0,self,self.clearFocus)

    def select(self,item):
        record = item.data(C.Qt.UserRole)
        self.popup.hide()
        self.chosen.emit(record)

    def eventFilter(self,watched,event):
        if watched is self.rows.viewport() and event.type() == C.QEvent.Leave:
            self.rows.setCurrentRow(-1)   # the hover colour follows the pointer out
        if self.popup.isVisible() and event.type() == C.QEvent.MouseButtonPress:
            position = event.globalPosition().toPoint()
            if self.rect().contains(self.mapFromGlobal(position)):
                self.popup.hide()
                return True
            outside_control = (isinstance(watched,W.QWidget) and watched is not self.popup
                               and not self.popup.isAncestorOf(watched))
            if outside_control or not self.popup.geometry().contains(position):
                self.popup.hide()
        if watched is self.rows and event.type() == C.QEvent.KeyPress:
            if event.key() == C.Qt.Key_Escape:
                self.popup.hide()
                return True
            if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter):
                if self.rows.currentItem() is not None:
                    self.select(self.rows.currentItem())
                return True
        return super().eventFilter(watched,event)

    def hideEvent(self,event):
        self.popup.hide()
        super().hideEvent(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(G.QPen(G.QColor(shade('#64748b' if self.isEnabled() else '#94a3b8')),1.5))
        center = C.QPointF(self.width()-18,self.height()/2)
        painter.drawPolyline([center+C.QPointF(-3,-1.5),center+C.QPointF(0,1.5),center+C.QPointF(3,-1.5)])
        painter.end()


class OpenedRunsPicker(OpenTabsPicker):
    """The runs opened before for a side (SideRun), listed as Open Tabs lists slides:
    each run's name, shortened in the middle when long, with the name alone (no path)
    as its tooltip. chosen(side) when one is clicked."""
    TEXT = 'Use a Run Opened Before'

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setText(self.TEXT)
        self.setToolTip('Open this side from a run folder opened before, without reading it again')
        self.runs_key = None

    def set_runs(self,sides):
        key = tuple(id(side) for side in sides)
        if key == self.runs_key:
            return   # unchanged: an open list stays open
        self.runs_key = key
        self.popup.hide()
        self.rows.clear()
        for side in sides:
            item = W.QListWidgetItem(side.run.name,self.rows)
            item.setData(C.Qt.UserRole,side)
            item.setSizeHint(C.QSize(0,self.ROW_HEIGHT))
        self.setEnabled(bool(sides))
        self.setText(self.TEXT)

    def toggle_popup(self):
        super().toggle_popup()
        # Now the list has its width: the whole name on hover only for names shortened.
        room = self.rows.viewport().width()-16
        metrics = self.rows.fontMetrics()
        for row in range(self.rows.count()):
            item = self.rows.item(row)
            item.setToolTip(item.text() if metrics.horizontalAdvance(item.text()) > room else '')


class PaneSlideCard(W.QFrame):
    """An empty Compare side's card: library search, tab dropdown, manual inputs.

    Kept as tab.open_slide_choices[pane]; records/refresh/choose match the old dropdown.
    """
    WIDTH = 640
    ROOM_MARGIN = 24
    cards = weakref.WeakSet()   # every card, so the runs opened before show in each
    MARGINS,COMPACT_MARGINS = (24,20,24,16),(20,14,20,12)
    # The run folder box's height: full, and in a pane with little room (a laptop screen).
    RUN_ZONE_HEIGHT,COMPACT_RUN_ZONE_HEIGHT = 72,56

    def __init__(self,tab,pane,side):
        super().__init__()
        self.tab,self.pane = tab,pane
        self.records,self.record_key = [],None
        self.setObjectName('paneSlideCard')
        self.setMaximumWidth(self.WIDTH)
        self.setMinimumWidth(280)
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Maximum)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(*self.MARGINS)
        layout.setSpacing(0)
        # The gaps between the card's parts, (spacer, full size): smaller in compact mode.
        self.gaps = []
        self.compact = False
        title = W.QLabel('Add a WSI to Compare' if pane else 'Load a WSI')
        title.setObjectName('paneCardTitle')
        title.setWordWrap(True)
        layout.addWidget(title)
        self.gap(2)
        self.hint = W.QLabel(f'Choose a slide for the {side} side.')
        self.hint.setObjectName('paneCardHint')
        self.hint.setWordWrap(True)
        layout.addWidget(self.hint)
        self.gap(16)
        # One line, shortened in the middle to the card's width ('Slides of <run>'): a long
        # run name without spaces could not wrap and would widen the card past the pane.
        self.collection_title = self.section('Slide Collection')
        self.collection_title.setMinimumWidth(0)
        self.collection_title.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        self.collection_text = 'Slide Collection'
        layout.addWidget(self.collection_title)
        self.gap(6)
        self.library_widget = PaneLibrarySearch(tab.window.library)
        self.library_widget.chosen.connect(self.use_library_slide)
        self.library_widget.layout_changed.connect(self.queue_room)
        layout.addWidget(self.library_widget)
        self.gap(12)
        # A run folder for this side only, as the sidebar's box: with the other side
        # showing a WSI, that WSI opens from it here; otherwise the search above lists it.
        layout.addWidget(self.section('Run Folder for This Side'))
        self.gap(6)
        self.side = None   # the SideRun this side uses, or None: the window's collection
        self.run_zone = RunDropZone(height=self.RUN_ZONE_HEIGHT)   # shorter than the sidebar's: the card must fit
        self.run_zone.set_lines('Select Run Folder','Click, or drop a folder here')
        self.run_zone.setToolTip('Open this side from another run folder')
        self.run_zone.clicked.connect(self.pick_run)
        self.run_zone.dropped.connect(lambda folder:tab.choose_pane_run(pane,folder))
        layout.addWidget(self.run_zone)
        # The runs opened for a side before (in any tab, until the app closes), as Open
        # Tabs lists slides: one click opens one again without reading it again. Shown
        # only when there are some.
        self.recent = W.QWidget()
        column = W.QVBoxLayout(self.recent)
        column.setContentsMargins(0,12,0,0)
        column.setSpacing(4)
        column.addWidget(self.section('Opened Before'))
        self.recent_picker = OpenedRunsPicker(self)
        self.recent_picker.chosen.connect(self.use_recent)
        column.addWidget(self.recent_picker)
        self.recent.hide()   # until refresh_recent finds runs
        layout.addWidget(self.recent)
        PaneSlideCard.cards.add(self)
        self.gap(12)
        layout.addWidget(self.section('Open Tabs'))
        self.gap(4)
        self.tab_list = W.QVBoxLayout()
        self.tab_list.setContentsMargins(0,0,0,0)
        self.tab_list.setSpacing(2)
        self.open_tabs = OpenTabsPicker(self)
        self.open_tabs.chosen.connect(self.use_record)
        self.tab_list.addWidget(self.open_tabs)
        # Wired and shown by the tab (update_controls): only while the other side has a WSI.
        self.same_button = W.QPushButton('Use the Same WSI as Left' if pane else 'Use the Same WSI as Right')
        self.tab_list.addSpacing(4)
        self.tab_list.addWidget(self.same_button)
        layout.addLayout(self.tab_list)
        self.gap(14)
        divider = W.QFrame()
        divider.setObjectName('paneCardDivider')
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        self.gap(6)
        self.manual = AdvancedInputs()
        self.manual.animation.valueChanged.connect(self.queue_room)
        layout.addWidget(self.manual)

    def gap(self,size):
        """Add a gap of size pixels to the card, which compact mode makes smaller."""
        item = W.QSpacerItem(0,size,W.QSizePolicy.Minimum,W.QSizePolicy.Fixed)
        self.layout().addItem(item)
        self.gaps.append((item,size))

    def set_compact(self,compact):
        """Compact (a pane with little room, as on a laptop screen): smaller gaps and
        margins and a one-row run folder box, so the card, Manual Inputs open, fits."""
        if compact == self.compact:
            return
        self.compact = compact
        layout = self.layout()
        layout.setContentsMargins(*(self.COMPACT_MARGINS if compact else self.MARGINS))
        for item,size in self.gaps:
            item.changeSize(0,round(size*.6) if compact else size,W.QSizePolicy.Minimum,W.QSizePolicy.Fixed)
        self.run_zone.set_height(self.COMPACT_RUN_ZONE_HEIGHT if compact else self.RUN_ZONE_HEIGHT)
        self.recent.layout().setContentsMargins(0,round(12*.6) if compact else 12,0,0)
        layout.invalidate()
        self.updateGeometry()
        self.queue_room()

    @staticmethod
    def section(title):
        label = W.QLabel(title)
        label.setObjectName('panePickerSection')
        return label

    def sizeHint(self):
        size = super().sizeHint()
        size.setWidth(self.WIDTH)
        return size

    def minimumSizeHint(self):
        size = super().minimumSizeHint()
        size.setWidth(280)
        return size

    def recent_sides(self):
        """The runs opened before this side can open from: never the main collection."""
        return recent_side_runs(self.tab.window.library.applied.get('mapping_folder'))

    def refresh_recent(self):
        sides = self.recent_sides()
        self.recent_picker.set_runs(sides)
        if self.recent.isHidden() == bool(sides):
            self.recent.setVisible(bool(sides))
            # The card's height changed: the page centres it again at once.
            self.updateGeometry()
            page = self.parentWidget()
            if page is not None and page.layout() is not None:
                page.layout().invalidate()
            self.queue_room()

    def set_collection_title(self,text):
        self.collection_text = text
        self.show_collection_title()

    def show_collection_title(self):
        """The search's title in one line, shortened in the middle when it does not fit;
        the whole of it on hover then."""
        label = self.collection_title
        width = label.width() if label.width() > 1 else self.WIDTH-sum(self.MARGINS[::2])
        shown = label.fontMetrics().elidedText(self.collection_text,C.Qt.ElideMiddle,width)
        label.setText(shown)
        label.setToolTip(self.collection_text if shown != self.collection_text else '')

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.show_collection_title()

    @classmethod
    def refresh_all_recent(cls):
        """A run was opened for a side: every card offers it."""
        for card in list(cls.cards):
            try:
                card.refresh_recent()
            except RuntimeError:   # its widget is already gone
                pass

    def use_recent(self,side):
        self.tab.choose_pane_run(self.pane,side.run.folder,side)

    def showEvent(self,event):
        super().showEvent(event)
        self.refresh_recent()

    def refresh(self):
        self.refresh_recent()
        available = self.tab.available_open_slides()
        self.records = [(weakref.ref(source),pane,weakref.ref(slide),label)
                        for source,pane,slide,label in available]
        self.setVisible(self.tab.comparing() and not self.tab.pane_has_image(self.pane))
        self.setEnabled(not self.tab.busy)
        key = tuple((id(source),pane,id(slide),label) for source,pane,slide,label in available)
        if key != self.record_key:
            self.record_key = key
            self.rebuild_tab_rows()

    def rebuild_tab_rows(self):
        self.open_tabs.set_records(self.records)
        self.queue_room()

    def queue_room(self,*args):
        C.QTimer.singleShot(0,self,self.update_room)

    def update_room(self):
        """Give the result list whatever height the pane has left below the card's other parts."""
        page = self.parentWidget()
        if page is None or not page.isVisible():
            return
        results = self.library_widget.results
        anchor = self.library_widget.search
        host = self.window()
        y = anchor.mapTo(host,C.QPoint()).y()
        room = max(y,host.height()-y-anchor.height())-32
        self.library_widget.set_max_list_height(room)

    def pick_run(self):
        def chosen(folder):
            self.tab.choose_pane_run(self.pane,folder)
        open_picker(self,'Select Run Folder',True,chosen,self.run_zone.clearFocus)

    def show_run(self,run,hint):
        self.run_zone.set_lines(run.name,hint)
        self.run_zone.setToolTip(f'{run.name}\nClick or drop another run folder')

    def show_run_error(self,text):
        self.run_zone.set_lines(self.run_zone.title,text,warning=True)

    def use_side(self,side):
        """This side searches and opens slides from side (its own run folder)."""
        self.side = side
        count = len(side.snapshot.slides)
        self.set_collection_title(f'Slides of {side.run.name}')
        self.library_widget.use_snapshot(side.snapshot)
        self.show_run(side.run,f'{count:,} slide{"" if count == 1 else "s"} · search above, or drop another run')
        self.queue_room()

    def use_library_slide(self,record):
        if self.side is not None:
            opened = self.tab.open_side_slide(self.pane,record,self.side)
        else:
            opened = self.tab.open_library_in_pane(self.pane,record)
        if opened:
            self.library_widget.search.clear()

    def choose(self,index):
        if 0 <= index < len(self.records):
            self.use_record(self.records[index])

    def use_record(self,record):
        source,pane,slide,_ = record
        source,slide = source(),slide()
        if source is not None and slide is not None:
            self.tab.use_open_slide(self.pane,source,pane,slide)
        else:
            self.refresh()


class PanePlaceholder(W.QWidget):
    """An empty Compare side. The card stays vertically centred in the pane, also
    while Manual Inputs slides open or closed; search results float over it, so
    typing never moves it. Both panes share a height, so their cards line up."""
    def __init__(self,tab,pane,side,header=0):
        """header: height of the pane's Left/Right caption above this page. The same
        extra space below balances it, so the card centres in the whole pane."""
        super().__init__()
        self.setFocusPolicy(C.Qt.ClickFocus)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,24,24,24)
        layout.setSpacing(0)
        # Equal stretches centre the card. The layout measures the card at its
        # actual width (its labels wrap), so cards with different titles still
        # line up; a width-free size hint would count "Add a WSI to Compare" as
        # two lines and lift the right card.
        layout.addStretch(1)
        self.card = PaneSlideCard(tab,pane,side)
        # A preferred width keeps the card broad without propagating its current
        # width as a minimum through the pane stack into the application window.
        layout.addWidget(self.card,0,C.Qt.AlignHCenter)
        layout.addStretch(1)
        # Below the card, as much space as the caption takes above it, so the card centres
        # in the whole pane. It gives way when the card needs the room (Manual Inputs
        # open): a fixed margin made the pane, and the window, taller than the screen,
        # which pushed the other side's card down.
        layout.addItem(W.QSpacerItem(0,header,W.QSizePolicy.Minimum,W.QSizePolicy.Preferred))
        self.card.manual.animation.valueChanged.connect(self.follow_manual_inputs)

    def follow_manual_inputs(self,*args):
        # The disclosure changes its height on each animation frame. Re-measure and
        # lay out now, so the card recentres in step rather than a pass later.
        self.card.manual.updateGeometry()
        self.layout().invalidate()
        self.layout().activate()

    # Below this pane height (about a 1366 x 768 or 1536 x 864 laptop, or a smaller
    # window) the card is compact; a desktop screen keeps the full card.
    COMPACT_BELOW = 760

    def resizeEvent(self,event):
        super().resizeEvent(event)
        # The page's height follows the window, never the card (see the balance space),
        # so switching cannot flip back and forth.
        self.card.set_compact(self.height() < self.COMPACT_BELOW)
        self.card.queue_room()

    def showEvent(self,event):
        super().showEvent(event)
        self.card.queue_room()
