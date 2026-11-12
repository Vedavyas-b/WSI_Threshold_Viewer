"""Shared desktop styling for the WSI viewer."""
STYLE = """
QMainWindow, QTabWidget::pane { background: #f5f7fb; }
QWidget { color: #1d2939; font-family: "Segoe UI"; font-size: 13px; }
QToolBar { background: #ffffff; border: none; border-bottom: 1px solid #e2e8f0; spacing: 4px; padding: 8px 12px; }
QLabel#brand { font-size: 18px; font-weight: 600; color: #1d2939; padding-right: 12px; }
QLabel#version { color: #64748b; font-size: 11px; padding: 2px 8px; background: #f1f5f9; border-radius: 8px; }
QToolButton { background: transparent; border: none; border-radius: 6px; padding: 6px 8px; }
QToolButton:hover { background: #eef6f7; }
QToolBar QToolButton { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 6px; padding: 6px 12px; margin-left: 8px; }
QToolBar QToolButton:hover { background: #eef6f7; border-color: #b4d8dc; }
QToolBar QToolButton:pressed { background: #dceff0; }
QToolBar QToolButton:focus { border-color: #0f7e87; }
QToolBar QToolButton:disabled { background: #f8fafc; color: #94a3b8; border-color: #e2e8f0; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #e2e8f0; color: #64748b; padding: 9px 8px; margin: 0 6px 0 0; border: 1px solid transparent; border-radius: 7px; min-width: 110px; max-width: 260px; }
QTabBar::tab:selected { background: #ffffff; color: #1d2939; border-color: #cbd5e1; }
QTabBar::tab:hover { background: #f1f5f9; }
QLabel#copyNotice { background: #1d2939; color: #ffffff; border-radius: 8px; padding: 10px 18px; }
QToolButton#tabClose { background: transparent; border: none; border-radius: 5px; padding: 0; }
QToolButton#tabClose:hover { background: #eef6f7; }
QToolButton#tabClose:pressed { background: #dceff0; }
QWidget#sidebar { background: #ffffff; border-radius: 10px; }
QFrame#imageWorkspace { background: #e2e8f0; border: 1px solid #dce2ea; border-radius: 12px; }
QWidget#imageHeader { background: transparent; border-bottom: 1px solid #cbd5e1; }
QGraphicsView#slideView { background: #e2e8f0; border: none; outline: none; }
QWidget#slideViewport { border: none; outline: none; }
QGraphicsView#slideView::corner { background: #e2e8f0; border: none; }
QFrame#comparisonDivider { background: #cbd5e1; border: none; }
QLabel#comparisonCaption { color: #334155; font-size: 18px; font-weight: 600; }
QLabel#comparisonThresholds { color: #64748b; font-size: 12px; }
QLabel#imageTitle { font-weight: 600; color: #334155; }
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
QPushButton#primary { background: #0f7e87; color: white; border: 1px solid #0f7e87; font-weight: 600; }
QPushButton#primary:hover { background: #0b6a73; }
QPushButton#primary:pressed { background: #075961; }
QPushButton:disabled { background: #f8fafc; color: #94a3b8; border-color: #e2e8f0; }
QPushButton#primary:disabled { background: #e2e8f0; color: #94a3b8; border-color: #e2e8f0; }
QDoubleSpinBox, QLineEdit#thresholdField { background: #ffffff; border: 1px solid #cbd5e1; border-radius: 6px; padding: 5px 9px; selection-background-color: #0f7e87; selection-color: #ffffff; }
QDoubleSpinBox:focus, QLineEdit#thresholdField:focus { border-color: #0f7e87; background: white; }
QDoubleSpinBox:disabled, QLineEdit#thresholdField:disabled { color: #94a3b8; background: #f8fafc; border-color: #e2e8f0; }
QInputDialog { background: #ffffff; }
QInputDialog QLabel { color: #1d2939; }
QComboBox { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; border-radius: 5px; padding: 6px 8px; min-height: 20px; }
QComboBox:hover, QComboBox:focus { border-color: #0f7e87; }
QComboBox QAbstractItemView { background: #ffffff; color: #1d2939; border: 1px solid #cbd5e1; selection-background-color: #0f7e87; selection-color: #ffffff; outline: 0; padding: 3px; }
QCheckBox { spacing: 8px; padding: 3px 0; }
QSlider::groove:horizontal { background: #e2e2e2; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #555555; border-radius: 2px; }
QSlider::handle:horizontal { background: white; border: 2px solid #555555; width: 12px; height: 12px; margin: -6px 0; border-radius: 8px; }
QSlider::sub-page:horizontal:disabled { background: #bbbbbb; }
QSlider::handle:horizontal:disabled { border-color: #bbbbbb; }
QProgressBar { background: #eeeeee; border: none; border-radius: 3px; }
QProgressBar::chunk { background: #666666; border-radius: 3px; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #cbd5e1; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }
QScrollBar::handle:horizontal { background: #cbd5e1; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QDialog#errorDialog { background: #ffffff; }
QLabel#errorTitle { color: #b42318; font-size: 19px; font-weight: 600; }
QPlainTextEdit#errorDetails { background: #f8fafc; color: #334155; border: 1px solid #e2e8f0; border-radius: 7px; padding: 10px; font-size: 12px; }
QDialog#aboutDialog { background: #ffffff; }
QLabel#aboutTitle { font-size: 18px; font-weight: 600; color: #1d2939; }
QLabel#aboutDescription { color: #64748b; }
QFrame#aboutDivider { background: #eef2f6; border: none; }
QDialog#keyboardHelp { background: #ffffff; }
QLabel#helpTitle { font-size: 21px; font-weight: 600; color: #1d2939; }
QLabel#helpMuted { color: #64748b; }
QLabel#helpSection { color: #64748b; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#shortcutKey { background: #f1f5f9; color: #334155; border: 1px solid #e2e8f0; border-radius: 5px; padding: 4px 0; font-size: 12px; }
QLabel#helpNote { background: #eef8f8; color: #334155; border-radius: 7px; padding: 10px 12px; font-size: 12px; }
QScrollArea#helpScroll { border: none; background: transparent; }
QScrollArea#helpScroll > QWidget > QWidget { background: #ffffff; }
QMessageBox { background-color: #ffffff; color: #1d2939; }
QMessageBox QLabel { background-color: transparent; color: #64748b; }
QMessageBox QPushButton { background-color: #0f7e87; color: #ffffff; border: 1px solid #0f7e87; min-width: 64px; }
QMessageBox QPushButton:hover { background-color: #0b6a73; }
QToolTip { background: #1d2939; color: white; border: none; padding: 6px; }
"""
