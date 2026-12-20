# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""Dialogs and message boxes are never smaller than their texts and their title need."""

try:
    from PyQt6.QtCore import QEvent, QObject
    from PyQt6.QtGui import QFontMetrics
    from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog, QLayout, QMessageBox,
                                 QSizePolicy, QSpacerItem, QWidget)
except ImportError:   # e.g. Ubuntu 22.04 / Linux Mint 21 have no PyQt6
    from PyQt5.QtCore import QEvent, QObject
    from PyQt5.QtGui import QFontMetrics
    from PyQt5.QtWidgets import (QApplication, QDialog, QFileDialog, QLayout, QMessageBox,
                                 QSizePolicy, QSpacerItem, QWidget)

TITLE_BAR = 160  # icon and buttons of the system title bar, plus a margin


def _title_width(w):
    return round(QFontMetrics(QApplication.font()).horizontalAdvance(w.windowTitle()) * 1.1) + TITLE_BAR


def _widen_message(w):
    """QMessageBox computes its own size every time: a spacer in its grid widens it."""
    g = w.layout()
    if g is None or getattr(w, "_sizes_done", False):
        return
    w._sizes_done = True
    g.addItem(QSpacerItem(_title_width(w), 0, QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed),
              g.rowCount(), 0, 1, g.columnCount())


def _fit(w):
    layout = w.layout()
    if layout is None or layout.sizeConstraint() == QLayout.SizeConstraint.SetFixedSize:
        return
    if not hasattr(w, "_own_minimum"):
        w._own_minimum = w.minimumSize()  # chosen by the program: never go below it
    minimum = layout.totalMinimumSize()
    width = max(w._own_minimum.width(), minimum.width(), _title_width(w))
    height = max(w._own_minimum.height(), minimum.height())
    if layout.hasHeightForWidth():
        height = max(height, layout.minimumHeightForWidth(max(width, w.width())))
    screen = w.screen()
    if screen is not None:
        area = screen.availableGeometry()
        width, height = min(width, area.width()), min(height, area.height())
    if (width, height) != (w.minimumWidth(), w.minimumHeight()):
        w.setMinimumSize(width, height)


class SizeGuard(QObject):
    """Application filter: only looks at dialogs, when they open or change content or size."""

    TYPES = (QEvent.Type.Polish, QEvent.Type.Show, QEvent.Type.LayoutRequest, QEvent.Type.Resize)

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t not in self.TYPES or not isinstance(obj, QDialog) or isinstance(obj, QFileDialog):
            return False
        if isinstance(obj, QMessageBox):
            if t == QEvent.Type.Polish:  # before it computes its own size
                _widen_message(obj)
        elif t != QEvent.Type.Polish:
            if t == QEvent.Type.Show:  # labels were measured before the style was applied
                for child in obj.findChildren(QWidget):
                    child.updateGeometry()
            _fit(obj)
        return False


def install(app):
    if getattr(app, "_size_guard", None) is None:
        app._size_guard = SizeGuard(app)
        app.installEventFilter(app._size_guard)
