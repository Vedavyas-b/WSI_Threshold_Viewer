"""The row over each image: its optional title, in a space of its own above the
image so it never covers the slide.

The title is a label for this tab only: saved PNGs and shared views carry it, but
changing it is not an edit of the view. Saved PNGs also list the inputs
(inputs_line) under it.
"""
from pathlib import PurePath
import time

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from native_controls import leave_field

TITLE_LENGTH = 100
TITLE_LIMIT_MESSAGE = f'Titles can be up to {TITLE_LENGTH} characters'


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
    HOVER = G.QColor('#f8fafc')   # QLineEdit#paneTitle:hover in ui_theme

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
        background = self.HOVER if self.underMouse() and not self.hasFocus() else G.QColor('#ffffff')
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


class PaneInfoBar(W.QFrame):
    """The row over an image: just its title field. The WSI, thresholds and inputs
    are shown elsewhere (the tab, the header chips in Compare, the sidebar); saved
    PNGs list them under the title."""
    title_edited = C.Signal(str)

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
        self.hide()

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

    def shown(self):
        return self.available

    # The row takes its own clicks, so they do not reach the image.
    def mousePressEvent(self,event):
        event.accept()
