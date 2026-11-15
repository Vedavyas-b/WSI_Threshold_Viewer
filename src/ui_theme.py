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
            if watched.isEnabled():
                watched.setCursor(C.Qt.PointingHandCursor)
            else:
                watched.unsetCursor()
        return False


def use_button_pointer():
    """Install ButtonPointer on the application once."""
    app = W.QApplication.instance()
    if not app.property('buttonPointer'):
        app.installEventFilter(ButtonPointer(app))
        app.setProperty('buttonPointer',True)


STYLE = """
QMainWindow, QTabWidget::pane { background: #f5f7fb; }
QWidget { color: #1d2939; font-family: "Segoe UI"; font-size: 13px; }
QToolBar { background: #ffffff; border: none; border-bottom: 1px solid #e2e8f0; spacing: 4px; padding: 8px 12px; }
QLabel#brand { font-size: 18px; font-weight: 600; color: #1d2939; padding-right: 12px; }
QLabel#version { color: #64748b; font-size: 11px; padding: 2px 8px; background: #f1f5f9; border-radius: 8px; }
QToolButton { background: transparent; border: none; border-radius: 6px; padding: 6px 8px; }
QToolButton:hover { background: #eef6f7; }
QToolButton#sidebarHandle { background: #ffffff; color: #64748b; border: 1px solid #cbd5e1; border-radius: 6px; padding: 0; font-size: 18px; }
QToolButton#sidebarHandle:hover, QToolButton#sidebarHandle:focus { background: #eef6f7; color: #0f7e87; border-color: #0f7e87; }
QToolButton#sidebarHandle:pressed { background: #dceff0; }
QToolBar QToolButton { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; margin-left: 8px; }
QToolBar QToolButton:hover { background: #eef6f7; border-color: #b4d8dc; }
QToolBar QToolButton:pressed { background: #dceff0; }
QToolButton#exportButton { margin-left: 0; }
QToolButton#exportButton::menu-indicator { image: none; width: 0; }
QToolBar QToolButton:focus { border-color: #0f7e87; }
QToolBar QToolButton:disabled { background: #f8fafc; color: #94a3b8; border-color: #e2e8f0; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #e2e8f0; color: #64748b; padding: 9px 8px; margin: 0 6px 0 0; border: 1px solid transparent; border-radius: 7px; min-width: 110px; max-width: 260px; }
QTabBar::tab:selected { background: #ffffff; color: #1d2939; border-color: #cbd5e1; }
QTabBar::tab:hover { background: #f1f5f9; }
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
QMenu#exportMenu::item { padding: 8px 20px 8px 14px; min-width: 190px; margin: 1px 0; }
QWidget#sidebar { background: #ffffff; border-radius: 10px; }
QFrame#imageWorkspace { background: #e2e8f0; border: 1px solid #dce2ea; border-radius: 12px; }
QGraphicsView#slideView { background: #e2e8f0; border: none; outline: none; }
QWidget#slideViewport { border: none; outline: none; }
QGraphicsView#slideView::corner { background: #e2e8f0; border: none; }
QFrame#comparisonDivider { background: #cbd5e1; border: none; }
QLabel#comparisonCaption { color: #334155; font-size: 18px; font-weight: 600; }
QLabel#comparisonThresholds { color: #64748b; font-size: 12px; }
QScrollArea#sidebarScroll { border: none; background: transparent; }
QFrame#section { background: transparent; border: none; }
QLabel#sectionTitle { color: #64748b; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#status { background: #eef8f8; color: #1d2939; border-radius: 8px; padding: 10px; line-height: 1.6; }
QPushButton { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; min-height: 18px; }
QPushButton:hover { background: #eef6f7; border-color: #b4d8dc; }
QPushButton:pressed { background: #dceff0; }
QPushButton:focus { border-color: #0f7e87; }
QPushButton[loaded="true"] { background: #eef8f8; border-color: #b4d8dc; color: #0b5f66; }
QPushButton[loaded="true"]:hover { background: #dceff0; border-color: #b4d8dc; }
QPushButton[loaded="true"]:pressed { background: #dceff0; border-color: #0f7e87; }
QPushButton[loaded="true"]:focus { border-color: #0f7e87; }
QPushButton#inputChip { padding: 2px 10px; border-radius: 11px; font-size: 12px; min-height: 16px; }
QPushButton#inputChip[loaded="true"]:hover { background: #dceff0; border-color: #0f7e87; }
QPushButton#inputChip[loaded="false"] { background: #ffffff; border: 1px dashed #0f7e87; color: #0b5f66; }
QPushButton#inputChip[loaded="false"]:hover { background: #eef6f7; border-style: solid; }
QPushButton#primary { background: #0f7e87; color: white; border: 1px solid #0f7e87; font-weight: 600; }
QPushButton#primary:hover { background: #0b6a73; }
QPushButton#primary:pressed { background: #075961; }
QPushButton:disabled { background: #f8fafc; color: #94a3b8; border-color: #e2e8f0; }
QPushButton#primary:disabled { background: #e2e8f0; color: #94a3b8; border-color: #e2e8f0; }
QDoubleSpinBox, QLineEdit#thresholdField, QLineEdit#nameField { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 9px; selection-background-color: #0f7e87; selection-color: #ffffff; }
QDoubleSpinBox, QLineEdit#thresholdField, QLineEdit#nameField { min-height: 22px; }
QDoubleSpinBox:focus, QLineEdit#thresholdField:focus, QLineEdit#nameField:focus { border-color: #0f7e87; background: white; }
QDoubleSpinBox:disabled, QLineEdit#thresholdField:disabled { color: #94a3b8; background: #f8fafc; border-color: #e2e8f0; }
QCheckBox { spacing: 8px; padding: 3px 0; }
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
QDialog#messageDialog { background: #ffffff; }
QLabel#messageTitle { color: #1d2939; font-size: 16px; font-weight: 600; }
QLabel#messageText { color: #475569; }
QPlainTextEdit#messageDetails { background: #f8fafc; color: #334155; border: 1px solid #e2e8f0; border-radius: 7px; padding: 10px; font-size: 12px; }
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
