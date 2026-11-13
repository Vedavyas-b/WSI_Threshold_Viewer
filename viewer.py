import csv
import json
import logging
import sys
import argparse
import traceback
from datetime import datetime
from pathlib import Path
import numpy as np
import cv2
from PIL import Image
from PIL.PngImagePlugin import PngInfo
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from app_logging import NOTE, setup_logging
from engine import reconstruct, render, scores
from ui_theme import STYLE

LOG = logging.getLogger('app')
LOAD_LOG = logging.getLogger('app.load')
BUILD_LOG = logging.getLogger('app.build')
RENDER_LOG = logging.getLogger('app.render')
SAVE_LOG = logging.getLogger('app.save')
EXPORT_LOG = logging.getLogger('app.export')
LOG_FILE = None   # Set at startup; shown in About.


# Study-wide settings remain part of reconstruction, scoring and export.
MAPPING_PARAMETERS = {
    'Patch size': 224,
    'Stride': 112,
    'Analysis magnification': 40.,
    'Mask magnification': 2.5,
}
KEYBOARD_STEP = 1
ANOMALY_CUTOFF = .25
INPUT_NAMES = {'base':'Base image','mask':'Tissue mask','csv':'Mapping CSV'}
IMAGE_EXTENSIONS = {'.png','.jpg','.jpeg','.tif','.tiff'}
DEFAULT_WINDOW_SIZE = (1400,940)
APP_NAME = 'WSI Anomaly Heatmap Visualizer'
APP_VERSION = '1.1.1-dev.1'


def resource_path(relative_path):
    """Resolve bundled assets in both source previews and PyInstaller builds."""
    root = Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
    return root/relative_path


def read_image(path,mode):
    with Image.open(path) as image:
        return np.array(image.convert(mode))


def local_setting(key):
    """A machine-specific value from the gitignored local_paths.json, or ''.

    A "<key>_windows" or "<key>_linux" entry is preferred over the plain key.
    """
    try:
        settings = json.loads((Path(__file__).resolve().parent/'local_paths.json').read_text(encoding='utf-8'))
    except (OSError,ValueError):
        return ''
    if not isinstance(settings,dict):
        return ''
    platform = 'windows' if sys.platform.startswith('win') else 'linux'
    for name in (f'{key}_{platform}',key):
        value = settings.get(name,'')
        if isinstance(value,str) and value.strip() and not value.strip().startswith('<'):
            return value.strip()
    return ''


def find_study(folder):
    """The first base image, tissue mask and mapping CSV in folder that share a WSI name."""
    files = sorted(path for path in Path(folder).iterdir() if path.is_file())
    images = [path for path in files if path.suffix.lower() in IMAGE_EXTENSIONS]
    for csv_path in (path for path in files if path.suffix.lower() == '.csv'):
        study = input_slide_id(csv_path,'csv')
        masks = [path for path in images if slide_name(path).lower().endswith('_mask')
                 and input_slide_id(path,'mask') == study]
        bases = [path for path in images if not slide_name(path).lower().endswith('_mask')
                 and input_slide_id(path,'base') == study]
        if masks and bases:
            return {'base':str(bases[0]),'mask':str(masks[0]),'csv':str(csv_path)}
    return None


def default_window_size(available):
    """The preferred window size, shrunk to 90% of the usable screen area when needed."""
    width,height = DEFAULT_WINDOW_SIZE
    return C.QSize(min(width,int(available.width()*.9)),min(height,int(available.height()*.9)))


def show_preview_window(window,geometry=None):
    if geometry and '-dev' in APP_VERSION and not getattr(sys,'frozen',False):
        if not window.restoreGeometry(C.QByteArray.fromBase64(geometry.encode('ascii'))):
            LOG.warning('Could not restore the window size and position after Refresh Preview; using the default size')
    if window.isMaximized():
        window.showMaximized()
    else:
        window.show()


def slide_name(path):
    name = Path(path).name
    extensions = {'.png', '.jpg', '.jpeg', '.tif', '.tiff', '.svs', '.ndpi',
                  '.mrxs', '.vsi', '.scn', '.bif', '.czi', '.qptiff', '.webp', '.bmp'}
    while Path(name).suffix.lower() in extensions:
        name = Path(name).stem
    return name


def input_slide_id(path,kind):
    # Only remove known format suffixes and the mask's conventional marker.
    name = Path(path).name
    if kind == 'csv' and Path(name).suffix.lower() == '.csv':
        name = Path(name).stem
    name = slide_name(name)
    if kind == 'mask' and name.lower().endswith('_mask'):
        name = slide_name(name[:-5])
    return name.casefold()


def validate_slide_names(paths):
    identities = {kind: input_slide_id(path,kind) for kind,path in paths.items()}
    if any(not value for value in identities.values()) or len(set(identities.values())) > 1:
        files = '\n'.join(f'{kind}: {Path(path).name}' for kind,path in paths.items())
        raise ValueError('WSI names must match. Select a base image, tissue mask and mapping CSV '
                         'from the same WSI.\n\n' + files)


def validate_mapping_csv(path):
    with open(path,newline='',encoding='utf-8-sig') as handle:
        reader = csv.DictReader(handle)
        if not {'Imgs','distance','Labels'} <= set(reader.fieldnames or []):
            raise ValueError('CSV requires Imgs, distance and Labels columns.')
        if next(reader,None) is None:
            raise ValueError('CSV contains no patches.')


class Signals(C.QObject):
    done = C.Signal(object)
    error = C.Signal(str,str)       # message for the user, full traceback for the log
    progress = C.Signal(float)      # fraction done, 0 to 1


class Job(C.QRunnable):
    """Run function in the thread pool. With progress=True, function receives a
    callback to report the fraction done."""
    def __init__(self, function, progress=False):
        super().__init__()
        self.function = function
        self.reports_progress = progress
        self.signals = Signals()

    def run(self):
        try:
            if self.reports_progress:
                result = self.function(self.signals.progress.emit)
            else:
                result = self.function()
            self.signals.done.emit(result)
        except Exception as exc:
            self.signals.error.emit(str(exc),traceback.format_exc())


class ToggleSwitch(W.QCheckBox):
    """A styled switch retaining QCheckBox signals and keyboard accessibility."""
    def __init__(self,text):
        super().__init__(text)
        self.setCursor(C.Qt.PointingHandCursor)
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.setAttribute(C.Qt.WA_Hover)
        self.setMinimumHeight(30)
        # One number drives the knob position and track colour: 0 = off, 1 = on.
        self.knob = 0.
        self.slide = C.QVariantAnimation(self)
        self.slide.setDuration(160)
        self.slide.setEasingCurve(C.QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self.set_knob)
        self.toggled.connect(self.slide_to)

    def set_knob(self,value):
        self.knob = float(value)
        self.update()

    def slide_to(self,checked):
        self.slide.stop()
        if not self.isVisible():
            # Changed while hidden: show the final position without animating.
            self.set_knob(1. if checked else 0.)
            return
        self.slide.setStartValue(self.knob)
        self.slide.setEndValue(1. if checked else 0.)
        self.slide.start()

    def sizeHint(self):
        return C.QSize(48+self.fontMetrics().horizontalAdvance(self.text())+4,30)

    def minimumSizeHint(self):
        return self.sizeHint()

    def hitButton(self,pos):
        return self.rect().contains(pos)

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        if self.slide.state() != C.QAbstractAnimation.Running:
            self.knob = 1. if self.isChecked() else 0.
        y = (self.height()-20)/2
        track = C.QRectF(1,y,34,20)
        if not self.isEnabled():
            off,on = '#e2e8f0','#e2e8f0'
        elif self.underMouse():
            off,on = '#94a3b8','#0b6a73'
        else:
            off,on = '#cbd5e1','#0f7e87'
        # Blend the track colour from off to on by the knob position.
        off,on = G.QColor(off),G.QColor(on)
        color = G.QColor.fromRgbF(*(a+(b-a)*self.knob for a,b in zip(off.getRgbF()[:3],on.getRgbF()[:3])))
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(track,10,10)
        painter.setBrush(G.QColor('#ffffff'))
        painter.drawEllipse(C.QRectF(4+14*self.knob,y+3,14,14))
        painter.setPen(G.QColor('#1d2939' if self.isEnabled() else '#94a3b8'))
        painter.setFont(self.font())
        painter.drawText(self.rect().adjusted(48,0,-2,0),C.Qt.AlignLeft | C.Qt.AlignVCenter,self.text())
        painter.end()


class NumberField(W.QDoubleSpinBox):
    def __init__(self):
        super().__init__()
        self.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        self.allow_wheel_changes = True
        self.focus_after_enter = None

    def keyPressEvent(self,event):
        super().keyPressEvent(event)
        if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter) and self.focus_after_enter is not None:
            # Enter already committed the value; focus loss must not apply it twice.
            blocker = C.QSignalBlocker(self)
            self.focus_after_enter.setFocus(C.Qt.OtherFocusReason)

    def wheelEvent(self,event):
        if not self.allow_wheel_changes:
            event.ignore()
            return
        super().wheelEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Qt's styled NoButtons layout can collapse the editor to one pixel.
        self.lineEdit().setGeometry(self.rect().adjusted(10,5,-10,-5))

    def showEvent(self,event):
        super().showEvent(event)
        self.lineEdit().setGeometry(self.rect().adjusted(10,5,-10,-5))


class ThresholdField(W.QLineEdit):
    """A number entry that starts empty and shows an example placeholder."""
    valueChanged = C.Signal(object)
    committed = C.Signal()

    def __init__(self,placeholder,maximum):
        super().__init__()
        self.setObjectName('thresholdField')
        self.setPlaceholderText(placeholder)
        palette = self.palette()
        palette.setColor(G.QPalette.PlaceholderText,G.QColor('#94a3b8'))
        self.setPalette(palette)
        validator = G.QDoubleValidator(0,maximum,3,self)
        validator.setNotation(G.QDoubleValidator.StandardNotation)
        validator.setLocale(C.QLocale.c())
        self.setValidator(validator)
        self.maximum = maximum
        self.current = None
        self.focus_after_enter = None
        self.partner = None

    def value(self):
        """The committed threshold, or None when the field is empty."""
        return self.current

    def setValue(self,value):
        if value is not None:
            # Always a float, however it was set, so exports read the same.
            value = round(min(max(float(value),0.),self.maximum),3)
        self.setText('' if value is None else f'{value:g}')
        if value != self.current:
            self.current = value
            self.valueChanged.emit(value)

    def commit(self,force=False):
        text = self.text().strip()
        try:
            value = float(text) if text else None
        except ValueError:
            value = self.current
        previous = self.current
        self.setValue(value)
        if force or self.current != previous:
            self.committed.emit()

    def keyPressEvent(self,event):
        super().keyPressEvent(event)
        if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter):
            self.commit(force=True)
            # Move to the other threshold while it is empty; otherwise return to the image.
            target = self.focus_after_enter
            if self.partner is not None and self.partner.value() is None and self.partner.isEnabled():
                target = self.partner
            if target is not None:
                # Enter already committed the value; focus loss must not apply it twice.
                blocker = C.QSignalBlocker(self)
                target.setFocus(C.Qt.OtherFocusReason)

    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        self.commit()


class View(W.QGraphicsView):
    zoom_changed = C.Signal(float)
    navigation_changed = C.Signal()
    activated = C.Signal()

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(False)
        self.setObjectName('slideView')
        self.viewport().setObjectName('slideViewport')
        self.setFrameShape(W.QFrame.NoFrame)
        self.setBackgroundBrush(G.QColor('#e2e8f0'))
        self.setScene(W.QGraphicsScene(self))
        self.item = self.scene().addPixmap(G.QPixmap())
        self.overlay_item = self.scene().addPixmap(G.QPixmap())
        self.overlay_item.setZValue(1)
        self.overlay_source = None
        self.setDragMode(W.QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(W.QGraphicsView.AnchorUnderMouse)
        self.setRenderHint(G.QPainter.SmoothPixmapTransform)
        self.zoom_point = None
        self.zoom_press_position = None
        self.notice = None
        self.auto_fit = True
        self.fit_timer = C.QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self.fit_to_viewport)
        self.horizontalScrollBar().valueChanged.connect(lambda value:self.navigation_changed.emit())
        self.verticalScrollBar().valueChanged.connect(lambda value:self.navigation_changed.emit())

    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.activated.emit()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if getattr(self,'auto_fit',False):
            self.fit_timer.start(0)

    def showEvent(self,event):
        super().showEvent(event)
        if self.auto_fit:
            self.fit_timer.start(0)

    def fit_to_viewport(self):
        if not self.auto_fit or self.item.pixmap().isNull():
            return
        self.fitInView(self.item,C.Qt.KeepAspectRatio)
        self.zoom_changed.emit(self.transform().m11()*100)
        self.navigation_changed.emit()

    def mousePressEvent(self,event):
        self.activated.emit()
        if event.button() == C.Qt.LeftButton:
            self.zoom_press_position = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button() == C.Qt.LeftButton and self.zoom_press_position is not None:
            position = event.position().toPoint()
            if (position-self.zoom_press_position).manhattanLength() < W.QApplication.startDragDistance():
                point = self.mapToScene(position)
                if not self.item.pixmap().isNull() and self.item.sceneBoundingRect().contains(point):
                    self.zoom_point = point
                    self.navigation_changed.emit()
            self.zoom_press_position = None
        super().mouseReleaseEvent(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.item.pixmap().isNull():
            painter = G.QPainter(self.viewport())
            painter.setPen(G.QColor('#64748b'))
            painter.setFont(G.QFont('Segoe UI',18))
            rect = self.viewport().rect()
            painter.drawText(rect.adjusted(20,-18,-20,-18),C.Qt.AlignCenter,'Your Slide Workspace')
            painter.setFont(G.QFont('Segoe UI',11))
            painter.drawText(rect.adjusted(20,18,-20,18),C.Qt.AlignCenter,'Load a base image, tissue mask and mapping CSV to begin.')
            painter.end()
        elif self.notice:
            self.paint_notice(*self.notice)

    def set_notice(self,title=None,text=None):
        """Show a centred card over a lightly shaded slide, or clear it."""
        notice = (title,text) if title else None
        if notice != self.notice:
            self.notice = notice
            self.viewport().update()

    def paint_notice(self,title,text):
        painter = G.QPainter(self.viewport())
        painter.setRenderHint(G.QPainter.Antialiasing)
        rect = self.viewport().rect()
        painter.fillRect(rect,G.QColor(29,41,57,46))
        font = G.QFont('Segoe UI',11)
        painter.setFont(font)
        metrics = G.QFontMetrics(font)
        width = min(rect.width()-32,max(metrics.horizontalAdvance(title),metrics.horizontalAdvance(text))+56)
        height = metrics.height()*2+30
        card = C.QRectF(rect.center().x()-width/2,rect.center().y()-height/2,width,height)
        painter.setPen(G.QPen(G.QColor('#dce2ea'),1))
        painter.setBrush(G.QColor(255,255,255,235))
        painter.drawRoundedRect(card,10,10)
        text_rect = card.adjusted(12,15,-12,-15)
        painter.setPen(G.QColor('#334155'))
        painter.drawText(text_rect,C.Qt.AlignHCenter | C.Qt.AlignTop,title)
        painter.setPen(G.QColor('#64748b'))
        painter.drawText(text_rect,C.Qt.AlignHCenter | C.Qt.AlignBottom,metrics.elidedText(text,C.Qt.ElideRight,int(text_rect.width())))
        painter.end()

    @staticmethod
    def pixmap_from(array):
        h,w,_ = array.shape
        image = G.QImage(array.data,w,h,array.strides[0],G.QImage.Format_RGB888).copy()
        return G.QPixmap.fromImage(image)

    def display(self, array, fit=False, pixmap=None):
        # Pass an existing pixmap of the same image to share it without copying.
        self.zoom_point = None
        self.zoom_press_position = None
        self.item.setPixmap(pixmap if pixmap is not None else self.pixmap_from(array))
        self.clear_overlay()
        self.scene().setSceneRect(self.item.boundingRect())
        if fit:
            self.fit()
        else:
            self.zoom_changed.emit(self.transform().m11()*100)

    def clear_overlay(self):
        self.overlay_item.setPixmap(G.QPixmap())
        self.overlay_source = None
        self.set_overlay_visible(False)

    def cache_overlay(self,array,visible,pixmap=None):
        # Convert only when the heatmap array changed; pixmap shares an existing one.
        if array is not self.overlay_source or self.overlay_item.pixmap().isNull():
            self.overlay_item.setPixmap(pixmap if pixmap is not None else self.pixmap_from(array))
            self.overlay_source = array
        self.set_overlay_visible(visible)

    def set_overlay_visible(self,visible):
        # The heatmap image already contains the base image, so the base layer
        # underneath is hidden while it shows instead of being painted twice.
        shown = visible and not self.overlay_item.pixmap().isNull()
        self.overlay_item.setVisible(shown)
        self.item.setVisible(not shown)

    def fit(self):
        self.zoom_point = None
        self.auto_fit = True
        self.fit_to_viewport()
        # Refit after pending layout and scrollbar changes have settled.
        self.fit_timer.start(0)

    def set_zoom_percentage(self,percentage):
        if self.item.pixmap().isNull() or not np.isfinite(percentage) or not .1 <= percentage <= 10000:
            return
        self.auto_fit = False
        self.fit_timer.stop()
        center = self.zoom_point if self.zoom_point is not None else self.mapToScene(self.viewport().rect().center())
        self.scale(percentage/(self.transform().m11()*100),percentage/(self.transform().m11()*100))
        self.centerOn(center)
        # Scrollbars may appear after zooming and change the viewport size.
        # Centre the chosen location again once that layout change is applied.
        if self.zoom_point is not None:
            C.QTimer.singleShot(0,self,lambda:self.centerOn(center)
                               if self.zoom_point == center and abs(self.transform().m11()*100-percentage)<1e-8 else None)
        self.zoom_changed.emit(self.transform().m11()*100)
        self.navigation_changed.emit()

    def wheelEvent(self,event):
        self.activated.emit()
        if not (event.modifiers() & C.Qt.ControlModifier):
            # Touchpads can provide precise pixel deltas in both directions.
            # Fall back to wheel steps on devices that supply angle deltas.
            delta = event.pixelDelta()
            if delta.isNull():
                angle = event.angleDelta()
                delta = C.QPoint(round(angle.x()/120*self.horizontalScrollBar().singleStep()*3),
                                 round(angle.y()/120*self.verticalScrollBar().singleStep()*3))
            if event.modifiers() & C.Qt.ShiftModifier and delta.x() == 0:
                delta = C.QPoint(delta.y(),0)
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-delta.y())
            event.accept()
            return
        if event.angleDelta().y() == 0:
            event.accept()
            return
        factor = 1.2 if event.angleDelta().y()>0 else 1/1.2
        if .001 < self.transform().m11()*factor < 100:
            self.auto_fit = False
            self.fit_timer.stop()
            self.scale(factor,factor)
            if not self.item.pixmap().isNull():
                self.zoom_changed.emit(self.transform().m11()*100)
                self.navigation_changed.emit()
        event.accept()


class Tab(W.QWidget):
    def __init__(self, window):
        super().__init__()
        self.window = window
        self.paths = {}
        self.base = self.mask = self.distance = self.blur = self.composite = None
        self.overlay_composite = None
        self.overlay_revision = -1
        self.busy = False
        self.immediate_preview_pending = False
        self.revision = 0
        self.input_revision = 0
        self.job = None
        self.overlay_b = None
        self.cache_key_a = self.cache_key_b = None
        self.comparison_initialized = False
        self.syncing_views = False
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(0,4,0,0)
        layout.setSpacing(16)
        self.view = View()
        self.view_b = View()
        self.active_view = self.view
        workspace_frame = W.QFrame()
        workspace_frame.setObjectName('imageWorkspace')
        workspace_layout = W.QVBoxLayout(workspace_frame)
        workspace_layout.setContentsMargins(6,6,6,6)
        workspace_layout.setSpacing(0)
        workspace_layout.addWidget(self.add_zoom_controls())
        image_row = W.QHBoxLayout()
        image_row.setSpacing(8)
        self.image_labels = []
        self.image_details = []
        self.image_headers = []
        self.image_frames = []
        for name,view in [('Setting A',self.view),('Setting B',self.view_b)]:
            frame = W.QWidget()
            column = W.QVBoxLayout(frame)
            column.setContentsMargins(0,0,0,0)
            column.setSpacing(6)
            caption = W.QWidget()
            caption.setFixedHeight(68)
            caption_layout = W.QVBoxLayout(caption)
            caption_layout.setContentsMargins(8,8,8,8)
            caption_layout.setSpacing(3)
            caption_layout.addStretch()
            label = W.QLabel(name)
            label.setObjectName('comparisonCaption')
            label.setAlignment(C.Qt.AlignCenter)
            caption_layout.addWidget(label)
            details = W.QLabel()
            details.setObjectName('comparisonThresholds')
            details.setAlignment(C.Qt.AlignCenter)
            caption_layout.addWidget(details)
            caption_layout.addStretch()
            caption.hide()
            column.addWidget(caption)
            self.image_headers.append(caption)
            self.image_details.append(details)
            column.addWidget(view,1)
            if self.image_frames:
                self.comparison_divider = W.QFrame()
                self.comparison_divider.setObjectName('comparisonDivider')
                self.comparison_divider.setFrameShape(W.QFrame.NoFrame)
                self.comparison_divider.setFixedWidth(1)
                self.comparison_divider.hide()
                image_row.addWidget(self.comparison_divider)
            image_row.addWidget(frame,1)
            self.image_labels.append(label)
            self.image_frames.append(frame)
            view.activated.connect(lambda v=view:self.set_active_view(v))
            view.navigation_changed.connect(lambda v=view:self.sync_views(v))
        self.image_frames[1].hide()
        workspace_layout.addLayout(image_row,1)
        layout.addWidget(workspace_frame,1)
        panel = W.QWidget()
        panel.setObjectName('sidebar')
        self.panel_layout = W.QVBoxLayout(panel)
        self.panel_layout.setContentsMargins(14,14,14,14)
        self.panel_layout.setSpacing(18)
        scroll = W.QScrollArea()
        scroll.setObjectName('sidebarScroll')
        scroll.setWidgetResizable(True)
        scroll.setFixedWidth(340)
        scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        scroll.setWidget(panel)
        layout.addWidget(scroll)
        self.section('Inputs')
        self.upload_buttons = {}
        for key,title in [('base','Load Base Image'),('mask','Load Tissue Mask'),('csv','Load Mapping CSV')]:
            button = W.QPushButton(title)
            button.clicked.connect(lambda checked=False,k=key:self.load(k))
            button.setProperty('loaded',False)
            button.setAccessibleName(title + ': no file loaded')
            self.upload_buttons[key] = button
            self.form.addWidget(button)
        self.section('Heatmap')
        self.setting_a_label = W.QLabel('SETTING A')
        self.setting_a_label.setObjectName('helpSection')
        self.setting_a_label.hide()
        self.form.addWidget(self.setting_a_label)
        self.lower = self.threshold('Lower Threshold','e.g. 500',1e9)
        self.upper = self.threshold('Upper Threshold','e.g. 580',1e11)
        main_form = self.form
        self.setting_b_group = W.QWidget()
        self.form = W.QVBoxLayout(self.setting_b_group)
        self.form.setContentsMargins(0,8,0,8)
        self.form.setSpacing(6)
        label_b = W.QLabel('SETTING B')
        label_b.setObjectName('helpSection')
        self.form.addWidget(label_b)
        self.lower_b = self.threshold('Lower Threshold','e.g. 500',1e9)
        self.upper_b = self.threshold('Upper Threshold','e.g. 580',1e11)
        main_form.addWidget(self.setting_b_group)
        self.setting_b_group.hide()
        self.form = main_form
        for spin in (self.lower,self.upper,self.lower_b,self.upper_b):
            spin.focus_after_enter = self.view_b if spin in (self.lower_b,self.upper_b) else self.view
            spin.committed.connect(self.apply_thresholds)
        for first,second in ((self.lower,self.upper),(self.lower_b,self.upper_b)):
            first.partner,second.partner = second,first
        self.opacity = self.number('Overlay Opacity',.6,0,1,.05)
        self.opacity.allow_wheel_changes = False
        self.opacity.setKeyboardTracking(False)
        self.opacity.focus_after_enter = self.view
        self.opacity.editingFinished.connect(self.apply_opacity)
        self.show_overlay = ToggleSwitch('Show Overlay (H)')
        self.show_overlay.setChecked(True)
        self.form.addWidget(self.show_overlay)
        self.form.addSpacing(2)
        self.build_button = W.QPushButton('Build Heatmap')
        self.build_button.setObjectName('primary')
        self.build_button.setMinimumHeight(24)
        self.build_button.clicked.connect(self.build)
        self.form.addWidget(self.build_button)
        self.lower.valueChanged.connect(self.schedule)
        self.upper.valueChanged.connect(self.schedule)
        self.lower_b.valueChanged.connect(self.schedule)
        self.upper_b.valueChanged.connect(self.schedule)
        self.opacity.valueChanged.connect(self.schedule)
        self.show_overlay.toggled.connect(self.toggle_overlay)
        self.timer = C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(180)
        self.timer.timeout.connect(self.preview)
        self.section('Results')
        self.status = W.QLabel('Load a matching base image, tissue mask and mapping CSV.')
        self.status.setObjectName('status')
        self.status.setTextFormat(C.Qt.PlainText)
        self.status.setWordWrap(True)
        self.status.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        self.form.addWidget(self.status)
        self.processing_label = W.QLabel()
        self.processing_label.setWordWrap(True)
        self.form.addWidget(self.processing_label)
        self.processing_bar = W.QProgressBar()
        self.processing_bar.setRange(0,0)
        self.processing_bar.setTextVisible(False)
        self.processing_bar.setFixedHeight(6)
        self.form.addWidget(self.processing_bar)
        self.processing_label.hide()
        self.processing_bar.hide()
        self.processing_clock = C.QElapsedTimer()
        self.processing_timer = C.QTimer(self)
        self.processing_timer.setInterval(100)
        self.processing_timer.timeout.connect(self.update_processing)
        self.panel_layout.addStretch()
        self.update_controls()

    def has_heatmap(self):
        return self.overlay_composite is not None

    def update_threshold_prompts(self):
        """Once the distance map is ready, ask for missing thresholds: a card over
        each image without them, and Build Heatmap waits until they are entered."""
        ready = self.distance is not None
        missing = []
        for name,view,lower,upper in (('A',self.view,self.lower,self.upper),('B',self.view_b,self.lower_b,self.upper_b)):
            empty = lower.value() is None or upper.value() is None
            if ready and empty:
                view.set_notice('No Thresholds Entered','Enter the lower and upper thresholds to build the heatmap')
            else:
                view.set_notice()
            if empty and (name == 'A' or self.compare.isChecked()):
                missing.append(name)
        if ready and missing:
            side = f' for Setting {missing[0]}' if len(missing) == 1 and self.compare.isChecked() else ''
            self.build_button.setEnabled(False)
            self.build_button.setToolTip('Enter the lower and upper thresholds' + side)
        else:
            # Before a distance map exists, Build Heatmap must stay usable so a
            # failed build can be retried.
            self.build_button.setEnabled(len(self.paths) == 3)
            self.build_button.setToolTip('')

    def update_controls(self):
        # Thresholds need the distance map; overlay controls need a rendered heatmap.
        ready = self.distance is not None
        for control in (self.lower,self.upper,self.lower_b,self.upper_b):
            control.setEnabled(ready)
        for control in (self.opacity,self.show_overlay):
            control.setEnabled(self.has_heatmap())
        # Keep Compare usable while it is on, so it can always be turned off.
        self.compare.setEnabled(self.has_heatmap() or self.compare.isChecked())
        self.fit_button.setEnabled(self.base is not None)
        self.update_threshold_prompts()
        self.window.update_actions()

    def set_input_button(self,key,path):
        """Show whether an input button holds a file (path) or is empty (None)."""
        button = self.upload_buttons[key]
        button.setProperty('loaded',path is not None)
        button.setToolTip('Loaded: ' + path if path else '')
        button.setAccessibleName(button.text() + (': file loaded successfully' if path else ': no file loaded'))
        button.style().unpolish(button)
        button.style().polish(button)
        button.update()

    def add_zoom_controls(self):
        header = W.QWidget()
        header.setObjectName('imageHeader')
        view_controls = W.QHBoxLayout(header)
        view_controls.setContentsMargins(8,4,8,8)
        view_controls.setSpacing(8)
        title = W.QLabel('Slide Image')
        title.setObjectName('imageTitle')
        view_controls.addWidget(title)
        view_controls.addStretch()
        self.compare = ToggleSwitch('Compare Thresholds (C)')
        self.compare.setToolTip('Compare two settings on the same WSI with linked zoom and pan (C)')
        self.compare.toggled.connect(self.set_comparison)
        view_controls.addWidget(self.compare)
        view_controls.addSpacing(12)
        view_controls.addWidget(W.QLabel('Zoom'))
        self.zoom_field = NumberField()
        self.zoom_field.focus_after_enter = self.view
        self.zoom_field.setRange(.1,10000)
        self.zoom_field.setDecimals(1)
        self.zoom_field.setSuffix('%')
        self.zoom_field.setValue(100)
        self.zoom_field.setFixedWidth(92)
        self.zoom_field.setKeyboardTracking(False)
        self.zoom_field.setEnabled(False)
        self.zoom_field.setAccessibleName('Zoom percentage')
        self.zoom_field.setToolTip('Click an image location, then type a percentage and press Enter to zoom there. 100% is the base image’s native pixel scale, not microscope magnification.')
        self.zoom_field.editingFinished.connect(self.apply_zoom_field)
        self.view.zoom_changed.connect(self.sync_zoom_percentage)
        self.view_b.zoom_changed.connect(self.sync_zoom_percentage)
        view_controls.addWidget(self.zoom_field)
        self.fit_button = W.QPushButton('Fit (F)')
        self.fit_button.setToolTip('Fit image to workspace (F)')
        self.fit_button.setAccessibleName('Fit image to workspace')
        self.fit_button.clicked.connect(self.fit_views)
        view_controls.addWidget(self.fit_button)
        return header

    def set_active_view(self,view):
        self.active_view = view
        self.zoom_field.focus_after_enter = view
        self.opacity.focus_after_enter = view

    def apply_zoom_field(self):
        # Qt reports every focus loss as finished editing. Apply only a value that
        # differs from the shown zoom, so clicking in and out keeps Fit active.
        current = self.active_view.transform().m11()*100
        if abs(self.zoom_field.value()-current) <= .05+1e-9:
            return
        self.active_view.set_zoom_percentage(self.zoom_field.value())

    def fit_views(self):
        self.view.fit()
        if self.compare.isChecked():
            self.view_b.fit()

    def sync_views(self,source):
        if self.syncing_views or not self.compare.isChecked() or self.base is None:
            return
        target = self.view_b if source is self.view else self.view
        if target.item.pixmap().isNull():
            return
        self.syncing_views = True
        try:
            target.fit_timer.stop()
            target.auto_fit = source.auto_fit
            target.zoom_point = source.zoom_point
            target.setTransform(source.transform())
            target.centerOn(source.mapToScene(source.viewport().rect().center()))
            self.sync_zoom_percentage(source.transform().m11()*100)
        finally:
            self.syncing_views = False

    def display_base(self,fit=False):
        self.view.display(self.base,fit)
        if self.compare.isChecked():
            self.view_b.display(self.base,fit,self.view.item.pixmap())

    def show_overlay_b(self):
        # When B's heatmap is the same image as A's, share A's pixmap.
        same = self.overlay_b is self.overlay_composite
        self.view_b.cache_overlay(self.overlay_b,self.show_overlay.isChecked(),
                                  self.view.overlay_item.pixmap() if same else None)

    def set_comparison(self,enabled):
        center = self.view.mapToScene(self.view.viewport().rect().center())
        auto_fit = self.view.auto_fit
        self.view_b.auto_fit = auto_fit
        self.view_b.fit_timer.stop()
        if enabled and not self.comparison_initialized:
            for source,target in [(self.lower,self.lower_b),(self.upper,self.upper_b)]:
                target.setValue(source.value())
            self.comparison_initialized = True
        self.setting_a_label.setVisible(enabled)
        self.setting_b_group.setVisible(enabled)
        self.image_frames[1].setVisible(enabled)
        self.comparison_divider.setVisible(enabled)
        for header in self.image_headers:
            header.setVisible(enabled)
        if enabled and self.base is not None:
            # Reuse A's images instead of converting the full slide again.
            if self.view_b.item.pixmap().cacheKey() != self.view.item.pixmap().cacheKey():
                self.view_b.display(self.base,pixmap=self.view.item.pixmap())
            if self.overlay_b is not None:
                self.show_overlay_b()
        if not enabled:
            self.set_active_view(self.view)
        def restore_view():
            if auto_fit:
                self.fit_views()
            else:
                self.view.centerOn(center)
                self.sync_views(self.view)
        C.QTimer.singleShot(0,self,restore_view)
        self.schedule()
        self.update_controls()

    def sync_zoom_percentage(self,value):
        self.zoom_field.setEnabled(True)
        blocker = C.QSignalBlocker(self.zoom_field)
        self.zoom_field.setValue(value)

    def section(self,title):
        group = W.QFrame()
        group.setObjectName('section')
        self.form = W.QVBoxLayout(group)
        self.form.setContentsMargins(0,0,0,0)
        self.form.setSpacing(6)
        heading = W.QLabel(title.upper())
        heading.setObjectName('sectionTitle')
        self.form.addWidget(heading)
        self.panel_layout.addWidget(group)

    def add_field(self,title,field):
        """A labelled row with a right-aligned entry field."""
        row = W.QHBoxLayout()
        row.addWidget(W.QLabel(title),1)
        field.setFixedWidth(116)
        field.setAlignment(C.Qt.AlignRight)
        row.addWidget(field)
        self.form.addLayout(row)
        return field

    def number(self,title,value,minimum,maximum,step):
        spin = NumberField()
        spin.setDecimals(3)
        spin.setRange(minimum,maximum)
        spin.setSingleStep(step)
        spin.setValue(value)
        return self.add_field(title,spin)

    def threshold(self,title,placeholder,maximum):
        # Thresholds start empty and show an example as placeholder.
        return self.add_field(title,ThresholdField(placeholder,maximum))

    def apply_thresholds(self):
        # Enter or focus loss commits typed values.
        self.timer.stop()
        self.preview()

    def schedule(self,*args):
        self.update_threshold_prompts()
        self.revision += 1
        self.timer.start()

    def step_opacity(self,direction):
        previous = self.opacity.value()
        self.opacity.setValue(round(previous+direction*.05,3))
        if self.opacity.value() == previous:
            return
        self.apply_opacity()

    def apply_opacity(self):
        self.timer.stop()
        self.immediate_preview_pending = True
        if not self.busy:
            self.preview()

    def toggle_overlay(self,checked):
        ready = self.overlay_revision == self.revision and self.overlay_composite is not None
        self.view.set_overlay_visible(checked and ready)
        self.view_b.set_overlay_visible(checked and ready and self.overlay_b is not None)
        self.composite = self.overlay_composite if checked and ready else self.base

    def invalidate(self,*args):
        self.immediate_preview_pending = False
        self.input_revision += 1
        self.distance = None
        self.composite = None
        self.overlay_composite = None
        self.overlay_revision = -1
        self.overlay_b = None
        self.cache_key_a = self.cache_key_b = None
        self.revision += 1
        if hasattr(self,'status'):
            self.status.setText('Inputs changed. Build the heatmap to apply them.')
        # Only the heatmap is out of date; the base image itself is unchanged.
        self.view.clear_overlay()
        self.view_b.clear_overlay()
        self.update_controls()

    def set_tab_name(self,base_path):
        index = self.window.tabs.indexOf(self)
        self.window.tabs.setTabText(index,slide_name(base_path))
        self.window.tabs.setTabToolTip(index,slide_name(base_path)+'\nClick to copy')

    def load_study(self,paths):
        """Validate and replace all three inputs together, then build once."""
        validate_slide_names(paths)
        validate_mapping_csv(paths['csv'])
        def read_study():
            base,mask = read_image(paths['base'],'RGB'),read_image(paths['mask'],'L')
            if base.shape[:2] != mask.shape:
                raise ValueError('Base image and tissue mask dimensions must match. Use the base image at mask magnification.')
            return base,mask
        self.pending_study = dict(paths)
        LOAD_LOG.info('Loading preview sample\n%s',
                      '\n'.join(f'{INPUT_NAMES[key]}: {paths[key]}' for key in ('base','mask','csv')))
        self.run(read_study,self.study_loaded,'Loading WSI inputs',LOAD_LOG)

    def study_loaded(self,images):
        self.finish_processing()
        self.busy = False
        self.base,self.mask = images
        self.paths = self.pending_study
        LOAD_LOG.info('Preview sample loaded: %d x %d px',self.base.shape[1],self.base.shape[0])
        for key in self.upload_buttons:
            self.set_input_button(key,self.paths[key])
        self.invalidate()
        self.display_base(True)
        self.set_tab_name(self.paths['base'])
        self.status.setText('3 of 3 inputs loaded')
        self.window.copy_notice.notify('All inputs loaded successfully')
        self.build()

    def load(self,key):
        if self.busy:
            self.active_view.setFocus(C.Qt.OtherFocusReason)
            return
        try:
            pattern = 'CSV (*.csv)' if key=='csv' else 'Images (*.png *.jpg *.jpeg *.tif *.tiff)'
            titles = {'base':'Select Base Image','mask':'Select Tissue Mask','csv':'Select Mapping CSV'}
            path,_ = W.QFileDialog.getOpenFileName(self,titles[key],'',pattern)
            if not path:
                return
            LOAD_LOG.info('Loading %s\n%s',INPUT_NAMES[key].lower(),path)
            # A base image from another WSI starts over in this tab: its old
            # tissue mask and mapping CSV are cleared instead of rejected.
            stale = []
            if key == 'base':
                new_id = input_slide_id(path,'base')
                stale = [k for k in ('mask','csv') if k in self.paths and input_slide_id(self.paths[k],k) != new_id]
            remaining = {k:v for k,v in self.paths.items() if k not in stale}
            validate_slide_names({**remaining,key:path})
            if key == 'csv':
                validate_mapping_csv(path)
                self.apply_input(key,path,stale)
            else:
                # Decode images in the worker so the window stays responsive.
                mode = 'RGB' if key == 'base' else 'L'
                self.pending_input = key,path,stale
                self.run(lambda:read_image(path,mode),self.image_loaded,'Loading '+INPUT_NAMES[key].lower(),LOAD_LOG)
        except Exception as exc:
            self.error(str(exc),log=LOAD_LOG)
        finally:
            self.active_view.setFocus(C.Qt.OtherFocusReason)

    def image_loaded(self,array):
        self.finish_processing()
        self.busy = False
        self.apply_input(*self.pending_input,array)

    def apply_input(self,key,path,stale,array=None):
        if array is not None:
            setattr(self,key,array)
            LOAD_LOG.info('%s loaded: %d x %d px',INPUT_NAMES[key],array.shape[1],array.shape[0])
        else:
            LOAD_LOG.info('%s loaded',INPUT_NAMES[key])
        if stale:
            LOAD_LOG.log(NOTE,'New WSI in this tab; cleared its previous %s',
                         ' and '.join(INPUT_NAMES[k].lower() for k in stale))
        for k in stale:
            del self.paths[k]
            if k == 'mask':
                self.mask = None
            self.set_input_button(k,None)
        self.paths[key] = path
        self.set_input_button(key,path)
        self.invalidate()
        if key == 'base':
            self.display_base(True)
            self.set_tab_name(path)
        self.status.setText(f'{len(self.paths)} of 3 inputs loaded')
        if stale:
            cleared = ' and '.join(INPUT_NAMES[k][0].lower()+INPUT_NAMES[k][1:] for k in stale)
            self.window.copy_notice.notify(f'New base image loaded. Load its {cleared}.',4000)
        else:
            self.window.copy_notice.notify(INPUT_NAMES[key]+' loaded successfully')
        if len(self.paths) == 3:
            self.build()

    def update_processing(self):
        elapsed = self.processing_clock.elapsed()/1000
        if self.processing_fraction is None:
            self.processing_label.setText(f'{self.processing_stage} — {elapsed:.1f} s elapsed')
        else:
            self.processing_label.setText(f'{self.processing_stage} — {self.processing_fraction:.0%} · {elapsed:.1f} s')

    def show_progress(self,fraction):
        self.processing_fraction = fraction
        self.processing_bar.setValue(round(fraction*100))
        self.update_processing()

    def finish_processing(self):
        self.processing_timer.stop()
        self.processing_label.hide()
        self.processing_bar.hide()

    def run(self,function,callback,stage,log,progress=False):
        """Run function in the background. With progress=True the bar shows the
        real fraction done; otherwise it shows ongoing activity."""
        self.busy = True
        self.processing_stage = stage
        self.processing_fraction = 0. if progress else None
        self.processing_bar.setRange(0,100 if progress else 0)
        self.processing_bar.setValue(0)
        self.processing_clock.start()
        self.update_processing()
        self.processing_label.show()
        self.processing_bar.show()
        self.processing_timer.start()
        self.job_log = log
        # Keep a reference so the job's signals stay alive until it finishes.
        self.job = Job(function,progress)
        self.job.signals.done.connect(callback)
        self.job.signals.error.connect(self.job_failed)
        self.job.signals.progress.connect(self.show_progress)
        C.QThreadPool.globalInstance().start(self.job)

    def job_failed(self,message,details):
        self.error(message,details,self.job_log)

    def error(self,message,details=None,log=LOG):
        """Log the error with its details, then show it to the user."""
        log.error(message + ('\n'+details.rstrip() if details else ''))
        self.busy = False
        self.immediate_preview_pending = False
        self.finish_processing()
        summary = message.split('\n\n',1)[0]
        self.status.setText(summary)
        self.status.setToolTip(message)
        dialog = ErrorDialog(self,message)
        dialog.exec()
        dialog.deleteLater()

    def build(self):
        if self.busy:
            return
        if len(self.paths)<3:
            self.status.setText('Load all three inputs first.')
            return
        self.distance = None
        self.composite = None
        self.overlay_composite = None
        self.overlay_revision = -1
        self.view.set_overlay_visible(False)
        self.view_b.set_overlay_visible(False)
        self.overlay_b = None
        self.cache_key_a = self.cache_key_b = None
        self.update_controls()
        try:
            validate_slide_names(self.paths)
        except ValueError as exc:
            self.error(str(exc),log=BUILD_LOG)
            return
        if self.base.shape[:2] != self.mask.shape:
            self.error('Base image and tissue mask dimensions must match. Use the base image at mask magnification.',log=BUILD_LOG)
            return
        patch,stride,magnification,mask_magnification = MAPPING_PARAMETERS.values()
        path,shape = self.paths['csv'],self.mask.shape
        self.status.setText('Reconstructing distance map…')
        self.build_revision = self.input_revision
        mask = self.mask
        def reconstruct_with_qc(progress):
            # The CSV accounts for most of the time; blur/QC cleanup is the last 5%.
            distance,raw_blur,distances,labels,skipped,nonoverlapping = reconstruct(
                path,shape,patch,stride,magnification,mask_magnification,progress=lambda done:progress(.95*done))
            raw_blur[mask==0] = False
            blur = cv2.morphologyEx(raw_blur.astype(np.uint8),cv2.MORPH_CLOSE,np.ones((15,15),np.uint8),iterations=2)>0
            progress(1.)
            return distance,blur,distances,labels,skipped,nonoverlapping
        BUILD_LOG.info('Reconstructing distance map\n%s',path)
        self.run(reconstruct_with_qc,self.built,'Reconstructing distance map',BUILD_LOG,progress=True)

    def built(self,result):
        self.finish_processing()
        if self.input_revision != self.build_revision:
            self.busy = False
            BUILD_LOG.log(NOTE,'Inputs changed during reconstruction; result discarded')
            self.status.setText('Inputs changed during reconstruction. Click Build Heatmap again.')
            return
        self.distance,self.blur,self.distances,self.labels,self.skipped,self.nonoverlapping_patches = result
        BUILD_LOG.info('Distance map ready in %.1f s\n%s CSV patches · %s non-overlapping · %s border patches skipped',
                       self.processing_clock.elapsed()/1000,f'{len(self.distances):,}',
                       f'{self.nonoverlapping_patches:,}',f'{self.skipped:,}')
        self.busy = False
        self.update_controls()
        if self.immediate_preview_pending:
            self.preview()
        else:
            self.schedule()

    def preview(self):
        if self.busy:
            self.timer.start()
            return
        self.timer.stop()
        self.immediate_preview_pending = False
        if self.distance is None:
            return
        settings = [(self.lower.value(),self.upper.value())]
        if self.compare.isChecked():
            settings.append((self.lower_b.value(),self.upper_b.value()))
        for index,(lower,upper) in enumerate(settings):
            side = (' for Setting ' + ('A' if index == 0 else 'B')) if self.compare.isChecked() else ''
            if lower is None or upper is None:
                self.status.setText('Enter the lower and upper thresholds' + side + '.')
                self.composite = None
                return
            if upper < lower:
                self.status.setText('The upper threshold must be at least the lower threshold' + side + '.')
                self.composite = None
                return
        rev = self.revision
        opacity = self.opacity.value()
        keys = [(self.input_revision,lower,upper,opacity) for lower,upper in settings]
        cached = [(self.cache_key_a,self.overlay_composite),(self.cache_key_b,self.overlay_b)]
        base,mask,distance,blur = self.base,self.mask,self.distance,self.blur
        def render_settings():
            images = []
            for index,((lower,upper),key) in enumerate(zip(settings,keys)):
                cached_key,array = cached[index]
                if key != cached_key or array is None:
                    # Identical A/B settings can share the same rendered array.
                    array = images[0] if index == 1 and key == keys[0] else render(base,mask,distance,blur,lower,upper,opacity)
                images.append(array)
            return rev,(images,keys)
        stage = 'Rendering comparison heatmaps' if len(settings) == 2 else 'Rendering heatmap'
        self.run(render_settings,self.rendered,stage,RENDER_LOG)

    def anomaly_percentage(self,lower,upper):
        valid = self.distances[self.labels==0]
        return 100*np.mean(scores(valid,lower,upper)>ANOMALY_CUTOFF) if len(valid) else None

    def update_results(self):
        def percentage(lower,upper):
            value = self.anomaly_percentage(lower,upper)
            return f'{value:.3f}%' if value is not None else 'N/A'
        pct_a = percentage(self.lower.value(),self.upper.value())
        text = f'Non-Overlapping Patches: {self.nonoverlapping_patches:,}'
        if self.compare.isChecked():
            pct_b = percentage(self.lower_b.value(),self.upper_b.value())
            text += f'\n\nAnomaly Percentage\nSetting A: {pct_a}\nSetting B: {pct_b}'
        else:
            text += f'\nAnomaly Percentage: {pct_a}'
        self.status.setText(text)
        self.status.setToolTip(f'224 x 224 patches from a fixed non-overlapping CSV subgrid (every second row and column, starting at 1_1).\n{len(self.distances):,} total CSV patches; {self.skipped:,} border patches skipped.\nAnomaly percentage uses all label-0 CSV patches for each setting.')

    def rendered(self,result):
        self.busy = False
        self.finish_processing()
        rev,payload = result
        if rev != self.revision:
            if self.immediate_preview_pending:
                self.preview()
            else:
                self.timer.start()
            return
        images,keys = payload
        self.overlay_composite = images[0]
        self.cache_key_a = keys[0]
        self.overlay_revision = rev
        self.view.cache_overlay(images[0],self.show_overlay.isChecked())
        if len(images) == 2:
            self.overlay_b = images[1]
            self.cache_key_b = keys[1]
            self.show_overlay_b()
        self.composite = images[0] if self.show_overlay.isChecked() else self.base
        for label,details,key in zip(self.image_labels,self.image_details,keys):
            name = 'A' if label is self.image_labels[0] else 'B'
            label.setText(f'Setting {name}')
            details.setText(f'Lower Threshold: {key[1]:g}   |   Upper Threshold: {key[2]:g}')
        self.update_results()
        self.update_controls()

    def save(self):
        if (self.busy or self.timer.isActive() or self.composite is None
                or (self.show_overlay.isChecked() and self.overlay_revision != self.revision)
                or (self.compare.isChecked() and (self.overlay_b is None or self.overlay_revision != self.revision))):
            self.status.setText('Wait for a valid heatmap preview before saving.')
            return
        study = slide_name(self.paths.get('base','visualization'))
        suggested = f'{study}_LT{self.lower.value():g}_UT{self.upper.value():g}.png'
        if self.compare.isChecked():
            suggested = f'{study}_A_LT{self.lower.value():g}_UT{self.upper.value():g}_B_LT{self.lower_b.value():g}_UT{self.upper_b.value():g}.png'
        path,_ = W.QFileDialog.getSaveFileName(self,'Save Visualization PNG',suggested,'PNG (*.png)')
        if path:
            try:
                path = str(Path(path).with_suffix('.png'))
                anomaly = self.anomaly_percentage(self.lower.value(),self.upper.value())
                metadata = dict(
                    application=APP_NAME,
                    application_version=APP_VERSION,
                    exported_at=datetime.now().astimezone().isoformat(timespec='seconds'),
                    base_image=Path(self.paths['base']).name,
                    tissue_mask=Path(self.paths['mask']).name,
                    mapping_csv=Path(self.paths['csv']).name,
                    lower_threshold=self.lower.value(),
                    upper_threshold=self.upper.value(),
                    anomaly_cutoff=ANOMALY_CUTOFF,
                    anomaly_percentage='' if anomaly is None else round(anomaly,6),
                    overlay_visible=self.show_overlay.isChecked(),
                    overlay_opacity=self.opacity.value(),
                    number_of_patches=self.nonoverlapping_patches,
                    total_csv_patches=len(self.distances),
                    patch_count_method='non-overlapping CSV subgrid anchored at 1_1; grid step 2',
                    skipped_border_patches=self.skipped,
                    **{key.lower().replace(' ','_'):value for key,value in MAPPING_PARAMETERS.items()},
                )
                if self.compare.isChecked():
                    anomaly_b = self.anomaly_percentage(self.lower_b.value(),self.upper_b.value())
                    metadata.update(comparison_layout='Setting A left; Setting B right',
                                    lower_threshold_b=self.lower_b.value(),upper_threshold_b=self.upper_b.value(),
                                    anomaly_percentage_b='' if anomaly_b is None else round(anomaly_b,6))
                png_info = PngInfo()
                for key,value in metadata.items():
                    png_info.add_text(key,str(value))
                output = self.composite
                if self.compare.isChecked():
                    other = self.overlay_b if self.show_overlay.isChecked() else self.base
                    output = np.concatenate((self.composite,other),axis=1)
                Image.fromarray(output).save(path,format='PNG',pnginfo=png_info)
                metadata_path = str(Path(path).with_name(Path(path).stem+'_metadata.csv'))
                with open(metadata_path,'w',newline='',encoding='utf-8') as handle:
                    writer = csv.DictWriter(handle,fieldnames=metadata.keys())
                    writer.writeheader()
                    writer.writerow(metadata)
                SAVE_LOG.info('Saved visualization (%s)\n%s\n%s',
                              'Setting A and B' if self.compare.isChecked() else 'Setting A',path,metadata_path)
                self.window.copy_notice.notify('Visualization and metadata saved',5000)
            except Exception as exc:
                self.error('Could not save visualization: ' + str(exc),traceback.format_exc(),SAVE_LOG)


class WsiTabBar(W.QTabBar):
    def __init__(self,window):
        super().__init__()
        self.window = window
        self.setMouseTracking(True)
        self.hovered_tab = -1
        self.hover_amount = 0.
        self.hover_animation = C.QVariantAnimation(self)
        self.hover_animation.setDuration(150)
        self.hover_animation.valueChanged.connect(self.animate_hover)

    def animate_hover(self,value):
        self.hover_amount = float(value)
        self.update()

    def mouseMoveEvent(self,event):
        index = self.tabAt(event.position().toPoint())
        tab = self.window.tabs.widget(index)
        if tab is None or not tab.paths.get('base'):
            index = -1
        if index != self.hovered_tab or (index >= 0 and self.hover_animation.endValue() == 0.):
            self.hover_animation.stop()
            self.hovered_tab = index
            self.hover_amount = 0.
            self.hover_animation.setStartValue(0.)
            self.hover_animation.setEndValue(1. if index >= 0 else 0.)
            self.hover_animation.start()
        self.setCursor(C.Qt.PointingHandCursor if index >= 0 else C.Qt.ArrowCursor)
        super().mouseMoveEvent(event)

    def leaveEvent(self,event):
        self.hover_animation.stop()
        self.hover_animation.setStartValue(self.hover_amount)
        self.hover_animation.setEndValue(0.)
        self.hover_animation.start()
        self.unsetCursor()
        super().leaveEvent(event)

    def paintEvent(self,event):
        painter = W.QStylePainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        for index in range(self.count()):
            option = W.QStyleOptionTab()
            self.initStyleOption(option,index)
            painter.drawControl(W.QStyle.CE_TabBarTabShape,option)
            # Keep names left-aligned independently of their length or selection.
            text_rect = self.tabRect(index).adjusted(14,0,-14,0)
            close_slot = self.tabButton(index,W.QTabBar.RightSide)
            if close_slot is not None:
                text_rect.setRight(close_slot.geometry().left()-8)
            text = self.fontMetrics().elidedText(self.tabText(index),C.Qt.ElideMiddle,max(0,text_rect.width()))
            painter.setPen(G.QColor('#1d2939' if index == self.currentIndex() else '#64748b'))
            painter.drawText(text_rect,C.Qt.AlignLeft | C.Qt.AlignVCenter,text)
        if self.hovered_tab < 0 or not self.hover_amount:
            painter.end()
            return
        rect = self.tabRect(self.hovered_tab).adjusted(14,0,-22,-4)
        color = G.QColor('#0f7e87')
        color.setAlphaF(self.hover_amount)
        painter.setPen(G.QPen(color,2,C.Qt.SolidLine,C.Qt.RoundCap))
        half_width = rect.width() * self.hover_amount / 2
        center = rect.center().x()
        painter.drawLine(C.QPointF(center-half_width,rect.bottom()),C.QPointF(center+half_width,rect.bottom()))
        painter.end()


class CopyNotice(W.QLabel):
    def __init__(self,parent):
        super().__init__(parent)
        self.setObjectName('copyNotice')
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.setTextFormat(C.Qt.PlainText)
        self.opacity = W.QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.animation = C.QPropertyAnimation(self.opacity,b'opacity',self)
        self.animation.setDuration(150)
        self.animation.finished.connect(self.finish_animation)
        self.timer = C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda:self.fade_to(0.))
        self.hide()

    def fade_to(self,value):
        self.animation.stop()
        self.animation.setStartValue(self.opacity.opacity())
        self.animation.setEndValue(value)
        self.animation.start()

    def finish_animation(self):
        if self.opacity.opacity() == 0:
            self.hide()

    def reposition(self):
        parent = self.parentWidget()
        self.move(max(0,(parent.width()-self.width())//2),max(0,parent.height()-self.height()-24))

    def notify(self,message,duration_ms=1800):
        self.setText(message)
        self.adjustSize()
        self.reposition()
        if self.isHidden():
            self.opacity.setOpacity(0.)
        self.show()
        self.raise_()
        self.fade_to(1.)
        self.timer.start(duration_ms)


class ErrorDialog(W.QDialog):
    def __init__(self,parent,message):
        super().__init__(parent)
        self.setObjectName('errorDialog')
        self.setWindowTitle('Check Your Inputs')
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,22,24,20)
        layout.setSpacing(16)
        summary,separator,details = message.partition('\n\n')
        mismatch = message.startswith('WSI names must match.')
        title = W.QLabel('WSI Names Do Not Match' if mismatch else 'Could Not Complete This Action')
        title.setObjectName('errorTitle')
        title.setWordWrap(True)
        layout.addWidget(title)
        explanation = W.QLabel('Select a base image, tissue mask and mapping CSV from the same WSI.' if mismatch else summary)
        explanation.setTextFormat(C.Qt.PlainText)
        explanation.setWordWrap(True)
        explanation.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        layout.addWidget(explanation)
        if separator and details:
            heading = W.QLabel('FILES TO CHECK' if mismatch else 'DETAILS')
            heading.setObjectName('helpSection')
            layout.addWidget(heading)
            if mismatch:
                names = {'base':'Base Image','mask':'Tissue Mask','csv':'Mapping CSV'}
                lines = []
                for line in details.splitlines():
                    key,colon,value = line.partition(': ')
                    lines.append(names.get(key,key)+'\n'+value if colon else line)
                details = '\n\n'.join(lines)
            text = W.QPlainTextEdit()
            text.setObjectName('errorDetails')
            text.setReadOnly(True)
            text.setPlainText(details)
            text.setLineWrapMode(W.QPlainTextEdit.WidgetWidth)
            text.setWordWrapMode(G.QTextOption.WrapAnywhere)
            text.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
            text.setFixedHeight(168)
            layout.addWidget(text)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Ok)
        buttons.button(W.QDialogButtonBox.Ok).setObjectName('primary')
        buttons.accepted.connect(self.accept)
        layout.addWidget(buttons)
        screen = self.screen()
        width = min(620,screen.availableGeometry().width()-80) if screen else 620
        self.setFixedWidth(width)
        self.adjustSize()


class KeyboardHelpDialog(W.QDialog):
    def __init__(self,parent):
        super().__init__(parent)
        self.setObjectName('keyboardHelp')
        self.setWindowTitle('Keyboard Help')
        self.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        self.setMinimumWidth(720)
        self.resize(880,490)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(10)
        title = W.QLabel('Keyboard Help')
        title.setObjectName('helpTitle')
        layout.addWidget(title)
        subtitle = W.QLabel('Quick controls for your slide workspace')
        subtitle.setObjectName('helpMuted')
        layout.addWidget(subtitle)
        scroll = W.QScrollArea()
        scroll.setObjectName('helpScroll')
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        content = W.QWidget()
        groups = W.QHBoxLayout(content)
        groups.setContentsMargins(0,0,0,0)
        groups.setSpacing(24)
        columns = []
        for index in range(2):
            column_widget = W.QWidget()
            column_widget.setObjectName(f'helpColumn{index+1}')
            column_widget.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
            column = W.QVBoxLayout(column_widget)
            column.setContentsMargins(0,0,0,0)
            column.setSpacing(18)
            columns.append(column)
            groups.addWidget(column_widget,1)
        sections = [
            ('Heatmap',[
                ('L / Shift+L','Lower threshold: decrease / increase by 1'),
                ('U / Shift+U','Upper threshold: decrease / increase by 1'),
                ('H','Show / hide overlay'),
                ('C','Turn Compare Thresholds on / off'),
                ('Shift+< / Shift+>','Overlay opacity: decrease / increase by 5 percentage points'),
            ]),
            ('Application',[
                ('F1','Open Keyboard Help'),
                ('Ctrl+S','Save visualization as PNG'),
            ]),
            ('Image Navigation',[
                ('Ctrl+Scroll','Zoom in / out'),
                ('Scroll / Drag','Pan without changing zoom'),
                ('Shift+Scroll','Pan horizontally'),
                ('F','Fit image to workspace'),
            ]),
            ('Tabs',[
                ('Ctrl+T / Ctrl+W','New tab / close current tab'),
                ('Ctrl+Tab','Next tab'),
                ('Ctrl+Shift+Tab','Previous tab'),
            ]),
        ]
        if '-dev' in APP_VERSION and not getattr(sys,'frozen',False):
            sections.append(('Dev Preview',[('R','Refresh Preview')]))
        for heading,rows in sections:
            group = W.QVBoxLayout()
            group.setSpacing(8)
            label = W.QLabel(heading.upper())
            label.setObjectName('helpSection')
            group.addWidget(label)
            grid = W.QGridLayout()
            grid.setHorizontalSpacing(16)
            grid.setVerticalSpacing(6)
            grid.setColumnStretch(1,1)
            for row,(keys,description) in enumerate(rows):
                key = W.QLabel(keys)
                key.setObjectName('shortcutKey')
                key.setAlignment(C.Qt.AlignCenter)
                key.setFixedWidth(144)
                action = W.QLabel(description)
                action.setWordWrap(True)
                action.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
                grid.addWidget(key,row,0)
                grid.addWidget(action,row,1)
            group.addLayout(grid)
            column = columns[0] if heading in ('Heatmap','Application','Dev Preview') else columns[1]
            column.addLayout(group)
        for column in columns:
            column.addStretch()
        scroll.setWidget(content)
        layout.addWidget(scroll,1)
        buttons = W.QDialogButtonBox(W.QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        screen = self.screen()
        if screen:
            available = screen.availableGeometry()
            self.setMinimumWidth(min(720,available.width()-80))
            self.resize(min(self.width(),available.width()-80),min(self.height(),available.height()-80))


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
        self.setStyleSheet(STYLE)
        self.tabs = W.QTabWidget()
        self.tabs.setTabBar(WsiTabBar(self))
        self.tabs.setDocumentMode(True)
        self.tabs.setMovable(True)
        self.tabs.setTabsClosable(False)
        self.tabs.tabBar().setElideMode(C.Qt.ElideMiddle)
        self.tabs.tabBar().setDrawBase(False)
        self.tabs.tabBarClicked.connect(self.copy_tab_name)
        self.tabs.tabCloseRequested.connect(self.close_tab)
        self.tabs.currentChanged.connect(self.update_tab_close_buttons)
        self.tabs.tabBar().tabMoved.connect(self.update_tab_close_buttons)
        workspace = W.QWidget()
        workspace_layout = W.QVBoxLayout(workspace)
        workspace_layout.setContentsMargins(16,4,16,16)
        workspace_layout.setSpacing(0)
        workspace_layout.addWidget(self.tabs)
        self.setCentralWidget(workspace)
        bar = self.addToolBar('Tools')
        bar.setMovable(False)
        brand = W.QLabel(APP_NAME)
        brand.setObjectName('brand')
        bar.addWidget(brand)
        if '-dev' in APP_VERSION:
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
        if '-dev' in APP_VERSION and not getattr(sys,'frozen',False):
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
            ('Shift+<',lambda:self.step_opacity(-1),True),
            ('Shift+>',lambda:self.step_opacity(1),True),
            ('H',self.toggle_overlay,True),
            ('C',self.toggle_compare,False),
            ('F',self.fit_current,True),
        ]
        if '-dev' in APP_VERSION and not getattr(sys,'frozen',False):
            bindings.append(('R',self.refresh_preview,False))
        for keys,callback,repeat in bindings:
            shortcut = G.QShortcut(G.QKeySequence(keys),self)
            shortcut.setAutoRepeat(repeat)
            shortcut.activated.connect(callback)

    def add(self):
        tab = Tab(self)
        index = self.tabs.addTab(tab,'New WSI')
        # Reserve the same close area on every tab, including inactive ones.
        close_slot = W.QWidget(self.tabs)
        close_slot.setFixedSize(34,22)
        close_layout = W.QHBoxLayout(close_slot)
        close_layout.setContentsMargins(0,0,12,0)
        close_layout.setSpacing(0)
        close = W.QToolButton(close_slot)
        close.setObjectName('tabClose')
        close.setFixedSize(22,22)
        close.setToolTip('Close tab')
        close.setAccessibleName('Close WSI tab')
        close.setCursor(C.Qt.PointingHandCursor)
        icon = G.QPixmap(16,16)
        icon.fill(C.Qt.transparent)
        painter = G.QPainter(icon)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(G.QPen(G.QColor('#64748b'),1.5,C.Qt.SolidLine,C.Qt.RoundCap))
        painter.drawLine(C.QPointF(3.5,3.5),C.QPointF(12.5,12.5))
        painter.drawLine(C.QPointF(12.5,3.5),C.QPointF(3.5,12.5))
        painter.end()
        close.setIcon(G.QIcon(icon))
        close.setIconSize(C.QSize(16,16))
        close_layout.addWidget(close)
        close.clicked.connect(lambda checked=False,t=tab:self.close_tab(self.tabs.indexOf(t)))
        self.tabs.tabBar().setTabButton(index,W.QTabBar.RightSide,close_slot)
        self.tabs.setCurrentIndex(index)
        self.update_tab_close_buttons()
        # Start on the image so letter shortcuts work and no button looks selected.
        tab.view.setFocus(C.Qt.OtherFocusReason)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'copy_notice'):
            self.copy_notice.reposition()

    def copy_tab_name(self,index):
        tab = self.tabs.widget(index)
        if tab is not None and tab.paths.get('base'):
            name = slide_name(tab.paths['base'])
            clipboard = W.QApplication.clipboard()
            clipboard.setText(name)
            self.copy_notice.notify('WSI name copied' if clipboard.text() == name else 'Could not copy WSI name')

    def update_tab_close_buttons(self,*args):
        for index in range(self.tabs.count()):
            slot = self.tabs.tabBar().tabButton(index,W.QTabBar.RightSide)
            if slot is not None:
                close = slot.findChild(W.QToolButton,'tabClose')
                if close is not None:
                    close.setVisible(index == self.tabs.currentIndex())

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
        setting_b = tab.compare.isChecked() and tab.active_view is tab.view_b
        lower,upper = (tab.lower_b,tab.upper_b) if setting_b else (tab.lower,tab.upper)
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
        if not tabs:
            return
        path,_ = W.QFileDialog.getSaveFileName(self,'Export Settings CSV','threshold_settings.csv','CSV (*.csv)')
        if not path:
            return
        rows = []
        for tab in tabs:
            settings = [('A',tab.lower,tab.upper)]
            if tab.compare.isChecked():
                settings.append(('B',tab.lower_b,tab.upper_b))
            for name,lower,upper in settings:
                rows.append(dict(base=tab.paths['base'],mask=tab.paths['mask'],mapping=tab.paths['csv'],setting=name,
                                 LT=lower.value(),UT=upper.value(),cutoff=ANOMALY_CUTOFF,opacity=tab.opacity.value(),
                                 **MAPPING_PARAMETERS))
        try:
            with open(path,'w',newline='',encoding='utf-8') as handle:
                writer = csv.DictWriter(handle,fieldnames=rows[0].keys())
                writer.writeheader()
                writer.writerows(rows)
        except OSError as exc:
            EXPORT_LOG.error('Could not export settings\n%s\n%s',path,exc)
            dialog = ErrorDialog(self,'Could not export settings. Close the file if it is open in another program, '
                                      'or choose another folder.\n\n' + str(exc))
            dialog.exec()
            dialog.deleteLater()
            return
        EXPORT_LOG.info('Exported settings for %d WSI%s\n%s',len(tabs),'' if len(tabs) == 1 else 's',path)
        self.copy_notice.notify(f'Settings exported for {len(tabs)} WSI' + ('' if len(tabs) == 1 else 's'),4000)

    def help(self):
        dialog = KeyboardHelpDialog(self)
        dialog.exec()
        dialog.deleteLater()

    def refresh_preview(self):
        if not '-dev' in APP_VERSION or getattr(sys,'frozen',False):
            return
        if any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            W.QMessageBox.information(self,'Please Wait','Image processing is still running. Refresh after it finishes.')
            return
        source = Path(__file__).resolve()
        geometry = bytes(self.saveGeometry().toBase64()).decode('ascii')
        started,_ = C.QProcess.startDetached(sys.executable,[str(source),'--preview-geometry',geometry],str(source.parent))
        if started:
            LOG.info('Restarting for Refresh Preview')
            self.close()
        else:
            LOG.error('Could not restart for Refresh Preview\n%s',sys.executable)
            W.QMessageBox.warning(self,'Refresh Preview','Could not restart the preview. Open Start_Viewer.bat to try again.')

    def load_preview_sample(self):
        if not '-dev' in APP_VERSION or getattr(sys,'frozen',False):
            return
        tab = self.tabs.currentWidget()
        if tab is None or tab.busy or tab.paths:
            return
        # The sample folder is machine-specific: set dev_preview_masks_folder in
        # local_paths.json, or keep a Masks folder in the project.
        folder = Path(local_setting('dev_preview_masks_folder') or resource_path('Masks'))
        try:
            paths = find_study(folder)
        except OSError:
            paths = None
        if paths is None:
            LOAD_LOG.log(NOTE,'No preview sample found\n%s',folder)
            tab.status.setText(f'No preview sample found in {folder}. Load the inputs manually.')
            return
        try:
            tab.load_study(paths)
        except Exception as exc:
            tab.error('Could not load preview sample: ' + str(exc),log=LOAD_LOG)

    def open_log_folder(self):
        folder = LOG_FILE.parent
        if not G.QDesktopServices.openUrl(C.QUrl.fromLocalFile(str(folder))):
            LOG.warning('Could not open the log folder\n%s',folder)
            W.QMessageBox.warning(self,'Open Log Folder','Could not open the log folder:\n' + str(folder))

    def about(self):
        dialog = W.QDialog(self)
        dialog.setObjectName('aboutDialog')
        dialog.setWindowTitle('About ' + APP_NAME)
        dialog.setWindowIcon(self.windowIcon())
        dialog.setWindowFlag(C.Qt.WindowContextHelpButtonHint,False)
        layout = W.QVBoxLayout(dialog)
        layout.setContentsMargins(24,24,24,20)
        layout.setSpacing(18)
        header = W.QHBoxLayout()
        header.setSpacing(18)
        icon = W.QLabel()
        icon.setPixmap(self.windowIcon().pixmap(64,64))
        icon.setFixedSize(64,64)
        header.addWidget(icon,0,C.Qt.AlignTop)
        identity = W.QVBoxLayout()
        identity.setSpacing(8)
        title = W.QLabel(APP_NAME)
        title.setObjectName('aboutTitle')
        title.setWordWrap(True)
        identity.addWidget(title)
        version_row = W.QHBoxLayout()
        version = W.QLabel('Version ' + APP_VERSION)
        version.setObjectName('version')
        version_row.addWidget(version)
        version_row.addStretch()
        identity.addLayout(version_row)
        header.addLayout(identity,1)
        layout.addLayout(header)
        divider = W.QFrame()
        divider.setObjectName('aboutDivider')
        divider.setFixedHeight(1)
        layout.addWidget(divider)
        description = W.QLabel('Explore WSI anomaly heatmaps, adjust thresholds and export visualizations with their analysis settings.')
        description.setObjectName('aboutDescription')
        description.setWordWrap(True)
        layout.addWidget(description)
        inputs = W.QVBoxLayout()
        inputs.setSpacing(6)
        heading = W.QLabel('REQUIRED INPUTS')
        heading.setObjectName('helpSection')
        inputs.addWidget(heading)
        files = W.QLabel('Base Image  |  Tissue Mask  |  Mapping CSV')
        files.setWordWrap(True)
        inputs.addWidget(files)
        layout.addLayout(inputs)
        # Open Log Folder sits just left of Close, so the log can be attached
        # when reporting a problem.
        buttons = W.QHBoxLayout()
        buttons.addStretch()
        open_logs = W.QPushButton('Open Log Folder')
        open_logs.clicked.connect(self.open_log_folder)
        if LOG_FILE is None:
            open_logs.setEnabled(False)
            open_logs.setToolTip('Logging is unavailable on this computer.')
        else:
            open_logs.setToolTip('Open the folder that contains ' + LOG_FILE.name)
        buttons.addWidget(open_logs)
        close = W.QPushButton('Close')
        close.clicked.connect(dialog.reject)
        close.setDefault(True)
        buttons.addWidget(close)
        layout.addLayout(buttons)
        screen = dialog.screen()
        width = min(640,screen.availableGeometry().width()-80) if screen else 640
        dialog.setFixedWidth(width)
        dialog.adjustSize()
        dialog.exec()
        dialog.deleteLater()

    def closeEvent(self,event):
        if any(self.tabs.widget(i).busy for i in range(self.tabs.count())):
            W.QMessageBox.information(self,'Please Wait','Image processing is still running. Close after it finishes.')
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
    if '-dev' in APP_VERSION and not getattr(sys,'frozen',False):
        C.QTimer.singleShot(0,window.load_preview_sample)
    sys.exit(app.exec())
