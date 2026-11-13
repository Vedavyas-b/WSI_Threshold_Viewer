"""WSI Anomaly Heatmap Visualizer: the main window, toolbar, shortcuts and startup.

Tabs, the slide view, widgets, dialogs and data handling live in src/; the
reconstruction engine is engine.py.
"""
import argparse
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# App modules live in src/ and are imported by name, as in the packaged build.
sys.path.insert(0, str(ROOT/'src'))

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from app_logging import NOTE, setup_logging
from heatmap_export import settings_row, write_settings_csv
from native_controls import CopyNotice
from native_dialogs import AboutDialog, ErrorDialog, KeyboardHelpDialog
from preview_defaults import find_study, local_setting
from ui_theme import STYLE
from wsi_data import slide_name
from wsi_tab import WsiTab, WsiTabBar

LOG = logging.getLogger('app')
LOAD_LOG = logging.getLogger('app.load')
EXPORT_LOG = logging.getLogger('app.export')
LOG_FILE = None   # Set at startup; shown in About.

APP_NAME = 'WSI Anomaly Heatmap Visualizer'
APP_VERSION = '1.1.1-dev.2'
# Development versions show their version beside the title.
IS_DEV_BUILD = '-dev' in APP_VERSION
KEYBOARD_STEP = 1
DEFAULT_WINDOW_SIZE = (1400,940)


def is_dev_preview():
    """Dev-only features run from source only; packaged builds never include them."""
    return IS_DEV_BUILD and not getattr(sys,'frozen',False)


def resource_path(relative_path):
    """Resolve bundled assets in both source previews and PyInstaller builds."""
    root = Path(getattr(sys,'_MEIPASS',ROOT))
    return root/relative_path


def default_window_size(available):
    """The preferred window size, shrunk to 90% of the usable screen area when needed."""
    width,height = DEFAULT_WINDOW_SIZE
    return C.QSize(min(width,int(available.width()*.9)),min(height,int(available.height()*.9)))


def show_preview_window(window,geometry=None):
    if geometry and is_dev_preview():
        if not window.restoreGeometry(C.QByteArray.fromBase64(geometry.encode('ascii'))):
            LOG.warning('Could not restore the window size and position after Refresh Preview; using the default size')
    if window.isMaximized():
        window.showMaximized()
    else:
        window.show()


class Window(W.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(APP_NAME)
        self.setWindowIcon(G.QIcon(str(resource_path('assets/app_icon.png'))))
        screen = W.QApplication.primaryScreen()
        if screen is not None:
            # Open at the same size on every launch, never larger than the screen.
            available = screen.availableGeometry()
            self.resize(default_window_size(available))
            self.move(available.center()-self.rect().center())
        else:
            self.resize(*DEFAULT_WINDOW_SIZE)
        self.setStyleSheet(STYLE)
        self.tabs = W.QTabWidget()
        self.tabs.setTabBar(WsiTabBar(self))
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(False)
        self.tabs.tabBar().setElideMode(C.Qt.ElideMiddle)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBarClicked.connect(self.copy_tab_name)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.update_tab_close_buttons)
        self.tabs.tabBar().tabMoved.connect(self.update_tab_close_buttons)
        workspace = W.QWidget()
        workspace_layout = W.QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(16,4,16,16)
        workspace_layout.setSpacing(0)
        # The tabs, or a short hint once every tab is closed.
        self.tab_stack = W.QStackedWidget()
        self.tab_stack.addWidget(self.tabs)
        self.tab_stack.addWidget(self.empty_workspace())
        workspace_layout.addWidget(self.tab_stack)
        self.tabs.currentChanged.connect(self.update_empty_state)
        self.setCentralWidget(workspace)
        bar = self.addToolBar('Tools')
        bar.setMovable(False)
        brand = W.QLabel(APP_NAME)
        brand.setObjectName('brand')
        bar.addWidget(brand)
        if IS_DEV_BUILD:
            # Only development builds show the version beside the title.
            version = W.QLabel('v' + APP_VERSION)
            version.setObjectName('version')
            bar.addWidget(version)
        spacer = W.QWidget()
        spacer.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Preferred)
        bar.addWidget(spacer)
        shortcuts = {'Save Visualization PNG':'Ctrl+S','Keyboard Help':'F1'}
        actions = {}
        for title,callback in [('New WSI Tab',self.add),('Save Visualization PNG',self.save_visualization),('Export Settings CSV',self.export),('Keyboard Help',self.help),('About',self.about)]:
            action = bar.addAction(title)
            action.triggered.connect(callback)
            if title in shortcuts:
                action.setShortcut(G.QKeySequence(shortcuts[title]))
                action.setAutoRepeat(False)
            actions[title] = action
        self.save_action = actions['Save Visualization PNG']
        self.export_action = actions['Export Settings CSV']
        self.tabs.currentChanged.connect(self.update_actions)
        if is_dev_preview():
            refresh = bar.addAction('Refresh Preview')
            refresh.setToolTip('Restart with the latest source code. Open inputs and settings will reset.')
            refresh.triggered.connect(self.refresh_preview)
        self.copy_notice = CopyNotice(self)
        self.add_shortcuts()
        self.add()

    def add_shortcuts(self):
        """Qt matches these keys itself and calls Python only when one is pressed.
        Text and number fields keep letter keys, so typing never triggers them."""
        bindings = [
            ('Ctrl+T',self.add,True),
            ('Ctrl+W',lambda:self.close_tab(self.tabs.currentIndex()),True),
            ('Ctrl+Tab',lambda:self.cycle_tabs(1),True),
            ('Ctrl+Shift+Tab',lambda:self.cycle_tabs(-1),True),
            ('L',lambda:self.step_threshold('lower',-1),True),
            ('Shift+L',lambda:self.step_threshold('lower',1),True),
            ('U',lambda:self.step_threshold('upper',-1),True),
            ('Shift+U',lambda:self.step_threshold('upper',1),True),
            ('H',self.toggle_overlay,True),
            ('C',self.toggle_compare,False),
            ('F',self.fit_current,True),
        ]
        if is_dev_preview():
            bindings.append(('R',self.refresh_preview,False))
        for keys,callback,repeat in bindings:
            shortcut = G.QShortcut(G.QKeySequence(keys),self)
            shortcut.setAutoRepeat(repeat)
            shortcut.activated.connect(callback)

    def keyPressEvent(self,event):
        # Opacity uses the typed < and > characters rather than Shift+< and Shift+>
        # shortcuts: Shift already produces them, and Qt does not reliably match
        # a shortcut naming both. Like the other shortcuts, they are ignored while
        # a text or number field is being edited.
        step = {'<':-1,'>':1}.get(event.text())
        if step is None or isinstance(W.QApplication.focusWidget(),(W.QLineEdit,W.QAbstractSpinBox)):
            super().keyPressEvent(event)
            return
        self.step_opacity(step)
        event.accept()

    def add(self):
        tab = WsiTab(self)
        index = self.tabs.addTab(tab,'New WSI')
        # Reserve the same close area on every tab, including inactive ones.
        close_slot = W.QWidget(self.tabs)
        close_slot.setFixedSize(34,22)
        close_layout = W.QHBoxLayout(close_slot)
        close_layout.setContentsMargins(0,0,12,0)
        close_layout.setSpacing(0)
        close = W.QToolButton(close_slot)
        close.setObjectName('tabClose')
        close.setFixedSize(22,22)
        close.setToolTip('Close tab')
        close.setAccessibleName('Close WSI tab')
        close.setCursor(C.Qt.PointingHandCursor)
        icon = G.QPixmap(16,16)
        icon.fill(C.Qt.transparent)
        painter = G.QPainter(icon)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(G.QPen(G.QColor('#64748b'),1.5,C.Qt.SolidLine,C.Qt.RoundCap))
        painter.drawLine(C.QPointF(3.5,3.5),C.QPointF(12.5,12.5))
        painter.drawLine(C.QPointF(12.5,3.5),C.QPointF(3.5,12.5))
        painter.end()
        close.setIcon(G.QIcon(icon))
        close.setIconSize(C.QSize(16,16))
        close_layout.addWidget(close)
        close.clicked.connect(lambda checked=False,t=tab:self.close_tab(self.tabs.indexOf(t)))
        self.tabs.tabBar().setTabButton(index,W.QTabBar.RightSide,close_slot)
        self.tabs.setCurrentIndex(index)
        self.update_tab_close_buttons()
        # Start on the image so letter shortcuts work and no button looks selected.
        tab.view.setFocus(C.Qt.OtherFocusReason)

    def empty_workspace(self):
        """Shown in the middle of the workspace when every tab is closed."""
        page = W.QWidget()
        layout = W.QVBoxLayout(page)
        layout.setSpacing(8)
        layout.addStretch()
        for text,name in (('No WSI Tabs Open','emptyTitle'),
                          ('Click New WSI Tab or press Ctrl+T to open a new tab.','emptyHint')):
            label = W.QLabel(text)
            label.setObjectName(name)
            label.setAlignment(C.Qt.AlignCenter)
            label.setWordWrap(True)
            layout.addWidget(label)
        layout.addStretch()
        return page

    def update_empty_state(self,*args):
        self.tab_stack.setCurrentIndex(0 if self.tabs.count() else 1)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'copy_notice'):
            self.copy_notice.reposition()

    def copy_tab_name(self,index):
        tab = self.tabs.widget(index)
        if tab is not None and tab.paths.get('base'):
            name = slide_name(tab.paths['base'])
            clipboard = W.QApplication.clipboard()
            clipboard.setText(name)
            self.copy_notice.notify('WSI name copied' if clipboard.text() == name else 'Could not copy WSI name')

    def update_tab_close_buttons(self,*args):
        for index in range(self.tabs.count()):
            slot = self.tabs.tabBar().tabButton(index,W.QTabBar.RightSide)
            if slot is not None:
                close = slot.findChild(W.QToolButton,'tabClose')
                if close is not None:
                    close.setVisible(index == self.tabs.currentIndex())

    def close_tab(self,index):
        tab = self.tabs.widget(index)
        if tab is None:
            return
        if tab.busy:
            return
        tab.timer.stop()
        self.tabs.removeTab(index)
        tab.deleteLater()
        self.update_actions()

    def update_actions(self,*args):
        """Enable Save and Export only when there is a heatmap to use."""
        if not hasattr(self,'export_action'):
            return
        tab = self.tabs.currentWidget()
        self.save_action.setEnabled(tab is not None and tab.has_heatmap())
        self.export_action.setEnabled(any(self.tabs.widget(i).has_heatmap() for i in range(self.tabs.count())))

    def cycle_tabs(self,step):
        if self.tabs.count():
            self.tabs.setCurrentIndex((self.tabs.currentIndex()+step)%self.tabs.count())

    def step_threshold(self,which,direction):
        # L / U act on the setting of the last focused image.
        tab = self.tabs.currentWidget()
        if tab is None:
            return
        setting_b = tab.compare.isChecked() and tab.active_view is tab.view_b
        lower,upper = (tab.lower_b,tab.upper_b) if setting_b else (tab.lower,tab.upper)
        field = lower if which == 'lower' else upper
        if field.isEnabled() and field.value() is not None:
            field.setValue(field.value()+KEYBOARD_STEP*direction)

    def step_opacity(self,direction):
        tab = self.tabs.currentWidget()
        if tab is not None and tab.opacity.isEnabled():
            tab.step_opacity(direction)

    def toggle_overlay(self):
        tab = self.tabs.currentWidget()
        if tab is not None and tab.show_overlay.isEnabled():
            tab.show_overlay.toggle()

    def toggle_compare(self):
        tab = self.tabs.currentWidget()
        if tab is not None and tab.compare.isEnabled():
            tab.compare.toggle()

    def fit_current(self):
        tab = self.tabs.currentWidget()
        if tab is not None:
            tab.fit_views()

    def save_visualization(self):
        tab = self.tabs.currentWidget()
        if tab is not None:
            tab.save()

    def export(self):
        # Only WSIs with a heatmap have settings worth exporting.
        tabs = [self.tabs.widget(index) for index in range(self.tabs.count())]
        tabs = [tab for tab in tabs if tab.has_heatmap()]
        if not tabs:
            return
        path,_ = W.QFileDialog.getSaveFileName(self,'Export Settings CSV','threshold_settings.csv','CSV (*.csv)')
        if not path:
            return
        rows = []
        for tab in tabs:
            settings = [('A',tab.lower,tab.upper)]
            if tab.compare.isChecked():
                settings.append(('B',tab.lower_b,tab.upper_b))
            for name,lower,upper in settings:
                rows.append(settings_row(tab.paths,name,lower.value(),upper.value(),tab.opacity.value()))
        try:
            write_settings_csv(path,rows)
        except OSError as exc:
            EXPORT_LOG.error('Could not export settings\n%s\n%s',path,exc)
            dialog = ErrorDialog(self,'Could not export settings. Close the file if it is open in another program, '
                                      'or choose another folder.\n\n' + str(exc))
            dialog.exec()
            dialog.deleteLater()
            return
        EXPORT_LOG.info('Exported settings for %d WSI%s\n%s',len(tabs),'' if len(tabs) == 1 else 's',path)
        self.copy_notice.notify(f'Settings exported for {len(tabs)} WSI' + ('' if len(tabs) == 1 else 's'),4000)

    def help(self):
        dialog = KeyboardHelpDialog(self,dev=is_dev_preview())
        dialog.exec()
        dialog.deleteLater()

    def refresh_preview(self):
        if not is_dev_preview():
            return
        if any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            W.QMessageBox.information(self,'Please Wait','Image processing is still running. Refresh after it finishes.')
            return
        source = Path(__file__).resolve()
        geometry = bytes(self.saveGeometry().toBase64()).decode('ascii')
        started,_ = C.QProcess.startDetached(sys.executable,[str(source),'--preview-geometry',geometry],str(source.parent))
        if started:
            LOG.info('Restarting for Refresh Preview')
            self.close()
        else:
            LOG.error('Could not restart for Refresh Preview\n%s',sys.executable)
            W.QMessageBox.warning(self,'Refresh Preview','Could not restart the preview. Open Start_Viewer.bat to try again.')

    def load_preview_sample(self):
        if not is_dev_preview():
            return
        tab = self.tabs.currentWidget()
        if tab is None or tab.busy or tab.paths:
            return
        # The sample folder is machine-specific: set dev_preview_masks_folder in
        # local_paths.json, or keep a Masks folder in the project.
        folder = Path(local_setting('dev_preview_masks_folder') or resource_path('Masks'))
        try:
            paths = find_study(folder)
        except OSError:
            paths = None
        if paths is None:
            LOAD_LOG.log(NOTE,'No preview sample found\n%s',folder)
            tab.status.setText(f'No preview sample found in {folder}. Load the inputs manually.')
            return
        try:
            tab.load_study(paths)
        except Exception as exc:
            tab.error('Could not load preview sample: ' + str(exc),log=LOAD_LOG)

    def about(self):
        dialog = AboutDialog(self,APP_NAME,APP_VERSION,LOG_FILE)
        dialog.exec()
        dialog.deleteLater()

    def closeEvent(self,event):
        if any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            W.QMessageBox.information(self,'Please Wait','Image processing is still running. Close after it finishes.')
            event.ignore()
        else:
            LOG.info('Closed')
            event.accept()


if __name__=='__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--preview-geometry')
    preview_options,qt_args = parser.parse_known_args(sys.argv[1:])
    # Source runs log to a separate -dev file and to the console.
    LOG_FILE = setup_logging(f'{APP_NAME} {APP_VERSION}',development=not getattr(sys,'frozen',False))
    app=W.QApplication([sys.argv[0],*qt_args])
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(G.QIcon(str(resource_path('assets/app_icon.png'))))
    app.setStyle('Fusion')
    window=Window()
    show_preview_window(window,preview_options.preview_geometry)
    if is_dev_preview():
        C.QTimer.singleShot(0,window.load_preview_sample)
    sys.exit(app.exec())
