# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""PyQt5 in place of PyQt6 where the latter does not exist (Ubuntu 22.04, Linux Mint 21).

Call use() before anything that imports PyQt6: from then on "PyQt6" is PyQt5, with
the few names that moved between the two.
"""
import sys


def use():
    try:
        import PyQt6.QtWidgets  # noqa: F401
        return
    except ImportError:
        import PyQt5
        from PyQt5 import QtCore, QtGui, QtNetwork, QtWidgets
    QtGui.QAction = QtWidgets.QAction
    QtCore.QLibraryInfo.LibraryPath = QtCore.QLibraryInfo.LibraryLocation
    QtCore.QLibraryInfo.path = staticmethod(QtCore.QLibraryInfo.location)
    families = QtGui.QFontDatabase.families
    QtGui.QFontDatabase.families = staticmethod(lambda: families(QtGui.QFontDatabase()))
    sys.modules["PyQt6"] = PyQt5
    for name, module in (("QtCore", QtCore), ("QtGui", QtGui), ("QtNetwork", QtNetwork),
                         ("QtWidgets", QtWidgets)):
        sys.modules["PyQt6." + name] = module
