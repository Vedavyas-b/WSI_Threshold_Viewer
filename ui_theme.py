"""Shared desktop styling for the WSI viewer."""
STYLE = """
QMainWindow, QTabWidget::pane { background: #f3f5f8; }
QWidget { color: #263449; font-family: "Segoe UI"; font-size: 13px; }
QToolBar { background: #ffffff; border: none; border-bottom: 1px solid #e1e6ed; spacing: 8px; padding: 12px 16px; }
QLabel#brand { font-size: 18px; font-weight: 600; color: #14253a; padding-right: 24px; }
QLabel#version { color: #718096; font-size: 11px; padding: 2px 8px; background: #edf2f7; border-radius: 8px; }
QToolButton { background: transparent; border: none; border-radius: 6px; padding: 8px 12px; }
QToolButton:hover { background: #edf2f7; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #e9eef4; color: #67768a; padding: 9px 12px; margin: 0 6px 0 0; border: 1px solid transparent; border-radius: 7px; min-width: 80px; max-width: 250px; }
QTabBar::tab:selected { background: #ffffff; color: #126e76; border-color: #d8e4e8; }
QTabBar::tab:hover { background: #f8fafc; }
QToolButton#tabClose { background: transparent; border: none; border-radius: 5px; padding: 0; }
QToolButton#tabClose:hover { background: #e0e7ee; }
QToolButton#tabClose:pressed { background: #cbd6e0; }
QWidget#sidebar { background: #ffffff; border-radius: 10px; }
QScrollArea#sidebarScroll { border: none; background: transparent; }
QFrame#section { background: transparent; border: none; }
QLabel#sectionTitle { color: #778398; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#status { background: #f0f6f7; color: #234951; border-radius: 8px; padding: 14px; line-height: 1.6; }
QPushButton { background: #ffffff; border: 1px solid #dce3eb; border-radius: 6px; padding: 6px 12px; min-height: 18px; }
QPushButton:hover { background: #f3f7fa; border-color: #acbdcd; }
QPushButton:pressed { background: #e8eef4; }
QPushButton:focus { border-color: #16838b; }
QPushButton[loaded="true"] { background: #e7f3ec; border-color: #c4dfce; color: #276342; }
QPushButton[loaded="true"]:hover { background: #daeddf; border-color: #96c8aa; }
QPushButton[loaded="true"]:pressed { background: #cce5d5; }
QPushButton[loaded="true"]:focus { border-color: #38875b; }
QPushButton#primary { background: #137d85; color: white; border: 1px solid #137d85; font-weight: 600; }
QPushButton#primary:hover { background: #106c73; }
QPushButton#primary:pressed { background: #0b5960; }
QDoubleSpinBox { background: #f7f9fc; border: 1px solid #dde4ed; border-radius: 6px; padding: 5px 9px; selection-background-color: #137d85; }
QDoubleSpinBox:focus { border-color: #16838b; background: white; }
QDoubleSpinBox:disabled { color: #8e9aab; background: #f1f3f6; border-color: #e8ecf1; }
QInputDialog { background: #ffffff; }
QInputDialog QLabel { color: #263449; }
QComboBox { background: #ffffff; color: #263449; border: 1px solid #cbd5e1; border-radius: 5px; padding: 6px 8px; min-height: 20px; }
QComboBox:hover, QComboBox:focus { border-color: #16838b; }
QComboBox QAbstractItemView { background: #ffffff; color: #263449; border: 1px solid #cbd5e1; selection-background-color: #137d85; selection-color: #ffffff; outline: 0; padding: 3px; }
QCheckBox { spacing: 8px; padding: 3px 0; }
QSlider::groove:horizontal { background: #e2e8f0; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #16838b; border-radius: 2px; }
QSlider::handle:horizontal { background: white; border: 2px solid #16838b; width: 12px; height: 12px; margin: -6px 0; border-radius: 8px; }
QSlider::sub-page:horizontal:disabled { background: #b5c1ce; }
QSlider::handle:horizontal:disabled { border-color: #b5c1ce; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #c5cfdc; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }
QScrollBar::handle:horizontal { background: #c5cfdc; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QMessageBox { background-color: #ffffff; color: #263449; }
QMessageBox QLabel { background-color: transparent; color: #263449; }
QMessageBox QPushButton { background-color: #137d85; color: #ffffff; border: 1px solid #137d85; min-width: 64px; }
QMessageBox QPushButton:hover { background-color: #106c73; }
QToolTip { background: #233449; color: white; border: none; padding: 6px; }
"""
