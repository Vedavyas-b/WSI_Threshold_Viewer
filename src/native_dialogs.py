"""The Error, Keyboard Help and About dialogs."""
import logging

import shiboken6
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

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


class ErrorDialog(W.QDialog):
    def __init__(self,parent,message):
        super().__init__(parent)
        self.setObjectName('errorDialog')
        self.setWindowTitle('Check Your Inputs')
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,20)
        layout.setSpacing(16)
        summary,separator,details = message.partition('\n\n')
        mismatch = message.startswith('WSI names must match.')
        title = W.QLabel('WSI Names Do Not Match' if mismatch else 'Could Not Complete This Action')
        title.setObjectName('errorTitle')
        title.setWordWrap(True)
        layout.addWidget(title)
        explanation = W.QLabel('Select a base image, tissue mask and mapping CSV from the same WSI.' if mismatch else summary)
        explanation.setTextFormat(C.Qt.PlainText)
        explanation.setWordWrap(True)
        explanation.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        layout.addWidget(explanation)
        if separator and details:
            heading = W.QLabel('FILES TO CHECK' if mismatch else 'DETAILS')
            heading.setObjectName('helpSection')
            layout.addWidget(heading)
            if mismatch:
                names = {'base':'Base Image','mask':'Tissue Mask','csv':'Mapping CSV'}
                lines = []
                for line in details.splitlines():
                    key,colon,value = line.partition(': ')
                    lines.append(names.get(key,key)+'\n'+value if colon else line)
                details = '\n\n'.join(lines)
            text = W.QPlainTextEdit()
            text.setObjectName('errorDetails')
            text.setReadOnly(True)
            text.setPlainText(details)
            text.setLineWrapMode(W.QPlainTextEdit.WidgetWidth)
            text.setWordWrapMode(G.QTextOption.WrapAnywhere)
            text.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
            text.setFixedHeight(168)
            layout.addWidget(text)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok)
        buttons.button(W.QDialogButtonBox.Ok).setObjectName('primary')
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        screen = self.screen()
        width = min(620,screen.availableGeometry().width()-80) if screen else 620
        self.setFixedWidth(width)
        self.adjustSize()


class KeyboardHelpDialog(W.QDialog):
    """dev=True adds the Dev Preview section."""
    def __init__(self,parent,dev=False):
        super().__init__(parent)
        self.setObjectName('keyboardHelp')
        self.setWindowTitle('Keyboard Help')
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        self.setMinimumWidth(720)
        self.resize(880,490)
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
                ('L / Shift+L','Lower threshold: decrease / increase by 1'),
                ('U / Shift+U','Upper threshold: decrease / increase by 1'),
                ('H','Show / hide overlay'),
                ('C','Turn Compare Thresholds on / off'),
                ('Shift+< / Shift+>','Overlay opacity: decrease / increase by 5 percentage points'),
            ]),
            ('Application',[
                ('F1','Open Keyboard Help'),
                ('Ctrl+S','Save visualization as PNG'),
            ]),
            ('Image Navigation',[
                ('Ctrl+Scroll','Zoom in / out'),
                ('Scroll / Drag','Pan without changing zoom'),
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
            self.setMinimumWidth(min(720,available.width()-80))
            self.resize(min(self.width(),available.width()-80),min(self.height(),available.height()-80))
        open_without_button_focus(self)


class AboutDialog(W.QDialog):
    """The app's name, version and inputs, with optional credit lines beside the buttons.

    log_file is None when logging is unavailable.
    """
    def __init__(self,parent,name,version,log_file,credits=()):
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
            W.QMessageBox.warning(self,'Open Log Folder','Could not open the log folder:\n' + str(folder))
