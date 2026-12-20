# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Eraser-025
"""`bt-sync-gui --options`: the real program, in a temporary home (skipped without PyQt6)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

try:
    import PyQt6.QtWidgets  # noqa: F401
    QT = True
except ImportError:
    QT = False


@unittest.skipUnless(QT, "PyQt6")
class TestOptions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        # TMPDIR holds the single-instance socket: never the one of a running bt-sync
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "XDG_CONFIG_HOME": tmp.name + "/conf",
                    "TMPDIR": tmp.name, "LANG": "C.UTF-8", "LANGUAGE": "en", "QT_QPA_PLATFORM": "offscreen",
                    "PYTHONDONTWRITEBYTECODE": "1"}

    def run_options(self, *args):
        r = subprocess.run([sys.executable, str(ROOT / "bt-sync-gui"), "--options"] + list(args),
                           env=self.env, stdout=subprocess.PIPE, timeout=60)
        return r.returncode, json.loads(r.stdout.decode())

    def values(self, *args):
        code, answer = self.run_options(*args)
        self.assertEqual(code, 0, answer)
        return {o["id"]: o["value"] for o in answer["options"]}

    def test_read_and_change(self):
        before = self.values()
        self.assertEqual(before, {"autostart": False, "close_to_tray": True, "notify": True,
                                  "check_updates": True, "language": ""})
        for key in ("autostart", "close_to_tray", "notify", "check_updates"):
            after = dict(before, **{key: not before[key]})
            self.assertEqual(self.values("%s=%s" % (key, str(after[key]).lower())), after)
            self.assertEqual(self.values(), after)
            self.assertEqual(self.values("%s=%s" % (key, str(before[key]).lower())), before)
        self.assertEqual(self.values("language=it")["language"], "it")
        self.assertEqual(self.values("language=")["language"], "")

    def test_other_settings_are_kept(self):
        conf = self.home / "conf" / "bt-sync" / "config.json"
        conf.parent.mkdir(parents=True)
        conf.write_text(json.dumps({"archive": {"a|b": {"name": "x"}}, "notified": ["s"]}))
        self.values("notify=false")
        saved = json.loads(conf.read_text())
        self.assertEqual((saved["archive"], saved["notified"]), ({"a|b": {"name": "x"}}, ["s"]))

    def test_wrong_values_change_nothing(self):
        before = self.values()
        for wrong in (["boh=true"], ["notify"], ["language=xx"], ["autostart=true", "notify=7"]):
            code, answer = self.run_options(*wrong)
            self.assertEqual(code, 1)
            self.assertIn("error", answer)
        self.assertEqual(self.values(), before)


if __name__ == "__main__":
    unittest.main()
