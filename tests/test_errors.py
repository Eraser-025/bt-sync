"""An error in a button must not close the program (no screen needed)."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = """
import sys
sys.path.insert(0, sys.argv[1])
from btsync import qt5
qt5.use()
from btsync.base import errori_qt as errors
app = errors.QApplication([])
errors.installa("bt-sync", sys.argv[2])
for ms in (20, 40, 60):
    errors.QTimer.singleShot(ms, lambda: 1 / 0)
def end():
    print(len([w for w in app.topLevelWidgets() if isinstance(w, errors.QMessageBox)]), "box")
    app.exit(0)
errors.QTimer.singleShot(300, end)
sys.exit(app.exec())
"""


@unittest.skipUnless(importlib.util.find_spec("PyQt6") or importlib.util.find_spec("PyQt5"), "PyQt")
class Errors(unittest.TestCase):
    def test_stays_open_and_writes_it(self):
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "x" / "errors.log"
            r = subprocess.run([sys.executable, "-B", "-c", SCRIPT, str(ROOT), str(log)], capture_output=True,
                               text=True, timeout=60, env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
            self.assertEqual((r.returncode, r.stdout.strip()), (0, "1 box"), r.stderr)
            self.assertEqual(log.read_text(encoding="utf-8").count("ZeroDivisionError"), 3)

    def test_archive_before_the_first_scan(self):
        script = ("import sys; sys.path.insert(0, sys.argv[1]); from btsync import gui; from PyQt6.QtWidgets import QApplication; "
                  "app = QApplication([]); w = gui.MainWindow(gui.temi.avvia(app)); w.archive_selected(); print('ok')")
        with tempfile.TemporaryDirectory() as d:
            env = dict(os.environ, QT_QPA_PLATFORM="offscreen", XDG_CONFIG_HOME=d, XDG_CACHE_HOME=d, BT_SYNC_STATE=d + "/missing.json")
            r = subprocess.run([sys.executable, "-B", "-c", script, str(ROOT)], capture_output=True, text=True,
                               timeout=60, env=env)
        self.assertIn("ok", r.stdout, r.stderr)


if __name__ == "__main__":
    unittest.main()
