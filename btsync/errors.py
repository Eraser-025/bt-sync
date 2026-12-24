# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""An unexpected error must not close the program.

With PyQt an exception nobody catches in a button handler aborts the whole
process, without a word. Here it is written to a log file and shown in a
message box instead, and the program stays open.
"""
import sys
import time
import traceback
from pathlib import Path

try:
    from PyQt6.QtCore import Qt, QTimer
    from PyQt6.QtWidgets import QApplication, QMessageBox
except ImportError:
    from PyQt5.QtCore import Qt, QTimer
    from PyQt5.QtWidgets import QApplication, QMessageBox

from .i18n import _

MAX_LOG = 200_000   # bytes: a bigger log starts again from scratch


def _write(log, text):
    try:
        log.parent.mkdir(parents=True, exist_ok=True)
        mode = "a" if log.exists() and log.stat().st_size < MAX_LOG else "w"
        with open(log, mode, encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S\n") + text + "\n")
    except OSError:
        pass


def install(log):
    """Call once, after creating the QApplication."""
    log = Path(log)
    seen, open_boxes = set(), set()   # open_boxes: Python would delete them

    def show(summary, text):
        box = QMessageBox(QMessageBox.Icon.Warning, _("Unexpected error"),
                          _("Something went wrong, but the program keeps running.")
                          + "\n\n" + summary + "\n\n" + str(log),
                          QMessageBox.StandardButton.Ok, QApplication.activeWindow())
        box.setDetailedText(text)
        box.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        open_boxes.add(box)
        box.finished.connect(lambda _code: open_boxes.discard(box))
        box.open()   # does not block whoever was working

    def hook(kind, value, trace):
        text = "".join(traceback.format_exception(kind, value, trace))
        if sys.stderr is not None:
            sys.stderr.write(text)
        if issubclass(kind, KeyboardInterrupt):
            QApplication.quit()
            return
        _write(log, text)
        # the same error is shown once
        if text not in seen and QApplication.instance() is not None:
            seen.add(text)
            QTimer.singleShot(0, lambda: show("%s: %s" % (kind.__name__, value), text))
    sys.excepthook = hook
