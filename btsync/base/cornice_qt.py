"""Finestra senza la barra del sistema: pulsanti riduci / ingrandisci / chiudi a tema, in alto a destra (a sinistra in arabo).

Viene da App Base. I colori li mette temi.py a ogni cambio di tema.

  cornice_qt.applica(finestra, trascina=[testata])   prima di finestra.show()

- `trascina`: i widget da cui si sposta la finestra (la testata); doppio clic = ingrandisci / ripristina.
- I bordi (6 px) ridimensionano la finestra; spostamento e ridimensionamento li fa il gestore delle
  finestre (startSystemMove / startSystemResize), quindi funzionano anche su Wayland.
- `margine()`: quanto spazio lasciare a destra nella testata per non finire sotto i pulsanti.
- I testi sono in inglese: `cornice_qt.traduci = _` li fa passare dalle traduzioni dell'app.
- `applica(..., attiva=False)` lascia la barra del sistema; `accendi(finestra, sì)` cambia a finestra aperta.
"""

from PyQt6.QtCore import QEvent, QObject, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QCursor, QLinearGradient, QPainter, QPen
from PyQt6.QtWidgets import QAbstractButton, QApplication, QHBoxLayout, QWidget

BORDO = 6            # px sensibili per ridimensionare
LARGHEZZA = 46       # di ogni pulsante
ALTEZZA = 30
_attiva = False


def _(testo):
    """La cambia l'app: cornice_qt.traduci = la sua funzione delle traduzioni."""
    return traduci(testo)


traduci = str

CIANO, GIALLO, ROSSO, TESTO = "#00f0ff", "#fcee09", "#ff3355", "#e6ecff"
RAGGIO, LUCIDO = 0, False            # angoli dei pulsanti e riflesso di vetro, secondo lo stile del tema


def margine():
    """Spazio da lasciare libero a destra nella testata (0 se c'è la barra del sistema)."""
    return 3 * LARGHEZZA + 24 if _attiva else 0


def margini(inizio, fine):
    """(sinistra, sopra, destra, sotto) per il layout della testata: Qt non gira i margini con le lingue da destra."""
    return (fine, 0, inizio, 0) if QApplication.layoutDirection() == Qt.LayoutDirection.RightToLeft else (inizio, 0, fine, 0)


def _punto(ev):
    """Dov'è il mouse sullo schermo, con Qt 6 e con Qt 5."""
    return ev.globalPosition().toPoint() if hasattr(ev, "globalPosition") else ev.globalPos()


class Pulsante(QAbstractButton):
    """– □ ✕ disegnati: contorno al passaggio del mouse, il chiudi diventa rosso."""

    def __init__(self, tipo, parent):
        super().__init__(parent)
        self.tipo = tipo
        self.setFixedSize(LARGHEZZA, ALTEZZA)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip({"riduci": _("Minimize"), "ingrandisci": _("Maximize / restore"), "chiudi": _("Close")}[tipo])
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def sizeHint(self):
        return QSize(LARGHEZZA, ALTEZZA)

    @staticmethod
    def _riempi(p, r, colore):
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(colore)
        p.drawRoundedRect(r, RAGGIO, RAGGIO)

    def _vetro(self, p, r, sopra):
        """Pulsante sempre visibile, col riflesso a metà; il chiudi è rosso anche a riposo."""
        g = QLinearGradient(r.topLeft(), r.bottomLeft())
        tinta = QColor(ROSSO) if self.tipo == "chiudi" else QColor(TESTO)
        for dove, alfa in ((0, 110), (0.48, 60), (0.5, 25), (1, 70)):
            c = QColor(tinta)
            c.setAlpha(min(255, alfa + (40 if sopra else 0)))
            g.setColorAt(dove, c)
        self._riempi(p, r, g)

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        sopra = self.underMouse()
        premuto = self.isDown()
        accento = QColor(ROSSO if self.tipo == "chiudi" else CIANO)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if LUCIDO:
            self._vetro(p, r, sopra)
        if premuto or (sopra and self.tipo == "chiudi"):
            fondo = QColor(accento)
            fondo.setAlpha(230 if premuto else 200)
            self._riempi(p, r, fondo)
        elif sopra:
            fondo = QColor(accento)
            fondo.setAlpha(40)
            self._riempi(p, r, fondo)
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(accento, 1))
            p.drawRoundedRect(r, RAGGIO, RAGGIO)
        col = QColor("#000000") if (premuto or (sopra and self.tipo == "chiudi")) else \
            (accento if sopra else QColor(TESTO))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(col, 1.6))
        cx, cy, s = r.center().x(), r.center().y(), 5.5
        if self.tipo == "riduci":
            p.drawLine(int(cx - s), int(cy + 3), int(cx + s), int(cy + 3))
        elif self.tipo == "ingrandisci":
            w = self.window()
            if w.isMaximized():          # due quadrati sovrapposti = ripristina
                p.drawRect(QRectF(cx - s + 2, cy - s, 2 * s - 2, 2 * s - 2))
                p.fillRect(QRectF(cx - s, cy - s + 2, 2 * s - 2, 2 * s - 2), p.background())
                p.drawRect(QRectF(cx - s, cy - s + 2, 2 * s - 2, 2 * s - 2))
            else:
                p.drawRect(QRectF(cx - s, cy - s, 2 * s, 2 * s))
        else:
            p.drawLine(int(cx - s), int(cy - s), int(cx + s), int(cy + s))
            p.drawLine(int(cx - s), int(cy + s), int(cx + s), int(cy - s))
        # angolino giallo, come le card
        if sopra and self.tipo != "chiudi" and not RAGGIO:
            p.setPen(QPen(QColor(GIALLO), 2))
            p.drawLine(int(r.right() - 6), int(r.top() + 1), int(r.right()), int(r.top() + 1))


class Pulsanti(QWidget):
    def __init__(self, finestra, parte=None):
        super().__init__(finestra)
        self.finestra, self.parte = finestra, parte
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(2)
        self.b_riduci = Pulsante("riduci", self)
        self.b_ingr = Pulsante("ingrandisci", self)
        self.b_chiudi = Pulsante("chiudi", self)
        for b in (self.b_riduci, self.b_ingr, self.b_chiudi):
            h.addWidget(b)
        self.b_riduci.clicked.connect(finestra.showMinimized)
        self.b_ingr.clicked.connect(lambda: alterna_ingrandita(finestra))
        self.b_chiudi.clicked.connect(finestra.close)
        self.adjustSize()

    def colloca(self):
        testata = next(iter(self.parte.trascina), self.finestra) if self.parte else self.finestra
        rovescio = testata.layoutDirection() == Qt.LayoutDirection.RightToLeft            # arabo: a sinistra, se la testata è girata
        self.move(8 if rovescio else self.finestra.width() - self.width() - 8, 6)
        self.raise_()


def alterna_ingrandita(w):
    if w.isMaximized():
        w.showNormal()
    else:
        w.showMaximized()


GUARDATI = frozenset((QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.WindowStateChange, QEvent.Type.Leave, QEvent.Type.MouseMove,
                      QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonDblClick))


class _Cornice(QObject):
    """Sposta (dalla testata), ridimensiona (dai bordi) e tiene i pulsanti al loro posto."""

    accesa = True
    w = None             # resta questo quando Python smaltisce la finestra: Qt può mandare ancora qualche evento
    cursore = False

    def __init__(self, finestra, trascina):
        super().__init__(finestra)
        self.w = finestra
        self.trascina = list(trascina)
        self.pulsanti = Pulsanti(finestra, self)
        finestra.installEventFilter(self)
        QApplication.instance().installEventFilter(self)

    def _bordi(self, glob):
        w = self.w
        if w.isMaximized() or w.isFullScreen():
            return Qt.Edge(0)
        p = w.mapFromGlobal(glob)
        e = Qt.Edge(0)
        if 0 <= p.y() < w.height() and -1 <= p.x() < BORDO:
            e |= Qt.Edge.LeftEdge
        if 0 <= p.y() < w.height() and w.width() - BORDO <= p.x() <= w.width():
            e |= Qt.Edge.RightEdge
        if 0 <= p.x() < w.width() and -1 <= p.y() < BORDO:
            e |= Qt.Edge.TopEdge
        if 0 <= p.x() < w.width() and w.height() - BORDO <= p.y() <= w.height():
            e |= Qt.Edge.BottomEdge
        return e

    @staticmethod
    def _forma(e):
        E = Qt.Edge
        if e in (E.LeftEdge | E.TopEdge, E.RightEdge | E.BottomEdge):
            return Qt.CursorShape.SizeFDiagCursor
        if e in (E.RightEdge | E.TopEdge, E.LeftEdge | E.BottomEdge):
            return Qt.CursorShape.SizeBDiagCursor
        if e & (E.LeftEdge | E.RightEdge):
            return Qt.CursorShape.SizeHorCursor
        return Qt.CursorShape.SizeVerCursor

    def _metti_cursore(self, e):
        if e and not self.cursore:
            QApplication.setOverrideCursor(QCursor(self._forma(e)))
            self.cursore = e
        elif e and e != self.cursore:
            QApplication.changeOverrideCursor(QCursor(self._forma(e)))
            self.cursore = e
        elif not e and self.cursore:
            QApplication.restoreOverrideCursor()
            self.cursore = False

    def eventFilter(self, ogg, ev):
        t = ev.type()
        if t not in GUARDATI or self.w is None or not self.accesa:       # a ogni cambio di tema passano di qui decine di migliaia di eventi
            return False
        if ogg is self.w:
            if t in (QEvent.Type.Resize, QEvent.Type.Show):
                self.pulsanti.colloca()
            elif t == QEvent.Type.WindowStateChange:
                self.pulsanti.b_ingr.update()
            return False
        if not isinstance(ogg, QWidget) or ogg.window() is not self.w:
            if t == QEvent.Type.Leave and self.cursore:
                self._metti_cursore(Qt.Edge(0))
            return False
        if t == QEvent.Type.MouseMove and not (ev.buttons() & Qt.MouseButton.LeftButton):
            self._metti_cursore(self._bordi(_punto(ev)))
        elif t == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            e = self._bordi(_punto(ev))
            handle = self.w.windowHandle()
            if e and handle:
                handle.startSystemResize(e)
                return True
            if ogg in self.trascina and handle:
                handle.startSystemMove()
                return True
        elif t == QEvent.Type.MouseButtonDblClick and ev.button() == Qt.MouseButton.LeftButton \
                and ogg in self.trascina:
            alterna_ingrandita(self.w)
            return True
        return False


def applica(finestra, trascina=(), attiva=True):
    """Prepara i pulsanti a tema; con attiva=True toglie subito la barra del sistema. Prima di finestra.show()."""
    finestra._cornice = _Cornice(finestra, trascina)
    accendi(finestra, attiva)
    return finestra._cornice


def accendi(finestra, attiva):
    """Barra nostra o del sistema, anche a finestra aperta (Qt la nasconde un attimo: qui si riapre com'era)."""
    global _attiva
    c = finestra._cornice
    _attiva = c.accesa = bool(attiva)
    c.pulsanti.setVisible(_attiva)
    if not _attiva:
        c._metti_cursore(Qt.Edge(0))
    if bool(finestra.windowFlags() & Qt.WindowType.FramelessWindowHint) != _attiva:
        aperta, stato = finestra.isVisible(), finestra.windowState()
        finestra.setWindowFlag(Qt.WindowType.FramelessWindowHint, _attiva)
        if aperta:
            finestra.setWindowState(stato)
            finestra.show()
    c.pulsanti.colloca()


__all__ = ["accendi", "alterna_ingrandita", "applica", "margine", "margini"]
