"""Caption bands for saved PNGs: each image gets two lines above it, its name and
its results (anomaly score and percentage, thresholds)."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G

TITLE_COLOR = '#1d2939'
NAME_COLOR = '#64748b'
LABEL_COLOR = '#64748b'
VALUE_COLOR = '#1d2939'
DOT_COLOR = '#94a3b8'
LINE_COLOR = '#cbd5e1'


def captioned(panels):
    """Place panels side by side, each under a white band with a two-line caption.

    panels: [(image, title, items or None[, name or None])], RGB uint8 arrays.
    Line one is the title in bold (the image's own title, or its WSI name), followed
    in grey by name (the WSI name, when a title replaces it). Line two, as large as
    the title, lists items, (label, value) pairs such as ('Anomaly score', '0.0511'):
    grey labels, bold values, separated by dots. Text scales with the shortest image
    side, so every side's caption has the same size; on an image too narrow for its
    results, line two is cut short with an ellipsis. Shorter images are padded with
    white at the bottom.
    """
    panels = [tuple(panel) + (None,)*(4-len(panel)) for panel in panels]
    widths = [image.shape[1] for image,*_ in panels]
    shortest_side = min(min(image.shape[:2]) for image,*_ in panels)
    title_px = max(14,round(shortest_side*.02))
    pad = max(8,round(title_px*.7))
    title_font = font(title_px,G.QFont.DemiBold)
    name_font = font(title_px,G.QFont.Normal)
    # Line two as large as the title, so it depends only on the image size.
    label_font,value_font = name_font,font(title_px,G.QFont.DemiBold)
    gap = round(pad*.45)
    title_height = G.QFontMetrics(title_font).height()
    line_height = G.QFontMetrics(value_font).height()
    has_items = any(items for _,_,items,_ in panels)
    line_top = pad + title_height + gap
    band = pad + title_height + (gap + line_height if has_items else 0) + pad
    spacing = pad if len(panels) > 1 else 0
    width = sum(widths) + spacing*(len(panels)-1)
    height = band + max(image.shape[0] for image,*_ in panels)
    canvas = np.full((height,width,3),255,np.uint8)

    text = G.QImage(width,band,G.QImage.Format_RGB888)
    text.fill(C.Qt.white)
    painter = G.QPainter(text)
    painter.setRenderHint(G.QPainter.TextAntialiasing)
    x = 0
    for (image,title,items,name),panel_width in zip(panels,widths):
        canvas[band:band+image.shape[0],x:x+panel_width] = image
        inner = max(0,panel_width-2*pad)
        right = x+pad+inner
        # Line one: the title, then the WSI name in grey when the title replaced it.
        cursor = draw(painter,title or '',title_font,TITLE_COLOR,x+pad,pad,right,title_height,C.Qt.ElideMiddle)
        if name:
            cursor = draw(painter,'  '+name,name_font,NAME_COLOR,cursor,pad,right,title_height,C.Qt.ElideMiddle)
        # Line two: label value · label value ...
        cursor = x+pad
        space = G.QFontMetrics(label_font).horizontalAdvance(' ')
        for index,(label,value) in enumerate(items or ()):
            if index:
                cursor = draw(painter,' · ',label_font,DOT_COLOR,cursor+space,line_top,right,line_height)+space
            cursor = draw(painter,label+' ',label_font,LABEL_COLOR,cursor,line_top,right,line_height)
            cursor = draw(painter,value,value_font,VALUE_COLOR,cursor,line_top,right,line_height)
        # A thin line separates the caption from its image.
        painter.fillRect(C.QRect(x,band-1,panel_width,1),G.QColor(LINE_COLOR))
        x += panel_width + spacing
    painter.end()
    canvas[:band] = qimage_array(text)
    return canvas


def draw(painter,value,face,color,left,top,right,height,elide=C.Qt.ElideRight):
    """value from left, cut short with … before right; returns where it ends."""
    metrics = G.QFontMetrics(face)
    shown = metrics.elidedText(value,elide,max(0,right-left))
    if shown:
        painter.setFont(face)
        painter.setPen(G.QColor(color))
        painter.drawText(C.QRect(left,top,max(0,right-left),height),C.Qt.AlignLeft | C.Qt.AlignVCenter,shown)
    return left+metrics.horizontalAdvance(shown)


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
