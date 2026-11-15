"""Small reusable widgets: the toggle switch, number and threshold fields, and the bottom notice."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W


class ToolbarMenu(W.QMenu):
    """A softly opening popup aligned below its toolbar button."""
    def __init__(self,button,parent=None):
        super().__init__(parent)
        self.anchor_button = button
        self.fade = C.QPropertyAnimation(self,b'windowOpacity',self)
        self.fade.setDuration(140)
        self.fade.setStartValue(0.)
        self.fade.setEndValue(1.)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)

    def showEvent(self,event):
        self.fade.stop()
        self.setWindowOpacity(0.)
        super().showEvent(event)
        button = self.anchor_button
        position = button.mapToGlobal(C.QPoint(0,button.height()+6))
        screen = button.screen()
        if screen is not None:
            available = screen.availableGeometry()
            position.setX(max(available.left(),min(position.x(),available.right()-self.width()+1)))
            if position.y()+self.height() > available.bottom()+1:
                position.setY(button.mapToGlobal(C.QPoint(0,-self.height()-6)).y())
            position.setY(max(available.top(),position.y()))
        self.move(position)
        self.fade.start()

    def hideEvent(self,event):
        # Closing or choosing an item during the fade must not leave a running
        # animation or a partially transparent menu on the next opening.
        self.fade.stop()
        super().hideEvent(event)
        self.setWindowOpacity(1.)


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
        pen = G.QPen(G.QColor('#0f7e87' if active else '#64748b'),1.75)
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
    """A styled switch retaining QCheckBox signals and keyboard accessibility."""
    def __init__(self,text):
        super().__init__(text)
        self.setFocusPolicy(C.Qt.StrongFocus)
        self.setAttribute(C.Qt.WA_Hover)
        self.setMinimumHeight(30)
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

    def hitButton(self,pos):
        return self.rect().contains(pos)

    def paintEvent(self,event):
        painter = G.QPainter(self)
        painter.setRenderHint(G.QPainter.Antialiasing)
        if self.slide.state() != C.QAbstractAnimation.Running:
            self.knob = 1. if self.isChecked() else 0.
        y = (self.height()-20)/2
        track = C.QRectF(1,y,34,20)
        if not self.isEnabled():
            off,on = '#e2e8f0','#e2e8f0'
        elif self.underMouse():
            off,on = '#94a3b8','#0b6a73'
        else:
            off,on = '#cbd5e1','#0f7e87'
        # Blend the track colour from off to on by the knob position.
        off,on = G.QColor(off),G.QColor(on)
        color = G.QColor.fromRgbF(*(a+(b-a)*self.knob for a,b in zip(off.getRgbF()[:3],on.getRgbF()[:3])))
        painter.setPen(C.Qt.NoPen)
        painter.setBrush(color)
        painter.drawRoundedRect(track,10,10)
        painter.setBrush(G.QColor('#ffffff'))
        painter.drawEllipse(C.QRectF(4+14*self.knob,y+3,14,14))
        painter.setPen(G.QColor('#1d2939' if self.isEnabled() else '#94a3b8'))
        painter.setFont(self.font())
        painter.drawText(self.rect().adjusted(48,0,-2,0),C.Qt.AlignLeft | C.Qt.AlignVCenter,self.text())
        painter.end()


class NumberField(W.QDoubleSpinBox):
    def __init__(self):
        super().__init__()
        self.setButtonSymbols(W.QAbstractSpinBox.NoButtons)
        self.allow_wheel_changes = True
        self.focus_after_enter = None

    def keyPressEvent(self,event):
        super().keyPressEvent(event)
        if event.key() in (C.Qt.Key_Return,C.Qt.Key_Enter) and self.focus_after_enter is not None:
            # Enter already committed the value; focus loss must not apply it twice.
            blocker = C.QSignalBlocker(self)
            self.focus_after_enter.setFocus(C.Qt.OtherFocusReason)

    def wheelEvent(self,event):
        if not self.allow_wheel_changes:
            event.ignore()
            return
        super().wheelEvent(event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        # Qt's styled NoButtons layout can collapse the editor to one pixel.
        self.lineEdit().setGeometry(self.rect().adjusted(10,5,-10,-5))

    def showEvent(self,event):
        super().showEvent(event)
        self.lineEdit().setGeometry(self.rect().adjusted(10,5,-10,-5))


class ThresholdField(W.QLineEdit):
    """A number entry that starts empty and shows an example placeholder."""
    valueChanged = C.Signal(object)
    committed = C.Signal()

    def __init__(self,placeholder,maximum):
        super().__init__()
        self.setObjectName('thresholdField')
        self.setPlaceholderText(placeholder)
        palette = self.palette()
        palette.setColor(G.QPalette.PlaceholderText,G.QColor('#94a3b8'))
        self.setPalette(palette)
        validator = G.QDoubleValidator(0,maximum,3,self)
        validator.setNotation(G.QDoubleValidator.StandardNotation)
        validator.setLocale(C.QLocale.c())
        self.setValidator(validator)
        self.maximum = maximum
        self.current = None
        self.focus_after_enter = None
        self.partner = None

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
        self.setValue(value)
        if force or self.current != previous:
            self.committed.emit()

    def keyPressEvent(self,event):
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
