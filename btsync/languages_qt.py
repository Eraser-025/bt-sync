# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""The languages in the settings of a Qt app: a panel to put in a window. From the repository eraser-lingue: change it only there.

  panel = LanguagePanel(texts, updates=True)     texts: the Texts object of the app (languages.py, next to this file)
  panel.changed.connect(...)                     the available languages or their texts are different: rebuild the window
  panel.updates_changed.connect(...)             bool: the app keeps the choice
  look_for_news(texts, then)                     at startup, if the user allows it: at most once a day, without blocking

The choice of the language stays with the app. PyQt6, or PyQt5 where there is no PyQt6.
"""
try:
    from PyQt6.QtCore import QObject, QThread, QUrl, pyqtSignal  # noqa: I001
    from PyQt6.QtGui import QDesktopServices
    from PyQt6.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                                 QPushButton, QVBoxLayout, QWidget)
except ImportError:
    from PyQt5.QtCore import QObject, QThread, QUrl, pyqtSignal  # noqa: I001
    from PyQt5.QtGui import QDesktopServices
    from PyQt5.QtWidgets import (QCheckBox, QComboBox, QFileDialog, QFormLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit,
                                 QPushButton, QVBoxLayout, QWidget)

try:
    from . import languages
except ImportError:  # an app without a package: the files are side by side
    import languages  # type: ignore[no-redef]


def fill(text, *values):
    for i, value in enumerate(values, 1):
        text = text.replace(f"%{i}", str(value))
    return text


class Work(QThread):
    """One slow thing at a time, away from the window. done(answer): a dict, with "error" if it went wrong."""
    done = pyqtSignal(dict)
    running: set = set()  # noqa: RUF012 - Qt stops the app if a thread is thrown away while it works

    def __init__(self, function):
        super().__init__()
        self.function = function
        self.running.add(self)
        self.finished.connect(lambda: self.running.discard(self))

    def run(self):
        try:
            answer = self.function()
        except languages.Problem as problem:
            answer = {"error": problem.kind, "detail": problem.detail}
        except Exception as error:  # noqa: BLE001 - an app never closes for a translation
            answer = {"error": "unknown", "detail": str(error)}
        self.done.emit(answer)


class News(QObject):
    """Lives in the window's thread: Qt brings the answer here."""

    def __init__(self, then):
        super().__init__()
        self.then = then

    def arrived(self, answer):
        if answer.get("changed"):
            self.then()


def look_for_news(texts, then):
    """then() only if some translations are new."""
    work = Work(texts.app.update)
    work.news = News(then)
    work.done.connect(work.news.arrived)
    work.start()


class LanguagePanel(QWidget):
    changed = pyqtSignal()
    updates_changed = pyqtSignal(bool)

    def __init__(self, texts, updates=True, parent=None):
        super().__init__(parent)
        self.texts, self.app = texts, texts.app
        _ = texts.tr
        self.column = QVBoxLayout(self)
        self.column.setContentsMargins(0, 0, 0, 0)
        row = QHBoxLayout()
        self.auto = QCheckBox(_("Get new and corrected translations from GitHub"))
        self.auto.setChecked(updates)
        self.auto.toggled.connect(self.updates_changed)
        self.look = QPushButton(_("Look for them now"))
        self.look.clicked.connect(self.search)
        row.addWidget(self.auto)
        row.addStretch(1)
        row.addWidget(self.look)
        self.column.addLayout(row)

        title = QLabel(_("Add a language"))
        font = title.font()
        font.setBold(True)
        title.setFont(font)
        self.column.addWidget(title)
        form = QFormLayout()
        self.others, self.services = QComboBox(), QComboBox()
        for key, value in languages.PROVIDERS.items():
            self.services.addItem(value[0], key)
        self.services.currentIndexChanged.connect(lambda _index: self.refresh())
        form.addRow(_("New language:"), self.others)
        form.addRow(_("Translated by:"), self.services)
        row = QHBoxLayout()
        self.key, self.forget, self.page = QPushButton(), QPushButton(_("Forget the key")), QPushButton(_("Get one"))
        self.key.clicked.connect(self.ask_key)
        self.forget.clicked.connect(self.forget_key)
        self.page.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(languages.PROVIDERS[self.services.currentData()][3])))
        for button in (self.key, self.forget, self.page):
            row.addWidget(button)
        row.addStretch(1)
        form.addRow(_("Your key:"), row)
        self.add = QPushButton(_("Translate and add"))
        self.add.clicked.connect(lambda: self.translate(self.others.currentData()))
        row = QHBoxLayout()
        row.addWidget(self.add)
        row.addStretch(1)
        form.addRow("", row)
        self.column.addLayout(form)
        self.result = QLabel()
        self.result.setWordWrap(True)
        self.result.setMinimumWidth(440)
        self.result.hide()
        self.column.addWidget(self.result)
        note = QLabel(_("The texts of the app go to the service you choose, with your key: any cost is yours. The language stays on this computer."))
        note.setWordWrap(True)
        note.setMinimumWidth(440)
        self.column.addWidget(note)
        self.mine = QVBoxLayout()
        self.column.addLayout(self.mine)
        self.busy = False
        self.refresh()

    def refresh(self):
        _ = self.texts.tr
        state = self.app.state()
        wanted = self.others.currentData()
        self.others.clear()
        for code, name in state["others"].items():
            self.others.addItem(name, code)
        self.others.setCurrentIndex(max(0, self.others.findData(wanted)))
        known = self.services.currentData() in languages.known_models()
        self.key.setText(_("Change the key…") if known else _("Enter the key…"))
        self.forget.setVisible(known)
        for button in (self.look, self.key, self.forget, self.others, self.services):
            button.setEnabled(not self.busy)
        self.add.setEnabled(known and not self.busy and self.others.count() > 0)
        while self.mine.count():
            old = self.mine.takeAt(0).widget()
            old.hide()
            old.deleteLater()
        for code in state["user"]:
            self.mine.addWidget(self.line(code, state["missing"][code], known))

    def line(self, code, todo, known):
        """A language of the user, with what can be done with it."""
        _, name = self.texts.tr, languages.LANGUAGES[code][0]
        line = QWidget()
        row = QHBoxLayout(line)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(QLabel(fill(_("%1 (texts in English: %2)"), name, todo) if todo else name), 1)
        for text, action, shown, enabled in ((_("Complete"), self.translate, todo > 0, known), (_("Save to a file…"), self.save, True, True),
                                             (_("Remove"), self.remove, True, True)):
            if shown:
                button = QPushButton(text)
                button.setEnabled(enabled and not self.busy)
                button.clicked.connect(lambda _checked=False, do=action: do(code))
                row.addWidget(button)
        return line

    # ------------------------------------------------------------- actions

    def say(self, text):
        self.result.setText(text)
        self.result.show()

    def explain(self, kind):
        _ = self.texts.tr
        return {"busy": _("The service is overloaded: try again in a while."), "bad-key": _("The key is not valid."),
                "no-key": _("The key is missing."), "no-credit": _("The credit is over."),
                "limit": _("The limit of this key is reached: try again later."),
                "unreachable": _("No answer: check the connection.")}.get(kind, _("It did not work: try again, or with another service."))

    def work(self, function, then):
        """then(answer) gives the sentence to show."""
        _ = self.texts.tr
        self.busy = True
        self.say(_("Working…"))
        self.refresh()

        def finish(answer):
            self.busy = False
            self.say(self.explain(answer["error"]) if "error" in answer else then(answer))
            self.refresh()
            if answer.get("changed") or "missing" in answer:
                self.changed.emit()
        self.finish = finish
        work = Work(function)
        work.done.connect(self.arrived)  # a method of the window: it runs in its thread
        work.start()

    def arrived(self, answer):
        self.finish(answer)

    def search(self):
        _ = self.texts.tr
        self.work(lambda: self.app.update(now=True), lambda found: fill(
            _("Updated: %1"), ", ".join(languages.LANGUAGES[x][0] for x in found["changed"])) if found["changed"]
            else _("The translations are up to date."))

    def translate(self, code):
        _, name, service = self.texts.tr, languages.LANGUAGES[code][0], self.services.currentData()
        self.work(lambda: self.app.add(code, service), lambda found: fill(
            _("%1 added. Texts still in English: %2."), name, found["missing"]) if found["missing"] else fill(_("%1 is ready: choose it above."), name))

    def ask_key(self):
        _, service = self.texts.tr, self.services.currentData()
        key, sure = QInputDialog.getText(self, self.app.index.get("name", ""),
                                         fill(_("API key of %1:"), languages.PROVIDERS[service][0]), QLineEdit.EchoMode.Password)
        if sure and key.strip():
            saved = languages.save_key(service, key.strip())
            self.say(_("Key saved in the keyring.") if saved["keyring"] else _("There is no keyring: the key is in a file only you can read."))
            self.refresh()

    def forget_key(self):
        languages.forget_key(self.services.currentData())
        self.refresh()

    def save(self, code):
        _ = self.texts.tr
        path, _kind = QFileDialog.getSaveFileName(self, _("Where should the language be saved?"), f"{self.app.slug}-{code}.json",
                                                  _("Language") + " (*.json)")
        if path:
            try:
                self.app.export(code, path)
                self.say(_("Language saved."))
            except (languages.Problem, OSError):
                self.say(self.explain(""))

    def remove(self, code):
        self.app.remove(code)
        self.refresh()
        self.changed.emit()
