"""La finestra delle impostazioni: le schede dell'app, poi quelle comuni (Generale, Tasti, Aspetto, Protezione, Versione)."""
from PyQt6.QtCore import QTime, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (QCheckBox, QComboBox, QDialog, QMessageBox, QScrollArea, QSpinBox, QSystemTrayIcon, QTabWidget, QTimeEdit,
                             QVBoxLayout, QWidget)

from . import APP, NOME, RADICE, VERSIONE, accesso, impostazioni, languages_qt, temi, temi_qt, temi_rete
from .blocco_qt import SchedaProtezione
from .lingua import _, testi
from .pezzi_qt import Nastro, Ponte, bottone, dopo, etichetta, riga
from .scorciatoie_qt import SchedaScorciatoie


def casella(dove, testo, chiave, dopo=None):
    """Una spunta legata a un'impostazione."""
    c = QCheckBox(testo)
    c.setChecked(impostazioni.leggi(chiave))
    c.toggled.connect(lambda on: (impostazioni.imposta(**{chiave: on}), dopo() if dopo else None))
    dove.addWidget(c)
    return c


def scelta(voci, chiave, dopo=None, tipo=QComboBox):
    """Una casella di scelta legata a un'impostazione. voci: [(valore, testo)]"""
    c = tipo()
    c.setMinimumWidth(220)
    for valore, testo in voci:
        c.addItem(testo, valore)
    c.setCurrentIndex(max(0, c.findData(impostazioni.leggi(chiave))))
    c.currentIndexChanged.connect(lambda _i: (impostazioni.imposta(**{chiave: c.currentData()}), dopo() if dopo else None))
    return c


class SchedaGenerale(QWidget):
    def __init__(self):
        super().__init__()
        q = QVBoxLayout(self)
        q.setContentsMargins(16, 10, 16, 14)
        q.setSpacing(10)
        q.addWidget(etichetta(_("Opening and closing"), "sezione"))
        c = QCheckBox(_("Start at system login (hidden in tray)"))
        c.setChecked(accesso.attivo())
        c.toggled.connect(accesso.imposta)
        q.addWidget(c)
        casella(q, _("✕ hides it in the tray instead of closing it"), "chiudi_in_tray").setEnabled(QSystemTrayIcon.isSystemTrayAvailable())
        q.addWidget(etichetta(_("To close it for good: right-click on the icon in the tray → Exit."), "nota"))
        q.addStretch(1)


class SchedaAspetto(QWidget):
    def __init__(self, finestra):
        super().__init__()
        self.fin = finestra
        q = QVBoxLayout(self)
        q.setContentsMargins(16, 10, 16, 14)
        q.setSpacing(10)
        q.addWidget(etichetta(_("Color theme"), "sezione"))
        self.auto = scelta(temi.quando(), "tema_auto", self._applica)
        riga(q, etichetta(_("Change"), None, False), self.auto)
        self.caselle = {}
        self.righe = {}
        for chiave, nome in (("tema", _("Theme")), ("tema_chiaro", _("Light theme")), ("tema_scuro", _("Dark theme"))):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(0, 0, 0, 0)
            self.caselle[chiave] = scelta(temi.nomi(chiave), chiave, self._applica, temi_qt.ScegliTema)
            riga(v, etichetta(nome, None, False), self.caselle[chiave])
            self.righe[chiave] = w
            q.addWidget(w)
        self._riempi_temi()
        self.ore = QWidget()
        v = QVBoxLayout(self.ore)
        v.setContentsMargins(0, 0, 0, 0)
        campi = []
        for chiave in ("scuro_dalle", "scuro_alle"):
            c = QTimeEdit(QTime.fromString(impostazioni.leggi(chiave), "HH:mm"))
            c.setDisplayFormat("HH:mm")
            c.timeChanged.connect(lambda t, k=chiave: (impostazioni.imposta(**{k: t.toString("HH:mm")}), self._applica()))
            campi.append(c)
        riga(v, etichetta(_("Dark from"), None, False), campi[0], etichetta(_("until"), None, False), campi[1])
        q.addWidget(self.ore)
        self.b_galleria = bottone(_("Gallery of the themes…"), self._galleria, "primario")
        self.b_editor = bottone(_("Create or change a theme…"), self._editor, None, _("Colors, shapes and background, seeing them right away"))
        self.b_cancella = bottone(_("Delete this theme"), self._cancella)
        riga(q, self.b_galleria, self.b_editor, self.b_cancella)
        if APP:                                 # Eraser Launcher: qui si decide per tutte
            riga(q, bottone(_("Themes of all the apps…"), self._pannello, None, _("Which themes each app offers, and the standard one")))
        self.ponte = Ponte()
        self.b_nuovi = bottone(_("Look for them now"), self._cerca_temi)
        casella(q, _("Get new themes from GitHub"), "aggiorna_temi")
        riga(q, self.b_nuovi, bottone(_("Folder of the themes"), self._cartella))
        self.nota = etichetta("", "nota")
        q.addWidget(self.nota)
        q.addWidget(etichetta(_("Window"), "sezione"))
        d = QSpinBox()
        d.setRange(12, 26)
        d.setValue(impostazioni.leggi("dimensione"))
        d.valueChanged.connect(lambda n: (impostazioni.imposta(dimensione=n), self._applica()))
        riga(q, etichetta(_("Size of the text (not with the theme of the system)"), None, False), d)
        riga(q, etichetta(_("Title bar"), None, False),
             scelta(temi.barre(), "barra", self._applica))
        q.addWidget(etichetta(_("Language"), "sezione"))
        self.lingua = QComboBox()
        self.lingua.setMinimumWidth(220)
        self._lingue()
        self.lingua.currentIndexChanged.connect(lambda _i: impostazioni.imposta(lingua=self.lingua.currentData()))
        riga(q, self.lingua, bottone(_("More languages…"), self._altre_lingue, None,
                                     _("Add a language with your own AI key, and look for corrected translations")))
        q.addWidget(etichetta(_("Valid from the next time you open the app."), "nota"))
        q.addStretch(1)
        self._mostra()

    def _applica(self):
        self.fin.temi.applica()
        self.fin.sistema_barra()
        self._mostra()

    def _in_uso(self):
        return self.fin.temi.adesso[0]

    def _mostra(self):
        auto = impostazioni.leggi("tema_auto")
        self.righe["tema"].setVisible(auto == "no")
        self.righe["tema_chiaro"].setVisible(auto != "no")
        self.righe["tema_scuro"].setVisible(auto != "no")
        self.ore.setVisible(auto == "orario")
        self.b_cancella.setVisible(temi.dell_utente(self._in_uso()))
        self.b_editor.setEnabled(self._in_uso() != temi.SISTEMA)

    def _cerca_temi(self):
        self.b_nuovi.setEnabled(False)

        def fine(testo):
            self.b_nuovi.setEnabled(True)
            self.nota.setText(testo)

        def arrivati(nomi):
            if nomi:
                self._riempi_temi()
                self._applica()
            fine(_("New themes: {nomi}").format(nomi=", ".join(nomi)) if nomi else _("No new themes."))
        self.ponte.lavora(lambda: temi_rete.aggiorna(True), arrivati, lambda _e: fine(_("GitHub is not reachable: {e}").format(e=temi_rete.FONTE)))

    def _riempi_temi(self):
        for chiave, c in self.caselle.items():
            c.blockSignals(True)
            c.clear()
            for valore, testo in temi.nomi(chiave):
                c.addItem(testo, valore)
            c.setCurrentIndex(max(0, c.findData(temi.scelta(impostazioni.tutte(), chiave))))
            c.blockSignals(False)

    def _usa(self, ida):
        temi_qt.usa(self.fin, ida)
        self._riempi_temi()
        self._mostra()

    def _accanto(self, apri):
        """Le impostazioni si chiudono: tengono ferma l'app, e il tema si prova usandola."""
        self.window().close()
        dopo(self.fin, 0, lambda: apri(self.fin))

    def _galleria(self):
        self._accanto(temi_qt.galleria)

    def _editor(self):
        self._accanto(temi_qt.editor)

    def _cancella(self):
        ida = self._in_uso()
        if QMessageBox.question(self, _("Delete this theme"), _("Delete the theme «{nome}»? It disappears from all the apps.").format(nome=temi.nome(temi.TEMA))) \
                == QMessageBox.StandardButton.Yes:
            temi.cancella(ida)
            self._usa(temi.PREDEFINITO if ida not in temi.temi() else ida)

    def _pannello(self):
        from .temi_pannello_qt import Pannello
        Pannello(self).exec()
        self._riempi_temi()
        self._applica()

    def _cartella(self):
        temi.cartella_utente().mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(temi.cartella_utente())))

    def _lingue(self):
        self.lingua.blockSignals(True)
        self.lingua.clear()
        self.lingua.addItem(_("Language of the system"), "")
        for codice, nome in sorted(testi().available().items(), key=lambda x: x[1].lower()):
            self.lingua.addItem(nome, codice)
        self.lingua.setCurrentIndex(max(0, self.lingua.findData(impostazioni.leggi("lingua"))))
        self.lingua.blockSignals(False)

    def _altre_lingue(self):
        d = QDialog(self)
        d.setWindowTitle(_("Languages") + " · " + NOME)
        d.setMinimumWidth(620)
        v = QVBoxLayout(d)
        p = languages_qt.LanguagePanel(testi(), impostazioni.leggi("aggiorna_lingue"))
        p.changed.connect(self._lingue)
        p.updates_changed.connect(lambda si: impostazioni.imposta(aggiorna_lingue=si))
        v.addWidget(p)
        riga(v, bottone(_("Close"), d.accept, "primario"))
        d.exec()


class SchedaVersione(QWidget):
    def __init__(self, finestra):
        super().__init__()
        q = QVBoxLayout(self)
        q.setContentsMargins(16, 10, 16, 14)
        q.setSpacing(10)
        q.addWidget(etichetta(f"{NOME} {VERSIONE}", "grande"))
        casella(q, _("Look for a new version every time the app opens"), "cerca_aggiornamenti")
        riga(q, bottone(_("Look for updates now"), lambda: (temi_rete.in_silenzio(True), finestra.cerca_aggiornamenti(False))))
        if not finestra.si_aggiorna():
            q.addWidget(etichetta(_("This copy ({cartella}) does not update itself.").format(cartella=RADICE), "nota"))
        q.addStretch(1)


class Impostazioni(QDialog):
    def __init__(self, finestra, scheda=0):
        temi_qt.chiudi(finestra)
        super().__init__(finestra)
        self.setWindowTitle(NOME + " · " + _("Settings"))
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 12, 16, 14)
        v.setSpacing(10)
        v.addWidget(Nastro())
        self.t = QTabWidget()
        v.addWidget(self.t, 1)
        schede = [*finestra.schede(), (_("General"), SchedaGenerale())]
        if finestra.scorciatoie:
            schede.append((_("Keys"), SchedaScorciatoie(finestra.scorciatoie)))
        for nome, w in [*schede, (_("Appearance"), SchedaAspetto(finestra)), (_("Protection"), SchedaProtezione()),
                        (_("Version"), SchedaVersione(finestra))]:
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setWidget(w)
            w.setAutoFillBackground(False)
            area.viewport().setAutoFillBackground(False)
            self.t.addTab(area, nome)
        for w in (self.t.tabBar(), *self.t.findChildren(QWidget)):
            w.ensurePolished()                      # prima del tema le misure sono più strette
        # tutte le schede senza frecce e, se lo schermo basta, senza scorrere di lato
        largo = max(820, self.t.tabBar().sizeHint().width() + 50, *(self.t.widget(i).widget().minimumSizeHint().width() + 70 for i in range(self.t.count())))
        self.resize(min(largo, finestra.screen().availableGeometry().width() - 40), 720)
        self.t.setCurrentIndex(scheda)
        r = riga(v)
        r.addWidget(bottone(_("Close"), self.accept, "primario"))
