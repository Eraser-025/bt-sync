"""Le finestre dei temi: la galleria per sceglierne uno, l'editor per farne uno proprio. Mentre si guarda, tutta l'app prende quel tema.

  galleria(finestra), editor(finestra)  la aprono accanto alla finestra dell'app, che intanto si usa
  ScegliTema()                         una casella di scelta come le altre, ma si apre su tre colonne con i colori di ogni tema
  Galleria(gestore, parent)            → .scelto: l'id, dopo «Usa questo»
  Editor(gestore, ida, parent)         → .salvato: l'id del tema scritto (un tema dell'utente si modifica, degli altri nasce una copia)
"""
import copy

from PyQt6.QtCore import QEvent, QRectF, QSize, Qt, QTimer
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListView, QListWidget, QListWidgetItem,
                             QMessageBox, QProgressBar, QPushButton, QSlider, QSpinBox, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget)

from . import impostazioni, stili, temi
from .lingua import _
from .pezzi_qt import Nastro, bottone, dopo, etichetta, riga, svuota

DATO = Qt.ItemDataRole.UserRole
QUADRETTO = QSize(168, 105)
_fatte: dict = {}                               # tema → quadretto: disegnarli tutti dura un paio di secondi


def quadretto(tema):
    chiave = repr(sorted(tema.items(), key=lambda x: x[0]))
    if chiave not in _fatte:
        _fatte[chiave] = QPixmap.fromImage(stili.miniatura(tema, QUADRETTO.width(), QUADRETTO.height()))
    return _fatte[chiave]


class ConAnteprima(QDialog):
    """Una finestra che fa vedere un tema a tutta l'app, e alla fine rimette le cose com'erano."""
    ATTESA = 120                                # millisecondi: un cursore trascinato non ridisegna l'app a ogni passo

    def __init__(self, gestore, parent):
        super().__init__(parent)
        self.gestore, self.in_uso = gestore, gestore.adesso[0]
        self.attesa = QTimer(self, singleShot=True, interval=self.ATTESA)
        self.attesa.timeout.connect(self._mostra)
        self.da_mostrare = None

    def prova(self, tema):
        self.da_mostrare = tema
        self.attesa.start()

    def _mostra(self):
        self.gestore.anteprima = self.da_mostrare
        self.gestore.applica()
        for w in self.findChildren(QLabel):     # un carattere più largo: le scritte chiedono di nuovo il loro posto
            testo = w.text()
            w.setText("")
            w.setText(testo)

    def done(self, r):
        self.attesa.stop()
        self.gestore.anteprima = None
        if not r:                               # se è stato scelto lo mette «usa»: tornare prima a quello vecchio sarebbe un cambio in più
            self.gestore.applica()
        super().done(r)


class Galleria(ConAnteprima):
    ATTESA = 15

    def __init__(self, gestore, parent=None):
        super().__init__(gestore, parent)
        self.scelto = ""
        self.setWindowTitle(_("Themes"))
        self.resize(620, 700)
        v = QVBoxLayout(self)
        self.famiglia = QComboBox()
        self.famiglia.addItem(_("All the themes"), "")
        self.tutti = temi.da_mostrare()
        presenti = {temi.gruppo(k, d) for k, d in self.tutti.items()}
        for k, nome in temi.gruppi().items():
            if k in presenti:
                self.famiglia.addItem(nome, k)
        self.famiglia.currentIndexChanged.connect(self._filtra)
        riga(v, self.famiglia, etichetta(_("Click a theme and try the app: this window can stay open next to it."), "nota", False))
        self.lista = QListWidget()
        self.lista.setViewMode(QListView.ViewMode.IconMode)
        self.lista.setIconSize(QUADRETTO)
        self.lista.setGridSize(QSize(QUADRETTO.width() + 18, QUADRETTO.height() + 40))
        self.lista.setResizeMode(QListView.ResizeMode.Adjust)
        self.lista.setMovement(QListView.Movement.Static)
        self.lista.setUniformItemSizes(True)
        self.lista.setWordWrap(True)
        vuoto = QPixmap(QUADRETTO)
        vuoto.fill(QColor("#808080"))
        adesso = gestore.adesso[0]
        ordine = list(temi.gruppi())
        for k, d in sorted(self.tutti.items(), key=lambda x: ordine.index(temi.gruppo(*x))):
            x = QListWidgetItem(QIcon(vuoto), temi.nome(d))
            x.setData(DATO, k)
            x.setTextAlignment(Qt.AlignmentFlag.AlignHCenter)
            self.lista.addItem(x)
            if k == adesso:
                self.lista.setCurrentItem(x)
        self.lista.currentItemChanged.connect(lambda x, _y: self.prova(self.tutti[x.data(DATO)]) if x else None)
        self.lista.itemDoubleClicked.connect(lambda _x: self._usa())
        v.addWidget(self.lista, 1)
        r = riga(v)
        r.addWidget(bottone(_("Cancel"), self.reject))
        r.addWidget(bottone(_("Use this theme"), self._usa, "primario"))
        self.da_fare = [self.lista.item(i) for i in range(self.lista.count())]
        dopo(self, 0, self._disegna)

    def _disegna(self):
        """Un quadretto alla volta, così la finestra si apre subito."""
        if self.da_fare:
            x = self.da_fare.pop(0)
            icona, foto = QIcon(), quadretto(self.tutti[x.data(DATO)])
            for modo in (QIcon.Mode.Normal, QIcon.Mode.Selected):       # quello scelto non si tinge
                icona.addPixmap(foto, modo)
            x.setIcon(icona)
            dopo(self, 0, self._disegna)

    def _filtra(self):
        quale = self.famiglia.currentData()
        for i in range(self.lista.count()):
            x = self.lista.item(i)
            x.setHidden(bool(quale) and temi.gruppo(x.data(DATO), self.tutti[x.data(DATO)]) != quale)

    def _usa(self):
        if x := self.lista.currentItem():
            self.scelto = x.data(DATO)
            self.accept()


def usa(finestra, ida, adesso=None):
    """Lo mette al posto di quello in uso (adesso): l'unico, il chiaro o lo scuro."""
    i, adesso = impostazioni.tutte(), adesso or finestra.temi.adesso[0]
    impostazioni.imposta(**{"tema" if i["tema_auto"] == "no" else "tema_scuro" if i["tema_scuro"] == adesso else "tema_chiaro": ida})
    finestra.temi.applica()
    finestra.sistema_barra()


def chiudi(finestra):
    """Quella rimasta aperta: con un'anteprima a metà le impostazioni direbbero una cosa e la finestra un'altra."""
    if d := getattr(finestra, "_temi_aperta", None):
        d.reject()


def _accanto(finestra, d, scelto):
    """Non ferma l'app: si prova il tema girando per le sue pagine."""
    finestra._temi_aperta = d

    def finita(r):
        finestra._temi_aperta = None
        if r:
            usa(finestra, scelto(), d.in_uso)
        d.deleteLater()
    d.finished.connect(finita)
    d.setModal(False)
    d.show()
    return d


def galleria(finestra):
    chiudi(finestra)
    d = Galleria(finestra.temi, finestra)
    return _accanto(finestra, d, lambda: d.scelto)


def editor(finestra):
    chiudi(finestra)
    d = Editor(finestra.temi, finestra.temi.adesso[0], finestra)
    return _accanto(finestra, d, lambda: d.salvato)


class ScegliTema(QComboBox):
    """La casella di un tema. Con decine di temi l'elenco usciva dallo schermo: qui si aprono tutti insieme, su tre colonne, divisi per famiglia."""
    COLONNE = 3

    def __init__(self, parent=None):
        super().__init__(parent)
        self.pannello = None

    def wheelEvent(self, e):
        e.ignore()                              # la rotella scorre la pagina, non cambia tema per sbaglio

    def _voci(self):
        """[(famiglia o "", [indici])]: prima le voci che non sono temi («Quello del sistema»…)"""
        tutti, per = temi.temi(), {k: [] for k in ("", *temi.gruppi())}
        for i in range(self.count()):
            k = self.itemData(i)
            per[temi.gruppo(k, tutti[k]) if k in tutti else ""].append(i)
        return [(temi.gruppi().get(k, ""), v) for k, v in per.items() if v], tutti

    def showPopup(self):
        self.hidePopup()                        # quello chiuso premendo fuori
        gruppi, tutti = self._voci()
        p = self.pannello = QFrame(self, Qt.WindowType.Popup)
        p.setObjectName("sceglitema")
        c, scelto = temi.TEMA, None
        p.setStyleSheet(f"""QFrame#sceglitema {{ background: {c['pannello2']}; border: 1px solid {c['secondario']}; }}
QFrame#sceglitema QLabel {{ background: transparent; color: {c['primario_testo']}; font-weight: bold; padding: 5px 6px 1px 6px; }}
QFrame#sceglitema QPushButton {{ background: transparent; color: {c['testo']}; border: 1px solid transparent; border-radius: 3px; padding: 2px 8px 2px 4px; margin: 0;
  text-align: left; text-transform: none; font-weight: normal; letter-spacing: 0px; min-height: 18px; min-width: 0; }}
QFrame#sceglitema QPushButton:hover, QFrame#sceglitema QPushButton:focus {{ border-color: {c['secondario']}; background: {c['fondo']}; color: {c['testo']}; }}
QFrame#sceglitema QPushButton:checked {{ background: {c['accento']}; color: {temi.su(c['accento'])}; }}""")
        g = QGridLayout(p)
        g.setContentsMargins(8, 8, 8, 8)
        g.setHorizontalSpacing(10)
        g.setVerticalSpacing(0)
        righe = [(nome, i) for nome, indici in gruppi for i in ((None, *indici) if nome else indici)]       # None: il titolo della famiglia
        alte = -(-len(righe) // self.COLONNE)
        r = q = 0
        for n, (nome, i) in enumerate(righe):
            if r >= alte and q < self.COLONNE - 1 or i is None and r == alte - 1 and n and q < self.COLONNE - 1:       # mai un titolo da solo in fondo
                r, q = 0, q + 1
            if i is None:
                g.addWidget(QLabel(nome), r, q)
            else:
                b = QPushButton(self.itemText(i))
                b.setCheckable(True)
                b.setChecked(i == self.currentIndex())
                b.setIconSize(QSize(34, 16))
                if self.itemData(i) in tutti:
                    b.setIcon(_tinte(tutti[self.itemData(i)]))
                b.clicked.connect(lambda _c, i=i: self._preso(i))
                scelto = b if i == self.currentIndex() else scelto
                g.addWidget(b, r, q)
            r += 1
        for k in range(self.COLONNE):
            g.setColumnStretch(k, 1)
        for w in p.findChildren(QWidget):       # senza, le misure sono quelle di prima del foglio di stile e i nomi restano tagliati
            w.ensurePolished()
            w.setMinimumSize(w.sizeHint())
        p.adjustSize()
        area, qui = self.screen().availableGeometry(), self.mapToGlobal(self.rect().bottomLeft())
        p.move(max(area.left(), min(qui.x(), area.right() - p.width())), max(area.top(), min(qui.y(), area.bottom() - p.height())))
        p.show()
        if scelto:
            scelto.setFocus()

    def hidePopup(self):
        p, self.pannello = self.pannello, None
        if p is not None:
            p.close()
            p.deleteLater()
        super().hidePopup()

    def _preso(self, i):
        self.hidePopup()
        self.setCurrentIndex(i)


def _tinte(tema):
    """Tre colori del tema, per riconoscerlo nell'elenco: fondo, principale, accento."""
    f = QPixmap(68, 32)
    f.fill(QColor(tema["fondo"]))
    p = QPainter(f)
    p.fillRect(30, 0, 19, 32, QColor(tema["primario"]))
    p.fillRect(49, 0, 19, 32, QColor(tema["accento"]))
    p.setPen(QColor(tema["bordo"]))
    p.drawRect(0, 0, 67, 31)
    p.end()
    x = QIcon()
    for modo in (QIcon.Mode.Normal, QIcon.Mode.Selected):
        x.addPixmap(f, modo)
    return x


class Campione(QFrame):
    """Una finestra in miniatura coi pezzi veri: si preme un pezzo per cambiarne il colore."""

    def __init__(self, tocco):
        super().__init__()
        self.tocco = tocco
        self.setMinimumSize(520, 460)
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 8, 16, 16)
        v.setSpacing(10)
        self.titolo = etichetta(_("Title of the window"), "grande", False)
        self.titolo.setMinimumHeight(34)
        testata = QWidget()                     # come nella finestra vera: il titolo prende il colore della fascia
        testata.setObjectName("testata")
        q = QVBoxLayout(testata)
        q.setContentsMargins(0, 0, 0, 0)
        q.addWidget(self.titolo)
        self.testata = testata
        nastro = Nastro()
        v.addWidget(testata)
        v.addWidget(nastro)
        r = QHBoxLayout()
        primario, normale, via = QPushButton(_("Main button")), QPushButton(_("Button")), QPushButton(_("Delete"))
        primario.setObjectName("primario")
        via.setObjectName("pericolo")
        for b in (primario, normale, via):
            r.addWidget(b)
        r.addStretch(1)
        v.addLayout(r)
        pannello = QFrame()
        pannello.setObjectName("pannello")
        p = QVBoxLayout(pannello)
        sezione, testo, nota = etichetta(_("A section"), "sezione"), etichetta(_("Normal text, like the one of the app.")), etichetta(_("A smaller note"), "nota")
        campo, scelta, spunta = QLineEdit(_("A field to write in")), QComboBox(), QCheckBox(_("A box"))
        scelta.addItem(_("A choice"))
        spunta.setChecked(True)
        barra = QProgressBar()
        barra.setValue(60)
        for w in (sezione, testo, nota):
            p.addWidget(w)
        riga(p, campo, scelta, spunta)
        p.addWidget(barra)
        v.addWidget(pannello)
        tabella = QTableWidget(3, 2)
        tabella.setHorizontalHeaderLabels([_("Name"), _("Value")])
        tabella.verticalHeader().hide()
        for i in range(3):
            for j in range(2):
                tabella.setItem(i, j, QTableWidgetItem(f"{'AB'[j]}{i + 1}"))
        tabella.selectRow(1)
        tabella.setMaximumHeight(140)
        v.addWidget(tabella)
        avviso, errore = etichetta(_("A warning"), "avviso", False), etichetta(_("An error"), "errore", False)
        riga(v, avviso, errore)
        v.addStretch(1)
        for w, chiave in ((self, "cielo"), (self.titolo, "testata"), (nastro, "accento"), (primario, "primario"), (normale, "secondario"), (via, "pericolo"), (pannello, "pannello"),
                          (sezione, "primario"), (testo, "testo"), (nota, "tenue"), (campo, "pannello2"), (scelta, "bordo"), (spunta, "secondario"), (barra, "accento"),
                          (tabella.viewport(), "accento"), (tabella.horizontalHeader().viewport(), "pannello2"), (avviso, "avviso"), (errore, "pericolo")):
            w.setProperty("tinta", chiave)
            w.setCursor(Qt.CursorShape.PointingHandCursor)
            w.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            w.installEventFilter(self)
            if w is not self:
                w.setToolTip(temi.NOMI_COLORI.get(chiave, _("Title strip")))

    def eventFilter(self, w, e):
        if e.type() == QEvent.Type.MouseButtonPress and (chiave := w.property("tinta")):
            dopo(self, 0, lambda: self.tocco(chiave))
            return True
        return e.type() in (QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick, QEvent.Type.Wheel) and bool(w.property("tinta"))

    def paintEvent(self, _e):
        p = QPainter(self)
        stili.testata(p, self.width(), self.testata.geometry().bottom() + 5)
        p.setPen(temi.colore("bordo"))
        p.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))


class Editor(ConAnteprima):
    def __init__(self, gestore, ida, parent=None):
        super().__init__(gestore, parent)
        tutti = temi.temi()
        self.ida = ida if temi.dell_utente(ida) else ""
        self.d = copy.deepcopy(tutti.get(ida) or tutti[temi.PREDEFINITO])
        for k in ("nomi", "revisione", "gruppo"):
            self.d.pop(k, None)
        self.salvato, self.prima = "", []       # prima: per tornare indietro
        self.riempio = False
        self.setWindowTitle(_("Theme editor"))
        self.resize(1120, 720)
        o = QHBoxLayout(self)
        sinistra = QVBoxLayout()
        sinistra.addWidget(etichetta(_("Press a part of the window to change its color. The whole app changes with it."), "nota"))
        self.campione = Campione(self._toccato)
        sinistra.addWidget(self.campione, 1)
        o.addLayout(sinistra, 3)
        destra = QVBoxLayout()
        o.addLayout(destra, 2)
        self.nome = QLineEdit(temi.nome(tutti[ida]) if self.ida else _("My theme"))
        self.nome.setMaxLength(40)
        destra.addWidget(etichetta(_("Name of the theme"), None, False))
        destra.addWidget(self.nome)
        self.schede = QTabWidget()
        destra.addWidget(self.schede, 1)
        nomi = stili.nomi_scelte()
        self.quadrati = QGridLayout()
        self._scheda(_("Colors")).addLayout(self.quadrati)
        q = self._scheda(_("Shape"))
        self.controlli: dict = {}
        self._scelta(q, "materiale", _("Buttons made of"), nomi["materiale"])
        self._cursore(q, "raggio", _("Corners of the panels"))
        self._cursore(q, "bottone", _("Corners of the buttons"), (0, 20))
        self._cursore(q, "vetro", _("How solid the panels are"))
        caratteri = {x: x for x in stili.CARATTERI if x in temi._presenti}
        self._scelta(q, "titolo", _("Font of the titles"), caratteri)
        self._scelta(q, "testo", _("Font of the text"), caratteri)
        n = QSpinBox()
        n.setRange(*stili.NUMERI["corpo"])
        n.valueChanged.connect(lambda x: self._forma("corpo", x))
        riga(q, etichetta(_("Size of the text"), None, False), n)
        self.controlli["corpo"] = n
        self._spunta(q, "maiuscole", _("Buttons in capital letters"))
        self._spunta(q, "lucido", _("Glossy window buttons"))
        q = self._scheda(_("Background"))
        self.cielo = QGridLayout()
        q.addLayout(self.cielo)
        self._scelta(q, "verso", _("Direction"), nomi["verso"])
        self._scelta(q, "disegno", _("Drawing"), nomi["disegno"])
        self._cursore(q, "forza", _("How visible it is"))
        self.tinte = QGridLayout()
        q.addLayout(self.tinte)
        q = self._scheda(_("Title strip"))
        self.fascia = QCheckBox(_("Colored strip behind the title"))
        self.fascia.toggled.connect(self._fascia)
        q.addWidget(self.fascia)
        self.colori_fascia = QGridLayout()
        q.addLayout(self.colori_fascia)
        self.rigata = QCheckBox(_("With grooves, like the old music players"))
        self.rigata.toggled.connect(lambda si: self._cambia_testata(rigata=si))
        q.addWidget(self.rigata)
        self._scelta(q, "nastro", _("Line under the title"), nomi["nastro"])
        for i in range(self.schede.count()):
            self.schede.widget(i).layout().addStretch(1)
        self.avvisi = etichetta("", "avviso")
        destra.addWidget(self.avvisi)
        self.b_leggibile = bottone(_("Make it readable"), self._leggibile, None, _("Lightens or darkens only the colors of the texts, as little as needed"))
        self.b_indietro = bottone(_("Undo"), self._indietro)
        riga(destra, self.b_leggibile, self.b_indietro)
        r = riga(destra)
        r.addWidget(bottone(_("Cancel"), self.reject))
        r.addWidget(bottone(_("Save"), self._salva, "primario"))
        self._mostra_tutto()
        self.prova(self.d)

    # ---------------------------------------------------------------- i comandi
    def _scheda(self, nome):
        w = QWidget()
        q = QVBoxLayout(w)
        q.setSpacing(10)
        self.schede.addTab(w, nome)
        return q

    def _scelta(self, q, chiave, nome, voci):
        c = QComboBox()
        for k, testo in voci.items():
            c.addItem(testo, k)
        c.currentIndexChanged.connect(lambda _i: self._forma(chiave, c.currentData()))
        riga(q, etichetta(nome, None, False), c)
        self.controlli[chiave] = c

    def _cursore(self, q, chiave, nome, limiti=None):
        c = QSlider(Qt.Orientation.Horizontal)
        c.setRange(*(limiti or stili.NUMERI[chiave]))
        c.setMinimumWidth(150)
        c.valueChanged.connect(lambda n: self._forma(chiave, f"{n}px" if chiave == "bottone" else n))
        riga(q, etichetta(nome, None, False), c)
        self.controlli[chiave] = c

    def _spunta(self, q, chiave, nome):
        c = QCheckBox(nome)
        c.toggled.connect(lambda si: self._forma(chiave, si))
        q.addWidget(c)
        self.controlli[chiave] = c

    def _quadrato(self, dove, r, c, nome, colore, fai):
        b = QPushButton()
        b.setFixedSize(46, 28)
        b.setStyleSheet(f"background: {colore}; border: 1px solid {temi.TEMA['testo']};")
        b.setToolTip(f"{nome}: {colore}")
        b.setAccessibleName(nome)
        b.clicked.connect(lambda _c: fai())
        dove.addWidget(b, r, c * 2)
        dove.addWidget(etichetta(nome, "nota", False), r, c * 2 + 1)

    # ---------------------------------------------------------------- lo stato
    def _con_tema(self, fai):
        """Fa una cosa come se il tema in uso fosse già quello che si sta scrivendo."""
        prima = dict(temi.TEMA)
        temi.TEMA.clear()
        temi.TEMA.update(self.d)
        try:
            return fai()
        finally:
            temi.TEMA.clear()
            temi.TEMA.update(prima)

    def _mostra_tutto(self):
        self.riempio = True
        f = self._con_tema(stili.forma)
        for k, c in self.controlli.items():
            v = f.get(k, "obliquo") if k != "bottone" else int(f[k].split("px")[0])
            if isinstance(v, tuple):
                v = next((x for x in v if c.findData(x) >= 0), "")
            if isinstance(c, QComboBox):
                c.setCurrentIndex(max(0, c.findData(v)))
            elif isinstance(c, QCheckBox):
                c.setChecked(v)
            else:
                c.setValue(v)
        for dove in (self.quadrati, self.cielo, self.tinte, self.colori_fascia):
            svuota(dove)
        for i, (k, nome) in enumerate(temi.NOMI_COLORI.items()):
            self._quadrato(self.quadrati, i // 2, i % 2, nome, self.d[k], lambda k=k, nome=nome: self._chiedi(nome, self.d[k], lambda c: self._colore(k, c)))
        cielo = self._con_tema(stili.tappe)
        for i, c in enumerate(cielo):
            nome = _("Color {n}").format(n=i + 1)
            self._quadrato(self.cielo, i // 2, i % 2, nome, c, lambda i=i, nome=nome, c=c: self._chiedi(nome, c, lambda x: self._tappa(i, x)))
        piu, meno = bottone("+", lambda: self._forma("cielo", [*cielo, cielo[-1]])), bottone("−", lambda: self._forma("cielo", list(cielo[:-1])))
        piu.setToolTip(_("One more color"))
        meno.setToolTip(_("One color less"))
        piu.setEnabled(len(cielo) < 5)
        meno.setEnabled(len(cielo) > 1)
        self.cielo.addWidget(piu, 3, 0)
        self.cielo.addWidget(meno, 3, 1, Qt.AlignmentFlag.AlignLeft)
        t = self._con_tema(stili.colori_disegno)
        for i, k in enumerate(("uno", "due")):
            nome = (_("First color of the drawing"), _("Second color of the drawing"))[i]
            self._quadrato(self.tinte, i, 0, nome, t[k], lambda k=k, nome=nome: self._chiedi(nome, t[k], lambda c: self._forma("tinte", [c, t["due"]] if k == "uno" else [t["uno"], c])))
        h = f.get("testata")
        self.fascia.setChecked(bool(h))
        self.rigata.setEnabled(bool(h))
        self.rigata.setChecked(bool(h and h["rigata"]))
        if h:
            for i, (nome, c) in enumerate(((_("Top"), h["tinte"][0]), (_("Bottom"), h["tinte"][-1]), (_("Writing"), h["testo"]))):
                self._quadrato(self.colori_fascia, i, 0, nome, c, lambda i=i, nome=nome, c=c: self._chiedi(nome, c, lambda x: self._colore_fascia(i, x)))
        male = self._con_tema(lambda: temi.poco_leggibili(True))
        self.avvisi.setVisible(bool(male))
        self.avvisi.setText(_("Hard to read: {cosa}").format(cosa=", ".join(temi.NOMI_COLORI.get(k, _("Title strip")) for k in male)))
        self.b_leggibile.setEnabled(bool(male))
        self.b_indietro.setEnabled(bool(self.prima))
        self.riempio = False

    def _cambia(self, nuovo, ricorda=True):
        if ricorda and nuovo != self.d:
            self.prima = [*self.prima[-49:], self.d]
        self.d = nuovo
        self._mostra_tutto()
        self.prova(self.d)

    def _forma(self, chiave, valore):
        if self.riempio:
            return
        d = copy.deepcopy(self.d)
        if not d.get("stile"):                  # un tema squadrato: si parte dalla sua forma, scritta per esteso
            f = {k: v[0] if isinstance(v, tuple) else v for k, v in stili.SQUADRATO.items()}
            d.update(stile="libero", forma=stili.pulisci(f))
        d["forma"] = {**d.get("forma", {}), chiave: valore}
        self._cambia(d)

    def _colore(self, chiave, c):
        d = {**copy.deepcopy(self.d), chiave: c}
        if chiave == "primario":
            d["primario_testo"] = c
        self._cambia(d)
        if chiave == "fondo" and "cielo" in d.get("forma", {}):
            self._forma("cielo", [c])

    def _tappa(self, i, c):
        cielo = list(self._con_tema(stili.tappe))
        cielo[i] = c
        if len(cielo) == 1:
            d = {**copy.deepcopy(self.d), "fondo": c}
            d.get("forma", {}).pop("cielo", None)
            self._cambia(d)
        else:
            self._forma("cielo", cielo)

    def _fascia(self, si):
        if self.riempio:
            return
        if si:
            c = self.d["primario"]
            self._forma("testata", {"tinte": [c, temi._mescola(c, "#000000", 0.25)], "testo": temi.su(c), "rigata": False})
        else:
            d = copy.deepcopy(self.d)
            d["forma"].pop("testata", None)
            self._cambia(d)

    def _cambia_testata(self, **cosa):
        h = self.d.get("forma", {}).get("testata")
        if h and not self.riempio:
            self._forma("testata", {**h, **cosa})

    def _colore_fascia(self, i, c):
        h = self.d["forma"]["testata"]
        self._cambia_testata(**({"testo": c} if i == 2 else {"tinte": [c, h["tinte"][-1]] if i == 0 else [h["tinte"][0], c]}))

    def _toccato(self, chiave):
        """Un pezzo del campione: il suo colore, o la scheda che lo riguarda."""
        if chiave in ("cielo", "testata"):
            self.schede.setCurrentIndex(2 if chiave == "cielo" else 3)
            return
        self.schede.setCurrentIndex(0)
        self._chiedi(temi.NOMI_COLORI[chiave], self.d[chiave], lambda c: self._colore(chiave, c))

    def _chiedi(self, nome, colore, fai):
        """Il colore si vede mentre lo si sceglie; annullando torna quello di prima."""
        inizio, ricordi = self.d, list(self.prima)
        q = QColorDialog(QColor(colore), self)
        q.setWindowTitle(nome)

        def vivo(c):
            self.d, self.prima = inizio, list(ricordi)          # un passo solo, non uno per ogni sfumatura toccata
            fai(c.name())
        q.currentColorChanged.connect(vivo)
        if not q.exec():
            self.prima = ricordi
            self._cambia(inizio, False)
        q.deleteLater()

    def _indietro(self):
        if self.prima:
            d = self.prima.pop()
            self._cambia(d, False)

    def _leggibile(self):
        self._cambia(self._con_tema(temi.aggiustato))

    def _salva(self):
        nome = self.nome.text().strip()
        if not nome:
            self.nome.setFocus()
            return
        try:
            self.salvato = temi.salva(self.ida, {**self.d, "nome": nome})
        except OSError as e:
            QMessageBox.warning(self, _("Theme editor"), str(e))
            return
        self.accept()
