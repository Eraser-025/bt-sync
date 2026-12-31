"""La finestra di partenza di ogni app: testata coi pulsanti, nastro, impostazioni, aggiornamenti, posto sullo schermo.

L'app la estende: riempie self.corpo (un QVBoxLayout), aggiunge pulsanti con self.testata.aggiungi(…), e se vuole ridefinisce
schede() → [(nome, widget)] delle sue impostazioni, apri(percorsi), puo_chiudere() → bool, nascosta(),
tema_cambiato(), voci_opzioni() → [opzioni.voce(…)] da mostrare anche in Eraser Launcher.
"""
import sys

from PyQt6.QtCore import QByteArray, QEvent, QProcess, Qt
from PyQt6.QtGui import QIcon, QPainter
from PyQt6.QtWidgets import QAbstractButton, QApplication, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox, QSystemTrayIcon, QVBoxLayout, QWidget

from . import COMANDO, ICONA, NOME, RADICE, VERSIONE, aggiornamenti, blocco, cornice_qt, impostazioni, sistema, stili
from .lingua import _
from .pezzi_qt import Nastro, Ponte, bottone, dopo, etichetta


class Testata(QWidget):
    """Icona, nome, i pulsanti dell'app e quello delle impostazioni."""

    def __init__(self, finestra):
        super().__init__()
        self.setObjectName("testata")
        self.setMinimumHeight(40)
        self.r = QHBoxLayout(self)
        self.r.setSpacing(10)
        self.logo = QLabel()
        self.logo.setPixmap(QIcon(str(ICONA)).pixmap(32, 32))
        self.titolo = etichetta(NOME, "grande", False)
        self.versione = etichetta(f"v{VERSIONE}", "nota", False)
        for w in (self.logo, self.titolo, self.versione):
            self.r.addWidget(w)
        self.r.addStretch(1)
        self.b_impostazioni = bottone(_("⚙ Settings"), finestra.apri_impostazioni)
        self.r.addWidget(self.b_impostazioni)
        self.margini()

    def aggiungi(self, w):
        """Un pulsante dell'app, prima di quello delle impostazioni. Le scritte hanno i colori dei pannelli: sulla fascia colorata di un tema
        stanno in una finestrella (stili.foglio), o non si leggerebbero."""
        if not isinstance(w, QAbstractButton):
            w.setProperty("incasso", True)
            w.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.r.insertWidget(self.r.count() - 1, w)

    def margini(self):
        self.r.setContentsMargins(*cornice_qt.margini(0, cornice_qt.margine()))


class Centro(QWidget):
    """Il corpo della finestra. Dietro la testata disegna la fascia del tema, da un bordo all'altro."""
    testata = None

    def paintEvent(self, _e):
        if self.testata and self.testata.isVisible():
            stili.testata(QPainter(self), self.width(), self.testata.geometry().bottom() + 5)


class FinestraBase(QMainWindow):
    scorciatoie = None
    era_ingrandita = False
    servizio = None                             # chi ascolta le altre aperture (unica_qt)
    sbloccata = True                            # nascosta nella tray torna protetta
    _uscita = False
    _chiedo = False
    MARGINI = (14, 8, 14, 12)

    def __init__(self, gestore_temi, misura=(1180, 780), minima=(760, 520)):
        super().__init__()
        self.temi = gestore_temi
        self.ponte = Ponte()
        self.lavora = self.ponte.lavora
        self.cercando = False
        self.setWindowTitle(NOME)
        self.setMinimumSize(*minima)
        self.resize(*misura)
        centro = Centro()
        self.setCentralWidget(centro)
        v = QVBoxLayout(centro)
        v.setContentsMargins(*self.MARGINI)
        v.setSpacing(8)
        self.testata = centro.testata = Testata(self)
        self.nastro = Nastro()
        v.addWidget(self.testata)
        v.addWidget(self.nastro)
        self.corpo = QVBoxLayout()
        self.corpo.setSpacing(8)
        v.addLayout(self.corpo, 1)
        t = self.testata
        cornice_qt.applica(self, [t, t.titolo, t.logo, t.versione], self._barra_nostra())
        t.margini()
        if g := impostazioni.leggi("geometria"):
            self.restoreGeometry(QByteArray.fromHex(g.encode()))
        gestore_temi.cambiato.connect(self._tema)
        self.tray = None
        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray = QSystemTrayIcon(QIcon(str(ICONA)), self)
            self.tray.setToolTip(NOME)
            m = QMenu(self)
            m.addAction(_("Show / hide"), self.mostra_nascondi)
            m.addAction(_("Settings…"), lambda: self.richiesta("impostazioni", []))
            m.addSeparator()
            m.addAction(_("Exit"), self.esci)
            self.tray.setContextMenu(m)
            self.tray.activated.connect(lambda r: self.mostra_nascondi() if r == QSystemTrayIcon.ActivationReason.Trigger else None)
            self.tray.show()

    # ---------------------------------------------------------------- da ridefinire nell'app
    def schede(self):
        return []

    def apri(self, _percorsi):
        """File o cartelle dati all'avvio."""

    def puo_chiudere(self):
        return True

    def nascosta(self):
        """È appena andata nella tray: qui si ferma ciò che non deve restare acceso o aperto."""

    def si_aggiorna(self):
        """Questa copia sa aggiornarsi? Chi ridefinisce cerca_aggiornamenti risponde per conto suo."""
        return aggiornamenti.installabile()

    @staticmethod
    def voci_opzioni():
        return []

    def tema_cambiato(self):
        """Per chi tiene da parte immagini o colori del tema."""

    # ---------------------------------------------------------------- aspetto
    def _barra_nostra(self):
        b = impostazioni.leggi("barra")
        return not self.temi.di_sistema if b == "auto" else b != "sistema"

    def sistema_barra(self):
        """Barra del titolo nostra o del sistema, secondo le impostazioni."""
        if self._cornice.accesa != self._barra_nostra():
            cornice_qt.accendi(self, self._barra_nostra())
            self.testata.margini()

    def schermo_intero(self, si):
        """Solo il corpo della finestra, senza testata né bordi."""
        for w in (self.testata, self.nastro):
            w.setVisible(not si)
        self._cornice.pulsanti.setVisible(not si and self._cornice.accesa)
        self.centralWidget().layout().setContentsMargins(*((0, 0, 0, 0) if si else self.MARGINI))
        if si:
            self.era_ingrandita = self.isMaximized()
            self.showFullScreen()
        elif self.era_ingrandita:
            self.showMaximized()
        else:
            self.showNormal()

    def _tema(self):
        self.sistema_barra()
        self.tema_cambiato()

    def apri_impostazioni(self, scheda=0):
        from .impostazioni_qt import Impostazioni
        Impostazioni(self, scheda).exec()

    # ---------------------------------------------------------------- aggiornamenti
    def cerca_aggiornamenti(self, silenzioso):
        """All'avvio in silenzio: si parla solo se c'è una versione nuova."""
        if self.cercando:
            return
        self.cercando = True

        def ko(e):
            self.cercando = False
            if not silenzioso:
                QMessageBox.warning(self, _("Updates"), e)

        def ok(i):
            self.cercando = False
            if i["disponibile"]:
                self._proponi(i)
            elif not silenzioso:
                QMessageBox.information(self, _("Updates"), _("{nome} {versione} is up to date.").format(nome=NOME, versione=VERSIONE))
        self.lavora(aggiornamenti.cerca, ok, ko)

    def _proponi(self, i):
        m = QMessageBox(QMessageBox.Icon.Question, _("New version"), _("{nome} {ultima} is available (here: {versione}).").format(
            nome=NOME, ultima=i["ultima"], versione=VERSIONE), parent=self)
        m.setInformativeText("\n".join("• " + n for n in i["novita"][:8]))
        si = m.addButton(_("Update"), QMessageBox.ButtonRole.AcceptRole)
        m.addButton(_("Cancel"), QMessageBox.ButtonRole.RejectRole)
        m.exec()
        if m.clickedButton() is si:
            self.setWindowTitle(NOME + " · " + _("updating…"))

            def fine(testo, bene):
                self.setWindowTitle(NOME)
                if not bene:
                    QMessageBox.warning(self, _("Updates"), testo)
                elif sistema.WINDOWS:
                    self.esci()                 # l'installatore aspetta che si chiuda, poi la riapre
                elif QMessageBox.question(self, _("Updates"), _("Done. Open {nome} again now, to use the new version?").format(nome=NOME)) \
                        == QMessageBox.StandardButton.Yes and self.esci():
                    QProcess.startDetached(sys.executable, [str(RADICE / COMANDO)])
            self.lavora(lambda: aggiornamenti.installa(i["da"]), lambda _r: fine("", True), lambda e: fine(e, False))

    def avviata(self):
        """Dopo la prima apertura, senza rallentarla."""
        if impostazioni.leggi("cerca_aggiornamenti") and self.si_aggiorna():
            dopo(self, 2500, lambda: self.cerca_aggiornamenti(True))

    def uscita(self):
        """Il programma sta per finire, la finestra è già chiusa: qui l'app aspetta o ferma i suoi processi."""

    # ---------------------------------------------------------------- mostrare, nascondere, uscire
    def mostra(self):
        """In primo piano. Se era nella tray e l'app è protetta, prima chiede l'autorizzazione. → si vede?"""
        if not self.isVisible() and not self.sbloccata and blocco.serve():
            from .blocco_qt import autorizza
            if self._chiedo:
                return False
            self._chiedo = True
            try:
                if not autorizza(_("{nome} is protected: your authorization is needed to open it.").format(nome=NOME)):
                    return False
            finally:
                self._chiedo = False
        self.sbloccata = True
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        su = QApplication.activeModalWidget() or self
        su.raise_()
        su.activateWindow()
        return True

    def nascondi(self):
        self._ricorda_posto()
        self.hide()
        self.sbloccata = False
        self.nascosta()

    def mostra_nascondi(self):
        if self.isVisible() and not self.isMinimized() and not QApplication.activeModalWidget():
            self.nascondi()
        else:
            self.mostra()

    def richiesta(self, fai, file):
        """Dall'avvio, dalla tray o da un'altra apertura dell'app: mostra | impostazioni | niente."""
        if fai == "niente" or not self.mostra() or QApplication.activeModalWidget():
            return
        if file:
            self.apri(file)
        if fai == "impostazioni":
            dopo(self, 0, self.apri_impostazioni)

    def esci(self):
        """Chiude davvero, anche con la tray. → False se l'app ha detto di no."""
        self._uscita = True
        self._uscita = self.close()
        return self._uscita

    def _ricorda_posto(self):
        impostazioni.imposta(geometria=bytes(self.saveGeometry().toHex()).decode())

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.temi.applica()                 # cambiate da Eraser Launcher mentre l'app era aperta
            self.sistema_barra()

    def closeEvent(self, e):
        if not self._uscita and self.tray and impostazioni.leggi("chiudi_in_tray"):
            e.ignore()
            self.nascondi()
            if not impostazioni.leggi("avvisato_tray"):
                impostazioni.imposta(avvisato_tray=True)
                self.tray.showMessage(NOME, _("Running in the tray: click the icon to reopen, right-click → Exit to close."), QIcon(str(ICONA)), 5000)
            return
        if not self.puo_chiudere():
            e.ignore()
            return
        self._ricorda_posto()
        e.accept()
        if self.tray:
            self.tray.hide()
        if self.servizio:
            self.servizio.close()               # subito: una nuova apertura non deve parlare con chi sta uscendo
            QApplication.exit(0)


def direzione(app: QApplication, codice):
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if codice[:2] in ("ar", "fa", "he", "ur") else Qt.LayoutDirection.LeftToRight)
