"""Il main di ogni app:  avvio.main(Finestra)   dove Finestra(gestore_temi) estende FinestraBase.

  <app> [file o cartelle…]    apre la finestra (se è già aperta, passa tutto a quella)
  <app> --tray                parte nascosta nella tray
  <app> --impostazioni        apre le impostazioni (lo usa Eraser Launcher)
  <app> --versione            il numero
  <app> opzioni …             le impostazioni semplici, per Eraser Launcher (opzioni.py)
"""
import signal
import sys
import time

from . import DESKTOP, ICONA, NOME, REGISTRO, SLUG, VERSIONE, Errore, accesso, impostazioni, sistema


def voci_opzioni(finestra=None):
    """Le solite di tutte le app, poi quelle dell'app (Finestra.voci_opzioni)."""
    from . import temi
    from .lingua import _, testi
    from .opzioni import Voce, voce
    colori = [Voce("tema", _("Color theme"), lambda: temi.scelta(impostazioni.tutte(), "tema"), lambda v: impostazioni.imposta(tema=v), temi.nomi("tema"))] if impostazioni.leggi("tema_auto") == "no" else [
        voce("tema_chiaro", _("Light theme"), temi.nomi("tema_chiaro")), voce("tema_scuro", _("Dark theme"), temi.nomi("tema_scuro"))]
    return [voce("lingua", _("Language"), [("", _("Language of the system")), *sorted(testi().available().items(), key=lambda x: x[1].lower())]),
            Voce("avvio", _("Start at system login (hidden in tray)"), accesso.attivo, accesso.imposta),
            voce("chiudi_in_tray", _("✕ hides it in the tray instead of closing it")),
            voce("cerca_aggiornamenti", _("Look for a new version every time the app opens")),
            voce("tema_auto", _("Change of theme"), temi.quando()), *colori,
            voce("barra", _("Title bar"), temi.barre()),
            *(finestra.voci_opzioni() if finestra else [])]


def prepara(app):
    """Nome, icona, lingua, errori, misure e tema di una QApplication: anche per le finestre che non sono FinestraBase. → il gestore dei temi"""
    from PyQt6.QtCore import QLibraryInfo, QLocale, QTranslator
    from PyQt6.QtGui import QIcon

    from . import cornice_qt, errori_qt, misure_qt, temi
    from .finestra_qt import direzione
    from .lingua import _, testi
    sistema.identita(SLUG)
    app.setApplicationName(SLUG)
    app.setApplicationDisplayName(NOME)
    app.setDesktopFileName(DESKTOP)
    app.setWindowIcon(QIcon(str(ICONA)))
    codice = testi().code
    cornice_qt.traduci = errori_qt.traduci = _
    direzione(app, codice)
    traduttore = QTranslator(app)               # i pulsanti e le finestre di Qt
    if codice != "en" and traduttore.load(QLocale(codice), "qtbase", "_", QLibraryInfo.path(QLibraryInfo.LibraryPath.TranslationsPath)):
        app.installTranslator(traduttore)
    errori_qt.installa(NOME, REGISTRO)
    misure_qt.applica(app)
    return temi.avvia(app)


def main(finestra, argomenti=None):
    a = sys.argv[1:] if argomenti is None else list(argomenti)
    sistema.uscita_leggibile()
    if a[:1] in (["--versione"], ["--version"]):
        print(VERSIONE)
        return 0
    if a[:1] == ["opzioni"]:
        from .opzioni import comando
        try:
            voci = voci_opzioni(finestra)
        except Errore as e:
            print(e, file=sys.stderr)
            return 1
        return comando(a[1:], voci)
    nella_tray, pannello = "--tray" in a, "--impostazioni" in a
    a = [x for x in a if x not in ("--tray", "--impostazioni")]

    from . import unica_qt
    if unica_qt.chiama("impostazioni" if pannello else "niente" if nella_tray else "mostra", a):
        return 0

    from PyQt6.QtCore import QEvent, QTimer
    from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon

    from . import blocco, languages_qt, temi_rete
    from .blocco_qt import autorizza
    from .lingua import _, testi
    app = QApplication([SLUG])
    try:
        gestore = prepara(app)
        app.setQuitOnLastWindowClosed(False)    # si esce solo con FinestraBase.esci
        limite = time.monotonic() + 20
        while nella_tray and not QSystemTrayIcon.isSystemTrayAvailable() and time.monotonic() < limite:
            app.processEvents()                 # all'accesso la barra può arrivare dopo di noi
            time.sleep(0.2)
        nella_tray = nella_tray and QSystemTrayIcon.isSystemTrayAvailable()
        if not nella_tray and blocco.serve() and not autorizza(_("{nome} is protected: your authorization is needed to open it.").format(nome=NOME)):
            return 0
        if impostazioni.leggi("aggiorna_lingue"):
            languages_qt.look_for_news(testi(), lambda: None)       # si vedono alla prossima apertura
        temi_rete.in_silenzio()
        w = finestra(gestore)
    except Errore as e:
        QMessageBox.critical(None, NOME, str(e))
        return 1
    for s in (signal.SIGTERM, signal.SIGINT):
        signal.signal(s, lambda *_a: w.esci())
    sveglia = QTimer(w, interval=500)           # Python vede i segnali solo quando torna a girare
    sveglia.timeout.connect(lambda: None)
    sveglia.start()
    w.servizio = unica_qt.ascolta(w.richiesta)
    w.sbloccata = not nella_tray
    if not nella_tray:
        w.richiesta("impostazioni" if pannello else "mostra", a)
    w.avviata()
    codice = app.exec()
    w.uscita()
    # Finestre ancora vive a Python già spento fanno cadere il programma (Debian 13): si smontano qui
    for aperta in QApplication.topLevelWidgets():
        aperta.deleteLater()
    tipo = QEvent.Type.DeferredDelete
    app.sendPostedEvents(None, getattr(tipo, "value", tipo))    # in PyQt5 è già un numero
    return codice
