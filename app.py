"""WSI Anomaly Heatmap Visualizer: the main window, toolbar, shortcuts and startup.

Tabs, the slide view, widgets, dialogs and data handling live in src/; the
reconstruction engine is engine.py.
"""
import argparse
import logging
import os
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
# App modules live in src/ and are imported by name, as in the packaged build.
sys.path.insert(0, str(ROOT/'src'))

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from app_logging import NOTE, setup_logging
from file_tasks import Job
from collection_controller import CollectionController as LibraryController
from collection_controls import CollectionControls, CollectionLabel
from run_names_dialog import edit_run_names as open_run_names
from companion_window import CompanionWindow, follow_minimize, second_screen
from slide_picker import PaneSlideCard
from library_search import SearchBox
from slide_library import path_identity
from heatmap_export import settings_row, unique_path, write_settings_csv
from native_controls import CopyNotice, DropdownToolButton, MoonToggle, ToolbarMenu, TabAddButton
from native_dialogs import (AboutDialog, ErrorDialog, KeyboardHelpDialog, NameDialog, ask,
                            show_closing_on_outside_click, show_message)
from preview_defaults import configured_study, find_study, local_setting
from single_instance import SingleInstance, channel_name, send_to_running
from title_bar import PaintedTitleBar
from share_paths import shown_path
from ui_theme import apply_theme, is_dark, stylesheet, use_button_pointer
from analysis_settings import DEFAULT as DEFAULT_ANALYSIS, describe as describe_analysis
from view_file import (EXTENSION, FILE_KEYS, FORMAT, SCHEMA_VERSION, SIDES, analysis_settings, check,
                       clean_name, describe_changes, described, file_entry, filename_part, history_lines,
                       history_of, locate_inputs, next_history, pane_analysis, read_view, suggested_name,
                       utc_now, write_view, export_view as write_shared_view)
from wsi_data import BASE_FILTER, MASK_FILTER, INPUT_NAMES, input_slide_id, slide_name
from wsi_tab import SIDEBAR_WIDTH, WsiTab, WsiTabBar, app_settings

LOG = logging.getLogger('app')
LOAD_LOG = logging.getLogger('app.load')
EXPORT_LOG = logging.getLogger('app.export')
IMPORT_LOG = logging.getLogger('app.import')
LOG_FILE = None   # Set at startup; shown in About.

APP_NAME = 'WSI Anomaly Heatmap Visualizer'
APP_VERSION = '1.7.0'
APP_AUTHOR = 'Vedavyas'
# Development versions log separately and offer the preview tools.
IS_DEV_BUILD = '-dev' in APP_VERSION
DEFAULT_WINDOW_SIZE = (1400,940)
# The open windows, the one used last at the end. Each has its own collection.
WINDOWS = []


def target_window():
    """The window to open files handed over by another launch in: the one used last."""
    shown = [window for window in WINDOWS if window.isVisible()]
    return (shown or WINDOWS)[-1] if WINDOWS else None


def is_dev_preview():
    """Enable preview tools for dev source or an explicit source preview launch."""
    return (IS_DEV_BUILD or '--preview' in sys.argv) and not getattr(sys,'frozen',False)


def resource_path(relative_path):
    """Resolve bundled assets in both source previews and PyInstaller builds."""
    root = Path(getattr(sys,'_MEIPASS',ROOT))
    return root/relative_path


def set_dark_mode(dark):
    """Light or dark mode for the whole app, from any window's moon button: every window
    fades to it, the buttons follow (MoonToggle.refresh_theme), and it is remembered."""
    if dark == is_dark():
        return
    apply_theme(W.QApplication.instance(),dark,animated=True)
    app_settings().setValue('display/theme','dark' if dark else 'light')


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
    restored = False
    if geometry and is_dev_preview():
        restored = window.restoreGeometry(C.QByteArray.fromBase64(geometry.encode('ascii')))
        if not restored:
            LOG.warning('Could not restore the window size and position after Refresh Preview; using the default size')
    if not restored or window.isMaximized():
        window.showMaximized()
    else:
        window.show()


class Window(PaintedTitleBar,W.QMainWindow):
    def __init__(self):
        super().__init__()
        WINDOWS.append(self)
        self.destroyed.connect(lambda *args,window=self:WINDOWS.remove(window) if window in WINDOWS else None)
        self.analysis_pool = C.QThreadPool(self)
        self.analysis_pool.setMaxThreadCount(1)
        self.library = LibraryController(self)
        self.last_search_defaults = {}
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
        self.setProperty('themedStyle',True)   # ui_theme.apply_theme restyles it
        self.setStyleSheet(stylesheet())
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
        # Compare across two monitors: the monitors badge beside Compare shows the
        # current compare tab's right image in a window of its own (CompanionWindow),
        # created when first needed. It opens only when the badge is clicked.
        self.companion = None
        # The magnification and stride of every slide here whose mapping run has no
        # usable config_knn.json (session only); chosen: set in a tab since it opened.
        self.run_settings = DEFAULT_ANALYSIS
        self.run_settings_chosen = False
        self.tabs.currentChanged.connect(self.companion_follow_tab)
        application = G.QGuiApplication.instance()
        application.screenAdded.connect(self.screens_changed)
        application.screenRemoved.connect(self.screens_changed)
        bar = self.addToolBar('Tools')
        bar.setMovable(False)
        brand = W.QLabel(APP_NAME)
        brand.setObjectName('brand')
        bar.addWidget(brand)
        # The window's slide collection fills the space up to Menu (only shown, not
        # clickable). The version is in About.
        self.collection_label = CollectionLabel(self.library)
        bar.addWidget(self.collection_label)
        self.library.changed.connect(self.update_window_title)
        self.library.hints_changed.connect(self.update_window_title)
        self.update_window_title()
        commands = W.QWidget()
        commands.setSizePolicy(W.QSizePolicy.Preferred,W.QSizePolicy.Fixed)
        command_layout = W.QHBoxLayout(commands)
        command_layout.setContentsMargins(0,0,0,0)
        command_layout.setSpacing(10)
        self.slide_search = SearchBox()
        self.slide_search.setSizePolicy(W.QSizePolicy.Preferred,W.QSizePolicy.Fixed)
        self.slide_search.setFixedHeight(40)
        self.add_main_menus(command_layout)
        command_layout.addWidget(self.slide_search)
        bar.addWidget(commands)
        self.tabs.currentChanged.connect(self.update_actions)
        self.view_job = None
        self.view_queue = []
        self.setAcceptDrops(True)
        self.slide_search.chosen.connect(self.open_library_slide)
        self.slide_search.focus_released.connect(self.return_focus_to_image)
        self.library.changed.connect(self.library_changed)
        plus_holder = W.QWidget()
        # Reserve overflow space, but position the actual button after the tabs.
        plus_holder.setFixedSize(38,32)
        self.new_tab_button = TabAddButton(self.tabs)
        self.new_tab_button.setObjectName('newTabButton')
        self.new_tab_button.setFixedSize(32,32)
        self.new_tab_button.setToolTip('New WSI Tab (Ctrl+T)')
        self.new_tab_button.setAccessibleName('New WSI Tab')
        self.new_tab_button.clicked.connect(self.add)
        self.tabs.setCornerWidget(plus_holder,C.Qt.TopRightCorner)
        self.tabs.currentChanged.connect(self.position_new_tab_button)
        self.copy_notice = CopyNotice(self)
        self.add_shortcuts()
        self.add()

    def add_shortcuts(self,target=None):
        """Qt matches these keys itself and calls Python only when one is pressed.
        Text and number fields keep letter keys, so typing never triggers them.
        target: the window they work in, this one by default; the second-monitor
        window gets the same ones, acting on the current tab."""
        # In the second window, Ctrl+Tab steps through its own tabs (the Dual tabs),
        # picking each in this window too; here it steps through every tab.
        cycle = self.cycle_tabs if target is None or target is self else self.cycle_dual_tabs
        bindings = [
            ('Ctrl+F',self.focus_slide_search,False),
            ('Ctrl+B',self.toggle_sidebar,False),
            ('Ctrl+W',lambda:self.close_tab(self.tabs.currentIndex()),True),
            ('Ctrl+Tab',lambda:cycle(1),True),
            ('Ctrl+Shift+Tab',lambda:cycle(-1),True),
            ('H',self.toggle_overlay,True),
            ('C',self.toggle_compare,False),
            ('F',self.fit_current,True),
        ]
        for keys,callback,repeat in bindings:
            shortcut = G.QShortcut(G.QKeySequence(keys),target or self)
            shortcut.setAutoRepeat(repeat)
            shortcut.activated.connect(callback)

    def styled_menu(self,button=None,parent=None):
        menu = ToolbarMenu(button,parent or self)
        menu.setWindowFlags(menu.windowFlags() | C.Qt.FramelessWindowHint | C.Qt.NoDropShadowWindowHint)
        menu.setAttribute(C.Qt.WA_TranslucentBackground)
        menu.setToolTipsVisible(True)
        return menu

    def menu_action(self,menu,title,callback,shortcut=None):
        action = menu.addAction(title)
        action.triggered.connect(callback)
        action.setAutoRepeat(False)
        if shortcut:
            action.setShortcut(G.QKeySequence(shortcut))
            self.addAction(action)  # shortcuts also work while the menu is closed
        return action

    def add_main_menus(self,bar):
        self.menu_button = DropdownToolButton('Menu')   # its ▾ turns while the menu is open
        self.menu_button.setObjectName('mainMenuButton')
        self.menu_button.setFixedHeight(40)
        self.main_menu = self.styled_menu(self.menu_button)
        self.main_menu.setObjectName('mainMenu')
        self.new_tab_action = self.menu_action(self.main_menu,'New WSI Tab',self.add,'Ctrl+T')
        self.open_view_action = self.menu_action(self.main_menu,'Open Saved View…',self.open_view_dialog,'Ctrl+O')
        self.new_window_action = self.menu_action(self.main_menu,'New Window',self.new_window,'Ctrl+Shift+N')
        self.main_menu.addSeparator()
        self.run_names_action = self.menu_action(self.main_menu,'Run Folder Names…',self.edit_run_names)
        self.run_names_action.setToolTip('The names a run folder\'s settings file, heatmap folder and '
                                         'mapping folder are found by')
        self.main_menu.addSeparator()
        self.export_menu = self.styled_menu(parent=self.main_menu)
        self.export_menu.setObjectName('exportMenu')
        self.export_menu.setTitle('Export')
        self.export_view_action = self.menu_action(self.export_menu,'This View…',self.export_view,'Ctrl+E')
        self.export_action = self.menu_action(self.export_menu,'All Tabs as CSV…',self.export)
        self.main_menu.addMenu(self.export_menu)
        self.save_action = self.menu_action(self.main_menu,'Save Visualization PNG…',self.save_visualization,'Ctrl+S')
        self.save_full_action = self.menu_action(self.main_menu,'Save Full-Resolution PNG…',
                                                 self.save_full_resolution,'Ctrl+Shift+S')
        self.copy_view_action = self.menu_action(self.main_menu,'Copy View',self.copy_view,'Ctrl+Shift+C')
        if is_dev_preview():
            self.main_menu.addSeparator()
            self.menu_action(self.main_menu,'Refresh Preview',self.refresh_preview,'R')
        self.main_menu.aboutToShow.connect(self.update_actions)
        self.export_menu.aboutToShow.connect(self.update_actions)
        self.menu_button.setMenu(self.main_menu)
        self.menu_button.setPopupMode(W.QToolButton.InstantPopup)
        bar.addWidget(self.menu_button)
        self.help_button = DropdownToolButton('Help')   # its ▾ turns while the menu is open
        self.help_button.setObjectName('helpMenuButton')
        self.help_button.setFixedHeight(40)
        self.help_menu = self.styled_menu(self.help_button)
        self.help_menu.setObjectName('helpMenu')
        self.menu_action(self.help_menu,'Keyboard Help',self.help,'F1')
        self.menu_action(self.help_menu,'About',self.about)
        self.help_button.setMenu(self.help_menu)
        self.help_button.setPopupMode(W.QToolButton.InstantPopup)
        bar.addWidget(self.help_button)
        # Dark mode changes the whole app, so its button sits with Menu and Help.
        self.theme_button = MoonToggle(40)
        self.theme_button.toggled.connect(set_dark_mode)
        bar.addWidget(self.theme_button)

    def add(self):
        tab = WsiTab(self)
        index = self.tabs.addTab(tab,'New WSI')
        self.tabs.tabBar().add_buttons(index,tab)
        self.tabs.setCurrentIndex(index)
        # Start on the image so letter shortcuts work and no button looks selected.
        tab.view.setFocus(C.Qt.OtherFocusReason)
        return tab

    def focus_slide_search(self):
        self.activateWindow()   # from the second-monitor window too: the search is here
        if self.slide_search.isEnabled():
            self.slide_search.setFocus(C.Qt.ShortcutFocusReason)
            self.slide_search.selectAll()
        else:
            self.copy_notice.notify('Select a run folder, then click Load Collection.')

    def library_changed(self):
        self.slide_search.set_snapshot(self.library.snapshot,self.library.loading and not self.library.has_collection)

    def search_display_defaults(self):
        tab = self.tabs.currentWidget()
        if tab is not None:
            return dict(lower=None,upper=None,opacity=tab.opacity_fraction(),
                        overlay=tab.show_overlay.isChecked())
        return dict(self.last_search_defaults,lower=None,upper=None)

    def finish_library_search(self,revision):
        # Do not erase a newer search entered while this slide was loading.
        if revision is not None and self.slide_search.query_revision == revision:
            self.slide_search.clear()

    def open_library_slide(self,record,defaults=None):
        if self.library.loading and not self.library.has_collection:
            return
        if not self.library.snapshot.search_ready:
            self.copy_notice.notify('Select a run folder, then click Load Collection.')
            return
        # Resolve identity in the current index, not a stale popup's mapping.
        record = self.library.snapshot.resolve('',record.identity)
        if record is None:
            return
        defaults = self.search_display_defaults() if defaults is None else dict(defaults)
        if not record.open_ready:
            self.copy_notice.notify(f'{record.name}: {record.collection_status}. Check the collection folders and reload.',6000)
            return
        query_revision = self.slide_search.query_revision
        key = (path_identity(record.path),path_identity(record.csv_path),path_identity(record.mask_path))
        tabs = [self.tabs.widget(i) for i in range(self.tabs.count())]
        current = self.tabs.currentWidget()
        if current in tabs:
            tabs.remove(current)
            tabs.insert(0,current)
        for tab in tabs:
            if tab.library_pending_key == key:
                tab.library_search_revision = query_revision
                if tab.library_request is not None:
                    tab.library_request = (*tab.library_request[:3],query_revision)
                self.tabs.setCurrentWidget(tab)
                return
            for pane,slide in tab.shown_slides():
                if (slide is not None and slide.complete()
                        and path_identity(slide.paths.get('base','')) == key[0]
                        and path_identity(slide.paths.get('csv','')) == key[1]
                        and path_identity(slide.paths.get('mask','')) == key[2]):
                    self.tabs.setCurrentWidget(tab)
                    tab.set_active_view(tab.view if pane == 0 else tab.view_b)
                    tab.focus_image()
                    if slide.distance is not None:
                        self.finish_library_search(query_revision)
                    return
        # A Compare tab whose left side is still empty: the slide opens there, in Compare.
        if (current is not None and current.comparing() and not current.pane_has_image(0)
                and not current.busy and not current.importing):
            if current.open_library_in_pane(0,record,
                                            finished=lambda:self.finish_library_search(query_revision)):
                return
        target = current if current is not None and current.can_import_in_place() else self.add()
        self.tabs.setCurrentWidget(target)
        target.start_library_load(record,defaults,key,query_revision)

    def duplicate_tab(self,index):
        """Copy the chosen tab beside itself without reopening or rebuilding its inputs."""
        source = self.tabs.widget(index)
        if source is None or source.sidebar_transition:
            return None   # the sidebar is sliding for a moment; nothing to explain
        if source.busy or source.importing:
            # Say why instead of doing nothing.
            self.copy_notice.notify('Wait for the shared view to open before duplicating the tab'
                                    if source.importing else
                                    'Wait for the slide to finish loading before duplicating the tab',4000)
            return None
        tab = WsiTab(self)
        position = self.tabs.insertTab(index+1,tab,'New WSI')
        self.tabs.tabBar().add_buttons(position,tab)
        tab.copy_from(source)
        self.tabs.setCurrentWidget(tab)
        tab.active_view.setFocus(C.Qt.OtherFocusReason)
        name = source.wsi_name()
        # As long as the Save Visualization notice.
        self.copy_notice.notify(f'Tab duplicated: {name}' if name else 'Tab duplicated',5000)
        return tab

    def update_window_title(self):
        """The collection's name first, so windows are told apart in the taskbar and Alt+Tab."""
        name = self.collection_label.title()
        self.setWindowTitle(f'{name} — {APP_NAME}' if name else APP_NAME)

    def new_window(self):
        """Another window with its own slide collection and tabs, beside this one."""
        window = Window()
        # Closing it frees it; the app ends when the last window closes.
        window.setAttribute(C.Qt.WA_DeleteOnClose)
        offset = C.QPoint(32,32)
        screen = self.screen().availableGeometry() if self.screen() else None
        position = self.pos()+offset
        if screen is not None and not screen.contains(C.QRect(position,window.size()).center()):
            position = screen.topLeft()+offset
        window.move(position)
        window.showMaximized()
        window.raise_()
        window.activateWindow()
        return window

    def changeEvent(self,event):
        super().changeEvent(event)
        follow_minimize(self,getattr(self,'companion',None),event)   # None while being built
        if event.type() == C.QEvent.ActivationChange and self.isActiveWindow():
            # Files opened from Explorer go to the window used last.
            if self in WINDOWS:
                WINDOWS.remove(self)
            WINDOWS.append(self)

    def empty_workspace(self):
        """Shown in the middle of the workspace when every tab is closed: ways to
        open a tab, and the window's slide collection, which has no sidebar here."""
        page = W.QWidget()
        # The page holds focus when it appears, so no button starts with a focus ring.
        page.setFocusPolicy(C.Qt.ClickFocus)
        self.empty_page = page
        layout = W.QVBoxLayout(page)
        layout.setContentsMargins(24,24,24,24)
        layout.setSpacing(0)
        layout.addStretch(1)
        # Reuse the Compare card's visual style, with room for collection controls.
        card = W.QFrame()
        card.setObjectName('paneSlideCard')
        card.setMaximumWidth(440)
        card.setMinimumWidth(280)
        card.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Minimum)
        card_layout = W.QVBoxLayout(card)
        card_layout.setContentsMargins(24,24,24,24)
        card_layout.setSizeConstraint(W.QLayout.SetMinimumSize)
        card_layout.setSpacing(0)
        title = W.QLabel('No WSI Tabs Open')
        title.setObjectName('paneCardTitle')
        title.setWordWrap(True)
        card_layout.addWidget(title)
        card_layout.addSpacing(8)
        self.empty_hint = W.QLabel()
        self.empty_hint.setObjectName('paneCardHint')
        self.empty_hint.setWordWrap(True)
        card_layout.addWidget(self.empty_hint)
        card_layout.addSpacing(20)
        # The same controls as the sidebar: one collection for the whole window.
        section = PaneSlideCard.section('Slide Collection · Shared across tabs')
        section.setWordWrap(True)
        card_layout.addWidget(section)
        card_layout.addSpacing(10)
        controls = CollectionControls(self.library)
        controls.setSizePolicy(W.QSizePolicy.Preferred,W.QSizePolicy.Minimum)
        controls.layout().setSizeConstraint(W.QLayout.SetMinimumSize)
        controls.layout().setSpacing(8)
        for button in (controls.run_button,controls.reload_button,
                       controls.missing_button,controls.clear_button):
            button.setMinimumHeight(36)
        card_layout.addWidget(controls)
        card_layout.addSpacing(20)
        divider = W.QFrame()
        divider.setObjectName('paneCardDivider')
        divider.setFixedHeight(1)
        card_layout.addWidget(divider)
        card_layout.addSpacing(16)
        buttons = W.QHBoxLayout()
        buttons.setContentsMargins(0,0,0,0)
        buttons.setSpacing(10)
        new_tab = W.QPushButton('New WSI Tab')
        new_tab.setObjectName('primary')
        new_tab.setToolTip('Open an empty tab (Ctrl+T)')
        new_tab.clicked.connect(self.add)
        open_view = W.QPushButton('Open Saved View…')
        open_view.setToolTip('Open a saved view in a new tab (Ctrl+O)')
        open_view.clicked.connect(self.open_view_dialog)
        for button in (new_tab,open_view):
            button.setMinimumHeight(36)
            button.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
            buttons.addWidget(button,1)
        card_layout.addLayout(buttons)
        # Equal stretches either side centre the card; its large stretch lets it
        # grow to its maximum width first.
        row = W.QHBoxLayout()
        row.setContentsMargins(0,0,0,0)
        row.addStretch(1)
        row.addWidget(card,1000)
        row.addStretch(1)
        layout.addLayout(row)
        layout.addStretch(1)
        self.library.changed.connect(self.update_empty_hint)
        self.update_empty_hint()
        return page

    def update_empty_hint(self):
        if self.library.snapshot.search_ready:   # a reload keeps the loaded collection searchable
            text = 'Use the search bar (Ctrl+F) to open a slide, or start a new tab.'
        else:
            text = 'Start a new tab, open a saved view, or set up a collection to search your slides.'
        self.empty_hint.setText(text)
        # Room for two lines whichever text shows, so the card keeps its size when the
        # collection loads (the loaded text is one line, the other two).
        self.empty_hint.ensurePolished()
        self.empty_hint.setAlignment(C.Qt.AlignLeft|C.Qt.AlignTop)
        self.empty_hint.setMinimumHeight(2*self.empty_hint.fontMetrics().lineSpacing()+2)

    def update_empty_state(self,*args):
        self.tab_stack.setCurrentIndex(0 if self.tabs.count() else 1)
        if not self.tabs.count():
            # Closing the last tab passes focus on as if by Tab, which rings the first
            # button. After Qt has moved it, take it back to the page.
            C.QTimer.singleShot(0,self,self.focus_empty_page)

    def focus_empty_page(self):
        if not self.tabs.count():
            self.empty_page.setFocus(C.Qt.OtherFocusReason)

    def position_new_tab_button(self,*args):
        if not hasattr(self,'new_tab_button'):
            return
        bar = self.tabs.tabBar()
        if not bar.count():
            self.new_tab_button.hide()
            return
        last = bar.tabRect(bar.count()-1)
        after_last = bar.mapTo(self.tabs,C.QPoint(last.right()+7,0)).x()
        limit = self.tabs.width()-self.new_tab_button.width()-3
        arrow = bar.findChild(W.QToolButton,'ScrollRightButton')
        if arrow is not None and arrow.isVisible():
            # The tabs scroll: the arrows end the strip, and + sits in its own space after them.
            after_last = bar.mapTo(self.tabs,C.QPoint(bar.width(),0)).x()+3
        center_y = bar.mapTo(self.tabs,C.QPoint(0,last.center().y())).y()
        self.new_tab_button.move(max(0,min(after_last,limit)),
                                 max(0,center_y-self.new_tab_button.height()//2))
        self.new_tab_button.show()
        self.new_tab_button.raise_()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'copy_notice'):
            self.copy_notice.reposition()
        if hasattr(self,'new_tab_button'):
            C.QTimer.singleShot(0,self,self.position_new_tab_button)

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
                if tab.right_detached:
                    self.dual_off(tab)
                tab.timer.stop()
                tab.release_inputs()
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
        """Save and the exports stay usable all the time: when one cannot be done
        yet, choosing it (or its shortcut) says why in a short popup instead."""
        if not hasattr(self,'export_view_action'):
            return
        for action in (self.save_action,self.save_full_action,self.copy_view_action,self.export_action,self.export_view_action,
                       self.export_menu.menuAction()):
            action.setEnabled(True)
            action.setToolTip('')

    def cycle_tabs(self,step):
        if self.tabs.count():
            self.tabs.setCurrentIndex((self.tabs.currentIndex()+step)%self.tabs.count())

    def cycle_dual_tabs(self,step):
        """Ctrl+Tab in the second window: the next Dual tab (step 1) or the previous
        one (-1) in tab order, wrapping around, picked in both windows. From a tab
        without Dual, the nearest Dual tab that way."""
        count = self.tabs.count()
        current = self.tabs.currentIndex()
        for offset in range(1,count+1):
            tab = self.tabs.widget((current+step*offset)%count)
            if tab is not None and tab.right_detached:
                self.tabs.setCurrentWidget(tab)
                return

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

    def save_full_resolution(self):
        tab = self.tabs.currentWidget()
        if tab is not None:
            tab.save(full=True)

    def copy_view(self):
        """Copy View: the picture Save would write, on the clipboard; its notice shows in
        the window it was asked from (the second window shares these shortcuts)."""
        tab = self.tabs.currentWidget()
        if tab is None:
            return
        active = W.QApplication.activeWindow()
        notice = getattr(active,'copy_notice',None) if active is not None and active is not self else None
        tab.copy_view(notice)

    def export(self):
        # Only WSIs with a heatmap have settings worth exporting.
        tabs = [self.tabs.widget(index) for index in range(self.tabs.count())]
        tabs = [tab for tab in tabs if tab.has_heatmap()]
        if not any(tab.heatmap_settings() for tab in tabs):
            self.copy_notice.hint('Build a heatmap in at least one tab first to export the settings.')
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
                             slide.nonoverlapping_patches,user,stamp,mask_provenance=slide.mask_provenance,
                             score=tab.anomaly_score(lower,upper,slide) if slide.distances is not None else None,
                             title=tab.pane_titles[0 if name == 'A' else 1],analysis=slide.analysis,
                             blur=tab.blur_percentage(slide))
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
        """Ask at the first export when no name is saved yet (a view, the CSV, or an
        edited shared view exported on closing); reuse it after that. Opening a view
        never asks: a name is only needed to record who exported or edited it."""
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
        if tab is None:
            return
        if tab.base is None:
            self.copy_notice.hint('Load a WSI in this tab first.')
            return
        if tab.importing:
            self.copy_notice.hint('Wait for the WSI to finish loading, then export.')
            return
        self.export_tab_view(tab)

    def export_tab_view(self,tab,on_success=None):
        if self.view_job is not None:
            self.copy_notice.hint('Wait a moment: a view is still being saved or opened.')
            return
        try:
            state = tab.view_state()
        except ValueError as exc:
            self.copy_notice.hint(str(exc))   # what is missing, briefly; no dialog to close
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
        settings = [(pane['thresholds']['lower'],pane['thresholds']['upper']) for pane in state['panes']]
        suggested = unique_path(Path(last_view_folder())/suggested_name(names,settings))
        path,_ = W.QFileDialog.getSaveFileName(self,'Export This View',str(suggested),f'WSI views (*{EXTENSION})',
                                               options=W.QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        chosen = Path(path if path.lower().endswith(EXTENSION) else path + EXTENSION)
        # An existing file is never replaced: the new one becomes name_1, name_2, ...
        target = unique_path(chosen)
        # A view opened from a file (or exported before) keeps its creator; what changed
        # since then is recorded as an edit by this user. Otherwise this export creates it.
        stamp = utc_now()
        changes = (describe_changes(tab.history_baseline,exported_state)
                   if tab.view_history is not None and tab.history_baseline is not None else [])
        history = next_history(tab.view_history,user,stamp,changes)
        state = dict(state,history=history,exported_at=stamp)
        def write():
            return write_shared_view(target,state,user,APP_VERSION,writer=write_view)
        def done(local):
            self.exporting_tab = None
            if self.tabs.indexOf(tab) >= 0:
                tab.view_history,tab.history_baseline = history,exported_state
                tab.mark_view_exported(exported_state)
            self.view_exported(target,chosen,names,local,
                               has_assets=any(pane.get('mask_provenance') is not None for pane in state['panes']))
            if on_success is not None:
                on_success()
        self.exporting_tab = tab
        self.run_view_job(write,done,
                          'Could not export the view.',EXPORT_LOG)

    def view_exported(self,target,chosen,names,local,has_assets=False):
        self.open_next_view()
        remember_view_folder(target.parent)
        EXPORT_LOG.info('Exported view of %s\n%s',' vs '.join(names),target)
        notice = 'View exported' + (f' as {target.name}' if target != chosen else '')
        if has_assets:
            notice += ' — share the view and its assets folder together'
        self.copy_notice.notify(notice,4000)
        if local:
            EXPORT_LOG.log(NOTE,'The view refers to files on this computer only\n%s','\n'.join(local))
            show_message(self,'warning','Export This View','Some Files Are Only on This Computer',
                         'The view was saved, but these files are not on a network share, so others '
                         'cannot open them. Move them to the shared drive and export again to share it.',
                         '\n'.join(shown_path(file) for file in local))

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
            located,missing,changed = locate_inputs(data,view_path=path)
            return data,located,missing,changed
        self.copy_notice.notify('Reading the view…')
        self.run_view_job(read,lambda result:self.preview_view(path,*result),'Could not open the view.',IMPORT_LOG)

    def open_next_view(self):
        if self.view_queue and self.view_job is None:
            C.QTimer.singleShot(0,self,lambda:self.open_view(self.view_queue.pop(0)) if self.view_queue else None)

    def view_summary(self,data):
        """Who created the view and who edited it (with what changed), and each image's
        WSI, thresholds and shared result."""
        lines = history_lines(history_of(data))
        if data.get('app_version'):
            lines.append(f'Saved with version {data["app_version"]}')
        compare = data['mode'] == 'compare'
        for index,pane in enumerate(data['panes']):
            entry = pane['files']['base']
            name = slide_name(described(entry).replace('\\','/').rsplit('/',1)[-1])
            thresholds,results = pane['thresholds'],pane.get('results') or {}
            line = f'{describe_analysis(pane_analysis(data,index))} · LT {thresholds["lower"]:g} · UT {thresholds["upper"]:g}'
            if isinstance(results.get('anomaly_percent'),(int,float)):
                line += f' · anomaly {results["anomaly_percent"]:.2f}%'
            if isinstance(results.get('anomaly_score'),(int,float)):
                line += f' · score {results["anomaly_score"]:.4f}'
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
            warnings = [f'Changed since it was shared: {shown_path(changed_path)}' for changed_path in changed]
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
            generated = key == 'mask' and data['panes'][SIDES.index(side)].get('mask_provenance') is not None
            if not generated and input_slide_id(chosen,key) != input_slide_id(name,key):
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
        if (self.view_job is not None or self.library.job is not None
                or any(self.tabs.widget(i).busy for i in range(self.tabs.count()))):
            show_message(self,'info','Please Wait','Processing Is Still Running',
                         'Refresh the preview once it finishes, so its work is not lost.')
            return
        tabs = [self.tabs.widget(i) for i in range(self.tabs.count())]
        self.confirm_tabs_close(tabs,self.restart_preview)

    def restart_preview(self):
        source = Path(__file__).resolve()
        geometry = bytes(self.saveGeometry().toBase64()).decode('ascii')
        started,_ = C.QProcess.startDetached(sys.executable,[str(source),'--preview','--preview-geometry',geometry],str(source.parent))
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
            tab.status.setText(f'No preview sample found in {shown_path(folder)}. Load the inputs manually.')
            return
        try:
            tab.load_study(paths)
        except Exception as exc:
            tab.error('Could not load preview sample: ' + str(exc),log=LOAD_LOG)

    def edit_run_names(self):
        """Menu > Run Folder Names…: once new names are saved, the run folder last chosen
        here is read again (one that could not be used may be now)."""
        if open_run_names(self):
            self.library.names_changed()

    def about(self):
        self.show_info(AboutDialog(self,APP_NAME,APP_VERSION,LOG_FILE,[f'Developed by {APP_AUTHOR}'],
                                   edit_name=self.edit_name))

    # ----- compare across two monitors

    def brand_text(self):
        return APP_NAME

    def second_monitor_available(self):
        """A second screen of the extended desktop: then compare tabs use it by themselves."""
        return second_screen(self) is not None

    def second_window_button_shown(self):
        """Development builds offer Open Second Window, to try the window without a
        second monitor; release builds use the second monitor by themselves."""
        return is_dev_preview()

    def second_monitor_active(self):
        return self.companion is not None and self.companion.isVisible()

    @property
    def companion_tab(self):
        """The Dual tab whose right image the second window shows now, or None."""
        return self.companion.current_tab() if self.second_monitor_active() else None

    def dual_tabs(self):
        """The tabs with Dual on (their right image in the second window), in tab order."""
        return [tab for tab in (self.tabs.widget(i) for i in range(self.tabs.count()))
                if tab is not None and tab.right_detached]

    def toggle_second_window(self,tab):
        """The Dual badge beside Compare: Dual on or off for tab only."""
        if tab.right_detached:
            self.dual_off(tab)
        elif tab.comparing():
            self.start_second_monitor(tab)

    def start_second_monitor(self,tab):
        """Dual on for tab: its right image goes to the second window (on the second
        monitor, or in a development build on this screen), which opens the first
        time a tab turns Dual on. Other tabs keep theirs."""
        if self.companion is None:
            self.companion = CompanionWindow(self,f'{APP_NAME} · Right Image',SIDEBAR_WIDTH)
            self.companion.closed.connect(self.companion_closed)
        newly_shown = tab not in self.companion.pages
        self.companion.add_tab(tab)
        self.companion.show_for(self.tabs.currentWidget())
        if not self.companion.isVisible():
            self.companion.open_on(second_screen(self),self)
            LOG.info('Showing the right image on %s',
                     'the second monitor' if second_screen(self) is not None else 'this screen (development build)')
        self.update_second_window_buttons()
        if newly_shown:
            self.copy_notice.notify('This is a Dual tab: its right image is in the second window',duration_ms=3200)

    def dual_off(self,tab):
        """Dual off for tab: its right image comes back beside the left one. The second
        window closes with its last Dual tab."""
        if self.companion is not None:
            self.companion.remove_tab(tab)
            if not self.companion.pages:
                if self.companion.isVisible():
                    self.companion.hide()
            elif self.companion.isVisible():
                self.companion.show_for(self.tabs.currentWidget())
        self.update_second_window_buttons()

    def end_second_monitor(self):
        """Dual off for every tab, and the second window closes."""
        if self.companion is not None:
            self.companion.release_all()
            if self.companion.isVisible():
                self.companion.hide()
        self.update_second_window_buttons()

    def update_second_window_buttons(self):
        for index in range(self.tabs.count()):
            self.tabs.widget(index).update_monitors_button()

    def companion_closed(self):
        """Closed by the user: Dual off for every tab."""
        self.end_second_monitor()

    def companion_follow_tab(self,*_):
        """While the second window is open it follows the current tab: its right image
        when Dual is on for it, otherwise a short message. It never opens by itself."""
        if self.second_monitor_active():
            self.companion.show_for(self.tabs.currentWidget())

    def compare_turned_on(self,tab):
        """Compare on: the badge becomes usable. Dual stays off until it is clicked."""
        self.update_second_window_buttons()
        if self.second_monitor_active() and tab is self.tabs.currentWidget():
            self.companion.show_for(tab)   # the message now says to turn on Dual

    def screens_changed(self,*_):
        """A monitor was connected or disconnected (or set to mirror): the badge shows
        only with a second monitor, and losing it brings the right image back (a
        development build keeps its window on this screen)."""
        self.update_second_window_buttons()
        if (not self.second_monitor_available() and self.second_monitor_active()
                and not self.second_window_button_shown()):
            LOG.info('Second monitor disconnected: the right image is back beside the left one')
            self.end_second_monitor()

    def closeEvent(self,event):
        if (self.view_job is not None or self.library.job is not None
                or any(self.tabs.widget(i).busy for i in range(self.tabs.count()))):
            self.close_confirmed = False
            show_message(self,'info','Please Wait','Processing Is Still Running',
                         'Close the app once it finishes, so its work is not lost.')
            event.ignore()
            return
        if getattr(self,'close_confirmed',False):
            self.close_confirmed = False
            self.end_second_monitor()
            for i in range(self.tabs.count()):
                self.tabs.widget(i).release_inputs()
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
            self.end_second_monitor()   # the second window is its own window: close it too
            for i in range(self.tabs.count()):
                self.tabs.widget(i).release_inputs()
            LOG.info('Closed')
            event.accept()


if __name__=='__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--preview',action='store_true')
    parser.add_argument('--preview-geometry')
    preview_options,qt_args = parser.parse_known_args(sys.argv[1:])
    # A double-clicked .wsiview arrives as an argument.
    files = [str(Path(arg).resolve()) for arg in view_files(qt_args)]
    qt_args = [arg for arg in qt_args if arg not in view_files(qt_args)]
    app=W.QApplication([sys.argv[0],*qt_args])
    # One window per user: a later launch hands its files to the running app and exits.
    # Refresh Preview starts the new window while the old one is closing, so it never hands over.
    channel = channel_name('WSIAnomalyHeatmapVisualizer' + ('-preview' if is_dev_preview() else '-dev' if IS_DEV_BUILD else ''))
    if not preview_options.preview_geometry and send_to_running(channel,files):
        sys.exit(0)
    # Source runs log to a separate -dev file and to the console.
    LOG_FILE = setup_logging(f'{APP_NAME} {APP_VERSION}',development=not getattr(sys,'frozen',False))
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(APP_VERSION)
    app.setWindowIcon(G.QIcon(str(resource_path('assets/app_icon.png'))))
    app.setStyle('Fusion')
    if app_settings().value('display/theme','light') == 'dark':
        apply_theme(app,True)   # before the first window: it opens dark, without a fade
    window=Window()
    # Owned by the app, not a window: any window may be closed while others stay open.
    instance = SingleInstance(channel,app)
    if not instance.listen():
        LOG.log(NOTE,'Another window is still closing; files opened meanwhile start a new window')
    instance.files_received.connect(lambda paths:target_window().receive_files(paths) if target_window() else None)
    show_preview_window(window,preview_options.preview_geometry)
    if files:
        C.QTimer.singleShot(0,lambda:window.open_views(files))
    elif is_dev_preview():
        C.QTimer.singleShot(0,window.load_preview_sample)
    sys.exit(app.exec())
