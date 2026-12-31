"""Il pannello di Eraser Launcher: quali temi mostra ogni app, e con quale parte. Le regole: temi_regole.py.

Chi può scrivere nel repository pubblico dei temi (Eraser-025) è il capo: le sue regole valgono per tutti. Gli altri decidono per il loro computer.
"""
from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QComboBox, QDialog, QMessageBox, QTableWidget, QTableWidgetItem, QVBoxLayout

from . import APP, temi, temi_qt, temi_regole, temi_rete
from .lingua import _
from .pezzi_qt import Ponte, bottone, dopo, etichetta, riga

DATO = Qt.ItemDataRole.UserRole
SI, NO = Qt.CheckState.Checked, Qt.CheckState.Unchecked


def unite(a, b):
    """Le regole di due file insieme; lo standard di «b» vince."""
    def due(x, y):
        return {"standard": y.get("standard") or x.get("standard", ""), "nascosti": [*x.get("nascosti", ()), *y.get("nascosti", ())]}
    return temi_regole.pulisci({**due(a, b), "app": {k: due(a["app"].get(k, {}), b["app"].get(k, {})) for k in {*a["app"], *b["app"]}}})


def senza(a, b):
    """Ciò che in «a» non c'è già in «b»."""
    def meno(x, y):
        return {"standard": x.get("standard", "") if x.get("standard") != y.get("standard") else "", "nascosti": [k for k in x.get("nascosti", ()) if k not in y.get("nascosti", ())]}
    return temi_regole.pulisci({**meno(a, b), "app": {k: meno(v, b["app"].get(k, {})) for k, v in a["app"].items()}})


class Pannello(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle(_("Themes of all the apps"))
        self.resize(1180, 740)
        self.capo, self.riempio, self.ponte = False, False, Ponte()
        self.pubbliche = temi_regole.leggi(temi_regole.pubblicate())
        self.regole = unite(self.pubbliche, temi_regole.leggi(temi_regole.QUI))
        self.tutti = temi.temi()
        v = QVBoxLayout(self)
        v.addWidget(etichetta(_("Choose which themes each app offers. A theme that is off disappears from the lists; whoever is already using it keeps it."), "nota"))
        self.famiglia = QComboBox()
        self.famiglia.addItem(_("All the themes"), "")
        for k, nome in temi.gruppi().items():
            self.famiglia.addItem(nome, k)
        self.famiglia.currentIndexChanged.connect(self._filtra)
        riga(v, self.famiglia, bottone(_("Turn on the ones shown"), lambda: self._tutti(True)), bottone(_("Turn off the ones shown"), lambda: self._tutti(False)))
        self.colonne = ["", *APP]
        self.t = QTableWidget(len(self.tutti) + 1, len(self.colonne))
        self.t.setHorizontalHeaderLabels([_("All the apps"), *APP.values()])
        self.t.setIconSize(QSize(72, 45))
        self.t.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.t.setSelectionMode(QTableWidget.SelectionMode.NoSelection)
        self.t.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.t.verticalHeader().setMinimumWidth(190)
        self.t.verticalHeader().setDefaultSectionSize(50)
        self.t.setVerticalHeaderItem(0, QTableWidgetItem(_("Standard theme")))
        self.standard = {}
        for j, slug in enumerate(self.colonne):
            c = temi_qt.ScegliTema()
            c.addItem(_("The one of the app") if not slug else _("Like all the apps"), "")
            for k, d in self.tutti.items():
                c.addItem(temi.nome(d), k)
            c.currentIndexChanged.connect(lambda _i, slug=slug, c=c: self._scegli(slug, c.currentData()))
            self.standard[slug] = c
            self.t.setCellWidget(0, j, c)
            self.t.setColumnWidth(j, 200)
        ordine = list(temi.gruppi())
        self.righe = [k for k, _d in sorted(self.tutti.items(), key=lambda x: ordine.index(temi.gruppo(*x)))]
        for i, k in enumerate(self.righe, 1):
            self.t.setVerticalHeaderItem(i, QTableWidgetItem(temi.nome(self.tutti[k])))
            for j in range(len(self.colonne)):
                x = QTableWidgetItem()
                x.setData(DATO, (k, self.colonne[j]))
                self.t.setItem(i, j, x)
        self.t.itemChanged.connect(self._spuntato)
        v.addWidget(self.t, 1)
        self.stato = etichetta(_("Checking your GitHub account…"), "nota")
        v.addWidget(self.stato)
        self.b_qui = bottone(_("Apply on this computer"), self._qui)
        self.b_tutti = bottone(_("Publish for everyone"), self._pubblica, "primario")
        self.b_tutti.setEnabled(False)
        r = riga(v, bottone(_("Everything on"), self._da_capo))
        for b in (bottone(_("Close"), self.reject), self.b_qui, self.b_tutti):
            r.addWidget(b)
        self._mostra()
        self.da_fare = list(enumerate(self.righe, 1))
        dopo(self, 0, self._disegna)
        self.ponte.lavora(temi_rete.puo_pubblicare, self._chi_sono, lambda _e: self._chi_sono(False))

    def _disegna(self):
        if self.da_fare:
            i, k = self.da_fare.pop(0)
            self.riempio = True
            self.t.item(i, 0).setIcon(QIcon(temi_qt.quadretto(self.tutti[k])))
            self.riempio = False
            dopo(self, 0, self._disegna)

    def _chi_sono(self, capo):
        self.capo = capo
        self.b_tutti.setEnabled(capo)
        self.b_tutti.setVisible(capo)
        self.stato.setText(_("Your account decides for everyone: «Publish for everyone» sends these choices to all the apps, also the ones of your friends.") if capo else
                           _("Your choices are valid on this computer. The gray boxes were turned off by whoever publishes the themes."))
        self._mostra()

    # ---------------------------------------------------------------- la griglia
    def _di(self, slug):
        """Le regole di una colonna, da modificare."""
        return self.regole if not slug else self.regole["app"].setdefault(slug, {"standard": "", "nascosti": []})

    def _mostra(self):
        self.riempio = True
        tutte = set(self.regole["nascosti"])
        fisse = set() if self.capo else {("", k) for k in self.pubbliche["nascosti"]} | {(s, k) for s, r in self.pubbliche["app"].items() for k in r["nascosti"]}
        for i, k in enumerate(self.righe, 1):
            for j, slug in enumerate(self.colonne):
                x = self.t.item(i, j)
                via = k in tutte or bool(slug) and k in self.regole["app"].get(slug, {}).get("nascosti", ())
                x.setCheckState(NO if via else SI)
                libera = (slug, k) not in fisse and not (slug and k in tutte)
                x.setFlags(Qt.ItemFlag.ItemIsUserCheckable | (Qt.ItemFlag.ItemIsEnabled if libera else Qt.ItemFlag.NoItemFlags))
        for slug, c in self.standard.items():
            c.setCurrentIndex(max(0, c.findData((self.regole if not slug else self.regole["app"].get(slug, {})).get("standard", ""))))
        self.riempio = False

    def _metti(self, k, slug, si):
        r = self._di(slug)
        r["nascosti"] = [x for x in r["nascosti"] if x != k] + ([] if si else [k])

    def _spuntato(self, x):
        if not self.riempio:
            self._metti(*x.data(DATO), x.checkState() == SI)
            self._mostra()

    def _scegli(self, slug, k):
        if not self.riempio:
            self._di(slug)["standard"] = k

    def _filtra(self):
        quale = self.famiglia.currentData()
        for i, k in enumerate(self.righe, 1):
            self.t.setRowHidden(i, bool(quale) and temi.gruppo(k, self.tutti[k]) != quale)

    def _tutti(self, si):
        """Accende o spegne i temi che si vedono, per tutte le app."""
        for i, k in enumerate(self.righe, 1):
            if not self.t.isRowHidden(i) and self.t.item(i, 0).flags() & Qt.ItemFlag.ItemIsEnabled:
                self._metti(k, "", si)
        self._mostra()

    def _da_capo(self):
        self.regole = temi_regole.pulisci({}) if self.capo else temi_regole.pulisci(self.pubbliche)
        self._mostra()

    # ---------------------------------------------------------------- scrivere
    def _controlla(self):
        """Un'app deve avere almeno un tema."""
        for slug in APP:
            via = {*self.regole["nascosti"], *self.regole["app"].get(slug, {}).get("nascosti", ())}
            if not set(self.tutti) - via:
                QMessageBox.warning(self, self.windowTitle(), _("{app} would have no themes left: leave at least one on.").format(app=APP[slug]))
                return False
        return True

    def _qui(self):
        if not self._controlla():
            return
        try:
            temi_regole.scrivi(temi_regole.QUI, senza(self.regole, self.pubbliche))
        except OSError as e:
            QMessageBox.warning(self, self.windowTitle(), str(e))
            return
        self.stato.setText(_("Done: the apps of this computer follow these choices, the open ones within a few seconds."))

    def _pubblica(self):
        if not self._controlla() or QMessageBox.question(self, self.windowTitle(), _("Send these choices to all the apps, also the ones of your friends?")) \
                != QMessageBox.StandardButton.Yes:
            return
        self.b_tutti.setEnabled(False)
        regole = temi_regole.pulisci(self.regole)

        def fatto(_r):
            self.b_tutti.setEnabled(True)
            self.pubbliche = regole
            # su questo computer valgono subito, senza aspettare che ogni app le scarichi
            temi_regole.scrivi(temi_regole.pubblicate(), regole)
            temi_regole.scrivi(temi_regole.QUI, regole)
            self.stato.setText(_("Published: every app receives them within a day."))

        def male(e):
            self.b_tutti.setEnabled(True)
            QMessageBox.warning(self, self.windowTitle(), e)
        self.ponte.lavora(lambda: temi_rete.pubblica_regole(regole), fatto, male)
