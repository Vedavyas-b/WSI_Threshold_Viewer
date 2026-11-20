"""The slide image view: base image and heatmap layers, zoom, fit, pan and the notice card."""
import time
import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from uuid import uuid4


class SlideView(W.QGraphicsView):
    zoom_changed = C.Signal(float)
    navigation_changed = C.Signal()
    activated = C.Signal()
    # A wheel step shortly after a touchpad step still counts as touchpad, so a
    # fast two-finger flick that happens to send a whole notch keeps panning.
    TOUCHPAD_MEMORY = .3   # seconds
    last_touchpad_scroll = float('-inf')

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(False)
        self.setObjectName('slideView')
        self.viewport().setObjectName('slideViewport')
        self.setFrameShape(W.QFrame.NoFrame)
        # Keep Qt's scroll ranges for drag/wheel navigation without visible bars.
        self.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.setBackgroundBrush(G.QColor('#e2e8f0'))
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
        self.setDragMode(W.QGraphicsView.ScrollHandDrag)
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
        if self.wsi_source is None or self.detail_error or not self.isVisible() or self.frozen:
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

    def fit_to_viewport(self):
        if self.frozen or not self.auto_fit or self.item.pixmap().isNull():
            return
        self.fitInView(self.item,C.Qt.KeepAspectRatio)
        self.zoom_changed.emit(self.transform().m11()*100)
        self.navigation_changed.emit()

    def mousePressEvent(self,event):
        self.activated.emit()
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
                    self.navigation_changed.emit()
            self.zoom_press_position = None
        super().mouseReleaseEvent(event)

    def paintEvent(self,event):
        if self.frozen:
            return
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
        elif self.detail_error or self.detail_notice:
            painter = G.QPainter(self.viewport())
            painter.fillRect(C.QRect(8,8,min(self.viewport().width()-16,480),36),G.QColor('#fff4d6'))
            painter.setPen(G.QColor('#624600'))
            painter.drawText(C.QRect(16,8,self.viewport().width()-32,36),C.Qt.AlignVCenter,
                             self.detail_error or self.detail_notice)
            painter.end()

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
        self.clear_overlay()
        self.scene().setSceneRect(C.QRectF())
        self.viewport().update()

    def clear_overlay(self):
        self.overlay_item.setPixmap(G.QPixmap())
        self.overlay_source = None
        self.set_overlay_visible(False)

    def cache_overlay(self,layer,visible,pixmap=None):
        """Show an RGBA heatmap layer (engine.render_layer) over the image. Convert it
        only when the layer changed; pixmap shares an existing conversion."""
        if layer is not self.overlay_source or self.overlay_item.pixmap().isNull():
            self.overlay_item.setPixmap(pixmap if pixmap is not None else self.pixmap_from(layer))
            self.overlay_source = layer
        self.set_overlay_visible(visible)

    def set_overlay_opacity(self,opacity):
        """Qt blends the layer over the image while drawing, and only the visible
        part: changing opacity needs no new render and no pixmap conversion."""
        if self.overlay_item.opacity() != opacity:
            self.overlay_item.setOpacity(opacity)

    def set_overlay_visible(self,visible):
        # The layer is clear outside the tissue mask, so the image (and a WSI's
        # sharper tiles) always stays drawn underneath it.
        self.overlay_item.setVisible(visible and not self.overlay_item.pixmap().isNull())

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

    def from_touchpad(self,event):
        """Whether a wheel event comes from a touchpad rather than a mouse wheel.
        Windows reports both as wheel events: a mouse wheel moves in whole
        120-unit notches, while touchpads send small or pixel-precise steps."""
        device = event.device()
        angle = event.angleDelta()
        touchpad = ((device is not None and device.type() == G.QInputDevice.DeviceType.TouchPad)
                    or not event.pixelDelta().isNull() or event.phase() != C.Qt.NoScrollPhase
                    or angle.x() != 0 or angle.y() % 120 != 0)
        now = time.monotonic()
        if touchpad:
            self.last_touchpad_scroll = now
        return touchpad or now-self.last_touchpad_scroll < self.TOUCHPAD_MEMORY

    def wheelEvent(self,event):
        """Mouse wheel zooms; touchpad scrolling pans and zooms with Ctrl.
        Shift pans horizontally with either."""
        self.activated.emit()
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
        if .001 < self.transform().m11()*factor < 100:
            self.auto_fit = False
            self.fit_timer.stop()
            self.scale(factor,factor)
            if not self.item.pixmap().isNull():
                self.zoom_changed.emit(self.transform().m11()*100)
                self.navigation_changed.emit()
        event.accept()
