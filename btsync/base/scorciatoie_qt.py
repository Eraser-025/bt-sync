"""Le scorciatoie da tastiera, che l'utente può cambiare.

  scorciatoie = Scorciatoie(finestra, [Azione("avanti", _("Next"), ["Right", "Space"], self.avanti), …])
  scorciatoie["avanti"]        la QAction, da mettere su pulsanti e menu
"""
from PyQt6.QtCore import QEvent, QObject, Qt
from PyQt6.QtGui import QAction, QKeySequence
from PyQt6.QtWidgets import QAbstractItemView, QHeaderView, QKeySequenceEdit, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget

from . import impostazioni
from .lingua import _
from .pezzi_qt import bottone, dopo, etichetta, riga

QUANTE = 2                  # tasti per ogni azione


class Azione:
    def __init__(self, ida, nome, tasti, fai):
        self.id, self.nome, self.tasti, self.fai = ida, nome, tasti, fai


class Scorciatoie(QObject):
    def __init__(self, finestra, azioni):
        super().__init__(finestra)
        self.azioni, self.q = azioni, {}
        for a in azioni:
            x = QAction(a.nome, finestra)
            x.triggered.connect(lambda _on=False, f=a.fai: f())
            finestra.addAction(x)
            self.q[a.id] = x
        self.applica()

    def __getitem__(self, ida):
        return self.q[ida]

    def tasti(self, ida):
        """I tasti di un'azione: quelli dell'utente, se li ha cambiati."""
        scelti = impostazioni.leggi("scorciatoie").get(ida)
        if isinstance(scelti, list) and all(isinstance(x, str) for x in scelti):
            return scelti[:QUANTE]
        return next(a.tasti for a in self.azioni if a.id == ida)[:QUANTE]

    def applica(self):
        for a in self.azioni:
            t = [x for x in self.tasti(a.id) if x]
            self.q[a.id].setShortcuts([QKeySequence(x) for x in t])
            scritti = ", ".join(QKeySequence(x).toString(QKeySequence.SequenceFormat.NativeText) for x in t)
            self.q[a.id].setToolTip(f"{a.nome} ({scritti})" if scritti else a.nome)

    def metti(self, ida, posto, tasto):
        """Dà un tasto a un'azione; se era di un'altra glielo toglie. Ritorna il nome dell'altra, o ""."""
        tolta, tutte = "", {a.id: [*self.tasti(a.id), "", ""][:QUANTE] for a in self.azioni}
        if tasto:
            for a in self.azioni:
                for i, t in enumerate(tutte[a.id]):
                    if QKeySequence(t) == QKeySequence(tasto) and (a.id, i) != (ida, posto):
                        tutte[a.id][i] = ""
                        tolta = a.nome if a.id != ida else tolta
        tutte[ida][posto] = tasto
        predefinite = {a.id: [*a.tasti, "", ""][:QUANTE] for a in self.azioni}
        impostazioni.imposta(scorciatoie={k: v for k, v in tutte.items() if v != predefinite[k]})
        self.applica()
        return tolta

    def ripristina(self):
        impostazioni.imposta(scorciatoie={})
        self.applica()


class CampoTasto(QKeySequenceEdit):
    """Un tasto solo: vale appena premuto. Canc o Backspace lo tolgono."""

    def __init__(self, tasto, cambiato):
        super().__init__(QKeySequence(tasto))
        self.setMaximumSequenceLength(1)
        self.setClearButtonEnabled(True)
        self.prima, self.cambiato = tasto, cambiato
        self.editingFinished.connect(self._finito)
        self.keySequenceChanged.connect(lambda s: self._finito() if s.isEmpty() else None)

    def event(self, e):
        # Tab e le frecce devono arrivare qui, non cambiare campo
        if e.type() == QEvent.Type.KeyPress and e.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace) and not e.modifiers():
            self.clear()
            return True
        return super().event(e)

    def _finito(self):
        t = self.keySequence().toString(QKeySequence.SequenceFormat.PortableText)
        if t != self.prima:
            self.prima = t
            self.cambiato(t)


class SchedaScorciatoie(QWidget):
    def __init__(self, scorciatoie):
        super().__init__()
        self.s = scorciatoie
        q = QVBoxLayout(self)
        q.setContentsMargins(16, 10, 16, 14)
        q.setSpacing(10)
        q.addWidget(etichetta(_("Click a box and press the keys you want. Two for each command; Delete empties the box."), "nota"))
        self.t = QTableWidget(len(scorciatoie.azioni), 1 + QUANTE)
        self.t.setHorizontalHeaderLabels([_("Command"), _("Keys"), _("Or")])
        self.t.verticalHeader().hide()
        self.t.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.t.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        q.addWidget(self.t, 1)
        self.esito = etichetta("", "avviso")
        riga(q, bottone(_("Back to the original keys"), self._ripristina), self.esito)
        self.riempi()

    def riempi(self):
        for r, a in enumerate(self.s.azioni):
            self.t.setItem(r, 0, QTableWidgetItem(a.nome))
            tasti = [*self.s.tasti(a.id), "", ""]
            for i in range(QUANTE):
                c = CampoTasto(tasti[i], lambda t, a=a, i=i: self._cambia(a, i, t))
                c.setAccessibleName(a.nome)
                self.t.setCellWidget(r, 1 + i, c)
        self.t.verticalHeader().setMinimumSectionSize(38)
        self.t.verticalHeader().setDefaultSectionSize(38)

    def _cambia(self, azione, posto, tasto):
        tolta = self.s.metti(azione.id, posto, tasto)
        self.esito.setText(_("Those keys were of “{nome}”: now it does not have them any more.").format(nome=tolta) if tolta else "")
        if tolta:                               # i campi si rifanno dopo, non mentre uno di loro sta parlando
            dopo(self, 0, self.riempi)

    def _ripristina(self):
        self.s.ripristina()
        self.esito.setText("")
        self.riempi()
