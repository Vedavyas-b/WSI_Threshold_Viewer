"""Collection indicators drawn for the exact size and screen scaling.

Source: KNN Distance Explorer, src/native_controls.py (same author, Vedavyas;
internal project, no third-party licence).
"""
import math
from PySide6 import QtCore as C, QtGui as G

SUCCESS_COLOR = "#1a8f4a"
WARNING_COLOR = "#b7791f"
PENDING_COLOR = "#0f7e87"   # the app's teal: chosen, not loaded yet (not a warning)


def _draw_pending_dot(painter, side, color, offset=0.):
    """●: a filled dot half the box wide, centred in it; offset moves it down."""
    painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
    painter.setPen(C.Qt.PenStyle.NoPen)
    painter.setBrush(G.QColor(color))
    radius = side * .25
    painter.drawEllipse(C.QPointF(side / 2, side / 2 + offset), radius, radius)


def _draw_alert_icon(painter, side, color):
    """⚠: a rounded triangle with "!", in the same line widths as the ring icons."""
    painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
    line = max(1.5, side * .09)
    outline = G.QPen(G.QColor(color), line)
    outline.setJoinStyle(C.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(outline)
    painter.setBrush(C.Qt.BrushStyle.NoBrush)
    inset = line / 2 + side * .02
    # Equal space above and below, so the triangle is centred in its box like a ring.
    top, bottom = inset + side * .05, side - inset - side * .05
    painter.drawPolygon(G.QPolygonF([C.QPointF(side * .5, top),
                                     C.QPointF(side - inset, bottom),
                                     C.QPointF(inset, bottom)]))
    pen = G.QPen(G.QColor(color), max(1.8, side * .13))
    pen.setCapStyle(C.Qt.PenCapStyle.RoundCap)
    painter.setPen(pen)
    painter.drawLine(C.QPointF(side * .5, side * .40), C.QPointF(side * .5, side * .60))
    dot = pen.widthF() * .62
    painter.setPen(C.Qt.PenStyle.NoPen)
    painter.setBrush(G.QColor(color))
    painter.drawEllipse(C.QPointF(side * .5, side * .75), dot, dot)


def _draw_reload_icon(painter, side, color):
    """A clockwise open circle with an arrowhead, sized like the other hints."""
    painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
    width = max(1.5, side * .10)
    pen = G.QPen(G.QColor(color), width)
    pen.setCapStyle(C.Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(C.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(C.Qt.BrushStyle.NoBrush)
    inset = width / 2 + side * .08
    circle = C.QRectF(inset, inset, side - 2 * inset, side - 2 * inset)
    painter.drawArc(circle, 45 * 16, -300 * 16)
    angle = math.radians(105)  # endpoint of the clockwise arc
    radius = circle.width() / 2
    tip = C.QPointF(side / 2 + radius * math.cos(angle),
                    side / 2 - radius * math.sin(angle))
    direction = C.QPointF(math.sin(angle), math.cos(angle))
    back = tip - direction * (side * .19)
    wing = C.QPointF(-direction.y(), direction.x()) * (side * .10)
    painter.drawPolyline(G.QPolygonF([back + wing, tip, back - wing]))


def _draw_ring_icon(painter, side, kind, color):
    if kind == "alert":
        _draw_alert_icon(painter, side, color)
        return
    if kind == "reload":
        _draw_reload_icon(painter, side, color)
        return
    if kind == "pending":
        _draw_pending_dot(painter, side, color)
        return
    painter.setRenderHint(G.QPainter.RenderHint.Antialiasing)
    ring = max(1.5, side * .09)                 # ring line never thinner than 1.5 px
    inset = ring / 2 + side * .02
    painter.setPen(G.QPen(G.QColor(color), ring))
    painter.setBrush(C.Qt.BrushStyle.NoBrush)
    painter.drawEllipse(C.QRectF(inset, inset, side - 2 * inset, side - 2 * inset))
    pen = G.QPen(G.QColor(color), max(1.8, side * .13))
    pen.setCapStyle(C.Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(C.Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    if kind == "success":                       # tick: 3 points, as fractions of the size
        tick = G.QPainterPath(C.QPointF(side * .30, side * .52))
        tick.lineTo(C.QPointF(side * .44, side * .66))
        tick.lineTo(C.QPointF(side * .71, side * .37))
        painter.drawPath(tick)
    elif kind == "info":                        # "i": a round dot above a line
        painter.drawLine(C.QPointF(side * .5, side * .46), C.QPointF(side * .5, side * .72))
        dot = pen.widthF() * .62
        painter.setPen(C.Qt.PenStyle.NoPen)
        painter.setBrush(G.QColor(color))
        painter.drawEllipse(C.QPointF(side * .5, side * .29), dot, dot)
    else:                                       # "!": a line plus a round dot
        painter.drawLine(C.QPointF(side * .5, side * .28), C.QPointF(side * .5, side * .54))
        dot = pen.widthF() * .62
        painter.setPen(C.Qt.PenStyle.NoPen)
        painter.setBrush(G.QColor(color))
        painter.drawEllipse(C.QPointF(side * .5, side * .71), dot, dot)


class _RingIconEngine(G.QIconEngine):
    def __init__(self, kind, color):
        super().__init__()
        self.kind, self.color = kind, color

    def paint(self, painter, rect, mode, state):
        painter.save()
        painter.translate(rect.topLeft())
        _draw_ring_icon(painter, min(rect.width(), rect.height()), self.kind, self.color)
        painter.restore()

    def scaledPixmap(self, size, mode, state, scale):
        side = max(1, round(min(size.width(), size.height()) * scale))  # real screen pixels
        pixmap = G.QPixmap(side, side)
        pixmap.fill(C.Qt.GlobalColor.transparent)
        painter = G.QPainter(pixmap)
        _draw_ring_icon(painter, side, self.kind, self.color)
        painter.end()
        pixmap.setDevicePixelRatio(scale)       # tell Qt not to stretch it
        return pixmap

    def pixmap(self, size, mode, state):
        return self.scaledPixmap(size, mode, state, 1.0)

    def clone(self):
        return _RingIconEngine(self.kind, self.color)


def ring_icon(kind, color=None):
    """QIcon: "success" (green tick), "warning" (amber !), "alert" (amber ⚠ triangle)
    "reload" (amber circular arrow), "pending" (teal dot), or "info" (an i; give its color)."""
    default = {"success": SUCCESS_COLOR, "pending": PENDING_COLOR}.get(kind, WARNING_COLOR)
    return G.QIcon(_RingIconEngine(kind, color or default))


def ring_pixmap(kind, size, color=None, screen=None):
    """Pixmap for a QLabel, sharp for the scaling of screen (default: the primary screen)."""
    screen = screen or G.QGuiApplication.primaryScreen()
    ratio = screen.devicePixelRatio() if screen else 1.0
    return ring_icon(kind, color).pixmap(C.QSize(size, size), ratio)


def dot_pixmap(size, offset=0., screen=None):
    """The pending dot for a QLabel of size × size, moved down by offset (logical
    pixels, rounded to whole screen pixels so its edge stays sharp)."""
    screen = screen or G.QGuiApplication.primaryScreen()
    ratio = screen.devicePixelRatio() if screen else 1.0
    side = max(1, round(size * ratio))
    pixmap = G.QPixmap(side, side)
    pixmap.fill(C.Qt.GlobalColor.transparent)
    painter = G.QPainter(pixmap)
    _draw_pending_dot(painter, side, PENDING_COLOR, round(offset * ratio))
    painter.end()
    pixmap.setDevicePixelRatio(ratio)
    return pixmap
