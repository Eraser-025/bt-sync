# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""The window on the common base: themes, settings, tray menu, updates (offscreen)."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT.parent.parent / "App Base/strumento/base.py"
SCRIPT = r'''
import json, os, sys
sys.path.insert(0, sys.argv[1])
from btsync import gui, selfupdate
from btsync.base import impostazioni, temi
from btsync.base.impostazioni_qt import Impostazioni
from PyQt6.QtWidgets import QApplication, QMessageBox, QSystemTrayIcon
gui.scan_units_enabled = lambda: True
QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: True)
app = QApplication([])
themes = temi.avvia(app)
win = gui.MainWindow(themes)
win.show()
app.processEvents()
out = {"colors": {}}
for ident, _name in temi.nomi():
    impostazioni.imposta(tema=ident)
    themes.applica()
    app.processEvents()
    assert themes.adesso[0] == ident and not win.grab().isNull()
    out["colors"][ident] = [win.left.item(0).foreground().color().name(), temi.TEMA["ok"]]
out["menu"] = [a.text() for a in win.tray.contextMenu().actions() if a.text()]
dialog = Impostazioni(win)
out["tabs"] = [dialog.t.tabText(i) for i in range(dialog.t.count())]
tab = win.schede()[0][1]
tab.chk_notify.setChecked(False)
out["notify"] = impostazioni.leggi("notify")
boxes = []
QMessageBox.information = staticmethod(lambda *a: boxes.append(a[2]))
QMessageBox.warning = staticmethod(lambda *a: boxes.append(a[2]))
win.lavora = lambda job, ok, ko: ok(job())
info = {"installed": "1", "latest": "1", "available": False}
selfupdate.check = lambda: dict(info)
win.cerca_aggiornamenti(True)
out["quiet"] = list(boxes)
win.cerca_aggiornamenti(False)
out["asked"] = boxes
out["updates"] = win.si_aggiorna()
win.close()
out["hidden"] = not win.isVisible()
print(json.dumps(out), flush=True)
os._exit(0)     # with the window still open, taking PyQt apart can crash some versions
'''


def has_qt():
    code = "try:\n import PyQt6.QtWidgets\nexcept ImportError:\n import PyQt5.QtWidgets"
    return subprocess.run([sys.executable, "-c", code], stderr=subprocess.DEVNULL).returncode == 0


class TestBase(unittest.TestCase):
    @unittest.skipUnless(TOOL.exists(), "App Base is not here")
    def test_same_copy(self):
        r = subprocess.run([sys.executable, "-B", str(TOOL), "controlla", "bt-sync"], stdout=subprocess.PIPE)
        self.assertEqual(r.returncode, 0, r.stdout.decode())

    def test_one_version(self):
        version = (ROOT / "VERSION").read_text().strip()
        self.assertIn('__version__ = "%s"' % version, (ROOT / "btsync/__init__.py").read_text())
        spec = (ROOT / "packaging/rpm/bt-sync.spec").read_text()
        self.assertEqual(re.search(r"^Version:\s*(\S+)", spec, re.M).group(1), version)

    def test_installed_files(self):
        """`make install` in a folder of its own: everything the program reads is there."""
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["make", "-s", "-C", str(ROOT), "DESTDIR=" + d, "PREFIX=/usr", "install"], check=True)
            lib = Path(d, "usr/lib/bt-sync")
            for f in (ROOT / "btsync").rglob("*"):
                if f.is_file() and "__pycache__" not in f.parts:
                    self.assertTrue((lib / f.relative_to(ROOT)).is_file(), f)
            for command in ("bt-sync", "bt-sync-gui"):
                r = subprocess.run([sys.executable, "-B", d + "/usr/bin/" + command, "--version"],
                                   stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
                if command == "bt-sync" or has_qt():
                    self.assertIn((ROOT / "VERSION").read_text().strip(), r.stdout.decode())

    def test_the_root_backend_needs_no_qt(self):
        code = ("import sys; sys.path.insert(0, sys.argv[1]); import btsync.backend, btsync.selfupdate; "
                "sys.exit(any(m.startswith('PyQt') for m in sys.modules))")
        self.assertEqual(subprocess.run([sys.executable, "-I", "-B", "-c", code, str(ROOT)]).returncode, 0)

    @unittest.skipUnless(has_qt(), "PyQt")
    def test_window(self):
        with tempfile.TemporaryDirectory() as d:
            env = {"PATH": os.environ["PATH"], "HOME": d, "TMPDIR": d, "LANG": "C.UTF-8", "ERASER_LINGUA": "en",
                   "QT_QPA_PLATFORM": "offscreen", "BT_SYNC_STATE": str(ROOT / "docs/demo-state.json")}
            r = subprocess.run([sys.executable, "-B", "-c", SCRIPT, str(ROOT)], env=env, capture_output=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        out = json.loads(r.stdout.decode().splitlines()[-1])
        self.assertGreaterEqual(len(out["colors"]), 7)
        for ident, (row, theme) in out["colors"].items():
            self.assertEqual(row, theme, ident)
        self.assertEqual(out["menu"], ["Show / hide", "Refresh now", "Check for updates…", "Settings…", "Exit"])
        self.assertEqual(out["tabs"], ["Devices", "General", "Appearance", "Protection", "Version"])
        self.assertFalse(out["notify"])
        self.assertEqual(out["quiet"], [])
        self.assertEqual(len(out["asked"]), 1)
        self.assertTrue(out["updates"] and out["hidden"])


if __name__ == "__main__":
    unittest.main()
