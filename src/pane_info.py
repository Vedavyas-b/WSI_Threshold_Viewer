"""The row over each image: its optional title, in a space of its own above the
image so it never covers the slide.

The title is a label for this tab only: saved PNGs and shared views carry it, but
changing it is not an edit of the view. Saved PNGs also list the inputs
(inputs_line) under it.
"""
from pathlib import PurePath

from PySide6 import QtCore as C, QtWidgets as W
from native_controls import leave_field

TITLE_LENGTH = 100


def clean_title(text):
    """A title as stored: printable characters, trimmed, at most TITLE_LENGTH long."""
    text = ''.join(character for character in str(text or '') if character.isprintable()).strip()
    return text[:TITLE_LENGTH].strip()


def file_label(path,parts=1):
    """The last parts of a path, for either slash."""
    return '/'.join(PurePath(str(path).replace('\\','/')).parts[-parts:]) if path else ''


def inputs_line(paths,generated_mask=False):
    """The mapping CSV and the mask by their file names, for the saved PNG."""
    parts = []
    if paths.get('csv'):
        parts.append(f'CSV: {file_label(paths["csv"])}')
    if generated_mask:
        parts.append('Mask: generated')
    elif paths.get('mask'):
        parts.append(f'Mask: {file_label(paths["mask"])}')
    return '  ·  '.join(parts)


class TitleField(W.QLineEdit):
    """The title entry. Enter or Esc leaves it for the image, like the threshold
    fields; the title is kept either way, since it applies as it is typed."""
    def __init__(self,view):
        super().__init__()
        self.view = view

    def keyPressEvent(self,event):
        if event.key() in (C.Qt.Key_Escape,C.Qt.Key_Return,C.Qt.Key_Enter):
            leave_field(self,self.view)
            event.accept()
            return
        super().keyPressEvent(event)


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
