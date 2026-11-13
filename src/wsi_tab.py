"""One WSI tab: inputs, thresholds, background reconstruction and rendering, results and saving.

Also the tab bar that shows WSI names. Data checks and export files are handled in
wsi_data and heatmap_export; this module keeps only their UI.
"""
import logging
import traceback
from pathlib import Path

import cv2
import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W

from app_logging import NOTE
from engine import reconstruct, render
from file_tasks import Job
from heatmap_export import anomaly_percentage, save_visualization, threshold_label
from icons import ring_pixmap
from native_controls import NumberField, ThresholdField, ToggleSwitch
from native_dialogs import ErrorDialog
from slide_view import SlideView
from wsi_data import (INPUT_NAMES, MAPPING_PARAMETERS, input_slide_id, read_image, slide_name,
                      validate_mapping_csv, validate_slide_names)

LOG = logging.getLogger('app')
LOAD_LOG = logging.getLogger('app.load')
BUILD_LOG = logging.getLogger('app.build')
RENDER_LOG = logging.getLogger('app.render')
SAVE_LOG = logging.getLogger('app.save')


class WsiTab(W.QWidget):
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
        self.view = SlideView()
        self.view_b = SlideView()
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
        self.input_ticks = {}
        for key,title in [('base','Load Base Image'),('mask','Load Tissue Mask'),('csv','Load Mapping CSV')]:
            button = W.QPushButton(title)
            button.clicked.connect(lambda checked=False,k=key:self.load(k))
            button.setProperty('loaded',False)
            button.setAccessibleName(title + ': no file loaded')
            self.upload_buttons[key] = button
            self.input_ticks[key] = self.input_tick(button)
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
        # A clicked button or switch hands focus back to the image, so it is not
        # left outlined and the letter shortcuts keep working. It still takes
        # focus first, so a typed threshold or opacity is applied before the click.
        for control in (self.build_button,self.fit_button,self.show_overlay,self.compare):
            control.clicked.connect(self.focus_image)
        self.update_controls()

    def focus_image(self):
        self.active_view.setFocus(C.Qt.OtherFocusReason)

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
        self.window.tabs.tabBar().update()   # the status dot follows the heatmap

    @property
    def busy(self):
        return self._busy

    @busy.setter
    def busy(self,value):
        # The tab's status dot shows while a WSI is being prepared.
        self._busy = value
        self.window.tabs.tabBar().update()

    @staticmethod
    def input_tick(button):
        """A green tick inside the right edge of a load button, shown once its file loads."""
        tick = W.QLabel(button)
        tick.setObjectName('inputTick')
        tick.setFixedSize(16,16)
        tick.setAttribute(C.Qt.WA_TransparentForMouseEvents)   # clicks and tooltip stay with the button
        row = W.QHBoxLayout(button)
        row.setContentsMargins(0,0,10,0)
        row.addStretch()
        row.addWidget(tick,0,C.Qt.AlignVCenter)
        tick.hide()
        return tick

    def set_input_button(self,key,path):
        """Show whether an input button holds a file (path) or is empty (None)."""
        button = self.upload_buttons[key]
        button.setProperty('loaded',path is not None)
        tick = self.input_ticks[key]
        if path:
            # Drawn for this screen's scaling, so it stays sharp at 16 px.
            tick.setPixmap(ring_pixmap('success',16,screen=button.screen()))
        tick.setVisible(path is not None)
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
        self.window.tabs.setTabToolTip(index,slide_name(base_path))
        self.window.tabs.tabBar().update_buttons()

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
        # Only changed settings are rendered; identical A/B settings share one array.
        changed = [key != cached_key or array is None for key,(cached_key,array) in zip(keys,cached)]
        shared = len(keys) == 2 and changed[1] and keys[1] == keys[0]
        renders = sum(changed) - shared
        def render_settings(progress):
            images = []
            done = 0
            for index,((lower,upper),key) in enumerate(zip(settings,keys)):
                array = cached[index][1]
                if changed[index]:
                    if index == 1 and shared:
                        array = images[0]
                    else:
                        # Progress across all heatmaps being rendered.
                        array = render(base,mask,distance,blur,lower,upper,opacity,
                                       progress=lambda fraction,done=done:progress((done+fraction)/renders))
                        done += 1
                images.append(array)
            return rev,(images,keys)
        stage = 'Rendering comparison heatmaps' if renders == 2 else 'Rendering heatmap'
        self.run(render_settings,self.rendered,stage,RENDER_LOG,progress=True)

    def anomaly_percentage(self,lower,upper):
        return anomaly_percentage(self.distances,self.labels,lower,upper)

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
        # The thresholds are recorded in the file name; the PNG carries no metadata.
        settings = [(self.lower.value(),self.upper.value())]
        if self.compare.isChecked():
            settings.append((self.lower_b.value(),self.upper_b.value()))
        study = slide_name(self.paths.get('base','visualization'))
        suggested = f'{study}_{threshold_label(settings)}.png'
        path,_ = W.QFileDialog.getSaveFileName(self,'Save Visualization PNG',suggested,'PNG (*.png)')
        if path:
            try:
                path = str(Path(path).with_suffix('.png'))
                output = self.composite
                if self.compare.isChecked():
                    other = self.overlay_b if self.show_overlay.isChecked() else self.base
                    output = np.concatenate((self.composite,other),axis=1)
                save_visualization(path,output)
                used = [f'LT {lower:g} · UT {upper:g}' for lower,upper in settings]
                if len(used) == 2:
                    used = [f'A: {used[0]}',f'B: {used[1]}']
                SAVE_LOG.info('Saved visualization (%s)\n%s',' | '.join(used),path)
                self.window.copy_notice.notify('Visualization saved with ' + ' | '.join(used),5000)
            except Exception as exc:
                self.error('Could not save visualization: ' + str(exc),traceback.format_exc(),SAVE_LOG)


def line_icon(draw):
    """A 16 px grey line icon drawn by draw(painter)."""
    pixmap = G.QPixmap(16,16)
    pixmap.fill(C.Qt.transparent)
    painter = G.QPainter(pixmap)
    painter.setRenderHint(G.QPainter.Antialiasing)
    painter.setPen(G.QPen(G.QColor('#64748b'),1.5,C.Qt.SolidLine,C.Qt.RoundCap,C.Qt.RoundJoin))
    painter.setBrush(C.Qt.NoBrush)
    draw(painter)
    painter.end()
    return G.QIcon(pixmap)


def draw_close(painter):
    painter.drawLine(C.QPointF(3.5,3.5),C.QPointF(12.5,12.5))
    painter.drawLine(C.QPointF(12.5,3.5),C.QPointF(3.5,12.5))


def draw_copy(painter):
    # Two overlapping sheets: the back one as an outline corner, the front one whole.
    back = G.QPainterPath(C.QPointF(3.5,10.5))
    back.lineTo(3.5,4.5)
    back.quadTo(3.5,3.5,4.5,3.5)
    back.lineTo(10.5,3.5)
    painter.drawPath(back)
    painter.drawRoundedRect(C.QRectF(6.25,6.25,7.25,7.25),1.5,1.5)


class FadingButton(W.QToolButton):
    """A tool button that fades in and out instead of popping."""
    FADE_IN_MS = 180
    FADE_OUT_MS = 120

    def __init__(self,parent):
        super().__init__(parent)
        self.shown = False
        self.opacity = W.QGraphicsOpacityEffect(self)
        self.opacity.setOpacity(0.0)
        self.setGraphicsEffect(self.opacity)
        self.fade = C.QPropertyAnimation(self.opacity,b'opacity',self)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.finished.connect(self.fade_finished)
        self.hide()

    def set_shown(self,shown):
        if shown == self.shown:
            return
        self.shown = shown
        self.fade.stop()
        if shown:
            self.show()
        # Start from the current opacity, so reversing midway does not jump.
        self.fade.setStartValue(self.opacity.opacity())
        self.fade.setEndValue(1.0 if shown else 0.0)
        self.fade.setDuration(self.FADE_IN_MS if shown else self.FADE_OUT_MS)
        self.fade.start()

    def fade_finished(self):
        if not self.shown:
            self.hide()


class WsiTabBar(W.QTabBar):
    """WSI tabs: a status dot, the WSI name, and copy and close buttons.

    A click only switches tabs. The copy button shows on the hovered tab once
    its base image is loaded, and the close button on the current tab.
    Right-click offers copying and closing.
    """
    DOT_SPACE = 15   # room for the status dot before the name

    def __init__(self,window):
        super().__init__()
        self.window = window
        self.setMouseTracking(True)
        self.hovered_tab = -1
        self.setContextMenuPolicy(C.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_menu)
        self.currentChanged.connect(self.update_buttons)
        self.tabMoved.connect(self.update_buttons)

    def add_buttons(self,index,tab):
        """Copy and close buttons on the right of a tab; every tab reserves the same space."""
        slot = W.QWidget(self)
        slot.setFixedSize(58,22)
        layout = W.QHBoxLayout(slot)
        layout.setContentsMargins(0,0,12,0)
        layout.setSpacing(2)
        copy = self.tab_button(slot,'tabCopy','Copy WSI name',line_icon(draw_copy),FadingButton)
        copy.clicked.connect(lambda checked=False,t=tab:self.window.copy_tab_name(self.window.tabs.indexOf(t)))
        close = self.tab_button(slot,'tabClose','Close tab',line_icon(draw_close))
        close.clicked.connect(lambda checked=False,t=tab:self.window.close_tab(self.window.tabs.indexOf(t)))
        layout.addWidget(copy)
        layout.addWidget(close)
        self.setTabButton(index,W.QTabBar.RightSide,slot)
        self.update_buttons()

    @staticmethod
    def tab_button(parent,name,tip,icon,kind=W.QToolButton):
        button = kind(parent)
        button.setObjectName(name)
        button.setFixedSize(22,22)
        button.setToolTip(tip)
        button.setAccessibleName(tip)
        button.setIcon(icon)
        button.setIconSize(C.QSize(16,16))
        # Hidden buttons keep their place, so the close button never shifts.
        policy = button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        button.setSizePolicy(policy)
        return button

    def update_buttons(self,*args):
        for index in range(self.count()):
            slot = self.tabButton(index,W.QTabBar.RightSide)
            tab = self.window.tabs.widget(index)
            if slot is None or tab is None:
                continue
            slot.findChild(W.QToolButton,'tabCopy').set_shown(index == self.hovered_tab and bool(tab.paths.get('base')))
            slot.findChild(W.QToolButton,'tabClose').setVisible(index == self.currentIndex())

    def set_hovered(self,index):
        if index != self.hovered_tab:
            self.hovered_tab = index
            self.update_buttons()

    def mouseMoveEvent(self,event):
        self.set_hovered(self.tabAt(event.position().toPoint()))
        super().mouseMoveEvent(event)

    def leaveEvent(self,event):
        # Moving onto a tab's own buttons does not leave the bar, so this is a real exit.
        self.set_hovered(-1)
        super().leaveEvent(event)

    def show_menu(self,position):
        tab = self.window.tabs.widget(self.tabAt(position))
        if tab is None:
            return
        menu = self.tab_menu(tab)
        menu.exec(self.mapToGlobal(position))
        menu.deleteLater()

    def tab_menu(self,tab):
        """The right-click menu for tab; options that do not apply are disabled."""
        index = lambda:self.window.tabs.indexOf(tab)
        menu = W.QMenu(self)
        # Draw only the styled rounded card: no square window corners or system shadow.
        menu.setWindowFlags(menu.windowFlags() | C.Qt.FramelessWindowHint | C.Qt.NoDropShadowWindowHint)
        menu.setAttribute(C.Qt.WA_TranslucentBackground)
        items = [
            ('Copy WSI Name',lambda:self.window.copy_tab_name(index()),bool(tab.paths.get('base'))),
            ('Copy File Paths',lambda:self.window.copy_tab_paths(index()),bool(tab.paths)),
            None,
            ('Close Tab',lambda:self.window.close_tab(index()),not tab.busy),
            ('Close Other Tabs',lambda:self.window.close_other_tabs(tab),self.count() > 1),
        ]
        for item in items:
            if item is None:
                menu.addSeparator()
                continue
            title,callback,enabled = item
            action = menu.addAction(title)
            action.setEnabled(enabled)
            action.triggered.connect(callback)
        return menu

    def status_color(self,index):
        """Teal once the WSI has a heatmap, grey while it is being prepared, else None."""
        tab = self.window.tabs.widget(index)
        if tab is None:
            return None
        if tab.has_heatmap():
            return '#0f7e87'
        return '#94a3b8' if tab.busy else None

    def tabSizeHint(self,index):
        size = super().tabSizeHint(index)
        size.setWidth(size.width()+self.DOT_SPACE)
        return size

    def paintEvent(self,event):
        painter = W.QStylePainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        for index in range(self.count()):
            option = W.QStyleOptionTab()
            self.initStyleOption(option,index)
            painter.drawControl(W.QStyle.CE_TabBarTabShape,option)
            # Keep names left-aligned independently of their length or selection.
            text_rect = self.tabRect(index).adjusted(14,0,-14,0)
            slot = self.tabButton(index,W.QTabBar.RightSide)
            if slot is not None:
                text_rect.setRight(slot.geometry().left()-8)
            color = self.status_color(index)
            if color is not None:
                painter.setPen(C.Qt.NoPen)
                painter.setBrush(G.QColor(color))
                painter.drawEllipse(C.QPointF(text_rect.left()+4,text_rect.center().y()+1),3.5,3.5)
                text_rect.setLeft(text_rect.left()+self.DOT_SPACE)
            text = self.fontMetrics().elidedText(self.tabText(index),C.Qt.ElideMiddle,max(0,text_rect.width()))
            painter.setPen(G.QColor('#1d2939' if index == self.currentIndex() else '#64748b'))
            painter.drawText(text_rect,C.Qt.AlignLeft | C.Qt.AlignVCenter,text)
        painter.end()
