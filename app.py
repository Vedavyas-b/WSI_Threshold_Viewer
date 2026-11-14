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
from native_dialogs import AboutDialog, ErrorDialog, KeyboardHelpDialog, show_closing_on_outside_click, show_message
from preview_defaults import configured_study, find_study, local_setting
from ui_theme import STYLE, use_button_pointer
from wsi_tab import WsiTab, WsiTabBar

LOG = logging.getLogger('app')
LOAD_LOG = logging.getLogger('app.load')
EXPORT_LOG = logging.getLogger('app.export')
LOG_FILE = None   # Set at startup; shown in About.

APP_NAME = 'WSI Anomaly Heatmap Visualizer'
APP_VERSION = '1.2.2-dev.2'
APP_AUTHOR = 'Vedavyas'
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
        use_button_pointer()
        self.setStyleSheet(STYLE)
        self.tabs = W.QTabWidget()
        self.tabs.setTabBar(WsiTabBar(self))
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(False)
        self.tabs.tabBar().setElideMode(C.Qt.ElideMiddle)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabCloseRequested.connect(self.close_tab)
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
        self.tabs.tabBar().add_buttons(index,tab)
        self.tabs.setCurrentIndex(index)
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
        """Copy the tab's WSI name, or 'left vs right' when it compares two WSIs."""
        tab = self.tabs.widget(index)
        name = tab.wsi_name() if tab is not None else None
        if name:
            clipboard = W.QApplication.clipboard()
            clipboard.setText(name)
            self.copy_notice.notify('WSI name copied' if clipboard.text() == name else 'Could not copy WSI name')

    def copy_tab_paths(self,index):
        """Copy the full paths of a tab's loaded inputs, one per line."""
        tab = self.tabs.widget(index)
        text = tab.input_lines() if tab is not None else ''
        if not text:
            return
        clipboard = W.QApplication.clipboard()
        clipboard.setText(text)
        self.copy_notice.notify('File paths copied' if clipboard.text() == text else 'Could not copy file paths')

    def close_other_tabs(self,keep):
        # Busy tabs stay open, as with closing them one by one.
        for tab in [self.tabs.widget(i) for i in range(self.tabs.count())]:
            if tab is not keep:
                self.close_tab(self.tabs.indexOf(tab))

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
        right = tab.compare.isChecked() and tab.active_view is tab.view_b
        lower,upper = tab.threshold_fields(1 if right else 0)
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
        # One row per image with a heatmap (the right one may be another WSI), with the
        # settings that heatmap was rendered with, even if newer ones are still rendering.
        rows = [settings_row(paths,name,lower,upper,opacity)
                for tab in tabs for name,paths,lower,upper,opacity in tab.heatmap_settings()]
        if not rows:
            return
        updating = any(not tab.heatmap_up_to_date() for tab in tabs)
        path,_ = W.QFileDialog.getSaveFileName(self,'Export Settings CSV','threshold_settings.csv','CSV (*.csv)')
        if not path:
            return
        try:
            write_settings_csv(path,rows)
        except OSError as exc:
            EXPORT_LOG.error('Could not export settings\n%s\n%s',path,exc)
            # The reason goes to the log; the user gets what to do and which file.
            dialog = ErrorDialog(self,'Could not export settings. Close the file if it is open in another program, '
                                      'or choose another folder.\n\n' + str(Path(path)),'FILE')
            dialog.exec()
            dialog.deleteLater()
            return
        EXPORT_LOG.info('Exported settings for %d WSI%s\n%s',len(tabs),'' if len(tabs) == 1 else 's',path)
        notice = f'Settings exported for {len(tabs)} WSI' + ('' if len(tabs) == 1 else 's')
        if updating:
            EXPORT_LOG.log(NOTE,'A heatmap did not show its latest thresholds yet; its shown settings were exported')
            notice += '. A heatmap does not show its latest thresholds yet, so the settings it shows were saved'
        self.copy_notice.notify(notice,5000 if updating else 4000)

    def help(self):
        self.show_info(KeyboardHelpDialog(self,dev=is_dev_preview()))

    def show_info(self,dialog):
        """Show About or Keyboard Help. Esc, Close or a click outside closes it,
        and focus returns to the image so the shortcuts work again."""
        show_closing_on_outside_click(dialog,self.return_focus_to_image)

    def return_focus_to_image(self):
        self.activateWindow()
        tab = self.tabs.currentWidget()
        if tab is not None and self.tab_stack.currentWidget() is self.tabs:
            tab.focus_image()

    def refresh_preview(self):
        if not is_dev_preview():
            return
        if any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            show_message(self,'info','Please Wait','Image Processing Is Still Running',
                         'Refresh the preview once it finishes, so its work is not lost.')
            return
        source = Path(__file__).resolve()
        geometry = bytes(self.saveGeometry().toBase64()).decode('ascii')
        started,_ = C.QProcess.startDetached(sys.executable,[str(source),'--preview-geometry',geometry],str(source.parent))
        if started:
            LOG.info('Restarting for Refresh Preview')
            self.close()
        else:
            LOG.error('Could not restart for Refresh Preview\n%s',sys.executable)
            show_message(self,'warning','Refresh Preview','Could Not Restart the Preview',
                         'Close the app and open Start_Viewer.bat to start it again.')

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
            paths = configured_study()
            if paths is None:
                paths = find_study(folder)
        except OSError:
            paths = None
        except ValueError as exc:
            tab.error('Could not load preview sample: ' + str(exc),log=LOAD_LOG)
            return
        if paths is None:
            LOAD_LOG.log(NOTE,'No preview sample found\n%s',folder)
            tab.status.setText(f'No preview sample found in {folder}. Load the inputs manually.')
            return
        try:
            tab.load_study(paths)
        except Exception as exc:
            tab.error('Could not load preview sample: ' + str(exc),log=LOAD_LOG)

    def about(self):
        self.show_info(AboutDialog(self,APP_NAME,APP_VERSION,LOG_FILE,[f'Developed by {APP_AUTHOR}']))

    def closeEvent(self,event):
        if any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            show_message(self,'info','Please Wait','Image Processing Is Still Running',
                         'Close the app once it finishes, so its work is not lost.')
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
