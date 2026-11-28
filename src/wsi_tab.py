"""One WSI tab: inputs, thresholds, background reconstruction and rendering, results and saving.

With Compare on, a second image sits on the right: another WSI or the same one.

Also the tab bar that shows WSI names. Data checks and export files are handled in
wsi_data and heatmap_export; this module keeps only their UI.
"""
import itertools
import math
import logging
import os
import re
import traceback
from copy import deepcopy
import threading
from datetime import datetime
from html import escape
from pathlib import Path

import cv2
import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade

from analysis_settings import (CONFIG_NAME, DEFAULT as DEFAULT_ANALYSIS, MAGNIFICATIONS, MASK_MAGNIFICATION,
                               PATCH_SIZE, Analysis,
                               describe as describe_analysis, magnification_text, parameters, settings_for,
                               thresholds_for)
from app_logging import NOTE
from engine import (AGREEMENT_COLOURS, ALL_GROUPS, BOTH, LEFT_ONLY, RIGHT_ONLY, agreement_codes, agreement_colours,
                    agreement_layer, blend, coarse_inputs, reconstruct, render_layer)
from mask_pixels import read_blur_mask
from file_tasks import Job, plain_message
from collection_controls import CollectionControls as LibraryControls, open_picker
from slide_picker import PanePlaceholder, PaneSlideCard, run_menu_actions
from heatmap_export import (ANOMALY_CUTOFF, VIEW_SIDE_LIMIT, ZOOM_SIDE_LIMIT, anomaly_percentage, anomaly_score, matched_height,
                            save_visualization, saved_name, shrunk, unique_path, zoomed_region)
from icons import ring_icon, ring_pixmap
from image_captions import captioned
from pane_info import PaneInfoBar, clean_title
from native_controls import AdvancedInputs, ChoiceField, DifferenceChoices, DropdownArrow, MagnificationBar, MonitorsButton, SourceChip, ToolbarMenu, OpacitySlider, PercentField, ResetButton, StrideField, ThresholdSlider, SidebarCard, SidebarDrawer, ThresholdField, ToggleSwitch, crossfade
from native_dialogs import ErrorDialog, ask
from run_folder import (MissingRunPart, SideRun, index_run, recent_side_runs, remember_side_run,
                        resolve_run_folder, same_run)
from run_names_dialog import offer_missing_part, offer_settings_file, settings_offer_due
from supplied_loading import load_manual_base as load_base, load_supplied_study, qc_blur
from view_file import history_lines, history_of, locate_ssim_blur, pane_analysis, verify_generated_mask
from slide_collection import file_digest
from slide_library import path_identity
from slide_view import SlideView
from share_paths import shown_path
from workspace_loading import WorkspaceLoading
from wsi_data import (BASE_FILTER, IMAGE_EXTENSIONS, WSI_EXTENSIONS, MASK_FILTER, INPUT_NAMES, input_slide_id,
                      is_wsi, read_base_image, read_image, read_study_images, slide_name,
                      validate_mapping_csv, validate_slide_names)

LOG = logging.getLogger('app')
LOAD_LOG = logging.getLogger('app.load')
BUILD_LOG = logging.getLogger('app.build')
RENDER_LOG = logging.getLogger('app.render')
SAVE_LOG = logging.getLogger('app.save')
IMPORT_LOG = logging.getLogger('app.import')


PANE_NAMES = ('left','right')
COMPARE_JOIN = ' vs '   # between the two WSI names of a Compare tab
DIFFERENCE_TIP = ('Show shared and exclusive anomalous areas on the right image; '
                  'the left keeps its original heatmap. '
                  'Percentages show the share of compared tissue marked anomalous by each heatmap.')
DIFFERENCE_SIDE = 1   # the map is drawn on the right image; the left is the reference
DIFFERENCE_NEEDS = 'Heatmap agreement is available when both sides show the same WSI.'
# What each Show choice (native_controls.DifferenceChoices) draws.
DIFFERENCE_SHOWN = {'all':ALL_GROUPS,'both':(BOTH,),'left':(LEFT_ONLY,),'right':(RIGHT_ONLY,)}
INPUT_TITLES = {'base':'Load Base Image / WSI','mask':'Load Tissue Mask','csv':'Load Mapping CSV'}
SLIDE_SERIALS = itertools.count(1)
# Narrow enough to leave the images most of the window, wide enough for the threshold rows.
SIDEBAR_WIDTH = 284
FIELD_WIDTH = 100
DEFAULT_OPACITY = .6   # 0 to 1; the field shows it as a percentage
# The cards over an image waiting for thresholds, and the one shown once valid
# thresholds are entered until their heatmap is ready.
# Slide.analysis_source of settings saved with a shared view (other sources are config_knn.json paths).
FROM_VIEW = 'shared view'
UPDATING_CARD = ('Updating Heatmap','Applying the thresholds')
THRESHOLD_CARDS = ('No Thresholds Entered','Invalid Thresholds',UPDATING_CARD[0])
# Where the last saved PNG folder is remembered between sessions.
SETTINGS_NAME = ('WSI Anomaly Heatmap Visualizer','WSI Anomaly Heatmap Visualizer')


def lower_first(text):
    return text[0].lower() + text[1:]


def short_name(name,limit=48):
    """A run or WSI name for a notice: a long one shortened in the middle."""
    name = str(name)
    return name if len(name) <= limit else name[:limit//2-1]+'…'+name[-(limit-limit//2):]


def same_file(first,second):
    """Whether two paths name one file, also when written differently (case, mapped drive or share)."""
    def normal(path):
        return os.path.normcase(os.path.realpath(path))
    if normal(first) == normal(second):
        return True
    try:
        return os.path.samefile(first,second)
    except OSError:
        return False


def collection_digests(record,keys=('mask','csv')):
    """Contents hashes of a collection slide's mask and CSV (run in a worker). A file
    that cannot be read is left out, so it later counts as changed."""
    digests = {}
    for key in keys:
        try:
            digests[key] = file_digest(record.mask_path if key == 'mask' else record.csv_path)
        except OSError:
            pass
    return digests


def app_settings():
    # Uses the default format, so tests can point it at a temporary folder.
    return C.QSettings(C.QSettings.defaultFormat(),C.QSettings.UserScope,*SETTINGS_NAME)


def last_save_folder():
    """The folder of the last saved PNG, or the user's Pictures folder."""
    folder = app_settings().value('save/folder','')
    if folder and Path(folder).is_dir():
        return folder
    return C.QStandardPaths.writableLocation(C.QStandardPaths.PicturesLocation) or str(Path.home())


def remember_save_folder(folder):
    app_settings().setValue('save/folder',str(folder))


class Slide:
    """One WSI's inputs and distance map. The right image may share the left image's Slide."""
    def __init__(self):
        self.serial = next(SLIDE_SERIALS)   # tells cached heatmaps of different slides apart
        self.paths = {}
        self.base = self.mask = None
        self.distance = self.blur = self.distances = self.labels = None
        self.skipped = self.nonoverlapping_patches = 0
        self.input_revision = 0
        self.mask_provenance = None
        # Opened from the collection: which files it named then (CollectionSnapshot.stamp),
        # and the contents hashes of its mask and CSV ({'mask': hash, 'csv': hash}).
        self.collection_stamp = None
        self.collection_digests = {}
        # The collection's Mapping Folder when it was opened from there: thresholds are
        # only meaningful for distances from the same mapping run (raw or normalized).
        self.mapping_folder = None
        # The mapping run's magnification and stride, which place the CSV's patches;
        # source: the config_knn.json they were read from (None: set by hand or default);
        # note: why a config_knn.json that was found could not be used.
        self.analysis = DEFAULT_ANALYSIS
        self.analysis_source = self.analysis_note = None
        # A deployment run's SSIM blur for this WSI (bool array, the tissue mask's size),
        # drawn grey with the CSV's blur on every build; None without one. ssim_path: the
        # file it was read from, saved with a shared view so it is read again on opening.
        self.ssim_blur = self.ssim_path = None
        # The run folder its files come from (its name), shown on its chip in Compare;
        # None: loaded by hand or from a shared view.
        self.run_name = None

    def name(self):
        return slide_name(self.paths['base']) if self.paths.get('base') else None

    def complete(self):
        return ('base' in self.paths and 'csv' in self.paths
                and ('mask' in self.paths or self.mask_provenance is not None))

    def input_path(self,key):
        if key == 'mask' and self.mask_provenance is not None:
            return 'Mask saved with the shared view'
        return self.paths.get(key)

    def mask_identity(self):
        if self.mask_provenance is not None:
            return self.mask_provenance['pixel_hash']
        return self.paths.get('mask')

    def same_files(self,other):
        """Whether other is a separate Slide loaded from the same three files."""
        return (other is not None and other is not self and self.complete() and other.complete()
                and all(same_file(self.paths[key],other.paths[key]) for key in ('base','csv'))
                and ((self.mask_provenance is not None and other.mask_provenance is not None
                      and self.mask_identity() == other.mask_identity())
                     or (self.mask_provenance is None and other.mask_provenance is None
                         and same_file(self.paths['mask'],other.paths['mask']))))

    def copy_inputs(self):
        """A separate Slide with the same files, so one of them can be changed."""
        copy = Slide()
        copy.paths = dict(self.paths)
        copy.base,copy.mask = self.base,self.mask
        copy.mask_provenance = deepcopy(self.mask_provenance)
        copy.collection_stamp = self.collection_stamp
        copy.collection_digests = dict(self.collection_digests)
        copy.mapping_folder = self.mapping_folder
        copy.analysis,copy.analysis_source,copy.analysis_note = self.run_settings()
        copy.ssim_blur,copy.ssim_path = self.ssim_blur,self.ssim_path
        copy.run_name = self.run_name
        return copy

    def run_settings(self):
        """(analysis, source, note), as settings_for gives them."""
        return self.analysis,self.analysis_source,self.analysis_note

    def collection_files(self):
        """The stamp's (base, mask, csv) identities while this Slide still uses the
        files it was opened with from the collection, else None (never opened from
        it, or an input was replaced by hand since)."""
        stamp = self.collection_stamp
        if stamp is None or self.mask_provenance is not None:
            return None
        files = (stamp[0],stamp[1][0],stamp[2][0])
        current = tuple(path_identity(self.paths.get(key,'')) for key in ('base','mask','csv'))
        return files if current == files else None

    def copy_loaded(self):
        """Independent input state, sharing arrays that the viewer only reads.

        Replacements and rebuilds assign new arrays to this Slide, so a copied
        tab can change any input without copying large images up front.
        """
        copy = self.copy_inputs()
        for name in ('distance','blur','distances','labels','skipped',
                     'nonoverlapping_patches','input_revision'):
            setattr(copy,name,getattr(self,name))
        return copy


def left_slide_attribute(name):
    """A tab attribute that reads and writes the left image's Slide."""
    return property(lambda self:getattr(self.slides[0],name),
                    lambda self,value:setattr(self.slides[0],name,value))


class WsiTab(W.QWidget):
    """One tab: a WSI on the left and, with Compare on, a second image on the right.

    The right image is another WSI, the same WSI at other thresholds, or empty
    with its load buttons. The sidebar holds the thresholds and results of both.
    """
    # After the controls or Results change: the second-monitor window's copies follow.
    controls_updated = C.Signal()
    paths = left_slide_attribute('paths')
    base = left_slide_attribute('base')
    mask = left_slide_attribute('mask')
    distance = left_slide_attribute('distance')
    blur = left_slide_attribute('blur')
    distances = left_slide_attribute('distances')
    labels = left_slide_attribute('labels')
    skipped = left_slide_attribute('skipped')
    nonoverlapping_patches = left_slide_attribute('nonoverlapping_patches')
    input_revision = left_slide_attribute('input_revision')

    def __init__(self, window):
        super().__init__()
        self.window = window
        self.slides = [Slide(),None]
        self.composite = None
        self.overlay_composite = None
        self.overlay_revision = -1
        self.busy = False
        self.immediate_preview_pending = False
        self.revision = 0
        self.job = None
        self.load_cancel = None
        self.load_generation = 0
        self.retry_wsi_request = None
        self.library_request = None
        self.pane_library_request = None
        self.library_search_revision = None
        self.library_pending_key = None
        self.build_queue = []
        self.overlay_b = None
        self.cache_key_a = self.cache_key_b = None
        # Show Difference: each pixel's group and the pixel counts (engine.agreement_codes),
        # the (left, right) heatmap keys they were made from, the layer drawn on the
        # right image and the Show choice it was coloured for, coarse counts while a
        # threshold handle is dragged, and the Show choice itself.
        self.diff_codes = self.diff_counts = self.cache_key_diff = None
        self.overlay_diff = self.diff_layer_choice = None
        self.diff_preview_counts = None
        self.difference_choice = 'all'
        self.view_b_source = None
        self.syncing_views = False
        self.sidebar_transition = False
        # A view opened from a .wsiview file: where it came from, and whether it was
        # edited since. importing holds the view while it is still being opened.
        self.imported = None
        self.import_changed = False
        self.import_baseline = None
        # Who created this tab's view and who edited it (view_file.history_of), once it
        # was opened from a file or exported; and its settings at that point, to list
        # what the next export changed. Kept when an input is replaced: that is an edit.
        self.view_history = None
        self.history_baseline = None
        # Whether Link Zoom and Pan could be used at the last update: it turns on by
        # itself when the same WSI first shows on both sides.
        self.link_was_available = False
        # Where a shared view was looking when opened (or last exported), for Reset.
        self.import_navigation = None
        # The threshold slider whose handle is being dragged: full renders wait for
        # the release, and a coarse heatmap follows the handle meanwhile.
        self.threshold_drag = None
        self.drag_preview_timer = C.QTimer(self)
        self.drag_preview_timer.setSingleShot(True)
        self.drag_preview_timer.setInterval(15)   # at most about one coarse render per frame
        self.drag_preview_timer.timeout.connect(self.render_drag_preview)
        self.importing = None
        # A magnification and stride change still being built: (tried, the window's
        # previous (analysis, chosen), {slide: its (analysis, source) before}).
        self.run_settings_trial = None
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(0,4,0,0)
        layout.setSpacing(4)
        self.view = SlideView()
        self.view_b = SlideView()
        self.active_view = self.view
        self.pane_overlays = [True,True]
        # Each side's own title: never shared with the other side or another tab.
        self.pane_titles = ['','']
        self.info_bars = []
        self.syncing_overlay_control = False
        workspace_frame = W.QFrame()
        self.workspace_frame = workspace_frame
        workspace_frame.setObjectName('imageWorkspace')
        workspace_layout = W.QVBoxLayout(workspace_frame)
        workspace_layout.setContentsMargins(6,6,6,6)
        workspace_layout.setSpacing(0)
        image_row = W.QHBoxLayout()
        image_row.setSpacing(8)
        self.image_row = image_row
        # Whether the right image is shown in the window's second-monitor window.
        self.right_detached = False
        self.image_labels = []
        self.image_headers = []
        self.image_frames = []
        self.source_chips = []   # each side's chip: where its files come from (pane_caption)
        self.source_menus = []
        self.recent_actions = {}   # pane: the runs opened before in its chip's menu (fill_source_menu)
        self.clear_buttons = []
        self.pane_stacks = []
        self.placeholder_buttons = []
        self.placeholder_ticks = []
        self.open_slide_choices = []
        for pane,view in enumerate((self.view,self.view_b)):
            frame = W.QWidget()
            column = W.QVBoxLayout(frame)
            column.setContentsMargins(0,0,0,0)
            column.setSpacing(6)
            caption = self.pane_caption(pane)
            caption.hide()
            column.addWidget(caption)
            self.image_headers.append(caption)
            # The title, WSI and inputs: a row of its own above the image.
            bar = PaneInfoBar(view)
            bar.title_edited.connect(lambda text,p=pane:self.set_pane_title(p,text))
            bar.notice_clicked.connect(lambda p=pane:self.go_to_thresholds(p))
            bar.eye.toggled.connect(lambda shown,p=pane:self.set_pane_overlay(p,shown))
            bar.eye.clicked.connect(lambda checked=False,v=view:v.setFocus(C.Qt.OtherFocusReason))
            column.addWidget(bar)
            self.info_bars.append(bar)
            # In Compare, a side shows its load buttons until it has an image.
            stack = W.QStackedWidget()
            # The caption is always shown with an empty side (Compare only).
            stack.addWidget(self.pane_placeholder(pane,caption.maximumHeight()+column.spacing()))
            stack.addWidget(view)
            stack.setCurrentIndex(1)
            column.addWidget(stack,1)
            self.pane_stacks.append(stack)
            if pane == 1:
                self.right_stack = stack
                self.comparison_divider = W.QFrame()
                self.comparison_divider.setObjectName('comparisonDivider')
                self.comparison_divider.setFrameShape(W.QFrame.NoFrame)
                self.comparison_divider.setFixedWidth(1)
                self.comparison_divider.hide()
                image_row.addWidget(self.comparison_divider)
            image_row.addWidget(frame,1)
            self.image_frames.append(frame)
            view.activated.connect(lambda v=view:self.set_active_view(v))
            view.navigation_changed.connect(lambda v=view:self.sync_views(v))
            view.place_chosen.connect(lambda v=view:self.share_place(v))
        self.image_frames[1].hide()
        workspace_layout.addLayout(image_row,1)
        layout.addWidget(workspace_frame,1)
        panel = W.QWidget()
        panel.setObjectName('sidebarContent')
        self.panel_layout = W.QVBoxLayout(panel)
        # Never squeeze the rows (which clips the text in the fields); the sidebar
        # scrolls instead when Compare adds the right image's settings.
        self.panel_layout.setSizeConstraint(W.QLayout.SetMinimumSize)
        self.panel_layout.setContentsMargins(14,4,14,4)
        self.panel_layout.setSpacing(18)
        scroll = SidebarCard(panel)
        scroll.setFixedWidth(SIDEBAR_WIDTH)
        self.sidebar = scroll
        self.sidebar_drawer = SidebarDrawer(scroll)
        self.sidebar_drawer.transition_started.connect(self.begin_sidebar_transition)
        self.sidebar_drawer.transition_finished.connect(self.finish_sidebar_transition)
        self.sidebar_drawer.handle.clicked.connect(self.focus_image)
        layout.addWidget(self.sidebar_drawer)
        self.section('Slide Collection',scope='Shared Across Tabs')
        # Only the title and the collection controls: the run folder box sits close under it.
        self.form.setSpacing(2)
        self.library_controls = LibraryControls(window.library)
        self.library_controls.selection_finished.connect(self.restore_library_focus,C.Qt.QueuedConnection)
        self.library_controls.stale_view = self.stale_collection_text
        self.library_controls.update_view = self.update_from_collection
        self.form.addWidget(self.library_controls)
        self.add_view_section()
        # Manual replacements follow the selected pane in Compare.
        self.inputs_section = self.section('Current Slide Inputs')
        self.advanced_inputs = AdvancedInputs()
        self.form.addWidget(self.advanced_inputs)
        self.upload_buttons,self.input_ticks = self.load_buttons(None,self.advanced_inputs.form)
        self.mapping_button = self.upload_buttons['csv']  # All three controls stay in Manual Inputs.
        # Only in tabs opened from a shared view: back to the view as it was opened.
        self.reset_button = ResetButton('↺ Reset')
        self.reset_button.setToolTip('Reset to the shared view: its thresholds, opacity, overlay, '
                                     'Compare options, zoom and position, as it was opened.')
        self.reset_button.setAccessibleName('Reset to Shared View')
        self.reset_button.setEnabled(False)
        self.reset_button.hide()
        self.reset_button.clicked.connect(self.reset_to_shared_view)
        self.heatmap_section = self.section('Heatmap',trailing=self.reset_button)
        self.setting_a_label = W.QLabel('LEFT')
        self.setting_a_label.setObjectName('helpSection')
        self.setting_a_label.hide()
        self.form.addWidget(self.setting_a_label)
        self.magnification,self.stride = self.analysis_fields(0)
        self.lower = self.threshold('Lower Threshold','e.g. 500',1e9)
        self.upper = self.threshold('Upper Threshold','e.g. 580',1e11)
        self.threshold_slider_a = self.threshold_slider(self.lower,self.upper)
        self.same_thresholds = ToggleSwitch('Same Thresholds for Both')
        self.same_thresholds.setToolTip('Use the left thresholds for the right WSI too')
        self.same_thresholds.hide()
        self.same_thresholds.toggled.connect(self.set_same_thresholds)
        self.form.addWidget(self.same_thresholds)
        self.scale_note = W.QLabel('These WSIs use different distance scales; '
                                   'separate thresholds are recommended.')
        self.scale_note.setObjectName('thresholdNote')
        self.scale_note.setWordWrap(True)
        self.scale_note.hide()
        self.form.addWidget(self.scale_note)
        # The right thresholds are rows of the sidebar itself, shown and hidden one by
        # one: a separate hidden box would keep a stale height and let them overflow.
        self.setting_b_label = W.QLabel('RIGHT')
        self.setting_b_label.setObjectName('helpSection')
        self.setting_b_label.setContentsMargins(0,8,0,0)
        self.form.addWidget(self.setting_b_label)
        self.magnification_b,self.stride_b = self.analysis_fields(1)
        # Shown whenever the right image is its own Slide, even with Same Thresholds.
        self.analysis_b_widgets = [self.magnification_b.title_label,self.magnification_b,
                                   self.stride_b.title_label,self.stride_b]
        self.lower_b = self.threshold('Lower Threshold','e.g. 500',1e9)
        self.upper_b = self.threshold('Upper Threshold','e.g. 580',1e11)
        self.threshold_slider_b = self.threshold_slider(self.lower_b,self.upper_b)
        self.setting_b_widgets = [self.setting_b_label,self.lower_b,self.lower_b.title_label,
                                  self.upper_b,self.upper_b.title_label,self.threshold_slider_b]
        self.show_setting_b(False)
        for widget in self.analysis_b_widgets:
            widget.hide()
        for spin in (self.lower,self.upper,self.lower_b,self.upper_b):
            spin.focus_after_enter = self.view_b if spin in (self.lower_b,self.upper_b) else self.view
            spin.committed.connect(self.apply_thresholds)
        for first,second in ((self.lower,self.upper),(self.lower_b,self.upper_b)):
            first.partner,second.partner = second,first
        # Overlay opacity in percent, typed (applied on Enter, like zoom) or slid.
        # The views draw the heatmap layer with it, so a change shows at once.
        self.opacity = self.add_field('Overlay Opacity',PercentField())
        self.opacity.setDecimals(0)
        self.opacity.setRange(0,100)
        self.opacity.setSingleStep(1)
        self.opacity.setValue(DEFAULT_OPACITY*100)
        self.opacity.allow_wheel_changes = False
        self.opacity.setKeyboardTracking(False)
        self.opacity.focus_after_enter = self.view
        self.opacity.setAccessibleName('Overlay opacity percentage')
        self.opacity_slider = OpacitySlider()
        self.opacity_slider.setValue(round(self.opacity.value()))
        self.opacity_slider.setAccessibleName('Overlay opacity')
        # The image takes focus first, so a value still being typed is committed.
        self.opacity_slider.pressed.connect(self.focus_image)
        self.opacity_slider.valueChanged.connect(self.opacity.setValue)
        self.opacity.valueChanged.connect(self.opacity_changed)
        self.form.addWidget(self.opacity_slider)
        self.apply_opacity()
        self.form.addSpacing(2)
        self.build_button = W.QPushButton('Build Heatmap')
        self.build_button.setObjectName('primary')
        self.build_button.setMinimumHeight(24)
        self.build_button.clicked.connect(self.build_clicked)
        self.form.addWidget(self.build_button)
        self.lower.valueChanged.connect(self.schedule)
        self.upper.valueChanged.connect(self.schedule)
        self.lower_b.valueChanged.connect(self.schedule)
        self.upper_b.valueChanged.connect(self.schedule)
        self.show_overlay.toggled.connect(self.toggle_overlay)
        self.timer = C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(180)
        self.timer.timeout.connect(self.preview)
        self.section('Results')
        self.status = W.QLabel()
        self.status.setObjectName('status')
        self.status.setWordWrap(True)
        self.status.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        self.set_status('Search the slide collection, or load an image, mask and CSV using Manual Inputs.')
        self.form.addWidget(self.status)
        self.loading_overlay = WorkspaceLoading(workspace_frame)
        self.pane_loading_overlays = [WorkspaceLoading(stack) for stack in self.pane_stacks]
        for overlay in (self.loading_overlay,*self.pane_loading_overlays):
            overlay.cancelled.connect(self.cancel_loading)
        for stack,overlay in zip(self.pane_stacks,self.pane_loading_overlays):
            stack.currentChanged.connect(overlay.raise_above_content)
        for overlay in (self.loading_overlay,*self.pane_loading_overlays):
            # The card's percentage follows its bar as it glides.
            overlay.bar.valueChanged.connect(lambda value,bar=overlay.bar:self.update_processing()
                                             if bar is self.processing_bar and self.processing_fraction is not None
                                             else None)
        self.processing_overlay = self.loading_overlay
        # Existing progress accessors now refer to the on-canvas card.
        self.processing_label = self.processing_overlay.label
        self.processing_bar = self.processing_overlay.bar
        self.cancel_load_button = self.processing_overlay.cancel_button
        self.retry_load_button = W.QPushButton('Retry WSI Loading')
        self.retry_load_button.clicked.connect(self.retry_wsi_loading)
        self.retry_load_button.hide()
        self.form.addWidget(self.retry_load_button)
        self.processing_clock = C.QElapsedTimer()
        self.processing_stage = ''
        self.processing_fraction = None
        self.processing_timer = C.QTimer(self)
        self.processing_timer.setInterval(100)
        self.processing_timer.timeout.connect(self.update_processing)
        self.panel_layout.addStretch()
        # A clicked button or switch hands focus back to the image, so it is not
        # left outlined and the letter shortcuts keep working. It still takes
        # focus first, so a typed threshold or opacity is applied before the click.
        for control in (self.build_button,self.fit_button,self.show_overlay,self.compare,
                        self.same_thresholds,self.link_views,self.difference):
            control.clicked.connect(self.focus_image)
        # Any settings change marks an imported view as changed since import.
        for field in (self.lower,self.upper,self.lower_b,self.upper_b,self.opacity):
            field.valueChanged.connect(self.note_change)
        for switch in (self.show_overlay,self.compare,self.same_thresholds,self.link_views):
            switch.toggled.connect(self.note_change)
        self.update_inputs()
        self.update_controls()
        self.window.tabs.currentChanged.connect(self.refresh_open_slide_choices)

    # ----- layout pieces

    def copy_from(self,source):
        """Initialize a fresh ordinary tab from an idle tab, including its hidden right pane."""
        views = (self.view,self.view_b)
        original_views = (source.view,source.view_b)
        navigation = [(view.auto_fit,G.QTransform(view.transform()),
                       C.QPointF(view.mapToScene(view.viewport().rect().center())),
                       C.QPointF(view.zoom_point) if view.zoom_point is not None else None)
                      for view in original_views]
        active_right = source.active_view is source.view_b
        pending = source.timer.isActive() or source.immediate_preview_pending
        immediate_pending = source.immediate_preview_pending
        scroll = source.sidebar.verticalScrollBar().value()
        # Preserve sharing within a same-WSI comparison, never between tabs'
        # mutable Slide objects or path dictionaries.
        self.pane_overlays = list(source.pane_overlays)
        self.pane_titles = list(source.pane_titles)
        copies = {}
        self.slides = []
        for slide in source.slides:
            if slide is not None and id(slide) not in copies:
                copies[id(slide)] = slide.copy_loaded()
            self.slides.append(copies[id(slide)] if slide is not None else None)
        controls = (self.compare,self.same_thresholds,self.link_views,self.difference,self.show_overlay,
                    self.lower,self.upper,self.lower_b,self.upper_b,*views)
        blockers = [C.QSignalBlocker(control) for control in controls]
        try:
            for name in ('compare','same_thresholds','link_views','show_overlay'):
                getattr(self,name).setChecked(getattr(source,name).isChecked())
            self.difference.setChecked(source.difference.isChecked())
            # The copy keeps the source's link choice instead of turning it on by default.
            self.link_was_available = source.link_was_available
            for name in ('lower','upper','lower_b','upper_b'):
                field,original = getattr(self,name),getattr(source,name)
                field.setValue(original.value())
                field.setText(original.text())
            self.set_opacity_fraction(source.opacity_fraction())
            self.revision,self.overlay_revision = source.revision,source.overlay_revision
            self.composite,self.overlay_composite = source.composite,source.overlay_composite
            self.overlay_b = source.overlay_b
            for pane,name in enumerate(('cache_key_a','cache_key_b')):
                key = getattr(source,name)
                slide = self.slides[pane]
                setattr(self,name,(slide.serial,*key[1:]) if key is not None and slide is not None else None)
            self.difference_choice = source.difference_choice
            self.difference_picker.set_choice(self.difference_choice)
            if source.difference_shown():
                # The same pixels: the copy's heatmap keys stand for the same heatmaps.
                self.diff_codes,self.diff_counts = source.diff_codes,source.diff_counts
                self.overlay_diff,self.diff_layer_choice = source.overlay_diff,source.diff_layer_choice
                self.cache_key_diff = (self.cache_key_a,self.cache_key_b)
            drawer = self.sidebar_drawer
            drawer.expanded = source.sidebar_drawer.expanded
            drawer.setFixedWidth(drawer.expanded_width if drawer.expanded else drawer.HANDLE_WIDTH)
            drawer.content.setVisible(drawer.expanded)
            drawer.update_handle()
            self.update_compare_layout()
            for pane,(view,original) in enumerate(zip(views,original_views)):
                slide = self.slides[pane]
                if slide is not None and slide.base is not None:
                    pixmap = original.item.pixmap()
                    view.display(slide.base,False,pixmap if not pixmap.isNull() else None)
                    overlay = self.pane_layer(pane)
                    if overlay is not None:
                        pixmap = original.overlay_item.pixmap()
                        # A copy of a heatmap already shown: it appears at once, without a fade.
                        view.cache_overlay(overlay,original.overlay_item.isVisible(),
                                           pixmap if not pixmap.isNull() else None,fade=False)
                    if pane == 1:
                        self.view_b_source = slide.base
            self.status.setTextFormat(source.status.textFormat())
            self.status.setText(source.status.text())
            self.status.setToolTip(source.status.toolTip())
            self.set_active_view(self.view_b if active_right else self.view)
            self.update_controls()
        finally:
            del blockers
        self.timer.stop()
        self.update_tab_name()   # fresh tab: no imported/modified/duplicate marker

        def restore():
            # The new tab must be visible with its final Compare/sidebar layout
            # before restoring manual centres; linked panes restore independently.
            self.syncing_views = True
            try:
                self.layout().activate()
                for view,(fit,transform,center,point) in zip(views,navigation):
                    view.fit_timer.stop()
                    view.auto_fit = fit
                    if not view.item.pixmap().isNull():
                        if fit:
                            view.fit_to_viewport()
                        else:
                            view.setTransform(transform)
                            view.restore_center(center)
                    view.zoom_point = point
                    view.schedule_tiles()
                self.sidebar.verticalScrollBar().setValue(scroll)
            finally:
                self.syncing_views = False
            if not self.active_view.item.pixmap().isNull():
                self.sync_zoom_percentage(self.active_view.transform().m11()*100)
            if pending:
                self.immediate_preview_pending = immediate_pending
                self.timer.start()
        C.QTimer.singleShot(0,self,restore)

    def available_open_slides(self):
        records = []
        tabs = self.window.tabs
        for index in range(tabs.count()):
            source = tabs.widget(index)
            if source is self or source.busy or source.importing or source.comparing():
                continue
            for pane,slide in source.shown_slides():
                if slide.base is not None:
                    records.append((source,pane,slide,slide.name() or 'Untitled WSI'))
        counts = {}
        for *_,name in records:
            counts[name] = counts.get(name,0)+1
        return [(source,pane,slide,name+(f' — Tab {tabs.indexOf(source)+1}'
                                        if counts[name] > 1 else ''))
                for source,pane,slide,name in records]

    def refresh_open_slide_choices(self,*args):
        for chooser in self.open_slide_choices:
            chooser.refresh()

    def use_open_slide(self,pane,source,source_pane,original):
        # Check the live identity: a popup selection may outlive a source change.
        if (self.busy or not self.comparing() or self.pane_has_image(pane)
                or not any(self.window.tabs.widget(i) is source for i in range(self.window.tabs.count()))
                or source.busy or source.importing or source.comparing() or source_pane != 0
                or source.slides[source_pane] is not original or original.base is None):
            self.refresh_open_slide_choices()
            return
        self.pane_library_request = None
        self.retry_load_button.hide()
        slide = original.copy_loaded()
        values = [field.value() for field in source.threshold_fields(source_pane)]
        source_view = source.view if source_pane == 0 else source.view_b
        navigation = self.navigation(source_view)
        self.timer.stop()
        if pane:
            self.set_right(slide)
        else:
            self.slides[0] = slide
            self.view.display(slide.base,True,source_view.item.pixmap())
        self.same_thresholds.setChecked(False)
        fields = (self.lower,self.upper) if pane == 0 else (self.lower_b,self.upper_b)
        for field,value in zip(fields,values):
            field.setValue(value)
        self.pane_overlays[pane] = source.pane_overlays[source_pane]
        self.update_compare_layout()
        target = self.view if pane == 0 else self.view_b
        self.set_active_view(target)
        self.schedule()
        self.update_controls()
        # Wait for the placeholder/header layout to settle before restoring focus.
        C.QTimer.singleShot(0,self,lambda:self.restore_navigation(target,navigation)
                            if self.slides[pane] is slide else None)
        self.focus_image()

    def load_buttons(self,pane,form):
        """Load Base Image, Tissue Mask and Mapping CSV buttons for one side, with their ticks."""
        buttons,ticks = {},{}
        for key,title in INPUT_TITLES.items():
            button = W.QPushButton(title)
            button.clicked.connect(lambda checked=False,k=key:self.load(k,self.active_pane() if pane is None else pane))
            button.setProperty('loaded',False)
            button.setAccessibleName(title + ': no file loaded')
            buttons[key] = button
            ticks[key] = self.input_tick(button)
            form.addWidget(button)
        return buttons,ticks

    def pane_caption(self,pane):
        """The WSI name over an image, with its source chip (a run, or Manual inputs: a
        run folder or one file can be chosen from it) and the button that clears it."""
        caption = W.QWidget()
        caption.setFixedHeight(68)
        column = W.QVBoxLayout(caption)
        column.setContentsMargins(8,6,8,6)
        column.setSpacing(4)
        column.addStretch()
        label = W.QLabel()
        label.setObjectName('comparisonCaption')
        label.setAlignment(C.Qt.AlignCenter)
        column.addWidget(label)
        self.image_labels.append(label)
        row = W.QHBoxLayout()
        row.setSpacing(6)
        row.addStretch()
        # One chip: where this side's files come from (a run, or Manual inputs); its
        # dropdown chooses another run folder for the WSI shown, or replaces one file.
        chip = SourceChip()
        chip.setFocusPolicy(C.Qt.TabFocus)
        # The toolbar menu, as Use Slide from Tab, Menu and Help: it opens at once, its
        # panel edge under the chip, with the panel's own rounded shadow.
        menu = ToolbarMenu(chip,chip)
        menu.setWindowFlags(menu.windowFlags()|C.Qt.FramelessWindowHint|C.Qt.NoDropShadowWindowHint)
        menu.setAttribute(C.Qt.WA_TranslucentBackground)
        choices = (('Choose Run Folder…',lambda:self.pick_pane_run(pane)),None,
                   ('Replace Base Image / WSI…',lambda:self.load('base',pane)),
                   ('Replace Tissue Mask…',lambda:self.load('mask',pane)),
                   ('Replace Mapping CSV…',lambda:self.load('csv',pane)))
        for choice in choices:
            if choice is None:
                menu.addSeparator()
                continue
            action = menu.addAction(choice[0])
            action.triggered.connect(choice[1])
        # The runs opened before go under Choose Run Folder…, filled as the menu opens
        # (before fit_menu_width, which needs its items).
        separator = menu.actions()[1]
        menu.aboutToShow.connect(lambda pane=pane,menu=menu,separator=separator:
                                 self.fill_source_menu(pane,menu,separator))
        menu.aboutToHide.connect(chip.clearFocus)
        chip.arrow.follow(menu)
        # Attached as Menu and Help attach theirs: Qt opens and closes it (with the system's
        # menu animation), and a click on the chip while it is open just closes it.
        chip.menu_panel = menu
        menu.aboutToShow.connect(chip.fit_menu_width)
        chip.setMenu(menu)
        row.addWidget(chip)
        self.source_chips.append(chip)
        self.source_menus.append(menu)
        clear = WsiTabBar.tab_button(caption,'tabClose',f'Clear the {PANE_NAMES[pane]} image',line_icon(draw_close))
        clear.clicked.connect(self.clear_right if pane else self.clear_left)
        row.addWidget(clear)
        self.clear_buttons.append(clear)
        row.addStretch()
        column.addLayout(row)
        column.addStretch()
        return caption

    def pane_placeholder(self,pane,header=0):
        """An empty side in Compare: one card with library search, open tabs and manual inputs.
        header: the caption height above it, balanced so the card centres in the whole pane."""
        page = PanePlaceholder(self,pane,PANE_NAMES[pane],header)
        card = page.card
        self.open_slide_choices.append(card)
        load_buttons,ticks = self.load_buttons(pane,card.manual.form)
        self.placeholder_buttons.append(load_buttons)
        self.placeholder_ticks.append(ticks)
        if pane:
            # Shown only while the left side has a WSI (see update_controls).
            self.same_wsi_button = card.same_button
            self.same_wsi_button.clicked.connect(self.use_same_wsi)
        else:
            # Shown only while the right side has its own WSI (see update_controls).
            self.same_wsi_as_right_button = card.same_button
            self.same_wsi_as_right_button.clicked.connect(self.use_same_wsi_as_right)
        return page

    def restore_library_focus(self):
        # Native pickers restore their launcher focus while closing. Move it only
        # after that restoration, and never focus a tab the user switched away from.
        if self.window.tabs.currentWidget() is self:
            self.focus_image()

    def focus_image(self):
        """Focus the last used image, the other one if it is hidden, or else the empty
        side's load card itself, so no button is left outlined."""
        panes = (0,1) if self.active_view is self.view else (1,0)
        for pane in panes:
            if self.pane_stacks[pane].currentIndex() == 1 and (pane == 0 or self.comparing()):
                view = self.view if pane == 0 else self.view_b
                self.set_active_view(view)
                view.setFocus(C.Qt.OtherFocusReason)
                return
        self.pane_stacks[panes[0]].currentWidget().setFocus(C.Qt.OtherFocusReason)

    def show_pane_page(self,pane,image):
        """Show a side's image (True) or its load card (False). Hiding a focused image
        would hand focus to the first load button, so focus moves on as above instead."""
        stack = self.pane_stacks[pane]
        index = 1 if image else 0
        if stack.currentIndex() == index:
            return
        focused = W.QApplication.focusWidget()
        had_focus = focused is not None and (focused is stack or stack.isAncestorOf(focused))
        stack.setCurrentIndex(index)
        if had_focus:
            self.focus_image()

    def has_heatmap(self):
        return self.overlay_composite is not None or (self.comparing() and self.overlay_b is not None)

    # ----- the two sides

    def comparing(self):
        return self.compare.isChecked()

    def right_is_other_wsi(self):
        right = self.slides[1]
        return right is not None and right is not self.slides[0]

    def same_wsi_on_both_sides(self):
        """Both sides show one WSI: the same inputs, or other inputs (such as another
        mapping CSV or mask) of a slide with the same name."""
        left,right = self.slides
        if left is None or right is None:
            return False
        if right is left:
            return True
        bases = left.paths.get('base'),right.paths.get('base')
        return all(bases) and input_slide_id(bases[0],'base') == input_slide_id(bases[1],'base')

    def navigation_link_available(self):
        """Zoom and pan can be linked once both sides show the same WSI's image."""
        right = self.slides[1]
        return (self.base is not None and self.same_wsi_on_both_sides()
                and (right is self.slides[0] or right.base is not None))

    def uses_same_thresholds(self):
        return self.comparing() and self.right_is_other_wsi() and self.same_thresholds.isChecked()

    def threshold_fields(self,pane):
        """The lower and upper threshold fields that apply to the left (0) or right (1) image."""
        if pane == 0 or self.uses_same_thresholds():
            return self.lower,self.upper
        return self.lower_b,self.upper_b

    def clear_thresholds_of(self,slide):
        """Empty the thresholds of each image showing slide: its distances now come
        from another mapping run, where old values would mean something else (raw
        500 against normalized 1.4) and stretch the slider across both scales.
        Returns whether any were cleared."""
        cleared = False
        for pane,shown in self.shown_slides():
            if shown is not slide:
                continue
            fields = self.threshold_fields(pane)
            if any(field.value() is not None for field in fields):
                cleared = True
            blockers = [C.QSignalBlocker(field) for field in fields]
            for field in fields:
                field.setValue(None)
            del blockers
            for slider in self.threshold_sliders():
                if slider.fields[0] is fields[0]:
                    self.sync_threshold_slider(slider)   # the track goes back to this slide's distances
        return cleared

    def shown_slides(self):
        """(pane, Slide) for the left image and, with Compare on, a loaded right image."""
        shown = [(0,self.slides[0])]
        if self.comparing() and self.slides[1] is not None:
            shown.append((1,self.slides[1]))
        return shown

    def where(self,pane):
        """' for the right image' in Compare, else nothing."""
        return f' for the {PANE_NAMES[pane]} image' if self.comparing() else ''

    def right_has_image(self):
        right = self.slides[1]
        return right is not None and right.base is not None

    def pane_has_image(self,pane):
        return self.base is not None if pane == 0 else self.right_has_image()

    def wsi_name(self):
        """The WSI name, 'left vs right' when Compare shows two WSIs, or None before any is loaded."""
        names = [self.slides[0].name()]
        if self.comparing() and self.right_is_other_wsi():
            names.append(self.slides[1].name())
        names = [name for index,name in enumerate(names) if name and name not in names[:index]]
        if (not names and self.library_request is not None and self.library_pending_key is not None
                and not (self.load_cancel is not None and self.load_cancel.is_set())):
            return self.library_request[0].name
        return COMPARE_JOIN.join(names) or None

    # ----- controls

    def update_zoom_availability(self):
        """Any shown image can zoom, with or without its mask, CSV or thresholds."""
        for pane,view in enumerate((self.view,self.view_b)):
            view.zoom_enabled = self.pane_has_image(pane) and (pane == 0 or self.comparing())
            if not view.zoom_enabled:
                view.zoom_press_position = None
        self.update_fit_button()

    def fit_needed(self,view):
        """Whether Fit would change anything for view: it shows an image away from Fit,
        or (linked in Compare) the other image is. Already at Fit, Fit is disabled."""
        if not view.zoom_enabled:
            return False
        if self.comparing() and self.link_views.isChecked():
            return any(other.zoom_enabled and other.zoomed_in() for other in (self.view,self.view_b))
        return view.zoomed_in()

    def update_fit_button(self):
        """Fit follows the selected image's Fit state; enabling or disabling cross-fades."""
        if not hasattr(self,'fit_button'):
            return   # still being built
        needed = self.fit_needed(self.active_view)
        if needed != self.fit_button.isEnabled():
            crossfade(self.fit_button)
            self.fit_button.setEnabled(needed)
        self.fit_button.setToolTip(self.fit_tooltip())
        self.show_zoom()
        if self.right_detached:
            self.controls_updated.emit()   # the second window's Fit follows the right image

    def threshold_problem(self,panes=None):
        """What the thresholds still need, for the images of one window: panes, else
        those this window shows (only the left one while the right is in the second
        window). A window with one image says it without naming a side."""
        if panes is None:
            panes = (0,) if self.right_detached else (0,1)
        own = len(panes) == 1 and self.comparing()   # one window's own image
        missing,invalid = [],[]
        for pane,slide in self.shown_slides():
            if pane not in panes or slide.distance is None:
                continue
            lower,upper = (field.value() for field in self.threshold_fields(pane))
            if lower is None or upper is None:
                missing.append(pane)
            elif upper < lower:
                invalid.append(pane)
        def side(panes):
            if own:
                return ''
            if self.comparing() and len(panes) == 2:
                return ' for both images'
            return self.where(panes[0])
        messages = []
        if missing:
            messages.append('Enter the lower and upper thresholds'+side(missing)+'.')
        if invalid:
            messages.append('The upper threshold must be at least the lower threshold'+side(invalid)+'.')
        return ' '.join(messages)

    def update_threshold_prompts(self):
        """Once a distance map is ready, ask for missing thresholds: a card over
        each image without them, and Build Heatmap waits until they are entered.
        A right WSI missing inputs says which ones."""
        self.update_zoom_availability()
        missing = []
        for pane,view in ((0,self.view),(1,self.view_b)):
            slide = self.slides[pane] if pane == 0 or self.comparing() else None
            if slide is None:
                view.set_notice()
                continue
            lower,upper = self.threshold_fields(pane)
            empty = lower.value() is None or upper.value() is None
            if slide.distance is not None and empty:
                view.set_notice('No Thresholds Entered','Enter the lower and upper thresholds to build the heatmap')
                missing.append(pane)
                view.set_overlay_visible(False,fade=True)   # fades out as the card fades in
            elif slide.distance is not None and upper.value() < lower.value():
                view.set_notice('Invalid Thresholds','The upper threshold must be at least the lower threshold')
                missing.append(pane)
                view.set_overlay_visible(False,fade=True)   # fades out as the card fades in
            elif (slide.distance is not None and view.notice and view.notice[0] in THRESHOLD_CARDS
                  and self.heatmap_pending() and self.threshold_drag is None):
                # Valid now, but the heatmap is still rendering: keep the card (saying so)
                # until it is ready, so the card fades out as the heatmap fades in.
                view.set_notice(*UPDATING_CARD)
            elif self.comparing() and slide.base is not None and not slide.complete():
                needed = [lower_first(INPUT_NAMES[key]) for key in INPUT_NAMES if slide.input_path(key) is None]
                view.set_notice('Inputs Missing','Load the ' + ' and '.join(needed) + ' for this WSI')
            else:
                view.set_notice()
        self.threshold_missing_panes = missing
        if self.right_detached:
            # The right image is in the second-monitor window, with its own Build
            # Heatmap (build_enabled((1,))): this one is for the left image only.
            self.build_button.setEnabled(self.build_enabled((0,)))
            self.build_button.setToolTip('' if self.build_button.isEnabled() or 0 not in missing
                                         else 'Enter the lower and upper thresholds')
            self.controls_updated.emit()   # the second window's button follows its thresholds
        elif missing:
            self.build_button.setEnabled(False)
            self.build_button.setToolTip(self.threshold_problem().rstrip('.'))
        else:
            # Before a distance map exists, Build Heatmap must stay usable so a
            # failed build can be retried.
            self.build_button.setEnabled(any(slide.complete() for _,slide in self.shown_slides()))
            self.build_button.setToolTip('')
        if not self.busy:
            problem = self.threshold_problem()
            if problem:
                if self.has_heatmap():
                    self.update_results()
                else:
                    self.set_status(problem)
                    self.threshold_status_active = True
            elif getattr(self,'threshold_status_active',False):
                self.set_status('Thresholds entered. Build the heatmap.')
                self.update_results_if_ready()

    def update_controls(self):
        self.update_sidebar_panes()
        # The reload arrow follows this tab's views (it is cheap: at most two).
        self.library_controls.refresh_reload()
        self.compare.setEnabled(self.library_pending_key is None
                                and not (self.busy and self.pane_library_request is not None))
        can_link = self.navigation_link_available()
        if can_link and not self.link_was_available and self.comparing():
            # The same WSI now shows on both sides: link them by default. An opened
            # view sets its own choice after this, and a later untick is kept.
            self.link_views.setChecked(True)
        self.link_was_available = can_link
        self.update_info_bars()
        self.link_views.setEnabled(self.comparing() and can_link)
        self.link_views.setToolTip('Zoom and pan both images together' if can_link else
                                  'Linked navigation is available when comparing the same WSI.')
        if not can_link:
            self.link_views.setChecked(False)
        # Show Difference needs one WSI on both sides. It turns off only once the sides
        # show different WSIs: an emptied side, or another run of the WSI still loading,
        # keeps the choice, and so does Compare off (as for Link Zoom and Pan).
        can_differ = self.same_wsi_on_both_sides()
        left,right = self.slides
        other_wsi = (not can_differ and right is not None and left.paths.get('base') is not None
                     and right.paths.get('base') is not None)
        if other_wsi and self.difference_side() is not None:
            blocker = C.QSignalBlocker(self.difference)
            self.difference.setChecked(False)
            del blocker
            self.show_difference_layers()
        self.difference.setEnabled(self.comparing() and can_differ)
        self.difference.setToolTip(DIFFERENCE_TIP if can_differ else DIFFERENCE_NEEDS)
        self.sync_difference_picker(self.difference_picker)
        # Thresholds need their image's distance map; overlay controls need a rendered heatmap.
        for control in (self.lower,self.upper):
            control.setEnabled(self.distance is not None)
        right = self.slides[1]
        for control in (self.lower_b,self.upper_b):
            control.setEnabled(right is not None and right.distance is not None)
        for slider in self.threshold_sliders():
            self.sync_threshold_slider(slider)
        self.show_analysis()
        self.update_reset_button()
        self.opacity.setEnabled(self.has_heatmap())
        self.opacity_slider.setEnabled(self.has_heatmap())
        self.show_overlay.setEnabled(self.active_overlay() is not None)
        self.update_overlay_eyes()
        # Each side offers the other side's WSI only while there is one to use.
        self.same_wsi_button.setVisible(self.base is not None)
        self.same_wsi_as_right_button.setVisible(self.right_is_other_wsi() and self.right_has_image())
        self.update_threshold_prompts()
        self.refresh_open_slide_choices()
        self.window.update_actions()
        self.window.tabs.tabBar().update()
        self.controls_updated.emit()

    # ----- titles and the info bars over the images

    def set_pane_title(self,pane,title):
        """A side's own title: typing it changes nothing on the other side or in other tabs."""
        title = clean_title(title)
        if self.pane_titles[pane] != title:
            self.pane_titles[pane] = title
            self.update_info_bars()
            self.update_tab_name()
            self.update_results_if_ready()

    def pane_label(self,pane):
        """How an image is named where both sides are: its title, or Left / Right."""
        return self.pane_titles[pane] or PANE_NAMES[pane].capitalize()

    def go_to_thresholds(self,pane):
        """From the title row's short card: put the cursor in that image's Lower
        Threshold, opening the sidebar that holds it (this window's, or the second
        window's for a Dual tab's right image) first when it is closed."""
        field = self.threshold_fields(pane)[0]
        if not field.isEnabled():
            return
        drawer = field.parentWidget()
        while drawer is not None and not isinstance(drawer,SidebarDrawer):
            drawer = drawer.parentWidget()
        if drawer is not None and not drawer.expanded:
            drawer.toggle()
            def focus():
                drawer.transition_finished.disconnect(focus)
                if field.isVisible() and field.isEnabled():
                    field.setFocus(C.Qt.OtherFocusReason)
            drawer.transition_finished.connect(focus)
            return
        field.setFocus(C.Qt.OtherFocusReason)

    def update_info_bars(self):
        """Each shown image's row, with its title."""
        for pane,bar in enumerate(self.info_bars):
            slide = self.slides[pane]
            shown = (slide is not None and slide.base is not None
                     and (pane == 0 or (self.comparing() and self.right_has_image())))
            if shown:
                bar.set_title(self.pane_titles[pane])
            bar.set_available(shown)

    # ----- the right image on a second monitor

    def update_monitors_button(self):
        """The second-monitor badge: shown only when this computer has a second monitor
        (always in a development build), and usable in Compare; its tooltip says why
        when it is not. Its checked state follows the actual companion window."""
        if not hasattr(self,'monitors_button'):
            return   # the sidebar is still being built
        button = self.monitors_button
        shown = self.window.second_monitor_available() or self.window.second_window_button_shown()
        button.setVisible(shown)
        blocker = C.QSignalBlocker(button)
        changed = button.isChecked() != self.right_detached
        button.setChecked(self.right_detached)
        del blocker
        if changed:
            # Blocked, toggled does not fade its colors: without this the teal of Dual
            # stayed after the second window was closed, until the pointer passed over.
            button.fade_colors()
        button.setEnabled(self.comparing() and shown)
        if not self.comparing():
            button.setChecked(False)
            tip = 'Make this a Dual tab: show its right image in the second window. Turn on Compare first.'
        elif button.isChecked():
            tip = 'This is a Dual tab: its right image is in the second window. Click to bring it back here.'
        else:
            tip = 'Make this a Dual tab: show its right image in the second window'
        button.setToolTip(tip)

    def detach_right(self,holder):
        """Move the right image (its header, title row and view) into holder, a layout
        of the second-monitor window. It stays part of this tab: linking, thresholds,
        Results and exports work as before."""
        if self.right_detached:
            return
        frame = self.image_frames[1]
        self.right_home = self.image_row.indexOf(frame)
        self.image_row.removeWidget(frame)
        holder.addWidget(frame)
        frame.setVisible(self.comparing())
        self.right_detached = True
        self.right_opacity = self.opacity.value()   # its own from now on, starting the same
        self.comparison_divider.hide()
        self.update_threshold_prompts()   # each window's Build Heatmap for its own image
        self.update_tab_name()            # the Dual icon in place of Compare's
        self.update_results_if_ready()   # each window shows its own image's results
        C.QTimer.singleShot(0,self,self.fit_detached_views)

    def attach_right(self):
        """Put the right image back beside the left one."""
        if not self.right_detached:
            return
        frame = self.image_frames[1]
        holder = frame.parentWidget().layout() if frame.parentWidget() is not None else None
        if holder is not None:
            holder.removeWidget(frame)
        self.image_row.insertWidget(self.right_home,frame,1)   # re-parents it here, without a flash
        self.right_detached = False
        self.right_opacity = None          # back to the shared opacity
        self.apply_opacity()
        self.update_threshold_prompts()
        self.update_tab_name()             # Compare's icon again
        frame.setVisible(self.comparing())
        self.comparison_divider.setVisible(self.comparing())
        self.update_results_if_ready()
        C.QTimer.singleShot(0,self,self.fit_detached_views)

    def fit_detached_views(self):
        """Both images changed size: fitted views fit again, zoomed ones keep their zoom."""
        for view in (self.view,self.view_b):
            if view.auto_fit:
                view.fit()
        self.sync_views(self.active_view)

    def update_compare_layout(self):
        """Show the right image, its sidebar settings and the image headers only in Compare."""
        on = self.comparing()
        self.update_sidebar_panes()
        self.link_views.setVisible(on)
        self.difference.setVisible(on)
        self.compare_options.setVisible(on)
        self.image_frames[1].setVisible(on)
        self.comparison_divider.setVisible(on and not self.right_detached)
        self.update_monitors_button()
        for header in self.image_headers:
            header.setVisible(on)
        self.update_inputs()
        self.update_zoom_availability()

    def update_sidebar_panes(self):
        """Pane cards own Compare inputs; only loaded panes need thresholds."""
        on = self.comparing()
        left,right = self.pane_has_image(0),self.pane_has_image(1)
        heatmap_visible = not on or left or right
        for widget in (self.heatmap_section,self.opacity,self.opacity.title_label,self.opacity_slider,self.build_button):
            widget.setVisible(heatmap_visible)
        self.inputs_section.setVisible(not on)
        shared = on and left and right and self.uses_same_thresholds()
        # The right image always has its own magnification and stride under RIGHT, so
        # LEFT stays LEFT with Same Thresholds; the switch says the thresholds are shared.
        own_right = on and right
        self.setting_a_label.setText('LEFT & RIGHT' if shared and not own_right else 'LEFT')
        self.setting_a_label.setVisible(on and left)
        for widget in (self.magnification,self.magnification.title_label,self.stride,self.stride.title_label,
                       self.lower,self.lower.title_label,self.upper,self.upper.title_label,self.threshold_slider_a):
            widget.setVisible(not on or left)
        self.same_thresholds.setVisible(on and left and right and self.right_is_other_wsi())
        self.show_setting_b(on and right and not shared)
        for widget in self.analysis_b_widgets:
            widget.setVisible(own_right)
        self.setting_b_label.setVisible((on and right and not shared) or own_right)
        self.update_scale_note()

    def update_inputs(self):
        """Ticks, chips and image headers for the files on each side."""
        active_slide = self.slides[self.active_pane()]
        for key,path in ((key,active_slide.input_path(key) if active_slide is not None else None) for key in INPUT_NAMES):
            self.mark_loaded(self.upload_buttons[key],self.input_ticks[key],path)
        self.upload_buttons['mask'].setText('Tissue Mask — Replace…' if active_slide is not None and active_slide.mask_provenance
                                            else INPUT_TITLES['mask'])
        right = self.slides[1]
        for pane,slide in enumerate(self.slides):
            for key in INPUT_NAMES:
                path = slide.input_path(key) if slide is not None else None
                self.mark_loaded(self.placeholder_buttons[pane][key],self.placeholder_ticks[pane][key],path)
        for pane,chip in enumerate(self.source_chips):
            slide = self.slides[pane]
            # An empty side shows its own card instead.
            chip.setVisible(self.pane_has_image(pane))
            if slide is not None:
                complete = slide.complete()
                label = (slide.run_name or ('Saved view' if slide.mask_provenance is not None else 'Manual inputs')
                         if complete else 'Inputs missing')
                # Short: where the files come from, and what is missing. The full paths are
                # in the tab's Copy File Paths.
                missing = [lower_first(INPUT_NAMES[key]) for key in INPUT_NAMES if not slide.input_path(key)]
                if not complete:
                    tip = 'Missing: ' + ', '.join(missing)
                elif slide.run_name:
                    tip = 'Image, mask and CSV from this run'
                elif slide.mask_provenance is not None:
                    tip = 'Files of the shared view'
                else:
                    tip = 'Files chosen by hand'
                tip += '\nClick to choose a run folder or replace a file'
                chip.set_full_text(label,'Run' if slide.run_name and complete else 'Files',not complete)
                chip.setToolTip(tip)
                chip.setAccessibleName(f'Inputs of the {PANE_NAMES[pane]} image: {label}')
            name = slide.name() if slide is not None else None
            self.image_labels[pane].setText(name or PANE_NAMES[pane].capitalize())
        self.clear_buttons[0].setVisible(bool(self.paths))
        self.clear_buttons[1].setVisible(right is not None)
        self.show_pane_page(0,self.base is not None or not self.comparing())
        self.show_pane_page(1,self.right_has_image())
        self.update_tab_name()

    @property
    def busy(self):
        return self._busy

    @busy.setter
    def busy(self,value):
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
        """Show whether a left input button holds a file (path) or is empty (None)."""
        self.mark_loaded(self.upload_buttons[key],self.input_ticks[key],path)

    @staticmethod
    def mark_loaded(button,tick,path):
        if path:
            # Drawn for this screen's scaling, so it stays sharp at 16 px.
            tick.setPixmap(ring_pixmap('success',16,screen=button.screen()))
        tick.setVisible(path is not None)
        tip = 'Loaded: ' + shown_path(path) if path else ''
        if button.property('loaded') == (path is not None) and button.toolTip() == tip:
            return
        button.setProperty('loaded',path is not None)
        button.setToolTip(tip)
        button.setAccessibleName(button.text() + (': file loaded successfully' if path else ': no file loaded'))
        button.style().unpolish(button)
        button.style().polish(button)
        button.update()

    def set_status(self,text,tooltip=''):
        """A plain message in the Results box."""
        self.threshold_status_active = False
        self.status.setTextFormat(C.Qt.PlainText)
        self.status.setText(text)
        self.status.setToolTip(tooltip)
        self.controls_updated.emit()

    def add_view_section(self):
        """The top of the sidebar: Compare, then (in Compare only) a card with its own
        options, then zoom and Fit. Each image shows or hides its overlay with the eye
        in its title row."""
        self.section('View')
        self.compare = ToggleSwitch('Compare (C)')
        self.compare.setToolTip('Make this a Compare tab: show a second WSI, or the same WSI at other '
                                'thresholds, beside this one (C)')
        self.compare.toggled.connect(self.set_comparison)
        # Compare, with the second-monitor button at the right end of its row, lined up
        # with the fields and Fit below.
        compare_row = W.QHBoxLayout()
        compare_row.setContentsMargins(0,0,0,0)
        compare_row.addWidget(self.compare)
        compare_row.addStretch()
        self.monitors_button = MonitorsButton()
        self.monitors_button.setObjectName('monitorsButton')
        # Hidden on one monitor, it still keeps its room, so the sidebar is spaced the
        # same on every computer (and as the second window's, which keeps it too).
        policy = self.monitors_button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.monitors_button.setSizePolicy(policy)
        self.monitors_button.setEnabled(False)
        self.monitors_button.clicked.connect(lambda:self.window.toggle_second_window(self))
        compare_row.addWidget(self.monitors_button,0,C.Qt.AlignVCenter)
        self.update_monitors_button()   # after it has a parent: never shown as a window of its own
        self.form.addLayout(compare_row)
        # H's switch for the selected image: kept, not shown. The eyes in the images'
        # title rows show and hide each image's overlay.
        self.show_overlay = ToggleSwitch('Show Overlay (H)')
        self.show_overlay.setToolTip('Show or hide the overlay for the selected image (H)')
        self.show_overlay.setChecked(True)
        self.show_overlay.hide()
        self.form.addWidget(self.show_overlay)
        # Compare's own options, together in a card shown only while comparing.
        self.compare_options = W.QFrame()
        self.compare_options.setObjectName('compareOptions')
        options = W.QVBoxLayout(self.compare_options)
        options.setContentsMargins(10,8,10,10)
        options.setSpacing(8)
        self.link_views = ToggleSwitch('Link Zoom and Pan')
        self.link_views.setToolTip('Zoom and pan both images together')
        self.link_views.hide()   # shown in Compare; on only when the right side shows the same WSI
        self.link_views.toggled.connect(self.set_link_views)
        options.addWidget(self.link_views)
        # The difference map on the right image; the left keeps its heatmap as the reference.
        self.difference = ToggleSwitch('Heatmap Agreement')
        self.difference.setToolTip(DIFFERENCE_TIP)
        self.difference.hide()   # shown in Compare; usable when both sides show the same WSI
        self.difference.toggled.connect(self.set_difference)
        options.addWidget(self.difference)
        # Which image is the reference, and what the map draws: under it while it is on.
        self.difference_picker = self.new_difference_picker(self.focus_image)
        self.difference_picker.hide()
        options.addWidget(self.difference_picker)
        self.compare_options.hide()
        self.form.addWidget(self.compare_options)
        # Zoom as magnification: the one shown, then Fit (also F) and 2.5x to 40x.
        self.zoom_bar = MagnificationBar()
        self.zoom_bar.chosen.connect(self.zoom_views)
        self.zoom_bar.fit_chosen.connect(self.fit_views)
        self.fit_button = self.zoom_bar.fit_button
        self.fit_button.setToolTip('Fit image to workspace (F)')
        for view in (self.view,self.view_b):
            view.fit_state_changed.connect(self.update_fit_button)
        self.view.zoom_changed.connect(lambda value:self.sync_zoom_percentage(value) if self.active_view is self.view else None)
        self.view_b.zoom_changed.connect(lambda value:self.sync_zoom_percentage(value) if self.active_view is self.view_b else None)
        self.form.addWidget(self.zoom_bar)
        self.show_zoom()

    def set_active_view(self,view):
        self.active_view = view
        self.opacity.focus_after_enter = view
        self.sync_zoom_percentage(view.transform().m11()*100)
        self.update_zoom_availability()
        self.syncing_overlay_control = True
        try:
            # Signals stay enabled so the switch retains its existing animation.
            self.show_overlay.setChecked(self.pane_overlays[self.active_pane()])
        finally:
            self.syncing_overlay_control = False
        self.show_overlay.setEnabled(self.active_overlay() is not None)
        self.update_overlay_eyes()
        self.update_inputs()

    def begin_sidebar_transition(self):
        if self.sidebar_transition:
            return
        self.sidebar_transition = True
        for view in (self.view,self.view_b):
            view.begin_sidebar_transition()

    def finish_sidebar_transition(self):
        def settled():
            if self.sidebar_drawer.animation.state() == C.QAbstractAnimation.Running:
                return
            self.layout().activate()
            for view in (self.view,self.view_b):
                view.finish_sidebar_transition()
            self.sidebar_transition = False
            self.sync_views(self.active_view)
        C.QTimer.singleShot(0,self,settled)

    def zoom_views(self,magnification):
        """A magnification chosen (2.5x … 40x): the selected image glides there, on the
        place clicked (else its centre); linked images glide together to the same
        place of the slide."""
        self.update_zoom_availability()
        view = self.active_view
        if not view.zoom_enabled:
            return
        percentage = magnification/MASK_MAGNIFICATION*100   # the image is the slide's 2.5x level
        other = self.view_b if view is self.view else self.view
        if (self.comparing() and self.link_views.isChecked() and self.navigation_link_available()
                and other.zoom_enabled and not other.item.pixmap().isNull()):
            # The other image may be saved at another size: the same part of the slide.
            rect,other_rect = view.item.boundingRect(),other.item.boundingRect()
            if rect.width() and rect.height():
                place = view.zoom_point if view.zoom_point is not None else view.mapToScene(
                    view.viewport().rect().center())
                other.zoom_point = C.QPointF(place.x()/rect.width()*other_rect.width(),
                                             place.y()/rect.height()*other_rect.height())
                other.zoom_to(percentage*other_rect.width()/rect.width())
        view.zoom_to(percentage)

    def fit_tooltip(self):
        if self.active_view.zoom_enabled and not self.fit_needed(self.active_view):
            return 'Already fitted (F)'
        if self.comparing():
            return 'Fit both images (F)' if self.link_views.isChecked() else 'Fit active image (F)'
        return 'Fit image to workspace (F)'

    def fit_views(self):
        self.update_zoom_availability()
        if not self.active_view.zoom_enabled:
            return
        # Chosen by the user (the button or F): glide there rather than jump.
        if not self.comparing() or not self.link_views.isChecked():
            self.active_view.fit(animate=True)
            return
        if self.view.zoom_enabled:
            self.view.fit(animate=True)
        if self.comparing() and self.view_b.zoom_enabled:
            self.view_b.fit(animate=True)

    def sync_views(self,source):
        # Linked views glide to Fit side by side; each lands on its own exact Fit.
        if (self.syncing_views or self.sidebar_transition or self.view.frozen or self.view_b.frozen
                or self.view.fit_path is not None or self.view_b.fit_path is not None
                or not self.comparing() or not self.link_views.isChecked()
                or not self.navigation_link_available()
                or self.base is None or not self.right_has_image()):
            return
        target = self.view_b if source is self.view else self.view
        if target.item.pixmap().isNull():
            return
        # Images of one WSI can be saved at different sizes: match the same part of the
        # slide (positions as fractions of each image), not the same pixels.
        source_rect,target_rect = source.item.boundingRect(),target.item.boundingRect()
        ratio = source_rect.width()/target_rect.width() if target_rect.width() else 1.
        transform = source.transform()
        if ratio != 1:
            transform = G.QTransform(transform)
            transform.scale(ratio,ratio)
        if target.transform() != transform and source.zoom_enabled and not target.zoom_enabled:
            return
        self.syncing_views = True
        try:
            target.fit_timer.stop()
            target.auto_fit = source.auto_fit
            target.zoom_point = source.zoom_point
            if source.auto_fit:
                # Linked Fit means the whole slide in each workspace. Copying a
                # fitted scale from a smaller companion would shrink the other
                # image below its own Fit size, including after layout changes.
                target.fit_to_viewport()
                target.schedule_tiles()
                return
            # During a drag only the centre changes. Reapplying the transform
            # needlessly recalculates the target's scrollbars and anchor.
            if target.transform() != transform:
                target.setTransform(transform)
            center = source.mapToScene(source.viewport().rect().center())
            if ratio != 1 and source_rect.height():
                center = C.QPointF(center.x()/source_rect.width()*target_rect.width(),
                                   center.y()/source_rect.height()*target_rect.height())
            # Centre the same pixel the source counts as its centre. Plain centerOn()
            # rounds to whole scrollbar steps around the geometric centre, so syncing
            # back and forth (clicking one side, then the other) would drift.
            target.restore_center(center)
            target.schedule_tiles()
            self.sync_zoom_percentage(source.transform().m11()*100)
        finally:
            self.syncing_views = False

    def share_place(self,source):
        """A click chose a place to zoom to: with linked views, the other view takes the
        same place, without moving (only zooming or panning moves linked views)."""
        if (not self.comparing() or not self.link_views.isChecked()
                or not self.navigation_link_available() or source.zoom_point is None):
            return
        target = self.view_b if source is self.view else self.view
        source_rect,target_rect = source.item.boundingRect(),target.item.boundingRect()
        point = source.zoom_point
        if source_rect.width() and source_rect.height() and source_rect.size() != target_rect.size():
            point = C.QPointF(point.x()/source_rect.width()*target_rect.width(),
                              point.y()/source_rect.height()*target_rect.height())
        target.zoom_point = point

    def set_link_views(self,linked):
        if linked and not self.navigation_link_available():
            self.link_views.setChecked(False)
            return
        self.update_fit_button()
        if linked:
            self.sync_views(self.active_view)

    def display_base(self,fit=False):
        self.view.display(self.base,fit)
        if self.comparing():
            self.show_right(fit)

    def show_right(self,fit=False):
        """Show the right image, sharing the left pixmap when it is the same WSI."""
        self.show_pane_page(1,self.right_has_image())
        if not self.right_has_image():
            self.view_b_source = None
            return
        right = self.slides[1]
        if self.view_b_source is not right.base or self.view_b.item.pixmap().isNull():
            shared = right.base is self.base
            self.view_b.display(right.base,fit,self.view.item.pixmap() if shared else None)
            self.view_b_source = right.base
        elif fit:
            self.view_b.fit()

    def show_overlay_b(self):
        self.show_pane_layer(1)

    def show_pane_layer(self,pane):
        """Draw what pane shows over its image (pane_layer). The right one shares the
        left view's pixmap when both show the same heatmap."""
        layer = self.pane_layer(pane)
        if layer is None:
            return
        if pane == 0:
            self.view.cache_overlay(layer,self.pane_overlays[0])
            return
        share = layer is self.overlay_composite and self.view.overlay_source is layer
        self.view_b.cache_overlay(layer,self.pane_overlays[1],
                                  self.view.overlay_item.pixmap() if share else None)

    def show_difference_layers(self):
        """Draw both images' layers again after the Difference choice changed: the map
        on the chosen image, the heatmap on the other (a short cross-fade)."""
        for pane in (0,1):
            self.show_pane_layer(pane)

    # ----- the difference map

    def difference_side(self):
        """The image (pane) the difference map is chosen for, or None while it is off."""
        return DIFFERENCE_SIDE if self.difference.isChecked() else None

    def pane_layer(self,pane):
        """What pane shows over its image: the difference map on its chosen image while
        it is shown, otherwise the image's own heatmap."""
        if pane == self.difference_side() and self.difference_shown():
            return self.overlay_diff
        return self.overlay_composite if pane == 0 else self.overlay_b

    def right_layer(self):
        return self.pane_layer(1)

    def difference_wanted(self):
        """The difference map is chosen and can be used (Compare, one WSI on both sides)."""
        return (self.comparing() and self.difference_side() is not None and self.slides[1] is not None
                and self.same_wsi_on_both_sides())

    def difference_current(self):
        """The groups (diff_codes) are wanted and made from the two heatmaps shown now."""
        return (self.difference_wanted() and self.diff_codes is not None
                and self.cache_key_diff == (self.cache_key_a,self.cache_key_b))

    def difference_shown(self):
        """The difference map is current and coloured for the Show choice."""
        return (self.difference_current() and self.overlay_diff is not None
                and self.diff_layer_choice == self.difference_choice)

    def difference_counts(self):
        """The pixel counts the Show choices give shares of: coarse while a handle is
        dragged, else the current map's; None without one."""
        return self.diff_preview_counts or (self.diff_counts if self.difference_current() else None)

    def new_difference_picker(self,after_choice):
        """A Show panel for Show Difference (this sidebar's, or the second window's):
        a choice draws that part of the map; after_choice hands focus back to the image."""
        picker = DifferenceChoices(AGREEMENT_COLOURS)
        picker.chosen.connect(self.set_difference_choice)
        for button in picker.buttons.values():
            button.clicked.connect(after_choice)
        return picker

    def sync_difference_picker(self,picker):
        """Show the tab's choice, its shares, the reference image, and whether it
        can be used now."""
        side = self.difference_side()
        picker.set_choice(self.difference_choice)
        picker.set_shares(self.difference_counts())
        if side is not None:
            picker.set_reference(f'Original heatmap: {PANE_NAMES[1-side]}')
        picker.set_available(self.comparing() and side is not None and self.difference.isEnabled())

    def set_difference_choice(self,choice):
        """Draw only that part of the map (a recolour: the groups are kept)."""
        if choice == self.difference_choice:
            return
        self.difference_choice = choice
        self.sync_difference_picker(self.difference_picker)
        if self.difference_wanted():
            self.apply_thresholds()
        self.controls_updated.emit()   # the second window's panel follows

    def difference_problem(self):
        """Why the wanted difference map cannot be made, or None."""
        if not self.difference_wanted():
            return None
        left,right = self.slides
        if left.distance is None or right.distance is None:
            return 'Build both heatmaps to see their agreement.'
        if left.distance.shape != right.distance.shape:
            return ('The two runs\' tissue masks differ in size, so heatmap agreement cannot be '
                    'shown pixel by pixel.')
        return None

    def forget_difference(self):
        """Drop the difference map (a heatmap it was made from changed or went). Were it
        still drawn on an image, that image's own heatmap takes its place."""
        drawn = [pane for pane,view in enumerate((self.view,self.view_b))
                 if self.overlay_diff is not None and view.overlay_source is self.overlay_diff]
        self.diff_codes = self.diff_counts = self.cache_key_diff = None
        self.overlay_diff = self.diff_layer_choice = None
        self.diff_preview_counts = None
        for pane in drawn:
            if self.pane_layer(pane) is not None:
                self.show_pane_layer(pane)
            else:
                (self.view,self.view_b)[pane].clear_overlay()

    def set_difference(self,checked):
        """Show Difference on or off: the map on the right image (made first if
        needed), the left image's heatmap as the reference, and a short notice saying so."""
        side = DIFFERENCE_SIDE if checked else None
        if side is None and self.difference_choice != 'all':
            # Off goes back to All: turned on again, it shows the whole map.
            self.difference_choice = 'all'
        if side is not None and not self.difference_shown():
            # The heatmaps are cached: only the difference map is made.
            self.apply_thresholds()
        self.show_difference_layers()
        if side is not None and self.difference_wanted():
            self.window.copy_notice.notify(f'Heatmap agreement on the {PANE_NAMES[side]} image. '
                                           f'The {PANE_NAMES[1-side]} image shows its original heatmap.')
        self.update_results_if_ready()
        self.update_controls()

    def set_comparison(self,enabled):
        # The sidebar changes in several places at once (Link Zoom and Pan, the inputs,
        # the right thresholds): one cross-fade over all of it.
        crossfade(self.sidebar)
        if not enabled and self.right_detached:
            # Compare off turns Dual off for this tab (only): its right image comes
            # back, hidden with Compare off, and the badge is unusable until Compare.
            self.window.dual_off(self)
        # Change the pane layout as one operation. Intermediate resize/show
        # events must not refit and synchronize the large pixmaps repeatedly.
        views = (self.view,self.view_b)
        blockers = [C.QSignalBlocker(view) for view in views]
        for view in views:
            view.freeze(True)
        try:
            self.update_compare_layout()
            if enabled:
                self.show_right()
            else:
                self.set_active_view(self.view)
            # A difference map on the left image only shows in Compare: its heatmap
            # comes back with Compare off, and the map with Compare on.
            self.show_difference_layers()
            self.layout().activate()
        finally:
            for view in views:
                view.freeze(False)
            del blockers
        self.sync_views(self.view)
        if not self.active_view.item.pixmap().isNull():
            self.sync_zoom_percentage(self.active_view.transform().m11()*100)
        self.schedule()
        self.update_controls()
        if enabled:
            self.window.compare_turned_on(self)
        else:
            self.window.companion_follow_tab()   # an open second window's message says what to turn on

    def set_right(self,slide):
        """Put slide on the right: None (empty), the left Slide (same WSI) or its own Slide."""
        previous = self.slides[1]
        self.slides[1] = slide
        self.overlay_b = None
        self.cache_key_b = None
        self.forget_difference()
        self.view_b.clear_overlay()
        if slide is not None and slide is self.slides[0]:
            # The same WSI again: its own thresholds, entered fresh, and linked views.
            self.same_thresholds.setChecked(False)
            self.link_views.setChecked(True)
            self.lower_b.setValue(None)
            self.upper_b.setValue(None)
        elif slide is not None and previous is None:
            # Another WSI: its own thresholds, entered fresh, and each zoomed on its own.
            self.same_thresholds.setChecked(False)
            self.link_views.setChecked(False)
            self.lower_b.setValue(None)
            self.upper_b.setValue(None)
        if slide is None:
            self.set_active_view(self.view)
        self.update_compare_layout()
        self.show_right(True)
        self.schedule()
        self.update_controls()

    def use_same_wsi(self):
        if self.busy or self.base is None:
            return
        self.pane_titles[1] = ''
        self.set_right(self.slides[0])
        self.update_info_bars()
        self.update_results_if_ready()
        self.focus_image()

    def use_same_wsi_as_right(self):
        """Show the right WSI on the empty left side too, like Use the Same WSI as Left the
        other way round: the right keeps its thresholds and heatmap, the left's start empty,
        and both sides share one WSI (and its distance map)."""
        right = self.slides[1]
        if self.busy or self.base is not None or not self.right_is_other_wsi() or not self.right_has_image():
            return
        if self.uses_same_thresholds():
            # The right heatmap was made with the left fields: keep that setting on the right.
            self.lower_b.setValue(self.lower.value())
            self.upper_b.setValue(self.upper.value())
        self.same_thresholds.setChecked(False)
        LOAD_LOG.log(NOTE,'Showing the right WSI on the left as well')
        self.slides[0] = right
        self.composite = self.overlay_composite = None
        self.cache_key_a = None
        self.lower.setValue(None)
        self.upper.setValue(None)
        # One image in memory for both sides; the left follows the right's view.
        self.view.display(right.base,True,self.view_b.item.pixmap())
        self.set_active_view(self.view_b)   # before linking, so the right leads
        self.link_views.setChecked(True)
        self.sync_views(self.view_b)
        self.update_compare_layout()
        self.schedule()
        self.update_controls()
        self.update_results_if_ready()
        self.focus_image()

    def clear_right(self):
        if self.busy:
            return
        self.pane_library_request = None
        self.retry_wsi_request = None
        self.retry_load_button.hide()
        self.drop_import_mark()
        self.set_right(None)
        self.update_results_if_ready()
        self.focus_image()

    def clear_left(self):
        """Empty only the left pane, retaining any slide owned by the right."""
        if self.busy:
            return
        self.pane_library_request = None
        self.retry_wsi_request = None
        self.library_request = None
        self.library_pending_key = None
        self.retry_load_button.hide()
        self.drop_import_mark()
        if self.slides[1] is not None and self.uses_same_thresholds():
            self.lower_b.setValue(self.lower.value())
            self.upper_b.setValue(self.upper.value())
            self.same_thresholds.setChecked(False)
        self.slides[0] = Slide()
        self.composite = None
        self.overlay_composite = None
        self.cache_key_a = None
        self.forget_difference()
        self.overlay_revision = -1
        self.revision += 1
        self.view.clear()
        self.set_status('Search the slide collection, or load an image, mask and CSV using Manual Inputs.')
        self.update_compare_layout()
        self.update_results_if_ready()
        self.update_controls()
        if self.right_has_image():
            self.set_active_view(self.view_b)
        self.focus_image()

    def own_slide(self,pane):
        """The Slide to load a file into: a side gets its own when it was empty or shared
        with the other side, which keeps the shared one (its files, distance map, heatmap
        and thresholds)."""
        if pane == 0:
            if self.slides[1] is self.slides[0]:
                self.slides[0] = self.slides[0].copy_loaded()
            return self.slides[0]
        right = self.slides[1]
        if right is None:
            self.set_right(Slide())
        elif right is self.slides[0]:
            self.set_right(right.copy_inputs())
        return self.slides[1]

    def set_same_thresholds(self,checked):
        self.update_compare_layout()
        self.schedule()
        self.update_controls()

    def sync_zoom_percentage(self,value):
        """The selected image's zoom changed (value: its percentage): the readout and
        the marked button follow."""
        self.update_zoom_availability()

    def show_zoom(self):
        """The Zoom readout and buttons for the selected image."""
        view = getattr(self,'active_view',None)
        if not hasattr(self,'zoom_bar') or view is None:
            return   # still being built
        self.zoom_bar.show_zoom(view.transform().m11()*MASK_MAGNIFICATION,view.zoom_enabled,
                                not view.zoomed_in())

    def section(self,title,scope=None,trailing=None):
        """A titled group of rows; trailing is a small widget at the right of the title."""
        group = W.QFrame()
        group.setObjectName('section')
        self.form = W.QVBoxLayout(group)
        self.form.setContentsMargins(0,0,0,0)
        self.form.setSpacing(6)
        heading = W.QLabel(title.upper() + (f' ({scope})' if scope else ''))
        heading.setObjectName('sectionTitle')
        if scope:
            heading.setWordWrap(True)
            heading.setMinimumWidth(0)
            heading.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        if trailing is None:
            self.form.addWidget(heading)
        else:
            row = W.QHBoxLayout()
            row.setContentsMargins(0,0,0,0)
            row.addWidget(heading,1,C.Qt.AlignVCenter)
            row.addWidget(trailing,0,C.Qt.AlignVCenter)
            self.form.addLayout(row)
        self.panel_layout.addWidget(group)
        return group

    def show_setting_b(self,visible):
        for widget in self.setting_b_widgets:
            widget.setVisible(visible)

    def setting_b_shown(self):
        return not self.lower_b.isHidden()

    def add_field(self,title,field):
        """A labelled row with a right-aligned entry field."""
        row = W.QHBoxLayout()
        field.title_label = W.QLabel(title)
        row.addWidget(field.title_label,1)
        field.setFixedWidth(FIELD_WIDTH)
        if hasattr(field,'setAlignment'):
            field.setAlignment(C.Qt.AlignRight)
        row.addWidget(field)
        self.form.addLayout(row)
        return field

    def threshold(self,title,placeholder,maximum):
        # Thresholds start empty and show an example as placeholder.
        return self.add_field(title,ThresholdField(placeholder,maximum))

    # ----- the mapping run's magnification and stride

    def analysis_fields(self,pane):
        """The Magnification dropdown and Stride field of one image's mapping run."""
        image = f' of the {PANE_NAMES[pane]} image' if pane else ''
        magnification = self.add_field('Magnification',ChoiceField(MAGNIFICATIONS,magnification_text))
        magnification.setAccessibleName('Analysis magnification'+image)
        magnification.chosen.connect(lambda value,p=pane:self.set_analysis(p,magnification=value))
        stride = self.add_field('Stride',StrideField(PATCH_SIZE))
        stride.setAccessibleName('Stride'+image)
        stride.focus_after_enter = self.view_b if pane else self.view
        stride.committed.connect(lambda p=pane,field=stride:self.set_analysis(p,stride=field.value()))
        magnification.setValue(DEFAULT_ANALYSIS.magnification)
        stride.setValue(DEFAULT_ANALYSIS.stride)
        return magnification,stride

    def analysis_slide(self,pane):
        """The Slide whose magnification and stride pane's fields show (the right side's
        even while it shares the left's slide: a change then splits it), or None."""
        return self.slides[pane]

    def show_analysis(self):
        """Each side's fields show its Slide's magnification and stride, and say where
        they come from. A stride being typed is left alone."""
        if not hasattr(self,'stride_b'):
            return   # the sidebar is still being built
        for pane,(magnification,stride) in enumerate(((self.magnification,self.stride),
                                                     (self.magnification_b,self.stride_b))):
            slide = self.analysis_slide(pane)
            if slide is None:
                continue
            # Before a mapping CSV: what one without a config_knn.json would use.
            shown = slide.analysis if slide.paths.get('csv') else self.window.run_settings
            magnification.setValue(shown.magnification)
            if not stride.hasFocus():
                blocker = C.QSignalBlocker(stride)
                stride.setValue(shown.stride)
                del blocker
            tip = self.analysis_tip(slide)
            for widget in (magnification,magnification.title_label,stride,stride.title_label):
                widget.setToolTip(tip)
            # Off until the image has a mapping CSV, as the thresholds are until its
            # distances; then a run's config_knn.json is what it used: the others are off.
            locked = self.analysis_locked(slide)
            usable = bool(slide.paths.get('csv')) and not self.busy and not self.importing
            magnification.set_allowed((slide.analysis.magnification,) if locked else None)
            magnification.setEnabled(usable)
            stride.setEnabled(usable and not locked)

    @staticmethod
    def analysis_locked(slide):
        """Whether slide's magnification and stride come from its run's config_knn.json."""
        return bool(slide.analysis_source) and slide.analysis_source != FROM_VIEW

    @staticmethod
    def analysis_tip(slide):
        if slide.analysis_source == FROM_VIEW:
            return 'Saved with the shared view. Change it here if it does not match the mapping run.'
        if slide.analysis_source:
            # analysis_note: the organ settings file they came from, when the config lacks them.
            organ = f'\n{slide.analysis_note}' if slide.analysis_note else ''
            return (f'Read from the mapping run’s {CONFIG_NAME}:\n{shown_path(slide.analysis_source)}{organ}\n'
                    'The run used these, so the other values are off.')
        if slide.paths.get('csv'):
            tip = (f'No {CONFIG_NAME} next to the mapping CSV gives the magnification and stride, so they are set '
                   f'here, for the whole window: every slide without a {CONFIG_NAME}, in every tab, uses them.\n'
                   'Match them to the mapping run, or the heatmap is drawn in the wrong place.')
            if slide.analysis_note:
                tip += '\n\n' + slide.analysis_note
            return tip
        return (f'The magnification and stride of the mapping run. Load a mapping CSV first: they are read '
                f'from the {CONFIG_NAME} beside the mapping folder, or set here when it has none.')

    def adopt_run_settings(self,slide,settings,where=''):
        """Give slide the (analysis, source, note) of its mapping CSV's run, and log them."""
        slide.analysis,slide.analysis_source,slide.analysis_note = settings
        if slide.analysis_source:
            LOAD_LOG.info('Magnification and stride%s from the mapping run: %s\n%s%s',where,
                          describe_analysis(slide.analysis),slide.analysis_source,
                          f'\n{slide.analysis_note}' if slide.analysis_note else '')
        else:
            LOAD_LOG.log(NOTE,'%s%s; using %s',slide.analysis_note or f'No {CONFIG_NAME} beside the mapping CSV',
                         where,describe_analysis(slide.analysis))

    def hint_run_settings(self,slide,thresholds_missing=False):
        """After opening a collection slide: one notice naming what its run's config does
        not give: the magnification and stride (until the window's have been set in a
        tab), and the thresholds when its fields are still empty (thresholds_missing)."""
        missing = []
        if not slide.analysis_source and not self.window.run_settings_chosen:
            missing.append('magnification and stride')
        if thresholds_missing:
            missing.append('thresholds')
        if missing:
            self.window.copy_notice.notify(f'No {" or ".join(missing)} in the run\'s {CONFIG_NAME}: '
                                           'set them in the sidebar.',4000)

    def fill_config_thresholds(self,slide,found):
        """Put the thresholds of slide's run (found: thresholds_for, read with its CSV) in
        the empty threshold fields of each side showing it; typed thresholds are kept.
        Returns whether the fields of every side showing slide now hold thresholds."""
        thresholds,source,reason = found
        complete = True
        for pane,shown in self.shown_slides():
            if shown is not slide:
                continue
            fields = self.threshold_fields(pane)
            if all(field.value() is None for field in fields) and thresholds is not None:
                for field,value in zip(fields,thresholds):
                    field.setValue(value)
                LOAD_LOG.info('Thresholds%s from the mapping run: LT %g, UT %g\n%s',self.where(pane),
                              *thresholds,source)
            elif all(field.value() is None for field in fields):
                LOAD_LOG.log(NOTE,'No thresholds from the mapping run%s: %s',self.where(pane),reason)
            complete = complete and all(field.value() is not None for field in fields)
        return complete

    def set_analysis(self,pane,magnification=None,stride=None):
        """A magnification or stride chosen for one side: only that side changes (a slide
        shared with the other side is split first, so the other keeps its own), and its
        distance map is built again with the same thresholds. The values also become the
        window's starting point for slides opened later without a config_knn.json."""
        slide = self.analysis_slide(pane)
        if slide is None or not slide.paths.get('csv') or self.analysis_locked(slide):
            self.show_analysis()
            return
        current = slide.analysis
        chosen = Analysis(current.magnification if magnification is None else float(magnification),
                          current.stride if stride is None else int(stride))
        if chosen == current:
            return
        # Its messages show in the window holding the field (the second window in Dual).
        holder = (self.magnification,self.magnification_b)[pane].window()
        notice = getattr(holder,'copy_notice',None) or self.window.copy_notice
        if self.busy or self.importing:
            self.show_analysis()
            notice.hint('Wait until this finishes, then change it.')
            return
        target = self.own_slide(pane)   # the other side, sharing this slide, keeps its own
        maps = (target.distance,target.blur,target.distances,target.labels,
                target.skipped,target.nonoverlapping_patches)
        before = (target.analysis,target.analysis_source,maps)
        previous = self.window.run_settings,self.window.run_settings_chosen
        target.analysis,target.analysis_source = chosen,None
        self.window.run_settings,self.window.run_settings_chosen = chosen,True
        LOAD_LOG.info('Magnification and stride set to %s%s',describe_analysis(chosen),self.where(pane))
        self.note_change()
        self.invalidate(target)
        # Kept until this build ends: a failure puts this side back (see error).
        self.run_settings_trial = {'tried':chosen,'previous':previous,'pending':True,'notice':notice,
                                   'slides':{target:(*before,target.input_revision)}}
        self.build(target)
        if not self.busy:
            self.run_settings_trial = None

    def restore_run_settings(self,trial):
        """A build with the magnification and stride trial['tried'] failed: that side gets
        its values and distance map from before back, so only its heatmap is drawn again
        (built again when it had no map, or its inputs changed since); the window's
        starting point goes back too."""
        self.window.run_settings,self.window.run_settings_chosen = trial['previous']
        restored = False
        for slide,(analysis,source,maps,revision) in trial['slides'].items():
            if slide not in self.slides or slide.analysis != trial['tried']:
                continue
            slide.analysis,slide.analysis_source = analysis,source
            if maps[0] is not None and slide.input_revision == revision:
                (slide.distance,slide.blur,slide.distances,slide.labels,
                 slide.skipped,slide.nonoverlapping_patches) = maps
                self.drop_overlays(slide)
                restored = True
            else:
                self.invalidate(slide)
        if restored:
            self.revision += 1
        LOAD_LOG.log(NOTE,'Could not build with %s; back to the values from before',describe_analysis(trial['tried']))
        trial['notice'].notify(f'Back to the values from before: the heatmap could not be built '
                               f'with {describe_analysis(trial["tried"])}.',4000)
        self.update_controls()
        if not self.busy:
            if any(slide.distance is None and slide.complete() for slide in trial['slides'] if slide in self.slides):
                self.build()
            else:
                self.schedule()

    # ----- threshold sliders

    def threshold_slider(self,lower,upper):
        """One track with both thresholds under their fields; the fields and the
        slider always show the same values, whichever is changed."""
        def example(field):
            # The number in a placeholder such as 'e.g. 500' (not the dots of 'e.g.').
            found = re.search(r'\d+(?:\.\d+)?',field.placeholderText())
            return float(found.group()) if found else 0.
        slider = ThresholdSlider((example(lower),example(upper)))
        slider.fields = (lower,upper)
        slider.setAccessibleName('Lower and upper thresholds')
        slider.setToolTip('Drag either handle, or click the track. Type exact values in the fields above.')
        # The image takes focus first, so a value still being typed is committed.
        slider.pressed.connect(self.focus_image)
        slider.moved.connect(lambda low,high,slider=slider:self.threshold_slider_moved(slider,low,high))
        slider.released.connect(lambda slider=slider:self.threshold_slider_released(slider))
        for field in (lower,upper):
            field.limit_provider = lambda slider=slider:self.threshold_maximum(slider)
            field.value_clamped.connect(lambda entered,value,restored,field=field:
                self.show_threshold_correction(field,entered,value,restored))
            field.valueChanged.connect(lambda *args,slider=slider:self.sync_threshold_slider(slider))
        self.form.addWidget(slider)
        return slider

    def show_threshold_correction(self,field,entered,value,restored):
        """A typed threshold above the mapping maximum: say what the field shows instead
        (its previous value, or the maximum when it had none). The window's popup, like
        the other hints: a tooltip would vanish at once, as Qt hides tooltips on the
        release of the very Enter key that committed the value."""
        name = 'Upper threshold' if field in (self.upper,self.upper_b) else 'Lower threshold'
        limit = field.limit_provider()
        outcome = f'kept {value:g}' if restored else f'set to {value:g}'
        # In the window that holds the field: the right thresholds move to the
        # companion window while the right image shows there, on the other monitor.
        notice = getattr(W.QWidget.window(field),'copy_notice',self.window.copy_notice)
        notice.hint(f'{name} {entered:g} is above the mapping maximum ({limit:g}): {outcome}.')

    def threshold_sliders(self):
        return (self.threshold_slider_a,self.threshold_slider_b)

    def slider_panes(self,slider):
        """(pane, Slide) shown with the thresholds of slider's fields."""
        return [(pane,slide) for pane,slide in self.shown_slides()
                if slide is not None and self.threshold_fields(pane)[0] is slider.fields[0]]

    @staticmethod
    def distance_range(slide):
        """The 1st and 99th percentile of the slide's patch distances (cached per CSV),
        so the track covers the usual values without a few outliers squashing it."""
        distances = slide.distances
        cached = getattr(slide,'slider_range',None)
        if cached is not None and cached[0] is distances:
            return cached[1]
        values = np.asarray(distances,dtype=float)
        values = values[np.isfinite(values)]
        found = (float(np.percentile(values,1)),float(np.percentile(values,99))) if values.size else None
        slide.slider_range = (distances,found)
        return found

    def slider_ranges(self,slider):
        """The usual distances of each slide the slider sets thresholds for."""
        ranges = [self.distance_range(slide) for _,slide in self.slider_panes(slider)
                  if slide.distances is not None]
        return [found for found in ranges if found is not None]

    def threshold_maximum(self,slider):
        """Actual finite mapping maximum, capped to the fields' three decimals."""
        maxima = []
        for _,slide in self.slider_panes(slider):
            if slide.distances is None:
                continue
            cached = getattr(slide,'threshold_maximum_cache',None)
            if cached is None or cached[0] is not slide.distances:
                values = np.asarray(slide.distances,dtype=float)
                values = values[np.isfinite(values)]
                maximum = max(0.,float(values.max())) if values.size else None
                cached = (slide.distances,maximum)
                slide.threshold_maximum_cache = cached
            if cached[1] is not None:
                maxima.append(cached[1])
        # A plain float: a numpy one makes comparisons numpy bools, which Qt signals reject.
        return float(np.floor(max(maxima)*1000)/1000) if maxima else None

    def update_slider_range(self,slider):
        """A stable zero-to-maximum track, independent of previously typed values."""
        if slider.dragging:
            return
        maximum = self.threshold_maximum(slider)
        if maximum is None:
            return
        slider.set_range(0,maximum)
        # set_range rounds outwards to convenient steps; the endpoint must still
        # respect the mapping maximum (including a constant zero mapping).
        slider.maximum = max(.001,maximum)
        if maximum == 0:
            slider.setEnabled(False)
        for field,example in zip(slider.fields,slider.examples()):
            field.setPlaceholderText(f'e.g. {example:g}')

    def update_scale_note(self):
        """With Same Thresholds on, note when the two WSIs' usual distances do not
        overlap (such as raw against normalized distances)."""
        ranges = self.slider_ranges(self.threshold_slider_a) if self.uses_same_thresholds() else []
        apart = len(ranges) == 2 and (ranges[0][1] < ranges[1][0] or ranges[1][1] < ranges[0][0])
        self.scale_note.setVisible(apart and not self.same_thresholds.isHidden())

    def sync_threshold_slider(self,slider):
        """Show the fields' thresholds. The slider adjusts thresholds once both are
        entered (and valid); it does not start them, so until then it is disabled."""
        lower,upper = slider.fields
        low,high = lower.value(),upper.value()
        slider.set_values(low,high)
        has_map = any(slide.distance is not None for _,slide in self.slider_panes(slider))
        slider.setEnabled(has_map and lower.isEnabled() and low is not None and high is not None and low <= high)
        self.update_slider_range(slider)
        self.update_scale_note()
        if self.info_bars:
            self.update_info_bars()   # the thresholds shown in the bars

    def threshold_slider_moved(self,slider,low,high):
        """A handle moved (dragged, clicked or wheeled): the fields follow."""
        lower,upper = slider.fields
        maximum = self.threshold_maximum(slider)
        if maximum is not None:
            low,high = min(low,maximum),min(high,maximum)
        if slider.dragging:
            self.threshold_drag = slider
        # The fields' own changes schedule the render; during a drag it waits for the release.
        for field,value in ((lower,low),(upper,high)):
            if field.value() != value:
                field.setValue(value)
        if slider.dragging:
            self.drag_preview_timer.start()

    def threshold_slider_released(self,slider):
        self.threshold_drag = None
        self.drag_preview_timer.stop()
        self.update_slider_range(slider)
        self.apply_thresholds()   # the full-resolution heatmap, at once

    def render_drag_preview(self):
        """A coarse heatmap for the dragged thresholds, about 1.5 megapixels, drawn
        over the slide until the full-resolution heatmap arrives on release."""
        slider = self.threshold_drag
        if slider is None:
            return
        low,high = (field.value() for field in slider.fields)
        if low is None or high is None or high < low:
            return
        layers = {}
        for pane,slide in self.slider_panes(slider):
            if slide.distance is None or slide.mask is None or slide.blur is None:
                continue
            if id(slide) not in layers:
                layers[id(slide)] = render_layer(*self.coarse(slide),low,high)
            view = self.view if pane == 0 else self.view_b
            view.show_drag_preview(layers[id(slide)],(slide.mask.shape[1],slide.mask.shape[0]),
                                   self.pane_overlays[pane])
        self.render_difference_preview()
        if self.has_heatmap():
            self.update_results()   # the anomaly percentage follows the handles too

    @staticmethod
    def coarse(slide):
        """slide's mask, distance map and blur, coarse (engine.coarse_inputs), kept with
        the slide until its distance map or mask changes."""
        cached = getattr(slide,'coarse_cache',None)
        if cached is None or cached[0] is not slide.distance or cached[1] is not slide.mask:
            cached = slide.coarse_cache = (slide.distance,slide.mask,coarse_inputs(slide.mask,slide.distance,slide.blur))
        return cached[2]

    def render_difference_preview(self):
        """While a handle is dragged with the difference map shown: a coarse difference
        map (the Show choice) on its image, and coarse counts for its shares."""
        if not self.difference_wanted() or self.difference_problem() is not None:
            return
        sides = []
        for slide,fields in zip(self.slides,(self.threshold_fields(0),self.threshold_fields(1))):
            lower,upper = (field.value() for field in fields)
            if lower is None or upper is None or upper < lower:
                return
            mask,distance,blur = self.coarse(slide)
            sides.append((mask,distance,blur,lower,upper))
        if sides[0][1].shape != sides[1][1].shape:
            return
        layer,self.diff_preview_counts = agreement_layer(*sides,ANOMALY_CUTOFF,
                                                         groups=DIFFERENCE_SHOWN[self.difference_choice])
        side = self.difference_side()
        mask = self.slides[side].mask
        (self.view,self.view_b)[side].show_drag_preview(layer,(mask.shape[1],mask.shape[0]),self.pane_overlays[side])
        self.difference_picker.set_shares(self.diff_preview_counts)   # the second window's: controls_updated

    # ----- reset an opened shared view

    def update_reset_button(self):
        """Only an opened shared view shows Reset; it is usable once something changed."""
        if not hasattr(self,'reset_button'):
            return   # the sidebar is still being built
        shown = bool(self.imported) and self.import_baseline is not None
        self.reset_button.setVisible(shown)
        self.reset_button.setEnabled(shown and self.import_changed and not self.busy and not self.importing)

    def reset_to_shared_view(self):
        """Back to the shared view as it was opened (or last exported): thresholds,
        opacity, overlay, Compare options, then zoom and position."""
        base = self.import_baseline
        if base is None or not self.import_changed or self.busy or self.importing:
            return
        self.focus_image()
        if self.comparing() != base['compare']:
            self.compare.setChecked(base['compare'])
        if base['compare']:
            self.same_thresholds.setChecked(base['same_thresholds'] and self.right_is_other_wsi())
            self.link_views.setChecked(base['linked'] and self.navigation_link_available())
        for pane,saved in enumerate(base['panes']):
            for field,value in zip(self.threshold_fields(pane),saved['thresholds']):
                field.setValue(value)
        self.opacity.setValue(base['opacity'])
        for pane,shown in enumerate(base['overlay']):
            self.pane_overlays[pane] = shown
        self.set_active_view(self.active_view)   # the Show Overlay switch follows
        self.apply_thresholds()
        navigation = self.import_navigation
        if navigation is not None:
            def restore():
                self.syncing_views = True
                try:
                    for saved,view in zip(navigation['panes'],(self.view,self.view_b)):
                        self.restore_navigation(view,saved)
                finally:
                    self.syncing_views = False
                self.set_active_view(self.view_b if navigation['active'] == 'right' and self.comparing() else self.view)
                self.sync_zoom_percentage(self.active_view.transform().m11()*100)
            # After the layout has settled, as when the view was opened.
            C.QTimer.singleShot(0,self,restore)
        self.note_change()
        self.window.copy_notice.notify('Reset to the shared view')

    def apply_thresholds(self):
        # Enter or focus loss commits typed values.
        self.timer.stop()
        self.preview()

    def schedule(self,*args):
        self.revision += 1
        self.timer.start()
        # After starting the timer, so the prompts know a heatmap is on its way.
        self.update_threshold_prompts()

    def heatmap_pending(self):
        """Whether a heatmap for the current thresholds is still on its way."""
        return self.busy or self.timer.isActive() or self.immediate_preview_pending

    def opacity_fraction(self):
        """The overlay opacity from 0 to 1, as views, saved views and exports use it."""
        return self.opacity.value()/100

    def set_opacity_fraction(self,fraction):
        """Set the opacity without counting it as an edit (restoring or opening a view)."""
        blocker = C.QSignalBlocker(self.opacity)
        self.opacity.setValue(fraction*100)
        del blocker
        self.opacity_changed(self.opacity.value())

    def opacity_changed(self,value):
        """The field and the slider always show the same value; the heatmaps follow at once."""
        if self.opacity_slider.value() != round(value):
            blocker = C.QSignalBlocker(self.opacity_slider)
            self.opacity_slider.setValue(round(value))
            del blocker
        self.apply_opacity()

    def pane_opacity(self,pane):
        """The opacity (0 to 1) pane is drawn at: the shared one, except for the right
        image while it is in the second-monitor window, which has its own."""
        if pane == 1 and self.right_detached and getattr(self,'right_opacity',None) is not None:
            return self.right_opacity/100
        return self.opacity_fraction()

    def set_right_opacity(self,value):
        """The second-monitor window's opacity: the right image only."""
        self.right_opacity = value
        self.view_b.set_overlay_opacity(self.pane_opacity(1))
        self.controls_updated.emit()

    def apply_opacity(self):
        # The views draw their heatmap layer at this opacity: no render, no waiting.
        for pane,view in ((0,self.view),(1,self.view_b)):
            view.set_overlay_opacity(self.pane_opacity(pane))

    def active_pane(self):
        return 1 if self.comparing() and self.active_view is self.view_b else 0

    def active_overlay(self):
        return self.overlay_b if self.active_pane() else self.overlay_composite

    def toggle_overlay(self,checked):
        """Show Overlay (H): the selected image's overlay."""
        if self.syncing_overlay_control:
            return
        self.set_pane_overlay(self.active_pane(),checked)

    def set_pane_overlay(self,pane,shown):
        """Show or hide one image's overlay: from its eye, or H for the selected image."""
        self.pane_overlays[pane] = shown
        ready = self.overlay_revision == self.revision
        view,layer = (self.view,self.view_b)[pane],self.pane_layer(pane)
        view.set_overlay_visible(shown and ready and layer is not None)
        self.composite = self.overlay_composite if self.pane_overlays[0] and ready else self.base
        if pane == self.active_pane() and self.show_overlay.isChecked() != shown:
            self.syncing_overlay_control = True
            try:
                self.show_overlay.setChecked(shown)
            finally:
                self.syncing_overlay_control = False
        self.update_overlay_eyes()

    def update_overlay_eyes(self):
        """Each image's eye: open while its overlay is shown, usable once it has one."""
        for pane,bar in enumerate(self.info_bars):
            eye = bar.eye
            if eye.isChecked() != self.pane_overlays[pane]:
                blocker = C.QSignalBlocker(eye)
                eye.setChecked(self.pane_overlays[pane])
                del blocker
                eye.describe(self.pane_overlays[pane])
            eye.setEnabled((self.overlay_composite,self.overlay_b)[pane] is not None)


    def drop_overlays(self,slide):
        """Forget the heatmaps made from slide, on whichever side shows it."""
        if self.slides[0] is slide:
            self.composite = None
            self.overlay_composite = None
            self.cache_key_a = None
            self.view.clear_overlay()
        if self.slides[1] is slide:
            self.overlay_b = None
            self.cache_key_b = None
            self.view_b.clear_overlay()
        self.forget_difference()   # made from slide's heatmap
        self.overlay_revision = -1

    def invalidate(self,slide=None):
        """slide's inputs changed (the left one by default): its distance map must be rebuilt."""
        slide = slide or self.slides[0]
        self.immediate_preview_pending = False
        slide.input_revision += 1
        slide.distance = None
        self.drop_overlays(slide)
        self.revision += 1
        if hasattr(self,'status'):
            self.set_status('Inputs changed. Build the heatmap to apply them.')
        self.update_controls()

    def update_tab_name(self):
        """The WSI name, 'left vs right' when Compare shows two WSIs, or New WSI;
        the tab bar draws a Compare icon before it while Compare is on."""
        index = self.window.tabs.indexOf(self)
        if index < 0:
            return
        self.import_changed = (self.import_baseline is not None and not self.importing
                               and self.editable_state() != self.import_baseline)
        text = self.wsi_name() or 'New WSI'
        comparing = self.comparing()
        names = text.split(COMPARE_JOIN)
        # Two WSIs: each full name on its own line, so the shortened tab loses nothing.
        lines = [f'Left: {names[0]}',f'Right: {names[1]}'] if len(names) == 2 else [text]
        if comparing:
            lines.append('Comparing')
            if self.right_detached:
                lines.append('Dual: the right image is in the second window')
        titles = [title for title in self.pane_titles[:2 if comparing else 1] if title]
        if titles:
            lines.append(titles[0])
        if self.imported:
            lines.append(f'Imported from {self.imported["file"]}')
        if self.view_history:
            # The creator and the latest edit; the full history is in the view file.
            history = history_lines(self.view_history,changes=False)
            lines.extend(history[:1] + history[1:][-1:])
        if self.import_changed:
            lines.append('Modified — changes have not been exported')
        tooltip = '\n'.join(lines)
        marks = (comparing,self.right_detached,bool(self.imported),self.import_baseline is not None,
                 self.import_changed)
        if (self.window.tabs.tabText(index) != text or getattr(self,'tab_marks',None) != marks
                or self.window.tabs.tabToolTip(index) != tooltip):
            # Setting the text also resizes the tab for its Compare and imported icons.
            self.tab_marks = marks
            self.window.tabs.setTabText(index,text)
            self.window.tabs.setTabToolTip(index,tooltip)
            self.window.tabs.tabBar().update_buttons()
            self.window.tabs.tabBar().update()
        companion = getattr(self.window,'companion',None)
        if companion is not None and self in companion.pages:
            companion.refresh_strip()   # its copy in the second window follows it
        self.update_reset_button()

    def set_tab_name(self,base_path=None):
        self.update_tab_name()

    def input_lines(self):
        """The loaded file paths, one per line; grouped by side when Compare shows another WSI."""
        def lines(slide):
            return [f'{INPUT_NAMES[key]}: {shown_path(slide.input_path(key))}' for key in INPUT_NAMES
                    if slide.input_path(key)]
        if not (self.comparing() and self.right_is_other_wsi() and self.slides[1].paths):
            return '\n'.join(lines(self.slides[0]))
        return '\n\n'.join(f'{PANE_NAMES[pane].capitalize()}\n' + '\n'.join(lines(slide))
                           for pane,slide in enumerate(self.slides) if slide.paths)

    def heatmap_settings(self):
        """(setting, paths, lower, upper, opacity, slide) for each image showing a heatmap:
        A, and B in Compare.

        The thresholds are those the shown heatmap was rendered with (kept in its cache
        key), not the fields: after a change the fields may hold newer, or not yet valid,
        values whose heatmap is still waiting to render. Opacity is always the current
        one: the views apply it at once.
        """
        shown = [('A',self.slides[0],self.overlay_composite,self.cache_key_a)]
        if self.comparing() and self.slides[1] is not None:
            shown.append(('B',self.slides[1],self.overlay_b,self.cache_key_b))
        rows = []
        for name,slide,overlay,key in shown:
            if overlay is not None and key is not None:
                *_,lower,upper = key
                rows.append((name,slide.paths,lower,upper,self.opacity_fraction(),slide))
        return rows

    def heatmap_up_to_date(self):
        """Whether the shown heatmaps already use the current fields (nothing waiting to render)."""
        return not self.busy and not self.timer.isActive() and self.overlay_revision == self.revision

    # ----- shared views

    def view_problem(self):
        """Why this tab cannot be exported as a view yet, or None when it can."""
        for pane in ((0,1) if self.comparing() else (0,)):
            slide = self.slides[pane]
            where = self.where(pane)
            if slide is None or not slide.complete():
                missing = [INPUT_NAMES[k].lower() for k in INPUT_NAMES
                           if slide is None or slide.input_path(k) is None]
                return 'Load the ' + ', '.join(missing) + where + ' first.'
            if slide.distance is None:
                return 'Wait until the distance map' + where + ' is built.'
            lower,upper = (field.value() for field in self.threshold_fields(pane))
            if lower is None or upper is None:
                return 'Enter the lower and upper thresholds' + where + '.'
            if upper < lower:
                return 'The upper threshold must be at least the lower threshold' + where + '.'
        return None

    def view_state(self):
        """This tab as a shared view, without the file entries (the window adds those in the
        background): mode, settings, navigation and results. Typed values are committed
        first; ValueError says what is still missing."""
        for field in (self.lower,self.upper,self.lower_b,self.upper_b):
            field.commit()
        self.opacity.interpretText()
        problem = self.view_problem()
        if problem:
            raise ValueError(problem)
        compare = self.comparing()
        panes = []
        for pane in ((0,1) if compare else (0,)):
            slide = self.slides[pane]
            lower,upper = (field.value() for field in self.threshold_fields(pane))
            percent = self.anomaly_percentage(lower,upper,slide)
            score = self.anomaly_score(lower,upper,slide)
            panes.append({'side':PANE_NAMES[pane],'paths':dict(slide.paths),'analysis':slide.analysis,
                          'mask_provenance':deepcopy(slide.mask_provenance),
                          '_mask_pixels':slide.mask if slide.mask_provenance is not None else None,
                          'thresholds':{'lower':lower,'upper':upper},
                          'view':self.navigation(self.view if pane == 0 else self.view_b),
                          'show_overlay':self.pane_overlays[pane],
                          'results':{'anomaly_percent':None if percent is None else round(float(percent),4),
                                     'anomaly_score':None if score is None else round(float(score),4),
                                     'nonoverlapping_patches':int(slide.nonoverlapping_patches),
                                     **({'blur_percent':round(float(self.blur_percentage(slide)),4)}
                                        if self.blur_percentage(slide) is not None else {})}})
            if self.pane_titles[pane]:
                panes[-1]['title'] = self.pane_titles[pane]
            if slide.ssim_blur is not None and slide.ssim_path:
                panes[-1]['ssim_blur'] = slide.ssim_path   # read again when the view is opened
        state = {'mode':'compare' if compare else 'single',
                 'active_pane':'right' if compare and self.active_view is self.view_b else 'left',
                 'display':{'opacity':round(self.opacity_fraction(),4),
                            'show_overlay':self.pane_overlays[0]},
                 'panes':panes}
        if compare:
            state['comparison'] = {'link_zoom_and_pan':self.link_views.isChecked(),
                                   'same_thresholds':self.uses_same_thresholds()}
        return state

    @staticmethod
    def navigation(view):
        """Fit, or the zoom and the image point at the centre as fractions of the image."""
        rect = view.item.boundingRect()
        center = view.mapToScene(view.viewport().rect().center())
        fraction = lambda value,size:round(min(max(value/size,0.),1.),6) if size else .5
        return {'fit':bool(view.auto_fit),
                'zoom_percent':round(min(max(view.transform().m11()*100,.1),10000.),4),
                'center':[fraction(center.x(),rect.width()),fraction(center.y(),rect.height())]}

    @staticmethod
    def restore_navigation(view,navigation):
        rect = view.item.boundingRect()
        if rect.isEmpty():
            return
        if navigation['fit']:
            view.fit()
            return
        view.zoom_point = None
        view.set_zoom_percentage(navigation['zoom_percent'])
        x,y = navigation['center']
        view.centerOn(C.QPointF(x*rect.width(),y*rect.height()))

    def can_import_in_place(self):
        """Reuse only an idle tab with no inputs on either side, even a hidden side."""
        return (not self.busy and not self.importing and not self.import_changed
                and all(slide is None or (not slide.paths and slide.base is None) for slide in self.slides))

    def start_import(self,data,paths,source,warnings=()):
        """Open a shared view in this empty tab. paths: for each pane, its local input paths.
        The images load in the background, then the distance maps build and the heatmaps
        render; finish_import restores the navigation and checks the results."""
        self.pane_library_request = None
        self.retry_load_button.hide()
        when = data.get('exported_at') or ''
        try:
            day = datetime.fromisoformat(when.replace('Z','+00:00')).astimezone().strftime('%d %b %Y').lstrip('0')
        except ValueError:
            day = ''
        self.imported = {'file':Path(source).name,'by':data['exported_by'],'day':day}
        self.view_history = history_of(data)
        self.history_baseline = None
        self.import_changed = False
        same = (len(paths) == 2 and all(same_file(paths[0][key],paths[1][key]) for key in INPUT_NAMES)
                and data['panes'][0].get('mask_provenance') == data['panes'][1].get('mask_provenance')
                and data['panes'][0].get('ssim_blur') == data['panes'][1].get('ssim_blur')
                and pane_analysis(data,0) == pane_analysis(data,1))
        unique = paths[:1] if same else paths
        infos = [pane.get('mask_provenance') for pane in data['panes']][:len(unique)]
        self.importing = {'data':data,'warnings':list(warnings),'unique':unique,'same':same,'infos':infos}
        self.sidebar.setEnabled(False)   # settings stay as shared until the view is ready
        IMPORT_LOG.info('Opening shared view by %s\n%s\n%s',data['exported_by'],source,
                        '\n'.join(f'{INPUT_NAMES[key]}: {files[key]}' for files in unique for key in INPUT_NAMES))
        def read_inputs():
            images = []
            for files,info,shared in zip(unique,infos,data['panes']):
                validate_slide_names({k:v for k,v in files.items() if k != 'mask' or info is None})
                validate_mapping_csv(files['csv'])
                base,mask = read_study_images(files)
                if info is not None:
                    verify_generated_mask(mask,info)
                    mask = np.frombuffer(mask.tobytes(),dtype=np.uint8).reshape(mask.shape)
                images.append((base,mask,*self.shared_ssim_blur(shared,mask.shape)))
            return images
        self.update_tab_name()
        self.run(read_inputs,self.import_loaded,'Opening shared view',IMPORT_LOG,pool=self.window.analysis_pool)

    @staticmethod
    def shared_ssim_blur(shared,shape):
        """(ssim_blur, ssim_path, warning) for a shared view's pane: its run's SSIM blur
        mask read again, or None with a warning when it is not found or not readable.
        Reads the disk: call it in a worker."""
        path,warning = locate_ssim_blur(shared)
        if path is None:
            return None,None,warning
        try:
            return read_blur_mask(path,shape),path,warning
        except (OSError,ValueError) as exc:
            return None,None,f'SSIM blur mask could not be read, shown without it: {shown_path(path)} ({exc})'

    def import_loaded(self,images):
        self.finish_processing()
        self.busy = False
        importing = self.importing
        data,unique = importing['data'],importing['unique']
        side_names = len(data['panes']) == 2 and not importing['same']
        importing['no_ssim'] = set()   # sides whose SSIM blur mask was not found (already said)
        for pane,(_,_,ssim,_,warning) in enumerate(images):
            if ssim is None and data['panes'][pane].get('ssim_blur') is not None:
                importing['no_ssim'].update((0,1) if importing['same'] else (pane,))
            if warning:
                importing['warnings'].append((PANE_NAMES[pane].capitalize() + ' image: ' if side_names else '')
                                             + warning)
        left = self.slides[0]
        left.paths = dict(unique[0])
        left.base,left.mask,left.ssim_blur,left.ssim_path,_ = images[0]
        left.mask_provenance = deepcopy(importing['infos'][0])
        left.analysis,left.analysis_source,left.analysis_note = pane_analysis(data,0),FROM_VIEW,None
        compare = data['mode'] == 'compare'
        self.compare.setChecked(compare)
        if compare:
            if importing['same']:
                self.set_right(left)
            else:
                right = Slide()
                right.paths = dict(unique[1])
                right.base,right.mask,right.ssim_blur,right.ssim_path,_ = images[1]
                right.mask_provenance = deepcopy(importing['infos'][1])
                right.analysis,right.analysis_source = pane_analysis(data,1),FROM_VIEW
                self.set_right(right)
        panes,display = data['panes'],data['display']
        self.pane_titles = [clean_title(pane.get('title') if isinstance(pane.get('title'),str) else '')
                            for pane in panes] + ([''] if not compare else [])
        self.lower.setValue(panes[0]['thresholds']['lower'])
        self.upper.setValue(panes[0]['thresholds']['upper'])
        if compare:
            comparison = data['comparison']
            self.same_thresholds.setChecked(comparison['same_thresholds'] and self.right_is_other_wsi())
            if not self.uses_same_thresholds():
                self.lower_b.setValue(panes[1]['thresholds']['lower'])
                self.upper_b.setValue(panes[1]['thresholds']['upper'])
            self.link_views.setChecked(comparison['link_zoom_and_pan'] and self.navigation_link_available())
        self.set_opacity_fraction(display['opacity'])
        self.pane_overlays = [pane.get('show_overlay',display['show_overlay']) for pane in panes]
        if not compare:
            self.pane_overlays.append(self.pane_overlays[0])
        self.set_active_view(self.active_view)
        self.invalidate()
        self.display_base(True)
        self.update_inputs()
        self.build()

    def import_ready(self):
        compare = self.importing['data']['mode'] == 'compare'
        return (not self.busy and not self.build_queue and not self.timer.isActive()
                and self.overlay_revision == self.revision and self.overlay_composite is not None
                and (not compare or self.overlay_b is not None))

    def finish_import(self):
        """The shared view is rebuilt: restore its navigation, compare its results."""
        importing,self.importing = self.importing,None
        data,warnings = importing['data'],importing['warnings']
        self.sidebar.setEnabled(True)
        self.import_baseline = self.editable_state()
        self.history_baseline = self.import_baseline
        self.import_changed = False
        self.import_navigation = {'panes':[shared['view'] for shared in data['panes']],
                                  'active':data['active_pane']}
        for pane,shared in enumerate(data['panes']):
            recorded = (shared.get('results') or {}).get('anomaly_percent')
            lower,upper = (field.value() for field in self.threshold_fields(pane))
            now = self.anomaly_percentage(lower,upper,self.slides[pane])
            side = PANE_NAMES[pane].capitalize() + ' image: ' if len(data['panes']) == 2 else ''
            if isinstance(recorded,(int,float)) and now is not None and abs(recorded-now) >= .005:
                warnings.append(f'{side}shared {recorded:.2f}%, now {now:.2f}%. A file may have changed.')
            # Blur %: the grey share, which the SSIM blur mask adds to.
            recorded = (shared.get('results') or {}).get('blur_percent')
            now = self.blur_percentage(self.slides[pane])
            if (isinstance(recorded,(int,float)) and pane not in importing.get('no_ssim',())
                    and (now is None or abs(recorded-now) >= .005)):
                warnings.append(f'{side}shared blur {recorded:.2f}%, now '
                                + ('not shown' if now is None else f'{now:.2f}%') + '.')
        def restore():
            # Restore each side by itself: linked navigation would let one overwrite the other.
            self.syncing_views = True
            try:
                for shared,view in zip(data['panes'],(self.view,self.view_b)):
                    self.restore_navigation(view,shared['view'])
            finally:
                self.syncing_views = False
            self.set_active_view(self.view_b if data['active_pane'] == 'right' else self.view)
            self.sync_zoom_percentage(self.active_view.transform().m11()*100)
        # After the layout has settled, so the views have their final size.
        C.QTimer.singleShot(0,self,restore)
        IMPORT_LOG.info('Shared view opened' + ('' if not warnings else '\n' + '\n'.join(warnings)))
        self.update_tab_name()
        self.update_controls()
        self.window.view_opened(self,warnings)

    def editable_state(self):
        """Settings that require an updated export; browsing alone is not an edit."""
        panes = []
        for pane in ((0,1) if self.comparing() else (0,)):
            slide = self.slides[pane]
            panes.append({'paths':dict(slide.paths) if slide is not None else {},
                          'analysis':slide.analysis if slide is not None else None,
                          'mask_identity':slide.mask_identity() if slide is not None else None,
                          'thresholds':tuple(field.value() for field in self.threshold_fields(pane))})
        return {'compare':self.comparing(),'panes':panes,'opacity':self.opacity.value(),
                'overlay':tuple(self.pane_overlays[:2] if self.comparing() else self.pane_overlays[:1]),
                'linked':self.comparing() and self.link_views.isChecked(),
                'same_thresholds':self.uses_same_thresholds()}

    def note_change(self,*args):
        if self.import_baseline is not None and not self.importing:
            self.update_tab_name()

    def mark_view_exported(self,state):
        """Only the exported snapshot becomes clean; subsequent edits stay modified."""
        if self.import_baseline is not None:
            self.import_baseline = state
            # Reset now returns to this exported view, including where it was looking.
            self.import_navigation = {'panes':[self.navigation(self.view),self.navigation(self.view_b)],
                                      'active':'right' if self.comparing() and self.active_view is self.view_b else 'left'}
            self.note_change()

    def drop_import_mark(self):
        """Replacing or clearing an input makes an imported view an ordinary tab."""
        if self.imported:
            self.imported = None
            self.update_tab_name()

    # ----- loading

    def load_study(self,paths):
        """Validate and replace all three inputs together, then build once."""
        validate_slide_names(paths)
        validate_mapping_csv(paths['csv'])
        def read_study():
            return read_study_images(paths)
        self.pending_study = dict(paths)
        LOAD_LOG.info('Loading preview sample\n%s',
                      '\n'.join(f'{INPUT_NAMES[key]}: {paths[key]}' for key in ('base','mask','csv')))
        self.run(read_study,self.study_loaded,'Loading WSI inputs',LOAD_LOG)

    def study_loaded(self,images):
        self.finish_processing()
        self.busy = False
        self.slides[0].mask_provenance = None
        self.base,self.mask = images
        self.paths = self.pending_study
        LOAD_LOG.info('Preview sample loaded: %d x %d px',self.base.shape[1],self.base.shape[0])
        self.invalidate()
        self.display_base(True)
        self.update_inputs()
        self.set_status('3 of 3 inputs loaded')
        self.window.copy_notice.notify('All inputs loaded successfully')
        if self.slides[0].same_files(self.slides[1]):
            self.share_same_wsi()
        else:
            self.build()

    def load(self,key,pane=0,path=None):
        if self.busy:
            self.focus_image()
            return
        try:
            image_picker = key == 'base' and path is None
            pattern = 'CSV (*.csv)' if key=='csv' else BASE_FILTER if key=='base' else MASK_FILTER
            titles = {'base':'Select Base Image / WSI','mask':'Select Tissue Mask','csv':'Select Mapping CSV'}
            side = f' for the {PANE_NAMES[pane]} image' if pane else ''
            title = titles[key] + (f' ({PANE_NAMES[pane].capitalize()} Image)' if pane else '')
            if path is None:
                path,_ = W.QFileDialog.getOpenFileName(self,title,'',pattern)
            if not path:
                return
            if image_picker and Path(path).suffix.lower() not in IMAGE_EXTENSIONS | WSI_EXTENSIONS:
                raise ValueError('Choose a PNG, JPEG, TIFF, SVS or NDPI source.')
            label = 'WSI' if key == 'base' and is_wsi(path) else lower_first(INPUT_NAMES[key])
            LOAD_LOG.info('Loading %s%s\n%s',label,side,path)
            # A base image from another WSI starts over on that side: its old
            # tissue mask and mapping CSV are cleared instead of rejected.
            current = self.slides[pane].paths if self.slides[pane] is not None else {}
            stale = []
            if key == 'base':
                new_id = input_slide_id(path,'base')
                stale = [k for k in ('mask','csv') if k in current and input_slide_id(current[k],k) != new_id]
                if self.slides[pane] is not None and self.slides[pane].mask_provenance and 'mask' not in current:
                    stale.append('mask')
            remaining = {k:v for k,v in current.items() if k not in stale}
            named = dict(remaining)
            if self.slides[pane] is not None and self.slides[pane].mask_provenance is not None:
                named.pop('mask',None)  # generated assets are identified by hash
            validate_slide_names({**named,key:path})
            if key == 'csv':
                validate_mapping_csv(path)
                self.apply_input(pane,key,path,stale)
            else:
                # Decode images in the worker so the window stays responsive.
                slide = self.slides[pane]
                if key == 'base' and is_wsi(path):
                    explicit_mask = (slide.mask if slide is not None and 'mask' in remaining else None)
                    self.start_wsi_load(pane,path,stale,explicit_mask)
                    return
                mask_shape = (slide.mask.shape if slide is not None and slide.mask is not None
                              and 'mask' not in stale else None)
                def read_input():
                    if key == 'base':
                        return read_base_image(path,mask_shape)
                    array = read_image(path,'L')
                    if (slide is not None and slide.base is not None and is_wsi(slide.paths.get('base',''))
                            and slide.base.shape[:2] != array.shape):
                        raise ValueError('The mask must match the stored WSI analysis-level dimensions. '
                                         'Cropped or resized masks are not supported; use the matching analysis PNG.')
                    return array
                self.pending_input = pane,key,path,stale
                self.run(read_input,self.image_loaded,
                         'Loading '+lower_first(INPUT_NAMES[key])+side,LOAD_LOG,pane=pane)
        except Exception as exc:
            # An input check (ValueError) explains itself; anything else also logs its traceback.
            self.error(plain_message(exc),None if isinstance(exc,ValueError) else traceback.format_exc(),LOAD_LOG)
        finally:
            self.focus_image()

    def image_loaded(self,array):
        self.finish_processing()
        self.busy = False
        self.apply_input(*self.pending_input,array)

    def apply_input(self,pane,key,path,stale,array=None):
        self.pane_library_request = None
        self.library_request = None
        self.library_pending_key = None
        self.retry_wsi_request = None
        self.retry_load_button.hide()
        self.drop_import_mark()
        slide = self.own_slide(pane)
        if key == 'mask' or 'mask' in stale:
            slide.mask_provenance = None
        side = f' for the {PANE_NAMES[pane]} image' if pane else ''
        if array is not None:
            setattr(slide,key,array)
            LOAD_LOG.info('%s loaded%s: %d x %d px',INPUT_NAMES[key],side,array.shape[1],array.shape[0])
        else:
            LOAD_LOG.info('%s loaded%s',INPUT_NAMES[key],side)
        if stale:
            LOAD_LOG.log(NOTE,'New WSI on the %s; cleared its previous %s',PANE_NAMES[pane],
                         ' and '.join(lower_first(INPUT_NAMES[k]) for k in stale))
        for k in stale:
            slide.paths.pop(k,None)
            if k == 'mask':
                slide.mask = None
        slide.paths[key] = path
        slide.run_name = None   # a file chosen by hand: the side is no longer one run's
        if key == 'csv':
            # Its run's settings, or those already shown when it has no config_knn.json.
            self.adopt_run_settings(slide,settings_for(path,self.window.run_settings),side)
        self.invalidate(slide)
        if key == 'csv':
            # And its run's thresholds in empty fields (custom_th); typed ones stay.
            self.fill_config_thresholds(slide,thresholds_for(path))
        if key == 'base':
            if pane == 0:
                self.display_base(True)
            else:
                self.show_right(True)
        self.update_inputs()
        count = sum(slide.input_path(k) is not None for k in INPUT_NAMES)
        self.set_status(f'{count} of 3 inputs loaded{side}')
        missing = [k for k in stale if slide.input_path(k) is None]
        if missing:
            cleared = ' and '.join(lower_first(INPUT_NAMES[k]) for k in missing)
            self.window.copy_notice.notify(f'New base image loaded{side}. Load its {cleared}.',4000)
        elif key == 'csv' and not slide.analysis_source and not self.window.run_settings_chosen:
            self.window.copy_notice.notify(f'Mapping CSV loaded{side}. No magnification and stride in a '
                                           f'{CONFIG_NAME}: check them in the sidebar.',4000)
        else:
            self.window.copy_notice.notify(INPUT_NAMES[key]+' loaded successfully'+side)
        if self.slides[0].same_files(self.slides[1]):
            self.share_same_wsi()
        elif slide.complete():
            self.build(slide)

    def share_same_wsi(self):
        """Both sides were loaded from the same files: show the left WSI on the right,
        just as Use the Same WSI as Left does, instead of holding it twice."""
        left,right = self.slides
        if left.distance is None and right.distance is not None:
            # The right was built first: the left reuses its distance map.
            for name in ('distance','blur','distances','labels','skipped','nonoverlapping_patches'):
                setattr(left,name,getattr(right,name))
        LOAD_LOG.log(NOTE,'The right image has the same files as the left; showing the left WSI there')
        self.set_right(left)
        self.window.copy_notice.notify('Same files as the left WSI, so both sides now share it',4000)
        if left.distance is None:
            self.build(left)
        else:
            self.update_results_if_ready()

    # ----- background work

    def open_library_in_pane(self,pane,record,finished=None):
        """Resolve a current library selection without replacing the other pane.
        finished() follows once the slide shows (the top search clears its query then)."""
        if self.busy or self.importing or not self.comparing() or self.pane_has_image(pane):
            return False
        library = self.window.library
        # While a reload runs, the loaded collection stays usable (as in the top search).
        if not library.snapshot.search_ready:
            self.window.copy_notice.notify('Select a run folder, then click Load Collection.')
            return False
        record = library.snapshot.resolve('',record.identity)
        if record is None:
            return False
        if not record.open_ready:
            self.window.copy_notice.notify(record.name+': '+record.collection_status+'. Check the collection folders and reload.')
            return False
        defaults = self.window.search_display_defaults()
        self.start_pane_library_load(pane,record,defaults,finished=finished)
        return True

    def pick_pane_run(self,pane):
        """Choose Run Folder… on a side's chip: an empty side opens from it as its card's box
        does; a side showing a WSI keeps its image and takes that run's files for it."""
        def chosen(folder):
            if self.pane_has_image(pane):
                self.switch_pane_run(pane,folder)
            else:
                self.choose_pane_run(pane,folder)
        open_picker(self,'Select Run Folder',True,chosen,lambda:None)

    def side_run(self,folder,retry,show_problem=None):
        """The run in folder for a Compare side, or None when Run Folder Names opens first
        (after the drop or picker has finished): for a folder without a heatmap or mapping
        folder by a known name (retry() runs once names are saved; show_problem(text)
        shows why meanwhile), or for a run with a settings file under another name
        (offered once, then retry() runs either way). Other problems raise ValueError."""
        try:
            run = resolve_run_folder(folder)
        except MissingRunPart as exc:
            if show_problem is not None:
                show_problem(str(exc))
            problem = exc   # exc itself is cleared when the except block ends
            C.QTimer.singleShot(0,self,lambda:offer_missing_part(self.window,problem) and retry())
            return None
        if settings_offer_due(run):
            C.QTimer.singleShot(0,self,lambda:(offer_settings_file(self.window,run),retry()))
            return None
        return run

    def main_collection_folder(self):
        """The mapping folder of the window's loaded collection, or ''."""
        return self.window.library.applied.get('mapping_folder') or ''

    def remember_run(self,side):
        """A run read for a side: offered again in every empty side's card and side chip,
        in every tab and window, until the app closes. Not the main collection."""
        if side.snapshot.search_ready and not same_run(side.mapping_folder,self.main_collection_folder()):
            remember_side_run(side)
            PaneSlideCard.refresh_all_recent()

    def main_collection_side(self):
        """The window's loaded collection as a SideRun (its run and the slides already
        read), for a side to switch back to without reading it again; None without one."""
        library = self.window.library
        run = library.applied_run
        if run is None or not library.snapshot.search_ready or not same_run(run.mapping_folder,
                                                                            self.main_collection_folder()):
            return None
        return SideRun(run,library.snapshot)

    def fill_source_menu(self,pane,menu,separator):
        """A side chip's menu as it opens, under Choose Run Folder…: the main collection,
        while this side shows another run's files (to switch back), then the runs opened
        before (never the main collection, nor the run this side already uses)."""
        for action in self.recent_actions.pop(pane,()):
            menu.removeAction(action)
            action.deleteLater()
        slide = self.slides[pane]
        if slide is None or slide.base is None:
            return
        width = self.source_chips[pane].width()-32
        def chosen(side):
            self.switch_pane_run(pane,side.run.folder,side)
        actions = []
        main = self.main_collection_side()
        if main is not None and not same_run(main.mapping_folder,slide.mapping_folder):
            actions += run_menu_actions(menu,[main],chosen,width,'Main Collection')
        sides = recent_side_runs(self.main_collection_folder(),slide.mapping_folder)
        if sides:
            actions += run_menu_actions(menu,sides,chosen,width)
        if actions:
            menu.insertActions(separator,actions)
            self.recent_actions[pane] = actions

    def switch_pane_run(self,pane,folder,known=None):
        """The side showing a WSI takes that WSI's files from another run: its mapping CSV,
        heatmap mask, magnification and stride, thresholds (custom_th) and SSIM blur. The
        image shown is kept, never read again; a side shared with the other one gets its
        own copy, so the other side does not change. A WSI the run does not hold is named
        in a notice, and the side stays as it was. known: a run opened before (a
        SideRun), used without reading its folder again. The run this side already uses
        is not read again: a notice says so. Another one, the main collection's
        included, switches the side to it."""
        slide = self.slides[pane]
        if self.busy or self.importing or slide is None or slide.base is None:
            self.window.copy_notice.hint('Wait until this finishes, then choose the run folder.')
            return
        if known is not None:
            run = known.run
        else:
            try:
                run = self.side_run(folder,lambda:self.switch_pane_run(pane,folder))
            except ValueError as exc:
                self.window.copy_notice.notify(str(exc),4500)
                return
            if run is None:
                return
        name,revision,base = slide.name(),slide.input_revision,slide.paths.get('base')
        if same_run(run.mapping_folder,slide.mapping_folder):
            self.window.copy_notice.notify(f'The {PANE_NAMES[pane]} side already shows {short_name(name)} from '
                                           f'{short_name(run.name)}. It was not read again.',4000)
            return
        shape,fallback = slide.base.shape[:2],self.window.run_settings
        LOAD_LOG.info('Run folder for the %s side: %s',PANE_NAMES[pane],run.folder)
        def work(stage):
            side = known if known is not None else SideRun(run,index_run(run,stage))
            record = side.find(name)
            if record is None or not record.open_ready:
                return side,record,None
            stage('Reading the heatmap mask and the mapping CSV…')
            paths = {'base':base,'mask':record.mask_path,'csv':record.csv_path}
            validate_slide_names(paths)
            validate_mapping_csv(record.csv_path)
            mask = read_image(record.mask_path,'L')
            if mask.shape != shape:
                raise ValueError(f'The heatmap of {name} in {run.name} does not match the image shown '
                                 f'({mask.shape[1]} x {mask.shape[0]} against {shape[1]} x {shape[0]} px).')
            settings,limits = settings_for(record.csv_path,fallback),thresholds_for(record.csv_path)
            blur_path = side.blur_mask(record)
            ssim = read_blur_mask(blur_path,mask.shape) if blur_path else None
            distance,raw_blur,distances,labels,skipped,patches = reconstruct(
                record.csv_path,mask.shape,*parameters(settings[0]))
            return side,record,(paths,mask,settings,limits,(ssim,blur_path if ssim is not None else None),
                                (distance,qc_blur(raw_blur,mask,ssim),distances,labels,skipped,patches))
        def done(result):
            self.finish_processing()
            self.busy = False
            side,record,loaded = result
            self.remember_run(side)
            if self.slides[pane] is not slide or slide.input_revision != revision:
                self.set_status('Inputs changed meanwhile; the run folder was not used.')
                self.update_controls()
                return
            if loaded is None:
                why = 'is not in' if record is None else f'cannot be opened from ({record.collection_status})'
                self.window.copy_notice.notify(f'{short_name(name)} {why} {short_name(run.name)}. '
                                               'This side stays as it was.',4500)
                self.update_controls()
                return
            paths,mask,settings,limits,(ssim,ssim_path),maps = loaded
            target = self.own_slide(pane)   # a side shared with the other one gets its own copy
            target.paths = dict(paths)
            target.mask,target.mask_provenance = mask,None
            target.ssim_blur,target.ssim_path = ssim,ssim_path
            target.mapping_folder,target.run_name,target.collection_stamp = side.mapping_folder,run.name,None
            target.collection_digests = {}
            self.adopt_run_settings(target,settings,self.where(pane))
            self.drop_import_mark()
            self.invalidate(target)
            (target.distance,target.blur,target.distances,target.labels,
             target.skipped,target.nonoverlapping_patches) = maps
            # Another run's distances can be on another scale: its own thresholds, or empty.
            self.clear_thresholds_of(target)
            complete = self.fill_config_thresholds(target,limits)
            self.open_slide_choices[pane].use_side(side)   # cleared later, its card lists this run
            self.update_inputs()
            self.update_controls()
            self.schedule()
            self.hint_run_settings(target,not complete)
            self.window.copy_notice.notify(f'{PANE_NAMES[pane].capitalize()} side: {short_name(name)} from '
                                           f'{short_name(run.name)}',3000)
        self.run(work,done,f'Reading the run folder for the {PANE_NAMES[pane]} side',LOAD_LOG,
                 stages=True,pool=self.window.analysis_pool,pane=pane if self.comparing() else None)

    def choose_pane_run(self,pane,folder,known=None):
        """A run folder chosen (or dropped) for an empty Compare side: its slides are read
        in the background; then the WSI the other side shows opens from it here (no second
        search), or, with the other side empty, this side's search lists that run.
        known: a run opened before (a SideRun), used at once without reading it again.
        The main collection is never read again for a side: a notice points to its
        search above and Use the Same WSI."""
        card = self.open_slide_choices[pane]
        if self.busy or self.importing or not self.comparing() or self.pane_has_image(pane):
            self.window.copy_notice.hint('Wait until this finishes, then choose the run folder.')
            return
        if known is not None:
            run = known.run
        else:
            try:
                run = self.side_run(folder,lambda:self.choose_pane_run(pane,folder),card.show_run_error)
            except ValueError as exc:
                card.show_run_error(str(exc))
                self.window.copy_notice.notify(str(exc),4500)
                return
            if run is None:
                return
        other = self.slides[1-pane]
        wanted = other.name() if other is not None and other.base is not None else None
        if same_run(run.mapping_folder,self.main_collection_folder()):
            same = f', or click Use the Same WSI as {PANE_NAMES[1-pane].capitalize()}' if wanted else ''
            self.window.copy_notice.notify(f'{short_name(run.name)} is already the main collection: search its '
                                           f'slides above{same}. It was not read again.',5000)
            return
        LOAD_LOG.info('Run folder for the %s side: %s%s',PANE_NAMES[pane],run.folder,
                      ' (opened before)' if known is not None else '')
        def opened(side):
            snapshot = side.snapshot
            if not snapshot.search_ready:
                problem = snapshot.list_error or snapshot.mask_error or snapshot.mapping_error or 'No slides were found.'
                card.show_run_error(problem)
                self.window.copy_notice.notify(f'{short_name(run.name)}: {problem}',4500)
                self.update_controls()
                return
            self.remember_run(side)
            card.use_side(side)
            self.update_controls()
            if not wanted or not self.comparing() or self.pane_has_image(pane):
                return
            record = side.find(wanted)
            if record is None or not record.open_ready:
                why = 'is not in' if record is None else f'cannot be opened from ({record.collection_status})'
                card.show_run(run,f'{wanted} {why} this run')
                self.window.copy_notice.notify(f'{short_name(wanted)} {why} {short_name(run.name)}. '
                                               'Search this run below to choose a slide.',
                                               4500)
                return
            self.start_pane_library_load(pane,record,self.window.search_display_defaults(),side)
        if known is not None:
            opened(known)
            return
        card.show_run(run,'Reading its slides…')
        def index(stage):
            return index_run(run,stage)   # its steps are named; the bar shows activity
        def indexed(snapshot):
            self.finish_processing()
            self.busy = False
            opened(SideRun(run,snapshot))
        self.run(index,indexed,f'Reading the run folder for the {PANE_NAMES[pane]} side',LOAD_LOG,
                 stages=True,pool=self.window.analysis_pool,pane=pane)

    def open_side_slide(self,pane,record,side):
        """A slide picked in an empty side's search while that side uses its own run folder."""
        if self.busy or self.importing or not self.comparing() or self.pane_has_image(pane):
            return False
        if not record.open_ready:
            self.window.copy_notice.notify(record.name+': '+record.collection_status+'. Check the run folder.')
            return False
        self.start_pane_library_load(pane,record,self.window.search_display_defaults(),side)
        return True

    def start_pane_library_load(self,pane,record,defaults,side=None,finished=None):
        """Read/mask/reconstruct off-thread; publish only into the requested pane.
        side: the SideRun record comes from (a run folder chosen for this side), else the
        window's collection. A side run's slides are not followed by Reload Collection."""
        if self.busy or not self.comparing() or self.pane_has_image(pane):
            return
        original = self.slides[pane]
        revision = original.input_revision if original is not None else None
        self.pane_library_request = (pane,record,dict(defaults),original,revision)
        self.library_request = None
        self.library_pending_key = None
        self.retry_wsi_request = None
        self.retry_load_button.hide()
        self.timer.stop()
        self.load_generation += 1
        generation = self.load_generation
        cancel = self.load_cancel = threading.Event()
        library = self.window.library
        stamp = library.snapshot.stamp(record) if side is None else None
        mapping_folder = library.applied['mapping_folder'] if side is None else side.mapping_folder
        source = side or library   # where its SSIM blur mask is
        run_name = side.run.name if side is not None else (library.applied_run.name if library.applied_run else None)
        digests = {}
        fallback = self.window.run_settings
        run,limits = [],[]
        def read(stage,progress):
            run.append(settings_for(record.csv_path,fallback))
            limits.append(thresholds_for(record.csv_path))
            result = load_supplied_study(record.path,record.mask_path,record.csv_path,cancel,stage,progress,
                                         analysis=run[0][0],blur_path=source.blur_mask(record))
            if side is None:
                digests.update(collection_digests(record))
            return result
        def current():
            return (not cancel.is_set() and generation == self.load_generation and self.comparing()
                    and self.slides[pane] is original
                    and (original is None or original.input_revision == revision))
        def loaded(result):
            self.finish_processing()
            self.busy = False
            self.load_cancel = None
            if not current():
                result.close()
                self.pane_library_request = None
                self.set_status('Pane load cancelled or inputs changed; result discarded.')
                self.update_controls()
                return
            candidate = Slide()
            candidate.paths = dict(result.paths)
            candidate.base,candidate.mask = result.base,result.mask
            candidate.ssim_blur,candidate.ssim_path = result.ssim,result.ssim_path
            candidate.run_name = run_name
            if stamp is not None:
                self.adopt_collection_files(candidate,stamp,digests)
            candidate.mapping_folder = mapping_folder
            self.adopt_run_settings(candidate,run[0],self.where(pane))
            self.slides[pane] = candidate
            self.drop_import_mark()
            self.invalidate(candidate)
            (candidate.distance,candidate.blur,candidate.distances,candidate.labels,
             candidate.skipped,candidate.nonoverlapping_patches) = result.reconstructed
            # Opacity is shared by the tab. Keep it and the other pane's controls.
            if self.uses_same_thresholds() and pane == 0:
                self.lower_b.setValue(self.lower.value())
                self.upper_b.setValue(self.upper.value())
            self.same_thresholds.setChecked(False)
            fields = (self.lower,self.upper) if pane == 0 else (self.lower_b,self.upper_b)
            blockers = [C.QSignalBlocker(field) for field in fields]
            for field in fields:
                field.setValue(None)
            del blockers
            self.pane_overlays[pane] = defaults.get('overlay',True)
            self.pane_library_request = None
            if pane == 0:
                self.view.display(candidate.base,True)
            else:
                self.view_b_source = None
                self.show_right(True)
            self.update_compare_layout()
            self.set_active_view(self.view if pane == 0 else self.view_b)
            # The run's own thresholds, when its config gives them (custom_th).
            complete = self.fill_config_thresholds(candidate,limits[0])
            self.update_controls()
            self.schedule()
            self.hint_run_settings(candidate,not complete)
            if finished is not None:
                finished()
            if self.window.tabs.currentWidget() is self:
                self.focus_image()
        self.run(read,loaded,'Queued: loading '+PANE_NAMES[pane]+' collection slide',LOAD_LOG,
                 progress=True,stages=True,pool=self.window.analysis_pool,pane=pane)
        self.update_controls()

    def start_library_load(self,record,defaults,request_key,search_revision=None):
        """An immutable library request, in an empty single-view tab."""
        self.pane_library_request = None
        self.library_search_revision = search_revision
        self.library_request = (record,dict(defaults),request_key,search_revision)
        self.library_pending_key = request_key
        self.retry_wsi_request = None
        self.retry_load_button.hide()
        self.timer.stop()
        self.compare.setChecked(False)
        self.load_generation += 1
        generation = self.load_generation
        original, revision = self.slides[0],self.slides[0].input_revision
        cancel = self.load_cancel = threading.Event()
        for field,value in ((self.lower,None),(self.upper,None)):
            blocker = C.QSignalBlocker(field)
            field.setValue(value)
        del blocker
        self.set_opacity_fraction(defaults.get('opacity',DEFAULT_OPACITY))
        blocker = C.QSignalBlocker(self.show_overlay)
        self.pane_overlays[0] = defaults.get('overlay',True)
        self.show_overlay.setChecked(self.pane_overlays[0])
        del blocker
        stamp = self.window.library.snapshot.stamp(record)
        mapping_folder = self.window.library.applied['mapping_folder']
        digests = {}
        fallback = self.window.run_settings
        run,limits = [],[]
        library = self.window.library
        def read(stage,progress):
            run.append(settings_for(record.csv_path,fallback))
            limits.append(thresholds_for(record.csv_path))
            result = load_supplied_study(record.path,record.mask_path,record.csv_path,cancel,stage,progress,
                                         analysis=run[0][0],blur_path=library.blur_mask(record))
            digests.update(collection_digests(record))
            return result
        def loaded(result):
            self.finish_processing()
            self.busy = False
            self.load_cancel = None
            self.library_pending_key = None
            self.update_controls()
            if (cancel.is_set() or generation != self.load_generation or self.slides[0] is not original
                    or original.input_revision != revision):
                result.close()
                self.set_status('Library load cancelled or inputs changed; result discarded.')
                return
            candidate = Slide()
            candidate.paths = dict(result.paths)
            candidate.base,candidate.mask = result.base,result.mask
            candidate.ssim_blur,candidate.ssim_path = result.ssim,result.ssim_path
            candidate.run_name = library.applied_run.name if library.applied_run else None
            self.adopt_collection_files(candidate,stamp,digests)
            candidate.mapping_folder = mapping_folder
            self.adopt_run_settings(candidate,run[0])
            # Thresholds carry over to the next slide of the same mapping run, but not
            # to one from another Mapping Folder (raw and normalized distances differ).
            other_run = original.distances is not None and original.mapping_folder != mapping_folder
            self.slides[0] = candidate
            self.invalidate(candidate)
            (candidate.distance,candidate.blur,candidate.distances,candidate.labels,
             candidate.skipped,candidate.nonoverlapping_patches) = result.reconstructed
            if other_run:
                self.clear_thresholds_of(candidate)
            self.library_request = None
            self.display_base(True)
            self.update_inputs()
            # The run's own thresholds, when its config gives them (custom_th).
            complete = self.fill_config_thresholds(candidate,limits[0])
            self.update_controls()
            self.set_status('Slide loaded. Enter thresholds to build the heatmap.' if self.lower.value() is None
                            else 'Slide loaded. Rendering heatmap…')
            self.schedule()
            self.hint_run_settings(candidate,not complete)
            self.window.finish_library_search(self.library_search_revision)
        self.run(read,loaded,'Queued: opening collection slide',LOAD_LOG,
                 progress=True,stages=True,pool=self.window.analysis_pool)
        self.update_controls()
        self.update_tab_name()

    # ----- keeping a collection view up to date

    def collection_updates(self,unknown_changed=False):
        """What Reload Collection would change in this tab's views.

        updates: (Slide, record, stamp, {'mask'/'csv': path}) for each shown Slide
        opened from the collection whose mask or CSV the collection now names
        differently, or which changed on disk since it was opened.
        kept: (Slide, record or None) for such a Slide the collection can no longer
        open (removed from the sources, or its mask or CSV missing).
        unknown_changed: a file whose contents are not compared yet counts as changed
        (Reload does not wait; it reads the file again anyway)."""
        library = self.window.library
        updates,kept,seen = [],[],set()
        if library.loading:
            return updates,kept
        snapshot = library.snapshot
        for _,slide in self.shown_slides():
            if slide is None or id(slide) in seen:
                continue
            seen.add(id(slide))
            files = slide.collection_files()
            if files is None:
                continue
            record = snapshot.find(files[0])
            if record is None or not record.open_ready:
                kept.append((slide,record))
                continue
            stamp = snapshot.stamp(record)
            old = slide.collection_stamp
            changes,same = {},list(old)
            for index,key,path in ((1,'mask',record.mask_path),(2,'csv',record.csv_path)):
                new,before = stamp[index],old[index]
                if new == before:
                    continue
                if new[0] == before[0] and key in slide.collection_digests:
                    # Same file with a new time: compare contents (worked out in the background).
                    digest = library.digest(path,new[1])
                    if digest is None and not unknown_changed:
                        continue   # not known yet; decided when it is
                    if digest == slide.collection_digests[key]:
                        same[index] = new   # an edit that was undone: still the same file
                        continue
                changes[key] = path
            if changes:
                updates.append((slide,record,stamp,changes))
            elif tuple(same) != old:
                slide.collection_stamp = tuple(same)
        return updates,kept

    def adopt_collection_files(self,slide,stamp,digests):
        """Record which collection files slide now uses, and share their hashes."""
        slide.collection_stamp = stamp
        slide.collection_digests.update(digests)
        for index,key in ((1,'mask'),(2,'csv')):
            if key in digests and stamp[index][1] is not None:
                self.window.library.remember_digest(slide.paths.get(key,''),stamp[index][1],digests[key])

    @staticmethod
    def collection_change_text(changes):
        return 'new '+' and '.join(('tissue mask' if key == 'mask' else 'mapping CSV') for key in changes)

    def stale_collection_text(self):
        """For Reload Collection's arrow: views older than the collection."""
        if self.busy:
            return ''
        updates,_ = self.collection_updates()
        if not updates:
            return ''
        return ('This view uses older files than the collection:\n'
                +'\n'.join(f'{record.name}: {self.collection_change_text(changes)}'
                           for _,record,_,changes in updates))

    def update_from_collection(self):
        """After Reload Collection in this tab: swap in the views' new mask or CSV and
        rebuild, keeping the image (no WSI is read again), the thresholds and the zoom.
        Returns a note for the reload notice."""
        updates,kept = self.collection_updates(unknown_changed=True)
        notes = [f'{record.name if record is not None else slide.name()} kept its current files: '
                 +(record.collection_status if record is not None else 'not in the collection')
                 for slide,record in kept]
        if updates and (self.busy or self.importing):
            notes.append('This view is busy. Click Reload Collection again to update it.')
            updates = []
        if not updates:
            return '\n'.join(notes)
        revisions = [(slide,slide.input_revision) for slide,*_ in updates]
        runs,limits,fallback = {},{},self.window.run_settings
        def read():
            masks = []
            for slide,record,_,changes in updates:
                if 'csv' in changes:
                    validate_mapping_csv(changes['csv'])
                    runs[id(slide)] = settings_for(changes['csv'],fallback)
                    limits[id(slide)] = thresholds_for(changes['csv'])
                mask = None
                if 'mask' in changes:
                    mask = read_image(changes['mask'],'L')
                    if mask.ndim != 2 or mask.size == 0 or np.any((mask != 0) & (mask != 255)):
                        raise ValueError(f'The new tissue mask of {record.name} must contain only '
                                         'black (0) and white (255) pixels.')
                    if slide.base is not None and slide.base.shape[:2] != mask.shape:
                        raise ValueError(f'The new tissue mask of {record.name} does not match its image size. '
                                         'The mask will not be resized.')
                masks.append(mask)
                digests.append(collection_digests(record,tuple(changes)))
            return masks
        digests = []
        def loaded(masks):
            nonlocal thresholds_cleared
            self.finish_processing()
            self.busy = False
            if any(slide not in self.slides or slide.input_revision != revision for slide,revision in revisions):
                self.set_status('Inputs changed while updating; this view was kept as it was.')
                self.update_controls()
                return
            for (slide,record,stamp,changes),mask,hashes in zip(updates,masks,digests):
                if mask is not None:
                    slide.mask_provenance = None
                    slide.mask = mask
                slide.paths.update(changes)
                if id(slide) in runs:
                    self.adopt_run_settings(slide,runs[id(slide)])
                self.adopt_collection_files(slide,stamp,hashes)
                LOAD_LOG.info('Updated %s from the reloaded collection: %s\n%s',record.name,
                              self.collection_change_text(changes),'\n'.join(changes.values()))
                self.invalidate(slide)
                if 'csv' in changes:
                    # A new mapping CSV: its distances may be on another scale, so the
                    # old thresholds go and are entered again.
                    slide.mapping_folder = self.window.library.applied['mapping_folder']
                    self.clear_thresholds_of(slide)
                    # The new run's own thresholds when its config gives them, else entered again.
                    if not self.fill_config_thresholds(slide,limits[id(slide)]):
                        thresholds_cleared = True
            self.drop_import_mark()
            self.update_inputs()
            self.update_controls()
            self.build()
            if thresholds_cleared:
                self.update_threshold_prompts()
                self.window.copy_notice.hint('New mapping CSV: enter the thresholds again.')
        thresholds_cleared = False
        self.timer.stop()
        self.run(read,loaded,'Updating this view from the reloaded collection',LOAD_LOG)
        self.update_controls()
        notes.insert(0,'Updating this view: '+'; '.join(f'{record.name}, {self.collection_change_text(changes)}'
                                                         for _,record,_,changes in updates))
        return '\n'.join(notes)

    def start_wsi_load(self,pane,path,stale,explicit_mask):
        self.pane_library_request = None
        self.library_request = None
        self.library_pending_key = None
        self.load_generation += 1
        generation = self.load_generation
        original = self.slides[pane]
        revision = original.input_revision if original is not None else None
        csv_path = original.paths.get('csv') if original is not None and 'csv' not in stale else None
        self.retry_wsi_request = (pane,path,stale,explicit_mask,original,revision)
        self.retry_load_button.hide()
        self.load_cancel = cancel = threading.Event()
        def read(stage,progress):
            if csv_path:
                validate_mapping_csv(csv_path)
            return load_base(path,None,explicit_mask,cancel,stage,progress)
        def loaded(result):
            self.finish_processing()
            self.busy = False
            self.load_cancel = None
            if (cancel.is_set() or generation != self.load_generation
                    or self.slides[pane] is not original
                    or (original is not None and original.input_revision != revision)):
                result.close()
                self.set_status('Loading cancelled or inputs changed; previous inputs retained.')
                return
            self.retry_wsi_request = None
            self.apply_input(pane,'base',path,stale,result.base)
        self.run(read,loaded,'Queued: loading slide image',LOAD_LOG,
                 progress=True,stages=True,pool=self.window.analysis_pool,pane=pane)

    def cancel_loading(self):
        if self.load_cancel is not None:
            self.load_cancel.set()
            if self.library_request is not None:
                self.window.finish_library_search(self.library_search_revision)
            self.update_tab_name()
            self.cancel_load_button.setEnabled(False)
            self.cancel_load_button.setText('Cancelling…')
            self.processing_overlay.title.setText('Cancelling load')
            self.processing_stage = 'Cancelling after the current image operation…'
            self.update_processing()
            self.set_status('Cancelling after the current image operation…')

    def loading_cancelled(self):
        self.finish_processing()
        self.busy = False
        self.load_cancel = None
        self.library_pending_key = None
        self.update_tab_name()
        self.set_status('Loading cancelled; previous inputs retained. Choose a slide or retry loading.')
        self.retry_load_button.setVisible(self.retry_wsi_request is not None or self.library_request is not None
                                         or self.pane_library_request is not None)
        self.update_controls()

    def retry_wsi_loading(self):
        if not self.busy and self.pane_library_request is not None:
            pane,record,defaults,original,revision = self.pane_library_request
            if (self.comparing() and not self.pane_has_image(pane) and self.slides[pane] is original
                    and (original is None or original.input_revision == revision)):
                self.start_pane_library_load(pane,record,defaults)
            else:
                self.pane_library_request = None
                self.retry_load_button.hide()
                self.set_status('Inputs changed. Choose the slide again.')
            return
        if not self.busy and self.library_request is not None:
            if self.can_import_in_place():
                self.start_library_load(*self.library_request)
            else:
                self.library_request = None
                self.retry_load_button.hide()
                self.set_status('Inputs changed. Search for the WSI again.')
            return
        if self.busy or self.retry_wsi_request is None:
            return
        pane,path,stale,mask,original,revision = self.retry_wsi_request
        if (self.slides[pane] is not original
                or (original is not None and original.input_revision != revision)):
            self.retry_load_button.hide()
            self.retry_wsi_request = None
            self.set_status('Inputs changed. Select the WSI again to load it.')
            return
        self.start_wsi_load(pane,path,stale,mask)

    def release_inputs(self):
        self.pane_library_request = None
        self.retry_wsi_request = None
        self.library_request = None
        self.library_pending_key = None

    def show_stage(self,text):
        if self.load_cancel is not None and self.load_cancel.is_set():
            return
        self.processing_stage = text
        self.update_processing()

    def update_processing(self):
        elapsed = self.processing_clock.elapsed()/1000 if self.processing_clock.isValid() else 0.
        if self.processing_fraction is None:
            text = f'{self.processing_stage} — {elapsed:.1f} s elapsed'
        else:
            # The bar's fill, not the latest report: the two always match while it glides.
            text = f'{self.processing_stage} — {self.processing_bar.percent()} · {elapsed:.1f} s'
        self.processing_overlay.update_text(text)

    def show_progress(self,fraction):
        self.processing_fraction = fraction
        self.processing_bar.set_fraction(fraction)
        self.update_processing()

    def finish_processing(self):
        self.processing_timer.stop()
        self.processing_overlay.end()
        self.cancel_load_button.setEnabled(True)

    def run(self,function,callback,stage,log,progress=False,stages=False,pool=None,pane=None,show_loading=True):
        """Run function in the background. With progress=True the bar shows the
        real fraction done; otherwise it shows ongoing activity."""
        self.busy = True
        selected = self.pane_loading_overlays[pane] if pane is not None and self.comparing() else self.loading_overlay
        for overlay in (self.loading_overlay,*self.pane_loading_overlays):
            if not show_loading:
                overlay.dismiss()
            elif overlay is not selected:
                overlay.end()
        self.processing_overlay = selected
        self.processing_label,self.processing_bar = selected.label,selected.bar
        self.cancel_load_button = selected.cancel_button
        self.processing_stage = stage
        self.processing_fraction = 0. if progress else None
        self.processing_bar.set_busy(not progress)
        self.processing_clock.start()
        self.update_processing()
        if show_loading:
            selected.begin(cancellable=self.load_cancel is not None)
            self.processing_timer.start()
        else:
            self.processing_timer.stop()
        self.job_log = log
        # Keep a reference so the job's signals stay alive until it finishes.
        self.job = Job(function,progress,stages)
        self.job.signals.done.connect(callback,C.Qt.QueuedConnection)
        self.job.signals.error.connect(self.job_failed,C.Qt.QueuedConnection)
        self.job.signals.progress.connect(self.show_progress,C.Qt.QueuedConnection)
        self.job.signals.stage.connect(self.show_stage,C.Qt.QueuedConnection)
        self.job.signals.cancelled.connect(self.loading_cancelled,C.Qt.QueuedConnection)
        (pool or C.QThreadPool.globalInstance()).start(self.job)

    def job_failed(self,message,details):
        self.error(message,details,self.job_log)

    def error(self,message,details=None,log=LOG):
        """Log the error with its details, then show it to the user."""
        log.error(message + ('\n'+details.rstrip() if details else ''))
        # A magnification and stride change whose build failed here: the window goes back.
        trial = self.run_settings_trial if self.run_settings_trial and self.run_settings_trial['pending'] else None
        loading_wsi = self.load_cancel is not None
        self.busy = False
        for view in (self.view,self.view_b):
            view.clear_drag_preview()   # no heatmap is coming to replace it
        self.load_cancel = None
        self.library_pending_key = None
        self.immediate_preview_pending = False
        self.build_queue = []
        self.finish_processing()
        self.retry_load_button.setVisible(loading_wsi and (self.retry_wsi_request is not None
                                                        or self.library_request is not None
                                                        or self.pane_library_request is not None))
        self.update_controls()
        summary = message.split('\n\n',1)[0]
        self.set_status(summary,message)
        importing,self.importing = self.importing,None
        dialog = ErrorDialog(self,message)
        dialog.exec()
        dialog.deleteLater()
        if trial is not None and not importing:
            self.run_settings_trial = None
            self.restore_run_settings(trial)
        if importing:
            # An incomplete shared view is removed; the other tabs are untouched.
            IMPORT_LOG.log(NOTE,'Removed the tab of the shared view that could not be opened')
            self.window.discard_tab(self)

    def build_enabled(self,panes):
        """Whether a Build Heatmap acting on panes only can run: one of their WSIs has
        its inputs, and none with a distance map waits for thresholds."""
        shown = [(pane,slide) for pane,slide in self.shown_slides() if pane in panes]
        missing = getattr(self,'threshold_missing_panes',[])
        if any(pane in missing for pane,_ in shown):
            return False
        return any(slide.complete() for _,slide in shown)

    def build_clicked(self):
        """The main Build Heatmap: both images, or only the left one while the right
        one is in the second-monitor window (which has its own button)."""
        if self.right_detached:
            self.build_pane(0)
        else:
            self.build()

    def build_pane(self,pane):
        """Build Heatmap for one image only (the windows' buttons in dual mode)."""
        slide = dict(self.shown_slides()).get(pane)
        if slide is not None and slide.complete():
            self.build(slide)

    def build(self,slide=None):
        """Reconstruct distance maps: slide's, or (from the button) those still missing on
        either side, else rebuild every shown WSI. They are built one after another."""
        if self.busy:
            return
        if slide is None:
            shown = []
            for _,candidate in self.shown_slides():
                if candidate.complete() and candidate not in shown:
                    shown.append(candidate)
            if not shown:
                self.set_status('Search the slide collection, or load an image, mask and CSV using Manual Inputs.')
                return
            targets = [candidate for candidate in shown if candidate.distance is None] or shown
        else:
            targets = [slide]
        self.build_queue = targets[1:]
        self.start_build(targets[0])

    def start_build(self,slide):
        slide.distance = None
        self.drop_overlays(slide)
        self.update_controls()
        try:
            validate_slide_names({k:v for k,v in slide.paths.items()
                                  if k != 'mask' or slide.mask_provenance is None})
        except ValueError as exc:
            self.error(str(exc),log=BUILD_LOG)
            return
        if slide.base.shape[:2] != slide.mask.shape:
            self.error('Base image and tissue mask dimensions must match. Use the base image at mask magnification.',log=BUILD_LOG)
            return
        patch,stride,magnification,mask_magnification = parameters(slide.analysis)
        path,shape = slide.paths['csv'],slide.mask.shape
        side = '' if slide is self.slides[0] else ' for the right image'
        self.set_status('Reconstructing distance map' + side + '…')
        self.build_slide = slide
        self.build_revision = slide.input_revision
        mask,ssim = slide.mask,slide.ssim_blur
        def reconstruct_with_qc(progress):
            # The CSV accounts for most of the time; blur/QC cleanup is the last 5%.
            distance,raw_blur,distances,labels,skipped,nonoverlapping = reconstruct(
                path,shape,patch,stride,magnification,mask_magnification,progress=lambda done:progress(.95*done))
            blur = qc_blur(raw_blur,mask,ssim)   # with the run's SSIM blur, when it has one
            progress(1.)
            return distance,blur,distances,labels,skipped,nonoverlapping
        BUILD_LOG.info('Reconstructing distance map%s at %s\n%s',side,describe_analysis(slide.analysis),path)
        self.run(reconstruct_with_qc,self.built,'Reconstructing distance map'+side,BUILD_LOG,
                 progress=True,pool=self.window.analysis_pool,
                 pane=(0 if slide is self.slides[0] else 1)
                 if self.comparing() and self.slides[0] is not self.slides[1] else None)

    def built(self,result):
        self.finish_processing()
        slide = self.build_slide
        if slide.input_revision != self.build_revision:
            self.busy = False
            self.build_queue = []
            BUILD_LOG.log(NOTE,'Inputs changed during reconstruction; result discarded')
            self.set_status('Inputs changed during reconstruction. Click Build Heatmap again.')
            return
        slide.distance,slide.blur,slide.distances,slide.labels,slide.skipped,slide.nonoverlapping_patches = result
        BUILD_LOG.info('Distance map ready in %.1f s\n%s CSV patches · %s non-overlapping · %s border patches skipped',
                       self.processing_clock.elapsed()/1000,f'{len(slide.distances):,}',
                       f'{slide.nonoverlapping_patches:,}',f'{slide.skipped:,}')
        self.busy = False
        self.update_controls()
        if not self.build_queue:
            self.run_settings_trial = None   # the change was built: nothing to put back
        if self.build_queue:
            self.start_build(self.build_queue.pop(0))
        elif self.immediate_preview_pending:
            self.preview()
        else:
            self.schedule()

    # ----- rendering

    def preview(self):
        if self.threshold_drag is not None and self.threshold_drag.dragging:
            return   # a handle is being dragged: its release renders the heatmap
        self.threshold_drag = None   # a drag that ended without a release must not block renders
        if self.busy:
            self.timer.start()
            return
        self.timer.stop()
        self.immediate_preview_pending = False
        panes = []
        for pane,slide in self.shown_slides():
            if slide.distance is None:
                continue   # the right WSI is still waiting for its inputs or build
            lower,upper = (field.value() for field in self.threshold_fields(pane))
            if lower is None or upper is None or upper < lower:
                if pane == 0:
                    self.composite = None
                continue  # A valid other pane may still render independently.
            panes.append((pane,slide,lower,upper))
        if not panes:
            problem = self.threshold_problem()
            if problem:
                self.set_status(problem)
                self.threshold_status_active = True
            return
        rev = self.revision
        cached = {0:(self.cache_key_a,self.overlay_composite),1:(self.cache_key_b,self.overlay_b)}
        work = []
        for pane,slide,lower,upper in panes:
            # Opacity is not part of the key: the views apply it while drawing.
            key = (slide.serial,slide.input_revision,lower,upper)
            cached_key,array = cached[pane]
            changed = key != cached_key or array is None
            inputs = (slide.mask,slide.distance,slide.blur,lower,upper) if changed else None
            work.append((pane,key,inputs,array))
        # Only changed settings are rendered; an identical right setting shares the left array.
        def reuses_left(pane,key):
            return pane == 1 and work[0][0] == 0 and key == work[0][1]
        renders = sum(1 for pane,key,inputs,_ in work if inputs is not None and not reuses_left(pane,key))
        # Show Difference: the agreement of both heatmaps, compared again only when either
        # changed; another Show choice only colours the kept groups again.
        # difference: (codes, counts, key, layer, choice), as rendered() keeps them, or
        # None. make_difference: what the worker still does, 'compare' (then colour) or
        # 'colour', from diff_inputs (left, right).
        difference = None
        make_difference = None
        diff_inputs = None
        if len(work) == 2 and self.difference_wanted() and self.difference_problem() is None:
            key = (work[0][1],work[1][1])
            choice = self.difference_choice
            if key == self.cache_key_diff and self.diff_codes is not None:
                difference = (self.diff_codes,self.diff_counts,key,self.overlay_diff,choice)
                if self.overlay_diff is None or self.diff_layer_choice != choice:
                    make_difference = 'colour'
            else:
                make_difference = 'compare'
                difference = (None,None,key,None,choice)
                diff_inputs = tuple((slide.mask,slide.distance,slide.blur,lower,upper)
                                    for _,slide,lower,upper in panes)
        if not renders and not make_difference:
            # Compare toggling often changes only layout; cached heatmaps need
            # neither another worker nor progress-widget layout changes.
            images = {}
            for pane,key,_,array in work:
                images[pane] = (images[0][0] if reuses_left(pane,key) else array,key)
            self.rendered((rev,images,difference))
            return
        steps = renders+(make_difference is not None)
        def render_settings(progress):
            images = {}
            done = 0
            for pane,key,inputs,array in work:
                if inputs is not None:
                    if reuses_left(pane,key):
                        array = images[0][0]
                    else:
                        mask,distance,blur,lower,upper = inputs
                        # Progress across all heatmaps being rendered.
                        array = render_layer(mask,distance,blur,lower,upper,
                                             progress=lambda fraction,done=done:progress((done+fraction)/steps))
                        done += 1
                images[pane] = (array,key)
            result = difference
            if make_difference:
                codes,counts,key,_,choice = difference
                if make_difference == 'compare':
                    codes,counts = agreement_codes(*diff_inputs,ANOMALY_CUTOFF,
                                                   progress=lambda fraction:progress((done+.8*fraction)/steps))
                result = (codes,counts,key,agreement_colours(codes,DIFFERENCE_SHOWN[choice]),choice)
                progress((done+1)/steps)
            return rev,images,result
        if renders:
            stage = 'Rendering comparison heatmaps' if renders == 2 else 'Rendering heatmap'
        else:
            stage = 'Rendering heatmap agreement' if make_difference == 'compare' else 'Showing heatmap agreement'
        changed_panes = [pane for pane,key,inputs,_ in work if inputs is not None and not reuses_left(pane,key)]
        if make_difference and 1 not in changed_panes:
            changed_panes.append(1)   # the difference map is drawn on the right image
        self.run(render_settings,self.rendered,stage,RENDER_LOG,progress=True,
                 show_loading=False,
                 pane=changed_panes[0] if len(changed_panes) == 1 and self.comparing() else None)

    @staticmethod
    def blur_percentage(slide):
        """The share of slide's tissue shown grey (CSV blur and the run's SSIM blur), in
        percent, for a slide with SSIM blur; None otherwise (no Blur % is shown)."""
        if slide is None or slide.ssim_blur is None or slide.blur is None or slide.mask is None:
            return None
        # Counted once for each blur and mask (Results refreshes often).
        key = (id(slide.blur),id(slide.mask))
        cached = getattr(slide,'blur_share',None)
        if cached is None or cached[0] != key:
            tissue = int(np.count_nonzero(slide.mask))
            share = 100.*np.count_nonzero(slide.blur & (slide.mask != 0))/tissue if tissue else None
            slide.blur_share = cached = (key,share)
        return cached[1]

    def anomaly_percentage(self,lower,upper,slide=None):
        return self.cached_result('percentage',lower,upper,slide)

    def anomaly_score(self,lower,upper,slide=None):
        return self.cached_result('score',lower,upper,slide)

    def cached_result(self,kind,lower,upper,slide=None):
        """The anomaly percentage or score of slide at these thresholds."""
        slide = slide or self.slides[0]
        # Cached per threshold pair for the arrays it was computed from. The cache keeps
        # those arrays and starts over when a rebuild replaces them: comparing memory
        # addresses alone could match a new array placed where a freed one was.
        cached = getattr(slide,'percentage_cache',None)
        if cached is None or cached[0] is not slide.distances or cached[1] is not slide.labels:
            cached = slide.percentage_cache = (slide.distances,slide.labels,{})
        results = cached[2]
        if (kind,lower,upper) not in results:
            # Enough for both kinds at both Compare settings, without growing with every edit.
            if len(results) >= 8:
                results.clear()
            # Looked up at call time, so tests can replace the module functions.
            function = anomaly_percentage if kind == 'percentage' else anomaly_score
            results[kind,lower,upper] = function(slide.distances,slide.labels,lower,upper)
        return results[kind,lower,upper]

    def results_tooltip(self):
        lines = ['224 x 224 patches from a fixed non-overlapping CSV subgrid (every second row and column, starting at 1_1).']
        for pane,slide in self.shown_slides():
            if slide.distances is None or (pane == 1 and slide is self.slides[0]):
                continue
            side = f'{PANE_NAMES[pane].capitalize()}: ' if self.comparing() and self.right_is_other_wsi() else ''
            lines.append(f'{side}{len(slide.distances):,} total CSV patches; {slide.skipped:,} border patches skipped.')
        lines.append('Anomaly percentage and anomaly score use all label-0 CSV patches for each setting. '
                     'A patch scores 0 at the lower threshold and 1 at the upper one; '
                     'the percentage counts patches scoring above 0.25, and the score is their mean.')
        if self.difference_wanted():
            lines.append('Heatmap agreement: percentage of compared tissue marked anomalous by each heatmap (score above 0.25).')
        return '\n'.join(lines)

    def update_results(self):
        """Results for the images this window shows: both in Compare, or with the right
        image in the second-monitor window, the left one here (the second window
        shows the right one, from results_html)."""
        compare = self.comparing() and self.slides[1] is not None
        panes = (0,) if self.right_detached or not compare else (0,1)
        html = self.results_html(panes)
        problem = self.threshold_problem()
        if problem:
            html += '<p>'+escape(problem)+'</p>'
        self.threshold_status_active = bool(problem)
        self.status.setTextFormat(C.Qt.RichText)
        self.status.setText(html)
        self.status.setToolTip(self.results_tooltip())
        self.controls_updated.emit()

    def window_results(self,panes):
        """Results for the window showing panes, as (text, rich): the table once one of its
        images has a heatmap (with what the thresholds still need under it), else what
        to do next for its own images."""
        problem = self.threshold_problem(panes)
        if any((self.overlay_composite,self.overlay_b)[pane] is not None for pane in panes):
            return self.results_html(panes)+('<p>'+escape(problem)+'</p>' if problem else ''),True
        if problem:
            return problem,False
        slide = self.slides[panes[0]] if len(panes) == 1 else None
        if slide is not None and slide.base is not None and not slide.complete():
            needed = [lower_first(INPUT_NAMES[key]) for key in INPUT_NAMES if slide.input_path(key) is None]
            return 'Load the ' + ' and '.join(needed) + ' for this WSI.',False
        if slide is not None and slide.complete() and slide.distance is None:
            return 'Build the heatmap to see its results.',False
        return self.status.text() if len(panes) != 1 else '',False

    def results_html(self,panes):
        """A table with a column per image in panes: its anomaly percentage and score,
        and non-overlapping patch count. One image has no column headings, as without
        Compare. The WSI names are not repeated here: the tab name shows them."""
        def result(pane,method,text):
            slide = self.slides[pane]
            if slide is None or slide.distances is None:
                return 'N/A'
            lower,upper = (field.value() for field in self.threshold_fields(pane))
            if lower is None or upper is None or upper < lower:
                return '—'
            value = method(lower,upper,slide)
            return text(value) if value is not None else 'N/A'
        def percentage(pane):
            return result(pane,self.anomaly_percentage,lambda value:f'{value:.2f}%')
        def score(pane):
            return result(pane,self.anomaly_score,lambda value:f'{value:.4f}')
        columns = []
        compare = len(panes) == 2
        for pane in panes:
            slide = self.slides[pane]
            ready = self.overlay_composite is not None if pane == 0 else self.overlay_b is not None
            patches = f'{slide.nonoverlapping_patches:,}' if ready and slide is not None else '—'
            blur = self.blur_percentage(slide)
            columns.append((self.pane_label(pane),percentage(pane) if ready else '—',
                            score(pane) if ready else '—',patches,
                            f'{blur:.2f}%' if blur is not None else '—'))
        def row(label,index,weight=400):
            cells = ''.join(f'<td align="right" style="font-weight:{weight}; padding-left:10px">'
                            f'{escape(column[index])}</td>' for column in columns)
            return f'<tr><td style="color:{shade("#64748b")}">{label}</td>{cells}</tr>'
        return ('<table width="100%" cellspacing="0" cellpadding="2">'
                + (row('',0,600) if compare else '')
                + row('Anomaly %',1)
                + row('Anomaly score',2)
                + row('Non-overlapping patches',3)
                # Only with a run's SSIM blur: the share of the tissue shown grey.
                + (row('Blur %',4) if any(self.blur_percentage(self.slides[pane]) is not None for pane in panes)
                   else '')
                + '</table>'
                # Under the right image's results: why Show Difference draws nothing.
                + (self.difference_html() if self.difference_side() in panes else ''))

    def difference_html(self):
        """Why the wanted difference map cannot be made, or nothing (its shares are in
        the Show panel under the switch)."""
        problem = self.difference_problem()
        return '<p>'+escape(problem)+'</p>' if problem else ''

    def update_results_if_ready(self):
        if self.overlay_composite is not None or self.overlay_b is not None:
            self.update_results()

    def refresh_theme(self):
        """Light or dark mode changed (ui_theme.apply_theme): Results is HTML with
        colours of its own, so it is made again."""
        self.update_results_if_ready()

    def rendered(self,result):
        self.busy = False
        self.finish_processing()
        rev,images,difference = result
        if rev != self.revision:
            if self.immediate_preview_pending:
                self.preview()
            else:
                self.timer.start()
            return
        # Everything is kept first, then drawn: either image may show the difference
        # map, which is current only once both heatmaps' keys are.
        self.diff_preview_counts = None
        if difference is not None:
            (self.diff_codes,self.diff_counts,self.cache_key_diff,
             self.overlay_diff,self.diff_layer_choice) = difference
        if 0 in images:
            self.overlay_composite,self.cache_key_a = images[0]
        elif self.overlay_composite is not None:
            self.overlay_composite = None
            self.cache_key_a = None
            self.view.clear_overlay()
        if 1 in images:
            self.overlay_b,self.cache_key_b = images[1]
        elif self.comparing() and self.overlay_b is not None:
            # Its thresholds were cleared or are invalid: hide the outdated heatmap.
            self.overlay_b = None
            self.cache_key_b = None
            self.view_b.clear_overlay()
        self.overlay_revision = rev
        chosen = 1 if self.comparing() and self.active_view is self.view_b else 0
        if chosen in images:
            key = images[chosen][1]
            self.window.last_search_defaults = dict(lower=key[-2],upper=key[-1],opacity=self.opacity_fraction(),
                                                   overlay=self.show_overlay.isChecked())
        for pane in (0,1):
            if pane in images:
                self.show_pane_layer(pane)
        self.composite = self.overlay_composite if self.pane_overlays[0] else self.base
        self.update_results()
        self.update_controls()
        if self.importing and self.import_ready():
            self.finish_import()

    # ----- saving

    @staticmethod
    def visible_region(view):
        """(region, scale): the part of the image to save for what the view shows, as
        (x0, y0, x1, y1) in image pixels, and the zoom; region is None at Fit or whenever
        it would be the whole image.

        The region has the whole slide's proportions, like a full save: the part in view,
        widened in its shorter direction around the same centre (and kept inside the
        slide), so nothing seen is left out."""
        scale = view.transform().m11()
        full = view.item.boundingRect()
        if view.auto_fit or full.isEmpty():
            return None,scale
        rect = view.mapToScene(view.viewport().rect()).boundingRect().intersected(full)
        width,height = round(full.width()),round(full.height())
        x0,y0 = max(0,math.floor(rect.left())),max(0,math.floor(rect.top()))
        x1,y1 = min(width,math.ceil(rect.right())),min(height,math.ceil(rect.bottom()))
        if x1 <= x0 or y1 <= y0:
            return None,scale
        x0,x1,y0,y1 = WsiTab.slide_shaped(x0,x1,y0,y1,width,height)
        if x0 == 0 and y0 == 0 and x1 >= width and y1 >= height:
            return None,scale
        return (x0,y0,x1,y1),scale

    @staticmethod
    def slide_shaped(x0,x1,y0,y1,width,height):
        """The region x0-x1, y0-y1 widened in its shorter direction to the proportions
        of a width x height slide, around the same centre, and moved inside the slide."""
        aspect = width/height
        span_x,span_y = x1-x0,y1-y0
        if span_x/span_y > aspect:
            span_y = min(height,round(span_x/aspect))
        else:
            span_x = min(width,round(span_y*aspect))
        centre_x,centre_y = (x0+x1)/2,(y0+y1)/2
        x0 = min(max(0,round(centre_x-span_x/2)),width-span_x)
        y0 = min(max(0,round(centre_y-span_y/2)),height-span_y)
        return x0,x0+span_x,y0,y0+span_y

    def save_problem(self):
        """Why the picture cannot be saved yet, or None when it can. Every shown image
        must have its current heatmap; an empty left side is left out. Only an image
        still missing its heatmap is asked about (inputs, distance map, thresholds)."""
        left = self.base is not None
        right = self.comparing() and self.right_has_image()
        if not (left or right):
            return 'Load a WSI in this tab first.'
        for field in (self.lower,self.upper,self.lower_b,self.upper_b):
            field.commit()   # typed values count, as when exporting
        current = self.overlay_revision == self.revision
        absent = [pane for pane,shown,layer in ((0,left,self.composite),(1,right,self.overlay_b))
                  if shown and layer is None]
        stale = ((left and self.pane_overlays[0] and not current) or (right and not current)
                 or self.busy or self.timer.isActive())
        if not absent and not stale:
            return None
        for pane in absent:
            slide = self.slides[pane]
            if not slide.complete():
                missing = [INPUT_NAMES[key].lower() for key in INPUT_NAMES if slide.input_path(key) is None]
                return 'Load the '+', '.join(missing)+self.where(pane)+' to save the picture.'
            if slide.distance is None:
                return 'Wait until the distance map'+self.where(pane)+' is built, then save.'
        problem = self.threshold_problem()
        if problem:
            return problem
        if absent and not (self.busy or self.timer.isActive()):
            return 'Build the heatmap first to save the picture.'
        return 'Wait for the heatmap to finish updating, then save.'

    def visualization(self,full=False):
        """What Save and Copy View produce: the picture the tab shows as one RGB image
        (each image under its caption), with names, (lower, upper) settings and whether
        it is zoomed, as {'image','names','settings','zoom','used'}.

        By default the whole picture's longest side stays within VIEW_SIDE_LIMIT, which
        is fast to make, save and paste. full (Save Full-Resolution PNG): each image at
        its analysis resolution, as before."""
        left = self.base is not None
        right = self.comparing() and self.right_has_image()
        shown_panes = ([0] if left else [])+([1] if right else [])
        # Side by side, each image gets its share of the limit.
        limit = None if full else VIEW_SIDE_LIMIT//max(1,len(shown_panes))
        sources = []
        for pane in shown_panes:
            slide = self.slides[pane]
            lower,upper = (field.value() for field in self.threshold_fields(pane))
            layer = (self.overlay_composite,self.overlay_b)[pane] if self.pane_overlays[pane] else None
            region,scale = self.visible_region((self.view,self.view_b)[pane])
            base = slide.base
            if region:
                # Only the part to save is cut out, blended and scaled: zoomed in it is small.
                x0,y0,x1,y1 = region
                base = np.ascontiguousarray(base[y0:y1,x0:x1])
                layer = np.ascontiguousarray(layer[y0:y1,x0:x1]) if layer is not None else None
            if limit:
                base,layer,factor = shrunk(base,layer,limit)
                scale = scale/factor   # screen pixels per pixel of the smaller picture
            # The views draw the heatmap layer over the image; the PNG gets the same
            # picture as one image, each at its own opacity (the right one has its own
            # in the second-monitor window).
            image = blend(base,layer,self.pane_opacity(pane)) if layer is not None else np.ascontiguousarray(base)
            sources.append((slide,lower,upper,image,region,scale))
        # Zoomed in, each image shows the part its view shows, enlarged about as on screen
        # (within the limit); at Fit, the whole slide.
        zoomed = any(region for *_,region,_ in sources)
        side = limit or ZOOM_SIDE_LIMIT
        whole = [((0,0,image.shape[1],image.shape[0]),scale if region else 1.)
                 for _,_,_,image,region,scale in sources]
        if len(sources) == 2 and zoomed:
            # Side by side, zoomed: both images get the same height, so neither has white
            # below it. A side at Fit counts as its whole slide at its own pixels.
            height = matched_height(whole,limit=side)
        else:
            height = None
        panes = [(slide,lower,upper,zoomed_region(image,box,factor,limit=side,height=height) if region or height else image)
                 for (slide,lower,upper,image,region,_),(box,factor) in zip(sources,whole)]
        settings = [(lower,upper) for _,lower,upper,_ in panes]
        names = []
        for slide,*_ in panes:
            if (slide.name() or 'visualization') not in names:
                names.append(slide.name() or 'visualization')
        def caption(pane,slide,lower,upper,image):
            # Line one: the WSI name (or the image's title, then the name in grey).
            # Line two, with the heatmap shown: its results and thresholds.
            title,name = self.pane_titles[pane],slide.name() or 'Visualization'
            items = None
            if self.pane_overlays[pane]:
                score = self.anomaly_score(lower,upper,slide) if slide.distances is not None else None
                percentage = (self.anomaly_percentage(lower,upper,slide)
                              if slide.distances is not None else None)
                items = [('Anomaly score',f'{score:.4f}' if score is not None else 'N/A'),
                         ('Anomaly',f'{percentage:.2f}%' if percentage is not None else 'N/A'),
                         ('LT',f'{lower:g}'),('UT',f'{upper:g}')]
            return (image,title or name,items,name if title else None)
        used = [f'LT {lower:g} · UT {upper:g}' for lower,upper in settings]
        if len(used) == 2:
            used = [f'A: {used[0]}',f'B: {used[1]}']
        return {'image':captioned([caption(pane,*entry) for pane,entry in zip(shown_panes,panes)]),
                'names':names,'settings':settings,'zoom':zoomed,'used':used}

    def save(self,full=False):
        """Save Visualization PNG (Ctrl+S): the picture at screen size, quick to make and
        open. full (Save Full-Resolution PNG, Ctrl+Shift+S): every image at its analysis
        resolution."""
        problem = self.save_problem()
        if problem:
            self.window.copy_notice.hint(problem)
            return
        try:
            picture = self.visualization(full)
        except Exception as exc:
            self.error('Could not save the visualization. ' + plain_message(exc),traceback.format_exc(),SAVE_LOG)
            return
        # Thresholds are recorded in the file name and above each image; the PNG has no metadata.
        zoom = '_zoom' if picture['zoom'] else ''
        suggested = unique_path(Path(last_save_folder())/f'{saved_name(picture["names"],picture["settings"])}{zoom}.png')
        path,_ = W.QFileDialog.getSaveFileName(self,'Save Visualization PNG',str(suggested),'PNG (*.png)',
                                               options=W.QFileDialog.DontConfirmOverwrite)
        if not path:
            return
        try:
            chosen = Path(path).with_suffix('.png')
            # An existing file is never replaced: the new one becomes name_1, name_2, ...
            target = unique_path(chosen)
            save_visualization(str(target),picture['image'])
            remember_save_folder(target.parent)
            used = picture['used']
            SAVE_LOG.info('Saved visualization%s (%s)\n%s',' at full resolution' if full else '',
                          ' | '.join(used),target)
            notice = (('Zoomed region saved' if zoom else 'Visualization saved')
                      + (' at full resolution' if full else '') + ' with ' + ' | '.join(used))
            if target != chosen:
                notice += f' as {target.name}'
            self.window.copy_notice.notify(notice,5000)
        except Exception as exc:
            self.error('Could not save the visualization. ' + plain_message(exc),traceback.format_exc(),SAVE_LOG)

    def copy_view(self,notice=None):
        """The picture Save would write, on the clipboard, ready to paste. notice: the
        popup of the window it was asked from (the second window in Dual)."""
        notice = notice or self.window.copy_notice
        problem = self.save_problem()
        if problem:
            notice.hint(problem)
            return
        try:
            picture = self.visualization()
            image = np.ascontiguousarray(picture['image'])
            height,width = image.shape[:2]
            qimage = G.QImage(image.data,width,height,image.strides[0],G.QImage.Format_RGB888).copy()
            W.QApplication.clipboard().setImage(qimage)
        except Exception as exc:
            self.error('Could not copy the view. ' + plain_message(exc),traceback.format_exc(),SAVE_LOG)
            return
        SAVE_LOG.info('Copied the view to the clipboard (%s)',' | '.join(picture['used']))
        notice.notify(('Zoomed region copied with ' if picture['zoom'] else 'View copied with ')
                      + ' | '.join(picture['used']),4000)

def line_icon(draw):
    """A 16 px grey line icon drawn by draw(painter)."""
    pixmap = G.QPixmap(16,16)
    pixmap.fill(C.Qt.transparent)
    painter = G.QPainter(pixmap)
    painter.setRenderHint(G.QPainter.Antialiasing)
    painter.setPen(G.QPen(G.QColor(shade('#64748b')),1.5,C.Qt.SolidLine,C.Qt.RoundCap,C.Qt.RoundJoin))
    painter.setBrush(C.Qt.NoBrush)
    draw(painter)
    painter.end()
    return G.QIcon(pixmap)


def draw_close(painter):
    painter.drawLine(C.QPointF(3.5,3.5),C.QPointF(12.5,12.5))
    painter.drawLine(C.QPointF(12.5,3.5),C.QPointF(3.5,12.5))


def draw_compare(painter,left,middle):
    """Two side-by-side panels in teal: the tab is in Compare."""
    painter.setPen(G.QPen(G.QColor(shade('#0f7e87')),1.4))
    painter.setBrush(C.Qt.NoBrush)
    for x in (left+.7,left+7.7):
        painter.drawRoundedRect(C.QRectF(x,middle-5,5.6,10),1.4,1.4)


def draw_dual(painter,left,middle):
    """The Dual badge's two monitors on one base, in the Compare icon's place, width,
    teal and pen: the tab's right image is in the second-monitor window."""
    painter.save()
    painter.setPen(G.QPen(G.QColor(shade('#0f7e87')),1.4,C.Qt.SolidLine,C.Qt.RoundCap,C.Qt.RoundJoin))
    painter.setBrush(C.Qt.NoBrush)
    width,height,gap,stand = 6.,5.6,1.6,1.6
    top = middle-(height+stand+.8)/2
    for x in (left+.7,left+.7+width+gap):
        painter.drawRoundedRect(C.QRectF(x,top,width,height),1.,1.)
        painter.drawLine(C.QPointF(x+width/2,top+height),C.QPointF(x+width/2,top+height+stand))
    base = top+height+stand+.8
    painter.drawLine(C.QPointF(left+.7+width/2-1.6,base),C.QPointF(left+.7+width+gap+width/2+1.6,base))
    painter.restore()


def draw_imported(painter,left,middle):
    """An arrow down into a tray, in teal: the tab shows a view opened from a file."""
    painter.save()
    pen = G.QPen(G.QColor(shade('#0f7e87')),1.4,C.Qt.SolidLine,C.Qt.RoundCap,C.Qt.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(C.Qt.NoBrush)
    x = left + 6.5
    painter.drawLine(C.QPointF(x,middle-6),C.QPointF(x,middle+1.5))
    painter.drawPolyline(G.QPolygonF([C.QPointF(x-3,middle-1.5),C.QPointF(x,middle+1.5),C.QPointF(x+3,middle-1.5)]))
    painter.drawPolyline(G.QPolygonF([C.QPointF(left+1,middle+2),C.QPointF(left+1,middle+5.5),
                                      C.QPointF(left+12,middle+5.5),C.QPointF(left+12,middle+2)]))
    painter.restore()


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
        # Paint only the button itself with alpha. A graphics opacity effect
        # caches a rectangular background, which can cover the custom tab title
        # with stale pixels when selection changes during a fade.
        self.fade_opacity = 0.
        self.fade = C.QVariantAnimation(self)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.set_fade_opacity)
        self.fade.finished.connect(self.fade_finished)
        self.hide()

    def set_fade_opacity(self,value):
        self.fade_opacity = float(value)
        self.update()

    def paintEvent(self,event):
        painter = W.QStylePainter(self)
        painter.setOpacity(self.fade_opacity)
        option = W.QStyleOptionToolButton()
        self.initStyleOption(option)
        painter.drawComplexControl(W.QStyle.CC_ToolButton,option)

    def set_shown(self,shown):
        if shown == self.shown:
            return
        self.shown = shown
        self.fade.stop()
        if shown:
            self.show()
        # Start from the current opacity, so reversing midway does not jump.
        self.fade.setStartValue(self.fade_opacity)
        self.fade.setEndValue(1.0 if shown else 0.0)
        self.fade.setDuration(self.FADE_IN_MS if shown else self.FADE_OUT_MS)
        self.fade.start()

    def fade_finished(self):
        if not self.shown:
            self.hide()


def elide_tab_name(metrics,text,width):
    """text shortened to width for a tab. 'left vs right' keeps ' vs ' and shortens each
    name in its own middle (11a639ce…160216 vs 6e3c923e…143918), so a tab never shows the
    start of one WSI joined to the end of the other. A short name stays whole and leaves
    its unused share to the longer one."""
    names = text.split(COMPARE_JOIN)
    if len(names) != 2 or metrics.horizontalAdvance(text) <= width:
        return metrics.elidedText(text,C.Qt.ElideMiddle,max(0,width))
    room = width - metrics.horizontalAdvance(COMPARE_JOIN)
    if room < 2*metrics.horizontalAdvance('…') + 20:
        return metrics.elidedText(text,C.Qt.ElideMiddle,max(0,width))   # too narrow for both
    widths = [metrics.horizontalAdvance(name) for name in names]
    if widths[0] <= room/2:
        shares = [widths[0],room-widths[0]]
    elif widths[1] <= room/2:
        shares = [room-widths[1],widths[1]]
    else:
        shares = [room/2,room/2]
    # A name that fits its share is used as it is: elidedText measures more finely than
    # horizontalAdvance and could cut a name that fits exactly.
    left = names[0] if widths[0] <= shares[0] else metrics.elidedText(names[0],C.Qt.ElideMiddle,int(shares[0]))
    # The right name gets whatever the shortened left one left over, so no room is wasted.
    share = room - metrics.horizontalAdvance(left)
    right = names[1] if widths[1] <= share else metrics.elidedText(names[1],C.Qt.ElideMiddle,int(share))
    return left + COMPARE_JOIN + right


class TabScrollOverlay(W.QWidget):
    """Slide a snapshot of the old tab positions over the newly scrolled strip."""
    def __init__(self,bar):
        super().__init__(bar)
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.setAttribute(C.Qt.WA_OpaquePaintEvent)
        self.snapshot = G.QPixmap()
        self.next_snapshot = G.QPixmap()
        self.offset = 0.
        self.slide = C.QVariantAnimation(self)
        self.slide.setDuration(190)
        self.slide.setEasingCurve(C.QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self.move_snapshot)
        self.slide.finished.connect(self.hide)
        self.hide()

    def move_snapshot(self,value):
        self.offset = float(value)
        self.update()

    def paintEvent(self,event):
        """The old picture moves by offset; the strip it uncovers comes from the new
        picture, moving with it (the new picture ends where the old one would be
        after the whole shift), so the strip scrolls as one piece."""
        painter = G.QPainter(self)
        painter.fillRect(self.rect(),self.parentWidget().palette().color(G.QPalette.Window))
        offset = round(self.offset)
        shift = round(self.slide.endValue() or 0)
        if offset < 0:
            painter.setClipRect(self.width()+offset,0,-offset,self.height())
        elif offset > 0:
            painter.setClipRect(0,0,offset,self.height())
        if offset:
            painter.drawPixmap(offset-shift,0,self.next_snapshot)
        painter.setClipping(False)
        painter.drawPixmap(offset,0,self.snapshot)
        painter.end()


class WsiTabBar(W.QTabBar):
    """WSI tabs: an imported mark, the WSI name with an M badge while an
    imported view has unexported changes, and copy and close buttons.

    A click only switches tabs. The copy button stays on the current loaded tab
    and appears on hovered loaded tabs. The close button stays on the current tab and
    fades in on hovered inactive tabs.
    Right-click offers copying, duplication and closing.
    """
    IMPORT_SPACE = 22    # room for the imported icon before the name
    COMPARE_SPACE = 23   # room for the Compare icon before the name
    MODIFIED_GAP = 6     # between the name and the M badge after it
    BUTTON_GAP = 8       # equal spacing between the M, copy and close slots
    BUTTON_SIZE = 22

    def __init__(self,window):
        super().__init__()
        self.window = window
        self.setMouseTracking(True)
        self.hovered_tab = -1
        self.setContextMenuPolicy(C.Qt.CustomContextMenu)
        self.customContextMenuRequested.connect(self.show_menu)
        self.currentChanged.connect(self.update_buttons)
        self.tabMoved.connect(self.update_buttons)
        self.scroll_overlay = TabScrollOverlay(self)
        self.wheel_remainder = 0.
        self.pending_scroll = 0

    def wheelEvent(self,event):
        """Move the tab strip with a wheel or touchpad; leave selection alone."""
        pixels = event.pixelDelta()
        angles = event.angleDelta()
        amount = pixels.x() if pixels.x() else pixels.y()
        if not amount:
            amount = (angles.x() if angles.x() else angles.y())/3
        if event.inverted():
            amount = -amount
        self.wheel_remainder += amount
        steps = int(abs(self.wheel_remainder)//40)
        if steps:
            direction = -1 if self.wheel_remainder > 0 else 1
            self.wheel_remainder -= direction*-40*steps
            self.pending_scroll += direction*steps
            self.scroll_next()
        event.accept()

    def strip_snapshot(self,width):
        """The strip's first width pixels as they look on screen, background included.
        The tab bar paints only its tabs, so a grab of it alone leaves the gaps
        between tabs and the space around them black; the window draws them.
        (self.window is the app window attribute, so Qt's window() is called directly.)"""
        top = W.QWidget.window(self)
        return top.grab(C.QRect(self.mapTo(top,C.QPoint(0,0)),C.QSize(width,self.height())))

    def scroll_next(self):
        if not self.pending_scroll or self.scroll_overlay.slide.state() == C.QAbstractAnimation.Running:
            return
        direction = 1 if self.pending_scroll > 0 else -1
        self.pending_scroll -= direction
        name = 'ScrollRightButton' if direction > 0 else 'ScrollLeftButton'
        button = self.findChild(W.QToolButton,name)
        if button is None or not button.isVisible() or not button.isEnabled():
            self.pending_scroll = 0
            return
        overlay = self.scroll_overlay
        overlay.hide()
        # Both arrows sit at the right end; the sliding picture stops before them.
        arrows = [found for found in (self.findChild(W.QToolButton,'ScrollLeftButton'),
                                      self.findChild(W.QToolButton,'ScrollRightButton'))
                  if found is not None and found.isVisible()]
        clip_width = min([self.width()]+[arrow.x() for arrow in arrows])
        if clip_width <= 0:
            return
        overlay.snapshot = self.strip_snapshot(clip_width)
        before = self.tabRect(0).x() if self.count() else 0
        button.click()
        after = self.tabRect(0).x() if self.count() else 0
        shift = after-before
        if shift:
            overlay.next_snapshot = self.strip_snapshot(clip_width)
            overlay.setGeometry(0,0,clip_width,self.height())
            overlay.offset = 0.
            overlay.slide.stop()
            overlay.slide.setStartValue(0.)
            overlay.slide.setEndValue(float(shift))
            overlay.slide.finished.connect(self.scroll_next,C.Qt.SingleShotConnection)
            overlay.show()
            overlay.raise_()
            overlay.slide.start()
        else:
            self.scroll_next()

    def add_buttons(self,index,tab):
        """Copy and close buttons on the right of a tab; every tab reserves the same space."""
        slot = W.QWidget(self)
        slot.setFixedSize(66,22)
        layout = W.QHBoxLayout(slot)
        layout.setContentsMargins(0,0,14,0)
        layout.setSpacing(self.BUTTON_GAP)
        copy = self.tab_button(slot,'tabCopy','Copy WSI name',line_icon(draw_copy),FadingButton)
        copy.clicked.connect(lambda checked=False,t=tab:self.window.copy_tab_name(self.window.tabs.indexOf(t)))
        close = self.tab_button(slot,'tabClose','Close tab',line_icon(draw_close),FadingButton)
        close.clicked.connect(lambda checked=False,t=tab:self.window.close_tab(self.window.tabs.indexOf(t)))
        layout.addWidget(copy)
        layout.addWidget(close)
        self.setTabButton(index,W.QTabBar.RightSide,slot)
        self.update_buttons()

    def tabLayoutChange(self):
        super().tabLayoutChange()
        window = getattr(self,'window',None)
        if window is not None and hasattr(window,'position_new_tab_button'):
            C.QTimer.singleShot(0,window,window.position_new_tab_button)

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
            slot.findChild(W.QToolButton,'tabCopy').set_shown(
                (index == self.currentIndex() or index == self.hovered_tab) and tab.wsi_name() is not None)
            slot.findChild(W.QToolButton,'tabClose').set_shown(
                index == self.currentIndex() or index == self.hovered_tab)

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
            ('Copy WSI Name',lambda:self.window.copy_tab_name(index()),tab.wsi_name() is not None),
            ('Copy File Paths',lambda:self.window.copy_tab_paths(index()),bool(tab.input_lines())),
            None,
            ('Duplicate Tab',lambda:self.window.duplicate_tab(index()),
             not tab.busy and not tab.importing and not tab.sidebar_transition),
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

    def comparing(self,index):
        tab = self.window.tabs.widget(index)
        return tab is not None and tab.comparing()

    def dual(self,index):
        """Comparing with the right image in the second-monitor window."""
        tab = self.window.tabs.widget(index)
        return tab is not None and tab.comparing() and tab.right_detached

    def imported(self,index):
        tab = self.window.tabs.widget(index)
        return tab is not None and bool(tab.imported)

    def modified(self,index):
        tab = self.window.tabs.widget(index)
        return tab is not None and tab.import_changed

    def badge_space(self,index):
        """Room after the name for the M badge. Imported views always keep it, so the
        tab neither widens nor shortens its name when the M appears; other tabs never
        show the M and need none."""
        tab = self.window.tabs.widget(index)
        if tab is None or tab.import_baseline is None:
            return 0
        return self.MODIFIED_GAP + max(self.BUTTON_SIZE,round(self.badge_size().width()))

    def name_middle(self,text_rect):
        """The height of the middle of the name's capital letters, which the eye reads
        as the middle of the line (the font box also holds room below the line)."""
        metrics = G.QFontMetricsF(self.font())
        baseline = text_rect.top() + (text_rect.height()-metrics.height())/2 + metrics.ascent()
        return baseline - metrics.capHeight()/2

    def badge_font(self):
        """A slightly smaller, semi-bold font for the M badge."""
        font = G.QFont(self.font())
        if font.pointSizeF() > 0:
            font.setPointSizeF(max(7.,font.pointSizeF()-1.5))
        elif font.pixelSize() > 0:
            font.setPixelSize(max(9,font.pixelSize()-2))
        font.setWeight(G.QFont.DemiBold)
        return font

    def badge_size(self):
        metrics = G.QFontMetricsF(self.badge_font())
        return C.QSizeF(round(metrics.horizontalAdvance('M'))+10,round(metrics.capHeight())+8)

    def draw_modified(self,painter,left,middle):
        """An amber M badge: the imported view has changes that were not exported."""
        size = self.badge_size()
        rect = C.QRectF(left,middle-size.height()/2,size.width(),size.height())
        painter.save()
        painter.setPen(G.QPen(G.QColor(shade('#f2d78a')),1))
        painter.setBrush(G.QColor(shade('#fdf4dc')))
        painter.drawRoundedRect(rect.adjusted(.5,.5,-.5,-.5),4,4)
        font = self.badge_font()
        metrics = G.QFontMetricsF(font)
        painter.setFont(font)
        painter.setPen(G.QColor(shade('#9a6700')))
        # Centre the letter itself on the badge, not its font box.
        painter.drawText(C.QPointF(rect.center().x()-metrics.horizontalAdvance('M')/2,
                                   middle+metrics.capHeight()/2),'M')
        painter.restore()

    def tabSizeHint(self,index):
        size = super().tabSizeHint(index)
        size.setWidth(size.width()+(self.IMPORT_SPACE if self.imported(index) else 0)
                      +(self.COMPARE_SPACE if self.comparing(index) else 0)
                      +self.badge_space(index))
        return size

    def minimumTabSizeHint(self,index):
        """Tabs never shrink to fit the strip (which shortened every name to "Ne…SI");
        when they do not fit, the strip scrolls instead (wheel, touchpad or arrows)."""
        return self.tabSizeHint(index)

    def tab_text_rect(self,index):
        """A stable title area that never extends beneath either tab button."""
        rect = self.tabRect(index).adjusted(14,0,-14,0)
        slot = self.tabButton(index,W.QTabBar.RightSide)
        if slot is not None:
            # The slot already includes the trailing margin. Subtracting its
            # width from another padded edge counted that space twice.
            left = slot.geometry().left()
            if self.tabRect(index).left() < left <= self.tabRect(index).right():
                rect.setRight(left-self.BUTTON_GAP-1)
            else:
                rect.setRight(rect.right()-slot.width())
        return rect

    def modified_badge_rect(self,index):
        """Anchor M beside the buttons, independent of the shortened name length."""
        area = self.tab_text_rect(index)
        size = self.badge_size()
        # Centre M in a slot the same width as the copy and close buttons.
        # The badge artwork itself keeps its existing size and appearance.
        center = area.right()+1-self.BUTTON_SIZE/2
        return C.QRectF(center-size.width()/2,
                        self.name_middle(area)-size.height()/2,size.width(),size.height())

    def paintEvent(self,event):
        painter = W.QStylePainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        for index in range(self.count()):
            option = W.QStyleOptionTab()
            self.initStyleOption(option,index)
            painter.drawControl(W.QStyle.CE_TabBarTabShape,option)
            painter.save()
            painter.setClipRect(self.tabRect(index),C.Qt.IntersectClip)
            # Keep names left-aligned independently of their length or selection.
            text_rect = self.tab_text_rect(index)
            if self.imported(index):
                # The arrow's drawn bounds are -6 .. +5.5 around its origin.
                draw_imported(painter,text_rect.left(),self.name_middle(text_rect)+.25)
                text_rect.setLeft(text_rect.left()+self.IMPORT_SPACE)
            if self.comparing(index):
                # Dual instead of Compare while the right image is in the second window.
                draw = draw_dual if self.dual(index) else draw_compare
                draw(painter,text_rect.left(),text_rect.center().y()+1)
                text_rect.setLeft(text_rect.left()+self.COMPARE_SPACE)
            # Keep the same reserved badge area whether M is visible or not.
            # Align its right edge with the button gap instead of leaving the
            # unused remainder of an elided name between M and the copy button.
            badge_rect = self.modified_badge_rect(index)
            if self.modified(index):
                self.draw_modified(painter,badge_rect.left(),badge_rect.center().y())
            text_rect.setRight(text_rect.right()-self.badge_space(index))
            text = elide_tab_name(self.fontMetrics(),self.tabText(index),
                                  max(0,text_rect.width()))
            color = G.QColor(shade('#1d2939' if index == self.currentIndex() else '#64748b'))
            painter.setClipRect(text_rect,C.Qt.IntersectClip)
            painter.setPen(color)
            painter.drawText(text_rect,C.Qt.AlignLeft | C.Qt.AlignVCenter,text)
            painter.restore()
        painter.end()
