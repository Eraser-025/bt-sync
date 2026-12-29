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
                    "TMPDIR": tmp.name, "XDG_RUNTIME_DIR": tmp.name, "XDG_CACHE_HOME": tmp.name, "XDG_STATE_HOME": tmp.name,
                    "XDG_DATA_HOME": tmp.name, "LANG": "C.UTF-8", "LANGUAGE": "en", "QT_QPA_PLATFORM": "offscreen",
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
        first = {"avvio": False, "chiudi_in_tray": True, "notify": True, "cerca_aggiornamenti": True,
                 "lingua": "", "tema": "neon"}
        self.assertEqual({k: before[k] for k in first}, first)
        for key in ("avvio", "chiudi_in_tray", "notify", "cerca_aggiornamenti"):
            after = dict(before, **{key: not before[key]})
            self.assertEqual(self.values("%s=%s" % (key, str(after[key]).lower())), after)
            self.assertEqual(self.values(), after)
            self.assertEqual(self.values("%s=%s" % (key, str(before[key]).lower())), before)
        self.assertEqual(self.values("lingua=it")["lingua"], "it")
        self.assertEqual(self.values("lingua=")["lingua"], "")

    def test_language_chosen_before_1_6(self):
        """Every text is in it from the first start, also those translated while the modules load."""
        conf = self.home / "conf/bt-sync"
        conf.mkdir(parents=True)
        (conf / "config.json").write_text('{"language": "it"}', encoding="utf-8")
        _code, answer = self.run_options()
        options = {o["id"]: o for o in answer["options"]}
        self.assertEqual(options["lingua"]["label"], "Lingua")
        self.assertNotIn("Neon light", dict(options["tema"]["choices"]).values())

    def test_names_before_1_6(self):
        after = self.values("autostart=true", "close_to_tray=false", "check_updates=false", "language=it")
        self.assertEqual([after[k] for k in ("avvio", "chiudi_in_tray", "cerca_aggiornamenti", "lingua")],
                         [True, False, False, "it"])

    def test_settings_of_1_5(self):
        """Nothing is lost when updating: the same choices, under the new names."""
        conf = self.home / "conf" / "bt-sync" / "config.json"
        conf.parent.mkdir(parents=True)
        old = {"archive": {"a|b": {"name": "x", "mac": "b"}}, "notified": ["s"], "notify": False, "language": "pt_BR",
               "language_updates": False, "check_updates": False, "right_system": "windows:X", "close_to_tray": False}
        conf.write_text(json.dumps(old))
        autostart = self.home / "conf" / "autostart" / "bt-sync-gui.desktop"
        autostart.parent.mkdir()
        autostart.write_text("[Desktop Entry]\nExec=bt-sync-gui --tray\n")
        now = self.values()
        self.assertEqual([now[k] for k in ("avvio", "chiudi_in_tray", "notify", "cerca_aggiornamenti", "lingua")],
                         [True, False, False, False, "pt_BR"])
        self.assertEqual(json.loads(conf.read_text()), old)         # reading writes nothing
        self.values("notify=true")
        saved = json.loads(conf.read_text())
        self.assertEqual(saved, {"archive": old["archive"], "notified": ["s"], "notify": True, "lingua": "pt_BR",
                                 "aggiorna_lingue": False, "cerca_aggiornamenti": False, "right_system": "windows:X",
                                 "chiudi_in_tray": False})
        self.values("avvio=false")
        self.assertFalse(autostart.exists())

    def test_settings_never_chosen(self):
        """1.5 wrote null for the language of the system and for no choice on the right."""
        conf = self.home / "conf" / "bt-sync" / "config.json"
        conf.parent.mkdir(parents=True)
        conf.write_text(json.dumps({"language": None, "right_system": None, "archive": {}}))
        self.assertEqual(self.values()["lingua"], "")

    def test_other_settings_are_kept(self):
        conf = self.home / "conf" / "bt-sync" / "config.json"
        conf.parent.mkdir(parents=True)
        conf.write_text(json.dumps({"archive": {"a|b": {"name": "x"}}, "notified": ["s"]}))
        self.values("notify=false")
        saved = json.loads(conf.read_text())
        self.assertEqual((saved["archive"], saved["notified"]), ({"a|b": {"name": "x"}}, ["s"]))

    def test_wrong_values_change_nothing(self):
        before = self.values()
        for wrong in (["boh=true"], ["notify"], ["lingua=xx"], ["avvio=true", "notify=7"]):
            code, answer = self.run_options(*wrong)
            self.assertEqual(code, 1)
            self.assertIn("error", answer)
        self.assertEqual(self.values(), before)


if __name__ == "__main__":
    unittest.main()
