"""Slide-library search adapted from the user's SearchBox/SuggestionPopup.

    Every matching slide, six rows at a time (the wheel and arrow keys scroll the rest),
    teal highlighting, painted shadow, 170ms height animation. An empty search lists
    every slide. Suggestions carry path identity, not names or patch counts. No file access.
"""
from html import escape
import re
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade
from native_controls import FadingScrollBar
from slide_library import LibrarySnapshot
from share_paths import shown_path

SHADOW_MARGINS = (10, 4, 10, 14)


def highlighted_html(name, query):
    parts, start = [], 0
    if not query:
        return escape(name)
    for match in re.finditer(re.escape(query), name, re.IGNORECASE):
        parts.append(escape(name[start:match.start()]))
        parts.append(f'<span style="font-weight:700; color:{shade("#0f7e87")};">'
                     + escape(match.group()) + '</span>')
        start = match.end()
    parts.append(escape(name[start:]))
    return ''.join(parts)


def paint_soft_shadow(painter, rect, radius=8, layers=8, strength=7):
    painter.setRenderHint(G.QPainter.Antialiasing)
    painter.setPen(C.Qt.NoPen)
    for layer in range(layers, 0, -1):
        painter.setBrush(G.QColor(15, 23, 42, max(1, round(strength*(1-(layer-1)/layers)))))
        painter.drawRoundedRect(C.QRectF(rect).adjusted(-layer, -layer+2, layer, layer+4),
                                radius+layer, radius+layer)


def search_icon():
    pixmap = G.QPixmap(36, 36)
    pixmap.fill(C.Qt.transparent)
    painter = G.QPainter(pixmap)
    painter.setRenderHint(G.QPainter.Antialiasing)
    pen = G.QPen(G.QColor(shade('#64748b')), 2.5)
    pen.setCapStyle(C.Qt.RoundCap)
    painter.setPen(pen)
    painter.drawEllipse(C.QRectF(6, 5, 17, 17))
    painter.drawLine(C.QPointF(21, 21), C.QPointF(29, 29))
    painter.end()
    return G.QIcon(pixmap)


SOURCE_BADGES = {'PNG':('#e7f1fb','#315f86'), 'WSI':('#eee8fa','#6b4a8f')}


class SuggestionRow(W.QFrame):
    def __init__(self, popup, index):
        super().__init__(popup)
        self.popup, self.index, self.slide = popup, index, None
        self.query = ''
        self.setObjectName('suggestionRow')
        self.setProperty('current', False)
        self.setFixedHeight(popup.ROW_HEIGHT)
        self.setCursor(C.Qt.PointingHandCursor)
        self.text, self.hint = W.QLabel(self), W.QLabel(self)
        self.text.setTextFormat(C.Qt.RichText)
        self.hint.setTextFormat(C.Qt.PlainText)
        self.text.setWordWrap(False)
        self.hint.setWordWrap(False)
        self.text.setObjectName('suggestionText')
        self.hint.setObjectName('suggestionHint')
        self.source_badge = W.QLabel(self)
        self.source_badge.setObjectName('sourceBadge')
        self.source_badge.setAlignment(C.Qt.AlignCenter)
        self.source_badge.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.source_badge.hide()
        self.status = W.QLabel(self)
        self.status.setObjectName('suggestionCount')
        for label in (self.text, self.hint, self.status):
            label.setAttribute(C.Qt.WA_TransparentForMouseEvents)
            label.setMinimumWidth(0)
            label.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        self.status.setTextFormat(C.Qt.PlainText)
        self.status.setWordWrap(False)
        self.status.setAlignment(C.Qt.AlignRight | C.Qt.AlignVCenter)
        self.status.ensurePolished()
        statuses = ('CSV found','CSV missing','CSV ambiguous','CSV unchecked')
        self.status.setSizePolicy(W.QSizePolicy.Fixed,W.QSizePolicy.Fixed)
        self.status_names = statuses

    def layout_labels(self):
        # Explicit geometry keeps the status out of the rich-text name column,
        # including during popup height animation and stylesheet repolishing.
        metrics = self.status.fontMetrics()
        width = metrics.horizontalAdvance(self.status.text())+4
        height = metrics.height()+4
        self.status.setFixedSize(width,height)
        right = max(10,self.width()-10-width)
        self.status.move(right,max(0,(self.height()-height)//2))
        name_right = right-12
        if self.source_badge.isVisible() or (self.slide is not None and hasattr(self.slide,'source_type')):
            metrics = self.source_badge.fontMetrics()
            badge_width = max(metrics.horizontalAdvance(kind) for kind in SOURCE_BADGES)+14
            badge_height = max(20,metrics.height()+4)
            name_right = right-8-badge_width-12
            self.source_badge.setGeometry(right-8-badge_width,max(0,(self.height()-badge_height)//2),badge_width,badge_height)
        available = max(0,name_right-10)
        title_height = self.text.fontMetrics().height()+4
        if self.slide is not None and self.slide.folder_hint:
            self.text.setGeometry(10,3,available,title_height)
            self.hint.setGeometry(10,3+title_height,available,self.hint.fontMetrics().height()+2)
        else:
            self.text.setGeometry(10,max(0,(self.height()-title_height)//2),available,title_height)
        self.update_labels()

    def set_slide(self,slide,query):
        self.slide,self.query = slide,query
        kind = getattr(slide,'source_type',None)
        self.source_badge.setVisible(kind is not None)
        if kind is not None:
            background,foreground = (shade(colour) for colour in SOURCE_BADGES[kind])
            self.source_badge.setText(kind)
            self.source_badge.setStyleSheet(f'background: {background}; color: {foreground}; border: none; border-radius: 4px; font-size: 11px;')
        self.hint.setVisible(bool(slide.folder_hint))
        state = ('found' if slide.csv_path is not None else
                 'ambiguous' if len(slide.csv_paths) > 1 else
                 'missing' if slide.mappings_available else 'unchecked')
        state = getattr(slide,'collection_state',state)
        self.status.setText(getattr(slide,'collection_status',slide.mapping_status if slide.mappings_available else 'CSV unchecked'))
        self.status.show()
        self.status.setProperty('mappingState',state)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.setToolTip(slide.name+'\n'+shown_path(slide.path)+'\n'+((kind+' · ') if kind else '')+self.status.text())
        self.layout_labels()

    def update_labels(self):
        if self.slide is None:
            return
        font = G.QFont(self.text.font())
        font.setBold(True)  # Reserve space for highlighted matches, too.
        name = G.QFontMetrics(font).elidedText(self.slide.name,C.Qt.ElideMiddle,max(0,self.text.width()))
        self.text.setText(highlighted_html(name,self.query))
        self.hint.setText(self.hint.fontMetrics().elidedText(self.slide.folder_hint,C.Qt.ElideMiddle,
                                                          max(0,self.hint.width())))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.layout_labels()

    def set_current(self, current):
        if self.property('current') != current:
            self.setProperty('current', current)
            self.style().unpolish(self)
            self.style().polish(self)

    def enterEvent(self, event):
        self.popup.set_current(self.popup.offset+self.index)
        super().enterEvent(event)

    def mousePressEvent(self, event):
        if event.button() == C.Qt.LeftButton and self.slide is not None and not self.popup.closing:
            self.popup.chosen.emit(self.slide.identity)
            event.accept()
        else:
            super().mousePressEvent(event)


class SuggestionPopup(W.QWidget):
    """All the matching slides (items), MAX_ROWS rows at a time from offset; current is
    an index into items. Only the visible rows are built, so 100,000 matches stay fast."""
    chosen = C.Signal(str)
    ROW_HEIGHT, MAX_ROWS, PADDING, ANIMATION_MS = 46, 6, 5, 170
    BAR_WIDTH, BAR_INSET = 4, 2

    def __init__(self, host):
        super().__init__(host)
        self.setFocusPolicy(C.Qt.NoFocus)
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(*SHADOW_MARGINS)
        self.panel = W.QFrame()
        self.panel.setObjectName('suggestions')
        outer.addWidget(self.panel)
        layout = W.QVBoxLayout(self.panel)
        layout.setContentsMargins(self.PADDING, self.PADDING, self.PADDING, self.PADDING)
        layout.setSpacing(0)
        layout.setAlignment(C.Qt.AlignTop)
        self.rows = [SuggestionRow(self, index) for index in range(self.MAX_ROWS)]
        for row in self.rows:
            layout.addWidget(row)
        self.empty = W.QLabel('No matching WSI')
        self.empty.setObjectName('suggestionEmpty')
        self.empty.setFixedHeight(self.ROW_HEIGHT)
        self.empty.setContentsMargins(10, 0, 10, 0)
        layout.addWidget(self.empty)
        # A clipped panel is intentional during height animation.
        outer.setSizeConstraint(W.QLayout.SetNoConstraint)
        layout.setSizeConstraint(W.QLayout.SetNoConstraint)
        self.current, self.shown, self.closing = -1, 0, False
        self.items, self.query, self.offset, self.capacity = (), '', 0, self.MAX_ROWS
        self.wheel_rest = 0.
        self.above, self.anchor_edge = False, 0
        # Where the visible rows are in the whole list, as on the sidebar; mouse-transparent.
        self.bar = FadingScrollBar(self.panel)
        self.bar.setFixedWidth(self.BAR_WIDTH)
        self.resize_animation = C.QVariantAnimation(self)
        self.resize_animation.setDuration(self.ANIMATION_MS)
        self.resize_animation.setEasingCurve(C.QEasingCurve.OutCubic)
        self.resize_animation.valueChanged.connect(self.animate_height)
        self.resize_animation.finished.connect(self._animation_done)
        self.hide()

    def animate_height(self, height):
        self.setFixedHeight(round(height))
        if self.above:
            self.move(self.x(), self.anchor_edge-self.height())
        self.refresh_row_geometry()

    def refresh_row_geometry(self):
        self.layout().activate()
        self.panel.layout().activate()
        for row in self.rows:
            if row.slide is not None:
                row.layout_labels()
        self.place_bar()

    def place_bar(self):
        panel = self.panel.rect()
        self.bar.setGeometry(panel.width()-self.BAR_INSET-self.BAR_WIDTH,self.PADDING,
                             self.BAR_WIDTH,max(0,panel.height()-2*self.PADDING))
        self.bar.raise_()

    def sync_bar(self):
        hidden = max(0,len(self.items)-self.capacity)
        blocker = C.QSignalBlocker(self.bar)
        self.bar.setRange(0,hidden)
        self.bar.setPageStep(self.capacity)
        self.bar.setValue(self.offset)
        del blocker
        self.bar.set_shown(hidden > 0,immediate=not self.isVisible())

    def paintEvent(self, event):
        painter = G.QPainter(self)
        paint_soft_shadow(painter, self.panel.geometry())
        painter.end()

    def show_items(self, items, query, anchor):
        self.closing = False
        host = self.parentWidget()
        left, top, right, bottom = SHADOW_MARGINS
        below = anchor.mapTo(host, C.QPoint(0, anchor.height()+4))
        above = anchor.mapTo(host, C.QPoint(0, -4))
        bounds = host.rect().adjusted(2, 2, -2, -2)
        screen = anchor.screen()
        if screen is not None:
            available = screen.availableGeometry()
            bounds = bounds.intersected(C.QRect(host.mapFromGlobal(available.topLeft()), available.size()))
        wanted = max(1, len(items))*self.ROW_HEIGHT + 2*self.PADDING + top+bottom
        space_below, space_above = bounds.bottom()-below.y()+top, above.y()-bounds.top()
        self.above = space_below < wanted and space_above > space_below
        available = space_above if self.above else space_below
        capacity = max(1, min(self.MAX_ROWS, (available-2*self.PADDING-top-bottom)//self.ROW_HEIGHT))
        self.items, self.query, self.capacity = tuple(items), query, capacity
        self.offset, self.current, self.wheel_rest = 0, -1, 0.  # typing never selects the first result
        self.render_rows()
        self.empty.setVisible(not self.items)
        self.shown = min(len(self.items), capacity)
        self.setFixedWidth(min(anchor.width()+left+right, bounds.width()))
        x = max(bounds.left(), min(below.x()-left, bounds.right()-self.width()+1))
        self.anchor_edge = above.y() if self.above else below.y()-top
        start = self.height() if self.isVisible() else 0
        if not self.isVisible():
            self.setFixedHeight(0)
            self.show()
        self.move(x, self.anchor_edge-self.height() if self.above else self.anchor_edge)
        self.raise_()
        self.refresh_row_geometry()
        self.animate_to(start, max(1,self.shown)*self.ROW_HEIGHT+2*self.PADDING+top+bottom)
        self.sync_bar()

    def render_rows(self):
        """Show the rows from offset; only those are built."""
        visible = self.items[self.offset:self.offset+self.capacity]
        for index, row in enumerate(self.rows):
            slide = visible[index] if index < len(visible) else None
            row.slide = slide
            row.setVisible(slide is not None)
            if slide is not None:
                row.set_slide(slide,self.query)
            row.set_current(slide is not None and self.offset+index == self.current)

    def set_offset(self, offset):
        offset = max(0, min(offset, max(0, len(self.items)-self.capacity)))
        if offset != self.offset:
            self.offset = offset
            self.render_rows()
            self.sync_bar()

    def wheelEvent(self, event):
        """A wheel notch moves one row; touchpad steps add up to rows."""
        pixels = event.pixelDelta().y()
        self.wheel_rest += pixels if pixels else event.angleDelta().y()/120*self.ROW_HEIGHT
        steps = int(self.wheel_rest/self.ROW_HEIGHT)
        if steps:
            self.wheel_rest -= steps*self.ROW_HEIGHT
            self.set_offset(self.offset-steps)
        event.accept()

    def animate_to(self, start, end):
        self.resize_animation.stop()
        self.resize_animation.setStartValue(float(start))
        self.resize_animation.setEndValue(float(end))
        self.resize_animation.start()

    def close_smoothly(self):
        if self.isVisible() and not self.closing:
            self.closing = True
            self.animate_to(self.height(), 0)

    def dismiss(self):
        self.resize_animation.stop()
        self.closing = False
        self.hide()

    def _animation_done(self):
        if self.closing:
            self.closing = False
            self.hide()

    def set_current(self, index):
        self.current = index
        for row in self.rows:
            row.set_current(row.slide is not None and self.offset+row.index == index)

    def move_current(self, step):
        """Up and Down go through the whole list, wrapping, and scroll to keep it shown."""
        count = len(self.items)
        if not count:
            return
        index = (0 if step > 0 else count-1) if self.current < 0 else (self.current+step)%count
        if index < self.offset:
            self.set_offset(index)
        elif index >= self.offset+self.capacity:
            self.set_offset(index-self.capacity+1)
        self.set_current(index)

    def current_identity(self):
        return self.items[self.current].identity if 0 <= self.current < len(self.items) else None


class SearchBox(W.QLineEdit):
    chosen = C.Signal(object)
    focus_released = C.Signal()
    PREFERRED_WIDTH = 480

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName('searchBox')
        self.setAccessibleName('Search slide collection')
        self.setAttribute(C.Qt.WA_AlwaysShowToolTips)
        self.setMinimumWidth(220)
        self.setMaximumWidth(self.PREFERRED_WIDTH)
        self.setFocusPolicy(C.Qt.ClickFocus)
        self.setClearButtonEnabled(True)
        self.addAction(search_icon(), W.QLineEdit.LeadingPosition)
        self.query_revision = 0
        self.keep_text = False   # set while a pick hands focus back (see choose)
        self.snapshot = LibrarySnapshot()
        self.popup = None
        self.set_snapshot(self.snapshot)
        self.textEdited.connect(self._edited)
        self.textChanged.connect(self._changed)

    def sizeHint(self):
        return C.QSize(self.PREFERRED_WIDTH,super().sizeHint().height())

    def set_snapshot(self, snapshot, loading=False):
        self.snapshot = snapshot
        self.setEnabled(snapshot.search_ready and not loading)
        self.setPlaceholderText('Loading slide collection…' if loading else
                               'Search WSI by name or ID… (Ctrl+F)' if snapshot.search_ready
                               else 'Select a run folder, then Load Collection')
        self.setToolTip('Loading slide collection. Please wait…' if loading else
                        'Search by WSI name or ID (Ctrl+F).' if snapshot.search_ready else
                        'Select a run folder, then click Load Collection.')
        if self.popup is not None:
            self.popup.dismiss()

    def event(self,event):
        if event.type() == C.QEvent.ToolTip and not self.isEnabled() and self.toolTip():
            W.QToolTip.showText(event.globalPos(),self.toolTip(),self)
            event.accept()
            return True
        return super().event(event)

    def _popup(self):
        if self.popup is None:
            self.popup = SuggestionPopup(self.window())
            self.popup.chosen.connect(self.choose)
            self.window().installEventFilter(self)
        return self.popup

    def _edited(self, text):
        if not self.isEnabled():
            return
        if text.strip():
            self._popup().show_items(self.snapshot.suggestions(text), text.strip(), self)
        elif self.hasFocus():
            self.show_all()
        elif self.popup is not None:
            self.popup.close_smoothly()

    def show_all(self):
        """Every slide of the collection, before anything is typed."""
        if self.isEnabled() and self.snapshot.search_ready:
            self._popup().show_items(self.snapshot.listing(), '', self)

    def _changed(self, text):
        self.query_revision += 1
        if not text and self.popup is not None and not self.hasFocus():
            self.popup.close_smoothly()

    def choose(self, identity):
        slide = self.snapshot.resolve(self.text(), identity)
        if slide is not None:
            if self.popup is not None:
                self.popup.close_smoothly()
            self.setText(slide.name)
            self.setCursorPosition(0)
            self.chosen.emit(slide)
            # Done with the search: focus goes back to the image. The name stays while the
            # slide opens, so a failed load can be tried again (it clears on success).
            if self.hasFocus():
                self.keep_text = True
                self.clearFocus()
                self.keep_text = False
                self.focus_released.emit()

    def popup_open(self):
        return self.popup is not None and self.popup.isVisible() and not self.popup.closing

    def keyPressEvent(self, event):
        key = event.key()
        if key in (C.Qt.Key_Down, C.Qt.Key_Up):
            if not self.popup_open():
                self._edited(self.text())
            if self.popup_open():
                self.popup.move_current(1 if key == C.Qt.Key_Down else -1)
            event.accept()
            return
        if key in (C.Qt.Key_Return, C.Qt.Key_Enter):
            selected = self.popup.current_identity() if self.popup_open() else None
            slide = self.snapshot.resolve(self.text(), selected)
            if slide is None:
                self._edited(self.text())  # ambiguous/no match: never pick first
            else:
                self.choose(slide.identity)
            event.accept()
            return
        if key == C.Qt.Key_Escape:
            self.clear()
            self.clearFocus()
            self.focus_released.emit()
            event.accept()
            return
        super().keyPressEvent(event)

    def mousePressEvent(self, event):
        super().mousePressEvent(event)
        # Clicked again with nothing typed: the list comes back.
        if self.hasFocus() and not self.text().strip() and not self.popup_open():
            self.show_all()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        W.QApplication.instance().installEventFilter(self)
        # Reparenting the Compare pane and activating a window can focus this field
        # automatically. Open suggestions only when the user enters the search.
        if (event.reason() in (C.Qt.MouseFocusReason,C.Qt.TabFocusReason,
                               C.Qt.BacktabFocusReason,C.Qt.ShortcutFocusReason)
                and not self.text().strip()):
            self.show_all()

    def focusOutEvent(self, event):
        if not self.keep_text:
            self.clear()
        if self.popup is not None:
            self.popup.close_smoothly()
        W.QApplication.instance().removeEventFilter(self)
        super().focusOutEvent(event)

    def eventFilter(self, watched, event):
        if event.type() == C.QEvent.MouseButtonPress and self.hasFocus() and isinstance(watched, W.QWidget):
            inside = (watched is self or self.isAncestorOf(watched)
                      or (self.popup is not None and (watched is self.popup or self.popup.isAncestorOf(watched))))
            if not inside:
                self.clearFocus()
        if watched is self.window() and event.type() in (C.QEvent.Resize, C.QEvent.Move, C.QEvent.WindowDeactivate):
            if self.popup is not None:
                self.popup.dismiss()
        return super().eventFilter(watched, event)
