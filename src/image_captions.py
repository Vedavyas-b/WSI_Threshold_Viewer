"""Caption bands for saved PNGs: each image gets its heading, details and inputs above it."""
import numpy as np
from PySide6 import QtCore as C, QtGui as G

TITLE_COLOR = '#1d2939'
SUBTITLE_COLOR = '#475569'
NOTE_COLOR = '#64748b'
LINE_COLOR = '#cbd5e1'


def captioned(panels):
    """Place panels side by side, each under a white band with its caption.

    panels: [(image, title, subtitle or None[, note or None])], RGB uint8 arrays.
    The title is the heading (the image's own title, or its WSI name); the subtitle
    holds the WSI name and thresholds; the note, in smaller grey text, the inputs.
    Text scales with the shortest image side, so a wide slide does not get an
    oversized heading and every side's caption has the same size; shorter images
    are padded with white at the bottom.
    """
    panels = [tuple(panel) + (None,)*(4-len(panel)) for panel in panels]
    widths = [image.shape[1] for image,*_ in panels]
    shortest_side = min(min(image.shape[:2]) for image,*_ in panels)
    title_px = max(14,round(shortest_side*.02))
    title_font = font(title_px,G.QFont.DemiBold)
    subtitle_font = font(max(11,round(title_px*.72)),G.QFont.Normal)
    note_font = font(max(10,round(title_px*.6)),G.QFont.Normal)
    pad = max(8,round(title_px*.7))
    gap = round(pad*.35)
    title_height = G.QFontMetrics(title_font).height()
    subtitle_height = G.QFontMetrics(subtitle_font).height()
    note_height = G.QFontMetrics(note_font).height()
    has_subtitle = any(subtitle for _,_,subtitle,_ in panels)
    has_note = any(note for *_,note in panels)
    subtitle_top = pad + title_height + gap
    note_top = subtitle_top + (subtitle_height + gap if has_subtitle else 0)
    band = (pad + title_height + (gap + subtitle_height if has_subtitle else 0)
            + (gap + note_height if has_note else 0) + pad)
    spacing = pad if len(panels) > 1 else 0
    width = sum(widths) + spacing*(len(panels)-1)
    height = band + max(image.shape[0] for image,*_ in panels)
    canvas = np.full((height,width,3),255,np.uint8)

    text = G.QImage(width,band,G.QImage.Format_RGB888)
    text.fill(C.Qt.white)
    painter = G.QPainter(text)
    painter.setRenderHint(G.QPainter.TextAntialiasing)
    x = 0
    for (image,title,subtitle,note),panel_width in zip(panels,widths):
        canvas[band:band+image.shape[0],x:x+panel_width] = image
        inner = max(0,panel_width-2*pad)
        for value,face,color,top,line_height,elide in (
                (title,title_font,TITLE_COLOR,pad,title_height,C.Qt.ElideMiddle),
                (subtitle,subtitle_font,SUBTITLE_COLOR,subtitle_top,subtitle_height,C.Qt.ElideRight),
                (note,note_font,NOTE_COLOR,note_top,note_height,C.Qt.ElideMiddle)):
            if value:
                painter.setFont(face)
                painter.setPen(G.QColor(color))
                painter.drawText(C.QRect(x+pad,top,inner,line_height),C.Qt.AlignLeft | C.Qt.AlignVCenter,
                                 G.QFontMetrics(face).elidedText(value,elide,inner))
        # A thin line separates the caption from its image.
        painter.fillRect(C.QRect(x,band-1,panel_width,1),G.QColor(LINE_COLOR))
        x += panel_width + spacing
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
