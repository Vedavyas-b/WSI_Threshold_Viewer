"""The message (information, warning, error), name, Keyboard Help and About dialogs."""
import logging

import shiboken6
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade

from icons import WARNING_COLOR, ring_pixmap
from title_bar import PaintedTitleBar
from share_paths import shown_path
from view_file import MAX_NAME_LENGTH, clean_name

LOG = logging.getLogger('app')


def open_without_button_focus(dialog):
    """Open with no button outlined. Qt focuses the default button when a dialog
    opens; focus the dialog itself just after that instead. Enter still presses
    the default button, Esc closes, and Tab still reaches the buttons."""
    dialog.setFocusPolicy(C.Qt.StrongFocus)
    C.QTimer.singleShot(0,dialog,dialog.setFocus)


class OutsideClickCloser(C.QObject):
    """Close a non-modal dialog like Esc when the user clicks elsewhere in the app.

    That click only closes the dialog: it does not also press a button or
    move the image. Activating the main window (for example from its title
    bar) closes it too, and scrolling elsewhere does nothing while it is open.
    """
    CLICKS = (C.QEvent.MouseButtonPress,C.QEvent.MouseButtonDblClick)

    def __init__(self,dialog):
        super().__init__(dialog)
        self.dialog = dialog

    def start(self):
        W.QApplication.instance().installEventFilter(self)

    def stop(self):
        W.QApplication.instance().removeEventFilter(self)

    def outside(self,watched):
        if not isinstance(watched,W.QWidget):
            return False
        window = watched.window()
        # Tooltips and menus are passing popups, not somewhere else in the app.
        return window is not self.dialog and window.windowType() not in (C.Qt.ToolTip,C.Qt.Popup)

    def eventFilter(self,watched,event):
        # The dialog may be mid-deletion if its window closes first.
        if not shiboken6.isValid(self.dialog) or not self.dialog.isVisible():
            return False
        kind = event.type()
        if kind in self.CLICKS and self.outside(watched):
            self.dialog.reject()
            return True
        if kind == C.QEvent.Wheel and self.outside(watched):
            return True
        if kind == C.QEvent.WindowActivate and watched is not self.dialog and self.outside(watched):
            self.dialog.reject()
        return False


def show_closing_on_outside_click(dialog,closed):
    """Show dialog without blocking the app; Esc, its buttons or a click elsewhere close it.

    closed() runs once it has closed, then the dialog is deleted.
    """
    closer = OutsideClickCloser(dialog)
    dialog.setWindowModality(C.Qt.NonModal)

    def finished():
        closer.stop()
        closed()
        dialog.deleteLater()
    dialog.finished.connect(finished)
    dialog.show()
    dialog.raise_()
    dialog.activateWindow()
    closer.start()   # only once the dialog is open


class MessageDialog(PaintedTitleBar,W.QDialog):
    """A notice in the app's style, used instead of the system message box.

    A ring icon in the notice's colour sits on one line with a short heading; the
    plain explanation lines up under the heading, and details (a path, or the
    files to check) sit below in a grey box that grows with its text up to a few
    lines, then scrolls. The buttons sit at the bottom right: OK, or the given
    labels with the first as the main one (Enter); choice holds the clicked label,
    None after Esc. extra is an optional widget (a text field) under the text.
    The dialog is exactly as tall as its content.
    """
    KINDS = {'info':('info','#0f7e87'),'warning':('warning',WARNING_COLOR),'error':('warning','#b42318')}
    ICON_SIZE = 28
    ICON_GAP = 12
    WIDTH = 460
    DETAILS_MAX_HEIGHT = 168

    def __init__(self,parent,kind,window_title,title,message,details=None,details_heading='DETAILS',
                 buttons=('OK',),extra=None):
        super().__init__(parent)
        self.kind = kind
        self.choice = None
        self.setObjectName('messageDialog')
        self.setWindowTitle(window_title)
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        screen = self.screen()
        width = min(self.WIDTH,screen.availableGeometry().width()-80) if screen else self.WIDTH
        self.setFixedWidth(width)
        # The text column's real width, so wrapped text asks for just the height it needs.
        text_width = width - 48 - self.ICON_SIZE - self.ICON_GAP
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,18)
        layout.setSpacing(0)
        # The icon and heading share one line, centred on each other.
        header = W.QHBoxLayout()
        header.setSpacing(self.ICON_GAP)
        icon_kind,color = self.KINDS[kind]
        self.icon = W.QLabel()
        self.icon.setObjectName('messageIcon')
        self.icon.setPixmap(ring_pixmap(icon_kind,self.ICON_SIZE,color,screen))
        self.icon.setFixedSize(self.ICON_SIZE,self.ICON_SIZE)
        header.addWidget(self.icon,0,C.Qt.AlignVCenter)
        self.title = W.QLabel(title)
        self.title.setObjectName('messageTitle')
        self.title.setWordWrap(True)
        self.title.setFixedWidth(text_width)
        header.addWidget(self.title,1,C.Qt.AlignVCenter)
        layout.addLayout(header)
        # The explanation and details start under the heading, not under the icon.
        text = W.QVBoxLayout()
        text.setContentsMargins(self.ICON_SIZE+self.ICON_GAP,8,0,0)
        text.setSpacing(6)
        self.message = W.QLabel(message)
        self.message.setObjectName('messageText')
        self.message.setTextFormat(C.Qt.PlainText)
        self.message.setWordWrap(True)
        self.message.setFixedWidth(text_width)
        self.message.setVisible(bool(message))
        text.addWidget(self.message)
        self.details = None
        if details:
            text.addSpacing(6)
            heading = W.QLabel(details_heading)
            heading.setObjectName('helpSection')
            text.addWidget(heading)
            self.details = W.QPlainTextEdit()
            self.details.setObjectName('messageDetails')
            self.details.setReadOnly(True)
            self.details.setPlainText(details)
            self.details.setLineWrapMode(W.QPlainTextEdit.WidgetWidth)
            self.details.setWordWrapMode(G.QTextOption.WrapAnywhere)   # long paths break anywhere
            self.details.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
            self.details.setFixedWidth(text_width)
            self.details.setFixedHeight(self.details_height(details,text_width))
            text.addWidget(self.details)
        if extra is not None:
            text.addSpacing(6)
            extra.setFixedWidth(text_width)
            text.addWidget(extra)
        layout.addLayout(text)
        layout.addSpacing(20)
        row = W.QHBoxLayout()
        row.setSpacing(10)
        row.addStretch()
        # The main button is on the right; the others lead up to it.
        self.buttons = {}
        for label in list(buttons[1:])[::-1] + [buttons[0]]:
            button = W.QPushButton(label)
            button.setMinimumWidth(84)
            button.clicked.connect(lambda checked=False,label=label:self.choose(label))
            row.addWidget(button)
            self.buttons[label] = button
        self.ok = self.buttons[buttons[0]]
        self.ok.setObjectName('primary')
        self.ok.setDefault(True)
        layout.addLayout(row)
        # Exactly as tall as the content: no space spread between the lines.
        self.ensurePolished()
        for label in (self.title,self.message):
            label.ensurePolished()   # the stylesheet font sets the wrapped height
        height = layout.totalHeightForWidth(width)
        self.setFixedHeight(height if height > 0 else layout.totalSizeHint().height())
        open_without_button_focus(self)

    def choose(self,label):
        self.choice = label
        self.accept()

    def details_height(self,details,width):
        """Just tall enough for details at width (box padding and border included),
        at most DETAILS_MAX_HEIGHT; longer details scroll."""
        font = G.QFont(self.font())
        font.setPixelSize(12)   # as in the stylesheet
        document = G.QTextDocument()
        document.setDefaultFont(font)
        option = G.QTextOption()
        option.setWrapMode(G.QTextOption.WrapAnywhere)
        document.setDefaultTextOption(option)
        document.setPlainText(details)
        margin = 2*self.details.document().documentMargin()
        frame = 2*10 + 2   # padding and border
        document.setDocumentMargin(0)
        document.setTextWidth(max(40,width-frame-margin))
        return min(self.DETAILS_MAX_HEIGHT,round(document.size().height()+margin)+frame+2)


def show_message(parent,kind,window_title,title,message,details=None):
    """Show a MessageDialog and wait until it is closed."""
    dialog = MessageDialog(parent,kind,window_title,title,message,details)
    dialog.exec()
    dialog.deleteLater()


def ask(parent,kind,window_title,title,message,buttons,details=None,details_heading='DETAILS'):
    """Show a MessageDialog with buttons and return the clicked label, or None after Esc."""
    dialog = MessageDialog(parent,kind,window_title,title,message,details,details_heading,buttons)
    dialog.exec()
    choice = dialog.choice
    dialog.deleteLater()
    return choice


class NameDialog(MessageDialog):
    """Asks for the user's name, which is recorded in the views and settings they export.

    name() gives the cleaned name after Save. Cancel stops the export or leaves
    the existing name unchanged when editing from About.
    """
    def __init__(self,parent,name=''):
        field = W.QLineEdit(name)
        field.setObjectName('nameField')
        field.setPlaceholderText('Your name')
        palette = field.palette()
        palette.setColor(G.QPalette.PlaceholderText,G.QColor(shade('#94a3b8')))
        field.setPalette(palette)
        field.setMaxLength(MAX_NAME_LENGTH)
        field.setAccessibleName('Your name')
        super().__init__(parent,'info','Your Name','Name to Include in Exports',
                         'It is saved on this computer and added to the views and settings you export, '
                         'so others can see who shared them. You can change it in About.',
                         buttons=('Save','Cancel'),extra=field)
        self.field = field
        field.textChanged.connect(lambda text:self.ok.setEnabled(bool(clean_name(text))))
        self.ok.setEnabled(bool(clean_name(name)))
        C.QTimer.singleShot(0,self,lambda:(field.setFocus(),field.selectAll()))

    def name(self):
        return clean_name(self.field.text())


class ErrorDialog(MessageDialog):
    """What went wrong, in the message style. The first paragraph of message is the
    explanation and the rest its details (under details_heading); a WSI name mismatch
    lists the files to check."""
    WIDTH = 540

    def __init__(self,parent,message,details_heading='DETAILS'):
        summary,_,details = message.partition('\n\n')
        mismatch = message.startswith('WSI names must match.')
        if mismatch:
            names = {'base':'Base Image','mask':'Tissue Mask','csv':'Mapping CSV'}
            lines = []
            for line in details.splitlines():
                key,colon,value = line.partition(': ')
                lines.append(names.get(key,key)+'\n'+value if colon else line)
            details = '\n\n'.join(lines)
        super().__init__(parent,'error','Check Your Inputs',
                         'WSI Names Do Not Match' if mismatch else 'Could Not Complete This Action',
                         'Select a base image, tissue mask and mapping CSV from the same WSI.' if mismatch else summary,
                         details or None,'FILES TO CHECK' if mismatch else details_heading)


def collection_issues_hint(slides):
    """What to do about these slides' issues, for the Collection Issues footer:
    the files that are missing (tissue masks, mapping CSVs) and the kinds of
    match that are ambiguous (more than one source, mask or CSV for a slide)."""
    slides = {s.identity:s for s in slides}.values()   # a slide can be both missing and ambiguous
    masks = sum(getattr(s,'masks_available',False) and not getattr(s,'mask_paths',()) for s in slides)
    csvs = sum(s.mappings_available and not s.csv_paths for s in slides)
    steps = []
    if masks and csvs:
        steps.append('add the missing tissue masks and mapping CSVs to their folders')
    elif masks:
        steps.append('add the missing tissue mask'+('s' if masks > 1 else '')+' to the mask folder')
    elif csvs:
        steps.append('add the missing mapping CSV'+('s' if csvs > 1 else '')+' to the mapping folder')
    ambiguous = [kind for kind,found in (
        ('source',any(getattr(s,'source_ambiguous',False) for s in slides)),
        ('tissue mask',any(len(getattr(s,'mask_paths',())) > 1 for s in slides)),
        ('mapping CSV',any(len(s.csv_paths) > 1 for s in slides))) if found]
    if ambiguous:
        steps.append('keep one '+' and one '.join(ambiguous)+' per slide')
    if not steps:
        return 'Update the collection folders, then click Reload Collection.'
    text = ' and '.join(steps)+', then click Reload Collection.'
    return text[0].upper()+text[1:]


class MissingMappingsDialog(PaintedTitleBar,W.QDialog):
    """Readable, wrapped mapping issues in the same light card style as the app."""
    def __init__(self,parent,missing,ambiguous):
        super().__init__(parent)
        self.setObjectName('mappingIssuesDialog')
        self.setWindowTitle('Collection Issues')
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(14)
        title = W.QLabel('Collection Issues')
        title.setObjectName('mappingIssuesTitle')
        layout.addWidget(title)
        summary = W.QLabel(f'{len(missing):,} missing · {len(ambiguous):,} ambiguous')
        summary.setObjectName('mappingIssuesSummary')
        layout.addWidget(summary)
        message = W.QLabel('Each slide needs one matching source, tissue mask and mapping CSV.')
        message.setObjectName('mappingIssuesHint')
        message.setWordWrap(True)
        layout.addWidget(message)
        self.issues_scroll = W.QScrollArea()
        self.issues_scroll.setObjectName('mappingIssuesScroll')
        self.issues_scroll.setWidgetResizable(True)
        self.issues_scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        content = W.QWidget()
        content.setObjectName('mappingIssuesContent')
        rows = W.QVBoxLayout(content)
        rows.setContentsMargins(0,0,6,0)
        rows.setSpacing(10)
        for slide in {s.identity:s for s in (*missing,*ambiguous)}.values():
            card = W.QFrame()
            card.setObjectName('mappingIssueCard')
            column = W.QVBoxLayout(card)
            column.setContentsMargins(12,10,12,10)
            column.setSpacing(6)
            heading = W.QHBoxLayout()
            heading.setSpacing(12)
            name = W.QLabel(slide.name)
            name.setObjectName('mappingIssueName')
            name.setTextFormat(C.Qt.PlainText)
            name.setWordWrap(True)
            name.setMinimumWidth(0)
            name.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
            name.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
            heading.addWidget(name,1)
            # One part per line (Mask found / CSV missing) rather than wrapped mid-phrase.
            parts = getattr(slide,'collection_status',slide.mapping_status).split(' · ')
            status = W.QLabel('\n'.join(parts))
            status.setObjectName('mappingIssueStatus')
            status.setTextFormat(C.Qt.PlainText)
            status.setWordWrap(True)
            status.setMaximumWidth(220)
            heading.addWidget(status,0,C.Qt.AlignTop)
            column.addLayout(heading)
            path = W.QLabel(shown_path(slide.path))
            path.setObjectName('mappingIssuePath')
            path.setTextFormat(C.Qt.PlainText)
            path.setWordWrap(True)
            path.setMinimumWidth(0)
            path.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
            path.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
            path.setToolTip(shown_path(slide.path))
            column.addWidget(path)
            rows.addWidget(card)
        rows.addStretch()
        self.issues_scroll.setWidget(content)
        layout.addWidget(self.issues_scroll,1)
        footer = W.QHBoxLayout()
        footer.setSpacing(16)
        hint = W.QLabel(collection_issues_hint((*missing,*ambiguous)))
        hint.setObjectName('mappingIssuesHint')
        hint.setWordWrap(True)
        footer.addWidget(hint,1)
        self.close_button = W.QPushButton('Close')
        self.close_button.setMinimumSize(88,36)
        self.close_button.setDefault(True)
        self.close_button.clicked.connect(self.reject)
        footer.addWidget(self.close_button,0,C.Qt.AlignBottom)
        layout.addLayout(footer)
        screen = parent.screen() if parent is not None else W.QApplication.primaryScreen()
        area = screen.availableGeometry() if screen is not None else C.QRect(0,0,1024,768)
        width = max(1,min(780,area.width()-48))
        height = max(1,min(200+95*min(len(missing)+len(ambiguous),5),680,area.height()-64))
        self.setMinimumSize(min(520,width),min(320,height))
        self.resize(width,height)
        open_without_button_focus(self)


class KeyboardHelpDialog(PaintedTitleBar,W.QDialog):
    """dev=True adds the Dev Preview section."""
    def __init__(self,parent,dev=False):
        super().__init__(parent)
        self.setObjectName('keyboardHelp')
        self.setWindowTitle('Keyboard Help')
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        self.setMinimumWidth(720)
        self.resize(1120,680)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(10)
        title = W.QLabel('Keyboard Help')
        title.setObjectName('helpTitle')
        layout.addWidget(title)
        subtitle = W.QLabel('Quick controls for your slide workspace')
        subtitle.setObjectName('helpMuted')
        layout.addWidget(subtitle)
        scroll = W.QScrollArea()
        scroll.setObjectName('helpScroll')
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        content = W.QWidget()
        groups = W.QHBoxLayout(content)
        groups.setContentsMargins(0,0,0,0)
        groups.setSpacing(24)
        columns = []
        for index in range(2):
            column_widget = W.QWidget()
            column_widget.setObjectName(f'helpColumn{index+1}')
            column_widget.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
            column = W.QVBoxLayout(column_widget)
            column.setContentsMargins(0,0,0,0)
            column.setSpacing(18)
            columns.append(column)
            groups.addWidget(column_widget,1)
        sections = [
            ('Heatmap',[
                ('H','Show / hide selected image overlay'),
                ('C','Turn Compare on / off'),
            ]),
            ('Application',[
                ('F1','Open Keyboard Help'),
                ('Ctrl+S','Save visualization as PNG'),
                ('Ctrl+E','Export this view as a .wsiview file'),
                ('Ctrl+O','Open a shared view'),
                ('Ctrl+Shift+N','New window, with its own slide collection'),
                ('Ctrl+B','Show / hide sidebar'),
            ]),
            ('Image Navigation',[
                ('Mouse wheel','Zoom in / out'),
                ('Touchpad scroll / Drag','Pan without changing zoom'),
                ('Ctrl+Touchpad scroll','Zoom in / out'),
                ('Shift+Scroll','Pan horizontally'),
                ('F','Fit image to workspace'),
            ]),
            ('Tabs',[
                ('Ctrl+T / Ctrl+W','New tab / close current tab'),
                ('Ctrl+Tab','Next tab'),
                ('Ctrl+Shift+Tab','Previous tab'),
            ]),
        ]
        if dev:
            sections.append(('Dev Preview',[('R','Refresh Preview')]))
        for heading,rows in sections:
            group = W.QVBoxLayout()
            group.setSpacing(8)
            label = W.QLabel(heading.upper())
            label.setObjectName('helpSection')
            group.addWidget(label)
            grid = W.QGridLayout()
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(6)
            grid.setColumnStretch(1,1)
            for row,(keys,description) in enumerate(rows):
                key = W.QLabel(keys)
                key.setObjectName('shortcutKey')
                key.setAlignment(C.Qt.AlignCenter)
                key.setFixedWidth(144)
                action = W.QLabel(description)
                action.setWordWrap(True)
                action.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
                grid.addWidget(key,row,0)
                grid.addWidget(action,row,1)
            group.addLayout(grid)
            column = columns[0] if heading in ('Heatmap','Application','Dev Preview') else columns[1]
            column.addLayout(group)
        for column in columns:
            column.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll,1)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        screen = self.screen()
        if screen:
            available = screen.availableGeometry()
            self.setMinimumWidth(min(900,max(320,available.width()-80)))
            self.resize(min(self.width(),available.width()-80),min(self.height(),available.height()-80))
        open_without_button_focus(self)


class AboutDialog(PaintedTitleBar,W.QDialog):
    """The app's name, version and inputs, with optional credit lines beside the buttons.

    log_file is None when logging is unavailable. edit_name, when given, is called
    from Edit Your Name… once About has closed.
    """
    def __init__(self,parent,name,version,log_file,credits=(),edit_name=None):
        super().__init__(parent)
        self.log_file = log_file
        self.setObjectName('aboutDialog')
        self.setWindowTitle('About ' + name)
        self.setWindowIcon(parent.windowIcon())
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,24,24,20)
        layout.setSpacing(18)
        header = W.QHBoxLayout()
        header.setSpacing(18)
        icon = W.QLabel()
        icon.setPixmap(parent.windowIcon().pixmap(64,64))
        icon.setFixedSize(64,64)
        header.addWidget(icon,0,C.Qt.AlignTop)
        identity = W.QVBoxLayout()
        identity.setSpacing(8)
        title = W.QLabel(name)
        title.setObjectName('aboutTitle')
        title.setWordWrap(True)
        identity.addWidget(title)
        version_row = W.QHBoxLayout()
        version_label = W.QLabel('Version ' + version)
        version_label.setObjectName('version')
        version_row.addWidget(version_label)
        version_row.addStretch()
        identity.addLayout(version_row)
        header.addLayout(identity,1)
        layout.addLayout(header)
        divider = W.QFrame()
        divider.setObjectName('aboutDivider')
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        description = W.QLabel('Explore WSI anomaly heatmaps, adjust thresholds and export visualizations with their analysis settings.')
        description.setObjectName('aboutDescription')
        description.setWordWrap(True)
        layout.addWidget(description)
        inputs = W.QVBoxLayout()
        inputs.setSpacing(6)
        heading = W.QLabel('REQUIRED INPUTS')
        heading.setObjectName('helpSection')
        inputs.addWidget(heading)
        files = W.QLabel('Base Image  |  Tissue Mask  |  Mapping CSV')
        files.setWordWrap(True)
        inputs.addWidget(files)
        layout.addLayout(inputs)
        # Open Log Folder sits just left of Close, so the log can be attached
        # when reporting a problem.
        buttons = W.QHBoxLayout()
        if credits:
            credit = W.QLabel('\n'.join(credits))
            credit.setObjectName('aboutCredit')
            credit.setTextFormat(C.Qt.PlainText)
            buttons.addWidget(credit,0,C.Qt.AlignVCenter)
        buttons.addStretch()
        if edit_name is not None:
            rename = W.QPushButton('Edit Your Name…')
            rename.setFocusPolicy(C.Qt.TabFocus)
            rename.setToolTip('Change the name added to the views and settings you export')
            # About closes first: it closes on any click outside it, including in the name dialog.
            rename.clicked.connect(lambda:(self.reject(),C.QTimer.singleShot(0,edit_name)))
            buttons.addWidget(rename)
        open_logs = W.QPushButton('Open Log Folder')
        # A click does not leave it outlined; Tab still reaches it.
        open_logs.setFocusPolicy(C.Qt.TabFocus)
        open_logs.clicked.connect(self.open_log_folder)
        if log_file is None:
            open_logs.setEnabled(False)
            open_logs.setToolTip('Logging is unavailable on this computer.')
        else:
            open_logs.setToolTip('Open the folder that contains ' + log_file.name)
        buttons.addWidget(open_logs)
        close = W.QPushButton('Close')
        close.clicked.connect(self.reject)
        close.setDefault(True)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        screen = self.screen()
        width = min(640,screen.availableGeometry().width()-80) if screen else 640
        self.setFixedWidth(width)
        self.adjustSize()
        open_without_button_focus(self)

    def open_log_folder(self):
        folder = self.log_file.parent
        if not G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(folder))):
            LOG.warning('Could not open the log folder\n%s',folder)
            show_message(self,'warning','Open Log Folder','Could Not Open the Log Folder',
                         'Open it from File Explorer instead. It is in this folder:',str(folder))
