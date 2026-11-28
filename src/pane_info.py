"""The row over each image: its optional title, in a space of its own above the
image so it never covers the slide.

The title is a label for this tab only: saved PNGs and shared views carry it, but
changing it is not an edit of the view. Saved PNGs also list the inputs
(inputs_line) under it.
"""
from pathlib import PurePath
import time

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade
from icons import WARNING_COLOR, ring_pixmap
from native_controls import OverlayEye, leave_field
from workspace_loading import WorkspaceLoading

TITLE_LENGTH = 100
TITLE_LIMIT_MESSAGE = f'Titles can be up to {TITLE_LENGTH} characters'

# The short form of an image's card, shown in its title row while the image is
# zoomed in (the card itself fades out then): (text, whether it is a warning).
NOTICE_TAGS = {
    'No Thresholds Entered':('No thresholds entered',True),
    'Invalid Thresholds':('Upper below lower',True),
    'Updating Heatmap':('Updating heatmap…',False),
    'Inputs Missing':('Inputs missing',True),
}


def clean_title(text):
    """A title as stored: printable characters, trimmed, at most TITLE_LENGTH long."""
    text = ''.join(character for character in str(text or '') if character.isprintable()).strip()
    return text[:TITLE_LENGTH].strip()


def file_label(path,parts=1):
    """The last parts of a path, for either slash."""
    return '/'.join(PurePath(str(path).replace('\\','/')).parts[-parts:]) if path else ''


def inputs_line(paths):
    """The mapping CSV and the mask by their file names, for the saved PNG."""
    parts = []
    if paths.get('csv'):
        parts.append(f'CSV: {file_label(paths["csv"])}')
    if paths.get('mask'):
        parts.append(f'Mask: {file_label(paths["mask"])}')
    return '  ·  '.join(parts)


class TitleField(W.QLineEdit):
    """The title entry. Enter or Esc leaves it for the image, like the threshold
    fields; the title is kept either way, since it applies as it is typed.

    A title longer than the field scrolls sideways with the mouse wheel or the
    touchpad, fades softly at a cut-off edge and shows in full on hover. Typing or
    pasting past TITLE_LENGTH says so in the window's short message."""
    EDGE_FADE = 24
    @staticmethod
    def hover():
        """QLineEdit#paneTitle:hover in ui_theme, in the current mode."""
        return G.QColor(shade('#f8fafc'))

    def __init__(self,view):
        super().__init__()
        self.view = view
        self.limit_told = 0.   # when the length message was last shown (time.monotonic)

    # ----- the length limit

    def room(self):
        """How many more characters fit, replacing the selection."""
        return self.maxLength()-len(self.text())+len(self.selectedText())

    def tell_limit(self,repeat=False):
        # Held keys repeat: say it once, not on every repeat.
        if repeat and time.monotonic()-self.limit_told < 2.:
            return
        self.limit_told = time.monotonic()
        notice = getattr(self.window(),'copy_notice',None)
        if notice is not None:
            notice.hint(TITLE_LIMIT_MESSAGE)

    def keyPressEvent(self,event):
        if event.key() in (C.Qt.Key_Escape,C.Qt.Key_Return,C.Qt.Key_Enter):
            leave_field(self,self.view)
            event.accept()
            return
        if event.matches(G.QKeySequence.Paste):
            if len(W.QApplication.clipboard().text()) > self.room():
                self.tell_limit()
        elif (event.text() and event.text().isprintable()
              and not event.modifiers() & (C.Qt.ControlModifier|C.Qt.AltModifier)
              and len(event.text()) > self.room()):
            self.tell_limit(event.isAutoRepeat())
        super().keyPressEvent(event)

    def contextMenuEvent(self,event):
        # The standard menu, with Paste saying so when it would be cut short.
        menu = self.createStandardContextMenu()
        room = self.room()
        for action in menu.actions():
            if action.objectName() == 'edit-paste':
                action.triggered.connect(lambda checked=False,room=room:
                                         self.tell_limit() if len(W.QApplication.clipboard().text()) > room else None)
        menu.exec(event.globalPos())
        menu.deleteLater()

    # ----- a title longer than the field

    def text_area(self):
        """Where the text is drawn, inside the frame, margins and padding."""
        option = W.QStyleOptionFrame()
        self.initStyleOption(option)
        rect = self.style().subElementRect(W.QStyle.SE_LineEditContents,option,self)
        margins = self.textMargins()
        return rect.adjusted(margins.left(),margins.top(),-margins.right(),-margins.bottom())

    def cut_edges(self):
        """(left, right): whether text is out of sight on that side."""
        if not self.text():
            return False,False
        area = self.text_area()
        middle = area.center().y()
        first = self.cursorPositionAt(C.QPoint(area.left()+1,middle))
        last = self.cursorPositionAt(C.QPoint(area.right()-1,middle))
        return first > 0,last < len(self.text())

    def wheelEvent(self,event):
        """Scroll a long title sideways: wheel, Shift+wheel or a sideways swipe."""
        left,right = self.cut_edges()
        if not (left or right):
            event.ignore()
            return
        delta = event.pixelDelta()
        if delta.isNull():
            angle = event.angleDelta()
            step = self.fontMetrics().averageCharWidth()*3
            delta = C.QPoint(round(angle.x()/120*step),round(angle.y()/120*step))
        amount = delta.x() if abs(delta.x()) > abs(delta.y()) else delta.y()
        if amount:
            # QLineEdit scrolls just enough to show its cursor: put the cursor past
            # the edge being scrolled towards (unseen unless the title is being typed).
            characters = max(1,round(abs(amount)/max(1,self.fontMetrics().averageCharWidth())))
            area = self.text_area()
            middle = area.center().y()
            if amount < 0:
                position = self.cursorPositionAt(C.QPoint(area.right()-1,middle))+characters
            else:
                position = self.cursorPositionAt(C.QPoint(area.left()+1,middle))-characters
            self.setCursorPosition(max(0,min(len(self.text()),position)))
        event.accept()

    def event(self,event):
        if event.type() == C.QEvent.ToolTip:
            if any(self.cut_edges()):
                W.QToolTip.showText(G.QCursor.pos(),self.text(),self)
            else:
                W.QToolTip.hideText()
            return True
        return super().event(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        left,right = self.cut_edges()
        if not (left or right):
            return
        # Fade into the field's own background: its hover shade, or the row's white.
        background = self.hover() if self.underMouse() and not self.hasFocus() else G.QColor(shade('#ffffff'))
        clear = G.QColor(background)
        clear.setAlpha(0)
        area = self.text_area()
        painter = G.QPainter(self)
        for cut,edge,inner in ((left,area.left(),area.left()+self.EDGE_FADE),
                               (right,area.right()+1,area.right()+1-self.EDGE_FADE)):
            if not cut:
                continue
            gradient = G.QLinearGradient(edge,0,inner,0)
            gradient.setColorAt(0.,background)
            gradient.setColorAt(1.,clear)
            painter.fillRect(C.QRect(min(edge,inner),area.top(),self.EDGE_FADE,area.height()),gradient)
        painter.end()


class NoticeFade(W.QWidget):
    """The tag's left edge: transparent to white, so a long title dims out beneath
    the tag. It lets clicks through to the title."""
    def __init__(self,tag):
        super().__init__(tag.parentWidget())
        self.tag = tag
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.hide()

    def paintEvent(self,event):
        if self.tag.alpha <= 0:
            return
        painter = G.QPainter(self)
        painter.setOpacity(self.tag.alpha)
        clear = G.QColor(self.tag.background)
        clear.setAlpha(0)
        gradient = G.QLinearGradient(0,0,self.width(),0)
        gradient.setColorAt(0.,clear)
        gradient.setColorAt(1.,self.tag.background)
        painter.fillRect(self.rect(),gradient)
        painter.end()


class NoticeTag(W.QWidget):
    """The short form of the image's card, over the right end of its title row on a
    white background, with a fade (NoticeFade) to its left. A click on it goes to
    the thresholds; hovering shows the card's full sentence."""
    clicked = C.Signal()
    FADE = 36
    PADDING = 8
    ICON = 14
    GAP = 6

    def __init__(self,parent):
        super().__init__(parent)
        self.text = ''
        self.warning = True
        self.compact = False
        self.background = G.QColor(shade('#ffffff'))
        self.alpha = 0.
        self.edge = NoticeFade(self)
        self.fade = C.QVariantAnimation(self)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.set_alpha)
        self.fade.finished.connect(self.finish_fade)
        self.setCursor(C.Qt.PointingHandCursor)
        self.hide()

    def set_notice(self,text,warning,detail):
        self.text,self.warning = text,warning
        self.setToolTip(detail)
        self.setAccessibleName(detail)
        self.update()

    def label_font(self):
        font = G.QFont(self.font())
        font.setPixelSize(13)
        font.setWeight(G.QFont.DemiBold)
        return font

    def content_width(self,compact=False):
        icon = (self.ICON+(0 if compact else self.GAP)) if self.warning else 0
        words = 0 if compact else G.QFontMetrics(self.label_font()).horizontalAdvance(self.text)
        return self.PADDING*2+icon+words

    def place(self,area):
        """Lie over the right end of area (the title field). When the full words
        would leave the title too little room, a warning shortens to its icon."""
        self.compact = self.warning and self.content_width()+self.FADE > area.width()*.6
        width = min(max(0,area.width()-self.FADE),self.content_width(self.compact))
        self.setGeometry(area.right()+1-width,area.top(),width,area.height())
        self.edge.setGeometry(self.x()-self.FADE,area.top(),self.FADE,area.height())
        self.update()
        self.edge.update()

    def show_tag(self,shown):
        target = 1. if shown else 0.
        if shown:
            for widget in (self.edge,self):
                widget.show()
                widget.raise_()
        self.fade.stop()
        if not self.parentWidget().isVisible():
            self.set_alpha(target)
            self.finish_fade()
            return
        self.fade.setDuration(WorkspaceLoading.FADE_IN_MS if shown else WorkspaceLoading.FADE_OUT_MS)
        self.fade.setStartValue(self.alpha)
        self.fade.setEndValue(target)
        self.fade.start()

    def set_alpha(self,value):
        self.alpha = float(value)
        self.update()
        self.edge.update()

    def finish_fade(self):
        if self.alpha <= 0:
            self.hide()
            self.edge.hide()

    def refresh_theme(self):
        """Light or dark mode changed (ui_theme.apply_theme)."""
        self.background = G.QColor(shade('#ffffff'))

    def set_background(self,color):
        if color != self.background:
            self.background = G.QColor(color)
            self.update()
            self.edge.update()

    def mousePressEvent(self,event):
        event.accept()

    def mouseReleaseEvent(self,event):
        if (event.button() == C.Qt.LeftButton and self.alpha > .5
                and self.rect().contains(event.position().toPoint())):
            self.clicked.emit()
        event.accept()

    def paintEvent(self,event):
        if self.alpha <= 0:
            return
        painter = G.QPainter(self)
        painter.setOpacity(self.alpha)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.fillRect(self.rect(),self.background)
        x = self.PADDING
        if self.warning:
            pixmap = ring_pixmap('alert',self.ICON,screen=self.screen())
            painter.drawPixmap(x,(self.height()-self.ICON)//2,self.ICON,self.ICON,pixmap)
            x += self.ICON+self.GAP
        if not self.compact:
            painter.setFont(self.label_font())
            painter.setPen(G.QColor(shade(WARNING_COLOR if self.warning else '#475467')))
            painter.drawText(C.QRect(x,0,self.width()-x,self.height()),
                             C.Qt.AlignVCenter|C.Qt.AlignLeft,self.text)
        painter.end()


class PaneInfoBar(W.QFrame):
    """The row over an image: its title field, and at the right end the eye that
    shows or hides its overlay. The WSI, thresholds and inputs are shown elsewhere
    (the tab, the header chips in Compare, the sidebar); saved PNGs list them under
    the title."""
    title_edited = C.Signal(str)
    notice_clicked = C.Signal()   # the title row's short card: go to the thresholds

    def __init__(self,view):
        super().__init__()
        self.view = view
        self.setObjectName('paneInfoBar')
        self.setAttribute(C.Qt.WA_StyledBackground,True)
        self.available = False
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(10,6,12,6)
        self.title = TitleField(view)
        self.title.setObjectName('paneTitle')
        self.title.setFrame(False)
        self.title.setPlaceholderText('Add a title (optional)')
        self.title.setMaxLength(TITLE_LENGTH)
        self.title.setAccessibleName('Image title')
        # It shrinks with the pane instead of widening it.
        self.title.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        self.title.textChanged.connect(lambda text:self.title_edited.emit(clean_title(text)))
        layout.addWidget(self.title)
        self.eye = OverlayEye()   # the tab follows it (WsiTab.set_pane_overlay)
        layout.addWidget(self.eye,0,C.Qt.AlignVCenter)
        self.tag = NoticeTag(self)
        self.tag.clicked.connect(self.notice_clicked)
        self.title.installEventFilter(self)
        view.notice_state_changed.connect(self.update_tag)
        self.hide()

    def update_tag(self):
        """While the image is zoomed in past Fit, its card (faded out over the image)
        shows here in short. It steps aside while the title is being typed, and while
        the card is muted (under the second window's veil on a tab without Dual)."""
        notice = self.view.notice
        tag = NOTICE_TAGS.get(notice[0]) if notice else None
        if notice and tag is None:
            tag = (notice[0][:1]+notice[0][1:].lower(),True)
        if tag is not None:
            self.tag.set_notice(tag[0],tag[1],notice[1])
            self.place_tag()
        self.tag.show_tag(tag is not None and self.view.notice_hidden_by_zoom
                          and not self.view.notice_muted
                          and self.available and not self.title.hasFocus())

    def place_tag(self):
        self.tag.place(self.title.geometry())
        hovered = self.title.underMouse() and not self.title.hasFocus()
        self.tag.set_background(TitleField.hover() if hovered else G.QColor(shade('#ffffff')))

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.place_tag()

    def eventFilter(self,watched,event):
        if watched is self.title:
            kind = event.type()
            if kind in (C.QEvent.FocusIn,C.QEvent.FocusOut):
                self.update_tag()
            elif kind in (C.QEvent.Enter,C.QEvent.Leave,C.QEvent.Resize,C.QEvent.Move):
                self.place_tag()
        return super().eventFilter(watched,event)

    def set_title(self,title):
        """Show title, unless it is being typed."""
        if self.title.text() != title and not self.title.hasFocus():
            blocker = C.QSignalBlocker(self.title)
            self.title.setText(title)
            del blocker

    def set_available(self,available):
        """Whether the pane shows an image; without one there is no row."""
        if available != self.available:
            self.available = available
            self.setVisible(available)
            self.update_tag()

    def shown(self):
        return self.available

    # The row takes its own clicks, so they do not reach the image.
    def mousePressEvent(self,event):
        event.accept()
