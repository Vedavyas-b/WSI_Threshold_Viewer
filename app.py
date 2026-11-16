"""WSI Anomaly Heatmap Visualizer: the main window, toolbar, shortcuts and startup.

Tabs, the slide view, widgets, dialogs and data handling live in src/; the
reconstruction engine is engine.py.
"""
import argparse
import logging
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# App modules live in src/ and are imported by name, as in the packaged build.
sys.path.insert(0, str(ROOT/'src'))

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from app_logging import NOTE, setup_logging
from file_tasks import Job
from heatmap_export import settings_row, unique_path, write_settings_csv
from native_controls import CopyNotice, ToolbarMenu
from native_dialogs import (AboutDialog, ErrorDialog, KeyboardHelpDialog, NameDialog, ask,
                            show_closing_on_outside_click, show_message)
from preview_defaults import configured_study, find_study, local_setting
from single_instance import SingleInstance, channel_name, send_to_running
from ui_theme import STYLE, use_button_pointer
from view_file import (EXTENSION, FILE_KEYS, FORMAT, SCHEMA_VERSION, SIDES, analysis_settings, check,
                       clean_name, described, file_entry, filename_part, locate_inputs, read_view, suggested_name,
                       utc_now, write_view)
from wsi_data import BASE_FILTER, MASK_FILTER, INPUT_NAMES, input_slide_id, slide_name
from wsi_tab import WsiTab, WsiTabBar, app_settings

LOG = logging.getLogger('app')
LOAD_LOG = logging.getLogger('app.load')
EXPORT_LOG = logging.getLogger('app.export')
IMPORT_LOG = logging.getLogger('app.import')
LOG_FILE = None   # Set at startup; shown in About.

APP_NAME = 'WSI Anomaly Heatmap Visualizer'
APP_VERSION = '1.4.0-dev.1'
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


def last_view_folder():
    """The folder of the last exported or opened view, or the user's Documents folder."""
    folder = app_settings().value('views/folder','')
    if folder and Path(folder).is_dir():
        return folder
    return C.QStandardPaths.writableLocation(C.QStandardPaths.DocumentsLocation) or str(Path.home())


def remember_view_folder(folder):
    app_settings().setValue('views/folder',str(folder))


def view_files(paths):
    """The .wsiview (and .json) files among paths."""
    return [str(path) for path in paths if str(path).lower().endswith((EXTENSION,'.json'))]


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
        shortcuts = {'Open View…':'Ctrl+O','Save Visualization PNG':'Ctrl+S','Keyboard Help':'F1'}
        actions = {}
        for title,callback in [('New WSI Tab',self.add),('Open View…',self.open_view_dialog),
                               ('Export',None),('Save Visualization PNG',self.save_visualization),
                               ('Keyboard Help',self.help),('About',self.about)]:
            if callback is None:
                self.add_export_menu(bar)
                continue
            action = bar.addAction(title)
            action.triggered.connect(callback)
            if title in shortcuts:
                action.setShortcut(G.QKeySequence(shortcuts[title]))
                action.setAutoRepeat(False)
            actions[title] = action
        self.save_action = actions['Save Visualization PNG']
        self.open_view_action = actions['Open View…']
        self.open_view_action.setToolTip('Open a shared .wsiview file (Ctrl+O)')
        self.tabs.currentChanged.connect(self.update_actions)
        # Opening views: one job at a time; files that arrive meanwhile wait their turn.
        self.view_job = None
        self.view_queue = []
        self.setAcceptDrops(True)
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
            ('Ctrl+B',self.toggle_sidebar,False),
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

    def add_export_menu(self,bar):
        """Export ▾: this tab as a shared view, or every tab's settings as one CSV."""
        button = W.QToolButton()
        button.setObjectName('exportButton')
        menu = ToolbarMenu(button,self)
        menu.setObjectName('exportMenu')
        # Draw only the styled rounded card: no square window corners or system shadow.
        menu.setWindowFlags(menu.windowFlags() | C.Qt.FramelessWindowHint | C.Qt.NoDropShadowWindowHint)
        menu.setAttribute(C.Qt.WA_TranslucentBackground)
        menu.setToolTipsVisible(True)
        self.export_view_action = menu.addAction('This View…')
        self.export_view_action.setShortcut(G.QKeySequence('Ctrl+E'))
        self.export_view_action.triggered.connect(self.export_view)
        self.export_action = menu.addAction('All Tabs as CSV…')
        self.export_action.triggered.connect(self.export)
        for action in (self.export_view_action,self.export_action):
            action.setAutoRepeat(False)
            self.addAction(action)   # so Ctrl+E works while the menu is closed
        menu.aboutToShow.connect(self.update_actions)
        button.setText('Export ▾')
        button.setToolTip('Export this view as a .wsiview file, or the settings of every tab as a CSV')
        button.setMenu(menu)
        button.setPopupMode(W.QToolButton.InstantPopup)
        # Keep toolbar spacing outside the button, so its popup aligns with the
        # visible border rather than the stylesheet's left margin.
        holder = W.QWidget()
        holder_layout = W.QHBoxLayout(holder)
        holder_layout.setContentsMargins(8,0,0,0)
        holder_layout.setSpacing(0)
        holder_layout.addWidget(button)
        bar.addWidget(holder)
        self.export_button = button

    def add(self):
        tab = WsiTab(self)
        index = self.tabs.addTab(tab,'New WSI')
        self.tabs.tabBar().add_buttons(index,tab)
        self.tabs.setCurrentIndex(index)
        # Start on the image so letter shortcuts work and no button looks selected.
        tab.view.setFocus(C.Qt.OtherFocusReason)
        return tab

    def duplicate_tab(self,index):
        """Copy the chosen tab beside itself without reopening or rebuilding its inputs."""
        source = self.tabs.widget(index)
        if source is None or source.busy or source.importing or source.sidebar_transition:
            return None
        tab = WsiTab(self)
        position = self.tabs.insertTab(index+1,tab,'New WSI')
        self.tabs.tabBar().add_buttons(position,tab)
        tab.copy_from(source)
        self.tabs.setCurrentWidget(tab)
        tab.active_view.setFocus(C.Qt.OtherFocusReason)
        return tab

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
        tabs = [self.tabs.widget(i) for i in range(self.tabs.count())]
        tabs = [tab for tab in tabs if tab is not keep and not tab.busy
                and tab is not getattr(self,'exporting_tab',None)]
        self.confirm_tabs_close(tabs,lambda:self.remove_tabs(tabs))

    def close_tab(self,index):
        tab = self.tabs.widget(index)
        if tab is None or tab.busy or tab is getattr(self,'exporting_tab',None):
            return
        self.confirm_tabs_close([tab],lambda:self.remove_tabs([tab]))

    def remove_tabs(self,tabs):
        for tab in tabs:
            index = self.tabs.indexOf(tab)
            if index >= 0 and not tab.busy:
                tab.timer.stop()
                self.tabs.removeTab(index)
                tab.deleteLater()
        self.update_actions()

    def confirm_tabs_close(self,tabs,confirmed,approved=None):
        """Only imported views with unexported edits ask before being closed."""
        approved = {} if approved is None else approved
        for tab in tabs:
            if self.tabs.indexOf(tab) < 0:
                continue
            tab.note_change()
            if tab.import_changed and approved.get(tab) != tab.editable_state():
                break
        else:
            confirmed()
            return
        self.tabs.setCurrentWidget(tab)
        choice = ask(self,'warning','Modified View','Export Changes Before Closing?',
                     'Changes to this imported view have not been exported. '
                     'Export an updated copy under your name, or discard the changes.',
                     ('Export Updated View…','Discard Changes','Cancel'),tab.wsi_name(),'VIEW')
        if choice == 'Discard Changes':
            approved[tab] = tab.editable_state()
            self.confirm_tabs_close(tabs,confirmed,approved)
        elif choice == 'Export Updated View…':
            # Failure or cancellation never calls the continuation: tabs stay open.
            self.export_tab_view(tab,lambda:self.confirm_tabs_close(tabs,confirmed,approved))

    def discard_tab(self,tab):
        """Remove a tab whose shared view could not be opened."""
        index = self.tabs.indexOf(tab)
        if index >= 0:
            tab.busy = False
            self.remove_tabs([tab])

    def update_actions(self,*args):
        """Enable Save and the exports only when they can be used, saying why otherwise."""
        if not hasattr(self,'export_button'):
            return
        tab = self.tabs.currentWidget()
        self.save_action.setEnabled(tab is not None and tab.has_heatmap())
        table = any(self.tabs.widget(i).has_heatmap() for i in range(self.tabs.count()))
        self.export_action.setEnabled(table)
        self.export_action.setToolTip('' if table else 'Build a heatmap in at least one tab first.')
        # Whether the view is complete is checked on export, after typed values are applied.
        view = tab is not None and tab.base is not None and not tab.importing
        self.export_view_action.setEnabled(view)
        self.export_view_action.setToolTip('' if view else 'Load a WSI in this tab first.')
        self.export_button.setEnabled(table or view)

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

    def toggle_sidebar(self):
        tab = self.tabs.currentWidget()
        if tab is not None:
            tab.focus_image()
            tab.sidebar_drawer.toggle()

    def save_visualization(self):
        tab = self.tabs.currentWidget()
        if tab is not None:
            tab.save()

    def export(self):
        # Only WSIs with a heatmap have settings worth exporting.
        tabs = [self.tabs.widget(index) for index in range(self.tabs.count())]
        tabs = [tab for tab in tabs if tab.has_heatmap()]
        if not any(tab.heatmap_settings() for tab in tabs):
            return
        user = self.require_name()
        if not user:
            return
        stamp = utc_now()
        # One row per image with a heatmap (the right one may be another WSI), with the
        # settings that heatmap was rendered with, even if newer ones are still rendering,
        # and its results at those settings.
        rows = [settings_row(paths,name,lower,upper,opacity,
                             tab.anomaly_percentage(lower,upper,slide) if slide.distances is not None else None,
                             slide.nonoverlapping_patches,user,stamp)
                for tab in tabs for name,paths,lower,upper,opacity,slide in tab.heatmap_settings()]
        updating = any(not tab.heatmap_up_to_date() for tab in tabs)
        suggested = f'WSI_Results_{filename_part(user)}_{datetime.now():%Y-%m-%d}.csv'
        path,_ = W.QFileDialog.getSaveFileName(self,'Export All Tabs as CSV',suggested,'CSV (*.csv)')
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

    # ----- your name

    def user_name(self):
        return clean_name(app_settings().value('user/name','') or '')

    def edit_name(self):
        """Ask for the name recorded in exports; returns the saved name, or '' when skipped."""
        dialog = NameDialog(self,self.user_name())
        dialog.exec()
        name = dialog.name() if dialog.choice == 'Save' else ''
        dialog.deleteLater()
        if name:
            app_settings().setValue('user/name',name)
            LOG.info('Name for exports saved')
        return name

    def require_name(self):
        """Ask at the first export only; reuse the name on later exports."""
        return self.user_name() or self.edit_name()

    # ----- shared views

    def run_view_job(self,function,callback,failure,log):
        """Run a view file job in the background; failure starts its error message."""
        def failed(message,details):
            self.view_job = None
            self.exporting_tab = None
            log.error(failure + '\n' + message + ('\n' + details.rstrip() if details else ''))
            dialog = ErrorDialog(self,failure + ' ' + message)
            dialog.exec()
            dialog.deleteLater()
            self.open_next_view()
        def done(result):
            self.view_job = None
            callback(result)
        self.view_job = Job(function)
        self.view_job.signals.done.connect(done)
        self.view_job.signals.error.connect(failed)
        C.QThreadPool.globalInstance().start(self.view_job)

    def export_view(self):
        """Export ▾ This View…: save the current tab as a .wsiview file."""
        tab = self.tabs.currentWidget()
        if tab is None or self.view_job is not None or not self.export_view_action.isEnabled():
            return
        self.export_tab_view(tab)

    def export_tab_view(self,tab,on_success=None):
        if self.view_job is not None:
            return
        try:
            state = tab.view_state()
        except ValueError as exc:
            show_message(self,'info','Export This View','This View Is Not Ready to Export',str(exc))
            tab.focus_image()
            return
        exported_state = tab.editable_state()
        user = self.require_name()
        if not user:
            return
        names = []
        for pane in state['panes']:
            name = slide_name(pane['paths']['base'])
            if name not in names:
                names.append(name)
        suggested = unique_path(Path(last_view_folder())/suggested_name(names,user,datetime.now().strftime('%Y-%m-%d')))
        path,_ = W.QFileDialog.getSaveFileName(self,'Export This View',str(suggested),f'WSI views (*{EXTENSION})',
                                               options=W.QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        chosen = Path(path if path.lower().endswith(EXTENSION) else path + EXTENSION)
        # An existing file is never replaced: the new one becomes name_1, name_2, ...
        target = unique_path(chosen)
        def write():
            # Locating each file on its share and reading its size may wait on the network.
            panes = [{'side':pane['side'],
                      'files':{name:file_entry(pane['paths'][key]) for key,name in FILE_KEYS.items()},
                      'thresholds':pane['thresholds'],'view':pane['view'],'results':pane['results']}
                     for pane in state['panes']]
            data = {'format':FORMAT,'schema_version':SCHEMA_VERSION,'app_version':APP_VERSION,
                    'exported_by':user,'exported_at':utc_now(),'mode':state['mode'],
                    'active_pane':state['active_pane'],'analysis':analysis_settings(),
                    'display':state['display']}
            if 'comparison' in state:
                data['comparison'] = state['comparison']
            data['panes'] = panes
            check(data)
            write_view(target,data)
            return [described(entry) for pane in panes for entry in pane['files'].values() if not entry['share']]
        def done(local):
            self.exporting_tab = None
            if self.tabs.indexOf(tab) >= 0:
                tab.mark_view_exported(exported_state)
            self.view_exported(target,chosen,names,local)
            if on_success is not None:
                on_success()
        self.exporting_tab = tab
        self.run_view_job(write,done,
                          'Could not export the view.',EXPORT_LOG)

    def view_exported(self,target,chosen,names,local):
        self.open_next_view()
        remember_view_folder(target.parent)
        EXPORT_LOG.info('Exported view of %s\n%s',' vs '.join(names),target)
        notice = 'View exported' + (f' as {target.name}' if target != chosen else '')
        self.copy_notice.notify(notice,4000)
        if local:
            EXPORT_LOG.log(NOTE,'The view refers to files on this computer only\n%s','\n'.join(local))
            show_message(self,'warning','Export This View','Some Files Are Only on This Computer',
                         'The view was saved, but these files are not on a network share, so others '
                         'cannot open them. Move them to the shared drive and export again to share it.',
                         '\n'.join(local))

    def open_view_dialog(self):
        path,_ = W.QFileDialog.getOpenFileName(self,'Open View',last_view_folder(),
                                               f'WSI views (*{EXTENSION} *.json)')
        if path:
            self.open_view(path)

    def open_views(self,paths):
        for path in paths:
            self.open_view(path)

    def open_view(self,path):
        """Read and check a view file, find its inputs, then ask before opening it."""
        if self.view_job is not None or getattr(self,'previewing',False):
            self.view_queue.append(path)
            return
        IMPORT_LOG.info('Reading view\n%s',path)
        def read():
            data = read_view(path)
            located,missing,changed = locate_inputs(data)
            return data,located,missing,changed
        self.copy_notice.notify('Reading the view…')
        self.run_view_job(read,lambda result:self.preview_view(path,*result),'Could not open the view.',IMPORT_LOG)

    def open_next_view(self):
        if self.view_queue and self.view_job is None:
            C.QTimer.singleShot(0,self,lambda:self.open_view(self.view_queue.pop(0)) if self.view_queue else None)

    def view_summary(self,data):
        """Who shared the view, and each image's WSI, thresholds and shared result."""
        when = data.get('exported_at') or ''
        try:
            day = datetime.fromisoformat(when.replace('Z','+00:00')).astimezone().strftime('%d %b %Y, %H:%M').lstrip('0')
        except ValueError:
            day = 'an unknown date'
        lines = [f'Shared by {data["exported_by"]} on {day}']
        if data.get('app_version'):
            lines.append(f'Saved with version {data["app_version"]}')
        compare = data['mode'] == 'compare'
        for pane in data['panes']:
            entry = pane['files']['base']
            name = slide_name(described(entry).replace('\\','/').rsplit('/',1)[-1])
            thresholds,results = pane['thresholds'],pane.get('results') or {}
            line = f'LT {thresholds["lower"]:g} · UT {thresholds["upper"]:g}'
            if isinstance(results.get('anomaly_percent'),(int,float)):
                line += f' · anomaly {results["anomaly_percent"]:.2f}%'
            lines.append('')
            lines.append(f'{pane["side"].capitalize()}: {name}' if compare else name)
            lines.append(line)
        return '\n'.join(lines)

    def preview_view(self,path,data,located,missing,changed):
        """Preview a shared view, then open it without replacing loaded inputs."""
        self.previewing = True
        try:
            summary = self.view_summary(data)
            if missing:
                where = [f'{INPUT_NAMES[key]} ({side}): {described(entry)}' for side,key,entry in missing]
                IMPORT_LOG.log(NOTE,'View files not found\n%s','\n'.join(where))
                choice = ask(self,'warning','Open View','Some Files Were Not Found',
                             'Check that the network drive with these files is connected, then Retry, '
                             'or Locate each file.',('Retry','Locate…','Cancel'),
                             summary + '\n\nNOT FOUND\n' + '\n'.join(where),'VIEW')
            else:
                choice = ask(self,'info','Open View','Open This Shared View?',
                             'It uses the current tab if empty, otherwise a new tab. '
                             'The heatmaps are rebuilt from the shared files.',
                             ('Open','Cancel'),summary,'VIEW')
        finally:
            self.previewing = False
        if choice == 'Retry':
            self.open_view(path)
            return
        if choice == 'Locate…':
            self.locate_missing(path,data,located,missing,changed)
            return
        if choice == 'Open':
            remember_view_folder(Path(path).parent)
            tab = self.tabs.currentWidget()
            if tab is None or not tab.can_import_in_place():
                tab = self.add()
            warnings = [f'Changed since it was shared: {changed_path}' for changed_path in changed]
            tab.start_import(data,located,path,warnings)
        self.open_next_view()

    def locate_missing(self,path,data,located,missing,changed):
        """Let the user pick each missing file; it must have the same WSI name."""
        for side,key,entry in missing:
            name = described(entry).replace('\\','/').rsplit('/',1)[-1]
            pattern = 'CSV (*.csv)' if key == 'csv' else BASE_FILTER if key == 'base' else MASK_FILTER
            chosen,_ = W.QFileDialog.getOpenFileName(self,f'Locate the {INPUT_NAMES[key].lower()} ({side}): {name}',
                                                     '',pattern)
            if not chosen:
                break
            if input_slide_id(chosen,key) != input_slide_id(name,key):
                show_message(self,'warning','Locate File','This File Is From Another WSI',
                             f'Choose {name}, or a file with the same WSI name.',chosen)
                continue
            located[SIDES.index(side)][key] = chosen
        missing = [item for item in missing if located[SIDES.index(item[0])][item[1]] is None]
        self.preview_view(path,data,located,missing,changed)

    def view_opened(self,tab,warnings):
        if warnings:
            show_message(self,'warning','Open View','The View Opened With Differences',
                         'Some files or results differ from when the view was shared.','\n'.join(warnings))
        else:
            self.copy_notice.notify('Shared view opened')

    def receive_files(self,paths):
        """Files handed over by another launch (a double-clicked .wsiview): open them here."""
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()
        self.open_views(view_files(paths))

    def dragEnterEvent(self,event):
        if view_files(url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile()):
            event.acceptProposedAction()

    def dropEvent(self,event):
        paths = view_files(url.toLocalFile() for url in event.mimeData().urls() if url.isLocalFile())
        if paths:
            event.acceptProposedAction()
            self.open_views(paths)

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
        if self.view_job is not None or any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            show_message(self,'info','Please Wait','Image Processing Is Still Running',
                         'Refresh the preview once it finishes, so its work is not lost.')
            return
        tabs = [self.tabs.widget(i) for i in range(self.tabs.count())]
        self.confirm_tabs_close(tabs,self.restart_preview)

    def restart_preview(self):
        source = Path(__file__).resolve()
        geometry = bytes(self.saveGeometry().toBase64()).decode('ascii')
        started,_ = C.QProcess.startDetached(sys.executable,[str(source),'--preview-geometry',geometry],str(source.parent))
        if started:
            LOG.info('Restarting for Refresh Preview')
            self.close_confirmed = True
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
        self.show_info(AboutDialog(self,APP_NAME,APP_VERSION,LOG_FILE,[f'Developed by {APP_AUTHOR}'],
                                   edit_name=self.edit_name))

    def closeEvent(self,event):
        if self.view_job is not None or any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            self.close_confirmed = False
            show_message(self,'info','Please Wait','Processing Is Still Running',
                         'Close the app once it finishes, so its work is not lost.')
            event.ignore()
            return
        if getattr(self,'close_confirmed',False):
            self.close_confirmed = False
            LOG.info('Closed')
            event.accept()
            return
        tabs = [self.tabs.widget(i) for i in range(self.tabs.count())]
        for tab in tabs:
            tab.note_change()
        if any(tab.import_changed for tab in tabs):
            event.ignore()
            def confirmed():
                self.close_confirmed = True
                # QWidget ignores recursive close() calls from its own close
                # event; retry after this ignored event has returned.
                C.QTimer.singleShot(0,self,self.close)
            self.confirm_tabs_close(tabs,confirmed)
        else:
            LOG.info('Closed')
            event.accept()


if __name__=='__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--preview-geometry')
    preview_options,qt_args = parser.parse_known_args(sys.argv[1:])
    # A double-clicked .wsiview arrives as an argument.
    files = [str(Path(arg).resolve()) for arg in view_files(qt_args)]
    qt_args = [arg for arg in qt_args if arg not in view_files(qt_args)]
    app=W.QApplication([sys.argv[0],*qt_args])
    # One window per user: a later launch hands its files to the running app and exits.
    # Refresh Preview starts the new window while the old one is closing, so it never hands over.
    channel = channel_name('WSIAnomalyHeatmapVisualizer' + ('-dev' if IS_DEV_BUILD else ''))
    if not preview_options.preview_geometry and send_to_running(channel,files):
        sys.exit(0)
    # Source runs log to a separate -dev file and to the console.
    LOG_FILE = setup_logging(f'{APP_NAME} {APP_VERSION}',development=not getattr(sys,'frozen',False))
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(G.QIcon(str(resource_path('assets/app_icon.png'))))
    app.setStyle('Fusion')
    window=Window()
    instance = SingleInstance(channel,window)
    if not instance.listen():
        LOG.log(NOTE,'Another window is still closing; files opened meanwhile start a new window')
    instance.files_received.connect(window.receive_files)
    show_preview_window(window,preview_options.preview_geometry)
    if files:
        C.QTimer.singleShot(0,lambda:window.open_views(files))
    elif is_dev_preview():
        C.QTimer.singleShot(0,window.load_preview_sample)
    sys.exit(app.exec())
