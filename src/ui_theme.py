"""Shared desktop styling for the WSI viewer."""
from PySide6 import QtCore as C, QtWidgets as W


class ButtonPointer(C.QObject):
    """Show the hand pointer over every enabled button, and the normal arrow while one is disabled.

    Covers push and tool buttons and the toggle switches, including those in
    dialogs and created later. Tabs, fields and the image keep their own cursors.
    """
    EVENTS = (C.QEvent.Polish, C.QEvent.EnabledChange)

    def eventFilter(self,watched,event):
        if event.type() in self.EVENTS and isinstance(watched,W.QAbstractButton):
            if watched.property('inputIndicator'):
                watched.setCursor(C.Qt.ArrowCursor)
            elif watched.isEnabled():
                watched.setCursor(C.Qt.PointingHandCursor)
            else:
                watched.unsetCursor()
        return False


class ButtonFocus(C.QObject):
    """Mouse clicks leave no sticky button ring; keyboard navigation stays visible."""
    TYPES = (W.QPushButton,W.QToolButton)

    @staticmethod
    def mark(button,visible):
        if button.property('keyboardFocus') != visible:
            button.setProperty('keyboardFocus',visible)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def eventFilter(self,watched,event):
        kind = event.type()
        app = W.QApplication.instance()
        if kind == C.QEvent.MouseButtonPress and isinstance(watched,W.QWidget):
            focused = app.focusWidget()
            if isinstance(focused,self.TYPES):
                self.mark(focused,False)
                if watched is not focused and not focused.isAncestorOf(watched):
                    focused.clearFocus()
            button = watched
            while button is not None and not isinstance(button,self.TYPES):
                button = button.parentWidget()
            if button is not None:
                self.mark(button,False)
        elif kind == C.QEvent.KeyPress:
            if event.key() == C.Qt.Key_Escape:
                focused = app.focusWidget()
                if isinstance(focused,self.TYPES):
                    self.mark(focused,False)
            else:
                focused = app.focusWidget()
                if isinstance(focused,self.TYPES):
                    self.mark(focused,True)
        if isinstance(watched,self.TYPES):
            if kind == C.QEvent.FocusIn:
                reason = event.reason()
                keyboard = reason in (C.Qt.TabFocusReason,C.Qt.BacktabFocusReason,C.Qt.ShortcutFocusReason)
                self.mark(watched,keyboard)
            elif kind == C.QEvent.FocusOut:
                self.mark(watched,False)
        return False


def use_button_pointer():
    """Install shared pointer and button-focus behavior once per application."""
    app = W.QApplication.instance()
    if not app.property('buttonPointer'):
        app.installEventFilter(ButtonPointer(app))
        app.setProperty('buttonPointer',True)
    if not app.property('buttonFocusPolicy'):
        app.installEventFilter(ButtonFocus(app))
        app.setProperty('buttonFocusPolicy',True)


STYLE = """
QMainWindow, QTabWidget::pane { background: #f5f7fb; }
QWidget { color: #1d2939; font-family: "Segoe UI"; font-size: 13px; }
QToolBar { background: #ffffff; border: none; border-bottom: 1px solid #e2e8f0; spacing: 4px; padding: 8px 12px; }
QLabel#brand { font-size: 18px; font-weight: 600; color: #1d2939; padding-right: 12px; }
QLabel#version { color: #64748b; font-size: 11px; padding: 2px 8px; background: #f1f5f9; border-radius: 8px; }
QLabel#collectionRun { color: #334155; font-size: 13px; font-weight: 600; }
QLabel#collectionRun[empty="true"] { color: #94a3b8; font-weight: 400; }
QToolButton { outline: none; background: transparent; border: none; border-radius: 6px; padding: 6px 8px; }
QToolButton[keyboardFocus="true"]:focus { border: 1px solid #0f7e87; }
QToolButton:hover { background: #eef6f7; }
QToolButton#disclosureButton { background: transparent; color: #334155; border: 1px solid transparent; border-radius: 6px; padding: 0; }
QToolButton#disclosureButton:hover { background: #eef6f7; color: #0f7e87; }
QToolButton#disclosureButton[keyboardFocus="true"]:focus { border-color: #0f7e87; }
QToolButton#disclosureButton:pressed { background: #dceff0; }
QToolButton#sidebarHandle { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 7px; padding: 0; }
QToolButton#sidebarHandle:hover, QToolButton#sidebarHandle[keyboardFocus="true"]:focus { background: #eef6f7; border-color: #0f7e87; }
QToolButton#sidebarHandle:pressed { background: #dceff0; }
QToolBar QToolButton { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; margin-left: 8px; }
QToolBar QToolButton:hover { background: #eef6f7; border-color: #b4d8dc; }
QToolBar QToolButton:pressed { background: #dceff0; }
QToolButton#exportButton { margin-left: 0; }
QToolButton#exportButton::menu-indicator { image: none; width: 0; }
QToolButton#mainMenuButton::menu-indicator, QToolButton#helpMenuButton::menu-indicator { image: none; width: 0; }
QToolButton#mainMenuButton, QToolButton#helpMenuButton { min-height: 22px; margin-left: 0; }
QToolButton#newTabButton { background: #ffffff; border: 1px solid #cbd5e1; padding: 0; font-size: 20px; }
QToolButton#newTabButton:hover { background: #eef6f7; border-color: #b4d8dc; }
QToolBar QToolButton[keyboardFocus="true"]:focus { border-color: #0f7e87; }
QToolBar QToolButton:disabled { background: #f8fafc; color: #94a3b8; border-color: #e2e8f0; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #e2e8f0; color: #64748b; padding: 9px 8px; margin: 0 6px 0 0; border: 1px solid transparent; border-radius: 7px; min-width: 110px; max-width: 260px; }
QTabBar::tab:selected { background: #ffffff; color: #1d2939; border-color: #cbd5e1; }
QTabBar::tab:hover { background: #f1f5f9; }
QTabBar::tear { width: 0px; border: none; }
QTabBar::scroller { width: 56px; }
QTabBar QToolButton#ScrollLeftButton, QTabBar QToolButton#ScrollRightButton { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; margin: 5px 1px; }
QTabBar QToolButton#ScrollLeftButton:hover, QTabBar QToolButton#ScrollRightButton:hover { background: #f1f5f9; }
QTabBar QToolButton#ScrollLeftButton:disabled, QTabBar QToolButton#ScrollRightButton:disabled { background: #f8fafc; border-color: #e2e8f0; }
QLabel#emptyTitle { color: #334155; font-size: 22px; font-weight: 600; }
QLabel#emptyHint { color: #64748b; font-size: 14px; }
QLabel#copyNotice { background: #1d2939; color: #ffffff; border-radius: 8px; padding: 10px 18px; }
QToolButton#tabClose, QToolButton#tabCopy { background: transparent; border: none; border-radius: 5px; padding: 0; }
QToolButton#tabClose:hover, QToolButton#tabCopy:hover { background: #eef6f7; }
QToolButton#tabClose:pressed, QToolButton#tabCopy:pressed { background: #dceff0; }
QMenu { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 8px; padding: 5px; }
QMenu::item { color: #1d2939; padding: 6px 28px 6px 12px; border-radius: 6px; min-width: 130px; }
QMenu::item:selected { background: #eef6f7; color: #0b5f66; }
QMenu::item:disabled { color: #94a3b8; background: transparent; }
QMenu::separator { height: 1px; background: #e2e8f0; margin: 5px 8px; }
QMenu#exportMenu { padding: 6px; }
QMenu#exportMenu::item { padding: 8px 20px 8px 14px; min-width: 130px; margin: 1px 0; }
QMenu[toolbarPopup="true"] { margin: 6px; border: 1px solid #dce2ea; border-radius: 8px; padding: 6px; }
QMenu#mainMenu::item, QMenu#helpMenu::item { padding: 8px 24px 8px 14px; margin: 1px 0; }
QWidget#sidebar { background: #ffffff; border-radius: 10px; }
QFrame#imageWorkspace { background: #e2e8f0; border: 1px solid #dce2ea; border-radius: 12px; }
QGraphicsView#slideView { background: #e2e8f0; border: none; outline: none; }
QWidget#slideViewport { border: none; outline: none; }
QGraphicsView#slideView::corner { background: #e2e8f0; border: none; }
QFrame#comparisonDivider { background: #cbd5e1; border: none; }
QLabel#comparisonCaption { color: #334155; font-size: 18px; font-weight: 600; }
QLabel#comparisonThresholds { color: #64748b; font-size: 12px; }
QScrollArea#sidebarScroll { border: none; background: transparent; }
QWidget#sidebarContent { background: transparent; }
QLabel#libraryStatus { color: #64748b; font-size: 11px; }
QLabel#libraryStatus[warning="true"] { color: #a16207; }
QLabel#thresholdNote { color: #a16207; font-size: 11px; }
QLabel#companionStrip { color: #334155; font-size: 13px; font-weight: 600; padding: 0 4px; }
QFrame#paneInfoBar { background: #ffffff; border: 1px solid #dce2ea; border-radius: 8px; }
QLineEdit#paneTitle { background: transparent; border: 1px solid transparent; border-radius: 5px; padding: 2px 5px; color: #1d2939; font-size: 14px; font-weight: 600; selection-background-color: #0f7e87; selection-color: #ffffff; }
QLineEdit#paneTitle:hover { background: #f8fafc; }
QLineEdit#paneTitle:focus { background: transparent; border-color: transparent; }
QLineEdit#searchBox, QLineEdit#paneLibrarySearch { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 7px; padding: 6px 8px 10px 8px; min-height: 22px; }
QLineEdit#searchBox:focus, QLineEdit#paneLibrarySearch:focus { border-color: #0f7e87; }
QLineEdit#searchBox:disabled, QLineEdit#paneLibrarySearch:disabled { background: #eef2f6; color: #94a3b8; }
QListView#paneLibraryResults, QListView#paneLibraryResults > QWidget { background: transparent; border: none; outline: none; }
QListView#paneLibraryResults QScrollBar:vertical { background: transparent; width: 6px; margin: 2px 0 2px 2px; }
QListView#paneLibraryResults QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 2px; min-height: 24px; }
QListView#paneLibraryResults QScrollBar::handle:vertical:hover { background: #94a3b8; }
QLabel#panePickerSection { color: #64748b; font-size: 11px; font-weight: 600; background: transparent; }
QFrame#paneSlideCard { background: #f8fafc; border: 1px solid #dce2ea; border-radius: 10px; }
QLabel#paneCardTitle { color: #1d2939; font-size: 18px; font-weight: 600; background: transparent; }
QLabel#paneCardHint { color: #64748b; font-size: 13px; background: transparent; }
QFrame#paneCardDivider { background: #e2e8f0; border: none; }
QPushButton#openTabRow { text-align: left; background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 8px 12px; color: #334155; }
QPushButton#openTabRow:hover { background: #eef8f8; color: #0b5f66; }
QPushButton#openTabRow:focus { border-color: #0f7e87; }
QPushButton#openTabRow:pressed { background: #dceff0; }
QPushButton#openTabsPicker { text-align: left; padding: 6px 34px 6px 12px; }
QPushButton#openTabsPicker[popupOpen="true"] { background: #eef8f8; border-color: #0f7e87; }
QListWidget#openTabsResults { background: transparent; border: none; outline: none; }
QListWidget#openTabsResults::item { padding: 0 12px; border: none; border-radius: 6px; color: #334155; }
QListWidget#openTabsResults::item:selected, QListWidget#openTabsResults::item:hover { background: #eef8f8; color: #0b5f66; }
QListWidget#openTabsResults QScrollBar:vertical { background: transparent; width: 6px; margin: 2px; }
QListWidget#openTabsResults QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 2px; min-height: 24px; }
QLabel#paneLibraryHint { color: #64748b; font-size: 12px; background: transparent; }
QFrame#suggestions { background: #ffffff; border: 1px solid #dce2ea; border-radius: 8px; }
QFrame#suggestionRow { background: transparent; border: none; border-radius: 6px; }
QFrame#suggestionRow[current="true"] { background: #eef8f8; }
QLabel#suggestionText { color: #334155; background: transparent; }
QLabel#suggestionCount, QLabel#suggestionHint { color: #94a3b8; font-size: 11px; background: transparent; }
QLabel#suggestionCount[mappingState="found"] { color: #15803d; }
QLabel#suggestionCount[mappingState="missing"], QLabel#suggestionCount[mappingState="ambiguous"] { color: #b45309; }
QLabel#suggestionEmpty { color: #94a3b8; background: transparent; }
QScrollBar#sidebarOverlayScroll:vertical { background: transparent; width: 5px; margin: 0; }
QScrollBar#sidebarOverlayScroll::handle:vertical { background: #b8c5d4; border-radius: 2px; min-height: 28px; }
QScrollBar#sidebarOverlayScroll::handle:vertical:hover { background: #94a3b8; }
QFrame#section { background: transparent; border: none; }
QLabel#sectionTitle { color: #64748b; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#status { background: #eef8f8; color: #1d2939; border-radius: 8px; padding: 10px; line-height: 1.6; }
QPushButton { outline: none; background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; min-height: 18px; }
QPushButton:hover { background: #eef6f7; border-color: #b4d8dc; }
QPushButton:pressed { background: #dceff0; }
QPushButton[keyboardFocus="true"]:focus { border-color: #0f7e87; }
QPushButton[loaded="true"] { background: #eef8f8; border-color: #b4d8dc; color: #0b5f66; }
QPushButton[loaded="true"]:hover { background: #dceff0; border-color: #b4d8dc; }
QPushButton[loaded="true"]:pressed { background: #dceff0; border-color: #0f7e87; }
QPushButton#sourceButton[popupOpen="true"] { background: #dceff0; }
QPushButton[loaded="true"][keyboardFocus="true"]:focus { border-color: #0f7e87; }
QPushButton#sourceButton[keyboardFocus="true"]:focus { border-color: #cbd5e1; }
QPushButton#sourceButton[loaded="true"][keyboardFocus="true"]:focus { border-color: #b4d8dc; }
QPushButton#inputChip { padding: 2px 10px; border-radius: 11px; font-size: 12px; min-height: 16px; }
QPushButton#sourceChip { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 6px; padding: 4px 26px 4px 10px; font-size: 12px; min-height: 18px; }
QPushButton#sourceChip:hover { background: #eef6f7; border-color: #b4d8dc; }
QPushButton#sourceChip:pressed, QPushButton#sourceChip:open { background: #dceff0; border-color: #b4d8dc; }
QPushButton#sourceChip[keyboardFocus="true"]:focus { border-color: #0f7e87; }
QPushButton#sourceChip::menu-indicator { image: none; width: 0; }
QPushButton#runDropZone, QPushButton#runDropZone:disabled { padding: 0; border: none; background: transparent; min-height: 0; }
QPushButton#inputChip[loaded="true"]:hover { background: #dceff0; border-color: #0f7e87; }
QPushButton#inputChip[loaded="false"] { background: #ffffff; border: 1px solid #cbd5e1; color: #64748b; }
QPushButton#inputChip[loaded="false"]:hover { background: #eef6f7; border-style: solid; }
QPushButton#inputChip[inputIndicator="true"]:hover, QPushButton#inputChip[inputIndicator="true"]:pressed { background: #eef8f8; border-color: #b4d8dc; }
QPushButton#primary { background: #0f7e87; color: white; border: 1px solid #0f7e87; font-weight: 600; }
QPushButton#primary:hover { background: #0b6a73; }
QPushButton#primary:pressed { background: #075961; }
QPushButton:disabled { background: #f8fafc; color: #94a3b8; border-color: #e2e8f0; }
QPushButton#primary:disabled { background: #e2e8f0; color: #94a3b8; border-color: #e2e8f0; }
QSlider#opacitySlider { background: transparent; min-height: 20px; }
QSlider#opacitySlider::groove:horizontal { height: 4px; background: #e2e8f0; border: none; border-radius: 2px; }
QSlider#opacitySlider::sub-page:horizontal { background: #0f7e87; border-radius: 2px; }
QSlider#opacitySlider::handle:horizontal { background: #ffffff; border: 1px solid #0f7e87; width: 14px; height: 14px; margin: -6px 0; border-radius: 8px; }
QSlider#opacitySlider::handle:horizontal:hover, QSlider#opacitySlider::handle:horizontal:pressed { background: #eef8f8; }
QSlider#opacitySlider::sub-page:horizontal:disabled { background: #cbd5e1; }
QSlider#opacitySlider::handle:horizontal:disabled { background: #f8fafc; border-color: #cbd5e1; }
QPushButton#resetViewButton, QPushButton#resetViewButton:disabled { background: #ffffff; color: #334155; border: 1px solid #cbd5e1; border-radius: 11px; padding: 2px 10px; font-size: 12px; min-height: 16px; }
QPushButton#resetViewButton:hover { background: #eef6f7; border-color: #b4d8dc; }
QPushButton#resetViewButton:pressed { background: #dceff0; }
QLabel#zoomReadout { color: #1d2939; font-weight: 600; }
QLabel#zoomReadout:disabled { color: #94a3b8; font-weight: 400; }
QFrame#zoomPresets { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; }
QPushButton#zoomPreset { background: transparent; border: none; border-radius: 5px; padding: 4px 0; min-height: 18px; min-width: 0; color: #334155; font-size: 12px; }
QPushButton#zoomPreset:hover { background: #eef6f7; }
QPushButton#zoomPreset:pressed { background: #dceff0; }
QPushButton#zoomPreset:disabled { background: transparent; color: #94a3b8; }
QPushButton#zoomPreset[current="true"], QPushButton#zoomPreset[current="true"]:disabled { background: #dceff0; color: #0b5f66; font-weight: 600; }
QPushButton#resetViewButton[keyboardFocus="true"]:focus { border-color: #0f7e87; }
QDoubleSpinBox, QLineEdit#thresholdField, QLineEdit#nameField { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 9px; selection-background-color: #0f7e87; selection-color: #ffffff; }
QDoubleSpinBox, QLineEdit#thresholdField, QLineEdit#nameField { min-height: 22px; }
QDoubleSpinBox:focus, QLineEdit#thresholdField:focus, QLineEdit#nameField:focus { border-color: #0f7e87; background: white; }
QDoubleSpinBox:disabled, QLineEdit#thresholdField:disabled { color: #94a3b8; background: #f8fafc; border-color: #e2e8f0; }
QToolButton#choiceField { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 9px; min-height: 22px; max-height: 22px; }
QToolButton#choiceField:hover { background: #ffffff; border-color: #94a3b8; }
QToolButton#choiceField[keyboardFocus="true"]:focus, QToolButton#choiceField[popupOpen="true"] { border-color: #0f7e87; }
QToolButton#choiceField:disabled { color: #94a3b8; background: #f8fafc; border-color: #e2e8f0; }
QCheckBox { spacing: 8px; padding: 3px 0; }
QFrame#workspaceLoadingCard { background: #ffffff; border: 1px solid #dce2ea; border-radius: 12px; }
QLabel#workspaceLoadingTitle { color: #1d2939; font-size: 17px; font-weight: 600; background: transparent; border: none; }
QLabel#workspaceLoadingText { color: #64748b; background: transparent; border: none; }
QFrame#collectionLoadingCard { background: #ffffff; border: 1px solid #dce2ea; border-radius: 9px; }
QLabel#collectionLoadingTitle { color: #1d2939; font-size: 12px; font-weight: 600; background: transparent; border: none; }
QLabel#collectionLoadingText { color: #64748b; font-size: 11px; background: transparent; border: none; }
QProgressBar { background: #eef2f6; border: none; border-radius: 3px; }
QProgressBar::chunk { background: #91cbd0; border-radius: 3px; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }
QScrollBar::handle:horizontal { background: #cbd5e1; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QDialog#mappingIssuesDialog { background: #ffffff; }
QLabel#mappingIssuesTitle { color: #1d2939; font-size: 20px; font-weight: 600; }
QLabel#mappingIssuesSummary { color: #a16207; font-size: 13px; }
QLabel#mappingIssuesHint { color: #64748b; font-size: 12px; }
QScrollArea#mappingIssuesScroll { border: none; background: #ffffff; }
QScrollArea#mappingIssuesScroll > QWidget, QWidget#mappingIssuesContent { background: #ffffff; }
QFrame#mappingIssueCard { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; }
QLabel#mappingIssueName { color: #334155; font-weight: 600; background: transparent; border: none; }
QLabel#mappingIssuePath { color: #64748b; font-size: 12px; background: transparent; border: none; }
QLabel#mappingIssueStatus { color: #a16207; font-size: 11px; background: transparent; border: none; }
QDialog#messageDialog { background: #ffffff; }
QLabel#messageTitle { color: #1d2939; font-size: 16px; font-weight: 600; }
QLabel#messageText { color: #475569; }
QPlainTextEdit#messageDetails { background: #f8fafc; color: #334155; border: 1px solid #e2e8f0; border-radius: 7px; padding: 10px; font-size: 12px; }
QDialog#runNamesDialog, QScrollArea#runNamesScroll, QScrollArea#runNamesScroll > QWidget, QWidget#runNamesContent { background: #ffffff; }
QLabel#runNamesProblem { background: #fffbeb; color: #92400e; border: 1px solid #fde68a; border-radius: 7px; padding: 9px 11px; }
QLabel#runNamesBuiltIn { color: #64748b; font-size: 12px; }
QLabel#runNamesError { color: #b42318; font-size: 12px; }
QFrame#runNamesRow { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 7px; }
QLabel#runNamesName { color: #1d2939; background: transparent; border: none; }
QDialog#aboutDialog { background: #ffffff; }
QLabel#aboutTitle { font-size: 18px; font-weight: 600; color: #1d2939; }
QLabel#aboutDescription { color: #64748b; }
QLabel#aboutCredit { color: #94a3b8; font-size: 12px; }
QFrame#aboutDivider { background: #eef2f6; border: none; }
QDialog#keyboardHelp { background: #ffffff; }
QLabel#helpTitle { font-size: 21px; font-weight: 600; color: #1d2939; }
QLabel#helpMuted { color: #64748b; }
QLabel#helpSection { color: #64748b; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#shortcutKey { background: #f1f5f9; color: #334155; border: 1px solid #e2e8f0; border-radius: 5px; padding: 4px 0; font-size: 12px; }
QScrollArea#helpScroll { border: none; background: transparent; }
QScrollArea#helpScroll > QWidget > QWidget { background: #ffffff; }
QToolTip { background: #1d2939; color: white; border: none; padding: 6px; }
"""
