"""Shared desktop styling for the WSI viewer."""
STYLE = """
QMainWindow, QTabWidget::pane { background: #f2f2f2; }
QWidget { color: #303030; font-family: "Segoe UI"; font-size: 13px; }
QToolBar { background: #ffffff; border: none; border-bottom: 1px solid #dedede; spacing: 4px; padding: 8px 12px; }
QLabel#brand { font-size: 18px; font-weight: 600; color: #242424; padding-right: 12px; }
QLabel#version { color: #666666; font-size: 11px; padding: 2px 8px; background: #eeeeee; border-radius: 8px; }
QToolButton { background: transparent; border: none; border-radius: 6px; padding: 6px 8px; }
QToolButton:hover { background: #eeeeee; }
QTabWidget::pane { border: none; }
QTabBar::tab { background: #e8e8e8; color: #666666; padding: 9px 8px; margin: 0 6px 0 0; border: 1px solid transparent; border-radius: 7px; min-width: 110px; max-width: 260px; }
QTabBar::tab:selected { background: #ffffff; color: #242424; border-color: #cccccc; }
QTabBar::tab:hover { background: #fafafa; }
QLabel#copyNotice { background: #303030; color: #ffffff; border-radius: 8px; padding: 10px 18px; }
QToolButton#tabClose { background: transparent; border: none; border-radius: 5px; padding: 0; }
QToolButton#tabClose:hover { background: #e2e2e2; }
QToolButton#tabClose:pressed { background: #cccccc; }
QWidget#sidebar { background: #ffffff; border-radius: 10px; }
QFrame#imageWorkspace { background: #e8e8e8; border: 1px solid #dedede; border-radius: 12px; }
QWidget#imageHeader { background: transparent; border-bottom: 1px solid #d5d5d5; }
QGraphicsView#slideView { background: #e8e8e8; border: none; outline: none; }
QWidget#slideViewport { border: none; outline: none; }
QGraphicsView#slideView::corner { background: #e8e8e8; border: none; }
QFrame#comparisonDivider { background: #d5d5d5; border: none; }
QLabel#comparisonCaption { color: #404040; font-size: 18px; font-weight: 600; }
QLabel#comparisonThresholds { color: #666666; font-size: 12px; }
QLabel#imageTitle { font-weight: 600; color: #505050; }
QScrollArea#sidebarScroll { border: none; background: transparent; }
QFrame#section { background: transparent; border: none; }
QLabel#sectionTitle { color: #707070; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#status { background: #f2f2f2; color: #383838; border-radius: 8px; padding: 10px; line-height: 1.6; }
QPushButton { background: #ffffff; border: 1px solid #d8d8d8; border-radius: 6px; padding: 6px 12px; min-height: 18px; }
QPushButton:hover { background: #f5f5f5; border-color: #aaaaaa; }
QPushButton:pressed { background: #e8e8e8; }
QPushButton:focus { border-color: #555555; }
QPushButton[loaded="true"] { background: #e8e8e8; border-color: #bcbcbc; color: #303030; }
QPushButton[loaded="true"]:hover { background: #dedede; border-color: #999999; }
QPushButton[loaded="true"]:pressed { background: #d2d2d2; }
QPushButton[loaded="true"]:focus { border-color: #555555; }
QPushButton#primary { background: #363636; color: white; border: 1px solid #363636; font-weight: 600; }
QPushButton#primary:hover { background: #484848; }
QPushButton#primary:pressed { background: #242424; }
QDoubleSpinBox { background: #fafafa; border: 1px solid #d8d8d8; border-radius: 6px; padding: 5px 9px; selection-background-color: #444444; selection-color: #ffffff; }
QDoubleSpinBox:focus { border-color: #555555; background: white; }
QDoubleSpinBox:disabled { color: #888888; background: #f0f0f0; border-color: #e2e2e2; }
QInputDialog { background: #ffffff; }
QInputDialog QLabel { color: #303030; }
QComboBox { background: #ffffff; color: #303030; border: 1px solid #cccccc; border-radius: 5px; padding: 6px 8px; min-height: 20px; }
QComboBox:hover, QComboBox:focus { border-color: #555555; }
QComboBox QAbstractItemView { background: #ffffff; color: #303030; border: 1px solid #cccccc; selection-background-color: #444444; selection-color: #ffffff; outline: 0; padding: 3px; }
QCheckBox { spacing: 8px; padding: 3px 0; }
QSlider::groove:horizontal { background: #e2e2e2; height: 4px; border-radius: 2px; }
QSlider::sub-page:horizontal { background: #555555; border-radius: 2px; }
QSlider::handle:horizontal { background: white; border: 2px solid #555555; width: 12px; height: 12px; margin: -6px 0; border-radius: 8px; }
QSlider::sub-page:horizontal:disabled { background: #bbbbbb; }
QSlider::handle:horizontal:disabled { border-color: #bbbbbb; }
QProgressBar { background: #eeeeee; border: none; border-radius: 3px; }
QProgressBar::chunk { background: #666666; border-radius: 3px; }
QScrollBar:vertical { background: transparent; width: 8px; margin: 0; }
QScrollBar::handle:vertical { background: #c4c4c4; border-radius: 4px; min-height: 28px; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 8px; margin: 0; }
QScrollBar::handle:horizontal { background: #c4c4c4; border-radius: 4px; min-width: 28px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal { background: transparent; }
QDialog#errorDialog { background: #ffffff; }
QLabel#errorTitle { color: #303030; font-size: 19px; font-weight: 600; }
QPlainTextEdit#errorDetails { background: #f5f5f5; color: #505050; border: 1px solid #e2e2e2; border-radius: 7px; padding: 10px; font-size: 12px; }
QDialog#aboutDialog { background: #ffffff; }
QLabel#aboutTitle { font-size: 18px; font-weight: 600; color: #242424; }
QLabel#aboutDescription { color: #606060; }
QFrame#aboutDivider { background: #e2e2e2; border: none; }
QDialog#keyboardHelp { background: #ffffff; }
QLabel#helpTitle { font-size: 21px; font-weight: 600; color: #242424; }
QLabel#helpMuted { color: #707070; }
QLabel#helpSection { color: #707070; font-size: 11px; font-weight: 600; letter-spacing: 1px; }
QLabel#shortcutKey { background: #f2f2f2; border: 1px solid #e2e2e2; border-radius: 5px; padding: 4px 0; font-size: 12px; }
QLabel#helpNote { background: #f5f5f5; color: #666666; border-radius: 7px; padding: 10px 12px; font-size: 12px; }
QScrollArea#helpScroll { border: none; background: transparent; }
QScrollArea#helpScroll > QWidget > QWidget { background: #ffffff; }
QMessageBox { background-color: #ffffff; color: #303030; }
QMessageBox QLabel { background-color: transparent; color: #303030; }
QMessageBox QPushButton { background-color: #363636; color: #ffffff; border: 1px solid #363636; min-width: 64px; }
QMessageBox QPushButton:hover { background-color: #484848; }
QToolTip { background: #303030; color: white; border: none; padding: 6px; }
"""
