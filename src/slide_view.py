"""The slide image view: base image and heatmap layers, zoom, fit, pan and the notice card."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W


class SlideView(W.QGraphicsView):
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
        self.setDragMode(W.QGraphicsView.ScrollHandDrag)
        self.setTransformationAnchor(W.QGraphicsView.AnchorUnderMouse)
        # Compare changes viewport sizes, including deferred header/scrollbar
        # layout. Keep the viewed location centred through every resize.
        self.setResizeAnchor(W.QGraphicsView.AnchorViewCenter)
        self.setRenderHint(G.QPainter.SmoothPixmapTransform)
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

    def focusInEvent(self,event):
        super().focusInEvent(event)
        self.activated.emit()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.sidebar_center is not None and not self.auto_fit and not self.item.pixmap().isNull():
            self.restore_sidebar_center()
        # A frozen view (while Compare changes the layout) refits once when it thaws.
        if getattr(self,'auto_fit',False) and not getattr(self,'frozen',False):
            self.fit_timer.start(0)

    def showEvent(self,event):
        super().showEvent(event)
        if self.auto_fit and not self.frozen:
            self.fit_timer.start(0)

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

    def fit_to_viewport(self):
        if self.frozen or not self.auto_fit or self.item.pixmap().isNull():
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
