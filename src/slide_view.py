"""The slide image view: base image and heatmap layers, zoom, fit, pan and the notice card."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import shade
from uuid import uuid4
from native_controls import touchpad_scroll
from workspace_loading import WorkspaceLoading

# A heatmap appearing fades in a little longer than the loading veil fades out,
# so the colours settle in after the slide is revealed.
HEATMAP_FADE_IN_MS = 220
# New thresholds recolour the shown heatmap over a brief cross-fade: just enough
# not to be an instant jump, short enough never to feel like waiting.
RECOLOUR_MS = 120
# Fit chosen by the user (the button or F) glides back from a zoom over this long,
# as briefly as the cards fade; fits that follow layout changes stay instant.
FIT_MS = 180
# A magnification chosen by the user (2.5x … 40x) glides there a little longer, as
# it can travel much further than a Fit usually does.
ZOOM_MS = 280


# The light shade under a notice card: the slide stays clearly visible.
NOTICE_SHADE = G.QColor(29,41,57,46)
# An empty view's two lines under Your Slide Workspace: the search bar, then Manual Inputs.
EMPTY_HINTS = ('Search for a WSI by name or ID in the search bar (Ctrl+F),',
               'or load a base image, tissue mask and mapping CSV under Manual Inputs.')


def paint_notice_card(painter,rect,title,text):
    """The notice card (such as No Thresholds Entered), centred in rect: one drawing
    for the image views and the second window, so both cards look the same."""
    font = G.QFont('Segoe UI',11)
    painter.setFont(font)
    metrics = G.QFontMetrics(font)
    width = min(rect.width()-32,max(metrics.horizontalAdvance(title),metrics.horizontalAdvance(text))+56)
    height = metrics.height()*2+30
    card = C.QRectF(rect.center().x()-width/2,rect.center().y()-height/2,width,height)
    painter.setPen(G.QPen(G.QColor(shade('#dce2ea')),1))
    card_colour = G.QColor(shade('#ffffff'))
    card_colour.setAlpha(235)
    painter.setBrush(card_colour)
    painter.drawRoundedRect(card,10,10)
    text_rect = card.adjusted(12,15,-12,-15)
    painter.setPen(G.QColor(shade('#334155')))
    painter.drawText(text_rect,C.Qt.AlignHCenter | C.Qt.AlignTop,title)
    painter.setPen(G.QColor(shade('#64748b')))
    painter.drawText(text_rect,C.Qt.AlignHCenter | C.Qt.AlignBottom,metrics.elidedText(text,C.Qt.ElideRight,int(text_rect.width())))


class SlideView(W.QGraphicsView):
    zoom_changed = C.Signal(float)
    navigation_changed = C.Signal()
    # A click without dragging chose a place to zoom to (zoom_point); the view did not move.
    place_chosen = C.Signal()
    activated = C.Signal()
    # The card or its zoom state changed (the title row shows a short form of it).
    notice_state_changed = C.Signal()
    fit_state_changed = C.Signal()   # the image went to Fit, or left it (zoomed_in)
    # When the last touchpad step came (native_controls.touchpad_scroll).
    last_touchpad_scroll = float('-inf')

    def refresh_theme(self):
        """The grey around the slide, in the current mode (ui_theme.apply_theme)."""
        self.setBackgroundBrush(G.QColor(shade('#e2e8f0','canvas')))

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(False)
        self.setObjectName('slideView')
        self.viewport().setObjectName('slideViewport')
        self.setFrameShape(W.QFrame.NoFrame)
        # Keep Qt's scroll ranges for drag/wheel navigation without visible bars.
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.refresh_theme()   # the grey around the slide
        # Repaint the visible viewport as one frame while panning and zooming.
        self.setViewportUpdateMode(W.QGraphicsView.FullViewportUpdate)
        self.setScene(W.QGraphicsScene(self))
        self.item = self.scene().addPixmap(G.QPixmap())
        self.overlay_item = self.scene().addPixmap(G.QPixmap())
        # Slides are rectangular. Alpha-mask hit testing can otherwise scan a
        # full-resolution pixmap when a second view is shown or resized.
        for item in (self.item,self.overlay_item):
            item.setShapeMode(W.QGraphicsPixmapItem.BoundingRectShape)
            # Pixmap items select their own sampling mode; the view's painter
            # hint alone does not enable smooth scaling for these layers.
            item.setTransformationMode(C.Qt.SmoothTransformation)
        self.overlay_item.setZValue(1)
        self.overlay_source = None
        # The overlay opacity chosen in the sidebar; a fade-in ends at it.
        self.overlay_opacity = 1.
        self.overlay_fade = C.QVariantAnimation(self)
        self.overlay_fade.setDuration(HEATMAP_FADE_IN_MS)
        self.overlay_fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.overlay_fade.valueChanged.connect(lambda value:self.overlay_item.setOpacity(float(value)))
        self.overlay_fade.finished.connect(self.finish_overlay_fade)
        self.overlay_hiding = False   # fading out under a threshold card, then hidden
        # A coarse heatmap shown while a threshold handle is dragged, stretched over
        # the slide; the rendered heatmap replaces it.
        self.preview_item = self.scene().addPixmap(G.QPixmap())
        self.preview_item.setShapeMode(W.QGraphicsPixmapItem.BoundingRectShape)
        self.preview_item.setTransformationMode(C.Qt.SmoothTransformation)
        self.preview_item.setZValue(self.overlay_item.zValue()+.05)
        self.preview_item.hide()
        # New thresholds: a short cross-fade from the old colours (old item, new child).
        self.recolour_items = None
        self.recolour_fade = C.QVariantAnimation(self)
        self.recolour_fade.setDuration(RECOLOUR_MS)
        self.recolour_fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.recolour_fade.setStartValue(0.)
        self.recolour_fade.setEndValue(1.)
        self.recolour_fade.valueChanged.connect(self.set_recolour_progress)
        self.recolour_fade.finished.connect(self.finish_recolour)
        # Notice cards fade in and out with the timing of the loading veil.
        self.fading_notice = None
        self.notice_alpha = 1.
        self.notice_fade = C.QVariantAnimation(self)
        self.notice_fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.notice_fade.valueChanged.connect(self.set_notice_alpha)
        self.notice_fade.finished.connect(self.finish_notice_fade)
        # A muted view keeps its card (the tab still decides which is due) but fades it
        # out, as under the second window's veil, whose card is the only one to read.
        self.notice_mute = 1.
        self.notice_muted = False
        self.mute_fade = C.QVariantAnimation(self)
        self.mute_fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.mute_fade.valueChanged.connect(self.set_notice_mute)
        # Zoomed in past Fit, the card and its shade fade out so the slide can be read
        # (the title row then carries a short form of it); back at Fit they fade in.
        self.notice_zoom = 1.
        self.notice_hidden_by_zoom = False
        self.zoom_fade = C.QVariantAnimation(self)
        self.zoom_fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.zoom_fade.valueChanged.connect(self.set_notice_zoom)
        # A Fit chosen by the user glides from the current zoom and centre (fit(animate=True)).
        self.fit_motion = C.QVariantAnimation(self)
        self.fit_motion.setDuration(FIT_MS)
        self.fit_motion.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fit_motion.setStartValue(0.)
        self.fit_motion.setEndValue(1.)
        self.fit_motion.valueChanged.connect(self.step_fit)
        self.fit_motion.finished.connect(self.finish_fit_motion)
        self.fit_path = None   # ((scale, centre) from, (scale, centre) to)
        # The zoom percentage a glide lands on (zoom_to), or None while it glides to Fit.
        self.glide_percentage = None
        self.wsi_source = None
        self.tile_items = {}
        self.tile_requests = {}
        self.tile_client = uuid4().hex
        self.tile_store = None
        self.detail_error = None
        self.detail_notice = None   # some tiles could not be read for now; retried
        self.tile_timer = C.QTimer(self)
        self.tile_timer.setSingleShot(True)
        self.tile_timer.timeout.connect(self.update_tiles)
        # Drag to pan only while there is an image: an empty view keeps the arrow
        # pointer, not a hand with nothing to drag (see display and clear).
        self.setDragMode(W.QGraphicsView.NoDrag)
        self.setTransformationAnchor(W.QGraphicsView.AnchorUnderMouse)
        # Compare changes viewport sizes, including deferred header/scrollbar
        # layout. Keep the viewed location centred through every resize.
        self.setResizeAnchor(W.QGraphicsView.AnchorViewCenter)
        self.setRenderHint(G.QPainter.SmoothPixmapTransform)
        self.zoom_enabled = True  # WsiTab gates user gestures on committed thresholds.
        self.zoom_point = None
        self.zoom_press_position = None
        self.notice = None
        self.auto_fit = True
        self.frozen = False
        self.frozen_center = None
        self.sidebar_center = None
        self.fit_timer = C.QTimer(self)
        self.fit_timer.setSingleShot(True)
        self.fit_timer.timeout.connect(self.fit_to_viewport)
        self.horizontalScrollBar().valueChanged.connect(lambda value:self.navigation_changed.emit())
        self.verticalScrollBar().valueChanged.connect(lambda value:self.navigation_changed.emit())
        self.navigation_changed.connect(self.schedule_tiles)

    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.activated.emit()

    def event(self,event):
        result = super().event(event)
        if event.type() == C.QEvent.DevicePixelRatioChange:
            self.schedule_tiles()
        return result

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.sidebar_center is not None and not self.auto_fit and not self.item.pixmap().isNull():
            self.restore_sidebar_center()
        # A frozen view (while Compare changes the layout) refits once when it thaws.
        if getattr(self,'auto_fit',False) and not getattr(self,'frozen',False):
            self.fit_timer.start(0)
        self.schedule_tiles()

    def showEvent(self,event):
        super().showEvent(event)
        if self.auto_fit and not self.frozen:
            self.fit_timer.start(0)
        self.schedule_tiles()

    def hideEvent(self,event):
        self.tile_timer.stop()
        if self.tile_store is not None:
            self.tile_store.release(self.tile_client)
        self.tile_requests.clear()
        for item in self.tile_items.values():
            self.scene().removeItem(item)
        self.tile_items.clear()
        super().hideEvent(event)

    def schedule_tiles(self):
        if getattr(self,'wsi_source',None) is not None and not self.detail_error and self.isVisible():
            # A fixed deadline coalesces a burst without starving continuous pan.
            if not self.tile_timer.isActive():
                self.tile_timer.start(30)

    def reset_tiles(self,source=None):
        self.tile_timer.stop()
        if self.tile_store is not None:
            self.tile_store.release(self.tile_client)
        for item in self.tile_items.values():
            self.scene().removeItem(item)
        self.tile_items.clear()
        self.tile_requests.clear()
        self.detail_error = None
        self.detail_notice = None
        self.wsi_source = source
        if source is not None and self.tile_store is None:
            from wsi_tiles import tile_store
            self.tile_store = tile_store()
            self.tile_store.available.connect(self.tile_available)
            self.tile_store.failed.connect(self.tile_failed)
            self.tile_store.unavailable.connect(self.tile_unavailable)
            self.tile_store.exhausted.connect(self.tile_exhausted)
            store,client = self.tile_store,self.tile_client
            self.destroyed.connect(lambda:None if C.QCoreApplication.closingDown() else store.release(client))
        self.schedule_tiles()

    def update_tiles(self):
        if (self.wsi_source is None or self.detail_error or not self.isVisible() or self.frozen
                or self.fit_path is not None):
            return
        if self.wsi_source.token in self.tile_store.errors:
            self.tile_failed(self.wsi_source.token,'Previously failed detail source')
            return
        visible = self.mapToScene(self.viewport().rect()).boundingRect()
        bounds = visible.left(),visible.top(),visible.right(),visible.bottom()
        requests = self.wsi_source.tiles(bounds,self.transform().m11(),self.viewport().devicePixelRatioF())
        self.tile_requests = {request[0]:request for request in requests}
        # Keep visible tiles from the previous resolution underneath incoming
        # tiles. Offscreen items go immediately; the total remains bounded.
        for key in list(self.tile_items):
            item = self.tile_items[key]
            if key not in self.tile_requests and (not requests or not item.sceneBoundingRect().intersects(visible)):
                self.scene().removeItem(self.tile_items.pop(key))
            else:
                item.setZValue(.5 if key in self.tile_requests else .4)
        for key in self.tile_requests:
            self.tile_available(key)
        self.tile_store.request(self.tile_client,self.wsi_source,requests)
        self.trim_previous_tiles()
        self.refresh_detail_notice()

    def trim_previous_tiles(self):
        complete = all(key in self.tile_items for key in self.tile_requests)
        for key in list(self.tile_items):
            if key not in self.tile_requests and (complete or len(self.tile_items) > 64):
                self.scene().removeItem(self.tile_items.pop(key))

    @C.Slot(object)
    def tile_available(self,key):
        if key not in self.tile_requests or key in self.tile_items or self.wsi_source is None:
            return
        image = self.tile_store.get(key)
        if image is None:
            return
        _,_,_,(x,y,w,h) = self.tile_requests[key]
        item = self.scene().addPixmap(G.QPixmap.fromImage(image))
        item.setShapeMode(W.QGraphicsPixmapItem.BoundingRectShape)
        item.setTransformationMode(C.Qt.SmoothTransformation)
        item.setZValue(.5)
        item.setPos(x,y)
        item.setTransform(G.QTransform.fromScale(w/image.width(),h/image.height()))
        self.tile_items[key] = item
        self.trim_previous_tiles()
        self.refresh_detail_notice()

    def refresh_detail_notice(self):
        notice = self.tile_store.detail_status(self.tile_requests) if self.tile_store is not None else None
        if notice != self.detail_notice:
            self.detail_notice = notice
            self.viewport().update()

    @C.Slot(str)
    def tile_unavailable(self,token):
        if self.wsi_source is None or self.wsi_source.token != token or self.detail_error:
            return
        self.refresh_detail_notice()
        # Ask again once the failed tiles may be read, even if the view stays still.
        C.QTimer.singleShot(round(self.tile_store.retry_after*1000)+100,self,self.schedule_tiles)

    @C.Slot(str)
    def tile_exhausted(self,token):
        if self.wsi_source is not None and self.wsi_source.token == token:
            self.refresh_detail_notice()

    @C.Slot(str,str)
    def tile_failed(self,token,message):
        if self.wsi_source is not None and self.wsi_source.token == token:
            self.detail_error = 'High-resolution detail unavailable; showing the analysis image.'
            for item in self.tile_items.values():
                self.scene().removeItem(item)
            self.tile_items.clear()
            self.tile_requests.clear()
            self.tile_store.release(self.tile_client)
            self.viewport().update()

    def begin_sidebar_transition(self):
        self.sidebar_center = (self.mapToScene(self.viewport().rect().center())
                               if not self.auto_fit and not self.item.pixmap().isNull() else None)

    def finish_sidebar_transition(self):
        if self.auto_fit:
            self.fit_to_viewport()
        elif self.sidebar_center is not None and not self.item.pixmap().isNull():
            self.restore_sidebar_center()
        self.sidebar_center = None

    def restore_sidebar_center(self):
        self.restore_center(self.sidebar_center)

    def restore_center(self,center):
        self.centerOn(center)
        # centerOn() approximates using integer scrollbars and a geometric
        # viewport centre. Match the actual centre pixel used when capturing
        # the view, so odd/even viewport sizes cannot accumulate pan drift.
        delta = self.mapFromScene(center)-self.viewport().rect().center()
        horizontal,vertical = self.horizontalScrollBar(),self.verticalScrollBar()
        horizontal.setValue(horizontal.value()+delta.x())
        vertical.setValue(vertical.value()+delta.y())

    def freeze(self,frozen):
        """Pause fitting and painting while the layout changes in one step (Compare on or
        off); on thawing, fit once to the final size and repaint."""
        if frozen and not self.frozen:
            self.frozen_center = (self.mapToScene(self.viewport().rect().center())
                                  if not self.auto_fit and not self.item.pixmap().isNull() else None)
        self.frozen = frozen
        self.fit_timer.stop()
        if not frozen:
            if self.auto_fit:
                self.fit_to_viewport()
            elif self.frozen_center is not None and not self.item.pixmap().isNull():
                self.restore_center(self.frozen_center)
            self.frozen_center = None
            self.viewport().update()
            self.schedule_tiles()

    def fit_moving(self):
        return self.fit_motion.state() == C.QAbstractAnimation.Running

    def step_fit(self,progress):
        """One frame of a gliding Fit: the zoom changes evenly to the eye (by ratio)
        and the centre moves in step. Detail tiles wait until it lands."""
        if self.fit_path is None or not self.fit_moving():
            return
        if self.frozen or self.item.pixmap().isNull():
            self.fit_motion.stop()
            return
        (scale,centre),(target,goal) = self.fit_path
        progress = float(progress)
        now = scale*(target/scale)**progress
        self.setTransform(G.QTransform.fromScale(now,now))
        self.centerOn(centre+(goal-centre)*progress)
        self.zoom_changed.emit(now*100)

    def finish_fit_motion(self):
        """Land exactly where an instant Fit (or zoom) puts the image."""
        if self.fit_path is None:
            return
        self.fit_path = None
        self.land_glide()

    def land_glide(self):
        """After a glide: exactly at Fit, or at its zoom on its place."""
        percentage,self.glide_percentage = self.glide_percentage,None
        if percentage is None:
            self.fit_to_viewport()
        else:
            self.set_zoom_percentage(percentage)

    def stop_fit_motion(self):
        """The user zooms or drags mid-glide: stay where it is and hand over."""
        if self.fit_path is None:
            return
        self.fit_path = None
        self.glide_percentage = None
        self.fit_motion.stop()
        self.auto_fit = False
        self.follow_fit()

    def fit_to_viewport(self):
        if self.fit_path is not None:
            # A layout change or a second F mid-glide: finish it at once, exactly.
            self.fit_path = None
            self.fit_motion.stop()
            if self.glide_percentage is not None:
                self.land_glide()
                return
        if self.frozen or not self.auto_fit or self.item.pixmap().isNull():
            return
        self.fitInView(self.item,C.Qt.KeepAspectRatio)
        self.zoom_changed.emit(self.transform().m11()*100)
        self.navigation_changed.emit()

    def mousePressEvent(self,event):
        self.activated.emit()
        self.stop_fit_motion()
        if event.button() == C.Qt.LeftButton and self.zoom_enabled:
            self.zoom_press_position = event.position().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self,event):
        if event.button() == C.Qt.LeftButton and self.zoom_press_position is not None:
            position = event.position().toPoint()
            if (position-self.zoom_press_position).manhattanLength() < W.QApplication.startDragDistance():
                point = self.mapToScene(position)
                if not self.item.pixmap().isNull() and self.item.sceneBoundingRect().contains(point):
                    self.zoom_point = point
                    self.place_chosen.emit()
            self.zoom_press_position = None
        super().mouseReleaseEvent(event)

    def paintEvent(self,event):
        if self.frozen:
            return
        # Fit set by the tab itself (linked views, shared views) is caught here, and
        # followed just after this paint: its followers (the Fit button) may redraw.
        if self.zoomed_in() != self.notice_hidden_by_zoom:
            C.QTimer.singleShot(0,self,self.follow_fit)
        super().paintEvent(event)
        if self.item.pixmap().isNull():
            painter = G.QPainter(self.viewport())
            painter.setPen(G.QColor(shade('#64748b')))
            painter.setFont(G.QFont('Segoe UI',18))
            rect = self.viewport().rect()
            painter.drawText(rect.adjusted(20,-30,-20,-30),C.Qt.AlignCenter,'Your Slide Workspace')
            painter.setFont(G.QFont('Segoe UI',11))
            # The search bar first: it is how most slides are opened.
            painter.drawText(rect.adjusted(20,8,-20,8),C.Qt.AlignCenter,EMPTY_HINTS[0])
            painter.drawText(rect.adjusted(20,34,-20,34),C.Qt.AlignCenter,EMPTY_HINTS[1])
            painter.end()
        elif self.notice:
            self.paint_notice(*self.notice,self.notice_alpha)
        elif self.fading_notice:
            self.paint_notice(*self.fading_notice,self.notice_alpha)
        elif self.detail_error or self.detail_notice:
            painter = G.QPainter(self.viewport())
            painter.fillRect(C.QRect(8,8,min(self.viewport().width()-16,480),36),G.QColor(shade('#fff4d6')))
            painter.setPen(G.QColor(shade('#624600')))
            painter.drawText(C.QRect(16,8,self.viewport().width()-32,36),C.Qt.AlignVCenter,
                             self.detail_error or self.detail_notice)
            painter.end()

    def set_notice(self,title=None,text=None):
        """Show a centred card over a lightly shaded slide, or clear it."""
        """Show a centred card over a lightly shaded slide, or clear it. Like the
        loading veil, the card and its shade fade in and out; a card replacing
        another only changes its text."""
        notice = (title,text) if title else None
        if notice == self.notice:
            return
        previous = self.notice
        self.notice = notice
        if notice is None:
            self.fading_notice = previous
            self.animate_notice(0.,WorkspaceLoading.FADE_OUT_MS)
        elif previous is None:
            # From nothing, or from a card still fading out (continue from its alpha).
            if self.fading_notice is None:
                self.notice_alpha = 0.
            self.fading_notice = None
            self.animate_notice(1.,WorkspaceLoading.FADE_IN_MS)
        self.viewport().update()
        self.notice_state_changed.emit()

    def animate_notice(self,target,duration):
        self.notice_fade.stop()
        if not self.isVisible():
            self.set_notice_alpha(target)
            self.finish_notice_fade()
            return
        self.notice_fade.setDuration(duration)
        self.notice_fade.setStartValue(self.notice_alpha)
        self.notice_fade.setEndValue(target)
        self.notice_fade.start()

    def set_notice_alpha(self,value):
        self.notice_alpha = float(value)
        self.viewport().update()

    def finish_notice_fade(self):
        if self.notice is None:
            self.fading_notice = None
        self.viewport().update()

    def mute_notice(self,muted):
        """Fade this view's card (and its shade) out, or back in, without changing it."""
        target = 0. if muted else 1.
        if muted != self.notice_muted:
            self.notice_muted = muted
            self.notice_state_changed.emit()   # the title row's short form goes with it
        self.mute_fade.stop()
        if not self.isVisible():
            self.set_notice_mute(target)
            return
        self.mute_fade.setDuration(WorkspaceLoading.FADE_OUT_MS if muted else WorkspaceLoading.FADE_IN_MS)
        self.mute_fade.setStartValue(self.notice_mute)
        self.mute_fade.setEndValue(target)
        self.mute_fade.start()

    def set_notice_mute(self,value):
        self.notice_mute = float(value)
        self.viewport().update()

    def zoomed_in(self):
        """Whether the image is shown at a zoom of the user's own rather than Fit."""
        return not self.auto_fit and not self.item.pixmap().isNull()

    def follow_fit(self):
        """Fade the card out when zoomed in past Fit, and back in at Fit."""
        hidden = self.zoomed_in()
        if hidden == self.notice_hidden_by_zoom:
            return
        self.notice_hidden_by_zoom = hidden
        target = 0. if hidden else 1.
        self.zoom_fade.stop()
        if not self.isVisible():
            self.set_notice_zoom(target)
        else:
            # A reversal mid-fade continues from the current value, so nothing jumps.
            self.zoom_fade.setDuration(WorkspaceLoading.FADE_OUT_MS if hidden else WorkspaceLoading.FADE_IN_MS)
            self.zoom_fade.setStartValue(self.notice_zoom)
            self.zoom_fade.setEndValue(target)
            self.zoom_fade.start()
        self.notice_state_changed.emit()
        self.fit_state_changed.emit()

    def set_notice_zoom(self,value):
        self.notice_zoom = float(value)
        self.viewport().update()

    def paint_notice(self,title,text,alpha=1.):
        alpha *= self.notice_mute*self.notice_zoom
        if alpha <= 0:
            return
        painter = G.QPainter(self.viewport())
        painter.setOpacity(alpha)
        painter.setRenderHint(G.QPainter.Antialiasing)
        rect = self.viewport().rect()
        painter.fillRect(rect,NOTICE_SHADE)
        paint_notice_card(painter,rect,title,text)
        painter.end()

    @staticmethod
    def pixmap_from(array):
        h,w,channels = array.shape
        fmt = G.QImage.Format_RGBA8888 if channels == 4 else G.QImage.Format_RGB888
        image = G.QImage(array.data,w,h,array.strides[0],fmt).copy()
        return G.QPixmap.fromImage(image)

    def display(self, array, fit=False, pixmap=None):
        # Pass an existing pixmap of the same image to share it without copying.
        self.reset_tiles(getattr(array,'wsi_source',None))
        self.zoom_point = None
        self.sidebar_center = None
        self.frozen_center = None
        self.zoom_press_position = None
        self.item.setPixmap(pixmap if pixmap is not None else self.pixmap_from(array))
        self.setDragMode(W.QGraphicsView.ScrollHandDrag)
        self.clear_overlay()
        self.scene().setSceneRect(self.item.boundingRect())
        if fit:
            self.fit()
        else:
            self.zoom_changed.emit(self.transform().m11()*100)

    def clear(self):
        """Show no image, as in an empty tab."""
        self.reset_tiles()
        self.zoom_point = None
        self.sidebar_center = None
        self.frozen_center = None
        self.zoom_press_position = None
        self.item.setPixmap(G.QPixmap())
        self.setDragMode(W.QGraphicsView.NoDrag)
        self.clear_overlay()
        self.scene().setSceneRect(C.QRectF())
        self.viewport().update()

    def clear_overlay(self):
        self.clear_drag_preview()
        self.finish_recolour()
        self.overlay_item.setPixmap(G.QPixmap())
        self.overlay_source = None
        self.set_overlay_visible(False)

    def cache_overlay(self,layer,visible,pixmap=None,fade=True):
        """Show an RGBA heatmap layer (engine.render_layer) over the image. Convert it
        only when the layer changed; pixmap shares an existing conversion.

        A heatmap appearing where none was shown fades in, like a loaded slide: the
        first one for a slide, or the first after a threshold card hid it (invalid
        thresholds) or a rebuild cleared it. A shown heatmap recoloured by new
        thresholds changes over a short cross-fade instead of at once."""
        appearing = (self.overlay_source is None or self.overlay_item.pixmap().isNull()
                     or not self.overlay_item.isVisible() or self.overlay_hiding)
        if self.preview_item.isVisible():
            # The coarse drag preview already shows these colours: swap in the sharp
            # heatmap at once, then drop the preview, so nothing flickers.
            fade = False
            self.overlay_item.setPixmap(pixmap if pixmap is not None else self.pixmap_from(layer))
            self.overlay_source = layer
            self.overlay_fade.stop()
            self.overlay_hiding = False
            self.overlay_item.setOpacity(self.overlay_opacity)
            self.overlay_item.setVisible(visible and not self.overlay_item.pixmap().isNull())
            self.clear_drag_preview()
            return
        if layer is not self.overlay_source or self.overlay_item.pixmap().isNull():
            self.finish_recolour()
            previous = self.overlay_item.pixmap()
            self.overlay_item.setPixmap(pixmap if pixmap is not None else self.pixmap_from(layer))
            self.overlay_source = layer
            if (fade and not appearing and visible and self.isVisible() and not previous.isNull()
                    and self.overlay_fade.state() != C.QAbstractAnimation.Running):
                self.start_recolour(previous)
                return
        if fade and appearing and visible and self.isVisible():
            self.fade_overlay(True)
        else:
            self.set_overlay_visible(visible)

    def show_drag_preview(self,layer,size,visible):
        """Show a coarse RGBA layer stretched to size (the slide's width and height)
        while a threshold handle is dragged, in place of the heatmap."""
        self.finish_recolour()
        if self.overlay_fade.state() == C.QAbstractAnimation.Running:
            self.overlay_fade.stop()
            self.finish_overlay_fade()
        if not visible:
            self.clear_drag_preview()
            return
        height,width = layer.shape[:2]
        self.preview_item.setPixmap(self.pixmap_from(layer))
        self.preview_item.setTransform(G.QTransform.fromScale(size[0]/width,size[1]/height))
        self.preview_item.setOpacity(self.overlay_opacity)
        self.preview_item.show()
        # The heatmap underneath waits unseen until the sharp one arrives.
        self.overlay_item.setOpacity(0.)

    def clear_drag_preview(self):
        if self.preview_item.isVisible() or not self.preview_item.pixmap().isNull():
            self.preview_item.hide()
            self.preview_item.setPixmap(G.QPixmap())
            self.overlay_item.setOpacity(self.overlay_opacity)

    def start_recolour(self,previous):
        """Cross-fade from the previous colours to the new ones.

        The old layer is drawn at full strength with the new one on top fading in,
        and that pair is shown at the overlay opacity as one image (an opacity
        effect). Both layers share the tissue mask, so every frame is exactly the
        picture between the old and the new heatmap, with no dip in strength. Qt
        draws the effect only for the visible part of the slide."""
        old = W.QGraphicsPixmapItem(previous)
        new = W.QGraphicsPixmapItem(self.overlay_item.pixmap(),old)   # a child draws above its parent
        for item in (old,new):
            item.setShapeMode(W.QGraphicsPixmapItem.BoundingRectShape)
            item.setTransformationMode(C.Qt.SmoothTransformation)
        old.setZValue(self.overlay_item.zValue()+.1)
        new.setOpacity(0.)
        effect = W.QGraphicsOpacityEffect()
        effect.setOpacity(self.overlay_opacity)
        old.setGraphicsEffect(effect)
        self.scene().addItem(old)
        self.recolour_items = (old,new)
        # The real overlay waits underneath, unseen, with the new colours.
        self.overlay_item.setOpacity(0.)
        self.recolour_fade.start()

    def finish_recolour(self):
        """End a cross-fade at once: only the new heatmap remains, as usual."""
        if self.recolour_items is None:
            return
        self.recolour_fade.stop()
        old,_ = self.recolour_items
        self.recolour_items = None
        self.scene().removeItem(old)   # its child and effect go with it
        self.overlay_item.setOpacity(self.overlay_opacity)

    def set_recolour_progress(self,value):
        if self.recolour_items is not None:
            self.recolour_items[1].setOpacity(float(value))

    def set_overlay_opacity(self,opacity):
        """Qt blends the layer over the image while drawing, and only the visible
        part: changing opacity needs no new render and no pixmap conversion.
        A change during a fade ends it at once."""
        self.overlay_opacity = opacity
        self.finish_recolour()
        if self.preview_item.isVisible():
            self.preview_item.setOpacity(opacity)
            return   # the heatmap underneath stays unseen until the sharp one arrives
        if self.overlay_fade.state() == C.QAbstractAnimation.Running:
            self.overlay_fade.stop()
            self.finish_overlay_fade()
        if self.overlay_item.opacity() != opacity:
            self.overlay_item.setOpacity(opacity)

    def set_overlay_visible(self,visible,fade=False):
        """The layer is clear outside the tissue mask, so the image (and a WSI's
        sharper tiles) always stays drawn underneath it. Show Overlay (H) switches
        at once; a threshold card hiding the heatmap passes fade=True."""
        shown = visible and not self.overlay_item.pixmap().isNull()
        if not visible:
            self.clear_drag_preview()
        if shown and self.overlay_hiding:
            self.fade_overlay(True)   # shown again before it had faded out
            return
        if not shown and fade and self.overlay_hiding:
            return   # already fading out: let it finish
        if shown == self.overlay_item.isVisible() and not self.overlay_hiding:
            return
        self.finish_recolour()
        if not shown and fade and self.overlay_item.isVisible() and self.isVisible():
            self.fade_overlay(False)
            return
        self.overlay_fade.stop()
        self.overlay_hiding = False
        self.overlay_item.setOpacity(self.overlay_opacity)
        self.overlay_item.setVisible(shown)

    def fade_overlay(self,showing):
        """Fade the layer in to the overlay opacity, or out and then hide it. Either
        continues from the opacity it has now, so reversing midway does not jump."""
        self.finish_recolour()
        start = self.overlay_item.opacity() if self.overlay_item.isVisible() else 0.
        self.overlay_fade.stop()
        self.overlay_hiding = not showing
        self.overlay_fade.setDuration(HEATMAP_FADE_IN_MS if showing else WorkspaceLoading.FADE_IN_MS)
        self.overlay_fade.setStartValue(start)
        self.overlay_fade.setEndValue(self.overlay_opacity if showing else 0.)
        self.overlay_item.setOpacity(start)
        self.overlay_item.setVisible(True)
        self.overlay_fade.start()

    def finish_overlay_fade(self):
        if self.overlay_hiding:
            self.overlay_hiding = False
            self.overlay_item.setVisible(False)
        self.overlay_item.setOpacity(self.overlay_opacity)

    def fit_scale(self):
        """The zoom (as a scale) at which the whole image fits the view, or None
        without an image. It is the furthest the view zooms out."""
        # Qt's fitInView leaves a 2 px margin inside the viewport; match it.
        rect,viewport = self.item.boundingRect(),self.viewport().rect().adjusted(2,2,-2,-2)
        if rect.isEmpty() or viewport.isEmpty():
            return None
        return min(viewport.width()/rect.width(),viewport.height()/rect.height())

    def below_fit(self,scale):
        """Whether scale would show the image smaller than Fit."""
        fit = self.fit_scale()
        return fit is not None and scale < fit*(1-1e-6)

    def fit(self,animate=False):
        """Show the whole image. animate: glide there from the current zoom (a Fit the
        user chose); otherwise at once, as layout changes and new images do."""
        self.zoom_point = None
        self.glide_percentage = None   # a zoom glide under way lands on Fit instead
        if (animate and self.zoomed_in() and self.isVisible() and not self.frozen
                and self.fit_scale() is not None):
            start = (self.transform().m11(),self.mapToScene(self.viewport().rect().center()))
            end = (self.fit_scale(),self.item.sceneBoundingRect().center())
            self.auto_fit = True
            self.follow_fit()          # the Fit button and the image card follow at once
            self.glide(start,end,None,FIT_MS)
            return
        self.auto_fit = True
        self.follow_fit()
        self.fit_to_viewport()
        # Refit after pending layout and scrollbar changes have settled.
        self.fit_timer.start(0)

    def glide(self,start,end,percentage,duration):
        """Move from start to end ((scale, centre) each) over duration ms; land on Fit
        (percentage None) or on that zoom."""
        self.fit_timer.stop()
        self.fit_motion.stop()
        self.fit_path = (start,end)
        self.glide_percentage = percentage
        self.fit_motion.setDuration(duration)
        self.fit_motion.start()

    def zoom_to(self,percentage,animate=True):
        """Zoom to percentage on the place the user clicked (zoom_point), else on the
        centre, as set_zoom_percentage; animate: glide there, as Fit does."""
        if self.item.pixmap().isNull() or not np.isfinite(percentage) or not .1 <= percentage <= 10000:
            return
        if self.below_fit(percentage/100):
            self.fit(animate=animate)   # never smaller than the whole image
            return
        self.stop_fit_motion()
        if not animate or not self.isVisible() or self.frozen:
            self.set_zoom_percentage(percentage)
            return
        here = self.mapToScene(self.viewport().rect().center())
        place = self.zoom_point if self.zoom_point is not None else here
        self.auto_fit = False
        self.follow_fit()
        self.glide((self.transform().m11(),here),(percentage/100,place),percentage,ZOOM_MS)

    def set_zoom_percentage(self,percentage):
        if self.item.pixmap().isNull() or not np.isfinite(percentage) or not .1 <= percentage <= 10000:
            return
        self.stop_fit_motion()
        if self.below_fit(percentage/100):
            # Never smaller than the whole image: Fit is as far out as the view goes.
            self.fit()
            return
        self.auto_fit = False
        self.follow_fit()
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

    def from_touchpad(self,event):
        """Whether a wheel event comes from a touchpad rather than a mouse wheel.
        Windows reports both as wheel events: a mouse wheel moves in whole
        120-unit notches, while touchpads send small or pixel-precise steps."""
        return touchpad_scroll(event,self)

    def wheelEvent(self,event):
        """Mouse wheel zooms; touchpad scrolling pans and zooms with Ctrl.
        Shift pans horizontally with either."""
        self.activated.emit()
        self.stop_fit_motion()
        modifiers = event.modifiers()
        touchpad = self.from_touchpad(event)
        if not modifiers & C.Qt.ControlModifier and (touchpad or modifiers & C.Qt.ShiftModifier):
            # Touchpads can provide precise pixel deltas in both directions.
            # Fall back to wheel steps on devices that supply angle deltas.
            delta = event.pixelDelta()
            if delta.isNull():
                angle = event.angleDelta()
                delta = C.QPoint(round(angle.x()/120*self.horizontalScrollBar().singleStep()*3),
                                 round(angle.y()/120*self.verticalScrollBar().singleStep()*3))
            if modifiers & C.Qt.ShiftModifier and delta.x() == 0:
                delta = C.QPoint(delta.y(),0)
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value()-delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value()-delta.y())
            event.accept()
            return
        if not self.zoom_enabled or event.angleDelta().y() == 0:
            event.accept()
            return
        # One mouse notch zooms by 1.2; touchpad steps zoom in proportion to their size.
        factor = 1.2**(event.angleDelta().y()/120)
        if factor < 1 and self.below_fit(self.transform().m11()*factor):
            # Zooming out stops at Fit, where the whole image shows.
            if not self.auto_fit:
                self.fit()
            event.accept()
            return
        if .001 < self.transform().m11()*factor < 100:
            self.auto_fit = False
            self.follow_fit()
            self.fit_timer.stop()
            self.scale(factor,factor)
            if not self.item.pixmap().isNull():
                self.zoom_changed.emit(self.transform().m11()*100)
                self.navigation_changed.emit()
        event.accept()
