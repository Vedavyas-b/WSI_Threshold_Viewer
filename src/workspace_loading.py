"""Workspace loading veil. It never resizes or snapshots the slide itself."""
from PySide6 import QtCore as C, QtGui as G, QtWidgets as W


class WorkspaceLoading(W.QWidget):
    cancelled = C.Signal()
    FADE_IN_MS, FADE_OUT_MS, FINISH_DELAY_MS = 180,160,80

    def __init__(self,parent):
        super().__init__(parent)
        self.setObjectName('workspaceLoading')
        self.setAttribute(C.Qt.WA_TranslucentBackground)
        self.setFocusPolicy(C.Qt.NoFocus)
        self.alpha = 0.
        self.requested = False
        self.card = W.QFrame(self)
        self.card.setObjectName('workspaceLoadingCard')
        layout = W.QVBoxLayout(self.card)
        layout.setContentsMargins(24,20,24,20)
        layout.setSpacing(12)
        self.title = W.QLabel('Processing slide')
        self.title.setObjectName('workspaceLoadingTitle')
        self.title.setWordWrap(True)
        self.label = W.QLabel()
        self.label.setObjectName('workspaceLoadingText')
        self.label.setWordWrap(True)
        # Reserve two lines for every stage, including percentage and elapsed
        # time. Text updates must never change the card's height.
        self.label.setFixedHeight(self.label.fontMetrics().lineSpacing()*2)
        self.label.setMinimumWidth(0)
        self.label.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Preferred)
        self.bar = W.QProgressBar()
        self.bar.setRange(0,100)
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(7)
        self.cancel_button = W.QPushButton('Cancel Loading')
        self.cancel_button.setMinimumHeight(24)
        cancel_policy = self.cancel_button.sizePolicy()
        cancel_policy.setRetainSizeWhenHidden(True)
        self.cancel_button.setSizePolicy(cancel_policy)
        self.cancel_button.clicked.connect(lambda checked=False:self.cancelled.emit())
        for widget in (self.title,self.label,self.bar,self.cancel_button):
            layout.addWidget(widget)
        # Only the small card is composited. No opacity effect on the WSI/viewport.
        self.card_opacity = W.QGraphicsOpacityEffect(self.card)
        self.card.setGraphicsEffect(self.card_opacity)
        self.card_opacity.setOpacity(0.)
        self.fade = C.QVariantAnimation(self)
        self.fade.setEasingCurve(C.QEasingCurve.OutCubic)
        self.fade.valueChanged.connect(self.set_alpha)
        self.fade.finished.connect(self.finish_fade)
        self.finish_delay = C.QTimer(self)
        self.finish_delay.setSingleShot(True)
        self.finish_delay.setInterval(self.FINISH_DELAY_MS)
        self.finish_delay.timeout.connect(self.fade_out)
        parent.installEventFilter(self)
        self.setGeometry(parent.rect())
        self.cancel_button.hide()
        self.hide()

    def eventFilter(self,watched,event):
        if watched is self.parentWidget() and event.type() in (C.QEvent.Resize,C.QEvent.Show):
            self.setGeometry(watched.rect())
            if self.requested:
                self.raise_()
        return super().eventFilter(watched,event)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.place_card()

    def place_card(self):
        width = max(1,min(380,self.width()-40))
        self.card.setFixedWidth(width)
        self.card.layout().activate()
        height = self.card.layout().sizeHint().height()
        self.card.setFixedHeight(height)
        self.card.move(max(0,(self.width()-width)//2),max(0,(self.height()-height)//2))

    def set_alpha(self,value):
        self.alpha = float(value)
        self.card_opacity.setOpacity(self.alpha)
        self.update()

    def paintEvent(self,event):
        painter = G.QPainter(self)
        color = G.QColor(226,232,240,round(195*self.alpha))
        if self.parentWidget().objectName() == 'imageWorkspace':
            painter.setRenderHint(G.QPainter.Antialiasing)
            painter.setPen(C.Qt.NoPen)
            painter.setBrush(color)
            painter.drawRoundedRect(C.QRectF(self.rect()).adjusted(1,1,-1,-1),11,11)
        else:
            painter.fillRect(self.rect(),color)
        painter.end()

    def begin(self,cancellable=False):
        self.requested = True
        self.finish_delay.stop()
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents,False)
        self.cancel_button.setEnabled(True)
        self.cancel_button.setText('Cancel Loading')
        self.cancel_button.setVisible(cancellable)
        self.title.setText('Loading slide' if cancellable else 'Processing slide')
        self.setGeometry(self.parentWidget().rect())
        self.place_card()
        self.show()
        self.raise_()
        self.animate(1.,self.FADE_IN_MS)

    def update_text(self,text):
        self.label.setText(text)
        self.place_card()

    def end(self):
        self.requested = False
        # Release input immediately; the remaining veil is only a visual fade.
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents,True)
        self.fade.stop()
        if self.isHidden() or self.alpha <= .001:
            self.hide()
            return
        self.finish_delay.start()

    def dismiss(self):
        """Release the workspace immediately for routine heatmap updates."""
        self.requested = False
        self.finish_delay.stop()
        self.fade.stop()
        self.set_alpha(0.)
        self.setAttribute(C.Qt.WA_TransparentForMouseEvents,True)
        self.hide()

    def raise_above_content(self,*args):
        if not self.isHidden():
            self.raise_()

    def fade_out(self):
        if not self.requested:
            self.animate(0.,self.FADE_OUT_MS)

    def animate(self,target,duration):
        self.fade.stop()
        self.fade.setDuration(duration)
        self.fade.setStartValue(self.alpha)
        self.fade.setEndValue(target)
        self.fade.start()

    def finish_fade(self):
        if not self.requested and self.alpha <= .001:
            self.hide()
