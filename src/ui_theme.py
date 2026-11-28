"""Shared desktop styling for the WSI viewer, in light and dark mode.

The light colours are the app's own: STYLE and the painted controls are written in
them, and light mode uses them unchanged. Dark mode gives each of them a dark
counterpart (SHADES): the style sheet is translated colour by colour (themed), and
painted controls look theirs up while painting (shade). The switch between the two
(apply_theme) and its short fade follow SCN Marker, src/ui_theme.py (same author;
internal project, no third-party licence).
"""
import re

from PySide6 import QtCore as C, QtGui as G, QtWidgets as W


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
QFrame#compareOptions { background: #f8fafc; border: 1px solid #dce2ea; border-radius: 8px; }
QPushButton#differenceChoice { padding: 3px 10px; min-height: 18px; }
QLabel#differenceReference { color: #64748b; font-size: 12px; }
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


# ----- light and dark

# Every colour the controls are drawn with, by name: (light, dark). The light values
# are the app's own, so light mode is unchanged. A light colour's first name here is
# its usual meaning (NAMES); the names after the blank line reuse a light colour for
# another job, which dark mode tells apart (STYLE_ROLES, or shade(colour, name)).
# Slide pixels, heatmaps, the difference map and saved pictures never follow the mode.
SHADES = {
    'card':('#ffffff','#1f242c'),          # cards, fields, buttons, menus
    'ink':('#1d2939','#e6eaf0'),           # text
    'ink_soft':('#334155','#cfd6e0'),      # secondary text
    'icon':('#475569','#b5c0cf'),
    'icon_alt':('#475467','#b5c0cf'),
    'muted':('#64748b','#9aa6b6'),
    'disabled':('#94a3b8','#7d8a9b'),
    'accent':('#0f7e87','#3fb3bc'),
    'accent_hover':('#0b6a73','#63c7cf'),
    'accent_pressed':('#075961','#2b9aa3'),
    'accent_ink':('#0b5f66','#91d8dd'),
    'hover':('#eef6f7','#283c43'),
    'accent_tint':('#eef8f8','#1b3a3e'),   # chosen and loaded controls, Results
    'pressed':('#dceff0','#2f4d54'),
    'hover_line':('#b4d8dc','#467078'),
    'strong_line':('#cbd5e1','#485564'),
    'line':('#dce2ea','#313945'),
    'divider':('#e2e8f0','#343d49'),
    'subtle':('#f1f5f9','#2a313b'),
    'page':('#f5f7fb','#161a20'),
    'panel':('#f8fafc','#232931'),
    'field_off':('#eef2f6','#2a313b'),
    'progress':('#91cbd0','#3fb3bc'),
    'scroll':('#b8c5d4','#556273'),
    'warning':('#a16207','#f4b860'),
    'caution':('#b45309','#f0a45c'),
    'success':('#15803d','#5fd18a'),
    'danger':('#b42318','#f0857a'),
    'warn_bg':('#fffbeb','#3a2f17'),
    'warn_ink':('#92400e','#f4c77a'),
    'warn_line':('#fde68a','#6b5524'),
    'drop_hover':('#e6f3f4','#1d3a3e'),    # the run folder drop zone
    'drop_active':('#e9eef4','#2a323c'),
    'png_bg':('#e7f1fb','#1f3346'),        # search result badges
    'png_ink':('#315f86','#9cc3e6'),
    'wsi_bg':('#eee8fa','#2f2842'),
    'wsi_ink':('#6b4a8f','#c6b0e6'),
    'banner_bg':('#fff4d6','#3a3118'),     # notes drawn over an image
    'banner_ink':('#624600','#f2d58a'),
    'note_line':('#f2d78a','#6b5524'),
    'note_bg':('#fdf4dc','#3a3118'),
    'note_ink':('#9a6700','#f4c77a'),

    'notice':('#1d2939','#2d3945'),        # tooltips and the copy notice: dark in both
    'on_notice':('#ffffff','#e6eaf0'),
    'canvas':('#e2e8f0','#12161b'),        # around the slide
    'tab':('#e2e8f0','#252b34'),           # tabs not chosen
    'knob':('#ffffff','#e6eaf0'),          # slider and switch knobs
    'primary':('#0f7e87','#1d8f98'),       # Build Heatmap and the like, white text
    'primary_hover':('#0b6a73','#26a0a9'),
    'primary_pressed':('#075961','#177980'),
    'primary_off':('#e2e8f0','#29313b'),
    'track':('#eef2f6','#343d49'),         # progress bar track
}
NAMES = {}
for _name,(_light,_) in SHADES.items():
    NAMES.setdefault(_light,_name)

# (part of a style rule's line, light colour, name): where a colour has another job.
STYLE_ROLES = (
    ('QToolTip','#1d2939','notice'),
    ('QLabel#copyNotice','#1d2939','notice'),
    ('QLabel#copyNotice','#ffffff','on_notice'),
    ('QFrame#imageWorkspace','#e2e8f0','canvas'),
    ('QGraphicsView#slideView','#e2e8f0','canvas'),
    ('QTabBar::tab {','#e2e8f0','tab'),
    ('QPushButton#primary','#0f7e87','primary'),
    ('QPushButton#primary','#0b6a73','primary_hover'),
    ('QPushButton#primary','#075961','primary_pressed'),
    ('QPushButton#primary:disabled','#e2e8f0','primary_off'),
    ('QProgressBar {','#eef2f6','track'),
    ('QSlider#opacitySlider::handle','#ffffff','knob'),
)
HEX = re.compile(r'#[0-9a-fA-F]{6}\b')
WHITE_BACKGROUND = re.compile(r'(background(?:-color)?:\s*)white\b')

_dark = False
_light_palette = None
_scheme_set = False


def is_dark():
    return _dark


def shade(colour,name=None):
    """colour, one of the app's light colours (#rrggbb), in the current mode; name
    picks one of its other jobs (SHADES). Unknown colours stay as they are."""
    if name is not None:
        return SHADES[name][1 if _dark else 0]
    if not _dark:
        return colour
    known = NAMES.get(colour.lower())
    return SHADES[known][1] if known else colour


def themed(css):
    """A style sheet written in the light colours, for the current mode."""
    if not _dark:
        return css
    lines = []
    for line in css.split('\n'):
        roles = {colour:name for part,colour,name in STYLE_ROLES if part in line}
        line = WHITE_BACKGROUND.sub(r'\1#ffffff',line)
        lines.append(HEX.sub(lambda found:shade(found.group(0),roles.get(found.group(0).lower())),line))
    return '\n'.join(lines)


def stylesheet():
    """The windows' style sheet (STYLE) in the current mode."""
    return themed(STYLE)


def dark_palette():
    """Qt's palette in the dark colours, for what no style rule colours."""
    palette = G.QPalette()
    roles = {'Window':'page','WindowText':'ink','Base':'card','AlternateBase':'panel','Text':'ink',
             'Button':'card','ButtonText':'ink','BrightText':'on_notice','Highlight':'accent',
             'ToolTipBase':'notice','ToolTipText':'on_notice','PlaceholderText':'disabled',
             'Link':'accent','Light':'card','Midlight':'divider','Mid':'strong_line',
             'Dark':'disabled','Shadow':'muted'}
    for role,name in roles.items():
        palette.setColor(getattr(G.QPalette.ColorRole,role),G.QColor(SHADES[name][1]))
    palette.setColor(G.QPalette.ColorRole.HighlightedText,G.QColor('#102529'))
    for role in ('WindowText','Text','ButtonText'):
        palette.setColor(G.QPalette.ColorGroup.Disabled,getattr(G.QPalette.ColorRole,role),
                         G.QColor(SHADES['disabled'][1]))
    return palette


class ThemeFade(W.QWidget):
    """A picture of the window as it was, fading out over it after a mode change, so
    the whole window changes at once instead of part by part. Only the picture
    fades: the slides and their views are never touched."""
    DURATION_MS = 180

    def __init__(self,window,picture):
        super().__init__(window)
        self.picture = picture
        self.opacity = 1.
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(C.Qt.WA_NoSystemBackground)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.setGeometry(window.rect())
        self.fade = C.QVariantAnimation(self)
        self.fade.setDuration(self.DURATION_MS)
        self.fade.setStartValue(1.)
        self.fade.setEndValue(0.)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.step)
        self.fade.finished.connect(self.finish)
        window.installEventFilter(self)

    def step(self,value):
        self.opacity = float(value)
        self.update()

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setOpacity(self.opacity)
        painter.drawPixmap(0,0,self.picture)
        painter.end()

    def eventFilter(self,watched,event):
        if event.type() in (C.QEvent.Resize,C.QEvent.Hide,C.QEvent.Close):
            self.finish()
        return False

    def finish(self):
        self.fade.stop()
        self.hide()
        window = self.parentWidget()
        if window is not None:
            window.removeEventFilter(self)
            if getattr(window,'theme_fade',None) is self:
                window.theme_fade = None
        self.deleteLater()


def apply_theme(app,dark,*,animated=False):
    """Light or dark mode for the whole app: every window that uses the app's style
    sheet (property themedStyle), Qt's palette, painted controls (they read shade()
    when painting; refresh_theme() redoes what a widget keeps ready-made) and the
    window title bars. animated: each shown window fades from how it looked."""
    global _dark,_light_palette,_scheme_set
    if _light_palette is None:
        _light_palette = G.QPalette(app.palette())   # light mode puts back exactly this
    windows = [top for top in app.topLevelWidgets() if top.property('themedStyle')]
    pictures = {}
    if animated and dark != _dark:
        for window in windows:
            previous = getattr(window,'theme_fade',None)
            if previous is not None:
                previous.finish()
            if window.isVisible():
                pictures[window] = window.grab()
    _dark = bool(dark)
    hints = app.styleHints()
    if _dark and hasattr(hints,'setColorScheme'):
        hints.setColorScheme(C.Qt.ColorScheme.Dark)
        _scheme_set = True
    elif not _dark and _scheme_set and hasattr(hints,'unsetColorScheme'):
        hints.unsetColorScheme()
        _scheme_set = False
    app.setPalette(dark_palette() if _dark else _light_palette)
    css = stylesheet()
    for window in windows:
        window.setStyleSheet(css)
    for widget in app.allWidgets():
        refresh = getattr(widget,'refresh_theme',None)
        if callable(refresh):
            refresh()
        widget.update()
    from title_bar import paint_title_bar
    for top in app.topLevelWidgets():
        if top.isVisible() and isinstance(top,(W.QMainWindow,W.QDialog)):
            paint_title_bar(top)
    for window,picture in pictures.items():
        if not picture.isNull():
            overlay = ThemeFade(window,picture)
            window.theme_fade = overlay
            overlay.show()
            overlay.raise_()
            overlay.fade.start()
