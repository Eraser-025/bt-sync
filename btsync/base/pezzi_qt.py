"""I pezzi piccoli delle finestre: pulsanti, scritte, il nastro sotto la testata, i lavori lenti."""
import threading

from PyQt6.QtCore import QObject, QPointF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QPainter, QPolygonF
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from . import Errore, stili, temi


class Ponte(QObject):
    """Fa un lavoro lento lontano dalla finestra e porta qui il risultato."""
    fai = pyqtSignal(object)

    def __init__(self):
        super().__init__()
        self.fai.connect(lambda f: f())

    def lavora(self, lavoro, ok, ko=None):
        def consegna(f):
            try:
                self.fai.emit(f)
            except RuntimeError:            # l'app si è chiusa nel frattempo
                pass

        def corri():
            try:
                r = lavoro()
            except Exception as e:
                testo = str(e) if isinstance(e, Errore) else f"{e.__class__.__name__}: {e}"
                if ko:
                    consegna(lambda: ko(testo))
                return
            consegna(lambda: ok(r))
        threading.Thread(target=corri, daemon=True).start()


def dopo(oggetto, ms, fai):
    """Fra un po', se l'oggetto c'è ancora."""
    t = QTimer(oggetto, singleShot=True, interval=ms)
    t.timeout.connect(fai)
    t.timeout.connect(t.deleteLater)
    t.start()


def bottone(testo, azione, nome=None, aiuto=""):
    b = QPushButton(testo)
    b.setAutoDefault(False)
    if nome:
        b.setObjectName(nome)
    if aiuto:
        b.setToolTip(aiuto)
    b.clicked.connect(lambda: azione())
    return b


def etichetta(testo="", nome=None, a_capo=True):
    e = QLabel(testo)
    e.setTextFormat(Qt.TextFormat.PlainText)
    e.setWordWrap(a_capo)
    if nome:
        e.setObjectName(nome)
    return e


def riga(dove, *cose):
    r = QHBoxLayout()
    for c in cose:
        r.addWidget(c)
    r.addStretch(1)
    dove.addLayout(r)
    return r


def svuota(layout):
    while layout.count():
        x = layout.takeAt(0)
        if x.widget():
            x.widget().deleteLater()


class Nastro(QWidget):
    """Il nastro a strisce sotto la testata. Col tema del sistema è una riga sottile."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(8)

    def paintEvent(self, _e):
        p = QPainter(self)
        if temi.TEMA["nome"] == temi.SISTEMA:
            p.fillRect(0, 3, self.width(), 1, temi.colore("bordo"))
            return
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if stili.quale():
            stili.nastro(p, self.width(), self.height())
            return
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(temi.colore("primario"))
        a = self.height()
        for x in range(-a, self.width() + a, 24):
            p.drawPolygon(QPolygonF([QPointF(x, a), QPointF(x + a, 0), QPointF(x + a + 12, 0), QPointF(x + 12, a)]))
