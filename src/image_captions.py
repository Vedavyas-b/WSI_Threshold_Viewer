"""Caption bands for saved PNGs: each image gets its WSI name and thresholds above it."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G

TITLE_COLOR = '#1d2939'
SUBTITLE_COLOR = '#475569'
LINE_COLOR = '#cbd5e1'


def captioned(panels):
    """Place panels side by side, each under a white band with its caption.

    panels: [(image, title, subtitle or None)], RGB uint8 arrays. Text scales
    with the shortest image side, so a wide slide does not get an oversized
    heading and every side's caption has the same size; shorter images are
    padded with white at the bottom.
    """
    widths = [image.shape[1] for image,_,_ in panels]
    shortest_side = min(min(image.shape[:2]) for image,_,_ in panels)
    title_px = max(14,round(shortest_side*.02))
    title_font = font(title_px,G.QFont.DemiBold)
    subtitle_font = font(max(11,round(title_px*.72)),G.QFont.Normal)
    pad = max(8,round(title_px*.7))
    title_height = G.QFontMetrics(title_font).height()
    subtitle_height = G.QFontMetrics(subtitle_font).height()
    has_subtitle = any(subtitle for _,_,subtitle in panels)
    band = pad + title_height + (round(pad*.35) + subtitle_height if has_subtitle else 0) + pad
    gap = pad if len(panels) > 1 else 0
    width = sum(widths) + gap*(len(panels)-1)
    height = band + max(image.shape[0] for image,_,_ in panels)
    canvas = np.full((height,width,3),255,np.uint8)

    text = G.QImage(width,band,G.QImage.Format_RGB888)
    text.fill(C.Qt.white)
    painter = G.QPainter(text)
    painter.setRenderHint(G.QPainter.TextAntialiasing)
    x = 0
    for (image,title,subtitle),panel_width in zip(panels,widths):
        canvas[band:band+image.shape[0],x:x+panel_width] = image
        inner = max(0,panel_width-2*pad)
        painter.setFont(title_font)
        painter.setPen(G.QColor(TITLE_COLOR))
        painter.drawText(C.QRect(x+pad,pad,inner,title_height),C.Qt.AlignLeft | C.Qt.AlignVCenter,
                         G.QFontMetrics(title_font).elidedText(title,C.Qt.ElideMiddle,inner))
        if subtitle:
            painter.setFont(subtitle_font)
            painter.setPen(G.QColor(SUBTITLE_COLOR))
            top = pad + title_height + round(pad*.35)
            painter.drawText(C.QRect(x+pad,top,inner,subtitle_height),C.Qt.AlignLeft | C.Qt.AlignVCenter,
                             G.QFontMetrics(subtitle_font).elidedText(subtitle,C.Qt.ElideRight,inner))
        # A thin line separates the caption from its image.
        painter.fillRect(C.QRect(x,band-1,panel_width,1),G.QColor(LINE_COLOR))
        x += panel_width + gap
    painter.end()
    canvas[:band] = qimage_array(text)
    return canvas


def font(pixels,weight):
    value = G.QFont('Segoe UI')
    value.setPixelSize(pixels)
    value.setWeight(weight)
    return value


def qimage_array(image):
    """An RGB888 QImage as an (h, w, 3) array; rows may carry padding bytes."""
    width,height = image.width(),image.height()
    data = np.frombuffer(image.constBits(),np.uint8,count=image.sizeInBytes())
    return data.reshape(height,image.bytesPerLine())[:,:width*3].reshape(height,width,3)
