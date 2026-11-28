"""Small reusable widgets: the toggle switch, number and threshold fields, and the bottom notice."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
from ui_theme import is_dark, shade, themed
import math
import time

# A wheel step shortly after a touchpad step still counts as touchpad, so a
# fast two-finger flick that happens to send a whole notch is treated the same.
TOUCHPAD_MEMORY = .3   # seconds


def touchpad_scroll(event,owner):
    """Whether a wheel event comes from a touchpad rather than a mouse wheel.
    Windows reports both as wheel events: a mouse wheel moves in whole 120-unit
    notches, while touchpads send small or pixel-precise steps. owner remembers
    when its last touchpad step came (last_touchpad_scroll)."""
    device = event.device()
    angle = event.angleDelta()
    touchpad = ((device is not None and device.type() == G.QInputDevice.DeviceType.TouchPad)
                or not event.pixelDelta().isNull() or event.phase() != C.Qt.NoScrollPhase
                or angle.x() != 0 or angle.y() % 120 != 0)
    now = time.monotonic()
    if touchpad:
        owner.last_touchpad_scroll = now
    return touchpad or now-getattr(owner,'last_touchpad_scroll',float('-inf')) < TOUCHPAD_MEMORY


def paint_panel_shadow(widget):
    """The soft shadow every dropdown draws in the six transparent pixels around
    its rounded panel, so all dropdowns look alike."""
    painter = G.QPainter(widget)
    painter.setRenderHint(G.QPainter.Antialiasing)
    painter.setPen(C.Qt.NoPen)
    panel = C.QRectF(widget.rect()).adjusted(6,6,-6,-6)
    for layer in range(4,0,-1):
        painter.setBrush(G.QColor(15,23,42,4+(4-layer)*2))
        painter.drawRoundedRect(panel.adjusted(-layer,-layer+1,layer,layer+2),8+layer,8+layer)
    painter.end()


class ToolbarMenu(W.QMenu):
    """A toolbar menu: root menus align below a button, submenus have a panel gap.

    It opens and closes at once. Fading a translucent menu window (its window
    opacity) made it blink on Windows as it appeared, so only the button's ▾
    turns. OPEN_MS and CLOSE_MS provide the arrow's base timings."""
    OPEN_MS,OPEN_CURVE = 160,C.QEasingCurve.OutCubic
    CLOSE_MS,CLOSE_CURVE = 120,C.QEasingCurve.InCubic
    PANEL_MARGIN = 6
    PANEL_GAP = 4

    def __init__(self,button,parent=None):
        super().__init__(parent)
        self.anchor_button = button
        self.setProperty('toolbarPopup',True)

    def showEvent(self,event):
        super().showEvent(event)
        button = self.anchor_button
        if button is None:
            parent_menu = self.parentWidget()
            if isinstance(parent_menu,W.QMenu) and self.screen() is not None:
                # Both windows include 6 px of transparent shadow margin.
                # Space the visible panels while retaining Qt's vertical placement.
                panel_margin,gap = self.PANEL_MARGIN,self.PANEL_GAP
                bounds = parent_menu.geometry()
                available = self.screen().availableGeometry().adjusted(8,8,-8,-8)
                right = bounds.right()+1-2*panel_margin+gap
                left = bounds.left()-self.width()+2*panel_margin-gap
                x = right if right+self.width() <= available.right()+1 else left
                x = max(available.left(),min(x,available.right()-self.width()+1))
                self.move(x,self.y())
            return
        # Six transparent pixels around the rounded panel hold the soft shadow.
        # Align the panel, rather than the shadow's outer edge, with the button.
        panel_margin = self.PANEL_MARGIN
        position = button.mapToGlobal(C.QPoint(-panel_margin,
                                               button.height()+self.PANEL_GAP-panel_margin))
        screen = button.screen()
        if screen is not None:
            available = screen.availableGeometry().adjusted(8,8,-8,-8)
            host = button.window()
            host_bounds = C.QRect(host.mapToGlobal(C.QPoint(0,0)),host.size()).adjusted(8,8,-8,-8)
            available = available.intersected(host_bounds)
            position.setX(max(available.left(),min(position.x(),available.right()-self.width()+1)))
            if position.y()+self.height() > available.bottom()+1:
                position.setY(button.mapToGlobal(C.QPoint(0,
                    -self.height()+panel_margin-self.PANEL_GAP)).y())
            position.setY(max(available.top(),position.y()))
        self.move(position)

    def paintEvent(self,event):
        if self.objectName() != 'exportMenu':
            paint_panel_shadow(self)
        super().paintEvent(event)


class DropdownArrow(C.QObject):
    """A small chevron (⌄) that turns to ⌃ while its dropdown is open, and back.
    By default it turns for SLOWER times the dropdown duration with a soft stop.
    Buttons can override the duration and easing without changing the dropdown."""
    SLOWER = 2.

    def __init__(self,widget,*,duration_ms=None,easing=C.QEasingCurve.OutCubic):
        super().__init__(widget)
        self.widget = widget
        self.duration_ms = duration_ms
        self.easing = easing
        self.angle = 0.
        self.timing = {True:140,False:110}   # replaced by follow() with the dropdown's own
        self.turn = C.QVariantAnimation(self)
        self.turn.valueChanged.connect(self.set_angle)

    def set_angle(self,angle):
        self.angle = float(angle)
        self.widget.update()

    def set_open(self,opened):
        target = 180. if opened else 0.
        # A popup can report closing twice (fade start, then hidden): never restart a turn.
        running = self.turn.state() == C.QAbstractAnimation.Running
        if (running and self.turn.endValue() == target) or (not running and self.angle == target):
            return
        self.turn.stop()
        self.turn.setDuration(self.duration_ms if self.duration_ms is not None
                              else round(self.timing[opened]*self.SLOWER))
        self.turn.setEasingCurve(self.easing)
        self.turn.setStartValue(self.angle)
        self.turn.setEndValue(target)
        self.turn.start()

    def follow(self,popup):
        """Turn with a popup that has aboutToShow and aboutToHide signals, timed by its own."""
        self.timing = {True:popup.OPEN_MS,False:popup.CLOSE_MS}
        popup.aboutToShow.connect(lambda:self.set_open(True))
        popup.aboutToHide.connect(lambda:self.set_open(False))
        if hasattr(popup,'closingStarted'):   # a fading popup: turn back as the fade starts
            popup.closingStarted.connect(lambda:self.set_open(False))

    def paint(self,painter,center,width,color):
        """An outline chevron width wide, centred on center, turned by the current angle."""
        height = width*.5
        painter.save()
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.translate(center)
        painter.rotate(self.angle)
        pen = G.QPen(G.QColor(shade(color)) if isinstance(color,str) else G.QColor(color),1.5)
        pen.setCapStyle(C.Qt.RoundCap)
        pen.setJoinStyle(C.Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(C.Qt.NoBrush)
        painter.drawPolyline(G.QPolygonF([C.QPointF(-width/2,-height/2),C.QPointF(0,height/2),
                                          C.QPointF(width/2,-height/2)]))
        painter.restore()


class SourceChip(W.QPushButton):
    """The button under a Compare side's WSI name saying where its files come from, a
    small version of Menu and Help: a grey prefix (Run, Files), the name (shortened in
    the middle when long; amber for a problem) and a chevron that turns while its menu
    is open. Its look comes from the #sourceChip style rule; the text is drawn here."""
    MAX_TEXT = 300
    # The same width on both sides (and in both windows) for the same text: never less
    # than its menu's longest item needs, wider only for a long run name.
    MIN_WIDTH = 240
    LEFT,GAP,RIGHT = 10,6,26   # padding before the prefix, after it, and the chevron's room
    ARROW_RIGHT = 13
    PREFIX_COLOR,TEXT_COLOR,WARNING_COLOR,ARROW_COLOR = '#94a3b8','#1d2939','#a16207','#64748b'

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName('sourceChip')
        self.setMinimumWidth(self.MIN_WIDTH)
        self.arrow = DropdownArrow(self)
        self.full_text,self.prefix,self.warning = '','',False

    def set_full_text(self,text,prefix='',warning=False):
        if (text,prefix,warning) != (self.full_text,self.prefix,self.warning):
            self.full_text,self.prefix,self.warning = text,prefix,warning
            self.setText(text.replace('&','&&'))   # for accessibility; drawn in paintEvent
            self.updateGeometry()
            self.update()
        self.fit_menu()

    def shown_text(self):
        return self.fontMetrics().elidedText(self.full_text,C.Qt.ElideMiddle,self.MAX_TEXT)

    def sizeHint(self):
        metrics = self.fontMetrics()
        prefix = metrics.horizontalAdvance(self.prefix)+self.GAP if self.prefix else 0
        width = self.LEFT+prefix+metrics.horizontalAdvance(self.shown_text())+self.RIGHT
        return C.QSize(width,super().sizeHint().height())

    def minimumSizeHint(self):
        return self.sizeHint()

    def fit_menu(self):
        """The chip and its menu share one width: the chip is at least as wide as the
        menu's items need (Manual inputs), and the menu as wide as the chip (a long run
        name). The menu's own 6 px shadow margins are outside the panel on each side."""
        # A fixed width, not the menu's measured one: that depends on when and in which
        # window the menu was styled, and gave the two sides different widths.
        self.menu_width = self.MIN_WIDTH
        self.setMinimumWidth(self.MIN_WIDTH)

    def fit_menu_width(self):
        """Fit the chip and all menu items inside the panel, including its margins."""
        self.fit_menu()
        menu = self.menu_panel
        # Release the previous opening's fixed size before measuring new run names.
        menu.setMinimumWidth(0)
        menu.setMaximumWidth(16777215)
        menu.ensurePolished()
        menu.setFixedWidth(max(self.width()+2*ToolbarMenu.PANEL_MARGIN,menu.sizeHint().width()))

    def paintEvent(self,event):
        option = W.QStyleOptionButton()
        self.initStyleOption(option)
        painter = W.QStylePainter(self)
        painter.drawControl(W.QStyle.CE_PushButtonBevel,option)   # background and border (#sourceChip)
        metrics = self.fontMetrics()
        baseline = self.height()/2+(metrics.ascent()-metrics.descent())/2
        x = float(self.LEFT)
        if self.prefix:
            painter.setPen(G.QColor(shade(self.PREFIX_COLOR)))
            painter.drawText(C.QPointF(x,baseline),self.prefix)
            x += metrics.horizontalAdvance(self.prefix)+self.GAP
        room = max(10,int(self.width()-x-self.RIGHT))
        painter.setPen(G.QColor(shade(self.WARNING_COLOR if self.warning else self.TEXT_COLOR)))
        painter.drawText(C.QPointF(x,baseline),metrics.elidedText(self.full_text,C.Qt.ElideMiddle,room))
        width = max(7.,metrics.capHeight()*.85)
        self.arrow.paint(painter,C.QPointF(self.width()-self.ARROW_RIGHT,baseline-metrics.capHeight()/2),
                         width,self.ARROW_COLOR)


class SourceDropdown(W.QFrame):
    """Live child panel: a modal file picker disables it without dismissing it.
    It fades and slides in below its button, and fades out the same way. Like
    Menu ▾ it has a soft shadow, arrow keys and Enter, and it closes when its
    button moves or disappears (sidebar scrolled or closed, another tab shown)."""
    aboutToShow = C.Signal()
    aboutToHide = C.Signal()
    closingStarted = C.Signal()   # the closing fade began (aboutToHide follows when it ends)
    OPEN_MS,OPEN_CURVE = 160,C.QEasingCurve.OutCubic
    CLOSE_MS,CLOSE_CURVE = 120,C.QEasingCurve.InCubic
    SLIDE = 6   # pixels travelled while opening; closing lifts by part of it
    # In the light colours; refresh_theme applies them in the current mode.
    STYLE = """
            SourceDropdown { background: transparent; border: none; }
            QFrame#sourceDropdownPanel { background: #ffffff; border: 1px solid #dce2ea; border-radius: 8px; }
            QPushButton { text-align: left; color: #1d2939; background: transparent;
                          border: none; border-radius: 6px; padding: 8px 24px 8px 14px; margin: 1px 0; }
            QPushButton:hover, QPushButton:focus { background: #eef6f7; color: #0b5f66; }
            QPushButton:disabled { color: #94a3b8; background: transparent; }
            QPushButton[pickerSelected="true"], QPushButton[pickerSelected="true"]:disabled {
                background: #eef6f7; color: #0b5f66;
            }
            QFrame#sourceDropdownLine { background: #e2e8f0; border: none; margin: 0; }
        """

    def refresh_theme(self):
        """Light or dark mode changed (ui_theme.apply_theme)."""
        self.setStyleSheet(themed(self.STYLE))

    def __init__(self,anchor,parent):
        super().__init__(parent)
        self.anchor = anchor
        self.picking = False
        self.picker_actions = ()
        self.active_action = None
        self.opened_at = None   # the button's place when opened
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.buttons = {}
        outer = W.QVBoxLayout(self)
        outer.setContentsMargins(6,6,6,6)
        self.panel = W.QFrame()
        self.panel.setObjectName('sourceDropdownPanel')
        outer.addWidget(self.panel)
        self.items = W.QVBoxLayout(self.panel)
        self.items.setContentsMargins(6,6,6,6)
        self.items.setSpacing(0)
        self.refresh_theme()
        self.effect = W.QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.effect)
        self.closing = False
        self.fade = C.QPropertyAnimation(self.effect,b'opacity',self)
        self.slide = C.QPropertyAnimation(self,b'pos',self)
        self.motion = C.QParallelAnimationGroup(self)
        self.motion.addAnimation(self.fade)
        self.motion.addAnimation(self.slide)
        self.motion.finished.connect(self.motion_finished)
        self.hide()

    def animate(self,opacity,position,duration,curve):
        self.motion.stop()
        for animation,start,end in ((self.fade,self.effect.opacity(),opacity),(self.slide,self.pos(),position)):
            animation.setDuration(duration)
            animation.setEasingCurve(curve)
            animation.setStartValue(start)
            animation.setEndValue(end)
        self.motion.start()

    def motion_finished(self):
        if self.closing:
            self.closing = False
            self.hide()

    def close_smoothly(self):
        """Fade out with a slight lift, then hide. Input is released at once."""
        if not self.isVisible() or self.closing:
            return
        self.closing = True
        self.closingStarted.emit()
        W.QApplication.instance().removeEventFilter(self)
        self.animate(0.,self.pos()-C.QPoint(0,self.SLIDE//2),self.CLOSE_MS,self.CLOSE_CURVE)

    def addAction(self,text):
        action = G.QAction(text,self)
        button = W.QPushButton(text,self.panel)
        self.buttons[action] = button
        self.items.addWidget(button)
        button.clicked.connect(lambda:self.activate(action))
        action.changed.connect(lambda:button.setEnabled(action.isEnabled()))
        return action

    def addSeparator(self):
        line = W.QFrame()
        line.setFixedHeight(1)
        line.setObjectName('sourceDropdownLine')   # coloured by STYLE
        self.items.addSpacing(5)
        self.items.addWidget(line)
        self.items.addSpacing(5)

    def set_selected_action(self,action):
        self.active_action = action
        for current,button in self.buttons.items():
            button.setProperty('pickerSelected',current is action)
            button.style().unpolish(button)
            button.style().polish(button)
            button.update()

    def activate(self,action):
        if not action.isEnabled() or self.picking:
            return
        action.trigger()
        if action not in self.picker_actions:
            self.close_smoothly()

    def paintEvent(self,event):
        paint_panel_shadow(self)
        super().paintEvent(event)

    def anchor_place(self):
        """Where the button sits in the window, or None while it is not shown."""
        if not self.anchor.isVisible():
            return None
        return self.anchor.mapTo(self.anchor.window(),C.QPoint())

    def popup(self):
        if self.picking:
            return
        self.motion.stop()
        self.closing = False
        host = self.anchor.window()
        if self.parentWidget() is not host:
            self.setParent(host)
        self.aboutToShow.emit()
        self.adjustSize()
        self.layout().activate()
        point = self.anchor.mapTo(host,C.QPoint(-6,self.anchor.height()-2))
        point.setX(max(0,min(point.x(),host.width()-self.width())))
        if point.y()+self.height() > host.height():
            point.setY(max(0,self.anchor.mapTo(host,C.QPoint(0,-self.height()+2)).y()))
        self.move(point-C.QPoint(0,self.SLIDE))
        self.effect.setOpacity(0.)
        self.show()
        self.anchor.setProperty('popupOpen',True)
        self.anchor.style().unpolish(self.anchor)
        self.anchor.style().polish(self.anchor)
        self.raise_()
        self.opened_at = self.anchor_place()
        W.QApplication.instance().installEventFilter(self)
        self.animate(1.,point,self.OPEN_MS,self.OPEN_CURVE)
        self.set_selected_action(None)
        self.setFocus(C.Qt.PopupFocusReason)

    def hideEvent(self,event):
        self.anchor.setProperty('popupOpen',False)
        self.anchor.style().unpolish(self.anchor)
        self.anchor.style().polish(self.anchor)
        self.set_selected_action(None)
        for button in self.buttons.values():
            button.clearFocus()
        self.motion.stop()
        self.closing = False
        W.QApplication.instance().removeEventFilter(self)
        self.aboutToHide.emit()
        super().hideEvent(event)

    def move_focus(self,step):
        """Arrow keys move through the enabled options, wrapping at either end."""
        options = [button for button in self.buttons.values() if button.isEnabled()]
        if not options:
            return
        current = W.QApplication.focusWidget()
        index = options.index(current)+step if current in options else (0 if step > 0 else -1)
        options[index%len(options)].setFocus(C.Qt.TabFocusReason)

    def eventFilter(self,watched,event):
        if self.isVisible() and not self.picking and not self.closing:
            kind = event.type()
            if kind == C.QEvent.KeyPress:
                key = event.key()
                if key == C.Qt.Key_Escape:
                    self.close_smoothly()
                    return True
                focus = W.QApplication.focusWidget()
                if focus is self or self.isAncestorOf(focus):
                    if key in (C.Qt.Key_Down,C.Qt.Key_Up):
                        self.move_focus(1 if key == C.Qt.Key_Down else -1)
                        return True
                    if key in (C.Qt.Key_Return,C.Qt.Key_Enter) and focus in self.buttons.values():
                        # Queued: a picker opens a modal dialog, which must not run inside this filter.
                        C.QTimer.singleShot(0,focus,focus.click)
                        return True
            # Follow the button: close once it moves or disappears.
            if (kind in (C.QEvent.Move,C.QEvent.Resize,C.QEvent.Hide)
                    and isinstance(watched,W.QWidget)
                    and (watched is self.anchor or watched.isAncestorOf(self.anchor))
                    and self.anchor_place() != self.opened_at):
                self.close_smoothly()
            if kind == C.QEvent.MouseButtonPress:
                point = event.globalPosition().toPoint()
                if not self.rect().contains(self.mapFromGlobal(point)):
                    self.close_smoothly()
                    return self.anchor.rect().contains(self.anchor.mapFromGlobal(point))
        return super().eventFilter(watched,event)


class DropdownToolButton(W.QToolButton):
    """A toolbar button whose ▾ follows its text and turns while its menu is open.
    The text and arrow are centred together."""
    GAP = 6
    ARROW_COLOR = '#1d2939'   # the toolbar buttons' text colour

    def __init__(self,text,parent=None):
        super().__init__(parent)
        self.setText(text)
        # The shared arrow timing matches Select Slide Sources (320 ms / 240 ms).
        self.arrow = DropdownArrow(self)

    def setMenu(self,menu):
        super().setMenu(menu)
        self.arrow.follow(menu)

    def arrow_width(self):
        return max(8.,self.fontMetrics().capHeight()*.9)

    def sizeHint(self):
        return super().sizeHint()+C.QSize(round(self.arrow_width())+self.GAP,0)

    def minimumSizeHint(self):
        return super().minimumSizeHint()+C.QSize(round(self.arrow_width())+self.GAP,0)

    def paintEvent(self,event):
        option = W.QStyleOptionToolButton()
        self.initStyleOption(option)
        text,option.text = option.text,''
        painter = W.QStylePainter(self)
        painter.drawComplexControl(W.QStyle.CC_ToolButton,option)
        width = self.arrow_width()
        shift = (width+self.GAP)/2
        label = W.QStyleOptionToolButton(option)
        label.text = text
        label.rect = option.rect.translated(-round(shift),0)
        painter.drawControl(W.QStyle.CE_ToolButtonLabel,label)
        metrics = self.fontMetrics()
        right = (self.width()+metrics.horizontalAdvance(text))/2-round(shift)
        # On the middle of the letters, like the symbol on Reload Collection.
        baseline = self.height()/2+(metrics.ascent()-metrics.descent())/2
        self.arrow.paint(painter,C.QPointF(right+self.GAP+width/2,baseline-metrics.capHeight()/2),
                         width,self.ARROW_COLOR)


class TabAddButton(W.QToolButton):
    """Draw the plus geometrically, independent of font baseline and glyph metrics."""
    def paintEvent(self,event):
        option = W.QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ''
        painter = W.QStylePainter(self)
        painter.drawComplexControl(W.QStyle.CC_ToolButton,option)
        painter.setRenderHint(G.QPainter.Antialiasing)
        pen = G.QPen(G.QColor(shade('#0f7e87' if self.underMouse() else '#64748b')),1.6)
        pen.setCapStyle(C.Qt.RoundCap)
        painter.setPen(pen)
        center = C.QRectF(self.rect()).center()
        painter.drawLine(center+C.QPointF(-5,0),center+C.QPointF(5,0))
        painter.drawLine(center+C.QPointF(0,-5),center+C.QPointF(0,5))


class FadingScrollBar(W.QScrollBar):
    """Fade only the narrow scrollbar paint, without caching the card behind it."""
    def __init__(self,parent):
        super().__init__(C.Qt.Vertical,parent)
        self.fade_opacity = 0.
        self.shown = False
        self.fade = C.QVariantAnimation(self)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.set_fade_opacity)
        self.fade.finished.connect(self.fade_finished)
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.hide()

    def set_fade_opacity(self,value):
        self.fade_opacity = float(value)
        self.update()

    def paintEvent(self,event):
        option = W.QStyleOptionSlider()
        self.initStyleOption(option)
        # Reuse Qt's slider geometry/hit testing, but draw the thumb directly:
        # transient platform scrollbar styles can suppress drawComplexControl
        # when the pointer is over the card rather than the narrow bar itself.
        thumb = self.style().subControlRect(W.QStyle.CC_ScrollBar,option,
                                            W.QStyle.SC_ScrollBarSlider,self)
        if thumb.isEmpty() or self.maximum() <= self.minimum():
            return
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setOpacity(self.fade_opacity)
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(G.QColor(shade('#94a3b8' if self.underMouse() or self.isSliderDown() else '#b8c5d4')))
        painter.drawRoundedRect(C.QRectF(thumb),2,2)
        painter.end()

    def set_shown(self,shown,immediate=False):
        if immediate:
            self.shown = bool(shown)
            self.fade.stop()
            self.set_fade_opacity(1. if shown else 0.)
            self.setAttribute(C.Qt.WA_TransparentForMouseEvents,not shown)
            self.setVisible(shown)
            return
        if shown == self.shown:
            return
        self.shown = bool(shown)
        self.fade.stop()
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents,not shown)
        if shown:
            self.show()
        self.fade.setStartValue(self.fade_opacity)
        self.fade.setEndValue(1. if shown else 0.)
        self.fade.setDuration(180 if shown else 160)
        self.fade.start()

    def fade_finished(self):
        if not self.shown:
            self.hide()


class SidebarCard(W.QFrame):
    """Fixed rounded card with scrolling contents and an inset hover scrollbar.

    Keep the real scroll area's bars hidden, but retain their range/wheel/focus
    handling. The overlay mirrors that range without taking layout space, so
    showing it never resizes fields or moves the card's rounded background.
    """
    BAR_WIDTH = 5
    BAR_INSET = 5
    EDGE_MARGIN = 10

    def __init__(self,content,parent=None):
        super().__init__(parent)
        self.setObjectName('sidebar')
        self.setAttribute(C.Qt.WA_StyledBackground)
        self.hovered = False
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0,self.EDGE_MARGIN,0,self.EDGE_MARGIN)
        self.scroll = W.QScrollArea()
        self.scroll.setObjectName('sidebarScroll')
        self.scroll.setFrameShape(W.QFrame.NoFrame)
        self.scroll.setWidgetResizable(True)
        self.scroll.setVerticalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.scroll.setHorizontalScrollBarPolicy(C.Qt.ScrollBarAlwaysOff)
        self.scroll.viewport().setAutoFillBackground(False)
        self.scroll.setWidget(content)
        content.setAutoFillBackground(False)
        layout.addWidget(self.scroll)
        self.bar = FadingScrollBar(self)
        self.bar.setObjectName('sidebarOverlayScroll')
        self.bar.setFixedWidth(self.BAR_WIDTH)
        self.bar.setAccessibleName('Sidebar content scroll')
        self.bar.hide()
        native = self.verticalScrollBar()
        native.rangeChanged.connect(self.sync_bar)
        native.valueChanged.connect(self.bar.setValue)
        self.bar.valueChanged.connect(native.setValue)
        self.bar.sliderReleased.connect(self.slider_released)
        self.scroll.viewport().installEventFilter(self)
        content.installEventFilter(self)

    def verticalScrollBar(self):
        return self.scroll.verticalScrollBar()

    def widget(self):
        return self.scroll.widget()

    def sync_bar(self,*_):
        native = self.verticalScrollBar()
        self.bar.setRange(native.minimum(),native.maximum())
        self.bar.setPageStep(native.pageStep())
        self.bar.setSingleStep(native.singleStep())
        self.bar.setValue(native.value())
        overflow = native.maximum() > native.minimum()
        self.bar.set_shown(overflow and self.isVisible()
                           and (self.hovered or self.bar.isSliderDown()),
                           immediate=not overflow or not self.isVisible())
        self.bar.raise_()

    def enterEvent(self,event):
        self.hovered = True
        self.sync_bar()
        super().enterEvent(event)

    def eventFilter(self,watched,event):
        if event.type() == C.QEvent.Enter and self.isVisible():
            self.hovered = True
            self.sync_bar()
        return super().eventFilter(watched,event)

    def showEvent(self,event):
        super().showEvent(event)
        self.hovered = self.rect().contains(self.mapFromGlobal(G.QCursor.pos()))
        C.QTimer.singleShot(0,self,self.sync_bar)

    def leaveEvent(self,event):
        self.hovered = False
        self.sync_bar()
        super().leaveEvent(event)

    def hideEvent(self,event):
        self.hovered = False
        self.bar.set_shown(False,immediate=True)
        super().hideEvent(event)

    def slider_released(self):
        self.hovered = self.rect().contains(self.mapFromGlobal(G.QCursor.pos()))
        self.sync_bar()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'bar'):
            self.bar.setGeometry(self.width()-self.BAR_INSET-self.BAR_WIDTH,
                                 self.EDGE_MARGIN,self.BAR_WIDTH,
                                 max(0,self.height()-2*self.EDGE_MARGIN))
            self.sync_bar()
            C.QTimer.singleShot(0,self,self.sync_bar)


class SidebarHandle(W.QToolButton):
    """The drawer's handle: a chevron drawn exactly in the middle of the button.
    A text arrow sits off centre and its weight changes with the font."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.pointing_right = True
        self.setAttribute(C.Qt.WA_Hover)

    def set_pointing_right(self,right):
        self.pointing_right = right
        self.update()

    def paintEvent(self,event):
        option = W.QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ''
        option.icon = G.QIcon()
        painter = W.QStylePainter(self)
        painter.drawComplexControl(W.QStyle.CC_ToolButton,option)   # background and border from the style sheet
        painter.setRenderHint(G.QPainter.Antialiasing)
        active = self.underMouse() or self.hasFocus()
        pen = G.QPen(G.QColor(shade('#0f7e87' if active else '#64748b')),1.75)
        pen.setCapStyle(C.Qt.RoundCap)
        pen.setJoinStyle(C.Qt.RoundJoin)
        painter.setPen(pen)
        center = C.QRectF(self.rect()).center()
        half_width,half_height = 2.5,5.
        tip = half_width if self.pointing_right else -half_width
        painter.drawPolyline([C.QPointF(center.x()-tip,center.y()-half_height),
                              C.QPointF(center.x()+tip,center.y()),
                              C.QPointF(center.x()-tip,center.y()+half_height)])


class SidebarDrawer(W.QWidget):
    """Slide a fixed-width sidebar by clipping it, leaving a handle to reopen it."""
    transition_started = C.Signal()
    transition_finished = C.Signal()
    HANDLE_WIDTH = 20
    HANDLE_HEIGHT = 44
    HANDLE_GAP = 6
    CONTENT_LEFT = HANDLE_WIDTH+HANDLE_GAP

    def __init__(self,content,parent=None):
        super().__init__(parent)
        self.content = content
        content.setParent(self)
        self.expanded = True
        self.expanded_width = self.CONTENT_LEFT+content.width()
        self.setFixedWidth(self.expanded_width)
        self.setSizePolicy(W.QSizePolicy.Fixed,W.QSizePolicy.Expanding)
        self.handle = SidebarHandle(self)
        self.handle.setObjectName('sidebarHandle')
        self.handle.setFixedSize(self.HANDLE_WIDTH,self.HANDLE_HEIGHT)
        self.handle.clicked.connect(self.toggle)
        self.animation = C.QVariantAnimation(self)
        self.animation.setDuration(200)
        self.animation.setEasingCurve(C.QEasingCurve.InOutCubic)
        self.animation.valueChanged.connect(lambda value:self.setFixedWidth(round(value)))
        self.animation.finished.connect(self.finish_transition)
        self.update_handle()

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.handle.move(0,max(0,(self.height()-self.HANDLE_HEIGHT)//2))
        self.content.setGeometry(self.CONTENT_LEFT,0,self.expanded_width-self.CONTENT_LEFT,self.height())

    def update_handle(self):
        self.handle.set_pointing_right(self.expanded)
        label = 'Hide sidebar' if self.expanded else 'Show sidebar'
        self.handle.setToolTip(label+' (Ctrl+B)')
        self.handle.setAccessibleName(label)

    def toggle(self):
        # Reverse from the current width if the user toggles again mid-slide.
        self.animation.stop()
        self.expanded = not self.expanded
        if self.expanded:
            self.content.show()
        self.update_handle()
        self.transition_started.emit()
        self.animation.setStartValue(self.width())
        self.animation.setEndValue(self.expanded_width if self.expanded else self.HANDLE_WIDTH)
        if self.isVisible():
            self.animation.start()
        else:
            self.setFixedWidth(round(self.animation.endValue()))
            self.finish_transition()

    def finish_transition(self):
        if not self.expanded:
            self.content.hide()   # collapsed controls must not receive keyboard focus
        self.transition_finished.emit()


class ToggleSwitch(W.QCheckBox):
    """A styled switch retaining QCheckBox signals and keyboard accessibility.

    Only the switch itself takes clicks, hover and the hand pointer; its label and
    the space after it do not, so a click beside it never flips it."""
    def __init__(self,text):
        super().__init__(text)
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.setAttribute(C.Qt.WA_Hover)
        self.setMinimumHeight(30)
        self.track_hovered = False
        # One number drives the knob position and track colour: 0 = off, 1 = on.
        self.knob = 0.
        self.slide = C.QVariantAnimation(self)
        self.slide.setDuration(160)
        self.slide.setEasingCurve(C.QEasingCurve.OutCubic)
        self.slide.valueChanged.connect(self.set_knob)
        self.toggled.connect(self.slide_to)

    def set_knob(self,value):
        self.knob = float(value)
        self.update()

    def slide_to(self,checked):
        self.slide.stop()
        if not self.isVisible():
            # Changed while hidden: show the final position without animating.
            self.set_knob(1. if checked else 0.)
            return
        self.slide.setStartValue(self.knob)
        self.slide.setEndValue(1. if checked else 0.)
        self.slide.start()

    def sizeHint(self):
        return C.QSize(48+self.fontMetrics().horizontalAdvance(self.text())+4,30)

    def minimumSizeHint(self):
        return self.sizeHint()

    def track_rect(self):
        return C.QRectF(1,(self.height()-20)/2,34,20)

    def hitButton(self,pos):
        # The switch, with a little margin so its edge is easy to hit.
        return self.track_rect().adjusted(-3,-4,3,4).contains(C.QPointF(pos))

    def event(self,event):
        kind = event.type()
        if kind in (C.QEvent.HoverEnter,C.QEvent.HoverMove,C.QEvent.HoverLeave):
            hovered = kind != C.QEvent.HoverLeave and self.hitButton(event.position().toPoint())
            if hovered != self.track_hovered:
                self.track_hovered = hovered
                self.setCursor(C.Qt.PointingHandCursor if hovered and self.isEnabled() else C.Qt.ArrowCursor)
                self.update()
        return super().event(event)

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        if self.slide.state() != C.QAbstractAnimation.Running:
            self.knob = 1. if self.isChecked() else 0.
        y = (self.height()-20)/2
        track = C.QRectF(1,y,34,20)
        if not self.isEnabled():
            off,on = '#e2e8f0','#e2e8f0'
        elif self.track_hovered:
            off,on = '#94a3b8','#0b6a73'
        else:
            off,on = '#cbd5e1','#0f7e87'
        # Blend the track colour from off to on by the knob position.
        off,on = G.QColor(shade(off)),G.QColor(shade(on))
        color = G.QColor.fromRgbF(*(a+(b-a)*self.knob for a,b in zip(off.getRgbF()[:3],on.getRgbF()[:3])))
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(track,10,10)
        painter.setBrush(G.QColor(shade('#ffffff','knob')))
        painter.drawEllipse(C.QRectF(4+14*self.knob,y+3,14,14))
        painter.setPen(G.QColor(shade('#1d2939' if self.isEnabled() else '#94a3b8')))
        painter.setFont(self.font())
        painter.drawText(self.rect().adjusted(48,0,-2,0),C.Qt.AlignLeft | C.Qt.AlignVCenter,self.text())
        painter.end()


class MonitorsButton(W.QToolButton):
    """A small badge button with two monitors: shows the right image of Compare on the
    second monitor. Off, it is outlined in grey like the tab's M badge; on, its outline
    and monitors turn the app's teal. Only the badge takes clicks. A tool button, so
    the app's pointer and Tab-only focus ring apply to it as to the other buttons."""
    WIDTH,HEIGHT,RADIUS = 82,34,7
    FADE_MS = 180

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setFocusPolicy(C.Qt.TabFocus)
        self.setAttribute(C.Qt.WA_Hover)
        self.setFixedSize(self.WIDTH,self.HEIGHT)
        self.setAccessibleName('Dual window')
        self.display_colors = tuple(G.QColor(color) for color in self.colors())
        self.color_fade = C.QVariantAnimation(self)
        self.color_fade.setDuration(self.FADE_MS)
        self.color_fade.setEasingCurve(C.QEasingCurve.InOutCubic)
        self.color_fade.setStartValue(0.)
        self.color_fade.setEndValue(1.)
        self.color_fade.valueChanged.connect(self.blend_colors)
        self.toggled.connect(self.fade_colors)

    def fade_colors(self,*_):
        """Resume from the currently painted colors when a state changes mid-fade."""
        self.color_fade.stop()
        self.fade_from = self.display_colors
        self.fade_to = tuple(G.QColor(color) for color in self.colors())
        if not self.isVisible():
            self.display_colors = self.fade_to
            self.update()
        else:
            self.color_fade.start()

    def blend_colors(self,progress):
        self.display_colors = tuple(
            G.QColor.fromRgbF(*(a+(b-a)*progress for a,b in zip(start.getRgbF(),end.getRgbF())))
            for start,end in zip(self.fade_from,self.fade_to))
        self.update()

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() == C.QEvent.EnabledChange and hasattr(self,'color_fade'):
            self.fade_colors()

    def enterEvent(self,event):
        super().enterEvent(event)
        self.fade_colors()

    def leaveEvent(self,event):
        super().leaveEvent(event)
        self.fade_colors()

    def sizeHint(self):
        return C.QSize(self.WIDTH,self.HEIGHT)

    def colors(self):
        """(outline, fill, monitors) for the current state, in the current mode."""
        if not self.isEnabled():
            colors = '#e2e8f0','#f8fafc','#cbd5e1'
        elif self.isChecked():
            colors = '#0f7e87','#dceff0' if self.underMouse() else '#eef8f8','#0f7e87'
        elif self.underMouse():
            colors = '#b4d8dc','#eef6f7','#0f7e87'
        else:
            colors = '#cbd5e1','#ffffff','#64748b'
        return tuple(shade(color) for color in colors)

    def refresh_theme(self):
        """Light or dark mode changed: the new colours at once, without a fade."""
        self.color_fade.stop()
        self.display_colors = tuple(G.QColor(color) for color in self.colors())

    def paintEvent(self,event):
        outline,fill,ink = self.display_colors
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        rect = C.QRectF(self.rect()).adjusted(.5,.5,-.5,-.5)
        painter.setPen(G.QPen(G.QColor(outline),1))
        painter.setBrush(G.QColor(fill))
        painter.drawRoundedRect(rect,self.RADIUS,self.RADIUS)
        # Two monitors side by side, each on a short stand, sharing one base.
        pen = G.QPen(G.QColor(ink),1.3,C.Qt.SolidLine,C.Qt.RoundCap,C.Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(C.Qt.NoBrush)
        width,height,gap = 9.,7.,2.
        # Centre the icon and visible lettering as a single group. Font line
        # spacing includes extra room below the letters, so use the glyph bounds
        # to align the label with the complete monitor symbol (including stands).
        painter.setFont(self.font())
        text_bounds = G.QFontMetricsF(self.font()).tightBoundingRect('Dual')
        icon_width = 2*width+gap
        label_gap = 8.
        group_width = icon_width+label_gap+text_bounds.width()
        group_left = rect.center().x()-group_width/2
        middle_x = group_left+icon_width/2
        top = rect.center().y()-(height+2.6)/2
        for left in (middle_x-gap/2-width,middle_x+gap/2):
            painter.drawRoundedRect(C.QRectF(left,top,width,height),1.2,1.2)
            stand = left+width/2
            painter.drawLine(C.QPointF(stand,top+height),C.QPointF(stand,top+height+2))
        base = top+height+2.6
        painter.drawLine(C.QPointF(middle_x-gap/2-width/2-1.6,base),C.QPointF(middle_x+gap/2+width/2+1.6,base))
        painter.drawText(C.QPointF(group_left+icon_width+label_gap-text_bounds.left(),
                                  rect.center().y()-text_bounds.center().y()),'Dual')
        if self.hasFocus() and self.property('keyboardFocus'):
            painter.setPen(G.QPen(G.QColor(shade('#0f7e87')),1))
            painter.setBrush(C.Qt.NoBrush)
            painter.drawRoundedRect(rect.adjusted(-.5,-.5,.5,.5),self.RADIUS+1,self.RADIUS+1)
        painter.end()


def scroll_container(widget,event):
    """Hand a wheel event to the scroll area holding widget (the sidebar), so
    scrolling over a field scrolls the sidebar instead of stopping at it."""
    area = widget.parentWidget()
    while area is not None and not isinstance(area,W.QAbstractScrollArea):
        area = area.parentWidget()
    if area is None:
        event.ignore()
        return
    viewport = area.viewport()
    forwarded = G.QWheelEvent(viewport.mapFromGlobal(event.globalPosition()),event.globalPosition(),
                              event.pixelDelta(),event.angleDelta(),event.buttons(),event.modifiers(),
                              event.phase(),event.inverted())
    W.QApplication.sendEvent(viewport,forwarded)
    event.accept()


def leave_field(field,target):
    """Move focus out of field: to target (the image) when it can take it, else nowhere."""
    if target is not None and target.isVisible() and target.isEnabled():
        target.setFocus(C.Qt.OtherFocusReason)
    if field.hasFocus():
        field.clearFocus()


class NumberField(W.QDoubleSpinBox):
    def __init__(self):
        super().__init__()
        self.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        self.allow_wheel_changes = True
        self.focus_after_enter = None

    def keyPressEvent(self,event):
        if event.key() == C.Qt.Key_Escape:
            # Esc drops what was typed and leaves the field (to the image, like Enter).
            self.lineEdit().setText(self.prefix()+self.textFromValue(self.value())+self.suffix())
            leave_field(self,self.focus_after_enter)
            event.accept()
            return
        super().keyPressEvent(event)
        if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter) and self.focus_after_enter is not None:
            # Enter already committed the value; focus loss must not apply it twice.
            blocker = C.QSignalBlocker(self)
            self.focus_after_enter.setFocus(C.Qt.OtherFocusReason)

    def wheelEvent(self,event):
        if not self.allow_wheel_changes:
            # Scroll the sidebar, as over the threshold fields; the value stays.
            scroll_container(self,event)
            return
        super().wheelEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Qt's styled NoButtons layout can collapse the editor to one pixel.
        self.lineEdit().setGeometry(self.rect().adjusted(10,5,-10,-5))

    def showEvent(self,event):
        super().showEvent(event)
        self.lineEdit().setGeometry(self.rect().adjusted(10,5,-10,-5))


class PercentField(NumberField):
    """Edit a plain number; display the percentage unit after committing."""
    def __init__(self):
        super().__init__()
        self.setSuffix('%')
        self.editingFinished.connect(lambda:self.display_unit('%'))
        # Spin boxes take focus from the wheel by default: scrolling over the field
        # (mouse or touchpad) would start editing it, dropping the % and selecting
        # the number. Only a click or Tab starts editing.
        self.setFocusPolicy(C.Qt.StrongFocus)

    def display_unit(self,suffix):
        if self.suffix() != suffix:
            self.setSuffix(suffix)
        # Changing a suffix can rerun Qt's styled NoButtons editor layout.
        self.lineEdit().setGeometry(self.rect().adjusted(10,5,-10,-5))

    def focusInEvent(self,event):
        self.display_unit('')
        super().focusInEvent(event)


def zoom_text(value):
    """A magnification as the readout shows it: 0.52x, 2.5x, 12.4x, 40x."""
    if value < 1:
        text = f'{value:.2f}'
    else:
        text = f'{value:.1f}'
    if '.' in text:
        text = text.rstrip('0').rstrip('.')
    return text + 'x'


class MagnificationBar(W.QWidget):
    """Zoom as microscope magnification: the shown one (Zoom … 12.4x), and one row of
    Fit and the magnifications users work at (2.5x … 40x, the scan's own detail). The
    buttons never take focus, so the image keeps it and the letter shortcuts work.
    fit_button is off (drawn as the current choice) while the image is at Fit."""
    PRESETS = (2.5,5,10,20,40)
    chosen = C.Signal(float)   # a magnification
    fit_chosen = C.Signal()

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName('magnificationBar')
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(6)
        top = W.QHBoxLayout()
        top.setContentsMargins(0,0,0,0)
        top.addWidget(W.QLabel('Zoom'))
        top.addStretch()
        self.readout = W.QLabel('')
        self.readout.setObjectName('zoomReadout')
        self.readout.setAlignment(C.Qt.AlignRight | C.Qt.AlignVCenter)
        self.readout.setToolTip('Magnification shown, as on a microscope (2.5x is the heatmap’s own scale)')
        top.addWidget(self.readout)
        layout.addLayout(top)
        self.row = W.QFrame()
        self.row.setObjectName('zoomPresets')
        buttons = W.QHBoxLayout(self.row)
        buttons.setContentsMargins(1,1,1,1)
        buttons.setSpacing(0)
        self.fit_button = self.add_button(buttons,'Fit')
        self.fit_button.setAccessibleName('Fit image to workspace')
        self.fit_button.clicked.connect(self.fit_chosen)
        self.preset_buttons = {}
        for value in self.PRESETS:
            button = self.add_button(buttons,zoom_text(value))
            button.setAccessibleName(f'Zoom to {zoom_text(value)}')
            button.setToolTip(f'Zoom to {zoom_text(value)}: on the place you clicked, else on the centre')
            button.clicked.connect(lambda _=False,value=value:self.chosen.emit(value))
            self.preset_buttons[value] = button
        layout.addWidget(self.row)
        self.show_zoom(None,False,False)   # no image yet

    def add_button(self,layout,text):
        button = W.QPushButton(text)
        button.setObjectName('zoomPreset')
        button.setFocusPolicy(C.Qt.NoFocus)
        button.setCursor(C.Qt.PointingHandCursor)
        button.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
        button.setProperty('current',False)
        layout.addWidget(button,1)
        return button

    @staticmethod
    def mark(button,current):
        if bool(button.property('current')) != current:
            button.setProperty('current',current)
            button.style().unpolish(button)
            button.style().polish(button)

    def show_zoom(self,magnification,enabled,fitted):
        """magnification: the one shown (None without an image); enabled: the image can
        zoom; fitted: it is at Fit. The matching button is marked as the current one."""
        self.readout.setText(zoom_text(magnification) if enabled and magnification else '')
        self.readout.setEnabled(bool(enabled and magnification))
        self.mark(self.fit_button,enabled and fitted)
        for value,button in self.preset_buttons.items():
            button.setEnabled(enabled)
            self.mark(button,bool(enabled and not fitted and magnification
                                  and abs(magnification-value) <= value*.005))


class OpacitySlider(W.QSlider):
    """The overlay opacity in whole percent, 0 to 100, moving smoothly.

    A click on the track jumps straight to that point (Qt would only step by a page),
    then dragging continues from there. It never takes focus, so it has no focus
    outline; pressed() lets the owner commit a typed value first.
    """
    pressed = C.Signal()

    def __init__(self,parent=None):
        super().__init__(C.Qt.Horizontal,parent)
        self.setObjectName('opacitySlider')
        self.setRange(0,100)
        self.setSingleStep(1)
        self.setPageStep(10)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.setCursor(C.Qt.PointingHandCursor)

    def mousePressEvent(self,event):
        if event.button() == C.Qt.LeftButton:
            self.pressed.emit()
            option = W.QStyleOptionSlider()
            self.initStyleOption(option)
            handle = self.style().subControlRect(W.QStyle.CC_Slider,option,W.QStyle.SC_SliderHandle,self)
            if not handle.contains(event.position().toPoint()):
                groove = self.style().subControlRect(W.QStyle.CC_Slider,option,W.QStyle.SC_SliderGroove,self)
                x = event.position().x()-groove.x()-handle.width()/2
                span = max(1,groove.width()-handle.width())
                self.setValue(W.QStyle.sliderValueFromPosition(self.minimum(),self.maximum(),
                                                               round(x),span,option.upsideDown))
        # Qt then starts the drag from the handle, which is now under the pointer.
        super().mousePressEvent(event)

    WHEEL_STEP = 5   # percent per mouse wheel notch

    def wheelEvent(self,event):
        # A touchpad scrolls the sidebar instead: two-finger scrolling past the
        # slider must not change the opacity. A mouse wheel still adjusts it.
        if touchpad_scroll(event,self):
            event.ignore()
            return
        notches = event.angleDelta().y()/120
        if notches:
            self.setValue(self.value()+round(notches*self.WHEEL_STEP))
        event.accept()


def slider_step(width):
    """The handles' step for a track this wide: the power of ten that gives at least
    about 50 steps, from 0.001 (the threshold fields' precision) up to 1. Distances
    of 400-700 step by 1, normalized distances of 1-2 by 0.01."""
    if not (math.isfinite(width) and width > 0):
        return 1.
    return min(1.,max(.001,10.**math.floor(math.log10(width/50))))


class ThresholdSlider(W.QWidget):
    """The lower and upper thresholds on one track: two handles that cannot cross,
    so the thresholds the slider makes are always valid (equal is allowed).

    The track spans the slide's usual distances (set_range), and its handles move
    in steps that suit that width (slider_step). Dragging sends
    moved(lower, upper) on every step and released() at the end; a click on the
    track moves the nearer handle there and keeps dragging it. Empty thresholds
    show hollow handles at the example values; moving either fills both. A mouse
    wheel moves the handle nearer the pointer (moved, with dragging False); a
    touchpad scrolls the sidebar instead. It never takes focus.
    """
    pressed = C.Signal()
    moved = C.Signal(float,float)
    released = C.Signal()
    HANDLE = 16
    TRACK = 4
    # Read while painting, so they follow light and dark mode.
    TEAL = property(lambda self:G.QColor(shade('#0f7e87')))
    TRACK_COLOR = property(lambda self:G.QColor(shade('#e2e8f0')))
    DISABLED = property(lambda self:G.QColor(shade('#cbd5e1')))

    def __init__(self,placeholder=(500.,580.),parent=None):
        super().__init__(parent)
        self.setObjectName('thresholdSlider')
        self.setFocusPolicy(C.Qt.NoFocus)
        self.setMouseTracking(True)   # the handle under the pointer lights up
        self.setCursor(C.Qt.PointingHandCursor)
        self.setFixedHeight(22)
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
        self.minimum,self.maximum = 0.,1000.
        self.step = 1.
        self.lower = self.upper = None
        self.placeholder = placeholder
        self.dragging = None   # 'lower' or 'upper' while a handle is dragged
        self.hovered = None

    # ----- values

    def set_range(self,minimum,maximum):
        """Span minimum to maximum, widened outwards to whole steps."""
        minimum,maximum = float(minimum),float(maximum)
        step = slider_step(maximum-minimum)
        # The small allowance keeps 0.29/0.01 (28.999...) from losing a step.
        minimum = self.rounded(math.floor(minimum/step+1e-9)*step,step)
        maximum = self.rounded(math.ceil(maximum/step-1e-9)*step,step)
        if maximum <= minimum:
            maximum = minimum+1
        if (minimum,maximum,step) != (self.minimum,self.maximum,self.step):
            self.minimum,self.maximum,self.step = minimum,maximum,step
            self.update()

    @staticmethod
    def rounded(value,step):
        """value without floating-point noise at step's decimals (1.55, not 1.5500000000000003)."""
        return float(round(value,max(0,-math.floor(math.log10(step)))))

    def snap(self,value):
        """value on the nearest step."""
        return self.rounded(round(value/self.step)*self.step,self.step)

    def set_values(self,lower,upper):
        """Show the fields' thresholds (None when empty); sends nothing."""
        if (lower,upper) != (self.lower,self.upper):
            self.lower,self.upper = lower,upper
            self.update()

    def examples(self):
        """The example handles: the placeholder values while they are on the track,
        otherwise a quarter and three quarters of the way along it."""
        low,high = (float(value) for value in self.placeholder)
        if self.minimum <= low <= high <= self.maximum:
            return low,high
        width = self.maximum-self.minimum
        return self.snap(self.minimum+width/4),self.snap(self.minimum+width*3/4)

    def shown(self):
        """The handle positions: the thresholds, or the examples while one is empty."""
        if self.lower is None or self.upper is None:
            return self.examples()
        return self.lower,self.upper

    def wheel_step(self):
        """About 1% of the track per notch, in whole steps."""
        return max(self.step,self.snap((self.maximum-self.minimum)/100))

    # ----- geometry

    def span(self):
        left = self.HANDLE/2+1
        return left,max(1.,self.width()-self.HANDLE-2)

    def x_of(self,value):
        left,width = self.span()
        fraction = (min(max(value,self.minimum),self.maximum)-self.minimum)/(self.maximum-self.minimum)
        return left+fraction*width

    def value_at(self,x):
        left,width = self.span()
        fraction = min(max((x-left)/width,0.),1.)
        return self.snap(self.minimum+fraction*(self.maximum-self.minimum))

    def nearer(self,x):
        lower,upper = self.shown()
        a,b = self.x_of(lower),self.x_of(upper)
        if abs(a-b) < .5:
            # Handles on top of each other: go the way the pointer is.
            return 'upper' if x > a else 'lower'
        return 'lower' if abs(x-a) <= abs(x-b) else 'upper'

    def move_handle(self,handle,value):
        lower,upper = self.shown()
        if handle == 'lower':
            lower = min(value,upper)
        else:
            upper = max(value,lower)
        if (lower,upper) != (self.lower,self.upper):
            self.lower,self.upper = lower,upper
            self.update()
            self.moved.emit(lower,upper)

    # ----- input

    def mousePressEvent(self,event):
        if event.button() != C.Qt.LeftButton or not self.isEnabled():
            return super().mousePressEvent(event)
        self.pressed.emit()
        x = event.position().x()
        self.dragging = self.nearer(x)
        self.move_handle(self.dragging,self.value_at(x))
        event.accept()

    def mouseMoveEvent(self,event):
        x = event.position().x()
        if self.dragging:
            self.move_handle(self.dragging,self.value_at(x))
        else:
            hovered = self.nearer(x)
            if hovered != self.hovered:
                self.hovered = hovered
                self.update()
        event.accept()

    def mouseReleaseEvent(self,event):
        if self.dragging and event.button() == C.Qt.LeftButton:
            self.dragging = None
            self.update()
            self.released.emit()
        event.accept()

    def leaveEvent(self,event):
        self.hovered = None
        self.update()
        super().leaveEvent(event)

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() == C.QEvent.EnabledChange and not self.isEnabled() and self.dragging:
            # Disabled mid-drag (a field's commit made the thresholds invalid): a disabled
            # widget gets no mouse release, so end the drag here, or it never would.
            self.dragging = None
            self.update()
            self.released.emit()

    def wheelEvent(self,event):
        # Like the opacity slider: a touchpad scrolls the sidebar, a mouse wheel
        # moves the handle nearer the pointer.
        if touchpad_scroll(event,self) or not self.isEnabled():
            event.ignore()
            return
        notches = event.angleDelta().y()/120
        if notches:
            handle = self.nearer(event.position().x())
            value = self.shown()[0 if handle == 'lower' else 1]
            self.move_handle(handle,self.snap(value+notches*self.wheel_step()))
        event.accept()

    # ----- drawing

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        middle = self.height()/2
        left,width = self.span()
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(self.TRACK_COLOR)
        painter.drawRoundedRect(C.QRectF(left,middle-self.TRACK/2,width,self.TRACK),2,2)
        enabled = self.isEnabled()
        empty = self.lower is None or self.upper is None
        accent = self.TEAL if enabled and not empty else self.DISABLED
        lower,upper = self.shown()
        a,b = self.x_of(lower),self.x_of(upper)
        if not empty:
            painter.setBrush(accent)
            painter.drawRoundedRect(C.QRectF(a,middle-self.TRACK/2,max(0.,b-a),self.TRACK),2,2)
        radius = self.HANDLE/2-.5
        for name,x in (('lower',a),('upper',b)):
            active = enabled and (self.dragging == name or (not self.dragging and self.hovered == name))
            painter.setPen(G.QPen(accent if not empty else (self.TEAL if enabled else self.DISABLED),1))
            painter.setBrush(G.QColor(shade('#eef8f8')) if active else G.QColor(shade('#f8fafc' if not enabled else '#ffffff')))
            painter.drawEllipse(C.QPointF(x,middle),radius,radius)
        painter.end()


class ResetButton(W.QPushButton):
    """A small button whose enabled and disabled looks change with a short fade,
    rather than at once. It is always drawn in its enabled style; a pale veil
    over it fades in when it is disabled. Clicks follow isEnabled() at once."""
    FADE_MS = 160

    def __init__(self,text,parent=None):
        super().__init__(text,parent)
        self.setObjectName('resetViewButton')
        self.veil = 0. if self.isEnabled() else 1.
        self.fade = C.QVariantAnimation(self)
        self.fade.setDuration(self.FADE_MS)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.set_veil)

    def set_veil(self,value):
        self.veil = float(value)
        self.update()

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() == C.QEvent.EnabledChange:
            target = 0. if self.isEnabled() else 1.
            self.fade.stop()
            if not self.isVisible():
                self.set_veil(target)
                return
            self.fade.setStartValue(self.veil)
            self.fade.setEndValue(target)
            self.fade.start()

    def paintEvent(self,event):
        super().paintEvent(event)
        if self.veil <= .001:
            return
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        painter.setPen(C.Qt.NoPen)
        color = G.QColor(shade('#f8fafc'))
        color.setAlphaF(.72*self.veil)
        painter.setBrush(color)
        painter.drawRoundedRect(C.QRectF(self.rect()),11,11)
        painter.end()


class DisclosureButton(W.QToolButton):
    """A full-width section toggle: a small chevron (right when closed, down when open) and its label."""
    HEIGHT = 30

    def __init__(self,text,parent=None):
        super().__init__(parent)
        self.setObjectName('disclosureButton')
        self.setText(text)
        self.setCheckable(True)
        self.setFixedHeight(self.HEIGHT)
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
        self.setCursor(C.Qt.PointingHandCursor)
        self.toggled.connect(self.update)

    def paintEvent(self,event):
        option = W.QStyleOptionToolButton()
        self.initStyleOption(option)
        option.text = ''
        option.icon = G.QIcon()
        painter = W.QStylePainter(self)
        painter.drawComplexControl(W.QStyle.CC_ToolButton,option)   # background and border from the style sheet
        painter.setRenderHint(G.QPainter.Antialiasing)
        active = self.isEnabled() and (self.underMouse() or self.hasFocus())
        color = G.QColor(shade('#0f7e87' if active else '#475569' if self.isEnabled() else '#94a3b8'))
        pen = G.QPen(color,1.6)
        pen.setCapStyle(C.Qt.RoundCap)
        pen.setJoinStyle(C.Qt.RoundJoin)
        painter.setPen(pen)
        cx,cy = 14.,self.height()/2
        if self.isChecked():
            points = [(-4.,-2.),(0.,2.),(4.,-2.)]
        else:
            points = [(-2.,-4.),(2.,0.),(-2.,4.)]
        painter.drawPolyline([C.QPointF(cx+x,cy+y) for x,y in points])
        font = self.font()
        font.setWeight(G.QFont.DemiBold)
        painter.setFont(font)
        text_rect = self.rect().adjusted(26,0,-8,0)
        text = G.QFontMetrics(font).elidedText(self.text(),C.Qt.ElideRight,text_rect.width())
        # Align the main letter height with the chevron; descenders extend below
        # that axis without pulling the entire label upward.
        metrics = G.QFontMetricsF(font)
        painter.drawText(C.QPointF(text_rect.left(),cy+metrics.capHeight()/2),text)


class SnapshotFade(W.QWidget):
    """A picture of a widget as it was, fading out over it.

    Taken just before several parts change at once (rows appearing, others going),
    it makes the whole change one smooth cross-fade instead of parts popping, fading
    and jumping at different moments. Only the picture fades: the live controls get
    no opacity effect, which flickers on sections that animate themselves."""
    DURATION_MS = 200

    def __init__(self,target,duration_ms=None):
        super().__init__(target)
        self.picture = target.grab()
        self.opacity = 1.
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.setGeometry(target.rect())
        self.animation = C.QVariantAnimation(self)
        self.animation.setDuration(self.DURATION_MS if duration_ms is None else duration_ms)
        self.animation.setEasingCurve(C.QEasingCurve.OutCubic)
        self.animation.setStartValue(1.)
        self.animation.setEndValue(0.)
        self.animation.valueChanged.connect(self.set_opacity)
        self.animation.finished.connect(self.deleteLater)
        self.show()
        self.raise_()
        self.animation.start()

    def set_opacity(self,value):
        self.opacity = float(value)
        self.update()

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setOpacity(self.opacity)
        painter.drawPixmap(0,0,self.picture)
        painter.end()


def crossfade(widget,duration_ms=None):
    """Call just before changing widget's contents all at once: the change then
    cross-fades (over duration_ms, SnapshotFade's by default). Nothing happens while
    widget is not on screen."""
    if widget.isVisible() and not widget.rect().isEmpty():
        return SnapshotFade(widget,duration_ms)
    return None


class AdvancedInputs(W.QWidget):
    """Clip fixed-size content while animating its visible height."""
    def __init__(self,parent=None,title='Manual Inputs'):
        super().__init__(parent)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(0)
        self.button = DisclosureButton(title)
        layout.addWidget(self.button)
        self.clip = W.QWidget()
        self.clip.setFixedHeight(0)
        self.clip.setFocusPolicy(C.Qt.NoFocus)
        self.content = W.QWidget(self.clip)
        self.form = W.QVBoxLayout(self.content)
        self.form.setContentsMargins(0,6,0,2)   # same width as the buttons above; a little air below the toggle
        self.form.setSpacing(6)
        layout.addWidget(self.clip)
        self.animation = C.QPropertyAnimation(self,b'revealHeight',self)
        self.animation.setDuration(180)
        self.animation.setEasingCurve(C.QEasingCurve.InOutCubic)
        self.button.toggled.connect(self.set_expanded)
        self.animation.finished.connect(lambda:self.content.setVisible(self.button.isChecked()))
        self.content.hide()
        self.clip.installEventFilter(self)

    def eventFilter(self,watched,event):
        if watched is self.clip and event.type() == C.QEvent.Resize:
            self.content.resize(self.clip.width(),self.content.sizeHint().height())
        return super().eventFilter(watched,event)

    def get_reveal_height(self):
        return self.clip.height()

    def set_reveal_height(self,height):
        self.clip.setFixedHeight(height)

    revealHeight = C.Property(int,get_reveal_height,set_reveal_height)

    def set_expanded(self,on):
        self.animation.stop()
        if on:
            self.content.show()
        height = self.content.sizeHint().height()
        self.content.resize(self.clip.width(),height)
        self.animation.setStartValue(self.clip.height())
        self.animation.setEndValue(height if on else 0)
        self.animation.start()


class DifferenceChoices(W.QWidget):
    """What the difference map draws, under Show Difference while it is on: which image
    is the reference, then All, Both, Only in reference and Only in this image, each a slim
    full-width button with its colour and its share of the compared tissue. The
    chosen one is marked as a loaded input button is. chosen(key) is sent when
    another one is clicked."""
    chosen = C.Signal(str)
    # (key, label, index into the colours; None for All, which shows all three)
    # The map is on the right image with the left as the reference: 'left' is tissue
    # only the reference marks, 'right' tissue only the image under the map marks.
    CHOICES = (('all','Either heatmap',None),('both','Both heatmaps',0),('left','Left heatmap only',1),
               ('right','Right heatmap only',2))
    SWATCH = 9

    def __init__(self,colours,parent=None):
        super().__init__(parent)
        self.current = self.shown = None
        self.buttons,self.shares = {},{}
        rows = W.QVBoxLayout(self)
        rows.setContentsMargins(0,0,0,0)
        rows.setSpacing(4)
        # Which image keeps its heatmap as the reference (set_reference).
        self.reference = W.QLabel()
        self.reference.setObjectName('differenceReference')
        rows.addWidget(self.reference)
        rows.addSpacing(2)
        for key,label,index in self.CHOICES:
            button = W.QPushButton()
            button.setObjectName('differenceChoice')
            button.setProperty('loaded',False)
            button.setFocusPolicy(C.Qt.TabFocus)
            button.setAccessibleName(label)
            row = W.QHBoxLayout(button)
            row.setContentsMargins(10,0,10,0)
            row.setSpacing(4)
            for colour in (colours if index is None else (colours[index],)):
                swatch = W.QLabel()
                swatch.setFixedSize(self.SWATCH,self.SWATCH)
                swatch.setStyleSheet('background: #%02x%02x%02x; border-radius: 2px;' % tuple(colour))
                row.addWidget(swatch,0,C.Qt.AlignVCenter)
            row.addSpacing(4)
            name = W.QLabel(label)
            share = W.QLabel()
            for text in (name,share):
                text.setAttribute(C.Qt.WA_TransparentForMouseEvents)
            row.addWidget(name,0,C.Qt.AlignVCenter)
            row.addStretch()
            row.addWidget(share,0,C.Qt.AlignVCenter)
            button.clicked.connect(lambda checked=False,k=key:self.choose(k))
            rows.addWidget(button)
            self.buttons[key],self.shares[key] = button,share
            button.texts = (name,share)
        self.set_choice('all')

    def label(self,key):
        return next(label for choice,label,_ in self.CHOICES if choice == key)

    def set_choice(self,key):
        """Show key as chosen, without sending chosen."""
        if key == self.shown:
            return   # the tab sets it on every update
        self.current = self.shown = key
        for choice,button in self.buttons.items():
            button.setProperty('loaded',choice == key)
            button.style().unpolish(button)
            button.style().polish(button)
            # The text as a loaded input button's (the theme's [loaded="true"] colour).
            for text in button.texts:
                text.setStyleSheet('background: transparent;'+(f' color: {shade("#0b5f66")};' if choice == key else ''))

    def refresh_theme(self):
        """Light or dark mode changed: the chosen button's text again (set_choice)."""
        current,self.shown = self.current,None
        self.set_choice(current)

    def set_shares(self,counts):
        """Each choice's share of the compared tissue from counts (compared, both, left
        only, right only; All is any of them), or nothing while there are none."""
        compared,*groups = counts if counts else (0,0,0,0)
        values = dict(zip(('both','left','right'),groups),all=sum(groups))
        for key,share in self.shares.items():
            share.setText(f'{100*values[key]/compared:.2f}%' if compared else '')
            self.buttons[key].setAccessibleName(f'{self.label(key)} {share.text()}'.strip())

    def set_available(self,on):
        """Shown only while the difference map is drawn."""
        self.setVisible(on)

    def set_reference(self,text):
        self.reference.setText(text)

    def choose(self,key):
        if key != self.current:
            self.set_choice(key)
            self.chosen.emit(key)


class OverlayEye(W.QToolButton):
    """An eye at the right end of an image's title row: shows or hides that image's
    heatmap (or difference map), as H does for the selected image. Crossed out
    while hidden; greyed while the image has no heatmap yet. A tool button, so the
    app's pointer and Tab-only focus ring apply to it."""
    SIDE = 26

    def __init__(self,parent=None):
        super().__init__(parent)
        self.setObjectName('overlayEye')
        self.setCheckable(True)
        self.setChecked(True)
        self.setFixedSize(self.SIDE,self.SIDE)
        self.setFocusPolicy(C.Qt.TabFocus)
        self.setAttribute(C.Qt.WA_Hover)
        self.toggled.connect(self.describe)
        self.describe(True)

    def describe(self,shown):
        self.setToolTip('Hide this image\'s overlay (H)' if shown else 'Show this image\'s overlay (H)')
        self.setAccessibleName('Hide overlay' if shown else 'Show overlay')
        self.update()

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        box = C.QRectF(self.rect())
        enabled = self.isEnabled()
        if enabled and (self.underMouse() or self.isDown()):
            painter.setPen(C.Qt.NoPen)
            painter.setBrush(G.QColor(shade('#dceff0' if self.isDown() else '#eef6f7')))
            painter.drawRoundedRect(box.adjusted(.5,.5,-.5,-.5),5,5)
        if self.hasFocus() and self.property('keyboardFocus'):
            painter.setPen(G.QPen(G.QColor(shade('#0f7e87')),1))
            painter.setBrush(C.Qt.NoBrush)
            painter.drawRoundedRect(box.adjusted(.5,.5,-.5,-.5),5,5)
        colour = ('#0f7e87' if self.isChecked() and self.underMouse() else '#475569') if enabled else '#94a3b8'
        pen = G.QPen(G.QColor(shade(colour)),1.5,C.Qt.SolidLine,C.Qt.RoundCap,C.Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(C.Qt.NoBrush)
        centre = box.center()
        # The eye: two arcs meeting at the corners, and the pupil.
        width,height = 15.,9.
        eye = G.QPainterPath()
        eye.moveTo(centre.x()-width/2,centre.y())
        eye.quadTo(centre.x(),centre.y()-height,centre.x()+width/2,centre.y())
        eye.quadTo(centre.x(),centre.y()+height,centre.x()-width/2,centre.y())
        painter.drawPath(eye)
        painter.drawEllipse(centre,2.4,2.4)
        if not self.isChecked():
            painter.drawLine(C.QPointF(centre.x()-6.5,centre.y()+6.5),C.QPointF(centre.x()+6.5,centre.y()-6.5))
        painter.end()


class ThresholdField(W.QLineEdit):
    """A number entry that starts empty and shows an example placeholder."""
    valueChanged = C.Signal(object)
    committed = C.Signal()
    value_clamped = C.Signal(float,float,bool)

    def __init__(self,placeholder,maximum):
        super().__init__()
        self.setObjectName('thresholdField')
        self.setPlaceholderText(placeholder)
        self.refresh_theme()
        validator = G.QDoubleValidator(0,maximum,3,self)
        validator.setNotation(G.QDoubleValidator.StandardNotation)
        validator.setLocale(C.QLocale.c())
        self.setValidator(validator)
        self.maximum = maximum
        self.current = None
        self.focus_after_enter = None
        self.partner = None
        self.limit_provider = None

    def refresh_theme(self):
        """The example placeholder's grey, in the current mode."""
        palette = self.palette()
        palette.setColor(G.QPalette.PlaceholderText,G.QColor(shade('#94a3b8')))
        self.setPalette(palette)

    def value(self):
        """The committed threshold, or None when the field is empty."""
        return self.current

    def setValue(self,value):
        if value is not None:
            # Always a float, however it was set, so exports read the same.
            value = round(min(max(float(value),0.),self.maximum),3)
        self.setText('' if value is None else f'{value:g}')
        if value != self.current:
            self.current = value
            self.valueChanged.emit(value)

    def commit(self,force=False):
        text = self.text().strip()
        try:
            value = float(text) if text else None
        except ValueError:
            value = self.current
        previous = self.current
        limit = self.limit_provider() if self.limit_provider is not None else None
        if value is not None and limit is not None and value > limit:
            # Plain Python types: Qt cannot convert numpy ones for the signal.
            limit = float(limit)
            restored = bool(previous is not None and 0 <= previous <= limit)
            entered,value = value,previous if restored else limit
            self.value_clamped.emit(float(entered),float(value),restored)
        self.setValue(value)
        if force or self.current != previous:
            self.committed.emit()

    def keyPressEvent(self,event):
        if event.key() == C.Qt.Key_Escape:
            # Esc drops what was typed and leaves the field (to the image, like Enter).
            self.setText('' if self.current is None else f'{self.current:g}')
            leave_field(self,self.focus_after_enter)
            event.accept()
            return
        super().keyPressEvent(event)
        if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter):
            self.commit(force=True)
            # Move to the other threshold while it is empty; otherwise return to the image.
            target = self.focus_after_enter
            if self.partner is not None and self.partner.value() is None and self.partner.isEnabled():
                target = self.partner
            if target is not None:
                # Enter already committed the value; focus loss must not apply it twice.
                blocker = C.QSignalBlocker(self)
                target.setFocus(C.Qt.OtherFocusReason)

    def focusOutEvent(self,event):
        super().focusOutEvent(event)
        self.commit()



class StrideField(ThresholdField):
    """A whole number from 1 to maximum that is never empty: an empty or invalid
    entry goes back to the current value."""

    def __init__(self,maximum):
        super().__init__('',maximum)
        validator = G.QIntValidator(1,int(maximum),self)
        validator.setLocale(C.QLocale.c())
        self.setValidator(validator)

    def setValue(self,value):
        if value is None:
            value = self.current
        if value is not None:
            value = int(min(max(round(float(value)),1),self.maximum))
        self.setText('' if value is None else str(value))
        if value != self.current:
            self.current = value
            self.valueChanged.emit(value)

    def commit(self,force=False):
        text = self.text().strip()
        try:
            value = int(text)
        except ValueError:
            value = None
        previous = self.current
        if value is None or not 1 <= value <= self.maximum:
            value = previous
        self.setValue(value)
        if force or self.current != previous:
            self.committed.emit()


class ChoiceField(W.QToolButton):
    """A field-shaped dropdown: the chosen value, then a chevron that turns while the
    app's dropdown panel (as under Select Slide Sources) lists the choices, the chosen
    one highlighted. chosen is sent only when the user picks another enabled value.
    Up and Down step through the enabled choices while it has keyboard focus."""
    chosen = C.Signal(object)
    GAP = 6
    ARROW_COLOR = '#64748b'   # as on Select Slide Sources
    DISABLED_COLOR = '#94a3b8'

    def __init__(self,choices,text=str):
        super().__init__()
        self.setObjectName('choiceField')
        # Clicks open the panel without taking focus, so no ring shows unless tabbed to.
        self.setFocusPolicy(C.Qt.TabFocus)
        self.choices = tuple(choices)
        self.text_of = text
        self.current = None
        self.arrow = DropdownArrow(self)
        self.dropdown = SourceDropdown(self,self)
        self.destroyed.connect(self.dropdown.deleteLater)
        self.actions = {}
        for value in self.choices:
            action = self.dropdown.addAction(text(value))
            action.triggered.connect(lambda checked=False,v=value:self.choose(v))
            self.actions[value] = action
        # A little wider than the field, as the Select Slide Sources panel is than its button.
        self.dropdown.aboutToShow.connect(lambda:self.dropdown.setFixedWidth(self.width()+12))
        self.arrow.follow(self.dropdown)
        self.clicked.connect(self.toggle_dropdown)

    def toggle_dropdown(self):
        dropdown = self.dropdown
        if dropdown.isVisible() and not dropdown.closing:
            dropdown.close_smoothly()
            return
        dropdown.popup()
        dropdown.set_selected_action(self.actions.get(self.current))

    def value(self):
        return self.current

    def setValue(self,value):
        """Show value (one of the choices) without sending chosen."""
        self.current = value
        self.setText(self.text_of(value))
        self.update()

    def set_allowed(self,values=None):
        """Only values can be chosen (None: all); the others show greyed in the panel."""
        for value,action in self.actions.items():
            action.setEnabled(values is None or value in values)

    def enabled_choices(self):
        return [value for value in self.choices if self.actions[value].isEnabled()]

    def choose(self,value):
        if value != self.current and value in self.enabled_choices():
            self.setValue(value)
            self.chosen.emit(value)

    def keyPressEvent(self,event):
        step = {C.Qt.Key_Up:-1,C.Qt.Key_Down:1}.get(event.key())
        options = self.enabled_choices()
        if step is not None and self.current in options:
            index = min(max(options.index(self.current)+step,0),len(options)-1)
            self.choose(options[index])
            event.accept()
            return
        super().keyPressEvent(event)

    def arrow_width(self):
        return max(8.,self.fontMetrics().capHeight()*.9)

    def paintEvent(self,event):
        option = W.QStyleOptionToolButton()
        self.initStyleOption(option)
        text,option.text = option.text,''
        painter = W.QStylePainter(self)
        painter.drawComplexControl(W.QStyle.CC_ToolButton,option)
        color = G.QColor(self.palette().color(G.QPalette.ButtonText) if self.isEnabled()
                         else G.QColor(shade(self.DISABLED_COLOR)))
        width = self.arrow_width()
        # The chevron ends at the fields' right padding; the value ends just before it.
        right = self.width()-10
        arrow_left = right-width
        metrics = self.fontMetrics()
        painter.setPen(color)
        painter.drawText(C.QRect(0,0,round(arrow_left-self.GAP),self.height()),
                         int(C.Qt.AlignRight|C.Qt.AlignVCenter),text)
        # On the middle of the letters, like the other dropdown arrows.
        baseline = self.height()/2+(metrics.ascent()-metrics.descent())/2
        self.arrow.paint(painter,C.QPointF(arrow_left+width/2,baseline-metrics.capHeight()/2),
                         width,self.ARROW_COLOR if self.isEnabled() else self.DISABLED_COLOR)


class CopyNotice(W.QLabel):
    """A short message that fades in at the bottom of the window, then fades out."""
    def __init__(self,parent):
        super().__init__(parent)
        self.setObjectName('copyNotice')
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents)
        self.setTextFormat(C.Qt.PlainText)
        self.opacity = W.QGraphicsOpacityEffect(self)
        self.setGraphicsEffect(self.opacity)
        self.animation = C.QPropertyAnimation(self.opacity,b'opacity',self)
        self.animation.setDuration(150)
        self.animation.finished.connect(self.finish_animation)
        self.timer = C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(lambda:self.fade_to(0.))
        self.hide()

    def fade_to(self,value):
        self.animation.stop()
        self.animation.setStartValue(self.opacity.opacity())
        self.animation.setEndValue(value)
        self.animation.start()

    def finish_animation(self):
        if self.opacity.opacity() == 0:
            self.hide()

    def reposition(self):
        parent = self.parentWidget()
        self.move(max(0,(parent.width()-self.width())//2),max(0,parent.height()-self.height()-24))

    def hint(self,message):
        """Why something cannot be done yet: about two seconds, a little longer for
        longer messages, so they can be read."""
        self.notify(message,2000 if len(message) <= 60 else 2600)

    def notify(self,message,duration_ms=1800):
        self.setText(message)
        self.adjustSize()
        self.reposition()
        if self.isHidden():
            self.opacity.setOpacity(0.)
        self.show()
        self.raise_()
        self.fade_to(1.)
        self.timer.start(duration_ms)


# Adapted from SCN Marker, src/native_controls.py: moon_path and MoonToggle (same author;
# internal project, no third-party licence), drawn here in this app's header colours.
def moon_path(centre,diameter):
    """A crescent moon: a disc with a smaller offset disc taken out of its upper right,
    moved so the crescent's own outline (not the full disc) is centred on centre."""
    disc = G.QPainterPath()
    disc.addEllipse(C.QRectF(0,0,diameter,diameter))
    bite = G.QPainterPath()
    bite.addEllipse(C.QRectF(diameter*.36,-diameter*.2,diameter*.86,diameter*.86))
    crescent = disc.subtracted(bite)
    crescent.translate(centre-crescent.boundingRect().center())
    return crescent


class MoonToggle(W.QToolButton):
    """The header's dark mode button: a square with a moon, beside Menu and Help, as
    tall as they are, with their corners and border. Off: their plain look. On: a teal
    outline and moon on a light teal tint, so the state reads at a glance. Hover and
    press as on the header buttons; after Tab (only) the border turns teal. A tool
    button, so the app's pointer and Tab-only focus ring apply to it."""
    RADIUS = 6   # QToolBar QToolButton in ui_theme
    MOON = 15

    def __init__(self,side,parent=None):
        super().__init__(parent)
        self.setObjectName('themeButton')
        self.setCheckable(True)
        self.setFixedSize(side,side)
        self.setFocusPolicy(C.Qt.TabFocus)
        self.setAttribute(C.Qt.WA_Hover)
        self.setAccessibleName('Dark mode')
        self.refresh_theme()

    def refresh_theme(self):
        """Follow the mode (another window's button may have changed it)."""
        if self.isChecked() != is_dark():
            blocker = C.QSignalBlocker(self)
            self.setChecked(is_dark())
            del blocker
        self.setToolTip(f'Switch to {"light" if is_dark() else "dark"} mode. '
                        'Slides, heatmaps and saved pictures stay the same.')
        self.update()

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        box = C.QRectF(self.rect())
        hovered,pressed = self.underMouse(),self.isDown()
        if self.isChecked():
            outline = moon = '#0f7e87'
            background = '#dceff0' if pressed else '#eef8f8'
        else:
            outline,moon = ('#b4d8dc' if hovered else '#cbd5e1'),'#1d2939'
            background = '#dceff0' if pressed else '#eef6f7' if hovered else '#ffffff'
        if self.hasFocus() and self.property('keyboardFocus'):
            outline = '#0f7e87'
        painter.setPen(G.QPen(G.QColor(shade(outline)),1))
        painter.setBrush(G.QColor(shade(background)))
        painter.drawRoundedRect(box.adjusted(.5,.5,-.5,-.5),self.RADIUS,self.RADIUS)
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(G.QColor(shade(moon)))
        painter.drawPath(moon_path(box.center(),self.MOON))
        painter.end()
