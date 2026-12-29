"""Le finestre della protezione: chiedere password e chiave, e la scheda delle impostazioni."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (QApplication, QCheckBox, QComboBox, QDialog, QHBoxLayout, QInputDialog, QLineEdit, QMessageBox, QVBoxLayout,
                             QWidget)

from . import NOME, Errore, blocco, impostazioni, sistema
from .lingua import _
from .pezzi_qt import Nastro, Ponte, bottone, dopo, etichetta, riga, svuota


def _campo_segreto(aiuto=""):
    c = QLineEdit()
    c.setEchoMode(QLineEdit.EchoMode.Password)
    c.setPlaceholderText(aiuto)
    return c


class DialogoSblocco(QDialog):
    """Chiede ciò che serve. La chiave la sceglie l'utente dall'elenco: nessuna è suggerita."""

    def __init__(self, motivo, padre=None):
        super().__init__(padre)
        self.setWindowTitle(NOME + " · " + _("authorization"))
        self.setMinimumWidth(470)
        self.ponte, self.occupato, self.fatti = Ponte(), False, set()
        self.b = b = blocco.stato()
        v = QVBoxLayout(self)
        v.setContentsMargins(22, 18, 22, 18)
        v.setSpacing(10)
        v.addWidget(Nastro())
        v.addWidget(etichetta(_("Authorization"), "grande"))
        v.addWidget(etichetta(motivo))
        if b["modo"] == "tutti" and b["password"] and b["chiavi"]:
            v.addWidget(etichetta(_("Both are needed: the password and the security key."), "avviso"))
        self.parte_pw = QWidget()
        q = QVBoxLayout(self.parte_pw)
        q.setContentsMargins(0, 0, 0, 0)
        q.addWidget(etichetta(_("Password"), "sezione"))
        r = QHBoxLayout()
        self.pw = _campo_segreto()
        self.pw.returnPressed.connect(self._password)
        self.b_pw = bottone(_("Unlock"), self._password, "primario")
        r.addWidget(self.pw, 1)
        r.addWidget(self.b_pw)
        q.addLayout(r)
        v.addWidget(self.parte_pw)
        self.parte_chiave = QWidget()
        q = QVBoxLayout(self.parte_chiave)
        q.setContentsMargins(0, 0, 0, 0)
        q.addWidget(etichetta(_("Security key"), "sezione"))
        self.pin = _campo_segreto(_("PIN of the key"))
        self.pin.setVisible(bool(b["pin"]))
        q.addWidget(self.pin)
        q.addWidget(etichetta(_("Press the name of your key, then touch it when it blinks."), "nota"))
        self.elenco = QVBoxLayout()
        q.addLayout(self.elenco)
        q.addWidget(bottone(_("↻ Look for the keys"), self._chiavi))
        v.addWidget(self.parte_chiave)
        self.esito = etichetta("", "errore")
        v.addWidget(self.esito)
        r = QHBoxLayout()
        self.b_recupero = bottone(_("I lost the password or the key"), self._recupero)
        self.b_recupero.setVisible(bool(b["recupero"]))
        r.addWidget(self.b_recupero)
        r.addStretch(1)
        r.addWidget(bottone(_("Cancel"), self.reject))
        v.addLayout(r)
        self.parte_pw.setVisible(bool(b["password"]))
        self.parte_chiave.setVisible(bool(b["chiavi"]))
        if b["chiavi"]:
            self._chiavi()
        if b["password"]:
            self.pw.setFocus()

    def _fatto(self, cosa):
        self.fatti.add(cosa)
        restano = blocco.mancano(self.fatti, self.b)
        if not restano:
            self.accept()
            return
        self.parte_pw.setEnabled("password" in restano)
        self.parte_chiave.setEnabled("chiave" in restano)
        self.esito.setText(_("Good. Now the security key.") if "chiave" in restano else _("Good. Now the password."))
        if "password" in restano:
            self.pw.setFocus()

    def _chiavi(self):
        svuota(self.elenco)
        trovate = blocco.collegate()
        for dev, nome in trovate:
            self.elenco.addWidget(bottone(f"🔑 {nome}", lambda d=dev: self._chiave(d)))
        if not trovate:
            self.elenco.addWidget(etichetta(_("No key plugged in."), "nota"))

    def _sbagliato(self, testo):
        self.esito.setText(testo)
        for x in (self.b_pw, self.b_recupero):          # un attimo di pausa tra un tentativo e l'altro
            x.setEnabled(False)
        dopo(self, 1200, lambda: [x.setEnabled(True) for x in (self.b_pw, self.b_recupero)])

    def _password(self):
        if not self.b_pw.isEnabled():                   # anche Invio aspetta la pausa
            return
        if blocco.password_giusta(self.pw.text()):
            self._fatto("password")
        else:
            self.pw.clear()
            self._sbagliato(_("Wrong password."))

    def _recupero(self):
        codice, ok = QInputDialog.getText(self, _("Recovery code"), _("Write the recovery code you saved when you turned the protection on:"))
        if not ok or not codice.strip():
            return
        if blocco.recupero_giusto(codice):
            self._fatto("recupero")
        else:
            self._sbagliato(_("Wrong recovery code."))

    def _chiave(self, dev):
        if self.occupato:
            return
        self.occupato = True
        pin = self.pin.text()
        self.esito.setText(_("Touch the security key (it is blinking)…"))

        def ok(_n):
            self.occupato = False
            self._fatto("chiave")

        def ko(e):
            self.occupato = False
            self.esito.setText(e)
        self.ponte.lavora(lambda: blocco.sblocca(dev, pin), ok, ko)

    def reject(self):
        if not self.occupato:
            super().reject()


def autorizza(motivo, padre=None):
    return DialogoSblocco(motivo, padre).exec() == QDialog.DialogCode.Accepted


class SchedaProtezione(QWidget):
    def __init__(self):
        super().__init__()
        self.sbloccato, self.ponte = not blocco.attivo(), Ponte()
        q = QVBoxLayout(self)
        q.setContentsMargins(16, 10, 16, 14)
        q.setSpacing(10)
        self.stato = etichetta("", "avviso")
        q.addWidget(self.stato)
        q.addWidget(etichetta(_("Password"), "sezione"))
        self.l_pw = etichetta("", None, False)
        self.b_pw = bottone(_("Set password"), lambda: self._protegge(self._metti_password))
        self.b_pw_via = bottone(_("Remove password"), lambda: self._protegge(lambda: blocco.cambia(password=None)), "pericolo")
        riga(q, self.l_pw, self.b_pw, self.b_pw_via)
        q.addWidget(etichetta(_("Security keys (YubiKey, Token2…)"), "sezione"))
        self.chiavi = QVBoxLayout()
        q.addLayout(self.chiavi)
        riga(q, bottone(_("+ Register a key"), self._registra))
        self.ck_pin = QCheckBox(_("With the security key ask for the PIN too, not only the touch"))
        self.ck_pin.clicked.connect(lambda on: self._protegge(lambda: blocco.cambia(pin=on)))
        q.addWidget(self.ck_pin)
        q.addWidget(etichetta(_("When and how"), "sezione"))
        self.ck_avvio = QCheckBox(_("Ask to open {nome}").format(nome=NOME))
        self.ck_avvio.clicked.connect(lambda on: self._protegge(lambda: blocco.cambia(avvio=on)))
        q.addWidget(self.ck_avvio)
        self.altre = {}
        for nome, testo in blocco.ALTRE.items():
            self.altre[nome] = c = QCheckBox(testo)
            c.clicked.connect(lambda on, n=nome: self._protegge(lambda: blocco.cambia(**{n: on})))
            q.addWidget(c)
        self.modo = QComboBox()
        self.modo.addItem(_("One is enough: password or key"), "uno")
        self.modo.addItem(_("Both are needed: password and key"), "tutti")
        self.modo.activated.connect(lambda _i: self._protegge(lambda: blocco.cambia(modo=self.modo.currentData())))
        riga(q, self.modo)
        self.b_recupero = bottone(_("New recovery code"), lambda: self._protegge(self._mostra_recupero))
        riga(q, self.b_recupero)
        q.addStretch(1)
        q.addWidget(etichetta(_("It keeps out whoever uses your computer for a moment. It does not encrypt the files: whoever can reach them can still "
                                "read them, and can remove the protection by deleting {file}.").format(file=impostazioni.FILE), "nota"))
        self.mostra()

    def _protegge(self, azione):
        """Le modifiche vogliono prima l'autorizzazione (una volta per finestra)."""
        if not self.sbloccato and not autorizza(_("To change the protection your authorization is needed."), self):
            self.mostra()
            return
        self.sbloccato = True
        azione()
        if blocco.attivo() and not blocco.stato()["recupero"]:
            self._mostra_recupero()
        self.mostra()

    def _mostra_recupero(self):
        codice = blocco.nuovo_recupero()
        m = QMessageBox(QMessageBox.Icon.Information, _("Recovery code"),
                        _("Write down this code and keep it in a safe place: it opens {nome} if you lose the password or the key. "
                          "It is shown only now.").format(nome=NOME) + f"\n\n{codice}", parent=self)
        m.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        copia = m.addButton(_("Copy and close"), QMessageBox.ButtonRole.ActionRole)
        m.addButton(_("I wrote it down"), QMessageBox.ButtonRole.AcceptRole)
        m.exec()
        if m.clickedButton() is copia:
            QApplication.clipboard().setText(codice)

    def mostra(self):
        b = blocco.stato()
        attivo = blocco.attivo(b)
        self.ck_pin.setChecked(bool(b["pin"]))
        self.ck_pin.setEnabled(bool(b["chiavi"]))
        self.ck_avvio.setChecked(bool(b["avvio"]))
        self.ck_avvio.setEnabled(attivo)
        for nome, c in self.altre.items():
            c.setChecked(bool(b[nome]))
            c.setEnabled(attivo)
        self.modo.setCurrentIndex(max(0, self.modo.findData(b["modo"])))
        self.modo.setEnabled(bool(b["password"] and b["chiavi"]))
        self.b_recupero.setVisible(attivo)
        self.l_pw.setText(_("Password set") if b["password"] else _("No password"))
        self.b_pw.setText(_("Change password") if b["password"] else _("Set password"))
        self.b_pw_via.setVisible(bool(b["password"]))
        svuota(self.chiavi)
        for i, c in enumerate(b["chiavi"]):
            w = QWidget()
            r = QHBoxLayout(w)
            r.setContentsMargins(0, 0, 0, 0)
            r.addWidget(etichetta("🔑 " + c["nome"], None, False))
            r.addWidget(bottone(_("Remove"), lambda i=i: self._togli(i), "pericolo"))
            r.addStretch(1)
            self.chiavi.addWidget(w)
        self.stato.setText(_("Protection off: set a password or register a key.") if not attivo else
                           "" if any(b[x] for x in ("avvio", *self.altre)) else _("The box below is not ticked: the authorization is never asked for."))
        self.stato.setVisible(bool(self.stato.text()))

    def _togli(self, i):
        self._protegge(lambda: blocco.cambia(chiavi=[c for j, c in enumerate(blocco.stato()["chiavi"]) if j != i]))

    def _metti_password(self):
        segreta = QLineEdit.EchoMode.Password
        p1, ok = QInputDialog.getText(self, _("Password"), _("New password (at least {MIN_PASSWORD} characters):").format(
            MIN_PASSWORD=blocco.MIN_PASSWORD), segreta)
        if not ok:
            return
        p2, ok = QInputDialog.getText(self, _("Password"), _("Write it again:"), segreta)
        if not ok:
            return
        if p1 != p2:
            QMessageBox.warning(self, _("Password"), _("The two passwords are different."))
            return
        try:
            blocco.metti_password(p1)
        except Errore as e:
            QMessageBox.warning(self, _("Password"), str(e))

    def _registra(self):
        if sistema.WINDOWS:
            QMessageBox.information(self, _("Key"), _("On Windows only the password works, for now."))
        elif not blocco.fido2_possibile():
            QMessageBox.warning(self, _("Key"), _("The tools of libfido2 are missing (package “libfido2” or “fido2-tools”)."))
        elif not (trovate := blocco.collegate()):
            QMessageBox.warning(self, _("Key"), _("No key plugged in: plug it in and try again."))
        else:
            self._protegge(lambda: self._dialogo_registra(trovate))

    def _dialogo_registra(self, trovate):
        d = QDialog(self)
        d.setWindowTitle(_("Register a key"))
        d.setMinimumWidth(460)
        v = QVBoxLayout(d)
        v.setSpacing(10)
        v.addWidget(etichetta(_("Write the PIN if the key has one, then press its name and touch it when it blinks.")))
        nome, pin = QLineEdit(), _campo_segreto(_("PIN of the key (empty if it has none)"))
        nome.setPlaceholderText(_("Name to give it, for example “YubiKey of the key ring”"))
        v.addWidget(nome)
        v.addWidget(pin)
        esito, occupato = etichetta("", "avviso"), []

        def vai(dev, descrizione):
            if occupato:
                return
            occupato.append(1)
            esito.setText(_("Touch the security key (it is blinking)…"))

            def ko(e):
                occupato.clear()
                esito.setText(e)
            n, p = nome.text().strip()[:40] or descrizione, pin.text()
            self.ponte.lavora(lambda: blocco.registra(dev, n, p), lambda _r: d.accept(), ko)
        for dev, descrizione in trovate:
            v.addWidget(bottone(f"🔑 {descrizione}", lambda dev=dev, x=descrizione: vai(dev, x)))
        v.addWidget(esito)
        d.exec()
