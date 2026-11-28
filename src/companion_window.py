"""The second-monitor window: a compare tab's right image in a window of its own.

With two monitors, the current compare tab's right image (its header, title row
and view) moves here and the left image keeps the main window; with one monitor
nothing changes. The image stays part of its tab (WsiTab.detach_right and
attach_right), so linking, thresholds, Results and exports work as before.

It is a window of its own (its own taskbar button, Alt+Tab and Snap), not one owned
by the main window. The window is built like the main one: its painted title bar, the same header
(app name, collection, Menu and Help with the same actions), a strip as tall as
the tab bar naming the tab, and the tab's own layout of image area and sidebar.
Both images therefore get the same space. Its sidebar (CompanionSidebar) holds the
right image's thresholds, moved from the main sidebar while the image is here, and
copies of the shared controls kept in step with the tab.
"""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade

from collection_controls import CollectionLabel
from collection_controls import CollectionControls
from analysis_settings import MASK_MAGNIFICATION
from native_controls import (CopyNotice, DropdownToolButton, MagnificationBar, MonitorsButton, MoonToggle, OpacitySlider,
                             PercentField, SidebarCard, SidebarDrawer, ToggleSwitch, crossfade)
from title_bar import PaintedTitleBar
from slide_view import NOTICE_SHADE, paint_notice_card
from workspace_loading import WorkspaceLoading
from wsi_tab import WsiTabBar, draw_dual, draw_imported, elide_tab_name


def second_screen(window):
    """A screen other than window's, or None with one screen (or mirrored monitors,
    which show one desktop and count as one screen)."""
    current = window.screen()
    others = [screen for screen in G.QGuiApplication.screens() if screen is not current]
    return others[0] if others else None


def find_slot(layout,widget):
    """(layout, index, stretch) of widget inside layout or its nested layouts, or None."""
    for index in range(layout.count()):
        item = layout.itemAt(index)
        if item.widget() is widget:
            stretch = layout.stretch(index) if isinstance(layout,W.QBoxLayout) else 0
            return layout,index,stretch
        if item.layout() is not None:
            found = find_slot(item.layout(),widget)
            if found:
                return found
    return None


class CompanionSidebar(W.QWidget):
    """The companion window's sidebar for one tab. The right thresholds are moved in
    (and put back by restore()); every other control is a copy that sends the user's
    changes to the tab and follows the tab whenever it updates (refresh), so the two
    windows never disagree and never set each other off."""

    def __init__(self,tab,library,width):
        super().__init__()
        self.tab = tab
        self.connections = []
        self.moved = []
        self.setObjectName('sidebarContent')
        self.panel_layout = W.QVBoxLayout(self)
        self.panel_layout.setSizeConstraint(W.QLayout.SetMinimumSize)
        self.panel_layout.setContentsMargins(14,4,14,4)
        self.panel_layout.setSpacing(18)
        card = SidebarCard(self)
        card.setFixedWidth(width)
        self.drawer = SidebarDrawer(card)
        self.follow_sidebar(tab)

        form = self.section('Slide Collection','Shared Across Tabs')
        form.setSpacing(2)   # the run folder box close under the title, as in the main sidebar
        self.library_controls = CollectionControls(library)   # as the tab's (WsiTab.library_controls)
        self.library_controls.selection_finished.connect(tab.restore_library_focus,C.Qt.QueuedConnection)
        self.library_controls.stale_view = tab.stale_collection_text
        self.library_controls.update_view = tab.update_from_collection
        form.addWidget(self.library_controls)

        # The same order as the main sidebar: View, then Heatmap, then Results.
        form = self.section('View')
        # Compare with room for the Dual badge at the end of its row, as in the main
        # sidebar, so the rows below line up with the main window's.
        compare_row = W.QHBoxLayout()
        compare_row.setContentsMargins(0,0,0,0)
        self.compare = self.copy_toggle(compare_row,tab.compare)
        self.compare.setToolTip('Turn Compare off in the main window')
        compare_row.addStretch()
        # Only its space: never shown, so the row is as tall as the main one.
        self.dual = MonitorsButton()
        policy = self.dual.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        self.dual.setSizePolicy(policy)
        self.dual.hide()
        compare_row.addWidget(self.dual,0,C.Qt.AlignVCenter)
        form.addLayout(compare_row)
        # Kept, not shown, as in the main sidebar: the eye in the right image's title row
        # shows and hides its overlay.
        self.overlay = ToggleSwitch(tab.show_overlay.text())
        self.overlay.setToolTip('Show or hide the overlay of the right image')
        self.overlay.toggled.connect(self.set_overlay)
        self.overlay.hide()
        form.addWidget(self.overlay)
        # Compare's options in a card, as in the main sidebar (WsiTab.add_view_section).
        self.compare_options = W.QFrame()
        self.compare_options.setObjectName('compareOptions')
        options = W.QVBoxLayout(self.compare_options)
        options.setContentsMargins(10,8,10,10)
        options.setSpacing(8)
        self.link = self.copy_toggle(options,tab.link_views)
        self.difference = self.copy_toggle(options,tab.difference)   # drawn on this window's image
        self.difference_picker = tab.new_difference_picker(lambda:tab.view_b.setFocus(C.Qt.OtherFocusReason))
        self.difference_picker.hide()
        options.addWidget(self.difference_picker)
        form.addWidget(self.compare_options)
        # The right image's zoom, as the main sidebar's (MagnificationBar).
        self.zoom = MagnificationBar()
        self.zoom.chosen.connect(self.zoom_right)
        self.zoom.fit_chosen.connect(self.fit_right)
        self.fit = self.zoom.fit_button
        self.fit.setToolTip(tab.fit_button.toolTip())
        form.addWidget(self.zoom)

        form = self.section('Heatmap')
        # The right image's run settings and thresholds: the tab's own rows, moved here and back. Every
        # place is noted before anything moves: taking one widget out shifts the ones
        # after it, so places noted while moving would put them back out of order.
        self.homes = {}
        for widget in (tab.setting_b_label,tab.magnification_b.title_label,tab.magnification_b,
                       tab.stride_b.title_label,tab.stride_b,tab.lower_b.title_label,tab.lower_b,
                       tab.upper_b.title_label,tab.upper_b,tab.threshold_slider_b):
            home = widget.parentWidget().layout() if widget.parentWidget() is not None else None
            slot = find_slot(home,widget) if home is not None else None
            if slot is not None:
                self.homes[widget] = slot
        self.move_in(form,[tab.setting_b_label])
        # Its 8 px top gap parts it from the left thresholds above it in the main
        # sidebar. Here it is the first row under HEATMAP, as LEFT is there: no gap.
        self.label_margins = tab.setting_b_label.contentsMargins()
        tab.setting_b_label.setContentsMargins(0,0,0,0)
        for field in (tab.magnification_b,tab.stride_b,tab.lower_b,tab.upper_b):
            row = W.QHBoxLayout()
            form.addLayout(row)
            self.move_in(row,[field.title_label,field],stretches=[1,0])
        self.move_in(form,[tab.threshold_slider_b])
        self.same = self.copy_toggle(form,tab.same_thresholds)
        row = W.QHBoxLayout()
        row.addWidget(W.QLabel(tab.opacity.title_label.text()),1)
        self.opacity = PercentField()
        self.opacity.setDecimals(0)
        self.opacity.setRange(0,100)
        self.opacity.setSingleStep(1)
        self.opacity.allow_wheel_changes = False
        self.opacity.setKeyboardTracking(False)
        self.opacity.setFixedWidth(tab.opacity.width())
        self.opacity.setAlignment(C.Qt.AlignRight)
        self.opacity.setAccessibleName('Overlay opacity percentage')
        self.opacity.focus_after_enter = tab.view_b
        # The right image's own opacity: the main window's sets the left one only.
        self.opacity.valueChanged.connect(tab.set_right_opacity)
        row.addWidget(self.opacity)
        form.addLayout(row)
        self.opacity_slider = OpacitySlider()
        self.opacity_slider.setAccessibleName('Overlay opacity')
        self.opacity_slider.valueChanged.connect(tab.set_right_opacity)
        form.addWidget(self.opacity_slider)
        form.addSpacing(2)
        self.build = W.QPushButton(tab.build_button.text())
        self.build.setObjectName('primary')
        self.build.setMinimumHeight(24)
        self.build.clicked.connect(lambda:tab.build_pane(1))   # the right image only
        form.addWidget(self.build)

        form = self.section('Results')
        self.status = W.QLabel()
        self.status.setObjectName('status')
        self.status.setWordWrap(True)
        self.status.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        form.addWidget(self.status)

        self.panel_layout.addStretch()

        for signal,slot in ((tab.controls_updated,self.refresh),
                            (tab.opacity.valueChanged,self.refresh),
                            (tab.view_b.zoom_changed,self.refresh)):
            signal.connect(slot)
            self.connections.append((signal,slot))
        self.refresh()

    # ----- building

    def follow_sidebar(self,tab):
        """Open and closed together with the main window's sidebar, so both images
        keep the same space: start as it is, then closing or opening either closes or
        opens the other."""
        main = tab.sidebar_drawer
        drawer = self.drawer
        if not main.expanded:
            drawer.expanded = False
            drawer.setFixedWidth(drawer.HANDLE_WIDTH)
            drawer.content.hide()
            drawer.update_handle()
        def follow_main():
            if drawer.expanded != main.expanded:
                drawer.toggle()
        def follow_here():
            if main.expanded != drawer.expanded:
                main.toggle()
        main.transition_started.connect(follow_main)
        self.connections.append((main.transition_started,follow_main))
        drawer.transition_started.connect(follow_here)
        # The right image keeps its centre (or its Fit) while this sidebar slides.
        drawer.transition_started.connect(tab.begin_sidebar_transition)
        drawer.transition_finished.connect(tab.finish_sidebar_transition)
        drawer.handle.clicked.connect(lambda:tab.view_b.setFocus(C.Qt.OtherFocusReason))

    def section(self,title,scope=None):
        """A titled group, as the main sidebar's (WsiTab.section)."""
        group = W.QFrame()
        group.setObjectName('section')
        form = W.QVBoxLayout(group)
        form.setContentsMargins(0,0,0,0)
        form.setSpacing(6)
        heading = W.QLabel(title.upper() + (f' ({scope})' if scope else ''))
        heading.setObjectName('sectionTitle')
        if scope:
            # Only the long scoped title wraps, as in the main sidebar (WsiTab.section).
            heading.setWordWrap(True)
            heading.setMinimumWidth(0)
            heading.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        form.addWidget(heading)
        self.panel_layout.addWidget(group)
        return form

    def move_in(self,layout,widgets,stretches=None):
        """Move the tab's widgets into layout; restore() puts them back in the places
        noted beforehand (self.homes)."""
        for widget,stretch in zip(widgets,stretches or [0]*len(widgets)):
            slot = self.homes.get(widget)
            if slot is None:
                continue
            self.moved.append((widget,*slot))
            slot[0].removeWidget(widget)
            layout.addWidget(widget,stretch)

    def copy_toggle(self,form,source):
        """A switch that sets source and follows it (see refresh)."""
        copy = ToggleSwitch(source.text())
        copy.setToolTip(source.toolTip())
        copy.toggled.connect(lambda checked:source.setChecked(checked) if source.isChecked() != checked else None)
        form.addWidget(copy)
        copy.source = source
        # Follow the source switch itself too: not every switch updates the whole tab.
        self.connections.append((source.toggled,self.refresh))
        source.toggled.connect(self.refresh)
        return copy

    # ----- the user's changes, sent to the tab

    def set_overlay(self,checked):
        """Show Overlay here always means the right image."""
        tab = self.tab
        tab.set_active_view(tab.view_b)
        if tab.show_overlay.isChecked() != checked:
            tab.show_overlay.setChecked(checked)

    def zoom_right(self,magnification):
        tab = self.tab
        tab.set_active_view(tab.view_b)
        tab.zoom_views(magnification)

    def fit_right(self):
        self.tab.set_active_view(self.tab.view_b)
        self.tab.fit_views()

    # ----- following the tab

    def refresh(self,*_):
        """Show the tab's current settings, without sending anything back."""
        tab = self.tab
        controls = (self.same,self.compare,self.link,self.difference,self.overlay,self.opacity,self.opacity_slider)
        blockers = [C.QSignalBlocker(control) for control in controls]
        try:
            for copy in (self.same,self.compare,self.link,self.difference):
                copy.setChecked(copy.source.isChecked())
                copy.setVisible(not copy.source.isHidden())
                copy.setEnabled(copy.source.isEnabled())
            # Its tooltip says what it needs while it cannot be used.
            self.difference.setToolTip(tab.difference.toolTip())
            self.compare_options.setVisible(not tab.compare_options.isHidden())
            tab.sync_difference_picker(self.difference_picker)
            # Compare is always on for a tab shown here; it is turned off in the main
            # window (which would also take the image out of this one).
            self.compare.setEnabled(False)
            self.overlay.setChecked(tab.pane_overlays[1])
            self.overlay.setEnabled(tab.overlay_b is not None)
            right = tab.pane_opacity(1)*100
            if not self.opacity.hasFocus():
                self.opacity.setValue(right)
            self.opacity_slider.setValue(round(right))
            for control in (self.opacity,self.opacity_slider):
                control.setEnabled(tab.opacity.isEnabled())
            self.build.setVisible(not tab.build_button.isHidden())
            self.build.setEnabled(tab.build_enabled((1,)))   # its own image's state
            # The right image's own results, in the main window's form: what to do next until
            # it has a heatmap, then its table (the main window shows only the left's).
            text,rich = tab.window_results((1,))
            self.status.setTextFormat(C.Qt.RichText if rich else C.Qt.PlainText)
            self.status.setText(text)
            self.status.setToolTip(tab.status.toolTip())
            view = tab.view_b
            self.zoom.show_zoom(view.transform().m11()*MASK_MAGNIFICATION,view.zoom_enabled,not view.zoomed_in())
            # Fit as in the main window: off while the right image is already at Fit.
            needed = tab.fit_needed(tab.view_b)
            if needed != self.fit.isEnabled():
                crossfade(self.fit)
                self.fit.setEnabled(needed)
            self.fit.setToolTip('Already fitted (F)' if tab.view_b.zoom_enabled and not needed
                                else tab.fit_tooltip())
        finally:
            del blockers

    def restore(self):
        """Put the moved rows back in the main sidebar, where they came from, and stop
        following the tab."""
        for signal,slot in self.connections:
            try:
                signal.disconnect(slot)
            except (RuntimeError,TypeError):
                pass
        self.connections = []
        # Each layout gets its widgets back from its first place to its last, so every
        # earlier one is already there when the next goes in at its own place.
        for widget,layout,index,stretch in sorted(self.moved,key=lambda item:(id(item[1]),item[2])):
            layout.insertWidget(index,widget,stretch)
        self.moved = []
        self.tab.setting_b_label.setContentsMargins(self.label_margins)


class CompanionTab(W.QTabBar):
    """The Dual tabs, in the main window's order, each drawn exactly as the main window
    draws it: the same size, outline, font, icons and shortened name (the Dual icon
    before it), without the copy and close buttons. The tab whose right image is
    shown is the selected one. A click picks that tab in the main window too."""
    chosen = C.Signal(object)   # the WsiTab clicked

    def __init__(self):
        super().__init__()
        self.setDocumentMode(True)
        self.setDrawBase(False)
        self.setExpanding(False)
        self.setUsesScrollButtons(True)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.main_bar = None   # the main window's tab bar
        self.sources = []      # the WsiTab each tab copies

    def set_tabs(self,main_bar,tabs,current):
        """Copy tabs (in the main window's order); current is the selected one."""
        blocker = C.QSignalBlocker(self)
        self.main_bar = main_bar
        self.sources = list(tabs)
        tabs_widget = main_bar.window.tabs
        while self.count() > len(self.sources):
            self.removeTab(self.count()-1)
        while self.count() < len(self.sources):
            self.addTab('')
        for index,tab in enumerate(self.sources):
            found = tabs_widget.indexOf(tab)
            # Set twice so the tab is measured again even with the same name: the main
            # tab's size can change without its name (its buttons, its M badge).
            self.setTabText(index,'')
            self.setTabText(index,tabs_widget.tabText(found))
            self.setTabToolTip(index,tabs_widget.tabToolTip(found))
        if current in self.sources:
            self.setCurrentIndex(self.sources.index(current))
        del blocker
        self.update()

    def source_index(self,index):
        """The main tab bar's index of the tab copied at index, or -1."""
        if self.main_bar is None or not 0 <= index < len(self.sources):
            return -1
        return self.main_bar.window.tabs.indexOf(self.sources[index])

    def tabSizeHint(self,index):
        # Exactly the main tab's size: its name, icons and the room of its buttons.
        found = self.source_index(index)
        return self.main_bar.tabSizeHint(found) if found >= 0 else super().tabSizeHint(index)

    def minimumTabSizeHint(self,index):
        return self.tabSizeHint(index)

    def mousePressEvent(self,event):
        # Only picks the tab (in the main window, which this window then follows); the
        # tabs cannot be dragged here.
        index = self.tabAt(event.position().toPoint())
        if event.button() == C.Qt.LeftButton and 0 <= index < len(self.sources):
            self.chosen.emit(self.sources[index])
        event.accept()

    def mouseMoveEvent(self,event):
        event.accept()

    def mouseReleaseEvent(self,event):
        event.accept()

    def paintEvent(self,event):
        painter = W.QStylePainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        for index in range(self.count()):
            self.paint_tab(painter,index)
        painter.end()

    def paint_tab(self,painter,index):
        option = W.QStyleOptionTab()
        self.initStyleOption(option,index)
        painter.drawControl(W.QStyle.CE_TabBarTabShape,option)
        painter.save()
        rect = self.tabRect(index)
        painter.setClipRect(rect,C.Qt.IntersectClip)
        # The name where the main tab has it: the same insets (its buttons' room
        # included, left empty here), icons and M badge, so it is cut off the same way.
        found = self.source_index(index)
        bar = self.main_bar if found >= 0 else None
        if bar is not None:
            main_rect,main_text = bar.tabRect(found),bar.tab_text_rect(found)
            text_rect = C.QRect(rect.left()+main_text.left()-main_rect.left(),rect.top(),
                                main_text.width(),rect.height())
        else:
            text_rect = rect.adjusted(14,0,-14,0)
        if bar is not None and bar.imported(found):
            draw_imported(painter,text_rect.left(),bar.name_middle(text_rect)+.25)
            text_rect.setLeft(text_rect.left()+WsiTabBar.IMPORT_SPACE)
        draw_dual(painter,text_rect.left(),text_rect.center().y()+1)
        text_rect.setLeft(text_rect.left()+WsiTabBar.COMPARE_SPACE)
        if bar is not None:
            if bar.modified(found):
                badge = bar.modified_badge_rect(found).translated(rect.left()-main_rect.left(),
                                                                  rect.top()-main_rect.top())
                bar.draw_modified(painter,badge.left(),badge.center().y())
            text_rect.setRight(text_rect.right()-bar.badge_space(found))
        painter.setClipRect(text_rect,C.Qt.IntersectClip)
        # As the main tab bar: the selected tab's name dark, the others grey.
        painter.setPen(G.QColor(shade('#1d2939' if index == self.currentIndex() else '#64748b')))
        painter.drawText(text_rect,C.Qt.AlignLeft | C.Qt.AlignVCenter,
                         elide_tab_name(self.fontMetrics(),self.tabText(index),max(0,text_rect.width())))
        painter.restore()


class CompanionStrip(W.QWidget):
    """Where the main window has its tab bar: copies of the Dual tabs, at the same
    place and in a row of the same height, so both images start level."""
    def __init__(self):
        super().__init__()
        self.setObjectName('companionStrip')
        self.row = W.QHBoxLayout(self)
        self.row.setContentsMargins(0,0,0,0)
        self.tab = CompanionTab()
        self.row.addWidget(self.tab,1,C.Qt.AlignLeft | C.Qt.AlignTop)
        self.tab.hide()

    def set_tabs(self,main_bar,tabs,current):
        """Show copies of tabs (the Dual tabs, in order) with current selected."""
        self.tab.set_tabs(main_bar,tabs,current)
        self.tab.setVisible(bool(tabs))

    def text(self):
        """The selected tab's name, or '' without tabs."""
        return self.tab.tabText(self.tab.currentIndex()) if not self.tab.isHidden() and self.tab.count() else ''

    def match(self,tabs):
        """The main window's tab row: as tall (with its + button), its tab at the same place."""
        bar = tabs.tabBar()
        page = tabs.currentWidget()
        # Where the tab page starts within the tab widget: the whole tab row, + button
        # included (the page's own geometry is relative to the page area, so 0).
        row = page.mapTo(tabs,C.QPoint(0,0)).y() if page is not None else bar.height()
        self.setFixedHeight(max(28,row,bar.geometry().bottom()+1))
        self.row.setContentsMargins(bar.geometry().left(),bar.geometry().top(),0,0)


class NoticePage(W.QFrame):
    """The image area with a notice card, drawn as the image views draw theirs."""
    def __init__(self):
        super().__init__()
        self.setObjectName('imageWorkspace')
        self.title = self.text = ''

    def set_notice(self,title,text):
        self.title,self.text = title,text
        self.update()

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.title:
            painter = G.QPainter(self)
            painter.setRenderHint(G.QPainter.Antialiasing)
            paint_notice_card(painter,self.rect(),self.title,self.text)
            painter.end()


class PageVeil(W.QWidget):
    """Over a Dual tab's image area while the main window shows a tab without Dual:
    the image faded under the notice card of the image views, both fading in and out
    on the same timings as those cards. It takes the clicks, so the faded image
    cannot be zoomed or panned meanwhile."""
    SHADE = NOTICE_SHADE                # the image views' card shade: the tissue stays clear
    # The image area's own colour (#e2e8f0, the workspace's), over an empty side.
    SOLID = property(lambda self:G.QColor(shade('#e2e8f0','canvas')))

    def __init__(self,frame,solid=None):
        super().__init__(frame)
        self.frame = frame
        # solid(): no image to show faded (an empty right side with its own card), so
        # the veil hides everything under its card.
        self.solid = solid or (lambda:False)
        frame.installEventFilter(self)
        self.notice = None       # (title, text) while shown
        self.painted = None      # what is drawn, kept while fading out
        self.alpha = 0.
        self.animation = C.QVariantAnimation(self)
        self.animation.valueChanged.connect(self.set_alpha)
        self.animation.finished.connect(self.finish)
        self.hide()

    def eventFilter(self,watched,event):
        if watched is self.frame and event.type() == C.QEvent.Resize:
            self.setGeometry(self.frame.rect())
        return False

    def set_notice(self,notice):
        """Show notice (title, text) over the image, or fade out with None."""
        if notice == self.notice:
            return
        appearing = self.notice is None
        self.notice = notice
        if notice is not None:
            self.painted = notice
            self.setGeometry(self.frame.rect())
            self.show()
            self.raise_()
            if not appearing:
                self.update()   # another card's text: no new fade
                return
        self.animation.stop()
        target = 1. if notice is not None else 0.
        if not self.frame.isVisible():
            self.set_alpha(target)
            self.finish()
            return
        self.animation.setDuration(WorkspaceLoading.FADE_IN_MS if notice is not None
                                   else WorkspaceLoading.FADE_OUT_MS)
        self.animation.setStartValue(self.alpha)
        self.animation.setEndValue(target)
        self.animation.start()

    def set_alpha(self,value):
        self.alpha = float(value)
        self.update()

    def finish(self):
        if self.notice is None:
            self.painted = None
            self.hide()

    def paintEvent(self,event):
        if self.painted is None:
            return
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setOpacity(self.alpha)
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(self.SOLID if self.solid() else self.SHADE)
        painter.drawRoundedRect(C.QRectF(self.rect()).adjusted(.5,.5,-.5,-.5),12,12)   # the frame's corners
        paint_notice_card(painter,self.rect(),*self.painted)
        painter.end()

    def mousePressEvent(self,event):
        event.accept()

    def mouseReleaseEvent(self,event):
        event.accept()

    def mouseDoubleClickEvent(self,event):
        event.accept()

    def mouseMoveEvent(self,event):
        event.accept()

    def wheelEvent(self,event):
        event.accept()


class CompanionPage(W.QWidget):
    """One Dual tab's page: its right image and its sidebar, laid out exactly as the
    tab's own image area and sidebar in the main window. The page keeps them while
    another tab is shown, so each Dual tab's right image stays here until Dual is
    turned off for it."""
    def __init__(self,tab,library,width):
        super().__init__()
        self.tab = tab
        layout = W.QHBoxLayout(self)
        layout.setContentsMargins(0,4,0,0)   # as WsiTab's layout
        layout.setSpacing(4)
        frame = W.QFrame()
        frame.setObjectName('imageWorkspace')
        self.holder = W.QHBoxLayout(frame)
        self.holder.setContentsMargins(6,6,6,6)
        layout.addWidget(frame,1)
        tab.detach_right(self.holder)
        self.sidebar = CompanionSidebar(tab,library,width)
        layout.addWidget(self.sidebar.drawer)
        # Solid over an empty right side: its Add a WSI card is not an image to fade.
        self.veil = PageVeil(frame,lambda:tab.pane_stacks[1].currentIndex() == 0)
        self.active = True

    def set_active(self,active,notice=None):
        """Active: the tab's right image and controls, as usual. Inactive (the main
        window shows a tab without Dual): the image fades under notice, and the
        sidebar's controls fade to disabled, as the Dual badge does (MonitorsButton.FADE_MS)."""
        if active != self.active:
            self.active = active
            crossfade(self.sidebar.drawer.content,MonitorsButton.FADE_MS)
            self.sidebar.setEnabled(active)
            # Only the veil's card is read meanwhile: the image's own card (such as
            # No Thresholds Entered) fades out under it, and back with the image.
            self.tab.view_b.mute_notice(not active)
        self.veil.set_notice(None if active else notice)

    def release(self):
        """Give the right image and the moved rows back to the tab."""
        sidebar = self.sidebar
        sidebar.restore()
        self.layout().removeWidget(sidebar.drawer)
        sidebar.drawer.hide()
        sidebar.drawer.deleteLater()
        self.tab.view_b.mute_notice(False)   # back in the main window, its card shows again
        self.tab.attach_right()


class CompanionWindow(PaintedTitleBar,W.QMainWindow):
    """The window of the Dual tabs' right images; closing it turns Dual off for all
    of them (see closed)."""
    closed = C.Signal()

    def __init__(self,main,title,sidebar_width):
        # An independent window, not one owned by the main window: Windows keeps an
        # owned window above its owner, leaves it out of the taskbar, Alt+Tab and Snap,
        # and minimizes it to a small bar. It takes the main window's style and
        # shortcuts, and goes when the main window goes.
        super().__init__(None,C.Qt.Window)
        self.setProperty('themedStyle',True)   # ui_theme.apply_theme restyles it with the main one
        self.setStyleSheet(main.styleSheet())
        main.destroyed.connect(self.deleteLater)
        self.main = main
        self.sidebar_width = sidebar_width
        self.pages = {}   # WsiTab: CompanionPage, one for each Dual tab
        self.setObjectName('companionWindow')
        self.setWindowTitle(title)
        self.setWindowIcon(main.windowIcon())
        self.addActions(main.actions())   # the menu shortcuts (Ctrl+S, Ctrl+E, ...)
        main.add_shortcuts(self)          # and the others (Ctrl+B, Ctrl+W, H, C, F, ...)
        self.add_header()
        workspace = W.QWidget()
        layout = W.QVBoxLayout(workspace)
        layout.setContentsMargins(16,4,16,16)   # as the main window's workspace
        layout.setSpacing(0)
        # Where the main window has its tab bar: the tab this window shows.
        self.strip = CompanionStrip()
        layout.addWidget(self.strip)
        self.shown_tab = None   # the Dual tab shown last (selected in the strip)
        # A tab picked here is picked in the main window too, which this one follows;
        # tabs moved there move here.
        self.strip.tab.chosen.connect(main.tabs.setCurrentWidget)
        main.tabs.tabBar().tabMoved.connect(lambda *_:self.refresh_strip())
        self.stack = W.QStackedWidget()   # the Dual tabs' pages and the message
        layout.addWidget(self.stack,1)
        self.message = self.not_comparing_page()
        self.stack.addWidget(self.message)
        self.setCentralWidget(workspace)
        # Its own popup, as the main window's: notices about controls in this window
        # (such as a corrected right threshold) show here, on this monitor.
        self.copy_notice = CopyNotice(self)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.copy_notice.reposition()

    def changeEvent(self,event):
        super().changeEvent(event)
        # Style changes arrive while __init__ runs, before self.main is set.
        follow_minimize(self,getattr(self,'main',None),event)

    def not_comparing_page(self):
        """For a tab without Dual: the image area with the notice card of the image
        views (such as No Thresholds Entered), saying what to turn on."""
        return NoticePage()

    def add_header(self):
        """The main window's header: app name, collection, Menu and Help, with the
        same actions (export and save work from here too)."""
        main = self.main
        bar = self.addToolBar('Tools')
        bar.setMovable(False)
        self.header = bar
        brand = W.QLabel(main.brand_text())
        brand.setObjectName('brand')
        bar.addWidget(brand)
        bar.addWidget(CollectionLabel(main.library))
        commands = W.QWidget()
        commands.setSizePolicy(W.QSizePolicy.Preferred,W.QSizePolicy.Fixed)
        row = W.QHBoxLayout(commands)
        row.setContentsMargins(0,0,0,0)
        row.setSpacing(10)
        for text,name,source in (('Menu','mainMenuButton',main.main_menu),('Help','helpMenuButton',main.help_menu)):
            button = DropdownToolButton(text)
            button.setObjectName(name)
            button.setFixedHeight(40)
            menu = main.styled_menu(button)
            menu.setObjectName(source.objectName())
            menu.addActions(source.actions())
            menu.aboutToShow.connect(main.update_actions)
            button.setMenu(menu)
            button.setPopupMode(W.QToolButton.InstantPopup)
            row.addWidget(button)
        # Dark mode, as beside the main window's Help: it switches the whole app.
        self.theme_button = MoonToggle(40)
        self.theme_button.toggled.connect(main.theme_button.setChecked)
        row.addWidget(self.theme_button)
        bar.addWidget(commands)

    # ----- the Dual tabs

    @property
    def sidebar(self):
        """The sidebar of the tab shown, or None."""
        page = self.stack.currentWidget()
        return page.sidebar if isinstance(page,CompanionPage) else None

    def current_tab(self):
        """The Dual tab whose right image is shown (not faded), or None."""
        page = self.stack.currentWidget()
        return page.tab if isinstance(page,CompanionPage) and page.active else None

    def notice_title(self):
        """The title of the card shown (over a faded tab, or alone), or ''."""
        page = self.stack.currentWidget()
        if isinstance(page,CompanionPage):
            return page.veil.notice[0] if page.veil.notice else ''
        return self.message.title if page is self.message else ''

    def add_tab(self,tab):
        """Take tab's right image and build its sidebar, on a page of its own."""
        if tab not in self.pages:
            page = CompanionPage(tab,self.main.library,self.sidebar_width)
            self.pages[tab] = page
            self.stack.addWidget(page)

    def remove_tab(self,tab):
        """Give tab's right image and rows back to it and drop its page."""
        page = self.pages.pop(tab,None)
        if page is not None:
            page.release()
            self.stack.removeWidget(page)
            page.deleteLater()
            self.refresh_strip()

    def release_all(self):
        for tab in list(self.pages):
            self.remove_tab(tab)

    def show_for(self,tab):
        """Show tab: its right image when Dual is on for it. For a tab without Dual,
        the last Dual tab's image stays, faded under a card saying what to turn on,
        with its controls disabled; both fade back when a Dual tab is shown."""
        page = self.pages.get(tab)
        if page is not None:
            self.shown_tab = tab
            self.stack.setCurrentWidget(page)
            page.set_active(True)
            self.refresh_strip()
            return
        self.refresh_strip()   # makes sure the last Dual tab is still one
        page = self.pages.get(self.shown_tab)
        if page is None:
            self.show_message(tab)
            return
        self.stack.setCurrentWidget(page)
        page.set_active(False,notice_for(tab))

    def refresh_strip(self):
        """The strip: every Dual tab in the main window's order, the one shown last
        selected (still selected while a tab without Dual shows the message)."""
        tabs = [tab for tab in self.main.dual_tabs() if tab in self.pages]
        if self.shown_tab not in tabs:
            self.shown_tab = tabs[0] if tabs else None
        self.strip.set_tabs(self.main.tabs.tabBar(),tabs,self.shown_tab)

    def show_message(self,tab):
        """No Dual tab to fade (not normally reached while the window is open): the
        card alone."""
        self.message.set_notice(*notice_for(tab))
        self.stack.setCurrentWidget(self.message)
        self.refresh_strip()

    def open_on(self,screen,main):
        """Fill screen (the second monitor), or in the one-screen preview of a
        development build the main window's screen, so the image gets the same
        space as on a real second monitor."""
        # The main header's height (its search box can make that row a little taller),
        # so the tab rows, images and sidebars below start level in both windows.
        main_header = main.findChild(W.QToolBar)
        if main_header is not None and main_header.height() > 0:
            self.header.setFixedHeight(main_header.height())
        self.strip.match(main.tabs)
        target = screen if screen is not None else main.screen()
        if target is not None:
            # Assign the native window to its monitor before maximizing it.
            self.winId()
            if self.windowState() & C.Qt.WindowMaximized:
                # Closed and opened again: hidden, it is still maximized, so the size
                # below would be taken as its maximized size and showMaximized would do
                # nothing, leaving the title bar to push its bottom under the taskbar.
                self.setWindowState(self.windowState() & ~C.Qt.WindowMaximized)
            self.windowHandle().setScreen(target)
            # A normal size inside the monitor, title bar included, so Windows
            # maximizes it there to exactly the space above the taskbar, as the main window.
            self.setGeometry(target.availableGeometry().adjusted(40,60,-40,-40))
        self.showMaximized()
        self.raise_()

    def closeEvent(self,event):
        event.accept()
        self.closed.emit()


def follow_minimize(window,other,event):
    """The main and second windows are one app on two monitors: when window is
    minimized, other is too, and when window comes back, other comes back as it was
    (maximized again if it was). Nothing happens while other is closed."""
    if event.type() != C.QEvent.WindowStateChange or other is None or not other.isVisible():
        return
    was = bool(event.oldState() & C.Qt.WindowMinimized)
    if window.isMinimized() and not was and not other.isMinimized():
        other.showMinimized()
    elif was and not window.isMinimized() and other.isMinimized():
        # Minimizing keeps the maximized state alongside, so this restores it.
        other.setWindowState(other.windowState() & ~C.Qt.WindowMinimized)


def notice_for(tab):
    """(title, text) of the card for tab, the main window's tab, which has no Dual:
    what kind of tab is selected there and what to turn on. It names that tab by its
    kind, not as "this" tab, since the faded image under the card is another tab's."""
    if tab is not None and tab.comparing():
        return ('Compare Tab Selected','Click Dual in the main window to show its right image here')
    return ('Single-Image Tab Selected','Turn on Compare, then Dual, in the main window to show its right image here')


def tab_name(main,tab):
    index = main.tabs.indexOf(tab)
    return main.tabs.tabText(index) if index >= 0 else ''
