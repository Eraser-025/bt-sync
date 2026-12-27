# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""The window with fake systems, offscreen (skipped without PyQt)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Runs in a process of its own: temporary home, no display, no real state file.
SCRIPT = r'''
import json, sys
sys.path.insert(0, ROOT)
from btsync import gui, i18n
gui.scan_units_enabled = lambda: True
app = gui.QApplication([])
gui.QSystemTrayIcon.isSystemTrayAvailable = staticmethod(lambda: False)
gui.QMessageBox.question = staticmethod(lambda *a, **k: gui.QMessageBox.StandardButton.Yes)
win = gui.MainWindow(app)
sent = []
win.run_helper = lambda args, data, done: sent.append((args[0], json.loads(data)["requests"]))
win.show()
app.processEvents()
win._selection_changed(None)

def names(combo):
    return [combo.itemText(i) for i in range(combo.count())]

def rows(lst):
    return [lst.item(i).data(gui.ROLE)[2] for i in range(lst.count())]

def choose(combo, name):
    combo.setCurrentIndex(names(combo).index(name))
    combo.activated.emit(combo.currentIndex())

def press(lst, status, button):
    lst.clearSelection()
    for i in range(lst.count()):
        lst.item(i).setSelected(lst.item(i).data(gui.ROLE)[2] == status)
    button.click()
    return sent[-1]

def look():
    return {"left": names(win.pick_left), "right": names(win.pick_right), "names": win._names(),
            "shown": [win.pick_left.isVisible(), win.pick_right.isVisible()],
            "titles": [win.box_left.title(), win.box_right.title()],
            "rows": [rows(win.left), rows(win.right)], "banner": win.banner.text(),
            "notes": win.notes.text(), "active": len(win.active_items())}
out = {}
exec(STEPS)
print(json.dumps(out))
'''


def has_qt():
    code = "try:\n import PyQt6.QtWidgets\nexcept ImportError:\n import PyQt5.QtWidgets"
    return subprocess.run([sys.executable, "-c", code], stderr=subprocess.DEVNULL).returncode == 0


@unittest.skipUnless(has_qt(), "PyQt")
class TestWindow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.state = json.loads((ROOT / "docs/demo-state.json").read_text())

    def run_steps(self, steps, state=None):
        path = Path(self.tmp, "state.json")
        path.write_text(json.dumps(state or self.state))
        env = {"PATH": os.environ["PATH"], "HOME": self.tmp, "XDG_CONFIG_HOME": self.tmp,
               "TMPDIR": self.tmp, "LANG": "C.UTF-8", "LANGUAGE": "en",
               "QT_QPA_PLATFORM": "offscreen", "BT_SYNC_STATE": str(path),
               "PYTHONDONTWRITEBYTECODE": "1"}
        r = subprocess.run([sys.executable, "-c", "ROOT, STEPS = %r, %r\n%s" % (
            str(ROOT), steps, SCRIPT)], env=env, capture_output=True,
            timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr.decode())
        return json.loads(r.stdout.decode().splitlines()[-1])

    def test_three_systems(self):
        out = self.run_steps('''
out["start"] = look()
out["to_windows"] = press(win.left, "conflict", win.btn_l2r)
choose(win.pick_right, "Linux Mint 22")
out["mint"] = look()
choose(win.pick_left, "Windows")
out["off"] = look()
out["win_to_mint"] = press(win.left, "conflict", win.btn_l2r)
out["mint_to_win"] = press(win.right, "conflict", win.btn_r2l)
win.poll(force=True)
out["after_poll"] = win._names()
''')
        start = out["start"]
        self.assertEqual(start["names"], ["Bazzite", "Windows"])
        self.assertEqual(start["shown"], [True, True])
        self.assertEqual(start["left"], ["Bazzite", "Linux Mint 22"])       # not the other one
        self.assertEqual(start["right"], ["Windows", "Linux Mint 22"])
        self.assertEqual(out["mint"]["names"], ["Bazzite", "Linux Mint 22"])
        self.assertEqual(sorted(out["mint"]["rows"][0]), ["only", "only", "sync", "sync"])
        self.assertEqual(out["off"]["names"], ["Windows", "Linux Mint 22"])
        self.assertEqual(out["after_poll"], ["Windows", "Linux Mint 22"])
        # two systems that are off never notify
        self.assertEqual(start["active"], out["off"]["active"])
        self.assertEqual(start["active"], 6)
        for key, source, target in (("to_windows", "linux", "windows:DEMO"),
                                    ("win_to_mint", "windows:DEMO", "linux:demo"),
                                    ("mint_to_win", "linux:demo", "windows:DEMO")):
            command, (req,) = out[key]
            self.assertEqual((command, req["from"], req["to"]), ("apply-json", source, target))
        # the choice on the right is kept, the left one starts as the running system
        self.assertEqual(self.run_steps('out["names"] = win._names()')["names"],
                         ["Bazzite", "Linux Mint 22"])

    def test_sides_can_be_swapped(self):
        """The columns in the opposite order of the state file: same marks."""
        out = self.run_steps('''
choose(win.pick_right, "Linux Mint 22")
choose(win.pick_left, "Windows")
choose(win.pick_right, "Bazzite")
out["look"] = look()
item = next(win.left.item(i) for i in range(win.left.count()) if win.left.item(i).data(gui.ROLE)[2] == "conflict")
out["newer"], out["text"], out["tip"] = item.data(gui.ROLE)[4], item.text(), item.toolTip()
item.setSelected(True)
out["suggested"] = "border" in win.btn_l2r.styleSheet()
''')
        self.assertEqual(out["look"]["names"], ["Windows", "Bazzite"])
        self.assertIn("newer key", out["text"])
        self.assertTrue(out["suggested"])
        self.assertTrue(out["tip"].startswith("Classic key changed on Windows"))

    def test_two_systems_have_no_menus(self):
        self.state["systems"].pop()
        self.state["pairs"] = self.state["pairs"][:1]
        look = self.run_steps('out = look()')
        self.assertEqual(look["shown"], [False, False])
        self.assertEqual(look["titles"], ["Bazzite", "Windows"])

    def test_problems(self):
        self.state["systems"][1].update(devices={}, problem=[{"id": "broken", "args": {}}])
        self.state["notes"] = [{"id": "a locked disk", "args": {}}]
        look = self.run_steps('out = look()')
        self.assertEqual(look["names"], ["Bazzite", "Linux Mint 22"])       # the readable one
        self.assertEqual(look["notes"], "a locked disk")
        look = self.run_steps('choose(win.pick_right, "Windows"); out = look()')
        self.assertIn("Could not read Windows: broken", look["banner"])

    def test_only_this_system(self):
        self.state["systems"] = self.state["systems"][:1]
        self.state.update(pairs=[], error=[{"id": "nothing else", "args": {}}])
        look = self.run_steps('out = look(); win.left.selectAll(); win.sync(0)')
        self.assertIn("nothing else", look["banner"])
        self.assertEqual(len(look["rows"][0]), 4)

    def test_state_file_of_an_older_version(self):
        ad, mac = "AA:BB:CC:DD:EE:FF", "11:22:33:44:55:66"
        dev = {ad: {mac: {"name": "X", "classic": True, "le": False}}}
        look = self.run_steps('out = look()', {
            "version": 2, "time": 1.0, "error": None, "linux_name": "Arch", "linux": dev,
            "windows": dev, "items": [{"adapter": ad, "mac": mac, "kind": "classic", "name": "X",
                                       "action": "conflict", "win_time": 9000.0,
                                       "linux_time": 1.0, "newer": "windows"}]})
        self.assertEqual((look["names"], look["rows"]), (["Arch", "Windows"], [["conflict"]] * 2))


if __name__ == "__main__":
    unittest.main()
