# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Dialogs never smaller than their texts (offscreen; skipped without PyQt6)."""
import os
import sys
import unittest
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

try:
    from PyQt6.QtCore import QTimer
    from PyQt6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QPushButton, QVBoxLayout
except ImportError:
    QApplication = None


@unittest.skipIf(QApplication is None, "PyQt6")
class TestSizes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from btsync.base import misure_qt
        cls.app = QApplication.instance() or QApplication(["test"])
        misure_qt.applica(cls.app)

    def settle(self):
        for _ in range(5):
            self.app.processEvents()

    def test_wrapped_text_survives_shrinking(self):
        d = QDialog()
        d.setMinimumWidth(200)
        box = QVBoxLayout(d)
        text = QLabel("word " * 80)
        text.setWordWrap(True)
        button = QPushButton("A button with quite a long text, longer than the minimum width")
        box.addWidget(text)
        box.addWidget(button)
        d.show()
        self.settle()
        for size in ((1, 1), (900, 1), (1, 1)):
            d.resize(*size)
            self.settle()
            self.assertGreaterEqual(text.height(), text.heightForWidth(text.width()))
            self.assertGreaterEqual(button.width(), button.sizeHint().width())
        d.close()

    def test_message_box_fits_its_title(self):
        widths = []

        def look():
            box = self.app.activeModalWidget()
            widths.append((box.width(), box.fontMetrics().horizontalAdvance(box.windowTitle())))
            box.reject()
        QTimer.singleShot(100, look)
        QMessageBox.question(None, "A title much longer than the message", "Ok?")
        self.assertGreater(widths[0][0], widths[0][1] + 100)


if __name__ == "__main__":
    unittest.main()
