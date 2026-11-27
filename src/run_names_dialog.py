"""Run Folder Names: the names a run folder's settings file, organ settings file,
heatmap folder and mapping folder are found by (run_names). Opened from Menu, or when a run folder lacks
one of them: then the problem is shown at the top, with that run's own folders or
files to add with one click."""
import ntpath

from PySide6 import QtCore as C, QtWidgets as W

import run_names
from run_names import BUILT_IN, EXAMPLES, KINDS, MAPPING_FOLDERS, SETTINGS_FILES, TITLES
from native_dialogs import open_without_button_focus, show_message
from share_paths import shown_path
from title_bar import PaintedTitleBar

# Run folders already offered their settings files this session: not asked again.
OFFERED = set()


class KindSection(W.QWidget):
    """One kind of name: its built-in names, the added ones (each with Remove), a field
    to add one, and, when the dialog is opened for a run, that run's own names to add."""
    changed = C.Signal()

    def __init__(self,kind,added,choices=(),run_name=''):
        super().__init__()
        self.kind = kind
        self.added = list(added)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(6)
        heading = W.QLabel(TITLES[kind].upper())
        heading.setObjectName('helpSection')
        layout.addWidget(heading)
        built_in = W.QLabel('Built in: '+', '.join(BUILT_IN[kind]))
        built_in.setObjectName('runNamesBuiltIn')
        built_in.setWordWrap(True)
        layout.addWidget(built_in)
        self.rows = W.QVBoxLayout()
        self.rows.setContentsMargins(0,0,0,0)
        self.rows.setSpacing(4)
        layout.addLayout(self.rows)
        entry = W.QHBoxLayout()
        entry.setSpacing(8)
        self.field = W.QLineEdit()
        self.field.setObjectName('nameField')
        self.field.setPlaceholderText(EXAMPLES[kind])
        self.field.setAccessibleName('Add a name to '+TITLES[kind])
        self.field.setMaxLength(run_names.MAX_NAME_LENGTH)
        self.field.returnPressed.connect(self.add_typed)
        self.field.textChanged.connect(self.check_typed)
        entry.addWidget(self.field,1)
        self.add_button = W.QPushButton('Add')
        self.add_button.setMinimumWidth(72)
        self.add_button.clicked.connect(self.add_typed)
        entry.addWidget(self.add_button)
        layout.addLayout(entry)
        self.error = W.QLabel()
        self.error.setObjectName('runNamesError')
        self.error.setWordWrap(True)
        self.error.hide()
        layout.addWidget(self.error)
        self.choices = [name for name in choices]
        self.choice_box = None
        if self.choices:
            self.choice_box = W.QWidget()
            box = W.QVBoxLayout(self.choice_box)
            box.setContentsMargins(0,4,0,0)
            box.setSpacing(6)
            label = W.QLabel(f'In {run_name}, click one to add it:' if run_name else 'Click one to add it:')
            label.setObjectName('runNamesBuiltIn')
            box.addWidget(label)
            self.choice_flow = W.QGridLayout()
            self.choice_flow.setHorizontalSpacing(6)
            self.choice_flow.setVerticalSpacing(6)
            box.addLayout(self.choice_flow)
            layout.addWidget(self.choice_box)
        self.refresh()

    def taken(self):
        return BUILT_IN[self.kind]+tuple(self.added)

    def refresh(self):
        while self.rows.count():
            item = self.rows.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()
        for name in self.added:
            row = W.QFrame()
            row.setObjectName('runNamesRow')
            line = W.QHBoxLayout(row)
            line.setContentsMargins(10,3,4,3)
            line.setSpacing(8)
            label = W.QLabel(name)
            label.setObjectName('runNamesName')
            label.setTextFormat(C.Qt.PlainText)
            line.addWidget(label,1)
            remove = W.QPushButton('Remove')
            remove.setObjectName('inputChip')
            remove.setProperty('loaded',False)
            remove.setAccessibleName('Remove '+name)
            remove.clicked.connect(lambda checked=False,name=name:self.remove(name))
            line.addWidget(remove)
            self.rows.addWidget(row)
        if self.choice_box is not None:
            while self.choice_flow.count():
                item = self.choice_flow.takeAt(0)
                if item.widget() is not None:
                    item.widget().deleteLater()
            left = [name for name in self.choices if run_names.problem(self.kind,name,self.taken()) is None]
            for index,name in enumerate(left):
                chip = W.QPushButton('+ '+name)
                chip.setObjectName('inputChip')
                chip.setProperty('loaded',False)
                chip.setToolTip(f'Add {name} to {TITLES[self.kind].lower()}')
                chip.clicked.connect(lambda checked=False,name=name:self.add(name))
                self.choice_flow.addWidget(chip,index//2,index%2,C.Qt.AlignLeft)
            self.choice_box.setVisible(bool(left))
        self.check_typed()

    def check_typed(self):
        text = self.field.text()
        reason = run_names.problem(self.kind,text,self.taken()) if text.strip() else None
        self.error.setText(reason or '')
        self.error.setVisible(bool(reason))
        self.add_button.setEnabled(bool(text.strip()) and reason is None
                                   and len(self.added) < run_names.MAX_NAMES)

    def add_typed(self):
        if self.add_button.isEnabled():
            self.add(self.field.text().strip())
            self.field.clear()

    def add(self,name):
        if run_names.problem(self.kind,name,self.taken()) is None and len(self.added) < run_names.MAX_NAMES:
            self.added.append(name)
            self.refresh()
            self.changed.emit()

    def remove(self,name):
        self.added = [other for other in self.added if other != name]
        self.refresh()
        self.changed.emit()


class RunNamesDialog(PaintedTitleBar,W.QDialog):
    """Edit the added names. problem: why it opened (shown at the top, in amber), with
    kind the part missing and choices that run's names for it. saved: Save worked."""
    WIDTH = 560

    def __init__(self,parent,problem='',kind=None,choices=(),run_name=''):
        super().__init__(parent)
        self.saved = False
        self.setObjectName('runNamesDialog')
        self.setWindowTitle('Run Folder Names')
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        screen = self.screen()
        area = screen.availableGeometry() if screen is not None else C.QRect(0,0,1024,768)
        self.setFixedWidth(min(self.WIDTH,area.width()-80))
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,18)
        layout.setSpacing(10)
        title = W.QLabel('Run Folder Names')
        title.setObjectName('messageTitle')
        layout.addWidget(title)
        if problem:
            banner = W.QLabel(problem)
            banner.setObjectName('runNamesProblem')
            banner.setWordWrap(True)
            banner.setTextFormat(C.Qt.PlainText)
            layout.addWidget(banner)
        intro = W.QLabel('A run folder\'s parts are found by these names, in any letter case. The built-in '
                         'names always apply; names you add here are kept on this computer and apply to '
                         'every run folder. File names may use * (custom_config*.json).')
        intro.setObjectName('messageText')
        intro.setWordWrap(True)
        layout.addWidget(intro)
        content = W.QWidget()
        content.setObjectName('runNamesContent')
        sections = W.QVBoxLayout(content)
        sections.setContentsMargins(0,4,8,4)
        sections.setSpacing(16)
        current = run_names.added()
        self.sections = {}
        for each in KINDS:
            section = KindSection(each,current[each],choices if each == kind else (),run_name)
            self.sections[each] = section
            sections.addWidget(section)
        sections.addStretch()
        self.scroll = W.QScrollArea()
        self.scroll.setObjectName('runNamesScroll')
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.scroll.setFrameShape(W.QFrame.NoFrame)
        self.scroll.setWidget(content)
        layout.addWidget(self.scroll,1)
        where = W.QLabel('Kept in '+shown_path(str(run_names.names_file())))
        where.setObjectName('runNamesBuiltIn')
        where.setWordWrap(True)
        where.setTextInteractionFlags(C.Qt.TextSelectableByMouse)
        layout.addWidget(where)
        row = W.QHBoxLayout()
        row.setSpacing(10)
        self.reset_button = W.QPushButton('Remove Added Names')
        self.reset_button.setToolTip('Keep only the built-in names (once you click Save)')
        self.reset_button.clicked.connect(self.remove_added)
        row.addWidget(self.reset_button)
        row.addStretch()
        cancel = W.QPushButton('Cancel')
        cancel.setMinimumWidth(84)
        cancel.clicked.connect(self.reject)
        row.addWidget(cancel)
        self.save_button = W.QPushButton('Save')
        self.save_button.setObjectName('primary')
        self.save_button.setMinimumWidth(84)
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.save)
        row.addWidget(self.save_button)
        layout.addLayout(row)
        for section in self.sections.values():
            section.changed.connect(self.update_buttons)
        self.update_buttons()
        content.adjustSize()
        wanted = content.sizeHint().height()+layout.sizeHint().height()-self.scroll.sizeHint().height()+8
        self.resize(self.width(),max(360,min(wanted,area.height()-80)))
        open_without_button_focus(self)

    def names(self):
        return {kind:list(section.added) for kind,section in self.sections.items()}

    def update_buttons(self):
        self.reset_button.setEnabled(any(section.added for section in self.sections.values()))

    def remove_added(self):
        for section in self.sections.values():
            section.added = []
            section.refresh()
        self.update_buttons()

    def save(self):
        try:
            run_names.save(self.names())
        except OSError as exc:
            show_message(self,'error','Run Folder Names','Could Not Save the Names',
                         'The names file could not be written. Check that the folder can be written to.',
                         f'{shown_path(str(run_names.names_file()))}\n{exc}')
            return
        self.saved = True
        self.accept()


def edit_run_names(parent,problem='',kind=None,choices=(),run_name=''):
    """Open Run Folder Names and wait; returns whether new names were saved."""
    dialog = RunNamesDialog(parent,problem,kind,choices,run_name)
    dialog.exec()
    saved = dialog.saved
    dialog.deleteLater()
    return saved


def offer_missing_part(parent,error):
    """A run folder without a heatmap or mapping folder, or whose slide list only a
    settings file under another name could correct (run_folder.MissingRunPart): open
    Run Folder Names with the problem and the run's folders or files to add. Returns
    whether names were saved (the caller tries the folder again)."""
    run_name = ntpath.basename(str(error.place).rstrip('\\/'))
    if error.kind == SETTINGS_FILES:
        hint = ' If its run settings file is one of the files below, add its name.'
    else:
        what = 'mapping folder' if error.kind == MAPPING_FOLDERS else 'heatmap folder'
        hint = (f' If its {what} is one of the folders below, add its name.' if error.choices
                else ' It has no other folders; check that this is the run folder.')
    return edit_run_names(parent,f'{run_name} cannot be opened: {error}{hint}',error.kind,error.choices,run_name)


def settings_offer_due(run):
    """Whether run has settings files under another name, not offered yet this session."""
    return bool(not run.settings_file and run.settings_choices and run.folder.casefold() not in OFFERED)


def offer_settings_file(parent,run):
    """A run without a settings file but with .json files that hold run settings
    (RunFolder.settings_choices): offer them in Run Folder Names, once a session per
    run folder. Returns whether names were saved (the caller reads the run again)."""
    if not settings_offer_due(run):
        return False
    OFFERED.add(run.folder.casefold())
    return edit_run_names(parent,f'{run.name} has no run settings file the viewer knows, so magnification '
                                 f'and stride are set in the window and no thresholds are filled in. '
                                 f'Add one of its settings files below to use it.',
                          SETTINGS_FILES,run.settings_choices,run.name)
