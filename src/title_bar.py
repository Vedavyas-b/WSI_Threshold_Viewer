"""Window title bars in the app's colours. Windows 11 (build 22000+) honours the
colours; Windows 10 and other systems ignore them and keep their own."""
import sys

from ui_theme import is_dark, shade

# DWM window attributes for the frame Windows draws around each window.
DWMWA_USE_IMMERSIVE_DARK_MODE = 20   # light caption buttons (minimise, close) in dark mode
DWMWA_BORDER_COLOR = 34
DWMWA_CAPTION_COLOR = 35
DWMWA_TEXT_COLOR = 36

# The toolbar's colour to join it, its border and the app's text (light; dark via shade).
CAPTION = '#ffffff'
BORDER = '#e2e8f0'
TEXT = '#1d2939'


def colorref(color):
    """#rrggbb as a Windows COLORREF, which stores the channels as 0x00bbggrr."""
    red,green,blue = (int(color[i:i+2],16) for i in (1,3,5))
    return red | green<<8 | blue<<16


def paint_title_bar(window):
    """Colour the title bar and border of a top-level window. Never raises: a
    failure only leaves the system's own colours in place."""
    if sys.platform != 'win32':
        return
    import ctypes
    from ctypes import wintypes
    try:
        set_attribute = ctypes.WinDLL('dwmapi').DwmSetWindowAttribute
    except (OSError,AttributeError):
        return
    set_attribute.argtypes = [wintypes.HWND,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD]
    set_attribute.restype = ctypes.c_long   # an HRESULT; older Windows rejects these attributes
    handle = wintypes.HWND(int(window.winId()))
    dark = wintypes.DWORD(int(is_dark()))   # 0, Windows' own default, in light mode
    set_attribute(handle,DWMWA_USE_IMMERSIVE_DARK_MODE,ctypes.byref(dark),ctypes.sizeof(dark))
    for attribute,color in ((DWMWA_CAPTION_COLOR,CAPTION),(DWMWA_TEXT_COLOR,TEXT),
                            (DWMWA_BORDER_COLOR,BORDER)):
        value = wintypes.DWORD(colorref(shade(color)))
        set_attribute(handle,attribute,ctypes.byref(value),ctypes.sizeof(value))


class PaintedTitleBar:
    """Mix in before a Qt window class to colour its title bar each time it is shown."""
    def showEvent(self,event):
        super().showEvent(event)
        paint_title_bar(self)
