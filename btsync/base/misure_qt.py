"""Niente scritte tagliate: dialoghi e pop-up non scendono sotto lo spazio che serve a quello che contengono.

Viene da App Base.

Perché serve: una larghezza minima messa a mano scavalca quella calcolata da Qt, e l'altezza minima di Qt non conta
le righe dei testi a capo: rimpicciolendo la finestra sparivano delle righe (anche metà della chiave di recupero).
I pop-up con un messaggio corto, poi, erano più stretti del loro titolo.
"""

from PyQt6.QtCore import QEvent, QObject
from PyQt6.QtGui import QFontMetrics
from PyQt6.QtWidgets import QApplication, QDialog, QFileDialog, QLayout, QMessageBox, QSizePolicy, QSpacerItem, QWidget

BARRA_TITOLO = 160          # icona e pulsanti della barra del sistema, con un po' di margine


def _larghezza_titolo(w):
    return round(QFontMetrics(QApplication.font()).horizontalAdvance(w.windowTitle()) * 1.1) + BARRA_TITOLO


def _allarga_messaggio(w):
    """QMessageBox decide da solo la sua misura a ogni apertura: si allarga con uno spazio nella griglia."""
    g = w.layout()
    if g is None or getattr(w, "_misure_fatte", False):
        return
    w._misure_fatte = True
    g.addItem(QSpacerItem(_larghezza_titolo(w), 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed),
              g.rowCount(), 0, 1, g.columnCount())


def _adatta(w):
    lay = w.layout()
    if lay is None or lay.sizeConstraint() == QLayout.SizeConstraint.SetFixedSize:
        return
    if not hasattr(w, "_minimo_suo"):
        w._minimo_suo = w.minimumSize()           # quello scelto dal programma: non si scende mai sotto
    minimo = lay.totalMinimumSize()
    largo = max(w._minimo_suo.width(), minimo.width(), _larghezza_titolo(w))
    alto = max(w._minimo_suo.height(), minimo.height())
    if lay.hasHeightForWidth():
        alto = max(alto, lay.minimumHeightForWidth(max(largo, w.width())))
    schermo = w.screen()
    if schermo is not None:
        area = schermo.availableGeometry()
        largo, alto = min(largo, area.width()), min(alto, area.height())
    if (largo, alto) != (w.minimumWidth(), w.minimumHeight()):
        w.setMinimumSize(largo, alto)


class Guardia(QObject):
    """Filtro dell'applicazione: guarda solo i dialoghi, quando si aprono, cambiano contenuto o misura."""

    TIPI = (QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.LayoutRequest, QEvent.Type.Resize)

    def eventFilter(self, ogg, ev):
        t = ev.type()
        if t not in self.TIPI or not isinstance(ogg, QDialog) or isinstance(ogg, QFileDialog):
            return False
        if isinstance(ogg, QMessageBox):
            if t == QEvent.Type.Polish:           # prima che calcoli la sua misura
                _allarga_messaggio(ogg)
        elif t != QEvent.Type.Polish:
            if t == QEvent.Type.Show:             # le scritte erano state misurate prima del foglio di stile
                for figlio in ogg.findChildren(QWidget):
                    figlio.updateGeometry()
            _adatta(ogg)
        return False


def applica(app):
    if getattr(app, "_guardia_misure", None) is None:
        app._guardia_misure = Guardia(app)
        app.installEventFilter(app._guardia_misure)
